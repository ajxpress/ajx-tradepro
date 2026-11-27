"""Add transfer cancellation and rejection fields

Revision ID: ee634aaabb4d
Revises: 3627923a7204
Create Date: 2026-11-15 20:57:29.823759
"""
from alembic import op
import sqlalchemy as sa


revision = 'ee634aaabb4d'
down_revision = '3627923a7204'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'stock_transfers',
        sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'stock_transfers',
        sa.Column('cancelled_by_user_id', sa.UUID(), nullable=True),
    )
    op.add_column(
        'stock_transfers',
        sa.Column('rejection_reason', sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        'fk_stock_transfers_cancelled_by',
        'stock_transfers', 'users',
        ['cancelled_by_user_id'], ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint(
        'fk_stock_transfers_cancelled_by',
        'stock_transfers',
        type_='foreignkey',
    )
    op.drop_column('stock_transfers', 'rejection_reason')
    op.drop_column('stock_transfers', 'cancelled_by_user_id')
    op.drop_column('stock_transfers', 'cancelled_at')