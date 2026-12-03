"""Business orchestration for listing, reading, creating, and editing claims."""

from datetime import datetime, timezone
from typing import Any, Optional

from ..auth import AuthenticatedUser
from ..data.claims_repo import ClaimsRepository
from ..errors import AppError
from ..rules.claim_rules import (
    ALLOWED_STATUSES,
    ensure_can_edit_claim,
    ensure_can_read_claim,
    ensure_category_exists,
    ensure_trip_owned_by_user,
    reject_forbidden_fields,
    validate_uuid,
)
from ..schemas import ClaimCreate, ClaimUpdate


class ClaimService:
    """Coordinates auth context, business rules, and repository calls."""

    def __init__(self, repo: ClaimsRepository) -> None:
        self.repo = repo

    def list_claims(
        self, user: AuthenticatedUser, status_filter: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """List claims visible to the authenticated user."""
        if status_filter is not None and status_filter not in ALLOWED_STATUSES:
            raise AppError(
                status_code=400,
                code="validation_error",
                message=f"Status must be one of: {', '.join(ALLOWED_STATUSES)}",
                field="status",
            )
        owner_filter = None if user.role == "finance_reviewer" else user.id
        return self.repo.list_claims(
            employee_id=owner_filter, status_filter=status_filter
        )

    def get_claim_detail(
        self, user: AuthenticatedUser, claim_id: str
    ) -> dict[str, Any]:
        """Return a single claim with its review history."""
        normalized_id = validate_uuid(claim_id, "id")
        claim = self.repo.get_claim_by_id(normalized_id)
        ensure_can_read_claim(claim, user.id, user.role)
        reviews = self.repo.get_claim_reviews(normalized_id)
        return {**claim, "reviews": reviews}

    def create_claim(
        self,
        user: AuthenticatedUser,
        payload: ClaimCreate,
        raw_body: dict[str, Any],
    ) -> dict[str, Any]:
        """Validate and persist a new Submitted claim owned by the caller."""
        reject_forbidden_fields(raw_body)

        trip = self.repo.get_trip_by_id(str(payload.trip_id))
        ensure_trip_owned_by_user(trip, user.id)

        policy = self.repo.get_policy_by_category(payload.category)
        ensure_category_exists(policy)

        record = {
            "trip_id": str(payload.trip_id),
            "employee_id": user.id,
            "category": payload.category,
            "amount": float(payload.amount),
            "expense_date": payload.expense_date.isoformat(),
            "description": payload.description,
            "receipt_path": payload.receipt_path,
            "status": "Submitted",
        }
        return self.repo.create_claim(record)

    def update_claim(
        self,
        user: AuthenticatedUser,
        claim_id: str,
        payload: ClaimUpdate,
        raw_body: dict[str, Any],
    ) -> dict[str, Any]:
        """Edit allowed fields on an owner's Submitted claim."""
        normalized_id = validate_uuid(claim_id, "id")
        reject_forbidden_fields(raw_body)

        existing = self.repo.get_claim_by_id(normalized_id)
        ensure_can_edit_claim(existing, user.id)

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Provide at least one editable field to update",
            )

        if "trip_id" in updates and updates["trip_id"] is not None:
            trip = self.repo.get_trip_by_id(str(updates["trip_id"]))
            ensure_trip_owned_by_user(trip, user.id)
            updates["trip_id"] = str(updates["trip_id"])

        if "category" in updates and updates["category"] is not None:
            policy = self.repo.get_policy_by_category(updates["category"])
            ensure_category_exists(policy)

        if "expense_date" in updates and updates["expense_date"] is not None:
            updates["expense_date"] = updates["expense_date"].isoformat()

        if "amount" in updates and updates["amount"] is not None:
            updates["amount"] = float(updates["amount"])

        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        return self.repo.update_claim(normalized_id, updates)
