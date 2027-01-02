"""What a garden sees of its linked accounts (REQ-055 §23.5). No model has a field for a secret (PS-ACC-050)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.auth.schemas import CredentialStepUp
from app.common.enums import SocialConnectionReason, SocialConnectionScope, SocialConnectionStatus
from app.domain.models.social_connection import SocialConnection


class SocialProviderResponse(BaseModel):
    provider_key: str = Field(description="Names the service in the paths of this API.", examples=["mastodon"])
    display_name: str = Field(examples=["Mastodon"])


class SocialProvidersResponse(BaseModel):
    enabled: bool = Field(description="Whether the operator has turned linked accounts on.", examples=[True])
    providers: list[SocialProviderResponse] = Field(description="The services an account can be linked at.")


class SocialAccountResponse(BaseModel):
    """What the service said about the account when it was last asked. Text of a stranger: show it as text."""

    acct: str = Field(description="The full name of the account, with its server.", examples=["@tomate@garten.example"])
    username: str = Field(examples=["tomate"])
    display_name: str = Field(examples=["Tomate am Südfenster"])
    is_bot: bool = Field(description="Whether the account is marked as automated.")
    is_locked: bool
    url: str | None = Field(examples=["https://garten.example/@tomate"])
    followers_count: int | None = Field(examples=[12])
    posts_count: int | None
    verified_at: datetime


class SocialConnectionResponse(BaseModel):
    key: str
    scope: SocialConnectionScope = Field(description="`identity`: the account of one plant. `tenant`: of the garden.")
    identity_key: str | None = Field(description="The profile of the plant; null for the garden, and once it ended.")
    former_identity_key: str | None = Field(description="The profile an account that was disconnected belonged to.")
    provider_key: str = Field(examples=["mastodon"])
    instance_domain: str = Field(examples=["garten.example"])
    account: SocialAccountResponse
    status: SocialConnectionStatus
    status_reason: SocialConnectionReason | None = Field(
        description="`remote_revoke_failed`: disconnected here, but the service was not told. The permission is "
        "withdrawn in the settings of the account there."
    )
    created_at: datetime | None
    revoked_at: datetime | None = Field(description="When it was disconnected; 30 days later the entry is removed.")


class SocialDisconnect(CredentialStepUp):
    """The account to disconnect; for one of the whole garden also a step-up (``social_connection_disconnect``)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"connection_key": "4711", "current_password": "<your own current password>"}]},
    )

    connection_key: str = Field(min_length=1, max_length=254)


def connection_to_response(connection: SocialConnection) -> SocialConnectionResponse:
    shown = connection.model_dump(include=set(SocialConnectionResponse.model_fields))
    return SocialConnectionResponse.model_validate(shown)
