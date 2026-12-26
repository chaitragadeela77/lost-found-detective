"""Central configuration for handover codes, safe pickup points, and silence follow-ups."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SafePickupPoint:
    name: str
    lat: float
    lng: float


SAFE_PICKUP_POINTS: tuple[SafePickupPoint, ...] = (
    SafePickupPoint(name="Campus Security Desk", lat=37.4258, lng=-122.1695),
    SafePickupPoint(name="Main Library Info Desk", lat=37.4266, lng=-122.1670),
)

HANDOVER_CODE_TTL_HOURS = 24
HANDOVER_MAX_ATTEMPTS = 5

SILENCE_REMINDER_HOURS = 48
SILENCE_ESCALATE_DAYS = 5
