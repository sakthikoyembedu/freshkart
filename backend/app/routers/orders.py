"""Order checkout, listing, details, state transitions, cancellation, and invoice routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.orders import Order
from app.models.users import User
from app.schemas.orders import (
    OrderAssignPayload,
    OrderCancelPayload,
    OrderCreatePayload,
    OrderResponse,
    OrderStatusTransitionPayload,
)
from app.services.order_service import (
    assign_partner_to_order,
    build_invoice_json,
    cancel_order,
    create_order_checkout,
    serialize_order,
    transition_order_status,
)

router = APIRouter(prefix="/orders", tags=["Orders"])


def _check_order_visibility(order: Order, user: User) -> None:
    if user.role in (UserRole.ADMIN.value, UserRole.MANAGER.value):
        return
    if user.role == UserRole.CUSTOMER.value and order.customer_id == user.id:
        return
    if user.role == UserRole.DELIVERY_PARTNER.value and order.partner_id == user.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this order.")


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def checkout_create_order(
    payload: OrderCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
) -> OrderResponse:
    order = create_order_checkout(db, current_user, payload)
    return serialize_order(db, order)


@router.get("", response_model=list[OrderResponse])
def list_orders(
    status_filter: str | None = None,
    pin: str | None = None,
    payment_method: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OrderResponse]:
    stmt = select(Order)
    if current_user.role == UserRole.CUSTOMER.value:
        stmt = stmt.where(Order.customer_id == current_user.id)
    elif current_user.role == UserRole.DELIVERY_PARTNER.value:
        stmt = stmt.where(Order.partner_id == current_user.id)

    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    if pin:
        stmt = stmt.where(Order.pin == pin)
    if payment_method:
        stmt = stmt.where(Order.payment_method == payment_method)

    rows = db.scalars(stmt.order_by(desc(Order.created_at))).all()
    return [serialize_order(db, o) for o in rows]


@router.get("/{order_id}", response_model=OrderResponse)
def get_order_detail(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrderResponse:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    _check_order_visibility(order, current_user)
    return serialize_order(db, order)


@router.post("/{order_id}/assign", response_model=OrderResponse)
def assign_partner(
    order_id: str,
    payload: OrderAssignPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> OrderResponse:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    updated = assign_partner_to_order(db, order, payload.partner_id, current_user, payload.note)
    return serialize_order(db, updated)


@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: str,
    payload: OrderStatusTransitionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN, UserRole.DELIVERY_PARTNER)),
) -> OrderResponse:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    updated = transition_order_status(db, order, payload, current_user)
    return serialize_order(db, updated)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order_endpoint(
    order_id: str,
    payload: OrderCancelPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrderResponse:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    updated = cancel_order(db, order, payload.reason, current_user)
    return serialize_order(db, updated)


@router.get("/{order_id}/invoice")
def get_order_invoice(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    _check_order_visibility(order, current_user)
    return build_invoice_json(db, order)
