-- Display names for claims, so the browser shows names instead of raw IDs.
--
-- RLS lets a user read only their own profile and trips, so a finance reviewer
-- cannot read the trip name or the owner's name of the claims they review.
-- These functions return only names (no email or role), and only for claims
-- the caller may already read: their own claims, or any claim for a reviewer.

create or replace function public.claim_display_names(p_claim_ids uuid[])
returns table (claim_id uuid, trip_name text, owner_name text)
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select c.id, t.name, p.full_name
  from public.claims c
  join public.trips t on t.id = c.trip_id
  join public.profiles p on p.id = c.employee_id
  where c.id = any(p_claim_ids)
    and cardinality(p_claim_ids) <= 50
    and (
      c.employee_id = (select auth.uid())
      or exists (
        select 1 from public.profiles r
        where r.id = (select auth.uid()) and r.role = 'finance_reviewer'
      )
    );
$$;

create or replace function public.claim_reviewer_names(p_claim_id uuid)
returns table (review_id uuid, reviewer_name text)
language sql
stable
security definer
set search_path = public, pg_temp
as $$
  select cr.id, p.full_name
  from public.claim_reviews cr
  join public.claims c on c.id = cr.claim_id
  join public.profiles p on p.id = cr.reviewer_id
  where cr.claim_id = p_claim_id
    and (
      c.employee_id = (select auth.uid())
      or exists (
        select 1 from public.profiles r
        where r.id = (select auth.uid()) and r.role = 'finance_reviewer'
      )
    );
$$;

revoke all on function public.claim_display_names(uuid[]) from public, anon;
revoke all on function public.claim_reviewer_names(uuid) from public, anon;
grant execute on function public.claim_display_names(uuid[]) to authenticated;
grant execute on function public.claim_reviewer_names(uuid) to authenticated;
