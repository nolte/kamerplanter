"""REQ-055 §9.5, §19.1 (F-42) — the platform admin blocks a single plant profile, or lifts the block.

* ``GET  /admin/plant-profiles`` — the blocked profiles, or the one at an address.
* ``POST /admin/plant-profiles/{key}/block`` and ``/release`` — with a reason from a fixed list and a step-up.

Gating: ``require_platform_admin`` (light-mode-aware). The operator deletes no profile.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.v1.admin.plant_profiles.schemas import (
    ModeratedProfileResponse,
    ProfileBlock,
    ProfileRelease,
    profile_to_moderate,
)
from app.api.v1.auth.schemas import CredentialStepUp
from app.common.auth import get_authenticated_with_api_key, require_platform_admin
from app.common.dependencies import get_plant_profile_moderation_service
from app.common.openapi_responses import AUTH_CRUD_RESPONSES, STEP_UP_RESPONSES
from app.common.pagination import PaginationParams, get_pagination
from app.common.request_ip import resolve_client_ip
from app.domain.models.user import User
from app.domain.services.plant_profile_moderation_service import ModerationRequest, PlantProfileModerationService

router = APIRouter(prefix="/admin/plant-profiles", tags=["admin-plant-profiles"], responses=AUTH_CRUD_RESPONSES)

ProfileKey = Annotated[str, Path(description="Key of the profile, from the list.", max_length=128)]


@router.get("", response_model=list[ModeratedProfileResponse], summary="List blocked plant profiles, or find one")
def list_moderated_profiles(
    address: Annotated[
        str | None,
        Query(
            max_length=100,
            description="Only the profile at this address, blocked or not. Capital letters count as small ones.",
        ),
    ] = None,
    pagination: PaginationParams = Depends(get_pagination),
    _user: User = Depends(require_platform_admin),
    service: PlantProfileModerationService = Depends(get_plant_profile_moderation_service),
) -> list[ModeratedProfileResponse]:
    """Platform admin only. 404 `identity.not_found` when nothing at `address` could be blocked or released."""
    if address is not None:
        return [profile_to_moderate(service.find(address))]
    blocked = service.list_blocked(offset=pagination.offset, limit=pagination.limit)
    return [profile_to_moderate(identity) for identity in blocked]


@router.post(
    "/{key}/block",
    response_model=ModeratedProfileResponse,
    summary="Block a plant profile",
    responses=STEP_UP_RESPONSES,
)
def block_profile(
    key: ProfileKey,
    body: ProfileBlock,
    user: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: PlantProfileModerationService = Depends(get_plant_profile_moderation_service),
) -> ModeratedProfileResponse:
    """From now on its page and its pictures answer like ones that do not exist. The garden keeps the profile and the
    level it chose. Platform admin only, with a step-up (not in light mode).

    422 `identity.invalid_transition` for one that is blocked already.
    """
    return profile_to_moderate(service.block(key, body.reason, _request(user, body, via_api_key, client_ip)))


@router.post(
    "/{key}/release",
    response_model=ModeratedProfileResponse,
    summary="Lift the block of a plant profile",
    responses=STEP_UP_RESPONSES,
)
def release_profile(
    key: ProfileKey,
    body: ProfileRelease,
    user: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: PlantProfileModerationService = Depends(get_plant_profile_moderation_service),
) -> ModeratedProfileResponse:
    """The profile is what it was before the block (active, paused or archived), at the level the garden chose. When
    its plant left the garden meanwhile, it is archived. When the garden deleted it, the next profile of the same
    plant starts unblocked. Platform admin only, with a step-up (not in light mode).
    """
    return profile_to_moderate(service.release(key, body.reason, _request(user, body, via_api_key, client_ip)))


def _request(user: User, body: CredentialStepUp, via_api_key: bool, client_ip: str | None) -> ModerationRequest:
    return ModerationRequest(
        requester=user,
        password=body.current_password,
        code=body.step_up_code,
        reauth_token=body.step_up_token,
        authenticated_with_api_key=via_api_key,
        client_ip=client_ip,
    )
