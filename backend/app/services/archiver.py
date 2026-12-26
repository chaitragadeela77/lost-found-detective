"""Auto-archive job: warn owners at 53 days, archive open items after 60 days."""

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.admin_config import ARCHIVE_CLOSE_DAYS, ARCHIVE_WARN_DAYS
from app.services.scoring import parse_dt


class ArchiveStore:
    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.secret_key = secret_key

    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

    async def list_open_items(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items?status=in.(open,matched)&select=id,owner_id,title,created_at,archive_warned_at,archived_at",
                headers=self._headers(),
            )
        return resp.json() if resp.status_code == 200 else []

    async def update_item(self, item_id: str, updates: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/items?id=eq.{item_id}",
                headers=self._headers(),
                json=updates,
            )

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/notifications",
                headers=self._headers(),
                json={"user_id": user_id, "type": notif_type, "title": title, "link": link},
            )


async def process_item_archiving(
    store: ArchiveStore,
    *,
    now: datetime | None = None,
) -> dict[str, int]:
    """Warn at 53 days and auto-archive open/matched items after 60 days."""
    current = now or datetime.now(timezone.utc)
    items = await store.list_open_items()
    warned = 0
    archived = 0

    for item in items:
        created_at = parse_dt(item.get("created_at"))
        if not created_at:
            continue
        age = current - created_at

        if age >= timedelta(days=ARCHIVE_CLOSE_DAYS) and not item.get("archived_at"):
            await store.update_item(
                item["id"],
                {"status": "archived", "archived_at": current.isoformat()},
            )
            await store.notify_user(
                item["owner_id"],
                "item_archived",
                f"Your report \"{item.get('title', 'item')}\" was archived after 60 days.",
                "/my-reports",
            )
            archived += 1
        elif age >= timedelta(days=ARCHIVE_WARN_DAYS) and not item.get("archive_warned_at"):
            await store.update_item(
                item["id"],
                {"archive_warned_at": current.isoformat()},
            )
            await store.notify_user(
                item["owner_id"],
                "archive_warning",
                f"Your report \"{item.get('title', 'item')}\" will auto-archive in 7 days.",
                "/my-reports",
            )
            warned += 1

    return {"warned": warned, "archived": archived}
