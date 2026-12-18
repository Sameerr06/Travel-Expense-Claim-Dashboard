"""Day 19 Task 1 release check: apply supabase/migrations 0001-0007 to an EMPTY
throwaway PostgreSQL (pgserver), then the
production demo-data script and the schema check, and exercise RLS allow/deny.
Never touches Supabase. Needs Python 3.12 with pgserver and psycopg[binary]
(see README). Usage: python release_check.py <app_root> <pgdata_dir>
"""
import sys
import uuid
from pathlib import Path

import pgserver
import psycopg

app = Path(sys.argv[1])
pgdata = Path(sys.argv[2])
srv = pgserver.get_server(pgdata, cleanup_mode="stop")
with psycopg.connect(srv.get_uri("postgres"), autocommit=True) as admin:
    admin.execute("drop database if exists release_check")
    admin.execute("create database release_check")
URI = srv.get_uri("release_check")

STANDINS = """
create role anon nologin; create role authenticated nologin;
create role service_role nologin bypassrls;
create schema auth;
create table auth.users (id uuid primary key, email text, raw_user_meta_data jsonb);
create or replace function auth.uid() returns uuid language sql stable as $$
  select nullif(coalesce(current_setting('request.jwt.claim.sub', true),
    (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')), '')::uuid $$;
grant usage on schema auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
grant usage on schema public to anon, authenticated, service_role;
-- Supabase's default privileges: new public tables/functions are granted to the API roles.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
"""


def run(conn, sql):
    with conn.transaction():
        conn.execute(sql)


with psycopg.connect(URI, autocommit=True) as conn:
    conn.execute(STANDINS)
    for f in sorted((app / "supabase" / "migrations").glob("*.sql")):
        run(conn, f.read_text(encoding="utf-8"))
        print("applied", f.name)

    demo = (app / "supabase" / "production" / "demo-data.sql").read_text(encoding="utf-8")
    emp, rev, other = (str(uuid.uuid4()) for _ in range(3))

    def expect_error(label, sql):
        try:
            run(conn, sql)
            print("UNEXPECTED SUCCESS:", label)
        except psycopg.Error as e:
            print("refused as expected:", label, "->", str(e).splitlines()[0])

    ref = "rtkmrahczkhjphmkfsbx'"  # the one Supabase project (dev and production, mentor decision 2026-12-18)
    expect_error("no users yet", demo.replace("REPLACE_WITH_PRODUCTION_PROJECT_REF'", ref, 1))
    run(conn, f"""insert into auth.users values
      ('{emp}', 'demo.employee@example.com', '{{"full_name":"Demo Employee"}}'),
      ('{rev}', 'demo.reviewer@example.com', '{{"full_name":"Demo Reviewer"}}'),
      ('{other}', 'demo.other@example.com', '{{"full_name":"Demo Other"}}')""")
    expect_error("placeholder ref", demo)
    expect_error("other project ref", demo.replace("REPLACE_WITH_PRODUCTION_PROJECT_REF'", "xkvgiyjrqvrvwgrlxeyl'", 1))
    conn.add_notice_handler(lambda d: print("NOTICE:", d.message_primary))
    run(conn, demo.replace("REPLACE_WITH_PRODUCTION_PROJECT_REF'", ref, 1))
    run(conn, demo.replace("REPLACE_WITH_PRODUCTION_PROJECT_REF'", ref, 1))  # rerun: no duplicates
    print("profiles:", conn.execute("select full_name, role from profiles order by full_name").fetchall())
    print("trips:", conn.execute("select count(*) from trips").fetchone()[0],
          "policies:", conn.execute("select count(*) from expense_policies").fetchone()[0])
    trip = conn.execute("select id from trips").fetchone()[0]

    def as_user(uid, sql, params=None):
        with conn.transaction():
            conn.execute("set local role authenticated")
            conn.execute("select set_config('request.jwt.claim.sub', %s, true)", (uid,))
            return conn.execute(sql, params).fetchall()

    def deny(label, uid, sql, params=None):
        try:
            rows = as_user(uid, sql, params)
            print(("DENIED (0 rows): " if not rows else "UNEXPECTED ALLOW: ") + label, rows[:1])
        except psycopg.Error as e:
            print("denied as expected:", label, "->", str(e).splitlines()[0])

    claim = as_user(emp, """insert into claims (trip_id, employee_id, category, amount, expense_date,
        description, receipt_path, status) values (%s, %s, 'Meals', 900, '2026-12-16',
        'Demo lunch (fictional)', 'receipts/demo.jpg', 'Submitted') returning id""", (trip, emp))[0][0]
    print("employee created claim", claim)
    deny("reviewer inserts a claim", rev, """insert into claims (trip_id, employee_id, category, amount,
        expense_date, description, status) values (%s, %s, 'Meals', 10, '2026-12-16', 'x', 'Submitted')
        returning id""", (trip, rev))
    deny("other employee reads the claim", other, "select id from claims where id = %s", (claim,))
    deny("employee reviews own claim", emp, "select review_claim(%s, 'Approved', null)", (claim,))
    try:
        with conn.transaction():
            conn.execute("set local role anon")
            conn.execute("select review_claim(%s, 'Approved', null)", (claim,))
        print("UNEXPECTED ALLOW: anon review_claim")
    except psycopg.Error as e:
        print("denied as expected: anon review_claim ->", str(e).splitlines()[0])
    print("status after denials:", conn.execute("select status from claims where id=%s", (claim,)).fetchone()[0],
          "reviews:", conn.execute("select count(*) from claim_reviews").fetchone()[0])
    res = as_user(rev, "select review_claim(%s, 'Approved', 'Within policy (demo)')", (claim,))
    print("reviewer approved ->", res[0][0]["claim"]["status"])
    deny("second decision on same claim", rev, "select review_claim(%s, 'Rejected', 'again')", (claim,))
    print("final:", conn.execute("select status from claims where id=%s", (claim,)).fetchone()[0],
          "reviews:", conn.execute("select count(*) from claim_reviews").fetchone()[0])

    fp = conn.execute((app / "supabase" / "production" / "schema-check.sql").read_text(encoding="utf-8")).fetchall()
    out = Path(sys.argv[2]).parent / "fresh-schema-fingerprint.csv"
    out.write_text("kind,object,detail\n" + "\n".join(
        ",".join('"' + str(v).replace('"', '""') + '"' for v in r) for r in fp) + "\n", encoding="utf-8")
    print("fingerprint rows:", len(fp), "->", out)
    for r in fp:
        if r[0] in ("table", "function", "trigger", "table_grant", "column_grant"):
            print("  ", r)
