"""phase_4a_resume_and_auto_close

Revision ID: 9efc8f09b22c
Revises: 621594418dc8
Create Date: 2026-11-28 17:48:10.883697
"""
from alembic import op
import sqlalchemy as sa


revision = '9efc8f09b22c'
down_revision = '621594418dc8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add timezone to branches (defaults to Africa/Nairobi for existing rows)
    op.add_column(
        "branches",
        sa.Column(
            "timezone",
            sa.String(length=64),
            nullable=False,
            server_default="Africa/Nairobi",
        ),
    )

    # Add close_type to daily_sessions (MANUAL / AUTO)
    # Existing rows get "MANUAL" since they were closed by a human.
    op.add_column(
        "daily_sessions",
        sa.Column(
            "close_type",
            sa.String(length=20),
            nullable=False,
            server_default="MANUAL",
        ),
    )


def downgrade() -> None:
    op.drop_column("daily_sessions", "close_type")
    op.drop_column("branches", "timezone")