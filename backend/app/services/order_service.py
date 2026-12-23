"""Order lifecycle service: checkout integrity, state machine, COD cash gate, invoices."""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import (
    ACTIVE_PARTNER_LOAD_STATUSES,
    ALLOWED_TRANSITIONS,
    ORDER_STAGE_INDEX,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    UserRole,
    UserStatus,
)
from app.models.catalog import Cart, CartItem, Product
from app.models.orders import Order, OrderItem, OrderStatusHistory
from app.models.payments import Payment
from app.models.store import GpsZone, StoreSettings
from app.models.users import Address, User
from app.schemas.orders import (
    OrderCreatePayload,
    OrderHistoryResponse,
    OrderItemResponse,
    OrderResponse,
    OrderStatusTransitionPayload,
)
from app.services.audit_service import log_audit
from app.services.notification_service import send_notification
from app.utils.ids import next_order_id, next_payment_id
from app.utils.validators import validate_pin


def _money(val: Decimal | int | float) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_store_settings(db: Session) -> StoreSettings:
    settings = db.get(StoreSettings, 1)
    if settings is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Store settings not initialized. Load sql/seed.sql first.",
        )
    return settings


def serialize_order(db: Session, order: Order) -> OrderResponse:
    customer = db.get(User, order.customer_id)
    partner = db.get(User, order.partner_id) if order.partner_id else None
    return OrderResponse(
        id=order.id,
        customer_id=order.customer_id,
        customer_name=customer.full_name if customer else None,
        partner_id=order.partner_id,
        partner_name=partner.full_name if partner else None,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        subtotal=_money(order.subtotal),
        delivery_fee=_money(order.delivery_fee),
        grand_total=_money(order.grand_total),
        pin=order.pin,
        address_snapshot=order.address_snapshot_json or {},
        landmark=order.landmark,
        consent_confirmed=bool(order.consent_confirmed),
        cancel_reason=order.cancel_reason,
        cod_collected=bool(order.cod_collected),
        cod_tendered=_money(order.cod_tendered),
        cod_handed_over=bool(order.cod_handed_over),
        handover_note=order.handover_note,
        assigned_at=order.assigned_at,
        out_for_delivery_at=order.out_for_delivery_at,
        delivered_at=order.delivered_at,
        created_at=order.created_at,
        items=[
            OrderItemResponse(
                product_id=it.product_id,
                product_name_snapshot=it.product_name_snapshot,
                unit_snapshot=it.unit_snapshot,
                qty=it.qty,
                unit_price_snapshot=_money(it.unit_price_snapshot),
                line_total=_money(it.line_total),
                emoji=it.emoji,
            )
            for it in order.items
        ],
        history=[
            OrderHistoryResponse(
                status=h.status,
                actor_id=h.actor_id,
                actor_label=h.actor_label,
                note=h.note,
                created_at=h.created_at,
            )
            for h in order.history
        ],
    )


def _partner_active_order_count(db: Session, partner_id: str, exclude_order_id: str | None = None) -> int:
    stmt = select(func.count(Order.id)).where(
        Order.partner_id == partner_id,
        Order.status.in_(ACTIVE_PARTNER_LOAD_STATUSES),
    )
    if exclude_order_id:
        stmt = stmt.where(Order.id != exclude_order_id)
    return int(db.scalar(stmt) or 0)


def create_order_checkout(db: Session, customer: User, payload: OrderCreatePayload) -> Order:
    """Create an order inside a transaction using ONLY server-side DB prices and stock."""
    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit checkout consent (consent_confirmed=true) is required.",
        )

    store = get_store_settings(db)

    # Resolve & snapshot address
    if payload.address_id:
        addr = db.get(Address, payload.address_id)
        if addr is None or addr.user_id != customer.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")
        pin = addr.pin
        address_snapshot = {
            "label": addr.label,
            "receiver_name": addr.receiver_name,
            "phone": addr.phone,
            "line1": addr.line1,
            "landmark": addr.landmark,
            "city": addr.city,
            "pin": addr.pin,
            "lat": float(addr.lat) if addr.lat is not None else None,
            "lng": float(addr.lng) if addr.lng is not None else None,
        }
        landmark = payload.landmark or addr.landmark
    elif payload.address_override:
        try:
            pin = validate_pin(payload.address_override.get("pin", ""))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        address_snapshot = {
            "label": payload.address_override.get("label", "Delivery"),
            "receiver_name": payload.address_override.get("receiver_name", customer.full_name),
            "phone": payload.address_override.get("phone", customer.phone),
            "line1": payload.address_override.get("line1", ""),
            "city": payload.address_override.get("city", "Chennai"),
            "pin": pin,
            "lat": payload.address_override.get("lat"),
            "lng": payload.address_override.get("lng"),
        }
        landmark = payload.landmark or payload.address_override.get("landmark")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide address_id or address_override.",
        )

    # Enforce active serviceable PIN zone
    zone = db.get(GpsZone, pin)
    if zone is None or not zone.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"PIN {pin} is outside FreshKart active serviceable delivery zones.",
        )

    # Build item requests (from explicit payload OR customer cart)
    requested: list[tuple[str, int]] = []
    used_cart = False
    if payload.items:
        requested = [(it.product_id, it.qty) for it in payload.items]
    elif payload.use_cart:
        cart_rows = db.scalars(select(CartItem).where(CartItem.user_id == customer.id)).all()
        if not cart_rows:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your cart is empty.")
        requested = [(row.product_id, row.qty) for row in cart_rows]
        used_cart = True
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No order items supplied.")

    # Always recompute price & verify stock from authoritative DB rows
    subtotal = Decimal("0.00")
    order_items_to_add: list[OrderItem] = []
    products_map: dict[str, Product] = {}

    for prod_id, qty in requested:
        if qty < 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quantity must be >= 1.")
        product = db.get(Product, prod_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product {prod_id} not found.")
        if not product.in_stock:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"'{product.name}' ({product.id}) is currently out of stock.",
            )
        unit_price = _money(product.selling_price)
        line_total = _money(unit_price * qty)
        subtotal = _money(subtotal + line_total)
        products_map[prod_id] = product
        order_items_to_add.append(
            OrderItem(
                product_id=product.id,
                product_name_snapshot=product.name,
                unit_snapshot=product.unit,
                qty=qty,
                unit_price_snapshot=unit_price,
                line_total=line_total,
                emoji=product.emoji,
            )
        )

    min_order = _money(store.min_order_value)
    if subtotal < min_order:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum order value is ₹{min_order}. Current subtotal is ₹{subtotal}.",
        )

    delivery_fee = _money(store.flat_delivery_fee)
    grand_total = _money(subtotal + delivery_fee)

    # Initial status depends on payment method
    if payload.payment_method == PaymentMethod.COD.value:
        init_status = OrderStatus.CONFIRMED.value
        init_pay_status = PaymentStatus.CASH_PENDING.value
        webhook_flag = "N/A"
        cod_verified = 0
    else:
        init_status = OrderStatus.PAYMENT_PENDING.value
        init_pay_status = PaymentStatus.PENDING.value
        webhook_flag = "Pending"
        cod_verified = None

    order_id = next_order_id(db, Order.id)
    order = Order(
        id=order_id,
        customer_id=customer.id,
        status=init_status,
        payment_method=payload.payment_method,
        payment_status=init_pay_status,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        grand_total=grand_total,
        pin=pin,
        address_snapshot_json=address_snapshot,
        landmark=landmark,
        consent_confirmed=1,
    )
    db.add(order)
    db.flush()

    for oi in order_items_to_add:
        oi.order_id = order.id
        db.add(oi)
        products_map[oi.product_id].units_sold += oi.qty

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status=init_status,
            actor_id=customer.id,
            actor_label=customer.full_name,
            note=f"{payload.payment_method} order created (₹{grand_total})",
        )
    )

    db.add(
        Payment(
            id=next_payment_id(order.id),
            order_id=order.id,
            method=payload.payment_method,
            gateway_order_id=(f"order_FK{order.id.split('-')[-1]}" if payload.payment_method == "Razorpay" else None),
            amount=grand_total,
            status=init_pay_status,
            webhook_verified=webhook_flag,
            cod_verified=cod_verified,
        )
    )

    if used_cart:
        cart = db.get(Cart, customer.id)
        if cart:
            for item in list(cart.items):
                db.delete(item)

    send_notification(
        db,
        user_id=customer.id,
        target_role=UserRole.CUSTOMER.value,
        order_id=order.id,
        title=f"Order {order.id} Placed",
        body=f"Total ₹{grand_total} ({payload.payment_method}). Status: {init_status}.",
    )
    send_notification(
        db,
        target_role=UserRole.MANAGER.value,
        order_id=order.id,
        title=f"New Order {order.id}",
        body=f"PIN {pin} · ₹{grand_total} · {payload.payment_method}.",
    )

    db.commit()
    db.refresh(order)
    return order


def assign_partner_to_order(
    db: Session,
    order: Order,
    partner_id: str,
    actor: User,
    note: str | None = None,
) -> Order:
    store = get_store_settings(db)
    partner = db.get(User, partner_id)
    if partner is None or partner.role != UserRole.DELIVERY_PARTNER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
    if partner.status != UserStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot assign order to {partner.id}: account is {partner.status}.",
        )

    current_status = OrderStatus(order.status)
    if OrderStatus.ASSIGNED not in ALLOWED_TRANSITIONS.get(current_status, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot assign partner when order is '{order.status}'.",
        )

    active_load = _partner_active_order_count(db, partner.id, exclude_order_id=order.id)
    if active_load >= store.max_orders_per_partner:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Partner {partner.id} already holds {active_load} active order(s) "
                f"(max {store.max_orders_per_partner})."
            ),
        )

    old_val = f"{order.status} (partner={order.partner_id})"
    order.partner_id = partner.id
    order.status = OrderStatus.ASSIGNED.value
    order.assigned_at = datetime.now()

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status=OrderStatus.ASSIGNED.value,
            actor_id=actor.id,
            actor_label=actor.full_name,
            note=note or f"Assigned to {partner.full_name} ({partner.id})",
        )
    )
    log_audit(
        db,
        actor_name=actor.full_name,
        actor_role=actor.role,
        action="ORDER_ASSIGNED",
        entity=f"order:{order.id}",
        old_value=old_val,
        new_value=f"Assigned -> {partner.id}",
    )
    send_notification(
        db,
        user_id=partner.id,
        target_role=UserRole.DELIVERY_PARTNER.value,
        order_id=order.id,
        title=f"New Order Assigned: {order.id}",
        body=f"Drop PIN {order.pin} · {order.payment_method} ₹{order.grand_total}.",
    )
    send_notification(
        db,
        user_id=order.customer_id,
        target_role=UserRole.CUSTOMER.value,
        order_id=order.id,
        title="Delivery Partner Assigned",
        body=f"{partner.full_name} will deliver your order {order.id}.",
    )
    db.commit()
    db.refresh(order)
    return order


def _can_cancel(store: StoreSettings, current_status: str, actor_role: str) -> bool:
    if actor_role == UserRole.DELIVERY_PARTNER.value:
        return False
    if current_status in (OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value, OrderStatus.OUT_FOR_DELIVERY.value):
        return False
    cutoff_idx = ORDER_STAGE_INDEX.get(store.cancellation_cutoff, 2)
    cur_idx = ORDER_STAGE_INDEX.get(current_status, 99)
    if actor_role == UserRole.ADMIN.value:
        return cur_idx <= ORDER_STAGE_INDEX[OrderStatus.ASSIGNED.value]
    return cur_idx <= cutoff_idx


def transition_order_status(
    db: Session,
    order: Order,
    payload: OrderStatusTransitionPayload,
    actor: User,
) -> Order:
    store = get_store_settings(db)
    try:
        target = OrderStatus(payload.status)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown order status '{payload.status}'.",
        ) from exc

    current = OrderStatus(order.status)
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid transition: '{current.value}' -> '{target.value}'.",
        )

    if target == OrderStatus.CANCELLED:
        if not _can_cancel(store, current.value, actor.role):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Order in '{current.value}' cannot be cancelled (cutoff: {store.cancellation_cutoff}).",
            )
        order.status = OrderStatus.CANCELLED.value
        order.cancel_reason = payload.note or f"Cancelled by {actor.role}"
        if order.payment_method == PaymentMethod.RAZORPAY.value and order.payment_status == PaymentStatus.CAPTURED.value:
            order.payment_status = PaymentStatus.REFUND_PENDING.value

    elif target == OrderStatus.ASSIGNED:
        pid = payload.partner_id or order.partner_id
        if not pid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="partner_id is required.")
        return assign_partner_to_order(db, order, pid, actor, payload.note)

    elif target == OrderStatus.OUT_FOR_DELIVERY:
        if not order.partner_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assign a partner before dispatch.")
        if actor.role == UserRole.DELIVERY_PARTNER.value and order.partner_id != actor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your assigned order.")
        order.status = target.value
        order.out_for_delivery_at = datetime.now()
        send_notification(
            db,
            user_id=order.customer_id,
            target_role=UserRole.CUSTOMER.value,
            order_id=order.id,
            title="Out for Delivery",
            body=f"Your FreshKart order {order.id} is on its way!",
        )

    elif target == OrderStatus.DELIVERED:
        if actor.role == UserRole.DELIVERY_PARTNER.value and order.partner_id != actor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your assigned order.")
        # Mandatory COD cash collection gate
        if order.payment_method == PaymentMethod.COD.value:
            tendered = _money(payload.tendered_amount)
            due = _money(order.grand_total)
            if not (payload.cod_collected and payload.cash_confirmed_checkbox and tendered >= due):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"COD cash gate failed: cod_collected=true, cash_confirmed_checkbox=true, "
                        f"and tendered_amount >= ₹{due} are required to complete delivery."
                    ),
                )
            order.cod_collected = 1
            order.cod_tendered = tendered
            order.payment_status = PaymentStatus.CASH_COLLECTED.value
            if payload.cod_handed_over is not None:
                order.cod_handed_over = 1 if payload.cod_handed_over else 0
            if payload.handover_note:
                order.handover_note = payload.handover_note
            pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()
            if pay:
                pay.status = PaymentStatus.CASH_COLLECTED.value
                pay.cod_verified = 1

        order.status = OrderStatus.DELIVERED.value
        order.delivered_at = datetime.now()
        if order.partner_id:
            partner = db.get(User, order.partner_id)
            if partner:
                partner.lifetime_delivered = (partner.lifetime_delivered or 0) + 1
        send_notification(
            db,
            user_id=order.customer_id,
            target_role=UserRole.CUSTOMER.value,
            order_id=order.id,
            title="Order Delivered",
            body=f"Order {order.id} has been delivered. Thank you for shopping with FreshKart!",
        )

    else:
        order.status = target.value

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            status=order.status,
            actor_id=actor.id,
            actor_label=actor.full_name,
            note=payload.note or f"Moved {current.value} -> {order.status}",
        )
    )
    db.commit()
    db.refresh(order)
    return order


def cancel_order(db: Session, order: Order, reason: str, actor: User) -> Order:
    if actor.role == UserRole.DELIVERY_PARTNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Delivery partners cannot cancel orders. Use /delivery/orders/{id}/issue instead.",
        )
    if actor.role == UserRole.CUSTOMER.value and order.customer_id != actor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot cancel another customer's order.")

    payload = OrderStatusTransitionPayload(status=OrderStatus.CANCELLED.value, note=reason)
    return transition_order_status(db, order, payload, actor)


def build_invoice_json(db: Session, order: Order) -> dict:
    store = get_store_settings(db)
    customer = db.get(User, order.customer_id)
    return {
        "invoice_number": f"INV-{order.id}",
        "order_id": order.id,
        "issued_at": (order.delivered_at or order.created_at).isoformat(),
        "store": {
            "name": store.store_name,
            "address": store.store_address,
            "fssai_license": store.fssai_license,
            "hours": store.store_hours,
        },
        "customer": {
            "id": order.customer_id,
            "name": customer.full_name if customer else "",
            "delivery_address": order.address_snapshot_json,
        },
        "line_items": [
            {
                "name": it.product_name_snapshot,
                "unit": it.unit_snapshot,
                "qty": it.qty,
                "unit_price": str(_money(it.unit_price_snapshot)),
                "line_total": str(_money(it.line_total)),
            }
            for it in order.items
        ],
        "totals": {
            "subtotal": str(_money(order.subtotal)),
            "delivery_fee": str(_money(order.delivery_fee)),
            "grand_total": str(_money(order.grand_total)),
            "currency": "INR",
            "tax_display": store.tax_display,
        },
        "payment": {
            "method": order.payment_method,
            "status": order.payment_status,
            "cod_collected": bool(order.cod_collected),
            "cod_tendered": str(_money(order.cod_tendered)),
        },
        "compliance": {
            "fssai_notice": f"FSSAI License No. {store.fssai_license} — Report concerns on Food Safety Connect app.",
            "grievance_officer": store.grievance_officer,
            "grievance_email": store.grievance_email,
            "grievance_phone": store.grievance_phone,
        },
    }
