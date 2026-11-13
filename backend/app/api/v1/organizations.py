from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_agent, require_platform_admin
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.organization import Organization
from app.models.user import User
from app.schemas.organization import OrganizationCreate, OrganizationRead
from app.services.audit import log_audit

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationRead, status_code=201)
def create_organization(
    payload: OrganizationCreate,
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    existing = db.query(Organization).filter(Organization.slug == payload.slug).first()
    if existing:
        raise ConflictError("Slug already in use")
    org = Organization(**payload.model_dump())
    db.add(org)
    db.flush()

    main_branch = Branch(
        organization_id=org.id,
        name="Main Branch",
        code="MAIN",
        is_warehouse=False,
    )
    db.add(main_branch)
    db.flush()

    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=org.id,
        actor_user_id=_admin.id,
        entity_type="Organization",
        entity_id=str(org.id),
        after=payload.model_dump(mode="json"),
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/me", response_model=OrganizationRead)
def get_my_organization(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    org = db.get(Organization, current_user.organization_id)
    if org is None:
        raise NotFoundError("Organization not found")
    return org


@router.get("/{org_id}", response_model=OrganizationRead)
def get_organization(
    org_id: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    org = db.get(Organization, org_id)
    if org is None:
        raise NotFoundError("Organization not found")
    return org