# Day 12 Report — Business Workflow and History

## Project

Travel & Expense Review System

## Workflow

The selected lifecycle is `Submitted -> Approved | Rejected`.

## Task Summary

### Task 1 — Transition Design

- Documented legal and rejected transitions.
- Enforced finance-reviewer role, self-review prevention, submitted status, receipt requirements,
  policy limits, and rejection comments.
- Documented HTTP and database effects for valid and invalid cases.

### Task 2 — Atomic Transitions

- Added `POST /api/claims/{claim_id}/review`.
- Added the `review_claim` Supabase/PostgreSQL RPC.
- The RPC locks the claim, rechecks write-time conditions, updates the claim, and inserts
  one history row in the same transaction.

### Task 3 — Boundary Testing

- Added tests for valid approval, wrong role, repeated decisions, missing comments,
  unmet policy preconditions, self-review, and competing reviews.
- Rejected transitions verify that claim state and history remain unchanged.

### Task 4 — Audit History

- Existing review decisions are exposed through `claim_reviews`.
- History includes claim ID, actor/reviewer, decision, previous state, new state,
  action, comment, and server timestamp.
- The claim detail API returns history oldest-first for the claim owner or finance reviewer.
- Normal users cannot insert, update, or delete review history.

## Verification

The automated integration suite passed 16 tests, including the workflow and boundary cases.

## Day 13 Handoff

The workflow, transition evidence, history, stable claim IDs, API contract, and safe test data
are ready for search, filtering, sorting, and pagination work.
