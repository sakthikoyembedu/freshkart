"""Cryptographic helpers: Argon2id password hashing, JWT, salted OTP SHA-256, HMAC."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

import jwt

from app.core.config import get_settings

try:
    from pwdlib import PasswordHash

    _password_hasher = PasswordHash.recommended()
    _PWDLIB_ERROR: Exception | None = None
except Exception as exc:  # pragma: no cover - surfaced with clear install hint
    _password_hasher = None
    _PWDLIB_ERROR = exc


def _require_hasher():
    if _password_hasher is None:
        raise RuntimeError(
            "Argon2 password hashing unavailable. Install with: "
            'pip install "pwdlib[argon2]"'
        ) from _PWDLIB_ERROR
    return _password_hasher


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _require_hasher().hash(plain_password)


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against an Argon2id PHC hash."""
    if not password_hash:
        return False
    try:
        return _require_hasher().verify(plain_password, password_hash)
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    name: str,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed HS256 JWT with claims sub, role, name, exp."""
    settings = get_settings()
    ttl = expires_minutes if expires_minutes is not None else settings.JWT_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a Bearer JWT."""
    settings = get_settings()
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def generate_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP."""
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def hash_otp(phone: str, otp: str) -> str:
    """Hash OTP with salt (per-phone + server pepper) using SHA-256."""
    settings = get_settings()
    material = f"{settings.OTP_PEPPER}:{phone}:{otp}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def verify_otp_hash(phone: str, otp: str, stored_hash: str) -> bool:
    """Constant-time OTP hash check."""
    candidate = hash_otp(phone, otp)
    return hmac.compare_digest(candidate, stored_hash)


def compute_hmac_sha256(secret: str, message: bytes) -> str:
    """Compute lowercase hex HMAC SHA-256 digest."""
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_hmac_sha256(secret: str, message: bytes, signature: str | None) -> bool:
    """Constant-time HMAC SHA-256 verification."""
    if not secret or not signature:
        return False
    expected = compute_hmac_sha256(secret, message)
    return hmac.compare_digest(expected, signature.strip().lower())
