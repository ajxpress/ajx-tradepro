import enum


# =============================================================================
# Business type / organization
# =============================================================================
class BusinessType(str, enum.Enum):
    WHOLESALE_RETAIL = "WHOLESALE_RETAIL"
    ELECTRONICS = "ELECTRONICS"
    HARDWARE = "HARDWARE"
    AGROVET = "AGROVET"
    SUPERMARKET = "SUPERMARKET"
    GENERAL_RETAIL = "GENERAL_RETAIL"


class CostMethod(str, enum.Enum):
    WEIGHTED_AVERAGE = "WEIGHTED_AVERAGE"
    FIFO = "FIFO"  # reserved for premium phase


class OrganizationStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    TRIAL = "TRIAL"
    CANCELLED = "CANCELLED"


# =============================================================================
# Roles
# =============================================================================
class Role(str, enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    OWNER = "OWNER"
    MANAGER = "MANAGER"
    CASHIER = "CASHIER"
    SALES_REP = "SALES_REP"
    WAREHOUSE = "WAREHOUSE"
    STOREKEEPER = "STOREKEEPER"
    ACCOUNTANT = "ACCOUNTANT"


# Display labels per business type — used by UI, not logic.
ROLE_LABELS_BY_BUSINESS_TYPE: dict[str, dict[str, str]] = {
    BusinessType.WHOLESALE_RETAIL.value: {
        Role.SALES_REP.value: "Sales Rep",
        Role.WAREHOUSE.value: "Warehouse",
        Role.CASHIER.value: "Cashier",
    },
    BusinessType.ELECTRONICS.value: {
        Role.SALES_REP.value: "Sales Rep",
        Role.WAREHOUSE.value: "Store",
        Role.CASHIER.value: "Cashier",
    },
    BusinessType.HARDWARE.value: {
        Role.SALES_REP.value: "Sales Rep",
        Role.WAREHOUSE.value: "Yard",
        Role.CASHIER.value: "Cashier",
    },
    BusinessType.AGROVET.value: {
        Role.SALES_REP.value: "Agro Rep",
        Role.WAREHOUSE.value: "Store",
        Role.CASHIER.value: "Cashier",
    },
    BusinessType.SUPERMARKET.value: {
        Role.SALES_REP.value: "Floor Attendant",
        Role.WAREHOUSE.value: "Backroom",
        Role.CASHIER.value: "Cashier",
    },
    BusinessType.GENERAL_RETAIL.value: {
        Role.SALES_REP.value: "Sales Rep",
        Role.WAREHOUSE.value: "Store",
        Role.CASHIER.value: "Cashier",
    },
}


# =============================================================================
# Units and inventory movement
# =============================================================================
class UnitOfMeasure(str, enum.Enum):
    PCS = "PCS"        # pieces
    KG = "KG"
    G = "G"
    L = "L"
    ML = "ML"
    M = "M"            # metres
    CM = "CM"
    BOX = "BOX"


class MovementType(str, enum.Enum):
    OPENING_STOCK = "OPENING_STOCK"
    GRN = "GRN"                              # Goods Received Note
    SALE = "SALE"
    RETURN_IN = "RETURN_IN"
    RETURN_OUT = "RETURN_OUT"
    WASTAGE = "WASTAGE"
    ADJUSTMENT = "ADJUSTMENT"
    TRANSFER_OUT = "TRANSFER_OUT"
    TRANSFER_IN = "TRANSFER_IN"
    REPAIR_CONSUME = "REPAIR_CONSUME"        # parts used in repairs
    STOCK_COUNT = "STOCK_COUNT"


# =============================================================================
# Orders / pricing / payments
# =============================================================================
class OrderStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PAID = "PAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"


class PriceType(str, enum.Enum):
    RETAIL = "RETAIL"
    WHOLESALE = "WHOLESALE"


class PaymentMethod(str, enum.Enum):
    CASH = "CASH"
    MPESA = "MPESA"
    CARD = "CARD"
    BANK_TRANSFER = "BANK_TRANSFER"
    STORE_CREDIT = "STORE_CREDIT"
    ON_ACCOUNT = "ON_ACCOUNT"   # credit sale


class PaymentStatus(str, enum.Enum):
    INITIATED = "INITIATED"
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    REVERSED = "REVERSED"


# =============================================================================
# Serial numbers / repairs / returns
# =============================================================================
class SerialStatus(str, enum.Enum):
    IN_STOCK = "IN_STOCK"
    SOLD = "SOLD"
    RETURNED = "RETURNED"
    IN_REPAIR = "IN_REPAIR"
    WRITTEN_OFF = "WRITTEN_OFF"
    RESERVED = "RESERVED"


class RepairStatus(str, enum.Enum):
    RECEIVED = "RECEIVED"
    DIAGNOSING = "DIAGNOSING"
    AWAITING_PARTS = "AWAITING_PARTS"
    IN_PROGRESS = "IN_PROGRESS"
    READY = "READY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    UNREPAIRABLE = "UNREPAIRABLE"


class ReturnStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"


class RestockAction(str, enum.Enum):
    RESTOCK = "RESTOCK"        # back to sellable stock
    QUARANTINE = "QUARANTINE"  # hold, not sellable
    WRITE_OFF = "WRITE_OFF"    # goes to wastage
    REPAIR = "REPAIR"          # goes to repairs


class WastageReason(str, enum.Enum):
    DAMAGED = "DAMAGED"
    EXPIRED = "EXPIRED"
    THEFT = "THEFT"
    OBSOLETE = "OBSOLETE"
    OTHER = "OTHER"


# =============================================================================
# Transfers / purchases
# =============================================================================
class TransferStatus(str, enum.Enum):
    PENDING = "PENDING"
    IN_TRANSIT = "IN_TRANSIT"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"


class PurchaseStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"