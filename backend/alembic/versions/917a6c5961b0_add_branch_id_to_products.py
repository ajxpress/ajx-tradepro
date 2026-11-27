"""Add branch_id to products

Revision ID: 917a6c5961b0
Revises: faf0e06f20be
Create Date: 2026-11-16 09:39:01.737026
"""
from alembic import op
import sqlalchemy as sa


revision = '917a6c5961b0'
down_revision = 'faf0e06f20be'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add the branch_id column
    op.add_column('products', sa.Column('branch_id', sa.UUID(), nullable=True))
    
    # 2. Add the index for quick lookups by branch
    op.create_index(op.f('ix_products_branch_id'), 'products', ['branch_id'], unique=False)
    
    # 3. Drop the old unique constraint (SKU was unique per org)
    op.drop_constraint('uq_products_org_sku', 'products', type_='unique')
    
    # 4. Create the new unique constraint (SKU is unique per branch)
    op.create_unique_constraint('uq_products_org_branch_sku', 'products', ['organization_id', 'branch_id', 'sku'])
    
    # 5. Add the foreign key to branches
    op.create_foreign_key(None, 'products', 'branches', ['branch_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint(None, 'products', type_='foreignkey')
    op.drop_constraint('uq_products_org_branch_sku', 'products', type_='unique')
    op.create_unique_constraint('uq_products_org_sku', 'products', ['organization_id', 'sku'])
    op.drop_index(op.f('ix_products_branch_id'), table_name='products')
    op.drop_column('products', 'branch_id')