"""held orders: hold metadata, cashier lookup index, enum hardening

Revision ID: 0010_held_orders
Revises: 0009_pos_pricing_discounts
Create Date: 2026-11-13

Adds nullable hold bookkeeping columns and an index used by the held-orders
list endpoint. Also defensively ensures the order_status_enum contains every
value the application can set (DRAFT, PENDING_APPROVAL), so applying this
migration on a database that has not yet received 0009 still leaves the enum
consistent. Every enum change uses IF NOT EXISTS and is idempotent.

No existing rows are modified, no columns are dropped or altered, and the
migration is reversible.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0010_held_orders"
down_revision: Union[str, None] = "0009_pos_pricing_discounts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Enum hardening (idempotent, safe if 0009 is or isn't applied) ------
    op.execute("ALTER TYPE order_status_enum ADD VALUE IF NOT EXISTS 'DRAFT'")
    op.execute("ALTER TYPE order_status_enum ADD VALUE IF NOT EXISTS 'PENDING_APPROVAL'")

    # --- Held-order bookkeeping --------------------------------------------
    op.add_column(
        "orders",
        sa.Column("held_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("hold_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_orders_org_status_cashier",
        "orders",
        ["organization_id", "status", "cashier_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_orders_org_status_cashier", table_name="orders")
    op.drop_column("orders", "hold_expires_at")
    op.drop_column("orders", "held_at")
    # Intentionally do not remove enum values. Postgres cannot easily drop a
    # single enum value, and removing DRAFT/PENDING_APPROVAL would break any
    # rows still referencing them. Enum state is forward-only.