"""Task 1: unit tests for the claim domain rules.

No HTTP requests and no database: every test calls a rule function, a schema
or a service with a mock repository. The autouse network guard in conftest.py
fails any test that tries to reach a host other than this machine.
"""

import math
from datetime import date
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from src.models.user_model import AuthenticatedUser
from src.exceptions import AppError
from src.utils.claim_rules import (
    claim_permissions,
    ensure_can_edit_claim,
    ensure_can_read_claim,
    ensure_category_exists,
    ensure_employee_can_write_claims,
    ensure_trip_owned_by_user,
    reject_forbidden_fields,
    validate_uuid,
)
from src.models.claim_model import ClaimCreate, ClaimReviewRequest, ClaimUpdate
from src.service.claim_service import ClaimService
from src.service.workflow_service import WorkflowService
from src.utils.validators import (
    normalize_receipt_path,
    normalize_required_text,
    validate_amount,
)

OWNER = "a1a1a1a1-0000-4000-8000-000000000001"
OTHER = "a2a2a2a2-0000-4000-8000-000000000002"
REVIEWER = "b1b1b1b1-0000-4000-8000-000000000003"
CLAIM_ID = "d0000000-0000-4000-8000-000000000101"
TRIP_ID = "c1c1c1c1-0000-4000-8000-000000000011"


def claim(status="Submitted", owner=OWNER, amount=1200.0, receipt="receipts/r.jpg", category="Meals"):
    return {
        "id": CLAIM_ID,
        "employee_id": owner,
        "status": status,
        "amount": amount,
        "receipt_path": receipt,
        "category": category,
    }


def raises_app_error(status_code, code, func, *args, **kwargs):
    with pytest.raises(AppError) as info:
        func(*args, **kwargs)
    assert info.value.status_code == status_code
    assert info.value.code == code
    return info.value


# ---------------------------------------------------------------- Rule 1: amount
# Requirement: amount must be > 0, fit numeric(10,2) and have at most 2 decimals.


@pytest.mark.parametrize("value", [0.01, 1, 1500, 4000.5, 99999999.99])
def test_amount_valid_and_boundary_values_are_accepted(value):
    assert validate_amount(value) == pytest.approx(value)


@pytest.mark.parametrize(
    "value, message",
    [
        (0, "greater than 0"),
        (-0.01, "greater than 0"),
        (100000000.00, "exceeds maximum"),
        (1.005, "2 decimal places"),
        (0.001, "2 decimal places"),
        (math.nan, "finite"),
        (math.inf, "finite"),
    ],
)
def test_amount_invalid_and_out_of_range_values_are_rejected(value, message):
    with pytest.raises(ValueError, match=message):
        validate_amount(value)


# ---------------------------------------------------------------- Rule 2: description and receipt path


def test_description_is_trimmed():
    assert normalize_required_text("  Team lunch  ", 500) == "Team lunch"


@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_blank_description_is_rejected(value):
    with pytest.raises(ValueError, match="blank"):
        normalize_required_text(value, 500)


def test_description_length_boundary_500_accepted_501_rejected():
    assert len(normalize_required_text("x" * 500, 500)) == 500
    with pytest.raises(ValueError, match="at most 500"):
        normalize_required_text("x" * 501, 500)


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("receipts/c-1.jpg", "receipts/c-1.jpg"),
        ("receipts\\c-1.jpg", "receipts/c-1.jpg"),
        ("receipts/a..b.jpg", "receipts/a..b.jpg"),
    ],
)
def test_receipt_path_is_normalized(raw, expected):
    assert normalize_receipt_path(raw) == expected


@pytest.mark.parametrize("raw", ["/etc/passwd", "../secret.jpg", "receipts/../../x.jpg", "\\abs.jpg"])
def test_receipt_path_traversal_or_absolute_is_rejected(raw):
    with pytest.raises(ValueError, match="Invalid receipt path"):
        normalize_receipt_path(raw)


def test_claim_create_schema_enforces_the_same_rules():
    base = {
        "trip_id": TRIP_ID,
        "category": "Meals",
        "amount": 0.01,
        "expense_date": "2026-11-25",
        "description": "x" * 500,
    }
    assert ClaimCreate(**base).amount == pytest.approx(0.01)
    for bad in ({"amount": 0}, {"amount": 1.234}, {"description": "x" * 501}, {"description": "  "},
                {"receipt_path": "../r.jpg"}, {"trip_id": "not-a-uuid"}, {"category": " "}):
        with pytest.raises(ValidationError):
            ClaimCreate(**{**base, **bad})


def test_claim_update_allows_partial_payload_but_rejects_bad_values():
    assert ClaimUpdate(amount=10).model_dump(exclude_unset=True) == {"amount": 10.0}
    with pytest.raises(ValidationError):
        ClaimUpdate(amount=-5)


def test_review_request_only_accepts_known_decisions():
    assert ClaimReviewRequest(decision="Approved").decision == "Approved"
    with pytest.raises(ValidationError):
        ClaimReviewRequest(decision="Paid")
    with pytest.raises(ValidationError):
        ClaimReviewRequest(decision="Rejected", comment="x" * 501)


# ---------------------------------------------------------------- Rule 3: server-controlled fields and IDs


@pytest.mark.parametrize("field", ["employee_id", "status"])
def test_protected_fields_cannot_be_sent_by_client(field):
    err = raises_app_error(403, "forbidden_field", reject_forbidden_fields, {field: "x", "amount": 1})
    assert err.field == field


def test_payload_without_protected_fields_is_allowed():
    assert reject_forbidden_fields({"amount": 1, "description": "ok"}) is None


def test_uuid_is_normalized_and_malformed_uuid_is_rejected():
    assert validate_uuid(CLAIM_ID.upper()) == CLAIM_ID
    raises_app_error(400, "validation_error", validate_uuid, "C-101")


# ---------------------------------------------------------------- Rule 4: ownership and roles


def test_trip_must_exist_and_belong_to_caller():
    assert ensure_trip_owned_by_user({"employee_id": OWNER}, OWNER) is None
    raises_app_error(404, "invalid_reference", ensure_trip_owned_by_user, None, OWNER)
    raises_app_error(403, "forbidden", ensure_trip_owned_by_user, {"employee_id": OTHER}, OWNER)


def test_category_must_have_a_policy():
    assert ensure_category_exists({"category": "Meals"}) is None
    raises_app_error(400, "validation_error", ensure_category_exists, None)


def test_only_employees_write_claims():
    assert ensure_employee_can_write_claims("employee") is None
    raises_app_error(403, "forbidden", ensure_employee_can_write_claims, "finance_reviewer")
    raises_app_error(403, "forbidden", ensure_employee_can_write_claims, "")


def test_read_access_owner_or_reviewer_only():
    assert ensure_can_read_claim(claim(), OWNER, "employee")["id"] == CLAIM_ID
    assert ensure_can_read_claim(claim(), REVIEWER, "finance_reviewer")["id"] == CLAIM_ID
    raises_app_error(403, "forbidden", ensure_can_read_claim, claim(), OTHER, "employee")
    raises_app_error(404, "not_found", ensure_can_read_claim, None, OWNER, "employee")


# ---------------------------------------------------------------- Rule 5: edit state transition


def test_owner_can_edit_submitted_claim():
    assert ensure_can_edit_claim(claim("Submitted"), OWNER)["status"] == "Submitted"


@pytest.mark.parametrize("status", ["Approved", "Rejected"])
def test_decided_claims_cannot_be_edited(status):
    raises_app_error(409, "conflict", ensure_can_edit_claim, claim(status), OWNER)


def test_edit_by_non_owner_or_missing_claim_is_rejected():
    raises_app_error(403, "forbidden", ensure_can_edit_claim, claim(), OTHER)
    raises_app_error(404, "not_found", ensure_can_edit_claim, None, OWNER)


@pytest.mark.parametrize(
    "role, caller, status, can_edit, can_review",
    [
        ("employee", OWNER, "Submitted", True, False),
        ("employee", OWNER, "Approved", False, False),
        ("employee", OTHER, "Submitted", False, False),
        ("finance_reviewer", REVIEWER, "Submitted", False, True),
        ("finance_reviewer", REVIEWER, "Rejected", False, False),
        ("finance_reviewer", OWNER, "Submitted", False, False),  # reviewer's own claim
    ],
)
def test_claim_permissions_matrix(role, caller, status, can_edit, can_review):
    assert claim_permissions(claim(status), caller, role) == {
        "can_edit": can_edit,
        "can_review": can_review,
    }


# ---------------------------------------------------------------- Rule 6: review workflow transitions


def reviewer(user_id=REVIEWER, role="finance_reviewer"):
    return AuthenticatedUser(id=user_id, role=role)


def workflow(stored_claim, limit=1500.0):
    repo = Mock()
    repo.get_claim_by_id.return_value = stored_claim
    repo.get_policy_by_category.return_value = (
        {"category": "Meals", "limit_amount": limit} if limit is not None else None
    )
    repo.review_claim_atomic.return_value = {"claim": {}, "review": {}}
    return WorkflowService(repo), repo


def review(service, decision="Approved", comment=None, user=None, raw=None):
    return service.review_claim(
        user or reviewer(), CLAIM_ID, ClaimReviewRequest(decision=decision, comment=comment), raw or {}
    )


@pytest.mark.parametrize("decision, comment", [("Approved", None), ("Rejected", "  Duplicate claim  ")])
def test_submitted_claim_moves_to_decision_with_one_atomic_call(decision, comment):
    service, repo = workflow(claim())
    review(service, decision, comment)
    repo.review_claim_atomic.assert_called_once_with(
        claim_id=CLAIM_ID, decision=decision, comment=comment.strip() if comment else None
    )


def test_amount_exactly_at_limit_can_be_approved():
    service, repo = workflow(claim(amount=1500.0), limit=1500.0)
    review(service)
    repo.review_claim_atomic.assert_called_once()


@pytest.mark.parametrize(
    "stored, kwargs, limit, status_code, code",
    [
        (claim("Approved"), {}, 1500.0, 409, "conflict"),
        (claim("Rejected"), {"decision": "Rejected", "comment": "again"}, 1500.0, 409, "conflict"),
        (claim(amount=1500.01), {}, 1500.0, 409, "limit_exceeded"),
        (claim(receipt=None), {}, 1500.0, 409, "receipt_required"),
        (claim(receipt="   "), {}, 1500.0, 409, "receipt_required"),
        (claim(), {}, None, 409, "policy_missing"),
        (claim(), {"decision": "Rejected", "comment": "   "}, 1500.0, 400, "validation_error"),
        (claim(owner=REVIEWER), {}, 1500.0, 403, "self_approval_forbidden"),
        (claim(), {"user": reviewer(OWNER, "employee")}, 1500.0, 403, "forbidden"),
        (claim(), {"raw": {"status": "Approved"}}, 1500.0, 403, "forbidden_field"),
        (None, {}, 1500.0, 404, "not_found"),
    ],
)
def test_rejected_review_never_calls_the_atomic_write(stored, kwargs, limit, status_code, code):
    service, repo = workflow(stored, limit)
    raises_app_error(status_code, code, review, service, **kwargs)
    repo.review_claim_atomic.assert_not_called()


# ---------------------------------------------------------------- Rule 7: list query validation


def list_service():
    repo = Mock()
    repo.list_claims.return_value = {"items": [], "total": 0, "page": 1, "page_size": 10}
    repo.get_claim_display_names.return_value = {}
    repo.get_policy_by_category.return_value = {"category": "Meals", "limit_amount": 1500}
    return ClaimService(repo), repo


def test_employee_list_is_scoped_to_owner_and_reviewer_list_is_not():
    service, repo = list_service()
    service.list_claims(AuthenticatedUser(id=OWNER, role="employee"))
    assert repo.list_claims.call_args.kwargs["employee_id"] == OWNER
    service.list_claims(reviewer())
    assert repo.list_claims.call_args.kwargs["employee_id"] is None


@pytest.mark.parametrize("page_size", [1, 50])
def test_page_size_boundaries_are_accepted(page_size):
    service, _ = list_service()
    service.list_claims(reviewer(), page_size=page_size)


@pytest.mark.parametrize(
    "kwargs, field",
    [
        ({"page_size": 0}, "page_size"),
        ({"page_size": 51}, "page_size"),
        ({"page": 0}, "page"),
        ({"status_filter": "Paid"}, "status"),
        ({"search": "x" * 101}, "search"),
        ({"date_from": date(2026, 11, 2), "date_to": date(2026, 11, 1)}, "date_from"),
    ],
)
def test_invalid_list_queries_are_rejected(kwargs, field):
    service, repo = list_service()
    err = raises_app_error(400, "validation_error", service.list_claims, reviewer(), **kwargs)
    assert err.field == field
    repo.list_claims.assert_not_called()


def test_same_day_date_range_is_allowed():
    service, repo = list_service()
    service.list_claims(reviewer(), date_from=date(2026, 11, 1), date_to=date(2026, 11, 1))
    repo.list_claims.assert_called_once()
