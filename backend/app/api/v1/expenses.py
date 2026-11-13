from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.enums import Role
from app.models.expense import Expense
from app.models.user import User
from app.schemas.expense import ExpenseCreate, ExpenseResponse

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: ExpenseCreate,
) -> ExpenseResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    expense = Expense(
        organization_id=current_user.organization_id,
        branch_id=payload.branch_id,
        category=payload.category,
        amount=payload.amount,
        expense_date=payload.expense_date,
        description=payload.description,
        payment_method=payload.payment_method,
        reference=payload.reference,
        notes=payload.notes,
        recorded_by_user_id=current_user.id,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense


@router.get("", response_model=List[ExpenseResponse])
def list_expenses(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: Optional[UUID] = None,
) -> List[ExpenseResponse]:
    stmt = (
        select(Expense)
        .where(Expense.organization_id == current_user.organization_id)
        .order_by(Expense.expense_date.desc())
    )
    if branch_id:
        stmt = stmt.where(Expense.branch_id == branch_id)
    return db.execute(stmt).scalars().all()


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    expense_id: UUID,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    expense = db.execute(
        select(Expense).where(
            Expense.id == expense_id,
            Expense.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    db.delete(expense)
    db.commit()
    return None