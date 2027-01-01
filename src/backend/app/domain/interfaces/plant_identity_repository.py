from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Collection
from datetime import datetime

from app.common.enums import IdentityStatus, IdentityVisibility
from app.common.types import PlantIdentityKey, PlantInstanceKey, TenantKey, UserKey
from app.domain.models.attachment import Attachment
from app.domain.models.plant_identity import IdentityChange, IdentityRow, PlantIdentity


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
        """Which of ``slugs`` some profile of this installation holds; for proposals only (PS-PI-010)."""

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
