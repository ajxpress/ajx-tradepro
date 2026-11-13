
"""
Initial schema: organizations, branches, users, audit_logs, business_type_features.

Revision ID: 0001_initial
Revises:
Create Date: 2026-10-29
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


# ============================================================
# ENUM DEFINITIONS
# ============================================================

business_type_enum = postgresql.ENUM(
    "WHOLESALE_RETAIL",
    "ELECTRONICS",
    "HARDWARE",
    "AGROVET",
    "SUPERMARKET",
    "GENERAL_RETAIL",
    name="business_type_enum",
    create_type=False,
)

cost_method_enum = postgresql.ENUM(
    "WEIGHTED_AVERAGE",
    "FIFO",
    name="cost_method_enum",
    create_type=False,
)

org_status_enum = postgresql.ENUM(
    "ACTIVE",
    "SUSPENDED",
    "TRIAL",
    "CANCELLED",
    name="organization_status_enum",
    create_type=False,
)

role_enum = postgresql.ENUM(
    "SUPER_ADMIN",
    "OWNER",
    "MANAGER",
    "CASHIER",
    "SALES_REP",
    "WAREHOUSE",
    "STOREKEEPER",
    "ACCOUNTANT",
    name="role_enum",
    create_type=False,
)

audit_action_enum = postgresql.ENUM(
    "LOGIN",
    "LOGOUT",
    "LOGIN_FAILED",
    "CREATE",
    "UPDATE",
    "DELETE",
    "VOID",
    "DISCOUNT",
    "PRICE_OVERRIDE",
    "STOCK_ADJUSTMENT",
    "WASTAGE",
    "REFUND",
    "SUBSCRIPTION_UNLOCK",
    "RECONCILIATION_ALERT",
    name="audit_action_enum",
    create_type=False,
)


# ============================================================
# UPGRADE
# ============================================================

def upgrade() -> None:

    bind = op.get_bind()

    # --------------------------------------------------------
    # CREATE ENUM TYPES
    # --------------------------------------------------------

    business_type_enum.create(bind, checkfirst=True)
    cost_method_enum.create(bind, checkfirst=True)
    org_status_enum.create(bind, checkfirst=True)
    role_enum.create(bind, checkfirst=True)
    audit_action_enum.create(bind, checkfirst=True)

    # --------------------------------------------------------
    # ORGANIZATIONS
    # --------------------------------------------------------

    op.create_table(
        "organizations",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),

        sa.Column("name", sa.String(200), nullable=False),

        sa.Column(
            "slug",
            sa.String(120),
            nullable=False,
            unique=True,
        ),

        sa.Column(
            "business_type",
            business_type_enum,
            nullable=False,
            server_default="GENERAL_RETAIL",
        ),

        sa.Column(
            "cost_method",
            cost_method_enum,
            nullable=False,
            server_default="WEIGHTED_AVERAGE",
        ),

        sa.Column(
            "status",
            org_status_enum,
            nullable=False,
            server_default="TRIAL",
        ),

        sa.Column(
            "default_warranty_days",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),

        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("email", sa.String(200), nullable=True),
        sa.Column("tax_pin", sa.String(40), nullable=True),

        sa.Column(
            "trial_ends_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "grace_period_ends_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_organizations_slug",
        "organizations",
        ["slug"],
    )

    # --------------------------------------------------------
    # BRANCHES
    # --------------------------------------------------------

    op.create_table(
        "branches",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),

        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "organizations.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),

        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),

        sa.Column(
            "is_warehouse",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),

        sa.Column("address", sa.String(400), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),

        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.UniqueConstraint(
            "organization_id",
            "code",
            name="uq_branches_org_code",
        ),
    )

    op.create_index(
        "ix_branches_organization_id",
        "branches",
        ["organization_id"],
    )

    # --------------------------------------------------------
    # USERS
    # --------------------------------------------------------

    op.create_table(
        "users",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),

        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "organizations.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),

        sa.Column("email", sa.String(200), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=False),

        sa.Column(
            "role",
            role_enum,
            nullable=False,
            server_default="CASHIER",
        ),

        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),

        sa.Column(
            "is_platform_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),

        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "branches.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.UniqueConstraint(
            "organization_id",
            "email",
            name="uq_users_org_email",
        ),
    )

    op.create_index(
        "ix_users_organization_id",
        "users",
        ["organization_id"],
    )

    op.create_index(
        "ix_users_email",
        "users",
        ["email"],
    )

    op.create_index(
        "ix_users_branch_id",
        "users",
        ["branch_id"],
    )

    # --------------------------------------------------------
    # AUDIT LOGS
    # --------------------------------------------------------

    op.create_table(
        "audit_logs",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),

        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "organizations.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),

        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "users.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),

        sa.Column(
            "action",
            audit_action_enum,
            nullable=False,
        ),

        sa.Column("entity_type", sa.String(80), nullable=True),
        sa.Column("entity_id", sa.String(80), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),

        sa.Column(
            "before",
            postgresql.JSONB(),
            nullable=True,
        ),

        sa.Column(
            "after",
            postgresql.JSONB(),
            nullable=True,
        ),

        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_audit_logs_organization_id",
        "audit_logs",
        ["organization_id"],
    )

    op.create_index(
        "ix_audit_logs_actor_user_id",
        "audit_logs",
        ["actor_user_id"],
    )

    # --------------------------------------------------------
    # BUSINESS TYPE FEATURES
    # --------------------------------------------------------

    op.create_table(
        "business_type_features",

        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),

        sa.Column(
            "business_type",
            business_type_enum,
            nullable=False,
        ),

        sa.Column(
            "feature_key",
            sa.String(80),
            nullable=False,
        ),

        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.UniqueConstraint(
            "business_type",
            "feature_key",
            name="uq_btf_type_key",
        ),
    )

    op.create_index(
        "ix_btf_business_type",
        "business_type_features",
        ["business_type"],
    )


    # --------------------------------------------------------
    # SEED BUSINESS TYPE FEATURES
    # --------------------------------------------------------

    features = [
        ("WHOLESALE_RETAIL", "serials", False),
        ("WHOLESALE_RETAIL", "repairs", False),
        ("WHOLESALE_RETAIL", "warranty", False),
        ("WHOLESALE_RETAIL", "expiry_batch", False),
        ("WHOLESALE_RETAIL", "price_tiers", True),
        ("WHOLESALE_RETAIL", "fractional_units", True),

        ("ELECTRONICS", "serials", True),
        ("ELECTRONICS", "repairs", True),
        ("ELECTRONICS", "warranty", True),
        ("ELECTRONICS", "expiry_batch", False),
        ("ELECTRONICS", "price_tiers", True),
        ("ELECTRONICS", "fractional_units", False),

        ("HARDWARE", "serials", False),
        ("HARDWARE", "repairs", False),
        ("HARDWARE", "warranty", True),
        ("HARDWARE", "expiry_batch", False),
        ("HARDWARE", "price_tiers", True),
        ("HARDWARE", "fractional_units", True),

        ("AGROVET", "serials", False),
        ("AGROVET", "repairs", False),
        ("AGROVET", "warranty", False),
        ("AGROVET", "expiry_batch", True),
        ("AGROVET", "price_tiers", True),
        ("AGROVET", "fractional_units", True),

        ("SUPERMARKET", "serials", False),
        ("SUPERMARKET", "repairs", False),
        ("SUPERMARKET", "warranty", False),
        ("SUPERMARKET", "expiry_batch", True),
        ("SUPERMARKET", "price_tiers", True),
        ("SUPERMARKET", "fractional_units", True),

        ("GENERAL_RETAIL", "serials", False),
        ("GENERAL_RETAIL", "repairs", False),
        ("GENERAL_RETAIL", "warranty", False),
        ("GENERAL_RETAIL", "expiry_batch", False),
        ("GENERAL_RETAIL", "price_tiers", True),
        ("GENERAL_RETAIL", "fractional_units", True),
    ]

    for bt, fk, en in features:
        bind.execute(
            sa.text("""
                INSERT INTO business_type_features
                    (id, business_type, feature_key, is_enabled)
                VALUES
                    (:id, CAST(:bt AS business_type_enum), :fk, :en)
            """),
            {
                "id": uuid.uuid4(),
                "bt": bt,
                "fk": fk,
                "en": en,
            },
        )



# ============================================================
# DOWNGRADE
# ============================================================

def downgrade() -> None:

    op.drop_table("business_type_features")
    op.drop_table("audit_logs")
    op.drop_table("users")
    op.drop_table("branches")
    op.drop_table("organizations")

    bind = op.get_bind()

    audit_action_enum.drop(bind, checkfirst=True)
    role_enum.drop(bind, checkfirst=True)
    org_status_enum.drop(bind, checkfirst=True)
    cost_method_enum.drop(bind, checkfirst=True)
    business_type_enum.drop(bind, checkfirst=True)
