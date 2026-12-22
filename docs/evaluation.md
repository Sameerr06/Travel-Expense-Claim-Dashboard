# Final acceptance evaluation

Evaluated on 2026-12-18, with the production results added on 2026-12-22, against the project requirements and acceptance cases (`Week 2/Day 6/docs/evidence/requirements.md` and `acceptance.csv`) and the Day 7–19 scope.

Status meanings:
- **Pass**: the behaviour is shown by reproducible evidence.
- **Partial**: some of it is shown, and the gap is named.
- **Fail**: the requirement is not met.
- **Not tested**: no evidence either way.

Test files are in this repository's `tests/` folder. Evidence files (`Week …` paths) are on the `Analysis` branch of the original course repository (private). "Test run" means `Week 4/Day 20/docs/evidence/test-results.txt`: 192 passed, 1 skipped, 0 failed on 2026-12-18.

| Area | Acceptance criterion | Expected result | Actual result | Status (Pass / Partial / Fail / Not tested) | Evidence reference |
|---|---|---|---|---|---|
| Core workflow | F1: an employee creates a claim with trip, category, amount, date, description and receipt | Claim saved as Submitted, shown in "My claims", opens by its ID in a new tab | Stored as Submitted; listed; `detail.html?id=…` opens it | Pass (local) | `tests/regression/integration/test_api_database.py::test_employee_creates_claim_and_row_is_stored_as_submitted`; browser `tests/regression/browser/test_claim_journey.py::test_employee_submits_claim_and_reviewer_approves_it` |
| Core workflow | F2: a finance reviewer approves or rejects a Submitted claim with a comment | Status changes; one history entry with reviewer name, decision and time | Approve and reject each store the new status and exactly one `claim_reviews` row; the page shows name, decision and time | Pass (local) | `test_reviewer_approves_claim_status_and_one_history_row_are_stored`, `test_reviewer_rejects_with_trimmed_comment`; `Week 4/Day 20/docs/evidence/request-trace.txt` |
| Core workflow | The same journey on the deployed application | Works at the Vercel URL against Render and Supabase | 2026-12-22: `prod_smoke.py` passed 27 of 27. The demo employee created a claim, the demo reviewer approved it, and the database holds the claim as Approved with one review row. Both accounts signed in through the browser. Clicking the whole journey through the screens is left for the timed rehearsal | Pass | `Week 4/Day 19/docs/evidence/production-smoke-test.md`, `smoke-run.md` |
| Business rule and boundary | F3: approval blocked when the receipt is missing, the amount is over the limit, or the reviewer owns the claim | "Receipt required", "Amount exceeds the … limit of Rs …", "You cannot approve your own claim"; status and history unchanged | All three refused (409, 409, 403) with no write; rows compared before and after | Pass | `test_rejected_reviews_change_neither_claim_nor_history`; unit `test_rejected_review_never_calls_the_atomic_write` |
| Business rule and boundary | Meals limit boundary: Rs 1500 can be approved, the first amount above it cannot | 1500 approved; above 1500 refused | 1500.00 approved; 1500.01 refused (amounts have 2 decimals, so 1500.01 is the first amount over) | Pass | `test_amount_exactly_at_limit_can_be_approved`, `test_amount_exactly_at_category_limit_can_be_approved`, `test_rejected_review_never_calls_the_atomic_write[…1500.01…]` |
| Business rule and boundary | A claim is decided once; a repeated or concurrent decision does not create a second history row | Second decision → 409; one history row | 409; one row. A unique index refuses a second row even outside the API | Pass | `test_second_review_of_same_claim_is_409_and_history_stays_at_one`; `tests/reliability/test_reliability.py::test_database_refuses_a_second_decision_row`; `Week 4/Day 19/docs/evidence/release-check.txt` |
| CRUD and persistence | Create, read (list and detail) and update by the owner while Submitted; edits blocked after a decision | Allowed cases succeed; blocked cases return 403/409 and change nothing | As expected. Delete is not offered (out of scope: claims are kept for the audit trail) | Pass | `test_owner_edits_submitted_claim_and_row_changes`, `test_rejected_edits_leave_claim_and_history_unchanged`, `test_edit_after_approval_is_blocked`, `test_list_is_scoped_by_role` |
| CRUD and persistence | Q2: claims and history persist after a refresh or server restart | Reopened claim shows the same data and history | Persisted rows re-read after the request in tests and in the trace. On real PostgreSQL the rows survive the API process (the API keeps no state). On the live stack (2026-12-22), the approved claim was read back through the API and in the SQL Editor, and its detail page showed the same data and history after a browser refresh. A server restart was not forced | Pass | `request-trace.txt` step 5; `release-check.txt`; `production-smoke-test.md` ("Persisted final state", direct route refresh) |
| CRUD and persistence | Retries do not duplicate a claim (Idempotency-Key) | Same key returns the same claim; different content with the same key → 409 | As expected, including a race caught by the unique index | Pass | `tests/reliability/test_reliability.py` (create tests, lines 93–172) |
| Authentication and roles | Every API route except `/health` and `/ready` needs a valid Supabase session; the role comes from the stored profile | No/invalid token → 401; role from `profiles` | As expected. The sign-in pages keep a session only when `/api/me` confirms the role | Pass (harness) | `test_requests_without_a_valid_session_are_401_and_store_nothing`, `test_me_returns_verified_profile_role`, `test_wrong_password_shows_error_and_keeps_user_signed_out` |
| Authentication and roles | Real Supabase Auth tokens accepted and refused correctly | Real sign-in works; expired/forged token → 401 | On production (2026-12-22), real Supabase sign-in worked for both demo accounts with the right roles, and a request with no token got 401. Expired and forged tokens were not tried live (the live suite is still skipped) | Partial | `production-smoke-test.md`; `tests/regression/live/test_live_supabase.py` (skipped) |
| Authentication and roles | Employees cannot review; reviewers cannot create or edit claims; employees see only their own claims | 403, or 404 for another employee's claim; data unchanged | As expected | Pass | `test_employee_calling_the_hidden_review_action_directly_is_403_and_changes_nothing`, `test_finance_reviewer_cannot_create_claims`, `test_employee_cannot_read_another_employees_claim`, `test_editing_the_id_in_the_url_does_not_open_another_employees_claim` |
| Supabase RLS | RLS is on for all five tables; direct writes cannot approve a claim or touch history; only `review_claim()` decides | Policies, grants and function as in the migrations; denied cases refused by PostgreSQL | On real PostgreSQL: reviewer insert refused by RLS, another employee reads 0 rows, the employee's review call → `FORBIDDEN_ROLE`, anon cannot call the function. The live project's policies and grants match the migrations on all 89 schema rows | Pass | `Week 4/Day 19/docs/evidence/release-check.txt`; `Week 4/Day 19/docs/evidence/supabase-release.md` (live fingerprint 89/89); `Week 4/Day 17/docs/evidence/rls-authenticated-check.sql` |
| Supabase RLS | Direct REST call on the live project: an employee sets `status=Approved` | Refused (permission denied); row unchanged | 2026-12-22: 403, PostgreSQL error 42501 (permission denied); status, amount, `updated_at` and history unchanged afterwards | Pass | `prod_smoke.py` case "Denied: employee sets status via Supabase REST" |
| Validation and errors | Invalid input refused with 400 and a field name; nothing stored; one error format; no internal details leaked | As stated | Amount, date, description, category, trip, receipt path, UUID and decision rules enforced; standard `{"error": {code, message, field}}`; unexpected errors give a generic 500 | Pass | `tests/regression/unit/test_domain_rules.py` (72 tests); `test_invalid_input_returns_400_and_stores_nothing`; `tests/accessibility_security/test_security_regression.py` (15 tests) |
| Validation and errors | The same checks apply to writes made outside the API | Direct PostgREST writes validated like API writes | Partly: an employee can PATCH their own Submitted claim through Supabase REST. Database constraints, RLS and grants still apply (owner only, Submitted only, amount > 0, known category, own trip, `status` not writable), but the API's length, date-range and receipt-path checks are skipped, and `updated_at` can be set | Partial | `supabase/migrations/0003_day14_auth_rls.sql` line 153 (update grant); pre-ship review of 2026-12-12 |
| Responsive behavior | No page-wide horizontal overflow; key actions reachable at 360px, 768px and desktop | List, form-with-errors and detail fit at all three widths | 9 of 9 automated checks pass; phone layout puts the decision before the history | Pass (emulated) | `tests/accessibility_security/test_accessibility_responsive.py::test_main_screens_have_no_page_wide_horizontal_overflow`, `test_phone_detail_puts_the_decision_before_the_history`; `Week 4/Day 17/docs/evidence/responsive-check.md` |
| Responsive behavior | Real devices, landscape, 200% zoom, Safari and Firefox | Usable | Not checked | Not tested | `responsive-check.md` "Not tested" |
| Keyboard accessibility | Q1: the claim form works by keyboard alone, every field labelled, errors next to the field, results announced | Tab through, submit with Enter, focus on the first invalid field, input kept | Skip link first; form and decision usable by keyboard; save and decision results announced in `role="status"`; refused decision keeps focus beside the error | Pass | `tests/accessibility_security/test_accessibility_responsive.py` (skip link, invalid form, saved claim, review decision, refused review, reject without comment); `Week 4/Day 17/docs/evidence/accessibility-check.md` |
| Keyboard accessibility | Screen reader walk-through (NVDA/VoiceOver) | Content and announcements read correctly | Not done; only roles and attributes were checked | Not tested | `accessibility-check.md` limitations |
| Automated tests | Lint, unit, API + database, browser, accessibility, security and reliability suites pass; CI runs them on every push | All pass | 192 passed, 1 skipped, 0 failed (Python 3.14); the backend suites also pass on Python 3.12 with the new lockfile. The CI run for commit 4c63191 was not checked this session | Pass (local) | `test-results.txt`; `.github/workflows/regression-tests.yml`; still needed: a link to a green GitHub Actions run |
| Automated tests | Tests against the real Supabase project | Live suite runs | Skipped by decision (no separate test project, 2026-12-14); the release check covers real PostgreSQL instead | Not tested | `Week 4/Day 16/docs/evidence/test-report.md`; `tests/release/release_check.py` |
| Production deployment | Supabase production ready: migrations applied, schema verified, RLS on | As stated | Project `rtkmrahczkhjphmkfsbx` (shared with development, mentor decision 2026-12-18) matches the migrations 89/89 with RLS on all tables. Demo accounts created and `demo-data.sql` run on 2026-12-22; Auth Site URL and redirect URLs point at the Vercel site | Pass | `Week 4/Day 19/docs/evidence/supabase-release.md` |
| Production deployment | API on Render and frontend on Vercel; production smoke test passes; direct-route refresh works | 27 of 27 smoke cases pass | Deployed 2026-12-22 from `a961f4f`: https://travel-expense-claim-dashboard.vercel.app and https://travel-expense-api-3ane.onrender.com. `prod_smoke.py` passed 27 of 27. The detail page survived a browser refresh, and Render logs hold no tokens, emails or keys | Pass | `docs/DEPLOYMENT.md`; `Week 4/Day 19/docs/evidence/render-deploy.md`, `vercel-deploy.md`, `production-smoke-test.md` |
| Documentation and handoff | README, setup, migrations, deployment, architecture, demo script, evaluation and handover documents exist and match the code | Present and accurate | Written and checked against the code on 2026-12-18 (`README.md`, `docs/DEPLOYMENT.md`, `docs/architecture.md`, `docs/demo-script.md`, this file, `docs/HANDOVER.md`) | Pass | the files listed |
| Documentation and handoff | A peer sets up, migrates, tests and runs the project from a clean clone using only the handover | Peer succeeds without help | Not done yet | Not tested | `docs/HANDOVER.md` "Peer handoff drill" (to fill) |

## Known limitations and risks

1. **Deployed, but not yet rehearsed.** The app went live on 2026-12-22 and the production smoke test passed, but the timed demo and a request trace on the live stack have not been done.
2. **One Supabase project for development and production** (mentor decision, 2026-12-18). The live database also holds fictional practice data from Days 8–18, and a local run (`start-dev.ps1`) writes to live data.
3. **Receipts are a typed path, not a file.** Nothing checks that a receipt exists, so the "receipt attached" rule only checks that a path was entered.
4. **Direct Supabase REST edits skip the API's input checks** for an employee's own Submitted claims (see the Validation row). `updated_at` is writable through that path.
5. **Open sign-up.** Anyone with the site can create an employee account and choose their display name. Reviewers are promoted only by the project owner in the SQL Editor; there is no admin screen (scope question still with the mentor).
6. **API documentation is public.** FastAPI's `/docs` and `/openapi.json` are served in production. They expose no data, but they list every route.
7. **No Content-Security-Policy** header on the frontend.
8. **One Supabase Auth round trip per API request** to verify the token. This is simple and always current, but it adds latency to every call.
9. **Not tested:** expired or forged Supabase tokens against the live project, real devices and browsers other than Edge/Chromium, screen readers.
10. **One decision per claim.** A rejected claim cannot be resubmitted; a new claim is needed. This is enforced by the unique index from 0007.
11. **Free hosting tiers.** Render sleeps after about 15 minutes idle (the first request then takes up to a minute), and a Supabase free project pauses after about a week without activity.
12. **Evidence is kept outside this repository.** The tests are in `tests/`, but the dated evidence (test runs, the request trace, the release check, Supabase checks) is on the private course repository's `Analysis` branch, so a reader of this repository cannot open those files.

## Prioritized next improvements

1. Rehearse the timed demo on the deployed app and record a live request trace (closes item 1).
2. Remove direct table writes for claims: send employee edits through the API or a checked database function, and drop the `updated_at` grant (item 4).
3. Receipt upload to Supabase Storage with a private bucket and per-owner policies (item 3).
4. Invite-only accounts or an admin screen for roles, depending on the mentor's decision (item 5).
5. Turn off `/docs` in production and add a Content-Security-Policy header in `vercel.json` (items 6 and 7).
6. A separate Supabase project for development, or a test project for the live suite (items 2 and 9).
7. Verify tokens locally with the project's JWT keys, to cut the per-request Auth call (item 8).
8. A screen-reader pass and a real-device check (item 9).

## Overall assessment

**Complete and evidenced** (automated tests, the local request trace, and the release check on real PostgreSQL):
- the core claim workflow: create, list, view, edit while Submitted, approve and reject with history;
- the approval rule, including the exact Rs 1500 boundary, self-approval and missing receipt;
- role separation and RLS;
- input validation and error handling;
- safe retries;
- keyboard access and responsive layout at the three target widths.

The live Supabase project has exactly the schema, policies and functions in the migrations.

**Incomplete:**
- the timed demo rehearsal and a live request trace have not been done (the app is deployed and the production smoke test passed on 2026-12-22);
- expired and forged tokens have not been tried against the live project;
- the peer handoff drill has not been done.

The known risks are listed above. Nothing here claims more than the referenced evidence shows.
