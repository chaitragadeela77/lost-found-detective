"""Tests for handover sessions, 6-digit codes, Brevo email safety, cancel/report, and silence follow-ups."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient

from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings
from app.handover_config import HANDOVER_MAX_ATTEMPTS
from app.main import app
from app.routes.sessions import SupabaseSessionRepository, get_session_repository
from app.services.email_brevo import build_safe_email_content
from app.services.followups import FollowupStore, process_session_followups
from app.services.handover import (
    generate_handover_code,
    hash_handover_code,
    suggest_pickup_point,
    verify_handover_code_hash,
)


class FakeSessionRepo(SupabaseSessionRepository):
    """In-memory repository for testing handover sessions, codes, cancel, and reporting."""

    def __init__(self) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.session_row: dict[str, Any] = {
            "id": "sess-1",
            "claim_id": "claim-1",
            "finder_id": "finder-1",
            "owner_id": "owner-1",
            "status": "scheduled",
            "pickup_place": "",
            "pickup_time": None,
            "pickup_proposed_by": None,
            "pickup_accepted": False,
            "handover_code_hash": None,
            "handover_code_expires_at": None,
            "handover_attempts": 0,
            "created_at": "2026-12-25T10:00:00+00:00",
            "claim": {
                "id": "claim-1",
                "status": "passed",
                "match": {
                    "id": "match-1",
                    "lost_item_id": "lost-1",
                    "found_item_id": "found-1",
                    "lost_item": {"id": "lost-1", "title": "Navy bottle", "category": "bottles", "lat": 37.4266, "lng": -122.1670},
                    "found_item": {
                        "id": "found-1",
                        "title": "Navy bottle",
                        "category": "bottles",
                        "lat": 37.4266,
                        "lng": -122.1670,
                        "item_images": [{"path": "finder-1/found-1/1.jpg"}],
                    },
                },
            },
        }
        self.messages: list[dict[str, Any]] = []
        self.notifications: list[dict[str, Any]] = []
        self.reports: list[dict[str, Any]] = []
        self.returned_items: tuple[str, str] | None = None

    async def list_user_sessions(self, user_id: str) -> list[dict[str, Any]]:
        if user_id in (self.session_row["finder_id"], self.session_row["owner_id"]):
            return [self.session_row]
        return []

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        return self.session_row if session_id == self.session_row["id"] else None

    async def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        return [m for m in self.messages if m["session_id"] == session_id]

    async def insert_message(self, session_id: str, sender_id: str, body: str) -> dict[str, Any]:
        msg = {
            "id": f"msg-{len(self.messages) + 1}",
            "session_id": session_id,
            "sender_id": sender_id,
            "body": body,
            "created_at": "2026-12-25T10:05:00+00:00",
        }
        self.messages.append(msg)
        return msg

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self.session_row.update(updates)
        return self.session_row

    async def mark_items_returned(self, lost_item_id: str, found_item_id: str) -> None:
        self.returned_items = (lost_item_id, found_item_id)

    async def create_report(self, reporter_id: str, target_id: str, reason: str) -> None:
        self.reports.append({"reporter_id": reporter_id, "target_id": target_id, "reason": reason})

    async def get_user_email(self, _user_id: str) -> str | None:
        return None

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.notifications.append({"user_id": user_id, "type": notif_type, "title": title, "link": link})

    async def sign_original_url_map(self, paths: list[str], expires_in: int = 3600) -> dict[str, str]:
        return {p: f"https://signed.local/item-originals/{p}" for p in paths}

    async def award_thank_you_points(self, user_id: str, points: int) -> int:
        return points


def _user(uid: str) -> AuthenticatedProfile:
    return AuthenticatedProfile(id=uid, email=f"{uid}@campus.edu", name=uid, department="CS", role="student", blocked=False)


def test_pickup_point_chooses_nearest_desk_or_library() -> None:
    near_library = suggest_pickup_point(37.4266, -122.1670)
    assert "Library" in near_library.name
    near_security = suggest_pickup_point(37.4258, -122.1695)
    assert "Security" in near_security.name


def test_handover_code_is_hashed_and_verified_in_constant_time() -> None:
    code = generate_handover_code()
    assert len(code) == 6 and code.isdigit()
    hashed = hash_handover_code("sess-1", code)
    assert code not in hashed
    assert verify_handover_code_hash("sess-1", code, hashed) is True
    assert verify_handover_code_hash("sess-1", "000000" if code != "000000" else "111111", hashed) is False


def test_session_hides_pii_shows_unblurred_photo_and_completes_handover() -> None:
    repo = FakeSessionRepo()
    app.dependency_overrides[get_session_repository] = lambda: repo
    try:
        client = TestClient(app)

        # Outsider cannot access session
        app.dependency_overrides[get_current_user] = lambda: _user("stranger-1")
        assert client.post("/sessions/sess-1/handover-code").status_code == 403

        # Owner lists session -> gets unblurred photo, no email/phone
        app.dependency_overrides[get_current_user] = lambda: _user("owner-1")
        listed = client.get("/sessions")
        assert listed.status_code == 200
        assert "owner-1@campus.edu" not in listed.text
        assert "finder-1@campus.edu" not in listed.text
        sess_data = listed.json()[0]
        assert "item-originals" in sess_data["unblurred_photo_urls"][0]

        # Owner generates 6-digit code
        code_resp = client.post("/sessions/sess-1/handover-code")
        assert code_resp.status_code == 200
        code = code_resp.json()["code"]
        assert repo.session_row["handover_code_hash"] != code

        # Finder enters wrong code -> 400, then right code -> completed + items returned
        app.dependency_overrides[get_current_user] = lambda: _user("finder-1")
        wrong_code = "000000" if code != "000000" else "111111"
        assert client.post("/sessions/sess-1/confirm-handover", json={"code": wrong_code}).status_code == 400

        ok_resp = client.post("/sessions/sess-1/confirm-handover", json={"code": code})
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "completed"
        assert repo.returned_items == ("lost-1", "found-1")
    finally:
        app.dependency_overrides.clear()


def test_handover_code_expiry_and_attempt_limit() -> None:
    repo = FakeSessionRepo()
    repo.session_row["handover_code_hash"] = hash_handover_code("sess-1", "123456")
    repo.session_row["handover_code_expires_at"] = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    app.dependency_overrides[get_session_repository] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: _user("finder-1")
    try:
        client = TestClient(app)
        expired = client.post("/sessions/sess-1/confirm-handover", json={"code": "123456"})
        assert expired.status_code == 410

        repo.session_row["handover_code_expires_at"] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        repo.session_row["handover_attempts"] = HANDOVER_MAX_ATTEMPTS
        locked = client.post("/sessions/sess-1/confirm-handover", json={"code": "123456"})
        assert locked.status_code == 429
    finally:
        app.dependency_overrides.clear()


def test_cancel_session_and_report_user() -> None:
    from app.services.rate_limit import report_rate_limiter

    report_rate_limiter.reset()
    repo = FakeSessionRepo()
    app.dependency_overrides[get_session_repository] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: _user("owner-1")
    try:
        client = TestClient(app)
        rep = client.post("/sessions/sess-1/report-user", json={"reason": "No-show twice at security desk"})
        assert rep.status_code == 201
        assert repo.reports[0]["target_id"] == "finder-1"

        cancel = client.post("/sessions/sess-1/cancel")
        assert cancel.status_code == 200
        assert repo.session_row["status"] == "cancelled"

        # Report rate limit per user (max 10 requests / 15 min)
        for _ in range(9):
            assert client.post("/sessions/sess-1/report-user", json={"reason": "Repeated spam report"}).status_code == 201
        assert client.post("/sessions/sess-1/report-user", json={"reason": "Rate limited report"}).status_code == 429
    finally:
        app.dependency_overrides.clear()


def test_brevo_email_templates_contain_no_secret_details() -> None:
    for kind in ("new_match", "claim_result", "new_message_digest", "handover_reminder"):
        subject, body = build_safe_email_content(event_type=kind, item_label="bottles")
        assert subject
        assert "secret" not in body.lower()


class FakeFollowupStore(FollowupStore):
    def __init__(self, sessions: list[dict[str, Any]]) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.sessions = sessions
        self.updates: list[tuple[str, dict[str, Any]]] = []
        self.notifs: list[tuple[str, str]] = []

    async def list_scheduled_sessions(self) -> list[dict[str, Any]]:
        return self.sessions

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> None:
        self.updates.append((session_id, updates))

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.notifs.append((user_id, notif_type))

    async def get_user_email(self, _user_id: str) -> str | None:
        return None


def test_followup_jobs_remind_at_48h_and_escalate_at_5_days() -> None:
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    store = FakeFollowupStore(
        [
            {
                "id": "s-48h",
                "finder_id": "f1",
                "owner_id": "o1",
                "created_at": (now - timedelta(hours=50)).isoformat(),
                "last_message_at": None,
                "reminder_sent_at": None,
                "escalated_at": None,
            },
            {
                "id": "s-5d",
                "finder_id": "f2",
                "owner_id": "o2",
                "created_at": (now - timedelta(days=5, hours=2)).isoformat(),
                "last_message_at": None,
                "reminder_sent_at": (now - timedelta(days=3)).isoformat(),
                "escalated_at": None,
            },
        ]
    )
    res = asyncio.run(process_session_followups(store, Settings(brevo_api_key=None), now=now))
    assert res == {"reminded": 1, "escalated": 1}
    assert any(sid == "s-5d" and upd.get("status") == "disputed" for sid, upd in store.updates)
