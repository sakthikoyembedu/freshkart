"""Indian mobile number (+91 / 10-digit starting 6-9) and 6-digit PIN validators."""

import re

MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
PIN_RE = re.compile(r"^\d{6}$")


def normalize_indian_phone(raw: str) -> str:
    """Normalize an Indian phone input into '+91 XXXXX XXXXX' canonical format.

    Raises ValueError if invalid.
    """
    if not raw or not isinstance(raw, str):
        raise ValueError("Mobile number is required.")
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not MOBILE_RE.match(digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6-9.")
    return f"+91 {digits[:5]} {digits[5:]}"


def phone_digits_only(raw: str) -> str:
    """Extract canonical 10-digit Indian mobile string."""
    normalized = normalize_indian_phone(raw)
    return re.sub(r"\D", "", normalized)[-10:]


def validate_pin(raw: str) -> str:
    """Validate a 6-digit Indian PIN code."""
    pin = str(raw or "").strip()
    if not PIN_RE.match(pin):
        raise ValueError("Enter a valid 6-digit PIN code.")
    return pin
