"""Central permission catalog and resolution logic.

Resolution order (highest wins):
1. UserPermission (per-user override)
2. OrganizationRolePermission (org role override)
3. ROLE_PERMISSIONS (system default)
"""

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.enums import Role
from app.models.permissions import OrganizationRolePermission, UserPermission
from app.models.user import User


# ============================================================
# Catalog — keep in sync with frontend labels
# ============================================================
PERMISSION_KEYS = {
    # POS / Sales
    "create_order", "edit_order", "cancel_order",
    "apply_discount", "approve_discount",
    "take_payment", "refund_payment", "view_sales",
    # Inventory
    "view_inventory", "manage_inventory", "adjust_stock",
    "view_wastage", "manage_wastage",
    # Purchases / Suppliers
    "manage_purchases", "manage_suppliers", "view_supplier_payables",
    # Customers / Credit
    "manage_customers", "issue_credit", "view_credit_balances",
    # Repairs
    "view_repairs", "manage_repairs",
    # Financial
    "view_dashboard", "view_reports", "view_financial_reports",
    "manage_expenses", "view_audit_logs",
    # Staff / HR
    "manage_staff", "view_staff_attendance", "manage_attendance",
    "view_staff_payroll", "manage_staff_payroll",
    # Settings / Platform
    "manage_settings", "manage_branches", "manage_subscription",
    # Transfers
    "manage_transfers", "approve_transfers",
    # M-Pesa
    "manage_mpesa_settings", "view_mpesa_transactions",
    # Branch Payment Channels (Phase 2)
    "view_payment_channels", "manage_payment_channels",
}


# ============================================================
# System role defaults — the factory settings
# ============================================================
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "OWNER": {
        # Everything except platform-level controls
        *PERMISSION_KEYS,
        # Owners get platform-adjacent management of their own org
        "manage_branches", "manage_subscription",
    },
    "MANAGER": {
        "create_order", "edit_order", "cancel_order",
        "apply_discount", "approve_discount",
        "take_payment", "refund_payment", "view_sales",
        "view_inventory", "manage_inventory", "adjust_stock",
        "view_wastage", "manage_wastage",
        "manage_purchases", "manage_suppliers", "view_supplier_payables",
        "manage_customers", "issue_credit", "view_credit_balances",
        "view_repairs", "manage_repairs",
        "view_dashboard", "view_reports", "view_financial_reports",
        "manage_expenses", "view_audit_logs",
        "manage_staff", "view_staff_attendance", "manage_attendance",
        "view_staff_payroll", "manage_staff_payroll",
        "manage_transfers", "approve_transfers",
        "view_mpesa_transactions",
        "manage_settings",
        # Branch Payment Channels — managers can configure their own branch's channels
        "view_payment_channels", "manage_payment_channels",
    },
    "CASHIER": {
        "create_order", "edit_order",
        "apply_discount",        # limited by discount policy thresholds
        "take_payment",
        "view_sales",
        "view_dashboard",
        "view_inventory",
        "manage_customers",
        "view_wastage",
        "view_mpesa_transactions",
        # Payment channels — read-only, so POS can display the right labels
        "view_payment_channels",
    },
    "SALES_REP": {
        "create_order", "edit_order",
        "apply_discount",
        "take_payment",
        "view_sales", "view_reports", "view_dashboard",
        "view_inventory",
        "manage_customers",
        "view_mpesa_transactions",
        "view_payment_channels",
    },
    "WAREHOUSE": {
        "view_inventory", "manage_inventory", "adjust_stock",
        "view_wastage", "manage_wastage",
        "manage_purchases", "view_supplier_payables",
        "view_repairs",
        "manage_transfers",
        "view_dashboard",
    },
    "STOREKEEPER": {
        "view_inventory", "manage_inventory", "adjust_stock",
        "view_wastage", "manage_wastage",
        "manage_purchases",
        "manage_transfers",
        "view_dashboard",
    },
    "ACCOUNTANT": {
        "view_sales", "view_reports", "view_financial_reports",
        "view_dashboard",
        "view_inventory",
        "manage_expenses",
        "view_supplier_payables",
        "view_credit_balances",
        "view_staff_payroll",
        "view_audit_logs",
        "view_mpesa_transactions",
        "view_wastage",
        # Accountants can see channel config to reconcile, but not change it
        "view_payment_channels",
    },
    "SUPER_ADMIN": {"*"},
}


# ============================================================
# Resolution
# ============================================================
def has_permission(user: User, permission: str, db: Session) -> bool:
    # Platform super admins bypass everything
    if user.is_platform_admin:
        return True

    role_key = user.role.value if hasattr(user.role, "value") else str(user.role)
    role_perms = ROLE_PERMISSIONS.get(role_key, set())

    if "*" in role_perms:
        return True

    # 1. User override
    user_override = db.scalar(
        select(UserPermission).where(
            UserPermission.organization_id == user.organization_id,
            UserPermission.user_id == user.id,
            UserPermission.permission == permission,
        )
    )
    if user_override is not None:
        return user_override.allowed

    # 2. Org role override
    org_override = db.scalar(
        select(OrganizationRolePermission).where(
            OrganizationRolePermission.organization_id == user.organization_id,
            OrganizationRolePermission.role == role_key,
            OrganizationRolePermission.permission == permission,
        )
    )
    if org_override is not None:
        return org_override.allowed

    # 3. System default
    return permission in role_perms


def require_permission(permission: str):
    def _dep(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not has_permission(current_user, permission, db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission}",
            )
        return current_user
    return _dep


def require_any_permission(*permissions: str):
    """User needs any one of the given permissions."""
    def _dep(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not any(has_permission(current_user, p, db) for p in permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of: {list(permissions)}",
            )
        return current_user
    return _dep