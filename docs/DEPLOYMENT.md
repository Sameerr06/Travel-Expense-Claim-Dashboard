# Deployment and rollback

Production runs on three services:

```
Browser ──> Vercel (static frontend, frontend/)
   │            config.js: API URL + Supabase URL + publishable key (public values only)
   ├──────> Render (FastAPI, backend/)  ──> Supabase project "travel expense" (Auth + PostgreSQL, RLS)
   └──────> Supabase Auth (sign-in, token refresh)
```

The backend never holds a service-role key. It verifies each caller's token with Supabase Auth and runs every query with that caller's token, so RLS applies to API requests as well as to direct ones.

Deploy from the `Project-Implementation` branch. The root directories are `backend` and `frontend`, in lowercase. Render and Vercel build on Linux, where case matters.

## Environments

| Environment | Supabase | Used by |
|---|---|---|
| Development | project "travel expense" (ref `rtkmrahczkhjphmkfsbx`, Northeast Asia (Tokyo)) | local `start-dev.ps1`, `backend/.env`, `frontend/config.js` |
| Test | none: CI uses a throwaway SQLite database and a fake sign-in; the release check uses a throwaway PostgreSQL | GitHub Actions (`.github/workflows/regression-tests.yml`), `release_check.py` |
| Production | the same project, "travel expense" (ref `rtkmrahczkhjphmkfsbx`) | Render and Vercel |

Production and development share one Supabase project. The mentor decided this on 2026-12-18. Consequences:

- Automated tests never touch Supabase. They run on throwaway databases, so no test can damage live data.
- The fictional practice data from earlier days (the Day 8 seed, practice claims) stays in the database, and the live app shows it to reviewers. All of it is fictional.
- A local run (`start-dev.ps1`) works on the live data. Treat local runs as production use: create only fictional records, and delete nothing.
- No migration is re-run: the project already has 0001–0007. The read-only schema check on 2026-12-18 matched the fresh-build fingerprint on all 89 rows.

## Environment variables (names only; values live in the dashboards)

| Where | Name | Value | Secret? |
|---|---|---|---|
| Render | `PYTHON_VERSION` | `3.12.8` (set by `render.yaml`) | no |
| Render | `SUPABASE_URL` | `https://<production-ref>.supabase.co` | no |
| Render | `SUPABASE_ANON_KEY` | production publishable (`sb_publishable_…`) or legacy anon key | no (public key) |
| Render | `ALLOWED_ORIGIN` | the exact Vercel origin, `https://<project>.vercel.app`, no trailing slash | no |
| Vercel | `API_BASE_URL` | the Render origin, `https://<service>.onrender.com` | no |
| Vercel | `SUPABASE_URL` | same as Render | no |
| Vercel | `SUPABASE_ANON_KEY` | same publishable key as Render | no (public key) |

No service-role or secret key is used anywhere. `frontend/build.mjs` stops the build if `SUPABASE_ANON_KEY` holds one (`sb_secret_…` or a JWT with role `service_role`). It also stops if a URL is not a public `https://` origin.

## 1. Supabase (the existing project)

1. The project is "travel expense" (ref `rtkmrahczkhjphmkfsbx`), region Northeast Asia (Tokyo). Render has no Tokyo region; `render.yaml` uses Singapore, the closest one.
2. Migrations: already applied during development (0001 on Day 8; 0007 then 0006 on 2026-12-16). **Do not run them again.** For a new, empty project in the future, run each file of `supabase/migrations/` in numerical order, one at a time, checking each reports success before the next:
   `0001_initial.sql` → `0002_review_claim_rpc.sql` → `0003_day14_auth_rls.sql` → `0004_employee_only_claim_writes.sql` → `0005_claim_display_names.sql` → `0006_day18_indexes.sql` → `0007_day18_retry_safety.sql`.
   On an empty project this order is correct: 0003 drops the older review function that 0002 creates. (The warning in the README about 0002 applies only to a database that already has 0003.) The full chain was tested on an empty PostgreSQL on 2026-12-17, and on an empty Supabase project on 2026-12-18.
3. Verify the schema: run `supabase/production/schema-check.sql` (read-only) and compare the result with `schema-fingerprint-fresh-build.csv` from the Day 19 evidence. Compare with `\n` line endings: the CSV may be checked out with `\r\n` inside the multi-line policy text. A difference means a migration step is missing or the project has drifted. Investigate before going on.
4. **Authentication → URL Configuration**:
   - Site URL: `https://<project>.vercel.app`
   - Redirect URLs: `https://<project>.vercel.app/employee` and `https://<project>.vercel.app/reviewer`

   The Vercel URL is known only after step 3 below, so come back to this step then.
5. Demo accounts. In **Authentication → Users → Add user**, create `demo.employee@example.com` and `demo.reviewer@example.com` with **Auto Confirm User** ticked. Choose the passwords yourself and keep them out of Git and out of the evidence. The sign-up trigger from migration 0003 creates an `employee` profile for each.
6. Open `supabase/production/demo-data.sql`, type the project reference `rtkmrahczkhjphmkfsbx` into `confirmed_project_ref` (in the editor only, not in Git) and run it. It adds the three expense categories if they are missing and makes the demo reviewer a `finance_reviewer`. It also adds one fictional trip for the demo employee. It changes nothing else, and it refuses to run in any other project.

## 2. Render (FastAPI)

Either **New → Blueprint**, pick this repository and Render reads `render.yaml`, or **New → Web Service** with:

| Setting | Value |
|---|---|
| Branch | `Project-Implementation` |
| Root directory | `backend` |
| Runtime | Python 3 (`PYTHON_VERSION=3.12.8`) |
| Build command | `pip install -r requirements.lock.txt` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT --no-access-log` |
| Health check path | `/health` |

Enter `SUPABASE_URL` and `SUPABASE_ANON_KEY` for the production project. `ALLOWED_ORIGIN` needs the Vercel URL. For the first deploy, enter `https://<project>.vercel.app` if you already know the Vercel project name; otherwise correct it after step 3 with **Save, rebuild and deploy**.

Check:

```powershell
Invoke-RestMethod https://<service>.onrender.com/health      # {"status":"ok"}
Invoke-RestMethod https://<service>.onrender.com/ready       # status ready; auth ok; database ok
curl.exe -i https://<service>.onrender.com/api/claims        # 401 unauthorized
```

`/ready` proves that the service reaches the Supabase project it was given. To prove that this project is **production**, compare the ref in Render's `SUPABASE_URL` with the production dashboard URL. A sign-in with a production-only demo account must also work.

## 3. Vercel (frontend)

**Add New → Project**, import the repository, then:

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| Framework preset | Other |
| Build / output | from `frontend/vercel.json`: `node build.mjs`, output `dist` |
| Environment variables (Production) | `API_BASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY` |
| Settings → Git → Production Branch | `Project-Implementation` (Vercel uses `main` by default) |

The build copies the pages and `frontend/src/` to `dist/` and writes `dist/config.js` from the three variables. Pages are plain files (`detail.html?id=…`), so a direct link or a refresh loads the same file. The only rewrites are the two sign-in addresses: `vercel.json` shows `signin.html` at `/employee` and `/reviewer`, and permanently redirects the old `/employee-login.html` and `/reviewer-login.html` there. `prod_smoke.py` checks all four. After the deploy, also open `/employee` and `/reviewer` in a browser and refresh each: the heading must read "Employee sign in" and "Reviewer sign in". Vercel preview deployments get other URLs. CORS does not allow them, which is intended: only the production URL talks to the production API.

After the first deploy: set Render's `ALLOWED_ORIGIN` to the exact production URL, finish Supabase step 4, then redeploy Render.

## 4. Smoke test

The script and its instructions are in `tests/release/`.

- `prod_smoke.py` checks the whole production stack: health, CORS, browser config, both demo sign-ins, creating one fictional claim, the `/employee` and `/reviewer` addresses and the old-address redirects, three denied actions with no-change checks, the reviewer approval, and the persisted state. It writes one fictional claim and one review per run.
- Then check by hand in a browser: sign in on both login pages, open a claim's detail URL in a new tab and refresh it. In DevTools → Network, all API calls should go to the Render host.

## Rollback

| Part | How to roll back | Notes |
|---|---|---|
| Render | Dashboard → service → **Events** → an earlier successful deploy → **Rollback** | Turns auto-deploy off until you turn it back on. |
| Vercel | Dashboard → **Deployments** → the previous production deployment → **Instant Rollback** | Takes effect at once; no rebuild. The Hobby plan can roll back only to the deployment just before the current one. |
| Environment variable mistake | Fix the value, then redeploy (Render: Save, rebuild and deploy. Vercel: Redeploy) | Vercel only reads its variables at build time. |
| Database | Migrations go forward only: undo a change with a new reviewed migration (for example `0008_revert_…sql`) | The Free plan has no downloadable backups or point-in-time recovery. Before a risky migration, export the affected tables as CSV from the Table Editor. |

Never fix production by turning RLS off or by using the service-role key from the browser or the backend.

## Troubleshooting

| Symptom | Check |
|---|---|
| Render build fails | Root directory is `backend` (lowercase); `PYTHON_VERSION` is set. |
| Service never becomes healthy | Start command binds `0.0.0.0` and `$PORT`; health path is `/health`. |
| `/ready` says `configuration: missing` | `SUPABASE_URL` or `SUPABASE_ANON_KEY` is not set on Render. |
| Browser shows a CORS error | `ALLOWED_ORIGIN` must equal the page's origin exactly (`https://`, no path). |
| Pages call `127.0.0.1` | Vercel variables missing at build time; set them and redeploy. |
| Sign-in works, every API call is 401 | Render and Vercel point at different Supabase projects. |
| "No user profile found" (403) | The account was created before migration 0003's trigger existed. |
| First request after a while takes ~1 minute | Render free instances sleep after 15 idle minutes; expected. |
