"""Phase 1B retail domain — 21 tables + 12 enums.

Revision ID: 0002_retail_domain
Revises: 0001_initial
Create Date: 2025-01-01 00:00:00.000000

Notes:
- All enums are defined with create_type=False and created explicitly via
  .create(bind, checkfirst=True) to avoid the "type already exists" error
  when sqlalchemy.Enum in mapped_column tries an implicit create.
- serial_numbers.sale_item_id is a deferred FK added via op.create_foreign_key
  AFTER sale_items exists.
- inventory_movements is created last because it references serial_numbers.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_retail_domain"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ---------------------------------------------------------------------------
# ENUM definitions (create_type=False — created manually in upgrade())
# ---------------------------------------------------------------------------
unit_of_measure_enum = postgresql.ENUM(
    "PCS", "KG", "G", "L", "ML", "M", "CM", "BOX",
    name="unit_of_measure_enum",
    create_type=False,
)
movement_type_enum = postgresql.ENUM(
    "OPENING_STOCK", "GRN", "SALE", "RETURN_IN", "RETURN_OUT",
    "WASTAGE", "ADJUSTMENT", "TRANSFER_OUT", "TRANSFER_IN",
    "REPAIR_CONSUME", "STOCK_COUNT",
    name="movement_type_enum",
    create_type=False,
)
order_status_enum = postgresql.ENUM(
    "DRAFT", "PENDING_PAYMENT", "PAID", "PARTIALLY_PAID",
    "CANCELLED", "REFUNDED", "PARTIALLY_REFUNDED",
    name="order_status_enum",
    create_type=False,
)
payment_method_enum = postgresql.ENUM(
    "CASH", "MPESA", "CARD", "BANK_TRANSFER", "STORE_CREDIT", "ON_ACCOUNT",
    name="payment_method_enum",
    create_type=False,
)
payment_status_enum = postgresql.ENUM(
    "INITIATED", "PENDING", "CONFIRMED", "FAILED", "REVERSED",
    name="payment_status_enum",
    create_type=False,
)
serial_status_enum = postgresql.ENUM(
    "IN_STOCK", "SOLD", "RETURNED", "IN_REPAIR", "WRITTEN_OFF", "RESERVED",
    name="serial_status_enum",
    create_type=False,
)
repair_status_enum = postgresql.ENUM(
    "RECEIVED", "DIAGNOSING", "AWAITING_PARTS", "IN_PROGRESS",
    "READY", "DELIVERED", "CANCELLED", "UNREPAIRABLE",
    name="repair_status_enum",
    create_type=False,
)
return_status_enum = postgresql.ENUM(
    "REQUESTED", "APPROVED", "REJECTED", "COMPLETED",
    name="return_status_enum",
    create_type=False,
)
restock_action_enum = postgresql.ENUM(
    "RESTOCK", "QUARANTINE", "WRITE_OFF", "REPAIR",
    name="restock_action_enum",
    create_type=False,
)
wastage_reason_enum = postgresql.ENUM(
    "DAMAGED", "EXPIRED", "THEFT", "OBSOLETE", "OTHER",
    name="wastage_reason_enum",
    create_type=False,
)
transfer_status_enum = postgresql.ENUM(
    "PENDING", "IN_TRANSIT", "RECEIVED", "CANCELLED",
    name="transfer_status_enum",
    create_type=False,
)
purchase_status_enum = postgresql.ENUM(
    "DRAFT", "RECEIVED", "CANCELLED",
    name="purchase_status_enum",
    create_type=False,
)

ALL_ENUMS = [
    unit_of_measure_enum,
    movement_type_enum,
    order_status_enum,
    payment_method_enum,
    payment_status_enum,
    serial_status_enum,
    repair_status_enum,
    return_status_enum,
    restock_action_enum,
    wastage_reason_enum,
    transfer_status_enum,
    purchase_status_enum,
]


# ---------------------------------------------------------------------------
# Reusable column helpers
# ---------------------------------------------------------------------------
def tenant_cols():
    """Standard id + tenant + timestamps used by every tenant-scoped table."""
    return [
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
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


# ---------------------------------------------------------------------------
# upgrade()
# ---------------------------------------------------------------------------
def upgrade() -> None:
    bind = op.get_bind()

    # 1) Create all enums (idempotent)
    for e in ALL_ENUMS:
        e.create(bind, checkfirst=True)

    # -----------------------------------------------------------------------
    # Table 1: product_categories (self-FK)
    # -----------------------------------------------------------------------
    op.create_table(
        "product_categories",
        *tenant_cols(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_product_categories_org_parent",
        "product_categories",
        ["organization_id", "parent_id"],
    )

    # -----------------------------------------------------------------------
    # Table 2: products
    # -----------------------------------------------------------------------
    op.create_table(
        "products",
        *tenant_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sku", sa.String(80), nullable=False),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("brand", sa.String(120), nullable=True),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "base_unit",
            unit_of_measure_enum,
            nullable=False,
            server_default="PCS",
        ),
        sa.Column("quantity_precision", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("buying_unit_name", sa.String(60), nullable=True),
        sa.Column(
            "units_per_buying_unit",
            sa.Numeric(18, 6),
            nullable=False,
            server_default="1",
        ),
        sa.Column(
            "buying_cost_per_unit",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("is_serialized", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("warranty_period_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("tax_rate", sa.Numeric(6, 4), nullable=False, server_default="0"),
        sa.Column("reorder_level", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column(
            "stock_quantity_base_units",
            sa.Numeric(18, 6),
            nullable=False,
            server_default="0",
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
    )
    op.create_index("ix_products_org_category", "products", ["organization_id", "category_id"])
    op.create_index("ix_products_org_active", "products", ["organization_id", "is_active"])

    # -----------------------------------------------------------------------
    # Table 3: product_price_tiers
    # -----------------------------------------------------------------------
    op.create_table(
        "product_price_tiers",
        *tenant_cols(),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("tier_name", sa.String(60), nullable=False),
        sa.Column("base_unit_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("price", sa.Numeric(18, 2), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.UniqueConstraint("product_id", "tier_name", name="uq_price_tiers_product_name"),
    )

    # -----------------------------------------------------------------------
    # Table 4: product_barcodes
    # -----------------------------------------------------------------------
    op.create_table(
        "product_barcodes",
        *tenant_cols(),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("barcode", sa.String(120), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.UniqueConstraint("organization_id", "barcode", name="uq_barcodes_org_code"),
    )

    # -----------------------------------------------------------------------
    # Table 5: suppliers
    # -----------------------------------------------------------------------
    op.create_table(
        "suppliers",
        *tenant_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("contact_person", sa.String(120), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("email", sa.String(200), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("tax_pin", sa.String(40), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    # -----------------------------------------------------------------------
    # Table 6: purchases
    # -----------------------------------------------------------------------
    op.create_table(
        "purchases",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("purchase_number", sa.String(40), nullable=False, index=True),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            purchase_status_enum,
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("amount_paid", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column(
            "received_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Table 7: purchase_items
    # -----------------------------------------------------------------------
    op.create_table(
        "purchase_items",
        *tenant_cols(),
        sa.Column(
            "purchase_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchases.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("buying_unit_name", sa.String(60), nullable=True),
        sa.Column("units_per_buying_unit", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_buying_units", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_cost_per_buying_unit", sa.Numeric(18, 2), nullable=False),
        sa.Column("base_units_received", sa.Numeric(18, 6), nullable=False),
        sa.Column("cost_per_base_unit", sa.Numeric(18, 6), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
    )

    # -----------------------------------------------------------------------
    # Table 8: customers
    # -----------------------------------------------------------------------
    op.create_table(
        "customers",
        *tenant_cols(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(40), nullable=True, index=True),
        sa.Column("email", sa.String(200), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("tax_pin", sa.String(40), nullable=True),
        sa.Column("is_business", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("credit_limit", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column(
            "store_credit_balance",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    # -----------------------------------------------------------------------
    # Table 9: serial_numbers (sale_item_id deferred)
    # -----------------------------------------------------------------------
    op.create_table(
        "serial_numbers",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("serial_number", sa.String(120), nullable=False),
        sa.Column("imei_2", sa.String(120), nullable=True),
        sa.Column(
            "status",
            serial_status_enum,
            nullable=False,
            server_default="IN_STOCK",
            index=True,
        ),
        sa.Column(
            "purchase_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # sale_item_id added later via op.create_foreign_key (deferred)
        sa.Column(
            "sale_item_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
            index=True,
        ),
        sa.Column("cost_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("warranty_start_date", sa.Date(), nullable=True),
        sa.Column("warranty_end_date", sa.Date(), nullable=True),
        sa.UniqueConstraint("organization_id", "serial_number", name="uq_serial_org_number"),
    )

    # -----------------------------------------------------------------------
    # Table 10: orders
    # -----------------------------------------------------------------------
    op.create_table(
        "orders",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "cashier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "sales_rep_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cart_session_id", sa.String(80), nullable=True, index=True),
        sa.Column("order_code", sa.String(40), nullable=True, index=True),
        sa.Column(
            "status",
            order_status_enum,
            nullable=False,
            server_default="DRAFT",
            index=True,
        ),
        sa.Column(
            "cost_method_used",
            sa.String(40),
            nullable=False,
            server_default="WEIGHTED_AVERAGE",
        ),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("discount_total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("tax_total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total_cogs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("gross_profit", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("payment_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancelled_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cancelled_reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Table 11: sale_items
    # -----------------------------------------------------------------------
    op.create_table(
        "sale_items",
        *tenant_cols(),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "tier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_price_tiers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tier_name_snapshot", sa.String(60), nullable=False),
        sa.Column("base_unit_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_sold", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "cost_per_base_unit_snapshot",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column("line_cogs", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_profit", sa.Numeric(18, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("tax_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("warranty_start_date", sa.Date(), nullable=True),
        sa.Column("warranty_end_date", sa.Date(), nullable=True),
        sa.Column("warranty_terms", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Deferred FK: serial_numbers.sale_item_id -> sale_items.id
    # -----------------------------------------------------------------------
    op.create_foreign_key(
        "fk_serial_numbers_sale_item",
        "serial_numbers",
        "sale_items",
        ["sale_item_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # -----------------------------------------------------------------------
    # Table 12: payments
    # -----------------------------------------------------------------------
    op.create_table(
        "payments",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("method", payment_method_enum, nullable=False),
        sa.Column("status", payment_status_enum, nullable=False, server_default="INITIATED"),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("change_given", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("payment_reference", sa.String(120), nullable=True, index=True),
        sa.Column("payment_method_detail", sa.String(120), nullable=True),
        sa.Column("idempotency_key", sa.String(120), nullable=True, index=True),
        sa.Column("provider_payload", postgresql.JSONB(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_payments_org_idem"
        ),
    )

    # -----------------------------------------------------------------------
    # Table 13: payment_allocations
    # -----------------------------------------------------------------------
    op.create_table(
        "payment_allocations",
        *tenant_cols(),
        sa.Column(
            "payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payments.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("amount_allocated", sa.Numeric(18, 2), nullable=False),
    )

    # -----------------------------------------------------------------------
    # Table 14: repairs
    # -----------------------------------------------------------------------
    op.create_table(
        "repairs",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("repair_number", sa.String(40), nullable=False, index=True),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reported_issue", sa.Text(), nullable=False),
        sa.Column("diagnosis", sa.Text(), nullable=True),
        sa.Column(
            "status",
            repair_status_enum,
            nullable=False,
            server_default="RECEIVED",
            index=True,
        ),
        sa.Column(
            "is_under_warranty",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "assigned_to_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("promised_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("labor_cost", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("parts_cost", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("total_cost", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("amount_paid", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Table 15: repair_parts
    # -----------------------------------------------------------------------
    op.create_table(
        "repair_parts",
        *tenant_cols(),
        sa.Column(
            "repair_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repairs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 6), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 2), nullable=False),
    )

    # -----------------------------------------------------------------------
    # Table 16: returns
    # -----------------------------------------------------------------------
    op.create_table(
        "returns",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("return_number", sa.String(40), nullable=False, index=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status",
            return_status_enum,
            nullable=False,
            server_default="REQUESTED",
            index=True,
        ),
        sa.Column("refund_method", payment_method_enum, nullable=True),
        sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column(
            "processed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # -----------------------------------------------------------------------
    # Table 17: return_items
    # -----------------------------------------------------------------------
    op.create_table(
        "return_items",
        *tenant_cols(),
        sa.Column(
            "return_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("returns.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "sale_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sale_items.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("quantity_returned", sa.Numeric(18, 6), nullable=False),
        sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "restock_action",
            restock_action_enum,
            nullable=False,
            server_default="RESTOCK",
        ),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # -----------------------------------------------------------------------
    # Table 18: wastage_logs
    # -----------------------------------------------------------------------
    op.create_table(
        "wastage_logs",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("base_unit_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column(
            "cost_per_base_unit_snapshot",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column("financial_loss", sa.Numeric(18, 2), nullable=False),
        sa.Column("reason_category", wastage_reason_enum, nullable=False, index=True),
        sa.Column("reason_note", sa.Text(), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approval_status",
            sa.String(40),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # -----------------------------------------------------------------------
    # Table 19: stock_transfers
    # -----------------------------------------------------------------------
    op.create_table(
        "stock_transfers",
        *tenant_cols(),
        sa.Column(
            "from_branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "to_branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("transfer_number", sa.String(40), nullable=False, index=True),
        sa.Column(
            "status",
            transfer_status_enum,
            nullable=False,
            server_default="PENDING",
            index=True,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "received_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Table 20: stock_transfer_items
    # -----------------------------------------------------------------------
    op.create_table(
        "stock_transfer_items",
        *tenant_cols(),
        sa.Column(
            "transfer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stock_transfers.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("base_unit_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # -----------------------------------------------------------------------
    # Table 21: stock_counts
    # -----------------------------------------------------------------------
    op.create_table(
        "stock_counts",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("count_number", sa.String(40), nullable=False, index=True),
        sa.Column(
            "status",
            sa.String(40),
            nullable=False,
            server_default="OPEN",
            index=True,
        ),
        sa.Column(
            "started_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    # -----------------------------------------------------------------------
    # Table 22: stock_count_lines
    # -----------------------------------------------------------------------
    op.create_table(
        "stock_count_lines",
        *tenant_cols(),
        sa.Column(
            "stock_count_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("stock_counts.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("expected_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("counted_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("variance_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("variance_value", sa.Numeric(18, 2), nullable=False),
    )

    # -----------------------------------------------------------------------
    # Table 23: accounting_periods
    # -----------------------------------------------------------------------
    op.create_table(
        "accounting_periods",
        *tenant_cols(),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "is_closed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            index=True,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "closed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.UniqueConstraint("organization_id", "name", name="uq_accounting_periods_org_name"),
    )

    # -----------------------------------------------------------------------
    # Table 24: inventory_valuations
    # -----------------------------------------------------------------------
    op.create_table(
        "inventory_valuations",
        *tenant_cols(),
        sa.Column(
            "accounting_period_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("accounting_periods.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("opening_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("opening_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("purchases_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("purchases_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("cogs_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("cogs_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("closing_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("closing_value", sa.Numeric(18, 2), nullable=False),
        sa.UniqueConstraint(
            "accounting_period_id",
            "branch_id",
            "product_id",
            name="uq_inventory_valuation_period_branch_product",
        ),
    )

    # -----------------------------------------------------------------------
    # Table 25: inventory_movements (created last — references serials)
    # -----------------------------------------------------------------------
    op.create_table(
        "inventory_movements",
        *tenant_cols(),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("movement_type", movement_type_enum, nullable=False, index=True),
        sa.Column("base_qty_change", sa.Numeric(18, 6), nullable=False),
        sa.Column(
            "cost_per_base_unit_at_event",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column("reference_type", sa.String(60), nullable=True),
        sa.Column(
            "reference_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "serial_number_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("serial_numbers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("extra", postgresql.JSONB(), nullable=True),
    )
    op.create_index(
        "ix_movements_org_branch_product_created",
        "inventory_movements",
        ["organization_id", "branch_id", "product_id", "created_at"],
    )

# ---------------------------------------------------------------------------
# downgrade()
# ---------------------------------------------------------------------------
def downgrade() -> None:
    bind = op.get_bind()

    # Drop tables in exact reverse-FK-safe order.
    # Note: drop indexes explicitly is unnecessary — dropping the table drops
    # its indexes. We only need to drop indexes we created with custom names
    # on tables we do NOT drop, but we drop every table, so nothing extra.

    op.drop_table("inventory_movements")
    op.drop_table("inventory_valuations")
    op.drop_table("accounting_periods")
    op.drop_table("stock_count_lines")
    op.drop_table("stock_counts")
    op.drop_table("stock_transfer_items")
    op.drop_table("stock_transfers")
    op.drop_table("wastage_logs")
    op.drop_table("return_items")
    op.drop_table("returns")
    op.drop_table("repair_parts")
    op.drop_table("repairs")
    op.drop_table("payment_allocations")
    op.drop_table("payments")

    # Deferred FK must be dropped BEFORE serial_numbers or sale_items.
    op.drop_constraint(
        "fk_serial_numbers_sale_item",
        "serial_numbers",
        type_="foreignkey",
    )

    op.drop_table("sale_items")
    op.drop_table("orders")
    op.drop_table("serial_numbers")
    op.drop_table("customers")
    op.drop_table("purchase_items")
    op.drop_table("purchases")
    op.drop_table("suppliers")
    op.drop_table("product_barcodes")
    op.drop_table("product_price_tiers")
    op.drop_table("products")
    op.drop_table("product_categories")

    # Drop enums (reverse order of creation is not required but is tidy).
    for e in reversed(ALL_ENUMS):
        e.drop(bind, checkfirst=True)