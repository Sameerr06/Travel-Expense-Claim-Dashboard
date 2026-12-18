"""Task 2: API contract + stored-effect tests against an isolated test database.

Each test gets a brand-new SQLite database seeded with fictional fixtures
(support/fixtures.py), calls the real FastAPI routes, then checks both the HTTP
response and the rows in claims / claim_reviews. Rejected requests must leave
the claim row, its review history and the table counts exactly as they were.
"""

import pytest
from fastapi.testclient import TestClient

from support import app_harness
from support.app_harness import auth_header
from support.fixtures import (
    CLAIM_ASHA_APPROVED,
    CLAIM_ASHA_AT_LIMIT,
    CLAIM_ASHA_NO_RECEIPT,
    CLAIM_ASHA_OVER_LIMIT,
    CLAIM_ASHA_SUBMITTED,
    CLAIM_KIRAN_OWN,
    CLAIM_RAVI_SUBMITTED,
    EMPLOYEE_ASHA,
    EMPLOYEE_RAVI,
    REVIEWER_KIRAN,
    TRIP_ASHA,
    TRIP_RAVI,
    UNKNOWN_ID,
)
from support.sqlite_db import TestDatabase

from main import app

ASHA = auth_header(EMPLOYEE_ASHA)
RAVI = auth_header(EMPLOYEE_RAVI)
KIRAN = auth_header(REVIEWER_KIRAN)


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


def new_claim(**overrides):
    body = {
        "trip_id": TRIP_ASHA,
        "category": "Meals",
        "amount": 640.50,
        "expense_date": "2026-11-25",
        "description": "Regression test dinner",
        "receipt_path": "receipts/regression.jpg",
    }
    body.update(overrides)
    return body


def assert_error(response, status_code, code):
    assert response.status_code == status_code, response.text
    assert response.json()["error"]["code"] == code


def assert_unchanged(db, claim_id, before):
    assert db.snapshot(claim_id) == before


# ---------------------------------------------------------------- authentication


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Token abc"}, {"Authorization": "Bearer "},
                                     {"Authorization": "Bearer unknown-token"}])
def test_requests_without_a_valid_session_are_401_and_store_nothing(client, db, headers):
    before = db.count("claims")
    assert_error(client.get("/api/claims", headers=headers), 401, "unauthorized")
    assert_error(client.post("/api/claims", json=new_claim(), headers=headers), 401, "unauthorized")
    assert db.count("claims") == before


def test_me_returns_verified_profile_role(client):
    assert client.get("/api/me", headers=ASHA).json() == {
        "id": EMPLOYEE_ASHA, "role": "employee", "email": "asha.employee@example.test"
    }
    assert client.get("/api/me", headers=KIRAN).json()["role"] == "finance_reviewer"


# ---------------------------------------------------------------- create: success


def test_employee_creates_claim_and_row_is_stored_as_submitted(client, db):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(), headers=ASHA)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "Submitted"
    assert body["employee_id"] == EMPLOYEE_ASHA

    row = db.claim_row(body["id"])
    assert row["employee_id"] == EMPLOYEE_ASHA
    assert row["status"] == "Submitted"
    assert row["amount"] == pytest.approx(640.50)
    assert row["description"] == "Regression test dinner"
    assert db.count("claims") == before + 1
    assert db.review_rows(body["id"]) == []


@pytest.mark.parametrize("overrides", [
    {"amount": 0.01},
    {"amount": 99999999.99},
    {"description": "x" * 500},
    {"description": "  padded  "},
    {"receipt_path": None},
])
def test_boundary_values_are_accepted_and_stored(client, db, overrides):
    res = client.post("/api/claims", json=new_claim(**overrides), headers=ASHA)
    assert res.status_code == 201, res.text
    row = db.claim_row(res.json()["id"])
    if "amount" in overrides:
        assert row["amount"] == pytest.approx(overrides["amount"])
    if overrides.get("description") == "  padded  ":
        assert row["description"] == "padded"


# ---------------------------------------------------------------- create: rejections leave no row


@pytest.mark.parametrize("overrides, field", [
    ({"amount": 0}, "amount"),
    ({"amount": -10}, "amount"),
    ({"amount": 100000000}, "amount"),
    ({"amount": 12.345}, "amount"),
    ({"amount": "abc"}, "amount"),
    ({"description": ""}, "description"),
    ({"description": "x" * 501}, "description"),
    ({"receipt_path": "../../etc/passwd"}, "receipt_path"),
    ({"trip_id": "not-a-uuid"}, "trip_id"),
    ({"expense_date": "2026-13-40"}, "expense_date"),
])
def test_invalid_input_returns_400_and_stores_nothing(client, db, overrides, field):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(**overrides), headers=ASHA)
    assert_error(res, 400, "validation_error")
    assert res.json()["error"]["field"] == field
    assert db.count("claims") == before


def test_unknown_category_returns_400_and_stores_nothing(client, db):
    before = db.count("claims")
    assert_error(client.post("/api/claims", json=new_claim(category="Spa"), headers=ASHA), 400, "validation_error")
    assert db.count("claims") == before


@pytest.mark.parametrize("field, value", [("status", "Approved"), ("employee_id", EMPLOYEE_RAVI)])
def test_client_cannot_set_protected_fields(client, db, field, value):
    before = db.count("claims")
    res = client.post("/api/claims", json=new_claim(**{field: value}), headers=ASHA)
    assert_error(res, 403, "forbidden_field")
    assert db.count("claims") == before


def test_claim_against_another_employees_trip_is_rejected(client, db):
    before = db.count("claims")
    # Row level security hides Ravi's trip from Asha, so it looks like an unknown trip.
    res = client.post("/api/claims", json=new_claim(trip_id=TRIP_RAVI), headers=ASHA)
    assert_error(res, 404, "invalid_reference")
    assert db.count("claims") == before


def test_finance_reviewer_cannot_create_claims(client, db):
    before = db.count("claims")
    assert_error(client.post("/api/claims", json=new_claim(), headers=KIRAN), 403, "forbidden")
    assert db.count("claims") == before


# ---------------------------------------------------------------- read


def test_owner_reads_claim_with_names_permissions_and_history(client):
    body = client.get(f"/api/claims/{CLAIM_ASHA_APPROVED}", headers=ASHA).json()
    assert body["status"] == "Approved"
    assert body["trip_name"] == "Fixture Trip Alpha"
    assert body["owner_name"] == "Asha Testuser"
    assert body["can_edit"] is False and body["can_review"] is False
    assert [r["decision"] for r in body["reviews"]] == ["Approved"]
    assert body["reviews"][0]["reviewer_name"] == "Kiran Testuser"


def test_reviewer_sees_review_action_on_someone_elses_submitted_claim(client):
    body = client.get(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", headers=KIRAN).json()
    assert body["can_review"] is True and body["can_edit"] is False


def test_unknown_and_malformed_ids(client):
    assert_error(client.get(f"/api/claims/{UNKNOWN_ID}", headers=ASHA), 404, "not_found")
    assert_error(client.get("/api/claims/C-101", headers=ASHA), 400, "validation_error")


def test_employee_cannot_read_another_employees_claim(client):
    # Row level security hides the row, so the API answers 404 and does not reveal that it exists.
    assert_error(client.get(f"/api/claims/{CLAIM_RAVI_SUBMITTED}", headers=ASHA), 404, "not_found")


def test_list_is_scoped_by_role(client):
    asha = client.get("/api/claims?page_size=50", headers=ASHA).json()
    assert asha["total"] == 5
    assert {c["employee_id"] for c in asha["items"]} == {EMPLOYEE_ASHA}
    kiran = client.get("/api/claims?page_size=50", headers=KIRAN).json()
    assert kiran["total"] == 7
    submitted = client.get("/api/claims?status=Submitted&page_size=50", headers=KIRAN).json()
    assert {c["status"] for c in submitted["items"]} == {"Submitted"}
    assert_error(client.get("/api/claims?status=Paid", headers=KIRAN), 400, "validation_error")
    assert_error(client.get("/api/claims?page_size=51", headers=KIRAN), 400, "validation_error")


def test_trips_lookup_only_returns_own_trips(client):
    assert [t["id"] for t in client.get("/api/trips", headers=ASHA).json()] == [TRIP_ASHA]


# ---------------------------------------------------------------- edit


def test_owner_edits_submitted_claim_and_row_changes(client, db):
    before = db.claim_row(CLAIM_ASHA_SUBMITTED)
    res = client.patch(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", json={"amount": 1300.25}, headers=ASHA)
    assert res.status_code == 200, res.text
    after = db.claim_row(CLAIM_ASHA_SUBMITTED)
    assert after["amount"] == pytest.approx(1300.25)
    assert after["status"] == "Submitted"
    assert after["updated_at"] != before["updated_at"]
    assert after["description"] == before["description"]


@pytest.mark.parametrize("claim_id, headers, status_code, code", [
    (CLAIM_ASHA_APPROVED, ASHA, 409, "conflict"),           # business conflict: already decided
    (CLAIM_RAVI_SUBMITTED, ASHA, 404, "not_found"),         # wrong owner (hidden by RLS)
    (CLAIM_ASHA_SUBMITTED, KIRAN, 403, "forbidden"),        # wrong role
    (UNKNOWN_ID, ASHA, 404, "not_found"),                   # unknown ID
])
def test_rejected_edits_leave_claim_and_history_unchanged(client, db, claim_id, headers, status_code, code):
    target = claim_id if claim_id != UNKNOWN_ID else CLAIM_ASHA_SUBMITTED
    before = db.snapshot(target)
    res = client.patch(f"/api/claims/{claim_id}", json={"amount": 99.0}, headers=headers)
    assert_error(res, status_code, code)
    assert_unchanged(db, target, before)


@pytest.mark.parametrize("payload, status_code, code", [
    ({}, 400, "validation_error"),
    ({"amount": 0}, 400, "validation_error"),
    ({"status": "Approved"}, 403, "forbidden_field"),
    ({"trip_id": TRIP_RAVI}, 404, "invalid_reference"),
])
def test_invalid_edits_leave_claim_unchanged(client, db, payload, status_code, code):
    before = db.snapshot(CLAIM_ASHA_SUBMITTED)
    res = client.patch(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", json=payload, headers=ASHA)
    assert_error(res, status_code, code)
    assert_unchanged(db, CLAIM_ASHA_SUBMITTED, before)


# ---------------------------------------------------------------- review workflow


def test_reviewer_approves_claim_status_and_one_history_row_are_stored(client, db):
    reviews_before = db.count("claim_reviews")
    res = client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review",
                      json={"decision": "Approved"}, headers=KIRAN)
    assert res.status_code == 200, res.text
    assert res.json()["claim"]["status"] == "Approved"

    assert db.claim_row(CLAIM_ASHA_SUBMITTED)["status"] == "Approved"
    history = db.review_rows(CLAIM_ASHA_SUBMITTED)
    assert len(history) == 1
    assert history[0]["reviewer_id"] == REVIEWER_KIRAN
    assert (history[0]["previous_status"], history[0]["new_status"], history[0]["action"]) == (
        "Submitted", "Approved", "approved")
    assert db.count("claim_reviews") == reviews_before + 1


def test_reviewer_rejects_with_trimmed_comment(client, db):
    res = client.post(f"/api/claims/{CLAIM_RAVI_SUBMITTED}/review",
                      json={"decision": "Rejected", "comment": "  Missing itinerary  "}, headers=KIRAN)
    assert res.status_code == 200, res.text
    assert db.claim_row(CLAIM_RAVI_SUBMITTED)["status"] == "Rejected"
    assert db.review_rows(CLAIM_RAVI_SUBMITTED)[0]["comment"] == "Missing itinerary"


def test_amount_exactly_at_category_limit_can_be_approved(client, db):
    res = client.post(f"/api/claims/{CLAIM_ASHA_AT_LIMIT}/review", json={"decision": "Approved"}, headers=KIRAN)
    assert res.status_code == 200, res.text
    assert db.claim_row(CLAIM_ASHA_AT_LIMIT)["status"] == "Approved"


@pytest.mark.parametrize("claim_id, payload, headers, status_code, code", [
    (CLAIM_ASHA_APPROVED, {"decision": "Rejected", "comment": "late"}, KIRAN, 409, "conflict"),
    (CLAIM_ASHA_OVER_LIMIT, {"decision": "Approved"}, KIRAN, 409, "limit_exceeded"),
    (CLAIM_ASHA_NO_RECEIPT, {"decision": "Approved"}, KIRAN, 409, "receipt_required"),
    (CLAIM_KIRAN_OWN, {"decision": "Approved"}, KIRAN, 403, "self_approval_forbidden"),
    (CLAIM_RAVI_SUBMITTED, {"decision": "Approved"}, ASHA, 403, "forbidden"),
    (CLAIM_ASHA_SUBMITTED, {"decision": "Rejected"}, KIRAN, 400, "validation_error"),
    (CLAIM_ASHA_SUBMITTED, {"decision": "Rejected", "comment": "   "}, KIRAN, 400, "validation_error"),
    (CLAIM_ASHA_SUBMITTED, {"decision": "Paid"}, KIRAN, 400, "validation_error"),
    (CLAIM_ASHA_SUBMITTED, {"decision": "Approved", "reviewer_id": EMPLOYEE_RAVI}, KIRAN, 403, "forbidden_field"),
])
def test_rejected_reviews_change_neither_claim_nor_history(client, db, claim_id, payload, headers, status_code, code):
    before = db.snapshot(claim_id)
    res = client.post(f"/api/claims/{claim_id}/review", json=payload, headers=headers)
    assert_error(res, status_code, code)
    assert_unchanged(db, claim_id, before)


def test_unknown_claim_review_is_404_and_stores_no_history(client, db):
    before = db.count("claim_reviews")
    assert_error(client.post(f"/api/claims/{UNKNOWN_ID}/review", json={"decision": "Approved"}, headers=KIRAN),
                 404, "not_found")
    assert db.count("claim_reviews") == before


def test_second_review_of_same_claim_is_409_and_history_stays_at_one(client, db):
    first = client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review", json={"decision": "Approved"}, headers=KIRAN)
    assert first.status_code == 200
    before = db.snapshot(CLAIM_ASHA_SUBMITTED)
    second = client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review",
                         json={"decision": "Rejected", "comment": "changed mind"}, headers=KIRAN)
    assert_error(second, 409, "conflict")
    assert_unchanged(db, CLAIM_ASHA_SUBMITTED, before)
    assert len(db.review_rows(CLAIM_ASHA_SUBMITTED)) == 1


def test_edit_after_approval_is_blocked(client, db):
    client.post(f"/api/claims/{CLAIM_ASHA_SUBMITTED}/review", json={"decision": "Approved"}, headers=KIRAN)
    before = db.snapshot(CLAIM_ASHA_SUBMITTED)
    assert_error(client.patch(f"/api/claims/{CLAIM_ASHA_SUBMITTED}", json={"amount": 1.0}, headers=ASHA),
                 409, "conflict")
    assert_unchanged(db, CLAIM_ASHA_SUBMITTED, before)
