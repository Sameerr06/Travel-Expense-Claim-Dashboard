"""Lookup routes for trips and expense policies used by the claim form."""

from fastapi import APIRouter, Depends

from ..auth import AuthenticatedUser, get_current_user
from ..data.claims_repo import ClaimsRepository
from .claims import get_claims_repo

router = APIRouter(prefix="/api", tags=["lookup"])


@router.get("/me")
def get_me(user: AuthenticatedUser = Depends(get_current_user)):
    """Return the verified caller's ID, role, and email."""
    return {"id": user.id, "role": user.role, "email": user.email}


@router.get("/trips")
def list_my_trips(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: ClaimsRepository = Depends(get_claims_repo),
):
    """Return trips owned by the signed-in user."""
    return repo.list_trips_for_employee(user.id)


@router.get("/policies")
def list_policies(
    _user: AuthenticatedUser = Depends(get_current_user),
    repo: ClaimsRepository = Depends(get_claims_repo),
):
    """Return active expense categories and their limits."""
    return repo.list_policies()
