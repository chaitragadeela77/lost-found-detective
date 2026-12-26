"""Deterministic scoring, time-window filtering, weight rescaling, and decision rules."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Any, Literal

from app.matching_config import (
    CAMPUS_MAX_DISTANCE_METERS,
    FOUND_BEFORE_LOST_TOLERANCE_HOURS,
    GEMINI_BLEND_WEIGHT,
    HEURISTIC_BLEND_WEIGHT,
    MATCH_THRESHOLD,
    POSSIBLE_THRESHOLD,
    TIME_MAX_DELTA_HOURS,
    WEIGHTS,
)

DecisionTier = Literal["match", "possible", "watch"]


@dataclass(frozen=True)
class ScoreBreakdown:
    image: float | None
    text: float
    attributes: float
    distance: float
    time: float
    heuristic_score: float
    rescaled_without_image: bool


def parse_dt(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def cosine_similarity(vec_a: list[float] | None, vec_b: list[float] | None) -> float:
    """Compute cosine similarity clamped to [0.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, sim))


def is_time_compatible(
    lost_from: str | datetime | None,
    found_time: str | datetime | None,
    tolerance_hours: float = FOUND_BEFORE_LOST_TOLERANCE_HOURS,
) -> bool:
    """Exclude found times earlier than the start of the lost window, with 1h tolerance."""
    dt_lost = parse_dt(lost_from)
    dt_found = parse_dt(found_time)
    if dt_lost is None or dt_found is None:
        return True
    return dt_found >= (dt_lost - timedelta(hours=tolerance_hours))


def _token_overlap(a: str, b: str) -> float:
    tokens_a = {t for t in a.lower().strip().split() if t}
    tokens_b = {t for t in b.lower().strip().split() if t}
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def score_attributes(item_a: dict[str, Any], item_b: dict[str, Any]) -> float:
    """Score category (0.50), colour (0.25), and brand (0.25) agreement."""
    cat_a = str(item_a.get("category", "")).strip().lower()
    cat_b = str(item_b.get("category", "")).strip().lower()
    cat_score = 1.0 if cat_a and cat_a == cat_b else 0.0

    col_a = str(item_a.get("colour", "")).strip().lower()
    col_b = str(item_b.get("colour", "")).strip().lower()
    if col_a and col_b:
        col_score = 1.0 if col_a == col_b else _token_overlap(col_a, col_b)
    else:
        col_score = 0.5  # neutral when one side omitted colour

    brand_a = str(item_a.get("brand", "")).strip().lower()
    brand_b = str(item_b.get("brand", "")).strip().lower()
    if brand_a and brand_b:
        brand_score = 1.0 if brand_a == brand_b else _token_overlap(brand_a, brand_b)
    else:
        brand_score = 0.5

    return max(0.0, min(1.0, 0.50 * cat_score + 0.25 * col_score + 0.25 * brand_score))


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in meters."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def score_distance(item_a: dict[str, Any], item_b: dict[str, Any]) -> float:
    """Score campus proximity in [0.0, 1.0]."""
    lat1, lng1 = item_a.get("lat"), item_a.get("lng")
    lat2, lng2 = item_b.get("lat"), item_b.get("lng")
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        place_a = str(item_a.get("place_name", "")).strip().lower()
        place_b = str(item_b.get("place_name", "")).strip().lower()
        if place_a and place_b and (place_a in place_b or place_b in place_a):
            return 0.9
        return 0.5
    dist = haversine_meters(float(lat1), float(lng1), float(lat2), float(lng2))
    return max(0.0, 1.0 - min(dist, CAMPUS_MAX_DISTANCE_METERS) / CAMPUS_MAX_DISTANCE_METERS)


def score_time(
    lost_from: str | datetime | None,
    lost_to: str | datetime | None,
    found_time: str | datetime | None,
) -> float:
    """Score temporal closeness in [0.0, 1.0]."""
    dt_from = parse_dt(lost_from)
    dt_to = parse_dt(lost_to) or dt_from
    dt_found = parse_dt(found_time)
    if dt_from is None or dt_found is None:
        return 0.5

    tol = timedelta(hours=FOUND_BEFORE_LOST_TOLERANCE_HOURS)
    if (dt_from - tol) <= dt_found <= (dt_to + tol):
        return 1.0

    if dt_found < dt_from:
        delta_hours = (dt_from - dt_found).total_seconds() / 3600.0
    else:
        delta_hours = (dt_found - dt_to).total_seconds() / 3600.0

    return max(0.0, 1.0 - min(delta_hours, TIME_MAX_DELTA_HOURS) / TIME_MAX_DELTA_HOURS)


def compute_weighted_score(
    *,
    image_sim: float | None,
    text_sim: float,
    attr_score: float,
    dist_score: float,
    time_score: float,
) -> ScoreBreakdown:
    """Compute weighted score in [0, 1], rescaling weights if either side has no photo."""
    if image_sim is None:
        non_image_total = WEIGHTS.text + WEIGHTS.attributes + WEIGHTS.distance + WEIGHTS.time
        scale = 1.0 / non_image_total
        heuristic = (
            (WEIGHTS.text * scale) * text_sim
            + (WEIGHTS.attributes * scale) * attr_score
            + (WEIGHTS.distance * scale) * dist_score
            + (WEIGHTS.time * scale) * time_score
        )
        rescaled = True
    else:
        heuristic = (
            WEIGHTS.image * image_sim
            + WEIGHTS.text * text_sim
            + WEIGHTS.attributes * attr_score
            + WEIGHTS.distance * dist_score
            + WEIGHTS.time * time_score
        )
        rescaled = False

    return ScoreBreakdown(
        image=round(image_sim, 4) if image_sim is not None else None,
        text=round(text_sim, 4),
        attributes=round(attr_score, 4),
        distance=round(dist_score, 4),
        time=round(time_score, 4),
        heuristic_score=round(max(0.0, min(1.0, heuristic)), 4),
        rescaled_without_image=rescaled,
    )


def blend_final_score(heuristic_score: float, gemini_likelihood: float | None) -> float:
    """Blend heuristic score with Gemini re-check likelihood when available."""
    if gemini_likelihood is None:
        return round(max(0.0, min(1.0, heuristic_score)), 4)
    blended = HEURISTIC_BLEND_WEIGHT * heuristic_score + GEMINI_BLEND_WEIGHT * gemini_likelihood
    return round(max(0.0, min(1.0, blended)), 4)


def classify_score(final_score: float) -> DecisionTier:
    """Classify final score into match (>=0.75), possible (0.55..0.75), or watch (<0.55)."""
    if final_score >= MATCH_THRESHOLD:
        return "match"
    if final_score >= POSSIBLE_THRESHOLD:
        return "possible"
    return "watch"
