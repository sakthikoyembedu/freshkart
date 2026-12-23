"""Delivery partner portal DTOs."""

from decimal import Decimal

from pydantic import BaseModel, Field


class AvailabilityTogglePayload(BaseModel):
    is_available: bool
    note: str | None = Field(default=None, max_length=160)


class CodCompletePayload(BaseModel):
    cod_collected: bool = False
    tendered_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    cash_confirmed_checkbox: bool = False
    note: str | None = Field(default=None, max_length=255)


class DeliveryIssuePayload(BaseModel):
    issue_type: str = Field(..., min_length=2, max_length=80, examples=["Customer Unreachable"])
    details: str = Field(..., min_length=3, max_length=1000)


class GpsPingPayload(BaseModel):
    order_id: str | None = None
    lat: Decimal = Field(..., ge=-90, le=90)
    lng: Decimal = Field(..., ge=-180, le=180)
    speed_kmph: Decimal = Field(default=Decimal("0.0"), ge=0, le=150)
    accuracy_m: Decimal = Field(default=Decimal("6.0"), ge=0, le=500)
    heading_deg: Decimal = Field(default=Decimal("0.0"), ge=0, le=360)
    battery_pct: int = Field(default=100, ge=0, le=100)
    signal_label: str = Field(default="4G Strong", max_length=32)
