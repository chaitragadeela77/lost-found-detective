-- 002: Row Level Security, explicit GRANTs, privilege guards, and domain-restricted signup trigger.

-- Helper functions (SECURITY DEFINER with pinned search_path)
create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.profiles p
    where p.id = auth.uid()
      and p.role = 'admin'
      and p.blocked = false
  );
$$;

create or replace function public.is_not_blocked()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.profiles p
    where p.id = auth.uid()
      and p.blocked = false
  );
$$;

create or replace function public.is_session_participant(target_session_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.sessions s
    where s.id = target_session_id
      and (s.finder_id = auth.uid() or s.owner_id = auth.uid())
  );
$$;

-- Prevent users from changing their own role or blocked flag via client updates
create or replace function public.prevent_profile_privilege_escalation()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if (new.role is distinct from old.role or new.blocked is distinct from old.blocked) then
    if current_user <> 'service_role' and not public.is_admin() then
      raise exception 'Only administrators may modify role or blocked status'
        using errcode = '42501';
    end if;
  end if;
  return new;
end;
$$;

create trigger trg_profiles_prevent_privilege_escalation
  before update on public.profiles
  for each row
  execute function public.prevent_profile_privilege_escalation();

-- Auto-create profile on auth.users signup and enforce allowed_domains when configured
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  user_email text;
  email_domain text;
  display_name text;
begin
  user_email := lower(trim(coalesce(new.email, '')));
  email_domain := split_part(user_email, '@', 2);

  if exists (select 1 from public.allowed_domains) then
    if email_domain = '' or not exists (
      select 1 from public.allowed_domains d where d.domain = email_domain
    ) then
      raise exception 'Email domain "%" is not allowed on this campus platform', email_domain
        using errcode = '42501';
    end if;
  end if;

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

create trigger trg_auth_users_create_profile
  after insert on auth.users
  for each row
  execute function public.handle_new_user();

-- ============================================================================
-- Enable Row Level Security on EVERY table
-- ============================================================================
alter table public.allowed_domains enable row level security;
alter table public.profiles enable row level security;
alter table public.items enable row level security;
alter table public.item_private enable row level security;
alter table public.item_images enable row level security;
alter table public.matches enable row level security;
alter table public.claims enable row level security;
alter table public.claim_questions enable row level security;
alter table public.sessions enable row level security;
alter table public.messages enable row level security;
alter table public.notifications enable row level security;
alter table public.agent_events enable row level security;
alter table public.jobs enable row level security;
alter table public.reports enable row level security;

-- ============================================================================
-- Explicit GRANTs (least privilege: revoke all from public/anon/authenticated first)
-- ============================================================================
revoke all on all tables in schema public from public, anon, authenticated;

-- Backend-only tables: service_role only (no anon/authenticated grants)
grant all on public.item_private to service_role;
grant all on public.claim_questions to service_role;
grant all on public.jobs to service_role;

-- Service role full access on all application tables
grant all on public.allowed_domains to service_role;
grant all on public.profiles to service_role;
grant all on public.items to service_role;
grant all on public.item_images to service_role;
grant all on public.matches to service_role;
grant all on public.claims to service_role;
grant all on public.sessions to service_role;
grant all on public.messages to service_role;
grant all on public.notifications to service_role;
grant all on public.agent_events to service_role;
grant all on public.reports to service_role;

-- Authenticated user grants (guarded by RLS policies below)
grant select on public.allowed_domains to authenticated;
grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on public.items to authenticated;
grant select, insert, delete on public.item_images to authenticated;
grant select on public.matches to authenticated;
grant select on public.claims to authenticated;
grant select on public.sessions to authenticated;
grant select, insert on public.messages to authenticated;
grant select, update on public.notifications to authenticated;
grant select on public.agent_events to authenticated;
grant select, insert on public.reports to authenticated;

-- ============================================================================
-- RLS Policies
-- ============================================================================

-- allowed_domains: admins can manage; authenticated can read
create policy "allowed_domains_select_authenticated"
  on public.allowed_domains for select
  to authenticated
  using (true);

create policy "allowed_domains_admin_all"
  on public.allowed_domains for all
  to authenticated
  using (public.is_admin())
  with check (public.is_admin());

-- profiles: users can read and update only their own profile; admins can read/update all
create policy "profiles_select_self_or_admin"
  on public.profiles for select
  to authenticated
  using (auth.uid() = id or public.is_admin());

create policy "profiles_update_self_or_admin"
  on public.profiles for update
  to authenticated
  using (auth.uid() = id or public.is_admin())
  with check (
    (auth.uid() = id and public.is_not_blocked())
    or public.is_admin()
  );

-- items: logged-in non-blocked users can browse items; users edit/delete only their own
create policy "items_select_authenticated"
  on public.items for select
  to authenticated
  using (public.is_not_blocked() or public.is_admin());

create policy "items_insert_owner"
  on public.items for insert
  to authenticated
  with check (owner_id = auth.uid() and public.is_not_blocked());

create policy "items_update_owner_or_admin"
  on public.items for update
  to authenticated
  using ((owner_id = auth.uid() and public.is_not_blocked()) or public.is_admin())
  with check ((owner_id = auth.uid() and public.is_not_blocked()) or public.is_admin());

create policy "items_delete_owner_or_admin"
  on public.items for delete
  to authenticated
  using ((owner_id = auth.uid() and public.is_not_blocked()) or public.is_admin());

-- item_private: NO policies for anon/authenticated (backend service_role only)

-- item_images: logged-in non-blocked users can view metadata; only item owner/admin can mutate
create policy "item_images_select_authenticated"
  on public.item_images for select
  to authenticated
  using (public.is_not_blocked() or public.is_admin());

create policy "item_images_insert_owner"
  on public.item_images for insert
  to authenticated
  with check (
    public.is_not_blocked()
    and exists (
      select 1 from public.items i
      where i.id = item_id and i.owner_id = auth.uid()
    )
  );

create policy "item_images_delete_owner_or_admin"
  on public.item_images for delete
  to authenticated
  using (
    public.is_admin()
    or (
      public.is_not_blocked()
      and exists (
        select 1 from public.items i
        where i.id = item_id and i.owner_id = auth.uid()
      )
    )
  );

-- matches: visible only to the two item owners and admins
create policy "matches_select_participants_or_admin"
  on public.matches for select
  to authenticated
  using (
    public.is_admin()
    or exists (
      select 1
      from public.items i
      where (i.id = lost_item_id or i.id = found_item_id)
        and i.owner_id = auth.uid()
    )
  );

-- claims: visible only to claimant, match finder, and admins
create policy "claims_select_participants_or_admin"
  on public.claims for select
  to authenticated
  using (
    public.is_admin()
    or claimant_id = auth.uid()
    or exists (
      select 1
      from public.matches m
      join public.items i on i.id = m.found_item_id
      where m.id = match_id
        and i.owner_id = auth.uid()
    )
  );

-- claim_questions: NO policies for anon/authenticated (backend service_role only)

-- sessions: visible only to the two participants (finder_id, owner_id) and admins
create policy "sessions_select_participants_or_admin"
  on public.sessions for select
  to authenticated
  using (
    finder_id = auth.uid()
    or owner_id = auth.uid()
    or public.is_admin()
  );

-- messages: visible only to the two session participants and admins
create policy "messages_select_participants_or_admin"
  on public.messages for select
  to authenticated
  using (
    public.is_session_participant(session_id)
    or public.is_admin()
  );

create policy "messages_insert_participant"
  on public.messages for insert
  to authenticated
  with check (
    sender_id = auth.uid()
    and public.is_not_blocked()
    and public.is_session_participant(session_id)
  );

-- notifications: users read and mark-read only their own notifications
create policy "notifications_select_owner"
  on public.notifications for select
  to authenticated
  using (user_id = auth.uid() or public.is_admin());

create policy "notifications_update_owner"
  on public.notifications for update
  to authenticated
  using (user_id = auth.uid() or public.is_admin())
  with check (user_id = auth.uid() or public.is_admin());

-- agent_events: visible only to owners of the associated item or match, and admins
create policy "agent_events_select_owner_or_admin"
  on public.agent_events for select
  to authenticated
  using (
    public.is_admin()
    or (
      item_id is not null
      and exists (
        select 1 from public.items i
        where i.id = item_id and i.owner_id = auth.uid()
      )
    )
    or (
      match_id is not null
      and exists (
        select 1
        from public.matches m
        join public.items i on (i.id = m.lost_item_id or i.id = m.found_item_id)
        where m.id = match_id and i.owner_id = auth.uid()
      )
    )
  );

-- jobs: NO policies for anon/authenticated (backend service_role only)

-- reports: users see only their own reports; admins see all
create policy "reports_select_owner_or_admin"
  on public.reports for select
  to authenticated
  using (reporter_id = auth.uid() or public.is_admin());

create policy "reports_insert_authenticated"
  on public.reports for insert
  to authenticated
  with check (reporter_id = auth.uid() and public.is_not_blocked());
