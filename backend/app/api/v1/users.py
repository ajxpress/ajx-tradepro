import random
import string
import uuid
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_password, verify_password
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.models.payroll import Employee, EmployeeSalaryRate, EmploymentStatus
from app.schemas.auth import ChangePasswordRequest
from app.schemas.user import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


class ResetPasswordResponse(BaseModel):
    temporary_pin: str


# ---- IMPORTANT: Route ordering matters. Specific routes must come first! ----

@router.post("/me/change-password")
def change_own_password(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    payload: ChangePasswordRequest,
):
    if not payload.current_password:
        raise HTTPException(status_code=400, detail="Current password is required")
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect current password")
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.requires_password_change = False
    db.commit()
    return {"status": "success", "message": "Password updated successfully"}


@router.post("", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    normalized_username = payload.username.strip().lower()

    exists = db.query(User).filter(
        User.organization_id == current_user.organization_id,
        User.email == normalized_username
    ).first()
    if exists:
        raise ConflictError("Username already in use in this organization")

    # Determine the branch_id for the new user.
    # If the frontend sent a branch_id, validate it.
    # If not, force it to the current user's active branch (so Managers can't create org-wide staff).
    target_branch_id = payload.branch_id
    if target_branch_id is None:
        target_branch_id = current_user.branch_id

    if target_branch_id is not None:
        branch = db.get(Branch, target_branch_id)
        if branch is None or branch.organization_id != current_user.organization_id:
            raise NotFoundError("Branch not found in this organization")

    user = User(
        organization_id=current_user.organization_id,
        email=normalized_username,
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
        branch_id=target_branch_id,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    # Automatically create Employee profile for payroll
    emp = Employee(
        organization_id=current_user.organization_id,
        user_id=user.id,
        branch_id=user.branch_id, # Synced with the User's branch
        employee_number=f"EMP-{uuid.uuid4().hex[:6].upper()}",
        job_title=payload.job_title or payload.role.value.title(),
        employment_date=payload.employment_date,
        base_salary=Decimal(str(payload.base_salary)),
        payment_frequency="MONTHLY",
        monthly_day_basis=30,
        status=EmploymentStatus.ACTIVE,
    )
    db.add(emp)
    db.flush()

    # Seed the initial salary rate so payroll can calculate immediately
    if payload.base_salary and Decimal(str(payload.base_salary)) > 0:
        rate = EmployeeSalaryRate(
            organization_id=current_user.organization_id,
            employee_id=emp.id,
            amount=Decimal(str(payload.base_salary)),
            payment_frequency="MONTHLY",
            effective_from=payload.employment_date,
            reason="Initial salary on hire",
        )
        db.add(rate)

    db.commit()
    db.refresh(user)
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER, Role.ACCOUNTANT)),
):
    query = db.query(User).filter(User.organization_id == current_user.organization_id)

    # BRANCH ISOLATION: Force everyone (including OWNER) to only see staff in their active branch
    # unless the user has no branch_id (i.e., they are an unassigned super-admin).
    if current_user.branch_id:
        query = query.filter(User.branch_id == current_user.branch_id)
    else:
        # If the owner has no active branch, they probably want to see everyone.
        # But usually they will have one. Remove this else block if you want strict isolation always.
        pass

    return query.order_by(User.created_at.asc()).all()


@router.post("/{user_id}/reactivate", response_model=UserRead)
def reactivate_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")
        
    if current_user.role != Role.OWNER and user.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot reactivate staff outside your branch")

    user.is_active = True
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/reset-password", response_model=ResetPasswordResponse)
def reset_user_password(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")

    if current_user.role != Role.OWNER and user.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot reset password for staff outside your branch")

    if user.role == Role.OWNER:
        raise HTTPException(
            status_code=403,
            detail="The Owner's password cannot be reset by others. The Owner must use Settings to change it.",
        )

    pin = "".join(random.choices(string.digits, k=4))
    user.password_hash = hash_password(pin)
    user.requires_password_change = True
    user.is_active = True
    db.commit()

    return ResetPasswordResponse(temporary_pin=pin)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")

    # Existing check: Cannot edit staff outside your branch
    if current_user.role != Role.OWNER and user.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot edit staff outside your branch")

    if payload.role == Role.OWNER and current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can promote to OWNER")

    update_data = payload.model_dump(exclude_unset=True)

    # --- NEW SECURITY CHECK: Branch reassignment ---
    if "branch_id" in update_data:
        new_branch_id = update_data["branch_id"]
        # If they are trying to change the branch AND they aren't the Owner
        if new_branch_id != user.branch_id and current_user.role != Role.OWNER:
            raise HTTPException(status_code=403, detail="Only the owner can move staff to a different branch")
        
        # If the Owner is moving them, validate the new branch belongs to the org
        if new_branch_id is not None:
            branch = db.get(Branch, new_branch_id)
            if not branch or branch.organization_id != current_user.organization_id:
                raise NotFoundError("Target branch not found in this organization")

    # Now it is safe to apply the updates
    for field, value in update_data.items():
        setattr(user, field, value)

    # If branch_id was updated, keep the Employee profile in sync
    if "branch_id" in update_data:
        emp = db.query(Employee).filter(Employee.user_id == user.id).first()
        if emp:
            emp.branch_id = user.branch_id

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def deactivate_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER)),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")

    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")

    user.is_active = False
    db.commit()
    return None