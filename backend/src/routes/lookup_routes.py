"""HTTP routes for the lookups used by the claim form: trips and expense policies."""

from fastapi import APIRouter, Depends

from src.controllers import lookup_controller
from src.controllers.claim_controller import get_claims_repo
from src.models.user_model import AuthenticatedUser
from src.repository.claim_repository import ClaimsRepository
from src.service.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["lookup"])


@router.get("/trips")
def list_my_trips(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: ClaimsRepository = Depends(get_claims_repo),
):
    """Return trips owned by the signed-in user."""
    return lookup_controller.list_my_trips(user, repo)


@router.get("/policies")
def list_policies(
    _user: AuthenticatedUser = Depends(get_current_user),
    repo: ClaimsRepository = Depends(get_claims_repo),
):
    """Return active expense categories and their limits."""
    return lookup_controller.list_policies(repo)
