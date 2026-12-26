"""Transactional email delivery via the Brevo HTTP API (no secret details ever sent)."""

from typing import Literal

import httpx

from app.config import Settings

EmailTemplateType = Literal[
    "new_match",
    "claim_result",
    "new_message_digest",
    "handover_reminder",
]

BREVO_ENDPOINT = "https://api.brevo.com/v3/smtp/email"


def build_safe_email_content(
    *,
    event_type: EmailTemplateType,
    item_label: str,
) -> tuple[str, str]:
    """Build subject and plain-text body with zero secret_details or PII."""
    safe_label = (item_label or "campus item").strip()[:80]
    if event_type == "new_match":
        return (
            f"Possible match found for your {safe_label}",
            f"A new campus report may match your {safe_label}. Sign in to Lost & Found Detective to review it.",
        )
    if event_type == "claim_result":
        return (
            f"Update on your {safe_label} claim",
            f"Your ownership verification for {safe_label} has an update. Sign in to Lost & Found Detective to view next steps.",
        )
    if event_type == "new_message_digest":
        return (
            f"New handover message regarding {safe_label}",
            f"You have a new message in your private handover chat for {safe_label}. Sign in to reply.",
        )
    return (
        f"Reminder: coordinate handover for {safe_label}",
        f"Your handover session for {safe_label} has been quiet for 48 hours. Sign in to propose a pickup time or confirm handover.",
    )


async def send_brevo_email(
    *,
    to_email: str,
    event_type: EmailTemplateType,
    item_label: str,
    settings: Settings,
) -> bool:
    """Send an email via Brevo HTTP API. Returns True if sent, False if skipped/unconfigured."""
    if not to_email or not settings.brevo_api_key:
        return False
    api_key = settings.brevo_api_key.get_secret_value().strip()
    if not api_key or api_key == "replace_me":
        return False

    subject, text_content = build_safe_email_content(
        event_type=event_type,
        item_label=item_label,
    )

    payload = {
        "sender": {
            "name": settings.brevo_sender_name,
            "email": settings.brevo_sender_email,
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": text_content,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            BREVO_ENDPOINT,
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
        )
    return 200 <= resp.status_code < 300
