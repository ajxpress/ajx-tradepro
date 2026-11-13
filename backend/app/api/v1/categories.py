from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import Role
from app.models.product_category import ProductCategory
from app.models.user import User
from app.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)

router = APIRouter(prefix="/categories", tags=["categories"])


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: CategoryCreate,
) -> CategoryResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Validate parent belongs to same org
    if payload.parent_id:
        parent = db.get(ProductCategory, payload.parent_id)
        if not parent or parent.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Parent category not found")

    # Check for duplicate name within the same parent scope
    existing = db.execute(
        select(ProductCategory).where(
            ProductCategory.organization_id == current_user.organization_id,
            ProductCategory.name == payload.name,
            ProductCategory.parent_id == payload.parent_id,
        )
    ).scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=400, 
            detail="A category with this name already exists here."
        )

    category = ProductCategory(
        organization_id=current_user.organization_id,
        name=payload.name,
        parent_id=payload.parent_id,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.get("", response_model=List[CategoryResponse])
def list_categories(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> List[CategoryResponse]:
    stmt = (
        select(ProductCategory)
        .where(ProductCategory.organization_id == current_user.organization_id)
        .order_by(ProductCategory.sort_order, ProductCategory.name)
    )
    return db.execute(stmt).scalars().all()


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    category_id: UUID,
    payload: CategoryUpdate,
) -> CategoryResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    category = db.execute(
        select(ProductCategory).where(
            ProductCategory.id == category_id,
            ProductCategory.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Check for duplicate name within the same parent scope (excluding self)
    if payload.name is not None:
        # Use the new parent_id if it's being updated, otherwise use current
        target_parent_id = payload.parent_id if payload.parent_id is not None else category.parent_id
        
        existing = db.execute(
            select(ProductCategory).where(
                ProductCategory.organization_id == current_user.organization_id,
                ProductCategory.name == payload.name,
                ProductCategory.parent_id == target_parent_id,
                ProductCategory.id != category_id
            )
        ).scalar_one_or_none()

        if existing:
            raise HTTPException(
                status_code=400, 
                detail="A category with this name already exists here."
            )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)

    db.commit()
    db.refresh(category)
    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    category_id: UUID,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    category = db.execute(
        select(ProductCategory).where(
            ProductCategory.id == category_id,
            ProductCategory.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Soft delete
    category.is_active = False
    db.commit()
    return None