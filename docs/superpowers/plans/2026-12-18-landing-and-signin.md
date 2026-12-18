# Landing page and shared sign-in page: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Signed-out visitors get a landing page at the site root. The two sign-in pages become one `signin.html`, shown at `/employee` and `/reviewer`.

**Architecture:**
- The role is read from the address in `login.js`.
- Three servers map `/employee` and `/reviewer` to `signin.html`: Vercel rewrites, a stdlib dev server for local use, and the Starlette test server.
- The landing page replaces the signed-out section of `index.html`. `claims-list.js` already shows and hides that section.

**Tech stack:** plain HTML, CSS and JavaScript modules; Python stdlib `http.server`; Starlette; Playwright and pytest.

**Spec:** `docs/superpowers/specs/2026-12-18-landing-and-signin-design.md`

## Global constraints

- No framework and no npm packages. The frontend is visuals only: no hard-coded limits, amounts, categories or names in the landing page copy.
- Use the current committed look in `frontend/src/styles/styles.css`, not the stashed redesign. Add no animated effects to the new sections.
- Roles in code are `employee` and `finance_reviewer`. Addresses are `/employee` and `/reviewer`, each with or without a trailing slash.
- Pages other than `signin.html` keep their relative asset paths. `signin.html` uses absolute paths (`/src/...`).
- Never serve or commit a real `frontend/config.js`.
- **Commit only when the user asks** (user rule; it overrides the per-task commit step of the template). Each task ends with "ready to commit".
- No assistant name in files or commit messages.

## Review focus

The inputs most likely to bite, with the test that pins each:
1. **A trailing slash** (`/employee/`): the page must still load its CSS and JS. Pinned in Task 1, `test_sign_in_page_works_with_a_trailing_slash`.
2. **A signed-in user opening `/reviewer`:** they go straight to the claims list, as before. Pinned in Task 1, `test_signed_in_user_opening_a_sign_in_address_goes_to_claims`.
3. **The wrong-role message:** its link must point at the new address, not a deleted page. Pinned in Task 1 by an `href` assertion in the updated journey test.
4. **`signin.html` opened directly, or any other path:** it goes to the landing page, never to a page with no role. Pinned in Task 1, `test_sign_in_page_without_a_role_goes_to_the_landing_page`.
5. **A refresh on `/reviewer`:** it must stay the reviewer page. The server rewrite does this; it is pinned by the direct `page.goto` in each `/reviewer` test.

---

### Task 1: Shared sign-in page at `/employee` and `/reviewer`

**Files:**
- Create: `frontend/signin.html`
- Create: `frontend/dev_server.py`
- Delete: `frontend/employee-login.html`, `frontend/reviewer-login.html`
- Modify: `frontend/src/pages/auth/login.js`, `frontend/src/routes/routes.js`, `frontend/vercel.json`, `start-dev.ps1`
- Modify: `tests/regression/support/servers.py`
- Tests: `tests/regression/browser/test_claim_journey.py`, `tests/accessibility_security/test_accessibility_responsive.py`

**Interfaces:**
- Produces:
  - `ROUTES.employeeLogin === "/employee"` and `ROUTES.reviewerLogin === "/reviewer"`. Task 2's landing buttons use these addresses.
  - `ROLE_ADDRESSES = { employee: "employee", reviewer: "finance_reviewer" }` in `login.js`: it maps the address segment to the role.

- [ ] **Step 1: Update the tests to the new addresses, and add new tests.**
  - In both test files, every `sign_in(page, "employee-login.html", …)` becomes `"employee"` and `"reviewer-login.html"` becomes `"reviewer"`.
  - The skip-link parametrize list uses `"employee"` instead of `"employee-login.html"`.
  - In `test_wrong_password_shows_error_and_keeps_user_signed_out`: `page.goto(f"{FRONTEND_BASE}/employee")`, and the URL must match `r"/employee$"`.
  - In the journey test, after the wrong-role alert: `expect(page.get_by_role("link", name="Use the employee sign-in")).to_have_attribute("href", "/employee")`.

  New tests in `test_claim_journey.py`:
  ```python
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
      assert page.evaluate("[...document.styleSheets].some(s => s.href && s.href.endsWith('/src/styles/styles.css') && s.cssRules.length > 0)")
      expect(page.get_by_role("button", name="Sign In")).to_be_enabled()

  def test_sign_in_page_without_a_role_goes_to_the_landing_page(page, stack):
      page.goto(f"{servers.FRONTEND_BASE}/signin.html")
      expect(page).to_have_url(re.compile(r"/index\.html$"))

  def test_signed_in_user_opening_a_sign_in_address_goes_to_claims(page, stack):
      sign_in(page, "employee", "asha.employee@example.test")
      expect(page).to_have_url(re.compile(r"/index\.html$"))
      page.goto(f"{servers.FRONTEND_BASE}/reviewer")
      expect(page).to_have_url(re.compile(r"/index\.html$"))
  ```

- [ ] **Step 2: Run the new tests and confirm they fail.**
  Run, from `tests/regression`: `python -m pytest browser -q`
  Expected: the new tests and the updated ones fail with a 404 or a missing heading.

- [ ] **Step 3: Serve `/employee` and `/reviewer` in the test server.**
  In `frontend_app()` in `servers.py`, add four `Route`s before the `Mount`: `/employee`, `/employee/`, `/reviewer` and `/reviewer/`. Each returns `FileResponse(frontend_dir / "signin.html")`.

- [ ] **Step 4: Build `signin.html` and update `login.js` and `routes.js`.**
  - **`signin.html`:** the employee page's markup, with all asset paths absolute (`/src/styles/styles.css`, `/src/pages/auth/login.js`, `/src/components/common/effects.js`). The brand link points to `/index.html`.
    - The role-dependent parts get ids and are filled by `login.js`: `#auth-role` (the role tag), `#login-title`, `#login-lead`, `#signup-offer` (the "New here?" paragraph) and `#other-sign-in` (the bottom link).
    - Remove `<body data-role>`.
    - Keep the sign-up panel in the markup. It stays hidden, and its offer is removed, on `/reviewer`.
  - **`login.js`:**
    - Read the last non-empty segment of `location.pathname`. If it isn't a key of `ROLE_ADDRESSES`, call `location.replace("/index.html")` and stop.
    - Otherwise set `pageRole` and fill the copy from one per-role object:
      - employee: tag "Employee", title "Employee sign in", lead "Submit expense claims and track their review.", page title "Employee Sign In — Travel & Expense Review".
      - reviewer: tag "Finance reviewer", title "Reviewer sign in", lead "Review submitted claims against the expense policy.", a `.auth-switch` text "Reviewer access is given by an administrator." in place of the sign-up offer, and the card class `auth-card-reviewer`.
    - `otherPage` comes from `ROUTES`, and the bottom link text stays "Sign in here".
    - Sign-up wiring runs only when `pageRole === "employee"`.
    - `ROUTES.home` navigation uses `/index.html`, so it works from `/employee/`.
  - **`routes.js`:** `employeeLogin: "/employee"`, `reviewerLogin: "/reviewer"`.

  Delete `employee-login.html` and `reviewer-login.html`.

- [ ] **Step 5: Add the address rules to production and local serving.**
  - **`vercel.json`:** add `"rewrites"` with sources `/employee`, `/employee/`, `/reviewer` and `/reviewer/`, each with destination `/signin.html`.
  - **`frontend/dev_server.py`:** a `SimpleHTTPRequestHandler` subclass whose `translate_path` maps those four paths to `/signin.html`.
    - Usage: `python dev_server.py [port]`. The port defaults to 5500, and it binds 127.0.0.1.
    - It serves its own folder, whatever the current directory.
    - Header comment: "local development only; not deployed (build.mjs copies only .html, src/ and public/)".
  - **`start-dev.ps1`, line 46:** run `'$python' dev_server.py 5500` in place of `-m http.server 5500 --bind 127.0.0.1`.

- [ ] **Step 6: Run the tests and confirm they pass.**
  Run: `.\tests\run-tests.ps1`
  Expected: ruff passes everywhere, and the browser tests show 7 passed (2 old and 5 new). Day 17 has 35 passed. In total, 197 passed and 1 skipped.

- [ ] **Step 7: Check the local server by hand.**
  Run `python frontend/dev_server.py 5599`, then open `http://127.0.0.1:5599/reviewer/` and `/employee`.
  Expected: the reviewer page and the employee page, both styled. `/signin.html` goes to the landing page. Stop the server afterwards.

- [ ] **Step 8: Ready to commit.** Commit only on the user's request.

### Task 2: Landing page for signed-out visitors

**Files:**
- Modify: `frontend/index.html` (the `#signed-out-panel` section), `frontend/src/styles/styles.css`
- Tests: `tests/regression/browser/test_claim_journey.py`, `tests/accessibility_security/test_accessibility_responsive.py`

**Interfaces:**
- Consumes: `/employee` and `/reviewer` (Task 1).
- Produces: `#signed-out-panel` keeps its id, `tabindex="-1"` and the `hidden` toggle from `claims-list.js`. The skip link still targets it.

- [ ] **Step 1: Write the failing tests.**

  In `test_claim_journey.py`:
  ```python
  def test_signed_out_visitor_sees_the_landing_page(page, stack):
      page.goto(f"{servers.FRONTEND_BASE}/index.html")
      landing = page.locator("#signed-out-panel")
      expect(landing.get_by_role("heading", level=1)).to_be_visible()
      expect(landing.get_by_role("link", name=re.compile("employee", re.I))).to_have_attribute("href", "/employee")
      expect(landing.get_by_role("link", name=re.compile("reviewer", re.I))).to_have_attribute("href", "/reviewer")
      expect(landing.get_by_role("heading", name="How it works")).to_be_visible()
      expect(landing.locator("ol > li")).to_have_count(3)
      expect(page.locator("#list-section")).to_be_hidden()
  ```

  In `test_accessibility_responsive.py`, a signed-out overflow check at 360, 768 and 1280 px:
  ```python
  @pytest.mark.parametrize("size", [PHONE, TABLET, DESKTOP], ids=["360px", "768px", "desktop"])
  def test_landing_page_has_no_horizontal_overflow(open_page, size):
      page = open_page(size)
      page.goto(f"{servers.FRONTEND_BASE}/index.html")
      expect(page.locator("#signed-out-panel")).to_be_visible()
      assert page_overflow(page) <= 0
  ```

  Add `"/reviewer"` to the skip-link parametrize list.

- [ ] **Step 2: Run the new tests and confirm they fail.**
  Run, from `tests/regression`: `python -m pytest browser -q -k landing`
  Expected: FAIL. The old panel has no "How it works" heading and links to the deleted pages.

- [ ] **Step 3: Build the landing section.**
  Use the frontend-design skill for the visual decisions. The content is fixed by the spec:
  - an `<h1>` headline, "Expense claims, checked before they're paid.";
  - a two-sentence explanation;
  - two links styled as buttons: "I'm an employee" to `/employee` and "I'm a finance reviewer" to `/reviewer`;
  - an `<h2>` "How it works" with an `<ol>` of three steps: Submit, Review, Decided and on record. Each step's text explains the rules in words, with no amounts or categories;
  - one "Built with" line naming FastAPI, Supabase (Auth + PostgreSQL with row-level security) and plain HTML/CSS/JS.

  Remove the inline `style="max-width: 640px"`. The styles go in `styles.css` under a `/* Landing */` block, using the existing custom properties.

- [ ] **Step 4: Run the tests and confirm they pass.**
  Run: `.\tests\run-tests.ps1`
  Expected: all pass. The total is 202 passed and 1 skipped: 197 from Task 1, plus 1 landing test, 3 overflow cases and 1 skip-link case.

- [ ] **Step 5: Ready to commit.**

### Task 3: Docs use the new addresses

**Files:**
- Modify: `README.md` (lines 23, 72 and 75), `docs/DEPLOYMENT.md` (line 54: the Auth redirect URLs become `https://<project>.vercel.app/employee` and `/reviewer`), `docs/HANDOVER.md` (lines 36 and 135), `docs/architecture.md` (lines 12–13), `docs/demo-script.md` (lines 26 and 34)

- [ ] **Step 1: Replace the old page names and the `python -m http.server` command.**
  Use `signin.html` (shown at `/employee` and `/reviewer`) and `python dev_server.py 5500`. In the demo script, the walkthrough starts on the landing page and then opens **I'm an employee**.
- [ ] **Step 2: Check that no old name is left.**
  Run: `git grep -nE "employee-login|reviewer-login|http\.server" -- . ":!docs/superpowers"`
  Expected: no output. One exception is allowed: a comment in `dev_server.py` that mentions `http.server`.
- [ ] **Step 3: Ready to commit.**

### Final check

- [ ] Run `.\tests\run-tests.ps1`: all pass, 202 passed and 1 skipped.
- [ ] Open the landing page and both sign-in addresses with `start-dev.ps1` in the browser pane, at desktop and phone widths.
- [ ] Scan for secrets in the changed files.
