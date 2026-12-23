"""Delivery partner routes: availability, shift logs, queue, start/complete delivery, COD gate, issues, live GPS."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.constants import ACTIVE_PARTNER_LOAD_STATUSES, OrderStatus, UserRole
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.gps import DeliveryIssue, GpsLocation, PartnerShiftLog
from app.models.orders import Order
from app.models.users import User
from app.schemas.delivery import (
    AvailabilityTogglePayload,
    CodCompletePayload,
    DeliveryIssuePayload,
    GpsPingPayload,
)
from app.schemas.orders import OrderResponse, OrderStatusTransitionPayload
from app.services.gps_service import build_navigation_payload
from app.services.notification_service import send_notification
from app.services.order_service import serialize_order, transition_order_status

router = APIRouter(prefix="/delivery", tags=["Delivery Partner"])


def _require_own_order(db: Session, order_id: str, partner: User) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.partner_id != partner.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Order is not assigned to you.")
    return order


@router.patch("/availability")
def toggle_availability(
    payload: AvailabilityTogglePayload,
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> dict:
    partner.is_available = 1 if payload.is_available else 0
    has_ofd = db.scalars(
        select(Order.id).where(
            Order.partner_id == partner.id,
            Order.status == OrderStatus.OUT_FOR_DELIVERY.value,
        )
    ).first() is not None
    gps_active = bool(partner.is_available) or has_ofd

    event_text = payload.note or ("Went Online — ready for dispatch" if payload.is_available else "Went Offline — shift paused")
    db.add(
        PartnerShiftLog(
            partner_id=partner.id,
            event_text=event_text,
            is_available=partner.is_available,
            gps_broadcast_active=1 if gps_active else 0,
        )
    )
    db.commit()
    return {
        "partner_id": partner.id,
        "is_available": bool(partner.is_available),
        "gps_broadcast_active": gps_active,
        "event_text": event_text,
    }


@router.get("/shift-logs")
def list_shift_logs(
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> list[dict]:
    rows = db.scalars(
        select(PartnerShiftLog)
        .where(PartnerShiftLog.partner_id == partner.id)
        .order_by(desc(PartnerShiftLog.created_at))
        .limit(50)
    ).all()
    return [
        {
            "id": r.id,
            "event_text": r.event_text,
            "is_available": bool(r.is_available),
            "gps_broadcast_active": bool(r.gps_broadcast_active),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/orders", response_model=list[OrderResponse])
def assigned_queue(
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> list[OrderResponse]:
    rows = db.scalars(
        select(Order)
        .where(Order.partner_id == partner.id, Order.status.in_(ACTIVE_PARTNER_LOAD_STATUSES))
        .order_by(desc(Order.assigned_at))
    ).all()
    return [serialize_order(db, o) for o in rows]


@router.get("/history", response_model=list[OrderResponse])
def delivery_history(
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> list[OrderResponse]:
    rows = db.scalars(
        select(Order)
        .where(
            Order.partner_id == partner.id,
            Order.status.in_([OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value]),
        )
        .order_by(desc(Order.delivered_at), desc(Order.updated_at))
    ).all()
    return [serialize_order(db, o) for o in rows]


@router.post("/orders/{order_id}/start", response_model=OrderResponse)
def start_delivery(
    order_id: str,
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> OrderResponse:
    order = _require_own_order(db, order_id, partner)
    updated = transition_order_status(
        db,
        order,
        OrderStatusTransitionPayload(status=OrderStatus.OUT_FOR_DELIVERY.value, note="Partner started delivery"),
        partner,
    )
    return serialize_order(db, updated)


@router.post("/orders/{order_id}/complete", response_model=OrderResponse)
def complete_delivery(
    order_id: str,
    payload: CodCompletePayload,
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> OrderResponse:
    order = _require_own_order(db, order_id, partner)
    updated = transition_order_status(
        db,
        order,
        OrderStatusTransitionPayload(
            status=OrderStatus.DELIVERED.value,
            note=payload.note or "Delivered by partner",
            cod_collected=payload.cod_collected,
            tendered_amount=payload.tendered_amount,
            cash_confirmed_checkbox=payload.cash_confirmed_checkbox,
        ),
        partner,
    )
    return serialize_order(db, updated)


@router.post("/orders/{order_id}/issue")
def report_delivery_issue(
    order_id: str,
    payload: DeliveryIssuePayload,
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> dict:
    order = _require_own_order(db, order_id, partner)
    issue = DeliveryIssue(
        order_id=order.id,
        partner_id=partner.id,
        issue_type=payload.issue_type.strip(),
        details=payload.details.strip(),
    )
    db.add(issue)
    send_notification(
        db,
        target_role=UserRole.MANAGER.value,
        order_id=order.id,
        title=f"Delivery Issue: {payload.issue_type}",
        body=f"{partner.full_name} ({partner.id}) on {order.id}: {payload.details}",
    )
    db.commit()
    db.refresh(issue)
    return {
        "id": issue.id,
        "order_id": issue.order_id,
        "issue_type": issue.issue_type,
        "details": issue.details,
        "message": "Issue reported to store managers. Order was not cancelled.",
    }


@router.post("/gps")
def post_live_gps_ping(
    payload: GpsPingPayload,
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> dict:
    has_ofd = db.scalars(
        select(Order.id).where(
            Order.partner_id == partner.id,
            Order.status == OrderStatus.OUT_FOR_DELIVERY.value,
        )
    ).first() is not None

    if not partner.is_available and not has_ofd:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="GPS ping rejected: partner is off-shift and has no active Out for Delivery order.",
        )

    ping = GpsLocation(
        partner_id=partner.id,
        order_id=payload.order_id,
        lat=payload.lat,
        lng=payload.lng,
        speed_kmph=payload.speed_kmph,
        accuracy_m=payload.accuracy_m,
        heading_deg=payload.heading_deg,
        battery_pct=payload.battery_pct,
        signal_label=payload.signal_label,
    )
    db.add(ping)
    db.commit()
    db.refresh(ping)
    return {
        "id": ping.id,
        "partner_id": ping.partner_id,
        "order_id": ping.order_id,
        "lat": float(ping.lat),
        "lng": float(ping.lng),
        "recorded_at": ping.recorded_at.isoformat(),
    }


@router.get("/orders/{order_id}/navigation")
def order_turn_by_turn_navigation(
    order_id: str,
    alt: bool = Query(default=False, description="Set true for alternate traffic reroute corridor"),
    db: Session = Depends(get_db),
    partner: User = Depends(require_roles(UserRole.DELIVERY_PARTNER)),
) -> dict:
    order = _require_own_order(db, order_id, partner)
    if order.status not in ACTIVE_PARTNER_LOAD_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Navigation is only available for active orders (current: {order.status}).",
        )
    return build_navigation_payload(db, order, alt=alt)
