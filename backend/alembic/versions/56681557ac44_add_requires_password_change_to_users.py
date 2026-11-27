"""Add requires_password_change to users

Revision ID: 56681557ac44
Revises: ca7b10d7eca2
Create Date: 2026-11-14 05:58:35.320424
"""
from alembic import op
import sqlalchemy as sa


revision = '56681557ac44'
down_revision = 'ca7b10d7eca2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add the new column with a server default so existing rows get populated
    op.add_column(
        'users',
        sa.Column('requires_password_change', sa.Boolean(), nullable=False, server_default=sa.text('false'))
    )
    # Drop the server default now that existing rows are populated
    op.alter_column('users', 'requires_password_change', server_default=None)


def downgrade() -> None:
    op.drop_column('users', 'requires_password_change')