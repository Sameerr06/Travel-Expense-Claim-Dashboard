"""HTTP routes for /api/claims: paths, parameters and response models.

Each route hands the request to src/controllers/claim_controller.py.
"""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response, status

from src.controllers import claim_controller
from src.controllers.claim_controller import get_claim_service, get_workflow_service
from src.models.claim_model import (
    ClaimCreate,
    ClaimDetailResponse,
    ClaimPage,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimReviewResult,
    ClaimUpdate,
)
from src.models.user_model import AuthenticatedUser
from src.service.auth_service import get_current_user
from src.service.claim_service import ClaimService
from src.service.workflow_service import WorkflowService

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.get("", response_model=ClaimPage)
def list_claims(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None, min_length=0, max_length=100),
    category: Optional[str] = Query(default=None, max_length=50),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    sort: Literal["created_at", "expense_date", "amount", "category", "id"] = "created_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """List claims with server-side search, filters, sorting, and pagination."""
    return claim_controller.list_claims(
        user,
        service,
        status_filter=status_filter,
        search=search,
        category=category,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )


@router.get("/{claim_id}", response_model=ClaimDetailResponse)
def get_claim(
    claim_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Return one claim by ID along with its review history."""
    return claim_controller.get_claim(user, service, claim_id)


@router.post("", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
async def create_claim(
    request: Request,
    response: Response,
    payload: ClaimCreate = Body(...),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Create a new Submitted expense claim for the verified user.

    A repeated request with the same Idempotency-Key returns the claim stored by
    the first one (same 201 body) with the header Idempotent-Replayed: true.
    """
    return await claim_controller.create_claim(request, response, payload, idempotency_key, user, service)


@router.patch("/{claim_id}", response_model=ClaimResponse)
async def update_claim(
    claim_id: str,
    request: Request,
    payload: ClaimUpdate = Body(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Edit allowed fields on an owner's Submitted claim."""
    return await claim_controller.update_claim(request, claim_id, payload, user, service)


@router.post("/{claim_id}/review", response_model=ClaimReviewResult)
async def review_claim(
    claim_id: str,
    request: Request,
    payload: ClaimReviewRequest = Body(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: WorkflowService = Depends(get_workflow_service),
):
    """Approve or reject a Submitted claim atomically with audit history."""
    return await claim_controller.review_claim(request, claim_id, payload, user, service)
