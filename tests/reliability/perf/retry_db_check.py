"""Day 18 Task 3 on real PostgreSQL: repeated and racing writes after migration 0007.

Uses the disposable server and fixture from day18_perf.py (`build` already
includes 0007; `apply` 0006 to match the live project). Every case runs as role authenticated with the
caller's JWT subject set, so RLS and column grants apply as in PostgREST.

    .venv-perf\\Scripts\\python retry_db_check.py --out retry-db-check.txt
"""

from __future__ import annotations

import argparse
import threading
import time
import uuid
from pathlib import Path

import psycopg

import day18_perf as perf

KEY = "6f1c2b9e-1d4a-4c8e-9a51-0b7d3e2f4a10"
out: list[str] = []


def say(line: str = "") -> None:
    out.append(line)
    print(line)


def connect(user_id: str) -> psycopg.Connection:
    conn = psycopg.connect(perf.uri())
    perf.as_user(conn, user_id)
    conn.commit()
    return conn


def admin() -> psycopg.Connection:
    return psycopg.connect(perf.uri(), autocommit=True)


def claim_state(claim_id: str) -> tuple[str, int]:
    with admin() as a:
        status = a.execute("select status from claims where id = %s", (claim_id,)).fetchone()[0]
        events = a.execute("select count(*) from claim_reviews where claim_id = %s", (claim_id,)).fetchone()[0]
    return status, events


def review(conn, claim_id: str, decision: str, comment: str | None = None) -> str:
    try:
        row = conn.execute("select public.review_claim(%s, %s, %s)", (claim_id, decision, comment)).fetchone()[0]
        conn.commit()
        return f"ok -> {row['claim']['status']}, review {row['review']['id'][:8]}"
    except psycopg.Error as exc:
        conn.rollback()
        return f"{type(exc).__name__}: {exc.diag.message_primary}"


def insert_claim(conn, employee_id: str, trip_id: str, key: str | None, amount: str = "640.50") -> str:
    try:
        row = conn.execute(
            "insert into claims (trip_id, employee_id, category, amount, expense_date, description,"
            " receipt_path, status, idempotency_key, request_fingerprint)"
            " values (%s, %s, 'Meals', %s, '2026-11-25', 'Retry test dinner', 'receipts/retry.jpg', 'Submitted', %s,"
            " 'fingerprint-of-the-request') returning id",
            (trip_id, employee_id, amount, key),
        ).fetchone()
        conn.commit()
        return f"ok -> claim {str(row[0])[:8]}"
    except psycopg.Error as exc:
        conn.rollback()
        return f"{type(exc).__name__} ({exc.sqlstate}): {exc.diag.message_primary}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    args = parser.parse_args()

    with admin() as a:
        indexes = a.execute(
            "select indexname from pg_indexes where schemaname = 'public' and indexname like 'uq_%' order by 1"
        ).fetchall()
        if len(indexes) < 2:
            raise SystemExit("Migration 0007 is missing: run day18_perf.py build first.")
        reviewer_id = a.execute(
            "select id::text from profiles where role = 'finance_reviewer' order by full_name limit 1").fetchone()[0]
        reviewer_b = a.execute(
            "select id::text from profiles where role = 'finance_reviewer' order by full_name offset 1 limit 1"
        ).fetchone()[0]
        submitted = [r[0] for r in a.execute(
            "select c.id::text from claims c join expense_policies p on p.category = c.category"
            " where c.status = 'Submitted' and c.receipt_path is not null and c.amount <= p.limit_amount"
            " order by c.created_at limit 2").fetchall()]
        decided = a.execute(
            "select id::text from claims where status = 'Approved' order by created_at limit 1").fetchone()[0]
        emp_a, trip_a = a.execute(
            "select employee_id::text, id::text from trips order by name limit 1").fetchone()
        emp_b, trip_b = a.execute(
            "select employee_id::text, id::text from trips where employee_id <> %s order by name limit 1",
            (emp_a,)).fetchone()

    say("DAY 18 RETRY CHECK ON POSTGRESQL (disposable server, live indexes, migrations 0002-0005, 0007, 0006)")
    say(f"Unique guards present: {', '.join(r[0] for r in indexes)}")

    # 1. Repeat the same approval.
    claim = submitted[0]
    say("\n1. Repeat identical approval (same reviewer, same claim)")
    say(f"   initial: {claim_state(claim)}")
    with connect(reviewer_id) as conn:
        say(f"   first : {review(conn, claim, 'Approved')}")
        say(f"   second: {review(conn, claim, 'Approved')}")
    say(f"   final (status, events): {claim_state(claim)}")

    # 2. Two reviewers race for the same claim: the row lock makes the second wait, then it sees the new status.
    claim = submitted[1]
    say("\n2. Two requests at the same time (simulated retry racing the first request)")
    say(f"   initial: {claim_state(claim)}")
    first = connect(reviewer_id)
    first.execute("select public.review_claim(%s, 'Approved', null)", (claim,))  # holds the row lock, not committed
    result: dict[str, str] = {}

    def second_request():
        with connect(reviewer_b) as conn:
            started = time.perf_counter()
            result["second"] = review(conn, claim, "Rejected", "Duplicate decision")
            result["waited_ms"] = f"{(time.perf_counter() - started) * 1000:.0f}"

    thread = threading.Thread(target=second_request)
    thread.start()
    time.sleep(0.5)
    first.commit()
    first.close()
    thread.join()
    say("   first : ok -> Approved (committed after 0.5 s while the second request waited)")
    say(f"   second: {result['second']} (waited {result['waited_ms']} ms for the row lock)")
    say(f"   final (status, events): {claim_state(claim)}")

    # 3. Stale decision on an already decided claim.
    say("\n3. Stale expected state (reject a claim that is already Approved)")
    say(f"   initial: {claim_state(decided)}")
    with connect(reviewer_id) as conn:
        say(f"   request: {review(conn, decided, 'Rejected', 'Too late')}")
    say(f"   final (status, events): {claim_state(decided)}")

    # 4. Database backstop: a writer that bypasses the RPC.
    say("\n4. Second decision row written directly (bypassing the RPC, as superuser)")
    with admin() as a:
        try:
            a.execute(
                "insert into claim_reviews (claim_id, reviewer_id, decision, comment, previous_status, new_status,"
                " action) values (%s, %s, 'Approved', null, 'Submitted', 'Approved', 'approved')",
                (decided, reviewer_id))
            say("   UNEXPECTED: insert succeeded")
        except psycopg.errors.UniqueViolation as exc:
            say(f"   UniqueViolation ({exc.sqlstate}): {exc.diag.message_primary}")
    say(f"   final (status, events): {claim_state(decided)}")

    # 5. Create claim twice with the same Idempotency-Key.
    say("\n5. Insert the same claim twice with one Idempotency-Key (employee session, RLS on)")
    with admin() as a:
        before = a.execute("select count(*) from claims").fetchone()[0]
    with connect(emp_a) as conn:
        say(f"   first : {insert_claim(conn, emp_a, trip_a, KEY)}")
        say(f"   second: {insert_claim(conn, emp_a, trip_a, KEY)}")
    with connect(emp_b) as conn:
        say(f"   other employee, same key: {insert_claim(conn, emp_b, trip_b, KEY)}")
    with admin() as a:
        after = a.execute("select count(*) from claims").fetchone()[0]
        with_key = a.execute(
            "select employee_id = %s, count(*) from claims where idempotency_key = %s group by 1 order by 1",
            (emp_a, KEY)).fetchall()
    say(f"   claims before {before}, after {after}; rows per employee for the key: "
        + ", ".join(f"{'employee A' if mine else 'employee B'} {n}" for mine, n in with_key))

    # 6. The key cannot be changed afterwards.
    say("\n6. Employee tries to change the stored key later")
    with connect(emp_a) as conn:
        try:
            conn.execute("update claims set idempotency_key = %s where idempotency_key = %s",
                         (str(uuid.uuid4()), KEY))
            conn.commit()
            say("   UNEXPECTED: update succeeded")
        except psycopg.errors.InsufficientPrivilege as exc:
            conn.rollback()
            say(f"   InsufficientPrivilege ({exc.sqlstate}): {exc.diag.message_primary}")

    if args.out:
        Path(args.out).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
