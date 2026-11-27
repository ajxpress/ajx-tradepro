"""Add impersonation sessions

Revision ID: 21834d58eef3
Revises: 0595bcbae50b
Create Date: 2026-11-14 12:11:18.320711
"""
from alembic import op
import sqlalchemy as sa


revision = '21834d58eef3'
down_revision = '0595bcbae50b'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'impersonation_sessions',
        sa.Column('platform_admin_id', sa.UUID(), nullable=False),
        sa.Column('target_user_id', sa.UUID(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('duration_hours', sa.Integer(), nullable=True),
        sa.Column('until_ended', sa.Boolean(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('declined_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decline_reason', sa.Text(), nullable=True),
        sa.Column('ended_by', sa.String(length=20), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['platform_admin_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_impersonation_sessions_organization_id'),
        'impersonation_sessions', ['organization_id'], unique=False,
    )
    op.create_index(
        op.f('ix_impersonation_sessions_platform_admin_id'),
        'impersonation_sessions', ['platform_admin_id'], unique=False,
    )
    op.create_index(
        op.f('ix_impersonation_sessions_status'),
        'impersonation_sessions', ['status'], unique=False,
    )
    op.create_index(
        op.f('ix_impersonation_sessions_target_user_id'),
        'impersonation_sessions', ['target_user_id'], unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_impersonation_sessions_target_user_id'), table_name='impersonation_sessions')
    op.drop_index(op.f('ix_impersonation_sessions_status'), table_name='impersonation_sessions')
    op.drop_index(op.f('ix_impersonation_sessions_platform_admin_id'), table_name='impersonation_sessions')
    op.drop_index(op.f('ix_impersonation_sessions_organization_id'), table_name='impersonation_sessions')
    op.drop_table('impersonation_sessions')