# Reliability, performance and observability checks (Day 18)

Reuses the setup in `../regression` (safe fake Supabase settings, network block, SQLite test database, app wiring).

| Path | Contents |
|---|---|
| `test_reliability.py` | Task 3/4: Idempotency-Key create retries, repeated/stale reviews, one-decision backstop, `/health`, `/ready`, request IDs, structured logs, nothing sensitive logged |
| `observability_demo.py` | prints one success, controlled failures and their log lines |
| `perf/schema_base.sql` | base tables + Supabase stand-ins for the disposable database |
| `perf/day18_perf.py` | builds the 500-claim fixture on a throwaway local PostgreSQL and measures the list queries |
| `perf/retry_db_check.py` | repeated and racing writes on real PostgreSQL after migration 0007 |

## Commands

```powershell
python -m ruff check .
python -m pytest -v
python observability_demo.py
```

Database measurements (Python 3.12, because pgserver has no build for 3.14). They never touch Supabase:

```powershell
cd perf
New-Item -ItemType Directory runs -Force | Out-Null   # output folder, git-ignored
py -3.12 -m venv .venv-perf
.venv-perf\Scripts\pip install pgserver "psycopg[binary]"
.venv-perf\Scripts\python day18_perf.py build      # live indexes + 0002-0005 + 0007
.venv-perf\Scripts\python day18_perf.py measure --label before --out runs\before.txt
.venv-perf\Scripts\python day18_perf.py apply ..\..\..\supabase\migrations\0006_day18_indexes.sql
.venv-perf\Scripts\python day18_perf.py measure --label after --out runs\after.txt
.venv-perf\Scripts\python retry_db_check.py --out runs\retry-db-check.txt
.venv-perf\Scripts\python day18_perf.py stop --delete
```

The measurements recorded on Day 18 are kept with the project's daily evidence, not in this repository.
