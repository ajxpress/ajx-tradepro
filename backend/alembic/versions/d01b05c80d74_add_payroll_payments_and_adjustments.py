"""Add payroll payments and adjustments

Revision ID: d01b05c80d74
Revises: 4f71dc3a9550
Create Date: 2026-11-14 08:37:38.411233
"""
from alembic import op
import sqlalchemy as sa


revision = 'd01b05c80d74'
down_revision = '4f71dc3a9550'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend payroll_status_enum with new values
    op.execute("ALTER TYPE payroll_status_enum ADD VALUE IF NOT EXISTS 'REVIEWED'")
    op.execute("ALTER TYPE payroll_status_enum ADD VALUE IF NOT EXISTS 'PARTIALLY_PAID'")

    # 2. New PayrollAdjustment table
    op.create_table(
        'payroll_adjustments',
        sa.Column('payroll_item_id', sa.UUID(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('idempotency_key', sa.String(length=100), nullable=False),
        sa.Column('created_by_id', sa.UUID(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.CheckConstraint('amount <> 0', name='ck_payroll_adjustment_nonzero'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['payroll_item_id'], ['payroll_items.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', 'idempotency_key', name='uq_payroll_adjustment_idempotency'),
    )
    op.create_index(
        op.f('ix_payroll_adjustments_organization_id'),
        'payroll_adjustments',
        ['organization_id'],
        unique=False,
    )

    # 3. New PayrollPayment table
    op.create_table(
        'payroll_payments',
        sa.Column('payroll_item_id', sa.UUID(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('payment_date', sa.Date(), nullable=False),
        sa.Column('payment_method', sa.String(length=20), nullable=False),
        sa.Column('reference', sa.String(length=100), nullable=True),
        sa.Column('idempotency_key', sa.String(length=100), nullable=False),
        sa.Column('recorded_by_id', sa.UUID(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.CheckConstraint('amount > 0', name='ck_payroll_payment_positive'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['payroll_item_id'], ['payroll_items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', 'idempotency_key', name='uq_payroll_payment_idempotency'),
    )
    op.create_index(
        op.f('ix_payroll_payments_organization_id'),
        'payroll_payments',
        ['organization_id'],
        unique=False,
    )

    # 4. Add deduction_amount to attendance
    op.add_column(
        'attendance',
        sa.Column('deduction_amount', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'),
    )
    op.alter_column('attendance', 'deduction_amount', server_default=None)

    # 5. Add absent_days to payroll_items
    op.add_column(
        'payroll_items',
        sa.Column('absent_days', sa.Integer(), nullable=False, server_default='0'),
    )
    op.alter_column('payroll_items', 'absent_days', server_default=None)

    # 6. Add review/approval audit fields to payroll_runs
    op.add_column('payroll_runs', sa.Column('reviewed_by_id', sa.UUID(), nullable=True))
    op.add_column('payroll_runs', sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('payroll_runs', sa.Column('approved_by_id', sa.UUID(), nullable=True))
    op.add_column('payroll_runs', sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        'fk_payroll_runs_reviewed_by', 'payroll_runs', 'users',
        ['reviewed_by_id'], ['id'], ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_payroll_runs_approved_by', 'payroll_runs', 'users',
        ['approved_by_id'], ['id'], ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint('fk_payroll_runs_approved_by', 'payroll_runs', type_='foreignkey')
    op.drop_constraint('fk_payroll_runs_reviewed_by', 'payroll_runs', type_='foreignkey')
    op.drop_column('payroll_runs', 'approved_at')
    op.drop_column('payroll_runs', 'approved_by_id')
    op.drop_column('payroll_runs', 'reviewed_at')
    op.drop_column('payroll_runs', 'reviewed_by_id')

    op.drop_column('payroll_items', 'absent_days')
    op.drop_column('attendance', 'deduction_amount')

    op.drop_index(op.f('ix_payroll_payments_organization_id'), table_name='payroll_payments')
    op.drop_table('payroll_payments')

    op.drop_index(op.f('ix_payroll_adjustments_organization_id'), table_name='payroll_adjustments')
    op.drop_table('payroll_adjustments')

    # Note: enum values cannot be easily removed in Postgres; skipped