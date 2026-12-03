"""Pydantic request and response schemas for /api/claims."""

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

ClaimStatus = Literal["Submitted", "Approved", "Rejected"]


class ClaimCreate(BaseModel):
    """Allowed fields when an employee creates a new expense claim."""

    trip_id: UUID
    category: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    expense_date: date
    description: str = Field(..., min_length=1)
    receipt_path: Optional[str] = None

    @field_validator("category", "description")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Must not be blank")
        return cleaned


class ClaimUpdate(BaseModel):
    """Allowed fields when an employee edits their own Submitted claim."""

    trip_id: Optional[UUID] = None
    category: Optional[str] = Field(default=None, min_length=1)
    amount: Optional[float] = Field(default=None, gt=0)
    expense_date: Optional[date] = None
    description: Optional[str] = Field(default=None, min_length=1)
    receipt_path: Optional[str] = None

    @field_validator("category", "description")
    @classmethod
    def strip_optional_non_empty(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Must not be blank")
        return cleaned


class ReviewHistoryItem(BaseModel):
    """One review decision entry from claim_reviews."""

    id: UUID
    claim_id: UUID
    reviewer_id: UUID
    decision: Literal["Approved", "Rejected"]
    comment: Optional[str] = None
    created_at: datetime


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


class ClaimDetailResponse(ClaimResponse):
    """Single claim record including its review history."""

    reviews: list[ReviewHistoryItem] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    """Structured error detail."""

    code: str
    message: str
    field: Optional[str] = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: ErrorDetail
