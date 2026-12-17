-- One-time practice setup only. Run after creating the practice Auth user.
-- Verify the UUID/email below and replace the project-ref confirmation.
DO $provision$
DECLARE
    confirmed_project_ref text := 'rtkmrahczkhjphmkfsbx';
    expected_project_ref constant text := 'rtkmrahczkhjphmkfsbx';
    old_user_id constant uuid := '11111111-1111-4111-8111-111111111111';
    new_user_id uuid := '375ee043-2c29-47ca-b264-04828b99baa1';
    seed_email constant text := 'priya@example.com';
    new_email text := 'priya@example.com';
    old_profile public.profiles%ROWTYPE;
    staged_email text;
    moved_trips integer;
    moved_claims integer;
BEGIN
    IF confirmed_project_ref <> expected_project_ref THEN
        RAISE EXCEPTION
            'Project confirmation must match %; no data was changed',
            expected_project_ref;
    END IF;

    IF new_user_id = '00000000-0000-0000-0000-000000000000'
       OR new_user_id = old_user_id
       OR new_email = 'REPLACE_WITH_AUTH_EMAIL' THEN
        RAISE EXCEPTION 'Replace new_user_id and new_email with the new Auth user details';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM auth.users
        WHERE id = new_user_id
          AND lower(email) = lower(new_email)
    ) THEN
        RAISE EXCEPTION
            'Create the Auth user for % first and copy its UUID into new_user_id',
            new_email;
    END IF;

    SELECT *
    INTO old_profile
    FROM public.profiles
    WHERE id = old_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Seed profile % was not found', old_user_id;
    END IF;

    IF lower(old_profile.email) IS DISTINCT FROM lower(seed_email)
       OR old_profile.role IS DISTINCT FROM 'employee' THEN
        RAISE EXCEPTION
            'Seed profile does not match the expected practice employee';
    END IF;

    IF EXISTS (SELECT 1 FROM public.profiles WHERE id = new_user_id) THEN
        RAISE EXCEPTION 'A profile already exists for Auth user %', new_user_id;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM public.claim_reviews
        WHERE reviewer_id = old_user_id
    ) THEN
        RAISE EXCEPTION
            'Seed profile is referenced as a reviewer; review rows were not reassigned';
    END IF;

    staged_email := '__practice_relink__' || new_user_id::text || '@invalid.example';

    INSERT INTO public.profiles (id, full_name, email, role, created_at)
    VALUES (
        new_user_id,
        old_profile.full_name,
        staged_email,
        old_profile.role,
        old_profile.created_at
    );

    UPDATE public.trips
    SET employee_id = new_user_id
    WHERE employee_id = old_user_id;
    GET DIAGNOSTICS moved_trips = ROW_COUNT;

    UPDATE public.claims
    SET employee_id = new_user_id
    WHERE employee_id = old_user_id;
    GET DIAGNOSTICS moved_claims = ROW_COUNT;

    DELETE FROM public.profiles
    WHERE id = old_user_id;

    UPDATE public.profiles
    SET email = new_email
    WHERE id = new_user_id;

    RAISE NOTICE
        'Linked % (%); reassigned % trips and % claims',
        new_email,
        new_user_id,
        moved_trips,
        moved_claims;
END
$provision$;
