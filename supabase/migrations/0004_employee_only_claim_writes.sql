-- Finance reviewers may read claims and use the review RPC, but cannot create or edit claims.
drop policy if exists claims_insert_own_submitted on public.claims;
create policy claims_insert_own_submitted
  on public.claims
  for insert
  to authenticated
  with check (
    employee_id = (select auth.uid())
    and status = 'Submitted'
    and exists (
      select 1
      from public.profiles p
      where p.id = (select auth.uid())
        and p.role = 'employee'
    )
    and exists (
      select 1
      from public.trips t
      where t.id = claims.trip_id
        and t.employee_id = (select auth.uid())
    )
  );

drop policy if exists claims_update_own_submitted on public.claims;
create policy claims_update_own_submitted
  on public.claims
  for update
  to authenticated
  using (
    employee_id = (select auth.uid())
    and status = 'Submitted'
    and exists (
      select 1
      from public.profiles p
      where p.id = (select auth.uid())
        and p.role = 'employee'
    )
  )
  with check (
    employee_id = (select auth.uid())
    and status = 'Submitted'
    and exists (
      select 1
      from public.profiles p
      where p.id = (select auth.uid())
        and p.role = 'employee'
    )
    and exists (
      select 1
      from public.trips t
      where t.id = claims.trip_id
        and t.employee_id = (select auth.uid())
    )
  );
