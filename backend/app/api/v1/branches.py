from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_agent, require_roles
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.schemas.branch import BranchCreate, BranchRead
from app.services.audit import log_audit

router = APIRouter(prefix="/branches", tags=["branches"])


@router.post("", response_model=BranchRead, status_code=201)
def create_branch(
    payload: BranchCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    # enforce (org, code) uniqueness — app-level for a friendly error
    exists = (
        db.query(Branch)
        .filter(Branch.organization_id == current_user.organization_id, Branch.code == payload.code)
        .first()
    )
    if exists:
        raise ConflictError("Branch code already exists in this organization")
    branch = Branch(organization_id=current_user.organization_id, **payload.model_dump())
    db.add(branch)
    db.flush()
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="Branch",
        entity_id=str(branch.id),
        after=payload.model_dump(mode="json"),
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    db.refresh(branch)
    return branch


@router.get("", response_model=list[BranchRead])
def list_branches(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Branch)
        .filter(Branch.organization_id == current_user.organization_id)
        .order_by(Branch.created_at.asc())
        .all()
    )


@router.get("/{branch_id}", response_model=BranchRead)
def get_branch(
    branch_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    branch = db.get(Branch, branch_id)
    if branch is None or branch.organization_id != current_user.organization_id:
        raise NotFoundError("Branch not found")
    return branch