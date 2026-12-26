"""Protected internal cron endpoint triggered every 10 minutes by GitHub Actions."""

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
import httpx

from app.config import Settings, get_settings
from app.services.archiver import ArchiveStore, process_item_archiving
from app.services.followups import FollowupStore, process_session_followups
from app.services.worker import process_pending_jobs_once

router = APIRouter(prefix="/internal", tags=["internal"])


def require_cron_secret(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.cron_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not configured.",
        )
    expected = settings.cron_secret.get_secret_value().strip()
    if not expected or expected == "replace_me":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not configured.",
        )
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing cron token.")
    provided = authorization.split(" ", 1)[1].strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid cron token.")


async def run_light_db_ping(settings: Settings) -> bool:
    """Execute a lightweight query against Supabase to verify connectivity and keep DB warm."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        return False
    base_url = settings.supabase_url.rstrip("/")
    secret = settings.supabase_secret_key.get_secret_value()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{base_url}/rest/v1/profiles?select=id&limit=1",
            headers={"apikey": secret, "Authorization": f"Bearer {secret}"},
        )
    return resp.status_code == 200


@router.post("/cron")
async def run_scheduled_maintenance(
    _: None = Depends(require_cron_secret),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Process pending match jobs, send silence reminders, auto-archive old items, and ping DB."""
    jobs_processed = await process_pending_jobs_once(settings)

    followups = {"reminded": 0, "escalated": 0}
    archived = {"warned": 0, "archived": 0}
    if settings.supabase_url and settings.supabase_secret_key:
        secret = settings.supabase_secret_key.get_secret_value()
        followups = await process_session_followups(
            FollowupStore(settings.supabase_url, secret), settings
        )
        archived = await process_item_archiving(ArchiveStore(settings.supabase_url, secret))

    db_ok = await run_light_db_ping(settings)

    return {
        "status": "ok",
        "jobs_processed": jobs_processed,
        "followups": followups,
        "archiving": archived,
        "db_ok": db_ok,
    }
