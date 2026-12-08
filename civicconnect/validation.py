"""Strict server-side input validation rules (OWASP A03/A04 defense)."""

from __future__ import annotations

import re
from typing import Any

from .constants import AREA_NAMES, PRIORITIES, ROLES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[+0-9 ()-]{7,20}$")


class ValidationError(ValueError):
    """Raised when user input fails validation."""


def validate_trimmed(value: Any, min_len: int, max_len: int, label: str) -> str:
    if value is None:
        raise ValidationError(f"{label} is required.")
    s = str(value).strip()
    if len(s) < min_len:
        msg = f"{label} is required." if min_len <= 1 else f"{label} must be at least {min_len} characters."
        raise ValidationError(msg)
    if len(s) > max_len:
        raise ValidationError(f"{label} must be at most {max_len} characters.")
    return s


def validate_optional_text(value: Any, max_len: int) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if len(s) > max_len:
        raise ValidationError(f"Text must be at most {max_len} characters.")
    return s


def validate_email(email: Any) -> str:
    s = str(email or "").strip().lower()
    if not EMAIL_RE.match(s) or len(s) > 200:
        raise ValidationError("Enter a valid email address.")
    return s


def validate_phone(phone: Any) -> str | None:
    if phone is None:
        return None
    s = str(phone).strip()
    if not s:
        return None
    if not PHONE_RE.match(s):
        raise ValidationError("Enter a valid phone number (7–20 chars, digits/+/-/spaces).")
    return s


def validate_password(password: Any) -> str:
    s = str(password or "")
    if len(s) < 8 or len(s) > 128:
        raise ValidationError("Password must be between 8 and 128 characters.")
    if not re.search(r"[A-Za-z]", s):
        raise ValidationError("Password must contain at least one letter.")
    if not re.search(r"[0-9]", s):
        raise ValidationError("Password must contain at least one number.")
    return s


def validate_coord(val: Any, min_v: float, max_v: float, label: str) -> float | None:
    if val is None or str(val).strip() == "":
        return None
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid {label}.") from exc
    if not (min_v <= num <= max_v):
        raise ValidationError(f"{label} must be between {min_v} and {max_v}.")
    return num


def validate_complaint_input(
    title: str,
    description: str,
    category_id: str,
    area: str,
    address_text: str,
    latitude: float | str | None = None,
    longitude: float | str | None = None,
) -> dict[str, Any]:
    t = validate_trimmed(title, 5, 120, "Title")
    d = validate_trimmed(description, 15, 2000, "Description")
    c = validate_trimmed(category_id, 1, 64, "Category")
    if area not in AREA_NAMES:
        raise ValidationError("Choose a valid area.")
    addr = validate_trimmed(address_text, 5, 300, "Location description")
    lat = validate_coord(latitude, -90.0, 90.0, "Latitude")
    lng = validate_coord(longitude, -180.0, 180.0, "Longitude")
    return {
        "title": t,
        "description": d,
        "category_id": c,
        "area": area,
        "address_text": addr,
        "latitude": lat,
        "longitude": lng,
    }


def validate_priority(priority: str) -> str:
    if priority not in PRIORITIES:
        raise ValidationError("Invalid priority.")
    return priority


def validate_role(role: str) -> str:
    if role not in ROLES:
        raise ValidationError("Invalid role.")
    return role
