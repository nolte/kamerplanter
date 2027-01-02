from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Collection
from datetime import date, datetime

from app.common.enums import IdentityStatus, IdentityVisibility
from app.common.types import PlantIdentityKey, PlantInstanceKey, TenantKey, UserKey
from app.domain.models.attachment import Attachment
from app.domain.models.plant_identity import IdentityChange, IdentityRow, PlantIdentity, ProfileViews
from app.domain.models.security_audit import SecurityAuditEntry


class IPlantIdentityRepository(ABC):
    """The profiles of plants (REQ-055 §22.2). Every write stands in one transaction with its audit row (PS-PI-020).

    What happens to a profile when its plant leaves the garden or is deleted is not here: the writes that remove a
    plant take the profile along (``data_access/arango/plant_identity_lifecycle.py``).
    """

    @abstractmethod
    def get_for_plant(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> IdentityRow | None:
        """The live profile of the plant, or ``None``."""

    @abstractmethod
    def get_in_open_garden(self, identity_key: PlantIdentityKey) -> IdentityRow | None:
        """The live profile with this key, for a visitor: ``None`` also while its garden is not active.

        Nothing else is decided here; who may see the profile is up to ``PublicProjectionEngine``.
        """

    @abstractmethod
    def photos_of_plant(
        self, plant_key: PlantInstanceKey, attachment_ids: Collection[str], *, tenant_key: TenantKey
    ) -> list[Attachment]:
        """Those of ``attachment_ids`` that are photos of this plant of this garden (PS-SEC-008).

        That is a picture from its gallery or from one of its diary entries. All others are left out alike: another
        plant's, another garden's, and one that does not exist.
        """

    @abstractmethod
    def tenant_of(self, identity_key: PlantIdentityKey) -> TenantKey | None:
        """The garden of a live profile, by the profile's own key: for the step-up that names it."""

    @abstractmethod
    def list_window(
        self,
        *,
        tenant_key: TenantKey,
        status: IdentityStatus | None,
        visibility: IdentityVisibility | None,
        offset: int,
        limit: int,
    ) -> list[IdentityRow]:
        """The live profiles of a garden by name. ``visibility`` filters by the level chosen."""

    @abstractmethod
    def count_live(self, *, tenant_key: TenantKey) -> int:
        """How many profiles the garden's quota counts: every one that is not deleted."""

    @abstractmethod
    def taken_slugs(self, slugs: Collection[str]) -> set[str]:
        """Which of ``slugs`` nobody can have now; for proposals only (PS-PI-010).

        Some profile of this installation holds them, or the garden whose profile did was erased (PS-PI-018).
        """

    @abstractmethod
    def get_by_address(self, slug: str) -> IdentityRow | None:
        """The live profile that has ``slug``, or had it and keeps it taken, if its garden is active.

        For a visitor who is not signed in: whether anything of it may be shown is decided by the projection.
        """

    @abstractmethod
    def find_by_address(self, slug: str) -> PlantIdentity | None:
        """The profile or tombstone that holds ``slug``, in whatever state; for the operator."""

    @abstractmethod
    def exists(self, identity_key: PlantIdentityKey) -> bool:
        """Whether a profile or tombstone of any garden has this key; for the operator's confirmation."""

    @abstractmethod
    def is_plant_blocked(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> bool:
        """Whether a deleted profile of this plant left the platform's block (PS-PI-017).

        The next one starts blocked then.
        """

    @abstractmethod
    def list_blocked(self, *, offset: int, limit: int) -> list[PlantIdentity]:
        """What the operator blocks, latest first: profiles, and what is left of deleted ones (PS-PI-017)."""

    @abstractmethod
    def change_as_operator(
        self,
        identity_key: PlantIdentityKey,
        change: Callable[[PlantIdentity, bool], IdentityChange],
        *,
        actor_key: UserKey,
        audit: Callable[[PlantIdentity, IdentityChange], SecurityAuditEntry],
    ) -> tuple[PlantIdentity, SecurityAuditEntry]:
        """Apply ``change`` to a profile or tombstone of any garden. It gets whether the plant has left the garden.

        ``audit`` builds the row of the security log, which is written in the same transaction: both, or neither.

        For the platform admin only, who blocks and releases and changes nothing else (PS-SEC-012).

        Raises:
            NotFoundError: there is no such profile.
        """

    @abstractmethod
    def lock_addresses_of(self, *, tenant_key: TenantKey, now: datetime) -> None:
        """Keep every address of the garden from everybody for 90 days, as if each profile were deleted (PS-PI-018).

        Before an erasure removes its profiles. Called again, it changes no lock that is running.
        """

    @abstractmethod
    def purge_address_locks(self, *, now: datetime) -> int:
        """Delete the locks whose time is over (R-28)."""

    @abstractmethod
    def create(self, identity: PlantIdentity, *, admit: Callable[[int, int], object]) -> IdentityRow:
        """Store a new profile; blocked when the platform had blocked a deleted one of the same plant.

        ``admit`` gets the number of live profiles with this one and the number of addresses that deleted profiles of
        the garden still hold, and refuses by raising.

        Raises:
            NotFoundError: the plant is gone or belongs to another garden.
            IdentityPlantRemovedError: the plant left the garden.
            IdentityExistsError: the plant has a live profile.
            DuplicateError: the address is held.
        """

    @abstractmethod
    def change(
        self,
        plant_key: PlantInstanceKey,
        change: Callable[[IdentityRow], IdentityChange],
        *,
        tenant_key: TenantKey,
        actor_key: UserKey,
    ) -> IdentityRow:
        """Read the plant's live profile, apply ``change`` and store the result; a concurrent write is a 409.

        Raises:
            IdentityMissingError: the plant has no live profile.
            DuplicateError: the new address is held.
        """

    @abstractmethod
    def count_view(self, identity_key: PlantIdentityKey, *, tenant_key: TenantKey, day: date) -> None:
        """Add one look at the profile to ``day`` (PS-UX-016). Nothing when the profile rests or is deleted by now.

        Looks at the same moment are all counted, and no other write of a profile fails for one. It changes neither
        ``updated_at`` nor anything else of the profile.
        """

    @abstractmethod
    def get_views(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> ProfileViews | None:
        """``None`` when the plant has no live profile."""

    @abstractmethod
    def fold_views(self, *, first_kept: date) -> int:
        """Add the days before ``first_kept`` to one sum and drop them (R-66); how many profiles had such days."""

    @abstractmethod
    def purge_addresses(self, *, now: datetime) -> tuple[int, int]:
        """Drop earlier addresses whose time is over (R-35), then the tombstones that hold none (R-28).

        A tombstone that is the platform's block of its plant gives its address back and stays. Returns how many
        profiles lost an address and how many tombstones gave up their last one.
        """

    @abstractmethod
    def settle_leftovers(self, *, now: datetime) -> int:
        """Bring to its end what an older version left behind, which does not know the profiles (F-39).

        A profile, or the block of a plant, whose plant is gone ends as with the deletion of the plant. Profiles and
        log of a garden that is gone are deleted. An account that is gone is replaced by the erasure's marker. A
        profile photo or title image that is no photo of the plant any more is let go of (F-41). Nothing whose plant,
        garden, account and photos exist is touched. Returns how many records were settled.
        """

    @abstractmethod
    def purge_audit(self, *, before: datetime) -> int:
        """Delete the audit rows that are older than ``before`` (R-31)."""
