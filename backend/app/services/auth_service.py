"""Authentication service: Production Phone + Password (Argon2id) for all 4 roles."""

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
    hash_password,
    verify_otp_hash,
    verify_password,
)
from app.models.users import OtpVerification, User
from app.utils.ids import next_user_id
from app.utils.validators import normalize_indian_phone

logger = logging.getLogger("freshkart.auth")


def register_customer(
    db: Session,
    *,
    full_name: str,
    raw_phone: str,
    password: str,
    email: str | None = None,
) -> tuple[User, str]:
    """Self-signup for a real customer using Indian mobile + Argon2id password."""
    try:
        phone = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    clean_name = full_name.strip()
    if len(clean_name) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter your full name.")
    if len(password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters.",
        )

    clean_email = email.strip().lower() if email and email.strip() else None

    if db.scalars(select(User).where(User.phone == phone)).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this mobile number already exists. Please sign in.",
        )
    if clean_email and db.scalars(select(User).where(User.email == clean_email)).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    now = datetime.now()
    user = User(
        id=next_user_id(db, User.id, UserRole.CUSTOMER.value),
        role=UserRole.CUSTOMER.value,
        full_name=clean_name,
        email=clean_email,
        phone=phone,
        password_hash=hash_password(password),
        status=UserStatus.ACTIVE.value,
        auth_mode="Phone + Password",
        last_login_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, role=user.role, name=user.full_name)
    return user, token


def login_customer(db: Session, raw_phone: str, password: str) -> tuple[User, str]:
    """Authenticate a customer using Indian mobile + Argon2id password."""
    try:
        phone = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    user = db.scalars(select(User).where(User.phone == phone)).first()
    if user is None or user.role != UserRole.CUSTOMER.value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile number or password.",
        )
    if user.status in (UserStatus.DEACTIVATED.value, UserStatus.INACTIVE.value):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Customer account is {user.status}.",
        )
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No password set for this account. Please contact support or register a new account.",
        )
    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile number or password.",
        )

    user.last_login_at = datetime.now()
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, role=user.role, name=user.full_name)
    return user, token


def change_user_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    """Change password for the currently authenticated user (Argon2id)."""
    if len(new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters.",
        )
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )
    user.password_hash = hash_password(new_password)
    db.commit()


def request_customer_otp(db: Session, raw_phone: str) -> tuple[str, int, str | None]:
    settings = get_settings()
    if not settings.DEV_MOCK_OTP:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo OTP is disabled in production. Please sign in with Phone + Password.",
        )
    try:
        phone = normalize_indian_phone(raw_phone)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    code = generate_otp(6)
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

    logger.info("[SMS-DLT-STUB] OTP generated for %s (expires in %d min)", phone, settings.OTP_EXPIRE_MINUTES)
    return phone, settings.OTP_EXPIRE_MINUTES * 60, None


def verify_customer_otp(
    db: Session,
    raw_phone: str,
    otp_code: str,
    full_name: str | None = None,
) -> tuple[User, str]:
    settings = get_settings()
    if not settings.DEV_MOCK_OTP:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo OTP is disabled in production. Please sign in with Phone + Password.",
        )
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

    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP challenge found. Request an OTP first.",
        )
    if latest.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP expired. Please request a new OTP.",
        )
    if latest.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP attempts exceeded. Request a new OTP.",
        )
    if not verify_otp_hash(phone, code, latest.otp_hash):
        latest.attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP code.",
        )
    latest.verified = 1

    user = db.scalars(select(User).where(User.phone == phone)).first()
    if user is None:
        user = User(
            id=next_user_id(db, User.id, UserRole.CUSTOMER.value),
            role=UserRole.CUSTOMER.value,
            full_name=(full_name.strip() if full_name else "FreshKart Customer"),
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
