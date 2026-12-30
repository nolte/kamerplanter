"""ADR-006 E3 — couple the REQ-047 season state to the REQ-003 growth phase.

Before #565 the two yearly cycles ran decoupled: the (site-wide) season state
switched only the *care* mode (``dormancy_care_activator``) and the overwintering
materialisation, never the biological growth phase — while the growth-phase cycle
restart (REQ-003) was never driven at all. This coupler closes that gap: on the
season transition into ``winter_dormancy`` the affected plants' growth phase is
driven to ``dormancy``, and on ``pre_spring`` the perennial cycle is restarted in
its first growing phase after the rest.

Instance gating (ADR-006 E3) reads the central ``resolve_effective_cycle`` cascade
(Phase 2 / E1): an instance is treated as perennial only when its EFFECTIVE cycle
(instance ``cultivation_cycle_type`` → species ``cultivation_cycle_type`` → botanical
``cycle_type`` → PhaseSequence ``cycle_type``) is perennial. An annual instance at a
perennial site is therefore NOT forced into dormancy/restart — the annual user intent
wins, exactly as E3 requires — while a perennial override on an otherwise-annual
species IS driven through the dormancy/restart cycle.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import structlog

from app.common.datetimes import as_utc
from app.common.enums import CycleType, TransitionTrigger
from app.common.exceptions import NotFoundError, PhaseTransitionError
from app.common.log_privacy import loggable_error
from app.domain.engines.cycle_resolver import resolve_effective_cycle
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.phase_role_map import is_rest_phase

if TYPE_CHECKING:
    from app.domain.interfaces.phase_repository import IPhaseRepository
    from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
    from app.domain.models.plant_instance import PlantInstance
    from app.domain.services.phase_service import PhaseService

logger = structlog.get_logger(__name__)

# The REQ-003 §D8 engine role that marks a rest / no-feed / minimal-water period. The
# #616 fine-typed rest phases (``winter_rest``, ``rest_phase``, ``dry_storage`` …) all map
# to this role via ``phase_role_map`` — see ``PhaseService.find_phase_key_by_role``.
_DORMANCY_ROLE = "dormancy"
# Literal fallback phase name for legacy sequences without a role-typed rest phase.
_DORMANCY_PHASE = "dormancy"
# How far back the end of a rest still belongs to the winter that ``pre_spring`` closes: more than any winter lasts,
# less than the time since the previous spring.
_THIS_WINTER = timedelta(days=183)


class SeasonPhaseCoupler:
    """Drive the growth phase from the season state (perennials only)."""

    def __init__(
        self,
        phase_service: PhaseService,
        lifecycle_repo: IPhaseRepository,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
    ) -> None:
        self._phase_service = phase_service
        self._lifecycle_repo = lifecycle_repo
        self._phase_seq_repo = phase_seq_repo

    # ── Season-driven growth-phase effects ──────────────────────────────

    def enter_dormancy(self, plant: PlantInstance) -> bool:
        """On ``winter_dormancy``: drive an effectively-perennial plant into its rest phase.

        The target rest phase is resolved by engine ROLE (REQ-003 §D8), so the #616
        fine-typed rest phases — ``winter_rest`` / ``rest_phase`` / ``dry_storage`` on
        e.g. a ``cam_succulent_rest`` sequence — are coupled to the site winter signal,
        not only a literal ``dormancy`` phase (issue #677 / audit finding NCT-2). Falls
        back to the literal ``dormancy`` phase for legacy sequences that carry no
        role-typed rest phase.

        Returns ``True`` when the growth phase was moved. A plant that is not
        effectively perennial, has no rest phase (e.g. an evergreen), or is already in
        its rest phase is left untouched (returns ``False``).
        """
        if not self._is_effective_perennial(plant):
            return False
        target = self._phase_service.find_phase_key_by_role(plant.species_key, _DORMANCY_ROLE)
        if target is None:
            # Legacy fallback: a sequence whose rest phase is not role-typed.
            target = self._phase_service.find_phase_key_by_name(plant.species_key, _DORMANCY_PHASE)
        if target is None:
            return False
        return self._transition(plant, target, "season_winter_dormancy")

    def restart_cycle(self, plant: PlantInstance) -> bool:
        """On ``pre_spring``: restart an effectively-perennial plant's cycle.

        Transitions to the first growing phase after the rest (#3446): the species'
        cycle-restart anchor (E4), or the next phase that is no rest where the anchor
        is one. The transition engine records a perennial cycle restart; the cycle
        number goes up unless entering the rest phase already raised it. A plant whose
        rest somebody ended by hand this winter stays where it is. Returns ``True``
        when the restart fired.
        """
        if not self._is_effective_perennial(plant) or self._has_left_this_winters_rest(plant):
            return False
        target = self._phase_service.resolve_cycle_restart_phase_key(plant.species_key)
        if target is None:
            return False
        return self._transition(plant, target, "season_cycle_restart")

    def _has_left_this_winters_rest(self, plant: PlantInstance) -> bool:
        """Whether the plant grows again after a rest that ended this winter (#3446).

        The history carries no season, so the end of the rest dates it: last year's rest ended about a year ago. A
        terminal phase is no growth: a run that goes on to ``senescence`` pulls its resting plants along.
        """
        history = list(self._lifecycle_repo.get_phase_history(plant.key or ""))
        if not history:
            return False
        current = PhaseKeyResolver(self._lifecycle_repo, self._phase_seq_repo).resolve(plant.current_phase_key)
        if current is None or current.is_terminal or is_rest_phase(current.name):
            return False
        rest_key = self._phase_service.find_phase_key_by_role(plant.species_key, _DORMANCY_ROLE)
        winter_began = datetime.now(UTC) - _THIS_WINTER
        return any(
            entry.phase_key == rest_key and (ended := as_utc(entry.exited_at)) is not None and ended >= winter_began
            for entry in history
        )

    # ── Internals ───────────────────────────────────────────────────────

    def _is_effective_perennial(self, plant: PlantInstance) -> bool:
        """E1/E3 gate via the central resolve_effective_cycle cascade — see the module docstring."""
        if not plant.species_key:
            return False
        lifecycle = self._lifecycle_repo.get_lifecycle_by_species(plant.species_key)
        seq = self._phase_seq_repo.get_sequence_by_species(plant.species_key) if self._phase_seq_repo else None
        return resolve_effective_cycle(plant, lifecycle, seq) == CycleType.PERENNIAL

    def _transition(self, plant: PlantInstance, target_phase_key: str, reason: str) -> bool:
        """Best-effort growth-phase transition; a benign engine refusal is swallowed."""
        if not plant.key or not plant.current_phase_key:
            return False
        if plant.current_phase_key == target_phase_key:
            return False  # idempotent — already in the target phase
        try:
            # force=True: the season signal is authoritative for perennials, so it may
            # jump forward into dormancy or backward on a restart regardless of an
            # explicit transition rule; the restart is still recorded as a cycle restart.
            self._phase_service.transition_phase(
                plant.key,
                target_phase_key,
                reason=reason,
                tenant_key=plant.tenant_key,
                force=True,
                trigger=TransitionTrigger.AUTO,
            )
            logger.info("season_phase_coupled", plant_key=plant.key, to_phase=target_phase_key, reason=reason)
            return True
        except (PhaseTransitionError, NotFoundError) as exc:
            # e.g. "Already in phase" on a same-order target, or a plant deleted meanwhile — season coupling is
            # best-effort and must never abort the site evaluation.
            logger.info("season_phase_couple_skipped", plant_key=plant.key, reason=reason, detail=loggable_error(exc))
            return False
