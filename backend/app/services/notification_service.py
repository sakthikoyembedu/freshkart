"""Local-safe notification & FCM push alert stub (writes DB row + console log)."""

import logging

from sqlalchemy.orm import Session

from app.models.system import Notification
from app.utils.ids import next_notification_id

logger = logging.getLogger("freshkart.notifications")


def send_notification(
    db: Session,
    *,
    title: str,
    body: str,
    user_id: str | None = None,
    target_role: str | None = None,
    order_id: str | None = None,
) -> Notification:
    notif = Notification(
        id=next_notification_id(),
        user_id=user_id,
        target_role=target_role,
        order_id=order_id,
        title=title[:140],
        body=body,
        is_read=0,
    )
    db.add(notif)
    logger.info(
        "[FCM-STUB] to_user=%s to_role=%s order=%s | %s — %s",
        user_id or "-",
        target_role or "-",
        order_id or "-",
        title,
        body,
    )
    return notif
