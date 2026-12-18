"""Fictional fixture data shared by the integration and browser suites.

Every person, trip and claim here is invented. The IDs follow a readable
pattern so a failing assertion is easy to trace back to its fixture row.
"""

EMPLOYEE_ASHA = "a1a1a1a1-0000-4000-8000-000000000001"
EMPLOYEE_RAVI = "a2a2a2a2-0000-4000-8000-000000000002"
REVIEWER_KIRAN = "b1b1b1b1-0000-4000-8000-000000000003"

TRIP_ASHA = "c1c1c1c1-0000-4000-8000-000000000011"
TRIP_RAVI = "c2c2c2c2-0000-4000-8000-000000000012"
TRIP_KIRAN = "c3c3c3c3-0000-4000-8000-000000000013"

CLAIM_ASHA_SUBMITTED = "d0000000-0000-4000-8000-000000000101"
CLAIM_ASHA_APPROVED = "d0000000-0000-4000-8000-000000000102"
CLAIM_ASHA_NO_RECEIPT = "d0000000-0000-4000-8000-000000000103"
CLAIM_ASHA_OVER_LIMIT = "d0000000-0000-4000-8000-000000000104"
CLAIM_ASHA_AT_LIMIT = "d0000000-0000-4000-8000-000000000105"
CLAIM_RAVI_SUBMITTED = "d0000000-0000-4000-8000-000000000201"
CLAIM_KIRAN_OWN = "d0000000-0000-4000-8000-000000000301"

REVIEW_OF_APPROVED = "e0000000-0000-4000-8000-000000000901"

UNKNOWN_ID = "f9999999-9999-4999-8999-999999999999"

PROFILES = [
    {"id": EMPLOYEE_ASHA, "full_name": "Asha Testuser", "email": "asha.employee@example.test", "role": "employee"},
    {"id": EMPLOYEE_RAVI, "full_name": "Ravi Testuser", "email": "ravi.employee@example.test", "role": "employee"},
    {"id": REVIEWER_KIRAN, "full_name": "Kiran Testuser", "email": "kiran.reviewer@example.test", "role": "finance_reviewer"},
]

TRIPS = [
    {"id": TRIP_ASHA, "employee_id": EMPLOYEE_ASHA, "name": "Fixture Trip Alpha", "start_date": "2026-11-24", "end_date": "2026-11-26"},
    {"id": TRIP_RAVI, "employee_id": EMPLOYEE_RAVI, "name": "Fixture Trip Beta", "start_date": "2026-11-17", "end_date": "2026-11-18"},
    # A reviewer who filed a claim before becoming a reviewer: used for the self-approval rule.
    {"id": TRIP_KIRAN, "employee_id": REVIEWER_KIRAN, "name": "Fixture Trip Gamma", "start_date": "2026-10-01", "end_date": "2026-10-02"},
]

POLICIES = [
    {"category": "Lodging", "limit_amount": 4000.00},
    {"category": "Meals", "limit_amount": 1500.00},
    {"category": "Travel", "limit_amount": 5000.00},
]


def _claim(claim_id, owner, trip, category, amount, description, receipt, status, day):
    return {
        "id": claim_id,
        "trip_id": trip,
        "employee_id": owner,
        "category": category,
        "amount": amount,
        "expense_date": f"2026-11-{day:02d}",
        "description": description,
        "receipt_path": receipt,
        "status": status,
    }


CLAIMS = [
    _claim(CLAIM_ASHA_SUBMITTED, EMPLOYEE_ASHA, TRIP_ASHA, "Meals", 1200.00, "Fixture lunch with client", "receipts/fixture-101.jpg", "Submitted", 24),
    _claim(CLAIM_ASHA_APPROVED, EMPLOYEE_ASHA, TRIP_ASHA, "Travel", 3200.00, "Fixture cab to venue", "receipts/fixture-102.jpg", "Approved", 24),
    _claim(CLAIM_ASHA_NO_RECEIPT, EMPLOYEE_ASHA, TRIP_ASHA, "Meals", 500.00, "Fixture snacks without receipt", None, "Submitted", 25),
    _claim(CLAIM_ASHA_OVER_LIMIT, EMPLOYEE_ASHA, TRIP_ASHA, "Lodging", 4000.01, "Fixture hotel above limit", "receipts/fixture-104.jpg", "Submitted", 25),
    _claim(CLAIM_ASHA_AT_LIMIT, EMPLOYEE_ASHA, TRIP_ASHA, "Meals", 1500.00, "Fixture dinner at exact limit", "receipts/fixture-105.jpg", "Submitted", 26),
    _claim(CLAIM_RAVI_SUBMITTED, EMPLOYEE_RAVI, TRIP_RAVI, "Travel", 2000.00, "Fixture train ticket", "receipts/fixture-201.jpg", "Submitted", 17),
    _claim(CLAIM_KIRAN_OWN, REVIEWER_KIRAN, TRIP_KIRAN, "Meals", 300.00, "Fixture reviewer's own claim", "receipts/fixture-301.jpg", "Submitted", 1),
]

REVIEWS = [
    {
        "id": REVIEW_OF_APPROVED,
        "claim_id": CLAIM_ASHA_APPROVED,
        "reviewer_id": REVIEWER_KIRAN,
        "decision": "Approved",
        "comment": "Fixture approval",
        "previous_status": "Submitted",
        "new_status": "Approved",
        "action": "approved",
    }
]
