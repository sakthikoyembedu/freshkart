"""Admin & Manager operations: KPIs, staff/partner CRUD, customers, reports, CSV exports, audit logs, store settings."""

import csv
import io
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus, UserRole, UserStatus
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.security import hash_password
from app.models.catalog import Product
from app.models.orders import Order
from app.models.payments import Payment, Refund
from app.models.system import AuditLog
from app.models.users import User
from app.schemas.admin import (
    ManagerCreatePayload,
    ManagerUpdatePayload,
    PartnerCreatePayload,
    PartnerUpdatePayload,
    StoreSettingsUpdatePayload,
)
from app.schemas.common import UserPublic
from app.services.audit_service import log_audit
from app.services.order_service import get_store_settings
from app.utils.ids import next_user_id
from app.utils.validators import normalize_indian_phone

router = APIRouter(tags=["Admin & Operations"])


@router.get("/dashboard/kpis")
def dashboard_kpis(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> dict:
    total_orders = int(db.scalar(select(func.count(Order.id))) or 0)
    delivered_orders = int(
        db.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.DELIVERED.value)) or 0
    )
    active_orders = int(
        db.scalar(
            select(func.count(Order.id)).where(
                Order.status.in_(["Confirmed", "Packing", "Assigned", "Out for Delivery"])
            )
        )
        or 0
    )
    gmv = db.scalar(
        select(func.coalesce(func.sum(Order.grand_total), 0)).where(Order.status != OrderStatus.CANCELLED.value)
    ) or Decimal("0.00")
    out_of_stock_skus = int(db.scalar(select(func.count(Product.id)).where(Product.in_stock == 0)) or 0)
    online_riders = int(
        db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.DELIVERY_PARTNER.value,
                User.status == UserStatus.ACTIVE.value,
                User.is_available == 1,
            )
        )
        or 0
    )
    failed_refunds = int(db.scalar(select(func.count(Refund.id)).where(Refund.status == "Failed")) or 0)

    return {
        "viewer_role": current_user.role,
        "total_orders": total_orders,
        "active_orders": active_orders,
        "delivered_orders": delivered_orders,
        "gross_sales_inr": str(Decimal(str(gmv)).quantize(Decimal("0.01"))),
        "out_of_stock_skus": out_of_stock_skus,
        "online_riders": online_riders,
        "failed_refunds": failed_refunds if current_user.role == UserRole.ADMIN.value else None,
    }


@router.get("/admin/customers", response_model=list[UserPublic])
def list_customers(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> list[UserPublic]:
    rows = db.scalars(
        select(User).where(User.role == UserRole.CUSTOMER.value).order_by(User.id)
    ).all()
    return [UserPublic.from_orm_user(u) for u in rows]


# --- Delivery Partners CRUD (Admin only) ---

@router.get("/admin/partners", response_model=list[UserPublic])
def list_partners(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[UserPublic]:
    rows = db.scalars(
        select(User).where(User.role == UserRole.DELIVERY_PARTNER.value).order_by(User.id)
    ).all()
    return [UserPublic.from_orm_user(u) for u in rows]


@router.post("/admin/partners", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_partner(
    payload: PartnerCreatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> UserPublic:
    try:
        phone = normalize_indian_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if db.scalars(select(User).where(User.phone == phone)).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Phone already registered.")

    user = User(
        id=next_user_id(db, User.id, UserRole.DELIVERY_PARTNER.value),
        role=UserRole.DELIVERY_PARTNER.value,
        full_name=payload.full_name.strip(),
        email=(payload.email.strip().lower() if payload.email else None),
        phone=phone,
        password_hash=hash_password(payload.password),
        status=payload.status,
        auth_mode="Phone + Password",
        vehicle_info=payload.vehicle_info.strip(),
        is_available=0,
        pin_zones_json=payload.pin_zones,
    )
    db.add(user)
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="PARTNER_CREATED",
        entity=f"user:{user.id}",
        new_value=f"{user.full_name} ({user.status})",
    )
    db.commit()
    db.refresh(user)
    return UserPublic.from_orm_user(user)


@router.put("/admin/partners/{partner_id}", response_model=UserPublic)
def update_partner(
    partner_id: str,
    payload: PartnerUpdatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> UserPublic:
    user = db.get(User, partner_id)
    if user is None or user.role != UserRole.DELIVERY_PARTNER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
    old_status = user.status
    data = payload.model_dump(exclude_unset=True)
    if "phone" in data and data["phone"]:
        user.phone = normalize_indian_phone(data["phone"])
    if "full_name" in data:
        user.full_name = data["full_name"].strip()
    if "email" in data:
        user.email = data["email"].strip().lower() if data["email"] else None
    if "vehicle_info" in data:
        user.vehicle_info = data["vehicle_info"]
    if "pin_zones" in data:
        user.pin_zones_json = data["pin_zones"]
    if "status" in data:
        user.status = data["status"]
        if data["status"] != UserStatus.ACTIVE.value:
            user.is_available = 0
    if "is_available" in data:
        user.is_available = 1 if data["is_available"] else 0
    if "new_password" in data and data["new_password"]:
        user.password_hash = hash_password(data["new_password"])

    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="PARTNER_UPDATED",
        entity=f"user:{user.id}",
        old_value=f"status={old_status}",
        new_value=f"status={user.status}, available={user.is_available}",
    )
    db.commit()
    db.refresh(user)
    return UserPublic.from_orm_user(user)


# --- Managers CRUD (Admin only) ---

@router.get("/admin/managers", response_model=list[UserPublic])
def list_managers(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[UserPublic]:
    rows = db.scalars(select(User).where(User.role == UserRole.MANAGER.value).order_by(User.id)).all()
    return [UserPublic.from_orm_user(u) for u in rows]


@router.post("/admin/managers", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_manager(
    payload: ManagerCreatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> UserPublic:
    phone = normalize_indian_phone(payload.phone)
    email = payload.email.strip().lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered.")

    user = User(
        id=next_user_id(db, User.id, UserRole.MANAGER.value),
        role=UserRole.MANAGER.value,
        full_name=payload.full_name.strip(),
        email=email,
        phone=phone,
        password_hash=hash_password(payload.password),
        status=payload.status,
        auth_mode="Email + Password",
    )
    db.add(user)
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="MANAGER_CREATED",
        entity=f"user:{user.id}",
        new_value=f"{user.full_name} ({user.status})",
    )
    db.commit()
    db.refresh(user)
    return UserPublic.from_orm_user(user)


@router.put("/admin/managers/{manager_id}", response_model=UserPublic)
def update_manager(
    manager_id: str,
    payload: ManagerUpdatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> UserPublic:
    user = db.get(User, manager_id)
    if user is None or user.role != UserRole.MANAGER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Manager not found.")
    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data:
        user.full_name = data["full_name"].strip()
    if "email" in data:
        user.email = data["email"].strip().lower()
    if "phone" in data and data["phone"]:
        user.phone = normalize_indian_phone(data["phone"])
    if "status" in data:
        user.status = data["status"]
    if "new_password" in data and data["new_password"]:
        user.password_hash = hash_password(data["new_password"])
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="MANAGER_UPDATED",
        entity=f"user:{user.id}",
        new_value=f"status={user.status}",
    )
    db.commit()
    db.refresh(user)
    return UserPublic.from_orm_user(user)


# --- Reports, Exports & Audit Logs (Admin only) ---

@router.get("/admin/reports/summary")
def reports_summary(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    by_status = db.execute(select(Order.status, func.count(Order.id)).group_by(Order.status)).all()
    by_method = db.execute(
        select(Order.payment_method, func.count(Order.id), func.coalesce(func.sum(Order.grand_total), 0)).group_by(Order.payment_method)
    ).all()
    by_pin = db.execute(
        select(Order.pin, func.count(Order.id), func.coalesce(func.sum(Order.grand_total), 0)).group_by(Order.pin)
    ).all()
    return {
        "orders_by_status": {s: int(c) for s, c in by_status},
        "orders_by_payment_method": {
            m: {"count": int(c), "total_inr": str(Decimal(str(t)).quantize(Decimal("0.01")))}
            for m, c, t in by_method
        },
        "orders_by_pin": {
            p: {"count": int(c), "total_inr": str(Decimal(str(t)).quantize(Decimal("0.01")))}
            for p, c, t in by_pin
        },
    }


@router.get("/admin/exports/orders")
def export_orders_csv(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> StreamingResponse:
    rows = db.scalars(select(Order).order_by(desc(Order.created_at))).all()
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="REPORT_EXPORT",
        entity="orders_csv",
        new_value=f"Exported {len(rows)} orders",
    )
    db.commit()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["order_id", "customer_id", "partner_id", "status", "payment_method", "payment_status", "subtotal", "delivery_fee", "grand_total", "pin", "created_at"])
    for o in rows:
        writer.writerow([o.id, o.customer_id, o.partner_id or "", o.status, o.payment_method, o.payment_status, o.subtotal, o.delivery_fee, o.grand_total, o.pin, o.created_at.isoformat()])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="freshkart_orders.csv"'},
    )


@router.get("/admin/audit-logs")
def list_audit_logs(
    limit: int = 100,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> list[dict]:
    rows = db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(min(limit, 500))).all()
    return [
        {
            "id": a.id,
            "actor_name": a.actor_name,
            "actor_role": a.actor_role,
            "action": a.action,
            "entity": a.entity,
            "old_value": a.old_value,
            "new_value": a.new_value,
            "channel": a.channel,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


# --- Store Settings & Compliance ---

@router.get("/admin/settings")
def read_store_settings(
    db: Session = Depends(get_db),
) -> dict:
    s = get_store_settings(db)
    return {
        "store_name": s.store_name,
        "store_address": s.store_address,
        "hub_lat": float(s.hub_lat),
        "hub_lng": float(s.hub_lng),
        "flat_delivery_fee": str(s.flat_delivery_fee),
        "min_order_value": str(s.min_order_value),
        "cancellation_cutoff": s.cancellation_cutoff,
        "max_orders_per_partner": s.max_orders_per_partner,
        "tax_display": s.tax_display,
        "partial_refunds": bool(s.partial_refunds),
        "store_hours": s.store_hours,
        "staff_auth_mode": s.staff_auth_mode,
        "fssai_license": s.fssai_license,
        "grievance_officer": s.grievance_officer,
        "grievance_email": s.grievance_email,
        "grievance_phone": s.grievance_phone,
        "privacy_url": s.privacy_url,
        "terms_url": s.terms_url,
        "refund_policy_url": s.refund_policy_url,
        "delete_account_url": s.delete_account_url,
    }


@router.put("/admin/settings")
def update_store_settings(
    payload: StoreSettingsUpdatePayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    s = get_store_settings(db)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k == "partial_refunds":
            setattr(s, k, 1 if v else 0)
        else:
            setattr(s, k, v)
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="STORE_SETTINGS_UPDATED",
        entity="store_settings:1",
        new_value=str(list(data.keys())),
    )
    db.commit()
    db.refresh(s)
    return read_store_settings(db)
