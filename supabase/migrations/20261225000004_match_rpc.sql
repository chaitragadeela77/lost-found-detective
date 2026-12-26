-- 004: Vector similarity retrieval RPC for the matching agent (service_role only).

create or replace function public.retrieve_candidate_items(
  p_source_item_id uuid,
  p_source_kind text,
  p_source_owner_id uuid,
  p_query_text_embedding vector(768) default null,
  p_query_image_embedding vector(768) default null,
  p_lost_from timestamptz default null,
  p_found_time timestamptz default null,
  p_limit integer default 20
)
returns table (
  id uuid,
  owner_id uuid,
  kind text,
  status text,
  category text,
  title text,
  description text,
  colour text,
  brand text,
  occurred_from timestamptz,
  occurred_to timestamptz,
  lat double precision,
  lng double precision,
  place_name text,
  created_at timestamptz,
  ai_attributes jsonb,
  text_similarity double precision,
  image_similarity double precision
)
language sql
stable
security definer
set search_path = public, extensions
as $$
  with candidates as (
    select
      i.id,
      i.owner_id,
      i.kind,
      i.status,
      i.category,
      i.title,
      i.description,
      i.colour,
      i.brand,
      i.occurred_from,
      i.occurred_to,
      i.lat,
      i.lng,
      i.place_name,
      i.created_at,
      coalesce(ip.ai_attributes, '{}'::jsonb) as ai_attributes,
      case
        when p_query_text_embedding is not null and ip.text_embedding is not null
          then greatest(0.0, 1.0 - (ip.text_embedding <=> p_query_text_embedding))
        else 0.0
      end as text_similarity,
      case
        when p_query_image_embedding is not null and ip.image_embedding is not null
          then greatest(0.0, 1.0 - (ip.image_embedding <=> p_query_image_embedding))
        else null
      end as image_similarity
    from public.items i
    join public.item_private ip on ip.item_id = i.id
    where i.id <> p_source_item_id
      and i.owner_id <> p_source_owner_id
      and i.status = 'open'
      and i.kind = case when p_source_kind = 'lost' then 'found' else 'lost' end
      -- Exclude found times earlier than the start of the lost window (1 hour tolerance)
      and (
        p_source_kind <> 'lost'
        or p_lost_from is null
        or i.occurred_from is null
        or i.occurred_from >= (p_lost_from - interval '1 hour')
      )
      and (
        p_source_kind <> 'found'
        or p_found_time is null
        or i.occurred_from is null
        or p_found_time >= (i.occurred_from - interval '1 hour')
      )
  )
  select *
  from candidates
  order by greatest(text_similarity, coalesce(image_similarity, 0.0)) desc, created_at desc
  limit greatest(1, least(p_limit, 50));
$$;

revoke all on function public.retrieve_candidate_items(
  uuid, text, uuid, vector(768), vector(768), timestamptz, timestamptz, integer
) from public, anon, authenticated;

grant execute on function public.retrieve_candidate_items(
  uuid, text, uuid, vector(768), vector(768), timestamptz, timestamptz, integer
) to service_role;
