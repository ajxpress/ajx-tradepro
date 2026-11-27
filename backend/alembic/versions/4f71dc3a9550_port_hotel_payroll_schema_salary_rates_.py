"""Port hotel payroll schema (salary rates, calc snapshots)

Revision ID: 4f71dc3a9550
Revises: 56681557ac44
Create Date: 2026-11-14 07:00:28.795479
"""
from alembic import op
import sqlalchemy as sa


revision = '4f71dc3a9550'
down_revision = '56681557ac44'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. New salary history table
    op.create_table(
        'employee_salary_rates',
        sa.Column('employee_id', sa.UUID(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column('payment_frequency', sa.String(length=10), nullable=False),
        sa.Column('effective_from', sa.Date(), nullable=False),
        sa.Column('reason', sa.String(length=300), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('employee_id', 'effective_from', name='uq_salary_rate_effective_date'),
    )
    op.create_index(
        op.f('ix_employee_salary_rates_organization_id'),
        'employee_salary_rates',
        ['organization_id'],
        unique=False,
    )

    # 2. Extend employees — server_default is required for existing rows
    op.add_column(
        'employees',
        sa.Column('payment_frequency', sa.String(length=10), nullable=False, server_default='MONTHLY'),
    )
    op.add_column(
        'employees',
        sa.Column('monthly_day_basis', sa.Integer(), nullable=False, server_default='30'),
    )
    op.alter_column('employees', 'payment_frequency', server_default=None)
    op.alter_column('employees', 'monthly_day_basis', server_default=None)

    # 3. Extend payroll_items — server_default required for existing rows
    op.add_column('payroll_items', sa.Column('rate_snapshot', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'))
    op.add_column('payroll_items', sa.Column('eligible_days', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('payroll_items', sa.Column('contractual_salary', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'))
    op.add_column('payroll_items', sa.Column('amount_paid', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'))
    op.add_column('payroll_items', sa.Column('requires_review', sa.Integer(), nullable=False, server_default='0'))

    op.alter_column('payroll_items', 'rate_snapshot', server_default=None)
    op.alter_column('payroll_items', 'eligible_days', server_default=None)
    op.alter_column('payroll_items', 'contractual_salary', server_default=None)
    op.alter_column('payroll_items', 'amount_paid', server_default=None)
    op.alter_column('payroll_items', 'requires_review', server_default=None)

    # 4. Backfill contractual_salary from the old base_amount, then drop base_amount
    op.execute(
        "UPDATE payroll_items SET contractual_salary = base_amount WHERE base_amount IS NOT NULL"
    )
    op.drop_column('payroll_items', 'base_amount')

    # 5. Add the new unique constraint on payroll_items
    op.create_unique_constraint(
        'uq_payroll_item_employee_period',
        'payroll_items',
        ['payroll_run_id', 'employee_id'],
    )


def downgrade() -> None:
    op.drop_constraint('uq_payroll_item_employee_period', 'payroll_items', type_='unique')

    op.add_column(
        'payroll_items',
        sa.Column('base_amount', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'),
    )
    op.alter_column('payroll_items', 'base_amount', server_default=None)

    op.drop_column('payroll_items', 'requires_review')
    op.drop_column('payroll_items', 'amount_paid')
    op.drop_column('payroll_items', 'contractual_salary')
    op.drop_column('payroll_items', 'eligible_days')
    op.drop_column('payroll_items', 'rate_snapshot')

    op.drop_column('employees', 'monthly_day_basis')
    op.drop_column('employees', 'payment_frequency')

    op.drop_index(op.f('ix_employee_salary_rates_organization_id'), table_name='employee_salary_rates')
    op.drop_table('employee_salary_rates')