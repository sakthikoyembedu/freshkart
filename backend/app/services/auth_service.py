"""Authentication service: Customer OTP (salted SHA-256) and Staff/Partner Argon2id."""

from datetime import datetime, timedelta
import logging

from fastapi import HTTPException, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import UserRole, UserStatus
from app.core.security import (
    create_access_token,
    generate_otp,
    hash_otp,
    verify_otp_hash,
    verify_password,
)
from app.models.users import OtpVerification, User
from app.utils.ids import next_user_id
from app.utils.validators import normalize_indian_phone, phone_digits_only

logger = logging.getLogger("freshkart.auth")


def request_customer_otp(db: Session, raw_phone: str) -> tuple[str, int, str | None]:
    settings = get_settings()
    try:
        phone = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    code = "123456" if settings.DEV_MOCK_OTP else generate_otp(6)
    expires_at = datetime.now() + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
    otp_row = OtpVerification(
        phone=phone,
        otp_hash=hash_otp(phone, code),
        expires_at=expires_at,
        attempts=0,
        verified=0,
    )
    db.add(otp_row)
    db.commit()

    logger.info("[SMS-DLT-STUB] OTP for %s -> %s (expires in %d min)", phone, code, settings.OTP_EXPIRE_MINUTES)
    hint = "DEV_MOCK_OTP enabled: use OTP 123456" if settings.DEV_MOCK_OTP else None
    return phone, settings.OTP_EXPIRE_MINUTES * 60, hint


def verify_customer_otp(
    db: Session,
    raw_phone: str,
    otp_code: str,
    full_name: str | None = None,
) -> tuple[User, str]:
    settings = get_settings()
    try:
        phone = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    code = otp_code.strip()
    now = datetime.now()

    latest = db.scalars(
        select(OtpVerification)
        .where(OtpVerification.phone == phone, OtpVerification.verified == 0)
        .order_by(desc(OtpVerification.id))
        .limit(1)
    ).first()

    # In DEV_MOCK_OTP mode, allow 123456 even if the caller skipped /otp/request
    dev_bypass_ok = settings.DEV_MOCK_OTP and code == "123456"

    if latest is not None:
        if latest.expires_at < now and not dev_bypass_ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP expired. Please request a new OTP.",
            )
        if latest.attempts >= settings.OTP_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP attempts exceeded. Request a new OTP.",
            )
        if not verify_otp_hash(phone, code, latest.otp_hash) and not dev_bypass_ok:
            latest.attempts += 1
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid OTP code.",
            )
        latest.verified = 1
    elif not dev_bypass_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP challenge found. Request an OTP first.",
        )

    # Match existing user strictly; never allow staff/partner to hijack via OTP endpoint
    user = db.scalars(select(User).where(User.phone == phone)).first()
    if user is None:
        digits = phone_digits_only(phone)
        user = User(
            id=next_user_id(db, User.id, UserRole.CUSTOMER.value),
            role=UserRole.CUSTOMER.value,
            full_name=(full_name.strip() if full_name else f"FreshKart Customer {digits[-4:]}"),
            phone=phone,
            status=UserStatus.ACTIVE.value,
            auth_mode="OTP",
        )
        db.add(user)
    elif user.role != UserRole.CUSTOMER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff and delivery partners must sign in with password.",
        )
    elif user.status in (UserStatus.DEACTIVATED.value, UserStatus.INACTIVE.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Customer account is {user.status}.",
        )

    user.last_login_at = now
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, role=user.role, name=user.full_name)
    return user, token


def login_staff_or_partner(db: Session, identifier: str, password: str) -> tuple[User, str]:
    ident = identifier.strip()
    if not ident:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Identifier is required.")

    # Support email or phone (+91 / 10-digit normalized)
    phone_candidate: str | None = None
    if "@" not in ident:
        try:
            phone_candidate = normalize_indian_phone(ident)
        except ValueError:
            phone_candidate = ident

    filters = [User.email == ident.lower(), User.phone == ident]
    if phone_candidate and phone_candidate != ident:
        filters.append(User.phone == phone_candidate)

    user = db.scalars(select(User).where(or_(*filters))).first()
    if user is None or user.role == UserRole.CUSTOMER.value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    if user.status in (UserStatus.DEACTIVATED.value, UserStatus.INACTIVE.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account {user.id} is {user.status}. Login blocked.",
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
        )

    user.last_login_at = datetime.now()
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, role=user.role, name=user.full_name)
    return user, token
