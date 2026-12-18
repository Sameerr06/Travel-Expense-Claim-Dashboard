"""Task 3: the critical journey in a real browser (Playwright).

Employee submits a claim -> reviewer opens the same record and approves it.
Also checks one validation error and two access denials. Controls are found by
role, label or visible text; the only id selector is the status badge, which
has no accessible role.

Fresh fictional data each run: a new SQLite database seeded from
support/fixtures.py. Supabase Auth is replaced by a fake sign-in endpoint that
only knows the fictional accounts below; no real project is contacted.

Failure evidence: on a failed run a redacted trace is written to
test-results/ (screenshots + DOM, fictional data only). Open it with
`python -m playwright show-trace test-results/<name>.zip`.
"""

import json
import os
import re
import sys
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from conftest import FRONTEND_DIR  # noqa: E402
from support import app_harness, servers  # noqa: E402
from support.fixtures import EMPLOYEE_ASHA, REVIEWER_KIRAN  # noqa: E402
from support.sqlite_db import TestDatabase  # noqa: E402

from main import app  # noqa: E402

pytestmark = pytest.mark.browser

RESULTS_DIR = Path(__file__).resolve().parents[1] / "test-results"

# Fictional accounts known only to the fake sign-in endpoint.
ACCOUNTS = {
    "asha.employee@example.test": ("fixture-only-password-1", EMPLOYEE_ASHA, "fixture-token-asha"),
    "kiran.reviewer@example.test": ("fixture-only-password-2", REVIEWER_KIRAN, "fixture-token-kiran"),
}


def fake_supabase_auth(route):
    """Answer the browser's Supabase Auth calls with fictional sessions."""
    url = route.request.url
    if "/auth/v1/logout" in url:
        return route.fulfill(status=204, body="")
    if "/auth/v1/token" in url and "grant_type=password" in url:
        body = json.loads(route.request.post_data or "{}")
        account = ACCOUNTS.get(body.get("email", ""))
        if account and body.get("password") == account[0]:
            _, user_id, token = account
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({
                "access_token": token, "refresh_token": f"{token}-refresh", "expires_in": 3600,
                "user": {"id": user_id, "email": body["email"]},
            }))
        return route.fulfill(status=400, content_type="application/json",
                             body=json.dumps({"error_description": "Invalid login credentials"}))
    return route.fulfill(status=404, body="")


def browser_channel():
    channel = os.environ.get("PLAYWRIGHT_CHANNEL")
    if channel is not None:
        return channel or None
    return "msedge" if sys.platform == "win32" else None


@pytest.fixture
def stack():
    db = TestDatabase()
    app_harness.install(db)
    with servers.serve(app, servers.API_PORT), \
         servers.serve(servers.frontend_app(FRONTEND_DIR), servers.FRONTEND_PORT):
        yield db
    app_harness.uninstall()


@pytest.fixture
def page(stack, request):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        context = browser.new_context()
        context.route(f"{servers.FAKE_SUPABASE}/**", fake_supabase_auth)
        context.tracing.start(screenshots=True, snapshots=True)
        page = context.new_page()
        page.set_default_timeout(10_000)
        yield page
        failed = getattr(request.node, "rep_call", None) is not None and request.node.rep_call.failed
        if failed:
            RESULTS_DIR.mkdir(exist_ok=True)
            context.tracing.stop(path=str(RESULTS_DIR / f"{request.node.name}.zip"))
        else:
            context.tracing.stop()
        context.close()
        browser.close()


def sign_in(page, login_page, email):
    page.goto(f"{servers.FRONTEND_BASE}/{login_page}")
    page.get_by_label("Email").filter(visible=True).fill(email)
    page.get_by_label("Password").filter(visible=True).fill(ACCOUNTS[email][0])
    page.get_by_role("button", name="Sign In").click()


def test_employee_submits_claim_and_reviewer_approves_it(page, stack):
    db = stack
    claims_before = db.count("claims")

    # Access denial: an employee account is turned away from the reviewer sign-in.
    sign_in(page, "reviewer", "asha.employee@example.test")
    expect(page.get_by_role("alert")).to_contain_text("This is an employee account")
    expect(page.get_by_role("link", name="Use the employee sign-in")).to_have_attribute("href", "/employee")

    # Employee signs in on the right page and lands in the employee workspace.
    sign_in(page, "employee", "asha.employee@example.test")
    expect(page).to_have_url(re.compile(r"/index\.html$"))
    expect(page.get_by_role("banner").get_by_text("Employee", exact=True)).to_be_visible()
    page.get_by_role("navigation", name="Primary").get_by_role("link", name="New claim").click()
    expect(page.get_by_role("heading", name="New expense claim")).to_be_visible()

    page.get_by_label("Trip").select_option(label="Fixture Trip Alpha (2026-11-24 to 2026-11-26)")
    page.get_by_label("Category").select_option("Meals")
    page.get_by_label("Expense date").fill("2026-11-25")
    page.get_by_label("Receipt path").fill("receipts/browser-journey.jpg")
    page.get_by_label("Description").fill("Browser journey team dinner")

    # Validation: a zero amount is refused in the browser and nothing is stored.
    page.get_by_label("Amount").fill("0")
    page.get_by_role("button", name="Submit Claim").click()
    expect(page.get_by_role("alert").filter(has_text="Please fix the following")).to_contain_text(
        "Amount must be greater than 0.")
    assert db.count("claims") == claims_before

    # Main action: submit a valid claim and land on its detail page.
    page.get_by_label("Amount").fill("845.50")
    page.get_by_role("button", name="Submit Claim").click()
    expect(page).to_have_url(re.compile(r"/detail\.html\?id="))
    claim_id = page.url.split("id=", 1)[1]
    expect(page.get_by_role("heading", name="Meals claim")).to_be_visible()
    expect(page.locator("#claim-status-badge")).to_have_text("Submitted")
    expect(page.get_by_text("Browser journey team dinner")).to_be_visible()
    expect(page.get_by_text("No review decisions yet.")).to_be_visible()
    # Permission: the owner gets the edit link but never the review form.
    expect(page.get_by_role("link", name="Edit claim")).to_be_visible()
    expect(page.get_by_role("button", name="Submit decision")).to_be_hidden()

    row = db.claim_row(claim_id)
    assert (row["employee_id"], row["status"], row["amount"]) == (EMPLOYEE_ASHA, "Submitted", 845.5)
    assert db.count("claims") == claims_before + 1

    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile(r"/index\.html$"))

    # Reviewer reopens the same record and approves it.
    sign_in(page, "reviewer", "kiran.reviewer@example.test")
    expect(page).to_have_url(re.compile(r"/index\.html$"))
    expect(page.get_by_role("banner").get_by_text("Finance reviewer", exact=True)).to_be_visible()
    page.goto(f"{servers.FRONTEND_BASE}/detail.html?id={claim_id}")
    expect(page.locator("#claim-status-badge")).to_have_text("Submitted")
    expect(page.get_by_role("link", name="Edit claim")).to_be_hidden()
    page.get_by_text("Approve", exact=True).click()
    page.get_by_role("button", name="Submit decision").click()

    expect(page.locator("#claim-status-badge")).to_have_text("Approved")
    history = page.get_by_role("region", name="Review history")
    expect(history.get_by_text("Kiran Testuser")).to_be_visible()
    expect(page.get_by_role("button", name="Submit decision")).to_be_hidden()

    assert db.claim_row(claim_id)["status"] == "Approved"
    reviews = db.review_rows(claim_id)
    assert [(r["reviewer_id"], r["decision"]) for r in reviews] == [(REVIEWER_KIRAN, "Approved")]


def test_wrong_password_shows_error_and_keeps_user_signed_out(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/employee")
    page.get_by_label("Email").filter(visible=True).fill("asha.employee@example.test")
    page.get_by_label("Password").filter(visible=True).fill("not-the-fixture-password")
    page.get_by_role("button", name="Sign In").click()
    expect(page.get_by_role("alert")).to_have_text("Invalid login credentials")
    expect(page).to_have_url(re.compile(r"/employee$"))
    assert page.evaluate("sessionStorage.getItem('te_session')") is None


def test_reviewer_address_shows_reviewer_sign_in_without_sign_up(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/reviewer")
    expect(page.get_by_role("heading", name="Reviewer sign in")).to_be_visible()
    expect(page).to_have_title(re.compile(r"^Reviewer Sign In"))
    expect(page.get_by_role("button", name="Create an employee account")).to_have_count(0)
    expect(page.get_by_role("link", name="Sign in here")).to_have_attribute("href", "/employee")


def test_employee_address_offers_sign_up(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/employee")
    expect(page.get_by_role("heading", name="Employee sign in")).to_be_visible()
    expect(page.get_by_role("button", name="Create an employee account")).to_be_visible()
    expect(page.get_by_role("link", name="Sign in here")).to_have_attribute("href", "/reviewer")


def test_sign_in_page_works_with_a_trailing_slash(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/reviewer/")
    expect(page.get_by_role("heading", name="Reviewer sign in")).to_be_visible()
    # the stylesheet and the module script loaded from absolute paths
    assert page.evaluate(
        "[...document.styleSheets].some(s => s.href && s.href.endsWith('/src/styles/styles.css')"
        " && s.cssRules.length > 0)"
    )
    expect(page.get_by_role("button", name="Sign In")).to_be_enabled()


def test_sign_in_page_without_a_role_goes_to_the_landing_page(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/signin.html")
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def test_signed_in_user_opening_a_sign_in_address_goes_to_claims(page, stack):
    sign_in(page, "employee", "asha.employee@example.test")
    expect(page).to_have_url(re.compile(r"/index\.html$"))
    page.goto(f"{servers.FRONTEND_BASE}/reviewer")
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def test_signed_out_visitor_sees_the_landing_page(page, stack):
    page.goto(f"{servers.FRONTEND_BASE}/index.html")
    landing = page.locator("#signed-out-panel")
    expect(landing.get_by_role("heading", level=1)).to_be_visible()
    expect(landing.get_by_role("link", name=re.compile("employee", re.I))).to_have_attribute("href", "/employee")
    expect(landing.get_by_role("link", name=re.compile("reviewer", re.I))).to_have_attribute("href", "/reviewer")
    expect(landing.get_by_role("heading", name="How it works")).to_be_visible()
    expect(landing.locator("ol > li")).to_have_count(3)
    expect(page.locator("#list-section")).to_be_hidden()

