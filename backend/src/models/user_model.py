"""The verified caller of an API request."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified caller identity and role."""

    id: str
    role: str
    email: Optional[str] = None
    access_token: str = field(repr=False, compare=False, default="")
