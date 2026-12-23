"""Payment endpoints: Razorpay order create/verify (Customer/Admin) and ledger/webhook logs (Admin only)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.orders import Order
from app.models.payments import Payment, WebhookEvent
from app.models.users import User
from app.schemas.payments import RazorpayOrderCreatePayload, RazorpayVerifyPayload
from app.services.payment_service import create_razorpay_order, verify_razorpay_payment

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/razorpay/order")
def create_rzp_order(
    payload: RazorpayOrderCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
) -> dict:
    order = db.get(Order, payload.order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if current_user.role == UserRole.CUSTOMER.value and order.customer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your order.")
    return create_razorpay_order(db, order)


@router.post("/razorpay/verify")
def verify_rzp_payment(
    payload: RazorpayVerifyPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.ADMIN)),
) -> dict:
    order = db.get(Order, payload.order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if current_user.role == UserRole.CUSTOMER.value and order.customer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your order.")
    return verify_razorpay_payment(
        db,
        order,
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        current_user,
    )


@router.get("")
def list_payments_ledger(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[dict]:
    rows = db.scalars(select(Payment).order_by(desc(Payment.created_at))).all()
    return [
        {
            "id": p.id,
            "order_id": p.order_id,
            "method": p.method,
            "gateway_order_id": p.gateway_order_id,
            "gateway_payment_id": p.gateway_payment_id,
            "amount": str(p.amount),
            "status": p.status,
            "webhook_verified": p.webhook_verified,
            "cod_verified": (bool(p.cod_verified) if p.cod_verified is not None else None),
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.get("/webhooks")
def list_webhook_logs(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[dict]:
    rows = db.scalars(select(WebhookEvent).order_by(desc(WebhookEvent.received_at))).all()
    return [
        {
            "id": w.id,
            "event_id": w.event_id,
            "event_type": w.event_type,
            "order_id": w.order_id,
            "signature_valid": bool(w.signature_valid),
            "outcome": w.outcome,
            "payload": w.payload_json,
            "received_at": w.received_at.isoformat(),
        }
        for w in rows
    ]
