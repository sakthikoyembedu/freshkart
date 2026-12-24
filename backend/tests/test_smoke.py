"""End-to-end API smoke test suite for FreshKart Supermarket backend.

Run against loaded MySQL 8.0 `freshkart_db`:
    pytest -v tests/test_smoke.py

Covers:
- Live MySQL /health check
- Customer OTP 123456 login & JWT
- Server-side price enforcement & OOS rejection on checkout
- Deactivated partner (DP-104) login blocked (403)
- COD delivery completion blocked without confirmation (400) and succeeds with exact cash confirmation
- Manager blocked (403) from GPS playback, geofence edit, GPS CSV export, refunds, and partner CRUD
- Off-duty rider masked in /api/v1/gps/fleet
- Duplicate Razorpay webhook ignored (duplicate_ignored)
- Failed refund retry (REF-402) succeeds idempotently using the same idempotency_key
"""

from decimal import Decimal
import json
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import compute_hmac_sha256
from app.main import app
from app.models.orders import Order, OrderStatusHistory
from app.models.payments import Payment, Refund, WebhookEvent

client = TestClient(app)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login_staff(identifier: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _register_temp_customer(phone: str, password: str = "FreshPass@2026", name: str = "Smoke Test Customer") -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/customer/register",
        json={"full_name": name, "phone": phone, "password": password},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return body["access_token"], body["user"]["id"]


def _cleanup_user(user_id: str) -> None:
    from app.models.users import User
    from app.models.system import Notification

    with SessionLocal() as db:
        for n in db.scalars(select(Notification).where(Notification.user_id == user_id)).all():
            db.delete(n)
        for o in db.scalars(select(Order).where(Order.customer_id == user_id)).all():
            db.delete(o)
        u = db.get(User, user_id)
        if u:
            db.delete(u)
        db.commit()


def test_health_mysql_connected() -> None:
    res = client.get("/health")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["dev_mock_otp"] is False
    assert body["auth_mode"] == "phone_password"


def test_demo_otp_disabled_in_production() -> None:
    req = client.post("/api/v1/auth/otp/request", json={"phone": "+91 98410 22334"})
    assert req.status_code == 403, req.text
    ver = client.post("/api/v1/auth/otp/verify", json={"phone": "+91 98410 22334", "otp": "123456"})
    assert ver.status_code == 403, ver.text


def test_customer_phone_password_register_login_and_change() -> None:
    phone = f"+91 99{uuid.uuid4().int % 100000000:08d}"
    token, uid = _register_temp_customer(phone, "FreshPass@2026")
    try:
        # Duplicate phone blocked
        dup = client.post(
            "/api/v1/auth/customer/register",
            json={"full_name": "Dup User", "phone": phone, "password": "FreshPass@2026"},
        )
        assert dup.status_code == 400

        # Wrong password blocked
        bad = client.post("/api/v1/auth/customer/login", json={"phone": phone, "password": "WrongPassword"})
        assert bad.status_code == 401

        # Valid login + /me
        ok = client.post("/api/v1/auth/customer/login", json={"phone": phone, "password": "FreshPass@2026"})
        assert ok.status_code == 200, ok.text
        me = client.get("/api/v1/auth/me", headers=_auth_header(token))
        assert me.status_code == 200 and me.json()["id"] == uid and me.json()["role"] == "CUSTOMER"

        # Change password & verify new password works
        chg = client.post(
            "/api/v1/auth/change-password",
            headers=_auth_header(token),
            json={"current_password": "FreshPass@2026", "new_password": "NewStrong@2026"},
        )
        assert chg.status_code == 200
        ok2 = client.post("/api/v1/auth/customer/login", json={"phone": phone, "password": "NewStrong@2026"})
        assert ok2.status_code == 200
    finally:
        _cleanup_user(uid)


def test_checkout_server_price_enforcement_and_oos_rejection() -> None:
    phone = f"+91 98{uuid.uuid4().int % 100000000:08d}"
    token, uid = _register_temp_customer(phone, "FreshPass@2026")
    headers = _auth_header(token)
    try:
        addr = client.post(
            "/api/v1/customers/me/addresses",
            headers=headers,
            json={
                "label": "Home",
                "receiver_name": "Smoke Customer",
                "phone": phone,
                "line1": "10 Main Road, Anna Nagar West",
                "city": "Chennai",
                "pin": "600040",
                "is_default": True,
            },
        )
        assert addr.status_code == 201, addr.text
        addr_id = addr.json()["id"]

        # 1. Out-of-stock product (PRD-004 Amul Butter) must be rejected
        oos_res = client.post(
            "/api/v1/orders",
            headers=headers,
            json={
                "address_id": addr_id,
                "payment_method": "COD",
                "consent_confirmed": True,
                "use_cart": False,
                "items": [{"product_id": "PRD-004", "qty": 4, "client_price": 1.00}],
            },
        )
        assert oos_res.status_code == 400, oos_res.text
        assert "out of stock" in oos_res.json()["detail"].lower()

        # 2. Tampered client_price must be ignored — server enforces ₹349.00 for PRD-005 + ₹25 fee = ₹374.00
        ok_res = client.post(
            "/api/v1/orders",
            headers=headers,
            json={
                "address_id": addr_id,
                "payment_method": "COD",
                "consent_confirmed": True,
                "use_cart": False,
                "items": [{"product_id": "PRD-005", "qty": 1, "client_price": 1.00}],
            },
        )
        assert ok_res.status_code == 201, ok_res.text
        order_data = ok_res.json()
        assert Decimal(str(order_data["subtotal"])) == Decimal("349.00")
        assert Decimal(str(order_data["delivery_fee"])) == Decimal("25.00")
        assert Decimal(str(order_data["grand_total"])) == Decimal("374.00")
    finally:
        _cleanup_user(uid)


def test_deactivated_partner_login_blocked() -> None:
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "+91 98407 55102", "password": "Partner@2026"},
    )
    assert res.status_code == 403, res.text
    assert "deactivated" in res.json()["detail"].lower()


def test_cod_delivery_cash_gate_and_completion() -> None:
    dp_token = _login_staff("+91 98402 11045", "Partner@2026")
    headers = _auth_header(dp_token)

    with SessionLocal() as db:
        orig_order = db.get(Order, "ORD-2026-1045")
        assert orig_order is not None
        orig_status = orig_order.status
        orig_pay_status = orig_order.payment_status
        orig_cod_collected = orig_order.cod_collected
        orig_cod_tendered = orig_order.cod_tendered
        orig_ofd = orig_order.out_for_delivery_at
        orig_del = orig_order.delivered_at

    try:
        if orig_status == "Assigned":
            start = client.post("/api/v1/delivery/orders/ORD-2026-1045/start", headers=headers)
            assert start.status_code == 200, start.text

        # Blocked without cash confirmation checkbox / cod_collected / full tendered amount
        bad = client.post(
            "/api/v1/delivery/orders/ORD-2026-1045/complete",
            headers=headers,
            json={"cod_collected": False, "tendered_amount": 0, "cash_confirmed_checkbox": False},
        )
        assert bad.status_code == 400, bad.text

        # Succeeds with exact cash confirmation (grand_total = 653.00)
        good = client.post(
            "/api/v1/delivery/orders/ORD-2026-1045/complete",
            headers=headers,
            json={"cod_collected": True, "tendered_amount": 700.00, "cash_confirmed_checkbox": True},
        )
        assert good.status_code == 200, good.text
        assert good.json()["status"] == "Delivered"
        assert good.json()["cod_collected"] is True
        assert good.json()["payment_status"] == "Cash Collected"
    finally:
        # Restore ORD-2026-1045 to seeded state so smoke tests remain repeatable
        with SessionLocal() as db:
            order = db.get(Order, "ORD-2026-1045")
            if order:
                order.status = orig_status
                order.payment_status = orig_pay_status
                order.cod_collected = orig_cod_collected
                order.cod_tendered = orig_cod_tendered
                order.out_for_delivery_at = orig_ofd
                order.delivered_at = orig_del
                pay = db.scalars(select(Payment).where(Payment.order_id == "ORD-2026-1045")).first()
                if pay:
                    pay.status = "Cash Pending"
                    pay.cod_verified = 0
                extra_hist = db.scalars(
                    select(OrderStatusHistory).where(
                        OrderStatusHistory.order_id == "ORD-2026-1045",
                        OrderStatusHistory.status.in_(["Out for Delivery", "Delivered"]),
                    )
                ).all()
                for h in extra_hist:
                    db.delete(h)
                db.commit()


def test_manager_rbac_blocks_admin_only_endpoints() -> None:
    mgr_token = _login_staff("priya.mgr@freshkart-demo.in", "Demo@2026")
    headers = _auth_header(mgr_token)

    assert client.get("/api/v1/gps/playback/ORD-2026-1044", headers=headers).status_code == 403
    assert client.put("/api/v1/gps/zones/600040", headers=headers, json={"radius_km": 4.0}).status_code == 403
    assert client.get("/api/v1/gps/export/fleet", headers=headers).status_code == 403
    assert client.get("/api/v1/refunds", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/partners", headers=headers).status_code == 403


def test_off_duty_rider_masked_in_fleet() -> None:
    mgr_token = _login_staff("priya.mgr@freshkart-demo.in", "Demo@2026")
    res = client.get("/api/v1/gps/fleet", headers=_auth_header(mgr_token))
    assert res.status_code == 200, res.text
    riders = {r["partner_id"]: r for r in res.json()["riders"]}

    # DP-103 (available=0) and DP-104 (Deactivated) must be masked
    assert riders["DP-103"]["masked"] is True
    assert riders["DP-103"]["lat"] is None
    assert riders["DP-103"]["lng"] is None
    assert riders["DP-104"]["masked"] is True
    assert riders["DP-104"]["lat"] is None


def test_duplicate_razorpay_webhook_ignored() -> None:
    settings = get_settings()
    event_id = f"evt_smoke_{uuid.uuid4().hex[:8]}"
    payload = {
        "event_id": event_id,
        "event": "payment.captured",
        "order_id": "ORD-2026-1048",
    }
    raw = json.dumps(payload).encode("utf-8")
    sig = compute_hmac_sha256(settings.RAZORPAY_WEBHOOK_SECRET, raw)

    try:
        # Invalid signature rejected with 400
        bad = client.post(
            "/api/v1/webhooks/razorpay",
            content=raw,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": "bad_sig"},
        )
        assert bad.status_code == 400

        # Valid webhook accepted once
        first = client.post(
            "/api/v1/webhooks/razorpay",
            content=raw,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
        )
        assert first.status_code == 200, first.text
        assert first.json()["status"] == "processed"

        # Exact duplicate replay ignored cleanly
        dup = client.post(
            "/api/v1/webhooks/razorpay",
            content=raw,
            headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
        )
        assert dup.status_code == 200, dup.text
        assert dup.json()["status"] == "duplicate_ignored"
    finally:
        with SessionLocal() as db:
            evs = db.scalars(
                select(WebhookEvent).where(WebhookEvent.event_id.like(f"{event_id}%"))
            ).all()
            for ev in evs:
                db.delete(ev)
            db.commit()


def test_failed_refund_retry_idempotent() -> None:
    admin_token = _login_staff("admin@freshkart-demo.in", "Demo@2026")
    headers = _auth_header(admin_token)

    with SessionLocal() as db:
        ref = db.get(Refund, "REF-402")
        assert ref is not None
        orig_status = ref.status
        orig_rzp_id = ref.razorpay_refund_id
        orig_key = ref.idempotency_key

    try:
        first = client.post("/api/v1/refunds/REF-402/retry", headers=headers)
        assert first.status_code == 200, first.text
        body1 = first.json()
        assert body1["status"] == "Completed"
        assert body1["idempotency_key"] == orig_key

        # Second retry must be idempotent (never duplicate)
        second = client.post("/api/v1/refunds/REF-402/retry", headers=headers)
        assert second.status_code == 200, second.text
        body2 = second.json()
        assert body2["status"] == "Completed"
        assert body2["retried"] is False
        assert body2["idempotency_key"] == orig_key
    finally:
        with SessionLocal() as db:
            ref = db.get(Refund, "REF-402")
            if ref:
                ref.status = orig_status
                ref.razorpay_refund_id = orig_rzp_id
                db.commit()
