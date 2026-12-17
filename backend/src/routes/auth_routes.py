"""HTTP route for the verified caller: GET /api/me.

Sign-in itself happens in the browser against Supabase Auth; the API only
verifies the session token on every request.
"""

from fastapi import APIRouter, Depends

from src.controllers import auth_controller
from src.models.user_model import AuthenticatedUser
from src.service.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["lookup"])


@router.get("/me")
def get_me(user: AuthenticatedUser = Depends(get_current_user)):
    """Return the verified caller's ID, role, and email."""
    return auth_controller.get_me(user)
