"""phase_4b_cashier_shifts

Revision ID: 752ff5ef946b
Revises: 9efc8f09b22c
Create Date: 2026-11-28 20:20:32.389660
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '752ff5ef946b'
down_revision = '9efc8f09b22c'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Cashier shifts: one row per (session, user)
    op.create_table(
        "cashier_shifts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
        # Opening
        sa.Column("opening_cash", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("opened_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        # Close
        sa.Column("expected_cash", sa.Numeric(18, 2), nullable=True),
        sa.Column("actual_cash", sa.Numeric(18, 2), nullable=True),
        sa.Column("variance", sa.Numeric(18, 2), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("auto_closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_type", sa.String(length=20), nullable=False, server_default="MANUAL"),
        sa.Column("notes", sa.Text(), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["daily_sessions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["closed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        # One OPEN shift per user per session
        sa.UniqueConstraint(
            "session_id", "user_id", "status",
            name="uq_cashier_shifts_session_user_status_open",
        ),
    )
    op.create_index("ix_cashier_shifts_org", "cashier_shifts", ["organization_id"])
    op.create_index("ix_cashier_shifts_branch", "cashier_shifts", ["branch_id"])
    op.create_index("ix_cashier_shifts_session", "cashier_shifts", ["session_id"])
    op.create_index("ix_cashier_shifts_user", "cashier_shifts", ["user_id"])
    op.create_index("ix_cashier_shifts_status", "cashier_shifts", ["status"])

    # Link orders to shift (nullable — historical orders won't have one)
    op.add_column(
        "orders",
        sa.Column("cashier_shift_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_orders_cashier_shift_id",
        "orders",
        "cashier_shifts",
        ["cashier_shift_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_orders_cashier_shift", "orders", ["cashier_shift_id"])


def downgrade() -> None:
    op.drop_index("ix_orders_cashier_shift", table_name="orders")
    op.drop_constraint("fk_orders_cashier_shift_id", "orders", type_="foreignkey")
    op.drop_column("orders", "cashier_shift_id")
    op.drop_index("ix_cashier_shifts_status", table_name="cashier_shifts")
    op.drop_index("ix_cashier_shifts_user", table_name="cashier_shifts")
    op.drop_index("ix_cashier_shifts_session", table_name="cashier_shifts")
    op.drop_index("ix_cashier_shifts_branch", table_name="cashier_shifts")
    op.drop_index("ix_cashier_shifts_org", table_name="cashier_shifts")
    op.drop_table("cashier_shifts")