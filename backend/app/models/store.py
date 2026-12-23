"""SQLAlchemy ORM models for store_settings, gps_zones, and gps_policy."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class StoreSettings(Base):
    __tablename__ = "store_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    store_name: Mapped[str] = mapped_column(String(120), nullable=False)
    store_address: Mapped[str] = mapped_column(String(255), nullable=False)
    hub_lat: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    hub_lng: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    flat_delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("25.00"))
    min_order_value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("150.00"))
    cancellation_cutoff: Mapped[str] = mapped_column(String(32), nullable=False, default="Packing")
    max_orders_per_partner: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    tax_display: Mapped[str] = mapped_column(String(64), nullable=False, default="Inclusive of all taxes (GST)")
    partial_refunds: Mapped[bool] = mapped_column(Integer, nullable=False, default=1)
    store_hours: Mapped[str] = mapped_column(String(64), nullable=False, default="07:00 AM - 10:00 PM")
    staff_auth_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="Email + Password")
    fssai_license: Mapped[str] = mapped_column(String(32), nullable=False)
    grievance_officer: Mapped[str] = mapped_column(String(120), nullable=False)
    grievance_email: Mapped[str] = mapped_column(String(120), nullable=False)
    grievance_phone: Mapped[str] = mapped_column(String(24), nullable=False)
    privacy_url: Mapped[str] = mapped_column(String(255), nullable=False)
    terms_url: Mapped[str] = mapped_column(String(255), nullable=False)
    refund_policy_url: Mapped[str] = mapped_column(String(255), nullable=False)
    delete_account_url: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class GpsZone(Base):
    __tablename__ = "gps_zones"

    pin: Mapped[str] = mapped_column(String(6), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    center_lat: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    center_lng: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    radius_km: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("3.00"))
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    color_hex: Mapped[str] = mapped_column(String(12), nullable=False, default="#16a34a")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class GpsPolicy(Base):
    __tablename__ = "gps_policy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    ping_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    customer_see_on_assigned: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    manager_see_active_trail: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    hide_off_duty_riders: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    admin_break_glass: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prominent_disclosure_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
