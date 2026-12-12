# Travel & Expense Review System (Project 09)

Full-stack application connecting the browser client (`frontend/client/`) to the FastAPI backend (`backend/`) and Supabase PostgreSQL.

## Folder Structure

- `backend/` — FastAPI service (`app/main.py`, `auth.py`, `routers/claims.py`, `routers/meta.py`, `services/`, `rules/`, `data/`)
- `frontend/client/` — Static browser client (`index.html`, `create.html`, `detail.html`, `styles.css`, `js/api.js`, `js/claims-list.js`, `js/claim-form.js`, `js/claim-detail.js`)
- `supabase/migrations/` — Database migrations, including Day 14 RLS and Auth profile provisioning.
- `tests/` — Automated backend auth tests and authorization evidence matrices.
- `docs/` — Day 14 technical notes and manual RLS test instructions.

## 1. Start the FastAPI Backend

From `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Fill in SUPABASE_URL and SUPABASE_ANON_KEY; set ALLOWED_ORIGIN if needed
python -m uvicorn app.main:app --reload --port 3001
```

## 2. Start the Browser Client

From `frontend/client/`:

```powershell
Copy-Item config.example.js config.js
# Fill in API_BASE_URL, SUPABASE_URL, and the public SUPABASE_ANON_KEY
python -m http.server 5500
```

Open `http://127.0.0.1:5500/index.html` in your browser and choose a sign-in page: `employee-login.html` (sign in, or create an employee account) or `reviewer-login.html` (finance reviewers). Each page keeps the session only when the account's verified role matches that page; otherwise it signs the account out and links to the right page. Supabase email-confirmation settings determine whether a new user must confirm their email before signing in.

## Provision an existing practice account

The database may contain a seeded Priya profile (`11111111-1111-4111-8111-111111111111`), but the repository does not include an Auth user or a default password. New sign-ups receive the `employee` role through migration 0003. Existing practice users may need the separate one-time relinking instructions below.

For a live test:

1. In Supabase **Authentication → Users**, create a practice user with an email you can access and set a password yourself. Complete email confirmation, or confirm the user in the dashboard if available.
2. Copy the new Auth user's UUID.
3. Open `backend/sql/link_practice_priya.sql` in the Supabase SQL Editor. Verify its `confirmed_project_ref`, `new_user_id`, and `new_email` values match the intended project and Auth user.
4. Verify the dashboard URL has the same project reference you entered, then run the script only in that practice project. It checks the typed project-reference confirmation, Auth user/email, and seeded profile before moving the profile's trip/claim ownership to the new Auth UUID in one transaction. It aborts if the seed profile is referenced as a reviewer.
5. Sign in to the local app with the email and password you set.

The SQL script is one-time setup, not an application migration. Do not run it in a different project or more than once.

## 3. Apply the database migrations and run tests

For a new project, apply migrations in numerical order (`0002` before `0003`, then `0004`, then `0005`). The configured Supabase project has both `0003_day14_auth_rls.sql` and `0004_employee_only_claim_writes.sql` applied. Migration `0004` restricts claim inserts and edits to employee profiles. Migration `0005_claim_display_names.sql` adds two read-only functions that return trip, owner and reviewer names for claims the caller can already see; until it is applied, the pages show IDs in place of names. Do not apply `0002_review_claim_rpc.sql` after `0003`: it reinstates the older RPC that trusts a caller-supplied reviewer ID. Migration `0003` also adds the review-history columns if they are missing.

The backend verifies tokens with Supabase Auth and uses each caller's JWT for data queries; it does not need a service-role key.

From the project root (`Travel &Expense Review System/`):

```powershell
python -m unittest discover -s tests -v
```

The test and evidence records under `tests/` and `docs/` include checks that still need to be run against the configured Supabase project with fictional accounts.

## Day 15 role-aware workflow

The browser loads the verified profile from `GET /api/me` and presents separate employee and finance-reviewer workspaces. Employee users can create and edit only their own submitted claims. Finance reviewers can use the review queue and review eligible claims, but cannot create or edit claims.

The review action is available on claim detail only for a `finance_reviewer` viewing another user's `Submitted` claim. The API re-checks role and state, while the Supabase RPC performs the atomic status/history update. Rejected actions leave the claim status and review-history count unchanged.

Day 15 evidence templates are maintained under `docs/`; automated workflow checks are under `tests/`.
