"""POS retail/wholesale pricing, quantity breaks, and discount snapshots.

Revision ID: 0009_pos_pricing_discounts
Revises: 0008_mpesa_transactions
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_pos_pricing_discounts"
down_revision: Union[str, None] = "0008_mpesa_transactions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE order_status_enum ADD VALUE IF NOT EXISTS 'PENDING_APPROVAL'")

    op.add_column(
        "products",
        sa.Column("minimum_wholesale_quantity", sa.Numeric(18, 6), nullable=True),
    )
    op.add_column(
        "product_price_tiers",
        sa.Column("wholesale_price", sa.Numeric(18, 2), nullable=True),
    )
    op.execute("UPDATE product_price_tiers SET wholesale_price = price WHERE wholesale_price IS NULL")

    op.add_column(
        "orders",
        sa.Column(
            "discount_approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("orders", sa.Column("discount_approved_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "sale_items",
        sa.Column("price_type_snapshot", sa.String(12), nullable=True),
    )
    op.add_column(
        "sale_items",
        sa.Column("original_unit_price", sa.Numeric(18, 2), nullable=True),
    )
    op.add_column(
        "sale_items",
        sa.Column("final_unit_price", sa.Numeric(18, 6), nullable=True),
    )
    op.execute(
        "UPDATE sale_items SET price_type_snapshot = 'RETAIL', "
        "original_unit_price = unit_price, final_unit_price = unit_price"
    )
    op.execute("UPDATE orders SET gross_profit = subtotal - discount_total - total_cogs")
    op.alter_column("sale_items", "price_type_snapshot", nullable=False)
    op.alter_column("sale_items", "original_unit_price", nullable=False)
    op.alter_column("sale_items", "final_unit_price", nullable=False)

    op.create_table(
        "product_quantity_price_tiers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column(
            "price_tier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_price_tiers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("price_type", sa.String(12), nullable=False),
        sa.Column("minimum_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.CheckConstraint("price_type IN ('RETAIL', 'WHOLESALE')", name="ck_quantity_price_type"),
        sa.CheckConstraint("minimum_quantity > 0", name="ck_quantity_price_minimum_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_quantity_price_nonnegative"),
        sa.UniqueConstraint(
            "price_tier_id", "price_type", "minimum_quantity",
            name="uq_product_quantity_price_tier_threshold",
        ),
    )
    op.create_index(
        "ix_product_quantity_price_tiers_price_tier_id",
        "product_quantity_price_tiers",
        ["price_tier_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_product_quantity_price_tiers_price_tier_id", table_name="product_quantity_price_tiers")
    op.drop_table("product_quantity_price_tiers")
    op.drop_column("sale_items", "final_unit_price")
    op.drop_column("sale_items", "original_unit_price")
    op.drop_column("sale_items", "price_type_snapshot")
    op.drop_column("orders", "discount_approved_at")
    op.drop_column("orders", "discount_approved_by_user_id")
    op.drop_column("product_price_tiers", "wholesale_price")
    op.drop_column("products", "minimum_wholesale_quantity")