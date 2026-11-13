"""Add indexes for frequent tenant-scoped queries.

Revision ID: 0006_query_indexes
Revises: 0005_daily_sessions
Create Date: 2026-11-08
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_query_indexes"
down_revision: Union[str, None] = "0005_daily_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_orders_org_payment_confirmed_at",
        "orders",
        ["organization_id", "payment_confirmed_at"],
    )
    op.create_index(
        "ix_orders_org_branch_payment_confirmed_at",
        "orders",
        ["organization_id", "branch_id", "payment_confirmed_at"],
    )
    op.create_index(
        "ix_returns_org_created_at",
        "returns",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_wastage_logs_org_created_at",
        "wastage_logs",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_repairs_org_received_at",
        "repairs",
        ["organization_id", "received_at"],
    )
    op.create_index(
        "ix_expenses_org_expense_date",
        "expenses",
        ["organization_id", "expense_date"],
    )
    op.create_index(
        "ix_products_org_active_name",
        "products",
        ["organization_id", "is_active", "name"],
    )
    op.create_index(
        "ix_inventory_movements_org_type_created_at",
        "inventory_movements",
        ["organization_id", "movement_type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_movements_org_type_created_at", table_name="inventory_movements")
    op.drop_index("ix_products_org_active_name", table_name="products")
    op.drop_index("ix_expenses_org_expense_date", table_name="expenses")
    op.drop_index("ix_repairs_org_received_at", table_name="repairs")
    op.drop_index("ix_wastage_logs_org_created_at", table_name="wastage_logs")
    op.drop_index("ix_returns_org_created_at", table_name="returns")
    op.drop_index("ix_orders_org_branch_payment_confirmed_at", table_name="orders")
    op.drop_index("ix_orders_org_payment_confirmed_at", table_name="orders")