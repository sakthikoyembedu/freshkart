"""Catalog routes: categories, products search/filter/sort (Rule 6(10A)), CRUD, bulk stock."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, or_, select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.catalog import Category, Product
from app.models.users import User
from app.schemas.catalog import (
    BulkStockPayload,
    CategoryResponse,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    StockTogglePayload,
)
from app.schemas.common import MessageResponse
from app.services.audit_service import log_audit
from app.utils.ids import next_product_id

router = APIRouter(prefix="/catalog", tags=["Catalog"])


def _serialize_product(p: Product) -> ProductResponse:
    return ProductResponse(
        id=p.id,
        sku=p.sku,
        name=p.name,
        category_id=p.category_id,
        category_name=p.category.name if p.category else "",
        unit=p.unit,
        mrp=p.mrp,
        selling_price=p.selling_price,
        in_stock=bool(p.in_stock),
        is_imported=bool(p.is_imported),
        country_of_origin=p.country_of_origin,
        tax_mode=p.tax_mode,
        emoji=p.emoji,
        tint_hex=p.tint_hex,
        image_url=p.image_url,
        description=p.description,
        units_sold=p.units_sold,
    )


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db)) -> list[CategoryResponse]:
    rows = db.scalars(
        select(Category).where(Category.is_active == 1).order_by(Category.sort_order, Category.id)
    ).all()
    return [
        CategoryResponse(
            id=c.id,
            name=c.name,
            short_label=c.short_label,
            emoji=c.emoji,
            bg_hex=c.bg_hex,
            sort_order=c.sort_order,
            is_active=bool(c.is_active),
        )
        for c in rows
    ]


@router.get("/products", response_model=list[ProductResponse])
def list_products(
    category_id: int | None = None,
    in_stock_only: bool = False,
    imported_only: bool = False,
    origin: str | None = None,
    search: str | None = None,
    sort: str | None = Query(default=None, pattern="^(price_asc|price_desc|origin_asc|name_asc|bestselling)$"),
    db: Session = Depends(get_db),
) -> list[ProductResponse]:
    stmt = select(Product)
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if in_stock_only:
        stmt = stmt.where(Product.in_stock == 1)
    if imported_only:
        stmt = stmt.where(Product.is_imported == 1)
    if origin:
        stmt = stmt.where(Product.country_of_origin.ilike(origin.strip()))
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(term),
                Product.sku.ilike(term),
                Product.country_of_origin.ilike(term),
                Product.description.ilike(term),
            )
        )

    order_map = {
        "price_asc": asc(Product.selling_price),
        "price_desc": desc(Product.selling_price),
        "origin_asc": asc(Product.country_of_origin),
        "name_asc": asc(Product.name),
        "bestselling": desc(Product.units_sold),
    }
    stmt = stmt.order_by(order_map.get(sort or "", asc(Product.id)))
    rows = db.scalars(stmt).all()
    return [_serialize_product(p) for p in rows]


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(product_id: str, db: Session = Depends(get_db)) -> ProductResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return _serialize_product(product)


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> ProductResponse:
    if db.get(Category, payload.category_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category_id.")
    if db.scalars(select(Product).where(Product.sku == payload.sku.strip())).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="SKU already exists.")

    product = Product(
        id=next_product_id(db, Product.id),
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        category_id=payload.category_id,
        unit=payload.unit.strip(),
        mrp=payload.mrp,
        selling_price=payload.selling_price,
        in_stock=1 if payload.in_stock else 0,
        is_imported=1 if payload.is_imported else 0,
        country_of_origin=payload.country_of_origin.strip(),
        tax_mode=payload.tax_mode,
        emoji=payload.emoji,
        tint_hex=payload.tint_hex,
        image_url=payload.image_url,
        description=payload.description,
    )
    db.add(product)
    log_audit(
        db,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        action="PRODUCT_CREATED",
        entity=f"product:{product.id}",
        new_value=f"{product.name} (₹{product.selling_price})",
    )
    db.commit()
    db.refresh(product)
    return _serialize_product(product)


@router.put("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: str,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> ProductResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    old_price = str(product.selling_price)
    data = payload.model_dump(exclude_unset=True)
    if "category_id" in data and db.get(Category, data["category_id"]) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category_id.")
    for field, val in data.items():
        if field in ("in_stock", "is_imported"):
            setattr(product, field, 1 if val else 0)
        else:
            setattr(product, field, val)

    log_audit(
        db,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        action="PRODUCT_UPDATED",
        entity=f"product:{product.id}",
        old_value=f"price={old_price}",
        new_value=f"price={product.selling_price}, stock={product.in_stock}",
    )
    db.commit()
    db.refresh(product)
    return _serialize_product(product)


@router.patch("/products/{product_id}/stock", response_model=ProductResponse)
def toggle_product_stock(
    product_id: str,
    payload: StockTogglePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> ProductResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    old_val = "In Stock" if product.in_stock else "Out of Stock"
    product.in_stock = 1 if payload.in_stock else 0
    new_val = "In Stock" if product.in_stock else "Out of Stock"
    log_audit(
        db,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        action="STOCK_TOGGLED",
        entity=f"product:{product.id}",
        old_value=old_val,
        new_value=new_val,
    )
    db.commit()
    db.refresh(product)
    return _serialize_product(product)


@router.post("/products/bulk-stock", response_model=MessageResponse)
def bulk_update_stock(
    payload: BulkStockPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> MessageResponse:
    updated = 0
    for item in payload.items:
        prod = db.get(Product, item.product_id)
        if prod:
            prod.in_stock = 1 if item.in_stock else 0
            updated += 1
    log_audit(
        db,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        action="BULK_STOCK_UPDATE",
        entity="catalog:bulk",
        new_value=f"Updated {updated} SKU(s)",
    )
    db.commit()
    return MessageResponse(message=f"Updated stock status for {updated} product(s).")
