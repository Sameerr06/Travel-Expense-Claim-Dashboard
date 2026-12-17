"""Consistent application error types and payload helpers."""

from typing import Optional


class AppError(Exception):
    """Domain or HTTP error rendered in the standard API error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        field: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field

    def to_dict(self) -> dict:
        """Return the standard error response body."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "field": self.field,
            }
        }
