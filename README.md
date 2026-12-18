# Travel & Expense Review System (Project 09)

Full-stack application connecting the browser client (`frontend/`) to the FastAPI backend (`backend/`) and Supabase PostgreSQL.

## Folder Structure

```
backend/                      FastAPI service (run from this folder: uvicorn main:app)
├── main.py                   app, CORS, error handlers, /health and /ready
├── config.py                 settings from environment variables (backend/.env locally)
├── database.py               Supabase client acting as the signed-in caller
├── requirements.txt          direct dependencies (version ranges)
├── requirements.lock.txt     exact tested versions; install from this
└── src/
    ├── routes/               HTTP paths: claim_routes.py, auth_routes.py (/api/me), lookup_routes.py (/api/trips, /api/policies)
    ├── controllers/          request handling between routes and services: claim_, auth_, lookup_controller.py
    ├── service/              business logic: claim_service.py, workflow_service.py (review), auth_service.py (who is calling)
    ├── repository/           Supabase queries: claim_repository.py, auth_repository.py (token check with Supabase Auth)
    ├── models/               claim_model.py (request/response schemas), user_model.py (the verified caller)
    ├── utils/                validators.py, claim_rules.py, observability.py (request IDs, logs, readiness)
    └── exceptions.py         AppError and the standard error envelope
frontend/                     static site, plain HTML/CSS/JS (no framework, no npm)
├── index.html, create.html, detail.html, signin.html (signin.html is shown at /employee and /reviewer)
├── dev_server.py             local static server with the /employee and /reviewer addresses (not deployed)
├── config.example.js         copy to config.js (public settings only; config.js is not committed)
├── build.mjs, vercel.json    production build for Vercel
└── src/
    ├── pages/                auth/login.js, claims/claims-list.js, claim-form.js, claim-detail.js
    ├── components/           layout/shell.js (app bar), common/segmented.js, common/effects.js
    ├── services/             api_client.js (session + requests), auth_service.js, claims_service.js
    ├── routes/routes.js      page addresses
    ├── utils/format.js       amounts, dates, escaping
    └── styles/styles.css
```

- `supabase/migrations/` — Database migrations, including Day 14 RLS and Auth profile provisioning.
- `supabase/production/` — production-only SQL: `demo-data.sql` (fictional smoke-test data) and `schema-check.sql` (read-only schema fingerprint to compare projects).
- `render.yaml`, `frontend/vercel.json`, `frontend/build.mjs` — production deployment configuration (Render backend, Vercel frontend). See `docs/DEPLOYMENT.md`.
- `docs/` — `HANDOVER.md` (start here when taking the project over), `architecture.md` (diagram and one request traced through the code), `demo-script.md`, `evaluation.md` (acceptance status and known limitations) and `DEPLOYMENT.md`.
- `.github/workflows/regression-tests.yml` — CI: lint, unit, API/database and browser regression tests on every push and pull request.
- `tests/` — automated tests: `regression/`, `accessibility_security/`, `reliability/` and `release/` (see `tests/README.md` and "Run the tests" below). The dated daily evidence is kept on the `Analysis` branch of the original course repository (private).

## Quick start

After the one-time setup in sections 1 and 2 (virtual environment, `backend/.env`, `frontend/config.js`), start both parts with one command from the project root:

```powershell
.\start-dev.ps1
```

It opens the backend (port 3001) and the frontend (port 5500) in separate windows and opens `http://127.0.0.1:5500/index.html` once the backend is ready. Close the two windows to stop. Add `-NoBrowser` to skip opening the browser.

## 1. Start the FastAPI Backend

From `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock.txt
Copy-Item .env.example .env
# Fill in SUPABASE_URL and SUPABASE_ANON_KEY; set ALLOWED_ORIGIN if needed
python -m uvicorn main:app --reload --port 3001 --no-access-log
```

## 2. Start the Browser Client

From `frontend/`:

```powershell
Copy-Item config.example.js config.js
# Fill in API_BASE_URL, SUPABASE_URL, and the public SUPABASE_ANON_KEY
python dev_server.py 5500
```

Open `http://127.0.0.1:5500/index.html` in your browser. Signed out, it shows the landing page with two ways in: `/employee` (sign in, or create an employee account) and `/reviewer` (finance reviewers). Both addresses show the same sign-in page, `signin.html`; the address decides the role. The page keeps the session only when the account's verified role matches that address; otherwise it signs the account out and links to the right one. `dev_server.py` serves those two addresses locally, as the rewrites in `vercel.json` do in production (plain `python -m http.server` would answer 404 for them). Supabase email-confirmation settings determine whether a new user must confirm their email before signing in.

## Provision an existing practice account

The database may contain a seeded Priya profile (`11111111-1111-4111-8111-111111111111`), but the repository does not include an Auth user or a default password. New sign-ups receive the `employee` role through migration 0003. Existing practice users may need the separate one-time relinking instructions below.

For a live test:

1. In Supabase **Authentication → Users**, create a practice user with an email you can access and set a password yourself. Complete email confirmation, or confirm the user in the dashboard if available.
2. Copy the new Auth user's UUID.
3. Open `backend/sql/link_practice_priya.sql` in the Supabase SQL Editor. Verify its `confirmed_project_ref`, `new_user_id`, and `new_email` values match the intended project and Auth user.
4. Verify the dashboard URL has the same project reference you entered, then run the script only in that practice project. It checks the typed project-reference confirmation, Auth user/email, and seeded profile before moving the profile's trip/claim ownership to the new Auth UUID in one transaction. It aborts if the seed profile is referenced as a reviewer.
5. Sign in to the local app with the email and password you set.

The SQL script is one-time setup, not an application migration. Do not run it in a different project or more than once.

## 3. Apply the database migrations

For a new project, apply migrations in numerical order, starting with `0001_initial.sql` (the Day 8 base tables, restored to this folder on Day 19), then `0002` before `0003`, then `0004`, then `0005`. The configured project (`rtkmrahczkhjphmkfsbx`, used for development and production) already has `0001`–`0007`; never run them there again. The configured Supabase project has both `0003_day14_auth_rls.sql` and `0004_employee_only_claim_writes.sql` applied. Migration `0004` restricts claim inserts and edits to employee profiles. Migration `0005_claim_display_names.sql` adds two read-only functions that return trip, owner and reviewer names for claims the caller can already see; until it is applied, the pages show IDs in place of names. Do not apply `0002_review_claim_rpc.sql` after `0003`: it reinstates the older RPC that trusts a caller-supplied reviewer ID. Migration `0003` also adds the review-history columns if they are missing.

Day 18 adds two migrations. The configured project had them applied on 2026-12-16 in this order: `0007` first, then `0006`. Apply them in the same order for a new project, after `0005`:

- `0007_day18_retry_safety.sql` adds the `Idempotency-Key` columns and a unique index on `claims`, and a unique index that allows one decision row per claim. It stops with a message if any claim already has two review rows. The claim form needs it: until it is applied, creating a claim fails.
- `0006_day18_indexes.sql` adds `idx_claims_employee_created_id` for the employee claims list. It also drops `idx_claims_employee` (the new index replaces it) and `idx_claim_reviews_claim` (a duplicate of the 0007 unique index). The reviewer queue keeps using the Day 8 index `idx_claims_status_created`.

The backend verifies tokens with Supabase Auth and uses each caller's JWT for data queries; it does not need a service-role key.

## Production deployment

The backend runs on Render, the frontend on Vercel, and the database and sign-in on the existing Supabase project "travel expense", which also serves development (mentor decision, 2026-12-18). `docs/DEPLOYMENT.md` lists the settings, the environment variable names, the migration order, the smoke test and how to roll back. Secrets are entered only in the Render and Vercel dashboards; none are needed in the browser.

## Health, readiness, logs and safe retries

- `GET /health` answers `{"status":"ok"}` while the process is running. It checks no dependencies.
- `GET /ready` also checks that the Supabase settings are present and that Supabase Auth and the database answer. It returns 200 when everything is reachable, and 503 naming the check that failed. The response never contains URLs or keys.
- Every response has an `X-Request-ID` header. The backend writes one JSON line per request to stdout with the request ID, route template, status, duration and error code. It never logs tokens, query strings, request bodies, IDs, emails or exception messages. Search the log for the request ID a user reports.
- `POST /api/claims` accepts an optional `Idempotency-Key` header (a UUID). Sending the same key with the same content again returns the claim that was already created, with `Idempotent-Replayed: true`, instead of creating a duplicate. The same key with different content gets a 409. The claim form sends one key per draft.

## 4. Run the tests

The tests are in `tests/` and test this checkout. They need no Supabase project or secret: each test uses a fresh throwaway database with fictional data. From the project root, with the backend virtual environment active:

```powershell
pip install -r tests\requirements-test.txt
.\tests\run-tests.ps1
```

`run-tests.ps1` runs ruff, then the `regression` suites (unit, integration, browser, live), `accessibility_security` and `reliability`, stopping at the first failure. Expected: 202 passed, 1 skipped. Add `-SkipBrowser` to leave out the browser tests.

The browser tests use Microsoft Edge on Windows, or Chromium after `python -m playwright install chromium` with `$env:PLAYWRIGHT_CHANNEL = ""`. The `live` suite runs only against a dedicated test Supabase project and skips itself otherwise. GitHub Actions runs the same checks through `.github/workflows/regression-tests.yml`.

## Day 15 role-aware workflow

The browser loads the verified profile from `GET /api/me` and presents separate employee and finance-reviewer workspaces. Employee users can create and edit only their own submitted claims. Finance reviewers can use the review queue and review eligible claims, but cannot create or edit claims.

The review action is available on claim detail only for a `finance_reviewer` viewing another user's `Submitted` claim. The API re-checks role and state, while the Supabase RPC performs the atomic status/history update. Rejected actions leave the claim status and review-history count unchanged.

Day 15 evidence is kept on the course repository's `Analysis` branch; the regression tests in `tests/regression/` cover this workflow.
