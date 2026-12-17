"""Pydantic request and response schemas for /api/claims."""

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.utils.validators import (
    MAX_DESCRIPTION_LENGTH,
    normalize_receipt_path,
    normalize_required_text,
    validate_amount,
)

ClaimStatus = Literal["Submitted", "Approved", "Rejected"]


class ClaimCreate(BaseModel):
    """Allowed fields when an employee creates a new expense claim."""

    trip_id: UUID
    category: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    expense_date: date
    description: str = Field(..., min_length=1, max_length=MAX_DESCRIPTION_LENGTH)
    receipt_path: Optional[str] = None

    @field_validator("category")
    @classmethod
    def check_category(cls, value: str) -> str:
        return normalize_required_text(value)

    @field_validator("description")
    @classmethod
    def check_description(cls, value: str) -> str:
        return normalize_required_text(value, max_length=MAX_DESCRIPTION_LENGTH)

    @field_validator("amount")
    @classmethod
    def check_amount(cls, value: float) -> float:
        return validate_amount(value)

    @field_validator("receipt_path")
    @classmethod
    def check_receipt_path(cls, value: Optional[str]) -> Optional[str]:
        return normalize_receipt_path(value)


class ClaimUpdate(BaseModel):
    """Allowed fields when an employee edits their own Submitted claim."""

    trip_id: Optional[UUID] = None
    category: Optional[str] = Field(default=None, min_length=1)
    amount: Optional[float] = Field(default=None, gt=0)
    expense_date: Optional[date] = None
    description: Optional[str] = Field(
        default=None, min_length=1, max_length=MAX_DESCRIPTION_LENGTH
    )
    receipt_path: Optional[str] = None

    @field_validator("category")
    @classmethod
    def check_optional_category(cls, value: Optional[str]) -> Optional[str]:
        return None if value is None else normalize_required_text(value)

    @field_validator("description")
    @classmethod
    def check_optional_description(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return normalize_required_text(value, max_length=MAX_DESCRIPTION_LENGTH)

    @field_validator("amount")
    @classmethod
    def check_optional_amount(cls, value: Optional[float]) -> Optional[float]:
        return None if value is None else validate_amount(value)

    @field_validator("receipt_path")
    @classmethod
    def check_optional_receipt_path(cls, value: Optional[str]) -> Optional[str]:
        return normalize_receipt_path(value)


class ReviewHistoryItem(BaseModel):
    """One review decision entry from claim_reviews."""

    id: UUID
    claim_id: UUID
    reviewer_id: UUID
    decision: Literal["Approved", "Rejected"]
    comment: Optional[str] = None
    previous_status: Optional[ClaimStatus] = None
    new_status: Optional[ClaimStatus] = None
    action: Optional[str] = None
    created_at: datetime
    reviewer_name: Optional[str] = None


class ClaimResponse(BaseModel):
    """Persisted claim record returned by list, create, and edit endpoints."""

    id: UUID
    trip_id: UUID
    employee_id: UUID
    category: str
    amount: float
    expense_date: date
    description: str
    receipt_path: Optional[str] = None
    status: ClaimStatus
    created_at: datetime
    updated_at: datetime
    trip_name: Optional[str] = None
    owner_name: Optional[str] = None


class ClaimDetailResponse(ClaimResponse):
    """Single claim record with its review history and the caller's allowed actions."""

    can_edit: bool = False
    can_review: bool = False
    category_limit: Optional[float] = None
    within_limit: Optional[bool] = None
    reviews: list[ReviewHistoryItem] = Field(default_factory=list)


class ClaimPage(BaseModel):
    """Paginated claim list returned by the server."""

    items: list[ClaimResponse]
    total: int
    page: int
    page_size: int


class ClaimReviewRequest(BaseModel):
    """Allowed payload for POST /api/claims/{id}/review."""

    decision: Literal["Approved", "Rejected"]
    comment: Optional[str] = Field(default=None, max_length=500)


class ClaimReviewResult(BaseModel):
    """Atomic result containing the updated claim and newly appended review event."""

    claim: ClaimResponse
    review: ReviewHistoryItem


class ErrorDetail(BaseModel):
    """Structured error detail."""

    code: str
    message: str
    field: Optional[str] = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: ErrorDetail
