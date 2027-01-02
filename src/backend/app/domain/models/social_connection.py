"""An account of a plant or of a garden at a foreign service (REQ-055 §22.4, §22.5; F-46).

Both secrets are in these models only as they are stored. ``repr`` leaves them out; no model of the API has a field
for them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.common.enums import (
    SocialAuditAction,
    SocialConnectionReason,
    SocialConnectionScope,
    SocialConnectionStatus,
)
from app.common.types import (
    PlantIdentityKey,
    SocialConnectionKey,
    SocialProviderAppKey,
    TenantKey,
    UserKey,
)
from app.domain.engines.encryption_engine import is_fernet_token

#: The permission is destroyed: here by whoever disconnected it, or found withdrawn at the service.
ENDED = frozenset({SocialConnectionStatus.REVOKED, SocialConnectionStatus.REVOKED_REMOTE})
#: NFR-011 R-30.
ENDED_CONNECTION_RETENTION_DAYS = 30


def _encrypted(value: str) -> str:
    if not is_fernet_token(value):
        raise ValueError("A secret of a linked account is only ever stored encrypted.")
    return value


Encrypted = Annotated[str, AfterValidator(_encrypted)]


class SocialProviderApp(BaseModel):
    """What Kamerplanter identifies itself with at one server; the gardens share it, it belongs to the operator.

    A new registration is a new document: a connection made with an earlier one needs the earlier secret to end.
    """

    model_config = ConfigDict(populate_by_name=True, hide_input_in_errors=True)

    key: SocialProviderAppKey = Field(alias="_key")
    provider_key: str = Field(min_length=1, max_length=40)
    instance_domain: str = Field(min_length=1, max_length=200)
    app_version: int = Field(ge=1)
    redirect_uri: str = Field(max_length=500)
    client_id: str = Field(min_length=1, max_length=500)
    client_secret_encrypted: Encrypted = Field(repr=False)
    scopes: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SocialAccount(BaseModel):
    """What the service said about the account when it was last asked."""

    external_id: str = Field(min_length=1, max_length=200)
    username: str = Field(max_length=200)
    acct: str = Field(max_length=400)
    display_name: str = Field(default="", max_length=200)
    is_bot: bool = False
    is_locked: bool = False
    #: Nothing but ``https``: a page makes a link of it, and a service can send any scheme.
    url: str | None = Field(default=None, max_length=500, pattern="^https://")
    followers_count: int | None = Field(default=None, ge=0)
    posts_count: int | None = Field(default=None, ge=0)
    verified_at: datetime


class SocialConnection(BaseModel):
    """One linked account. ``scope`` says whether it is a plant's or the whole garden's."""

    model_config = ConfigDict(populate_by_name=True, hide_input_in_errors=True)

    key: SocialConnectionKey | None = Field(default=None, alias="_key")
    tenant_key: TenantKey = Field(min_length=1)
    scope: SocialConnectionScope
    identity_key: PlantIdentityKey | None = None
    #: The profile an ended connection belonged to: ``identity_key`` is free for the next one (PS-MAS-024).
    former_identity_key: PlantIdentityKey | None = None
    provider_key: str = Field(min_length=1, max_length=40)
    provider_app_key: SocialProviderAppKey
    provider_app_version: int = Field(ge=1)
    instance_domain: str = Field(min_length=1, max_length=200)
    access_token_encrypted: Encrypted | None = Field(default=None, repr=False)
    granted_scopes: list[str] = Field(default_factory=list)
    account: SocialAccount
    status: SocialConnectionStatus
    status_reason: SocialConnectionReason | None = None
    created_by: UserKey
    created_at: datetime | None = None
    updated_at: datetime | None = None
    revoked_at: datetime | None = None

    @property
    def is_ended(self) -> bool:
        return self.status in ENDED

    @model_validator(mode="after")
    def _permission_ends_with_the_connection(self) -> Self:
        if self.is_ended != (self.access_token_encrypted is None) or self.is_ended != (self.revoked_at is not None):
            raise ValueError("A connection has its permission exactly until it has ended.")
        if (self.identity_key is not None) != (self.scope == SocialConnectionScope.IDENTITY and not self.is_ended):
            raise ValueError("A connection names a profile exactly while it is a live one of a plant.")
        return self


@dataclass(frozen=True)
class SocialConnectionChange:
    """The next state of a connection and what the audit says. ``action`` ``None``: nothing changed."""

    connection: SocialConnection
    action: SocialAuditAction | None


@dataclass(frozen=True)
class ConnectionHolder:
    """Who may end a connection, as far as its document says: also of one that cannot be read as a whole.

    What does not say that it is a plant's counts as the garden's, which takes more to end.
    """

    provider_key: str | None
    is_of_plant: bool
    created_by: str | None


@dataclass(frozen=True)
class StoredSecret:
    """Where a secret is stored, and as what: for the change of the key, which knows nothing else about it."""

    collection: str
    key: str
    ciphertext: str
