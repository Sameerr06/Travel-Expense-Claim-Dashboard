"""Server configuration loaded from environment variables (locally from backend/.env)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_anon_key: str
    allowed_origins: list[str]
    api_port: int


def get_settings() -> Settings:
    """Return application settings from environment variables."""
    allowed_raw = os.getenv("ALLOWED_ORIGIN", "http://127.0.0.1:5500")
    # A browser's Origin header never ends in "/", so a trailing slash pasted
    # from the address bar would otherwise block every request.
    origins = [o.strip().rstrip("/") for o in allowed_raw.split(",")]
    return Settings(
        supabase_url=os.getenv("SUPABASE_URL", "").strip(),
        supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
        allowed_origins=[o for o in origins if o],
        api_port=int(os.getenv("API_PORT", "3001")),
    )
