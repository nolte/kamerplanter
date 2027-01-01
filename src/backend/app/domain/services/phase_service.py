from collections.abc import Callable, Iterable, Sequence
from copy import copy
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog

from app.common.datetimes import ensure_aware_utc, today_utc
from app.common.enums import CycleType, PhotoperiodSource, PlantingRunStatus, TransitionTrigger
from app.common.exceptions import CatalogueEntryInUseError, NotFoundError, RunOwnedPlantError, ValidationError
from app.common.tenant_guard import verify_tenant_ownership
from app.common.types import PhaseKey, PlantID
from app.domain.engines.cycle_resolver import resolve_effective_cycle
from app.domain.engines.cyclic_lifecycle_engine import CyclicLifecycleEngine
from app.domain.engines.expected_harvest import (
    ExpectedHarvest,
    expected_harvest_in_growth_phases,
    expected_harvest_in_sequence,
)
from app.domain.engines.phase_entry_overrides import effective_entry_values, entries_of_species
from app.domain.engines.phase_key_resolver import PhaseKeyResolver, ResolvedPhase
from app.domain.engines.phase_role_map import core_phase, growing_restart_order
from app.domain.engines.phase_target_resolver import ResolvedPhaseTargets
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.engines.resource_profile_generator import ResourceProfileGenerator
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.failure_cause import BOLTING_PHASE_NAME
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import NutrientProfile, PhaseHistory, PhaseTransitionRule, RequirementProfile
from app.domain.models.phase_sequence import PhaseSequenceEntry, linear_path
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.fields_kept_on_edit import keep_stored_fields
from app.domain.services.phase_change_follower import PhaseChangeFollowerFactory, follow_phase_changes
from app.domain.services.phase_target_service import PhaseTargetService
from app.domain.services.species_visibility import readable_species

logger = structlog.get_logger()

#: Growth-phase fields ``PUT /growth-phases/{key}`` does not carry (``PhaseCreate``
#: lacks them), so :meth:`PhaseService.update_phase` takes them from the stored
#: phase. The route rebuilds the model from the body, which held
#: ``is_recurring=False`` and ``kc_source=""``: every edit turned the recurring
#: productive phase of an indeterminate species into a linear one and dropped the
#: provenance of its crop coefficient (REQ-037). ``crop_coefficient_kc`` defaults
#: to ``None`` and survived the merge-mode write; it is listed so the rule does not
#: hang on that repository mode. The seeds write all three.
GROWTH_PHASE_FIELDS_KEPT_ON_EDIT: tuple[str, ...] = ("crop_coefficient_kc", "is_recurring", "kc_source")


@dataclass(frozen=True)
class SequenceAutoTarget:
    """The next automatic-transition target for a PhaseSequence-driven plant (WP-2).

    Derived directly from the plant's PhaseSequence entries — the sequence *is* the
    transition definition (ADR-006 E2, one model / Weg B), so no second GrowthPhase
    rule set is needed. ``is_restart`` marks the terminal→restart edge that fires the
    perennial cycle restart at ``cycle_restart_entry_order``.
    """

    target_phase_key: str
    duration_days: int
    is_restart: bool
    current_is_terminal: bool


@dataclass(frozen=True)
class PlantPhaseTargets:
    """The climate and nutrient targets for the phase a plant stands in (#3477), the garden's own values applied.

    ``growth_phase`` is the catalogue phase they belong to; without one, or without a profile on it, the catalogue has
    no value and the profile is ``None``. ``climate`` names per target the value that applies, the catalogue's and
    where it comes from (#3460); it can hold own values without a catalogue profile.
    """

    phase_key: PhaseKey | None
    phase_name: str
    growth_phase: GrowthPhase | None = None
    requirement: RequirementProfile | None = None
    nutrient: NutrientProfile | None = None
    climate: ResolvedPhaseTargets | None = None
    species_key: str = ""
    #: Whether the species has the phase, so that the garden can set own targets for it.
    phase_exists: bool = False


def _entered_by_a_person(profile: RequirementProfile) -> RequirementProfile:
    """The profile with its photoperiod marked ``sourced``: a person wrote it, no client may claim another origin.

    The route builds the profile from the request body, so marking it in place changes nothing anyone else holds.
    """
    profile.photoperiod_source = PhotoperiodSource.SOURCED
    return profile


def notify_phase_change(
    callbacks: Iterable[Callable[..., Any]],
    plant_key: PlantID,
    phase_name: str,
    trigger: TransitionTrigger,
    *,
    actor_user_key: str = "",
) -> None:
    """Tell every callback that ``plant_key`` entered ``phase_name``, and who changed the phase, if a person did.

    A failing callback must neither break the transition nor take siblings down with it, and it must not fail
    silently: each failure is logged. Callbacks that touch side effects are additionally expected to log their own
    success or failure with domain context.
    """
    by_whom = {"actor_user_key": actor_user_key} if actor_user_key else {}
    for callback in callbacks:
        try:
            callback(plant_key, phase_name, trigger=trigger, **by_whom)
        except Exception:
            logger.warning(
                "phase_transition_callback_failed",
                plant_key=plant_key,
                phase_name=phase_name,
                trigger=trigger.value,
                callback=getattr(callback, "__name__", repr(callback)),
                exc_info=True,
            )


class PhaseService:
    def __init__(
        self,
        phase_repo: IPhaseRepository,
        plant_repo: IPlantInstanceRepository,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
        run_repo: IPlantingRunRepository | None = None,
        species_repo: ISpeciesRepository | None = None,
        phase_change_follower: PhaseChangeFollowerFactory | None = None,
        phase_targets: PhaseTargetService | None = None,
    ) -> None:
        # Moves the open watering reminder to the interval of the phase the plant stands in now (F-8).
        self._phase_change_follower = phase_change_follower
        # Lays the garden's own targets over the catalogue's (#3460); without it the catalogue alone answers.
        self._phase_targets = phase_targets or PhaseTargetService(phase_repo)
        # Says whether the species yields a harvest at all; without it every species is taken to (its own default).
        self._species_repo = species_repo
        # Answers which run owns a plant (REQ-003 §3 1a). Optional for a service that changes no phase by hand.
        self._run_repo = run_repo
        self._repo = phase_repo
        self._plant_repo = plant_repo
        self._phase_seq_repo = phase_seq_repo
        self._transition_engine = PhaseTransitionEngine(phase_repo, plant_repo, phase_seq_repo=phase_seq_repo)
        self._resolver = PhaseKeyResolver(phase_repo, phase_seq_repo)
        self._profile_generator = ResourceProfileGenerator()
        self._on_phase_transition_callbacks: list = []

    def register_on_transition(self, callback) -> None:
        """Register a post-transition callback to invoke after phase transitions.

        The callback is invoked as ``callback(plant_key, phase_name, trigger=...)``
        where ``trigger`` is a :class:`TransitionTrigger` distinguishing an
        automatic (Celery) advance from a manual (API) one. Callbacks that do not
        care about the trigger accept it as a keyword-only argument and ignore it.
        """
        self._on_phase_transition_callbacks.append(callback)

    def _resolve_phases_for_species(self, species_key: str) -> tuple[list[dict], str, dict]:
        """Resolve phases for a species, preferring PhaseSequence over LifecycleConfig.

        Returns:
            Tuple of (phases_list, cycle_type, sequence_metadata).
            phases_list contains GrowthPhase-compatible dicts.
        """
        # Try PhaseSequence first
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            entries = entries_of_species(self._phase_seq_repo, seq) if seq else []
            # A sequence without entries gives a plant no phase; the growth phases stay in charge, as in the calendar.
            if seq and entries:
                phases: list[dict] = []
                for entry in entries:
                    defn = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                    own = effective_entry_values(
                        entry.override_duration_days,
                        entry.allows_harvest,
                        seq.entry_overrides.get(defn.name) if defn else None,
                    )
                    phases.append(
                        {
                            "key": entry.key,
                            "name": defn.name if defn else "",
                            "display_name": defn.display_name if defn else "",
                            "typical_duration_days": (
                                entry.override_duration_days or (defn.typical_duration_days if defn else 1)
                            ),
                            "sequence_order": entry.sequence_order,
                            "is_terminal": entry.is_terminal,
                            "allows_harvest": entry.allows_harvest,
                            "harvest_from_day": own.harvest_from_day,
                            "is_recurring": entry.is_recurring,
                            "is_off_path": entry.is_off_path,
                            "stress_tolerance": defn.stress_tolerance.value if defn else "medium",
                            "watering_interval_days": defn.watering_interval_days if defn else None,
                        }
                    )
                cycle_type_val = seq.cycle_type.value if hasattr(seq.cycle_type, "value") else seq.cycle_type
                meta = {
                    "cycle_type": cycle_type_val,
                    "is_repeating": seq.is_repeating,
                    "cycle_restart_entry_order": seq.cycle_restart_entry_order,
                    "dormancy_required": seq.dormancy_required,
                    "source": "phase_sequence",
                    "sequence_key": seq.key,
                }
                return phases, str(cycle_type_val), meta

        # Fallback to LifecycleConfig
        lc = self._repo.get_lifecycle_by_species(species_key)
        if not lc:
            return [], "annual", {}
        growth_phases = self._repo.get_phases_by_lifecycle(lc.key or "")
        phases = [
            {
                "key": gp.key,
                "name": gp.name,
                "display_name": gp.display_name,
                "typical_duration_days": gp.typical_duration_days,
                "sequence_order": gp.sequence_order,
                "is_terminal": gp.is_terminal,
                "allows_harvest": gp.allows_harvest,
                "harvest_from_day": None,
                "is_recurring": gp.is_recurring,
                "is_off_path": False,
                "stress_tolerance": (
                    gp.stress_tolerance.value if hasattr(gp.stress_tolerance, "value") else gp.stress_tolerance
                ),
                "watering_interval_days": gp.watering_interval_days,
            }
            for gp in growth_phases
        ]
        cycle_type_val = lc.cycle_type.value if hasattr(lc.cycle_type, "value") else lc.cycle_type
        meta = {
            "cycle_type": cycle_type_val,
            "is_repeating": str(cycle_type_val) == "perennial",
            "cycle_restart_entry_order": lc.cycle_restart_phase_order,
            "dormancy_required": lc.dormancy_required,
            "source": "lifecycle_config",
            "lifecycle_key": lc.key,
        }
        return phases, str(cycle_type_val), meta

    # --- Lifecycle ---

    def get_lifecycle(self, key: str) -> LifecycleConfig:
        return self._repo.get_lifecycle_or_raise(key)

    def get_lifecycle_by_species(self, species_key: str) -> LifecycleConfig:
        lc = self._repo.get_lifecycle_by_species(species_key)
        if lc is None:
            raise NotFoundError("LifecycleConfig", species_key)
        return lc

    def create_lifecycle(self, config: LifecycleConfig) -> LifecycleConfig:
        return self._repo.create_lifecycle(config)

    def update_lifecycle(self, key: str, config: LifecycleConfig) -> LifecycleConfig:
        """Update a lifecycle, preserving the phase-sequence binding on omission.

        ``phase_sequence_key`` is the field that records which sequence a species is
        bound to. Before issue #949 a PUT that did not mention it wrote ``None`` over
        the stored value and returned ``200`` — a silent, destructive drop. An omitted
        (``None``) value now means *"leave it alone"*; clearing a binding is done by
        binding a different sequence, not by forgetting a field.
        """
        existing = self.get_lifecycle(key)
        if config.species_key != existing.species_key:
            # The phases and the catalogue edge stay with the species, so a lifecycle cannot move to another one.
            raise NotFoundError("LifecycleConfig", key)
        if config.phase_sequence_key is None:
            config.phase_sequence_key = existing.phase_sequence_key
        return self._repo.update_lifecycle(key, config)

    def assign_phase_sequence(self, species_key: str, sequence_key: str) -> dict:
        """Bind a species to an existing phase sequence — the durable assignment point.

        Two records describe the binding and they must not diverge:

        * the ``HAS_PHASE_SEQUENCE`` **edge**, which is what
          :meth:`PhaseSequenceService.get_sequence_by_species` and therefore the whole
          lifecycle engine actually read; and
        * ``LifecycleConfig.phase_sequence_key``, the field every lifecycle *response*
          reports and which the seed and migration paths maintain.

        Writing only one of them was the defect behind issue #949: setting
        ``PhaseSequence.species_key`` through ``PUT /phase-sequences/{key}`` stored a
        field nothing resolves against, so the assignment had no effect while the call
        returned ``200``. This writes the edge (the effective binding) and syncs the
        field when the species has a ``LifecycleConfig``.

        Returns ``{"sequence_key", "previous_sequence_key", "lifecycle_key"}`` —
        ``lifecycle_key`` is ``None`` when the species has no lifecycle to sync, which
        is a valid state, not an error: the edge alone already drives the engine.

        Raises ``NotFoundError`` when the sequence does not exist, so a typo cannot
        strand a species on a dangling edge.
        """
        if self._phase_seq_repo is None:
            raise NotFoundError("PhaseSequence", sequence_key)
        sequence = self._phase_seq_repo.get_sequence_by_key(sequence_key)
        if sequence is None:
            raise NotFoundError("PhaseSequence", sequence_key)

        previous = self._phase_seq_repo.set_species_sequence(species_key, sequence_key)

        lifecycle = self._repo.get_lifecycle_by_species(species_key)
        lifecycle_key = lifecycle.key if lifecycle else None
        if lifecycle is not None and lifecycle.key:
            lifecycle.phase_sequence_key = sequence_key
            self._repo.update_lifecycle(lifecycle.key, lifecycle)

        logger.info(
            "phase_sequence_assigned",
            species_key=species_key,
            sequence_key=sequence_key,
            previous_sequence_key=previous,
            lifecycle_key=lifecycle_key,
        )
        return {
            "sequence_key": sequence_key,
            "previous_sequence_key": previous,
            "lifecycle_key": lifecycle_key,
        }

    # --- Phases ---

    def get_phases(self, lifecycle_key: str) -> list[GrowthPhase]:
        return self._repo.get_phases_by_lifecycle(lifecycle_key)

    def get_phase(self, key: PhaseKey) -> GrowthPhase:
        return self._repo.get_phase_or_raise(key)

    @staticmethod
    def _require_parent(field: str, key: str) -> None:
        """A row without a parent has no edge: nothing shows it, and no garden owns it (F-62)."""
        if not key.strip():
            raise ValidationError(f"{field} is required.", details=[{"field": field, "reason": "Must name a parent."}])

    def create_phase(self, phase: GrowthPhase) -> GrowthPhase:
        self._require_parent("lifecycle_key", phase.lifecycle_key)
        return self._repo.create_phase(phase)

    def update_phase(self, key: PhaseKey, phase: GrowthPhase) -> GrowthPhase:
        """Rewrite a growth phase; the fields the edit body lacks keep their stored values.

        The life cycle is one of them. The edge the app reads the phase by stays where it is, so another life cycle is
        refused as :meth:`update_lifecycle` refuses another species: only the field would move, and with it whose the
        phase is for a garden's archive and deletion (F-62). The life cycle the edge comes from is always accepted.
        """
        existing = self.get_phase(key)
        if not phase.lifecycle_key:
            phase.lifecycle_key = existing.lifecycle_key
        elif phase.lifecycle_key != existing.lifecycle_key and all(
            shown.key != key for shown in self._repo.get_phases_by_lifecycle(phase.lifecycle_key)
        ):
            raise NotFoundError("GrowthPhase", key)
        keep_stored_fields(phase, existing, GROWTH_PHASE_FIELDS_KEPT_ON_EDIT)
        return self._repo.update_phase(key, phase)

    def delete_phase(self, key: PhaseKey) -> bool:
        """Delete a phase nobody uses; 409 while a plant, a run or a history of any garden names it (F-62)."""
        self.get_phase(key)
        if users := self._repo.count_phase_users(key):
            raise CatalogueEntryInUseError("GrowthPhase", users)
        return self._repo.delete_phase(key)

    # --- Profiles ---

    def get_plant_phase_targets(self, plant_key: PlantID, *, tenant_key: str) -> PlantPhaseTargets:
        """The climate and nutrient targets of the phase :meth:`get_current_phase` reports for the plant.

        The plant's phase key is no growth-phase key when its species follows a phase sequence, so it must not be
        handed to :meth:`get_requirement_profile`; the repository resolves it, by the rule the garden planner uses.
        """
        plant = self._plant_repo.get_or_raise(plant_key)
        verify_tenant_ownership(plant, tenant_key, "PlantInstance")
        active = next((h for h in self._repo.get_phase_history(plant_key) if h.exited_at is None), None)
        phase_key, _days, _cycle = self._phase_position(plant, active)
        if not phase_key:
            return PlantPhaseTargets(phase_key=None, phase_name="")
        phase_name = self._resolver.resolve_name(phase_key)
        growth_phase = self._repo.get_growth_phase_for_targets(
            phase_key, species_key=plant.species_key, tenant_key=tenant_key
        )
        climate = self._phase_targets.resolve(
            growth_phase, species_key=plant.species_key, phase_name=phase_name, tenant_key=tenant_key
        )
        return PlantPhaseTargets(
            phase_key=phase_key,
            phase_name=phase_name,
            growth_phase=growth_phase,
            requirement=climate.requirement,
            nutrient=self._repo.get_nutrient_profile(growth_phase.key) if growth_phase and growth_phase.key else None,
            climate=climate,
            species_key=plant.species_key or "",
            phase_exists=self._phase_targets.phase_exists(plant.species_key, phase_name, tenant_key=tenant_key),
        )

    def get_requirement_profile(self, phase_key: PhaseKey) -> RequirementProfile:
        """The catalogue's profile, for the catalogue maintenance; a garden's targets come from the target service."""
        profile = self._repo.get_requirement_profile(phase_key)
        if profile is None:
            raise NotFoundError("RequirementProfile", phase_key)
        return profile

    def create_requirement_profile(self, profile: RequirementProfile) -> RequirementProfile:
        """Store a profile a person wrote in the profile editor: its photoperiod is ``sourced`` (#2857)."""
        self._require_parent("phase_key", profile.phase_key)
        return self._repo.create_requirement_profile(_entered_by_a_person(profile))

    def update_requirement_profile(self, key: str, profile: RequirementProfile) -> RequirementProfile:
        """Store a profile a person saved in the profile editor: its photoperiod is ``sourced`` (#2857).

        The editor shows the light hours with every other field, so saving states them - whether the person changed
        the value or kept the one shown.
        """
        return self._repo.update_requirement_profile(key, _entered_by_a_person(profile))

    def get_nutrient_profile(self, phase_key: PhaseKey) -> NutrientProfile:
        profile = self._repo.get_nutrient_profile(phase_key)
        if profile is None:
            raise NotFoundError("NutrientProfile", phase_key)
        return profile

    def create_nutrient_profile(self, profile: NutrientProfile) -> NutrientProfile:
        self._require_parent("phase_key", profile.phase_key)
        return self._repo.create_nutrient_profile(profile)

    def update_nutrient_profile(self, key: str, profile: NutrientProfile) -> NutrientProfile:
        return self._repo.update_nutrient_profile(key, profile)

    def generate_default_profiles(self, phase_key: PhaseKey) -> tuple[RequirementProfile, NutrientProfile]:
        phase = self.get_phase(phase_key)
        req = self._profile_generator.generate_requirement_profile(phase.name, phase_key)
        nut = self._profile_generator.generate_nutrient_profile(phase.name, phase_key)
        req = self._repo.create_requirement_profile(req)
        nut = self._repo.create_nutrient_profile(nut)
        return req, nut

    # --- Transition Rules ---

    def get_transition_rules(self, from_phase_key: PhaseKey) -> list[PhaseTransitionRule]:
        return self._repo.get_transition_rules(from_phase_key)

    def create_transition_rule(self, rule: PhaseTransitionRule) -> PhaseTransitionRule:
        return self._repo.create_transition_rule(rule)

    # --- Phase Transitions ---

    def get_current_phase(self, plant_key: PlantID) -> dict:
        plant = self._plant_repo.get_or_raise(plant_key)

        # Phase history is the source of truth for phase key and start time
        history = self._repo.get_phase_history(plant_key)
        active = next((h for h in history if h.exited_at is None), None)

        phase_key, days_in_phase, cycle_number = self._phase_position(plant, active)

        next_phase = None
        if phase_key:
            rules = self._repo.get_transition_rules(phase_key)
            if rules:
                target = self._repo.get_phase_by_key(rules[0].to_phase_key)
                if target:
                    next_phase = target.name

        # Resolve the phase name across both key-spaces (#579): a sequence-driven
        # plant carries a PhaseSequenceEntry key that the legacy GrowthPhase lookup
        # never finds. ``lifecycle_key`` only exists for a legacy GrowthPhase and
        # gates the LifecycleConfig fallback below.
        phase_name = ""
        lifecycle_key = None
        current_source: str | None = None
        current_is_terminal = False
        current_is_off_path = False
        if phase_key:
            resolved = self._resolver.resolve(phase_key)
            if resolved:
                phase_name = resolved.name
                lifecycle_key = resolved.lifecycle_key
                current_source = resolved.source
                current_is_terminal = resolved.is_terminal
                current_is_off_path = resolved.is_off_path

        # A sequence-driven plant has no transition rules: its successor is the
        # sequence's own next entry, or the restart entry out of a terminal phase
        # of a repeating sequence (#3403). It names what follows, not what the
        # auto-transition task does next: the task holds an indeterminate species in
        # its productive phase (E4), a change by hand or by the run still leads on.
        if next_phase is None and current_source == "phase_sequence":
            successor = self.resolve_sequence_auto_target(plant.species_key, phase_key)
            if successor and successor.is_restart and not self._restarts_its_cycle(plant, phase_name, cycle_number):
                successor = None
            successor_phase = self._resolver.resolve(successor.target_phase_key) if successor else None
            if successor_phase:
                next_phase = successor_phase.name or None

        # Resolve lifecycle metadata — prefer PhaseSequence, fallback to LifecycleConfig
        cycle_type: str | None = None
        has_harvest_phase = False

        # Try PhaseSequence first via species_key on the plant
        resolved_from_seq = False
        seq_phases: list[dict[str, Any]] = []
        seq_meta: dict[str, Any] = {}
        if plant.species_key and self._phase_seq_repo:
            seq_phases, seq_cycle_type, seq_meta = self._resolve_phases_for_species(plant.species_key)
            if seq_phases:
                cycle_type = seq_cycle_type
                has_harvest_phase = any(p.get("allows_harvest", False) for p in seq_phases)
                resolved_from_seq = True

        # Fallback to LifecycleConfig
        if not resolved_from_seq and lifecycle_key:
            lifecycle = self._repo.get_lifecycle_by_key(lifecycle_key)
            if lifecycle:
                cycle_type = lifecycle.cycle_type.value
            phases = self._repo.get_phases_by_lifecycle(lifecycle_key)
            has_harvest_phase = any(p.allows_harvest for p in phases)

        # ADR-006 E1 — reflect the per-instance cultivation override in the reported
        # cycle_type so the dashboard / phase detail / timeline show the EFFECTIVE
        # cycle the plant is actually grown on (the single-source-of-truth cascade;
        # the species tiers already produced ``cycle_type`` above).
        if plant.cultivation_cycle_type is not None:
            cycle_type = plant.cultivation_cycle_type.value

        harvest = None
        # A perennial has a harvest every season, not one date.
        if cycle_type != CycleType.PERENNIAL.value:
            harvest = self._expected_harvest(plant, active, phase_name, seq_phases, driven_by=seq_meta.get("source"))

        return {
            "phase": phase_name,
            "phase_key": phase_key,
            "days_in_phase": days_in_phase,
            "next_phase": next_phase,
            "cycle_type": cycle_type,
            "cycle_number": cycle_number,
            "has_harvest_phase": has_harvest_phase,
            # Premature bolting (REQ-003 E6): no phase of the path, and so no harvest, lies ahead.
            "is_off_path": current_is_off_path,
            "expected_harvest_date": harvest.on if harvest else None,
            "is_harvest_open": harvest.is_open if harvest else False,
            # ── #579 key-space + WP-2 auto-advance ──
            # ``source`` selects the auto-advance path (phase_sequence → sequence-driven
            # cyclic advance; growth_phase → legacy rule-based). ``is_terminal`` gates the
            # perennial cycle restart out of the terminal phase.
            "source": current_source,
            "is_terminal": current_is_terminal,
        }

    def _expected_harvest(
        self,
        plant: PlantInstance,
        active: PhaseHistory | None,
        phase_name: str,
        phases: list[dict[str, Any]],
        *,
        driven_by: str | None,
    ) -> ExpectedHarvest | None:
        """The plant's expected harvest (#3433), from the model that drives its species (``driven_by``, ``phases``)."""
        if not phases or plant.removed_on is not None or not self._yields_a_harvest(plant):
            return None
        phase_key = active.phase_key if active else plant.current_phase_key
        started = ensure_aware_utc(active.entered_at if active else plant.current_phase_started_at)
        started_on = started.date() if started else None
        if driven_by != "phase_sequence":
            return expected_harvest_in_growth_phases(
                phases, phase_key=phase_key, phase_started_on=started_on, planted_on=plant.planted_on
            )
        return expected_harvest_in_sequence(
            phases,
            phase_key=phase_key,
            phase_name=phase_name,
            phase_started_on=started_on,
            planted_on=plant.planted_on,
            today=today_utc(),
        )

    def _yields_a_harvest(self, plant: PlantInstance) -> bool:
        """Whether the species, read under the plant's tenant, allows a harvest; an unreadable one gives no answer."""
        if self._species_repo is None:
            return True
        species = readable_species(self._species_repo, plant.species_key, plant.tenant_key)
        return species is not None and species.allows_harvest

    def _restarts_its_cycle(self, plant: PlantInstance, phase_name: str, cycle_number: int) -> bool:
        """Whether the plant starts another cycle out of its terminal phase.

        The restart rule has the owners the auto-transition task asks too: the effective cycle (ADR-006 E1),
        so a plant or species cultivated as an annual does not restart, and
        :meth:`CyclicLifecycleEngine.should_restart_cycle`, so a plant in its last season
        (``max_seasons``) or a monocarpic one after flowering does not either.
        """
        if not plant.species_key or not self._phase_seq_repo:
            return False
        sequence = self._phase_seq_repo.get_sequence_by_species(plant.species_key)
        lifecycle = self._repo.get_lifecycle_by_species(plant.species_key)
        effective_cycle = resolve_effective_cycle(plant, lifecycle, sequence)
        if lifecycle is None:
            return effective_cycle == CycleType.PERENNIAL
        restarts, _reason = CyclicLifecycleEngine().should_restart_cycle(
            lifecycle, cycle_number, phase_name, effective_cycle=effective_cycle
        )
        return restarts

    @staticmethod
    def _phase_position(plant: PlantInstance, active: PhaseHistory | None) -> tuple[str | None, int, int]:
        """``(phase_key, days_in_phase, cycle_number)`` of a plant.

        The open phase-history entry is the source of truth for phase key, start time
        and cycle; the plant's own ``current_phase_*`` fields stand in when it has none.
        """
        phase_key = active.phase_key if active else plant.current_phase_key
        phase_started_at = active.entered_at if active else plant.current_phase_started_at
        cycle_number = active.cycle_number if active else 1

        days_in_phase = 0
        if phase_started_at:
            delta = datetime.now(UTC) - phase_started_at
            days_in_phase = delta.days
        return phase_key, days_in_phase, cycle_number

    def get_current_phases(self, plants: Sequence[PlantInstance]) -> dict[PlantID, dict[str, Any]]:
        """The phase position of a page of plants, without one read per plant (MT-032, #2128).

        Returns, per plant key, the fields of :meth:`get_current_phase` the
        auto-transition scan reads — ``phase``, ``phase_key``, ``days_in_phase``,
        ``cycle_number``, ``source`` and ``is_terminal`` — computed exactly as there.
        The cost is one history read for the whole page plus one phase resolution per
        *distinct* phase key, so it does not grow with the number of plants that share
        a phase. The display-only fields (``next_phase``, ``cycle_type``,
        ``has_harvest_phase``) are not part of it.

        The plants are taken as handed in (the scan read them a moment ago) rather
        than re-read by key.
        """
        active_by_plant = self._repo.get_active_phase_histories([p.key for p in plants if p.key])
        resolved: dict[str, ResolvedPhase | None] = {}
        positions: dict[PlantID, dict[str, Any]] = {}
        for plant in plants:
            if not plant.key:
                continue
            phase_key, days_in_phase, cycle_number = self._phase_position(plant, active_by_plant.get(plant.key))
            phase = None
            if phase_key:
                if phase_key not in resolved:
                    resolved[phase_key] = self._resolver.resolve(phase_key)
                phase = resolved[phase_key]
            positions[plant.key] = {
                "phase": phase.name if phase else "",
                "phase_key": phase_key,
                "days_in_phase": days_in_phase,
                "cycle_number": cycle_number,
                "source": phase.source if phase else None,
                "is_terminal": phase.is_terminal if phase else False,
            }
        return positions

    def resolve_sequence_auto_target(
        self,
        species_key: str | None,
        current_phase_key: str | None,
    ) -> SequenceAutoTarget | None:
        """WP-2 — the next automatic-transition target for a PhaseSequence-driven plant.

        Reads the species' PhaseSequence and its entries and returns the forward next
        entry (by ``sequence_order``) or, when the current entry is terminal, the
        ``cycle_restart_entry_order`` entry (a perennial cycle restart). Returns
        ``None`` when the species is not PhaseSequence-driven, the current key is not
        an entry of that sequence, there is no forward step, or a terminal phase has
        no restart anchor (a bounded/monocarpic sequence terminates instead of
        looping). An entry off the linear path (premature bolting, REQ-003 E6) is
        neither a target nor continued. The sequence is the single transition model (ADR-006 E2); no second
        GrowthPhase rule set is consulted.
        """
        if not self._phase_seq_repo or not species_key or not current_phase_key:
            return None
        seq = self._phase_seq_repo.get_sequence_by_species(species_key)
        if seq is None:
            return None
        entries_sorted = linear_path(entries_of_species(self._phase_seq_repo, seq))
        current = next((e for e in entries_sorted if e.key == current_phase_key), None)
        if current is None:
            return None
        duration = current.override_duration_days or self._entry_duration_days(current)

        if current.is_terminal:
            # Seasonal cycle restart out of the terminal phase (perennial loop). A
            # non-repeating sequence (annual/biennial/monocarpic) has no restart
            # anchor → the lifecycle terminates rather than looping.
            if not seq.is_repeating or seq.cycle_restart_entry_order is None:
                return None
            restart_order: int | None = seq.cycle_restart_entry_order
            if current.sequence_order == restart_order:
                # The rest phase that closes the cycle is its own restart entry (#3446).
                restart_order = growing_restart_order(
                    ((e.sequence_order, self._entry_name(e)) for e in entries_sorted), restart_order
                )
            target = next((e for e in entries_sorted if e.sequence_order == restart_order), None)
            if target is None or not target.key:
                return None
            return SequenceAutoTarget(target.key, duration, is_restart=True, current_is_terminal=True)

        forward = [e for e in entries_sorted if e.sequence_order > current.sequence_order and e.key]
        if not forward:
            return None
        return SequenceAutoTarget(forward[0].key or "", duration, is_restart=False, current_is_terminal=False)

    def _entry_name(self, entry: PhaseSequenceEntry) -> str:
        definition = (
            self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key) if self._phase_seq_repo else None
        )
        return definition.name if definition else ""

    def _entry_duration_days(self, entry) -> int:  # noqa: ANN001 — PhaseSequenceEntry (avoid import churn)
        """Duration of a sequence entry: its override, else the definition default."""
        if not self._phase_seq_repo:
            return 1
        defn = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
        return (defn.typical_duration_days if defn else 1) or 1

    def find_phase_key_by_name(self, species_key: str, phase_name: str) -> str | None:
        """Resolve a species' phase key (entry or GrowthPhase key) by phase name.

        Used by the REQ-047↔REQ-003 coupling (ADR-006 E3) to find the ``dormancy``
        target for the season-driven dormancy transition. Returns ``None`` when the
        species has no phase of that name (e.g. an evergreen without a dormancy phase).
        """
        phases, _cycle, _meta = self._resolve_phases_for_species(species_key)
        for phase in phases:
            if phase.get("name") == phase_name and phase.get("key"):
                return phase["key"]
        return None

    def find_phase_key_by_role(self, species_key: str, core_role: str) -> str | None:
        """Resolve a species' phase key by its REQ-003 §D8 engine ROLE, not its literal name.

        Unlike :meth:`find_phase_key_by_name`, this matches any archetype-specific phase
        that *behaves* like ``core_role`` via ``phase_role_map.core_phase`` — e.g. the #616
        fine-typed rest phases ``winter_rest`` / ``rest_phase`` / ``dry_storage`` all resolve
        to the ``dormancy`` role. Used by the REQ-047 ↔ REQ-003 season coupling (ADR-006 E3)
        so the site winter signal reaches a plant's real, botanically-named rest phase and
        not only a literal ``dormancy``. Returns the first matching phase in sequence order,
        or ``None`` when the species has no phase in that role.
        """
        phases, _cycle, _meta = self._resolve_phases_for_species(species_key)
        for phase in sorted(phases, key=lambda p: p.get("sequence_order") or 0):
            name = phase.get("name")
            if name and core_phase(name) == core_role and phase.get("key"):
                return phase["key"]
        return None

    def resolve_cycle_restart_phase_key(self, species_key: str) -> str | None:
        """Resolve the phase a species grows on in when its cycle restarts (ADR-006 E3/E4).

        The anchor is the phase whose ``sequence_order`` equals the sequence's
        ``cycle_restart_entry_order`` (Weg B) / the LifecycleConfig's
        ``cycle_restart_phase_order`` (legacy). An anchor that is itself a rest phase
        leads to the next growing phase in sequence order (#3446,
        :func:`growing_restart_order`). Returns ``None`` when the species defines no
        restart anchor.
        """
        phases, _cycle, meta = self._resolve_phases_for_species(species_key)
        restart_order = meta.get("cycle_restart_entry_order")
        if restart_order is None:
            return None
        path = [phase for phase in phases if phase.get("key") and not phase.get("is_off_path")]
        order = growing_restart_order(((phase["sequence_order"], phase["name"]) for phase in path), restart_order)
        return next((phase["key"] for phase in path if phase["sequence_order"] == order), None)

    def transition_phase(
        self,
        plant_key: PlantID,
        target_phase_key: PhaseKey,
        reason: str = "manual",
        *,
        tenant_key: str,
        force: bool = False,
        trigger: TransitionTrigger = TransitionTrigger.MANUAL,
        actor_user_key: str = "",
    ) -> PlantInstance:
        """Move a plant of ``tenant_key`` into ``target_phase_key`` and fire post-transition callbacks.

        ``trigger`` records whether the change was driven automatically (the Celery
        ``check_auto_transitions`` scan) or manually (a user via the API). It is
        forwarded to every registered callback so trigger-sensitive effects — the
        REQ-003 D10 clonal-pup spawn only reacts to ``AUTO`` — can gate on it. The
        default is ``MANUAL`` so the interactive API path stays unchanged.
        ``actor_user_key`` is the person changing the phase, who is reminded of the tasks it activates (#3473).

        A manual change is refused while an active planting run owns the plant (:meth:`require_direct_change`);
        ``force`` lifts the order of the phases, not that. An automatic change is not refused: a run has no automatic
        change of its own yet, so its plants would stop advancing (REQ-003 §3 1a, open).
        """
        previous_phase_key = self._owned_plant(plant_key, tenant_key=tenant_key).current_phase_key
        if trigger == TransitionTrigger.MANUAL:
            self.require_direct_change(plant_key, target_phase_key, tenant_key=tenant_key)
        plant = self._transition_engine.execute_transition(plant_key, target_phase_key, reason, force=force)

        # Resolve phase name for callbacks across both key-spaces (#579).
        phase_name = ""
        if plant.current_phase_key:
            phase_name = self._resolver.resolve_name(plant.current_phase_key)

        # Notify registered callbacks (e.g. activate dormant tasks, D10 pup spawn).
        notify_phase_change(
            self._on_phase_transition_callbacks, plant_key, phase_name, trigger, actor_user_key=actor_user_key
        )
        follow_phase_changes(self._phase_change_follower, {plant_key: previous_phase_key}, tenant_key=tenant_key)

        return plant

    def require_direct_change(self, plant_key: PlantID, target_phase_key: PhaseKey, *, tenant_key: str) -> None:
        """409 ``phase.run_owned`` when an active planting run owns the plant's phase (REQ-003 §3 1a).

        Only an attached membership in an ``active`` run of ``tenant_key`` counts. The one change left to the single
        plant is premature bolting (REQ-003 E6): the off-path ``bolting`` entry of the plant's own sequence.
        """
        plant = self._owned_plant(plant_key, tenant_key=tenant_key)
        if self._run_repo is None or self._is_own_premature_bolting(plant, target_phase_key):
            return
        runs = self._run_repo.get_run_refs_for_plants([plant_key], tenant_key=tenant_key).get(plant_key, [])
        for run in runs:
            if run["status"] == PlantingRunStatus.ACTIVE:
                raise RunOwnedPlantError(plant_key=plant_key, run_key=run["key"])

    def _is_own_premature_bolting(self, plant: PlantInstance, target_phase_key: PhaseKey) -> bool:
        target = self._resolver.resolve(target_phase_key)
        if self._phase_seq_repo is None or target is None:
            return False
        if not target.is_off_path or target.name != BOLTING_PHASE_NAME:
            return False
        sequence = self._phase_seq_repo.get_sequence_by_species(plant.species_key)
        return sequence is not None and target.sequence_key == sequence.key

    def get_phase_history(self, plant_key: PlantID, *, include_undone: bool = False) -> list[PhaseHistory]:
        """The plant's phases; with ``include_undone`` also the entries of undone run transitions (REQ-013 §4.3b)."""
        if include_undone:
            return self._repo.get_phase_history(plant_key, include_undone=True)
        return self._repo.get_phase_history(plant_key)

    def _owned_plant(self, plant_key: PlantID, *, tenant_key: str) -> PlantInstance:
        """The plant ``plant_key`` of ``tenant_key``, or 404 (#2107).

        The phase-history writes used to trust the router's ``require_owned_plant``
        and load the plant unscoped. The router gate stays — it also covers the
        reads and the transition on that router — but the write no longer depends on
        it: a foreign plant, an absent one and an empty caller tenant all answer the
        same 404 here.
        """
        plant = self._plant_repo.get_or_raise(plant_key)
        verify_tenant_ownership(plant, tenant_key, "PlantInstance")
        return plant

    def delete_phase_history(self, plant_key: PlantID, history_key: str, *, tenant_key: str) -> None:
        self._owned_plant(plant_key, tenant_key=tenant_key)

        all_history = self._repo.get_phase_history(plant_key)
        history = None
        for h in all_history:
            if h.key == history_key:
                history = h
                break
        if history is None:
            raise NotFoundError("PhaseHistory", history_key)

        is_current = history.exited_at is None

        # If deleted entry was the current (open) phase, revert to previous phase.
        reopened = None
        if is_current:
            remaining = [h for h in all_history if h.key != history_key]
            if remaining:
                prev = remaining[-1]
                # Reopen previous phase
                before = copy(prev)
                prev.exited_at = None
                prev.actual_duration_days = None
                reopened = (before, prev)
        self._repo.delete_phase_history(
            history_key, before=history, reopened=reopened, plant_key=plant_key if is_current else None
        )
        if is_current:
            follow_phase_changes(self._phase_change_follower, {plant_key: history.phase_key}, tenant_key=tenant_key)

    def update_phase_history_dates(
        self,
        plant_key: PlantID,
        history_key: str,
        entered_at: datetime | None = None,
        exited_at: datetime | None = None,
        *,
        tenant_key: str,
    ) -> PhaseHistory:
        self._owned_plant(plant_key, tenant_key=tenant_key)

        # Find the history entry
        all_history = self._repo.get_phase_history(plant_key)
        history = None
        for h in all_history:
            if h.key == history_key:
                history = h
                break
        if history is None:
            raise NotFoundError("PhaseHistory", history_key)

        before = copy(history)
        if entered_at is not None:
            history.entered_at = entered_at
        if exited_at is not None:
            history.exited_at = exited_at

        # Validate: entered_at < exited_at
        if history.exited_at is not None and history.entered_at >= history.exited_at:
            raise ValueError("entered_at must be before exited_at")

        # Recalculate actual_duration_days
        if history.exited_at is not None:
            delta = history.exited_at - history.entered_at
            history.actual_duration_days = delta.days
        else:
            history.actual_duration_days = None

        # The start of the current (open) phase is also the plant's current_phase_started_at.
        starts_plant = history.exited_at is None and entered_at is not None
        return self._repo.update_phase_history(
            history_key, history, before=before, plant_key=plant_key if starts_plant else None
        )
