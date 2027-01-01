from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.auth.schemas import CredentialStepUp
from app.common.enums import IdentityStatus, ProfileBlockReason, ProfileReleaseReason
from app.domain.models.plant_identity import PlantIdentity


class ProfileBlock(CredentialStepUp):
    """Why, and the requester's step-up (`plant_identity_moderation` with the profile's key), not in light mode."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"reason": "spam", "current_password": "<your own current password>"}]},
    )

    reason: ProfileBlockReason


class ProfileRelease(CredentialStepUp):
    """Like `ProfileBlock`, with the reasons for lifting a block."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"reason": "resolved", "current_password": "<your own current password>"}]},
    )

    reason: ProfileReleaseReason


class ModeratedProfileResponse(BaseModel):
    """What the operator needs to block or release a profile: no text of it, and not whose it is."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "48213",
                    "public_slug": "mona-monstera",
                    "status": "suspended",
                    "is_blocked": True,
                    "is_deleted": False,
                    "updated_at": "2027-01-01T09:30:00+00:00",
                }
            ]
        }
    )

    key: str
    public_slug: str | None = Field(description="`null` when a deleted profile no longer holds its address.")
    status: IdentityStatus
    is_blocked: bool
    is_deleted: bool = Field(
        description="The garden deleted the blocked profile. What is left blocks a new one of the same plant."
    )
    updated_at: datetime | None


def profile_to_moderate(identity: PlantIdentity) -> ModeratedProfileResponse:
    is_deleted = identity.status == IdentityStatus.DELETED
    return ModeratedProfileResponse(
        key=identity.key or "",
        public_slug=identity.public_slug,
        status=identity.status,
        is_blocked=identity.status == IdentityStatus.SUSPENDED or (is_deleted and identity.status_reason is not None),
        is_deleted=is_deleted,
        updated_at=identity.updated_at,
    )
