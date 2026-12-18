"""Day 19 production smoke test for the Travel & Expense Review System.

Runs the deployed stack end to end with the two fictional demo accounts:

  1. Render API: /health, /ready, and an unauthenticated request is refused.
  2. CORS: the Vercel origin is allowed, any other origin is not.
  3. Vercel site: pages load over HTTPS, a direct detail URL loads, and the
     served config.js points at the production API and holds no secret key.
  4. Sign-in for both demo accounts, with the role checked through /api/me.
  5. Main journey: the demo employee creates one fictional claim (with an
     Idempotency-Key, sent twice: no duplicate) and reads it back.
  6. Denied actions, each followed by a check that nothing changed:
       - the employee tries to approve their own claim (API, 403)
       - the reviewer tries to edit the claim (API, 403)
       - the employee bypasses the API and sets status = Approved directly
         through the Supabase REST API (database grants/RLS refuse it)
  7. Permitted action: the reviewer approves the claim; a second decision is refused (409).

Production-safe: it writes exactly one fictional claim and one review per run,
deletes nothing, and never prints or stores passwords or tokens. Passwords are
typed at a hidden prompt. Nothing here needs the service-role key.

    python prod_smoke.py --api https://<service>.onrender.com \
        --frontend https://<project>.vercel.app \
        --supabase-url https://<production-ref>.supabase.co --out smoke-run.md
    (the public anon/publishable key is read from the frontend's config.js)
"""

import argparse
import getpass
import json
import sys
import uuid
from datetime import date, datetime, timezone

import httpx

EMPLOYEE_EMAIL = "demo.employee@example.com"
REVIEWER_EMAIL = "demo.reviewer@example.com"
TIMEOUT = httpx.Timeout(60.0)  # a free Render instance can take ~1 minute to wake up

results: list[tuple[str, str, str, bool]] = []


def record(case: str, expected: str, actual: str, ok: bool) -> bool:
    results.append((case, expected, actual, ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {case}: {actual}")
    return ok


def short(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"{response.status_code}"
    if isinstance(body, dict) and "error" in body and isinstance(body["error"], dict):
        return f"{response.status_code} {body['error'].get('code')}"
    return f"{response.status_code}"


def parse_config_js(text: str) -> dict:
    start, end = text.index("{"), text.rindex("}") + 1
    return json.loads(text[start:end])


def key_kind(key: str) -> str:
    if key.startswith("sb_secret_"):
        return "secret"
    if key.startswith("sb_publishable_"):
        return "publishable"
    parts = key.split(".")
    if len(parts) == 3:
        import base64

        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        try:
            return json.loads(base64.urlsafe_b64decode(payload)).get("role", "unknown")
        except ValueError:
            return "unknown"
    return "unknown"


def sign_in(client: httpx.Client, supabase_url: str, anon_key: str, email: str) -> str:
    password = getpass.getpass(f"Password for {email} (hidden): ")
    r = client.post(
        f"{supabase_url}/auth/v1/token?grant_type=password",
        headers={"apikey": anon_key},
        json={"email": email, "password": password},
    )
    del password
    if r.status_code != 200:
        record(f"Sign in {email}", "200 with a session", f"{r.status_code}", False)
        sys.exit("Sign-in failed; stopping.")
    return r.json()["access_token"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", required=True, help="Render API origin")
    ap.add_argument("--frontend", required=True, help="Vercel site origin")
    ap.add_argument("--supabase-url", required=True, help="production Supabase URL")
    ap.add_argument("--out", help="write the result table (markdown) to this file")
    args = ap.parse_args()
    api, site, sb = (u.rstrip("/") for u in (args.api, args.frontend, args.supabase_url))
    started = datetime.now(timezone.utc)

    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as c:
        # 1. API health, readiness and the unauthenticated refusal.
        r = c.get(f"{api}/health")
        record("Health endpoint", '200 {"status":"ok"}', f"{r.status_code} {r.text}", r.status_code == 200)
        r = c.get(f"{api}/ready")
        record("Readiness (Auth + database)", "200 ready", f"{r.status_code} {r.text}", r.status_code == 200)
        r = c.get(f"{api}/api/claims")
        record("Unauthenticated API request", "401 unauthorized", short(r), r.status_code == 401)

        # 2. CORS.
        pre = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
        r = c.options(f"{api}/api/claims", headers={"Origin": site, **pre})
        acao = r.headers.get("access-control-allow-origin")
        record("CORS: production origin", f"allowed ({site})", f"{r.status_code}, allow-origin={acao}", acao == site)
        r = c.options(f"{api}/api/claims", headers={"Origin": "https://not-allowed.example", **pre})
        acao = r.headers.get("access-control-allow-origin")
        record("CORS: other origin", "refused, no allow-origin", f"{r.status_code}, allow-origin={acao}", acao is None)

        # 3. Vercel site and its public configuration.
        r = c.get(f"{site}/")
        record("Site loads over HTTPS", "200 https", f"{r.status_code} {r.url.scheme}",
               r.status_code == 200 and r.url.scheme == "https")
        r = c.get(f"{site}/config.js")
        cfg = parse_config_js(r.text)
        anon_key = cfg["SUPABASE_ANON_KEY"]
        kind = key_kind(anon_key)
        clean = "service_role" not in r.text and "sb_secret_" not in r.text and kind in ("anon", "publishable")
        record("Browser config holds public values only", "anon/publishable key, no secret",
               f"key type={kind}, secret markers={'none' if clean else 'FOUND'}", clean)
        record("Browser config targets production", f"API={api}, Supabase={sb}",
               f"API={cfg['API_BASE_URL']}, Supabase={cfg['SUPABASE_URL']}",
               cfg["API_BASE_URL"] == api and cfg["SUPABASE_URL"] == sb)

        # 4. Sign in both demo accounts.
        emp = {"Authorization": f"Bearer {sign_in(c, sb, anon_key, EMPLOYEE_EMAIL)}"}
        rev = {"Authorization": f"Bearer {sign_in(c, sb, anon_key, REVIEWER_EMAIL)}"}
        me_e = c.get(f"{api}/api/me", headers=emp).json()
        me_r = c.get(f"{api}/api/me", headers=rev).json()
        record("Sign in (employee)", "role employee", f"role {me_e.get('role')}", me_e.get("role") == "employee")
        record("Sign in (reviewer)", "role finance_reviewer", f"role {me_r.get('role')}",
               me_r.get("role") == "finance_reviewer")

        # 5. Main journey: create one fictional claim, retry it, read it back.
        trips = c.get(f"{api}/api/trips", headers=emp).json()
        if not trips:
            sys.exit("The demo employee has no trip: run supabase/production/demo-data.sql first.")
        key = str(uuid.uuid4())
        body = {
            "trip_id": trips[0]["id"],
            "category": "Meals",
            "amount": 450,
            "expense_date": trips[0].get("start_date") or date.today().isoformat(),
            "description": "Day 19 smoke test lunch (fictional)",
            "receipt_path": "receipts/day19-smoke.jpg",
        }
        r = c.post(f"{api}/api/claims", headers={**emp, "Idempotency-Key": key}, json=body)
        claim_id = r.json().get("id") if r.status_code == 201 else None
        record("Create claim (employee)", "201 Submitted", f"{short(r)} id={claim_id}", r.status_code == 201)
        if not claim_id:
            sys.exit("Claim creation failed; stopping.")
        r = c.post(f"{api}/api/claims", headers={**emp, "Idempotency-Key": key}, json=body)
        record("Retry with same Idempotency-Key", "201, same id, replayed",
               f"{r.status_code} same_id={r.json().get('id') == claim_id} "
               f"replayed={r.headers.get('idempotent-replayed')}",
               r.status_code == 201 and r.json().get("id") == claim_id)
        before = c.get(f"{api}/api/claims/{claim_id}", headers=emp).json()
        record("Read claim back", "Submitted, 450, no reviews",
               f"{before['status']}, {before['amount']}, reviews={len(before['reviews'])}",
               before["status"] == "Submitted" and before["amount"] == 450 and not before["reviews"])

        r = c.get(f"{site}/detail.html?id={claim_id}")
        record("Direct detail URL (fresh request)", "200, detail page",
               f"{r.status_code}, detail script={'claim-detail.js' in r.text}",
               r.status_code == 200 and "claim-detail.js" in r.text)

        # The sign-in addresses exist only through the vercel.json rewrites and redirects.
        for path in ("/employee", "/reviewer/"):
            r = c.get(f"{site}{path}")
            record(f"Sign-in address {path} (fresh request)", "200, shared sign-in page",
                   f"{r.status_code}, login script={'auth/login.js' in r.text}",
                   r.status_code == 200 and "auth/login.js" in r.text)
        for old, new in (("/employee-login.html", "/employee"), ("/reviewer-login.html", "/reviewer")):
            r = c.get(f"{site}{old}")
            record(f"Old address {old}", f"permanent redirect to {new}",
                   f"{r.status_code} -> {r.headers.get('location')}",
                   r.status_code in (301, 308) and (r.headers.get("location") or "").endswith(new))

        def unchanged(label: str) -> None:
            now = c.get(f"{api}/api/claims/{claim_id}", headers=emp).json()
            same = all(now[k] == before[k] for k in ("status", "amount", "updated_at")) and not now["reviews"]
            record(f"{label}: no change", "status/amount/updated_at same, 0 reviews",
                   f"{now['status']}, {now['amount']}, reviews={len(now['reviews'])}", same)

        # 6. Denied actions.
        r = c.post(f"{api}/api/claims/{claim_id}/review", headers=emp, json={"decision": "Approved"})
        record("Denied: employee approves own claim", "403 forbidden", short(r), r.status_code == 403)
        unchanged("After employee approve attempt")
        r = c.patch(f"{api}/api/claims/{claim_id}", headers=rev, json={"amount": 1})
        record("Denied: reviewer edits claim", "403 forbidden", short(r), r.status_code == 403)
        unchanged("After reviewer edit attempt")
        r = c.patch(
            f"{sb}/rest/v1/claims?id=eq.{claim_id}",
            headers={**emp, "apikey": anon_key, "Prefer": "return=representation"},
            json={"status": "Approved"},
        )
        record("Denied: employee sets status via Supabase REST", "401/403 permission denied",
               f"{r.status_code} {r.json().get('code') if r.content else ''}", r.status_code in (401, 403))
        unchanged("After direct database attempt")

        # 7. Permitted action.
        r = c.post(f"{api}/api/claims/{claim_id}/review", headers=rev,
                   json={"decision": "Approved", "comment": "Within policy (smoke test)"})
        ok = r.status_code == 200 and r.json()["claim"]["status"] == "Approved"
        record("Permitted: reviewer approves", "200 Approved", f"{short(r)}", ok)
        r = c.post(f"{api}/api/claims/{claim_id}/review", headers=rev, json={"decision": "Approved"})
        record("Second decision refused", "409", short(r), r.status_code == 409)
        final = c.get(f"{api}/api/claims/{claim_id}", headers=emp).json()
        record("Persisted final state (via API)", "Approved, 1 review",
               f"{final['status']}, reviews={len(final['reviews'])}",
               final["status"] == "Approved" and len(final["reviews"]) == 1)

    passed = sum(1 for *_, ok in results if ok)
    lines = [
        f"Run: {started.isoformat(timespec='seconds')} UTC | API {api} | site {site}",
        f"Claim ID: {claim_id}",
        "",
        "| Case | Expected | Actual | Result |",
        "|---|---|---|---|",
        *[f"| {c_} | {e} | {a.replace('|', '/')} | {'Pass' if ok else 'FAIL'} |" for c_, e, a, ok in results],
        "",
        f"{passed}/{len(results)} passed.",
        "",
        "Verify in Supabase (production SQL Editor):",
        f"select id, status, amount, created_at, updated_at from claims where id = '{claim_id}';",
        f"select decision, previous_status, new_status, created_at from claim_reviews where claim_id = '{claim_id}';",
    ]
    report = "\n".join(lines)
    print("\n" + report)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
