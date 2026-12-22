# Project handover

Travel & Expense Review System (Project 09). Prepared on 2026-12-18 for whoever takes the project over next. It uses only fictional data and contains no secrets.

## Project overview

**Purpose:** a small web app that replaces informal approval of travel expense claims. Employees record expenses against their trips, finance reviewers decide on them against a written policy, and every decision is kept as history.

**User roles:**
- `employee`: creates claims on their own trips, sees only their own claims, and edits a claim while it is Submitted.
- `finance_reviewer`: sees all claims and approves or rejects Submitted ones. A reviewer cannot create claims or decide on a claim they own.

Roles are stored in `profiles.role`. New sign-ups become employees; a reviewer is promoted by the project owner in the Supabase SQL Editor.

**Core workflow:**
1. An employee creates a claim (trip, category, amount, date, description, receipt path), and it is saved as Submitted.
2. A reviewer opens it from the review queue.
3. **Approve** needs a receipt, an amount within the category limit (Meals Rs 1500, Travel Rs 5000, Lodging Rs 4000) and a reviewer who is not the owner. **Reject** needs a comment.
4. The decision changes the status once and adds one history row. Both are visible to the owner and to reviewers.

## Repository

- Application and tests: `https://github.com/Sameerr06/Travel-Expense-Claim-Dashboard`, branch **`Project-Implementation`**. Render and Vercel deploy from this branch.
- The project was built in a course repository (private) and moved here on 2026-12-18 with its full commit history. The dated daily reports and evidence (test runs, the request trace, Supabase checks) stay on that repository's `Analysis` branch; the `Week …` paths in these documents point there.

```
backend/                 FastAPI app
  main.py                app, CORS, logging middleware, error handlers, routers
  config.py, database.py settings; per-request Supabase client built from the caller's token
  src/                   routes → controllers → service → repository, models, utils
  requirements.txt       direct dependencies (version ranges)
  requirements.lock.txt  exact tested versions; install from this
  .env.example           placeholders only
  sql/link_practice_priya.sql   one-time helper for an old practice account (not a migration)
frontend/                static site, no framework and no npm packages
  *.html                 index (landing page when signed out, claims list when signed in), create, detail,
                         signin (shown at /employee and /reviewer)
  dev_server.py          local static server that also answers /employee and /reviewer (not deployed)
  src/                   pages, components, services (API + Supabase Auth), routes, utils, styles
  config.example.js      placeholders only; copy to config.js (git-ignored)
  build.mjs, vercel.json production build for Vercel (Node built-ins only)
supabase/migrations/     0001–0007, applied in the order given below
supabase/production/     schema-check.sql (read-only), demo-data.sql (fictional demo rows)
docs/                    DEPLOYMENT, architecture, demo-script, evaluation, this file
tests/                   regression/, accessibility_security/, reliability/, release/ (see tests/README.md)
render.yaml              Render blueprint for the API
start-dev.ps1            starts the backend and frontend locally
.github/workflows/regression-tests.yml   CI: lint and every test suite in tests/
```

## Technology and architecture

- **Frontend:**
  - Plain HTML, CSS and JavaScript modules, with no framework and no npm dependencies (a mentor rule for this project).
  - It talks to Supabase Auth only to sign in and refresh the session, and to the API for everything else.
  - Production build: `node build.mjs`, which copies the site to `dist/` and writes `dist/config.js` from environment variables.
- **Backend (Python + FastAPI):**
  - Python 3.12 (Render sets `PYTHON_VERSION=3.12.8`), FastAPI and the `supabase` client.
  - Every request is verified with Supabase Auth, and queries run with the caller's own token, so PostgreSQL RLS applies to every query. There is no service-role key.
  - Errors use one format, `{"error": {"code", "message", "field"}}`.
  - `GET /health` and `GET /ready` are available; each request writes one JSON log line with an `X-Request-ID`.
- **Database/Auth (Supabase):**
  - PostgreSQL tables `profiles`, `trips`, `expense_policies`, `claims` and `claim_reviews`, with RLS on all five.
  - Decisions go only through the `security definer` function `review_claim()`, which locks the claim. A unique index allows one decision per claim.
  - Supabase Auth handles email and password sign-in.
- **Deployment (Vercel/Render/Supabase):**
  - Frontend on Vercel (root `frontend`, output `dist`).
  - API on Render (`render.yaml`, region Singapore, free plan).
  - Supabase project `rtkmrahczkhjphmkfsbx` (Tokyo), which is used for both development and production (mentor decision, 2026-12-18).
  - Deployed on 2026-12-22 from commit `a961f4f`: site `https://travel-expense-claim-dashboard.vercel.app`, API `https://travel-expense-api-3ane.onrender.com`.

The diagram and a full request trace are in `docs/architecture.md`.

## Prerequisites and setup

Prerequisites:
- Git
- Python 3.12 or later (3.12 is what Render and CI use)
- Node.js 18 or later, only to try the production build
- Windows PowerShell, for `start-dev.ps1` and the test runner; other systems can run the same commands by hand
- Microsoft Edge or Playwright Chromium, for the browser tests
- A Supabase project of your own for local work. Don't use the production project for experiments.

1. **Clone the repository**
   ```powershell
   git clone --branch Project-Implementation https://github.com/Sameerr06/Travel-Expense-Claim-Dashboard.git travel-expense
   cd travel-expense
   ```
2. **Install dependencies**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.lock.txt
   cd ..
   pip install -r tests\requirements-test.txt   # only to run the tests
   ```
   The frontend has nothing to install.
3. **Copy .env.example and fill values locally (never commit secrets)**
   ```powershell
   Copy-Item backend\.env.example backend\.env
   Copy-Item frontend\config.example.js frontend\config.js
   ```
   Fill both files from your Supabase project: **Project Settings → API**, the project URL and the publishable (anon) key. Both files are git-ignored. Never use a service-role or secret key; the backend does not need one, and `build.mjs` refuses one.
4. **Apply migrations and fictional seed data**

   In a **new, empty** Supabase project, open the SQL Editor and run each file from `supabase/migrations/` in this order:

   | Order | File | What it does |
   |---|---|---|
   | 1 | `0001_initial.sql` | Base tables and Day 8 indexes. No rows: the category policies come from `demo-data.sql` |
   | 2 | `0002_review_claim_rpc.sql` | First version of the review function (replaced by 0003) |
   | 3 | `0003_day14_auth_rls.sql` | Auth link, sign-up trigger, RLS policies, grants, the safe `review_claim()` |
   | 4 | `0004_employee_only_claim_writes.sql` | Only employees may insert or edit claims |
   | 5 | `0005_claim_display_names.sql` | Read-only functions for trip, owner and reviewer names |
   | 6 | `0007_day18_retry_safety.sql` | Idempotency-Key columns; one decision per claim |
   | 7 | `0006_day18_indexes.sql` | Index for the employee claim list; drops two indexes it replaces |

   Notes:
   - 0007 runs **before** 0006, as it did in the real project.
   - Never run 0002 after 0003: it brings back an older function that trusts a caller-supplied reviewer ID.
   - Supabase may ask "Run and enable RLS" for 0001 and confirm destructive operations for 0002, 0003, 0004 and 0006. Both are expected.
   - The production project already has 0001–0007. **Do not run them there again.**

   Check the result: run `supabase/production/schema-check.sql` (read-only). It should return 89 rows. To compare row by row, `tests/release/release_check.py` builds the same migrations on a throwaway PostgreSQL and writes the expected fingerprint as a CSV (see `tests/release/README.md`). Compare with `\n` line endings.

   Demo seed:
   1. In **Authentication → Users**, add two users with **Auto Confirm User**: `demo.employee@example.com` and `demo.reviewer@example.com`. Choose your own passwords and keep them out of every file.
   2. Open `supabase/production/demo-data.sql`. Set `confirmed_project_ref` to your project's ref **in the editor only**, and note that the script refuses any project other than `rtkmrahczkhjphmkfsbx` unless you change `production_project_ref` too. Run it.
   3. It makes the reviewer a finance reviewer, adds the trip "Demo Client Visit (fictional)" for the employee and adds the three category policies if they are missing (Meals 1500, Travel 5000, Lodging 4000). It is safe to run twice.
5. **Start backend and frontend**
   ```powershell
   .\start-dev.ps1
   ```
   This opens the API on http://127.0.0.1:3001 and the site on http://127.0.0.1:5500/index.html. Without the script, run the two commands by hand:
   - in `backend`: `python -m uvicorn main:app --reload --port 3001 --no-access-log`
   - in `frontend`: `python dev_server.py 5500`

   Check: http://127.0.0.1:3001/health returns `{"status":"ok"}`, and `/ready` returns 200 when Supabase answers.

## Environment variables

Names and purpose only. Real values live in `backend/.env` and `frontend/config.js` (both git-ignored) locally, and in the Render and Vercel dashboards in production.

| Name | Where | Purpose |
|---|---|---|
| `SUPABASE_URL` | backend `.env`, Render; Vercel build | Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_ANON_KEY` | backend `.env`, Render; Vercel build | Publishable (anon) key. It is public by design, and RLS protects the data. Never a service-role key |
| `ALLOWED_ORIGIN` | backend `.env`, Render | The one browser origin allowed by CORS: the local site, or the Vercel URL in production |
| `API_PORT` | backend `.env` | Local port for the API (3001). Render sets `$PORT` itself |
| `PYTHON_VERSION` | Render | 3.12.8 (set in `render.yaml`) |
| `API_BASE_URL` | `frontend/config.js`, Vercel build | Where the frontend sends API calls |

## Tests

The tests are in `tests/` (overview in `tests/README.md`). They test this repository and need no Supabase project and no secrets:
- the API, browser, accessibility and reliability suites use a throwaway SQLite database with fictional fixtures, and fixed fictional tokens instead of Supabase Auth;
- the release check uses a throwaway PostgreSQL.

From the repository root, with the virtual environment active and both requirement files installed (setup step 2):

```powershell
.\tests\run-tests.ps1
```

It runs, stopping at the first failure:
1. ruff on the tests and the backend;
2. the regression suites: `unit`, `integration`, `browser` and `live`;
3. `accessibility_security`;
4. `reliability`.

Add `-SkipBrowser` to leave out the browser tests. They use Microsoft Edge on Windows, or Chromium after `python -m playwright install chromium` with `$env:PLAYWRIGHT_CHANNEL = ""`.

Expected outcome (last run on 2026-12-18, from `tests/`; the course evidence copy is `Week 4/Day 20/docs/evidence/test-results.txt`):

| Suite | Result |
|---|---|
| Lint (ruff), every folder | All checks passed |
| regression: unit | 72 passed |
| regression: integration | 56 passed |
| regression: browser | 8 passed (Edge or Chromium) |
| regression: live | 1 skipped: needs a dedicated test Supabase project, which this project does not have |
| accessibility_security | 39 passed |
| reliability | 27 passed |
| **Total** | **202 passed, 1 skipped** |

One `StarletteDeprecationWarning` from the test client is expected.

Database check on real PostgreSQL: `tests/release/release_check.py` builds a throwaway PostgreSQL, applies 0001–0007, runs the demo seed and checks the RLS and `review_claim()` cases. Its README explains the setup. The 2026-12-18 run passed (`Week 4/Day 19/docs/evidence/release-check.txt`).

CI: `.github/workflows/regression-tests.yml` runs the same lint and suites on every push to `Project-Implementation` and on pull requests. Run #2 (commit `a961f4f`) passed on 2026-12-18.

## Deployment

- **Frontend URL:** https://travel-expense-claim-dashboard.vercel.app (Vercel project `travel-expense-claim-dashboard`, production branch `Project-Implementation`, root `frontend`).
- **API URL:** https://travel-expense-api-3ane.onrender.com (Render service `travel-expense-api`, Singapore, free plan).
- **Deployed:** 2026-12-22, commit `a961f4f`. The production smoke test passed 27 of 27 cases the same day (claim `da1a00cb-f0b2-4db9-a7aa-cca279b96087`).
- **Supabase Auth URLs:** Site URL is the frontend URL; redirect URLs are `/employee` and `/reviewer` on it.
- **Database project reference (non-secret identifier only):** `rtkmrahczkhjphmkfsbx`, Northeast Asia (Tokyo).

Deployment steps and health checks (the full version is `docs/DEPLOYMENT.md`):
1. **Supabase:**
   - Run `schema-check.sql` and compare; expect 89 matching rows.
   - Create the demo users and run `demo-data.sql`.
   - After step 3, set **Authentication → URL Configuration** to the Vercel URL.
2. **Render:**
   - New Blueprint from this repository; it reads `render.yaml` (root `backend`, build `pip install -r requirements.lock.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT --no-access-log`, health check `/health`).
   - Enter `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `ALLOWED_ORIGIN` in the dashboard.
   - Check: `GET /health` → 200 and `GET /ready` → 200.
3. **Vercel:**
   - Import the repository with root directory `frontend`, build command `node build.mjs` and output `dist`.
   - Set `API_BASE_URL`, `SUPABASE_URL` and `SUPABASE_ANON_KEY`.
   - Check: the site loads, a direct visit to `/detail.html?id=…` works after refresh, and `config.js` contains no secret key.
4. **Back on Render:** set `ALLOWED_ORIGIN` to the exact Vercel URL and redeploy.
5. **Smoke test:** run `tests/release/prod_smoke.py` (27 cases, including the denied ones and the sign-in addresses). Its README lists the arguments. It asks for the demo passwords at a prompt and never stores them.
6. **Roll back:** redeploy the previous successful deploy in Render or Vercel. Database changes are forward-only; the Rollback section of `DEPLOYMENT.md` explains.

Free tier behaviour:
- Deleting a demo account in **Authentication → Users** leaves its `profiles` row behind, and re-creating the same email then fails with "Database error creating new user" (the email is unique in `profiles`). Delete the orphaned profile (and any trip it owns) first, then re-create the account and re-run `demo-data.sql`. This happened once on 2026-12-22.
- Render sleeps after about 15 minutes idle, so the first call can take up to a minute.
- A free Supabase project pauses after about a week without activity. Resume it from the dashboard.

## Demo

**Safe fictional demo account setup and repeatable starting state:**
- Accounts: `demo.employee@example.com` (employee) and `demo.reviewer@example.com` (finance reviewer). They are created as described in setup step 4 and are not created yet as of 2026-12-18.
- `demo-data.sql` gives the employee the trip "Demo Client Visit (fictional)" (2026-12-15 to 2026-12-17) and is safe to repeat.
- Each run creates its own two claims (Meals 1200 and Meals 1501), so earlier runs never get in the way.
- The script (about 6½ minutes, with the boundary case) is `docs/demo-script.md`.

## Known limitations

The full list, with evidence, is in `docs/evaluation.md`. The main ones:
1. Not deployed to Render and Vercel yet, so there is no production smoke test yet.
2. Development and production share one Supabase project, which also holds fictional practice data from earlier days. A local run changes live data.
3. A receipt is a typed path, not an uploaded file.
4. An employee can edit their own Submitted claim directly through Supabase REST, skipping the API's length, date and receipt checks. RLS, grants and constraints still apply, and `status` cannot be changed that way.
5. Anyone can sign up as an employee, and there is no admin screen for roles.
6. `/docs` (the API documentation) is public, and the frontend sends no Content-Security-Policy.
7. Not tested: real Supabase Auth tokens (the live suite is skipped), real devices, Safari and Firefox, and screen readers.

## Next improvements

1. Finish the deployment and the smoke test, then rehearse the demo.
2. Send direct claim edits through the API or a checked database function.
3. Receipt uploads with Supabase Storage.
4. An invite-only sign-up or an admin role screen (the decision is with the mentor).
5. Hide `/docs` in production, and add a CSP header.
6. A separate development project and a test project for the live suite.

## Security and data notes

- **No secrets in the repository:**
  - `backend/.env` and `frontend/config.js` are git-ignored.
  - `backend/.env.example` and `frontend/config.example.js` hold placeholders only (`YOUR_PROJECT_REF`, `YOUR_SUPABASE_PUBLISHABLE_OR_ANON_KEY`).
  - A scan of the tracked files on 2026-12-18 found no keys, tokens or passwords (search for `eyJ`, `sb_secret`, `sb_publishable_`, `service_role` values and `password=`).
- **No real personal data:**
  - All seed, fixture, demo and test people are invented (`@example.com`, `@example.test`).
  - The production database holds only fictional practice and demo data.
- **No service-role key anywhere:** the API acts as the signed-in user, and RLS decides what each user can read or write.
- The project ref `rtkmrahczkhjphmkfsbx` is an identifier, not a secret. It is also visible in the browser as part of `SUPABASE_URL`.
- Never put passwords in evidence files. `prod_smoke.py` reads them from a prompt.
- **For a handoff drill,** give the peer their own Supabase project. Do not share production dashboard access or keys.

## Peer handoff drill

Not done yet. A peer who has not worked on this repository should follow this document from a clean clone, using their **own** Supabase project, and record the results below. It passes when they can configure, migrate, test and run the app without asking for steps that are not written here.

| Item | Result |
|---|---|
| Peer and date | TO FILL |
| Operating system | TO FILL |
| Prerequisites installed | TO FILL |
| Commands run | TO FILL |
| Migration result (schema check 89/89?) | TO FILL |
| Test result (202 passed, 1 skipped?) | TO FILL |
| Local startup result (`/health`, sign-in, create a claim) | TO FILL |
| Unclear steps and the fix made to this document | TO FILL |
