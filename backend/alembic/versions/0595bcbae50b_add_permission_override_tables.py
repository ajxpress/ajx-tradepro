"""Add permission override tables

Revision ID: 0595bcbae50b
Revises: d01b05c80d74
Create Date: 2026-11-14 09:45:27.859073
"""
from alembic import op
import sqlalchemy as sa


revision = '0595bcbae50b'
down_revision = 'd01b05c80d74'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Org-wide role override table
    op.create_table(
        'organization_role_permissions',
        sa.Column('role', sa.String(length=40), nullable=False),
        sa.Column('permission', sa.String(length=80), nullable=False),
        sa.Column('allowed', sa.Boolean(), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organization_id', 'role', 'permission', name='uq_org_role_permission_key'),
    )
    op.create_index(
        op.f('ix_organization_role_permissions_organization_id'),
        'organization_role_permissions', ['organization_id'], unique=False,
    )
    op.create_index(
        op.f('ix_organization_role_permissions_permission'),
        'organization_role_permissions', ['permission'], unique=False,
    )
    op.create_index(
        op.f('ix_organization_role_permissions_role'),
        'organization_role_permissions', ['role'], unique=False,
    )

    # Per-user override table
    op.create_table(
        'user_permissions',
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('permission', sa.String(length=80), nullable=False),
        sa.Column('allowed', sa.Boolean(), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'permission', name='uq_user_permission_key'),
    )
    op.create_index(
        op.f('ix_user_permissions_organization_id'),
        'user_permissions', ['organization_id'], unique=False,
    )
    op.create_index(
        op.f('ix_user_permissions_permission'),
        'user_permissions', ['permission'], unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_user_permissions_permission'), table_name='user_permissions')
    op.drop_index(op.f('ix_user_permissions_organization_id'), table_name='user_permissions')
    op.drop_table('user_permissions')

    op.drop_index(op.f('ix_organization_role_permissions_role'), table_name='organization_role_permissions')
    op.drop_index(op.f('ix_organization_role_permissions_permission'), table_name='organization_role_permissions')
    op.drop_index(op.f('ix_organization_role_permissions_organization_id'), table_name='organization_role_permissions')
    op.drop_table('organization_role_permissions')