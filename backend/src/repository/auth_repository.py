"""Supabase Auth access: verify a session token."""

import httpx
from supabase import Client
from supabase_auth.errors import (
    AuthApiError,
    AuthError,
    AuthInvalidJwtError,
    AuthSessionMissingError,
)

from database import get_user_supabase_client
from src.exceptions import AppError


def verify_token(token: str) -> tuple[Client, object]:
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
