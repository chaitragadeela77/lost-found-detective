"""End-to-end test for the full recovery flow + concurrent claim race-condition guard."""

import asyncio
from io import BytesIO
import json
from typing import Any
import uuid

from fastapi.testclient import TestClient
from PIL import Image

from app.admin_config import THANK_YOU_POINTS_PER_HANDOVER
from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings
from app.main import app
from app.routes.claims import SupabaseClaimRepository, get_claim_repository
import app.routes.claims as claims_route_module
from app.routes.items import get_item_repository
from app.routes.sessions import SupabaseSessionRepository, get_session_repository
from app.services.matching_agent import SupabaseMatchingStore, run_matching_pipeline
from app.services.rate_limit import (
    ai_rate_limiter,
    claim_rate_limiter,
    handover_rate_limiter,
    session_rate_limiter,
    upload_rate_limiter,
)
from app.services.supabase_storage import SupabaseItemRepository
from app.services.verification import GeneratedQuestion, GradedQuestionScore, GradingOutput


class SharedCampusBackend:
    """In-memory state shared across items, matching, claims, sessions, and notifications."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.item_private: dict[str, dict[str, Any]] = {}
        self.item_images: list[dict[str, Any]] = []
        self.matches: dict[str, dict[str, Any]] = {}
        self.claims: dict[str, dict[str, Any]] = {}
        self.claim_questions: list[dict[str, Any]] = []
        self.sessions: dict[str, dict[str, Any]] = {}
        self.messages: list[dict[str, Any]] = []
        self.notifications: list[dict[str, Any]] = []
        self.points: dict[str, int] = {}
        self.events: list[dict[str, Any]] = []


class E2EItemRepo(SupabaseItemRepository):
    def __init__(self, db: SharedCampusBackend) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.db = db

    async def upload_storage_object(self, bucket: str, object_path: str, data: bytes, content_type: str) -> None:
        return None

    async def create_signed_preview_urls(self, preview_paths: list[str], expires_in: int = 3600) -> dict[str, str]:
        return {p: f"https://signed.local/item-previews/{p}" for p in preview_paths}

    async def insert_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {**payload, "created_at": "2026-12-25T10:00:00+00:00"}
        self.db.items[row["id"]] = row
        return row

    async def insert_item_private(self, payload: dict[str, Any]) -> None:
        self.db.item_private[payload["item_id"]] = payload

    async def insert_item_images(self, rows: list[dict[str, Any]]) -> None:
        self.db.item_images.extend(rows)

    async def enqueue_match_job(self, item_id: str) -> None:
        return None

    async def log_agent_event(self, item_id: str, step: str, summary: str) -> None:
        self.db.events.append({"item_id": item_id, "step": step, "summary": summary})


class E2EMatchingStore(SupabaseMatchingStore):
    def __init__(self, db: SharedCampusBackend) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.db = db

    async def get_item_with_private(self, item_id: str) -> dict[str, Any] | None:
        item = self.db.items.get(item_id)
        if not item:
            return None
        return {
            **item,
            "item_private": self.db.item_private.get(item_id, {}),
            "item_images": [],
        }

    async def save_item_enrichment(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    async def retrieve_candidates(self, source_item: dict[str, Any], *_args: Any) -> list[dict[str, Any]]:
        out = []
        for item in self.db.items.values():
            if item["id"] != source_item["id"] and item["kind"] != source_item["kind"] and item["status"] == "open":
                out.append({**item, "text_similarity": 0.96, "image_similarity": None})
        return out

    async def upsert_match(self, *, lost_item_id: str, found_item_id: str, score: float, breakdown: dict[str, Any], status: str) -> dict[str, Any]:
        mid = f"match-{lost_item_id}-{found_item_id}"
        row = {
            "id": mid,
            "lost_item_id": lost_item_id,
            "found_item_id": found_item_id,
            "score": score,
            "breakdown": breakdown,
            "status": status,
        }
        self.db.matches[mid] = row
        return row

    async def notify_once(self, *, user_id: str, title: str, link: str) -> None:
        self.db.notifications.append({"user_id": user_id, "title": title, "link": link})

    async def log_event(self, *, step: str, summary: str, item_id: str | None = None, match_id: str | None = None) -> None:
        self.db.events.append({"item_id": item_id, "match_id": match_id, "step": step, "summary": summary})


class E2EClaimRepo(SupabaseClaimRepository):
    def __init__(self, db: SharedCampusBackend) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.db = db

    async def get_match_with_items(self, match_id: str) -> dict[str, Any] | None:
        m = self.db.matches.get(match_id)
        if not m:
            return None
        lost = self.db.items[m["lost_item_id"]]
        found = self.db.items[m["found_item_id"]]
        return {
            **m,
            "lost_item": lost,
            "found_item": {**found, "item_private": self.db.item_private.get(found["id"], {})},
        }

    async def has_active_claim_or_session_for_found_item(self, found_item_id: str, exclude_claimant_id: str) -> bool:
        for s in self.db.sessions.values():
            if s.get("found_item_id") == found_item_id and s.get("status") in ("scheduled", "completed") and s.get("owner_id") != exclude_claimant_id:
                return True
        return False

    async def get_existing_claim(self, match_id: str, claimant_id: str) -> dict[str, Any] | None:
        for c in self.db.claims.values():
            if c["match_id"] == match_id and c["claimant_id"] == claimant_id:
                return c
        return None

    async def get_claim_by_id(self, claim_id: str) -> dict[str, Any] | None:
        c = self.db.claims.get(claim_id)
        if not c:
            return None
        return {**c, "match": await self.get_match_with_items(c["match_id"])}

    async def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.db.claims[payload["id"]] = dict(payload)
        return self.db.claims[payload["id"]]

    async def update_claim(self, claim_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self.db.claims[claim_id].update(updates)
        return self.db.claims[claim_id]

    async def insert_questions(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        inserted = [{**r, "user_answer": None, "score": None} for r in rows]
        self.db.claim_questions.extend(inserted)
        return inserted

    async def list_questions(self, claim_id: str) -> list[dict[str, Any]]:
        return [q for q in self.db.claim_questions if q["claim_id"] == claim_id]

    async def save_question_grade(self, question_id: str, user_answer: str, score: float) -> None:
        for q in self.db.claim_questions:
            if q["id"] == question_id:
                q["user_answer"] = user_answer
                q["score"] = score

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.db.notifications.append({"user_id": user_id, "type": notif_type, "title": title, "link": link})

    async def update_match_status(self, match_id: str, new_status: str) -> None:
        self.db.matches[match_id]["status"] = new_status

    async def ensure_handover_session(self, claim_id: str, finder_id: str, owner_id: str, found_item_id: str | None = None) -> None:
        sid = f"sess-{claim_id}"
        self.db.sessions[sid] = {
            "id": sid,
            "claim_id": claim_id,
            "finder_id": finder_id,
            "owner_id": owner_id,
            "found_item_id": found_item_id,
            "status": "scheduled",
            "pickup_place": "",
            "pickup_time": None,
            "pickup_proposed_by": None,
            "pickup_accepted": False,
            "handover_code_hash": None,
            "handover_code_expires_at": None,
            "handover_attempts": 0,
            "created_at": "2026-12-25T10:10:00+00:00",
        }


class E2ESessionRepo(SupabaseSessionRepository):
    def __init__(self, db: SharedCampusBackend) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.db = db

    def _hydrate(self, s: dict[str, Any]) -> dict[str, Any]:
        claim = self.db.claims[s["claim_id"]]
        match = self.db.matches[claim["match_id"]]
        lost = self.db.items[match["lost_item_id"]]
        found = self.db.items[match["found_item_id"]]
        return {
            **s,
            "messages": [m for m in self.db.messages if m["session_id"] == s["id"]],
            "claim": {
                **claim,
                "match": {
                    **match,
                    "lost_item": lost,
                    "found_item": {**found, "item_images": []},
                },
            },
        }

    async def list_user_sessions(self, user_id: str) -> list[dict[str, Any]]:
        return [
            self._hydrate(s)
            for s in self.db.sessions.values()
            if user_id in (s["finder_id"], s["owner_id"])
        ]

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        s = self.db.sessions.get(session_id)
        return self._hydrate(s) if s else None

    async def insert_message(self, session_id: str, sender_id: str, body: str) -> dict[str, Any]:
        msg = {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "sender_id": sender_id,
            "body": body,
            "created_at": "2026-12-25T10:15:00+00:00",
        }
        self.db.messages.append(msg)
        return msg

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self.db.sessions[session_id].update(updates)
        return self.db.sessions[session_id]

    async def mark_items_returned(self, lost_item_id: str, found_item_id: str) -> None:
        self.db.items[lost_item_id]["status"] = "returned"
        self.db.items[found_item_id]["status"] = "returned"

    async def get_user_email(self, _user_id: str) -> str | None:
        return None

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        self.db.notifications.append({"user_id": user_id, "type": notif_type, "title": title, "link": link})

    async def sign_original_url_map(self, paths: list[str], expires_in: int = 3600) -> dict[str, str]:
        return {}

    async def award_thank_you_points(self, user_id: str, points: int) -> int:
        self.db.points[user_id] = self.db.points.get(user_id, 0) + points
        return self.db.points[user_id]


def _make_jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (400, 300), color=(30, 80, 160)).save(buf, format="JPEG")
    return buf.getvalue()


def _profile(uid: str) -> AuthenticatedProfile:
    return AuthenticatedProfile(id=uid, email=f"{uid}@campus.edu", name=uid, department="CS", role="student", blocked=False)


def test_full_end_to_end_recovery_flow_and_race_guard(monkeypatch: Any) -> None:
    for limiter in (claim_rate_limiter, upload_rate_limiter, ai_rate_limiter, session_rate_limiter, handover_rate_limiter):
        limiter.reset()

    db = SharedCampusBackend()
    app.dependency_overrides[get_item_repository] = lambda: E2EItemRepo(db)
    app.dependency_overrides[get_claim_repository] = lambda: E2EClaimRepo(db)
    app.dependency_overrides[get_session_repository] = lambda: E2ESessionRepo(db)

    monkeypatch.setattr(
        claims_route_module,
        "generate_verification_questions",
        lambda **_kw: [
            GeneratedQuestion(question="Q1 sticker?", expected_answer="mountain sticker"),
            GeneratedQuestion(question="Q2 dent?", expected_answer="bottom rim"),
            GeneratedQuestion(question="Q3 cap?", expected_answer="black straw"),
        ],
    )
    monkeypatch.setattr(
        claims_route_module,
        "grade_verification_answers",
        lambda *, qa_pairs, settings: GradingOutput(
            confidence=0.95,
            per_question=[GradedQuestionScore(question_id=p["id"], score=0.95) for p in qa_pairs],
        ),
    )

    try:
        client = TestClient(app)

        # 1. Owner A reports lost item
        app.dependency_overrides[get_current_user] = lambda: _profile("owner-a")
        lost_resp = client.post(
            "/items",
            data={
                "payload": json.dumps(
                    {
                        "kind": "lost",
                        "category": "bottles",
                        "title": "Navy Hydro Flask",
                        "colour": "Navy",
                        "brand": "Hydro Flask",
                        "secret_details": "Mountain sticker and dent on base",
                        "place_name": "Main Library",
                        "lat": 37.4266,
                        "lng": -122.1670,
                        "occurred_from": "2026-12-25T09:00:00Z",
                        "occurred_to": "2026-12-25T11:00:00Z",
                    }
                )
            },
        )
        assert lost_resp.status_code == 201
        lost_id = lost_resp.json()["id"]

        # 2. Finder B reports found item with photo
        app.dependency_overrides[get_current_user] = lambda: _profile("finder-b")
        found_resp = client.post(
            "/items",
            data={
                "payload": json.dumps(
                    {
                        "kind": "found",
                        "category": "bottles",
                        "title": "Navy Hydro Flask",
                        "colour": "Navy",
                        "brand": "Hydro Flask",
                        "secret_details": "Mountain sticker, dent on bottom rim, black straw cap",
                        "place_name": "Main Library",
                        "lat": 37.4266,
                        "lng": -122.1670,
                        "occurred_from": "2026-12-25T10:30:00Z",
                    }
                )
            },
            files=[("photos", ("bottle.jpg", _make_jpeg(), "image/jpeg"))],
        )
        assert found_resp.status_code == 201
        found_id = found_resp.json()["id"]

        # 3. Matching agent runs -> creates match
        match_summary = asyncio.run(run_matching_pipeline(lost_id, E2EMatchingStore(db), Settings(gemini_api_key=None)))
        assert match_summary["matches"] == 1
        match_id = next(iter(db.matches.keys()))

        # 4. Owner A starts claim and passes 3 questions -> handover session created
        app.dependency_overrides[get_current_user] = lambda: _profile("owner-a")
        claim_start = client.post("/claims/start", json={"match_id": match_id}).json()
        claim_ans = client.post(
            f"/claims/{claim_start['id']}/answer",
            json={"answers": [{"question_id": q["id"], "answer": "mountain sticker, bottom dent, black straw"} for q in claim_start["questions"]]},
        ).json()
        assert claim_ans["status"] == "passed"
        assert len(db.sessions) == 1
        sess_id = next(iter(db.sessions.keys()))

        # 5. Race condition check: User C with another lost item matched to SAME found item gets 409
        db.items["lost-c"] = {**db.items[lost_id], "id": "lost-c", "owner_id": "user-c"}
        db.matches["match-c"] = {
            "id": "match-c",
            "lost_item_id": "lost-c",
            "found_item_id": found_id,
            "score": 0.80,
            "breakdown": {},
            "status": "notified",
        }
        app.dependency_overrides[get_current_user] = lambda: _profile("user-c")
        competing = client.post("/claims/start", json={"match_id": "match-c"})
        assert competing.status_code == 409

        # 6. Owner A & Finder B chat, schedule pickup, exchange 6-digit code, confirm handover
        app.dependency_overrides[get_current_user] = lambda: _profile("owner-a")
        assert client.post(f"/sessions/{sess_id}/messages", json={"body": "Meet at Library desk at 2pm?"}).status_code == 201
        code_res = client.post(f"/sessions/{sess_id}/handover-code").json()

        app.dependency_overrides[get_current_user] = lambda: _profile("finder-b")
        confirm = client.post(f"/sessions/{sess_id}/confirm-handover", json={"code": code_res["code"]})
        assert confirm.status_code == 200
        assert confirm.json()["status"] == "completed"
        assert db.items[lost_id]["status"] == "returned"
        assert db.items[found_id]["status"] == "returned"
        assert db.points["finder-b"] == THANK_YOU_POINTS_PER_HANDOVER
    finally:
        app.dependency_overrides.clear()
