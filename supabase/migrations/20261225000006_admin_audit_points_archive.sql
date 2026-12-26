-- 006: Admin audit log, thank-you points, claim resolution notes, and 60-day auto-archive fields.

-- 1. Thank-you points on profiles (protected from client self-modification)
alter table public.profiles
  add column if not exists thank_you_points integer not null default 0 check (thank_you_points >= 0);

create or replace function public.prevent_profile_privilege_escalation()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if (
    new.role is distinct from old.role
    or new.blocked is distinct from old.blocked
    or new.thank_you_points is distinct from old.thank_you_points
  ) then
    if current_user <> 'service_role' and not public.is_admin() then
      raise exception 'Only administrators may modify role, blocked status, or thank-you points'
        using errcode = '42501';
    end if;
  end if;
  return new;
end;
$$;

-- 2. Claim resolution note for admin review decisions
alter table public.claims
  add column if not exists resolution_note text not null default '' check (char_length(resolution_note) <= 1000);

-- 3. Auto-archive tracking and 'archived' status on items
alter table public.items
  drop constraint if exists items_status_check;

alter table public.items
  add constraint items_status_check
  check (status in ('open', 'matched', 'claimed', 'returned', 'closed', 'archived'));

alter table public.items
  add column if not exists archive_warned_at timestamptz,
  add column if not exists archived_at timestamptz;

-- 4. Report resolution tracking
alter table public.reports
  add column if not exists status text not null default 'open' check (status in ('open', 'resolved', 'dismissed')),
  add column if not exists resolved_by uuid references public.profiles(id) on delete set null,
  add column if not exists resolution_note text not null default '' check (char_length(resolution_note) <= 1000);

-- 5. Admin audit log table
create table if not exists public.admin_audit_logs (
  id uuid primary key default gen_random_uuid(),
  admin_id uuid not null references public.profiles(id) on delete cascade,
  action text not null check (char_length(trim(action)) > 0 and char_length(action) <= 80),
  target_type text not null check (char_length(trim(target_type)) > 0 and char_length(target_type) <= 40),
  target_id text not null check (char_length(trim(target_id)) > 0 and char_length(target_id) <= 120),
  note text not null default '' check (char_length(note) <= 1000),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_admin_audit_logs_created on public.admin_audit_logs (created_at desc);

alter table public.admin_audit_logs enable row level security;

revoke all on public.admin_audit_logs from public, anon, authenticated;
grant all on public.admin_audit_logs to service_role;
grant select on public.admin_audit_logs to authenticated;

create policy "admin_audit_logs_select_admin_only"
  on public.admin_audit_logs for select
  to authenticated
  using (public.is_admin());
