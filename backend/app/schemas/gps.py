"""GPS tracking, geofence zones, policy, and break-glass DTOs."""

from decimal import Decimal

from pydantic import BaseModel, Field


class GpsZoneUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    radius_km: Decimal | None = Field(default=None, gt=0, le=25)
    is_active: bool | None = None
    color_hex: str | None = Field(default=None, max_length=12)


class GpsPolicyUpdate(BaseModel):
    ping_interval_sec: int | None = Field(default=None, ge=2, le=60)
    retention_days: int | None = Field(default=None, ge=1, le=365)
    customer_see_on_assigned: bool | None = None
    manager_see_active_trail: bool | None = None
    hide_off_duty_riders: bool | None = None
    admin_break_glass: bool | None = None
    prominent_disclosure_enabled: bool | None = None


class BreakGlassPayload(BaseModel):
    enabled: bool
    reason: str = Field(..., min_length=5, max_length=255)
