"""Sequential & collision-safe string primary key generators."""

import re
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session


def _next_numeric_suffix(
    db: Session,
    column,
    prefix: str,
    width: int = 3,
    default_start: int = 1,
) -> str:
    ids = db.scalars(select(column).where(column.like(f"{prefix}%"))).all()
    max_num = default_start - 1
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    for val in ids:
        if not val:
            continue
        match = pattern.match(str(val))
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"{prefix}{max_num + 1:0{width}d}"


def next_order_id(db: Session, model_col) -> str:
    year = datetime.now().year
    prefix = f"ORD-{year}-"
    return _next_numeric_suffix(db, model_col, prefix, width=4, default_start=1050)


def next_product_id(db: Session, model_col) -> str:
    return _next_numeric_suffix(db, model_col, "PRD-", width=3, default_start=15)


def next_user_id(db: Session, model_col, role: str) -> str:
    prefix_map = {
        "ADMIN": ("ADM-", 2, 2),
        "MANAGER": ("MGR-", 2, 4),
        "DELIVERY_PARTNER": ("DP-", 3, 105),
        "CUSTOMER": ("CUS-", 3, 206),
    }
    prefix, width, start = prefix_map.get(role, ("USR-", 3, 1))
    return _next_numeric_suffix(db, model_col, prefix, width=width, default_start=start)


def next_address_id(user_id: str) -> str:
    short = uuid.uuid4().hex[:4].upper()
    return f"ADR-{user_id.replace('CUS-', '')}-{short}"


def next_payment_id(order_id: str) -> str:
    suffix = order_id.split("-")[-1] if "-" in order_id else uuid.uuid4().hex[:4].upper()
    return f"PAY-{suffix}-{uuid.uuid4().hex[:3].upper()}"


def next_refund_id(db: Session, model_col) -> str:
    return _next_numeric_suffix(db, model_col, "REF-", width=3, default_start=403)


def next_notification_id() -> str:
    return f"NTF-{uuid.uuid4().hex[:8].upper()}"


def next_audit_id() -> str:
    return f"AUD-{uuid.uuid4().hex[:8].upper()}"
