"""Notification and Admin management DTOs."""

from decimal import Decimal

from pydantic import BaseModel, Field


class FcmTokenPayload(BaseModel):
    fcm_token: str = Field(..., min_length=4, max_length=255)


class PartnerCreatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str
    email: str | None = Field(default=None, max_length=160)
    password: str = Field(default="Partner@2026", min_length=6)
    vehicle_info: str = Field(..., max_length=120)
    pin_zones: list[str] = Field(default_factory=lambda: ["600040"])
    status: str = Field(default="Active", pattern="^(Active|Inactive|Deactivated)$")


class PartnerUpdatePayload(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = None
    email: str | None = Field(default=None, max_length=160)
    vehicle_info: str | None = Field(default=None, max_length=120)
    pin_zones: list[str] | None = None
    status: str | None = Field(default=None, pattern="^(Active|Inactive|Deactivated)$")
    is_available: bool | None = None
    new_password: str | None = Field(default=None, min_length=6)


class ManagerCreatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., max_length=160)
    phone: str
    password: str = Field(default="Demo@2026", min_length=6)
    status: str = Field(default="Active", pattern="^(Active|Inactive|Deactivated)$")


class ManagerUpdatePayload(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    phone: str | None = None
    status: str | None = Field(default=None, pattern="^(Active|Inactive|Deactivated)$")
    new_password: str | None = Field(default=None, min_length=6)


class StoreSettingsUpdatePayload(BaseModel):
    store_name: str | None = None
    store_address: str | None = None
    flat_delivery_fee: Decimal | None = Field(default=None, ge=0)
    min_order_value: Decimal | None = Field(default=None, ge=0)
    cancellation_cutoff: str | None = None
    max_orders_per_partner: int | None = Field(default=None, ge=1, le=10)
    tax_display: str | None = None
    partial_refunds: bool | None = None
    store_hours: str | None = None
    fssai_license: str | None = None
    grievance_officer: str | None = None
    grievance_email: str | None = None
    grievance_phone: str | None = None
    privacy_url: str | None = None
    terms_url: str | None = None
    refund_policy_url: str | None = None
    delete_account_url: str | None = None
