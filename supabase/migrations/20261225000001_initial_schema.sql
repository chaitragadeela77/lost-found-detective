-- 001: Initial schema for Lost & Found Detective
-- Creates extensions, core tables, constraints, triggers, and pgvector HNSW indexes.

-- Extensions
create extension if not exists pgcrypto with schema extensions;
create extension if not exists vector with schema extensions;

-- Shared updated_at trigger function
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- 1. allowed_domains: campus email domains permitted to sign in
create table public.allowed_domains (
  domain text primary key check (domain = lower(trim(domain)) and char_length(domain) > 2),
  created_at timestamptz not null default now()
);

-- 2. profiles: 1-to-1 with auth.users
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null default '',
  name text not null default '' check (char_length(name) <= 120),
  department text not null default '' check (char_length(department) <= 120),
  role text not null default 'student' check (role in ('student', 'admin')),
  blocked boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row
  execute function public.set_updated_at();

-- 3. items: public-facing lost and found listings
create table public.items (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  kind text not null check (kind in ('lost', 'found')),
  status text not null default 'open' check (status in ('open', 'matched', 'claimed', 'returned', 'closed')),
  category text not null check (char_length(trim(category)) > 0 and char_length(category) <= 64),
  title text not null check (char_length(trim(title)) >= 3 and char_length(title) <= 160),
  description text not null default '' check (char_length(description) <= 2000),
  colour text not null default '' check (char_length(colour) <= 64),
  brand text not null default '' check (char_length(brand) <= 80),
  occurred_from timestamptz,
  occurred_to timestamptz,
  lat double precision check (lat is null or (lat >= -90 and lat <= 90)),
  lng double precision check (lng is null or (lng >= -180 and lng <= 180)),
  place_name text not null default '' check (char_length(place_name) <= 160),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint items_occurred_window_valid check (
    occurred_from is null or occurred_to is null or occurred_from <= occurred_to
  )
);

create index idx_items_owner_id on public.items (owner_id);
create index idx_items_kind_status_created on public.items (kind, status, created_at desc);

create trigger trg_items_updated_at
  before update on public.items
  for each row
  execute function public.set_updated_at();

-- 4. item_private: backend-only secret verification details, AI attributes, and embeddings
create table public.item_private (
  item_id uuid primary key references public.items(id) on delete cascade,
  secret_details text not null default '' check (char_length(secret_details) <= 2000),
  ai_attributes jsonb not null default '{}'::jsonb,
  text_embedding vector(768),
  image_embedding vector(768),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create trigger trg_item_private_updated_at
  before update on public.item_private
  for each row
  execute function public.set_updated_at();

-- pgvector HNSW indexes for fast cosine similarity search
create index idx_item_private_text_embedding_hnsw
  on public.item_private
  using hnsw (text_embedding vector_cosine_ops);

create index idx_item_private_image_embedding_hnsw
  on public.item_private
  using hnsw (image_embedding vector_cosine_ops);

-- 5. item_images: storage object paths (originals vs blurred previews)
create table public.item_images (
  id uuid primary key default gen_random_uuid(),
  item_id uuid not null references public.items(id) on delete cascade,
  path text not null check (char_length(trim(path)) > 0),
  preview_path text not null check (char_length(trim(preview_path)) > 0),
  created_at timestamptz not null default now()
);

create index idx_item_images_item_id on public.item_images (item_id);

-- 6. matches: candidate lost/found pairs with score breakdown
create table public.matches (
  id uuid primary key default gen_random_uuid(),
  lost_item_id uuid not null references public.items(id) on delete cascade,
  found_item_id uuid not null references public.items(id) on delete cascade,
  score double precision not null check (score >= 0 and score <= 1),
  breakdown jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (
    status in ('pending', 'notified', 'claiming', 'verified', 'dismissed', 'expired')
  ),
  created_at timestamptz not null default now(),
  constraint matches_distinct_items check (lost_item_id <> found_item_id),
  constraint matches_unique_pair unique (lost_item_id, found_item_id)
);

create index idx_matches_lost_item on public.matches (lost_item_id);
create index idx_matches_found_item on public.matches (found_item_id);

-- 7. claims: ownership verification attempts for a match
create table public.claims (
  id uuid primary key default gen_random_uuid(),
  match_id uuid not null references public.matches(id) on delete cascade,
  claimant_id uuid not null references public.profiles(id) on delete cascade,
  status text not null default 'questioning' check (
    status in ('questioning', 'passed', 'review', 'rejected')
  ),
  attempts integer not null default 0 check (attempts >= 0),
  confidence double precision not null default 0 check (confidence >= 0 and confidence <= 1),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_claims_match_id on public.claims (match_id);
create index idx_claims_claimant_id on public.claims (claimant_id);

create trigger trg_claims_updated_at
  before update on public.claims
  for each row
  execute function public.set_updated_at();

-- 8. claim_questions: backend-only verification Q&A
create table public.claim_questions (
  id uuid primary key default gen_random_uuid(),
  claim_id uuid not null references public.claims(id) on delete cascade,
  question text not null check (char_length(trim(question)) > 0),
  expected_answer text not null,
  user_answer text,
  score double precision check (score is null or (score >= 0 and score <= 1)),
  created_at timestamptz not null default now()
);

create index idx_claim_questions_claim_id on public.claim_questions (claim_id);

-- 9. sessions: handover coordination between finder and owner
create table public.sessions (
  id uuid primary key default gen_random_uuid(),
  claim_id uuid not null unique references public.claims(id) on delete cascade,
  finder_id uuid not null references public.profiles(id) on delete cascade,
  owner_id uuid not null references public.profiles(id) on delete cascade,
  status text not null default 'scheduled' check (
    status in ('scheduled', 'completed', 'cancelled', 'disputed')
  ),
  pickup_place text not null default '' check (char_length(pickup_place) <= 200),
  pickup_time timestamptz,
  handover_code_hash text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_sessions_finder_id on public.sessions (finder_id);
create index idx_sessions_owner_id on public.sessions (owner_id);

create trigger trg_sessions_updated_at
  before update on public.sessions
  for each row
  execute function public.set_updated_at();

-- 10. messages: participant chat inside a handover session
create table public.messages (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.sessions(id) on delete cascade,
  sender_id uuid not null references public.profiles(id) on delete cascade,
  body text not null check (char_length(trim(body)) > 0 and char_length(body) <= 2000),
  created_at timestamptz not null default now()
);

create index idx_messages_session_created on public.messages (session_id, created_at asc);

-- 11. notifications: per-user inbox alerts
create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  type text not null check (char_length(trim(type)) > 0 and char_length(type) <= 64),
  title text not null check (char_length(trim(title)) > 0 and char_length(title) <= 200),
  link text not null default '' check (char_length(link) <= 300),
  read boolean not null default false,
  created_at timestamptz not null default now()
);

create index idx_notifications_user_unread on public.notifications (user_id, read, created_at desc);

-- 12. agent_events: audit trail of AI detective steps
create table public.agent_events (
  id uuid primary key default gen_random_uuid(),
  item_id uuid references public.items(id) on delete cascade,
  match_id uuid references public.matches(id) on delete cascade,
  step text not null check (char_length(trim(step)) > 0 and char_length(step) <= 80),
  summary text not null check (char_length(summary) <= 1000),
  created_at timestamptz not null default now()
);

create index idx_agent_events_item_id on public.agent_events (item_id, created_at desc);
create index idx_agent_events_match_id on public.agent_events (match_id, created_at desc);

-- 13. jobs: backend-only async processing queue
create table public.jobs (
  id uuid primary key default gen_random_uuid(),
  type text not null check (char_length(trim(type)) > 0 and char_length(type) <= 80),
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (
    status in ('pending', 'processing', 'completed', 'failed')
  ),
  attempts integer not null default 0 check (attempts >= 0),
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_jobs_status_created on public.jobs (status, created_at asc);

create trigger trg_jobs_updated_at
  before update on public.jobs
  for each row
  execute function public.set_updated_at();

-- 14. reports: abuse/spam reports submitted by users
create table public.reports (
  id uuid primary key default gen_random_uuid(),
  reporter_id uuid not null references public.profiles(id) on delete cascade,
  target_type text not null check (target_type in ('item', 'user', 'session', 'message')),
  target_id uuid not null,
  reason text not null check (char_length(trim(reason)) > 0 and char_length(reason) <= 1000),
  created_at timestamptz not null default now()
);

create index idx_reports_reporter_id on public.reports (reporter_id);
create index idx_reports_target on public.reports (target_type, target_id);
