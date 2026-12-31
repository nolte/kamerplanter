"""A garden's own climate and light targets per species and phase (REQ-003 §3a, #3460)."""

from abc import ABC, abstractmethod
from typing import Any

from app.domain.models.garden_phase_targets import GardenPhaseTargets


class IGardenPhaseTargetRepository(ABC):
    @abstractmethod
    def get_for_phase(self, species_key: str, phase_name: str, *, tenant_key: str) -> GardenPhaseTargets | None:
        """The garden's record for the species and phase name, ``None`` when it set nothing."""

    @abstractmethod
    def list_for_species(self, species_key: str, *, tenant_key: str) -> list[GardenPhaseTargets]:
        """The garden's records for the species, by phase name; one per phase, so a handful."""

    @abstractmethod
    def change(
        self, species_key: str, phase_name: str, changes: dict[str, Any], *, tenant_key: str
    ) -> GardenPhaseTargets | None:
        """Write only the fields in ``changes`` (``None`` resets one), in one statement; the stored record.

        Two members who change different fields at the same time keep both. A record left without a value is removed:
        ``None``.
        """

    @abstractmethod
    def delete_for_species(self, species_key: str) -> int:
        """Delete every garden's records for a species that was itself deleted; the number deleted."""
