"""Global SQLAlchemy event listener for automatic auditing.

Uses contextvars to know which user performed the action without needing
to pass user_id through every function signature.

Hooks into after_insert / after_update / after_delete on every mapped model.
"""

import logging
import uuid as _uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import event, inspect
from app.models.audit_log import AuditLog, AuditAction
from app.models.base import Base

logger = logging.getLogger(__name__)

# The user ID making the current request — set by the auth dependency
current_actor_id: ContextVar[Optional[UUID]] = ContextVar("current_actor_id", default=None)

# Models that should never generate audit entries (noise or recursion)
IGNORED_MODEL_NAMES = {
    "AuditLog",
    "MpesaTransaction",
    "InventoryValuation",
    "DailySession",
    "SubscriptionPayment",
    "PayrollItem",
    "PayrollAdjustment",
    "ImpersonationSession",
}

# Cache the set of real AuditLog column names so we don't emit invalid keys.
# Computed once at import time so lookups inside _handle_audit are fast.
_AUDIT_COLUMN_NAMES = {col.name for col in AuditLog.__table__.columns}


def _get_action(target) -> AuditAction:
    insp = inspect(target)
    if insp.deleted:
        return AuditAction.DELETE
    
    # FIXED: Handle both SQLAlchemy <1.4 (insp.new) and 2.0+ (insp.added)
    is_new = insp.pending or getattr(insp, "added", False) or getattr(insp, "new", False)
    if is_new:
        return AuditAction.CREATE
    
    return AuditAction.UPDATE


def _get_display_name(obj: Any) -> str:
    for attr in ("name", "full_name", "order_code", "purchase_number",
                 "return_number", "employee_number", "serial_number", "email"):
        val = getattr(obj, attr, None)
        if val:
            return str(val)
    return str(getattr(obj, "id", ""))[:8]


def _get_description(obj: Any, action: AuditAction) -> str:
    model_name = obj.__class__.__name__
    name = _get_display_name(obj)

    if model_name == "Order":
        total = getattr(obj, "total", None)
        if action == AuditAction.CREATE:
            return f"Order {name} created" + (f" — KES {total}" if total else "")
        if action == AuditAction.UPDATE:
            return f"Order {name} updated" + (f" — KES {total}" if total else "")

    if model_name == "Product":
        sku = getattr(obj, "sku", None)
        return f"{action.value.title()}d product '{name}'" + (f" ({sku})" if sku else "")

    if model_name == "Customer":
        return f"{action.value.title()}d customer '{name}'"

    if model_name == "Supplier":
        return f"{action.value.title()}d supplier '{name}'"

    if model_name == "User":
        role = getattr(obj, "role", None)
        role_val = role.value if hasattr(role, "value") else role
        return f"{action.value.title()}d user '{name}'" + (f" ({role_val})" if role_val else "")

    if model_name == "Expense":
        amount = getattr(obj, "amount", None)
        return f"{action.value.title()}d expense" + (f" KES {amount}" if amount else "")

    if model_name == "WastageLog":
        loss = getattr(obj, "financial_loss", None)
        return f"Wastage recorded" + (f" — KES {loss}" if loss else "")

    if model_name == "Purchase":
        total = getattr(obj, "total_amount", None)
        return f"{action.value.title()}d purchase {name}" + (f" — KES {total}" if total else "")

    if model_name == "Return":
        refund = getattr(obj, "refund_amount", None)
        return f"{action.value.title()}d return {name}" + (f" — KES {refund}" if refund else "")

    if model_name == "StockTransfer":
        from_branch = getattr(obj, "from_branch_id", None)
        to_branch = getattr(obj, "to_branch_id", None)
        number = getattr(obj, "transfer_number", "")
        status = getattr(obj, "status", None)
        status_val = status.value if hasattr(status, "value") else status
        return f"Transfer {number} {action.value.lower()}d ({status_val})"

    past_tense = {"CREATE": "Created", "UPDATE": "Updated", "DELETE": "Deleted"}
    return f"{past_tense.get(action.value, action.value.title())} {model_name} '{name}'"


def _handle_audit(mapper, connection, target):
    """Fire on every insert/update/delete. Writes an AuditLog row via raw SQL."""
    model_name = target.__class__.__name__
    if model_name in IGNORED_MODEL_NAMES:
        return

    try:
        actor_id = current_actor_id.get()
        action = _get_action(target)
        description = _get_description(target, action)

        org_id = getattr(target, "organization_id", None)
        branch_id = getattr(target, "branch_id", None)

        # Build the values dict — only include columns that actually exist
        # on the AuditLog model. This prevents "Unconsumed column names"
        # errors when the model evolves.
        audit_values = {
            "id": _uuid.uuid4(),
            "organization_id": org_id,
            "actor_user_id": actor_id,
            "action": action.value,
            "entity_type": model_name,
            "entity_id": str(getattr(target, "id", ""))[:80],
            "description": description,
            "reason": None,
            "before": None,
            "after": None,
            "ip_address": None,
            "user_agent": None,
            "created_at": datetime.now(timezone.utc),
        }

        # Optional columns — only include if the model has them
        if "branch_id" in _AUDIT_COLUMN_NAMES:
            audit_values["branch_id"] = branch_id
        if "updated_at" in _AUDIT_COLUMN_NAMES:
            audit_values["updated_at"] = datetime.now(timezone.utc)

        connection.execute(AuditLog.__table__.insert().values(**audit_values))

    except Exception:
        logger.exception("Audit listener failed for %s", model_name)


def register_audit_listeners():
    """Attach the audit listeners to all mapped models."""
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        if cls.__name__ in IGNORED_MODEL_NAMES:
            continue
        event.listen(cls, "after_insert", _handle_audit)
        event.listen(cls, "after_update", _handle_audit)
        event.listen(cls, "after_delete", _handle_audit)