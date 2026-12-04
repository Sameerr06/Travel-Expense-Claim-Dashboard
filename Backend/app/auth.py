"""Bearer token authentication and user identity resolution."""

from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Depends, Header

from .config import get_settings
from .data.claims_repo import ClaimsRepository, get_supabase_client
from .errors import AppError


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified caller identity and role."""

    id: str
    role: str
    email: Optional[str] = None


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


def _verify_token_and_get_user_id(token: str) -> tuple[str, Optional[str]]:
    """Verify locally first, then let Supabase validate tokens using other active keys."""
    settings = get_settings()
    if settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
            sub = payload.get("sub")
            if not sub:
                raise jwt.InvalidTokenError("Session token has no subject")
            return str(sub), payload.get("email")
        except jwt.PyJWTError:
            # Let Supabase validate tokens signed with a different active key.
            pass

    try:
        client = get_supabase_client()
        response = client.auth.get_user(token)
    except AppError:
        raise
    except Exception as exc:
        raise AppError(401, "unauthorized", "Invalid or expired session token") from exc

    user = getattr(response, "user", None)
    if not user or not getattr(user, "id", None):
        raise AppError(401, "unauthorized", "Invalid or expired session token")
    return str(user.id), getattr(user, "email", None)


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    """FastAPI dependency that resolves the verified user and their profile role."""
    token = _extract_bearer_token(authorization)
    user_id, email = _verify_token_and_get_user_id(token)

    repo = ClaimsRepository()
    profile = repo.get_profile_by_id(user_id)
    if not profile:
        raise AppError(
            status_code=403,
            code="forbidden",
            message="No user profile found for the authenticated account",
        )
    return AuthenticatedUser(
        id=str(profile["id"]),
        role=str(profile["role"]),
        email=profile.get("email") or email,
    )
