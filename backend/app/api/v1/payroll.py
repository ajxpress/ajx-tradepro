from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.audit_log import AuditAction
from app.models.payroll import (
    Employee,
    EmployeeSalaryRate,
    Attendance,
    PayrollRun,
    PayrollItem,
    PayrollPayment,
    PayrollAdjustment,
    PayrollStatus,
    EmploymentStatus,
)
from app.models.user import User
from app.schemas.payroll import (
    EmployeeCreate,
    EmployeeResponse,
    AttendanceCreate,
    PayrollGenerateRequest,
    PayrollRunResponse,
)
from app.services.audit import log_audit
from app.services.payroll import calculate_contractual_salary, calculate_net_payable

router = APIRouter(prefix="/payroll", tags=["payroll"])


# -----------------------------------------------------------------------------
# Extra schemas
# -----------------------------------------------------------------------------
class SalaryRateCreate(BaseModel):
    amount: Decimal = Field(..., ge=0)
    payment_frequency: str = Field(default="MONTHLY", pattern="^(MONTHLY|WEEKLY)$")
    effective_from: date
    reason: Optional[str] = Field(default=None, max_length=300)


class SalaryRateResponse(BaseModel):
    id: UUID
    employee_id: UUID
    amount: Decimal
    payment_frequency: str
    effective_from: date
    reason: Optional[str]

    class Config:
        from_attributes = True


class PayrollPaymentInput(BaseModel):
    amount: Decimal
    payment_date: date
    payment_method: Literal["CASH", "BANK", "MPESA"]
    reference: Optional[str] = None
    idempotency_key: str = Field(..., min_length=8, max_length=100)


class PayrollAdjustmentInput(BaseModel):
    amount: Decimal
    reason: str = Field(..., min_length=3)
    idempotency_key: str = Field(..., min_length=8, max_length=100)


# -----------------------------------------------------------------------------
# Employees
# -----------------------------------------------------------------------------
@router.get("/employees", response_model=List[EmployeeResponse])
def list_employees(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_staff_payroll")),
) -> List[EmployeeResponse]:
    stmt = select(Employee).where(Employee.organization_id == current_user.organization_id)
    return db.execute(stmt).scalars().all()


@router.post("/employees", response_model=EmployeeResponse)
def create_employee(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    payload: EmployeeCreate,
) -> EmployeeResponse:
    user = db.execute(
        select(User).where(
            User.id == payload.user_id,
            User.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found in this organization")

    existing = db.execute(
        select(Employee).where(
            Employee.user_id == payload.user_id,
            Employee.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Employee profile already exists for this user")

    emp = Employee(
        organization_id=current_user.organization_id,
        user_id=payload.user_id,
        branch_id=payload.branch_id,
        employee_number=payload.employee_number,
        job_title=payload.job_title,
        employment_date=payload.employment_date,
        base_salary=payload.base_salary,
        payment_frequency="MONTHLY",
        monthly_day_basis=30,
        bank_account=payload.bank_account,
        tax_pin=payload.tax_pin,
        status=EmploymentStatus.ACTIVE,
    )
    db.add(emp)
    db.flush()

    if payload.base_salary and payload.base_salary > 0:
        rate = EmployeeSalaryRate(
            organization_id=current_user.organization_id,
            employee_id=emp.id,
            amount=payload.base_salary,
            payment_frequency="MONTHLY",
            effective_from=payload.employment_date,
            reason="Initial salary",
        )
        db.add(rate)

    db.commit()
    db.refresh(emp)
    return emp


# -----------------------------------------------------------------------------
# Salary Rate History
# -----------------------------------------------------------------------------
@router.get("/employees/{employee_id}/salary-rates", response_model=List[SalaryRateResponse])
def list_salary_rates(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_staff_payroll")),
    employee_id: UUID,
):
    emp = db.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    stmt = (
        select(EmployeeSalaryRate)
        .where(EmployeeSalaryRate.employee_id == employee_id)
        .order_by(EmployeeSalaryRate.effective_from.desc())
    )
    return db.execute(stmt).scalars().all()


@router.post("/employees/{employee_id}/salary-rates", response_model=SalaryRateResponse)
def add_salary_rate(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    employee_id: UUID,
    payload: SalaryRateCreate,
):
    emp = db.execute(
        select(Employee).where(
            Employee.id == employee_id,
            Employee.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    dup = db.execute(
        select(EmployeeSalaryRate).where(
            EmployeeSalaryRate.employee_id == employee_id,
            EmployeeSalaryRate.effective_from == payload.effective_from,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=400, detail="A salary rate already exists for this effective date")

    rate = EmployeeSalaryRate(
        organization_id=current_user.organization_id,
        employee_id=employee_id,
        amount=payload.amount,
        payment_frequency=payload.payment_frequency,
        effective_from=payload.effective_from,
        reason=payload.reason,
    )
    db.add(rate)

    emp.base_salary = payload.amount
    emp.payment_frequency = payload.payment_frequency

    db.commit()
    db.refresh(rate)
    return rate


# -----------------------------------------------------------------------------
# Attendance
# -----------------------------------------------------------------------------
@router.post("/attendance")
def log_attendance(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_attendance")),
    payload: AttendanceCreate,
):
    emp = db.execute(
        select(Employee).where(
            Employee.id == payload.employee_id,
            Employee.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    existing = db.execute(
        select(Attendance).where(
            Attendance.employee_id == payload.employee_id,
            Attendance.date == payload.date,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Attendance already logged for this date")

    att = Attendance(
        organization_id=current_user.organization_id,
        employee_id=payload.employee_id,
        date=payload.date,
        status=payload.status,
        notes=payload.notes,
        clock_in=datetime.now() if payload.status == "PRESENT" else None,
    )
    db.add(att)
    db.commit()
    return {"status": "success", "message": "Attendance logged"}


# -----------------------------------------------------------------------------
# Payroll Processing
# -----------------------------------------------------------------------------
@router.post("/run", response_model=PayrollRunResponse)
def generate_payroll(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    payload: PayrollGenerateRequest,
) -> PayrollRunResponse:
    existing_run = db.execute(
        select(PayrollRun).where(
            PayrollRun.organization_id == current_user.organization_id,
            PayrollRun.period_start <= payload.period_end,
            PayrollRun.period_end >= payload.period_start,
            PayrollRun.status.in_([PayrollStatus.REVIEWED, PayrollStatus.APPROVED, PayrollStatus.PAID]),
        )
    ).scalar_one_or_none()
    if existing_run:
        raise HTTPException(status_code=400, detail="An approved payroll run already exists for this period")

    employees = db.execute(
        select(Employee).where(
            Employee.organization_id == current_user.organization_id,
            Employee.status == EmploymentStatus.ACTIVE,
        )
    ).scalars().all()
    if not employees:
        raise HTTPException(status_code=400, detail="No active employees to process")

    run = PayrollRun(
        organization_id=current_user.organization_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        status=PayrollStatus.DRAFT,
        processed_by_id=current_user.id,
        total_net_pay=Decimal("0.00"),
    )
    db.add(run)
    db.flush()

    total_payout = Decimal("0.00")
    errors: List[str] = []

    for emp in employees:
        rates = db.execute(
            select(EmployeeSalaryRate)
            .where(EmployeeSalaryRate.employee_id == emp.id)
            .order_by(EmployeeSalaryRate.effective_from)
        ).scalars().all()

        if rates:
            salary_tuples = [(r.effective_from, r.amount) for r in rates]
            effective_frequency = rates[-1].payment_frequency
        else:
            if emp.base_salary and emp.base_salary > 0:
                salary_tuples = [(emp.employment_date, emp.base_salary)]
                effective_frequency = emp.payment_frequency or "MONTHLY"
            else:
                errors.append(f"{emp.employee_number}: no salary on file")
                continue

        try:
            contractual, eligible_days = calculate_contractual_salary(
                period_start=payload.period_start,
                period_end=payload.period_end,
                employment_start=emp.employment_date,
                payment_frequency=effective_frequency,
                salary_rates=salary_tuples,
                monthly_day_basis=emp.monthly_day_basis or 30,
            )
        except ValueError as exc:
            errors.append(f"{emp.employee_number}: {exc}")
            continue

        if eligible_days == 0:
            continue

        attendance_records = db.execute(
            select(Attendance).where(
                Attendance.employee_id == emp.id,
                Attendance.date >= payload.period_start,
                Attendance.date <= payload.period_end,
                Attendance.status == "ABSENT",
            )
        ).scalars().all()

        absent_days = len(attendance_records)
        deductions = sum(
            (Decimal(str(a.deduction_amount)) for a in attendance_records),
            Decimal("0.00"),
        )

        allowances = Decimal("0.00")
        net_pay, requires_review = calculate_net_payable(contractual, allowances, deductions)
        total_payout += net_pay

        item = PayrollItem(
            organization_id=current_user.organization_id,
            payroll_run_id=run.id,
            employee_id=emp.id,
            rate_snapshot=salary_tuples[-1][1],
            eligible_days=eligible_days,
            absent_days=absent_days,
            contractual_salary=contractual,
            allowances=allowances,
            deductions=deductions,
            net_pay=net_pay,
            amount_paid=Decimal("0.00"),
            requires_review=1 if requires_review else 0,
            notes=None,
        )
        db.add(item)

    if errors and len(errors) == len(employees):
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Payroll could not be calculated for any employee: {', '.join(errors)}",
        )

    run.total_net_pay = total_payout
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="PayrollRun",
        entity_id=str(run.id),
        description=f"Payroll run {run.period_start}–{run.period_end} created ({len(employees)} employees) — total KES {run.total_net_pay}",
    )
    db.commit()
    db.refresh(run)
    return run


# -----------------------------------------------------------------------------
# Listing, Review, Approval
# -----------------------------------------------------------------------------
@router.get("/runs", response_model=List[PayrollRunResponse])
def list_payroll_runs(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_staff_payroll")),
) -> List[PayrollRunResponse]:
    stmt = (
        select(PayrollRun)
        .where(PayrollRun.organization_id == current_user.organization_id)
        .order_by(PayrollRun.period_end.desc())
    )
    return db.execute(stmt).scalars().all()


@router.get("/runs/{run_id}", response_model=PayrollRunResponse)
def get_payroll_run(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_staff_payroll")),
    run_id: UUID,
) -> PayrollRunResponse:
    run = db.execute(
        select(PayrollRun).where(
            PayrollRun.id == run_id,
            PayrollRun.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    return run


@router.post("/runs/{run_id}/review", response_model=PayrollRunResponse)
def review_payroll(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    run_id: UUID,
) -> PayrollRunResponse:
    run = db.execute(
        select(PayrollRun).where(
            PayrollRun.id == run_id,
            PayrollRun.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != PayrollStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Only DRAFT runs can be reviewed")

    run.status = PayrollStatus.REVIEWED
    run.reviewed_by_id = current_user.id
    run.reviewed_at = datetime.utcnow()
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="PayrollRun",
        entity_id=str(run.id),
        description=f"Payroll run {run.period_start}–{run.period_end} reviewed by {current_user.full_name}",
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/approve", response_model=PayrollRunResponse)
def approve_payroll(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    run_id: UUID,
) -> PayrollRunResponse:
    run = db.execute(
        select(PayrollRun).where(
            PayrollRun.id == run_id,
            PayrollRun.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != PayrollStatus.REVIEWED:
        raise HTTPException(status_code=400, detail="Only REVIEWED runs can be approved")

    review_items = [i for i in run.items if i.requires_review]
    if review_items:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve: {len(review_items)} item(s) require review (deductions exceed gross)",
        )

    run.status = PayrollStatus.APPROVED
    run.approved_by_id = current_user.id
    run.approved_at = datetime.utcnow()
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="PayrollRun",
        entity_id=str(run.id),
        description=f"Payroll run {run.period_start}–{run.period_end} approved by {current_user.full_name} — KES {run.total_net_pay}",
    )
    db.commit()
    db.refresh(run)
    return run


# -----------------------------------------------------------------------------
# Payments
# -----------------------------------------------------------------------------
@router.post("/items/{item_id}/payments")
def record_payroll_payment(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    item_id: UUID,
    payload: PayrollPaymentInput,
):
    item = db.execute(
        select(PayrollItem).where(
            PayrollItem.id == item_id,
            PayrollItem.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Payroll item not found")

    run = db.get(PayrollRun, item.payroll_run_id)
    if run.status not in [PayrollStatus.APPROVED, PayrollStatus.PARTIALLY_PAID, PayrollStatus.PAID]:
        raise HTTPException(status_code=400, detail="Cannot pay an unapproved payroll run")

    existing = db.execute(
        select(PayrollPayment).where(
            PayrollPayment.organization_id == current_user.organization_id,
            PayrollPayment.idempotency_key == payload.idempotency_key,
        )
    ).scalar_one_or_none()
    if existing:
        return {"status": "duplicate", "payment_id": str(existing.id)}

    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")

    adjustments_total = db.execute(
        select(func.coalesce(func.sum(PayrollAdjustment.amount), 0))
        .where(PayrollAdjustment.payroll_item_id == item.id)
    ).scalar() or Decimal("0.00")
    effective_payable = item.net_pay + Decimal(str(adjustments_total))
    outstanding = effective_payable - item.amount_paid

    if payload.amount > outstanding:
        raise HTTPException(
            status_code=400,
            detail=f"Payment exceeds outstanding balance ({outstanding})",
        )

    payment = PayrollPayment(
        organization_id=current_user.organization_id,
        payroll_item_id=item.id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        payment_method=payload.payment_method,
        reference=payload.reference,
        idempotency_key=payload.idempotency_key,
        recorded_by_id=current_user.id,
    )
    db.add(payment)

    item.amount_paid += payload.amount

    all_items = db.execute(
        select(PayrollItem).where(PayrollItem.payroll_run_id == run.id)
    ).scalars().all()

    total_paid = sum((i.amount_paid for i in all_items), Decimal("0.00"))
    total_due = sum((i.net_pay for i in all_items), Decimal("0.00"))

    if total_paid >= total_due:
        run.status = PayrollStatus.PAID
    elif total_paid > 0:
        run.status = PayrollStatus.PARTIALLY_PAID

    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="PayrollPayment",
        entity_id=str(payment.id),
        description=f"Payroll payment KES {payload.amount} via {payload.payment_method}",
    )
    db.commit()
    return {"status": "success", "payment_id": str(payment.id)}


# -----------------------------------------------------------------------------
# Adjustments
# -----------------------------------------------------------------------------
@router.post("/items/{item_id}/adjustments")
def add_payroll_adjustment(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_staff_payroll")),
    item_id: UUID,
    payload: PayrollAdjustmentInput,
):
    item = db.execute(
        select(PayrollItem).where(
            PayrollItem.id == item_id,
            PayrollItem.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Payroll item not found")

    run = db.get(PayrollRun, item.payroll_run_id)
    if run.status == PayrollStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Cannot adjust unapproved payroll")

    existing = db.execute(
        select(PayrollAdjustment).where(
            PayrollAdjustment.organization_id == current_user.organization_id,
            PayrollAdjustment.idempotency_key == payload.idempotency_key,
        )
    ).scalar_one_or_none()
    if existing:
        return {"status": "duplicate", "adjustment_id": str(existing.id)}

    if payload.amount == 0:
        raise HTTPException(status_code=400, detail="Adjustment amount must be non-zero")

    adjustment = PayrollAdjustment(
        organization_id=current_user.organization_id,
        payroll_item_id=item.id,
        amount=payload.amount,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        created_by_id=current_user.id,
    )
    db.add(adjustment)
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="PayrollAdjustment",
        entity_id=str(adjustment.id),
        description=f"Payroll adjustment KES {payload.amount} — {payload.reason}",
    )
    db.commit()
    return {"status": "success", "adjustment_id": str(adjustment.id)}


# -----------------------------------------------------------------------------
# Employee Self-Service: Payroll History
# -----------------------------------------------------------------------------
@router.get("/staff/{user_id}/payroll-history")
def get_employee_payroll_history(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    user_id: UUID,
):
    """Employees can view their own history. HR viewers can view anyone's."""
    if user_id != current_user.id and current_user.role not in [
        Role.OWNER, Role.MANAGER, Role.ACCOUNTANT
    ]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    emp = db.execute(
        select(Employee).where(
            Employee.user_id == user_id,
            Employee.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not emp:
        return []

    items = db.execute(
        select(PayrollItem, PayrollRun)
        .join(PayrollRun, PayrollRun.id == PayrollItem.payroll_run_id)
        .where(PayrollItem.employee_id == emp.id)
        .order_by(PayrollRun.period_end.desc())
    ).all()

    result = []
    for item, run in items:
        adjustments_total = db.execute(
            select(func.coalesce(func.sum(PayrollAdjustment.amount), 0))
            .where(PayrollAdjustment.payroll_item_id == item.id)
        ).scalar() or Decimal("0.00")
        effective = item.net_pay + Decimal(str(adjustments_total))
        result.append({
            "run_id": str(run.id),
            "period_start": run.period_start.isoformat(),
            "period_end": run.period_end.isoformat(),
            "status": run.status.value,
            "contractual_salary": str(item.contractual_salary),
            "deductions": str(item.deductions),
            "net_pay": str(item.net_pay),
            "adjustments": str(adjustments_total),
            "effective_payable": str(effective),
            "amount_paid": str(item.amount_paid),
            "outstanding": str(effective - item.amount_paid),
        })
    return result