-- 0001_initial.sql
-- Travel & Expense Review System: first version of the database.
-- Tables: profiles, trips (parent), expense_policies, claims (main record), claim_reviews (history).
--
-- Restored on Day 19 from the Analysis branch (commit 029a98a,
-- Week 2/Day 8/supabase/migrations/0001_initial.sql) so that a new project can be
-- built from supabase/migrations alone. The statements are unchanged from Day 8.
-- The dev project already has this schema (applied on Day 8): never run it there again.
-- The Day 8 seed (Priya, Arjun, Meena) is development data and is not part of any
-- migration; production uses supabase/production/demo-data.sql instead.

-- People: employees who submit claims and finance reviewers who decide on them.
create table profiles (
  id          uuid primary key default gen_random_uuid(),
  full_name   text not null,
  email       text not null unique,
  role        text not null check (role in ('employee', 'finance_reviewer')),
  created_at  timestamptz not null default now()
);

-- A trip belongs to the employee who took it. Claims are filed against a trip.
create table trips (
  id           uuid primary key default gen_random_uuid(),
  employee_id  uuid not null references profiles(id),
  name         text not null,
  start_date   date not null,
  end_date     date not null,
  created_at   timestamptz not null default now(),
  check (end_date >= start_date)
);

-- The policy: the most one claim can be for each category (rupees).
create table expense_policies (
  category      text primary key,
  limit_amount  numeric(10,2) not null check (limit_amount > 0)
);

-- The main record. The database creates the claim id when the row is inserted.
create table claims (
  id            uuid primary key default gen_random_uuid(),
  trip_id       uuid not null references trips(id),
  employee_id   uuid not null references profiles(id),
  category      text not null references expense_policies(category),
  amount        numeric(10,2) not null check (amount > 0),
  expense_date  date not null,
  description   text not null,
  receipt_path  text,  -- empty until a receipt is uploaded
  status        text not null default 'Submitted'
                check (status in ('Submitted', 'Approved', 'Rejected')),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- Review history: one row for every approve or reject decision.
create table claim_reviews (
  id           uuid primary key default gen_random_uuid(),
  claim_id     uuid not null references claims(id) on delete cascade,
  reviewer_id  uuid not null references profiles(id),
  decision     text not null check (decision in ('Approved', 'Rejected')),
  comment      text,
  created_at   timestamptz not null default now()
);

-- Indexes for the lookups the screens use.
create index idx_trips_employee on trips(employee_id);
create index idx_claims_employee on claims(employee_id);
create index idx_claims_trip on claims(trip_id);
-- Supports the reviewer queue: Submitted claims, oldest first.
create index idx_claims_status_created on claims(status, created_at);
create index idx_claim_reviews_claim on claim_reviews(claim_id);

-- Rules that need other rows are enforced later in the API, inside a transaction:
--   * the claim amount must be within the category limit before approval
--   * a reviewer must not approve their own claim
--   * the claim status and its review row must change together
