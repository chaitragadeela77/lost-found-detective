"""Authenticated user profile endpoints."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.admin_config import HELPFUL_FINDER_BADGE_THRESHOLD
from app.auth import (
    AuthenticatedProfile,
    SupabaseAdminGateway,
    get_current_user,
    get_supabase_gateway,
)

router = APIRouter(prefix="/me", tags=["profile"])


class ProfileResponse(BaseModel):
    """Public-safe representation of the authenticated user's profile."""

    id: str
    email: str
    name: str
    department: str
    role: str
    blocked: bool
    thank_you_points: int = 0
    helpful_finder_badge: bool = False


class ProfileUpdateRequest(BaseModel):
    """Validated profile update payload.

    extra='forbid' rejects attempts to pass protected fields such as role or blocked.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    department: str = Field(default="", max_length=120)


@router.get("", response_model=ProfileResponse)
async def read_my_profile(
    current_user: AuthenticatedProfile = Depends(get_current_user),
) -> ProfileResponse:
    """Return the signed-in user's profile after server-side auth & block checks."""
    return ProfileResponse(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        department=current_user.department,
        role=current_user.role,
        blocked=current_user.blocked,
        thank_you_points=current_user.thank_you_points,
        helpful_finder_badge=current_user.thank_you_points >= HELPFUL_FINDER_BADGE_THRESHOLD,
    )


@router.patch("", response_model=ProfileResponse)
async def update_my_profile(
    body: ProfileUpdateRequest,
    current_user: AuthenticatedProfile = Depends(get_current_user),
    gateway: SupabaseAdminGateway = Depends(get_supabase_gateway),
) -> ProfileResponse:
    """Update the signed-in user's name and department."""
    updated = await gateway.update_profile(
        user_id=current_user.id,
        name=body.name.strip(),
        department=body.department.strip(),
    )
    points = int(updated.get("thank_you_points") or current_user.thank_you_points)
    return ProfileResponse(
        id=updated["id"],
        email=updated.get("email") or current_user.email,
        name=updated.get("name", ""),
        department=updated.get("department", ""),
        role=updated.get("role", current_user.role),
        blocked=bool(updated.get("blocked", False)),
        thank_you_points=points,
        helpful_finder_badge=points >= HELPFUL_FINDER_BADGE_THRESHOLD,
    )
