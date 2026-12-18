# Release checks (Days 19–20)

| File | What it does | Touches Supabase? |
|---|---|---|
| `release_check.py` | Builds an empty throwaway PostgreSQL. It applies `supabase/migrations` 0001–0007 in order, then runs `supabase/production/demo-data.sql` (including its refusals for the placeholder ref, any other project's ref and missing users). It checks RLS and the review RPC (allowed and denied cases) and writes the schema fingerprint. It prints the results and writes the fingerprint CSV next to the data folder. | No |
| `trace_request.py` | Follows one claim through the real API (create, a denied review, approval, reread) on the regression suite's SQLite harness, printing the request IDs and stored rows. Used for `docs/architecture.md` | No |
| `prod_smoke.py` | Production smoke test across Render, Vercel and Supabase: health, readiness, 401 without a session, CORS (allowed and refused origin), browser config (public key only, production URLs), direct detail URL, both demo sign-ins with their roles, create + idempotent retry + read back, three denied actions with no-change checks (one bypasses the API and goes straight to the database), reviewer approval, second decision refused, final persisted state. | Yes: production only, one fictional claim + one review per run, nothing deleted |

## Commands

Release check (Python 3.12, because pgserver has no build for 3.14):

```powershell
py -3.12 -m venv .venv-release
.venv-release\Scripts\pip install pgserver "psycopg[binary]"
.venv-release\Scripts\python release_check.py ..\.. "$env:TEMP\release-pgdata"
```

Production smoke test, from your own terminal (the tool sandbox cannot reach Supabase). It asks for the two demo passwords at a hidden prompt and never prints or saves them. It reads the public key from the deployed `config.js`:

```powershell
pip install httpx
python prod_smoke.py --api https://<service>.onrender.com --frontend https://<project>.vercel.app --supabase-url https://rtkmrahczkhjphmkfsbx.supabase.co --out smoke-run.md
```

It exits 0 only when every case passes. The report ends with two read-only SQL queries; run them in the production SQL Editor to see the persisted claim and its review row.

Before the first real run, the script was rehearsed against a local stand-in stack: the real FastAPI app on the Day 16 SQLite harness, a fake Supabase Auth/REST, and the real `build.mjs` output. 22 of 23 cases passed. The one failure was "Site loads over HTTPS", as expected, because the stand-in served plain http.
