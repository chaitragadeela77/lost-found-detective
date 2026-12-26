"""Follow-up jobs for silent handover sessions (48h reminder, 5-day admin escalation)."""

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import Settings
from app.handover_config import SILENCE_ESCALATE_DAYS, SILENCE_REMINDER_HOURS
from app.services.email_brevo import send_brevo_email
from app.services.scoring import parse_dt


class FollowupStore:
    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.secret_key = secret_key

    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }

    async def list_scheduled_sessions(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/sessions?status=eq.scheduled&select=id,finder_id,owner_id,created_at,last_message_at,reminder_sent_at,escalated_at",
                headers=self._headers(),
            )
        return resp.json() if resp.status_code == 200 else []

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/sessions?id=eq.{session_id}",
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

    async def get_user_email(self, user_id: str) -> str | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}&select=email",
                headers=self._headers(),
            )
        if resp.status_code == 200 and resp.json():
            return resp.json()[0].get("email")
        return None


async def process_session_followups(
    store: FollowupStore,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> dict[str, int]:
    """Send 48h silence reminders and escalate 5-day silent sessions to admin."""
    current = now or datetime.now(timezone.utc)
    sessions = await store.list_scheduled_sessions()
    reminded = 0
    escalated = 0

    for sess in sessions:
        last_activity = parse_dt(sess.get("last_message_at")) or parse_dt(sess.get("created_at"))
        if not last_activity:
            continue
        silence = current - last_activity

        if silence >= timedelta(days=SILENCE_ESCALATE_DAYS) and not sess.get("escalated_at"):
            await store.update_session(
                sess["id"],
                {"status": "disputed", "escalated_at": current.isoformat()},
            )
            for uid in (sess["finder_id"], sess["owner_id"]):
                await store.notify_user(
                    uid,
                    "session_escalated",
                    "Handover session escalated to campus admin after 5 days of inactivity.",
                    "/messages",
                )
            escalated += 1
        elif silence >= timedelta(hours=SILENCE_REMINDER_HOURS) and not sess.get("reminder_sent_at"):
            await store.update_session(
                sess["id"],
                {"reminder_sent_at": current.isoformat()},
            )
            for uid in (sess["finder_id"], sess["owner_id"]):
                await store.notify_user(
                    uid,
                    "handover_reminder",
                    "Reminder: please coordinate your item pickup.",
                    "/messages",
                )
                email = await store.get_user_email(uid)
                if email:
                    await send_brevo_email(
                        to_email=email,
                        event_type="handover_reminder",
                        item_label="campus item",
                        settings=settings,
                    )
            reminded += 1

    return {"reminded": reminded, "escalated": escalated}
