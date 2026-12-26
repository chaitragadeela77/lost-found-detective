"""Restart-safe background job worker polling the Supabase jobs table."""

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.matching_config import JOB_MAX_ATTEMPTS, JOB_POLL_INTERVAL_SECONDS
from app.services.archiver import ArchiveStore, process_item_archiving
from app.services.followups import FollowupStore, process_session_followups
from app.services.matching_agent import SupabaseMatchingStore, run_matching_pipeline

logger = logging.getLogger(__name__)


class JobQueueClient:
    """Server-only client for claiming, completing, and recovering jobs."""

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

    async def recover_interrupted_jobs(self) -> int:
        """Reset any jobs left in 'processing' after an unclean server restart."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/jobs?status=eq.processing&select=id",
                headers=self._headers({"Prefer": "return=representation"}),
                json={"status": "pending", "updated_at": datetime.now(timezone.utc).isoformat()},
            )
        if resp.status_code >= 400:
            return 0
        return len(resp.json())

    async def fetch_pending_jobs(self, limit: int = 5) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/jobs?status=eq.pending&attempts=lt.{JOB_MAX_ATTEMPTS}&order=created_at.asc&limit={limit}",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return []
        return resp.json()

    async def claim_job(self, job_id: str, current_attempts: int) -> bool:
        """Optimistically claim a pending job so it is not double-claimed."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/jobs?id=eq.{job_id}&status=eq.pending&select=id",
                headers=self._headers({"Prefer": "return=representation"}),
                json={"status": "processing", "attempts": current_attempts + 1},
            )
        return resp.status_code == 200 and len(resp.json()) == 1

    async def mark_completed(self, job_id: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/jobs?id=eq.{job_id}",
                headers=self._headers(),
                json={"status": "completed", "error": None},
            )

    async def mark_failed_or_retry(self, job_id: str, attempts: int, error: str) -> None:
        next_status = "failed" if attempts >= JOB_MAX_ATTEMPTS else "pending"
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/jobs?id=eq.{job_id}",
                headers=self._headers(),
                json={"status": next_status, "error": error[:1000]},
            )


async def process_pending_jobs_once(settings: Settings) -> int:
    """Process one batch of pending match_item jobs. Returns number processed."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        return 0

    secret = settings.supabase_secret_key.get_secret_value()
    queue = JobQueueClient(settings.supabase_url, secret)
    store = SupabaseMatchingStore(settings.supabase_url, secret)

    jobs = await queue.fetch_pending_jobs(limit=5)
    processed = 0
    for job in jobs:
        job_id = job["id"]
        attempts = int(job.get("attempts") or 0)
        if not await queue.claim_job(job_id, attempts):
            continue

        try:
            if job.get("type") == "match_item":
                item_id = str((job.get("payload") or {}).get("item_id", ""))
                if item_id:
                    await run_matching_pipeline(item_id, store, settings)
            await queue.mark_completed(job_id)
            processed += 1
        except Exception as exc:  # noqa: BLE001
            logger.exception("Matching job %s failed", job_id)
            await queue.mark_failed_or_retry(job_id, attempts + 1, str(exc))
    return processed


async def run_worker_loop(stop_event: asyncio.Event) -> None:
    """Background loop started by FastAPI lifespan; recovers jobs on boot."""
    settings = get_settings()
    if settings.supabase_url and settings.supabase_secret_key:
        try:
            queue = JobQueueClient(
                settings.supabase_url, settings.supabase_secret_key.get_secret_value()
            )
            recovered = await queue.recover_interrupted_jobs()
            if recovered:
                logger.info("Recovered %d interrupted matching job(s) on startup.", recovered)
        except Exception:  # noqa: BLE001
            logger.warning("Could not recover jobs on startup.", exc_info=True)

    while not stop_event.is_set():
        try:
            await process_pending_jobs_once(settings)
            if settings.supabase_url and settings.supabase_secret_key:
                f_store = FollowupStore(
                    settings.supabase_url, settings.supabase_secret_key.get_secret_value()
                )
                await process_session_followups(f_store, settings)
                a_store = ArchiveStore(
                    settings.supabase_url, settings.supabase_secret_key.get_secret_value()
                )
                await process_item_archiving(a_store)
        except Exception:  # noqa: BLE001
            logger.warning("Worker poll cycle failed.", exc_info=True)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=JOB_POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue
