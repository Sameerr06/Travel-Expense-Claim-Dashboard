"""Supabase repository for claims, trips, expense_policies, profiles, and claim_reviews."""

from datetime import date
from typing import Any, Optional

from supabase import Client, create_client

from ..config import get_settings
from ..errors import AppError

_supabase_client: Optional[Client] = None


def get_supabase_client() -> Client:
    """Lazily create and return the Supabase client."""
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client

    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise AppError(
            status_code=500,
            code="configuration_error",
            message="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env",
        )
    _supabase_client = create_client(
        settings.supabase_url, settings.supabase_service_role_key
    )
    return _supabase_client


class ClaimsRepository:
    """Repository wrapping all Supabase queries for the claims domain."""

    def __init__(self, client: Optional[Client] = None) -> None:
        self._client = client

    @property
    def client(self) -> Client:
        return self._client or get_supabase_client()

    def list_claims(
        self,
        employee_id: Optional[str] = None,
        status_filter: Optional[str] = None,
        search: Optional[str] = None,
        category: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        sort: str = "created_at",
        direction: str = "desc",
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """List visible claims with server-side search, filters, sorting, and range."""
        query = self.client.table("claims").select("*", count="exact")
        if employee_id:
            query = query.eq("employee_id", employee_id)
        if status_filter:
            query = query.eq("status", status_filter)
        if category:
            query = query.eq("category", category)
        if date_from:
            query = query.gte("expense_date", date_from.isoformat())
        if date_to:
            query = query.lte("expense_date", date_to.isoformat())
        if search:
            safe_search = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
                .replace(",", " ")
            )
            query = query.or_(
                f"category.ilike.%{safe_search}%,description.ilike.%{safe_search}%"
            )

        query = query.order(sort, desc=(direction == "desc"))
        if sort != "id":
            query = query.order("id", desc=(direction == "desc"))

        start = (page - 1) * page_size
        end = start + page_size - 1
        result = query.range(start, end).execute()
        return {
            "items": result.data or [],
            "total": result.count if result.count is not None else len(result.data or []),
            "page": page,
            "page_size": page_size,
        }

    def get_claim_by_id(self, claim_id: str) -> Optional[dict[str, Any]]:
        """Fetch a single claim by UUID, or None if not found."""
        result = (
            self.client.table("claims").select("*").eq("id", claim_id).limit(1).execute()
        )
        return result.data[0] if result.data else None

    def get_claim_reviews(self, claim_id: str) -> list[dict[str, Any]]:
        """Fetch review history rows for a claim ordered oldest first."""
        result = (
            self.client.table("claim_reviews")
            .select("*")
            .eq("claim_id", claim_id)
            .order("created_at", desc=False)
            .execute()
        )
        return result.data or []

    def get_trip_by_id(self, trip_id: str) -> Optional[dict[str, Any]]:
        """Fetch a trip by UUID, or None if not found."""
        result = (
            self.client.table("trips").select("*").eq("id", trip_id).limit(1).execute()
        )
        return result.data[0] if result.data else None

    def list_trips_for_employee(self, employee_id: str) -> list[dict[str, Any]]:
        """List trips owned by the given employee."""
        result = (
            self.client.table("trips")
            .select("*")
            .eq("employee_id", employee_id)
            .order("start_date", desc=True)
            .execute()
        )
        return result.data or []

    def get_policy_by_category(self, category: str) -> Optional[dict[str, Any]]:
        """Fetch the expense policy for a category, or None if missing."""
        result = (
            self.client.table("expense_policies")
            .select("*")
            .eq("category", category)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def list_policies(self) -> list[dict[str, Any]]:
        """List all expense policy categories and limits."""
        result = (
            self.client.table("expense_policies")
            .select("*")
            .order("category", desc=False)
            .execute()
        )
        return result.data or []

    def get_profile_by_id(self, profile_id: str) -> Optional[dict[str, Any]]:
        """Fetch a user profile by UUID, or None if not found."""
        result = (
            self.client.table("profiles")
            .select("*")
            .eq("id", profile_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Insert a new claim row and return the persisted record."""
        result = self.client.table("claims").insert(payload).execute()
        if not result.data:
            raise AppError(
                status_code=500,
                code="database_error",
                message="Claim was not saved",
            )
        return result.data[0]

    def update_claim(self, claim_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update an existing claim row and return the updated record."""
        result = (
            self.client.table("claims").update(updates).eq("id", claim_id).execute()
        )
        if not result.data:
            raise AppError(
                status_code=404,
                code="not_found",
                message="Claim not found",
                field="id",
            )
        return result.data[0]

    def review_claim_atomic(
        self,
        claim_id: str,
        reviewer_id: str,
        decision: str,
        comment: Optional[str] = None,
    ) -> dict[str, Any]:
        """Execute the atomic review_claim PostgreSQL RPC."""
        try:
            result = self.client.rpc(
                "review_claim",
                {
                    "p_claim_id": claim_id,
                    "p_reviewer_id": reviewer_id,
                    "p_decision": decision,
                    "p_comment": comment,
                },
            ).execute()
        except Exception as exc:
            msg = str(exc)
            if "SELF_APPROVAL:" in msg:
                raise AppError(403, "self_approval_forbidden", "You cannot approve your own claim") from exc
            if "FORBIDDEN_ROLE:" in msg:
                raise AppError(403, "forbidden", "Only finance reviewers can review claims") from exc
            if "NOT_FOUND:" in msg:
                raise AppError(404, "not_found", "Claim not found", field="id") from exc
            if "CONFLICT_STATE:" in msg:
                raise AppError(409, "conflict", "Claim has already been decided", field="status") from exc
            if "CONFLICT_RECEIPT:" in msg:
                raise AppError(409, "receipt_required", "Receipt required", field="receipt_path") from exc
            if "CONFLICT_LIMIT:" in msg:
                detail = msg.split("CONFLICT_LIMIT:", 1)[1].strip().splitlines()[0]
                raise AppError(409, "limit_exceeded", detail, field="amount") from exc
            if "VALIDATION_ERROR:" in msg:
                detail = msg.split("VALIDATION_ERROR:", 1)[1].strip().splitlines()[0]
                raise AppError(400, "validation_error", detail) from exc
            raise AppError(500, "database_error", "Atomic review transition failed") from exc

        if not result.data:
            raise AppError(500, "database_error", "Atomic review transition returned no data")
        return result.data
