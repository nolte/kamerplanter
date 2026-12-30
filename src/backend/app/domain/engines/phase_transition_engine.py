from datetime import UTC, date, datetime
from typing import NamedTuple

from app.common.datetimes import as_utc
from app.common.enums import CycleType, TerminationCause, TerminationType
from app.common.exceptions import PhaseTransitionError
from app.domain.engines.cycle_resolver import resolve_effective_cycle
from app.domain.engines.phase_key_resolver import PhaseKeyResolver, ResolvedPhase
from app.domain.engines.phase_role_map import closing_rest_name, growing_restart_order, is_rest_phase
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.failure_cause import BOLTING_PHASE_NAME, FailureRecord
from app.domain.models.phase import ClosedPhaseEntry, MovedPlant, PhaseHistory
from app.domain.models.phase_sequence import PhaseSequence, linear_path
from app.domain.models.plant_instance import END_FIELDS, PlantInstance


class _SeasonCycle(NamedTuple):
    """Where a perennial cycle restarts, and the ``(sequence_order, name)`` pairs of its linear path."""

    anchor: int
    phases: list[tuple[int, str]]
    #: The phases that end the path, by name.
    terminal: frozenset[str]

    def winds_down(self, name: str) -> bool:
        """Whether a phase only ends the cycle (``senescence``): terminal, no rest and not where growth restarts."""
        restart = growing_restart_order(self.phases, self.anchor)
        return name in self.terminal and not is_rest_phase(name) and (restart, name) not in self.phases


class PhaseTransitionEngine:
    """Manages plant phase transitions with validation.

    Phase keys are resolved through :class:`PhaseKeyResolver` across both the
    PhaseSequenceEntry and legacy GrowthPhase key-spaces (#579): before this the
    engine looked keys up only in ``growth_phases``, so every transition of a
    PhaseSequence-driven species failed with ``Target phase '…' not found``.
    """

    def __init__(
        self,
        phase_repo: IPhaseRepository,
        plant_repo: IPlantInstanceRepository,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
    ) -> None:
        self._phase_repo = phase_repo
        self._plant_repo = plant_repo
        self._phase_seq_repo = phase_seq_repo
        self._resolver = PhaseKeyResolver(phase_repo, phase_seq_repo)

    def _is_perennial_cycle_restart(
        self,
        plant: PlantInstance,
        current_phase_key: str,
        target_sequence_order: int,
    ) -> bool:
        """Check if transition is a valid perennial cycle restart.

        A cycle restart is allowed for an effectively perennial plant that goes

        * from a terminal phase to the configured cycle-restart entry, or
        * from a terminal or a rest phase to the first growing phase from that entry on
          (#3446) — the same phase, unless the restart entry is itself a rest phase.

        Whether a change also begins a new cycle *number* is decided by
        :meth:`_begins_cycle`.
        """
        current_phase = self._resolver.resolve(current_phase_key)
        cycle = self._season_cycle(plant, current_phase)
        if current_phase is None or cycle is None:
            return False
        if current_phase.is_terminal and target_sequence_order == cycle.anchor:
            return True
        return target_sequence_order == growing_restart_order(cycle.phases, cycle.anchor)

    def _begins_cycle(self, plant: PlantInstance, target: ResolvedPhase, history: list[PhaseHistory]) -> bool:
        """Whether the change into ``target`` raises the cycle number (REQ-047 §3.5.1, #3446).

        Out of a rest phase, any growing phase begins the new cycle, provided the current one has grown and then
        reached the rest that closes it: not after ``senescence -> dormancy``, which raised the number already, not
        for a new plant that started at rest, and not for a second rest inside the cycle. Going on to the phase that
        ends the path (a run that pulls a resting plant into ``senescence``) is no growth. Out of any other phase it is
        the restart itself, unless the cycle has only rested so far. Read from the history on every change, so an
        undone entry leaves no trace in the number.
        """
        current = self._resolver.resolve(plant.current_phase_key)
        cycle = self._season_cycle(plant, current)
        if current is None or cycle is None:
            return False
        closing = closing_rest_name(cycle.phases, cycle.anchor)
        latest = max((h.cycle_number for h in history), default=1)
        names = [h.phase_name or self._resolver.resolve_name(h.phase_key) for h in history if h.cycle_number == latest]
        # A plant without history, or whose cycle opens with its last phase, has grown before.
        grown = not names or cycle.winds_down(names[0])
        closed = False
        for name in names:
            if is_rest_phase(name):
                closed = closed or (grown and name == closing)
            elif not cycle.winds_down(name):
                grown = True
        if not is_rest_phase(current.name) or is_rest_phase(target.name):
            return grown and self._is_perennial_cycle_restart(plant, current.key, target.sequence_order)
        return not cycle.winds_down(target.name) and (closed or (grown and current.name == closing))

    def _season_cycle(self, plant: PlantInstance, current_phase: ResolvedPhase | None) -> _SeasonCycle | None:
        """The cycle a perennial plant can restart from ``current_phase``; ``None`` where it cannot.

        Only a terminal or a rest phase can be left into a new cycle. The annual-vs-perennial gate runs through the
        single :func:`resolve_effective_cycle` cascade (ADR-006 E1) — the same one used by
        the auto-transition restart gate (``app/tasks/phase_transitions.py``) and the
        REQ-047 season coupler — instead of the raw botanical ``cycle_type``. That
        makes the engine honour BOTH the per-instance ``cultivation_cycle_type``
        override AND the species-level ``cultivation_cycle_type`` (a botanically
        perennial species grown as an annual, e.g. the tomato cohort after #735, must
        not restart even if it later gains a repeating sequence or a
        ``cycle_restart`` anchor). ``resolve_effective_cycle`` already consults the
        instance tier first, so the override precedence is applied exactly once.

        Resolves the current phase across both key-spaces (#579): a PhaseSequence
        entry carries its owning sequence directly (``sequence_key``); a legacy
        GrowthPhase reaches its sequence via ``lifecycle_key -> species_key ->
        PhaseSequence`` and finally falls back to the LifecycleConfig itself.
        """
        if current_phase is None or not (current_phase.is_terminal or is_rest_phase(current_phase.name)):
            return None

        # PhaseSequence-driven phase: the entry owns its sequence directly, so the
        # restart decision reads the sequence's cycle metadata without a detour
        # through LifecycleConfig (#579). The species LifecycleConfig is still resolved
        # so the effective-cycle gate can see a species-level ``cultivation_cycle_type``
        # (a botanically perennial species grown annually); ``None`` for a pure Weg-B
        # species without a LifecycleConfig, where the sequence's cycle_type governs.
        if current_phase.source == "phase_sequence" and self._phase_seq_repo and current_phase.sequence_key:
            seq = self._phase_seq_repo.get_sequence_by_key(current_phase.sequence_key)
            if seq:
                lifecycle = self._phase_repo.get_lifecycle_by_species(plant.species_key) if plant.species_key else None
                if resolve_effective_cycle(plant, lifecycle, seq) != CycleType.PERENNIAL:
                    return None
                return self._cycle_of(seq)

        # Legacy GrowthPhase: try PhaseSequence via lifecycle_key -> species_key.
        if self._phase_seq_repo and current_phase.lifecycle_key:
            lifecycle = self._phase_repo.get_lifecycle_by_key(current_phase.lifecycle_key)
            if lifecycle and lifecycle.species_key:
                seq = self._phase_seq_repo.get_sequence_by_species(lifecycle.species_key)
                if seq:
                    if resolve_effective_cycle(plant, lifecycle, seq) != CycleType.PERENNIAL:
                        return None
                    return self._cycle_of(seq)

        # Fallback to LifecycleConfig.
        lifecycle = self._phase_repo.get_lifecycle_by_key(current_phase.lifecycle_key or "")
        if lifecycle is None:
            return None

        if resolve_effective_cycle(plant, lifecycle, None) != CycleType.PERENNIAL:
            return None

        if lifecycle.cycle_restart_phase_order is None:
            return None

        phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key or "")
        return _SeasonCycle(
            lifecycle.cycle_restart_phase_order,
            [(p.sequence_order, p.name) for p in phases],
            frozenset(p.name for p in phases if p.is_terminal),
        )

    def _cycle_of(self, sequence: PhaseSequence) -> _SeasonCycle | None:
        if self._phase_seq_repo is None or sequence.cycle_restart_entry_order is None:
            return None
        phases: list[tuple[int, str]] = []
        terminal: set[str] = set()
        for entry in linear_path(self._phase_seq_repo.get_entries_for_sequence(sequence.key or "")):
            definition = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
            name = definition.name if definition else ""
            phases.append((entry.sequence_order, name))
            if entry.is_terminal:
                terminal.add(name)
        return _SeasonCycle(sequence.cycle_restart_entry_order, phases, frozenset(terminal))

    def _is_reversion(self, current_phase_key: str | None, target_phase_key: str) -> bool:
        """E3: a controlled backward transition explicitly allowed by a transition
        rule with ``is_reversion=True`` (e.g. re-vegging, mother-plant upkeep) — no
        cycle-restart semantics."""
        if not current_phase_key:
            return False
        rules = self._phase_repo.get_transition_rules(current_phase_key)
        return any(r.to_phase_key == target_phase_key and r.is_reversion for r in rules)

    def _is_premature(self, plant: PlantInstance, target: ResolvedPhase) -> bool:
        """E6: whether the change into ``target`` is premature bolting.

        Decided on sequence entries, from the species' own declaration: ``target`` is the off-path ``bolting`` entry
        of the species' bound sequence, and the plant stands on an entry of that same sequence whose phase the species
        names in ``premature_bolting_from_phases``. Everything else - a species without a declaration, an unnamed
        phase, a phase of the legacy growth-phase key-space - is accepted by :meth:`validate_transition` as before and
        only not marked, so a planned bolting stays distinguishable in history and analytics.
        """
        if self._phase_seq_repo is None or not plant.species_key:
            return False
        if target.name != BOLTING_PHASE_NAME or not target.is_off_path:
            return False
        current = self._resolver.resolve(plant.current_phase_key)
        sequence = self._phase_seq_repo.get_sequence_by_species(plant.species_key)
        if current is None or sequence is None or not current.sequence_key:
            return False
        if not current.sequence_key == target.sequence_key == sequence.key:
            return False
        declared = self._phase_seq_repo.get_premature_bolting_phases(plant.species_key, tenant_key=plant.tenant_key)
        return current.name in declared

    def validate_transition(self, plant_key: str, target_phase_key: str, *, force: bool = False) -> list[str]:
        """Validate if transition is allowed. Returns list of warnings (empty = OK)."""
        warnings: list[str] = []
        plant = self._plant_repo.get_by_key(plant_key)
        if plant is None:
            raise PhaseTransitionError(f"Plant '{plant_key}' not found")

        target_phase = self._resolver.resolve(target_phase_key)
        if target_phase is None:
            raise PhaseTransitionError(f"Target phase '{target_phase_key}' not found")

        # If current_phase_key is not set (legacy plants), allow any transition
        current_phase = None
        if plant.current_phase_key:
            current_phase = self._resolver.resolve(plant.current_phase_key)

        if current_phase is not None:
            if target_phase.sequence_order < current_phase.sequence_order:
                # Allow perennial cycle restarts without force
                if self._is_perennial_cycle_restart(
                    plant,
                    plant.current_phase_key or "",
                    target_phase.sequence_order,
                ):
                    warnings.append(f"Perennial cycle restart: {current_phase.name} → {target_phase.name}")
                elif self._is_reversion(plant.current_phase_key, target_phase_key):
                    warnings.append(f"Controlled reversion: {current_phase.name} → {target_phase.name}")
                elif force:
                    warnings.append(f"Forced backward transition: {current_phase.name} → {target_phase.name}")
                else:
                    raise PhaseTransitionError(
                        f"Backward transition not allowed: {current_phase.name} (order {current_phase.sequence_order}) "
                        f"→ {target_phase.name} (order {target_phase.sequence_order})"
                    )

            if target_phase.sequence_order == current_phase.sequence_order:
                raise PhaseTransitionError(f"Already in phase '{current_phase.name}'")

            # Check transition rules
            rules = self._phase_repo.get_transition_rules(current_phase.key or "")
            valid_targets = [r.to_phase_key for r in rules]
            if valid_targets and target_phase_key not in valid_targets:
                warnings.append(f"No explicit transition rule from '{current_phase.name}' to '{target_phase.name}'")

        return warnings

    def execute_transition(
        self,
        plant_key: str,
        target_phase_key: str,
        reason: str = "manual",
        *,
        force: bool = False,
    ) -> PlantInstance:
        """Execute a phase transition."""

        self.validate_transition(plant_key, target_phase_key, force=force)

        plant = self._plant_repo.get_by_key(plant_key)
        if plant is None:
            raise PhaseTransitionError(f"Plant '{plant_key}' not found")

        target_phase = self._resolver.resolve(target_phase_key)
        if target_phase is None:
            raise PhaseTransitionError(f"Target phase '{target_phase_key}' not found")

        moved, _closed, _opened = self._enter(plant, target_phase, reason, at=datetime.now(UTC))
        return moved

    def move_with_run(self, plant: PlantInstance, target_phase_key: str, *, reason: str, at: datetime) -> MovedPlant:
        """Move a member plant to the phase its planting run enters at ``at`` (REQ-013 §1.1); what that changed.

        The caller chooses the phase from the sequence of the plant's own species and leaves out a plant that bolted
        or already stands further along: only the caller knows the position in that sequence, so it is not checked here.
        """
        target_phase = self._resolver.resolve(target_phase_key)
        if target_phase is None:
            raise PhaseTransitionError(f"Target phase '{target_phase_key}' not found")
        record = MovedPlant(
            plant_key=plant.key or "",
            history_key="",
            previous_phase_key=plant.current_phase_key,
            previous_phase_started_at=plant.current_phase_started_at,
            previous_reversion_count=plant.reversion_count,
        )
        _moved, closed, opened = self._enter(plant, target_phase, reason, at=at)
        return record.model_copy(
            update={
                "history_key": opened.key or "",
                "closed_entries": [
                    ClosedPhaseEntry(history_key=entry.key or "", transition_reason=entry.transition_reason)
                    for entry in closed
                ],
            }
        )

    def is_cycle_restart(self, plant: PlantInstance, target_phase_key: str) -> bool:
        """Whether the plant would begin its next season with the phase, the one change that may lead back (REQ-003)."""
        target_phase = self._resolver.resolve(target_phase_key)
        if target_phase is None or not plant.current_phase_key:
            return False
        return self._is_perennial_cycle_restart(plant, plant.current_phase_key, target_phase.sequence_order)

    def _enter(
        self, plant: PlantInstance, target_phase: ResolvedPhase, reason: str, *, at: datetime
    ) -> tuple[PlantInstance, list[PhaseHistory], PhaseHistory]:
        """Close the plant's open history entries, open one for ``target_phase`` and store the plant.

        Returns the stored plant, the entries as they were before they were closed, and the new entry.

        The new entry begins at ``at``, or where a closed entry ends that began after it (a corrected start date).
        """
        plant_key = plant.key or ""
        target_phase_key = target_phase.key

        # Determine cycle_number for the new phase history entry
        history = self._phase_repo.get_phase_history(plant_key)
        current_cycle_number = max((h.cycle_number for h in history), default=1)

        begins_cycle = self._begins_cycle(plant, target_phase, history)
        new_cycle_number = current_cycle_number + 1 if begins_cycle else current_cycle_number

        # Close current phase history
        entered_at = at
        closed = [h for h in history if h.exited_at is None]
        for h in history:
            if h.exited_at is None:
                exited_at = max(at, as_utc(h.entered_at) or at)
                entered_at = max(entered_at, exited_at)
                duration = None
                if plant.current_phase_started_at:
                    delta = exited_at - plant.current_phase_started_at
                    duration = delta.days
                # ``model_copy`` and not a re-listed ``PhaseHistory(...)``: the
                # re-listing carried ten of the model's twelve fields and had already
                # drifted — ``performance_score`` was absent from it. That was harmless
                # only while ``phase_histories`` merged every ``None`` away; the repository
                # writes what differs from ``before`` (#3440), so an unmentioned field
                # would be *erased* rather than silently preserved.
                updated = h.model_copy(
                    update={
                        "exited_at": exited_at,
                        "actual_duration_days": duration,
                        "transition_reason": reason,
                    }
                )
                self._phase_repo.update_phase_history(h.key or "", updated, before=h)

        # Create new history entry — flag a stress-induced premature transition (E6)
        # so it is distinguishable from a planned bolting in the history/analytics.
        new_history = PhaseHistory(
            plant_instance_key=plant_key,
            phase_key=target_phase_key,
            phase_name=target_phase.name,
            entered_at=entered_at,
            transition_reason=reason,
            cycle_number=new_cycle_number,
            is_premature=self._is_premature(plant, target_phase),
        )
        opened = self._phase_repo.create_phase_history(new_history)

        # Count controlled reversions (E3) — re-vegging etc.
        if self._is_reversion(plant.current_phase_key, target_phase_key):
            plant.reversion_count += 1

        # Update plant
        plant.current_phase_key = target_phase_key
        plant.current_phase_started_at = entered_at
        return self._plant_repo.write_phase(plant_key, plant), closed, opened

    def terminate(
        self,
        plant_key: str,
        termination_type: TerminationType,
        *,
        termination_cause: TerminationCause | None = None,
        failure: FailureRecord | None = None,
        on_date: date | None = None,
    ) -> PlantInstance:
        """E5: end a plant's lifecycle, distinguishing planned end from unplanned loss.

        ``died`` (unplanned) freezes the current growth phase — the open phase-history
        entry is closed at the time of death and NO transition to ``senescence`` happens,
        so failure analytics can attribute the loss to the phase it occurred in.
        ``harvested``/``senesced`` are the planned ends; ``cancelled`` is a user abort.
        ``termination_cause`` and the cause-class fields of ``failure`` (REQ-003 E5 v2.23, #2888) are only
        meaningful for ``died``; ``failure`` is stored as given — the caller resolved and checked it.
        """
        plant = self._plant_repo.get_by_key(plant_key)
        if plant is None:
            raise PhaseTransitionError(f"Plant '{plant_key}' not found")
        if termination_cause is not None and termination_type != TerminationType.DIED:
            raise PhaseTransitionError("termination_cause is only valid for termination_type='died'")
        record = failure or FailureRecord()
        if record != FailureRecord() and termination_type != TerminationType.DIED:
            raise PhaseTransitionError("failure_cause_class is only valid for termination_type='died'")

        now = datetime.now(UTC)
        # Freeze the current phase: close the open phase-history entry, no new transition.
        for h in self._phase_repo.get_phase_history(plant_key):
            if h.exited_at is None:
                duration = None
                if plant.current_phase_started_at:
                    duration = (now - plant.current_phase_started_at).days
                # Same reason as in ``transition`` above: derive from the stored entry
                # so no field can be dropped by a list that fell behind the model.
                self._phase_repo.update_phase_history(
                    h.key or "",
                    h.model_copy(
                        update={
                            "exited_at": now,
                            "actual_duration_days": duration,
                            "transition_reason": termination_type.value,
                        }
                    ),
                    before=h,
                )

        plant.termination_type = termination_type
        plant.termination_cause = termination_cause
        plant.failure_cause_class = record.failure_cause_class
        plant.failure_pathogen = record.failure_pathogen
        plant.failure_pathogen_confirmed = record.failure_pathogen_confirmed
        plant.failure_pathogen_source = record.failure_pathogen_source
        plant.removed_on = on_date or now.date()
        return self._plant_repo.write_fields(plant_key, plant, END_FIELDS)
