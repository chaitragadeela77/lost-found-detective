-- 008: Optional Supabase Auth Hook ("Before User Created") to reject disallowed
-- email domains cleanly before creating an auth.users row.
-- Enable in Supabase Dashboard -> Authentication -> Hooks -> Before User Created
-- by selecting public.before_user_created_hook.

create or replace function public.before_user_created_hook(event jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  user_email text;
  email_domain text;
begin
  user_email := lower(trim(coalesce(event -> 'user' ->> 'email', '')));
  email_domain := split_part(user_email, '@', 2);

  if exists (select 1 from public.allowed_domains) then
    if email_domain = '' or not exists (
      select 1 from public.allowed_domains d where d.domain = email_domain
    ) then
      return jsonb_build_object(
        'error',
        jsonb_build_object(
          'http_code', 403,
          'message', 'Sign-up is restricted to approved campus email domains.'
        )
      );
    end if;
  end if;

  return '{}'::jsonb;
end;
$$;

grant usage on schema public to supabase_auth_admin;
grant execute on function public.before_user_created_hook(jsonb) to supabase_auth_admin;
revoke execute on function public.before_user_created_hook(jsonb) from public, anon, authenticated;
