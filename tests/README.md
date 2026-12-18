# Tests

Automated tests for the Travel & Expense Review System. They test the code in this repository and need **no Supabase project, no keys and no network**:
- the API and browser suites use a throwaway SQLite database with fictional fixtures;
- a fixed fictional token stands in for a verified Supabase session.

Only `release/prod_smoke.py` talks to the deployed application.

| Folder | What it covers | Written |
|---|---|---|
| `regression/` | Domain rules (`unit/`), API contract and stored effects (`integration/`), the employee-submits / reviewer-approves journey in a real browser (`browser/`), an opt-in live Supabase suite (`live/`, skipped unless configured). `support/` holds the shared fixtures, SQLite database, app wiring and local servers | Day 16 |
| `accessibility_security/` | Keyboard use, announcements and focus; no horizontal overflow at 360/768/1280 px; CORS, error format, hidden actions called directly, URL tampering | Day 17 |
| `reliability/` | Safe retries (Idempotency-Key), one decision per claim, `/health` and `/ready`, request IDs and structured logs. `perf/` has the query benchmark and retry check on a throwaway PostgreSQL | Day 18 |
| `release/` | `release_check.py` (migrations, demo data, RLS and `review_claim()` on a throwaway PostgreSQL), `prod_smoke.py` (production smoke test), `trace_request.py` (the request trace in `docs/architecture.md`) | Days 19–20 |

The suites in `accessibility_security/` and `reliability/` load their setup from `regression/`.

## Setup

From the repository root, with Python 3.12 or later:

```powershell
pip install -r backend\requirements.lock.txt -r tests\requirements-test.txt
```

The browser tests use Microsoft Edge on Windows. Anywhere else, run `python -m playwright install chromium` and set `$env:PLAYWRIGHT_CHANNEL = ""`.

## Run everything

```powershell
.\tests\run-tests.ps1
```

This runs, stopping at the first failure:
1. ruff on the tests and the backend;
2. the unit, integration, browser and live suites;
3. the accessibility and security suite;
4. the reliability suite.

Add `-SkipBrowser` to leave out the browser tests.

Expected result: **202 passed, 1 skipped** (the live suite). The run also shows one `StarletteDeprecationWarning` from the test client.

GitHub Actions runs the same checks on every push and pull request (`.github/workflows/regression-tests.yml`).

## Run one suite

```powershell
cd tests\regression
python -m pytest unit -q
```

```powershell
cd tests\accessibility_security
python -m pytest -q
```

The tests use this repository by default. To test another checkout, set `$env:TRAVEL_APP_ROOT` to its root folder first.

Never put Supabase keys, passwords or tokens in this folder.
