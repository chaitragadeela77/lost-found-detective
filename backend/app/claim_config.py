"""Central thresholds, attempt limits, rate limits, and high-value rules for claims."""

CLAIM_PASS_THRESHOLD = 0.75
CLAIM_REVIEW_THRESHOLD = 0.45

MAX_CLAIM_ATTEMPTS = 2
QUESTIONS_PER_ATTEMPT = 3

# Per-user rate limiting for claim starts and answer submissions
CLAIM_RATE_LIMIT_MAX_REQUESTS = 10
CLAIM_RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes

# High-value categories & keywords that always require admin approval
HIGH_VALUE_CATEGORIES = frozenset({"id_wallet", "wallet", "id_card", "phone", "laptop", "jewellery", "jewelry"})
HIGH_VALUE_KEYWORDS = frozenset(
    {
        "phone",
        "iphone",
        "samsung",
        "pixel",
        "laptop",
        "macbook",
        "thinkpad",
        "ipad",
        "wallet",
        "id card",
        "student id",
        "passport",
        "driver",
        "jewellery",
        "jewelry",
        "ring",
        "necklace",
        "bracelet",
        "watch",
    }
)
