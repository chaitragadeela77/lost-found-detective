"""In-app notifications endpoints."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel

from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings, get_settings

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    id: str
    type: str
    title: str
    link: str
    read: bool
    created_at: datetime


class NotificationsListResponse(BaseModel):
    notifications: list[NotificationResponse]
    unread_count: int


def _headers(secret_key: str) -> dict[str, str]:
    return {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }


@router.get("", response_model=NotificationsListResponse)
async def list_notifications(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> NotificationsListResponse:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(status_code=503, detail="Supabase not configured.")
    base_url = settings.supabase_url.rstrip("/")
    headers = _headers(settings.supabase_secret_key.get_secret_value())

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{base_url}/rest/v1/notifications?user_id=eq.{current_user.id}&order=created_at.desc&limit=30",
            headers=headers,
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail="Could not load notifications.")

    rows: list[dict[str, Any]] = resp.json()
    items = [NotificationResponse(**row) for row in rows]
    unread = sum(1 for item in items if not item.read)
    return NotificationsListResponse(notifications=items, unread_count=unread)


@router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(status_code=503, detail="Supabase not configured.")
    base_url = settings.supabase_url.rstrip("/")
    headers = _headers(settings.supabase_secret_key.get_secret_value())

    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.patch(
            f"{base_url}/rest/v1/notifications?id=eq.{notification_id}&user_id=eq.{current_user.id}",
            headers=headers,
            json={"read": True},
        )
    return {"read": True}


@router.post("/read-all")
async def mark_all_notifications_read(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(status_code=503, detail="Supabase not configured.")
    base_url = settings.supabase_url.rstrip("/")
    headers = _headers(settings.supabase_secret_key.get_secret_value())

    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.patch(
            f"{base_url}/rest/v1/notifications?user_id=eq.{current_user.id}&read=eq.false",
            headers=headers,
            json={"read": True},
        )
    return {"ok": True}
