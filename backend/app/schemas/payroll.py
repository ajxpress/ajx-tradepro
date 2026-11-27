from pydantic import BaseModel
from datetime import date
from decimal import Decimal
from typing import Optional, List
from uuid import UUID

from app.models.payroll import EmploymentStatus, PayrollStatus


class EmployeeCreate(BaseModel):
    user_id: UUID
    branch_id: Optional[UUID] = None
    employee_number: str
    job_title: str
    employment_date: date
    base_salary: Decimal
    bank_account: Optional[str] = None
    tax_pin: Optional[str] = None


class EmployeeResponse(EmployeeCreate):
    id: UUID
    status: EmploymentStatus

    class Config:
        from_attributes = True


class AttendanceCreate(BaseModel):
    employee_id: UUID
    date: date
    status: str
    notes: Optional[str] = None


class PayrollGenerateRequest(BaseModel):
    period_start: date
    period_end: date


class PayrollItemResponse(BaseModel):
    id: UUID
    employee_id: UUID
    rate_snapshot: Decimal
    eligible_days: int
    contractual_salary: Decimal
    allowances: Decimal
    deductions: Decimal
    net_pay: Decimal
    amount_paid: Decimal
    requires_review: int
    notes: Optional[str]

    class Config:
        from_attributes = True


class PayrollRunResponse(BaseModel):
    id: UUID
    period_start: date
    period_end: date
    status: PayrollStatus
    total_net_pay: Decimal
    items: List[PayrollItemResponse]

    class Config:
        from_attributes = True