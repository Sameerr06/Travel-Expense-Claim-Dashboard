"""Server configuration loaded from backend/.env."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_service_role_key: str
    supabase_jwt_secret: str
    allowed_origins: list[str]
    api_port: int


def get_settings() -> Settings:
    """Return application settings from environment variables."""
    allowed_raw = os.getenv("ALLOWED_ORIGIN", "http://127.0.0.1:5500")
    return Settings(
        supabase_url=os.getenv("SUPABASE_URL", ""),
        supabase_service_role_key=os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", os.getenv("SUPABASE_KEY", "")
        ),
        supabase_jwt_secret=os.getenv("SUPABASE_JWT_SECRET", ""),
        allowed_origins=[o.strip() for o in allowed_raw.split(",") if o.strip()],
        api_port=int(os.getenv("API_PORT", "3001")),
    )
