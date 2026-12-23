"""Customer profile and saved address schemas."""

from decimal import Decimal

from pydantic import BaseModel, Field


class CustomerProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=160)


class AddressCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=40, examples=["Home"])
    receiver_name: str = Field(..., min_length=2, max_length=120)
    phone: str
    line1: str = Field(..., min_length=4, max_length=255)
    landmark: str | None = Field(default=None, max_length=160)
    city: str = Field(default="Chennai", max_length=64)
    pin: str = Field(..., min_length=6, max_length=6)
    lat: Decimal | None = None
    lng: Decimal | None = None
    location_scope: str = Field(default="none", pattern="^(none|coarse|fine)$")
    is_default: bool = False


class AddressUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=40)
    receiver_name: str | None = Field(default=None, max_length=120)
    phone: str | None = None
    line1: str | None = Field(default=None, max_length=255)
    landmark: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=64)
    pin: str | None = Field(default=None, min_length=6, max_length=6)
    lat: Decimal | None = None
    lng: Decimal | None = None
    location_scope: str | None = Field(default=None, pattern="^(none|coarse|fine)$")
    is_default: bool | None = None


class AddressResponse(BaseModel):
    id: str
    user_id: str
    label: str
    receiver_name: str
    phone: str
    line1: str
    landmark: str | None = None
    city: str
    pin: str
    lat: Decimal | None = None
    lng: Decimal | None = None
    location_scope: str
    is_default: bool
    is_serviceable: bool = True


class DeleteAccountRequest(BaseModel):
    reason: str | None = Field(default="User requested DPDP account deletion", max_length=255)
