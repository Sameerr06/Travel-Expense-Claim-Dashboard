"""Pure validation and authorization rules for claims."""

from typing import Any

from src.exceptions import AppError
from src.utils.validators import parse_uuid

FORBIDDEN_CLIENT_FIELDS = ("employee_id", "status")
ALLOWED_STATUSES = ("Submitted", "Approved", "Rejected")


def validate_uuid(value: str, field_name: str = "id") -> str:
    """Ensure a string is a valid UUID and return its normalized form."""
    return parse_uuid(value, field_name)


def reject_forbidden_fields(raw_payload: dict[str, Any]) -> None:
    """Reject client attempts to set server-controlled fields."""
    for field in FORBIDDEN_CLIENT_FIELDS:
        if field in raw_payload:
            raise AppError(
                status_code=403,
                code="forbidden_field",
                message=f"Cannot set or modify protected field: {field}",
                field=field,
            )


def ensure_trip_owned_by_user(trip: dict[str, Any] | None, user_id: str) -> None:
    """Verify the referenced trip exists and belongs to the authenticated user."""
    if not trip:
        raise AppError(
            status_code=404,
            code="invalid_reference",
            message="Referenced trip does not exist",
            field="trip_id",
        )
    if str(trip["employee_id"]) != str(user_id):
        raise AppError(
            status_code=403,
            code="forbidden",
            message="You cannot file a claim against another employee's trip",
            field="trip_id",
        )


def ensure_category_exists(policy: dict[str, Any] | None) -> None:
    """Verify the expense category exists in expense_policies."""
    if not policy:
        raise AppError(
            status_code=400,
            code="validation_error",
            message="Expense category does not have an active policy",
            field="category",
        )


def ensure_employee_can_write_claims(role: str) -> None:
    """Only employee accounts can create or edit claims."""
    if role != "employee":
        raise AppError(
            status_code=403,
            code="forbidden",
            message="Only employees can create or edit claims",
        )


def ensure_can_read_claim(
    claim: dict[str, Any] | None, user_id: str, role: str
) -> dict[str, Any]:
    """Ensure the claim exists and the caller is either its owner or a reviewer."""
    if not claim:
        raise AppError(
            status_code=404,
            code="not_found",
            message="Claim not found",
            field="id",
        )
    if role != "finance_reviewer" and str(claim["employee_id"]) != str(user_id):
        raise AppError(
            status_code=403,
            code="forbidden",
            message="You do not have permission to view this claim",
        )
    return claim


def ensure_can_edit_claim(claim: dict[str, Any] | None, user_id: str) -> dict[str, Any]:
    """Ensure the caller owns the claim and its status is still Submitted."""
    if not claim:
        raise AppError(
            status_code=404,
            code="not_found",
            message="Claim not found",
            field="id",
        )
    if str(claim["employee_id"]) != str(user_id):
        raise AppError(
            status_code=403,
            code="forbidden",
            message="You do not have permission to modify this claim",
        )
    if claim["status"] != "Submitted":
        raise AppError(
            status_code=409,
            code="conflict",
            message="Only Submitted claims can be edited",
            field="status",
        )
    return claim


def claim_permissions(claim: dict[str, Any], user_id: str, role: str) -> dict[str, bool]:
    """Which actions the caller may take on this claim, for the browser to show.

    Mirrors the checks the write paths enforce: only the owning employee may edit
    a Submitted claim, and only a finance reviewer who does not own it may review it.
    """
    is_owner = str(claim["employee_id"]) == str(user_id)
    is_submitted = claim["status"] == "Submitted"
    return {
        "can_edit": role == "employee" and is_owner and is_submitted,
        "can_review": role == "finance_reviewer" and not is_owner and is_submitted,
    }
