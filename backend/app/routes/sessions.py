"""Private handover session, realtime chat, pickup scheduling, 6-digit code, cancel & report routes."""

from datetime import datetime, timedelta, timezone
from typing import Any, Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.admin_config import THANK_YOU_POINTS_PER_HANDOVER
from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings, get_settings
from app.handover_config import HANDOVER_CODE_TTL_HOURS, HANDOVER_MAX_ATTEMPTS
from app.services.email_brevo import send_brevo_email
from app.services.handover import (
    generate_handover_code,
    hash_handover_code,
    suggest_pickup_point,
    verify_handover_code_hash,
)
from app.services.rate_limit import handover_rate_limiter, report_rate_limiter, session_rate_limiter

router = APIRouter(prefix="/sessions", tags=["sessions"])


class SessionMessageResponse(BaseModel):
    id: str
    session_id: str
    sender_id: str
    sender_role: Literal["finder", "owner"]
    body: str
    created_at: datetime


class HandoverSessionResponse(BaseModel):
    """Privacy-safe session view (never exposes phone numbers or emails)."""

    id: str
    claim_id: str
    status: str
    my_role: Literal["finder", "owner"]
    counterpart_label: Literal["Finder", "Owner"]
    item_title: str
    item_category: str
    unblurred_photo_urls: list[str] = Field(default_factory=list)
    suggested_pickup_place: str
    pickup_place: str
    pickup_time: datetime | None = None
    pickup_accepted: bool = False
    pickup_proposed_by_me: bool = False
    has_active_code: bool = False
    messages: list[SessionMessageResponse] = Field(default_factory=list)
    created_at: datetime


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(..., min_length=1, max_length=2000)


class ProposePickupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pickup_place: str | None = Field(default=None, min_length=2, max_length=200)
    pickup_time: datetime | None = None
    accept: bool = False


class HandoverCodeResponse(BaseModel):
    code: str
    expires_at: datetime


class ConfirmHandoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(..., pattern=r"^\d{6}$")


class ReportUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(..., min_length=5, max_length=1000)


class SupabaseSessionRepository:
    """Server-only repository for handover sessions and messages."""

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

    async def list_user_sessions(self, user_id: str) -> list[dict[str, Any]]:
        select = (
            "*,messages(*),claim:claims(id,status,match:matches(id,lost_item_id,found_item_id,"
            "lost_item:items!matches_lost_item_id_fkey(id,title,category,lat,lng),"
            "found_item:items!matches_found_item_id_fkey(id,title,category,lat,lng,item_images(path))))"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/sessions?or=(finder_id.eq.{user_id},owner_id.eq.{user_id})&select={select}&order=created_at.desc",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        select = (
            "*,claim:claims(id,status,match:matches(id,lost_item_id,found_item_id,"
            "lost_item:items!matches_lost_item_id_fkey(id,title,category,lat,lng),"
            "found_item:items!matches_found_item_id_fkey(id,title,category,lat,lng,item_images(path))))"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/sessions?id=eq.{session_id}&select={select}",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return None
        rows = resp.json()
        return rows[0] if rows else None

    async def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/messages?session_id=eq.{session_id}&order=created_at.asc",
                headers=self._headers(),
            )
        return resp.json() if resp.status_code == 200 else []

    async def insert_message(self, session_id: str, sender_id: str, body: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/messages",
                headers=self._headers({"Prefer": "return=representation"}),
                json={"session_id": session_id, "sender_id": sender_id, "body": body},
            )
        resp.raise_for_status()
        return resp.json()[0]

    async def update_session(self, session_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/sessions?id=eq.{session_id}",
                headers=self._headers({"Prefer": "return=representation"}),
                json=updates,
            )
        resp.raise_for_status()
        return resp.json()[0]

    async def mark_items_returned(self, lost_item_id: str, found_item_id: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/items?id=in.({lost_item_id},{found_item_id})",
                headers=self._headers(),
                json={"status": "returned"},
            )

    async def create_report(self, reporter_id: str, target_id: str, reason: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/reports",
                headers=self._headers(),
                json={
                    "reporter_id": reporter_id,
                    "target_type": "user",
                    "target_id": target_id,
                    "reason": reason,
                },
            )
        resp.raise_for_status()

    async def get_user_email(self, user_id: str) -> str | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}&select=email",
                headers=self._headers(),
            )
        if resp.status_code == 200 and resp.json():
            return resp.json()[0].get("email")
        return None

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/notifications",
                headers=self._headers(),
                json={"user_id": user_id, "type": notif_type, "title": title, "link": link},
            )

    async def award_thank_you_points(self, user_id: str, points: int) -> int:
        async with httpx.AsyncClient(timeout=10.0) as client:
            get_resp = await client.get(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}&select=thank_you_points",
                headers=self._headers(),
            )
            current = 0
            if get_resp.status_code == 200 and get_resp.json():
                current = int(get_resp.json()[0].get("thank_you_points") or 0)
            new_total = current + points
            await client.patch(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}",
                headers=self._headers(),
                json={"thank_you_points": new_total},
            )
            return new_total

    async def sign_original_urls(self, paths: list[str], expires_in: int = 3600) -> list[str]:
        url_map = await self.sign_original_url_map(paths, expires_in=expires_in)
        return [url_map[p] for p in paths if p in url_map]

    async def sign_original_url_map(self, paths: list[str], expires_in: int = 3600) -> dict[str, str]:
        if not paths:
            return {}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/storage/v1/object/sign/item-originals",
                headers=self._headers(),
                json={"paths": paths, "expiresIn": expires_in},
            )
        if resp.status_code >= 400:
            return {}
        result: dict[str, str] = {}
        for entry in resp.json():
            path = entry.get("path")
            signed = entry.get("signedURL") or entry.get("signedUrl")
            if path and signed:
                result[path] = f"{self.base_url}/storage/v1{signed}" if signed.startswith("/") else signed
        return result


def get_session_repository(settings: Settings = Depends(get_settings)) -> SupabaseSessionRepository:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured.",
        )
    return SupabaseSessionRepository(
        supabase_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key.get_secret_value(),
    )


def _assert_participant(session: dict[str, Any], user_id: str) -> tuple[Literal["finder", "owner"], str]:
    if session["finder_id"] == user_id:
        return "finder", session["owner_id"]
    if session["owner_id"] == user_id:
        return "owner", session["finder_id"]
    raise HTTPException(status_code=403, detail="Only session participants can access this session.")


async def _serialize_session(
    session: dict[str, Any],
    user_id: str,
    repo: SupabaseSessionRepository,
    signed_url_map: dict[str, str] | None = None,
) -> HandoverSessionResponse:
    my_role, _ = _assert_participant(session, user_id)
    claim = session.get("claim") or {}
    match = claim.get("match") or {}
    found_item = match.get("found_item") or {}
    lost_item = match.get("lost_item") or {}

    lat = found_item.get("lat") or lost_item.get("lat")
    lng = found_item.get("lng") or lost_item.get("lng")
    suggested = suggest_pickup_point(lat, lng)

    orig_paths = [
        img["path"] for img in (found_item.get("item_images") or []) if img.get("path")
    ]
    if signed_url_map is not None:
        unblurred_urls = [signed_url_map[p] for p in orig_paths if p in signed_url_map]
    else:
        unblurred_urls = await repo.sign_original_urls(orig_paths)

    raw_msgs = session.get("messages")
    if raw_msgs is None:
        raw_msgs = await repo.list_messages(session["id"])
    raw_msgs = sorted(raw_msgs, key=lambda m: str(m.get("created_at", "")))
    msgs = [
        SessionMessageResponse(
            id=m["id"],
            session_id=m["session_id"],
            sender_id=m["sender_id"],
            sender_role="finder" if m["sender_id"] == session["finder_id"] else "owner",
            body=m["body"],
            created_at=m["created_at"],
        )
        for m in raw_msgs
    ]

    return HandoverSessionResponse(
        id=session["id"],
        claim_id=session["claim_id"],
        status=session["status"],
        my_role=my_role,
        counterpart_label="Owner" if my_role == "finder" else "Finder",
        item_title=found_item.get("title") or lost_item.get("title") or "Campus item",
        item_category=found_item.get("category") or lost_item.get("category") or "other",
        unblurred_photo_urls=unblurred_urls,
        suggested_pickup_place=suggested.name,
        pickup_place=session.get("pickup_place") or suggested.name,
        pickup_time=session.get("pickup_time"),
        pickup_accepted=bool(session.get("pickup_accepted", False)),
        pickup_proposed_by_me=session.get("pickup_proposed_by") == user_id,
        has_active_code=bool(session.get("handover_code_hash")),
        messages=msgs,
        created_at=session["created_at"],
    )


@router.get("", response_model=list[HandoverSessionResponse])
async def list_sessions(
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> list[HandoverSessionResponse]:
    rows = await repo.list_user_sessions(current_user.id)
    all_paths = [
        img["path"]
        for row in rows
        for img in ((((row.get("claim") or {}).get("match") or {}).get("found_item") or {}).get("item_images") or [])
        if img.get("path")
    ]
    signed_map = await repo.sign_original_url_map(all_paths)
    return [await _serialize_session(row, current_user.id, repo, signed_url_map=signed_map) for row in rows]


@router.post("/{session_id}/messages", response_model=SessionMessageResponse, status_code=201)
async def send_session_message(
    session_id: str,
    body: SendMessageRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
    settings: Settings = Depends(get_settings),
) -> SessionMessageResponse:
    session_rate_limiter.check(current_user.id)
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    my_role, other_user_id = _assert_participant(session, current_user.id)
    if session["status"] != "scheduled":
        raise HTTPException(status_code=409, detail="Cannot send messages in a closed session.")

    msg = await repo.insert_message(session_id, current_user.id, body.body.strip())
    await repo.update_session(
        session_id,
        {"last_message_at": datetime.now(timezone.utc).isoformat()},
    )
    await repo.notify_user(other_user_id, "new_message", "New message in your handover chat", "/messages")
    other_email = await repo.get_user_email(other_user_id)
    if other_email:
        await send_brevo_email(
            to_email=other_email,
            event_type="new_message_digest",
            item_label="campus item",
            settings=settings,
        )

    return SessionMessageResponse(
        id=msg["id"],
        session_id=msg["session_id"],
        sender_id=msg["sender_id"],
        sender_role=my_role,
        body=msg["body"],
        created_at=msg["created_at"],
    )


@router.post("/{session_id}/pickup")
async def propose_or_accept_pickup(
    session_id: str,
    body: ProposePickupRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> dict[str, Any]:
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    _, other_user_id = _assert_participant(session, current_user.id)
    if session["status"] != "scheduled":
        raise HTTPException(status_code=409, detail="Session is no longer active.")

    if body.accept:
        if session.get("pickup_proposed_by") == current_user.id:
            raise HTTPException(status_code=400, detail="Wait for the other person to accept your proposal.")
        updated = await repo.update_session(session_id, {"pickup_accepted": True})
        await repo.notify_user(other_user_id, "pickup_accepted", "Your pickup time was accepted", "/messages")
        return {"pickup_accepted": True, "pickup_place": updated.get("pickup_place"), "pickup_time": updated.get("pickup_time")}

    if not body.pickup_place or not body.pickup_time:
        raise HTTPException(status_code=422, detail="Provide both pickup place and meeting time.")

    updated = await repo.update_session(
        session_id,
        {
            "pickup_place": body.pickup_place.strip(),
            "pickup_time": body.pickup_time.isoformat(),
            "pickup_proposed_by": current_user.id,
            "pickup_accepted": False,
        },
    )
    await repo.notify_user(other_user_id, "pickup_proposed", "New pickup time proposed", "/messages")
    return {"pickup_accepted": False, "pickup_place": updated.get("pickup_place"), "pickup_time": updated.get("pickup_time")}


@router.post("/{session_id}/handover-code", response_model=HandoverCodeResponse)
async def create_handover_code(
    session_id: str,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> HandoverCodeResponse:
    """Owner-only: generate a 6-digit one-time handover code and store only its hash."""
    handover_rate_limiter.check(current_user.id)
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    my_role, _ = _assert_participant(session, current_user.id)
    if my_role != "owner":
        raise HTTPException(status_code=403, detail="Only the item owner can generate the handover code.")
    if session["status"] != "scheduled":
        raise HTTPException(status_code=409, detail="Session is not active.")

    code = generate_handover_code()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=HANDOVER_CODE_TTL_HOURS)
    await repo.update_session(
        session_id,
        {
            "handover_code_hash": hash_handover_code(session_id, code),
            "handover_code_expires_at": expires_at.isoformat(),
            "handover_attempts": 0,
        },
    )
    return HandoverCodeResponse(code=code, expires_at=expires_at)


@router.post("/{session_id}/confirm-handover")
async def confirm_handover(
    session_id: str,
    body: ConfirmHandoverRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> dict[str, str]:
    """Finder-only: verify 6-digit code, mark both items returned, and close session."""
    handover_rate_limiter.check(current_user.id)
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    my_role, owner_id = _assert_participant(session, current_user.id)
    if my_role != "finder":
        raise HTTPException(status_code=403, detail="Only the finder can confirm handover with the code.")
    if session["status"] != "scheduled":
        raise HTTPException(status_code=409, detail="Session is already closed.")

    code_hash = session.get("handover_code_hash")
    if not code_hash:
        raise HTTPException(status_code=400, detail="The owner has not generated a handover code yet.")

    attempts = int(session.get("handover_attempts") or 0)
    if attempts >= HANDOVER_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed code attempts. Ask the owner to generate a new code.")

    expires_raw = session.get("handover_code_expires_at")
    if expires_raw:
        expires_at = datetime.fromisoformat(str(expires_raw).replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at:
            raise HTTPException(status_code=410, detail="Handover code has expired. Ask the owner for a new code.")

    if not verify_handover_code_hash(session_id, body.code, code_hash):
        await repo.update_session(session_id, {"handover_attempts": attempts + 1})
        raise HTTPException(status_code=400, detail="Incorrect handover code.")

    claim = session.get("claim") or {}
    match = claim.get("match") or {}
    if match.get("lost_item_id") and match.get("found_item_id"):
        await repo.mark_items_returned(match["lost_item_id"], match["found_item_id"])

    await repo.update_session(
        session_id,
        {"status": "completed", "handover_code_hash": None, "handover_code_expires_at": None},
    )
    new_points = await repo.award_thank_you_points(current_user.id, THANK_YOU_POINTS_PER_HANDOVER)
    await repo.notify_user(owner_id, "handover_completed", "Item handover confirmed and closed", "/my-reports")
    await repo.notify_user(
        current_user.id,
        "thank_you_points",
        f"You earned +{THANK_YOU_POINTS_PER_HANDOVER} thank-you points (total: {new_points})!",
        "/profile",
    )
    return {"status": "completed"}


@router.post("/{session_id}/cancel")
async def cancel_session(
    session_id: str,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> dict[str, str]:
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    _, other_user_id = _assert_participant(session, current_user.id)
    if session["status"] != "scheduled":
        raise HTTPException(status_code=409, detail="Session is already closed.")

    await repo.update_session(session_id, {"status": "cancelled", "handover_code_hash": None})
    await repo.notify_user(other_user_id, "session_cancelled", "A handover session was cancelled", "/messages")
    return {"status": "cancelled"}


@router.post("/{session_id}/report-user", status_code=201)
async def report_session_user(
    session_id: str,
    body: ReportUserRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseSessionRepository = Depends(get_session_repository),
) -> dict[str, str]:
    report_rate_limiter.check(current_user.id)
    session = await repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    _, other_user_id = _assert_participant(session, current_user.id)
    await repo.create_report(current_user.id, other_user_id, body.reason.strip())
    return {"status": "reported"}
