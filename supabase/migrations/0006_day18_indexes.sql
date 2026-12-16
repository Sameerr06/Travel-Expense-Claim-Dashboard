-- Day 18: one measured index for the employee claims list, and two redundant
-- indexes removed.
--
-- Evidence: Analysis branch, Week 4/Day 18/docs/evidence/query-before.txt and
-- query-after.txt (500 fictional claims on a disposable PostgreSQL 16 with the
-- same secondary indexes as the live project).
--
-- Applied after 0007 in the live project (0007 went in first because the claim
-- form needed it). The number is kept so that the file names stay stable.
--
-- 1. Employee "My claims" list, the default page for every employee:
--      where employee_id = <caller> order by created_at desc, id desc limit 10
--    Before: Bitmap Index Scan on idx_claims_employee fetched all of the
--    employee's claims (78 for the heaviest claimant in the fixture) and a top-N
--    sort picked 10. The composite index below returns them already in order, so
--    the query reads 10 rows and has no sort step. It also serves the exact count,
--    every other lookup by employee_id (RLS, the claims.employee_id foreign key),
--    so idx_claims_employee becomes redundant and is dropped: claims keeps the
--    same number of indexes, and writes cost the same as before.
--
-- 2. Not changed: the reviewer queue (status = 'Submitted') already reads only
--    the rows it returns through idx_claims_status_created (Day 8 index) with a
--    small incremental sort for the id tie-break. A new index would save almost
--    nothing, so none is added.
--
-- 3. Housekeeping: migration 0007 added uq_claim_reviews_one_decision on
--    claim_reviews (claim_id). The older idx_claim_reviews_claim covers exactly
--    the same column, so it is dropped; the unique index serves the review
--    history lookup.
--
-- Plain CREATE/DROP INDEX briefly block writes to the table; fine at this size.
-- A large production table would need CREATE INDEX CONCURRENTLY outside a
-- transaction. The create runs before the drops, so lookups by employee always
-- have an index.

create index if not exists idx_claims_employee_created_id
  on public.claims (employee_id, created_at desc, id desc);

drop index if exists public.idx_claims_employee;

drop index if exists public.idx_claim_reviews_claim;
