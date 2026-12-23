"""Immutable audit log writer."""

from sqlalchemy.orm import Session

from app.models.system import AuditLog
from app.utils.ids import next_audit_id


def log_audit(
    db: Session,
    *,
    actor_name: str,
    actor_role: str,
    action: str,
    entity: str,
    old_value: str | None = None,
    new_value: str | None = None,
    channel: str = "API",
) -> AuditLog:
    row = AuditLog(
        id=next_audit_id(),
        actor_name=actor_name[:120],
        actor_role=actor_role[:32],
        action=action[:64],
        entity=entity[:120],
        old_value=(old_value[:255] if old_value is not None else None),
        new_value=(new_value[:255] if new_value is not None else None),
        channel=channel[:48],
    )
    db.add(row)
    return row
