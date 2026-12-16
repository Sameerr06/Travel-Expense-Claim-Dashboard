-- Day 18: make the two critical writes safe to retry.
--
-- 1. Creating a claim (POST /api/claims).
--    A browser that loses the response and sends the same request again must
--    not create a second claim. The client sends an Idempotency-Key header (a
--    UUID it keeps for one draft). The API stores it with the claim, together
--    with a fingerprint of the request, and a unique index lets each employee
--    use a key once. A retry finds the stored claim and gets it back; a key
--    reused for different content is refused (409).
--
-- 2. Reviewing a claim (review_claim RPC, migration 0003).
--    The RPC already locks the claim row and checks status = 'Submitted', so a
--    repeated approve/reject gets CONFLICT_STATE (409) and changes nothing. The
--    unique index below is a database backstop: no writer, including the SQL
--    editor or a future code path, can store a second decision for a claim.
--    Trade-off: a future "resubmit after rejection" feature would need to
--    change this rule.

-- ----------------------------------------------------------------- claim create

alter table public.claims
  add column if not exists idempotency_key uuid,
  add column if not exists request_fingerprint text;

create unique index if not exists uq_claims_employee_idempotency_key
  on public.claims (employee_id, idempotency_key)
  where idempotency_key is not null;

-- Employees may supply both values when inserting their own claim (the existing
-- RLS insert policy still applies). They are not in the update grant, so they
-- cannot be changed later.
grant insert (idempotency_key, request_fingerprint) on public.claims to authenticated;

-- --------------------------------------------------------------- claim review

do $$
begin
  if exists (
    select claim_id from public.claim_reviews group by claim_id having count(*) > 1
  ) then
    raise exception
      'Some claims already have more than one review row. Resolve them before applying 0007 '
      '(select claim_id, count(*) from claim_reviews group by claim_id having count(*) > 1).';
  end if;
end
$$;

create unique index if not exists uq_claim_reviews_one_decision
  on public.claim_reviews (claim_id);
