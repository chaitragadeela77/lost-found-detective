"""Tests for server-enforced admin area, audit logs, dashboard metrics, thank-you points, and 60-day archiving."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient

from app.admin_config import THANK_YOU_POINTS_PER_HANDOVER
from app.auth import AuthenticatedProfile, get_current_user
from app.main import app
from app.routes.admin import (
    SupabaseAdminRepository,
    compute_dashboard_metrics,
    get_admin_repository,
)
from app.routes.sessions import get_session_repository
from app.services.archiver import ArchiveStore, process_item_archiving
from app.services.handover import hash_handover_code
from tests.test_handover_and_followups import FakeSessionRepo


class FakeAdminRepo(SupabaseAdminRepository):
    def __init__(self) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.claims: dict[str, dict[str, Any]] = {
            "claim-1": {
                "id": "claim-1",
                "match_id": "match-1",
                "claimant_id": "owner-1",
                "status": "review",
                "attempts": 1,
                "confidence": 0.92,
                "claim_questions": [
                    {
                        "id": "q1",
                        "question": "What wallpaper?",
                        "expected_answer": "mountain",
                        "user_answer": "mountain peak",
                        "score": 0.92,
                    }
                ],
                "match": {
                    "id": "match-1",
                    "lost_item_id": "lost-1",
                    "found_item_id": "found-1",
                    "found_item": {"id": "found-1", "owner_id": "finder-1", "title": "MacBook", "category": "electronics"},
                },
            }
        }
        self.reports: list[dict[str, Any]] = [
            {
                "id": "rep-1",
                "reporter_id": "u1",
                "target_type": "user",
                "target_id": "u2",
                "reason": "No-show",
                "status": "open",
                "resolution_note": "",
                "created_at": "2026-12-25T10:00:00+00:00",
            }
        ]
        self.blocked_users: dict[str, bool] = {}
        self.closed_items: list[str] = []
        self.sessions: list[dict[str, Any]] = []
        self.audit_logs: list[dict[str, Any]] = []
        self.notifs: list[dict[str, Any]] = []

    async def list_review_claims(self) -> list[dict[str, Any]]:
        return [c for c in self.claims.values() if c["status"] == "review"]

    async def get_claim(self, claim_id: str) -> dict[str, Any] | None:
        return self.claims.get(claim_id)

    async def update_claim(self, claim_id: str, updates: dict[str, Any]) -> None:
        self.claims[claim_id].update(updates)

    async def ensure_session(self, claim_id: str, finder_id: str, owner_id: str, found_item_id: str | None = None) -> None:
        self.sessions.append({"claim_id": claim_id, "finder_id": finder_id, "owner_id": owner_id, "found_item_id": found_item_id})

    async def list_reports(self) -> list[dict[str, Any]]:
        return self.reports

    async def resolve_report(self, report_id: str, admin_id: str, status_val: str, note: str) -> None:
        for r in self.reports:
            if r["id"] == report_id:
                r["status"] = status_val
                r["resolution_note"] = note

    async def set_user_blocked(self, user_id: str, blocked: bool) -> None:
        self.blocked_users[user_id] = blocked

    async def close_item(self, item_id: str) -> None:
        self.closed_items.append(item_id)

    async def list_all_items_for_dashboard(self) -> list[dict[str, Any]]:
        return [
            {"id": "1", "kind": "lost", "status": "open", "category": "bottles", "lat": 37.4266, "lng": -122.167, "place_name": "Main Library", "created_at": "2026-12-20T10:00:00+00:00", "updated_at": "2026-12-20T10:00:00+00:00"},
            {"id": "2", "kind": "lost", "status": "returned", "category": "electronics", "lat": 37.4266, "lng": -122.167, "place_name": "Main Library", "created_at": "2026-12-20T10:00:00+00:00", "updated_at": "2026-12-21T10:00:00+00:00"},
        ]

    async def list_audit_logs(self) -> list[dict[str, Any]]:
        return self.audit_logs

    async def write_audit_log(self, *, admin_id: str, action: str, target_type: str, target_id: str, note: str = "", metadata: dict[str, Any] | None = None) -> None:
        self.audit_logs.append(
            {
                "id": f"audit-{len(self.audit_logs) + 1}",
                "admin_id": admin_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "note": note,
                "created_at": "2026-12-25T12:00:00+00:00",
            }
        )

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.notifs.append({"user_id": user_id, "type": notif_type})


def _profile(uid: str, role: str, points: int = 0) -> AuthenticatedProfile:
    return AuthenticatedProfile(
        id=uid,
        email=f"{uid}@campus.edu",
        name=uid,
        department="CS",
        role=role,
        blocked=False,
        thank_you_points=points,
    )


def test_student_cannot_access_admin_endpoints() -> None:
    repo = FakeAdminRepo()
    app.dependency_overrides[get_admin_repository] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: _profile("student-1", "student")
    try:
        client = TestClient(app)
        assert client.get("/admin/dashboard").status_code == 403
        assert client.get("/admin/claims").status_code == 403
        assert client.post("/admin/users/u2/block", json={"blocked": True}).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_admin_claim_approval_moderation_and_audit_log() -> None:
    repo = FakeAdminRepo()
    app.dependency_overrides[get_admin_repository] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: _profile("admin-1", "admin")
    try:
        client = TestClient(app)
        dash = client.get("/admin/dashboard")
        assert dash.status_code == 200
        assert dash.json()["recovery_rate"] == 0.5
        assert dash.json()["median_time_to_return_hours"] == 24.0
        assert dash.json()["loss_hotspots"][0]["place_name"] == "Main Library"

        decide = client.post("/admin/claims/claim-1/decide", json={"decision": "approve", "note": "Serial matched"})
        assert decide.status_code == 200
        assert decide.json()["status"] == "passed"
        assert len(repo.sessions) == 1

        assert client.post("/admin/users/u2/block", json={"blocked": True, "note": "Spam"}).status_code == 200
        assert repo.blocked_users["u2"] is True
        assert client.post("/admin/items/item-9/remove", json={"note": "Inappropriate"}).status_code == 200
        assert "item-9" in repo.closed_items

        logs = client.get("/admin/audit-logs").json()
        assert [l["action"] for l in logs] == ["claim_approve", "user_block", "item_remove"]
    finally:
        app.dependency_overrides.clear()


def test_handover_awards_thank_you_points_and_helpful_finder_badge() -> None:
    class PointsSessionRepo(FakeSessionRepo):
        def __init__(self) -> None:
            super().__init__()
            self.points = 0

        async def award_thank_you_points(self, user_id: str, points: int) -> int:
            self.points += points
            return self.points

    repo = PointsSessionRepo()
    repo.session_row["handover_code_hash"] = hash_handover_code("sess-1", "654321")
    repo.session_row["handover_code_expires_at"] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    app.dependency_overrides[get_session_repository] = lambda: repo
    app.dependency_overrides[get_current_user] = lambda: _profile("finder-1", "student")
    try:
        client = TestClient(app)
        resp = client.post("/sessions/sess-1/confirm-handover", json={"code": "654321"})
        assert resp.status_code == 200
        assert repo.points == THANK_YOU_POINTS_PER_HANDOVER

        app.dependency_overrides[get_current_user] = lambda: _profile("finder-1", "student", points=repo.points)
        me = client.get("/me").json()
        assert me["thank_you_points"] == THANK_YOU_POINTS_PER_HANDOVER
        assert me["helpful_finder_badge"] is True
    finally:
        app.dependency_overrides.clear()


class FakeArchiveStore(ArchiveStore):
    def __init__(self, items: list[dict[str, Any]]) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.items = items
        self.updates: list[tuple[str, dict[str, Any]]] = []
        self.notifs: list[tuple[str, str]] = []

    async def list_open_items(self) -> list[dict[str, Any]]:
        return self.items

    async def update_item(self, item_id: str, updates: dict[str, Any]) -> None:
        self.updates.append((item_id, updates))

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.notifs.append((user_id, notif_type))


def test_auto_archive_warns_at_53_days_and_archives_at_60_days() -> None:
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    store = FakeArchiveStore(
        [
            {
                "id": "warn-item",
                "owner_id": "u1",
                "title": "Old bottle",
                "created_at": (now - timedelta(days=54)).isoformat(),
                "archive_warned_at": None,
                "archived_at": None,
            },
            {
                "id": "archive-item",
                "owner_id": "u2",
                "title": "Very old keys",
                "created_at": (now - timedelta(days=61)).isoformat(),
                "archive_warned_at": (now - timedelta(days=8)).isoformat(),
                "archived_at": None,
            },
        ]
    )
    res = asyncio.run(process_item_archiving(store, now=now))
    assert res == {"warned": 1, "archived": 1}
    assert any(iid == "archive-item" and upd.get("status") == "archived" for iid, upd in store.updates)
