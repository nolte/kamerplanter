from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime

from app.common.types import PlantInstanceKey, SocialConnectionKey, SocialProviderAppKey, TenantKey, UserKey
from app.domain.models.social_connection import (
    ConnectionHolder,
    SocialConnection,
    SocialConnectionChange,
    SocialProviderApp,
    StoredSecret,
)


class ISocialConnectionRepository(ABC):
    """The linked accounts and the registrations they were made with (REQ-055 §22.4, §22.5).

    Every change of a connection stands in one transaction with its audit row. What ends a connection returns it as it
    was, with its permission still encrypted: telling the service is the caller's, after the transaction.
    """

    @abstractmethod
    def get(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> SocialConnection | None: ...

    @abstractmethod
    def get_of_plant(
        self, connection_key: SocialConnectionKey, *, plant_key: PlantInstanceKey, tenant_key: TenantKey
    ) -> SocialConnection | None:
        """The live connection, when it is this plant's own."""

    @abstractmethod
    def garden_of(self, connection_key: SocialConnectionKey) -> TenantKey | None:
        """The garden an account is linked to as a whole, for the step-up that names it; none for one of a plant."""

    @abstractmethod
    def list_window(self, *, tenant_key: TenantKey, offset: int, limit: int) -> list[SocialConnection]:
        """The newest first; also those that ended, until they are removed. One that cannot be read is left out."""

    @abstractmethod
    def create(self, connection: SocialConnection) -> SocialConnection:
        """Store it. The profile it names must be a live one of the garden, and its registration must be there."""

    @abstractmethod
    def change(
        self,
        connection_key: SocialConnectionKey,
        change: Callable[[SocialConnection], SocialConnectionChange],
        *,
        tenant_key: TenantKey,
        actor_key: UserKey,
    ) -> tuple[SocialConnection, SocialConnection]:
        """Decide and write in one step, one caller after the other; the connection before and after."""

    @abstractmethod
    def holder_of(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> ConnectionHolder | None:
        """For :meth:`end_one`, which needs no more of a connection than this."""

    @abstractmethod
    def end_one(
        self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey, actor_key: UserKey, now: datetime
    ) -> SocialConnection | None:
        """End it; as it was, for telling the service. ``None`` when it had ended, or cannot be read."""

    @abstractmethod
    def note_remote_revoke(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> None:
        """The service confirmed that the permission of an ended connection is withdrawn."""

    @abstractmethod
    def end_all_of_user(self, user_key: UserKey, *, now: datetime) -> list[SocialConnection]:
        """Every live connection this person made, in every garden."""

    @abstractmethod
    def end_all_of_tenant(self, *, tenant_key: TenantKey, now: datetime) -> list[SocialConnection]: ...

    @abstractmethod
    def get_app(self, app_key: SocialProviderAppKey) -> SocialProviderApp | None: ...

    @abstractmethod
    def latest_app(self, provider_key: str, instance_domain: str) -> SocialProviderApp | None: ...

    @abstractmethod
    def add_app(self, app: SocialProviderApp) -> None:
        """A new version; ``DuplicateError`` when somebody else registered it meanwhile."""

    # ── Nightly ───────────────────────────────────────────────────────

    @abstractmethod
    def settle_leftovers(self, *, now: datetime) -> int:
        """What a version that does not know this collection left: connections of accounts, gardens and profiles that
        are gone. No permission outlives them."""

    @abstractmethod
    def purge_ended(self, *, before: datetime) -> int: ...

    @abstractmethod
    def drop_unused_apps(self, *, before: datetime) -> int:
        """Registrations made before then that no stored connection needs; the next link there makes a new one."""

    @abstractmethod
    def secrets(self) -> list[StoredSecret]: ...

    @abstractmethod
    def replace_secret(self, secret: StoredSecret, ciphertext: str) -> bool:
        """Only if it is still the stored one: a connection that ended meanwhile gets no permission back."""
