-- 003: Private Storage buckets for original photos and blurred previews.

-- Create private buckets (public = false)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  (
    'item-originals',
    'item-originals',
    false,
    5242880,
    array['image/jpeg', 'image/png', 'image/webp']
  ),
  (
    'item-previews',
    'item-previews',
    false,
    2097152,
    array['image/jpeg', 'image/png', 'image/webp']
  )
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

-- Originals bucket:
-- Users may upload only into their own folder (<user_id>/...) and read only their own originals.
-- Backend service_role bypasses storage RLS for AI processing and blurring.
create policy "item_originals_insert_own_folder"
  on storage.objects for insert
  to authenticated
  with check (
    bucket_id = 'item-originals'
    and public.is_not_blocked()
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy "item_originals_select_own_or_admin"
  on storage.objects for select
  to authenticated
  using (
    bucket_id = 'item-originals'
    and (
      (storage.foldername(name))[1] = auth.uid()::text
      or public.is_admin()
    )
  );

create policy "item_originals_delete_own_or_admin"
  on storage.objects for delete
  to authenticated
  using (
    bucket_id = 'item-originals'
    and (
      (storage.foldername(name))[1] = auth.uid()::text
      or public.is_admin()
    )
  );

-- Previews bucket (blurred copies):
-- Private bucket, readable only by logged-in non-blocked users (or admins).
-- Only backend service_role writes blurred previews.
create policy "item_previews_select_logged_in"
  on storage.objects for select
  to authenticated
  using (
    bucket_id = 'item-previews'
    and (public.is_not_blocked() or public.is_admin())
  );
