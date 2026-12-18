"""Opt-in: the same API contract against a dedicated TEST Supabase project.

Skipped unless every variable below is set. Never point these at the real
project: the suite refuses to run when TEST_SUPABASE_URL matches the
SUPABASE_URL in backend/.env.

    TEST_SUPABASE_URL           https://<test-project-ref>.supabase.co
    TEST_SUPABASE_ANON_KEY      the test project's public anon key
    TEST_EMPLOYEE_EMAIL / TEST_EMPLOYEE_PASSWORD   fictional employee account
    TEST_REVIEWER_EMAIL / TEST_REVIEWER_PASSWORD   fictional finance_reviewer account
    TEST_EMPLOYEE_TRIP_ID       a trip owned by the fictional employee
    TEST_SUPABASE_IS_DEDICATED  must be "yes"

Setup for the test project: docs/evidence/test-environment.md (Day 16 folder). Each run creates new
claims with a unique description, so it never depends on leftover rows.
"""

import os
import uuid

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient

from conftest import BACKEND_DIR

pytestmark = pytest.mark.live

REQUIRED = [
    "TEST_SUPABASE_URL", "TEST_SUPABASE_ANON_KEY",
    "TEST_EMPLOYEE_EMAIL", "TEST_EMPLOYEE_PASSWORD",
    "TEST_REVIEWER_EMAIL", "TEST_REVIEWER_PASSWORD",
    "TEST_EMPLOYEE_TRIP_ID", "TEST_SUPABASE_IS_DEDICATED",
]
MISSING = [name for name in REQUIRED if not os.environ.get(name)]

if MISSING:
    pytest.skip(f"live test project not configured (missing {', '.join(MISSING)})", allow_module_level=True)


def _norm(url):
    return (url or "").strip().rstrip("/").lower()


@pytest.fixture(scope="module")
def live_env():
    if os.environ["TEST_SUPABASE_IS_DEDICATED"].strip().lower() != "yes":
        pytest.fail("TEST_SUPABASE_IS_DEDICATED must be 'yes' for a dedicated test project")
    dev_url = dotenv_values(BACKEND_DIR / ".env").get("SUPABASE_URL")
    if dev_url and _norm(dev_url) == _norm(os.environ["TEST_SUPABASE_URL"]):
        pytest.fail("TEST_SUPABASE_URL is the same project as backend/.env; refusing to run")
    return os.environ


@pytest.fixture(scope="module")
def api(live_env):
    patch = pytest.MonkeyPatch()
    patch.setenv("SUPABASE_URL", live_env["TEST_SUPABASE_URL"])
    patch.setenv("SUPABASE_ANON_KEY", live_env["TEST_SUPABASE_ANON_KEY"])
    from main import app

    app.dependency_overrides.clear()
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    patch.undo()


def _sign_in(env, who):
    from supabase import create_client

    client = create_client(env["TEST_SUPABASE_URL"], env["TEST_SUPABASE_ANON_KEY"])
    session = client.auth.sign_in_with_password(
        {"email": env[f"TEST_{who}_EMAIL"], "password": env[f"TEST_{who}_PASSWORD"]}
    ).session
    return {"Authorization": f"Bearer {session.access_token}"}


@pytest.fixture(scope="module")
def employee(live_env):
    return _sign_in(live_env, "EMPLOYEE")


@pytest.fixture(scope="module")
def reviewer(live_env):
    return _sign_in(live_env, "REVIEWER")


def _create(api, employee, env, **overrides):
    body = {
        "trip_id": env["TEST_EMPLOYEE_TRIP_ID"],
        "category": "Meals",
        "amount": 100.00,
        "expense_date": "2026-11-25",
        "description": f"Day 16 live regression {uuid.uuid4()}",
        "receipt_path": "receipts/live-regression.jpg",
    }
    body.update(overrides)
    res = api.post("/api/claims", json=body, headers=employee)
    assert res.status_code == 201, res.text
    return res.json()


def _stored(api, reviewer, claim_id):
    res = api.get(f"/api/claims/{claim_id}", headers=reviewer)
    assert res.status_code == 200, res.text
    body = res.json()
    return body["status"], len(body["reviews"])


def test_live_create_then_approve_updates_row_and_history(api, employee, reviewer, live_env):
    claim = _create(api, employee, live_env)
    assert _stored(api, reviewer, claim["id"]) == ("Submitted", 0)

    res = api.post(f"/api/claims/{claim['id']}/review", json={"decision": "Approved"}, headers=reviewer)
    assert res.status_code == 200, res.text
    assert _stored(api, reviewer, claim["id"]) == ("Approved", 1)


def test_live_rejected_requests_change_nothing(api, employee, reviewer, live_env):
    claim = _create(api, employee, live_env)
    cases = [
        (employee, {"decision": "Approved"}, 403),            # wrong role
        (reviewer, {"decision": "Rejected"}, 400),            # missing comment
        (reviewer, {"decision": "Approved", "status": "x"}, 403),  # protected field
    ]
    for headers, payload, expected in cases:
        res = api.post(f"/api/claims/{claim['id']}/review", json=payload, headers=headers)
        assert res.status_code == expected, res.text
        assert _stored(api, reviewer, claim["id"]) == ("Submitted", 0)

    assert api.post(f"/api/claims/{claim['id']}/review", json={"decision": "Approved"},
                    headers=reviewer).status_code == 200
    again = api.post(f"/api/claims/{claim['id']}/review", json={"decision": "Rejected", "comment": "x"},
                     headers=reviewer)
    assert again.status_code == 409
    assert _stored(api, reviewer, claim["id"]) == ("Approved", 1)


def test_live_invalid_and_unknown(api, employee, reviewer):
    assert api.post("/api/claims", json={"amount": 0}, headers=employee).status_code == 400
    unknown = str(uuid.uuid4())
    assert api.get(f"/api/claims/{unknown}", headers=reviewer).status_code == 404
    assert api.post("/api/claims", json={}, headers=reviewer).status_code == 400
