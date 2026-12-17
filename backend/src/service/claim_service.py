"""Business orchestration for listing, reading, creating, and editing claims."""

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any, Optional

from src.exceptions import AppError
from src.models.claim_model import ClaimCreate, ClaimUpdate
from src.models.user_model import AuthenticatedUser
from src.repository.claim_repository import ClaimsRepository
from src.utils.claim_rules import (
    ALLOWED_STATUSES,
    claim_permissions,
    ensure_can_edit_claim,
    ensure_can_read_claim,
    ensure_category_exists,
    ensure_employee_can_write_claims,
    ensure_trip_owned_by_user,
    reject_forbidden_fields,
    validate_uuid,
)

FINGERPRINT_FIELDS = (
    "trip_id", "category", "amount", "expense_date", "description", "receipt_path"
)


def _request_fingerprint(record: dict[str, Any]) -> str:
    """Hash of the claim content a create request asked for (not stored claim state)."""
    content = {field: record[field] for field in FINGERPRINT_FIELDS}
    content["amount"] = f"{float(content['amount']):.2f}"
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _replay(existing: dict[str, Any], fingerprint: str) -> dict[str, Any]:
    """Return the stored claim for a repeated request, or refuse a reused key."""
    if existing.get("request_fingerprint") != fingerprint:
        raise AppError(
            status_code=409,
            code="idempotency_key_reused",
            message="This Idempotency-Key was already used for a different claim",
        )
    return existing


class ClaimService:
    """Coordinates auth context, business rules, and repository calls."""

    def __init__(self, repo: ClaimsRepository) -> None:
        self.repo = repo

    def list_claims(
        self,
        user: AuthenticatedUser,
        status_filter: Optional[str] = None,
        search: Optional[str] = None,
        category: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        sort: str = "created_at",
        direction: str = "desc",
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """List claims visible to the user with validated query behavior."""
        if status_filter is not None and status_filter not in ALLOWED_STATUSES:
            raise AppError(
                status_code=400,
                code="validation_error",
                message=f"Status must be one of: {', '.join(ALLOWED_STATUSES)}",
                field="status",
            )

        clean_search = search.strip() if search else None
        if clean_search == "":
            clean_search = None
        if clean_search is not None and len(clean_search) > 100:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Search must be at most 100 characters",
                field="search",
            )

        clean_category = category.strip() if category else None
        if clean_category:
            policy = self.repo.get_policy_by_category(clean_category)
            ensure_category_exists(policy)
        else:
            clean_category = None

        if date_from is not None and date_to is not None and date_from > date_to:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="date_from must be on or before date_to",
                field="date_from",
            )

        if sort not in ("created_at", "expense_date", "amount", "category", "id"):
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Sort must be one of: created_at, expense_date, amount, category, id",
                field="sort",
            )
        if direction not in ("asc", "desc"):
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Direction must be asc or desc",
                field="direction",
            )
        if page < 1:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Page must be at least 1",
                field="page",
            )
        if page_size < 1 or page_size > 50:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Page size must be between 1 and 50",
                field="page_size",
            )

        owner_filter = None if user.role == "finance_reviewer" else user.id
        page_result = self.repo.list_claims(
            employee_id=owner_filter,
            status_filter=status_filter,
            search=clean_search,
            category=clean_category,
            date_from=date_from,
            date_to=date_to,
            sort=sort,
            direction=direction,
            page=page,
            page_size=page_size,
        )
        page_result["items"] = self._with_names(page_result["items"])
        return page_result

    def _with_names(self, claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Attach trip and owner names so the browser never has to look them up."""
        names = self.repo.get_claim_display_names([str(c["id"]) for c in claims])
        return [
            {
                **claim,
                "trip_name": names.get(str(claim["id"]), {}).get("trip_name"),
                "owner_name": names.get(str(claim["id"]), {}).get("owner_name"),
            }
            for claim in claims
        ]

    def get_claim_detail(
        self, user: AuthenticatedUser, claim_id: str
    ) -> dict[str, Any]:
        """Return a single claim with names, review history and allowed actions."""
        normalized_id = validate_uuid(claim_id, "id")
        claim = self.repo.get_claim_by_id(normalized_id)
        ensure_can_read_claim(claim, user.id, user.role)
        reviewer_names = self.repo.get_reviewer_names(normalized_id)
        reviews = [
            {**review, "reviewer_name": reviewer_names.get(str(review["id"]))}
            for review in self.repo.get_claim_reviews(normalized_id)
        ]
        (named_claim,) = self._with_names([claim])
        policy = self.repo.get_policy_by_category(claim["category"])
        category_limit = float(policy["limit_amount"]) if policy else None
        return {
            **named_claim,
            **claim_permissions(claim, user.id, user.role),
            "category_limit": category_limit,
            "within_limit": (
                None if category_limit is None else float(claim["amount"]) <= category_limit
            ),
            "reviews": reviews,
        }

    def create_claim(
        self,
        user: AuthenticatedUser,
        payload: ClaimCreate,
        raw_body: dict[str, Any],
        idempotency_key: Optional[str] = None,
    ) -> tuple[dict[str, Any], bool]:
        """Validate and persist a new Submitted claim owned by the caller.

        With an Idempotency-Key, a repeated request returns the claim the first
        request stored instead of creating another one. Returns the claim and
        whether it is such a replay.
        """
        ensure_employee_can_write_claims(user.role)
        reject_forbidden_fields(raw_body)
        key = None if idempotency_key is None else validate_uuid(idempotency_key, "Idempotency-Key")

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
        fingerprint = _request_fingerprint(record)

        if key:
            existing = self.repo.get_claim_by_idempotency_key(user.id, key)
            if existing:
                return _replay(existing, fingerprint), True

        trip = self.repo.get_trip_by_id(str(payload.trip_id))
        ensure_trip_owned_by_user(trip, user.id)

        policy = self.repo.get_policy_by_category(payload.category)
        ensure_category_exists(policy)

        if not key:
            return self.repo.create_claim(record), False

        try:
            return self.repo.create_claim(
                {**record, "idempotency_key": key, "request_fingerprint": fingerprint}
            ), False
        except AppError as exc:
            # Two copies of the request arrived together and the other one was stored first.
            if exc.code != "duplicate_request":
                raise
            existing = self.repo.get_claim_by_idempotency_key(user.id, key)
            if not existing:
                raise
            return _replay(existing, fingerprint), True

    def update_claim(
        self,
        user: AuthenticatedUser,
        claim_id: str,
        payload: ClaimUpdate,
        raw_body: dict[str, Any],
    ) -> dict[str, Any]:
        """Edit allowed fields on an owner's Submitted claim."""
        ensure_employee_can_write_claims(user.role)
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
