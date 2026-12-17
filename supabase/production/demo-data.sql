-- Production demo data: the minimum fictional records for the Day 19 smoke test.
-- Run once in the PRODUCTION project's SQL Editor, after migrations 0001-0007.
-- This is not a migration and must never be run in the dev project.
--
-- Before running:
--   1. In Authentication > Users, add two users with "Auto Confirm User" ticked
--      and passwords you choose (never write them here or in evidence):
--        demo.employee@example.com   (sign-up trigger gives the employee role)
--        demo.reviewer@example.com   (this script makes it finance_reviewer)
--   2. Replace REPLACE_WITH_PRODUCTION_PROJECT_REF below with the reference shown
--      in the dashboard URL (https://supabase.com/dashboard/project/<ref>).
--
-- What it does (safe to run again; nothing is duplicated):
--   * adds the three expense categories and limits used since Day 8
--   * sets the demo reviewer's role to finance_reviewer
--   * adds one fictional trip for the demo employee (employees cannot create
--     trips in the app, so a claim needs one)

DO $demo$
DECLARE
    confirmed_project_ref text := 'REPLACE_WITH_PRODUCTION_PROJECT_REF';
    dev_project_ref constant text := 'rtkmrahczkhjphmkfsbx';
    employee_email constant text := 'demo.employee@example.com';
    reviewer_email constant text := 'demo.reviewer@example.com';
    v_employee_id uuid;
    v_reviewer_id uuid;
BEGIN
    IF confirmed_project_ref = 'REPLACE_WITH_PRODUCTION_PROJECT_REF' THEN
        RAISE EXCEPTION 'Type the production project reference into confirmed_project_ref first; no data was changed';
    END IF;
    IF confirmed_project_ref = dev_project_ref THEN
        RAISE EXCEPTION 'This is the dev project reference; demo data belongs in production only. No data was changed';
    END IF;
    -- Second guard: the Day 8 development seed must not be in this database.
    IF EXISTS (SELECT 1 FROM public.profiles WHERE id = '11111111-1111-4111-8111-111111111111') THEN
        RAISE EXCEPTION 'Development seed data found: this looks like the dev project. No data was changed';
    END IF;

    SELECT p.id INTO v_employee_id
    FROM public.profiles p JOIN auth.users u ON u.id = p.id
    WHERE lower(u.email) = employee_email;
    SELECT p.id INTO v_reviewer_id
    FROM public.profiles p JOIN auth.users u ON u.id = p.id
    WHERE lower(u.email) = reviewer_email;
    IF v_employee_id IS NULL OR v_reviewer_id IS NULL THEN
        RAISE EXCEPTION 'Create both demo users (% and %) in Authentication > Users first; no data was changed',
            employee_email, reviewer_email;
    END IF;

    INSERT INTO public.expense_policies (category, limit_amount) VALUES
        ('Meals',   1500.00),
        ('Travel',  5000.00),
        ('Lodging', 4000.00)
    ON CONFLICT (category) DO NOTHING;

    UPDATE public.profiles SET role = 'finance_reviewer'
    WHERE id = v_reviewer_id AND role <> 'finance_reviewer';

    INSERT INTO public.trips (employee_id, name, start_date, end_date)
    SELECT v_employee_id, 'Demo Client Visit (fictional)', DATE '2026-12-15', DATE '2026-12-17'
    WHERE NOT EXISTS (
        SELECT 1 FROM public.trips t
        WHERE t.employee_id = v_employee_id AND t.name = 'Demo Client Visit (fictional)'
    );

    RAISE NOTICE 'Demo data ready: % policies, employee role %, reviewer role %, % demo trip(s)',
        (SELECT count(*) FROM public.expense_policies),
        (SELECT role FROM public.profiles WHERE id = v_employee_id),
        (SELECT role FROM public.profiles WHERE id = v_reviewer_id),
        (SELECT count(*) FROM public.trips t WHERE t.employee_id = v_employee_id);
END
$demo$;
