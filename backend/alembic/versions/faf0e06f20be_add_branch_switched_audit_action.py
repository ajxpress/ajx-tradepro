"""Add BRANCH_SWITCHED audit action

Revision ID: faf0e06f20be
Revises: ee634aaabb4d
Create Date: 2026-11-16 08:47:11.024945
"""
from alembic import op
import sqlalchemy as sa


revision = 'faf0e06f20be'
down_revision = 'ee634aaabb4d'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE audit_action_enum ADD VALUE IF NOT EXISTS 'BRANCH_SWITCHED'")


def downgrade() -> None:
    # PostgreSQL does not support dropping a single enum value.
    # Forward-only — leave the value in place on downgrade.
    pass