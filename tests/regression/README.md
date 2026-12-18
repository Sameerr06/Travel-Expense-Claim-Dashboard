# Regression tests (Day 16)

The core regression tests. The other test folders load the setup from here (`conftest.py`, `support/`).

| Path | Contents |
|---|---|
| `unit/` | Domain rule tests (no database, no network) |
| `integration/` | API contract and stored-effect tests on a fresh SQLite test database |
| `live/` | The same contract against a dedicated test Supabase project (opt-in; skipped unless configured, see the test file) |
| `browser/` | Playwright journey: an employee submits a claim, a reviewer approves it |
| `support/` | Fictional fixtures, SQLite test database, app wiring, local servers |
| `conftest.py`, `pytest.ini`, `ruff.toml` | Test setup and lint settings |

Before the backend is imported, `conftest.py` replaces the Supabase settings with values that cannot reach any project. It also blocks every outbound connection except to this machine.

## Commands

From this folder, after the setup in `../README.md`:

```powershell
python -m ruff check . ..\..\backend
python -m pytest unit -v
python -m pytest integration -v
python -m pytest browser -v
python -m pytest live -v -rs
```

No secrets are needed for the required suites. Never put Supabase keys, passwords or tokens in this folder.
