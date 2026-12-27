"""Strict input validation and sanitization helpers for FashionZone 04 APIs."""
from __future__ import annotations

import re

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
PINCODE_RE = re.compile(r"^[1-9]\d{5}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SLUG_RE = re.compile(r"[^a-z0-9]+")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class ValidationError(ValueError):
    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


def clean_str(value, field: str, required: bool = False, max_len: int = 500, default: str = "") -> str:
    if value is None:
        if required:
            raise ValidationError(f"{field} is required.", field)
        return default
    text = str(value).strip()
    if required and not text:
        raise ValidationError(f"{field} is required.", field)
    if len(text) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.", field)
    return text


def clean_int(value, field: str, min_val: int | None = None, max_val: int | None = None, default: int | None = None) -> int:
    if value is None or value == "":
        if default is not None:
            return default
        raise ValidationError(f"{field} is required.", field)
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a whole number.", field) from exc
    if min_val is not None and num < min_val:
        raise ValidationError(f"{field} must be at least {min_val}.", field)
    if max_val is not None and num > max_val:
        raise ValidationError(f"{field} must be at most {max_val}.", field)
    return num


def clean_float(value, field: str, min_val: float | None = None, max_val: float | None = None, allow_none: bool = False) -> float | None:
    if value is None or value == "":
        if allow_none:
            return None
        raise ValidationError(f"{field} is required.", field)
    try:
        num = round(float(value), 2)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a valid number.", field) from exc
    if min_val is not None and num < min_val:
        raise ValidationError(f"{field} must be at least {min_val}.", field)
    if max_val is not None and num > max_val:
        raise ValidationError(f"{field} must be at most {max_val}.", field)
    return num


def clean_bool(value, default: bool = False) -> int:
    if value is None:
        return 1 if default else 0
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if value != 0 else 0
    s = str(value).strip().lower()
    return 1 if s in ("1", "true", "yes", "on") else 0


def clean_indian_phone(value, field: str = "Phone number") -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not PHONE_RE.match(digits):
        raise ValidationError(f"Enter a valid 10-digit Indian mobile number for {field}.", field)
    return digits


def clean_pincode(value, field: str = "PIN code") -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if not PINCODE_RE.match(digits):
        raise ValidationError(f"Enter a valid 6-digit Indian {field}.", field)
    return digits


def clean_email(value, required: bool = False, field: str = "Email") -> str:
    text = clean_str(value, field, required=required, max_len=160).lower()
    if text and not EMAIL_RE.match(text):
        raise ValidationError(f"Enter a valid email address for {field}.", field)
    return text


def clean_hex(value, default: str = "#151919") -> str:
    text = str(value or "").strip()
    if not text:
        return default
    if not HEX_RE.match(text):
        raise ValidationError("Color hex must look like #151919.", "color_hex")
    return text.upper()


def slugify(value: str) -> str:
    s = SLUG_RE.sub("-", str(value or "").strip().lower()).strip("-")
    return s or "item"


def safe_url(value, default: str = "") -> str:
    text = str(value or "").strip()
    if not text:
        return default
    if text.startswith("/") and not text.startswith("//"):
        return text
    if text.startswith("#"):
        return text
    if text.startswith("https://") or text.startswith("http://"):
        return text
    raise ValidationError("URL must be a relative path (/assets/...) or http(s):// link.", "url")
