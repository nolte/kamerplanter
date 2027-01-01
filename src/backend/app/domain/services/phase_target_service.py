"""The climate and light targets of a phase in one garden: read, changed and reset (REQ-003 §3a, #3460).

The one way to a target. It joins the catalogue's profile with the garden's own values and hands both to
:mod:`app.domain.engines.phase_target_resolver`; a service that needs a target takes this one instead of asking the
phase repository. The catalogue itself never changes here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.exceptions import NotFoundError, StoredDocumentInvalidError, ValidationError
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
    #: The catalogue has more than one growth phase of this name, so none of its values applies.
    doubled_in_catalogue: bool = False


@dataclass(frozen=True)
class UnreadablePhaseTargets:
    """A stored record behind the targets no longer satisfies its model, so nothing can be said about them."""

    #: The model of the record, e.g. ``RequirementProfile``.
    record: str
    fields: tuple[str, ...]


#: ``None`` = the garden may not read the species (any more), or it is gone.
type FoundPhaseTargets = SpeciesPhaseTargets | UnreadablePhaseTargets | None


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
        species no longer has, do not apply. A stored value that is not valid counts as not set, so the page on which
        a member repairs it opens; :meth:`find_targets` reports it instead, for a device that is to follow it.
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
        """The targets of one phase; 404 for a phase the species does not have and the garden set nothing for.

        A stored value that is not valid counts as not set: a member opens the phase to set it again.
        """
        repo = self._require_species(species_key, tenant_key)
        own, _dropped = repo.get_readable_for_phase(species_key, phase_name, tenant_key=tenant_key)
        exists = self.phase_exists(species_key, phase_name, tenant_key=tenant_key)
        if not exists and own is None:
            raise NotFoundError("GrowthPhase", phase_name)
        return self._view(species_key, phase_name, own, exists, tenant_key)

    def find_targets(
        self, phases: Iterable[tuple[str, str]], *, tenant_key: str
    ) -> dict[tuple[str, str], FoundPhaseTargets]:
        """The targets that **apply** to stored pairs of species and phase name, for a reader of many rows.

        It never fails on one of them. ``phase_exists`` is ``False`` for a phase the species no longer has: nothing
        applies then, also not the values the garden once set for it. Each species is read once.
        """
        names_by_species: dict[str, set[str]] = {}
        for species_key, phase_name in phases:
            names_by_species.setdefault(species_key, set()).add(phase_name)
        return {
            (species_key, phase_name): found
            for species_key, names in names_by_species.items()
            for phase_name, found in self._find_in_species(species_key, names, tenant_key).items()
        }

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

        A stored value that is not valid does not stand in the way; the change resets it.

        Raises:
            NotFoundError: the garden may not read the species, or the species has no such phase. Values left over
                from a phase or a species that is gone can still be reset, not extended.
            ValidationError: with the change, or with the temperature it resets, the night would not be cooler than
                the day. Both values are named, and setting either one settles it.
        """
        repo = self._target_repo()
        stored, dropped = (
            repo.get_readable_for_phase(species_key, phase_name, tenant_key=tenant_key)
            if tenant_key
            else (None, frozenset())
        )
        sets_a_value = any(value is not None for value in changes.values())
        if stored is None or not changes or sets_a_value:
            # A garden may always take back what it stored, also for a species it can no longer read.
            self._require_species(species_key, tenant_key)
        exists = self.phase_exists(species_key, phase_name, tenant_key=tenant_key)
        if not exists and (stored is None or sets_a_value):
            raise NotFoundError("GrowthPhase", phase_name)
        before = stored or GardenPhaseTargets(tenant_key=tenant_key, species_key=species_key, phase_name=phase_name)
        wanted = before.with_changes(changes)
        # Writing resets the dropped values, and a temperature that falls back to the catalogue can break the pair too.
        if exists and changes and (changes.keys() | dropped) & _TEMPERATURES:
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

    def _find_in_species(self, species_key: str, names: set[str], tenant_key: str) -> dict[str, FoundPhaseTargets]:
        unreadable: UnreadablePhaseTargets | None = None
        species = None
        try:
            if tenant_key and self._species is not None:
                species = readable_species(self._species, species_key, tenant_key)
        except (PydanticValidationError, StoredDocumentInvalidError) as exc:
            unreadable = _unreadable(exc)
        if species is None:
            return {name: unreadable for name in names}
        existing = self._phases.get_phase_names_of_species(species_key, tenant_key=tenant_key)
        return {name: self._find_in_phase(species_key, name, name in existing, tenant_key) for name in names}

    def _find_in_phase(self, species_key: str, phase_name: str, exists: bool, tenant_key: str) -> FoundPhaseTargets:
        if not exists:
            return SpeciesPhaseTargets(species_key, phase_name, False, resolve_phase_targets(None, None))
        try:
            own = self._target_repo().get_for_phase(species_key, phase_name, tenant_key=tenant_key)
            return self._view(species_key, phase_name, own, True, tenant_key)
        except (PydanticValidationError, StoredDocumentInvalidError) as exc:
            return _unreadable(exc)

    def _own(self, species_key: str | None, phase_name: str, tenant_key: str) -> GardenPhaseTargets | None:
        if self._targets is None or self._species is None or not (species_key and phase_name and tenant_key):
            return None
        if readable_species(self._species, species_key, tenant_key) is None:
            return None
        own, _dropped = self._targets.get_readable_for_phase(species_key, phase_name, tenant_key=tenant_key)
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
        doubled = phase is None and self._phases.has_two_growth_phases_named(
            phase_name, species_key=species_key, tenant_key=tenant_key
        )
        return SpeciesPhaseTargets(species_key, phase_name, exists, resolve_phase_targets(own, catalogue), doubled)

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


def _broken_fields(exc: PydanticValidationError) -> tuple[str, ...]:
    # A rule about several fields has no place of its own.
    places = {".".join(str(part) for part in error["loc"]) for error in exc.errors()}
    return tuple(sorted(places - {""}))


def _unreadable(exc: PydanticValidationError | StoredDocumentInvalidError) -> UnreadablePhaseTargets:
    """What cannot be read, by model and field, never with a value."""
    if isinstance(exc, StoredDocumentInvalidError):
        detail = exc.details[0] if exc.details else {}
        found = UnreadablePhaseTargets(str(detail.get("entity", "record")), tuple(d["field"] for d in exc.details))
    else:
        found = UnreadablePhaseTargets(exc.title, _broken_fields(exc))
    logger.warning("phase_targets.unreadable", record=found.record, fields=found.fields)
    return found


def _stated(target: EffectiveTarget) -> str:
    return f"{target.value:g} °C, {target.source.value}"
