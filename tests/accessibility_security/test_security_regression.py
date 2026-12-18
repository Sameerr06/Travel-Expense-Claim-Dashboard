"""Day 17 Task 3/4: security regression checks.

Runs the real FastAPI app against the Day 16 SQLite test database with
fictional fixtures. Each check matches a row in docs/evidence/security-checklist.md.
"""

import pytest
from fastapi.testclient import TestClient

from support import app_harness
from support.app_harness import auth_header
from support.fixtures import CLAIM_ASHA_SUBMITTED, CLAIM_RAVI_SUBMITTED, EMPLOYEE_ASHA, EMPLOYEE_RAVI
from support.sqlite_db import TestDatabase

from src.repository.claim_repository import ClaimsRepository
from main import app

from day16_conftest import BROWSER_ORIGIN

ASHA = auth_header(EMPLOYEE_ASHA)
RAVI = auth_header(EMPLOYEE_RAVI)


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


# ---------------------------------------------------------------- CORS allowlist


def test_preflight_from_frontend_allows_only_the_methods_and_headers_it_uses(client):
    res = client.options("/api/claims", headers={
        "Origin": BROWSER_ORIGIN,
        "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == BROWSER_ORIGIN
    assert res.headers["access-control-allow-methods"] == "GET, POST, PATCH"
    # The session travels as a bearer header, so credentialed CORS stays off.
    assert "access-control-allow-credentials" not in res.headers


@pytest.mark.parametrize("origin, method", [
    ("https://unlisted-origin.example", "GET"),
    (BROWSER_ORIGIN, "DELETE"),
    (BROWSER_ORIGIN, "PUT"),
])
def test_preflight_from_other_origins_or_for_unused_methods_is_refused(client, origin, method):
    res = client.options("/api/claims", headers={"Origin": origin, "Access-Control-Request-Method": method})
    # A non-2xx preflight makes the browser block the real request.
    assert res.status_code == 400
    if origin != BROWSER_ORIGIN:
        assert "access-control-allow-origin" not in res.headers


def test_simple_request_from_unlisted_origin_gets_no_cors_grant(client):
    res = client.get("/health", headers={"Origin": "https://unlisted-origin.example"})
    assert "access-control-allow-origin" not in res.headers


# ---------------------------------------------------------------- safe error responses


@pytest.mark.parametrize("path", ["/api/does-not-exist", "/api/claims/x/unknown"])
def test_unknown_routes_use_the_standard_error_envelope(client, path):
    res = client.get(path, headers=ASHA)
    assert res.status_code == 404
    assert res.json() == {"error": {"code": "http_error", "message": "Not Found", "field": None}}


def test_wrong_method_uses_the_standard_error_envelope(client):
    res = client.delete(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=ASHA)
    assert res.status_code == 405
    assert res.json()["error"]["code"] == "http_error"


def test_malformed_json_body_is_400_names_no_field_and_stores_nothing(client, db):
    before = db.count("claims")
    res = client.post("/api/claims", content=b'{"trip_id": ', headers={**ASHA, "Content-Type": "application/json"})
    assert res.status_code == 400
    body = res.json()["error"]
    assert body["code"] == "validation_error"
    # Before Day 17 this reported a character position ("field": "12") as a field name.
    assert body["field"] is None
    assert db.count("claims") == before


def test_unexpected_errors_do_not_leak_internals(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("secret connection string in a stack trace")

    monkeypatch.setattr("src.service.claim_service.ClaimService.get_claim_detail", boom)
    res = client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=ASHA)
    assert res.status_code == 500
    assert res.json() == {"error": {"code": "internal_error",
                                    "message": "An unexpected server error occurred", "field": None}}
    assert "secret" not in res.text


# ---------------------------------------------------------------- hidden actions called directly


def test_employee_calling_the_hidden_review_action_directly_is_403_and_changes_nothing(client, db):
    """The review form is hidden from employees; the API must refuse the call too."""
    before = db.snapshot(CLAIM_RAVI_SUBMITTED)
    res = client.post(f"/api/claims/{CLAIM_RAVI_SUBMITTED}/review", headers=ASHA,
                      json={"decision": "Approved", "comment": None})
    assert res.status_code == 403
    assert db.snapshot(CLAIM_RAVI_SUBMITTED) == before


def test_editing_the_id_in_the_url_does_not_open_another_employees_claim(client, db):
    before = db.snapshot(CLAIM_ASHA_SUBMITTED)
    assert client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=RAVI).status_code in (403, 404)
    res = client.patch(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=RAVI, json={"amount": 1})
    assert res.status_code in (403, 404)
    assert db.snapshot(CLAIM_ASHA_SUBMITTED) == before


# ---------------------------------------------------------------- query construction


class _RecordingQuery:
    """Stands in for the Supabase query builder and records each filter call."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args):
            self.calls.append((name, args))
            return self
        return record


@pytest.mark.parametrize("search", [
    'x),status.eq.Approved',
    'meal"),or(id.neq.0',
    "a,b",
])
def test_search_text_cannot_add_conditions_to_the_postgrest_or_filter(search):
    query = _RecordingQuery()
    ClaimsRepository._filtered_claims(query, employee_id="emp-1", status_filter=None, search=search,
                                      category=None, date_from=None, date_to=None)
    or_calls = [args[0] for name, args in query.calls if name == "or_"]
    assert len(or_calls) == 1
    filter_text = or_calls[0]
    # Exactly the two intended conditions: one separator comma, no groups, no quotes.
    assert filter_text.count(",") == 1
    assert not set('()"') & set(filter_text)
    assert filter_text.startswith("category.ilike.%") and ",description.ilike.%" in filter_text
    # The owner scope is still applied.
    assert ("eq", ("employee_id", "emp-1")) in query.calls
