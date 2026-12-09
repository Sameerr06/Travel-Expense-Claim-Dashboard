"""Integration tests for /api/claims, /api/trips, /api/policies, and CORS."""

import copy
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import Mock, patch
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth import (  # noqa: E402
    AuthenticatedUser,
    _verify_token_and_get_user_id,
    get_current_user,
)
from app.main import app  # noqa: E402
from app.routers.claims import get_claims_repo  # noqa: E402
from app.errors import AppError  # noqa: E402

PRIYA_ID = "11111111-1111-4111-8111-111111111111"
ARJUN_ID = "22222222-2222-4222-8222-222222222222"
MEENA_ID = "33333333-3333-4333-8333-333333333333"

TRIP_PRIYA_1 = "44444444-4444-4444-8444-444444444441"
TRIP_MEENA_1 = "44444444-4444-4444-8444-444444444442"
UNKNOWN_UUID = "99999999-9999-4999-8999-999999999999"

CLAIM_C101 = "55555555-5555-4555-8555-555555555101"
CLAIM_C105 = "55555555-5555-4555-8555-555555555105"


class InMemoryClaimsRepo:
    def __init__(self) -> None:
        now = "2026-12-02T09:00:00Z"
        self.trips = {
            TRIP_PRIYA_1: {
                "id": TRIP_PRIYA_1,
                "employee_id": PRIYA_ID,
                "name": "Chennai Client Visit",
                "start_date": "2026-11-24",
                "end_date": "2026-11-26",
            },
            TRIP_MEENA_1: {
                "id": TRIP_MEENA_1,
                "employee_id": MEENA_ID,
                "name": "Bengaluru Training",
                "start_date": "2026-11-17",
                "end_date": "2026-11-18",
            },
        }
        self.policies = {
            "Meals": {"category": "Meals", "limit_amount": 1500.00},
            "Travel": {"category": "Travel", "limit_amount": 5000.00},
            "Lodging": {"category": "Lodging", "limit_amount": 4000.00},
        }
        self.claims: list[dict[str, Any]] = [
            {
                "id": CLAIM_C101,
                "trip_id": TRIP_PRIYA_1,
                "employee_id": PRIYA_ID,
                "category": "Meals",
                "amount": 1500.00,
                "expense_date": "2026-11-25",
                "description": "C-101: Team lunch during client visit",
                "receipt_path": "receipts/c-101.jpg",
                "status": "Submitted",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": CLAIM_C105,
                "trip_id": TRIP_PRIYA_1,
                "employee_id": PRIYA_ID,
                "category": "Travel",
                "amount": 3200.00,
                "expense_date": "2026-11-19",
                "description": "Cab to the vendor office and back",
                "receipt_path": "receipts/c-105.jpg",
                "status": "Approved",
                "created_at": now,
                "updated_at": now,
            },
        ]
        self.reviews = [
            {
                "id": "66666666-6666-4666-8666-666666666601",
                "claim_id": CLAIM_C105,
                "reviewer_id": ARJUN_ID,
                "decision": "Approved",
                "comment": "Within policy",
                "created_at": now,
            }
        ]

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
        rows = copy.deepcopy(self.claims)
        if employee_id:
            rows = [c for c in rows if c["employee_id"] == employee_id]
        if status_filter:
            rows = [c for c in rows if c["status"] == status_filter]
        if category:
            rows = [c for c in rows if c["category"].lower() == category.lower()]
        if date_from:
            rows = [c for c in rows if c["expense_date"] >= date_from.isoformat()]
        if date_to:
            rows = [c for c in rows if c["expense_date"] <= date_to.isoformat()]
        if search:
            needle = search.casefold()
            rows = [
                c
                for c in rows
                if needle in c["category"].casefold()
                or needle in c["description"].casefold()
            ]

        reverse = direction == "desc"

        def sort_value(claim: dict[str, Any]) -> tuple[Any, str]:
            value = claim.get(sort)
            if sort == "amount":
                value = float(value)
            return (value, claim["id"])

        rows.sort(
            key=lambda claim: (sort_value(claim)[0], sort_value(claim)[1]),
            reverse=reverse,
        )
        total = len(rows)
        start = (page - 1) * page_size
        paged = rows[start : start + page_size]
        return {
            "items": copy.deepcopy(paged),
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_claim_by_id(self, claim_id: str) -> Optional[dict[str, Any]]:
        for c in self.claims:
            if c["id"] == claim_id:
                return copy.deepcopy(c)
        return None

    def get_claim_reviews(self, claim_id: str) -> list[dict[str, Any]]:
        return copy.deepcopy([r for r in self.reviews if r["claim_id"] == claim_id])

    def get_trip_by_id(self, trip_id: str) -> Optional[dict[str, Any]]:
        return copy.deepcopy(self.trips.get(trip_id))

    def list_trips_for_employee(self, employee_id: str) -> list[dict[str, Any]]:
        return copy.deepcopy(
            [t for t in self.trips.values() if t["employee_id"] == employee_id]
        )

    def get_policy_by_category(self, category: str) -> Optional[dict[str, Any]]:
        return copy.deepcopy(self.policies.get(category))

    def list_policies(self) -> list[dict[str, Any]]:
        return copy.deepcopy(list(self.policies.values()))

    def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        row = {
            "id": str(uuid4()),
            **payload,
            "created_at": now,
            "updated_at": now,
        }
        self.claims.append(row)
        return copy.deepcopy(row)

    def update_claim(self, claim_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        for c in self.claims:
            if c["id"] == claim_id:
                c.update(updates)
                return copy.deepcopy(c)
        raise KeyError(claim_id)

    def review_claim_atomic(
        self,
        claim_id: str,
        reviewer_id: str,
        decision: str,
        comment: Optional[str] = None,
    ) -> dict[str, Any]:
        reviewer_profile = {
            PRIYA_ID: "employee",
            ARJUN_ID: "finance_reviewer",
            MEENA_ID: "finance_reviewer",
        }.get(reviewer_id)
        if reviewer_profile != "finance_reviewer":
            raise AppError(403, "forbidden", "Only finance reviewers can review claims")

        claim = next((c for c in self.claims if c["id"] == claim_id), None)
        if not claim:
            raise AppError(404, "not_found", "Claim not found", field="id")
        if str(claim["employee_id"]) == str(reviewer_id):
            raise AppError(
                403,
                "self_approval_forbidden",
                "You cannot approve your own claim",
            )
        if claim["status"] != "Submitted":
            raise AppError(
                409,
                "conflict",
                "Claim has already been decided",
                field="status",
            )

        clean_comment = comment.strip() if comment else None
        if decision == "Rejected" and not clean_comment:
            raise AppError(
                400,
                "validation_error",
                "Comment is required when rejecting a claim",
                field="comment",
            )
        if decision == "Approved":
            if not (claim.get("receipt_path") or "").strip():
                raise AppError(
                    409,
                    "receipt_required",
                    "Receipt required",
                    field="receipt_path",
                )
            policy = self.get_policy_by_category(claim["category"])
            if not policy:
                raise AppError(
                    409,
                    "policy_missing",
                    "Expense category does not have an active policy",
                    field="category",
                )
            if float(claim["amount"]) > float(policy["limit_amount"]):
                raise AppError(
                    409,
                    "limit_exceeded",
                    f"Amount exceeds the {claim['category']} limit",
                    field="amount",
                )

        previous_status = claim["status"]
        claim["status"] = decision
        claim["updated_at"] = datetime.now(timezone.utc).isoformat()
        review = {
            "id": str(uuid4()),
            "claim_id": claim_id,
            "reviewer_id": reviewer_id,
            "decision": decision,
            "comment": clean_comment,
            "previous_status": previous_status,
            "new_status": decision,
            "action": decision.lower(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.reviews.append(review)
        return {"claim": copy.deepcopy(claim), "review": copy.deepcopy(review)}


class ClaimsIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = InMemoryClaimsRepo()
        self.active_user = AuthenticatedUser(
            id=PRIYA_ID, role="employee", email="priya@example.com"
        )
        app.dependency_overrides[get_claims_repo] = lambda: self.repo
        app.dependency_overrides[get_current_user] = lambda: self.active_user
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()

    def test_health_and_cors_header(self) -> None:
        res = self.client.get("/health", headers={"Origin": "http://127.0.0.1:5500"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("access-control-allow-origin"), "http://127.0.0.1:5500")

    def test_lookup_trips_and_policies(self) -> None:
        trips_res = self.client.get("/api/trips")
        self.assertEqual(trips_res.status_code, 200)
        self.assertEqual(len(trips_res.json()), 1)
        self.assertEqual(trips_res.json()[0]["id"], TRIP_PRIYA_1)

        policies_res = self.client.get("/api/policies")
        self.assertEqual(policies_res.status_code, 200)
        self.assertEqual(len(policies_res.json()), 3)

    def test_search_filter_sort_and_pagination_contract(self) -> None:
        extra_claims = [
            {
                "id": "55555555-5555-4555-8555-555555555102",
                "trip_id": TRIP_PRIYA_1,
                "employee_id": PRIYA_ID,
                "category": "Travel",
                "amount": 900.00,
                "expense_date": "2026-11-20",
                "description": "Airport taxi",
                "receipt_path": "receipts/c-102.jpg",
                "status": "Submitted",
                "created_at": "2026-12-01T09:00:00Z",
                "updated_at": "2026-12-01T09:00:00Z",
            },
            {
                "id": "55555555-5555-4555-8555-555555555103",
                "trip_id": TRIP_PRIYA_1,
                "employee_id": PRIYA_ID,
                "category": "Lodging",
                "amount": 2200.00,
                "expense_date": "2026-11-21",
                "description": "Hotel stay",
                "receipt_path": "receipts/c-103.jpg",
                "status": "Rejected",
                "created_at": "2026-12-01T09:00:00Z",
                "updated_at": "2026-12-01T09:00:00Z",
            },
        ]
        self.repo.claims.extend(extra_claims)

        search_res = self.client.get("/api/claims", params={"search": "TEAM"})
        self.assertEqual(search_res.status_code, 200)
        search_page = search_res.json()
        self.assertEqual(search_page["total"], 1)
        self.assertEqual([item["id"] for item in search_page["items"]], [CLAIM_C101])

        combined_res = self.client.get(
            "/api/claims",
            params={
                "status": "Submitted",
                "category": "Travel",
                "search": "taxi",
                "sort": "amount",
                "direction": "asc",
                "page": 1,
                "page_size": 1,
            },
        )
        self.assertEqual(combined_res.status_code, 200)
        combined_page = combined_res.json()
        self.assertEqual(combined_page["total"], 1)
        self.assertEqual(combined_page["page"], 1)
        self.assertEqual(combined_page["page_size"], 1)
        self.assertEqual(len(combined_page["items"]), 1)
        self.assertEqual(combined_page["items"][0]["description"], "Airport taxi")

        page_one = self.client.get(
            "/api/claims",
            params={
                "status": "Submitted",
                "sort": "amount",
                "direction": "asc",
                "page": 1,
                "page_size": 1,
            },
        ).json()
        page_two = self.client.get(
            "/api/claims",
            params={
                "status": "Submitted",
                "sort": "amount",
                "direction": "asc",
                "page": 2,
                "page_size": 1,
            },
        ).json()
        ids_one = [item["id"] for item in page_one["items"]]
        ids_two = [item["id"] for item in page_two["items"]]
        self.assertEqual(page_one["total"], 2)
        self.assertEqual(len(set(ids_one).intersection(ids_two)), 0)

        tied_res = self.client.get(
            "/api/claims",
            params={
                "sort": "created_at",
                "direction": "desc",
                "page": 1,
                "page_size": 10,
            },
        )
        tied_ids = [item["id"] for item in tied_res.json()["items"]]
        self.assertEqual(tied_ids[:2], [CLAIM_C105, CLAIM_C101])

    def test_seven_record_middle_and_last_pages(self) -> None:
        for number in range(106, 113):
            claim_id = f"55555555-5555-4555-8555-{number:012d}"
            self.repo.claims.append(
                {
                    "id": claim_id,
                    "trip_id": TRIP_PRIYA_1,
                    "employee_id": PRIYA_ID,
                    "category": "Meals",
                    "amount": float(number),
                    "expense_date": "2026-11-25",
                    "description": f"Pagination claim {number}",
                    "receipt_path": f"receipts/c-{number}.jpg",
                    "status": "Submitted",
                    "created_at": "2026-12-01T09:00:00Z",
                    "updated_at": "2026-12-01T09:00:00Z",
                }
            )

        first = self.client.get(
            "/api/claims",
            params={"sort": "amount", "direction": "asc", "page": 1, "page_size": 3},
        ).json()
        middle = self.client.get(
            "/api/claims",
            params={"sort": "amount", "direction": "asc", "page": 2, "page_size": 3},
        ).json()
        last = self.client.get(
            "/api/claims",
            params={"sort": "amount", "direction": "asc", "page": 3, "page_size": 3},
        ).json()

        self.assertEqual(first["total"], 9)
        self.assertEqual(len(first["items"]), 3)
        self.assertEqual(len(middle["items"]), 3)
        self.assertEqual(len(last["items"]), 3)
        first_ids = {item["id"] for item in first["items"]}
        middle_ids = {item["id"] for item in middle["items"]}
        last_ids = {item["id"] for item in last["items"]}
        self.assertFalse(first_ids & middle_ids)
        self.assertFalse(middle_ids & last_ids)
        self.assertFalse(first_ids & last_ids)

    def test_search_filter_and_pagination_edge_cases(self) -> None:
        res_blank = self.client.get("/api/claims", params={"search": "   "})
        self.assertEqual(res_blank.status_code, 200)
        self.assertEqual(res_blank.json()["total"], 2)

        res_exact_category = self.client.get(
            "/api/claims", params={"search": "Meals"}
        )
        self.assertEqual(res_exact_category.status_code, 200)
        self.assertEqual(
            [item["id"] for item in res_exact_category.json()["items"]],
            [CLAIM_C101],
        )
        self.assertEqual(res_exact_category.json()["total"], 1)

        res_partial_description = self.client.get(
            "/api/claims", params={"search": "team lunch"}
        )
        self.assertEqual(res_partial_description.status_code, 200)
        self.assertEqual(res_partial_description.json()["total"], 1)
        self.assertEqual(
            res_partial_description.json()["items"][0]["id"],
            CLAIM_C101,
        )

        res_special = self.client.get("/api/claims", params={"search": "%*"})
        self.assertEqual(res_special.status_code, 200)
        self.assertEqual(res_special.json()["total"], 0)

        res_no_match = self.client.get(
            "/api/claims", params={"search": "does-not-exist"}
        )
        self.assertEqual(res_no_match.status_code, 200)
        self.assertEqual(res_no_match.json()["items"], [])
        self.assertEqual(res_no_match.json()["total"], 0)

        res_invalid_status = self.client.get(
            "/api/claims", params={"status": "Cancelled"}
        )
        self.assertEqual(res_invalid_status.status_code, 400)

        res_invalid_category = self.client.get(
            "/api/claims", params={"category": "Entertainment"}
        )
        self.assertEqual(res_invalid_category.status_code, 400)

        res_invalid_page = self.client.get("/api/claims", params={"page": 0})
        self.assertEqual(res_invalid_page.status_code, 400)

        res_max_size = self.client.get(
            "/api/claims", params={"page_size": 51}
        )
        self.assertEqual(res_max_size.status_code, 400)

        res_beyond_end = self.client.get(
            "/api/claims", params={"page": 99, "page_size": 10}
        )
        self.assertEqual(res_beyond_end.status_code, 200)
        self.assertEqual(res_beyond_end.json()["items"], [])
        self.assertEqual(res_beyond_end.json()["total"], 2)

        res_date_range = self.client.get(
            "/api/claims",
            params={"date_from": "2026-11-20", "date_to": "2026-11-25"},
        )
        self.assertEqual(res_date_range.status_code, 200)
        self.assertEqual(res_date_range.json()["total"], 1)
        self.assertEqual(
            [item["id"] for item in res_date_range.json()["items"]],
            [CLAIM_C101],
        )

        res_reverse_dates = self.client.get(
            "/api/claims",
            params={"date_from": "2026-11-25", "date_to": "2026-11-20"},
        )
        self.assertEqual(res_reverse_dates.status_code, 400)

    def test_create_read_edit_roundtrip(self) -> None:
        before = len(self.repo.claims)
        create_res = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 1200.00,
                "expense_date": "2026-11-25",
                "description": "Team lunch",
                "receipt_path": "receipts/new.jpg",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        claim_id = create_res.json()["id"]
        self.assertEqual(len(self.repo.claims), before + 1)

        read_res = self.client.get(f"/api/claims/{claim_id}")
        self.assertEqual(read_res.status_code, 200)
        self.assertEqual(read_res.json()["id"], claim_id)

        patch_res = self.client.patch(
            f"/api/claims/{claim_id}",
            json={"amount": 1350.00, "description": "Team lunch updated"},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["amount"], 1350.00)

    def test_malformed_amount_returns_400_and_keeps_count(self) -> None:
        before = len(self.repo.claims)
        res = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": "abc",
                "expense_date": "2026-11-28",
                "description": "Lunch",
            },
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["field"], "amount")
        self.assertEqual(len(self.repo.claims), before)

    def test_boundary_amounts_and_precision_validation(self) -> None:
        # Minimum valid positive amount (0.01)
        ok_min = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 0.01,
                "expense_date": "2026-11-25",
                "description": "Minimum boundary",
            },
        )
        self.assertEqual(ok_min.status_code, 201)

        before = len(self.repo.claims)
        # Zero amount rejected
        bad_zero = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 0,
                "expense_date": "2026-11-25",
                "description": "Zero amount",
            },
        )
        self.assertEqual(bad_zero.status_code, 400)
        self.assertEqual(bad_zero.json()["error"]["field"], "amount")

        # > 2 decimal places rejected
        bad_decimals = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 12.345,
                "expense_date": "2026-11-25",
                "description": "Too many decimals",
            },
        )
        self.assertEqual(bad_decimals.status_code, 400)
        self.assertEqual(bad_decimals.json()["error"]["field"], "amount")
        self.assertEqual(len(self.repo.claims), before)

    def test_blank_description_and_unsafe_receipt_path_rejected(self) -> None:
        before = len(self.repo.claims)
        blank_desc = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 100.00,
                "expense_date": "2026-11-25",
                "description": "   ",
            },
        )
        self.assertEqual(blank_desc.status_code, 400)
        self.assertEqual(blank_desc.json()["error"]["field"], "description")

        unsafe_path = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Meals",
                "amount": 100.00,
                "expense_date": "2026-11-25",
                "description": "Valid text",
                "receipt_path": "../etc/passwd",
            },
        )
        self.assertEqual(unsafe_path.status_code, 400)
        self.assertEqual(unsafe_path.json()["error"]["field"], "receipt_path")
        self.assertEqual(len(self.repo.claims), before)

    def test_unknown_category_and_empty_patch_rejected(self) -> None:
        before = len(self.repo.claims)
        bad_cat = self.client.post(
            "/api/claims",
            json={
                "trip_id": TRIP_PRIYA_1,
                "category": "Entertainment",
                "amount": 200.00,
                "expense_date": "2026-11-25",
                "description": "No policy",
            },
        )
        self.assertEqual(bad_cat.status_code, 400)
        self.assertEqual(bad_cat.json()["error"]["field"], "category")
        self.assertEqual(len(self.repo.claims), before)

        empty_patch = self.client.patch(f"/api/claims/{CLAIM_C101}", json={})
        self.assertEqual(empty_patch.status_code, 400)
        self.assertEqual(self.repo.get_claim_by_id(CLAIM_C101)["amount"], 1500.00)

    def test_protected_status_field_rejected_with_403(self) -> None:
        res = self.client.patch(
            f"/api/claims/{CLAIM_C101}",
            json={"status": "Approved"},
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self.repo.get_claim_by_id(CLAIM_C101)["status"], "Submitted")

    def test_unknown_claim_returns_404(self) -> None:
        res = self.client.get(f"/api/claims/{UNKNOWN_UUID}")
        self.assertEqual(res.status_code, 404)

    def test_disallowed_owner_edit_returns_403(self) -> None:
        self.active_user = AuthenticatedUser(
            id=MEENA_ID, role="employee", email="meena@example.com"
        )
        res = self.client.patch(f"/api/claims/{CLAIM_C101}", json={"amount": 100.00})
        self.assertEqual(res.status_code, 403)

    def test_edit_approved_claim_returns_409(self) -> None:
        res = self.client.patch(f"/api/claims/{CLAIM_C105}", json={"amount": 100.00})
        self.assertEqual(res.status_code, 409)

    def test_valid_review_updates_claim_and_appends_one_history_row(self) -> None:
        self.active_user = AuthenticatedUser(
            id=ARJUN_ID, role="finance_reviewer", email="arjun@example.com"
        )
        before_history = len(self.repo.get_claim_reviews(CLAIM_C101))
        before_status = self.repo.get_claim_by_id(CLAIM_C101)["status"]

        res = self.client.post(
            f"/api/claims/{CLAIM_C101}/review",
            json={"decision": "Approved", "comment": "Within policy"},
        )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(before_status, "Submitted")
        self.assertEqual(self.repo.get_claim_by_id(CLAIM_C101)["status"], "Approved")
        reviews = self.repo.get_claim_reviews(CLAIM_C101)
        self.assertEqual(len(reviews), before_history + 1)
        self.assertEqual(reviews[-1]["reviewer_id"], ARJUN_ID)
        self.assertEqual(reviews[-1]["previous_status"], "Submitted")
        self.assertEqual(reviews[-1]["new_status"], "Approved")

    def test_wrong_role_repeated_and_missing_comment_leave_claim_and_history_unchanged(
        self,
    ) -> None:
        before_claim = copy.deepcopy(self.repo.get_claim_by_id(CLAIM_C101))
        before_history = copy.deepcopy(self.repo.get_claim_reviews(CLAIM_C101))

        wrong_role = self.client.post(
            f"/api/claims/{CLAIM_C101}/review",
            json={"decision": "Approved"},
        )
        self.assertEqual(wrong_role.status_code, 403)

        repeated = self.client.post(
            f"/api/claims/{CLAIM_C105}/review",
            json={"decision": "Approved"},
        )
        self.assertEqual(repeated.status_code, 403)

        self.active_user = AuthenticatedUser(
            id=ARJUN_ID, role="finance_reviewer", email="arjun@example.com"
        )
        repeated = self.client.post(
            f"/api/claims/{CLAIM_C105}/review",
            json={"decision": "Rejected", "comment": "Second decision"},
        )
        self.assertEqual(repeated.status_code, 409)

        missing_comment = self.client.post(
            f"/api/claims/{CLAIM_C101}/review",
            json={"decision": "Rejected", "comment": "   "},
        )
        self.assertEqual(missing_comment.status_code, 400)

        self.assertEqual(self.repo.get_claim_by_id(CLAIM_C101), before_claim)
        self.assertEqual(
            self.repo.get_claim_reviews(CLAIM_C101),
            before_history,
        )

    def test_unmet_policy_precondition_has_no_partial_update(self) -> None:
        self.active_user = AuthenticatedUser(
            id=ARJUN_ID, role="finance_reviewer", email="arjun@example.com"
        )
        over_limit = copy.deepcopy(self.repo.claims[0])
        over_limit["id"] = "55555555-5555-4555-8555-555555555104"
        over_limit["amount"] = 1501.00
        self.repo.claims.append(over_limit)
        before_history = len(self.repo.get_claim_reviews(over_limit["id"]))

        res = self.client.post(
            f"/api/claims/{over_limit['id']}/review",
            json={"decision": "Approved", "comment": "Check limit"},
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(
            self.repo.get_claim_by_id(over_limit["id"])["status"],
            "Submitted",
        )
        self.assertEqual(
            len(self.repo.get_claim_reviews(over_limit["id"])),
            before_history,
        )

    def test_second_competing_review_sends_409_and_adds_only_one_event(self) -> None:
        self.active_user = AuthenticatedUser(
            id=ARJUN_ID, role="finance_reviewer", email="arjun@example.com"
        )
        first = self.client.post(
            f"/api/claims/{CLAIM_C101}/review",
            json={"decision": "Approved", "comment": "First decision"},
        )
        second = self.client.post(
            f"/api/claims/{CLAIM_C101}/review",
            json={"decision": "Rejected", "comment": "Second decision"},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(len(self.repo.get_claim_reviews(CLAIM_C101)), 1)


class TokenVerificationTests(unittest.TestCase):
    @patch("app.auth.get_supabase_client")
    @patch(
        "app.auth.jwt.decode",
        side_effect=jwt.InvalidSignatureError("invalid signature"),
    )
    @patch("app.auth.get_settings")
    def test_local_signature_failure_falls_back_to_supabase_auth(
        self, get_settings: Mock, decode_token: Mock, get_client: Mock
    ) -> None:
        get_settings.return_value.supabase_jwt_secret = "configured-secret"
        auth_client = Mock()
        auth_client.auth.get_user.return_value = SimpleNamespace(
            user=SimpleNamespace(id=PRIYA_ID, email="priya@example.com")
        )
        get_client.return_value = auth_client

        identity = _verify_token_and_get_user_id("supabase-access-token")

        self.assertEqual(identity, (PRIYA_ID, "priya@example.com"))
        decode_token.assert_called_once()
        auth_client.auth.get_user.assert_called_once_with("supabase-access-token")


if __name__ == "__main__":
    unittest.main()
