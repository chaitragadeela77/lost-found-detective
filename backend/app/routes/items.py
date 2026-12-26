"""Item reporting, Gemini photo analysis, My Reports, and privacy-safe Browse routes."""

import asyncio
from datetime import datetime
import json
import logging
import time
from typing import Literal
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings, get_settings
from app.services.images import (
    MAX_IMAGE_BYTES,
    MAX_PHOTOS_PER_ITEM,
    SanitizedImage,
    validate_and_sanitize_image,
)
from app.services.rate_limit import ai_rate_limiter, upload_rate_limiter
from app.services.supabase_storage import SupabaseItemRepository
from app.services.vision import (
    GEMINI_TOTAL_TIMEOUT_SECONDS,
    ItemCategory,
    ItemVisionSuggestion,
    analyze_item_images,
)
from app.services.worker import process_pending_jobs_once

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/items", tags=["items"])


def get_item_repository(settings: Settings = Depends(get_settings)) -> SupabaseItemRepository:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured.",
        )
    return SupabaseItemRepository(
        supabase_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key.get_secret_value(),
    )


class CreateItemPayload(BaseModel):
    """Validated payload for creating a lost or found item report."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["lost", "found"]
    category: ItemCategory
    title: str = Field(..., min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    colour: str = Field(default="", max_length=64)
    brand: str = Field(default="", max_length=80)
    secret_details: str = Field(default="", max_length=2000)
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    place_name: str = Field(..., min_length=2, max_length=160)

    @model_validator(mode="after")
    def validate_time_window(self) -> "CreateItemPayload":
        if self.occurred_from and self.occurred_to and self.occurred_from > self.occurred_to:
            raise ValueError("Start time must be before or equal to end time.")
        return self


class UpdateItemPayload(BaseModel):
    """Validated payload for editing or closing an existing report."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "closed"] | None = None
    category: ItemCategory | None = None
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    colour: str | None = Field(default=None, max_length=64)
    brand: str | None = Field(default=None, max_length=80)
    secret_details: str | None = Field(default=None, max_length=2000)
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    place_name: str | None = Field(default=None, min_length=2, max_length=160)


class BrowseItemResponse(BaseModel):
    """Privacy-safe browse item: only category, blurred preview, rough area, and date."""

    id: str
    kind: Literal["lost", "found"]
    status: str
    category: str
    place_name: str
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    created_at: datetime
    preview_urls: list[str] = Field(default_factory=list)


class MyItemResponse(BaseModel):
    """Owner-visible item representation for My Reports."""

    id: str
    kind: Literal["lost", "found"]
    status: str
    category: str
    title: str
    description: str
    colour: str
    brand: str
    secret_details: str
    place_name: str
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    lat: float | None = None
    lng: float | None = None
    created_at: datetime
    preview_urls: list[str] = Field(default_factory=list)


async def _sanitize_uploads(files: list[UploadFile]) -> tuple[list[SanitizedImage], float, float, int]:
    if len(files) > MAX_PHOTOS_PER_ITEM:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"You can upload at most {MAX_PHOTOS_PER_ITEM} photos.",
        )
    sanitized: list[SanitizedImage] = []
    upload_ms = 0.0
    process_ms = 0.0
    total_bytes = 0
    for upload in files:
        t_read = time.perf_counter()
        # Read at most MAX_IMAGE_BYTES + 1 byte so huge payloads fail fast without OOM
        raw = await upload.read(MAX_IMAGE_BYTES + 1)
        upload_ms += (time.perf_counter() - t_read) * 1000.0
        total_bytes += len(raw)
        if len(raw) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Each image must be 5 MB or smaller.",
            )
        t_proc = time.perf_counter()
        sanitized.append(await asyncio.to_thread(validate_and_sanitize_image, raw, upload.content_type))
        process_ms += (time.perf_counter() - t_proc) * 1000.0
    return sanitized, upload_ms, process_ms, total_bytes


@router.post("/analyze-photos", response_model=ItemVisionSuggestion)
async def analyze_photos_endpoint(
    photos: list[UploadFile] = File(default=[]),
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ItemVisionSuggestion:
    """Validate uploaded photos, strip metadata, resize to 1280px, and ask Gemini Vision (20s total timeout)."""
    ai_rate_limiter.check(current_user.id)
    if not photos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Upload at least one photo to analyze.",
        )
    t_total = time.perf_counter()
    sanitized, upload_ms, process_ms, total_bytes = await _sanitize_uploads(photos)
    image_inputs = [(item.original_bytes, item.original_mime) for item in sanitized]

    t_ai = time.perf_counter()
    outcome = "ok"
    try:
        suggestion = await asyncio.wait_for(
            asyncio.to_thread(analyze_item_images, image_inputs, settings),
            timeout=GEMINI_TOTAL_TIMEOUT_SECONDS,
        )
        if not suggestion.ai_analyzed:
            outcome = "unconfigured"
    except (TimeoutError, asyncio.TimeoutError):
        outcome = "timeout"
        suggestion = ItemVisionSuggestion(ai_analyzed=False)
    except Exception:  # noqa: BLE001
        outcome = "error"
        suggestion = ItemVisionSuggestion(ai_analyzed=False)

    gemini_ms = (time.perf_counter() - t_ai) * 1000.0
    total_ms = (time.perf_counter() - t_total) * 1000.0
    logger.info(
        "analyze_photos outcome=%s file_count=%d total_bytes=%d upload_ms=%.1f image_processing_ms=%.1f gemini_ms=%.1f total_ms=%.1f",
        outcome,
        len(photos),
        total_bytes,
        upload_ms,
        process_ms,
        gemini_ms,
        total_ms,
    )
    return suggestion


async def _trigger_pending_jobs_safe(settings: Settings) -> None:
    """Best-effort immediate job trigger after POST /items; durable jobs table retries on failure."""
    try:
        await process_pending_jobs_once(settings)
    except Exception:  # noqa: BLE001
        return None


@router.post("", response_model=MyItemResponse, status_code=status.HTTP_201_CREATED)
async def create_item_endpoint(
    background_tasks: BackgroundTasks,
    payload: str = Form(...),
    photos: list[UploadFile] = File(default=[]),
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseItemRepository = Depends(get_item_repository),
    settings: Settings = Depends(get_settings),
) -> MyItemResponse:
    """Create a lost or found item, generate blurred previews, and enqueue a match job."""
    upload_rate_limiter.check(current_user.id)
    try:
        parsed = CreateItemPayload.model_validate(json.loads(payload))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid item payload: {exc}",
        ) from exc

    if parsed.kind == "found" and len(photos) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one photo is required when reporting a found item.",
        )

    sanitized, _upload_ms, _process_ms, _total_bytes = await _sanitize_uploads(photos)
    item_id = str(uuid.uuid4())

    created = await repo.insert_item(
        {
            "id": item_id,
            "owner_id": current_user.id,
            "kind": parsed.kind,
            "status": "open",
            "category": parsed.category,
            "title": parsed.title.strip(),
            "description": parsed.description.strip(),
            "colour": parsed.colour.strip(),
            "brand": parsed.brand.strip(),
            "occurred_from": parsed.occurred_from.isoformat() if parsed.occurred_from else None,
            "occurred_to": parsed.occurred_to.isoformat() if parsed.occurred_to else None,
            "lat": parsed.lat,
            "lng": parsed.lng,
            "place_name": parsed.place_name.strip(),
        }
    )

    await repo.insert_item_private(
        {
            "item_id": item_id,
            "secret_details": parsed.secret_details.strip(),
            "ai_attributes": {
                "category": parsed.category,
                "colour": parsed.colour.strip(),
                "brand": parsed.brand.strip(),
            },
        }
    )

    image_rows: list[dict[str, str]] = []
    preview_paths: list[str] = []
    for idx, img in enumerate(sanitized):
        photo_id = f"{idx + 1}-{uuid.uuid4().hex[:8]}"
        orig_path = f"{current_user.id}/{item_id}/{photo_id}.{img.extension}"
        prev_path = f"{current_user.id}/{item_id}/{photo_id}-blur.jpg"

        await repo.upload_storage_object("item-originals", orig_path, img.original_bytes, img.original_mime)
        await repo.upload_storage_object("item-previews", prev_path, img.preview_bytes, img.preview_mime)

        image_rows.append({"item_id": item_id, "path": orig_path, "preview_path": prev_path})
        preview_paths.append(prev_path)

    await repo.insert_item_images(image_rows)
    await repo.enqueue_match_job(item_id)
    await repo.log_agent_event(item_id, "intake", f"Created {parsed.kind} item report and queued match job.")
    # Process immediately in background (works in both local dev and production);
    # durable jobs table + startup recovery + 10-min cron remain as safety nets.
    background_tasks.add_task(_trigger_pending_jobs_safe, settings)

    signed_map = await repo.create_signed_preview_urls(preview_paths)
    return MyItemResponse(
        id=created["id"],
        kind=created["kind"],
        status=created["status"],
        category=created["category"],
        title=created["title"],
        description=created["description"],
        colour=created["colour"],
        brand=created["brand"],
        secret_details=parsed.secret_details.strip(),
        place_name=created["place_name"],
        occurred_from=created.get("occurred_from"),
        occurred_to=created.get("occurred_to"),
        lat=created.get("lat"),
        lng=created.get("lng"),
        created_at=created["created_at"],
        preview_urls=[signed_map[p] for p in preview_paths if p in signed_map],
    )


@router.get("/browse", response_model=list[BrowseItemResponse])
async def browse_items_endpoint(
    kind: Literal["lost", "found"] | None = Query(default=None),
    category: ItemCategory | None = Query(default=None),
    area: str | None = Query(default=None, max_length=80),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    _current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseItemRepository = Depends(get_item_repository),
) -> list[BrowseItemResponse]:
    """Browse open/matched items exposing only category, blurred preview, rough area, and date."""
    rows = await repo.list_browse_items(
        kind=kind,
        category=category,
        area=area.strip() if area else None,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
    )

    all_preview_paths = [
        img["preview_path"]
        for row in rows
        for img in (row.get("item_images") or [])
        if img.get("preview_path")
    ]
    signed_map = await repo.create_signed_preview_urls(all_preview_paths)

    results: list[BrowseItemResponse] = []
    for row in rows:
        paths = [
            img["preview_path"]
            for img in (row.get("item_images") or [])
            if img.get("preview_path")
        ]
        results.append(
            BrowseItemResponse(
                id=row["id"],
                kind=row["kind"],
                status=row["status"],
                category=row["category"],
                place_name=row.get("place_name", ""),
                occurred_from=row.get("occurred_from"),
                occurred_to=row.get("occurred_to"),
                created_at=row["created_at"],
                preview_urls=[signed_map[p] for p in paths if p in signed_map],
            )
        )
    return results


@router.get("/mine", response_model=list[MyItemResponse])
async def my_items_endpoint(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseItemRepository = Depends(get_item_repository),
) -> list[MyItemResponse]:
    """List reports owned by the signed-in user."""
    rows = await repo.list_my_items(current_user.id)
    all_preview_paths = [
        img["preview_path"]
        for row in rows
        for img in (row.get("item_images") or [])
        if img.get("preview_path")
    ]
    signed_map = await repo.create_signed_preview_urls(all_preview_paths)

    items: list[MyItemResponse] = []
    for row in rows:
        priv = row.get("item_private")
        if isinstance(priv, list):
            secret = priv[0].get("secret_details", "") if priv else ""
        elif isinstance(priv, dict):
            secret = priv.get("secret_details", "")
        else:
            secret = ""

        paths = [
            img["preview_path"]
            for img in (row.get("item_images") or [])
            if img.get("preview_path")
        ]
        items.append(
            MyItemResponse(
                id=row["id"],
                kind=row["kind"],
                status=row["status"],
                category=row["category"],
                title=row["title"],
                description=row.get("description", ""),
                colour=row.get("colour", ""),
                brand=row.get("brand", ""),
                secret_details=secret,
                place_name=row.get("place_name", ""),
                occurred_from=row.get("occurred_from"),
                occurred_to=row.get("occurred_to"),
                lat=row.get("lat"),
                lng=row.get("lng"),
                created_at=row["created_at"],
                preview_urls=[signed_map[p] for p in paths if p in signed_map],
            )
        )
    return items


@router.patch("/{item_id}", response_model=MyItemResponse)
async def update_my_item_endpoint(
    item_id: str,
    body: UpdateItemPayload,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseItemRepository = Depends(get_item_repository),
) -> MyItemResponse:
    """Edit or close an item owned by the signed-in user (or admin)."""
    existing = await repo.get_item_by_id(item_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")

    if existing["owner_id"] != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit or close your own reports.",
        )

    updates: dict[str, object] = {}
    for field in ("status", "category", "title", "description", "colour", "brand", "place_name", "lat", "lng"):
        val = getattr(body, field)
        if val is not None:
            updates[field] = val.strip() if isinstance(val, str) else val

    if body.occurred_from is not None:
        updates["occurred_from"] = body.occurred_from.isoformat()
    if body.occurred_to is not None:
        updates["occurred_to"] = body.occurred_to.isoformat()

    updated = await repo.update_item(item_id, updates) if updates else existing
    if body.secret_details is not None:
        await repo.update_item_private(item_id, body.secret_details.strip())

    priv = existing.get("item_private")
    if body.secret_details is not None:
        secret = body.secret_details.strip()
    elif isinstance(priv, list):
        secret = priv[0].get("secret_details", "") if priv else ""
    elif isinstance(priv, dict):
        secret = priv.get("secret_details", "")
    else:
        secret = ""

    paths = [
        img["preview_path"]
        for img in (existing.get("item_images") or [])
        if img.get("preview_path")
    ]
    signed_map = await repo.create_signed_preview_urls(paths)

    return MyItemResponse(
        id=updated["id"],
        kind=updated["kind"],
        status=updated["status"],
        category=updated["category"],
        title=updated["title"],
        description=updated.get("description", ""),
        colour=updated.get("colour", ""),
        brand=updated.get("brand", ""),
        secret_details=secret,
        place_name=updated.get("place_name", ""),
        occurred_from=updated.get("occurred_from"),
        occurred_to=updated.get("occurred_to"),
        lat=updated.get("lat"),
        lng=updated.get("lng"),
        created_at=updated["created_at"],
        preview_urls=[signed_map[p] for p in paths if p in signed_map],
    )
