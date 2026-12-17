"""Dedicated input normalization and validation helpers for expense claims."""

import math
from decimal import Decimal, InvalidOperation
from typing import Optional
from uuid import UUID

from src.exceptions import AppError

MAX_DESCRIPTION_LENGTH = 500
MAX_AMOUNT = Decimal("99999999.99")


def normalize_required_text(value: str, max_length: Optional[int] = None) -> str:
    """Trim whitespace and ensure a required string is non-empty and within length."""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Must not be blank")
    if max_length is not None and len(cleaned) > max_length:
        raise ValueError(f"Must be at most {max_length} characters")
    return cleaned


def validate_amount(value: float) -> float:
    """Ensure amount is finite, > 0, <= numeric(10,2) max, and has <= 2 decimals."""
    if not math.isfinite(value):
        raise ValueError("Amount must be a finite number")
    try:
        dec = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Amount must be a valid number") from exc

    if dec <= 0:
        raise ValueError("Amount must be greater than 0")
    if dec > MAX_AMOUNT:
        raise ValueError("Amount exceeds maximum allowed value")
    if dec.as_tuple().exponent < -2:
        raise ValueError("Amount must have at most 2 decimal places")
    return float(dec)


def normalize_receipt_path(value: Optional[str]) -> Optional[str]:
    """Normalize an optional receipt path and reject traversal or absolute paths."""
    if value is None:
        return None
    cleaned = value.strip().replace("\\", "/")
    if not cleaned:
        return None
    if cleaned.startswith("/") or ".." in cleaned.split("/"):
        raise ValueError("Invalid receipt path")
    return cleaned


def parse_uuid(value: str, field_name: str = "id") -> str:
    """Validate and normalize a UUID string, raising AppError(400) if malformed."""
    try:
        return str(UUID(value))
    except (ValueError, TypeError) as exc:
        raise AppError(
            status_code=400,
            code="validation_error",
            message=f"Invalid {field_name} format",
            field=field_name,
        ) from exc
