"""
Branch payment-channel configuration endpoints.

- GET    /branches/{branch_id}/payment-channels         — list
- PUT    /branches/{branch_id}/payment-channels         — replace all
- PATCH  /branches/{branch_id}/payment-channels/{cid}   — update one
- POST   /branches/{branch_id}/payment-channels         — add one
- DELETE /branches/{branch_id}/payment-channels/{cid}   — remove one
"""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.branch import Branch
from app.models.user import User
from app.schemas.branch_payment_channels import (
    PaymentChannel,
    PaymentChannelListResponse,
    ReplaceChannelsRequest,
    UpdateChannelRequest,
)
from app.services.branch_payment_channels import (
    find_channel,
    get_branch_channels,
    set_branch_channels,
    _validate_channel,
)

router = APIRouter(
    prefix="/branches/{branch_id}/payment-channels",
    tags=["branch_payment_channels"],
)


def _get_branch_or_404(db: Session, current_user: User, branch_id: UUID) -> Branch:
    branch = db.get(Branch, branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")
    return branch


def _commit_or_500(db: Session) -> None:
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to save channels: {exc}")


@router.get("", response_model=PaymentChannelListResponse)
def list_channels(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_payment_channels")),
    branch_id: UUID,
) -> PaymentChannelListResponse:
    branch = _get_branch_or_404(db, current_user, branch_id)
    return PaymentChannelListResponse(
        branch_id=str(branch.id),
        channels=[PaymentChannel(**c) for c in get_branch_channels(branch)],
    )


@router.put("", response_model=PaymentChannelListResponse)
def replace_channels(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_payment_channels")),
    branch_id: UUID,
    payload: ReplaceChannelsRequest,
) -> PaymentChannelListResponse:
    branch = _get_branch_or_404(db, current_user, branch_id)
    channels = set_branch_channels(branch, [c.model_dump() for c in payload.channels])
    _commit_or_500(db)
    db.refresh(branch)
    return PaymentChannelListResponse(
        branch_id=str(branch.id),
        channels=[PaymentChannel(**c) for c in channels],
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=PaymentChannel)
def add_channel(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_payment_channels")),
    branch_id: UUID,
    payload: PaymentChannel,
) -> PaymentChannel:
    branch = _get_branch_or_404(db, current_user, branch_id)
    existing = get_branch_channels(branch)

    # Prevent duplicate (method, detail)
    incoming = _validate_channel(payload.model_dump())
    for ch in existing:
        if (
            ch["method"] == incoming["method"]
            and (ch["detail"] or "").upper() == (incoming["detail"] or "").upper()
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Channel {incoming['method']} / {incoming['detail'] or '(none)'} already exists",
            )
        if ch["id"] == incoming["id"]:
            raise HTTPException(status_code=409, detail="Channel id already exists")

    new_list = set_branch_channels(branch, existing + [incoming])
    _commit_or_500(db)
    db.refresh(branch)
    return PaymentChannel(**incoming)


@router.patch("/{channel_id}", response_model=PaymentChannel)
def update_channel(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_payment_channels")),
    branch_id: UUID,
    channel_id: str,
    payload: UpdateChannelRequest,
) -> PaymentChannel:
    branch = _get_branch_or_404(db, current_user, branch_id)
    existing = get_branch_channels(branch)
    target = next((c for c in existing if c["id"] == channel_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Channel not found")

    merged = {**target, **{k: v for k, v in payload.model_dump(exclude_unset=True).items()}}
    merged["id"] = channel_id  # never change
    validated = _validate_channel(merged)

    updated = [validated if c["id"] == channel_id else c for c in existing]
    set_branch_channels(branch, updated)
    _commit_or_500(db)
    db.refresh(branch)
    return PaymentChannel(**validated)


@router.delete(
    "/{channel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_channel(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("manage_payment_channels")),
    branch_id: UUID,
    channel_id: str,
) -> None:
    branch = _get_branch_or_404(db, current_user, branch_id)
    existing = get_branch_channels(branch)
    target = next((c for c in existing if c["id"] == channel_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Channel not found")

    # Never delete the only CASH channel — sessions need it
    if target["method"] == "CASH":
        other_cash = [c for c in existing if c["method"] == "CASH" and c["id"] != channel_id]
        if not other_cash:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete the only CASH channel. Add another CASH channel first.",
            )

    new_list = [c for c in existing if c["id"] != channel_id]
    set_branch_channels(branch, new_list)
    _commit_or_500(db)
    return None