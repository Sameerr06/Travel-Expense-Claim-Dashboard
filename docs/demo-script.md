# Final demo script

Project: Travel & Expense Review System (Project 09). Employees submit travel expense claims, and finance reviewers approve or reject them against the expense policy, with a saved decision history.

Deployed frontend URL: https://travel-expense-claim-dashboard.vercel.app (sign-in at `/employee` and `/reviewer`). Locally: `.\start-dev.ps1`, http://127.0.0.1:5500/index.html.

API URL: https://travel-expense-api-3ane.onrender.com; locally `http://127.0.0.1:3001`. The free Render instance sleeps when idle, so open `https://travel-expense-api-3ane.onrender.com/health` about a minute before the demo.

Demo accounts (safe fictional accounts only; do not place passwords in this file):
- `demo.employee@example.com`: role `employee`, owns the trip "Demo Client Visit (fictional)", 2026-12-15 to 2026-12-17.
- `demo.reviewer@example.com`: role `finance_reviewer`.
- Both are created in Supabase **Authentication → Users** with "Auto Confirm User". Their passwords stay in the presenter's password manager.
- `supabase/production/demo-data.sql` then gives the reviewer its role and the employee its trip. Both accounts were created and `demo-data.sql` was run on 2026-12-22.

## Starting state (set up before every run)

1. Both demo accounts exist, and `demo-data.sql` has been run once. It is safe to run again: nothing is duplicated.
2. Sign both accounts out. Use two browser windows: a normal one for the employee and a private one for the reviewer, so the two sessions don't mix.
3. Each run makes two new claims, described with the run's date, for example "Demo lunch 18 Dec". Earlier runs' claims stay in the history, which shows that decisions persist. The database is shared with development and holds other fictional practice claims; the walkthrough only opens the ones it creates.

## 5–7 minute walkthrough
1. **Problem and intended users (0:00–0:45):**
   - Today expense claims are checked informally. No one confirms the receipt or the category limit, a reviewer could approve their own claim, and there is no record of who decided.
   - Two roles: an employee submits claims, and a finance reviewer decides. The rule: approval needs a receipt, an amount within the category limit (Meals Rs 1500), and a reviewer who is not the owner.
2. **Sign-in and starting state (0:45–1:30):**
   - Open the site: the landing page explains the app in two lines and shows how a claim moves (submit, review, decided). Choose **I'm an employee** (`/employee`) and sign in as `demo.employee@example.com`.
   - Point out that the page keeps the session only after `/api/me` confirms the role is `employee`.
   - The claims list shows "My claims".
3. **Main user journey (1:30–3:30):**
   - Employee: **+ New claim** → trip "Demo Client Visit (fictional)", category Meals, amount **1200**, date 2026-12-16, description "Demo lunch <date>", receipt path `receipts/demo-1200.jpg` → **Submit Claim**.
   - The detail page announces "Claim submitted for review." and shows status Submitted, "Within limit".
   - Note the claim ID in the address bar (`detail.html?id=…`).
   - Create a second claim the same way: Meals, amount **1501**, description "Demo dinner <date>". The detail page shows "Over limit".
   - Reviewer window: open `/reviewer` (or **I'm a finance reviewer** on the landing page) and sign in as `demo.reviewer@example.com`. The review queue lists both Submitted claims with the employee's name.
   - Open the 1200 claim, choose **Approve**, comment "Within policy" → **Submit decision**. The page announces "Claim approved.", and Review history shows one entry: the reviewer's name, Approved and the time.
4. **Persisted record/result and evidence reference (3:30–4:30):**
   - In the employee window, open the same `detail.html?id=…` link in a new tab and refresh: status Approved, with the same single history entry.
   - Optional: in the Supabase Table Editor, `claims` shows the row with status `Approved`, and `claim_reviews` shows one row for that claim ID.
   - Evidence: `Week 4/Day 19/docs/evidence/production-smoke-test.md` (deployed run, still to do) and `Week 4/Day 20/docs/evidence/request-trace.txt` (the same flow traced locally).
5. **Boundary or denied action and expected result (4:30–5:30):**
   - As the reviewer, open the **1501** claim and choose **Approve** → **Submit decision**.
   - Expected: the message "Amount exceeds the Meals limit of Rs 1500" next to the form, and focus stays on **Submit decision**.
   - Refresh: status is still Submitted, and Review history is still empty. 1500 is allowed and 1501 is the first amount over the limit (requirement F3 and the boundary in `requirements.md`).
   - If time allows, the role boundary: the employee has no decision form on their own claim. A direct `POST /api/claims/{id}/review` from the employee is refused with 403 and changes nothing (`prod_smoke.py` case "Denied: employee approves own claim").
6. **Closing summary (5:30–6:30):**
   - Architecture: static frontend → FastAPI → Supabase Auth and PostgreSQL with RLS. The decision is made by one database function, which locks the claim and writes the status and the history row together (`docs/architecture.md`).
   - 192 automated tests pass (`test-results.txt`).
   - One known limitation: receipts are a typed path, not an uploaded file. Next step is Supabase Storage uploads (`docs/evaluation.md`).

## Rehearsal check
- [x] Demo starts from a known state: the steps above, with `demo-data.sql` safe to re-run.
- [x] Fictional data only: example.com accounts, a fictional trip and made-up amounts.
- [x] Successful journey verified on the deployed app, on 2026-12-22. `prod_smoke.py` passed 27 of 27: the demo employee created a 450 Meals claim, the demo reviewer approved it, and a second decision was refused. In the browser, both accounts signed in, and the claim's detail page opened from its address and survived a refresh. The same journey clicked through the screens is still to be rehearsed with a timer.
- [ ] Boundary case verified on the deployed app. **Not yet** (it is part of the timed rehearsal). The limit rule passes in the automated tests:
  - Meals at exactly 1500 is approved (`test_amount_exactly_at_limit_can_be_approved` and the integration `test_amount_exactly_at_category_limit_can_be_approved`).
  - Meals at 1500.01, the first amount over the limit, is refused with `limit_exceeded` and nothing is written (`test_rejected_review_never_calls_the_atomic_write`).
  - Over-limit through the API with no change stored is covered by `test_rejected_reviews_change_neither_claim_nor_history` (a Lodging claim at 4000.01).
  - The exact on-screen text for a Meals 1501 claim is seen only in the live demo.
- [x] No secrets or private data visible. The browser shows only the publishable key in `config.js`, the passwords are never typed on screen in a readable field, and the dashboard tabs stay closed during the demo.
- [ ] Total time is 5–7 minutes. Planned at about 6:30; not timed yet.

## Actual result and remaining issues
- 2026-12-22: the app is deployed, the demo accounts exist, and `prod_smoke.py` passed 27 of 27 against production. Both demo accounts signed in through the browser, and the test claim's detail page loaded from its address and after a refresh.
- Verified elsewhere: every step of the journey and both boundary cases pass in the automated tests, and in the request trace on the local stack.
- To finish: rehearse this script once with a timer on the deployed app, including the Meals 1501 boundary claim.
