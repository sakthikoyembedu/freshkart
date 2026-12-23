"""Payment, Razorpay webhook verification/deduplication, and idempotent refund engine."""

from decimal import Decimal, ROUND_HALF_UP
import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import OrderStatus, PaymentMethod, PaymentStatus, RefundStatus, UserRole
from app.core.security import verify_hmac_sha256
from app.models.orders import Order, OrderStatusHistory
from app.models.payments import Payment, Refund, WebhookEvent
from app.models.users import User
from app.services.audit_service import log_audit
from app.services.notification_service import send_notification
from app.utils.ids import next_refund_id

logger = logging.getLogger("freshkart.payments")


def _money(val: Decimal | int | float) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def create_razorpay_order(db: Session, order: Order) -> dict:
    settings = get_settings()
    if order.payment_method != PaymentMethod.RAZORPAY.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order payment method is COD, not Razorpay.",
        )
    amount_paise = int(_money(order.grand_total) * 100)
    gateway_order_id = f"order_FK{order.id.split('-')[-1]}"

    if settings.razorpay_live_configured:
        try:
            import razorpay  # type: ignore

            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            rzp_order = client.order.create(
                {"amount": amount_paise, "currency": "INR", "receipt": order.id}
            )
            gateway_order_id = rzp_order["id"]
        except Exception as exc:
            logger.warning("Razorpay SDK call failed (%s); falling back to local mock order.", exc)

    pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()
    if pay:
        pay.gateway_order_id = gateway_order_id
        db.commit()

    return {
        "order_id": order.id,
        "gateway_order_id": gateway_order_id,
        "amount_paise": amount_paise,
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID or "rzp_test_mock_freshkart",
        "mock_mode": not settings.razorpay_live_configured,
    }


def verify_razorpay_payment(
    db: Session,
    order: Order,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    actor: User,
) -> dict:
    settings = get_settings()
    payload = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    secret = settings.RAZORPAY_KEY_SECRET or settings.RAZORPAY_WEBHOOK_SECRET

    # Allow explicit mock signature only when live Razorpay keys are not set
    mock_ok = (not settings.razorpay_live_configured) and razorpay_signature == "mock_valid_signature"
    if not (mock_ok or verify_hmac_sha256(secret, payload, razorpay_signature)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay payment signature.",
        )

    order.payment_status = PaymentStatus.CAPTURED.value
    if order.status == OrderStatus.PAYMENT_PENDING.value:
        order.status = OrderStatus.CONFIRMED.value
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                status=OrderStatus.CONFIRMED.value,
                actor_id=actor.id,
                actor_label=actor.full_name,
                note=f"Razorpay payment verified ({razorpay_payment_id})",
            )
        )

    pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()
    if pay:
        pay.gateway_order_id = razorpay_order_id
        pay.gateway_payment_id = razorpay_payment_id
        pay.status = PaymentStatus.CAPTURED.value
        pay.webhook_verified = "Verified"

    db.commit()
    return {
        "verified": True,
        "order_id": order.id,
        "status": order.status,
        "payment_status": order.payment_status,
        "gateway_payment_id": razorpay_payment_id,
    }


def process_razorpay_webhook(
    db: Session,
    raw_body: bytes,
    signature_header: str | None,
    payload: dict,
    event_id_header: str | None = None,
) -> tuple[int, dict]:
    """Verify HMAC SHA-256 signature and enforce unique event_id deduplication."""
    settings = get_settings()
    event_id = (
        event_id_header
        or payload.get("event_id")
        or payload.get("id")
        or f"evt_{uuid.uuid4().hex[:12]}"
    )
    event_type = str(payload.get("event", "unknown"))

    # Extract order_id from standard or simplified Razorpay webhook payloads
    order_id = payload.get("order_id")
    if not order_id:
        entity = (
            payload.get("payload", {})
            .get("payment", {})
            .get("entity", {})
        )
        order_id = entity.get("notes", {}).get("order_id") or entity.get("receipt")

    sig_valid = verify_hmac_sha256(settings.RAZORPAY_WEBHOOK_SECRET, raw_body, signature_header)

    if not sig_valid:
        # Log rejected attempts under a distinct key so a forged replay can never
        # block a genuine signed Razorpay webhook with the same event_id.
        bad_event_id = f"{event_id[:48]}_bad_{uuid.uuid4().hex[:6]}"
        db.add(
            WebhookEvent(
                event_id=bad_event_id[:64],
                event_type=event_type[:64],
                order_id=order_id,
                signature_valid=0,
                outcome="invalid_signature_rejected",
                payload_json=payload,
            )
        )
        db.commit()
        return 400, {"status": "invalid_signature", "event_id": event_id}

    # Duplicate callback protection via event_id UNIQUE constraint (verified events only)
    existing = db.scalars(
        select(WebhookEvent).where(
            WebhookEvent.event_id == event_id,
            WebhookEvent.signature_valid == 1,
        )
    ).first()
    if existing is not None:
        return 200, {"status": "duplicate_ignored", "event_id": event_id}

    outcome = "processed"
    if order_id and event_type == "payment.captured":
        order = db.get(Order, order_id)
        if order:
            order.payment_status = PaymentStatus.CAPTURED.value
            if order.status == OrderStatus.PAYMENT_PENDING.value:
                order.status = OrderStatus.CONFIRMED.value
                db.add(
                    OrderStatusHistory(
                        order_id=order.id,
                        status=OrderStatus.CONFIRMED.value,
                        actor_id=None,
                        actor_label="Razorpay Webhook",
                        note=f"Captured via webhook {event_id}",
                    )
                )
            pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()
            if pay:
                pay.status = PaymentStatus.CAPTURED.value
                pay.webhook_verified = "Verified"
        else:
            outcome = "order_not_found"

    db.add(
        WebhookEvent(
            event_id=event_id[:64],
            event_type=event_type[:64],
            order_id=order_id,
            signature_valid=1,
            outcome=outcome,
            payload_json=payload,
        )
    )
    db.commit()
    return 200, {"status": outcome, "event_id": event_id, "order_id": order_id}


def initiate_refund(
    db: Session,
    *,
    order_id: str,
    amount: Decimal,
    refund_type: str,
    reason: str,
    actor: User,
    idempotency_key: str | None = None,
) -> tuple[Refund, bool]:
    """Create a refund idempotently. Returns (refund, created_new)."""
    key = idempotency_key or f"rfnd_idem_{order_id}_{refund_type.lower()}_{uuid.uuid4().hex[:6]}"
    existing = db.scalars(select(Refund).where(Refund.idempotency_key == key)).first()
    if existing is not None:
        return existing, False

    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    amt = _money(amount)
    if amt > _money(order.grand_total):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund ₹{amt} exceeds order grand total ₹{order.grand_total}.",
        )

    customer = db.get(User, order.customer_id)
    pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()

    refund_id = next_refund_id(db, Refund.id)
    rzp_refund_id = f"rfnd_FK{refund_id.split('-')[-1]}ok"
    refund = Refund(
        id=refund_id,
        order_id=order.id,
        payment_id=pay.id if pay else None,
        customer_name=customer.full_name if customer else order.customer_id,
        amount=amt,
        refund_type=refund_type,
        reason=reason,
        idempotency_key=key,
        razorpay_refund_id=rzp_refund_id,
        status=RefundStatus.COMPLETED.value,
    )
    db.add(refund)

    if refund_type == "Full":
        order.payment_status = PaymentStatus.REFUNDED.value
        if pay:
            pay.status = PaymentStatus.REFUNDED.value

    log_audit(
        db,
        actor_name=actor.full_name,
        actor_role=actor.role,
        action="REFUND_COMPLETED",
        entity=f"refund:{refund.id}",
        old_value=None,
        new_value=f"Completed (₹{amt} {refund_type})",
    )
    send_notification(
        db,
        user_id=order.customer_id,
        target_role=UserRole.CUSTOMER.value,
        order_id=order.id,
        title=f"Refund Processed: ₹{amt}",
        body=f"{refund_type} refund {refund.id} completed for order {order.id}.",
    )
    db.commit()
    db.refresh(refund)
    return refund, True


def retry_refund_idempotent(db: Session, refund: Refund, actor: User) -> tuple[Refund, bool]:
    """Retry a Failed/Pending refund reusing its exact idempotency_key (never duplicates)."""
    if refund.status == RefundStatus.COMPLETED.value:
        return refund, False

    old_status = refund.status
    refund.status = RefundStatus.COMPLETED.value
    if not refund.razorpay_refund_id:
        refund.razorpay_refund_id = f"rfnd_FK{refund.id.replace('REF-', '')}retry"

    order = db.get(Order, refund.order_id)
    if order and refund.refund_type == "Full":
        order.payment_status = PaymentStatus.REFUNDED.value
        pay = db.scalars(select(Payment).where(Payment.order_id == order.id)).first()
        if pay:
            pay.status = PaymentStatus.REFUNDED.value

    log_audit(
        db,
        actor_name=actor.full_name,
        actor_role=actor.role,
        action="REFUND_RETRY_COMPLETED",
        entity=f"refund:{refund.id}",
        old_value=old_status,
        new_value=f"Completed (same key={refund.idempotency_key})",
    )
    send_notification(
        db,
        target_role=UserRole.ADMIN.value,
        order_id=refund.order_id,
        title=f"Refund Retry Succeeded: {refund.id}",
        body=f"₹{refund.amount} completed via idempotency_key={refund.idempotency_key}.",
    )
    db.commit()
    db.refresh(refund)
    return refund, True
