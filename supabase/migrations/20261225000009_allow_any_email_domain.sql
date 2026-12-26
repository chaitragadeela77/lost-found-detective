-- 009: Allow sign-up with any valid email address (remove allowed_domains restriction).
-- Does not modify earlier migrations; replaces trigger/hook functions in place.

-- 1. Update handle_new_user() to create profiles for any valid email address
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  user_email text;
  display_name text;
begin
  user_email := lower(trim(coalesce(new.email, '')));
  display_name := coalesce(
    nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''),
    nullif(trim(new.raw_user_meta_data ->> 'name'), ''),
    split_part(user_email, '@', 1)
  );

  insert into public.profiles (id, email, name)
  values (new.id, user_email, left(display_name, 120))
  on conflict (id) do update
    set email = excluded.email;

  return new;
end;
$$;

-- 2. Update before_user_created_hook() to allow all valid email domains
-- (Kept as a no-op allow hook so existing Dashboard hook bindings do not break.)
create or replace function public.before_user_created_hook(event jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
begin
  return '{}'::jsonb;
end;
$$;

grant usage on schema public to supabase_auth_admin;
grant execute on function public.before_user_created_hook(jsonb) to supabase_auth_admin;
revoke execute on function public.before_user_created_hook(jsonb) from public, anon, authenticated;
