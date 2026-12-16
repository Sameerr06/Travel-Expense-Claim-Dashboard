"""HTTP routes for /api/claims."""

from typing import Any, Optional

from datetime import date
from typing import Literal

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response, status

from ..auth import AuthenticatedUser, get_current_user
from ..data.claims_repo import ClaimsRepository, get_user_supabase_client
from ..schemas import (
    ClaimCreate,
    ClaimDetailResponse,
    ClaimPage,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimReviewResult,
    ClaimUpdate,
)
from ..services.claim_service import ClaimService
from ..services.workflow_service import WorkflowService

router = APIRouter(prefix="/api/claims", tags=["claims"])


def get_claims_repo(
    user: AuthenticatedUser = Depends(get_current_user),
) -> ClaimsRepository:
    """Dependency providing a repository scoped to the verified caller's JWT."""
    return ClaimsRepository(get_user_supabase_client(user.access_token))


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
    return service.list_claims(
        user,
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
    return service.get_claim_detail(user, claim_id)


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
    raw_body = await _read_raw_json(request)
    claim, replayed = service.create_claim(user, payload, raw_body, idempotency_key)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
        request.state.idempotent_replay = True  # shown as "replayed" in the request log
    return claim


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
