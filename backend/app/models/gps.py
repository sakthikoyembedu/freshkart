"""SQLAlchemy ORM models for gps_locations, partner_shift_logs, and delivery_issues."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GpsLocation(Base):
    __tablename__ = "gps_locations"
    __table_args__ = (
        Index("idx_gps_partner_recorded", "partner_id", "recorded_at"),
        Index("idx_gps_order_recorded", "order_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False)
    order_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    lat: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    lng: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    speed_kmph: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False, default=Decimal("0.0"))
    accuracy_m: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False, default=Decimal("8.0"))
    heading_deg: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False, default=Decimal("0.0"))
    battery_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    signal_label: Mapped[str] = mapped_column(String(32), nullable=False, default="4G Strong")
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class PartnerShiftLog(Base):
    __tablename__ = "partner_shift_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    partner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    event_text: Mapped[str] = mapped_column(String(160), nullable=False)
    is_available: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gps_broadcast_active: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class DeliveryIssue(Base):
    __tablename__ = "delivery_issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    partner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False, index=True)
    issue_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
