"""Add description to audit_log

Revision ID: f2e66ef07c7e
Revises: ae4aa3031375
Create Date: 2026-11-15 14:08:21.953824
"""
from alembic import op
import sqlalchemy as sa


revision = 'f2e66ef07c7e'
down_revision = 'ae4aa3031375'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('audit_logs', sa.Column('description', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('audit_logs', 'description')