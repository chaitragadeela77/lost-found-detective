-- 007: Concurrency race guards (one active claim/session per found item) and query indexes.

-- Prevent duplicate claims by the same user on the same match
create unique index if not exists idx_claims_unique_match_claimant
  on public.claims (match_id, claimant_id);

-- Track found_item_id on sessions so two claimants cannot open/complete handovers for one found item
alter table public.sessions
  add column if not exists found_item_id uuid references public.items(id) on delete cascade;

create unique index if not exists idx_sessions_one_active_per_found_item
  on public.sessions (found_item_id)
  where status in ('scheduled', 'completed') and found_item_id is not null;

-- Index for browse/matching time filters
create index if not exists idx_items_occurred_from
  on public.items (occurred_from desc);
