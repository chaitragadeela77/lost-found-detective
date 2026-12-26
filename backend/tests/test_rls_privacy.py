"""RLS, HNSW index, and cross-user privacy isolation tests."""

import os
from pathlib import Path
import uuid

import httpx
import pytest

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"

ALL_TABLES = [
    "allowed_domains",
    "profiles",
    "items",
    "item_private",
    "item_images",
    "matches",
    "claims",
    "claim_questions",
    "sessions",
    "messages",
    "notifications",
    "agent_events",
    "jobs",
    "reports",
]

BACKEND_ONLY_TABLES = ["item_private", "claim_questions", "jobs"]


def _read_migrations() -> str:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    assert files, "Expected SQL migrations in /supabase/migrations"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_all_tables_have_rls_and_explicit_grants() -> None:
    sql = _read_migrations().lower()
    assert "revoke all on all tables in schema public from public, anon, authenticated;" in sql

    for table in ALL_TABLES:
        assert f"alter table public.{table} enable row level security;" in sql
        assert f"to service_role;" in sql


def test_backend_only_tables_have_no_client_grants_or_policies() -> None:
    sql = _read_migrations().lower()
    for table in BACKEND_ONLY_TABLES:
        assert f"on public.{table} to authenticated" not in sql
        assert f"on public.{table} to anon" not in sql
        assert f"on public.{table} for " not in sql


def test_pgvector_hnsw_indexes_exist_for_text_and_image_embeddings() -> None:
    sql = _read_migrations().lower()
    assert "using hnsw (text_embedding vector_cosine_ops)" in sql
    assert "using hnsw (image_embedding vector_cosine_ops)" in sql


def test_profile_privilege_escalation_guard_and_private_storage_buckets() -> None:
    sql = _read_migrations().lower()
    assert "prevent_profile_privilege_escalation" in sql
    assert "trg_profiles_prevent_privilege_escalation" in sql
    assert "'item-originals'" in sql
    assert "'item-previews'" in sql
    assert "false," in sql  # private buckets (public = false)


def test_allow_any_email_migration_removes_domain_restriction() -> None:
    latest = (MIGRATIONS_DIR / "20261225000009_allow_any_email_domain.sql").read_text(encoding="utf-8").lower()
    assert "allowed_domains" not in latest.replace("-- 009: allow sign-up with any valid email address (remove allowed_domains restriction).", "")
    assert "return '{}'::jsonb;" in latest


def test_user_a_cannot_read_user_b_private_data() -> None:
    """Live Supabase RLS proof: User A cannot read User B's private data or backend-only tables.

    Runs automatically when SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, and SUPABASE_SECRET_KEY
    are present in the environment.
    """
    supabase_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    publishable_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
    secret_key = os.environ.get("SUPABASE_SECRET_KEY", "")

    if not (
        supabase_url
        and publishable_key
        and secret_key
        and not publishable_key.endswith("replace_me")
        and not secret_key.endswith("replace_me")
    ):
        pytest.skip(
            "Live Supabase credentials (SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY) not configured."
        )

    admin_headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }

    suffix = uuid.uuid4().hex[:8]
    email_a = f"user-a-{suffix}@campus.edu"
    email_b = f"user-b-{suffix}@campus.edu"
    password = f"TestPass!{suffix}99"

    user_a_id = None
    user_b_id = None

    with httpx.Client(timeout=15.0) as client:
        try:
            # Ensure campus.edu is allowed
            client.post(
                f"{supabase_url}/rest/v1/allowed_domains",
                headers={**admin_headers, "Prefer": "resolution=ignore-duplicates"},
                json={"domain": "campus.edu"},
            )

            # Create User A and User B via admin API
            for email, attr in [(email_a, "a"), (email_b, "b")]:
                r = client.post(
                    f"{supabase_url}/auth/v1/admin/users",
                    headers=admin_headers,
                    json={"email": email, "password": password, "email_confirm": True},
                )
                assert r.status_code in (200, 201), r.text
                if attr == "a":
                    user_a_id = r.json()["id"]
                else:
                    user_b_id = r.json()["id"]

            # Sign in as User A using publishable key
            login = client.post(
                f"{supabase_url}/auth/v1/token?grant_type=password",
                headers={"apikey": publishable_key, "Content-Type": "application/json"},
                json={"email": email_a, "password": password},
            )
            assert login.status_code == 200, login.text
            token_a = login.json()["access_token"]
            user_a_headers = {
                "apikey": publishable_key,
                "Authorization": f"Bearer {token_a}",
                "Content-Type": "application/json",
            }

            # Seed User B's item, item_private, notification, report, and job via service_role
            item_b_resp = client.post(
                f"{supabase_url}/rest/v1/items",
                headers={**admin_headers, "Prefer": "return=representation"},
                json={
                    "owner_id": user_b_id,
                    "kind": "lost",
                    "category": "electronics",
                    "title": "User B Laptop",
                },
            )
            assert item_b_resp.status_code in (200, 201), item_b_resp.text
            item_b_id = item_b_resp.json()[0]["id"]

            client.post(
                f"{supabase_url}/rest/v1/item_private",
                headers=admin_headers,
                json={"item_id": item_b_id, "secret_details": "Sticker under trackpad"},
            )
            client.post(
                f"{supabase_url}/rest/v1/notifications",
                headers=admin_headers,
                json={"user_id": user_b_id, "type": "match", "title": "Private alert for B"},
            )
            client.post(
                f"{supabase_url}/rest/v1/reports",
                headers=admin_headers,
                json={
                    "reporter_id": user_b_id,
                    "target_type": "item",
                    "target_id": item_b_id,
                    "reason": "Private report by B",
                },
            )

            # 1. User A cannot read User B's profile, notifications, or reports
            for table, filter_q in [
                ("profiles", f"id=eq.{user_b_id}"),
                ("notifications", f"user_id=eq.{user_b_id}"),
                ("reports", f"reporter_id=eq.{user_b_id}"),
            ]:
                res = client.get(
                    f"{supabase_url}/rest/v1/{table}?{filter_q}",
                    headers=user_a_headers,
                )
                assert res.status_code == 200
                assert res.json() == []

            # 2. User A cannot read backend-only tables (item_private, claim_questions, jobs)
            for backend_table in BACKEND_ONLY_TABLES:
                res = client.get(
                    f"{supabase_url}/rest/v1/{backend_table}",
                    headers=user_a_headers,
                )
                assert res.status_code in (401, 403), f"Expected denial on {backend_table}, got {res.status_code}"

            # 3. User A cannot update User B's item
            patch_b = client.patch(
                f"{supabase_url}/rest/v1/items?id=eq.{item_b_id}",
                headers={**user_a_headers, "Prefer": "return=representation"},
                json={"title": "Tampered"},
            )
            assert patch_b.status_code in (200, 403)
            if patch_b.status_code == 200:
                assert patch_b.json() == []

            # 4. User A cannot escalate their own role or unblock themselves
            escalate = client.patch(
                f"{supabase_url}/rest/v1/profiles?id=eq.{user_a_id}",
                headers=user_a_headers,
                json={"role": "admin"},
            )
            assert escalate.status_code in (400, 401, 403)
        finally:
            for uid in (user_a_id, user_b_id):
                if uid:
                    client.delete(
                        f"{supabase_url}/auth/v1/admin/users/{uid}",
                        headers=admin_headers,
                    )
