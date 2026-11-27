"""add mpesa_attempts

Revision ID: 621594418dc8
Revises: fa9ef4832a20
Create Date: 2026-11-25 17:35:05.051507
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '621594418dc8'
down_revision = 'fa9ef4832a20'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mpesa_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "account_reference",
            sa.String(length=50),
            nullable=False,
            server_default="AJX",
        ),
        sa.Column("channel_type", sa.String(length=20), nullable=False),
        sa.Column("channel_id", sa.String(length=40), nullable=True),
        sa.Column("shortcode_used", sa.String(length=20), nullable=False),
        sa.Column("account_number_used", sa.String(length=40), nullable=True),
        sa.Column("merchant_request_id", sa.String(length=80), nullable=True),
        sa.Column("checkout_request_id", sa.String(length=80), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("result_code", sa.String(length=20), nullable=True),
        sa.Column("result_desc", sa.String(length=255), nullable=True),
        sa.Column("mpesa_receipt", sa.String(length=40), nullable=True),
        sa.Column("request_payload", postgresql.JSONB(), nullable=True),
        sa.Column("callback_payload", postgresql.JSONB(), nullable=True),
        sa.Column("query_payload", postgresql.JSONB(), nullable=True),
        sa.Column(
            "initiated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "initiated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_queried_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "query_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["branches.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"], ["payments.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "checkout_request_id",
            name="uq_mpesa_attempt_org_checkout_id",
        ),
    )
    op.create_index(
        "ix_mpesa_attempts_org", "mpesa_attempts", ["organization_id"]
    )
    op.create_index(
        "ix_mpesa_attempts_branch", "mpesa_attempts", ["branch_id"]
    )
    op.create_index(
        "ix_mpesa_attempts_order", "mpesa_attempts", ["order_id"]
    )
    op.create_index(
        "ix_mpesa_attempts_status", "mpesa_attempts", ["status"]
    )
    op.create_index(
        "ix_mpesa_attempts_checkout",
        "mpesa_attempts",
        ["checkout_request_id"],
    )
    op.create_index(
        "ix_mpesa_attempts_merchant",
        "mpesa_attempts",
        ["merchant_request_id"],
    )
    op.create_index(
        "ix_mpesa_attempts_receipt",
        "mpesa_attempts",
        ["mpesa_receipt"],
    )


def downgrade() -> None:
    op.drop_index("ix_mpesa_attempts_receipt", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_merchant", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_checkout", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_status", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_order", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_branch", table_name="mpesa_attempts")
    op.drop_index("ix_mpesa_attempts_org", table_name="mpesa_attempts")
    op.drop_table("mpesa_attempts")