"""Bearer token authentication and user identity resolution."""

from dataclasses import dataclass, field
from typing import Optional

import httpx
from fastapi import Depends, Header
from supabase import Client
from supabase_auth.errors import (
    AuthApiError,
    AuthError,
    AuthInvalidJwtError,
    AuthSessionMissingError,
)

from .data.claims_repo import ClaimsRepository, get_user_supabase_client
from .errors import AppError


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified caller identity and role."""

    id: str
    role: str
    email: Optional[str] = None
    access_token: str = field(repr=False, compare=False, default="")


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


def _verify_token(token: str) -> tuple[Client, object]:
    """Ask Supabase Auth to validate the token signature, expiry, and claims."""
    try:
        client = get_user_supabase_client(token)
        response = client.auth.get_user(token)
    except AuthApiError as exc:
        if exc.status in (400, 401, 403):
            raise AppError(401, "unauthorized", "Invalid or expired session token") from exc
        raise AppError(503, "auth_unavailable", "Supabase Auth is temporarily unavailable") from exc
    except (AuthInvalidJwtError, AuthSessionMissingError) as exc:
        raise AppError(401, "unauthorized", "Invalid or expired session token") from exc
    except AuthError as exc:
        # Network failures (e.g. TLS handshake timeouts) surface as AuthRetryableError.
        raise AppError(503, "auth_unavailable", "Supabase Auth is temporarily unavailable") from exc
    except httpx.HTTPError as exc:
        raise AppError(503, "auth_unavailable", "Supabase Auth is temporarily unavailable") from exc

    user = getattr(response, "user", None)
    if not user or not getattr(user, "id", None):
        raise AppError(401, "unauthorized", "Invalid or expired session token")
    return client, user


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    """Resolve identity and role from a Supabase-verified session and profile."""
    token = _extract_bearer_token(authorization)
    client, auth_user = _verify_token(token)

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
