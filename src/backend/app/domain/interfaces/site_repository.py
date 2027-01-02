from abc import abstractmethod
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from app.common.enums import FrostRisk
from app.common.types import LocationKey, PlantInstanceKey, SiteKey, SlotKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.site import Location, Site, Slot


@dataclass(frozen=True)
class SiteDeletion:
    """What a committed site delete leaves for its caller (#2545).

    ``underlay_attachment_key`` is the underlay picture the deleted plan named, read inside the delete's
    transaction: the attachment outlives the site document and is discarded by the service afterwards (when no
    other carrier names it). ``location_photo_refs`` are the bed photos of the deleted locations, the same way.
    """

    underlay_attachment_key: str | None = None
    #: The photos the deleted locations held (REQ-053 GP-FR-051, WP 8.18), read inside the transaction; the
    #: service discards them after the commit unless another carrier names them.
    location_photo_refs: tuple[str, ...] = ()


class ISiteRepository(IStoredOwner):
    def stored_location_site(self, key: str) -> str | None:
        """The ``site_key`` stored on the location ``key``, also of one that no longer satisfies its model.

        A location names no tenant; its site does (:meth:`stored_owner`). ``None`` when nothing is known.
        """
        return None

    @abstractmethod
    def get_all_sites(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> tuple[list[Site], int]:
        """Sites, optionally narrowed to one tenant.

        ``tenant_key`` was already implemented by ``ArangoSiteRepository`` and
        missing from this signature, so a caller reading the interface could not
        see that scoping was available — and a second implementor would have
        omitted it. Declared here now that the season overview depends on it.
        """
        ...

    @abstractmethod
    def list_sites_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[Site]:
        """The page of :meth:`get_all_sites` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def find_site_docs_by_keys(self, keys: list[str]) -> list[dict]: ...

    @abstractmethod
    def find_site_keys_with_frost_exposed_location(self) -> list[str]: ...

    @abstractmethod
    def get_site_by_key(self, key: SiteKey) -> Site | None: ...

    @abstractmethod
    def get_site_or_raise(self, key: SiteKey) -> Site: ...

    @abstractmethod
    def create_site(self, site: Site) -> Site: ...

    @abstractmethod
    def update_site(
        self,
        key: SiteKey,
        site: Site,
        *,
        write_soil_water_capacity_default: bool = False,
        cleared: Collection[str] = (),
        untouched: Collection[str] = (),
    ) -> Site:
        """Merge *site* into the stored one; a ``None`` keeps the stored value, except for the fields in *cleared*.

        The fields in *untouched* are not written at all.

        ``soil_water_capacity_default_mm_per_dm`` (REQ-037 v1.6, F-29) is written only with
        ``write_soil_water_capacity_default`` — then as given, ``None`` included (a lead clears it). Without it the
        stored value is not touched at all: a caller that did not mean to change it (an edit body without the key,
        the weather-source and hardiness writers) cannot write back the value it read over a newer one.
        """

    @abstractmethod
    def delete_site(self, key: SiteKey, *, tenant_key: str, user_key: str) -> SiteDeletion: ...

    @abstractmethod
    def get_locations_by_site(self, site_key: SiteKey) -> list[Location]: ...

    @abstractmethod
    def get_location_by_key(self, key: LocationKey) -> Location | None: ...

    @abstractmethod
    def get_locations_by_keys(self, keys: list[LocationKey]) -> list[Location]:
        """The locations behind ``keys`` in one read; absent keys are left out. No tenant: the caller anchors them
        on their site (``location_ownership.find_owned_locations``)."""

    @abstractmethod
    def get_location_or_raise(self, key: LocationKey) -> Location: ...

    @abstractmethod
    def create_location(self, location: Location) -> Location: ...

    @abstractmethod
    def update_location(
        self,
        key: LocationKey,
        location: Location,
        *,
        untouched: Collection[str],
        frost_risk: FrostRisk | None = None,
    ) -> Location:
        """Rewrite a location from *location* without writing the ``untouched`` columns (#2623).

        The ``untouched`` columns keep the values stored at write time, not the ones the caller read: a column
        another path (the plan batch, ``PATCH /locations``) wrote after the caller's read is not reverted.
        ``frost_risk``, when given, is merged into the stored ``site_conditions`` as the one sub-path
        ``microclimate.frost_risk`` (the legacy ``frost_exposed`` mirror, WP 3.9); every sibling part stays.
        Returns the location as stored after the write.
        """

    @abstractmethod
    def delete_location(self, key: LocationKey) -> bool: ...

    @abstractmethod
    def get_location_children(self, parent_key: LocationKey) -> list[Location]: ...

    @abstractmethod
    def get_location_tree(self, site_key: SiteKey, *, tenant_key: str) -> list[Location]:
        """Return a site's location hierarchy inside ``tenant_key`` (#927)."""
        ...

    @abstractmethod
    def get_slots_by_location(self, location_key: LocationKey) -> list[Slot]: ...

    @abstractmethod
    def get_slot_by_key(self, key: SlotKey) -> Slot | None: ...

    @abstractmethod
    def get_slot_refs(self, slot_keys: Sequence[SlotKey], *, tenant_key: str) -> dict[str, dict[str, str]]:
        """``slot_key`` → ``{slot_id, location_key}`` of the slots of ``tenant_key`` among ``slot_keys`` (#3015).

        One read for a page of the plant list. A slot is the tenant's when its location's site is; every other
        key - foreign, unknown, without a location - is absent from the answer.
        """

    @abstractmethod
    def create_slot(self, slot: Slot) -> Slot: ...

    @abstractmethod
    def update_slot(self, key: SlotKey, slot: Slot, *, untouched: Collection[str] = ()) -> Slot:
        """Rewrite a slot from *slot* without writing the ``untouched`` columns (#2639).

        The ``untouched`` columns keep the values stored at write time, not the ones the caller read: a column
        another path (``PATCH /slots``, a plant or planting run occupying the slot) wrote after the caller's
        read is not reverted. Returns the slot as stored after the write.
        """

    @abstractmethod
    def set_slot_occupied(self, key: SlotKey, occupied: bool) -> None:
        """Write only ``currently_occupied`` of a slot — no read-modify-write of the rest (#2727).

        The occupation writers (placing or removing a plant, a planting run creating or moving its plants)
        change one flag. Writing the whole slot they had read reverted a ``PATCH /slots`` (role, geometry,
        capacity) that landed between their read and their write. The caller has resolved the slot under its
        tenant; a missing slot raises :class:`~app.common.exceptions.NotFoundError`.
        """

    @abstractmethod
    def delete_slot(self, key: SlotKey) -> bool: ...

    @abstractmethod
    def get_slot_for_plant(self, plant_key: PlantInstanceKey, *, tenant_key: str) -> Slot | None:
        """Return the slot a plant of ``tenant_key`` is placed in (#927)."""
        ...
