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


class CustomerRegisterPayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120, examples=["Lakshmi Narayanan"])
    phone: str = Field(..., examples=["+91 98410 22334"])
    password: str = Field(..., min_length=6, max_length=128)
    email: str | None = Field(default=None, max_length=160)


class CustomerLoginPayload(BaseModel):
    phone: str = Field(..., examples=["+91 98410 22334"])
    password: str = Field(..., min_length=6, max_length=128)


class ChangePasswordPayload(BaseModel):
    current_password: str = Field(..., min_length=4, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class StaffLoginPayload(BaseModel):
    identifier: str = Field(..., description="Email or phone number", examples=["admin@freshkart-demo.in"])
    password: str = Field(..., min_length=4)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserPublic
