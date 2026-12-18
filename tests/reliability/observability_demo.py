"""Day 18 Task 4 evidence: one successful request, controlled failures and their log lines.

Runs the real FastAPI app in-process against the Day 16 SQLite test database
(fictional fixtures, fake sign-in), so a signed-in request can be shown without
a real account. Prints each response's status and X-Request-ID, then the
structured log lines the app wrote, then a search for values that must never be
logged.

    python observability_demo.py > observability-log-sample.txt
"""

import io
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest  # noqa: E402,F401  (loads the Day 16 safe settings and support/ path)

from fastapi.testclient import TestClient  # noqa: E402
from support import app_harness  # noqa: E402
from support.app_harness import auth_header  # noqa: E402
from support.fixtures import CLAIM_ASHA_APPROVED, CLAIM_ASHA_SUBMITTED, EMPLOYEE_ASHA, REVIEWER_KIRAN, TRIP_ASHA  # noqa: E402
from support.sqlite_db import TestDatabase  # noqa: E402

from src.utils import observability  # noqa: E402
from main import app  # noqa: E402

KEY = "6f1c2b9e-1d4a-4c8e-9a51-0b7d3e2f4a10"
SEARCH = "private-search-phrase"
NOTE = "Private medical note for retry"


def main() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(observability.JsonFormatter())
    logging.getLogger(observability.LOGGER_NAME).handlers = [handler]

    app_harness.install(TestDatabase())
    asha, kiran = auth_header(EMPLOYEE_ASHA), auth_header(REVIEWER_KIRAN)
    body = {"trip_id": TRIP_ASHA, "category": "Meals", "amount": 640.5, "expense_date": "2026-11-25",
            "description": NOTE, "receipt_path": "receipts/retry-test.jpg"}

    def boom(*_args, **_kwargs):
        raise RuntimeError("password=fixture-password-value in a leaked message")

    scenarios = [
        ("Successful request: employee lists claims with a search",
         lambda c: c.get(f"/api/claims?search={SEARCH}", headers=asha)),
        ("Successful write: create claim with Idempotency-Key",
         lambda c: c.post("/api/claims", json=body, headers={**asha, "Idempotency-Key": KEY})),
        ("Retry of the same create (lost response)",
         lambda c: c.post("/api/claims", json=body, headers={**asha, "Idempotency-Key": KEY})),
        ("Controlled failure: approve an already Approved claim",
         lambda c: c.post(f"/api/claims/{CLAIM_ASHA_APPROVED}/review", json={"decision": "Approved"}, headers=kiran)),
        ("Controlled failure: invalid session token",
         lambda c: c.get("/api/me", headers={"Authorization": "Bearer not-a-real-token-value"})),
    ]
    with TestClient(app, raise_server_exceptions=False) as client:
        print("RESPONSES")
        for title, call in scenarios:
            res = call(client)
            replay = " (Idempotent-Replayed: true)" if res.headers.get("idempotent-replayed") else ""
            print(f"- {title}: HTTP {res.status_code}{replay}, X-Request-ID {res.headers['x-request-id']}")

        import src.service.claim_service as claim_service

        original = claim_service.ClaimService.get_claim_detail
        claim_service.ClaimService.get_claim_detail = boom
        try:
            res = client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=asha)
        finally:
            claim_service.ClaimService.get_claim_detail = original
        print(f"- Unexpected error (injected RuntimeError): HTTP {res.status_code}, "
              f"X-Request-ID {res.headers['x-request-id']}, body {res.text}")
    app_harness.uninstall()

    text = stream.getvalue()
    print("\nSTRUCTURED LOG LINES (stdout of the app)")
    print(text.rstrip())
    print("\nSEARCH OF THE LOG OUTPUT FOR VALUES THAT MUST NOT APPEAR")
    for value in ["fixture-token-asha", "fixture-token-kiran", "not-a-real-token-value", "Bearer", SEARCH, NOTE,
                  KEY, CLAIM_ASHA_SUBMITTED, CLAIM_ASHA_APPROVED, EMPLOYEE_ASHA, "asha.employee@example.test",
                  "fixture-password-value", "test-anon-key-not-a-secret", "supabase.invalid"]:
        print(f"- {value!r}: {'FOUND' if value in text else 'not found'}")


if __name__ == "__main__":
    main()
