-- Read-only schema fingerprint of the application objects. Changes nothing.
--
-- Run it in the SQL Editor and compare the result with the fingerprint of a fresh
-- build from supabase/migrations (Day 19 evidence, schema-fingerprint-fresh-build.csv).
-- They should be identical: then the project has exactly the schema, RLS policies,
-- grants and functions the migrations create. Any difference is a missing or extra
-- migration step.
-- It contains no row data, keys or user details, so the CSV can go in evidence.

with app_tables as (
  select c.oid, c.relname
  from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public'
    and c.relkind = 'r'
    and c.relname in ('profiles', 'trips', 'expense_policies', 'claims', 'claim_reviews')
)
select * from (
  -- Tables and whether row level security is on.
  select 'table' as kind, t.relname as object,
         'rls=' || c.relrowsecurity || ' force_rls=' || c.relforcerowsecurity as detail
  from app_tables t join pg_class c on c.oid = t.oid

  union all
  -- Columns: type, nullability and default.
  select 'column', t.relname || '.' || a.attname,
         format_type(a.atttypid, a.atttypmod)
           || case when a.attnotnull then ' not null' else '' end
           || coalesce(' default ' || pg_get_expr(d.adbin, d.adrelid), '')
  from app_tables t
  join pg_attribute a on a.attrelid = t.oid and a.attnum > 0 and not a.attisdropped
  left join pg_attrdef d on d.adrelid = t.oid and d.adnum = a.attnum

  union all
  -- Primary keys, foreign keys, unique and check constraints.
  select 'constraint', t.relname || '.' || con.conname, pg_get_constraintdef(con.oid)
  from app_tables t join pg_constraint con on con.conrelid = t.oid

  union all
  -- Indexes.
  select 'index', i.tablename || '.' || i.indexname, i.indexdef
  from pg_indexes i
  where i.schemaname = 'public'
    and i.tablename in (select relname from app_tables)

  union all
  -- Row level security policies.
  select 'policy', p.tablename || '.' || p.policyname,
         p.cmd || ' to ' || array_to_string(p.roles, ',')
           || ' using (' || coalesce(p.qual, '') || ')'
           || ' check (' || coalesce(p.with_check, '') || ')'
  from pg_policies p
  where p.schemaname = 'public'
    and p.tablename in (select relname from app_tables)

  union all
  -- Table privileges of the API roles.
  select 'table_grant', g.table_name || ' ' || g.grantee,
         string_agg(g.privilege_type, ',' order by g.privilege_type)
  from information_schema.role_table_grants g
  where g.table_schema = 'public'
    and g.table_name in (select relname from app_tables)
    and g.grantee in ('anon', 'authenticated')
  group by g.table_name, g.grantee

  union all
  -- Column privileges of the API roles (claims insert/update grants).
  select 'column_grant', g.table_name || ' ' || g.grantee || ' ' || g.privilege_type,
         string_agg(g.column_name, ',' order by g.column_name)
  from information_schema.column_privileges g
  where g.table_schema = 'public'
    and g.table_name in (select relname from app_tables)
    and g.grantee in ('anon', 'authenticated')
    and g.privilege_type in ('INSERT', 'UPDATE')
    and not exists (  -- skip columns already covered by a table-wide grant
      select 1 from information_schema.role_table_grants t
      where t.table_schema = g.table_schema and t.table_name = g.table_name
        and t.grantee = g.grantee and t.privilege_type = g.privilege_type
    )
  group by g.table_name, g.grantee, g.privilege_type

  union all
  -- Application functions: arguments, security definer, settings and who may call them.
  select 'function', p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')',
         'security_definer=' || p.prosecdef
           || ' config=' || coalesce(array_to_string(p.proconfig, ';'), '')
           || ' anon=' || has_function_privilege('anon', p.oid, 'execute')
           || ' authenticated=' || has_function_privilege('authenticated', p.oid, 'execute')
  from pg_proc p
  join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public'
    and p.proname in ('review_claim', 'handle_new_auth_user', 'claim_display_names', 'claim_reviewer_names')

  union all
  -- The sign-up trigger that creates an employee profile.
  select 'trigger', 'auth.users.' || tg.tgname, pg_get_triggerdef(tg.oid)
  from pg_trigger tg
  where tg.tgrelid = 'auth.users'::regclass and not tg.tgisinternal
    and tg.tgname = 'on_auth_user_created'
) fingerprint
order by kind, object;
