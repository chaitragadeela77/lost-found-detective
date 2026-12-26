"""Central configuration for matching agent weights, thresholds, and retries."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MatchingWeights:
    image: float = 0.35
    text: float = 0.30
    attributes: float = 0.15
    distance: float = 0.12
    time: float = 0.08


WEIGHTS = MatchingWeights()

# Decision thresholds
MATCH_THRESHOLD = 0.75
POSSIBLE_THRESHOLD = 0.55

# Retrieval & re-check limits
TOP_K_RETRIEVE = 20
TOP_N_RECHECK = 5

# Time & distance tolerances
FOUND_BEFORE_LOST_TOLERANCE_HOURS = 1.0
CAMPUS_MAX_DISTANCE_METERS = 2500.0
TIME_MAX_DELTA_HOURS = 72.0

# Blending heuristic score with Gemini Vision/Reasoning likelihood
HEURISTIC_BLEND_WEIGHT = 0.55
GEMINI_BLEND_WEIGHT = 0.45

# Embedding dimensionality (matches pgvector vector(768))
EMBEDDING_DIMENSIONS = 768

# Gemini rate-limit retry & exponential backoff
GEMINI_MAX_RETRIES = 4
GEMINI_BACKOFF_BASE_SECONDS = 1.0
GEMINI_BACKOFF_MAX_SECONDS = 16.0

# Background job worker polling interval
JOB_POLL_INTERVAL_SECONDS = 5.0
JOB_MAX_ATTEMPTS = 5
