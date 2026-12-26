"""Tests for photo validation, EXIF stripping, item creation, ownership, and browse privacy."""

from io import BytesIO
import json
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from app.auth import AuthenticatedProfile, get_current_user
from app.main import app
from app.routes.items import get_item_repository
from app.services.images import validate_and_sanitize_image
from app.services.supabase_storage import SupabaseItemRepository


def _make_jpeg_bytes_with_exif() -> bytes:
    img = Image.new("RGB", (800, 600), color=(40, 90, 180))
    exif = Image.Exif()
    exif[271] = "TestCameraMaker"  # Make
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


class FakeItemRepo(SupabaseItemRepository):
    """In-memory repository capturing items, private rows, uploads, and queued jobs."""

    def __init__(self) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.items: dict[str, dict[str, Any]] = {}
        self.item_private: dict[str, dict[str, Any]] = {}
        self.item_images: list[dict[str, Any]] = []
        self.uploads: list[tuple[str, str, int]] = []
        self.jobs: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []

    async def upload_storage_object(self, bucket: str, object_path: str, data: bytes, content_type: str) -> None:
        self.uploads.append((bucket, object_path, len(data)))

    async def create_signed_preview_urls(self, preview_paths: list[str], expires_in: int = 3600) -> dict[str, str]:
        return {p: f"https://signed.local/item-previews/{p}" for p in preview_paths}

    async def insert_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        row = {**payload, "created_at": "2026-12-25T12:00:00Z"}
        self.items[row["id"]] = row
        return row

    async def insert_item_private(self, payload: dict[str, Any]) -> None:
        self.item_private[payload["item_id"]] = payload

    async def insert_item_images(self, rows: list[dict[str, Any]]) -> None:
        self.item_images.extend(rows)

    async def enqueue_match_job(self, item_id: str) -> None:
        self.jobs.append({"type": "match_item", "payload": {"item_id": item_id}, "status": "pending"})

    async def log_agent_event(self, item_id: str, step: str, summary: str) -> None:
        self.events.append({"item_id": item_id, "step": step, "summary": summary})

    async def list_browse_items(self, **_kwargs: Any) -> list[dict[str, Any]]:
        out = []
        for item in self.items.values():
            if item["status"] in ("open", "matched"):
                imgs = [
                    {"preview_path": img["preview_path"]}
                    for img in self.item_images
                    if img["item_id"] == item["id"]
                ]
                out.append({**item, "item_images": imgs})
        return out

    async def get_item_by_id(self, item_id: str) -> dict[str, Any] | None:
        item = self.items.get(item_id)
        if not item:
            return None
        priv = self.item_private.get(item_id)
        imgs = [
            {"preview_path": img["preview_path"]}
            for img in self.item_images
            if img["item_id"] == item_id
        ]
        return {**item, "item_private": priv, "item_images": imgs}

    async def update_item(self, item_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self.items[item_id].update(updates)
        return self.items[item_id]

    async def update_item_private(self, item_id: str, secret_details: str) -> None:
        if item_id in self.item_private:
            self.item_private[item_id]["secret_details"] = secret_details


def _user(uid: str, role: str = "student") -> AuthenticatedProfile:
    return AuthenticatedProfile(
        id=uid,
        email=f"{uid}@campus.edu",
        name="Test User",
        department="CS",
        role=role,
        blocked=False,
    )


def test_validate_and_sanitize_image_strips_exif_and_blurs_preview() -> None:
    raw = _make_jpeg_bytes_with_exif()
    sanitized = validate_and_sanitize_image(raw, "image/jpeg")

    with Image.open(BytesIO(sanitized.original_bytes)) as clean:
        assert len(clean.getexif()) == 0

    with Image.open(BytesIO(sanitized.preview_bytes)) as preview:
        assert max(preview.size) <= 640
        assert preview.format == "JPEG"


def test_found_item_requires_photo_and_lost_item_allows_no_photo() -> None:
    repo = FakeItemRepo()
    app.dependency_overrides[get_current_user] = lambda: _user("user-a")
    app.dependency_overrides[get_item_repository] = lambda: repo
    try:
        client = TestClient(app)

        found_payload = json.dumps(
            {
                "kind": "found",
                "category": "bottles",
                "title": "Blue bottle",
                "place_name": "Main Library",
            }
        )
        resp_found_no_photo = client.post("/items", data={"payload": found_payload})
        assert resp_found_no_photo.status_code == 422

        lost_payload = json.dumps(
            {
                "kind": "lost",
                "category": "bottles",
                "title": "Blue bottle",
                "secret_details": "Sticker on bottom",
                "place_name": "Main Library",
            }
        )
        resp_lost = client.post("/items", data={"payload": lost_payload})
        assert resp_lost.status_code == 201
        assert len(repo.jobs) == 1
        assert repo.jobs[0]["type"] == "match_item"
    finally:
        app.dependency_overrides.clear()


def test_create_found_item_saves_blurred_preview_and_browse_hides_secret_details() -> None:
    repo = FakeItemRepo()
    app.dependency_overrides[get_current_user] = lambda: _user("user-a")
    app.dependency_overrides[get_item_repository] = lambda: repo
    try:
        client = TestClient(app)
        payload = json.dumps(
            {
                "kind": "found",
                "category": "electronics",
                "title": "Black earbuds",
                "secret_details": "Initials AR scratched inside lid",
                "place_name": "Student Union",
                "lat": 37.4241,
                "lng": -122.1705,
            }
        )
        img_bytes = _make_jpeg_bytes_with_exif()
        resp = client.post(
            "/items",
            data={"payload": payload},
            files=[("photos", ("earbuds.jpg", img_bytes, "image/jpeg"))],
        )
        assert resp.status_code == 201

        buckets = {b for b, _, _ in repo.uploads}
        assert buckets == {"item-originals", "item-previews"}

        # Switch to User B and browse
        app.dependency_overrides[get_current_user] = lambda: _user("user-b")
        browse = client.get("/items/browse")
        assert browse.status_code == 200
        rows = browse.json()
        assert len(rows) == 1
        item = rows[0]
        assert item["category"] == "electronics"
        assert item["place_name"] == "Student Union"
        assert len(item["preview_urls"]) == 1
        assert "item-previews" in item["preview_urls"][0]
        assert "secret_details" not in item
        assert "title" not in item
        assert "lat" not in item
    finally:
        app.dependency_overrides.clear()


def test_user_cannot_edit_or_close_another_users_item() -> None:
    repo = FakeItemRepo()
    app.dependency_overrides[get_current_user] = lambda: _user("user-a")
    app.dependency_overrides[get_item_repository] = lambda: repo
    try:
        client = TestClient(app)
        payload = json.dumps(
            {
                "kind": "lost",
                "category": "keys",
                "title": "Dorm key",
                "place_name": "Dining Commons",
            }
        )
        created = client.post("/items", data={"payload": payload}).json()

        app.dependency_overrides[get_current_user] = lambda: _user("user-b")
        resp = client.patch(f"/items/{created['id']}", json={"status": "closed"})
        assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_analyze_photos_timeout_returns_manual_fallback_and_resizes_to_1280px(monkeypatch: Any) -> None:
    """When Gemini times out, /items/analyze-photos returns ai_analyzed=False instead of hanging/500."""
    import app.routes.items as items_module
    from app.services.rate_limit import ai_rate_limiter

    ai_rate_limiter.reset()
    big = Image.new("RGB", (2400, 1800), color=(20, 120, 200))
    buf = BytesIO()
    big.save(buf, format="JPEG")
    sanitized = validate_and_sanitize_image(buf.getvalue(), "image/jpeg")
    with Image.open(BytesIO(sanitized.original_bytes)) as resized:
        assert max(resized.size) <= 1280

    def slow_analyze(_images: Any, _settings: Any) -> Any:
        raise TimeoutError("Gemini timed out after 20s")

    monkeypatch.setattr(items_module, "analyze_item_images", slow_analyze)
    app.dependency_overrides[get_current_user] = lambda: _user("user-a")
    try:
        client = TestClient(app)
        resp = client.post(
            "/items/analyze-photos",
            files=[("photos", ("big.jpg", buf.getvalue(), "image/jpeg"))],
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ai_analyzed"] is False
    finally:
        app.dependency_overrides.clear()
