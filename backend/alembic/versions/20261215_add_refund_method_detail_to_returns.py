"""add refund_method_detail to returns

Revision ID: 20261215_refund_detail
Revises: b81c4a2d9e10
Create Date: 2026-12-15
"""

from alembic import op
import sqlalchemy as sa


revision = "20261215_refund_detail"
down_revision = "b81c4a2d9e10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Idempotent: safe if the column already exists in some environment.
    op.execute(
        "ALTER TABLE returns ADD COLUMN IF NOT EXISTS "
        "refund_method_detail VARCHAR(200)"
    )


def downgrade() -> None:
    # Idempotent: safe if the column was already removed.
    op.execute(
        "ALTER TABLE returns DROP COLUMN IF EXISTS refund_method_detail"
    )