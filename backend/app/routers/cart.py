"""Cart routes with live price-change and out-of-stock revalidation alerts."""

from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.catalog import Cart, CartItem, Product
from app.models.users import User
from app.schemas.cart import CartAlert, CartItemAdd, CartItemUpdate, CartLineResponse, CartResponse
from app.schemas.common import MessageResponse
from app.services.order_service import get_store_settings

router = APIRouter(prefix="/cart", tags=["Cart"])


def _money(val) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _get_or_create_cart(db: Session, user_id: str) -> Cart:
    cart = db.get(Cart, user_id)
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _build_cart_response(db: Session, user_id: str) -> CartResponse:
    store = get_store_settings(db)
    cart = _get_or_create_cart(db, user_id)
    lines: list[CartLineResponse] = []
    alerts: list[CartAlert] = []
    subtotal = Decimal("0.00")

    for row in cart.items:
        product = db.get(Product, row.product_id)
        if not product:
            continue
        snap_p = _money(row.snap_price)
        cur_p = _money(product.selling_price)
        price_changed = snap_p != cur_p
        in_stock = bool(product.in_stock)
        line_total = _money(cur_p * row.qty) if in_stock else Decimal("0.00")
        subtotal = _money(subtotal + line_total)

        if not in_stock:
            alerts.append(
                CartAlert(
                    type="out_of_stock",
                    product_id=product.id,
                    product_name=product.name,
                    message=f"{product.name} is now out of stock. Remove it to continue.",
                )
            )
        if price_changed:
            alerts.append(
                CartAlert(
                    type="price_changed",
                    product_id=product.id,
                    product_name=product.name,
                    message=f"Price changed from ₹{snap_p} to ₹{cur_p}.",
                    old_price=snap_p,
                    new_price=cur_p,
                )
            )

        lines.append(
            CartLineResponse(
                product_id=product.id,
                sku=product.sku,
                name=product.name,
                unit=product.unit,
                emoji=product.emoji,
                qty=row.qty,
                snap_price=snap_p,
                current_price=cur_p,
                mrp=_money(product.mrp),
                in_stock=in_stock,
                price_changed=price_changed,
                line_total=line_total,
            )
        )

    delivery_fee = _money(store.flat_delivery_fee) if lines else Decimal("0.00")
    min_order = _money(store.min_order_value)
    grand_total = _money(subtotal + delivery_fee)
    return CartResponse(
        items=lines,
        alerts=alerts,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        min_order_value=min_order,
        grand_total=grand_total,
        meets_min_order=subtotal >= min_order,
        has_blocking_alerts=any(a.type in ("out_of_stock", "price_changed") for a in alerts),
    )


@router.get("", response_model=CartResponse)
def get_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    return _build_cart_response(db, current_user.id)


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: CartItemAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    product = db.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    if not product.in_stock:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Product is out of stock.")

    _get_or_create_cart(db, current_user.id)
    item = db.scalars(
        select(CartItem).where(CartItem.user_id == current_user.id, CartItem.product_id == product.id)
    ).first()
    if item:
        item.qty = min(50, item.qty + payload.qty)
        item.snap_price = product.selling_price
    else:
        db.add(
            CartItem(
                user_id=current_user.id,
                product_id=product.id,
                qty=payload.qty,
                snap_price=product.selling_price,
            )
        )
    db.commit()
    return _build_cart_response(db, current_user.id)


@router.put("/items/{product_id}", response_model=CartResponse)
def update_cart_item(
    product_id: str,
    payload: CartItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    item = db.scalars(
        select(CartItem).where(CartItem.user_id == current_user.id, CartItem.product_id == product_id)
    ).first()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not in cart.")
    if payload.qty == 0:
        db.delete(item)
    else:
        item.qty = payload.qty
    db.commit()
    return _build_cart_response(db, current_user.id)


@router.delete("/items/{product_id}", response_model=CartResponse)
def remove_cart_item(
    product_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    item = db.scalars(
        select(CartItem).where(CartItem.user_id == current_user.id, CartItem.product_id == product_id)
    ).first()
    if item:
        db.delete(item)
        db.commit()
    return _build_cart_response(db, current_user.id)


@router.post("/clear-oos", response_model=CartResponse)
def clear_oos_items(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    cart = _get_or_create_cart(db, current_user.id)
    for item in list(cart.items):
        prod = db.get(Product, item.product_id)
        if not prod or not prod.in_stock:
            db.delete(item)
    db.commit()
    return _build_cart_response(db, current_user.id)


@router.post("/accept-prices", response_model=CartResponse)
def accept_updated_prices(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> CartResponse:
    cart = _get_or_create_cart(db, current_user.id)
    for item in cart.items:
        prod = db.get(Product, item.product_id)
        if prod:
            item.snap_price = prod.selling_price
    db.commit()
    return _build_cart_response(db, current_user.id)


@router.delete("", response_model=MessageResponse)
def clear_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> MessageResponse:
    cart = _get_or_create_cart(db, current_user.id)
    for item in list(cart.items):
        db.delete(item)
    db.commit()
    return MessageResponse(message="Cart cleared.")
