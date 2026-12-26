-- 005: Handover session fields, follow-up tracking, and Supabase Realtime publication.

alter table public.sessions
  add column if not exists handover_code_expires_at timestamptz,
  add column if not exists handover_attempts integer not null default 0 check (handover_attempts >= 0),
  add column if not exists pickup_proposed_by uuid references public.profiles(id) on delete set null,
  add column if not exists pickup_accepted boolean not null default false,
  add column if not exists last_message_at timestamptz,
  add column if not exists reminder_sent_at timestamptz,
  add column if not exists escalated_at timestamptz;

-- Enable Supabase Realtime for private session messages and user notifications
do $$
begin
  if not exists (
    select 1 from pg_publication_tables
    where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'messages'
  ) then
    alter publication supabase_realtime add table public.messages;
  end if;

  if not exists (
    select 1 from pg_publication_tables
    where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'notifications'
  ) then
    alter publication supabase_realtime add table public.notifications;
  end if;
end
$$;
