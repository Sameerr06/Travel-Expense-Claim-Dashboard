# Travel & Expense Review System (Project 09)

Full-stack application connecting the browser client (`frontend/client/`) to the FastAPI backend (`backend/`) and Supabase PostgreSQL.

## Folder Structure

- `backend/` — FastAPI service (`app/main.py`, `auth.py`, `routers/claims.py`, `routers/meta.py`, `services/`, `rules/`, `data/`)
- `frontend/client/` — Static browser client (`index.html`, `create.html`, `detail.html`, `styles.css`, `js/api.js`, `js/claims-list.js`, `js/claim-form.js`, `js/claim-detail.js`)
- `tests/` — Automated integration tests (`tests/test_claims.py`)
- `docs/evidence/` — Day 10 verification evidence (`screen-states.md`, `write-integration.md`, `week2-checkpoint.md`)

## 1. Start the FastAPI Backend

From `backend/`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Fill in SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_JWT_SECRET, ALLOWED_ORIGIN=http://127.0.0.1:5500, API_PORT=3001
python -m uvicorn app.main:app --reload --port 3001
```

## 2. Start the Browser Client

From `frontend/client/`:

```powershell
Copy-Item config.example.js config.js
# Fill in API_BASE_URL ("http://127.0.0.1:3001"), SUPABASE_URL, and SUPABASE_ANON_KEY
python -m http.server 5500
```

Open `http://127.0.0.1:5500/index.html` in your browser and sign in with a practice account (e.g., `priya@example.com`).

## Provision the seeded practice account

The database contains a seeded Priya profile (`11111111-1111-4111-8111-111111111111`), but the repository does not include an Auth user or a default password. Backend tests mock this identity; they do not provision it.

For a live test:

1. In Supabase **Authentication → Users**, create a practice user with an email you can access and set a password yourself. Complete email confirmation, or confirm the user in the dashboard if available.
2. Copy the new Auth user's UUID.
3. Open `backend/sql/link_practice_priya.sql` in the Supabase SQL Editor. Verify its `confirmed_project_ref`, `new_user_id`, and `new_email` values match the intended project and Auth user.
4. Verify the dashboard URL has the same project reference you entered, then run the script only in that practice project. It checks the typed project-reference confirmation, Auth user/email, and seeded profile before moving the profile's trip/claim ownership to the new Auth UUID in one transaction. It aborts if the seed profile is referenced as a reviewer.
5. Sign in to the local app with the email and password you set.

The SQL script is one-time setup, not an application migration. Do not run it in a different project or more than once.

## 3. Run Automated Tests

From the project root (`Travel &Expense Review System/`):

```powershell
python -m unittest discover -s tests -v
```
