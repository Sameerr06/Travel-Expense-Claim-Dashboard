"""Authentication service: resolve the caller from the bearer token.

Supabase Auth verifies the token (src/repository/auth_repository.py); the
caller's profile row supplies the role.
"""

from typing import Optional

from fastapi import Header

from src.exceptions import AppError
from src.models.user_model import AuthenticatedUser
from src.repository.auth_repository import verify_token
from src.repository.claim_repository import ClaimsRepository


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Authentication required",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Invalid Authorization header format",
        )
    return parts[1].strip()


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    """Resolve identity and role from a Supabase-verified session and profile."""
    token = _extract_bearer_token(authorization)
    client, auth_user = verify_token(token)

    repo = ClaimsRepository(client)
    profile = repo.get_profile_by_id(str(auth_user.id))
    if not profile:
        raise AppError(
            status_code=403,
            code="forbidden",
            message="No user profile found for the authenticated account",
        )
    return AuthenticatedUser(
        id=str(profile["id"]),
        role=str(profile["role"]),
        email=profile.get("email") or getattr(auth_user, "email", None),
        access_token=token,
    )
