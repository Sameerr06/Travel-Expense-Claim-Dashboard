"""Focused workflow service for atomic claim review transitions."""

from typing import Any

from src.exceptions import AppError
from src.models.claim_model import ClaimReviewRequest
from src.models.user_model import AuthenticatedUser
from src.repository.claim_repository import ClaimsRepository
from src.utils.claim_rules import validate_uuid

FORBIDDEN_REVIEW_FIELDS = ("reviewer_id", "employee_id", "created_at", "updated_at", "status")


def _format_limit(limit_amount: float) -> str:
    value = float(limit_amount)
    return str(int(value)) if value.is_integer() else f"{value:.2f}"


class WorkflowService:
    """Enforces legal state transitions, role preconditions, and atomic updates."""

    def __init__(self, repo: ClaimsRepository) -> None:
        self.repo = repo

    def review_claim(
        self,
        user: AuthenticatedUser,
        claim_id: str,
        payload: ClaimReviewRequest,
        raw_body: dict[str, Any],
    ) -> dict[str, Any]:
        """Approve or reject a Submitted claim atomically with its audit review row."""
        normalized_id = validate_uuid(claim_id, "id")

        for field in FORBIDDEN_REVIEW_FIELDS:
            if field in raw_body:
                raise AppError(
                    status_code=403,
                    code="forbidden_field",
                    message=f"Cannot set or modify protected field: {field}",
                    field=field,
                )

        if user.role != "finance_reviewer":
            raise AppError(
                status_code=403,
                code="forbidden",
                message="Only finance reviewers can review claims",
            )

        clean_comment = payload.comment.strip() if payload.comment else None
        if clean_comment == "":
            clean_comment = None

        if payload.decision == "Rejected" and not clean_comment:
            raise AppError(
                status_code=400,
                code="validation_error",
                message="Comment is required when rejecting a claim",
                field="comment",
            )

        claim = self.repo.get_claim_by_id(normalized_id)
        if not claim:
            raise AppError(
                status_code=404,
                code="not_found",
                message="Claim not found",
                field="id",
            )

        if str(claim["employee_id"]) == str(user.id):
            raise AppError(
                status_code=403,
                code="self_approval_forbidden",
                message="You cannot approve your own claim",
            )

        if claim["status"] != "Submitted":
            raise AppError(
                status_code=409,
                code="conflict",
                message="Claim has already been decided",
                field="status",
            )

        if payload.decision == "Approved":
            if not (claim.get("receipt_path") or "").strip():
                raise AppError(
                    status_code=409,
                    code="receipt_required",
                    message="Receipt required",
                    field="receipt_path",
                )

            policy = self.repo.get_policy_by_category(claim["category"])
            if not policy:
                raise AppError(
                    status_code=409,
                    code="policy_missing",
                    message="Expense category does not have an active policy",
                    field="category",
                )

            limit_amount = float(policy["limit_amount"])
            if float(claim["amount"]) > limit_amount:
                raise AppError(
                    status_code=409,
                    code="limit_exceeded",
                    message=(
                        f"Amount exceeds the {claim['category']} limit of "
                        f"Rs {_format_limit(limit_amount)}"
                    ),
                    field="amount",
                )

        return self.repo.review_claim_atomic(
            claim_id=normalized_id,
            decision=payload.decision,
            comment=clean_comment,
        )
