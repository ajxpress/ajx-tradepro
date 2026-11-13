from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.customer import Customer
from app.models.enums import Role
from app.models.user import User

from decimal import Decimal
from app.models.order import Order
from app.models.payment import Payment, PaymentAllocation
from app.models.enums import OrderStatus, PaymentMethod
from app.schemas.customer import (
    CustomerCreate,
    CustomerPaymentCreate,
    CustomerPaymentResponse,
    CustomerResponse,
    CustomerStatementLine,
    CustomerStatementResponse,
    CustomerUpdate,
)
router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: CustomerCreate,
) -> CustomerResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    customer = Customer(
        organization_id=current_user.organization_id,
        **payload.model_dump(),
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


@router.get("", response_model=List[CustomerResponse])
def list_customers(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    include_inactive: bool = False,
) -> List[CustomerResponse]:
    stmt = (
        select(Customer)
        .where(Customer.organization_id == current_user.organization_id)
        .order_by(Customer.name)
    )
    if not include_inactive:
        stmt = stmt.where(Customer.is_active == True)
    return db.execute(stmt).scalars().all()


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    customer_id: UUID,
) -> CustomerResponse:
    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    customer_id: UUID,
    payload: CustomerUpdate,
) -> CustomerResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(customer, field, value)

    db.commit()
    db.refresh(customer)
    return customer


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    customer_id: UUID,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    customer.is_active = False
    db.commit()
    return None

@router.post("/{customer_id}/payments", response_model=CustomerPaymentResponse)
def receive_customer_payment(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    customer_id: UUID,
    payload: CustomerPaymentCreate,
) -> CustomerPaymentResponse:
    """
    Receive a payment from a customer to reduce their outstanding balance.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")

    if payload.amount > customer.store_credit_balance:
        raise HTTPException(
            status_code=400,
            detail=f"Payment exceeds outstanding balance (KES {customer.store_credit_balance:.2f})",
        )

    # Reduce the customer's balance
    customer.store_credit_balance = customer.store_credit_balance - payload.amount
    db.commit()
    db.refresh(customer)

    return CustomerPaymentResponse(
        customer_id=customer.id,
        amount_paid=payload.amount,
        new_balance=customer.store_credit_balance,
        message="Payment received successfully",
    )


@router.get("/{customer_id}/statement", response_model=CustomerStatementResponse)
def get_customer_statement(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    customer_id: UUID,
) -> CustomerStatementResponse:
    """
    Return a full statement for a customer: all sales + all payments, running balance.
    """
    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Get all credit orders for this customer
    orders = db.execute(
        select(Order)
        .where(
            Order.organization_id == current_user.organization_id,
            Order.customer_id == customer_id,
            Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        )
        .order_by(Order.created_at.asc())
    ).scalars().all()

    # Build statement lines
    lines = []
    running = Decimal("0")
    for order in orders:
        # Only include ON_ACCOUNT orders in the running balance
        payment = db.execute(
            select(Payment)
            .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
            .where(
                PaymentAllocation.order_id == order.id,
                Payment.method == PaymentMethod.ON_ACCOUNT,
            )
        ).scalar_one_or_none()
        
        if payment:
            running += order.total
            lines.append(CustomerStatementLine(
                date=order.created_at,
                description=f"Sale {order.order_code}",
                debit=order.total,
                credit=Decimal("0"),
                balance=running,
                type="SALE",
            ))

    return CustomerStatementResponse(
        customer_id=customer.id,
        customer_name=customer.name,
        credit_limit=customer.credit_limit,
        current_balance=customer.store_credit_balance,
        lines=lines,
    )