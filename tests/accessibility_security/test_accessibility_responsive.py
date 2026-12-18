"""Day 17 Tasks 1, 2 and 4: keyboard, announcement and narrow-screen checks.

Real browser (Playwright), real frontend and API, fictional data in a fresh
SQLite database, and a fake Supabase sign-in that only knows the fixture
accounts. Keyboard steps use real key presses (Tab, Enter, Space).

These checks guard the Day 17 fixes; the manual audit and its findings are in
docs/evidence/accessibility-check.md and responsive-check.md.
"""

import json
import os
import re
import sys

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from day16_conftest import FRONTEND_DIR  # noqa: E402
from support import app_harness, servers  # noqa: E402
from support.fixtures import (  # noqa: E402
    CLAIM_ASHA_NO_RECEIPT,
    CLAIM_ASHA_SUBMITTED,
    EMPLOYEE_ASHA,
    REVIEWER_KIRAN,
)
from support.sqlite_db import TestDatabase  # noqa: E402

from main import app  # noqa: E402

pytestmark = pytest.mark.browser

ACCOUNTS = {
    "asha.employee@example.test": ("fixture-only-password-1", EMPLOYEE_ASHA, "fixture-token-asha"),
    "kiran.reviewer@example.test": ("fixture-only-password-2", REVIEWER_KIRAN, "fixture-token-kiran"),
}

PHONE, TABLET, DESKTOP = (360, 740), (768, 1024), (1280, 800)


def fake_supabase_auth(route):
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


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=browser_channel())
        yield b
        b.close()


@pytest.fixture
def stack():
    db = TestDatabase()
    app_harness.install(db)
    with servers.serve(app, servers.API_PORT), \
         servers.serve(servers.frontend_app(FRONTEND_DIR), servers.FRONTEND_PORT):
        yield db
    app_harness.uninstall()


@pytest.fixture
def open_page(browser, stack):
    contexts = []

    def _open(size=DESKTOP):
        context = browser.new_context(viewport={"width": size[0], "height": size[1]})
        context.route(f"{servers.FAKE_SUPABASE}/**", fake_supabase_auth)
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(10_000)
        return page

    yield _open
    for context in contexts:
        context.close()


def sign_in(page, login_page, email):
    page.goto(f"{servers.FRONTEND_BASE}/{login_page}")
    page.get_by_label("Email").filter(visible=True).fill(email)
    page.get_by_label("Password").filter(visible=True).fill(ACCOUNTS[email][0])
    page.get_by_role("button", name="Sign In").click()
    expect(page).to_have_url(re.compile(r"/index\.html$"))


def focused_id(page):
    return page.evaluate("document.activeElement.id")


def page_overflow(page):
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


# ---------------------------------------------------------------- Task 1: keyboard


@pytest.mark.parametrize("path", ["employee", "index.html", "create.html"])
def test_skip_link_is_the_first_tab_stop_and_moves_focus_past_the_header(open_page, path):
    page = open_page()
    sign_in(page, "employee", "asha.employee@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/{path}")
    page.wait_for_load_state("networkidle")
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Skip to main content")
    expect(skip).to_be_focused()
    expect(skip).to_be_in_viewport()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.tagName") in ("MAIN", "SECTION")


def test_invalid_form_by_keyboard_focuses_first_field_in_screen_order_and_keeps_input(open_page, stack):
    db = stack
    before = db.count("claims")
    page = open_page()
    sign_in(page, "employee", "asha.employee@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/create.html")
    page.get_by_label("Description").fill("Keyboard regression dinner")
    page.get_by_role("button", name="Submit Claim").focus()
    page.keyboard.press("Enter")

    summary = page.get_by_role("alert").filter(has_text="Please fix the following")
    expect(summary).to_be_visible()
    items = summary.get_by_role("listitem").all_inner_texts()
    assert [i.split(":")[0] for i in items] == ["Trip", "Category", "Expense date", "Amount"]
    assert items[3] == "Amount: Amount is required."
    assert focused_id(page) == "trip_id"
    expect(page.get_by_label("Trip")).to_have_attribute("aria-invalid", "true")
    expect(page.get_by_label("Description")).to_have_value("Keyboard regression dinner")
    # Only the summary announces; field messages are linked with aria-describedby instead.
    assert page.locator(".field-error[aria-live]").count() == 0
    assert db.count("claims") == before


def test_saved_claim_is_announced_on_the_detail_page(open_page):
    page = open_page()
    sign_in(page, "employee", "asha.employee@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/create.html")
    page.get_by_label("Trip").select_option(label="Fixture Trip Alpha (2026-11-24 to 2026-11-26)")
    page.get_by_label("Category").select_option("Meals")
    page.get_by_label("Expense date").fill("2026-11-25")
    page.get_by_label("Amount").fill("310")
    page.get_by_label("Description").fill("Announcement regression lunch")
    page.get_by_role("button", name="Submit Claim").press("Enter")
    expect(page).to_have_url(re.compile(r"/detail\.html\?id="))
    status = page.get_by_role("status").filter(has_text="Claim submitted for review.")
    expect(status).to_be_visible()
    expect(status).to_be_focused()


def test_review_decision_by_keyboard_is_announced_and_focus_is_kept(open_page, stack):
    db = stack
    page = open_page()
    sign_in(page, "reviewer", "kiran.reviewer@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/detail.html?id={CLAIM_ASHA_SUBMITTED}")
    page.get_by_role("radio", name="Approve").focus()
    page.keyboard.press("Space")
    page.keyboard.press("Tab")  # comment
    page.keyboard.press("Tab")  # submit
    expect(page.get_by_role("button", name="Submit decision")).to_be_focused()
    page.keyboard.press("Enter")

    status = page.get_by_role("status").filter(has_text="Claim approved.")
    expect(status).to_be_visible()
    expect(status).to_be_focused()
    expect(page.locator("#claim-status-badge")).to_have_text("Approved")
    assert db.claim_row(CLAIM_ASHA_SUBMITTED)["status"] == "Approved"


def test_refused_review_keeps_focus_next_to_the_error(open_page, stack):
    db = stack
    before = db.snapshot(CLAIM_ASHA_NO_RECEIPT)
    page = open_page()
    sign_in(page, "reviewer", "kiran.reviewer@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/detail.html?id={CLAIM_ASHA_NO_RECEIPT}")
    page.get_by_role("radio", name="Approve").focus()
    page.keyboard.press("Space")
    submit = page.get_by_role("button", name="Submit decision")
    submit.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#review-error")).not_to_be_empty()
    expect(submit).to_be_enabled()
    expect(submit).to_be_focused()
    assert db.snapshot(CLAIM_ASHA_NO_RECEIPT) == before


def test_reject_without_comment_marks_the_comment_invalid_and_focuses_it(open_page):
    page = open_page()
    sign_in(page, "reviewer", "kiran.reviewer@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/detail.html?id={CLAIM_ASHA_SUBMITTED}")
    page.get_by_role("radio", name="Reject").focus()
    page.keyboard.press("Space")
    page.get_by_role("button", name="Submit decision").press("Enter")
    comment = page.get_by_label("Comment")
    expect(comment).to_be_focused()
    expect(comment).to_have_attribute("aria-invalid", "true")


# ---------------------------------------------------------------- Task 2: narrow screens


@pytest.mark.parametrize("size", [PHONE, TABLET, DESKTOP], ids=["360px", "768px", "desktop"])
@pytest.mark.parametrize("path", ["index.html", "create.html", f"detail.html?id={CLAIM_ASHA_SUBMITTED}"])
def test_main_screens_have_no_page_wide_horizontal_overflow(open_page, size, path):
    page = open_page(size)
    sign_in(page, "employee", "asha.employee@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/{path}")
    page.wait_for_load_state("networkidle")
    if path == "create.html":
        page.get_by_role("button", name="Submit Claim").click()  # error state
        expect(page.get_by_role("alert").filter(has_text="Please fix")).to_be_visible()
    assert page_overflow(page) <= 0


def test_landing_page_skip_link_moves_focus_to_the_landing_content(open_page):
    page = open_page()
    page.goto(f"{servers.FRONTEND_BASE}/index.html")
    expect(page.locator("#signed-out-panel")).to_be_visible()
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Skip to main content")
    expect(skip).to_be_focused()
    page.keyboard.press("Enter")
    assert focused_id(page) == "signed-out-panel"


@pytest.mark.parametrize("size", [PHONE, TABLET, DESKTOP], ids=["360px", "768px", "desktop"])
def test_landing_page_has_no_horizontal_overflow(open_page, size):
    page = open_page(size)
    page.goto(f"{servers.FRONTEND_BASE}/index.html")
    expect(page.locator("#signed-out-panel")).to_be_visible()
    assert page_overflow(page) <= 0


def test_phone_list_folds_filters_so_claims_are_near_the_top(open_page):
    page = open_page(PHONE)
    sign_in(page, "employee", "asha.employee@example.test")
    toggle = page.get_by_role("button", name=re.compile("search and filters"))
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_label("Search", exact=True)).to_be_hidden()
    first_claim = page.locator("#claims-tbody tr").first
    expect(first_claim).to_be_visible()
    assert first_claim.bounding_box()["y"] < PHONE[1]  # on the first screen

    toggle.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(page.get_by_label("Search", exact=True)).to_be_visible()
    page.get_by_role("radio", name="Submitted").click()
    expect(toggle).to_contain_text("(1 active)")


def test_desktop_list_shows_filters_without_a_toggle(open_page):
    page = open_page(DESKTOP)
    sign_in(page, "employee", "asha.employee@example.test")
    expect(page.get_by_label("Search", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("search and filters"))).to_be_hidden()


def test_phone_detail_puts_the_decision_before_the_history(open_page):
    page = open_page(PHONE)
    sign_in(page, "reviewer", "kiran.reviewer@example.test")
    page.goto(f"{servers.FRONTEND_BASE}/detail.html?id={CLAIM_ASHA_SUBMITTED}")
    decision = page.get_by_role("button", name="Submit decision")
    history = page.get_by_role("region", name="Review history")
    expect(decision).to_be_visible()
    assert decision.bounding_box()["y"] < history.bounding_box()["y"]
    # The header scrolls away on phones instead of covering a fifth of the screen.
    assert page.evaluate("getComputedStyle(document.querySelector('header')).position") == "static"
