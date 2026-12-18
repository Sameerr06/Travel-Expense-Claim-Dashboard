"""Day 18 Task 3/4: duplicate-safe writes, health/readiness and structured logs.

Runs the real FastAPI app against the Day 16 SQLite test database with
fictional fixtures. The SQLite database copies the migration 0007 guards
(unique Idempotency-Key per employee, one decision per claim).
"""

import io
import json
import logging
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from support import app_harness
from support.app_harness import auth_header
from support.fixtures import (
    CLAIM_ASHA_APPROVED,
    CLAIM_ASHA_SUBMITTED,
    EMPLOYEE_ASHA,
    EMPLOYEE_RAVI,
    REVIEWER_KIRAN,
    TRIP_ASHA,
    TRIP_RAVI,
)
from support.sqlite_db import TestDatabase

import main as app_main
from src.utils import observability
from config import Settings
from main import app

from day16_conftest import BROWSER_ORIGIN

ASHA = auth_header(EMPLOYEE_ASHA)
RAVI = auth_header(EMPLOYEE_RAVI)
KIRAN = auth_header(REVIEWER_KIRAN)
KEY = "6f1c2b9e-1d4a-4c8e-9a51-0b7d3e2f4a10"


@pytest.fixture
def db():
    database = TestDatabase()
    app_harness.install(database)
    yield database
    app_harness.uninstall()


@pytest.fixture
def client(db):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def logs():
    """Capture the app's structured log lines as text."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(observability.JsonFormatter())
    logger = logging.getLogger(observability.LOGGER_NAME)
    logger.addHandler(handler)
    yield stream
    logger.removeHandler(handler)


def lines(stream):
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def new_claim(trip=TRIP_ASHA, **overrides):
    body = {
        "trip_id": trip,
        "category": "Meals",
        "amount": 640.50,
        "expense_date": "2026-11-25",
        "description": "Retry test dinner",
        "receipt_path": "receipts/retry-test.jpg",
    }
    body.update(overrides)
    return body


def with_key(headers, key=KEY):
    return {**headers, "Idempotency-Key": key}


# ------------------------------------------------------- Task 3: create claim


def test_create_with_key_stores_one_claim_with_the_key(client, db):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    assert res.status_code == 201
    assert "idempotent-replayed" not in res.headers
    assert db.count("claims") == before + 1
    row = db.claim_row(res.json()["id"])
    assert row["idempotency_key"] == KEY
    assert row["request_fingerprint"]
    # The key and fingerprint stay server-side.
    assert "idempotency_key" not in res.json() and "request_fingerprint" not in res.json()


def test_repeating_the_same_request_returns_the_same_claim_and_stores_nothing_new(client, db):
    first = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    after_first = db.count("claims")
    second = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    assert second.status_code == 201
    assert second.headers["idempotent-replayed"] == "true"
    assert second.json() == first.json()
    assert db.count("claims") == after_first
    rows = db.query("select id from claims where idempotency_key = ?", (KEY,))
    assert [r["id"] for r in rows] == [first.json()["id"]]


def test_retry_racing_the_first_request_is_caught_by_the_unique_index(client, db, monkeypatch):
    """Both copies miss the lookup; the database refuses the second insert and it replays."""
    first = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    after_first = db.count("claims")
    real_lookup = app_harness.SqliteClaimsRepo.get_claim_by_idempotency_key
    calls = []

    def lookup_misses_once(self, employee_id, key):
        calls.append(key)
        return None if len(calls) == 1 else real_lookup(self, employee_id, key)

    monkeypatch.setattr(app_harness.SqliteClaimsRepo, "get_claim_by_idempotency_key", lookup_misses_once)
    second = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    assert second.status_code == 201
    assert second.headers["idempotent-replayed"] == "true"
    assert second.json()["id"] == first.json()["id"]
    assert len(calls) == 2
    assert db.count("claims") == after_first


def test_same_key_with_different_content_is_refused_and_stores_nothing(client, db):
    first = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    after_first = db.count("claims")
    res = client.post("/api/claims", json=new_claim(amount=999.00), headers=with_key(ASHA))
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "idempotency_key_reused"
    assert db.count("claims") == after_first
    assert float(db.claim_row(first.json()["id"])["amount"]) == 640.50


def test_keys_are_scoped_to_the_employee(client, db):
    asha = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    ravi = client.post("/api/claims", json=new_claim(trip=TRIP_RAVI), headers=with_key(RAVI))
    assert asha.status_code == ravi.status_code == 201
    assert asha.json()["id"] != ravi.json()["id"]


@pytest.mark.parametrize("bad_key", ["not-a-uuid", "", "6f1c2b9e1d4a"])
def test_malformed_key_is_400_and_stores_nothing(client, db, bad_key):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(), headers=with_key(ASHA, bad_key))
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"
    assert db.count("claims") == before


def test_requests_without_a_key_still_work(client, db):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(), headers=ASHA)
    assert res.status_code == 201
    assert db.count("claims") == before + 1
    assert db.claim_row(res.json()["id"])["idempotency_key"] is None


def test_preflight_allows_the_idempotency_header_and_exposes_request_id(client):
    res = client.options("/api/claims", headers={
        "Origin": BROWSER_ORIGIN,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
    })
    assert res.status_code == 200
    assert "idempotency-key" in res.headers["access-control-allow-headers"].lower()
    simple = client.get("/health", headers={"Origin": BROWSER_ORIGIN})
    assert "x-request-id" in simple.headers["access-control-expose-headers"].lower()


# ------------------------------------------------------- Task 3: review claim


def test_repeated_approval_changes_the_claim_once_and_keeps_one_history_row(client, db):
    first = client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review", json={"decision": "Approved"}, headers=KIRAN)
    assert first.status_code == 200
    second = client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review", json={"decision": "Approved"}, headers=KIRAN)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"
    assert db.claim_row(CLAIM_ASHA_SUBMITTED)["status"] == "Approved"
    assert len(db.review_rows(CLAIM_ASHA_SUBMITTED)) == 1


def test_stale_decision_on_a_decided_claim_is_refused(client, db):
    before = db.snapshot(CLAIM_ASHA_APPROVED)
    res = client.post(
        f"/api/claims/{CLAIM_ASHA_APPROVED}/review", json={"decision": "Rejected", "comment": "late"}, headers=KIRAN
    )
    assert res.status_code == 409
    assert db.snapshot(CLAIM_ASHA_APPROVED) == before


def test_database_refuses_a_second_decision_row(db):
    existing = db.review_rows(CLAIM_ASHA_APPROVED)[0]
    with pytest.raises(sqlite3.IntegrityError):
        with db.conn:
            db.conn.execute(
                "insert into claim_reviews values ('e0000000-0000-4000-8000-000000000999', ?, ?, 'Approved',"
                " null, 'Submitted', 'Approved', 'approved', '2026-12-16T00:00:00+00:00')",
                (CLAIM_ASHA_APPROVED, existing["reviewer_id"]),
            )
    assert len(db.review_rows(CLAIM_ASHA_APPROVED)) == 1


# -------------------------------------------------- Task 4: health and readiness


def test_health_answers_without_checking_dependencies(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert res.headers["x-request-id"]


def _settings(url="https://example-project.supabase.invalid", key="public-anon-key-for-tests"):
    return Settings(supabase_url=url, supabase_anon_key=key, allowed_origins=[], api_port=3001)


def _fake_supabase(monkeypatch, auth_status=200, rest_status=401, fail=None):
    def handler(request):
        if fail and fail in request.url.path:
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(auth_status if "/auth/v1/" in request.url.path else rest_status)

    real_client = httpx.Client
    monkeypatch.setattr(
        observability.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )


def test_ready_when_auth_and_database_answer(client, monkeypatch):
    monkeypatch.setattr(app_main, "get_settings", _settings)
    _fake_supabase(monkeypatch)
    res = client.get("/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ready", "checks": {"configuration": "ok", "auth": "ok", "database": "ok"}}


@pytest.mark.parametrize("kwargs, failing", [
    ({"auth_status": 503}, "auth"),
    ({"rest_status": 503}, "database"),
    ({"fail": "/rest/v1/"}, "database"),
])
def test_not_ready_names_the_failing_dependency_without_details(client, monkeypatch, logs, kwargs, failing):
    monkeypatch.setattr(app_main, "get_settings", _settings)
    _fake_supabase(monkeypatch, **kwargs)
    res = client.get("/ready")
    assert res.status_code == 503
    assert res.json()["status"] == "not_ready"
    assert res.json()["checks"][failing] == "unavailable"
    text = res.text + logs.getvalue()
    assert "supabase.invalid" not in text and "public-anon-key-for-tests" not in text


def test_not_ready_without_configuration(client, monkeypatch):
    monkeypatch.setattr(app_main, "get_settings", lambda: _settings(url="", key=""))
    res = client.get("/ready")
    assert res.status_code == 503
    assert res.json() == {"status": "not_ready", "checks": {"configuration": "missing"}}


# --------------------------------------------------------- Task 4: request logs


def test_successful_request_is_logged_with_id_route_status_and_duration(client, logs):
    res = client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=ASHA)
    assert res.status_code == 200
    (entry,) = [e for e in lines(logs) if e["event"] == "request"]
    assert entry["request_id"] == res.headers["x-request-id"]
    assert entry["method"] == "GET"
    assert entry["route"] == "/api/claims/{claim_id}"
    assert entry["status"] == 200
    assert isinstance(entry["duration_ms"], float)
    assert entry["level"] == "INFO"


def test_controlled_failure_is_logged_with_its_error_code(client, logs):
    res = client.post(f"/api/claims/{CLAIM_ASHA_APPROVED}/review", json={"decision": "Approved"}, headers=KIRAN)
    assert res.status_code == 409
    (entry,) = [e for e in lines(logs) if e["event"] == "request"]
    assert entry == {
        **entry,
        "request_id": res.headers["x-request-id"],
        "route": "/api/claims/{claim_id}/review",
        "status": 409,
        "error_code": "conflict",
        "level": "WARNING",
    }


def test_unexpected_error_is_logged_by_type_only_and_keeps_the_request_id(client, logs, monkeypatch, capsys):
    def boom(*_args, **_kwargs):
        raise RuntimeError("password=fixture-password-value in a leaked message")

    monkeypatch.setattr("src.service.claim_service.ClaimService.get_claim_detail", boom)
    res = client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=ASHA)
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "internal_error"
    (entry,) = [e for e in lines(logs) if e["event"] == "request"]
    assert entry["status"] == 500
    assert entry["error_type"] == "RuntimeError"
    assert any("boom" in frame for frame in entry["error_at"])
    assert entry["request_id"] == res.headers["x-request-id"]
    captured = capsys.readouterr()
    for text in (logs.getvalue(), captured.out, captured.err, res.text):
        assert "fixture-password-value" not in text


def test_replayed_create_is_marked_in_the_log(client, logs):
    client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    client.post("/api/claims", json=new_claim(), headers=with_key(ASHA))
    first, second = [e for e in lines(logs) if e["event"] == "request"]
    assert "replayed" not in first
    assert second["replayed"] is True and second["status"] == 201


def test_logs_never_contain_tokens_search_text_bodies_ids_or_keys(client, logs):
    secret_search = "private-search-phrase"
    private_note = "Private medical note for retry"
    client.get(f"/api/claims?search={secret_search}", headers=ASHA)
    client.post("/api/claims", json=new_claim(description=private_note), headers=with_key(ASHA))
    client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=ASHA)
    client.get("/api/me", headers={"Authorization": "Bearer not-a-real-token-value"})
    text = logs.getvalue()
    assert len([e for e in lines(logs) if e["event"] == "request"]) == 4
    for forbidden in [
        "fixture-token-asha", "not-a-real-token-value", "Bearer", secret_search, private_note,
        KEY, CLAIM_ASHA_SUBMITTED, EMPLOYEE_ASHA, "asha.employee@example.test", "test-anon-key-not-a-secret",
    ]:
        assert forbidden not in text, forbidden


@pytest.mark.parametrize("incoming, kept", [
    ("trace-0123456789abcdef", True),
    ("bad id with spaces", False),
    ("short", False),
])
def test_incoming_request_id_is_kept_only_when_safe(client, incoming, kept):
    res = client.get("/health", headers={"X-Request-ID": incoming})
    assert (res.headers["x-request-id"] == incoming) is kept
