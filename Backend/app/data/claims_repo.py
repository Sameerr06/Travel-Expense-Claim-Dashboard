"""Supabase repository for claims, trips, expense_policies, profiles, and claim_reviews."""

from datetime import date
from typing import Any, Optional

from postgrest.exceptions import APIError
from supabase import Client, create_client

from ..config import get_settings
from ..errors import AppError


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


class ClaimsRepository:
    """Repository wrapping all Supabase queries for the claims domain."""

    def __init__(self, client: Client) -> None:
        self._client = client

    @property
    def client(self) -> Client:
        return self._client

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
        filters = dict(
            employee_id=employee_id,
            status_filter=status_filter,
            search=search,
            category=category,
            date_from=date_from,
            date_to=date_to,
        )
        query = self._filtered_claims(self.client.table("claims").select("*", count="exact"), **filters)

        query = query.order(sort, desc=(direction == "desc"))
        if sort != "id":
            query = query.order("id", desc=(direction == "desc"))

        start = (page - 1) * page_size
        end = start + page_size - 1
        try:
            result = query.range(start, end).execute()
        except APIError as exc:
            # PostgREST refuses an offset past the last row (PGRST103). The contract is
            # an empty page that still reports the filtered total.
            if exc.code != "PGRST103":
                raise
            count_query = self._filtered_claims(
                self.client.table("claims").select("id", count="exact", head=True), **filters
            )
            count_result = count_query.execute()
            return {
                "items": [],
                "total": count_result.count or 0,
                "page": page,
                "page_size": page_size,
            }
        return {
            "items": result.data or [],
            "total": result.count if result.count is not None else len(result.data or []),
            "page": page,
            "page_size": page_size,
        }

    @staticmethod
    def _filtered_claims(
        query: Any,
        employee_id: Optional[str],
        status_filter: Optional[str],
        search: Optional[str],
        category: Optional[str],
        date_from: Optional[date],
        date_to: Optional[date],
    ) -> Any:
        """Apply the list filters shared by the page query and the count query."""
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
                # Characters with meaning in PostgREST's or=() filter syntax.
                .replace("(", " ")
                .replace(")", " ")
                .replace('"', " ")
            )
            query = query.or_(
                f"category.ilike.%{safe_search}%,description.ilike.%{safe_search}%"
            )
        return query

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

    def get_claim_display_names(self, claim_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Map claim ID to its trip and owner names (migration 0005).

        Returns an empty mapping when the database function is not installed yet,
        so the list and detail pages still load without names.
        """
        if not claim_ids:
            return {}
        try:
            result = self.client.rpc(
                "claim_display_names", {"p_claim_ids": claim_ids}
            ).execute()
        except APIError as exc:
            if exc.code == "PGRST202":
                return {}
            raise
        return {str(row["claim_id"]): row for row in (result.data or [])}

    def get_reviewer_names(self, claim_id: str) -> dict[str, str]:
        """Map review ID to the reviewer's name for one claim (migration 0005)."""
        try:
            result = self.client.rpc(
                "claim_reviewer_names", {"p_claim_id": claim_id}
            ).execute()
        except APIError as exc:
            if exc.code == "PGRST202":
                return {}
            raise
        return {str(row["review_id"]): row["reviewer_name"] for row in (result.data or [])}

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

    def get_claim_by_idempotency_key(
        self, employee_id: str, idempotency_key: str
    ) -> Optional[dict[str, Any]]:
        """Fetch the caller's claim created with this Idempotency-Key (migration 0007)."""
        result = (
            self.client.table("claims")
            .select("*")
            .eq("employee_id", employee_id)
            .eq("idempotency_key", idempotency_key)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Insert a new claim row and return the persisted record."""
        try:
            result = self.client.table("claims").insert(payload).execute()
        except APIError as exc:
            # 23505: another request with the same Idempotency-Key was stored first.
            if exc.code == "23505" and "idempotency_key" in str(exc):
                raise AppError(
                    status_code=409,
                    code="duplicate_request",
                    message="This request was already received",
                ) from exc
            raise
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
        decision: str,
        comment: Optional[str] = None,
    ) -> dict[str, Any]:
        """Execute the atomic review_claim PostgreSQL RPC."""
        try:
            result = self.client.rpc(
                "review_claim",
                {
                    "p_claim_id": claim_id,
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
            if "uq_claim_reviews_one_decision" in msg:
                # Database backstop (migration 0007): the claim already has a decision.
                raise AppError(409, "conflict", "Claim has already been decided", field="status") from exc
            raise AppError(500, "database_error", "Atomic review transition failed") from exc

        if not result.data:
            raise AppError(500, "database_error", "Atomic review transition returned no data")
        return result.data
