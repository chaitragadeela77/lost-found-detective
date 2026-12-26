"""Handover code hashing, verification, and nearest safe pickup point selection."""

import hashlib
import hmac
import secrets

from app.handover_config import SAFE_PICKUP_POINTS, SafePickupPoint
from app.services.scoring import haversine_meters


def suggest_pickup_point(lat: float | None, lng: float | None) -> SafePickupPoint:
    """Choose the closest safe campus pickup point (Security Desk or Main Library)."""
    if lat is None or lng is None:
        return SAFE_PICKUP_POINTS[0]
    return min(
        SAFE_PICKUP_POINTS,
        key=lambda pt: haversine_meters(float(lat), float(lng), pt.lat, pt.lng),
    )


def generate_handover_code() -> str:
    """Generate a cryptographically random 6-digit one-time handover code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_handover_code(session_id: str, code: str) -> str:
    """Return a session-salted SHA-256 hash of the 6-digit handover code."""
    payload = f"{session_id}:{code.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def verify_handover_code_hash(session_id: str, code: str, expected_hash: str) -> bool:
    """Constant-time verification of a 6-digit handover code against its stored hash."""
    if not expected_hash or len(code.strip()) != 6:
        return False
    candidate = hash_handover_code(session_id, code)
    return hmac.compare_digest(candidate, expected_hash)
