-- Day 14: bind Auth users to employee profiles and enforce access in Postgres.
-- These policies replace existing row policies on the five application tables below.

do $$
declare
  existing_policy record;
begin
  for existing_policy in
    select schemaname, tablename, policyname
    from pg_policies
    where schemaname = 'public'
      and tablename in ('profiles', 'trips', 'claims', 'expense_policies', 'claim_reviews')
  loop
    execute format(
      'drop policy %I on %I.%I',
      existing_policy.policyname,
      existing_policy.schemaname,
      existing_policy.tablename
    );
  end loop;
end
$$;

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  insert into public.profiles (id, full_name, email, role)
  values (
    new.id,
    coalesce(nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''), split_part(new.email, '@', 1)),
    new.email,
    'employee'
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

revoke all on function public.handle_new_auth_user() from public, anon, authenticated;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_auth_user();

alter table public.profiles enable row level security;
alter table public.trips enable row level security;
alter table public.claims enable row level security;
alter table public.expense_policies enable row level security;
alter table public.claim_reviews enable row level security;

create policy profiles_select_self
  on public.profiles
  for select
  to authenticated
  using (id = (select auth.uid()));

create policy trips_select_owner
  on public.trips
  for select
  to authenticated
  using (employee_id = (select auth.uid()));

create policy expense_policies_select_authenticated
  on public.expense_policies
  for select
  to authenticated
  using (true);

create policy claims_select_owner_or_reviewer
  on public.claims
  for select
  to authenticated
  using (
    employee_id = (select auth.uid())
    or exists (
      select 1
      from public.profiles p
      where p.id = (select auth.uid())
        and p.role = 'finance_reviewer'
    )
  );

create policy claims_insert_own_submitted
  on public.claims
  for insert
  to authenticated
  with check (
    employee_id = (select auth.uid())
    and status = 'Submitted'
    and exists (
      select 1
      from public.trips t
      where t.id = claims.trip_id
        and t.employee_id = (select auth.uid())
    )
  );

create policy claims_update_own_submitted
  on public.claims
  for update
  to authenticated
  using (
    employee_id = (select auth.uid())
    and status = 'Submitted'
  )
  with check (
    employee_id = (select auth.uid())
    and status = 'Submitted'
    and exists (
      select 1
      from public.trips t
      where t.id = claims.trip_id
        and t.employee_id = (select auth.uid())
    )
  );

create policy claim_reviews_select_visible_claim
  on public.claim_reviews
  for select
  to authenticated
  using (
    exists (
      select 1
      from public.claims c
      where c.id = claim_reviews.claim_id
    )
  );

revoke all on table
  public.profiles,
  public.trips,
  public.claims,
  public.expense_policies,
  public.claim_reviews
from anon, authenticated;

grant select on table
  public.profiles,
  public.trips,
  public.claims,
  public.expense_policies,
  public.claim_reviews
to authenticated;

grant insert (employee_id, trip_id, category, amount, expense_date, description, receipt_path, status)
  on public.claims to authenticated;

grant update (trip_id, category, amount, expense_date, description, receipt_path, updated_at)
  on public.claims to authenticated;

alter table public.claim_reviews
  add column if not exists previous_status text,
  add column if not exists new_status text,
  add column if not exists action text;

update public.claim_reviews
set previous_status = coalesce(previous_status, 'Submitted'),
    new_status = coalesce(new_status, decision),
    action = coalesce(action, lower(decision))
where previous_status is null or new_status is null or action is null;

alter table public.claim_reviews
  alter column previous_status set not null,
  alter column new_status set not null,
  alter column action set not null;

drop function if exists public.review_claim(uuid, uuid, text, text);
drop function if exists public.review_claim(uuid, text, text);

create function public.review_claim(
  p_claim_id uuid,
  p_decision text,
  p_comment text default null
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_actor_id uuid := auth.uid();
  v_reviewer public.profiles%rowtype;
  v_claim public.claims%rowtype;
  v_updated public.claims%rowtype;
  v_review public.claim_reviews%rowtype;
  v_limit numeric(10, 2);
  v_clean_comment text;
begin
  if v_actor_id is null then
    raise exception 'UNAUTHORIZED: Authentication required' using errcode = 'P0001';
  end if;

  if p_decision is null or p_decision not in ('Approved', 'Rejected') then
    raise exception 'VALIDATION_ERROR: Decision must be Approved or Rejected'
      using errcode = 'P0001';
  end if;

  v_clean_comment := nullif(trim(coalesce(p_comment, '')), '');
  if p_decision = 'Rejected' and v_clean_comment is null then
    raise exception 'VALIDATION_ERROR: Comment is required when rejecting a claim'
      using errcode = 'P0001';
  end if;

  select * into v_reviewer
  from public.profiles
  where id = v_actor_id;

  if not found or v_reviewer.role <> 'finance_reviewer' then
    raise exception 'FORBIDDEN_ROLE: Only finance reviewers can review claims'
      using errcode = 'P0001';
  end if;

  select * into v_claim
  from public.claims
  where id = p_claim_id
  for update;

  if not found then
    raise exception 'NOT_FOUND: Claim not found' using errcode = 'P0001';
  end if;

  if v_claim.employee_id = v_actor_id then
    raise exception 'SELF_APPROVAL: You cannot approve your own claim'
      using errcode = 'P0001';
  end if;

  if v_claim.status <> 'Submitted' then
    raise exception 'CONFLICT_STATE: Claim has already been decided'
      using errcode = 'P0001';
  end if;

  if p_decision = 'Approved' then
    if nullif(trim(coalesce(v_claim.receipt_path, '')), '') is null then
      raise exception 'CONFLICT_RECEIPT: Receipt required' using errcode = 'P0001';
    end if;

    select limit_amount into v_limit
    from public.expense_policies
    where category = v_claim.category;

    if v_limit is null or v_claim.amount > v_limit then
      raise exception 'CONFLICT_LIMIT: Amount exceeds the % limit of Rs %',
        v_claim.category,
        trim(to_char(coalesce(v_limit, 0), 'FM999999990.##'))
        using errcode = 'P0001';
    end if;
  end if;

  update public.claims
  set status = p_decision,
      updated_at = now()
  where id = p_claim_id
  returning * into v_updated;

  insert into public.claim_reviews (
    claim_id, reviewer_id, decision, comment,
    previous_status, new_status, action, created_at
  )
  values (
    p_claim_id, v_actor_id, p_decision, v_clean_comment,
    'Submitted', p_decision, lower(p_decision), now()
  )
  returning * into v_review;

  return jsonb_build_object(
    'claim', to_jsonb(v_updated),
    'review', to_jsonb(v_review)
  );
end;
$$;

revoke all on function public.review_claim(uuid, text, text) from public, anon, service_role;
grant execute on function public.review_claim(uuid, text, text) to authenticated;
