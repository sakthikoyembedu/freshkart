"""Authentication request/response schemas."""

from pydantic import BaseModel, Field

from app.schemas.common import UserPublic


class OtpRequestPayload(BaseModel):
    phone: str = Field(..., examples=["+91 98410 22334"])


class OtpRequestResponse(BaseModel):
    message: str
    phone: str
    expires_in_sec: int
    dev_mock_hint: str | None = None


class OtpVerifyPayload(BaseModel):
    phone: str = Field(..., examples=["+91 98410 22334"])
    otp: str = Field(..., min_length=4, max_length=8, examples=["123456"])
    full_name: str | None = Field(default=None, max_length=120)


class StaffLoginPayload(BaseModel):
    identifier: str = Field(..., description="Email or phone number", examples=["admin@freshkart-demo.in"])
    password: str = Field(..., min_length=4)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserPublic
