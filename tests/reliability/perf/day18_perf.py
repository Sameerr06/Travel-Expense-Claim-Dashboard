"""Day 18 query benchmark on a disposable local PostgreSQL.

Never point this at Supabase or any shared database: it starts its own throwaway
PostgreSQL (the pgserver package) in a temporary folder, with no password, and
listens on 127.0.0.1 only.

Commands (Python 3.12; pgserver has no build for 3.14):

    py -3.12 -m venv .venv-perf
    .venv-perf\\Scripts\\pip install pgserver "psycopg[binary]"
    $env:TRAVEL_APP_ROOT = "<Project-Implementation checkout>"
    .venv-perf\\Scripts\\python day18_perf.py build     (live indexes + 0002-0005 + 0007)
    .venv-perf\\Scripts\\python day18_perf.py measure --label before --out before.txt
    .venv-perf\\Scripts\\python day18_perf.py apply <app>\\supabase\\migrations\\0006_day18_indexes.sql
    .venv-perf\\Scripts\\python day18_perf.py measure --label after --out after.txt
    .venv-perf\\Scripts\\python day18_perf.py stop --delete

`build` drops and recreates the database, so every run starts from the same
500-claim fixture (random seed 18).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import statistics
import tempfile
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pgserver
import psycopg
from psycopg import sql

HERE = Path(__file__).resolve().parent
PGDATA = Path(os.environ.get("DAY18_PGDATA", Path(tempfile.gettempdir()) / "day18-disposable-pg"))
DB_NAME = "day18_perf"
SEED = 18
CLAIM_COUNT = 500
EMPLOYEE_COUNT = 20
TRIPS_PER_EMPLOYEE = 3
APP_MIGRATIONS = [
    "0002_review_claim_rpc.sql",
    "0003_day14_auth_rls.sql",
    "0004_employee_only_claim_writes.sql",
    "0005_claim_display_names.sql",
    "0007_day18_retry_safety.sql",  # applied in the live project before 0006
]
POLICIES = {"Lodging": 4000, "Meals": 1500, "Travel": 5000, "Supplies": 2000, "Training": 8000}
WARMUP_RUNS = 3
EXPLAIN_RUNS = 9
TIMED_RUNS = 50


def server() -> pgserver.PostgresServer:
    PGDATA.mkdir(parents=True, exist_ok=True)
    return pgserver.get_server(PGDATA, cleanup_mode=None)


def uri(db: str = DB_NAME) -> str:
    return server().get_uri(db)


def _uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def app_root() -> Path:
    raw = os.environ.get("TRAVEL_APP_ROOT", "").strip()
    return Path(raw).resolve() if raw else HERE.parents[2]  # tests/reliability/perf -> repo root


def migrations_dir() -> Path:
    return app_root() / "supabase" / "migrations"


# --------------------------------------------------------------------------- fixture


def fixture(rng: random.Random) -> dict[str, list[dict]]:
    """500 fictional claims with a fixed, repeatable spread of owners and states."""
    reviewers = [
        {"id": _uuid(rng), "full_name": f"Test Reviewer {c}", "email": f"reviewer.{c.lower()}@example.test",
         "role": "finance_reviewer"}
        for c in "AB"
    ]
    employees = [
        {"id": _uuid(rng), "full_name": f"Test Employee {i:02d}", "email": f"employee{i:02d}@example.test",
         "role": "employee"}
        for i in range(1, EMPLOYEE_COUNT + 1)
    ]
    trips = []
    for e_index, emp in enumerate(employees):
        for t in range(TRIPS_PER_EMPLOYEE):
            start = date(2026, 5, 1) + timedelta(days=e_index * 7 + t * 45)
            trips.append({"id": _uuid(rng), "employee_id": emp["id"], "name": f"Test Trip {e_index + 1:02d}-{t + 1}",
                          "start_date": start, "end_date": start + timedelta(days=rng.randint(1, 5))})
    trips_by_owner: dict[str, list[dict]] = {}
    for trip in trips:
        trips_by_owner.setdefault(trip["employee_id"], []).append(trip)

    # A few heavy claimants, like a real team: weights 6,5,4,3,3,2,... then 1.
    weights = [6, 5, 4, 3, 3, 2, 2, 2, 2, 2] + [1] * (EMPLOYEE_COUNT - 10)
    base = datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)
    claims, reviews = [], []
    for k in range(CLAIM_COUNT):
        owner = rng.choices(employees, weights=weights)[0]
        trip = rng.choice(trips_by_owner[owner["id"]])
        category = rng.choice(sorted(POLICIES))
        created = base + timedelta(hours=7 * k, minutes=rng.randint(0, 300))
        roll = rng.random()
        status = "Submitted" if roll < 0.5 else ("Approved" if roll < 0.8 else "Rejected")
        limit = POLICIES[category]
        amount = round(rng.uniform(50, limit * (1.0 if status == "Approved" else 1.2)), 2)
        has_receipt = status == "Approved" or rng.random() < 0.85
        claims.append({
            "id": _uuid(rng), "trip_id": trip["id"], "employee_id": owner["id"], "category": category,
            "amount": amount, "expense_date": (created - timedelta(days=rng.randint(0, 10))).date(),
            "description": f"Fictional {category.lower()} expense #{k + 1:03d}",
            "receipt_path": f"receipts/test-{k + 1:03d}.pdf" if has_receipt else None,
            "status": status, "created_at": created, "updated_at": created,
        })
        if status != "Submitted":
            decided = created + timedelta(days=rng.randint(1, 3))
            claims[-1]["updated_at"] = decided
            reviews.append({
                "id": _uuid(rng), "claim_id": claims[-1]["id"], "reviewer_id": rng.choice(reviewers)["id"],
                "decision": status, "comment": "Within policy" if status == "Approved" else "Missing detail",
                "previous_status": "Submitted", "new_status": status, "action": status.lower(),
                "created_at": decided,
            })
    return {"profiles": reviewers + employees, "trips": trips, "claims": claims, "reviews": reviews}


def _insert(cur, table: str, rows: list[dict]) -> None:
    cols = list(rows[0])
    stmt = sql.SQL("insert into {} ({}) values ({})").format(
        sql.Identifier("public", table),
        sql.SQL(", ").join(map(sql.Identifier, cols)),
        sql.SQL(", ").join(sql.Placeholder() * len(cols)),
    )
    cur.executemany(stmt, [tuple(r[c] for c in cols) for r in rows])


def cmd_build(_args) -> None:
    srv = server()
    with psycopg.connect(srv.get_uri("postgres"), autocommit=True) as admin:
        admin.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(DB_NAME)))
        admin.execute(sql.SQL("create database {}").format(sql.Identifier(DB_NAME)))

    data = fixture(random.Random(SEED))
    with psycopg.connect(uri()) as conn, conn.cursor() as cur:
        cur.execute((HERE / "schema_base.sql").read_text(encoding="utf-8"))
        for name in APP_MIGRATIONS:
            cur.execute((migrations_dir() / name).read_text(encoding="utf-8"))
        _insert(cur, "profiles", data["profiles"])
        _insert(cur, "trips", data["trips"])
        _insert(cur, "expense_policies", [{"category": c, "limit_amount": v} for c, v in POLICIES.items()])
        _insert(cur, "claims", data["claims"])
        _insert(cur, "claim_reviews", data["reviews"])
    with psycopg.connect(uri(), autocommit=True) as conn:
        conn.execute("analyze")
        print(describe_dataset(conn))


def cmd_apply(args) -> None:
    path = Path(args.file).resolve()
    with psycopg.connect(uri()) as conn:
        conn.execute(path.read_text(encoding="utf-8"))
    with psycopg.connect(uri(), autocommit=True) as conn:
        conn.execute("analyze")
    print(f"Applied {path.name} and ran ANALYZE.")


def cmd_stop(args) -> None:
    srv = server()
    srv.cleanup()
    print(f"Stopped the disposable server ({PGDATA}).")
    if args.delete:
        import shutil

        shutil.rmtree(PGDATA, ignore_errors=True)
        print("Deleted its data folder.")


# --------------------------------------------------------------------------- measuring


def describe_dataset(conn) -> str:
    counts = {t: conn.execute(sql.SQL("select count(*) from {}").format(sql.Identifier("public", t))).fetchone()[0]
              for t in ("profiles", "trips", "expense_policies", "claims", "claim_reviews")}
    by_status = conn.execute("select status, count(*) from claims group by status order by status").fetchall()
    roles = conn.execute("select role, count(*) from profiles group by role order by role").fetchall()
    indexes = conn.execute(
        "select tablename, indexname from pg_indexes where schemaname = 'public' order by tablename, indexname"
    ).fetchall()
    pages = conn.execute("select relpages from pg_class where oid = 'public.claims'::regclass").fetchone()[0]
    lines = [f"  {t}: {n} rows" for t, n in counts.items()]
    lines.append("  claims by status: " + ", ".join(f"{s} {n}" for s, n in by_status))
    lines.append("  profiles by role: " + ", ".join(f"{r} {n}" for r, n in roles))
    lines.append(f"  claims table size: {pages} pages of 8 kB")
    lines.append("  indexes: " + ", ".join(f"{t}.{i}" for t, i in indexes))
    return "\n".join(lines)


def heaviest_employee(conn) -> tuple[str, str, int]:
    return conn.execute(
        "select p.id::text, p.full_name, count(*) from claims c join profiles p on p.id = c.employee_id"
        " group by p.id, p.full_name order by count(*) desc, p.full_name limit 1"
    ).fetchone()


def reviewer(conn) -> tuple[str, str]:
    return conn.execute(
        "select id::text, full_name from profiles where role = 'finance_reviewer' order by full_name limit 1"
    ).fetchone()


def as_user(conn, user_id: str) -> None:
    """Act like PostgREST for a signed-in user: role authenticated, RLS on, JWT sub set."""
    conn.execute("set role authenticated")
    conn.execute("select set_config('request.jwt.claims', %s, false)",
                 ('{"sub": "%s", "role": "authenticated"}' % user_id,))


def queries(employee_id: str) -> dict[str, dict]:
    owner = sql.Literal(employee_id)
    return {
        "employee_list": {
            "who": "employee",
            "page": sql.SQL(
                "select * from public.claims where employee_id = {}"
                " order by created_at desc, id desc limit 10 offset 0").format(owner),
            "count": sql.SQL("select count(*) from public.claims where employee_id = {}").format(owner),
            "all_ids": sql.SQL(
                "select id from public.claims where employee_id = {} order by created_at desc, id desc").format(owner),
        },
        "reviewer_queue": {
            "who": "reviewer",
            "page": sql.SQL(
                "select * from public.claims where status = 'Submitted'"
                " order by created_at desc, id desc limit 10 offset 0"),
            "count": sql.SQL("select count(*) from public.claims where status = 'Submitted'"),
            "all_ids": sql.SQL(
                "select id from public.claims where status = 'Submitted' order by created_at desc, id desc"),
        },
    }


def explain(conn, stmt) -> tuple[str, float, float]:
    rows = conn.execute(sql.SQL("explain (analyze, buffers, costs, timing) ") + stmt).fetchall()
    text = "\n".join(r[0] for r in rows)
    planning = float(next(ln for ln in text.splitlines() if "Planning Time" in ln).split(":")[1].split()[0])
    execution = float(next(ln for ln in text.splitlines() if "Execution Time" in ln).split(":")[1].split()[0])
    return text, planning, execution


def measure_one(conn, q: dict) -> dict:
    for _ in range(WARMUP_RUNS):
        conn.execute(q["page"]).fetchall()
        conn.execute(q["count"]).fetchall()
    out = {}
    for part in ("page", "count"):
        runs = [explain(conn, q[part]) for _ in range(EXPLAIN_RUNS)]
        median_exec = statistics.median(r[2] for r in runs)
        plan = min(runs, key=lambda r: abs(r[2] - median_exec))[0]
        wall = []
        for _ in range(TIMED_RUNS):
            t0 = time.perf_counter()
            conn.execute(q[part]).fetchall()
            wall.append((time.perf_counter() - t0) * 1000)
        out[part] = {
            "plan": plan,
            "planning_median": statistics.median(r[1] for r in runs),
            "exec_median": median_exec,
            "exec_min": min(r[2] for r in runs),
            "exec_max": max(r[2] for r in runs),
            "wall_median": statistics.median(wall),
            "wall_p95": sorted(wall)[int(len(wall) * 0.95) - 1],
        }
    page_ids = [str(r[0]) for r in conn.execute(q["page"]).fetchall()]
    total = conn.execute(q["count"]).fetchone()[0]
    all_ids = [str(r[0]) for r in conn.execute(q["all_ids"]).fetchall()]
    out["page_ids"] = page_ids
    out["total"] = total
    out["all_ids_sha256"] = hashlib.sha256("\n".join(all_ids).encode()).hexdigest()
    out["all_ids_count"] = len(all_ids)
    return out


def cmd_measure(args) -> None:
    with psycopg.connect(uri(), autocommit=True) as conn:
        version = conn.execute("select version()").fetchone()[0]
        dataset = describe_dataset(conn)
        emp_id, emp_name, emp_claims = heaviest_employee(conn)
        rev_id, rev_name = reviewer(conn)
        qs = queries(emp_id)
        results = {}
        for name, q in qs.items():
            as_user(conn, emp_id if q["who"] == "employee" else rev_id)
            results[name] = measure_one(conn, q)
            conn.execute("reset role")

    lines = [
        f"DAY 18 MEASUREMENT ({args.label.upper()}) - generated {datetime.now().isoformat(timespec='seconds')}",
        f"Database: {version}",
        f"Database name: {DB_NAME} on a disposable local server ({PGDATA})",
        "Dataset:",
        dataset,
        f"Employee measured: {emp_name} ({emp_id}), {emp_claims} claims (the heaviest claimant)",
        f"Reviewer measured: {rev_name} ({rev_id})",
        f"Method: {WARMUP_RUNS} warm-up runs, then EXPLAIN (ANALYZE, BUFFERS) {EXPLAIN_RUNS} times "
        f"(median shown, plan of the median run kept) and {TIMED_RUNS} plain client-timed runs. "
        "Session runs as role authenticated with request.jwt.claims set, so RLS applies as in PostgREST.",
    ]
    for name, r in results.items():
        q = qs[name]
        lines += ["", "=" * 78, f"QUERY: {name}", "=" * 78]
        for part in ("page", "count"):
            p = r[part]
            lines += [
                "",
                f"-- {part} SQL:",
                q[part].as_string(None) + ";",
                f"-- planning median {p['planning_median']:.3f} ms | execution median {p['exec_median']:.3f} ms "
                f"(min {p['exec_min']:.3f}, max {p['exec_max']:.3f}) | client wall median {p['wall_median']:.3f} ms, "
                f"p95 {p['wall_p95']:.3f} ms",
                p["plan"],
            ]
        lines += [
            "",
            f"Returned page IDs ({len(r['page_ids'])}): " + ", ".join(r["page_ids"]),
            f"Exact count: {r['total']}",
            f"Full ordered ID list: {r['all_ids_count']} IDs, sha256 {r['all_ids_sha256']}",
        ]
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    m = sub.add_parser("measure")
    m.add_argument("--label", required=True)
    m.add_argument("--out")
    a = sub.add_parser("apply")
    a.add_argument("file")
    s = sub.add_parser("stop")
    s.add_argument("--delete", action="store_true")
    args = parser.parse_args()
    {"build": cmd_build, "measure": cmd_measure, "apply": cmd_apply, "stop": cmd_stop}[args.cmd](args)


if __name__ == "__main__":
    main()
