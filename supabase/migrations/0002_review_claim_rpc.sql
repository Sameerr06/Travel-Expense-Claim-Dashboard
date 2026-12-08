-- 0002_review_claim_rpc.sql
-- Atomic state transition + audit history insert for POST /api/claims/{id}/review.
-- Locks the target claim row (FOR UPDATE), re-verifies all preconditions at write time,
-- updates claims.status, and appends one row to claim_reviews in a single transaction.

create or replace function review_claim(
  p_claim_id uuid,
  p_reviewer_id uuid,
  p_decision text,
  p_comment text default null
)
returns jsonb
language plpgsql
security definer
as $$
declare
  v_claim claims%rowtype;
  v_reviewer profiles%rowtype;
  v_limit numeric(10,2);
  v_review claim_reviews%rowtype;
  v_updated claims%rowtype;
  v_clean_comment text;
begin
  if p_decision not in ('Approved', 'Rejected') then
    raise exception 'VALIDATION_ERROR: Decision must be Approved or Rejected'
      using errcode = 'P0001';
  end if;

  v_clean_comment := nullif(trim(coalesce(p_comment, '')), '');
  if p_decision = 'Rejected' and v_clean_comment is null then
    raise exception 'VALIDATION_ERROR: Comment is required when rejecting a claim'
      using errcode = 'P0001';
  end if;

  select * into v_reviewer from profiles where id = p_reviewer_id;
  if not found or v_reviewer.role <> 'finance_reviewer' then
    raise exception 'FORBIDDEN_ROLE: Only finance reviewers can review claims'
      using errcode = 'P0001';
  end if;

  -- Lock the claim row so concurrent reviewers cannot both decide on it.
  select * into v_claim from claims where id = p_claim_id for update;
  if not found then
    raise exception 'NOT_FOUND: Claim not found'
      using errcode = 'P0001';
  end if;

  if v_claim.employee_id = p_reviewer_id then
    raise exception 'SELF_APPROVAL: You cannot approve your own claim'
      using errcode = 'P0001';
  end if;

  if v_claim.status <> 'Submitted' then
    raise exception 'CONFLICT_STATE: Claim has already been decided'
      using errcode = 'P0001';
  end if;

  if p_decision = 'Approved' then
    if nullif(trim(coalesce(v_claim.receipt_path, '')), '') is null then
      raise exception 'CONFLICT_RECEIPT: Receipt required'
        using errcode = 'P0001';
    end if;

    select limit_amount into v_limit
    from expense_policies
    where category = v_claim.category;

    if v_limit is null or v_claim.amount > v_limit then
      raise exception 'CONFLICT_LIMIT: Amount exceeds the % limit of Rs %',
        v_claim.category, trim(to_char(coalesce(v_limit, 0), 'FM999999990.##'))
        using errcode = 'P0001';
    end if;
  end if;

  update claims
  set status = p_decision,
      updated_at = now()
  where id = p_claim_id
  returning * into v_updated;

  insert into claim_reviews (claim_id, reviewer_id, decision, comment)
  values (p_claim_id, p_reviewer_id, p_decision, v_clean_comment)
  returning * into v_review;

  return jsonb_build_object(
    'claim', to_jsonb(v_updated),
    'review', to_jsonb(v_review)
  );
end;
$$;

-- Store the transition facts so the audit row explains what changed.
alter table public.claim_reviews
  add column if not exists previous_status text,
  add column if not exists new_status text,
  add column if not exists action text;

update public.claim_reviews
set
  previous_status = coalesce(previous_status, 'Submitted'),
  new_status = coalesce(new_status, decision),
  action = coalesce(action, lower(decision))
where previous_status is null or new_status is null or action is null;

alter table public.claim_reviews
  alter column previous_status set not null,
  alter column new_status set not null,
  alter column action set not null;

create or replace function review_claim(
  p_claim_id uuid,
  p_reviewer_id uuid,
  p_decision text,
  p_comment text default null
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_claim claims%rowtype;
  v_reviewer profiles%rowtype;
  v_limit numeric(10,2);
  v_review claim_reviews%rowtype;
  v_updated claims%rowtype;
  v_clean_comment text;
begin
  if p_decision not in ('Approved', 'Rejected') then
    raise exception 'VALIDATION_ERROR: Decision must be Approved or Rejected'
      using errcode = 'P0001';
  end if;

  v_clean_comment := nullif(trim(coalesce(p_comment, '')), '');
  if p_decision = 'Rejected' and v_clean_comment is null then
    raise exception 'VALIDATION_ERROR: Comment is required when rejecting a claim'
      using errcode = 'P0001';
  end if;

  select * into v_reviewer from profiles where id = p_reviewer_id;
  if not found or v_reviewer.role <> 'finance_reviewer' then
    raise exception 'FORBIDDEN_ROLE: Only finance reviewers can review claims'
      using errcode = 'P0001';
  end if;

  select * into v_claim from claims where id = p_claim_id for update;
  if not found then
    raise exception 'NOT_FOUND: Claim not found'
      using errcode = 'P0001';
  end if;
  if v_claim.employee_id = p_reviewer_id then
    raise exception 'SELF_APPROVAL: You cannot approve your own claim'
      using errcode = 'P0001';
  end if;
  if v_claim.status <> 'Submitted' then
    raise exception 'CONFLICT_STATE: Claim has already been decided'
      using errcode = 'P0001';
  end if;

  if p_decision = 'Approved' then
    if nullif(trim(coalesce(v_claim.receipt_path, '')), '') is null then
      raise exception 'CONFLICT_RECEIPT: Receipt required'
        using errcode = 'P0001';
    end if;
    select limit_amount into v_limit
    from expense_policies
    where category = v_claim.category;
    if v_limit is null or v_claim.amount > v_limit then
      raise exception 'CONFLICT_LIMIT: Amount exceeds the % limit of Rs %',
        v_claim.category, trim(to_char(coalesce(v_limit, 0), 'FM999999990.##'))
        using errcode = 'P0001';
    end if;
  end if;

  update claims
  set status = p_decision,
      updated_at = now()
  where id = p_claim_id
  returning * into v_updated;

  insert into claim_reviews (
    claim_id, reviewer_id, decision, comment,
    previous_status, new_status, action, created_at
  )
  values (
    p_claim_id, p_reviewer_id, p_decision, v_clean_comment,
    'Submitted', p_decision, lower(p_decision), now()
  )
  returning * into v_review;

  return jsonb_build_object(
    'claim', to_jsonb(v_updated),
    'review', to_jsonb(v_review)
  );
end;
$$;

alter table public.claim_reviews enable row level security;

drop policy if exists claim_reviews_owner_reviewer_select on public.claim_reviews;
create policy claim_reviews_owner_reviewer_select
  on public.claim_reviews
  for select
  to authenticated
  using (
    exists (
      select 1
      from public.claims c
      join public.profiles p on p.id = auth.uid()
      where c.id = claim_reviews.claim_id
        and (p.role = 'finance_reviewer' or c.employee_id = auth.uid())
    )
  );

revoke insert, update, delete on table public.claim_reviews from anon, authenticated;
revoke all on function public.review_claim(uuid, uuid, text, text) from public;
grant execute on function public.review_claim(uuid, uuid, text, text) to service_role;
