"""Tests for auth (any valid email, email confirmation in prod), block enforcement, and profile updates."""

from fastapi.testclient import TestClient

from app.auth import SupabaseAdminGateway, get_supabase_gateway
from app.config import Settings, get_settings
from app.main import app


class FakeSupabaseGateway(SupabaseAdminGateway):
    """In-memory fake Supabase gateway for testing auth & profile rules."""

    def __init__(
        self,
        *,
        email: str,
        blocked: bool = False,
        email_confirmed_at: str | None = "2026-12-25T10:00:00Z",
    ) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.email = email
        self.blocked = blocked
        self.email_confirmed_at = email_confirmed_at
        self.profile = {
            "id": "11111111-1111-1111-1111-111111111111",
            "email": email,
            "name": "Alex Rivera",
            "department": "Computer Science",
            "role": "student",
            "blocked": blocked,
            "thank_you_points": 0,
        }

    async def get_auth_user(self, access_token: str) -> dict:
        if access_token != "valid-token":
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Invalid token")
        return {
            "id": self.profile["id"],
            "email": self.email,
            "email_confirmed_at": self.email_confirmed_at,
        }

    async def get_profile(self, user_id: str) -> dict | None:
        return self.profile if user_id == self.profile["id"] else None

    async def update_profile(self, user_id: str, name: str, department: str) -> dict:
        self.profile["name"] = name
        self.profile["department"] = department
        return self.profile


def test_me_requires_bearer_token() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="user@gmail.com"
    )
    try:
        client = TestClient(app)
        resp = client.get("/me")
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_me_allows_any_valid_email_domain() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="anyone@gmail.com",
    )
    try:
        client = TestClient(app)
        resp = client.get("/me", headers={"Authorization": "Bearer valid-token"})
        assert resp.status_code == 200
        assert resp.json()["email"] == "anyone@gmail.com"
    finally:
        app.dependency_overrides.clear()


def test_me_requires_confirmed_email_in_production() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="newuser@gmail.com",
        email_confirmed_at=None,
    )
    app.dependency_overrides[get_settings] = lambda: Settings(app_env="production")
    try:
        client = TestClient(app)
        resp = client.get("/me", headers={"Authorization": "Bearer valid-token"})
        assert resp.status_code == 403
        assert "confirm" in resp.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_me_rejects_blocked_user() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="alex@gmail.com",
        blocked=True,
    )
    try:
        client = TestClient(app)
        resp = client.get("/me", headers={"Authorization": "Bearer valid-token"})
        assert resp.status_code == 403
        assert "blocked" in resp.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_patch_me_rejects_role_or_blocked_escalation() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="alex@gmail.com",
    )
    try:
        client = TestClient(app)
        resp = client.patch(
            "/me",
            headers={"Authorization": "Bearer valid-token"},
            json={"name": "Alex", "department": "CS", "role": "admin"},
        )
        assert resp.status_code == 422

        resp_blocked = client.patch(
            "/me",
            headers={"Authorization": "Bearer valid-token"},
            json={"name": "Alex", "department": "CS", "blocked": False},
        )
        assert resp_blocked.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_patch_me_updates_name_and_department() -> None:
    app.dependency_overrides[get_supabase_gateway] = lambda: FakeSupabaseGateway(
        email="alex@gmail.com",
    )
    try:
        client = TestClient(app)
        resp = client.patch(
            "/me",
            headers={"Authorization": "Bearer valid-token"},
            json={"name": "Alex R.", "department": "Data Science"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Alex R."
        assert data["department"] == "Data Science"
    finally:
        app.dependency_overrides.clear()
