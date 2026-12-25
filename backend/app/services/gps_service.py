"""GPS tracking, Haversine/ETA math, Chennai turn-by-turn routes, and 4-role RBAC logic."""

from datetime import datetime, timedelta
import math
from urllib.parse import quote_plus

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
from app.models.gps import GpsLocation
from app.models.orders import Order
from app.models.store import GpsPolicy, GpsZone
from app.models.users import User

# Realistic Chennai corridor routes from FreshKart Hub (13.0850, 80.2101) for all 5 PIN zones
CHENNAI_CORRIDORS: dict[str, dict] = {
    "600040": {
        "primary": {
            "label": "2nd Avenue → 11th Main Rd (Anna Nagar West)",
            "traffic": ["clear", "clear", "moderate"],
            "points": [
                [13.0850, 80.2101],
                [13.0856, 80.2078],
                [13.0862, 80.2054],
                [13.0868, 80.2035],
            ],
            "steps": [
                "Head west on 2nd Avenue from FreshKart Hub",
                "Continue straight past Thirumangalam Metro plaza",
                "Turn right onto 11th Main Road, Anna Nagar West",
                "Arrive at customer doorstep",
            ],
        },
        "alt": {
            "label": "100 Ft Rd → Park Rd Bypass (Alt)",
            "traffic": ["clear", "moderate", "clear"],
            "points": [
                [13.0850, 80.2101],
                [13.0830, 80.2065],
                [13.0849, 80.2030],
                [13.0868, 80.2035],
            ],
            "steps": [
                "Exit south onto Inner Ring Rd service lane",
                "Bear right onto Park Road",
                "Turn left to rejoin 11th Main Road",
                "Arrive at customer doorstep",
            ],
        },
    },
    "600099": {
        "primary": {
            "label": "Inner Ring Rd (NH-48) → Retteri → Kolathur",
            "traffic": ["clear", "moderate", "heavy"],
            "points": [
                [13.0850, 80.2101],
                [13.0962, 80.2118],
                [13.1095, 80.2130],
                [13.1244, 80.2116],
            ],
            "steps": [
                "Head north on Jawaharlal Nehru Rd (100 Ft Rd)",
                "Pass Villivakkam flyover towards Retteri Junction",
                "Take service exit onto Balaji Nagar 2nd Street, Kolathur",
                "Arrive at customer doorstep",
            ],
        },
        "alt": {
            "label": "New Avadi Rd → Paper Mills Rd (Alt)",
            "traffic": ["clear", "clear", "moderate"],
            "points": [
                [13.0850, 80.2101],
                [13.0940, 80.2225],
                [13.1120, 80.2190],
                [13.1244, 80.2116],
            ],
            "steps": [
                "Head northeast via ICF Link Road",
                "Merge onto Paper Mills Road past Perambur Loco",
                "Turn left toward Retteri & Balaji Nagar",
                "Arrive at customer doorstep",
            ],
        },
    },
    "600010": {
        "primary": {
            "label": "2nd Avenue → Poonamallee High Rd → Kilpauk",
            "traffic": ["clear", "moderate", "moderate"],
            "points": [
                [13.0850, 80.2101],
                [13.0842, 80.2205],
                [13.0819, 80.2298],
                [13.0789, 80.2412],
            ],
            "steps": [
                "Head east on 2nd Avenue toward Anna Nagar Roundtana",
                "Continue straight onto Poonamallee High Rd past Aminjikarai",
                "Turn left onto Ormes Road, Kilpauk",
                "Arrive near Kilpauk Water Tank",
            ],
        },
        "alt": {
            "label": "New Avadi Rd Corridor (Alt)",
            "traffic": ["clear", "clear", "clear"],
            "points": [
                [13.0850, 80.2101],
                [13.0875, 80.2230],
                [13.0835, 80.2355],
                [13.0789, 80.2412],
            ],
            "steps": [
                "Take 6th Avenue toward Shenoy Nagar",
                "Merge onto New Avadi Road past KMC",
                "Turn right onto Ormes Road",
                "Arrive at customer doorstep",
            ],
        },
    },
    "600018": {
        "primary": {
            "label": "Nelson Manickam Rd → Gemini Flyover → TTK Rd",
            "traffic": ["clear", "heavy", "moderate"],
            "points": [
                [13.0850, 80.2101],
                [13.0680, 80.2285],
                [13.0490, 80.2442],
                [13.0338, 80.2544],
            ],
            "steps": [
                "Head southeast via Anna Arch onto Nelson Manickam Rd",
                "Merge onto Anna Salai (Mount Rd) toward Gemini Flyover",
                "Turn onto TTK Road, Alwarpet",
                "Arrive near Crowne Plaza Signal",
            ],
        },
        "alt": {
            "label": "Nungambakkam High Rd → Eldams Rd (Alt)",
            "traffic": ["clear", "moderate", "clear"],
            "points": [
                [13.0850, 80.2101],
                [13.0660, 80.2350],
                [13.0462, 80.2512],
                [13.0338, 80.2544],
            ],
            "steps": [
                "Head east to Sterling Road",
                "Continue onto Nungambakkam High Rd & Kodambakkam High Rd",
                "Turn right onto Eldams Road into Alwarpet",
                "Arrive at customer doorstep",
            ],
        },
    },
    "600028": {
        "primary": {
            "label": "Anna Salai → Luz Corner → Norton Rd, Mandaveli",
            "traffic": ["clear", "moderate", "heavy"],
            "points": [
                [13.0850, 80.2101],
                [13.0630, 80.2360],
                [13.0420, 80.2535],
                [13.0259, 80.2642],
            ],
            "steps": [
                "Head southeast on Nelson Manickam Rd",
                "Continue via Royapettah High Rd toward Luz Corner",
                "Take RK Mutt Rd south to Norton Road, Mandaveli",
                "Arrive near Kapaleeshwarar Tank West",
            ],
        },
        "alt": {
            "label": "TTK Rd → Music Academy → Mandaveli (Alt)",
            "traffic": ["clear", "clear", "moderate"],
            "points": [
                [13.0850, 80.2101],
                [13.0580, 80.2390],
                [13.0375, 80.2572],
                [13.0259, 80.2642],
            ],
            "steps": [
                "Take Poonamallee High Rd & College Rd",
                "Follow TTK Rd south past Music Academy",
                "Turn left onto St Mary's Rd into Mandaveli",
                "Arrive at customer doorstep",
            ],
        },
    },
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lng2 - lng1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return round((math.degrees(math.atan2(y, x)) + 360) % 360, 1)


def get_corridor_route(pin: str, alt: bool = False) -> dict:
    corridor = CHENNAI_CORRIDORS.get(pin) or CHENNAI_CORRIDORS["600040"]
    key = "alt" if alt else "primary"
    return corridor[key]


def get_gps_policy(db: Session) -> GpsPolicy:
    policy = db.get(GpsPolicy, 1)
    if policy is None:
        policy = GpsPolicy(id=1)
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


def latest_ping_for_partner(db: Session, partner_id: str) -> GpsLocation | None:
    return db.scalars(
        select(GpsLocation)
        .where(GpsLocation.partner_id == partner_id)
        .order_by(desc(GpsLocation.recorded_at), desc(GpsLocation.id))
        .limit(1)
    ).first()


def order_route_breadcrumbs(db: Session, order_id: str) -> list[dict]:
    rows = db.scalars(
        select(GpsLocation)
        .where(GpsLocation.order_id == order_id)
        .order_by(GpsLocation.recorded_at, GpsLocation.id)
    ).all()
    return [
        {
            "lat": float(p.lat),
            "lng": float(p.lng),
            "speed_kmph": float(p.speed_kmph),
            "accuracy_m": float(p.accuracy_m),
            "heading_deg": float(p.heading_deg),
            "battery_pct": p.battery_pct,
            "signal_label": p.signal_label,
            "recorded_at": p.recorded_at.isoformat(),
        }
        for p in rows
    ]


def build_navigation_payload(db: Session, order: Order, alt: bool = False) -> dict:
    snap = order.address_snapshot_json or {}
    dest_lat = float(snap["lat"]) if snap.get("lat") is not None else None
    dest_lng = float(snap["lng"]) if snap.get("lng") is not None else None

    # Only use curated Chennai corridor labels when the order truly sits inside that Chennai PIN zone
    in_chennai_zone = order.pin in CHENNAI_CORRIDORS
    if in_chennai_zone and dest_lat is not None and dest_lng is not None:
        in_chennai_zone = haversine_km(STORE_HUB_LAT, STORE_HUB_LNG, dest_lat, dest_lng) <= 15.0

    last_ping = latest_ping_for_partner(db, order.partner_id) if order.partner_id else None
    has_live_gps = last_ping is not None
    cur_lat = float(last_ping.lat) if last_ping else None
    cur_lng = float(last_ping.lng) if last_ping else None

    if in_chennai_zone:
        route = get_corridor_route(order.pin, alt=alt)
        route_label = route["label"]
        traffic = route["traffic"]
        steps = route["steps"]
        points = route["points"]
        if dest_lat is None or dest_lng is None:
            dest_lat, dest_lng = points[-1]
        else:
            points = [*points[:-1], [dest_lat, dest_lng]]
        if not has_live_gps:
            points = [[dest_lat, dest_lng]]
            traffic = []
            steps = []
    else:
        route_label = "Alternate road route (OSRM)" if alt else "Live road route (OSRM)"
        traffic = []
        steps = []
        if has_live_gps and dest_lat is not None and dest_lng is not None:
            points = [[cur_lat, cur_lng], [dest_lat, dest_lng]]
        elif dest_lat is not None and dest_lng is not None:
            points = [[dest_lat, dest_lng]]
        else:
            points = []

    if has_live_gps and dest_lat is not None and dest_lng is not None:
        remaining_km = round(haversine_km(cur_lat, cur_lng, dest_lat, dest_lng), 2)
        avg_speed_kmph = 24.0 if alt else 22.0
        eta_mins = max(1, int(math.ceil((remaining_km / avg_speed_kmph) * 60))) if remaining_km > 0.1 else 0
        arrival_clock = (datetime.now() + timedelta(minutes=eta_mins)).strftime("%I:%M %p")
        bearing_deg = compute_bearing_deg(cur_lat, cur_lng, dest_lat, dest_lng)
        arrived = remaining_km <= 0.15
    else:
        remaining_km = None
        eta_mins = None
        arrival_clock = None
        bearing_deg = None
        arrived = False

    if dest_lat is not None and dest_lng is not None:
        dest_q = f"{dest_lat},{dest_lng}"
    else:
        addr_text = ", ".join(filter(None, [snap.get("line1"), snap.get("city"), order.pin]))
        dest_q = quote_plus(addr_text or order.pin or "")

    origin_q = f"&origin={cur_lat},{cur_lng}" if has_live_gps else ""
    google_maps_url = (
        f"https://www.google.com/maps/dir/?api=1{origin_q}&destination={dest_q}&travelmode=two-wheeler"
    )
    cod_due = float(order.grand_total) if order.payment_method == "COD" and not order.cod_collected else 0.0

    return {
        "order_id": order.id,
        "status": order.status,
        "has_live_gps": has_live_gps,
        "route_label": route_label,
        "is_alt": alt,
        "points": points,
        "traffic": traffic,
        "steps": steps,
        "current_lat": cur_lat,
        "current_lng": cur_lng,
        "destination_lat": dest_lat,
        "destination_lng": dest_lng,
        "speed_kmph": float(last_ping.speed_kmph) if last_ping else None,
        "accuracy_m": float(last_ping.accuracy_m) if last_ping else None,
        "recorded_at": last_ping.recorded_at.isoformat() if last_ping else None,
        "bearing_deg": bearing_deg,
        "remaining_km": remaining_km,
        "eta_mins": eta_mins,
        "arrival_clock": arrival_clock,
        "google_maps_url": google_maps_url,
        "cod_amount_due": cod_due,
        "arrived": arrived,
    }


def build_fleet_snapshot(db: Session, viewer: User) -> dict:
    """Return fleet telemetry with strict off-duty masking & break-glass RBAC."""
    policy = get_gps_policy(db)
    partners = db.scalars(
        select(User).where(User.role == UserRole.DELIVERY_PARTNER.value).order_by(User.id)
    ).all()

    can_break_glass = (
        viewer.role == UserRole.ADMIN.value
        and bool(policy.admin_break_glass)
        and not bool(policy.hide_off_duty_riders)
    )
    show_trails = (viewer.role == UserRole.ADMIN.value) or bool(policy.manager_see_active_trail)

    riders = []
    for p in partners:
        active_order = db.scalars(
            select(Order)
            .where(Order.partner_id == p.id, Order.status.in_(ACTIVE_PARTNER_LOAD_STATUSES))
            .order_by(desc(Order.updated_at))
            .limit(1)
        ).first()
        is_on_duty = (p.status == UserStatus.ACTIVE.value) and bool(p.is_available)
        masked = (not is_on_duty) and (not can_break_glass)

        if masked:
            riders.append(
                {
                    "partner_id": p.id,
                    "full_name": p.full_name,
                    "status": p.status,
                    "is_available": bool(p.is_available),
                    "vehicle_info": p.vehicle_info,
                    "pin_zones": p.pin_zones_json or [],
                    "active_order_id": active_order.id if active_order else None,
                    "masked": True,
                    "mask_reason": "Off-duty/deactivated rider hidden by GPS privacy policy",
                    "lat": None,
                    "lng": None,
                    "speed_kmph": None,
                    "battery_pct": None,
                    "signal_label": None,
                    "trail": [],
                }
            )
            continue

        ping = latest_ping_for_partner(db, p.id)
        trail = []
        if show_trails and active_order:
            trail = order_route_breadcrumbs(db, active_order.id)

        riders.append(
            {
                "partner_id": p.id,
                "full_name": p.full_name,
                "status": p.status,
                "is_available": bool(p.is_available),
                "vehicle_info": p.vehicle_info,
                "pin_zones": p.pin_zones_json or [],
                "active_order_id": active_order.id if active_order else None,
                "masked": False,
                "mask_reason": None,
                "has_live_gps": ping is not None,
                "lat": float(ping.lat) if ping else None,
                "lng": float(ping.lng) if ping else None,
                "speed_kmph": float(ping.speed_kmph) if ping else 0.0,
                "battery_pct": ping.battery_pct if ping else None,
                "signal_label": ping.signal_label if ping else "No GPS fix yet",
                "recorded_at": ping.recorded_at.isoformat() if ping else None,
                "trail": trail,
            }
        )

    return {
        "viewer_role": viewer.role,
        "hide_off_duty_riders": bool(policy.hide_off_duty_riders),
        "admin_break_glass": bool(policy.admin_break_glass),
        "manager_see_active_trail": bool(policy.manager_see_active_trail),
        "riders": riders,
    }


def nearest_zone_lookup(db: Session, lat: float, lng: float) -> dict:
    """All locations are serviceable — zero geofence restriction."""
    zones = db.scalars(select(GpsZone)).all()
    if not zones:
        return {"nearest_zone": None, "distance_km": 0.0, "is_serviceable": True}

    best_zone = None
    best_dist = float("inf")
    for z in zones:
        d = haversine_km(lat, lng, float(z.center_lat), float(z.center_lng))
        if d < best_dist:
            best_dist = d
            best_zone = z

    return {
        "nearest_zone": {
            "pin": best_zone.pin,
            "label": best_zone.label,
            "center_lat": float(best_zone.center_lat),
            "center_lng": float(best_zone.center_lng),
            "radius_km": float(best_zone.radius_km),
            "is_active": True,
        },
        "distance_km": round(best_dist, 2),
        "is_serviceable": True,
    }
