"""Request handling for the signed-in caller's own identity."""

from src.models.user_model import AuthenticatedUser


def get_me(user: AuthenticatedUser) -> dict:
    """Return the verified caller's ID, role, and email."""
    return {"id": user.id, "role": user.role, "email": user.email}
