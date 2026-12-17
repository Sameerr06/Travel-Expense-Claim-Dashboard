"""Claim request handling between the HTTP routes and the services.

Provides the per-request dependencies (repository and services scoped to the
verified caller's JWT) and turns each request into a service call.
"""

from datetime import date
from typing import Any, Optional

from fastapi import Depends, Request, Response

from database import get_user_supabase_client
from src.models.claim_model import ClaimCreate, ClaimReviewRequest, ClaimUpdate
from src.models.user_model import AuthenticatedUser
from src.repository.claim_repository import ClaimsRepository
from src.service.auth_service import get_current_user
from src.service.claim_service import ClaimService
from src.service.workflow_service import WorkflowService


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


async def read_raw_json(request: Request) -> dict[str, Any]:
    """The request body as sent, so services can refuse protected fields by name."""
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def list_claims(
    user: AuthenticatedUser,
    service: ClaimService,
    *,
    status_filter: Optional[str],
    search: Optional[str],
    category: Optional[str],
    date_from: Optional[date],
    date_to: Optional[date],
    sort: str,
    direction: str,
    page: int,
    page_size: int,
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


def get_claim(user: AuthenticatedUser, service: ClaimService, claim_id: str):
    """Return one claim by ID along with its review history."""
    return service.get_claim_detail(user, claim_id)


async def create_claim(
    request: Request,
    response: Response,
    payload: ClaimCreate,
    idempotency_key: Optional[str],
    user: AuthenticatedUser,
    service: ClaimService,
):
    """Create a claim; a repeated Idempotency-Key returns the stored claim instead."""
    raw_body = await read_raw_json(request)
    claim, replayed = service.create_claim(user, payload, raw_body, idempotency_key)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
        request.state.idempotent_replay = True  # shown as "replayed" in the request log
    return claim


async def update_claim(
    request: Request,
    claim_id: str,
    payload: ClaimUpdate,
    user: AuthenticatedUser,
    service: ClaimService,
):
    """Edit allowed fields on an owner's Submitted claim."""
    raw_body = await read_raw_json(request)
    return service.update_claim(user, claim_id, payload, raw_body)


async def review_claim(
    request: Request,
    claim_id: str,
    payload: ClaimReviewRequest,
    user: AuthenticatedUser,
    service: WorkflowService,
):
    """Approve or reject a Submitted claim atomically with audit history."""
    raw_body = await read_raw_json(request)
    return service.review_claim(user, claim_id, payload, raw_body)
