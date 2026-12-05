
"""Expand cashier shift status column to support automatic unreconciled closure.

Revision ID: b81c4a2d9e10
Revises: ea1f77d07a37
"""

from alembic import op
import sqlalchemy as sa


revision = "b81c4a2d9e10"
down_revision = "ea1f77d07a37"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "cashier_shifts",
        "status",
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
        existing_server_default=sa.text("'OPEN'"),
    )


def downgrade() -> None:
    # Refuse to truncate an existing status during downgrade.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM cashier_shifts
                WHERE length(status) > 20
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade cashier_shifts.status: values exceed 20 characters';
            END IF;
        END
        $$;
        """
    )

    op.alter_column(
        "cashier_shifts",
        "status",
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
        existing_server_default=sa.text("'OPEN'"),
    )
