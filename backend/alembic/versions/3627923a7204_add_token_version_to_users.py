"""Add token_version to users

Revision ID: 3627923a7204
Revises: f2e66ef07c7e
Create Date: 2026-11-15 19:14:22.838903
"""
from alembic import op
import sqlalchemy as sa


revision = '3627923a7204'
down_revision = 'f2e66ef07c7e'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('token_version', sa.Integer(), server_default='0', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('users', 'token_version')