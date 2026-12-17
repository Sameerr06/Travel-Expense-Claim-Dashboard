"""Supabase connection: one client per request, acting as the verified caller."""

from supabase import Client, create_client

from config import get_settings
from src.exceptions import AppError


def get_user_supabase_client(access_token: str) -> Client:
    """Create a Supabase client whose database requests run as the verified user."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise AppError(
            status_code=500,
            code="configuration_error",
            message="Set SUPABASE_URL and SUPABASE_ANON_KEY in backend/.env",
        )
    client = create_client(settings.supabase_url, settings.supabase_anon_key)
    client.postgrest.auth(access_token)
    return client
