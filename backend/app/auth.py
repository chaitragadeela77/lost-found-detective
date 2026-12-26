"""Server-side Supabase authentication, email confirmation check (prod), and profile lookup."""

from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings


@dataclass(frozen=True)
class AuthenticatedProfile:
    """Verified, non-blocked user profile."""

    id: str
    email: str
    name: str
    department: str
    role: str
    blocked: bool
    thank_you_points: int = 0


class SupabaseAdminGateway:
    """Minimal server-only Supabase Auth & PostgREST gateway using SUPABASE_SECRET_KEY."""

    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.secret_key = secret_key

    def _service_headers(self) -> dict[str, str]:
        return {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

    async def get_auth_user(self, access_token: str) -> dict[str, Any]:
        """Verify a user JWT with Supabase Auth and return the user payload."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/auth/v1/user",
                headers={
                    "apikey": self.secret_key,
                    "Authorization": f"Bearer {access_token}",
                },
            )
        if resp.status_code == 401 or resp.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token.",
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Authentication service unavailable.",
            )
        return resp.json()

    async def get_profile(self, user_id: str) -> dict[str, Any] | None:
        """Fetch a profile row by user id."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}&select=id,email,name,department,role,blocked,thank_you_points",
                headers=self._service_headers(),
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not load user profile.",
            )
        rows = resp.json()
        return rows[0] if rows else None

    async def ensure_profile(self, user_id: str, email: str, name: str) -> dict[str, Any]:
        """Ensure a student profile row exists for a verified Supabase Auth user."""
        existing = await self.get_profile(user_id)
        if existing:
            return existing
        display_name = (name.strip() or email.split("@", 1)[0] or "User")[:120]
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/profiles?on_conflict=id",
                headers={**self._service_headers(), "Prefer": "resolution=merge-duplicates,return=representation"},
                json={"id": user_id, "email": email, "name": display_name},
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not create user profile.",
            )
        rows = resp.json()
        return rows[0] if rows else {"id": user_id, "email": email, "name": display_name, "department": "", "role": "student", "blocked": False, "thank_you_points": 0}

    async def update_profile(self, user_id: str, name: str, department: str) -> dict[str, Any]:
        """Update only user-editable profile fields (name, department)."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}&select=id,email,name,department,role,blocked,thank_you_points",
                headers={**self._service_headers(), "Prefer": "return=representation"},
                json={"name": name, "department": department},
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not update user profile.",
            )
        rows = resp.json()
        if not rows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
        return rows[0]


def get_supabase_gateway(settings: Settings = Depends(get_settings)) -> SupabaseAdminGateway:
    """Dependency returning a configured SupabaseAdminGateway."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured.",
        )
    return SupabaseAdminGateway(
        supabase_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key.get_secret_value(),
    )


async def get_current_user(
    authorization: str | None = Header(default=None),
    gateway: SupabaseAdminGateway = Depends(get_supabase_gateway),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedProfile:
    """Verify Bearer JWT, require confirmed email in production, and reject blocked users."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    auth_user = await gateway.get_auth_user(token)
    user_id = str(auth_user.get("id", ""))
    email = str(auth_user.get("email", "")).strip().lower()

    if settings.app_env == "production" and not auth_user.get("email_confirmed_at"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please confirm your email address before continuing.",
        )

    metadata = auth_user.get("user_metadata") or {}
    full_name = str(metadata.get("full_name") or metadata.get("name") or "")

    profile = await gateway.get_profile(user_id)
    if not profile and hasattr(gateway, "ensure_profile"):
        profile = await gateway.ensure_profile(user_id, email, full_name)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Profile is not provisioned for this account.",
        )

    if profile.get("blocked", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been blocked by an administrator.",
        )

    return AuthenticatedProfile(
        id=profile["id"],
        email=profile.get("email") or email,
        name=profile.get("name", ""),
        department=profile.get("department", ""),
        role=profile.get("role", "student"),
        blocked=bool(profile.get("blocked", False)),
        thank_you_points=int(profile.get("thank_you_points") or 0),
    )
