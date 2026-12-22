# Architecture trace

How one user action moves through the Travel & Expense Review System, with the real file, route, table, policy and test for each step. Checked against the `Project-Implementation` branch on 2026-12-18.

## Diagram

Only the components the application actually uses. There is no file storage: a receipt is recorded as a text path, not uploaded.

```mermaid
flowchart LR
    U["Browser<br/>employee or finance reviewer"]
    subgraph FE["Static frontend: frontend/<br/>(Vercel in production, dev_server.py locally)"]
        P["Pages: index (landing / claims list), create, detail,<br/>signin (at /employee and /reviewer)"]
        S["src/services/api_client.js<br/>auth_service.js, claims_service.js"]
    end
    subgraph BE["FastAPI: backend/<br/>(Render in production, uvicorn locally)"]
        R["src/routes → src/controllers"]
        SV["src/service<br/>auth_service, claim_service, workflow_service"]
        RP["src/repository<br/>claim_repository, auth_repository"]
    end
    subgraph SB["Supabase project rtkmrahczkhjphmkfsbx"]
        A["Supabase Auth<br/>sign-in, token check"]
        DB[("PostgreSQL + RLS<br/>profiles, trips, expense_policies,<br/>claims, claim_reviews<br/>function review_claim()")]
    end
    U --> P --> S
    S -- "sign-in: POST /auth/v1/token" --> A
    S -- "HTTPS + Bearer token<br/>/api/..." --> R --> SV --> RP
    RP -- "get_user(token)" --> A
    RP -- "PostgREST with the caller's token<br/>(RLS applies)" --> DB
```

Production status: deployed on 2026-12-22. The frontend is at https://travel-expense-claim-dashboard.vercel.app (Vercel) and the API at https://travel-expense-api-3ane.onrender.com (Render), with the Supabase project above. The production smoke test passed 27 of 27. See `docs/DEPLOYMENT.md`.

## Components

- **Frontend and relevant component/file:**
  - `frontend/detail.html`, the "Your decision" form: `#review-form` (lines 111–128), the radios `name="decision"` and `#review-comment`.
  - `frontend/src/pages/claims/claim-detail.js`, the submit handler at line 167; it calls `reviewClaim` at line 181 and reloads the page at line 186.
  - `frontend/src/services/claims_service.js`, `reviewClaim()` at line 19.
  - `frontend/src/services/api_client.js`, `request()` at line 146, which adds `Authorization: Bearer <token>` (line 151) and signs the user out on a 401.
- **FastAPI application and route file:**
  - `backend/main.py` holds the app, CORS, the request-log middleware, the error handlers and the router list (line 137).
  - The route is `backend/src/routes/claim_routes.py`, `review_claim` at line 100: `POST /api/claims/{claim_id}/review`.
  - It runs through `backend/src/controllers/claim_controller.py` (`review_claim`, line 114), then `backend/src/service/workflow_service.py` (`WorkflowService.review_claim`, line 25), then `backend/src/repository/claim_repository.py` (`review_claim_atomic`, line 261).
- **Supabase Auth identity/session flow:**
  - The sign-in page (`frontend/signin.html`, shown at `/employee` and `/reviewer`; `frontend/src/pages/auth/login.js` reads the role from the address and uses `auth_service.js`) posts email and password to Supabase Auth, keeps the session, and asks `GET /api/me` for the verified role.
  - On every API request, `backend/src/service/auth_service.py` `get_current_user` (line 34) reads the bearer token. It then calls `backend/src/repository/auth_repository.py` `verify_token` (line 16), which asks Supabase Auth to check the token.
  - The role comes from the caller's `profiles` row, never from the request.
  - `backend/database.py` `get_user_supabase_client` (line 9) builds a client that queries as that user, so RLS applies.
  - There is no service-role key anywhere.
- **PostgreSQL table(s):**
  - `claims` is the main record. It moves from `status` Submitted to Approved.
  - `claim_reviews` is the decision history: one row per decision.
  - The service also reads `expense_policies` (category limits) and `profiles` (the role).
- **RLS policy/policies** (all in `supabase/migrations/0003_day14_auth_rls.sql`):
  - `claims_select_owner_or_reviewer` (line 74): a reviewer can read the claim, and an employee only their own.
  - `claim_reviews_select_visible_claim` (line 122): history is readable only for claims the caller can read.
  - Writes:
    - The `revoke all` at line 134 removes every write grant on `claim_reviews` and leaves `status` out of the `claims` update grant. So no one can approve by writing the tables directly.
    - The only way to decide is the function `public.review_claim(uuid, text, text)` (line 175). It is `security definer`, granted to `authenticated` only (line 278), and checks the caller's role with `auth.uid()`.
    - `uq_claim_reviews_one_decision` (`0007_day18_retry_safety.sql`, line 48) allows only one decision per claim.
- **Automated test covering this behavior** (in `tests/`):
  - `tests/regression/integration/test_api_database.py`:
    - `test_reviewer_approves_claim_status_and_one_history_row_are_stored`
    - `test_second_review_of_same_claim_is_409_and_history_stays_at_one`
    - `test_rejected_reviews_change_neither_claim_nor_history`
  - `tests/accessibility_security/test_security_regression.py`: `test_employee_calling_the_hidden_review_action_directly_is_403_and_changes_nothing`
  - `tests/regression/browser/test_claim_journey.py`: `test_employee_submits_claim_and_reviewer_approves_it`
  - `tests/release/release_check.py` runs the same rules against the real RLS policies and the `review_claim` function on PostgreSQL.

## Request trace

Recorded on 2026-12-18 by `tests/release/trace_request.py`. The full output is kept with the project evidence, in `Week 4/Day 20/docs/evidence/request-trace.txt` on the `Analysis` branch of the original course repository (private; `Week …` paths below are on that branch). Re-running the script prints the same steps with new IDs.

The run used the real FastAPI app over HTTP, with two stand-ins from the Day 16 test harness:
- a fixed fictional token replaces the Supabase Auth check;
- SQLite replaces PostgreSQL.

The RLS and `review_claim` steps on real PostgreSQL are covered by the release check. A trace against the deployed stack is still to be recorded (see `evaluation.md`).

- **User action:** a finance reviewer opens a Submitted Meals claim, chooses **Approve**, types "Within policy" and presses **Submit decision**.
- **HTTP method and path:** `POST /api/claims/5cb94959-253e-49b2-9951-d45b4dd80060/review`
- **Request fields and validation:**
  - Body `{"decision": "Approved", "comment": "Within policy"}`.
  - `ClaimReviewRequest` (`backend/src/models/claim_model.py`, line 137) accepts only `Approved` or `Rejected` and a comment of at most 500 characters.
  - The claim ID must be a UUID (`validate_uuid`).
  - A body that tries to set `reviewer_id`, `employee_id`, `status`, `created_at` or `updated_at` is refused with 403 `forbidden_field`.
  - A rejection needs a comment (400).
- **Authentication and authorization checks:**
  1. Bearer token verified by Supabase Auth (401 if missing or invalid).
  2. Profile role must be `finance_reviewer` (403 `forbidden`).
  3. The reviewer must not own the claim (403 `self_approval_forbidden`).
  4. Status must be Submitted (409 `conflict`).
  5. For approval, the claim needs a receipt (409 `receipt_required`), and the amount must be within the category limit: Meals is Rs 1500 (409 `limit_exceeded`).

  The database function repeats checks 2–5 while holding a row lock, so a change between the check and the write cannot get through.
- **Database operation:**
  - One call to `review_claim(p_claim_id, p_decision, p_comment)`.
  - In one transaction it locks the `claims` row, sets `status = 'Approved'` and `updated_at = now()`, and inserts one `claim_reviews` row (`previous_status` Submitted, `new_status` Approved, `action` approved, `reviewer_id` = the caller).
- **Record ID (fictional):**
  - claim `5cb94959-253e-49b2-9951-d45b4dd80060`
  - review row `0c830365-6885-45ec-a091-260e2547262a`
  - request ID `03ff3ea0094242eaa33df0613c24b205`: returned in the `X-Request-ID` header and written in the API's log line for the request
  - Fixture people: employee Asha Testuser (`a1a1a1a1-…-000000000001`) and reviewer Kiran Testuser (`b1b1b1b1-…-000000000003`).
- **Response and visible UI result:**
  - `200` with `{"claim": {..., "status": "Approved"}, "review": {..., "decision": "Approved", "comment": "Within policy"}}`.
  - The page reloads and announces "Claim approved." in a `role="status"` region, which takes focus.
  - The status badge reads Approved, the decision form is gone, and Review history shows one entry with the reviewer's name, the decision and the time.
- **Denied case in the same run:**
  - The owner (an employee) sends the same request to their own claim: `403 forbidden` ("Only finance reviewers can review claims"), request ID `1dd6cc237bc0403486ac32c03e7e650d`.
  - Afterwards the row still shows status Submitted, amount 1200.0 and the same `updated_at`, with 0 history rows.

## Verification

- [x] Every file and route exists. Paths and line numbers were checked against the working tree on 2026-12-18, and the route is in the app's OpenAPI list.
- [x] Table and policy names verified. On 2026-12-18 the read-only `supabase/production/schema-check.sql` fingerprint of the live project matched the migrations on all 89 rows (`Week 4/Day 19/docs/evidence/supabase-release.md`).
- [x] Record ID traced through the flow (`request-trace.txt`: request → service → stored claim and review rows → response → reread).
- [x] Test reference runs successfully. On 2026-12-18: Day 16 unit + integration 128 passed, Day 16 browser 2 passed, Day 17 35 passed, Day 18 27 passed (`Week 4/Day 20/docs/evidence/test-results.txt`).
- [ ] The same trace on the deployed stack (Vercel → Render → Supabase). Not possible until the deployment is done.
