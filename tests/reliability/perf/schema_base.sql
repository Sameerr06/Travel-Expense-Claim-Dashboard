-- Day 18 disposable database: base tables plus the small Supabase pieces the
-- project migrations expect. Runs only against a throwaway local PostgreSQL.
--
-- The base tables are not in supabase/migrations (the first versioned file is
-- 0002), so they are rebuilt here from the Day 8 schema (Week 2/Day 8/docs) and
-- the Day 16 test schema. The secondary indexes at the end are copied from the
-- live project (pg_indexes, read in the Supabase SQL Editor on 2026-12-16), so
-- the baseline measures the same plans the real database can use. Migrations
-- 0002-0005 and 0007 (already applied in the live project) are applied on top.

-- Supabase roles and auth helpers (stand-ins, no passwords, no login).
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'service_role') then
    create role service_role nologin bypassrls;
  end if;
end
$$;

create schema if not exists auth;

create table auth.users (
  id uuid primary key,
  email text,
  raw_user_meta_data jsonb
);

-- Same lookup order as Supabase's auth.uid().
create or replace function auth.uid()
returns uuid
language sql
stable
as $$
  select nullif(
    coalesce(
      current_setting('request.jwt.claim.sub', true),
      (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')
    ),
    ''
  )::uuid
$$;

grant usage on schema auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
grant usage on schema public to anon, authenticated, service_role;

-- Base application tables (Day 8 model).
create table public.profiles (
  id uuid primary key,
  full_name text not null,
  email text unique,
  role text not null check (role in ('employee', 'finance_reviewer'))
);

create table public.trips (
  id uuid primary key default gen_random_uuid(),
  employee_id uuid not null references public.profiles(id),
  name text not null,
  start_date date not null,
  end_date date not null,
  check (end_date >= start_date)
);

create table public.expense_policies (
  category text primary key,
  limit_amount numeric(10, 2) not null check (limit_amount > 0)
);

create table public.claims (
  id uuid primary key default gen_random_uuid(),
  trip_id uuid not null references public.trips(id),
  employee_id uuid not null references public.profiles(id),
  category text not null references public.expense_policies(category),
  amount numeric(10, 2) not null check (amount > 0),
  expense_date date not null,
  description text not null check (length(trim(description)) between 1 and 500),
  receipt_path text,
  status text not null default 'Submitted'
    check (status in ('Submitted', 'Approved', 'Rejected')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.claim_reviews (
  id uuid primary key default gen_random_uuid(),
  claim_id uuid not null references public.claims(id),
  reviewer_id uuid not null references public.profiles(id),
  decision text not null check (decision in ('Approved', 'Rejected')),
  comment text,
  created_at timestamptz not null default now()
);

-- Secondary indexes that exist in the live project (base schema, not in any
-- versioned migration). Same names and columns as pg_indexes shows there.
create index idx_trips_employee on public.trips (employee_id);
create index idx_claims_employee on public.claims (employee_id);
create index idx_claims_status_created on public.claims (status, created_at);
create index idx_claims_trip on public.claims (trip_id);
create index idx_claim_reviews_claim on public.claim_reviews (claim_id);
