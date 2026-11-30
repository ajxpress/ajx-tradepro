"""
Models package — every model import MUST be listed here so that
Base.metadata is complete before Alembic autogenerate or create_all runs.

Order of imports matters only insofar as Python needs referenced symbols
present when a module is executed; SQLAlchemy resolves actual FK targets
via string lookups so table creation order is handled separately.
"""
# ---- Phase 1A ----
from app.models.base import Base, TenantMixin  # noqa: F401
from app.models.enums import (  # noqa: F401
    BusinessType,
    CostMethod,
    OrganizationStatus,
    Role,
    ROLE_LABELS_BY_BUSINESS_TYPE,
    UnitOfMeasure,
    MovementType,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    SerialStatus,
    RepairStatus,
    ReturnStatus,
    RestockAction,
    WastageReason,
    TransferStatus,
    PurchaseStatus,
    PriceType,
)
from app.models.organization import Organization  # noqa: F401
from app.models.branch import Branch  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.audit_log import AuditLog  # noqa: F401
from app.models.business_type_features import BusinessTypeFeature  # noqa: F401

# ---- Phase 1B ----
from app.models.product_category import ProductCategory  # noqa: F401
from app.models.product import Product  # noqa: F401
from app.models.product_price_tier import ProductPriceTier  # noqa: F401
from app.models.product_quantity_price_tier import ProductQuantityPriceTier  # noqa: F401
from app.models.product_barcode import ProductBarcode  # noqa: F401
from app.models.inventory_movement import InventoryMovement  # noqa: F401
from app.models.supplier import Supplier  # noqa: F401
from app.models.purchase import Purchase, PurchaseItem  # noqa: F401
from app.models.customer import Customer  # noqa: F401
from app.models.order import Order, SaleItem  # noqa: F401
from app.models.payment import Payment, PaymentAllocation  # noqa: F401
from app.models.serial_number import SerialNumber  # noqa: F401
from app.models.repair import Repair, RepairPart  # noqa: F401
from app.models.returns import Return, ReturnItem  # noqa: F401
from app.models.wastage import WastageLog  # noqa: F401
from app.models.stock_transfer import StockTransfer, StockTransferItem  # noqa: F401
from app.models.stock_count import StockCount, StockCountLine  # noqa: F401
from app.models.accounting_period import AccountingPeriod  # noqa: F401
from app.models.inventory_valuation import InventoryValuation  # noqa: F401
from app.models.subscription_invoice import SubscriptionInvoice  # noqa: F401
from app.models.expense import Expense  # noqa: F401
from app.models.daily_session import DailySession  # noqa: F401
from app.models.mpesa_transaction import MpesaTransaction  # noqa: F401

# ---- Stage C: Payroll & Staff ----
from app.models.payroll import Employee, EmployeeSalaryRate, Attendance, PayrollRun, PayrollItem
from app.models.permissions import UserPermission, OrganizationRolePermission

from app.models.impersonation import ImpersonationSession
from app.models.subscription import (
    SubscriptionPlan, Subscription, SubscriptionPayment,
    SubscriptionSettings, PlatformSettings,
)

# ---- Phase 4B: Cashier Shifts ----
from app.models.cashier_shift import CashierShift  # noqa: F401

# ---- Phase 4C: Cash Transfers & Adjustments ----
from app.models.cashier_transfer import CashierTransfer  # noqa: F401
from app.models.cash_adjustment import CashAdjustment  # noqa: F401


__all__ = [
    # Phase 1A
    "Base",
    "TenantMixin",
    "BusinessType",
    "CostMethod",
    "OrganizationStatus",
    "Role",
    "ROLE_LABELS_BY_BUSINESS_TYPE",
    "UnitOfMeasure",
    "MovementType",
    "OrderStatus",
    "PaymentMethod",
    "PaymentStatus",
    "SerialStatus",
    "RepairStatus",
    "ReturnStatus",
    "RestockAction",
    "WastageReason",
    "TransferStatus",
    "PurchaseStatus",
    "PriceType",
    "Organization",
    "Branch",
    "User",
    "AuditLog",
    "BusinessTypeFeature",
    # Phase 1B
    "ProductCategory",
    "Product",
    "ProductPriceTier",
    "ProductQuantityPriceTier",
    "ProductBarcode",
    "InventoryMovement",
    "Supplier",
    "Purchase",
    "PurchaseItem",
    "Customer",
    "Order",
    "SaleItem",
    "Payment",
    "PaymentAllocation",
    "SerialNumber",
    "Repair",
    "RepairPart",
    "Return",
    "ReturnItem",
    "WastageLog",
    "StockTransfer",
    "StockTransferItem",
    "StockCount",
    "StockCountLine",
    "AccountingPeriod",
    "InventoryValuation",
    "SubscriptionInvoice",
    "Expense",
    "DailySession",
    "MpesaTransaction",
    # Stage C
    "Employee",
    "Attendance",
    "PayrollRun",
    "PayrollItem",
    "EmployeeSalaryRate",
    # Stage D
    "UserPermission",
    "OrganizationRolePermission",
    "ImpersonationSession",
    # Stage E
    "SubscriptionPlan",
    "Subscription",
    "SubscriptionPayment",
    "SubscriptionSettings",
    "PlatformSettings",
    # Phase 4B
    "CashierShift",
    # Phase 4C
    "CashierTransfer",
    "CashAdjustment",
]