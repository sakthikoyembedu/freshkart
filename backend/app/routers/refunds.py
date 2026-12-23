"""Admin-only refund listing, initiation, and idempotent retry endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.payments import Refund
from app.models.users import User
from app.schemas.payments import RefundCreatePayload
from app.services.payment_service import initiate_refund, retry_refund_idempotent

router = APIRouter(prefix="/refunds", tags=["Refunds"])


def _serialize_refund(r: Refund) -> dict:
    return {
        "id": r.id,
        "order_id": r.order_id,
        "payment_id": r.payment_id,
        "customer_name": r.customer_name,
        "amount": str(r.amount),
        "refund_type": r.refund_type,
        "reason": r.reason,
        "idempotency_key": r.idempotency_key,
        "razorpay_refund_id": r.razorpay_refund_id,
        "status": r.status,
        "created_at": r.created_at.isoformat(),
        "updated_at": r.updated_at.isoformat(),
    }


@router.get("")
def list_refunds(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[dict]:
    rows = db.scalars(select(Refund).order_by(desc(Refund.created_at))).all()
    return [_serialize_refund(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_refund(
    payload: RefundCreatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    refund, created_new = initiate_refund(
        db,
        order_id=payload.order_id,
        amount=payload.amount,
        refund_type=payload.refund_type,
        reason=payload.reason,
        actor=admin,
        idempotency_key=payload.idempotency_key,
    )
    data = _serialize_refund(refund)
    data["idempotent_replay"] = not created_new
    return data


@router.post("/{refund_id}/retry")
def retry_refund(
    refund_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    refund = db.get(Refund, refund_id)
    if refund is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Refund not found.")
    updated, retried = retry_refund_idempotent(db, refund, admin)
    data = _serialize_refund(updated)
    data["retried"] = retried
    return data
