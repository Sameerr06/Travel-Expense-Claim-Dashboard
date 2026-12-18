"""A throwaway SQLite test database that stands in for the Supabase tables.

Each test builds a fresh in-memory database from the fictional fixtures, so
runs never depend on rows left behind by an earlier test and never touch a
real Supabase project.

SqliteClaimsRepo has the same methods as backend/src/repository/claim_repository.py and
copies the database rules the real project relies on:
- row level security from migrations 0003 and 0004 (who can see and write which rows),
- the review_claim RPC from migration 0003 (checks, status update and history row
  in one transaction),
- the display-name functions from migration 0005,
- the Day 18 retry guards from migration 0007 (one Idempotency-Key per employee,
  one decision per claim).
"""

import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from src.exceptions import AppError

from . import fixtures

SCHEMA = """
create table profiles (
  id text primary key,
  full_name text not null,
  email text,
  role text not null check (role in ('employee', 'finance_reviewer'))
);
create table trips (
  id text primary key,
  employee_id text not null references profiles(id),
  name text not null,
  start_date text not null,
  end_date text not null
);
create table expense_policies (
  category text primary key,
  limit_amount real not null check (limit_amount > 0)
);
create table claims (
  id text primary key,
  trip_id text not null references trips(id),
  employee_id text not null references profiles(id),
  category text not null references expense_policies(category),
  amount real not null check (amount > 0 and amount <= 99999999.99),
  expense_date text not null,
  description text not null check (length(trim(description)) between 1 and 500),
  receipt_path text,
  status text not null check (status in ('Submitted', 'Approved', 'Rejected')),
  created_at text not null,
  updated_at text not null,
  idempotency_key text,
  request_fingerprint text
);
create unique index uq_claims_employee_idempotency_key
  on claims (employee_id, idempotency_key) where idempotency_key is not null;
create table claim_reviews (
  id text primary key,
  claim_id text not null references claims(id),
  reviewer_id text not null references profiles(id),
  decision text not null check (decision in ('Approved', 'Rejected')),
  comment text,
  previous_status text not null,
  new_status text not null,
  action text not null,
  created_at text not null
);
create unique index uq_claim_reviews_one_decision on claim_reviews (claim_id);
"""

CLAIM_INSERT = (
    "insert into claims (id, trip_id, employee_id, category, amount, expense_date, description,"
    " receipt_path, status, created_at, updated_at, idempotency_key, request_fingerprint)"
    " values (:id, :trip_id, :employee_id, :category, :amount, :expense_date, :description,"
    " :receipt_path, :status, :created_at, :updated_at, :idempotency_key, :request_fingerprint)"
)
CLAIM_DEFAULTS = {"receipt_path": None, "idempotency_key": None, "request_fingerprint": None}

SORT_COLUMNS = {"created_at", "expense_date", "amount", "category", "id"}


class RowLevelSecurityError(Exception):
    """Raised when a write breaks a row level security policy (PostgREST 42501)."""


class TestDatabase:
    """In-memory database seeded with fictional fixtures."""

    __test__ = False  # not a pytest test class

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("pragma foreign_keys = on")
        self.lock = threading.RLock()
        self._clock = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
        self.conn.executescript(SCHEMA)
        self._seed()

    def now(self) -> str:
        """Strictly increasing timestamps keep ordering deterministic."""
        with self.lock:
            self._clock += timedelta(seconds=1)
            return self._clock.isoformat()

    def _seed(self) -> None:
        with self.lock, self.conn:
            for p in fixtures.PROFILES:
                self.conn.execute(
                    "insert into profiles values (:id, :full_name, :email, :role)", p
                )
            for t in fixtures.TRIPS:
                self.conn.execute(
                    "insert into trips values (:id, :employee_id, :name, :start_date, :end_date)", t
                )
            for pol in fixtures.POLICIES:
                self.conn.execute(
                    "insert into expense_policies values (:category, :limit_amount)", pol
                )
            for c in fixtures.CLAIMS:
                stamp = self.now()
                self.conn.execute(CLAIM_INSERT, {**CLAIM_DEFAULTS, **c, "created_at": stamp, "updated_at": stamp})
            for r in fixtures.REVIEWS:
                self.conn.execute(
                    "insert into claim_reviews values (:id, :claim_id, :reviewer_id, :decision,"
                    " :comment, :previous_status, :new_status, :action, :created_at)",
                    {**r, "created_at": self.now()},
                )

    # ---- direct reads used by test assertions (bypass row level security) ----

    def query(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def claim_row(self, claim_id: str) -> Optional[dict[str, Any]]:
        rows = self.query("select * from claims where id = ?", (claim_id,))
        return rows[0] if rows else None

    def review_rows(self, claim_id: str) -> list[dict[str, Any]]:
        return self.query(
            "select * from claim_reviews where claim_id = ? order by created_at", (claim_id,)
        )

    def count(self, table: str) -> int:
        assert table in {"claims", "claim_reviews", "profiles", "trips"}
        return self.query(f"select count(*) as n from {table}")[0]["n"]

    def snapshot(self, claim_id: str) -> dict[str, Any]:
        """Everything a rejected request must leave untouched."""
        return {
            "claim": self.claim_row(claim_id),
            "reviews": self.review_rows(claim_id),
            "claim_count": self.count("claims"),
            "review_count": self.count("claim_reviews"),
        }


class SqliteClaimsRepo:
    """Same interface as ClaimsRepository, scoped to one signed-in caller."""

    def __init__(self, db: TestDatabase, caller_id: str) -> None:
        self.db = db
        self.caller_id = caller_id

    # ---- row level security helpers ----

    def _caller_role(self) -> Optional[str]:
        rows = self.db.query("select role from profiles where id = ?", (self.caller_id,))
        return rows[0]["role"] if rows else None

    def _visible_claims_clause(self) -> tuple[str, list[Any]]:
        if self._caller_role() == "finance_reviewer":
            return "1 = 1", []
        return "c.employee_id = ?", [self.caller_id]

    # ---- reads ----

    def list_claims(
        self,
        employee_id=None,
        status_filter=None,
        search=None,
        category=None,
        date_from=None,
        date_to=None,
        sort="created_at",
        direction="desc",
        page=1,
        page_size=10,
    ) -> dict[str, Any]:
        where, params = self._visible_claims_clause()
        clauses = [where]
        if employee_id:
            clauses.append("c.employee_id = ?")
            params.append(employee_id)
        if status_filter:
            clauses.append("c.status = ?")
            params.append(status_filter)
        if category:
            clauses.append("lower(c.category) = lower(?)")
            params.append(category)
        if date_from:
            clauses.append("c.expense_date >= ?")
            params.append(date_from.isoformat())
        if date_to:
            clauses.append("c.expense_date <= ?")
            params.append(date_to.isoformat())
        if search:
            clauses.append("(c.category like ? or c.description like ?)")
            params.extend([f"%{search}%", f"%{search}%"])
        if sort not in SORT_COLUMNS:
            raise ValueError(sort)
        order = "desc" if direction == "desc" else "asc"
        base = f"from claims c where {' and '.join(clauses)}"
        total = self.db.query(f"select count(*) as n {base}", tuple(params))[0]["n"]
        items = self.db.query(
            f"select c.* {base} order by c.{sort} {order}, c.id {order} limit ? offset ?",
            tuple(params + [page_size, (page - 1) * page_size]),
        )
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def get_claim_by_id(self, claim_id: str) -> Optional[dict[str, Any]]:
        where, params = self._visible_claims_clause()
        rows = self.db.query(
            f"select c.* from claims c where c.id = ? and {where}", tuple([claim_id] + params)
        )
        return rows[0] if rows else None

    def get_claim_reviews(self, claim_id: str) -> list[dict[str, Any]]:
        if not self.get_claim_by_id(claim_id):
            return []
        return self.db.review_rows(claim_id)

    def get_claim_display_names(self, claim_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not claim_ids or len(claim_ids) > 50:
            return {}
        where, params = self._visible_claims_clause()
        marks = ",".join("?" for _ in claim_ids)
        rows = self.db.query(
            "select c.id as claim_id, t.name as trip_name, p.full_name as owner_name"
            " from claims c join trips t on t.id = c.trip_id join profiles p on p.id = c.employee_id"
            f" where c.id in ({marks}) and {where}",
            tuple(list(claim_ids) + params),
        )
        return {row["claim_id"]: row for row in rows}

    def get_reviewer_names(self, claim_id: str) -> dict[str, str]:
        if not self.get_claim_by_id(claim_id):
            return {}
        rows = self.db.query(
            "select cr.id as review_id, p.full_name as reviewer_name from claim_reviews cr"
            " join profiles p on p.id = cr.reviewer_id where cr.claim_id = ?",
            (claim_id,),
        )
        return {row["review_id"]: row["reviewer_name"] for row in rows}

    def get_trip_by_id(self, trip_id: str) -> Optional[dict[str, Any]]:
        # trips_select_owner: callers only see their own trips.
        rows = self.db.query(
            "select * from trips where id = ? and employee_id = ?", (trip_id, self.caller_id)
        )
        return rows[0] if rows else None

    def list_trips_for_employee(self, employee_id: str) -> list[dict[str, Any]]:
        return self.db.query(
            "select * from trips where employee_id = ? and employee_id = ? order by start_date desc",
            (employee_id, self.caller_id),
        )

    def get_policy_by_category(self, category: str) -> Optional[dict[str, Any]]:
        rows = self.db.query("select * from expense_policies where category = ?", (category,))
        return rows[0] if rows else None

    def list_policies(self) -> list[dict[str, Any]]:
        return self.db.query("select * from expense_policies order by category")

    def get_profile_by_id(self, profile_id: str) -> Optional[dict[str, Any]]:
        if profile_id != self.caller_id:  # profiles_select_self
            return None
        rows = self.db.query("select * from profiles where id = ?", (profile_id,))
        return rows[0] if rows else None

    # ---- writes ----

    def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        # claims_insert_own_submitted (migration 0004)
        owns_trip = self.db.query(
            "select 1 from trips where id = ? and employee_id = ?",
            (payload.get("trip_id"), self.caller_id),
        )
        if (
            payload.get("employee_id") != self.caller_id
            or payload.get("status") != "Submitted"
            or self._caller_role() != "employee"
            or not owns_trip
        ):
            raise RowLevelSecurityError("new row violates row-level security policy")
        stamp = self.db.now()
        row = {
            "id": str(uuid.uuid4()),
            **CLAIM_DEFAULTS,
            **payload,
            "created_at": stamp,
            "updated_at": stamp,
        }
        try:
            with self.db.lock, self.db.conn:
                self.db.conn.execute(CLAIM_INSERT, row)
        except sqlite3.IntegrityError as exc:
            # Same mapping as ClaimsRepository.create_claim for PostgreSQL 23505.
            if "idempotency_key" in str(exc):
                raise AppError(409, "duplicate_request", "This request was already received") from exc
            raise
        return self.db.claim_row(row["id"])

    def get_claim_by_idempotency_key(self, employee_id: str, idempotency_key: str) -> Optional[dict[str, Any]]:
        # claims_select_owner_or_reviewer: the employee filter keeps it to visible rows.
        where, params = self._visible_claims_clause()
        rows = self.db.query(
            f"select * from claims c where {where} and c.employee_id = ? and c.idempotency_key = ? limit 1",
            (*params, employee_id, idempotency_key),
        )
        return rows[0] if rows else None

    def update_claim(self, claim_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        # claims_update_own_submitted: only the owning employee's Submitted rows match.
        if self._caller_role() != "employee":
            matched = []
        else:
            matched = self.db.query(
                "select * from claims where id = ? and employee_id = ? and status = 'Submitted'",
                (claim_id, self.caller_id),
            )
        if not matched:
            raise AppError(404, "not_found", "Claim not found", field="id")
        merged = {**matched[0], **updates}
        owns_trip = self.db.query(
            "select 1 from trips where id = ? and employee_id = ?",
            (merged["trip_id"], self.caller_id),
        )
        if merged["employee_id"] != self.caller_id or merged["status"] != "Submitted" or not owns_trip:
            raise RowLevelSecurityError("new row violates row-level security policy")
        allowed = {
            "trip_id", "category", "amount", "expense_date", "description",
            "receipt_path", "updated_at",
        }
        assignments = {k: v for k, v in updates.items() if k in allowed}
        sets = ", ".join(f"{k} = :{k}" for k in assignments)
        with self.db.lock, self.db.conn:
            self.db.conn.execute(
                f"update claims set {sets} where id = :claim_id", {**assignments, "claim_id": claim_id}
            )
        return self.db.claim_row(claim_id)

    def review_claim_atomic(
        self, claim_id: str, decision: str, comment: Optional[str] = None
    ) -> dict[str, Any]:
        """Mirror of public.review_claim: all checks, then update + history in one transaction."""
        if decision not in ("Approved", "Rejected"):
            raise AppError(400, "validation_error", "Decision must be Approved or Rejected")
        clean = (comment or "").strip() or None
        if decision == "Rejected" and not clean:
            raise AppError(400, "validation_error", "Comment is required when rejecting a claim")
        if self._caller_role() != "finance_reviewer":
            raise AppError(403, "forbidden", "Only finance reviewers can review claims")

        with self.db.lock, self.db.conn:
            claim = self.db.claim_row(claim_id)
            if not claim:
                raise AppError(404, "not_found", "Claim not found", field="id")
            if claim["employee_id"] == self.caller_id:
                raise AppError(403, "self_approval_forbidden", "You cannot approve your own claim")
            if claim["status"] != "Submitted":
                raise AppError(409, "conflict", "Claim has already been decided", field="status")
            if decision == "Approved":
                if not (claim["receipt_path"] or "").strip():
                    raise AppError(409, "receipt_required", "Receipt required", field="receipt_path")
                policy = self.get_policy_by_category(claim["category"])
                if not policy or claim["amount"] > policy["limit_amount"]:
                    raise AppError(409, "limit_exceeded", "Amount exceeds the category limit", field="amount")

            stamp = self.db.now()
            self.db.conn.execute(
                "update claims set status = ?, updated_at = ? where id = ?",
                (decision, stamp, claim_id),
            )
            review = {
                "id": str(uuid.uuid4()),
                "claim_id": claim_id,
                "reviewer_id": self.caller_id,
                "decision": decision,
                "comment": clean,
                "previous_status": "Submitted",
                "new_status": decision,
                "action": decision.lower(),
                "created_at": stamp,
            }
            self.db.conn.execute(
                "insert into claim_reviews values (:id, :claim_id, :reviewer_id, :decision,"
                " :comment, :previous_status, :new_status, :action, :created_at)",
                review,
            )
        return {"claim": self.db.claim_row(claim_id), "review": review}
