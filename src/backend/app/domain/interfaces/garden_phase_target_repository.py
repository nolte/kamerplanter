"""A garden's own climate and light targets per species and phase (REQ-003 §3a, #3460)."""

from abc import ABC, abstractmethod
from typing import Any

from app.domain.models.garden_phase_targets import GardenPhaseTargets


class IGardenPhaseTargetRepository(ABC):
    @abstractmethod
    def get_for_phase(self, species_key: str, phase_name: str, *, tenant_key: str) -> GardenPhaseTargets | None:
        """The garden's record for the species and phase name, ``None`` when it set nothing."""

    @abstractmethod
    def get_readable_for_phase(
        self, species_key: str, phase_name: str, *, tenant_key: str
    ) -> tuple[GardenPhaseTargets | None, frozenset[str]]:
        """Like :meth:`get_for_phase`, without the stored values that are not valid, and the names of those.

        For the pages on which a member sees and repairs the record. :meth:`change` resets the values left out.
        """

    @abstractmethod
    def list_for_species(self, species_key: str, *, tenant_key: str) -> list[GardenPhaseTargets]:
        """The garden's records for the species, by phase name; one per phase, so a handful. Values that are not
        valid are left out, as in :meth:`get_readable_for_phase`."""

    @abstractmethod
    def change(
        self, species_key: str, phase_name: str, changes: dict[str, Any], *, tenant_key: str
    ) -> GardenPhaseTargets | None:
        """Write only the fields in ``changes`` (``None`` resets one), in one statement; the stored record.

        Other values of the record that are not valid are reset with it, or nobody could ever read it again.

        Two members who change different fields at the same time keep both. A record left without a value is removed:
        ``None``.
        """

    @abstractmethod
    def delete_for_species(self, species_key: str) -> int:
        """Delete every garden's records for a species that was itself deleted; the number deleted."""
