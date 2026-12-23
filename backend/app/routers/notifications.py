"""In-app notifications list, mark read, mark all read, and FCM token registration."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.system import Notification
from app.models.users import User
from app.schemas.admin import FcmTokenPayload
from app.schemas.common import MessageResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    stmt = select(Notification).where(
        or_(
            Notification.user_id == current_user.id,
            (Notification.user_id.is_(None) & (Notification.target_role == current_user.role)),
        )
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read == 0)
    rows = db.scalars(stmt.order_by(desc(Notification.created_at)).limit(100)).all()
    return [
        {
            "id": n.id,
            "order_id": n.order_id,
            "target_role": n.target_role,
            "title": n.title,
            "body": n.body,
            "is_read": bool(n.is_read),
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.patch("/{notification_id}/read", response_model=MessageResponse)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if notif.user_id not in (None, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    if notif.user_id is None and notif.target_role not in (None, current_user.role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    notif.is_read = 1
    db.commit()
    return MessageResponse(message=f"Notification {notification_id} marked as read.")


@router.post("/read-all", response_model=MessageResponse)
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    rows = db.scalars(
        select(Notification).where(
            Notification.is_read == 0,
            or_(
                Notification.user_id == current_user.id,
                (Notification.user_id.is_(None) & (Notification.target_role == current_user.role)),
            ),
        )
    ).all()
    for n in rows:
        n.is_read = 1
    db.commit()
    return MessageResponse(message=f"Marked {len(rows)} notification(s) as read.")


@router.post("/fcm-token", response_model=MessageResponse)
def register_fcm_token(
    payload: FcmTokenPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    current_user.fcm_token = payload.fcm_token.strip()
    db.commit()
    return MessageResponse(message="FCM device token registered successfully.")
