"""HTTP routes for /api/claims."""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query, Request, status

from ..auth import AuthenticatedUser, get_current_user
from ..data.claims_repo import ClaimsRepository
from ..schemas import (
    ClaimCreate,
    ClaimDetailResponse,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimReviewResult,
    ClaimUpdate,
)
from ..services.claim_service import ClaimService
from ..services.workflow_service import WorkflowService

router = APIRouter(prefix="/api/claims", tags=["claims"])


def get_claims_repo() -> ClaimsRepository:
    """Dependency providing the Supabase claims repository."""
    return ClaimsRepository()


def get_claim_service(
    repo: ClaimsRepository = Depends(get_claims_repo),
) -> ClaimService:
    """Dependency providing the ClaimService."""
    return ClaimService(repo)


def get_workflow_service(
    repo: ClaimsRepository = Depends(get_claims_repo),
) -> WorkflowService:
    """Dependency providing the WorkflowService."""
    return WorkflowService(repo)


async def _read_raw_json(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@router.get("", response_model=list[ClaimResponse])
def list_claims(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """List claims for the signed-in employee or all claims for a reviewer."""
    return service.list_claims(user, status_filter=status_filter)


@router.get("/{claim_id}", response_model=ClaimDetailResponse)
def get_claim(
    claim_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Return one claim by ID along with its review history."""
    return service.get_claim_detail(user, claim_id)


@router.post("", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
async def create_claim(
    request: Request,
    payload: ClaimCreate = Body(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Create a new Submitted expense claim for the verified user."""
    raw_body = await _read_raw_json(request)
    return service.create_claim(user, payload, raw_body)


@router.patch("/{claim_id}", response_model=ClaimResponse)
async def update_claim(
    claim_id: str,
    request: Request,
    payload: ClaimUpdate = Body(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
):
    """Edit allowed fields on an owner's Submitted claim."""
    raw_body = await _read_raw_json(request)
    return service.update_claim(user, claim_id, payload, raw_body)


@router.post("/{claim_id}/review", response_model=ClaimReviewResult)
async def review_claim(
    claim_id: str,
    request: Request,
    payload: ClaimReviewRequest = Body(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: WorkflowService = Depends(get_workflow_service),
):
    """Approve or reject a Submitted claim atomically with audit history."""
    raw_body = await _read_raw_json(request)
    return service.review_claim(user, claim_id, payload, raw_body)
