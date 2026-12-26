"""Unit tests for the matching state machine, scoring, weight rescaling, backoff, and idempotency."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import Settings
from app.services.gemini_retry import call_with_backoff
from app.services.matching_agent import SupabaseMatchingStore, run_matching_pipeline
from app.services.scoring import (
    blend_final_score,
    classify_score,
    compute_weighted_score,
    is_time_compatible,
)
from app.services.vision import _scrub_secrets


def test_weight_rescaling_without_photo() -> None:
    """When either side has no photo, image weight (0.35) is dropped and remaining weights sum to 1.0."""
    bd = compute_weighted_score(
        image_sim=None,
        text_sim=1.0,
        attr_score=1.0,
        dist_score=1.0,
        time_score=1.0,
    )
    assert bd.rescaled_without_image is True
    assert bd.image is None
    assert bd.heuristic_score == 1.0

    bd_half = compute_weighted_score(
        image_sim=None,
        text_sim=0.5,
        attr_score=0.5,
        dist_score=0.5,
        time_score=0.5,
    )
    assert bd_half.heuristic_score == 0.5


def test_time_eligibility_one_hour_tolerance() -> None:
    lost_from = datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc)
    assert is_time_compatible(lost_from, lost_from - timedelta(minutes=45)) is True
    assert is_time_compatible(lost_from, lost_from - timedelta(hours=1, minutes=5)) is False
    assert is_time_compatible(lost_from, lost_from + timedelta(hours=3)) is True


def test_score_classification_thresholds() -> None:
    assert classify_score(0.75) == "match"
    assert classify_score(0.88) == "match"
    assert classify_score(0.7499) == "possible"
    assert classify_score(0.55) == "possible"
    assert classify_score(0.5499) == "watch"
    assert blend_final_score(0.80, None) == 0.80


def test_secret_details_never_appear_in_reasons() -> None:
    reasons = [
        "Both are navy Hydro Flask bottles found near Main Library.",
        "Mentions sticker #4291 inside cap.",
    ]
    cleaned = _scrub_secrets(reasons, ["sticker #4291"])
    assert len(cleaned) == 1
    assert "4291" not in cleaned[0]


def test_gemini_rate_limit_retry_with_backoff() -> None:
    attempts = {"count": 0}
    sleeps: list[float] = []

    class RateLimitError(Exception):
        status_code = 429

    def flaky_call() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise RateLimitError("429 Resource Exhausted")
        return "ok"

    result = call_with_backoff(flaky_call, max_retries=4, base_delay=0.5, sleep_fn=sleeps.append)
    assert result == "ok"
    assert attempts["count"] == 3
    assert len(sleeps) == 2
    assert sleeps[1] >= sleeps[0]


class InMemoryMatchingStore(SupabaseMatchingStore):
    """Fake store verifying all 5 state-machine steps and idempotency."""

    def __init__(self) -> None:
        super().__init__("https://example.supabase.co", "sb_secret_fake")
        self.source_item: dict[str, Any] = {
            "id": "lost-1",
            "owner_id": "user-a",
            "kind": "lost",
            "status": "open",
            "category": "bottles",
            "title": "Navy Hydro Flask 32oz",
            "description": "Wide mouth bottle with black lid",
            "colour": "Navy",
            "brand": "Hydro Flask",
            "occurred_from": "2026-12-20T14:00:00+00:00",
            "occurred_to": "2026-12-20T16:00:00+00:00",
            "lat": 37.4266,
            "lng": -122.1670,
            "place_name": "Main Library",
            "item_private": {
                "secret_details": "Dent near base and serial 9981",
                "text_embedding": [0.1] * 768,
                "image_embedding": None,
            },
            "item_images": [],
        }
        self.candidates = [
            {
                "id": "found-1",
                "owner_id": "user-b",
                "kind": "found",
                "status": "open",
                "category": "bottles",
                "title": "Navy Hydro Flask bottle",
                "description": "Found on 2nd floor table",
                "colour": "Navy",
                "brand": "Hydro Flask",
                "occurred_from": "2026-12-20T15:30:00+00:00",
                "lat": 37.4267,
                "lng": -122.1671,
                "place_name": "Main Library",
                "text_similarity": 0.94,
                "image_similarity": None,
            },
            # Excluded because same user
            {
                "id": "found-same-user",
                "owner_id": "user-a",
                "kind": "found",
                "status": "open",
                "category": "bottles",
                "title": "Same user bottle",
                "occurred_from": "2026-12-20T15:30:00+00:00",
                "text_similarity": 0.99,
            },
            # Excluded because found 3 hours before lost_from (> 1h tolerance)
            {
                "id": "found-too-early",
                "owner_id": "user-c",
                "kind": "found",
                "status": "open",
                "category": "bottles",
                "title": "Earlier bottle",
                "occurred_from": "2026-12-20T11:00:00+00:00",
                "text_similarity": 0.95,
            },
        ]
        self.matches: dict[tuple[str, str], dict[str, Any]] = {}
        self.notifications: list[tuple[str, str]] = []
        self.events: list[dict[str, Any]] = []

    async def get_item_with_private(self, item_id: str) -> dict[str, Any] | None:
        return self.source_item if item_id == self.source_item["id"] else None

    async def save_item_enrichment(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    async def retrieve_candidates(self, *_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        return self.candidates

    async def upsert_match(
        self,
        *,
        lost_item_id: str,
        found_item_id: str,
        score: float,
        breakdown: dict[str, Any],
        status: str,
    ) -> dict[str, Any]:
        key = (lost_item_id, found_item_id)
        row = {
            "id": f"match-{lost_item_id}-{found_item_id}",
            "lost_item_id": lost_item_id,
            "found_item_id": found_item_id,
            "score": score,
            "breakdown": breakdown,
            "status": status,
        }
        self.matches[key] = row
        return row

    async def notify_once(self, *, user_id: str, title: str, link: str) -> None:
        if (user_id, link) not in self.notifications:
            self.notifications.append((user_id, link))

    async def log_event(
        self,
        *,
        step: str,
        summary: str,
        item_id: str | None = None,
        match_id: str | None = None,
    ) -> None:
        self.events.append({"step": step, "summary": summary, "item_id": item_id, "match_id": match_id})


def test_matching_state_machine_is_idempotent_when_run_twice() -> None:
    store = InMemoryMatchingStore()
    settings = Settings(gemini_api_key=None)

    first = asyncio.run(run_matching_pipeline("lost-1", store, settings))
    second = asyncio.run(run_matching_pipeline("lost-1", store, settings))

    assert first["matches"] == 1
    assert second["matches"] == 1
    assert len(store.matches) == 1
    assert len(store.notifications) == 1  # No duplicate notification on second run

    steps = {ev["step"] for ev in store.events}
    assert steps == {"enrich", "retrieve", "score", "recheck", "decide"}


def test_identical_pair_from_different_accounts_matches_even_if_recheck_times_out(monkeypatch: Any) -> None:
    """Proves an identical lost/found pair from two different accounts creates a match >= 0.75
    without lowering thresholds, even if Gemini re-check raises/times out."""
    import app.services.matching_agent as ma_module

    def hanging_recheck(*_args: Any, **_kwargs: Any) -> None:
        raise TimeoutError("Gemini recheck timed out")

    monkeypatch.setattr(ma_module, "recheck_match_pair", hanging_recheck)

    store = InMemoryMatchingStore()
    store.source_item["item_private"]["image_embedding"] = [0.2] * 768
    store.candidates[0]["image_similarity"] = 1.0
    store.candidates[0]["text_similarity"] = 0.99

    settings = Settings(gemini_api_key="fake-key-for-recheck-fallback")
    res = asyncio.run(run_matching_pipeline("lost-1", store, settings))

    assert res["matches"] == 1
    match = next(iter(store.matches.values()))
    assert match["score"] >= 0.75
    assert match["breakdown"]["image"] == 1.0
    assert any("fell back" in ev["summary"].lower() for ev in store.events if ev["step"] == "recheck")
