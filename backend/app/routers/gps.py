"""GPS tracking, 4-role RBAC, geofences, policy, break-glass, playback, and CSV exports."""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.constants import (
    ACTIVE_PARTNER_LOAD_STATUSES,
    OrderStatus,
    STORE_HUB_LAT,
    STORE_HUB_LNG,
    UserRole,
    UserStatus,
)
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.gps import GpsLocation
from app.models.orders import Order
from app.models.store import GpsZone
from app.models.users import User
from app.schemas.gps import BreakGlassPayload, GpsPolicyUpdate, GpsZoneUpdate
from app.services.audit_service import log_audit
from app.services.gps_service import (
    build_fleet_snapshot,
    get_corridor_route,
    get_gps_policy,
    haversine_km,
    latest_ping_for_partner,
    nearest_zone_lookup,
    order_route_breadcrumbs,
)

router = APIRouter(tags=["GPS & Tracking"])


@router.get("/orders/{order_id}/tracking")
def get_order_tracking(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    policy = get_gps_policy(db)

    if current_user.role == UserRole.CUSTOMER.value:
        if order.customer_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your order.")
        if order.status in (OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value):
            return {
                "order_id": order.id,
                "status": order.status,
                "allowed": False,
                "reason": f"Live tracking closed because order is {order.status}.",
            }
        allowed_statuses = (
            [OrderStatus.ASSIGNED.value, OrderStatus.OUT_FOR_DELIVERY.value]
            if policy.customer_see_on_assigned
            else [OrderStatus.OUT_FOR_DELIVERY.value]
        )
        if order.status not in allowed_statuses:
            return {
                "order_id": order.id,
                "status": order.status,
                "allowed": False,
                "reason": "Live rider tracking becomes active once your order is dispatched.",
            }

    elif current_user.role == UserRole.DELIVERY_PARTNER.value:
        if order.partner_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Order not assigned to you.")

    elif current_user.role == UserRole.MANAGER.value:
        if order.status in (OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Managers cannot access archived GPS playback for completed/cancelled orders (Admin only).",
            )

    ping = latest_ping_for_partner(db, order.partner_id) if order.partner_id else None
    partner = db.get(User, order.partner_id) if order.partner_id else None
    dest = order.address_snapshot_json or {}
    dest_lat = float(dest["lat"]) if dest.get("lat") is not None else None
    dest_lng = float(dest["lng"]) if dest.get("lng") is not None else None
    cur_lat = float(ping.lat) if ping is not None else None
    cur_lng = float(ping.lng) if ping is not None else None

    if cur_lat is not None and cur_lng is not None and dest_lat is not None and dest_lng is not None:
        remaining_km = round(haversine_km(cur_lat, cur_lng, dest_lat, dest_lng), 2)
        eta_mins = max(1, int(round((remaining_km / 22.0) * 60))) if remaining_km > 0.1 else 0
    else:
        remaining_km = None
        eta_mins = None

    include_trail = (
        current_user.role == UserRole.ADMIN.value
        or (current_user.role == UserRole.MANAGER.value and bool(policy.manager_see_active_trail))
    )

    return {
        "order_id": order.id,
        "status": order.status,
        "allowed": True,
        "has_live_gps": ping is not None,
        "partner_name": partner.full_name if partner else None,
        "vehicle_info": partner.vehicle_info if partner else None,
        "current_lat": cur_lat,
        "current_lng": cur_lng,
        "speed_kmph": float(ping.speed_kmph) if ping is not None else None,
        "accuracy_m": float(ping.accuracy_m) if ping is not None else None,
        "recorded_at": ping.recorded_at.isoformat() if ping is not None else None,
        "destination_lat": dest_lat,
        "destination_lng": dest_lng,
        "remaining_km": remaining_km,
        "eta_mins": eta_mins,
        "breadcrumbs": order_route_breadcrumbs(db, order.id) if include_trail else [],
    }


@router.get("/gps/fleet")
def get_fleet(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> dict:
    return build_fleet_snapshot(db, current_user)


@router.get("/gps/proximity/{order_id}")
def get_rider_proximity(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.MANAGER, UserRole.ADMIN)),
) -> dict:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    zone = db.get(GpsZone, order.pin)
    snap = order.address_snapshot_json or {}
    dest_lat = float(snap["lat"]) if snap.get("lat") is not None else (float(zone.center_lat) if zone else STORE_HUB_LAT)
    dest_lng = float(snap["lng"]) if snap.get("lng") is not None else (float(zone.center_lng) if zone else STORE_HUB_LNG)

    partners = db.scalars(
        select(User).where(
            User.role == UserRole.DELIVERY_PARTNER.value,
            User.status == UserStatus.ACTIVE.value,
            User.is_available == 1,
        )
    ).all()

    candidates = []
    for p in partners:
        ping = latest_ping_for_partner(db, p.id)
        plat = float(ping.lat) if ping else STORE_HUB_LAT
        plng = float(ping.lng) if ping else STORE_HUB_LNG
        dist_km = round(haversine_km(plat, plng, dest_lat, dest_lng), 2)
        active_count = len(
            db.scalars(
                select(Order.id).where(
                    Order.partner_id == p.id,
                    Order.status.in_(ACTIVE_PARTNER_LOAD_STATUSES),
                )
            ).all()
        )
        candidates.append(
            {
                "partner_id": p.id,
                "full_name": p.full_name,
                "vehicle_info": p.vehicle_info,
                "pin_zones": p.pin_zones_json or [],
                "distance_km": dist_km,
                "active_orders": active_count,
                "lat": plat,
                "lng": plng,
            }
        )

    candidates.sort(key=lambda c: (c["distance_km"], c["active_orders"]))
    return {
        "order_id": order.id,
        "pin": order.pin,
        "destination_lat": dest_lat,
        "destination_lng": dest_lng,
        "candidates": candidates,
    }


@router.get("/gps/playback/{order_id}")
def get_order_playback(
    order_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    crumbs = order_route_breadcrumbs(db, order_id)
    return {
        "order_id": order.id,
        "status": order.status,
        "partner_id": order.partner_id,
        "pin": order.pin,
        "waypoint_count": len(crumbs),
        "waypoints": crumbs,
        "accessed_by": admin.id,
    }


@router.get("/gps/zones")
def list_gps_zones(db: Session = Depends(get_db)) -> list[dict]:
    zones = db.scalars(select(GpsZone).order_by(GpsZone.pin)).all()
    return [
        {
            "pin": z.pin,
            "label": z.label,
            "center_lat": float(z.center_lat),
            "center_lng": float(z.center_lng),
            "radius_km": float(z.radius_km),
            "is_active": bool(z.is_active),
            "color_hex": z.color_hex,
        }
        for z in zones
    ]


@router.put("/gps/zones/{pin}")
def update_gps_zone(
    pin: str,
    payload: GpsZoneUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    zone = db.get(GpsZone, pin)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"GPS zone PIN {pin} not found.")
    old_val = f"radius={zone.radius_km},active={zone.is_active}"
    if payload.label is not None:
        zone.label = payload.label.strip()
    if payload.radius_km is not None:
        zone.radius_km = payload.radius_km
    if payload.is_active is not None:
        zone.is_active = 1 if payload.is_active else 0
    if payload.color_hex is not None:
        zone.color_hex = payload.color_hex.strip()

    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="GPS_ZONE_UPDATED",
        entity=f"gps_zone:{pin}",
        old_value=old_val,
        new_value=f"radius={zone.radius_km},active={zone.is_active}",
    )
    db.commit()
    db.refresh(zone)
    return {
        "pin": zone.pin,
        "label": zone.label,
        "radius_km": float(zone.radius_km),
        "is_active": bool(zone.is_active),
        "color_hex": zone.color_hex,
    }


@router.get("/gps/nearest-zone")
def find_nearest_zone(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    db: Session = Depends(get_db),
) -> dict:
    return nearest_zone_lookup(db, lat, lng)


@router.get("/gps/policy")
def read_gps_policy(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    policy = get_gps_policy(db)
    return {
        "ping_interval_sec": policy.ping_interval_sec,
        "retention_days": policy.retention_days,
        "customer_see_on_assigned": bool(policy.customer_see_on_assigned),
        "manager_see_active_trail": bool(policy.manager_see_active_trail),
        "hide_off_duty_riders": bool(policy.hide_off_duty_riders),
        "admin_break_glass": bool(policy.admin_break_glass),
        "prominent_disclosure_enabled": bool(policy.prominent_disclosure_enabled),
    }


@router.put("/gps/policy")
def update_gps_policy(
    payload: GpsPolicyUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    policy = get_gps_policy(db)
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        if isinstance(val, bool):
            setattr(policy, key, 1 if val else 0)
        else:
            setattr(policy, key, val)
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="GPS_POLICY_UPDATED",
        entity="gps_policy:1",
        new_value=str(data),
    )
    db.commit()
    db.refresh(policy)
    return {
        "ping_interval_sec": policy.ping_interval_sec,
        "retention_days": policy.retention_days,
        "customer_see_on_assigned": bool(policy.customer_see_on_assigned),
        "manager_see_active_trail": bool(policy.manager_see_active_trail),
        "hide_off_duty_riders": bool(policy.hide_off_duty_riders),
        "admin_break_glass": bool(policy.admin_break_glass),
        "prominent_disclosure_enabled": bool(policy.prominent_disclosure_enabled),
    }


@router.post("/gps/break-glass")
def toggle_break_glass(
    payload: BreakGlassPayload,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict:
    policy = get_gps_policy(db)
    old_val = f"break_glass={policy.admin_break_glass},hide_off_duty={policy.hide_off_duty_riders}"
    policy.admin_break_glass = 1 if payload.enabled else 0
    policy.hide_off_duty_riders = 0 if payload.enabled else 1
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="GPS_BREAK_GLASS",
        entity="gps_policy:1",
        old_value=old_val,
        new_value=f"enabled={payload.enabled} | reason={payload.reason}",
    )
    db.commit()
    return {
        "admin_break_glass": bool(policy.admin_break_glass),
        "hide_off_duty_riders": bool(policy.hide_off_duty_riders),
        "reason": payload.reason,
    }


@router.get("/gps/export/fleet")
def export_fleet_csv(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> StreamingResponse:
    rows = db.scalars(select(GpsLocation).order_by(desc(GpsLocation.recorded_at)).limit(1000)).all()
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="GPS_EXPORT",
        entity="gps:fleet_csv",
        new_value=f"Exported {len(rows)} telemetry rows",
    )
    db.commit()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "partner_id", "order_id", "lat", "lng", "speed_kmph", "accuracy_m", "heading_deg", "battery_pct", "signal_label", "recorded_at"])
    for r in rows:
        writer.writerow([
            r.id, r.partner_id, r.order_id or "", r.lat, r.lng,
            r.speed_kmph, r.accuracy_m, r.heading_deg, r.battery_pct,
            r.signal_label, r.recorded_at.isoformat(),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="freshkart_gps_fleet.csv"'},
    )


@router.get("/gps/export/route/{order_id}")
def export_route_csv(
    order_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
) -> StreamingResponse:
    rows = db.scalars(
        select(GpsLocation)
        .where(GpsLocation.order_id == order_id)
        .order_by(GpsLocation.recorded_at, GpsLocation.id)
    ).all()
    log_audit(
        db,
        actor_name=admin.full_name,
        actor_role=admin.role,
        action="GPS_EXPORT",
        entity=f"gps:route:{order_id}",
        new_value=f"Exported {len(rows)} breadcrumb rows",
    )
    db.commit()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "partner_id", "order_id", "lat", "lng", "speed_kmph", "accuracy_m", "heading_deg", "battery_pct", "signal_label", "recorded_at"])
    for r in rows:
        writer.writerow([
            r.id, r.partner_id, r.order_id or "", r.lat, r.lng,
            r.speed_kmph, r.accuracy_m, r.heading_deg, r.battery_pct,
            r.signal_label, r.recorded_at.isoformat(),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="freshkart_route_{order_id}.csv"'},
    )
