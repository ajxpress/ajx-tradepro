"""Add settings to branches

Revision ID: f606f948f667
Revises: 917a6c5961b0
Create Date: 2026-11-17 06:44:00.566188
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'f606f948f667'
down_revision = '917a6c5961b0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'branches', 
        sa.Column(
            'settings', 
            postgresql.JSONB(astext_type=sa.Text()), 
            server_default='{}', 
            nullable=False
        )
    )


def downgrade() -> None:
    op.drop_column('branches', 'settings')