"""Matches and agent timeline endpoints."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, Field

from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings, get_settings
from app.services.rate_limit import ai_rate_limiter
from app.services.scoring import classify_score
from app.services.supabase_storage import SupabaseItemRepository
from app.services.worker import process_pending_jobs_once

router = APIRouter(prefix="/matches", tags=["matches"])


class AgentEventResponse(BaseModel):
    id: str
    step: str
    summary: str
    created_at: datetime


class MatchCounterpartSummary(BaseModel):
    id: str
    kind: Literal["lost", "found"]
    category: str
    place_name: str
    occurred_from: datetime | None = None
    created_at: datetime
    preview_urls: list[str] = Field(default_factory=list)


class MatchResponse(BaseModel):
    id: str
    score: float
    tier: Literal["match", "possible", "watch"]
    status: str
    reasons: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    breakdown: dict[str, Any] = Field(default_factory=dict)
    my_item_id: str
    my_item_title: str
    counterpart: MatchCounterpartSummary
    timeline: list[AgentEventResponse] = Field(default_factory=list)
    created_at: datetime


class MatchesPageResponse(BaseModel):
    matches: list[MatchResponse] = Field(default_factory=list)
    recent_events: list[AgentEventResponse] = Field(default_factory=list)


def _get_service_headers(secret_key: str) -> dict[str, str]:
    return {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }


@router.get("", response_model=MatchesPageResponse)
async def list_my_matches(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> MatchesPageResponse:
    """Return matches for the signed-in user along with plain-English agent timeline events."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured.",
        )

    base_url = settings.supabase_url.rstrip("/")
    secret = settings.supabase_secret_key.get_secret_value()
    headers = _get_service_headers(secret)

    async with httpx.AsyncClient(timeout=15.0) as client:
        my_items_resp = await client.get(
            f"{base_url}/rest/v1/items?owner_id=eq.{current_user.id}&select=id,title,kind",
            headers=headers,
        )
        if my_items_resp.status_code >= 400:
            raise HTTPException(status_code=502, detail="Could not load user items.")
        my_items = my_items_resp.json()
        if not my_items:
            return MatchesPageResponse(matches=[], recent_events=[])

        my_item_map = {row["id"]: row for row in my_items}
        ids_csv = ",".join(my_item_map.keys())

        matches_resp = await client.get(
            f"{base_url}/rest/v1/matches?or=(lost_item_id.in.({ids_csv}),found_item_id.in.({ids_csv}))&select=*,lost_item:items!matches_lost_item_id_fkey(id,kind,category,place_name,occurred_from,created_at,title,item_images(preview_path)),found_item:items!matches_found_item_id_fkey(id,kind,category,place_name,occurred_from,created_at,title,item_images(preview_path))&order=score.desc,created_at.desc",
            headers=headers,
        )
        if matches_resp.status_code >= 400:
            raise HTTPException(status_code=502, detail="Could not load matches.")
        raw_matches = matches_resp.json()

        events_resp = await client.get(
            f"{base_url}/rest/v1/agent_events?item_id=in.({ids_csv})&select=id,item_id,match_id,step,summary,created_at&order=created_at.asc&limit=40",
            headers=headers,
        )
        raw_events = events_resp.json() if events_resp.status_code == 200 else []

    repo = SupabaseItemRepository(base_url, secret)
    preview_paths: list[str] = []
    for m in raw_matches:
        for key in ("lost_item", "found_item"):
            obj = m.get(key) or {}
            for img in obj.get("item_images") or []:
                if img.get("preview_path"):
                    preview_paths.append(img["preview_path"])
    signed_map = await repo.create_signed_preview_urls(preview_paths)

    formatted_matches: list[MatchResponse] = []
    for m in raw_matches:
        lost_obj = m.get("lost_item") or {}
        found_obj = m.get("found_item") or {}

        if lost_obj.get("id") in my_item_map:
            my_obj, other_obj = lost_obj, found_obj
        else:
            my_obj, other_obj = found_obj, lost_obj

        breakdown = m.get("breakdown") or {}
        score = float(m.get("score") or 0.0)
        tier = breakdown.get("tier") or classify_score(score)

        other_paths = [
            img["preview_path"]
            for img in (other_obj.get("item_images") or [])
            if img.get("preview_path")
        ]
        item_events = [
            AgentEventResponse(
                id=ev["id"],
                step=ev["step"],
                summary=ev["summary"],
                created_at=ev["created_at"],
            )
            for ev in raw_events
            if ev.get("match_id") == m["id"] or ev.get("item_id") == my_obj.get("id")
        ]

        formatted_matches.append(
            MatchResponse(
                id=m["id"],
                score=score,
                tier=tier,
                status=m["status"],
                reasons=list(breakdown.get("reasons") or []),
                conflicts=list(breakdown.get("conflicts") or []),
                breakdown={
                    k: v
                    for k, v in breakdown.items()
                    if k in ("image", "text", "attributes", "distance", "time", "rescaled_without_image")
                },
                my_item_id=my_obj.get("id", ""),
                my_item_title=my_obj.get("title", "Your item"),
                counterpart=MatchCounterpartSummary(
                    id=other_obj.get("id", ""),
                    kind=other_obj.get("kind", "found"),
                    category=other_obj.get("category", "other"),
                    place_name=other_obj.get("place_name", "Campus"),
                    occurred_from=other_obj.get("occurred_from"),
                    created_at=other_obj.get("created_at") or m["created_at"],
                    preview_urls=[signed_map[p] for p in other_paths if p in signed_map],
                ),
                timeline=item_events,
                created_at=m["created_at"],
            )
        )

    recent_events = [
        AgentEventResponse(
            id=ev["id"],
            step=ev["step"],
            summary=ev["summary"],
            created_at=ev["created_at"],
        )
        for ev in raw_events
    ]

    return MatchesPageResponse(matches=formatted_matches, recent_events=recent_events)


@router.post("/run-jobs")
async def trigger_pending_jobs(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    """Process pending match jobs immediately (safe to call repeatedly)."""
    ai_rate_limiter.check(current_user.id)
    processed = await process_pending_jobs_once(settings)
    return {"processed": processed}
