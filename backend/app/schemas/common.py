"""Shared API response DTOs."""

from pydantic import BaseModel


class MessageResponse(BaseModel):
    message: str
    ok: bool = True


class UserPublic(BaseModel):
    id: str
    role: str
    full_name: str
    email: str | None = None
    phone: str
    status: str
    auth_mode: str
    vehicle_info: str | None = None
    is_available: bool = False
    pin_zones: list[str] | None = None
    lifetime_delivered: int = 0

    @classmethod
    def from_orm_user(cls, user) -> "UserPublic":
        return cls(
            id=user.id,
            role=user.role,
            full_name=user.full_name,
            email=user.email,
            phone=user.phone,
            status=user.status,
            auth_mode=user.auth_mode,
            vehicle_info=user.vehicle_info,
            is_available=bool(user.is_available),
            pin_zones=user.pin_zones_json or [],
            lifetime_delivered=user.lifetime_delivered or 0,
        )
