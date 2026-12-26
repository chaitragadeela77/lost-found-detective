"""Server-enforced admin routes: review queue, moderation, dashboard metrics, and audit log."""

from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.auth import AuthenticatedProfile, get_current_user
from app.config import Settings, get_settings
from app.services.scoring import parse_dt

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(
    current_user: AuthenticatedProfile = Depends(get_current_user),
) -> AuthenticatedProfile:
    """Enforce admin role strictly on the server."""
    if current_user.role != "admin" or current_user.blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return current_user


class ClaimReviewQuestion(BaseModel):
    id: str
    question: str
    expected_answer: str
    user_answer: str | None = None
    score: float | None = None


class AdminReviewClaim(BaseModel):
    id: str
    match_id: str
    claimant_id: str
    status: str
    attempts: int
    confidence: float
    item_title: str
    item_category: str
    finder_id: str
    questions: list[ClaimReviewQuestion]
    created_at: datetime


class ClaimDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=1000)


class BlockUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blocked: bool
    note: str = Field(default="", max_length=1000)


class RemoveItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(default="", max_length=1000)


class ResolveReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["resolved", "dismissed"]
    note: str = Field(default="", max_length=1000)


class HotspotPoint(BaseModel):
    place_name: str
    lat: float
    lng: float
    count: int


class CategoryCount(BaseModel):
    category: str
    count: int


class AdminDashboardResponse(BaseModel):
    open_items: int
    returned_items: int
    total_items: int
    recovery_rate: float
    median_time_to_return_hours: float | None
    top_categories: list[CategoryCount]
    loss_hotspots: list[HotspotPoint]


class AdminReportRow(BaseModel):
    id: str
    reporter_id: str
    target_type: str
    target_id: str
    reason: str
    status: str
    resolution_note: str
    created_at: datetime


class AdminAuditEntry(BaseModel):
    id: str
    admin_id: str
    action: str
    target_type: str
    target_id: str
    note: str
    created_at: datetime


class SupabaseAdminRepository:
    """Server-only repository for admin moderation, metrics, and audit logging."""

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

    async def list_review_claims(self) -> list[dict[str, Any]]:
        select = (
            "*,claim_questions(*),match:matches(id,lost_item_id,found_item_id,"
            "found_item:items!matches_found_item_id_fkey(id,owner_id,title,category))"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/claims?status=eq.review&select={select}&order=created_at.asc",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def get_claim(self, claim_id: str) -> dict[str, Any] | None:
        select = "*,match:matches(id,lost_item_id,found_item_id,found_item:items!matches_found_item_id_fkey(owner_id))"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/claims?id=eq.{claim_id}&select={select}",
                headers=self._headers(),
            )
        if resp.status_code >= 400 or not resp.json():
            return None
        return resp.json()[0]

    async def update_claim(self, claim_id: str, updates: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/claims?id=eq.{claim_id}",
                headers=self._headers(),
                json=updates,
            )
        resp.raise_for_status()

    async def ensure_session(
        self,
        claim_id: str,
        finder_id: str,
        owner_id: str,
        found_item_id: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "claim_id": claim_id,
            "finder_id": finder_id,
            "owner_id": owner_id,
            "status": "scheduled",
        }
        if found_item_id:
            payload["found_item_id"] = found_item_id
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/sessions?on_conflict=claim_id",
                headers=self._headers({"Prefer": "resolution=ignore-duplicates"}),
                json=payload,
            )

    async def list_reports(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/reports?order=created_at.desc&limit=50",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def resolve_report(self, report_id: str, admin_id: str, status_val: str, note: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/reports?id=eq.{report_id}",
                headers=self._headers(),
                json={"status": status_val, "resolved_by": admin_id, "resolution_note": note},
            )
        resp.raise_for_status()

    async def set_user_blocked(self, user_id: str, blocked: bool) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/profiles?id=eq.{user_id}",
                headers=self._headers(),
                json={"blocked": blocked},
            )
        resp.raise_for_status()

    async def close_item(self, item_id: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/items?id=eq.{item_id}",
                headers=self._headers(),
                json={"status": "closed"},
            )
        resp.raise_for_status()

    async def list_all_items_for_dashboard(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items?select=id,kind,status,category,lat,lng,place_name,created_at,updated_at&order=created_at.desc&limit=1000",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def list_audit_logs(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/admin_audit_logs?order=created_at.desc&limit=50",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def write_audit_log(
        self,
        *,
        admin_id: str,
        action: str,
        target_type: str,
        target_id: str,
        note: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/admin_audit_logs",
                headers=self._headers(),
                json={
                    "admin_id": admin_id,
                    "action": action,
                    "target_type": target_type,
                    "target_id": target_id,
                    "note": note,
                    "metadata": metadata or {},
                },
            )

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/notifications",
                headers=self._headers(),
                json={"user_id": user_id, "type": notif_type, "title": title, "link": link},
            )


def get_admin_repository(settings: Settings = Depends(get_settings)) -> SupabaseAdminRepository:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(status_code=503, detail="Supabase server credentials not configured.")
    return SupabaseAdminRepository(
        supabase_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key.get_secret_value(),
    )


def compute_dashboard_metrics(items: list[dict[str, Any]]) -> AdminDashboardResponse:
    open_items = sum(1 for i in items if i.get("status") in ("open", "matched"))
    returned_items = sum(1 for i in items if i.get("status") == "returned")
    total_items = len(items)
    recovery_rate = round(returned_items / total_items, 4) if total_items else 0.0

    return_hours: list[float] = []
    for item in items:
        if item.get("status") == "returned":
            c_at = parse_dt(item.get("created_at"))
            u_at = parse_dt(item.get("updated_at"))
            if c_at and u_at and u_at >= c_at:
                return_hours.append((u_at - c_at).total_seconds() / 3600.0)

    median_hours = round(median(return_hours), 2) if return_hours else None

    cat_counts = Counter(str(i.get("category") or "other") for i in items)
    top_categories = [
        CategoryCount(category=cat, count=cnt) for cat, cnt in cat_counts.most_common(6)
    ]

    hotspot_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        if item.get("kind") == "lost" and item.get("lat") is not None and item.get("lng") is not None:
            key = f"{round(float(item['lat']), 3)},{round(float(item['lng']), 3)}"
            hotspot_groups[key].append(item)

    hotspots = [
        HotspotPoint(
            place_name=str(group[0].get("place_name") or "Campus area"),
            lat=sum(float(x["lat"]) for x in group) / len(group),
            lng=sum(float(x["lng"]) for x in group) / len(group),
            count=len(group),
        )
        for group in sorted(hotspot_groups.values(), key=len, reverse=True)[:10]
    ]

    return AdminDashboardResponse(
        open_items=open_items,
        returned_items=returned_items,
        total_items=total_items,
        recovery_rate=recovery_rate,
        median_time_to_return_hours=median_hours,
        top_categories=top_categories,
        loss_hotspots=hotspots,
    )


@router.get("/dashboard", response_model=AdminDashboardResponse)
async def get_admin_dashboard(
    _admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> AdminDashboardResponse:
    items = await repo.list_all_items_for_dashboard()
    return compute_dashboard_metrics(items)


@router.get("/claims", response_model=list[AdminReviewClaim])
async def get_review_queue(
    _admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> list[AdminReviewClaim]:
    rows = await repo.list_review_claims()
    out: list[AdminReviewClaim] = []
    for row in rows:
        match = row.get("match") or {}
        found_item = match.get("found_item") or {}
        questions = [
            ClaimReviewQuestion(
                id=q["id"],
                question=q["question"],
                expected_answer=q["expected_answer"],
                user_answer=q.get("user_answer"),
                score=q.get("score"),
            )
            for q in (row.get("claim_questions") or [])
        ]
        out.append(
            AdminReviewClaim(
                id=row["id"],
                match_id=row["match_id"],
                claimant_id=row["claimant_id"],
                status=row["status"],
                attempts=int(row.get("attempts") or 0),
                confidence=float(row.get("confidence") or 0.0),
                item_title=found_item.get("title") or "Campus item",
                item_category=found_item.get("category") or "other",
                finder_id=found_item.get("owner_id") or "",
                questions=questions,
                created_at=row["created_at"],
            )
        )
    return out


@router.post("/claims/{claim_id}/decide")
async def decide_review_claim(
    claim_id: str,
    body: ClaimDecisionRequest,
    admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> dict[str, str]:
    claim = await repo.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")

    new_status = "passed" if body.decision == "approve" else "rejected"
    await repo.update_claim(
        claim_id,
        {"status": new_status, "resolution_note": body.note.strip()},
    )

    match = claim.get("match") or {}
    found_item = match.get("found_item") or {}
    if new_status == "passed" and found_item.get("owner_id"):
        await repo.ensure_session(
            claim_id=claim_id,
            finder_id=found_item["owner_id"],
            owner_id=claim["claimant_id"],
            found_item_id=match.get("found_item_id"),
        )
        await repo.notify_user(
            claim["claimant_id"],
            "claim_approved",
            "An admin approved your claim! Coordinate pickup in Messages.",
            "/messages",
        )
    else:
        await repo.notify_user(
            claim["claimant_id"],
            "claim_rejected",
            "Your claim was rejected after admin review.",
            f"/claims/{claim_id}",
        )

    await repo.write_audit_log(
        admin_id=admin.id,
        action=f"claim_{body.decision}",
        target_type="claim",
        target_id=claim_id,
        note=body.note.strip(),
    )
    return {"status": new_status}


@router.get("/reports", response_model=list[AdminReportRow])
async def list_admin_reports(
    _admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> list[AdminReportRow]:
    rows = await repo.list_reports()
    return [AdminReportRow(**r) for r in rows]


@router.post("/reports/{report_id}/resolve")
async def resolve_admin_report(
    report_id: str,
    body: ResolveReportRequest,
    admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> dict[str, str]:
    await repo.resolve_report(report_id, admin.id, body.status, body.note.strip())
    await repo.write_audit_log(
        admin_id=admin.id,
        action=f"report_{body.status}",
        target_type="report",
        target_id=report_id,
        note=body.note.strip(),
    )
    return {"status": body.status}


@router.post("/users/{user_id}/block")
async def block_or_unblock_user(
    user_id: str,
    body: BlockUserRequest,
    admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> dict[str, bool]:
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Administrators cannot block themselves.")
    await repo.set_user_blocked(user_id, body.blocked)
    await repo.write_audit_log(
        admin_id=admin.id,
        action="user_block" if body.blocked else "user_unblock",
        target_type="user",
        target_id=user_id,
        note=body.note.strip(),
    )
    return {"blocked": body.blocked}


@router.post("/items/{item_id}/remove")
async def remove_item_as_admin(
    item_id: str,
    body: RemoveItemRequest,
    admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> dict[str, str]:
    await repo.close_item(item_id)
    await repo.write_audit_log(
        admin_id=admin.id,
        action="item_remove",
        target_type="item",
        target_id=item_id,
        note=body.note.strip(),
    )
    return {"status": "closed"}


@router.get("/audit-logs", response_model=list[AdminAuditEntry])
async def get_admin_audit_logs(
    _admin: AuthenticatedProfile = Depends(require_admin),
    repo: SupabaseAdminRepository = Depends(get_admin_repository),
) -> list[AdminAuditEntry]:
    rows = await repo.list_audit_logs()
    return [AdminAuditEntry(**r) for r in rows]
