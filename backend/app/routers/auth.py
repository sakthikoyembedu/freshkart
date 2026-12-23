"""Authentication routes: Customer OTP, Staff/Partner login, /me, logout."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.users import User
from app.schemas.auth import (
    OtpRequestPayload,
    OtpRequestResponse,
    OtpVerifyPayload,
    StaffLoginPayload,
    TokenResponse,
)
from app.schemas.common import MessageResponse, UserPublic
from app.services.auth_service import (
    login_staff_or_partner,
    request_customer_otp,
    verify_customer_otp,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/otp/request", response_model=OtpRequestResponse)
def otp_request(payload: OtpRequestPayload, db: Session = Depends(get_db)) -> OtpRequestResponse:
    phone, expires_in_sec, hint = request_customer_otp(db, payload.phone)
    return OtpRequestResponse(
        message=f"OTP sent to {phone}.",
        phone=phone,
        expires_in_sec=expires_in_sec,
        dev_mock_hint=hint,
    )


@router.post("/otp/verify", response_model=TokenResponse)
def otp_verify(payload: OtpVerifyPayload, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    user, token = verify_customer_otp(db, payload.phone, payload.otp, payload.full_name)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_EXPIRE_MINUTES,
        user=UserPublic.from_orm_user(user),
    )


@router.post("/login", response_model=TokenResponse)
def staff_partner_login(payload: StaffLoginPayload, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    user, token = login_staff_or_partner(db, payload.identifier, payload.password)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_EXPIRE_MINUTES,
        user=UserPublic.from_orm_user(user),
    )


@router.get("/me", response_model=UserPublic)
def read_me(current_user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic.from_orm_user(current_user)


@router.post("/logout", response_model=MessageResponse)
def logout(current_user: User = Depends(get_current_user)) -> MessageResponse:
    # Stateless JWT logout — client discards token cleanly.
    return MessageResponse(message=f"Signed out {current_user.full_name} cleanly.")
