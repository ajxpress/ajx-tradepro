"""phase4c cashier transfers and approval

Revision ID: ea1f77d07a37
Revises: 752ff5ef946b
Create Date: 2026-11-30 17:38:50.154481

Phase 4C-1 schema changes:
  - New tables: cashier_transfers, cash_adjustments
  - cashier_shifts: new columns
      close_reason, approved_by_user_id, approved_at, approval_notes
  - branches.settings.verification_mode backfilled to 'CASHIER_ONLY'
  - audit_action_enum: new values for force-close, reconcile, approve,
      transfer create/confirm/cancel, and cash adjustments

Note on cashier_shifts.status / close_type:
  Both are plain String(20) columns — no ALTER TYPE needed. New values
  'PENDING_APPROVAL', 'CLOSED_AUTO_UNRECONCILED', 'FORCE' are just strings.

IMPORTANT: audit_action_enum IS a native Postgres enum. Adding values with
ALTER TYPE ... ADD VALUE is supported on PG 12+. If on PG 11, run this
migration with `alembic upgrade head --sql` and apply manually outside a txn.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = 'ea1f77d07a37'
down_revision: Union[str, None] = '752ff5ef946b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_NEW_AUDIT_ACTIONS = [
    "CASHIER_SHIFT_FORCE_CLOSE",
    "CASHIER_SHIFT_RECONCILE",
    "CASHIER_SHIFT_APPROVE",
    "CASHIER_TRANSFER_CREATE",
    "CASHIER_TRANSFER_CONFIRM",
    "CASHIER_TRANSFER_CANCEL",
    "CASH_ADJUSTMENT_CREATE",
]


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 0. Extend audit_action_enum FIRST
    # ------------------------------------------------------------------
    for value in _NEW_AUDIT_ACTIONS:
        op.execute(
            f"ALTER TYPE audit_action_enum ADD VALUE IF NOT EXISTS '{value}'"
        )

    # ------------------------------------------------------------------
    # 1. cashier_transfers
    # ------------------------------------------------------------------
    op.create_table(
        "cashier_transfers",
        # From app.models.base.Base
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        # Own columns
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("daily_sessions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default="PENDING"
        ),
        sa.Column(
            "initiated_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "initiated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "confirmed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.CheckConstraint(
            "amount > 0", name="ck_cashier_transfer_amount_positive"
        ),
        sa.CheckConstraint(
            "source_shift_id != target_shift_id",
            name="ck_cashier_transfer_distinct_shifts",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'CONFIRMED', 'CANCELLED')",
            name="ck_cashier_transfer_status",
        ),
    )
    for col in (
        "organization_id",
        "branch_id",
        "session_id",
        "source_shift_id",
        "target_shift_id",
    ):
        op.create_index(
            f"ix_cashier_transfers_{col}", "cashier_transfers", [col]
        )
    op.create_index(
        "ix_cashier_transfers_session_status",
        "cashier_transfers",
        ["session_id", "status"],
    )

    # ------------------------------------------------------------------
    # 2. cash_adjustments
    # ------------------------------------------------------------------
    op.create_table(
        "cash_adjustments",
        # From app.models.base.Base
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        # Own columns
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("daily_sessions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("adjustment_type", sa.String(30), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "adjustment_type IN ('PETTY_CASH', 'BANK_DEPOSIT', 'OWNER_DRAW', 'CASH_INJECTION', 'OTHER')",
            name="ck_cash_adjustment_type",
        ),
        sa.CheckConstraint(
            "amount != 0", name="ck_cash_adjustment_amount_nonzero"
        ),
    )
    for col in (
        "organization_id",
        "branch_id",
        "session_id",
        "shift_id",
    ):
        op.create_index(
            f"ix_cash_adjustments_{col}", "cash_adjustments", [col]
        )
    op.create_index(
        "ix_cash_adjustments_session_shift",
        "cash_adjustments",
        ["session_id", "shift_id"],
    )

    # ------------------------------------------------------------------
    # 3. cashier_shifts — new columns
    # ------------------------------------------------------------------
    op.add_column(
        "cashier_shifts",
        sa.Column("close_reason", sa.String(500), nullable=True),
    )
    op.add_column(
        "cashier_shifts",
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "cashier_shifts",
        sa.Column(
            "approved_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.add_column(
        "cashier_shifts",
        sa.Column("approval_notes", sa.String(500), nullable=True),
    )

    # ------------------------------------------------------------------
    # 4. Branch.settings.verification_mode backfill
    # ------------------------------------------------------------------
    op.execute(
        """
        UPDATE branches
        SET settings = jsonb_set(
            COALESCE(settings, '{}'::jsonb),
            '{verification_mode}',
            '"CASHIER_ONLY"'::jsonb,
            true
        )
        WHERE settings IS NULL
           OR NOT (settings ? 'verification_mode')
        """
    )


def downgrade() -> None:
    # 4. Undo verification_mode
    op.execute(
        """
        UPDATE branches
        SET settings = settings - 'verification_mode'
        WHERE settings ? 'verification_mode'
        """
    )

    # 3. Drop new cashier_shifts columns
    op.drop_column("cashier_shifts", "approval_notes")
    op.drop_column("cashier_shifts", "approved_at")
    op.drop_column("cashier_shifts", "approved_by_user_id")
    op.drop_column("cashier_shifts", "close_reason")

    # 2. Drop cash_adjustments
    op.drop_index(
        "ix_cash_adjustments_session_shift", table_name="cash_adjustments"
    )
    for col in (
        "organization_id",
        "branch_id",
        "session_id",
        "shift_id",
    ):
        op.drop_index(
            f"ix_cash_adjustments_{col}", table_name="cash_adjustments"
        )
    op.drop_table("cash_adjustments")

    # 1. Drop cashier_transfers
    op.drop_index(
        "ix_cashier_transfers_session_status", table_name="cashier_transfers"
    )
    for col in (
        "organization_id",
        "branch_id",
        "session_id",
        "source_shift_id",
        "target_shift_id",
    ):
        op.drop_index(
            f"ix_cashier_transfers_{col}", table_name="cashier_transfers"
        )
    op.drop_table("cashier_transfers")
    pass