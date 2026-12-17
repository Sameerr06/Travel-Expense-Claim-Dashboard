"""Request handling for the claim form's lookups: trips and expense policies."""

from src.models.user_model import AuthenticatedUser
from src.repository.claim_repository import ClaimsRepository


def list_my_trips(user: AuthenticatedUser, repo: ClaimsRepository):
    """Return trips owned by the signed-in user."""
    return repo.list_trips_for_employee(user.id)


def list_policies(repo: ClaimsRepository):
    """Return active expense categories and their limits."""
    return repo.list_policies()
