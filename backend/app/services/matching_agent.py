"""5-step idempotent Matching Agent state machine (Enrich -> Retrieve -> Score -> Re-check -> Decide)."""

import asyncio
from dataclasses import asdict
from enum import Enum
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings
from app.matching_config import TOP_K_RETRIEVE, TOP_N_RECHECK
from app.services.embeddings import generate_image_embedding, generate_text_embedding
from app.services.scoring import (
    blend_final_score,
    classify_score,
    compute_weighted_score,
    is_time_compatible,
    score_attributes,
    score_distance,
    score_time,
)
from app.services.vision import recheck_match_pair


class MatchingState(str, Enum):
    ENRICH = "enrich"
    RETRIEVE = "retrieve"
    SCORE = "score"
    RECHECK = "recheck"
    DECIDE = "decide"


class SupabaseMatchingStore:
    """Server-only Supabase persistence for the matching agent."""

    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.secret_key = secret_key

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    async def get_item_with_private(self, item_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items?id=eq.{item_id}&select=*,item_private(*),item_images(path,preview_path)",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return None
        rows = resp.json()
        return rows[0] if rows else None

    async def download_original_image(self, path: str) -> tuple[bytes, str] | None:
        encoded = quote(path, safe="/")
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                f"{self.base_url}/storage/v1/object/item-originals/{encoded}",
                headers={"apikey": self.secret_key, "Authorization": f"Bearer {self.secret_key}"},
            )
        if resp.status_code >= 400:
            return None
        mime = resp.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        return resp.content, mime

    async def save_item_enrichment(
        self,
        item_id: str,
        ai_attributes: dict[str, Any],
        text_embedding: list[float] | None,
        image_embedding: list[float] | None,
    ) -> None:
        payload: dict[str, Any] = {"ai_attributes": ai_attributes}
        if text_embedding is not None:
            payload["text_embedding"] = text_embedding
        if image_embedding is not None:
            payload["image_embedding"] = image_embedding

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/item_private?item_id=eq.{item_id}",
                headers=self._headers(),
                json=payload,
            )
        resp.raise_for_status()

    async def retrieve_candidates(
        self,
        source_item: dict[str, Any],
        text_embedding: list[float] | None,
        image_embedding: list[float] | None,
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/rpc/retrieve_candidate_items",
                headers=self._headers(),
                json={
                    "p_source_item_id": source_item["id"],
                    "p_source_kind": source_item["kind"],
                    "p_source_owner_id": source_item["owner_id"],
                    "p_query_text_embedding": text_embedding,
                    "p_query_image_embedding": image_embedding,
                    "p_lost_from": source_item.get("occurred_from")
                    if source_item["kind"] == "lost"
                    else None,
                    "p_found_time": source_item.get("occurred_from")
                    if source_item["kind"] == "found"
                    else None,
                    "p_limit": TOP_K_RETRIEVE,
                },
            )
        resp.raise_for_status()
        return resp.json()

    async def upsert_match(
        self,
        *,
        lost_item_id: str,
        found_item_id: str,
        score: float,
        breakdown: dict[str, Any],
        status: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/matches?on_conflict=lost_item_id,found_item_id",
                headers=self._headers({"Prefer": "resolution=merge-duplicates,return=representation"}),
                json={
                    "lost_item_id": lost_item_id,
                    "found_item_id": found_item_id,
                    "score": score,
                    "breakdown": breakdown,
                    "status": status,
                },
            )
        resp.raise_for_status()
        rows = resp.json()
        return rows[0]

    async def notify_once(self, *, user_id: str, title: str, link: str) -> None:
        """Insert a notification idempotently (safe when a job runs twice)."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            existing = await client.get(
                f"{self.base_url}/rest/v1/notifications?user_id=eq.{user_id}&link=eq.{quote(link, safe='')}&select=id",
                headers=self._headers(),
            )
            if existing.status_code == 200 and existing.json():
                return
            await client.post(
                f"{self.base_url}/rest/v1/notifications",
                headers=self._headers(),
                json={
                    "user_id": user_id,
                    "type": "match",
                    "title": title,
                    "link": link,
                },
            )

    async def log_event(
        self,
        *,
        step: str,
        summary: str,
        item_id: str | None = None,
        match_id: str | None = None,
    ) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/agent_events",
                headers=self._headers(),
                json={
                    "item_id": item_id,
                    "match_id": match_id,
                    "step": step,
                    "summary": summary,
                },
            )


def _extract_private(item: dict[str, Any]) -> dict[str, Any]:
    priv = item.get("item_private")
    if isinstance(priv, list):
        return priv[0] if priv else {}
    if isinstance(priv, dict):
        return priv
    return {}


async def run_matching_pipeline(
    item_id: str,
    store: SupabaseMatchingStore,
    settings: Settings,
) -> dict[str, Any]:
    """Execute the 5-step matching state machine for an item (idempotent)."""
    item = await store.get_item_with_private(item_id)
    if not item:
        return {"item_id": item_id, "status": "not_found"}

    if item.get("status") != "open":
        await store.log_event(
            item_id=item_id,
            step=MatchingState.DECIDE.value,
            summary="Skipped matching because this report is no longer open.",
        )
        return {"item_id": item_id, "status": "skipped_closed"}

    priv = _extract_private(item)

    # ------------------------------------------------------------------
    # Step 1: ENRICH
    # ------------------------------------------------------------------
    text_input = " | ".join(
        part
        for part in [
            item.get("category", ""),
            item.get("title", ""),
            item.get("colour", ""),
            item.get("brand", ""),
            item.get("description", ""),
            item.get("place_name", ""),
        ]
        if part
    )
    text_embedding = priv.get("text_embedding") or await asyncio.to_thread(
        generate_text_embedding, text_input, settings
    )

    image_embedding = priv.get("image_embedding")
    images = item.get("item_images") or []
    if image_embedding is None and images:
        downloaded = await store.download_original_image(images[0]["path"])
        if downloaded:
            img_bytes, img_mime = downloaded
            image_embedding = await asyncio.to_thread(
                generate_image_embedding, img_bytes, img_mime, settings
            )

    ai_attrs = {
        "category": item.get("category", "other"),
        "colour": item.get("colour", ""),
        "brand": item.get("brand", ""),
    }
    await store.save_item_enrichment(item_id, ai_attrs, text_embedding, image_embedding)
    await store.log_event(
        item_id=item_id,
        step=MatchingState.ENRICH.value,
        summary=(
            f"Prepared item attributes and generated 768-d "
            f"{'text and image' if image_embedding else 'text'} embeddings."
        ),
    )

    # ------------------------------------------------------------------
    # Step 2: RETRIEVE
    # ------------------------------------------------------------------
    raw_candidates = await store.retrieve_candidates(item, text_embedding, image_embedding)
    candidates = []
    for cand in raw_candidates:
        if cand.get("owner_id") == item.get("owner_id"):
            continue
        lost_from = item.get("occurred_from") if item["kind"] == "lost" else cand.get("occurred_from")
        found_time = cand.get("occurred_from") if item["kind"] == "lost" else item.get("occurred_from")
        if is_time_compatible(lost_from, found_time):
            candidates.append(cand)

    await store.log_event(
        item_id=item_id,
        step=MatchingState.RETRIEVE.value,
        summary=f"Found {len(candidates)} eligible opposite-kind campus reports to compare.",
    )

    if not candidates:
        await store.log_event(
            item_id=item_id,
            step=MatchingState.DECIDE.value,
            summary="No matches yet. Continuing to watch for new reports.",
        )
        return {"item_id": item_id, "candidates": 0, "matches": 0, "possible": 0}

    # ------------------------------------------------------------------
    # Step 3: SCORE
    # ------------------------------------------------------------------
    scored_pairs: list[tuple[dict[str, Any], Any]] = []
    for cand in candidates:
        lost_obj, found_obj = (item, cand) if item["kind"] == "lost" else (cand, item)
        attr_s = score_attributes(lost_obj, found_obj)
        dist_s = score_distance(lost_obj, found_obj)
        time_s = score_time(
            lost_obj.get("occurred_from"),
            lost_obj.get("occurred_to"),
            found_obj.get("occurred_from"),
        )
        img_sim = cand.get("image_similarity")
        txt_sim = float(cand.get("text_similarity") or 0.0)
        breakdown = compute_weighted_score(
            image_sim=float(img_sim) if img_sim is not None and image_embedding is not None else None,
            text_sim=txt_sim,
            attr_score=attr_s,
            dist_score=dist_s,
            time_score=time_s,
        )
        scored_pairs.append((cand, breakdown))

    scored_pairs.sort(key=lambda pair: pair[1].heuristic_score, reverse=True)
    await store.log_event(
        item_id=item_id,
        step=MatchingState.SCORE.value,
        summary=f"Scored {len(scored_pairs)} candidates by image, text, attributes, distance, and time.",
    )

    # ------------------------------------------------------------------
    # Step 4: RECHECK (top 5 with Gemini, bounded timeout so jobs never stall)
    # ------------------------------------------------------------------
    top_for_recheck = scored_pairs[:TOP_N_RECHECK]
    recheck_results: dict[str, dict[str, Any]] = {}
    source_secret = str(priv.get("secret_details") or "")
    recheck_fallbacks = 0

    for cand, breakdown in top_for_recheck:
        lost_obj, found_obj = (item, cand) if item["kind"] == "lost" else (cand, item)
        try:
            recheck = await asyncio.wait_for(
                asyncio.to_thread(
                    recheck_match_pair,
                    lost_obj,
                    found_obj,
                    settings,
                    secret_texts=[source_secret] if source_secret else None,
                ),
                timeout=25.0,
            )
        except Exception:  # noqa: BLE001
            recheck = None
            recheck_fallbacks += 1

        recheck_results[cand["id"]] = {
            "likelihood": recheck.same_item_likelihood if recheck else None,
            "reasons": recheck.reasons if recheck else [],
            "conflicts": recheck.conflicts if recheck else [],
        }

    recheck_summary = f"Double-checked the top {len(top_for_recheck)} candidates with AI reasoning."
    if recheck_fallbacks:
        recheck_summary += (
            f" ({recheck_fallbacks} fell back to deterministic scoring due to AI timeout/error.)"
        )
    await store.log_event(
        item_id=item_id,
        step=MatchingState.RECHECK.value,
        summary=recheck_summary,
    )

    # ------------------------------------------------------------------
    # Step 5: DECIDE
    # ------------------------------------------------------------------
    matches_count = 0
    possible_count = 0

    for cand, breakdown in top_for_recheck:
        rc = recheck_results[cand["id"]]
        final_score = blend_final_score(breakdown.heuristic_score, rc["likelihood"])
        tier = classify_score(final_score)

        if tier == "watch":
            continue

        lost_obj, found_obj = (item, cand) if item["kind"] == "lost" else (cand, item)
        match_status = "notified" if tier == "match" else "pending"

        saved_match = await store.upsert_match(
            lost_item_id=lost_obj["id"],
            found_item_id=found_obj["id"],
            score=final_score,
            breakdown={
                **asdict(breakdown),
                "gemini_likelihood": rc["likelihood"],
                "reasons": rc["reasons"],
                "conflicts": rc["conflicts"],
                "tier": tier,
            },
            status=match_status,
        )

        if tier == "match":
            matches_count += 1
            await store.notify_once(
                user_id=lost_obj["owner_id"],
                title=f"Possible match found for your {lost_obj.get('category', 'item')}",
                link=f"/matches?highlight={saved_match['id']}",
            )
            await store.log_event(
                item_id=item_id,
                match_id=saved_match["id"],
                step=MatchingState.DECIDE.value,
                summary=f"Created a strong match (score {final_score:.2f}) and notified the item owner.",
            )
        else:
            possible_count += 1
            await store.log_event(
                item_id=item_id,
                match_id=saved_match["id"],
                step=MatchingState.DECIDE.value,
                summary=f"Saved as a possible match (score {final_score:.2f}) for review.",
            )

    if matches_count == 0 and possible_count == 0:
        await store.log_event(
            item_id=item_id,
            step=MatchingState.DECIDE.value,
            summary="No strong matches yet. Keeping watch for future reports.",
        )

    return {
        "item_id": item_id,
        "candidates": len(candidates),
        "matches": matches_count,
        "possible": possible_count,
    }
