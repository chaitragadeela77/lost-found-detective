"""Ownership verification claim endpoints ("This is mine")."""

from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.auth import AuthenticatedProfile, get_current_user
from app.claim_config import MAX_CLAIM_ATTEMPTS
from app.config import Settings, get_settings
from app.services.rate_limit import claim_rate_limiter
from app.services.verification import (
    decide_claim_status,
    generate_verification_questions,
    grade_verification_answers,
    has_sufficient_hidden_details,
    is_high_value_item,
)

router = APIRouter(prefix="/claims", tags=["claims"])


class StartClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    match_id: str = Field(..., min_length=1)


class AnswerItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1, max_length=1000)


class SubmitAnswersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[AnswerItem] = Field(..., min_length=1, max_length=3)


class PublicClaimQuestion(BaseModel):
    """Client-safe question payload (expected_answer and score are never exposed)."""

    id: str
    question: str


class ClaimStateResponse(BaseModel):
    id: str
    match_id: str
    status: str
    attempts: int
    max_attempts: int = MAX_CLAIM_ATTEMPTS
    high_value: bool = False
    message: str
    questions: list[PublicClaimQuestion] = Field(default_factory=list)


class SupabaseClaimRepository:
    """Server-only repository for claims, claim_questions, and handover sessions."""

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

    async def get_match_with_items(self, match_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/matches?id=eq.{match_id}&select=*,lost_item:items!matches_lost_item_id_fkey(*),found_item:items!matches_found_item_id_fkey(*,item_private(*))",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return None
        rows = resp.json()
        return rows[0] if rows else None

    async def get_existing_claim(self, match_id: str, claimant_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/claims?match_id=eq.{match_id}&claimant_id=eq.{claimant_id}&select=*",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return None
        rows = resp.json()
        return rows[0] if rows else None

    async def get_claim_by_id(self, claim_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/claims?id=eq.{claim_id}&select=*,match:matches(*,lost_item:items!matches_lost_item_id_fkey(*),found_item:items!matches_found_item_id_fkey(*,item_private(*)))",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            return None
        rows = resp.json()
        return rows[0] if rows else None

    async def create_claim(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/claims",
                headers=self._headers({"Prefer": "return=representation"}),
                json=payload,
            )
        resp.raise_for_status()
        return resp.json()[0]

    async def update_claim(self, claim_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/claims?id=eq.{claim_id}",
                headers=self._headers({"Prefer": "return=representation"}),
                json=updates,
            )
        resp.raise_for_status()
        return resp.json()[0]

    async def insert_questions(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/claim_questions",
                headers=self._headers({"Prefer": "return=representation"}),
                json=rows,
            )
        resp.raise_for_status()
        return resp.json()

    async def list_questions(self, claim_id: str) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/claim_questions?claim_id=eq.{claim_id}&order=created_at.asc",
                headers=self._headers(),
            )
        resp.raise_for_status()
        return resp.json()

    async def save_question_grade(self, question_id: str, user_answer: str, score: float) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/claim_questions?id=eq.{question_id}",
                headers=self._headers(),
                json={"user_answer": user_answer, "score": score},
            )
        resp.raise_for_status()

    async def notify_user(self, user_id: str, notif_type: str, title: str, link: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/notifications",
                headers=self._headers(),
                json={"user_id": user_id, "type": notif_type, "title": title, "link": link},
            )

    async def update_match_status(self, match_id: str, new_status: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.patch(
                f"{self.base_url}/rest/v1/matches?id=eq.{match_id}",
                headers=self._headers(),
                json={"status": new_status},
            )

    async def has_active_claim_or_session_for_found_item(self, found_item_id: str, exclude_claimant_id: str) -> bool:
        async with httpx.AsyncClient(timeout=10.0) as client:
            sess_resp = await client.get(
                f"{self.base_url}/rest/v1/sessions?found_item_id=eq.{found_item_id}&status=in.(scheduled,completed)&select=id,owner_id",
                headers=self._headers(),
            )
        if sess_resp.status_code == 200:
            for row in sess_resp.json():
                if row.get("owner_id") != exclude_claimant_id:
                    return True
        return False

    async def ensure_handover_session(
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
            resp = await client.post(
                f"{self.base_url}/rest/v1/sessions?on_conflict=claim_id",
                headers=self._headers({"Prefer": "resolution=ignore-duplicates"}),
                json=payload,
            )
        if resp.status_code == 409:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This found item is already claimed by another verified owner.",
            )


def get_claim_repository(settings: Settings = Depends(get_settings)) -> SupabaseClaimRepository:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured.",
        )
    return SupabaseClaimRepository(
        supabase_url=settings.supabase_url,
        secret_key=settings.supabase_secret_key.get_secret_value(),
    )


def _extract_private(found_item: dict[str, Any]) -> dict[str, Any]:
    priv = found_item.get("item_private")
    if isinstance(priv, list):
        return priv[0] if priv else {}
    if isinstance(priv, dict):
        return priv
    return {}


def _status_message(status_val: str, high_value: bool, attempts: int) -> str:
    if status_val == "passed":
        return "Ownership verified. You can now coordinate a safe campus handover."
    if status_val == "review":
        if high_value:
            return "Submitted for campus admin review. High-value items always require quick admin approval."
        return "Your claim has been sent for campus admin review."
    if status_val == "rejected":
        return "Verification was unsuccessful after the maximum number of attempts."
    if attempts > 0:
        return "We need a little more confirmation. Please answer these new verification questions."
    return "Answer these 3 questions based on details not visible in the public preview."


@router.post("/start", response_model=ClaimStateResponse, status_code=status.HTTP_201_CREATED)
async def start_claim(
    body: StartClaimRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseClaimRepository = Depends(get_claim_repository),
    settings: Settings = Depends(get_settings),
) -> ClaimStateResponse:
    """Start (or resume) an ownership verification claim for a match."""
    claim_rate_limiter.check(current_user.id)

    match = await repo.get_match_with_items(body.match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Match not found.")

    lost_item = match.get("lost_item") or {}
    found_item = match.get("found_item") or {}
    if lost_item.get("owner_id") != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the lost-item owner can start a claim for this match.",
        )

    if found_item.get("status") in ("claimed", "returned", "closed", "archived") or await repo.has_active_claim_or_session_for_found_item(
        found_item.get("id", ""), current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This found item already has an active or completed claim.",
        )

    high_value = is_high_value_item(found_item)

    existing = await repo.get_existing_claim(body.match_id, current_user.id)
    if existing:
        questions = await repo.list_questions(existing["id"])
        unanswered = [
            PublicClaimQuestion(id=q["id"], question=q["question"])
            for q in questions
            if q.get("user_answer") is None
        ]
        return ClaimStateResponse(
            id=existing["id"],
            match_id=body.match_id,
            status=existing["status"],
            attempts=int(existing.get("attempts") or 0),
            high_value=high_value,
            message=_status_message(existing["status"], high_value, int(existing.get("attempts") or 0)),
            questions=unanswered if existing["status"] == "questioning" else [],
        )

    priv = _extract_private(found_item)
    secret_details = str(priv.get("secret_details") or "")
    ai_attributes = priv.get("ai_attributes") or {}

    if not has_sufficient_hidden_details(secret_details, ai_attributes):
        claim = await repo.create_claim(
            {
                "id": str(uuid.uuid4()),
                "match_id": body.match_id,
                "claimant_id": current_user.id,
                "status": "review",
                "attempts": 0,
                "confidence": 0.0,
            }
        )
        await repo.notify_user(
            found_item["owner_id"],
            "finder_needs_detail",
            "Please add a private verification detail to your found item report.",
            "/my-reports",
        )
        return ClaimStateResponse(
            id=claim["id"],
            match_id=body.match_id,
            status="review",
            attempts=0,
            high_value=high_value,
            message="Not enough hidden details were recorded yet. We asked the finder for one and routed this claim to admin review.",
            questions=[],
        )

    claim = await repo.create_claim(
        {
            "id": str(uuid.uuid4()),
            "match_id": body.match_id,
            "claimant_id": current_user.id,
            "status": "questioning",
            "attempts": 0,
            "confidence": 0.0,
        }
    )
    generated = generate_verification_questions(
        found_item=found_item,
        secret_details=secret_details,
        ai_attributes=ai_attributes,
        previous_questions=None,
        settings=settings,
    )
    inserted = await repo.insert_questions(
        [
            {
                "id": str(uuid.uuid4()),
                "claim_id": claim["id"],
                "question": q.question,
                "expected_answer": q.expected_answer,
            }
            for q in generated
        ]
    )
    await repo.update_match_status(body.match_id, "claiming")

    return ClaimStateResponse(
        id=claim["id"],
        match_id=body.match_id,
        status="questioning",
        attempts=0,
        high_value=high_value,
        message=_status_message("questioning", high_value, 0),
        questions=[PublicClaimQuestion(id=q["id"], question=q["question"]) for q in inserted],
    )


@router.get("/{claim_id}", response_model=ClaimStateResponse)
async def get_claim_state(
    claim_id: str,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseClaimRepository = Depends(get_claim_repository),
) -> ClaimStateResponse:
    """Return current claim state and active unanswered questions (no expected answers)."""
    claim = await repo.get_claim_by_id(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if claim["claimant_id"] != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to view this claim.")

    match = claim.get("match") or {}
    found_item = match.get("found_item") or {}
    high_value = is_high_value_item(found_item)

    questions = await repo.list_questions(claim_id)
    unanswered = [
        PublicClaimQuestion(id=q["id"], question=q["question"])
        for q in questions
        if q.get("user_answer") is None
    ]
    attempts = int(claim.get("attempts") or 0)
    return ClaimStateResponse(
        id=claim["id"],
        match_id=claim["match_id"],
        status=claim["status"],
        attempts=attempts,
        high_value=high_value,
        message=_status_message(claim["status"], high_value, attempts),
        questions=unanswered if claim["status"] == "questioning" else [],
    )


@router.post("/{claim_id}/answer", response_model=ClaimStateResponse)
async def submit_claim_answers(
    claim_id: str,
    body: SubmitAnswersRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    repo: SupabaseClaimRepository = Depends(get_claim_repository),
    settings: Settings = Depends(get_settings),
) -> ClaimStateResponse:
    """Grade claimant answers semantically, never revealing which answer was wrong."""
    claim_rate_limiter.check(current_user.id)

    claim = await repo.get_claim_by_id(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found.")
    if claim["claimant_id"] != current_user.id:
        raise HTTPException(status_code=403, detail="Only the claimant can submit answers.")
    if claim["status"] != "questioning":
        raise HTTPException(
            status_code=409,
            detail=f"Claim is already in '{claim['status']}' state.",
        )

    attempts = int(claim.get("attempts") or 0)
    if attempts >= MAX_CLAIM_ATTEMPTS:
        raise HTTPException(status_code=409, detail="Maximum verification attempts reached.")

    all_questions = await repo.list_questions(claim_id)
    active_questions = [q for q in all_questions if q.get("user_answer") is None]
    active_map = {q["id"]: q for q in active_questions}

    answer_by_qid = {item.question_id: item.answer.strip() for item in body.answers}
    if set(answer_by_qid.keys()) != set(active_map.keys()):
        raise HTTPException(
            status_code=422,
            detail="Please answer all current verification questions.",
        )

    qa_pairs = [
        {
            "id": qid,
            "question": active_map[qid]["question"],
            "expected_answer": active_map[qid]["expected_answer"],
            "user_answer": answer_by_qid[qid],
        }
        for qid in active_map
    ]

    grading = grade_verification_answers(qa_pairs=qa_pairs, settings=settings)
    score_map = {item.question_id: item.score for item in grading.per_question}

    for qid in active_map:
        await repo.save_question_grade(qid, answer_by_qid[qid], score_map.get(qid, 0.0))

    new_attempts = attempts + 1
    match = claim.get("match") or {}
    found_item = match.get("found_item") or {}
    high_value = is_high_value_item(found_item)

    next_status = decide_claim_status(
        confidence=grading.confidence,
        attempts=new_attempts,
        max_attempts=MAX_CLAIM_ATTEMPTS,
        high_value=high_value,
    )

    await repo.update_claim(
        claim_id,
        {
            "attempts": new_attempts,
            "confidence": grading.confidence,
            "status": next_status,
        },
    )

    next_questions: list[PublicClaimQuestion] = []
    if next_status == "questioning":
        priv = _extract_private(found_item)
        previous_texts = [q["question"] for q in all_questions]
        fresh = generate_verification_questions(
            found_item=found_item,
            secret_details=str(priv.get("secret_details") or ""),
            ai_attributes=priv.get("ai_attributes") or {},
            previous_questions=previous_texts,
            settings=settings,
        )
        inserted = await repo.insert_questions(
            [
                {
                    "id": str(uuid.uuid4()),
                    "claim_id": claim_id,
                    "question": q.question,
                    "expected_answer": q.expected_answer,
                }
                for q in fresh
            ]
        )
        next_questions = [
            PublicClaimQuestion(id=q["id"], question=q["question"]) for q in inserted
        ]
    elif next_status == "passed":
        await repo.update_match_status(claim["match_id"], "verified")
        await repo.ensure_handover_session(
            claim_id=claim_id,
            finder_id=found_item["owner_id"],
            owner_id=current_user.id,
            found_item_id=found_item.get("id"),
        )
        await repo.notify_user(
            found_item["owner_id"],
            "claim_passed",
            "An owner passed verification for your found item.",
            "/messages",
        )
    elif next_status == "review":
        await repo.notify_user(
            current_user.id,
            "claim_review",
            "Your ownership claim is queued for campus admin review.",
            f"/claims/{claim_id}",
        )

    return ClaimStateResponse(
        id=claim_id,
        match_id=claim["match_id"],
        status=next_status,
        attempts=new_attempts,
        high_value=high_value,
        message=_status_message(next_status, high_value, new_attempts),
        questions=next_questions,
    )
