"""The climate and light targets of a phase in one garden: read, changed and reset (REQ-003 §3a, #3460).

The one way to a target. It joins the catalogue's profile with the garden's own values and hands both to
:mod:`app.domain.engines.phase_target_resolver`; a service that needs a target takes this one instead of asking the
phase repository. The catalogue itself never changes here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import structlog

from app.common.exceptions import NotFoundError, ValidationError
from app.domain.engines.phase_target_resolver import (
    EffectiveTarget,
    ResolvedPhaseTargets,
    night_cooler_violation,
    resolve_phase_targets,
)
from app.domain.interfaces.garden_phase_target_repository import IGardenPhaseTargetRepository
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.garden_phase_targets import GardenPhaseTargets
from app.domain.models.lifecycle import GrowthPhase
from app.domain.services.species_visibility import readable_species

logger = structlog.get_logger()

NIGHT_NOT_COOLER_CODE = "NIGHT_NOT_COOLER"
_TEMPERATURES = frozenset({"temperature_day_c", "temperature_night_c"})


@dataclass(frozen=True)
class SpeciesPhaseTargets:
    """The targets of one phase of a species in a garden."""

    species_key: str
    phase_name: str
    #: ``False`` for own values whose phase the species no longer has: stored, without effect, still removable.
    phase_exists: bool
    resolved: ResolvedPhaseTargets


class PhaseTargetService:
    def __init__(
        self,
        phase_repo: IPhaseRepository,
        target_repo: IGardenPhaseTargetRepository | None = None,
        species_repo: ISpeciesRepository | None = None,
    ) -> None:
        """Without ``target_repo`` the service answers from the catalogue alone and changes nothing."""
        if (target_repo is None) != (species_repo is None):
            raise ValueError("A garden's own targets are read only for a species it may see: pass both or neither.")
        self._phases = phase_repo
        self._targets = target_repo
        self._species = species_repo

    # ── Reads ─────────────────────────────────────────────────────────────────

    def resolve(
        self, growth_phase: GrowthPhase | None, *, species_key: str | None, phase_name: str, tenant_key: str
    ) -> ResolvedPhaseTargets:
        """The targets that apply to ``species_key`` in ``phase_name``.

        ``growth_phase`` is the catalogue phase the caller matched by the rule of ``growth_phase_of``; ``None`` = the
        catalogue has no unambiguous one. Own values of a species the garden may no longer read, or of a phase the
        species no longer has, do not apply.
        """
        catalogue = (
            self._phases.get_requirement_profile(growth_phase.key)
            if growth_phase is not None and growth_phase.key
            else None
        )
        return resolve_phase_targets(self._own(species_key, phase_name, tenant_key), catalogue)

    def phase_exists(self, species_key: str | None, phase_name: str, *, tenant_key: str) -> bool:
        if self._targets is None or not species_key or not phase_name:
            return False
        return phase_name in self._phases.get_phase_names_of_species(species_key, tenant_key=tenant_key)

    def get_targets(self, species_key: str, phase_name: str, *, tenant_key: str) -> SpeciesPhaseTargets:
        """The targets of one phase; 404 for a phase the species does not have and the garden set nothing for."""
        repo = self._require_species(species_key, tenant_key)
        own = repo.get_for_phase(species_key, phase_name, tenant_key=tenant_key)
        exists = self.phase_exists(species_key, phase_name, tenant_key=tenant_key)
        if not exists and own is None:
            raise NotFoundError("GrowthPhase", phase_name)
        return self._view(species_key, phase_name, own, exists, tenant_key)

    def find_targets(self, species_key: str, phase_name: str, *, tenant_key: str) -> SpeciesPhaseTargets | None:
        """The targets that **apply** to a stored species and phase; for a reader that must not fail on a stale link.

        ``None`` = the garden may not read the species (any more), or it is gone. ``phase_exists`` is ``False`` for a
        phase the species no longer has: nothing applies then, also not the values the garden once set for it.
        """
        repo = self._target_repo()
        if not tenant_key or self._species is None or readable_species(self._species, species_key, tenant_key) is None:
            return None
        if not self.phase_exists(species_key, phase_name, tenant_key=tenant_key):
            return SpeciesPhaseTargets(species_key, phase_name, False, resolve_phase_targets(None, None))
        own = repo.get_for_phase(species_key, phase_name, tenant_key=tenant_key)
        return self._view(species_key, phase_name, own, True, tenant_key)

    def list_own_targets(self, species_key: str, *, tenant_key: str) -> list[SpeciesPhaseTargets]:
        """Every phase of the species the garden set values for, those without a matching phase included."""
        repo = self._require_species(species_key, tenant_key)
        records = repo.list_for_species(species_key, tenant_key=tenant_key)
        if not records:
            return []
        names = self._phases.get_phase_names_of_species(species_key, tenant_key=tenant_key)
        return [self._view(species_key, own.phase_name, own, own.phase_name in names, tenant_key) for own in records]

    # ── Write ─────────────────────────────────────────────────────────────────

    def change_targets(
        self, species_key: str, phase_name: str, changes: dict[str, Any], *, tenant_key: str
    ) -> SpeciesPhaseTargets:
        """Set the fields in ``changes`` for the garden; ``None`` resets one to the catalogue.

        Raises:
            NotFoundError: the garden may not read the species, or the species has no such phase. Values left over
                from a phase or a species that is gone can still be reset, not extended.
            ValidationError: with the change the night would not be cooler than the day.
        """
        repo = self._target_repo()
        stored = repo.get_for_phase(species_key, phase_name, tenant_key=tenant_key) if tenant_key else None
        sets_a_value = any(value is not None for value in changes.values())
        if stored is None or not changes or sets_a_value:
            # A garden may always take back what it stored, also for a species it can no longer read.
            self._require_species(species_key, tenant_key)
        exists = self.phase_exists(species_key, phase_name, tenant_key=tenant_key)
        if not exists and (stored is None or sets_a_value):
            raise NotFoundError("GrowthPhase", phase_name)
        before = stored or GardenPhaseTargets(tenant_key=tenant_key, species_key=species_key, phase_name=phase_name)
        wanted = before.with_changes(changes)
        if exists and changes.keys() & _TEMPERATURES:
            self._refuse_a_night_not_cooler(self._view(species_key, phase_name, wanted, exists, tenant_key).resolved)
        if changes and not (stored is None and wanted.is_empty):
            stored = repo.change(species_key, phase_name, changes, tenant_key=tenant_key)
            logger.info(
                "garden_phase_targets.changed",
                species_key=species_key,
                phase_name=phase_name,
                fields=sorted(changes),
                removed=stored is None,
            )
        return self._view(species_key, phase_name, stored, exists, tenant_key)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _own(self, species_key: str | None, phase_name: str, tenant_key: str) -> GardenPhaseTargets | None:
        if self._targets is None or self._species is None or not (species_key and phase_name and tenant_key):
            return None
        if readable_species(self._species, species_key, tenant_key) is None:
            return None
        own = self._targets.get_for_phase(species_key, phase_name, tenant_key=tenant_key)
        # Without own values there is nothing to rule out, so the phase names are not asked for.
        return own if own and self.phase_exists(species_key, phase_name, tenant_key=tenant_key) else None

    def _target_repo(self) -> IGardenPhaseTargetRepository:
        if self._targets is None:
            raise RuntimeError("PhaseTargetService was built without the garden's own targets.")
        return self._targets

    def _require_species(self, species_key: str, tenant_key: str) -> IGardenPhaseTargetRepository:
        """The repository, once the garden is known and may read the species; unknown and foreign alike are a 404."""
        repo = self._target_repo()
        if not tenant_key or self._species is None or readable_species(self._species, species_key, tenant_key) is None:
            raise NotFoundError("Species", species_key)
        return repo

    def _view(
        self, species_key: str, phase_name: str, own: GardenPhaseTargets | None, exists: bool, tenant_key: str
    ) -> SpeciesPhaseTargets:
        phase = self._phases.get_growth_phase_by_name(phase_name, species_key=species_key, tenant_key=tenant_key)
        catalogue = self._phases.get_requirement_profile(phase.key) if phase is not None and phase.key else None
        return SpeciesPhaseTargets(species_key, phase_name, exists, resolve_phase_targets(own, catalogue))

    @staticmethod
    def _refuse_a_night_not_cooler(resolved: ResolvedPhaseTargets) -> None:
        pair = night_cooler_violation(resolved)
        if pair is None:
            return
        day, night = pair
        reason = f"The night ({_stated(night)}) must be cooler than the day ({_stated(day)})."
        raise ValidationError(
            reason,
            details=[
                {
                    "field": "temperature_night_c",
                    "reason": reason,
                    "code": NIGHT_NOT_COOLER_CODE,
                    "value": night.value,
                    "reference_value": day.value,
                }
            ],
        )


def _stated(target: EffectiveTarget) -> str:
    return f"{target.value:g} °C, {target.source.value}"
