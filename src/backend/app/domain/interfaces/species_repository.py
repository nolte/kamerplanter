from abc import abstractmethod
from collections.abc import Collection
from typing import Any

from app.common.types import CultivarKey, FamilyKey, SpeciesKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.species import Cultivar, Species


class ISpeciesRepository(IStoredOwner):
    def stored_cultivar_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a cultivar."""
        return None

    def stored_cultivar_species(self, key: str) -> str | None:
        """The ``species_key`` stored on a cultivar, also on one that cannot be read; ``None`` when it is absent."""
        return None

    @abstractmethod
    def get_all(
        self, offset: int = 0, limit: int = 50, *, tenant_key: str | None = None
    ) -> tuple[list[Species], int]: ...

    @abstractmethod
    def get_by_key(self, key: SpeciesKey) -> Species | None: ...

    @abstractmethod
    def get_or_raise(self, key: SpeciesKey) -> Species: ...

    @abstractmethod
    def list_visible_keys(self, *, tenant_key: str) -> set[str] | None:
        """Keys of every species ``tenant_key`` can see: own ∪ global ∪ granted.

        ``None`` only when the ``species`` collection does not exist; an empty set
        is a real answer. Other datastore errors propagate.
        """
        ...

    @abstractmethod
    def get_by_scientific_name(self, name: str) -> Species | None: ...

    @abstractmethod
    def get_global_by_scientific_name(self, name: str) -> Species | None:
        """The global catalogue species of exactly this name (``tenant_key`` empty or absent), else ``None``.

        What every seed loader resolves a YAML name against (#2857 SEC-001): a tenant's own species of the same name
        is the tenant's, and catalogue data is never written onto it.
        """
        ...

    @abstractmethod
    def get_by_normalized_scientific_name(self, name: str) -> Species | None: ...

    @abstractmethod
    def get_by_normalized_scientific_name_for_tenant(self, name: str, tenant_key: str) -> Species | None: ...

    @abstractmethod
    def find_visible_by_normalized_scientific_name(self, name: str, tenant_key: str) -> Species | None:
        """The species with this dedup key the tenant can see — own or global (#1162, MT-045.7)."""

    @abstractmethod
    def upsert_by_normalized_scientific_name(self, species: Species) -> Species: ...

    # ── explicit masterdata grants (#1092) ──────────────────────────────────
    # Read-only sharing: a grant makes a row visible to another tenant, never
    # editable or deletable. Declared on the interface so a second implementation
    # cannot ship the read arm without the revoke path.

    @abstractmethod
    def grant_access(self, species_key: str, to_tenant_key: str) -> None: ...

    @abstractmethod
    def revoke_access(self, species_key: str, from_tenant_key: str) -> bool: ...

    @abstractmethod
    def list_grants(self, species_key: str) -> list[str]: ...

    @abstractmethod
    def is_granted_to(self, species_key: str, tenant_key: str) -> bool: ...

    @abstractmethod
    def grant_cultivar_access(self, cultivar_key: str, to_tenant_key: str) -> None: ...

    @abstractmethod
    def revoke_cultivar_access(self, cultivar_key: str, from_tenant_key: str) -> bool: ...

    @abstractmethod
    def list_cultivar_grants(self, cultivar_key: str) -> list[str]: ...

    @abstractmethod
    def is_cultivar_granted_to(self, cultivar_key: str, tenant_key: str) -> bool: ...

    @abstractmethod
    def find_synonym_match_candidates(self, species: Species, *, tenant_key: str) -> list[Species]: ...

    @abstractmethod
    def list_all_species(self) -> list[Species]: ...

    @abstractmethod
    def create(self, species: Species) -> Species: ...

    @abstractmethod
    def update(self, key: SpeciesKey, species: Species, *, cleared: Collection[str] = ()) -> Species:
        """Write ``species`` over the stored record; ``None`` fields are left as stored.

        ``cleared`` names fields whose ``None`` on ``species`` is meant: they are removed from the stored
        record (F-36, ``kc_plant_type``). A name the model lacks or a field that holds a value is refused.
        """

    @abstractmethod
    def delete(self, key: SpeciesKey) -> bool: ...

    @abstractmethod
    def search(
        self, name: str | None = None, family_key: FamilyKey | None = None, *, tenant_key: str | None = None
    ) -> list[Species]: ...

    @abstractmethod
    def get_cultivars(self, species_key: SpeciesKey, *, tenant_key: str | None = None) -> list[Cultivar]: ...

    @abstractmethod
    def create_cultivar(self, cultivar: Cultivar) -> Cultivar: ...

    @abstractmethod
    def get_cultivar_by_key(self, key: CultivarKey) -> Cultivar | None: ...

    @abstractmethod
    def get_cultivar_or_raise(self, key: CultivarKey) -> Cultivar: ...

    @abstractmethod
    def update_cultivar(self, key: CultivarKey, cultivar: Cultivar) -> Cultivar: ...

    @abstractmethod
    def delete_cultivar(self, key: CultivarKey) -> bool: ...

    @abstractmethod
    def update_field(self, key: SpeciesKey, field: str, value: Any) -> None: ...
