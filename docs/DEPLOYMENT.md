# Deployment and rollback

Production runs on three services:

```
Browser ──> Vercel (static frontend, frontend/)
   │            config.js: API URL + Supabase URL + publishable key (public values only)
   ├──────> Render (FastAPI, backend/)  ──> Supabase production project (Auth + PostgreSQL, RLS)
   └──────> Supabase Auth (sign-in, token refresh)
```

The backend never holds a service-role key. It verifies each caller's token with Supabase Auth and runs every query with that caller's token, so RLS applies to API requests as well as to direct ones.

Deploy from the `Project-Implementation` branch. The root directories are `backend` and `frontend`, in lowercase. Render and Vercel build on Linux, where case matters.

## Environments

| Environment | Supabase | Used by |
|---|---|---|
| Development | dev project "travel expense" (ref `rtkmrahczkhjphmkfsbx`) | local `start-dev.ps1`, `backend/.env`, `frontend/config.js` |
| Test | none: CI uses a throwaway SQLite database and a fake sign-in | GitHub Actions (`.github/workflows/regression-tests.yml`) |
| Production | a separate Supabase project, created for production only | Render and Vercel |

Production never uses the dev project, and the dev project's data (the Day 8 seed and practice claims) is never copied to production.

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

## 1. Supabase production project

1. Create a new project in the Supabase dashboard (for example "travel expense prod"). Pick the region closest to the Render region (Singapore, or Mumbai). Keep the database password in your password manager; nothing in this repository needs it.
2. In **SQL Editor**, run each file of `supabase/migrations/` **in numerical order**, one at a time, and check that each one reports success before running the next:
   `0001_initial.sql` → `0002_review_claim_rpc.sql` → `0003_day14_auth_rls.sql` → `0004_employee_only_claim_writes.sql` → `0005_claim_display_names.sql` → `0006_day18_indexes.sql` → `0007_day18_retry_safety.sql`.
   On an empty project this order is correct: 0003 drops the older review function that 0002 creates. (The warning in the README about 0002 applies only to a database that already has 0003.) The full chain was tested on an empty PostgreSQL on 2026-12-17.
3. Verify the schema: run `supabase/production/schema-check.sql` in the production project **and** in the dev project, download both results as CSV and compare them. They should match line for line. A difference means a migration step is missing or the dev project has drifted. Investigate before going on.
4. **Authentication → URL Configuration**:
   - Site URL: `https://<project>.vercel.app`
   - Redirect URLs: `https://<project>.vercel.app/employee-login.html` and `https://<project>.vercel.app/reviewer-login.html`

   The Vercel URL is known only after step 3 below, so come back to this step then.
5. Demo accounts. In **Authentication → Users → Add user**, create `demo.employee@example.com` and `demo.reviewer@example.com` with **Auto Confirm User** ticked. Choose the passwords yourself and keep them out of Git and out of the evidence. The sign-up trigger from migration 0003 creates an `employee` profile for each.
6. Open `supabase/production/demo-data.sql`, type the production project reference into `confirmed_project_ref` (in the editor only, not in Git) and run it. It adds the three expense categories and makes the demo reviewer a `finance_reviewer`. It also adds one fictional trip for the demo employee. It refuses to run against the dev project reference, or a database that contains the Day 8 dev seed.

## 2. Render (FastAPI)

Either **New → Blueprint**, pick this repository and Render reads `render.yaml`, or **New → Web Service** with:

| Setting | Value |
|---|---|
| Branch | `Project-Implementation` |
| Root directory | `backend` |
| Runtime | Python 3 (`PYTHON_VERSION=3.12.8`) |
| Build command | `pip install -r requirements.txt` |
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

The build copies the pages and `frontend/src/` to `dist/` and writes `dist/config.js` from the three variables. Pages are plain files (`detail.html?id=…`), so a direct link or a refresh loads the same file and needs no rewrite rule. Vercel preview deployments get other URLs. CORS does not allow them, which is intended: only the production URL talks to the production API.

After the first deploy: set Render's `ALLOWED_ORIGIN` to the exact production URL, finish Supabase step 4, then redeploy Render.

## 4. Smoke test

The script and its instructions are on the Analysis branch, under `Week 4/Day 19/tests/`.

- `prod_smoke.py` checks the whole production stack: health, CORS, browser config, both demo sign-ins, creating one fictional claim, three denied actions with no-change checks, the reviewer approval, and the persisted state. It writes one fictional claim and one review per run.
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
