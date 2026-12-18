"""Day 20 request trace: one claim followed from creation to approval.

Drives the real FastAPI app (routes, controllers, services, validation, error
handlers, request-ID middleware) through HTTP, with the Day 16 test harness in
place of Supabase: a fixed fictional token stands in for a verified Supabase
session, and a SQLite database stands in for PostgreSQL. Nothing leaves this
machine and no real account is used.

What it records, for architecture.md:
- the employee's POST /api/claims (201) and the new claim ID,
- the reviewer's POST /api/claims/{id}/review (200), the review row and the
  request ID that the API returns and logs,
- the stored rows afterwards,
- one denied action: the employee calls the review endpoint on their own claim
  (403), and the row and history are unchanged.

The same rules on real PostgreSQL (RLS policies and the review_claim function)
are covered by Day 19 tests/release_check.py.

Usage (from this folder; TRAVEL_APP_ROOT defaults to this repository):
    python trace_request.py > request-trace.txt
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAY16_TESTS = HERE.parent / "regression"
APP_ROOT = Path(os.environ.get("TRAVEL_APP_ROOT") or HERE.parents[1]).resolve()

# Never read the real project from backend/.env (load_dotenv keeps values already set).
os.environ["SUPABASE_URL"] = "http://supabase.invalid"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key-not-a-secret"
os.environ["ALLOWED_ORIGIN"] = "http://127.0.0.1:5516"
sys.path[:0] = [str(APP_ROOT / "backend"), str(DAY16_TESTS)]

from fastapi.testclient import TestClient  # noqa: E402
from support import app_harness, fixtures  # noqa: E402
from support.sqlite_db import TestDatabase  # noqa: E402

db = TestDatabase()
app_harness.install(db)
from main import app  # noqa: E402

employee = app_harness.auth_header(fixtures.EMPLOYEE_ASHA)
reviewer = app_harness.auth_header(fixtures.REVIEWER_KIRAN)


def show(title, response):
    print(f"\n## {title}")
    print(f"{response.request.method} {response.request.url.path} -> {response.status_code}")
    print("X-Request-ID:", response.headers.get("x-request-id"))
    print(json.dumps(response.json(), indent=2, sort_keys=True))


with TestClient(app) as client:
    created = client.post(
        "/api/claims",
        headers={**employee, "Idempotency-Key": "7a1c3e52-1d2b-4c8e-9f00-000000000020"},
        json={
            "trip_id": fixtures.TRIP_ASHA,
            "category": "Meals",
            "amount": 1200,
            "expense_date": "2026-11-25",
            "description": "Client lunch (fictional, Day 20 trace)",
            "receipt_path": "receipts/day20-trace.jpg",
        },
    )
    show("1. Employee creates the claim", created)
    claim_id = created.json()["id"]

    denied = client.post(f"/api/claims/{claim_id}/review", headers=employee, json={"decision": "Approved"})
    show("2. Denied: the employee tries to approve their own claim", denied)
    print("row after denial:", {k: db.claim_row(claim_id)[k] for k in ("status", "amount", "updated_at")},
          "reviews:", len(db.review_rows(claim_id)))

    approved = client.post(
        f"/api/claims/{claim_id}/review", headers=reviewer, json={"decision": "Approved", "comment": "Within policy"}
    )
    show("3. Finance reviewer approves", approved)

    print("\n## 4. Stored rows")
    row = db.claim_row(claim_id)
    print("claims:", {k: row[k] for k in ("id", "employee_id", "category", "amount", "status")})
    for r in db.review_rows(claim_id):
        print("claim_reviews:", {k: r[k] for k in ("id", "claim_id", "reviewer_id", "decision",
                                                     "previous_status", "new_status", "comment")})

    again = client.get(f"/api/claims/{claim_id}", headers=employee)
    print("\n## 5. Employee reopens the claim:", again.status_code, again.json()["status"],
          "reviews:", len(again.json()["reviews"]))

app_harness.uninstall()
