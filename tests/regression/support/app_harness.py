"""Wire the real FastAPI app to the SQLite test database.

Only two dependencies are replaced:
- get_current_user: instead of asking Supabase Auth to verify a JWT, a fixed
  fictional token maps to a fixture profile. The real bearer-header parsing
  (_extract_bearer_token) is still used, so missing or malformed headers are
  rejected exactly as in production.
- get_claims_repo: returns SqliteClaimsRepo scoped to the caller, the same way
  the real repository is scoped to the caller's JWT.

Routers, schemas, services, rules and error handlers are the real code.
"""

from typing import Optional

from fastapi import Depends, Header

from src.models.user_model import AuthenticatedUser

from src.service.auth_service import _extract_bearer_token, get_current_user
from src.exceptions import AppError
from main import app
from src.controllers.claim_controller import get_claims_repo

from . import fixtures
from .sqlite_db import SqliteClaimsRepo, TestDatabase

# Fictional session tokens. They only mean something to this test harness.
TOKENS = {
    "fixture-token-asha": fixtures.EMPLOYEE_ASHA,
    "fixture-token-ravi": fixtures.EMPLOYEE_RAVI,
    "fixture-token-kiran": fixtures.REVIEWER_KIRAN,
}
TOKEN_FOR = {user_id: token for token, user_id in TOKENS.items()}


def auth_header(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN_FOR[user_id]}"}


def install(db: TestDatabase) -> None:
    """Point the app at the given test database."""

    def fake_current_user(authorization: Optional[str] = Header(default=None)) -> AuthenticatedUser:
        token = _extract_bearer_token(authorization)
        user_id = TOKENS.get(token)
        if not user_id:
            raise AppError(401, "unauthorized", "Invalid or expired session token")
        profile = SqliteClaimsRepo(db, user_id).get_profile_by_id(user_id)
        if not profile:
            raise AppError(403, "forbidden", "No user profile found for the authenticated account")
        return AuthenticatedUser(
            id=profile["id"], role=profile["role"], email=profile["email"], access_token=token
        )

    def fake_repo(user: AuthenticatedUser = Depends(get_current_user)) -> SqliteClaimsRepo:
        return SqliteClaimsRepo(db, user.id)

    app.dependency_overrides[get_current_user] = fake_current_user
    app.dependency_overrides[get_claims_repo] = fake_repo


def uninstall() -> None:
    app.dependency_overrides.clear()
