"""add session payment channels

Revision ID: fa9ef4832a20
Revises: f606f948f667
Create Date: 2026-11-25 15:21:31.778308
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'fa9ef4832a20'
down_revision = 'f606f948f667'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ---------------------------------------------------------------
    # 1. New table: session_payment_channels
    # ---------------------------------------------------------------
    op.create_table(
        'session_payment_channels',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('organization_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('method', sa.String(length=40), nullable=False),
        sa.Column('detail_key', sa.String(length=80), nullable=False, server_default=''),
        sa.Column('detail', sa.String(length=200), nullable=True),
        sa.Column('opening_balance', sa.Numeric(precision=18, scale=2), nullable=False, server_default='0'),
        sa.Column('expected_balance', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('actual_balance', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('variance', sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('computed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['session_id'], ['daily_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'session_id', 'method', 'detail_key',
            name='uq_session_payment_channel_session_method_detail',
        ),
    )
    op.create_index(
        op.f('ix_session_payment_channels_method'),
        'session_payment_channels', ['method'], unique=False,
    )
    op.create_index(
        op.f('ix_session_payment_channels_organization_id'),
        'session_payment_channels', ['organization_id'], unique=False,
    )
    op.create_index(
        op.f('ix_session_payment_channels_session_id'),
        'session_payment_channels', ['session_id'], unique=False,
    )

    # ---------------------------------------------------------------
    # 2. New columns on daily_sessions
    # ---------------------------------------------------------------
    op.add_column(
        'daily_sessions',
        sa.Column('auto_closed_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        'daily_sessions',
        sa.Column('resumed_count', sa.Integer(), server_default='0', nullable=False),
    )

    # ---------------------------------------------------------------
    # 3. Backfill existing sessions with a CASH channel row
    # ---------------------------------------------------------------
    op.execute(
        """
        INSERT INTO session_payment_channels
            (id, organization_id, session_id, method, detail_key, detail,
             opening_balance, expected_balance, actual_balance, variance,
             closed_at, created_at, updated_at)
        SELECT
            gen_random_uuid(),
            ds.organization_id,
            ds.id,
            'CASH',
            '',
            NULL,
            ds.opening_cash,
            ds.expected_cash,
            ds.actual_cash,
            ds.variance,
            ds.closed_at,
            NOW(),
            NOW()
        FROM daily_sessions ds
        WHERE NOT EXISTS (
            SELECT 1 FROM session_payment_channels spc
            WHERE spc.session_id = ds.id AND spc.method = 'CASH'
        );
        """
    )


def downgrade() -> None:
    op.drop_index(
        op.f('ix_session_payment_channels_session_id'),
        table_name='session_payment_channels',
    )
    op.drop_index(
        op.f('ix_session_payment_channels_organization_id'),
        table_name='session_payment_channels',
    )
    op.drop_index(
        op.f('ix_session_payment_channels_method'),
        table_name='session_payment_channels',
    )
    op.drop_table('session_payment_channels')
    op.drop_column('daily_sessions', 'resumed_count')
    op.drop_column('daily_sessions', 'auto_closed_at')