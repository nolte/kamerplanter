from collections.abc import Callable, Collection, Sequence
from contextlib import suppress
from copy import copy
from datetime import UTC, date, datetime, timedelta
from statistics import median_low
from typing import Any, NamedTuple

import structlog

from app.common.datetimes import as_utc, ensure_aware_utc, today_utc
from app.common.enums import (
    ApplicationMethod,
    PlanRole,
    PlantingRunStatus,
    PlantingRunType,
    ReminderType,
    TaskStatus,
    TenantRole,
    TransitionTrigger,
)
from app.common.exceptions import (
    DuplicateError,
    ForbiddenError,
    InvalidRunStateError,
    NotFoundError,
    PlanError,
    PlanValidationError,
    ValidationError,
    WriteConflictError,
)
from app.common.source_changes import source_change_batch
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document
from app.common.types import PlantID, PlantingRunKey
from app.domain.calculators.container_volume_calculator import check_container_volume
from app.domain.calculators.planting_layout_calculator import check_disjoint_row_assignments
from app.domain.engines.care_reminder_engine import silenced_reminder_types
from app.domain.engines.companion_planting_engine import CompanionPlantingEngine
from app.domain.engines.crop_rotation_validator import CropRotationValidator
from app.domain.engines.leading_phase import leading_phase
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.engines.phase_entry_overrides import entries_of_species
from app.domain.engines.phase_key_resolver import PhaseKeyResolver, ResolvedPhase
from app.domain.engines.phase_role_map import thinned_start_index
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.engines.planting_run_engine import PlantingRunEngine
from app.domain.engines.slot_reservation_engine import LIVE_RUN_STATUSES
from app.domain.engines.watering_schedule_engine import (
    AppliedWatering,
    RunRest,
    WateringScheduleEngine,
    applied_watering,
)
from app.domain.engines.watering_task_purity import channels_of_another_kind
from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_reservation_repository import IPlantingReservationRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.interfaces.watering_repository import IWateringRepository
from app.domain.models.care_reminder import CareProfile
from app.domain.models.failure_cause import BOLTING_PHASE_NAME
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.models.phase import ClosedPhaseEntry, MovedPlant, PhaseHistory, RunTransitionRecord, StartedTask
from app.domain.models.phase_sequence import linear_path
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_reservation import (
    QUICK_PLANTING_MAX_QUANTITY,
    ContainerVolumeWarning,
    MixedRunDraft,
    MixedRunSlot,
    MixedRunsWrite,
    MixedRunWrite,
    QuickPlantedPlant,
    QuickPlantingInput,
    QuickPlantingResult,
    QuickPlantWrite,
)
from app.domain.models.planting_run import (
    SOURCE_FIELD_MODE,
    PlantDraft,
    PlantingRun,
    PlantingRunEntry,
    RunPhaseCounts,
)
from app.domain.models.site import Location, Slot
from app.domain.models.task import Task
from app.domain.services.location_ownership import resolve_owned_location, resolve_owned_slot
from app.domain.services.phase_change_follower import PhaseChangeFollowerFactory, follow_phase_changes
from app.domain.services.phase_service import notify_phase_change
from app.domain.services.plant_hemisphere import hemisphere_of_placement
from app.domain.services.planting_reservation_service import FreePlacement, PlantingReservationService, PreparedLayout
from app.domain.services.run_plants import own_plant
from app.domain.services.run_watering_history import (
    last_recorded_watering,
    last_settled_task_date,
    last_watering,
    plan_task_prefix,
)
from app.domain.services.slot_occupancy import plants_standing_on

logger = structlog.get_logger()

#: ``transition_reason`` of the history entries a plant gets when its run changes phase (REQ-013 §4.3).
RUN_TRANSITION_REASON = "run_transition"
#: Why a member plant did not move with its run (REQ-013 §4.3, ``skipped[].reason``).
SKIPPED_BOLTED = "bolted"
SKIPPED_NO_SUCH_PHASE = "phase_not_in_sequence"
SKIPPED_AHEAD = "ahead_of_run"

#: Which fields of a run a change wrote, and the history entry that begins with it.
type RunChange = tuple[Collection[str], PhaseHistory | None]
_RUN_POSITION = ("current_phase_key", "current_phase_started_at")
_RUN_CHANGE_ATTEMPTS = 3


class _PlannedWatering(NamedTuple):
    """A run's plan and what it waters today."""

    plan: NutrientPlan
    plan_key: str
    entries: Sequence[NutrientPlanPhaseEntry]
    applied: AppliedWatering | None
    rest: RunRest


#: The winter care that silences the most: a phase it leaves watered is watered for every plant.
_NO_WATER_IN_WINTER = CareProfile(dormancy_care_mode=True, dormancy_watering="none")


class PlantingRunService:
    def __init__(
        self,
        run_repo: IPlantingRunRepository,
        plant_repo: IPlantInstanceRepository,
        engine: PlantingRunEngine,
        watering_schedule_engine: WateringScheduleEngine | None = None,
        nutrient_plan_repo: INutrientPlanRepository | None = None,
        watering_repo: IWateringRepository | None = None,
        phase_repo: IPhaseRepository | None = None,
        site_repo: ISiteRepository | None = None,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
        care_profile_bootstrap: Callable[[Any], None] | None = None,
        rotation_validator: CropRotationValidator | None = None,
        companion_engine: CompanionPlantingEngine | None = None,
        substrate_batch_resolver: Callable[..., Any] | None = None,
        species_resolver: Callable[..., Any] | None = None,
        reservations: PlantingReservationService | None = None,
        reservation_repo: IPlantingReservationRepository | None = None,
        plant_phase_callbacks: Callable[[], Sequence[Callable[..., Any]]] | None = None,
        task_repo: ITaskRepository | None = None,
        care_repo: ICareReminderRepository | None = None,
        phase_change_follower: PhaseChangeFollowerFactory | None = None,
    ) -> None:
        # Moves a plant's open watering reminder to the interval of the phase it entered with the run (F-8).
        self._phase_change_follower = phase_change_follower
        self._repo = run_repo
        # The winter care of a plant, which decides with its phase whether a plan waters it (#3450).
        self._care_repo = care_repo
        # Reads which waiting tasks a run transition started, for its record (§4.3b).
        self._task_repo = task_repo
        # The callbacks ``PhaseService`` runs after a plant changed phase, for the plants a run moves. A factory: they
        # are built only when a run changes phase.
        self._plant_phase_callbacks = plant_phase_callbacks
        # REQ-053 WP 3.2 — slot reservation (layout at create, planned slots at create-plants, quick planting).
        # Optional so a solitary run test can omit them; unwired, the service behaves as before WP 3.2.
        self._reservations = reservations
        self._reservation_repo = reservation_repo
        # ``SubstrateService.get_batch``-shaped: ``resolver(key, tenant_key=...)``
        # answers the batch or raises 404 for one that is not the tenant's (#1868).
        self._substrate_batch_resolver = substrate_batch_resolver
        # ``SpeciesService.get_species``-shaped: ``resolver(key, tenant_key=...)``
        # answers a species the tenant may read — global, own, granted — or 404
        # (#1871 B11). Without it an entry is refused.
        self._species_resolver = species_resolver
        self._plant_repo = plant_repo
        self._engine = engine
        self._schedule_engine = watering_schedule_engine or WateringScheduleEngine()
        self._nutrient_plan_repo = nutrient_plan_repo
        self._watering_repo = watering_repo
        self._phase_repo = phase_repo
        self._site_repo = site_repo
        self._phase_seq_repo = phase_seq_repo
        self._care_profile_bootstrap = care_profile_bootstrap
        # REQ-028/REQ-013 — the batch-creation path runs the same rotation +
        # companion checks as the single-plant path (PlantInstanceService).
        # Optional so solitary run tests can omit them; when unwired the checks
        # are skipped exactly as ``skip_validation`` does on a single plant.
        self._rotation = rotation_validator
        self._companion = companion_engine

    def _resolve_phase(self, phase_key: str | None) -> ResolvedPhase | None:
        """A phase key of either key-space (sequence entry, growth phase); ``None`` when unknown or unwired."""
        if self._phase_repo is None:
            return None
        return PhaseKeyResolver(self._phase_repo, self._phase_seq_repo).resolve(phase_key)

    def _require_phase_of_the_run(
        self, run_key: PlantingRunKey, target_phase_key: str, *, tenant_key: str
    ) -> ResolvedPhase | None:
        """The phase, or 422 ``PHASE_NOT_IN_SEQUENCE`` if a run cannot enter it; ``None`` without a phase repository."""
        if self._phase_repo is None:
            return None
        target = self._resolve_phase(target_phase_key)
        if target is None:
            reason = "The phase does not exist."
        elif target.is_off_path:
            # Premature bolting is a change of the single plant (REQ-003 E6), never of the whole run.
            reason = "Only a single plant can be moved to a phase off the linear path."
        elif not self._belongs_to_a_species_of_the_run(run_key, target, tenant_key=tenant_key):
            reason = "The phase belongs to another species."
        else:
            return target
        raise ValidationError(
            f"Phase '{target_phase_key}' is no phase of this planting run.",
            details=[{"field": "target_phase_key", "reason": reason, "code": "PHASE_NOT_IN_SEQUENCE"}],
        )

    def _belongs_to_a_species_of_the_run(
        self, run_key: PlantingRunKey, phase: ResolvedPhase, *, tenant_key: str
    ) -> bool:
        """Whether a species of the run's entries or plants has the phase.

        A species' phase sequence is authoritative, its lifecycle the fallback - the order of
        :meth:`_resolve_initial_phase`. A species with neither cannot be checked against and lets the phase pass, as
        does a run without species.
        """
        species_keys = {entry.species_key for entry in self._repo.get_entries(run_key)}
        species_keys |= {plant.get("species_key") or "" for plant in self._repo.get_run_plants(run_key)}
        species_keys.discard("")
        # A legacy entry may name a species the tenant cannot read (v0067); its phases are not followed.
        species_keys = {key for key in species_keys if self._species_is_readable(key, tenant_key)}
        for species_key in species_keys:
            sequence = self._phase_seq_repo.get_sequence_by_species(species_key) if self._phase_seq_repo else None
            if self._phase_seq_repo and sequence and self._phase_seq_repo.get_entries_for_sequence(sequence.key or ""):
                if phase.sequence_key == sequence.key:
                    return True
                continue
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key) if self._phase_repo else None
            if lifecycle is None or phase.lifecycle_key == lifecycle.key:
                return True
        return not species_keys

    def _resolve_initial_phase(self, species_key: str) -> tuple[str, str]:
        """Resolve (phase_key, phase_name) for initial phase assignment.

        Tries PhaseSequence first, falls back to LifecycleConfig.
        Returns ("", "") if no phase data found.
        """
        # Try PhaseSequence first
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                entries = linear_path(self._phase_seq_repo.get_entries_for_sequence(seq.key or ""))
                if entries:
                    first = entries[0]
                    defn = self._phase_seq_repo.get_definition_by_key(first.phase_definition_key)
                    name = defn.name if defn else ""
                    return first.key or "", name

        # Fallback to LifecycleConfig
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key)
                if growth_phases:
                    first = min(growth_phases, key=lambda gp: gp.sequence_order)
                    return first.key or "", first.name

        return "", ""

    def thinning_phase_of(self, species_key: str) -> tuple[str, str]:
        """``(phase_key, phase_name)`` a thinned seedling of the species starts in; ``("", "")`` without phase data.

        Same sources as :meth:`_resolve_initial_phase` (phase sequence first, lifecycle second), but not the first
        phase: thinning follows emergence, so :func:`~app.domain.engines.phase_role_map.thinned_start_index` picks
        the seedling phase (W-015)."""
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                entries = linear_path(self._phase_seq_repo.get_entries_for_sequence(seq.key or ""))
                if entries:
                    definitions = [self._phase_seq_repo.get_definition_by_key(e.phase_definition_key) for e in entries]
                    names = [d.name if d else "" for d in definitions]
                    index = thinned_start_index(names) or 0
                    return entries[index].key or "", names[index]
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                phases = sorted(
                    self._phase_repo.get_phases_by_lifecycle(lifecycle.key or ""), key=lambda gp: gp.sequence_order
                )
                if phases:
                    index = thinned_start_index([gp.name for gp in phases]) or 0
                    return phases[index].key or "", phases[index].name
        return "", ""

    def care_profile_bootstrap(self, plants: list[PlantInstance]) -> None:
        """REQ-022 — the care profile of each stored plant, best-effort per plant as :meth:`create_plants` does.

        For a caller that stores plants of a run itself (thinning, W-015); ``plants`` carry their stored keys."""
        if self._care_profile_bootstrap is None:
            return
        for plant in plants:
            try:
                self._care_profile_bootstrap(plant)
            except Exception:  # noqa: BLE001
                logger.error("care_profile_bootstrap_failed", plant_key=plant.key, exc_info=True)

    # ── Run CRUD ──────────────────────────────────────────────────────

    def list_runs(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        tenant_key: str = "",
    ) -> tuple[list[PlantingRun], int]:
        return self._repo.get_all(offset, limit, filters, tenant_key=tenant_key)

    def list_runs_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[PlantingRun]:
        """One page of the tenant's runs without the count query (MT-035, #2131).

        ``tenant_key`` is required here: an empty value is refused by the
        repository's tenant-scope guard instead of widening the page.
        """
        return self._repo.get_runs_window(offset, limit, filters, tenant_key=tenant_key)

    def get_run(self, key: PlantingRunKey, tenant_key: str = "") -> PlantingRun:
        return self._owned_run(key, tenant_key=tenant_key) if tenant_key else self._repo.get_or_raise(key)

    def _owned_run(self, key: PlantingRunKey, *, tenant_key: str) -> PlantingRun:
        """The run ``key`` of ``tenant_key``, or 404 — the load every write starts with (#2107).

        The write methods used to reload the run with :meth:`get_run` and **no**
        tenant, relying on the router having called ``get_run(key, tenant_key=…)``
        first (check-then-act, the #948 sibling-drift class). The predicate now
        lives here, unconditionally: :func:`verify_tenant_ownership` answers a
        foreign run and an empty caller tenant alike with ``NotFoundError``.
        """
        return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "PlantingRun")

    def create_run(
        self,
        run: PlantingRun,
        entries: list[PlantingRunEntry] | None = None,
        *,
        tenant_key: str,
    ) -> PlantingRun:
        """Create a run owned by ``tenant_key`` (#2107).

        The run is stamped with the tenant here rather than trusted from the
        caller, and a ``clone_from_run_key`` template must be the tenant's own.
        An empty tenant is refused: every reference check below skips a run
        without one, so creating such a run would store unchecked references.
        """
        entries, location, prepared = self._checked_new_run(run, entries, tenant_key=tenant_key)
        created = self._repo.create(run)
        stored_entries: list[PlantingRunEntry] = []
        if entries and created.key:
            for entry in entries:
                entry.run_key = created.key
                stored_entries.append(self._repo.create_entry(entry))
        if prepared is not None and location is not None and created.key:
            try:
                assert self._reservations is not None  # noqa: S101 — set by _prepare_layout's condition
                self._reservations.place_layout(location, created, stored_entries, prepared, tenant_key=tenant_key)
            except Exception:
                # The run and its entries are already stored; the slots are the all-or-nothing part. Take the run
                # back so a failed layout does not leave a planned run without its positions.
                self._repo.delete(created.key)
                raise
        return created

    def preview_run(
        self,
        run: PlantingRun,
        entries: list[PlantingRunEntry] | None = None,
        *,
        tenant_key: str,
    ) -> tuple[PlantingRun, list[PlantingRunEntry], int]:
        """What :meth:`create_run` would store, with every one of its checks and nothing written (#2775).

        Returns the run as it would be stored (tenant, status, ``planned_quantity`` and the reservation
        window filled in), its entries, and the number of layout slots the bed would gain. A refusal is the
        one ``create_run`` would raise, so a dry run and a real call cannot disagree on validity.
        """
        checked, _location, prepared = self._checked_new_run(run, entries, tenant_key=tenant_key)
        return run, checked or [], len(prepared.slots) if prepared is not None else 0

    def _checked_new_run(
        self,
        run: PlantingRun,
        entries: list[PlantingRunEntry] | None,
        *,
        tenant_key: str,
    ) -> tuple[list[PlantingRunEntry] | None, Location | None, PreparedLayout | None]:
        """Stamp and check a new run and its entries for :meth:`create_run`; reads only, nothing is written.

        Returns the entries (a clone template may supply them) and, for a run laid out on a bed with
        geometry, the bed and its prepared slots. A refusal therefore leaves nothing behind.
        """
        if not tenant_key:
            raise ValueError("create_run is tenant-scoped and requires a non-empty tenant_key (#2107).")
        run.tenant_key = tenant_key
        run.status = PlantingRunStatus.PLANNED
        if run.clone_from_run_key:
            entries = self._apply_clone_config(run, entries)
        # After the clone config, not before it. `_apply_clone_config` verifies the
        # *template's* tenant and then copies `template.location_key` onto this run
        # (`:138`) — and that stored key is not verified by anything, because rows
        # written before #1372 were deliberately not migrated. Checking first left
        # the clone path resolving a key nobody had looked at: clone a legacy run of
        # your own tenant that points at a foreign location, and the new run
        # inherits it. Here the check sees whichever key the run ends up with.
        self._require_owned_location(run)
        # After the clone config for the same reason as the location: the check
        # sees whichever key the run ends up with, inherited or supplied (#1868).
        self._require_owned_substrate_batch(run)
        self._require_owned_source_plant(run)
        self._require_readable_nutrient_plan(run)
        # Entries carry the run's tenant so their owned references (a
        # ``cultivar_key``) are checked — and checked before the run is stored,
        # so a foreign reference refuses the whole create rather than leaving a
        # run with a partial set of entries behind (#1871 B12, #1874 review).
        for entry in entries or []:
            entry.tenant_key = run.tenant_key
            self._require_readable_species(entry.species_key, run.tenant_key)
            self._repo.verify_entry_references(entry)
        self._require_green_manure_species(run, entries or [])
        total_qty = 0
        if entries:
            self._check_run_type(run.run_type, entries, run.source_plant_key)
            total_qty = sum(e.quantity for e in entries)
        run.planned_quantity = total_qty
        # The reservation window starts with the run (GP-FR-065: ``planned_from`` = ``planned_start_date``).
        if run.planned_from is None:
            run.planned_from = run.planned_start_date
        # The layout of a bed with geometry is computed *before* the run is stored (GP-API-020): a refusal —
        # no spacing, too many positions, a zone overlap, the slot quota — leaves nothing behind.
        location, prepared = self._prepare_layout(run, entries or [])
        return entries, location, prepared

    def _check_run_type(
        self,
        run_type: PlantingRunType,
        entries: list[PlantingRunEntry],
        source_plant_key: str | None,
    ) -> None:
        """The run-type rule (REQ-013 v2.0) as a caller error: 422, not the 500 a bare ``ValueError`` was (#2775).

        A monoculture or clone run has exactly one entry; a mixed culture is separate runs
        (``POST /planting-runs/mixed-culture``), never one run with several entries.
        """
        try:
            self._engine.validate_run_type_constraints(run_type, entries, source_plant_key)
        except ValueError as exc:
            raise ValidationError(str(exc), details=[{"field": "entries", "reason": str(exc)}]) from None

    def create_mixed_culture(
        self,
        location_key: str,
        drafts: list[MixedRunDraft],
        *,
        tenant_key: str,
        role: TenantRole,
    ) -> list[PlantingRun]:
        """Create the per-species runs of a mixed culture on one bed in **one** transaction (REQ-013 §2, #2463).

        A mixed culture is separate monoculture runs per species; the bed's layout is computed for all of them
        together (one id sequence, one quota and overlap check) and the runs, entries, layout slots and
        reservations are written in one database transaction. Every check runs before the write, so a refusal
        — or a failed write — leaves **nothing** behind and the caller never has to take a run back (which
        needs the lead role).
        """
        if not tenant_key:
            raise ValueError("create_mixed_culture is tenant-scoped and requires a non-empty tenant_key (#2463).")
        if self._site_repo is None or self._reservations is None:
            raise NotFoundError("Location", location_key)
        if not MembershipEngine.can_edit_resource(role):
            raise ForbiddenError("Requires at least grower role.")
        location = resolve_owned_location(self._site_repo, location_key, tenant_key)
        for draft in drafts:
            self._stamp_mixed_draft(draft, location_key, tenant_key)
        entries = [draft.entry for draft in drafts]
        # GP-FR-070: every row belongs to one species; checked on the body, before any layout or write.
        check_disjoint_row_assignments(
            [(entry.layout_strategy, entry.row_assignment) for entry in entries],
            field_template="runs[{index}].entry.row_assignment",
        )
        free = [
            FreePlacement(
                entry_index=index,
                points=draft.free_points,
                spacing_cm=draft.entry.spacing_cm,
                container_volume_l=draft.container_volume_l,
            )
            for index, draft in enumerate(drafts)
            if draft.free_points
        ]
        prepared = self._reservations.prepare_layout(location, entries, tenant_key=tenant_key, free=free)
        if free and prepared is None:
            # Points need a bed with a frame to lie in; "no layout" would silently drop them.
            raise PlanValidationError([(None, "runs", "geometry.invalid", {})])
        reserved = prepared.slots if prepared is not None else []
        writes = [
            MixedRunWrite(
                run=draft.run,
                entry=draft.entry,
                planned_from=draft.run.planned_from or today_utc(),
                planned_until=draft.run.planned_until,
                slots=[
                    MixedRunSlot(slot=item.slot, sequence=item.sequence)
                    for item in reserved
                    if item.entry_index == index
                ],
            )
            for index, draft in enumerate(drafts)
        ]
        outcome = self._reservations.place_mixed_runs(
            MixedRunsWrite(
                location_key=location_key,
                runs=writes,
                slot_rules_revision=prepared.slot_rules_revision if prepared is not None else None,
            ),
            tenant_key=tenant_key,
        )
        return [self._repo.get_or_raise(run_key) for run_key in outcome.run_keys]

    def container_volume_warnings(
        self, location_key: str, drafts: list[MixedRunDraft], *, tenant_key: str
    ) -> list[ContainerVolumeWarning]:
        """W-016.5: the runs whose pot is below their species' recommended volume - warnings, never a refusal.

        The server's half of the planting dialog's ``containerCheck`` (one rule, ``container_volume_calculator``).
        Runs without a pot volume, species without a recommendation and a bed whose ``irrigation_system`` keeps the
        roots in the solution (``hydro``, ``nft``) give no warning: nothing is assumed (E-10). A planned run has no
        phase yet, so the young-phase exemption of the rule cannot apply here.

        Called after :meth:`create_mixed_culture` stored the runs: the request has succeeded. Whatever fails while the
        warnings are read (a species or the bed no longer readable, a store error) is logged and answered with no
        warnings, never with an error for a planting that is already stored (#2832 review).
        """
        if not tenant_key:
            raise ValueError("container_volume_warnings is tenant-scoped and requires a non-empty tenant_key.")
        if self._species_resolver is None or not any(draft.container_volume_l is not None for draft in drafts):
            return []
        try:
            return self._container_volume_warnings(location_key, drafts, tenant_key=tenant_key)
        except Exception as exc:  # the runs are stored; a warning must never turn that into a 500
            logger.warning(
                "container_volume_warnings_failed",
                location_key=location_key,
                error_type=type(exc).__name__,
            )
            return []

    def _container_volume_warnings(
        self, location_key: str, drafts: list[MixedRunDraft], *, tenant_key: str
    ) -> list[ContainerVolumeWarning]:
        resolver = self._species_resolver
        if resolver is None:
            return []
        irrigation_system: str | None = None
        if self._site_repo is not None:
            irrigation_system = str(resolve_owned_location(self._site_repo, location_key, tenant_key).irrigation_system)
        warnings: list[ContainerVolumeWarning] = []
        for index, draft in enumerate(drafts):
            volume = draft.container_volume_l
            if volume is None:
                continue
            try:
                species = resolver(draft.entry.species_key, tenant_key=tenant_key)
            except NotFoundError:
                continue
            check = check_container_volume(
                volume,
                getattr(species, "recommended_container_volume_l", None),
                irrigation_system=irrigation_system,
            )
            if check.volume_below and check.recommended_l is not None:
                warnings += [
                    ContainerVolumeWarning(
                        run_index=index,
                        species_key=draft.entry.species_key,
                        container_volume_l=volume,
                        recommended_l=check.recommended_l,
                    )
                ]
        return warnings

    def _stamp_mixed_draft(self, draft: MixedRunDraft, location_key: str, tenant_key: str) -> None:
        """The run and entry of one species as the transaction stores them, after the reference checks.

        Everything that can refuse a single run refuses here, before any layout is computed or anything is
        written: the tenant is the caller's (never the body's), the species is readable, the cultivar is the
        tenant's, a green-manure run has suited species and the entry fits a monoculture run.
        """
        run, entry = draft.run, draft.entry
        run.tenant_key = tenant_key
        run.status = PlantingRunStatus.PLANNED
        run.run_type = PlantingRunType.MONOCULTURE
        run.location_key = location_key
        run.planned_quantity = entry.quantity
        run.planned_from = run.planned_from or run.planned_start_date
        entry.tenant_key = tenant_key
        # A key of the body is a reference: foreign and absent alike are 422 ``reference.not_found`` (GP-NFR-058).
        try:
            self._require_readable_species(entry.species_key, tenant_key)
        except NotFoundError:
            raise PlanValidationError([(None, "entry.species_key", "reference.not_found", {})]) from None
        try:
            self._repo.verify_entry_references(entry)
        except NotFoundError:
            raise PlanValidationError([(None, "entry.cultivar_key", "reference.not_found", {})]) from None
        self._require_green_manure_species(run, [entry])
        self._check_run_type(run.run_type, [entry], None)

    def _prepare_layout(self, run: PlantingRun, entries: list[PlantingRunEntry]):  # type: ignore[no-untyped-def]
        """``(bed, prepared slots)`` for a run on a bed with geometry whose entries plan a layout, else nothing."""
        if self._reservations is None or self._site_repo is None or not run.location_key or not entries:
            return None, None
        location = resolve_owned_location(self._site_repo, run.location_key, run.tenant_key)
        prepared = self._reservations.prepare_layout(location, entries, tenant_key=run.tenant_key)
        return (location, prepared) if prepared is not None else (None, None)

    def _require_green_manure_species(self, run: PlantingRun, entries: list[PlantingRunEntry]) -> None:
        """``plan_role = green_manure`` needs ``Species.green_manure_suitable`` on every entry (REQ-013, GP-FR-138)."""
        if run.plan_role is not PlanRole.GREEN_MANURE or not run.tenant_key or self._species_resolver is None:
            return
        for entry in entries:
            species = self._species_resolver(entry.species_key, tenant_key=run.tenant_key)
            if not getattr(species, "green_manure_suitable", False):
                raise PlanError(
                    "run.species_not_green_manure",
                    "A green-manure run needs species that are suited as green manure.",
                    status_code=422,
                    field="plan_role",
                    species_key=entry.species_key,
                )

    def _apply_clone_config(
        self,
        run: PlantingRun,
        entries: list[PlantingRunEntry] | None,
    ) -> list[PlantingRunEntry] | None:
        """Copy a template run's configuration into ``run`` (REQ-013 §2, Z.160).

        For succession/annual-repeat, ``clone_from_run_key`` references an
        existing run whose *configuration* (species/cultivar composition,
        nutrient plan, location, substrate batch, lifecycle config) is reused —
        but never its PlantInstances. Only fields the caller left unset are
        filled, so an explicit override on the new run always wins.
        """
        template = require_owned_document(
            self._repo.get_or_raise, self._repo, run.clone_from_run_key, run.tenant_key, "PlantingRun"
        )

        if run.location_key is None:
            run.location_key = template.location_key
        if run.substrate_batch_key is None:
            run.substrate_batch_key = template.substrate_batch_key
        if run.lifecycle_config_key is None:
            run.lifecycle_config_key = template.lifecycle_config_key
        if run.nutrient_plan_key is None:
            run.nutrient_plan_key = template.nutrient_plan_key

        # Copy the species composition only when the caller supplied none —
        # config (Entries) is copied, the template's plants are not.
        if entries is None:
            entries = [
                PlantingRunEntry(
                    species_key=e.species_key,
                    cultivar_key=e.cultivar_key,
                    quantity=e.quantity,
                    id_prefix=e.id_prefix,
                    spacing_cm=e.spacing_cm,
                    row_spacing_cm=e.row_spacing_cm,
                    row_direction=e.row_direction,
                    edge_margin_along_cm=e.edge_margin_along_cm,
                    edge_margin_across_cm=e.edge_margin_across_cm,
                    depth_cm=e.depth_cm,
                    depth_kind=e.depth_kind,
                    sowing_spacing_cm=e.sowing_spacing_cm,
                    thinning_to_cm=e.thinning_to_cm,
                    layout_strategy=e.layout_strategy,
                    placement_hint=e.placement_hint,
                    row_assignment=e.row_assignment,
                    notes=e.notes,
                )
                for e in self._repo.get_entries(run.clone_from_run_key)
            ]
        return entries

    def _require_owned_location(self, run: PlantingRun) -> None:
        """Refuse a ``location_key`` that is not under the run's own tenant (#1372).

        Nothing verified this, and everything downstream reads the location
        **unscoped**: ``create_plants`` asks ``_slots_for_specs`` for the foreign
        location's slots, writes each batch instance past
        :meth:`PlantInstanceService.create_plant` and therefore the #1349 resolution
        — and then sets ``currently_occupied`` on the other tenant's slot.

        The rotation and companion guards do not catch it: they read the slot's
        neighbourhood tenant-scoped, so a foreign slot yields no findings and
        **passes**. The reference has to be refused before it is interpreted, which
        is the same ordering #1349 records for the single-plant path.

        Anchored on the parent site, never on ``Location.tenant_key`` (#1397): that
        field is persisted empty, and a guard written against it refuses every
        location — the over-rejecting failure #1352 measured.

        Skipped for a run with no tenant (seeds, migrations, light mode) and for a
        run with no location, matching the rest of this service.
        """
        self._require_owned_location_key(run.location_key, run.tenant_key)

    def _require_owned_location_key(self, location_key: str | None, tenant_key: str) -> None:
        """The same rule, applied to a value rather than to a built run.

        ``update_run`` needs it before it assigns, and ``create_run`` after it has
        a run — one predicate either way, so the two entry points cannot drift.
        """
        self._owned_location(location_key, tenant_key)

    def _owned_location(self, location_key: str | None, tenant_key: str) -> Location | None:
        """:meth:`_require_owned_location_key` that hands back the resolved location (one scoped read).

        ``None`` where the rule is skipped (no tenant, no location): there is then no anchor to read through.
        """
        if not tenant_key or not location_key:
            return None
        # Fail closed without the anchor (#1876 review, SEC-004): a tenant request
        # whose location cannot be resolved is refused, not stored.
        if self._site_repo is None:
            raise NotFoundError("Location", location_key)
        return resolve_owned_location(self._site_repo, location_key, tenant_key)

    def _require_owned_source_plant(self, run: PlantingRun) -> None:
        """Refuse a ``source_plant_key`` that is not a plant of the run's tenant (#1872 C1).

        A clone run names its mother plant; the key was only required to be
        present and was stored and echoed as given. Unknown and foreign answer
        the same 404. Skipped for a run with no tenant (seeds, migrations).
        """
        if not run.source_plant_key or not run.tenant_key:
            return
        require_owned_document(
            self._plant_repo.get_by_key, self._plant_repo, run.source_plant_key, run.tenant_key, "PlantInstance"
        )

    def _require_readable_nutrient_plan(self, run: PlantingRun) -> None:
        """Refuse a ``nutrient_plan_key`` the run's tenant may not read (#2107 review, S3).

        The create body cannot carry the key; it arrives only through
        :meth:`_apply_clone_config`, copied from a template run that may predate
        #950 and name another tenant's plan. Read access, like
        :meth:`assign_nutrient_plan` — global plans stay usable (#324). Without a
        wired plan repository a plan reference is refused, not stored unchecked.
        """
        if not run.nutrient_plan_key:
            return
        if self._nutrient_plan_repo is None:
            raise NotFoundError("NutrientPlan", run.nutrient_plan_key)
        self._readable_plan_or_raise(run.nutrient_plan_key, run.tenant_key)

    def _require_readable_species(self, species_key: str, tenant_key: str) -> None:
        """Refuse an entry species the tenant may not read (#1871 B11).

        An entry's ``species_key`` came from request bodies and was stored with
        an edge to the species, then copied onto every plant ``create_plants``
        built from it. Skipped for a run with no tenant (seeds, migrations).
        """
        if not tenant_key:
            return
        if self._species_resolver is None:
            raise NotFoundError("Species", species_key)
        self._species_resolver(species_key, tenant_key=tenant_key)

    def _species_is_readable(self, species_key: str, tenant_key: str) -> bool:
        """Whether an entry's *stored* species is one the run's tenant may read (#1963).

        The read-side twin of :meth:`_require_readable_species`: that one refuses a
        species on the way in, this one is asked about rows that are already stored,
        where a legacy entry (written before #1876) may still name another tenant's
        private species — v0067 dropped its edge, not its field. A run with no tenant
        (seeds, migrations) is not judged, matching the write side.
        """
        if not tenant_key:
            return True
        try:
            self._require_readable_species(species_key, tenant_key)
        except NotFoundError:
            return False
        return True

    def _require_owned_substrate_batch(self, run: PlantingRun) -> None:
        """Refuse a ``substrate_batch_key`` that is not the run's tenant's (#1868).

        The key came from the request body or a cloned template and was stored
        as given; the repository then wrote a ``run_uses_substrate`` edge to the
        batch it named — any tenant's. A batch has exactly one owner (#1195), so
        it is resolved strictly under the run's tenant. Without a wired resolver
        a batch reference is refused, never waved through.

        Skipped for a run with no tenant (seeds, migrations, light mode) and for
        a run with no batch, like the location rule.
        """
        if not run.tenant_key or not run.substrate_batch_key:
            return
        if self._substrate_batch_resolver is None:
            raise NotFoundError("SubstrateBatch", run.substrate_batch_key)
        self._substrate_batch_resolver(run.substrate_batch_key, tenant_key=run.tenant_key)

    def update_run(self, key: PlantingRunKey, data: dict, *, tenant_key: str) -> PlantingRun:
        run = self._owned_run(key, tenant_key=tenant_key)
        old_location_key = run.location_key
        allowed_fields = {"name", "notes", "planned_start_date", "location_key"}
        # Resolved from the incoming value, before the model is touched (#1372).
        # Checking the mutated ``run`` instead would be correct against the
        # repository — which deserialises a fresh model per read — and would leave
        # the caller's in-memory run carrying a key that was refused. Refusing the
        # value itself has no such seam.
        if "location_key" in data:
            self._require_owned_location_key(data["location_key"], run.tenant_key)
        self._require_reservation_unmoved(run, data)
        old_start = run.planned_start_date
        written = {field for field in data if field in allowed_fields}
        for field in written:
            setattr(run, field, data[field])
        if self._follow_start_date(run, old_start):
            written.add("planned_from")
        updated = self._repo.write_fields(key, run, written)

        # When location changes on an active run, reassign plants to new slots
        new_location_key = updated.location_key
        if old_location_key != new_location_key and updated.status in (
            PlantingRunStatus.ACTIVE,
            PlantingRunStatus.HARVESTING,
        ):
            self._reassign_plant_slots(key, new_location_key, tenant_key=tenant_key)

        return updated

    def _require_reservation_unmoved(self, run: PlantingRun, data: dict[str, Any]) -> None:
        """A run with reservations keeps its start date and its bed: the edges carry both (GP-FR-065).

        V-08 judged the window and the slots belong to one bed; moving either would leave the edges stating
        something the run no longer has. Release the reservation (``DELETE …/plan-slots/{slot}``) and plan again.
        """
        if self._reservation_repo is None or not run.key:
            return
        moves_start = "planned_start_date" in data and data["planned_start_date"] != run.planned_start_date
        moves_bed = "location_key" in data and data["location_key"] != run.location_key
        if not (moves_start or moves_bed):
            return
        if self._reservation_repo.reservations_of_run(run.key, tenant_key=run.tenant_key):
            code, field = (
                ("run.reserved_window_fixed", "planned_start_date")
                if moves_start
                else ("run.reserved_bed_fixed", "location_key")
            )
            raise PlanError(
                code,
                "The run reserves slots of its bed for its start date; release them before moving either.",
                status_code=422,
                field=field,
            )

    @staticmethod
    def _follow_start_date(run: PlantingRun, old_start: date | None) -> bool:
        """``planned_from`` is the start date unless it was set apart (GP-FR-065): it follows a moved start.

        Returns whether it did.
        """
        if run.planned_start_date == old_start or run.planned_from not in (None, old_start):
            return False
        if run.planned_until and run.planned_start_date and run.planned_until < run.planned_start_date:
            raise PlanError(
                "run.window_reversed",
                "The start date must not lie after the end of the reservation window.",
                status_code=422,
                field="planned_start_date",
            )
        run.planned_from = run.planned_start_date
        return True

    def delete_run(self, key: PlantingRunKey, *, tenant_key: str) -> bool:
        run = self._owned_run(key, tenant_key=tenant_key)
        if run.status != PlantingRunStatus.PLANNED:
            raise InvalidRunStateError("delete", run.status.value)
        # The reservations go with the run, and so do the layout slots only it used (GP-FR-066).
        if self._reservation_repo is not None:
            self._reservation_repo.drop_run_reservations(key, remove_layout_slots=True)
        return self._repo.delete(key)

    # ── Entry management ──────────────────────────────────────────────

    def list_entries(self, run_key: PlantingRunKey) -> list[PlantingRunEntry]:
        self.get_run(run_key)
        return self._repo.get_entries(run_key)

    def add_entry(self, run_key: PlantingRunKey, entry: PlantingRunEntry, *, tenant_key: str) -> PlantingRunEntry:
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status != PlantingRunStatus.PLANNED:
            raise InvalidRunStateError("add_entry", run.status.value)
        entry.run_key = run_key
        # The entry inherits the run's tenant (SEC-004, #1112). Not for access —
        # ``_owned_run`` above resolved the run tenant-scoped — but so the
        # repository's owned-reference guard has a tenant to compare a
        # body-supplied `cultivar_key` against. Without it the guard is skipped.
        entry.tenant_key = run.tenant_key
        self._require_readable_species(entry.species_key, run.tenant_key)
        created = self._repo.create_entry(entry)
        # Update planned_quantity
        entries = self._repo.get_entries(run_key)
        run.planned_quantity = sum(e.quantity for e in entries)
        self._repo.write_fields(run_key, run, ("planned_quantity",))
        return created

    ENTRY_UPDATABLE_FIELDS = {
        "species_key",
        "cultivar_key",
        "quantity",
        "id_prefix",
        "spacing_cm",
        "row_spacing_cm",
        "row_direction",
        "edge_margin_along_cm",
        "edge_margin_across_cm",
        "depth_cm",
        "depth_kind",
        "sowing_spacing_cm",
        "thinning_to_cm",
        "layout_strategy",
        "placement_hint",
        "row_assignment",
        "notes",
    }
    ENTRY_REQUIRED_FIELDS = {"species_key", "quantity", "id_prefix"}

    def update_entry(
        self,
        run_key: PlantingRunKey,
        entry_key: str,
        data: dict,
        *,
        tenant_key: str,
    ) -> PlantingRunEntry:
        """Partially update a run entry (REQ-013).

        Only keys present in ``data`` are applied; required fields
        (``species_key``, ``quantity``, ``id_prefix``) must not be nulled. The
        merged entry is re-validated against the model so field constraints
        (``quantity >= 1``, ``id_prefix`` pattern) keep applying.
        """
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status != PlantingRunStatus.PLANNED:
            raise InvalidRunStateError("update_entry", run.status.value)
        existing = self._entry_of_run(run_key, entry_key)

        patch = {k: v for k, v in data.items() if k in self.ENTRY_UPDATABLE_FIELDS}
        nulled_required = self.ENTRY_REQUIRED_FIELDS & {k for k, v in patch.items() if v is None}
        if nulled_required:
            raise ValidationError(f"Fields cannot be null: {', '.join(sorted(nulled_required))}")

        merged = PlantingRunEntry.model_validate({**existing.model_dump(by_alias=False), **patch})
        # Re-stamp from the run rather than trusting the stored value: a row
        # predating the v0042 backfill carries "", and an update is exactly the
        # moment its `cultivar_key` can be re-pointed at a foreign cultivar. A
        # merged entry that kept the empty tenant would skip the guard on the one
        # path that needs it most.
        merged.tenant_key = run.tenant_key
        # Only a species the entry did not name yet: one whose species is gone has to stay editable (#3505).
        if merged.species_key != existing.species_key:
            self._require_readable_species(merged.species_key, run.tenant_key)
        updated = self._repo.update_entry(entry_key, merged)
        # Update planned_quantity
        entries = self._repo.get_entries(run_key)
        run.planned_quantity = sum(e.quantity for e in entries)
        self._repo.write_fields(run_key, run, ("planned_quantity",))
        return updated

    def delete_entry(self, run_key: PlantingRunKey, entry_key: str, *, tenant_key: str) -> bool:
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status != PlantingRunStatus.PLANNED:
            raise InvalidRunStateError("delete_entry", run.status.value)
        self._entry_of_run(run_key, entry_key)
        result = self._repo.delete_entry(entry_key)
        # Update planned_quantity
        entries = self._repo.get_entries(run_key)
        run.planned_quantity = sum(e.quantity for e in entries)
        self._repo.write_fields(run_key, run, ("planned_quantity",))
        return result

    def _entry_of_run(self, run_key: PlantingRunKey, entry_key: str) -> PlantingRunEntry:
        """The entry ``entry_key`` **of run** ``run_key``, or 404 (#1867).

        An entry is addressed through its run, and the run is what the caller's
        tenant was checked against. Loading the entry by its key alone let a
        member of one tenant edit or delete any tenant's entry through a run of
        their own. A foreign and an unknown entry answer the same.
        """
        entry = owned_or_conflict(
            lambda: self._repo.get_entry_or_raise(entry_key),
            lambda: self._repo.stored_entry_run(entry_key) == run_key,
            entity="PlantingRunEntry",
            key=entry_key,
        )
        if entry is None or entry.run_key != run_key:
            raise NotFoundError("PlantingRunEntry", entry_key)
        return entry

    # ── Batch operations ──────────────────────────────────────────────

    def _validate_batch_planting(self, plant_specs: list[dict], available_slots: list, tenant_key: str) -> None:
        """Run rotation + companion checks for every slot-assigned batch plant.

        Mirrors ``PlantInstanceService.create_plant``: each instance that will
        receive a slot is validated against crop-rotation history and companion
        compatibility at that slot; instances without a slot (overflow beyond the
        available slots) are skipped, matching the single-plant ``if plant.slot_key``
        guard. No-op when the engines are unwired.

        ``tenant_key`` is the run's own — both engines read the slot's history and
        neighbourhood, which are tenant-scoped since #927.

        A run with no tenant **refuses to plant** rather than planting unchecked
        (#952). This branch used to ``return`` on an empty ``tenant_key``, which
        skipped crop-rotation and companion-planting validation altogether: a
        fail-*open* on a business rule, in a codebase whose tenant handling is
        otherwise fail-closed, and a silent divergence from the single-plant path
        — ``PlantInstanceService.create_plant`` has no such guard and raises out
        of ``_require_tenant_key`` on the same data. The two now agree that a
        tenantless run is a defect to surface, not a validation to drop; the
        error names the cause instead of surfacing as a bare ``ValueError`` from
        two layers down. Runs are stamped on create and backfilled by
        ``v0004_backfill_tenant_key``, so this is unreachable in normal operation.
        """
        if self._rotation is None or self._companion is None:
            return
        if not tenant_key:
            raise ValidationError(
                "This planting run carries no tenant, so its crop-rotation and companion-planting "
                "checks cannot be run against the slot's history. Planting is refused rather than "
                "performed unvalidated."
            )
        for i, spec in enumerate(plant_specs):
            slot = available_slots[i] if i < len(available_slots) else None
            slot_key = slot.key if slot is not None else None
            if not slot_key:
                continue
            self._rotation.validate_or_raise(slot_key, spec["species_key"], tenant_key=tenant_key)
            self._companion.check_or_raise(spec["species_key"], slot_key, tenant_key=tenant_key)

    def create_plants(
        self,
        run_key: PlantingRunKey,
        *,
        tenant_key: str,
        assign_to_slots: bool = True,
        planted_on: date | None = None,
    ) -> dict:
        """Batch-create PlantInstances from run entries.

        ``assign_to_slots`` (REQ-053 GP-FR-066, GP-API-023) places the plants first on the slots the run reserved
        (``run_planned_at``), per entry in ``sequence`` order, and only then on free slots of the bed as before;
        ``False`` creates the plants without a slot. Reserved slots that stay unused stay reserved until the run
        ends or the grower releases them. ``planted_on`` defaults to today (UTC).

        The run is claimed and its plants are stored in one transaction (REQ-013 §4.3c): a failure stores nothing and
        the request can be repeated, and of two requests only one creates plants. A write in between (a renamed run,
        an id taken by another planting) starts it over with what is stored now.
        """
        for _ in range(_RUN_CHANGE_ATTEMPTS - 1):
            with suppress(WriteConflictError, DuplicateError):
                return self._start_with_new_plants(
                    run_key, tenant_key=tenant_key, assign_to_slots=assign_to_slots, planted_on=planted_on
                )
        return self._start_with_new_plants(
            run_key, tenant_key=tenant_key, assign_to_slots=assign_to_slots, planted_on=planted_on
        )

    def _start_with_new_plants(
        self, run_key: PlantingRunKey, *, tenant_key: str, assign_to_slots: bool, planted_on: date | None
    ) -> dict[str, Any]:
        # Before the run itself, so that no write between the two reads goes unnoticed.
        revision = self._repo.revision(run_key)
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status != PlantingRunStatus.PLANNED:
            raise InvalidRunStateError("create_plants", run.status.value)
        # The stored location is re-resolved under the tenant before its slots are
        # read or occupied (#2107 review, W2): create/update check the key on the
        # way in, but a run written before #1372 may still name a foreign one.
        bed = self._owned_location(run.location_key, tenant_key)

        entries = self._repo.get_entries(run_key)
        if not entries:
            raise ValueError("Run has no entries.")
        # The stored species of every entry is resolved under the run's tenant before the
        # phase data is read through it or a plant is stamped with it: an entry written
        # before #1876 can still name another tenant's species (#1963).
        for entry in entries:
            self._require_readable_species(entry.species_key, run.tenant_key)

        self._check_run_type(run.run_type, entries, run.source_plant_key)

        location_key = run.location_key or "LOC"
        plant_specs = self._engine.generate_plant_ids(
            location_key, entries, self._taken_ids(location_key, entries, tenant_key=run.tenant_key)
        )

        # Resolve the slot of every plant: reserved slots first (per entry, in ``sequence`` order), then free ones
        available_slots = self._slots_for_specs(run, plant_specs, assign_to_slots=assign_to_slots)

        # Rotation + companion checks — mirror the single-plant path
        # (PlantInstanceService.create_plant). Only slot-assigned instances are
        # validated; overflow plants beyond the available slots have slot_key=None
        # and skip the checks exactly as a single plant with slot_key=None would.
        # Validated up-front so a conflict raises before any PlantInstance is
        # written (no partial batch left behind on failure).
        self._validate_batch_planting(plant_specs, available_slots, run.tenant_key)

        # Resolve initial phase per species — prefer PhaseSequence, fallback to LifecycleConfig
        initial_phases: dict[str, tuple[str, str]] = {}  # species_key -> (phase_key, phase_name)
        for entry in entries:
            if entry.species_key not in initial_phases:
                pk, pn = self._resolve_initial_phase(entry.species_key)
                if pk:
                    initial_phases[entry.species_key] = (pk, pn)

        now = datetime.now(UTC)
        # The plants stand in the run's location and carry it, with its garden, exactly as the field-mode path
        # (`quick_plant`) stamps them: every bed read finds a bed's plants by `location_key` - the plant states
        # (`GET /locations/{key}/plant-states`), the plant check of a care event (`position_corrected`, GP-FR-068),
        # the bed plan. Without it a plant created here stood on its slot but was invisible to all of them.
        # `bed` is the location resolved under the tenant above (ownership and object in one read).

        # Resolve initial phase for the run (from first entry's species)
        phase_key = ""
        phase_name = "seedling"
        if entries:
            pk, pn = initial_phases.get(entries[0].species_key, ("", "seedling"))
            phase_key = pk
            phase_name = pn

        drafts = [
            PlantDraft(
                plant=PlantInstance(
                    # The run's own tenant (#951); one persisted without it is invisible to every tenant-scoped read.
                    tenant_key=run.tenant_key,
                    instance_id=spec["instance_id"],
                    species_key=spec["species_key"],
                    cultivar_key=spec.get("cultivar_key"),
                    slot_key=slot.key if slot is not None else None,
                    site_key=bed.site_key if bed is not None else None,
                    location_key=run.location_key,
                    # UTC, like ``now``: both stamp the same event and the reports that subtract them must not
                    # straddle two clocks.
                    planted_on=planted_on or today_utc(),
                    current_phase_key=initial_phases.get(spec["species_key"], ("", ""))[0] or None,
                    current_phase_started_at=now,
                ),
                history=self._history_of(*initial_phases.get(spec["species_key"], ("", "")), now)
                if self._phase_repo
                else None,
            )
            for spec, slot in zip(plant_specs, available_slots, strict=True)
        ]

        first_entry = (
            PhaseHistory(
                plant_instance_key=run_key,
                phase_key=phase_key,
                phase_name=phase_name,
                entered_at=now,
                transition_reason="initial",
            )
            if self._phase_repo and phase_key
            else None
        )

        run.actual_quantity = len(drafts)
        run.status = PlantingRunStatus.ACTIVE
        run.started_at = now
        run.current_phase_key = phase_key or None
        run.current_phase_started_at = now
        plant_keys = self._repo.start_with_plants(
            run_key,
            run,
            ("actual_quantity", "status", "started_at", *_RUN_POSITION),
            revision=revision,
            plants=drafts,
            opened=first_entry,
        )
        # REQ-022 — every plant this run creates gets its care profile, as one created through
        # ``PlantInstanceService.create_plant`` does (#1422). Best-effort per plant: a profile that could not be
        # written must not fail a run that has started.
        if self._care_profile_bootstrap is not None:
            for plant_key, draft in zip(plant_keys, drafts, strict=True):
                try:
                    self._care_profile_bootstrap(draft.plant.model_copy(update={"key": plant_key}))
                except Exception:  # noqa: BLE001
                    logger.error("care_profile_bootstrap_failed", plant_key=plant_key, exc_info=True)

        return {
            "run_key": run_key,
            "created_count": len(plant_keys),
            "plant_keys": plant_keys,
            "instance_ids": [draft.plant.instance_id for draft in drafts],
            "slots_assigned": sum(1 for slot in available_slots if slot is not None),
            # The slot of each plant that got one, in the order of ``plant_keys`` (GP-FR-066).
            "assigned_slots": [slot.key for slot in available_slots if slot is not None and slot.key],
        }

    def _taken_ids(self, location_key: str, entries: Sequence[PlantingRunEntry], *, tenant_key: str) -> set[str]:
        """The ids of the tenant the plants of ``entries`` could collide with, wherever those plants stand (#3444)."""
        prefixes = [self._engine.id_prefix(location_key, entry) for entry in entries]
        return self._repo.get_taken_instance_ids(prefixes, tenant_key=tenant_key)

    # ── Quick planting (GP-API-017, GP-UX-027) ───────────────────────

    def quick_plant(
        self,
        location_key: str,
        *,
        tenant_key: str,
        role: TenantRole,
        request: QuickPlantingInput,
    ) -> QuickPlantingResult:
        """*I planted n of this species here*: run, entry, slots and plants in **one** transaction (GP-API-017).

        For the field mode, where a two-step "plan, then create plants" is no option. The run is ``active``
        straight away with ``source = field_mode``. On a bed with geometry and a ``spacing_cm`` the plants stand
        on a computed layout (grid, rows or triangular); without either, or beyond what the bed holds, they are
        recorded in the bed without a position and a warning says so. Rotation and companion hints belong to
        the planting dialog (WP 3.6) — what was planted in the field is recorded, not refused.
        """
        if self._site_repo is None or self._reservation_repo is None:
            raise NotFoundError("Location", location_key)
        if not MembershipEngine.can_edit_resource(role):
            raise ForbiddenError("Requires at least grower role.")
        if request.quantity > QUICK_PLANTING_MAX_QUANTITY:
            raise PlanError(
                "plan.quota_exceeded",
                f"A quick planting holds at most {QUICK_PLANTING_MAX_QUANTITY} plants.",
                status_code=422,
                limit=QUICK_PLANTING_MAX_QUANTITY,
                current=request.quantity,
            )
        location = resolve_owned_location(self._site_repo, location_key, tenant_key)
        # A key of the body is a reference: foreign and absent alike are 422 ``reference.not_found`` (GP-NFR-058).
        try:
            species = self._readable_species(request.species_key, tenant_key)
        except NotFoundError:
            raise PlanValidationError([(None, "species_key", "reference.not_found", {})]) from None
        planted_on = request.planted_on or today_utc()
        now = datetime.now(UTC)

        entry = PlantingRunEntry(
            tenant_key=tenant_key,
            species_key=request.species_key,
            cultivar_key=request.cultivar_key,
            quantity=request.quantity,
            id_prefix=request.id_prefix or self._id_prefix_of(species),
            spacing_cm=request.spacing_cm,
            row_spacing_cm=request.row_spacing_cm,
            row_direction=request.row_direction,
            layout_strategy=request.layout_strategy,
            notes=request.notes,
        )
        try:
            self._repo.verify_entry_references(entry)
        except NotFoundError:
            raise PlanValidationError([(None, "cultivar_key", "reference.not_found", {})]) from None
        run = PlantingRun(
            tenant_key=tenant_key,
            name=request.name or f"Quick planting {planted_on.isoformat()}",
            run_type=PlantingRunType.MONOCULTURE,
            status=PlantingRunStatus.ACTIVE,
            planned_quantity=request.quantity,
            actual_quantity=request.quantity,
            location_key=location_key,
            planned_start_date=planted_on,
            planned_from=planted_on,
            started_at=now,
            plan_role=request.plan_role,
            rotation_override_reason=request.rotation_override_reason,
            source=SOURCE_FIELD_MODE,
            notes=request.notes,
        )
        self._require_green_manure_species(run, [entry])

        slots, warnings, slot_rules_revision = self._quick_layout(location, entry, request, tenant_key=tenant_key)
        specs = self._engine.generate_plant_ids(
            location_key, [entry], self._taken_ids(location_key, [entry], tenant_key=tenant_key)
        )
        phase_key, phase_name = self._resolve_initial_phase(request.species_key)
        plants = [
            QuickPlantedPlant(
                plant=PlantInstance(
                    tenant_key=tenant_key,
                    instance_id=spec["instance_id"],
                    species_key=spec["species_key"],
                    cultivar_key=spec.get("cultivar_key"),
                    site_key=location.site_key,
                    location_key=location_key,
                    planted_on=planted_on,
                    current_phase_key=phase_key or None,
                    current_phase_started_at=now,
                ),
                slot_index=index if index < len(slots) else None,
                history=self._history_of(phase_key, phase_name, now),
            )
            for index, spec in enumerate(specs)
        ]
        run.current_phase_key = phase_key or None
        run.current_phase_started_at = now
        outcome = self._reservation_repo.quick_plant(
            QuickPlantWrite(
                location_key=location_key,
                run=run,
                entry=entry,
                slots=slots[: len(plants)],
                plants=plants,
                run_history=self._history_of(phase_key, phase_name, now),
                slot_rules_revision=slot_rules_revision,
            )
        )
        # REQ-022 — every plant gets its care profile, best-effort per plant (as ``create_plants`` does).
        if self._care_profile_bootstrap is not None:
            for item, plant_key in zip(plants, outcome.plant_keys, strict=True):
                try:
                    self._care_profile_bootstrap(item.plant.model_copy(update={"key": plant_key}))
                except Exception:  # noqa: BLE001
                    logger.error("care_profile_bootstrap_failed", plant_key=plant_key, exc_info=True)
        logger.info(
            "planting_run.quick_planted",
            run_key=outcome.run_key,
            location_key=location_key,
            plants=len(outcome.plant_keys),
            slots=len(outcome.created_slot_keys),
        )
        return QuickPlantingResult(
            run_key=outcome.run_key,
            entry_key=outcome.entry_key,
            created_slot_keys=outcome.created_slot_keys,
            plant_keys=outcome.plant_keys,
            instance_ids=[p.plant.instance_id for p in plants],
            warnings=warnings,
        )

    def _readable_species(self, species_key: str, tenant_key: str) -> Any:
        """The species the tenant may read, or 404 (#1871 B11)."""
        if self._species_resolver is None:
            raise NotFoundError("Species", species_key)
        return self._species_resolver(species_key, tenant_key=tenant_key)

    @staticmethod
    def _id_prefix_of(species: Any) -> str:
        """Three capitals from the scientific name (``Solanum lycopersicum`` -> ``SOL``); ``PLT`` without one."""
        letters = "".join(ch for ch in str(getattr(species, "scientific_name", "") or "").upper() if "A" <= ch <= "Z")
        return letters[:3] if len(letters) >= 2 else "PLT"

    @staticmethod
    def _history_of(phase_key: str, phase_name: str, now: datetime) -> PhaseHistory | None:
        if not phase_key:
            return None
        return PhaseHistory(phase_key=phase_key, phase_name=phase_name, entered_at=now, transition_reason="initial")

    def _quick_layout(
        self, location: Any, entry: PlantingRunEntry, request: QuickPlantingInput, *, tenant_key: str
    ) -> tuple[list[Slot], list[str], int | None]:
        """The slots of a quick planting, the warnings and the bed's ``slot_rules_revision`` the layout was checked
        against (#2773; ``None`` without a layout): a layout when the bed and the request allow one."""
        if request.layout_strategy is None or request.spacing_cm is None or self._reservations is None:
            return [], [], None
        if location.geometry is None:
            return [], ["layout.bed_without_geometry"], None
        prepared = self._reservations.prepare_layout(location, [entry], tenant_key=tenant_key)
        if prepared is None:
            return [], [], None
        slots = [item.slot for item in prepared.slots][: request.quantity]
        warnings = [w.code for w in prepared.warnings]
        if len(slots) < request.quantity:
            warnings.append("layout.capacity_exceeded")
        for slot in slots:
            slot.currently_occupied = True
        return slots, warnings, prepared.slot_rules_revision

    def adopt_plants(self, run_key: PlantingRunKey, plant_keys: list[str], *, tenant_key: str) -> dict:
        """Adopt existing standalone PlantInstances into the run.

        ``tenant_key`` is keyword-only and has no default (#1973): the plant is
        loaded by key through the unscoped ``get_by_key``, and the write that follows
        (``link_run_to_plant`` + the run's phase) is aimed at it, so the predicate
        sits here on the plant rather than on the run alone. A plant of another
        tenant is answered exactly like an unknown key ("Plant not found", no
        existence oracle) and nothing is linked. An empty ``tenant_key`` owns
        nothing and is refused, not read as "skip the check".

        Validates:
        - Run must belong to the tenant
        - Run must be planned or active
        - Each plant must not be in another active run
        - Each plant must not be removed
        - Species must match the run's entry
        """
        if not tenant_key:
            raise NotFoundError("PlantingRun", run_key)
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status not in (PlantingRunStatus.PLANNED, PlantingRunStatus.ACTIVE):
            raise InvalidRunStateError("adopt_plants", run.status.value)

        entries = self._repo.get_entries(run_key)
        allowed_species = {e.species_key for e in entries}

        adopted: list[str] = []
        #: The adopted plants the run never had. ``actual_quantity`` counts the plants a run ever got and detaching
        #: does not lower it, so one that comes back is counted already.
        added = 0
        skipped: list[dict] = []

        # Deduplicated: a repeated key would be linked and counted twice.
        for pk in dict.fromkeys(plant_keys):
            plant = self._owned_plant_or_none(pk, tenant_key)
            if plant is None or plant.tenant_key != tenant_key:
                skipped.append({"plant_key": pk, "reason": "Plant not found"})
                continue
            if plant.removed_on is not None:
                skipped.append({"plant_key": pk, "reason": "Plant is removed"})
                continue
            if allowed_species and plant.species_key not in allowed_species:
                skipped.append({"plant_key": pk, "reason": f"Species {plant.species_key} does not match run entry"})
                continue

            # Check not in another active run
            existing_runs = self._repo.get_runs_for_plant(pk, include_detached=False)
            in_active_run = any(
                r.status in (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING) for r in existing_runs
            )
            if in_active_run:
                skipped.append({"plant_key": pk, "reason": "Already in an active run"})
                continue

            # Link plant to run (plant keeps its current phase)
            if self._repo.link_run_to_plant(run_key, pk):
                added += 1

            adopted.append(pk)

        # Update quantities
        if adopted:
            now = datetime.now(UTC)

            def count(current: PlantingRun) -> RunChange:
                fields = ["actual_quantity"]
                current.actual_quantity += added
                # If run was planned and now has plants, transition to active
                if current.status == PlantingRunStatus.PLANNED:
                    current.status = PlantingRunStatus.ACTIVE
                    current.started_at = now
                    fields += ["status", "started_at"]
                # Set initial run phase from the first adopted plant that stands on the path if run has none: a run
                # never stands in premature bolting (REQ-003 E6).
                if not current.current_phase_key:
                    for pk in adopted:
                        plant = self._owned_plant_or_none(pk, tenant_key)
                        phase = self._resolve_phase(plant.current_phase_key) if plant else None
                        if plant and plant.current_phase_key and not (phase is not None and phase.is_off_path):
                            current.current_phase_key = plant.current_phase_key
                            current.current_phase_started_at = plant.current_phase_started_at or now
                            fields += _RUN_POSITION
                            break
                return fields, None

            allowed = (PlantingRunStatus.PLANNED, PlantingRunStatus.ACTIVE)
            run = self._change_run(run_key, "adopt_plants", allowed, count)

        return {
            "run_key": run_key,
            "adopted_count": len(adopted),
            "adopted_keys": adopted,
            "skipped": skipped,
            "run_status": run.status.value,
            "run_phase": run.current_phase_key,
        }

    def _change_run(
        self,
        run_key: PlantingRunKey,
        operation: str,
        allowed: Collection[PlantingRunStatus],
        change: Callable[[PlantingRun], RunChange],
    ) -> PlantingRun:
        """Apply ``change`` to the run as it is stored now, not as the caller read it, and store what it names.

        The caller has already written plants, so a rename or an undo in between must not fail the request: the
        change is applied again to the run that write left. A status the operation does not allow ends it with 409.
        """
        for attempt in range(1, _RUN_CHANGE_ATTEMPTS + 1):
            # Before the run itself, so that no write between the two reads goes unnoticed.
            revision = self._repo.revision(run_key)
            run = self._repo.get_or_raise(run_key)
            if run.status not in allowed:
                raise InvalidRunStateError(operation, run.status.value)
            fields, opened = change(run)
            try:
                self._repo.write_at_revision(run_key, run, fields, revision=revision, opened=opened)
            except WriteConflictError:
                if attempt == _RUN_CHANGE_ATTEMPTS:
                    raise
            else:
                break
        return run

    # ── Slot helpers ────────────────────────────────────────────────────

    def _get_available_slots(self, location_key: str | None) -> list:
        """Return unoccupied slots at the given location, sorted by slot_id."""
        if not location_key or not self._site_repo:
            return []
        slots = self._site_repo.get_slots_by_location(location_key)
        # Archived slots are the history of a cleared bed (GP-FR-055): never a place to plant again.
        return sorted(
            [s for s in slots if not s.currently_occupied and s.key and s.archived_at is None],
            key=lambda s: s.slot_id,
        )

    def _slots_for_specs(
        self, run: PlantingRun, plant_specs: list[dict[str, Any]], *, assign_to_slots: bool
    ) -> list[Slot | None]:
        """The slot of each plant spec, in spec order (``None`` = no slot) — REQ-053 GP-FR-066.

        The run's reserved slots come first, per entry in ``sequence`` order; a row or zone slot takes up to its
        ``capacity_plants`` plants, a position one. Once an entry's reservation is used up its plants fall back
        to the free slots of the bed, which never include a slot any live run (this one for another entry too)
        has reserved.
        """
        if not assign_to_slots:
            return [None] * len(plant_specs)
        # The bed is read once; the reservations are asked for once per question (this run's, anyone's, the plants).
        bed_slots = (
            self._site_repo.get_slots_by_location(run.location_key) if self._site_repo and run.location_key else []
        )
        reserved = self._reserved_slots_by_entry(run, bed_slots)
        reserved_anywhere = self._live_reserved_slot_keys(run, bed_slots)
        free = sorted(
            (
                slot
                for slot in bed_slots
                if slot.key
                and not slot.currently_occupied
                and slot.archived_at is None
                and slot.key not in reserved_anywhere
            ),
            key=lambda slot: slot.slot_id,
        )
        used: dict[str, int] = {}
        free_cursor = 0
        slots: list[Slot | None] = []
        for spec in plant_specs:
            queue = reserved.get(spec.get("entry_key") or "", [])
            chosen: Slot | None = None
            while queue and chosen is None:
                head = queue[0]
                if used.get(head.key or "", 0) < (head.capacity_plants if head.slot_role.value != "position" else 1):
                    chosen = head
                else:
                    queue.pop(0)
            if chosen is None:
                while free_cursor < len(free) and (free[free_cursor].key or "") in used:
                    free_cursor += 1
                if free_cursor < len(free):
                    chosen = free[free_cursor]
                    free_cursor += 1
            if chosen is not None:
                used[chosen.key or ""] = used.get(chosen.key or "", 0) + 1
            slots.append(chosen)
        return slots

    def _reserved_slots_by_entry(self, run: PlantingRun, bed_slots: list[Slot]) -> dict[str, list[Slot]]:
        """The run's reserved slots per entry in ``sequence`` order; archived or foreign-bed slots are dropped."""
        if self._reservation_repo is None or not run.key or not run.location_key:
            return {}
        by_entry: dict[str, list[Slot]] = {}
        reservations = self._reservation_repo.reservations_of_run(run.key, tenant_key=run.tenant_key)
        # A position slot that still holds an earlier run's plant (a follow-up crop planned for later) is skipped.
        standing = {
            plant.slot_key
            for plant in self._reservation_repo.active_plants_in(
                [r.slot_key for r in reservations], tenant_key=run.tenant_key
            )
            if plant.run_key != run.key
        }
        by_key = {slot.key: slot for slot in bed_slots if slot.key}
        for reservation in sorted(reservations, key=lambda r: (r.entry_key, r.sequence)):
            slot = by_key.get(reservation.slot_key)
            if slot is None or slot.archived_at is not None:
                continue  # gone, archived, or never a slot of this bed
            if slot.slot_role.value == "position" and slot.key in standing:
                continue
            by_entry.setdefault(reservation.entry_key, []).append(slot)
        return by_entry

    def _live_reserved_slot_keys(self, run: PlantingRun, bed_slots: list[Slot]) -> set[str]:
        """Slots of the run's bed that a live run — any, this one included — has reserved (the fallback keeps off)."""
        if self._reservation_repo is None:
            return set()
        slot_keys = [s.key for s in bed_slots if s.key]
        return {
            r.slot_key
            for r in self._reservation_repo.reservations_for(slot_keys, tenant_key=run.tenant_key)
            if r.run_status in LIVE_RUN_STATUSES
        }

    def _owned_run_plant_rows(self, run_key: PlantingRunKey, tenant_key: str) -> list[dict[str, Any]]:
        """The run's attached plant rows whose plant belongs to ``tenant_key`` (#2107 review SEC-001).

        ``get_run_plants`` follows ``run_contains`` edges, which are stored data,
        not proof of ownership: a legacy edge can point at another tenant's plant.
        A row is kept only when the plant it holds is the caller's (:func:`own_plant`).
        """
        rows = self._repo.get_run_plants(run_key, include_detached=False)
        return [row for row in rows if own_plant(row, tenant_key) is not None]

    def _owned_plant_of_row(self, row: dict[str, Any], tenant_key: str) -> PlantInstance | None:
        """The plant of a row as it is stored now, or ``None`` when it is not ``tenant_key``'s."""
        plant_key = row.get("_key") or row.get("key", "")
        return self._owned_plant_or_none(plant_key, tenant_key) if plant_key else None

    def _owned_plant_or_none(self, plant_key: str, tenant_key: str) -> PlantInstance | None:
        plant = owned_or_conflict(
            lambda: self._plant_repo.get_by_key(plant_key),
            lambda: self._plant_repo.stored_owner(plant_key) == tenant_key,
            entity="PlantInstance",
            key=plant_key,
        )
        return plant if plant is not None and tenant_key and plant.tenant_key == tenant_key else None

    def _reassign_plant_slots(
        self,
        run_key: PlantingRunKey,
        new_location_key: str | None,
        *,
        tenant_key: str,
    ) -> None:
        """Clear the run's slot assignments and assign the new location's slots.

        Both sides are re-checked under ``tenant_key`` at action time (#2107
        review, W2). A legacy run can point at a foreign location, and its
        plants at foreign slots: the release clears the plant's own
        ``slot_key`` but frees only a slot the tenant owns, and the new
        location is resolved before one of its slots is occupied.
        """
        if not self._site_repo:
            return
        new_location = self._owned_location(new_location_key, tenant_key)

        # Only the tenant's own plants are moved: a legacy run edge to another
        # tenant's plant is skipped, not re-slotted (#2107 review SEC-001 sweep).
        plants_raw = self._owned_run_plant_rows(run_key, tenant_key)

        # Release old slots: first take the moved plants off them, then free each distinct slot once - and only
        # when no other plant still stands on it (a zone or row holds several; a standalone plant outside this
        # run may share it, #2727 review).
        old_slot_keys: dict[str, None] = {}
        for p in plants_raw:
            slot_key = p.get("slot_key")
            if slot_key:
                old_slot_keys[slot_key] = None
                plant_key = p.get("_key") or p.get("key", "")
                plant = self._plant_repo.get_by_key(plant_key)
                if plant:
                    plant.slot_key = None
                    self._plant_repo.write_fields(plant_key, plant, ("slot_key",))
        for slot_key in old_slot_keys:
            try:
                resolve_owned_slot(self._site_repo, slot_key, tenant_key)
            except NotFoundError:
                continue  # a foreign or vanished slot is not this tenant's to free
            if not plants_standing_on(self._plant_repo, slot_key, tenant_key=tenant_key):
                self._site_repo.set_slot_occupied(slot_key, False)

        # Move every plant to the new location - its bed and garden, as `create_plants` stamps them (bed reads
        # find a bed's plants by `location_key`) - and onto the new location's available slots while they last.
        available_slots = self._get_available_slots(new_location_key)
        for i, p in enumerate(plants_raw):
            plant_key = p.get("_key") or p.get("key", "")
            plant = self._plant_repo.get_by_key(plant_key)
            if not plant:
                continue
            placement = ["location_key", "site_key"]
            plant.location_key = new_location_key
            plant.site_key = new_location.site_key if new_location is not None else None
            target = available_slots[i] if i < len(available_slots) else None
            if target is not None and target.key:
                plant.slot_key = target.key
                self._site_repo.set_slot_occupied(target.key, True)
                placement.append("slot_key")
            self._plant_repo.write_fields(plant_key, plant, placement)

    @source_change_batch()
    def transition(
        self,
        run_key: PlantingRunKey,
        target_phase_key: str,
        target_phase_name: str = "",
        *,
        tenant_key: str,
        actor_user_key: str = "",
    ) -> dict:
        """Run-level phase transition: the run and its plants enter the phase together (REQ-013 §4.3).

        Every attached plant moves forward, each to the phase of that name in the sequence of its own species. A plant
        that bolted prematurely stays (REQ-003 E6), and so does one that already stands further along or whose species
        has no such phase; all are named in ``skipped``. The caller cannot exclude a plant.

        The plants are written before the run, without a transaction. After a failure in between the run still stands on
        its old phase, and repeating the request moves the plants that are left. They and the run then begin the phase
        at the instant of the repeated request; the plants moved before keep the instant of the failed one. Only a
        request that succeeds the first time gives the run and all its plants the same instant.

        A request for the phase the run already stands on changes nothing when no plant is left to move: a new entry
        would hide the change that can be undone (§4.3b). The run is written only if nobody wrote it since it was read
        here; otherwise the request ends with 409, and repeating it brings the run after its plants as above.
        """
        # Before the run itself, so that no write between the two reads goes unnoticed.
        revision = self._repo.revision(run_key)
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status not in (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING):
            raise InvalidRunStateError("transition", run.status.value)
        target = self._require_phase_of_the_run(run_key, target_phase_key, tenant_key=run.tenant_key)

        now = datetime.now(UTC)
        left: dict[str, str | None] = {}
        try:
            moved, skipped, recorded = self._move_plants_with_run(
                run_key, run, target, at=now, tenant_key=tenant_key, actor_user_key=actor_user_key, left=left
            )
            previous_phase = run.current_phase_key
            previous_started_at = run.current_phase_started_at
            open_entries = (
                [entry for entry in self._phase_repo.get_phase_history(run_key) if entry.exited_at is None]
                if self._phase_repo and previous_phase
                else []
            )
            # Before v2.15 a request could end between writing the run and its history; then the entry is still missing.
            stays = previous_phase == target_phase_key and any(e.phase_key == target_phase_key for e in open_entries)
            result = {
                "run_key": run_key,
                "previous_phase": previous_phase,
                "new_phase": target_phase_key,
                "new_phase_name": target_phase_name,
                "transitioned_at": now.isoformat(),
                "moved_plant_keys": [plant.plant_key for plant in moved],
                "skipped": skipped,
            }
            if stays and not moved:
                return {**result, "transitioned_at": (as_utc(previous_started_at) or now).isoformat()}

            opened = PhaseHistory(
                plant_instance_key=run_key,  # reused field for run_key
                phase_key=target_phase_key,
                phase_name=target_phase_name,
                entered_at=now,
                transition_reason="manual",
                run_transition=RunTransitionRecord(
                    transitioned_at=now,
                    closed_entries=[
                        ClosedPhaseEntry(history_key=entry.key or "", transition_reason=entry.transition_reason)
                        for entry in open_entries
                    ],
                    previous_phase_key=previous_phase,
                    previous_phase_started_at=previous_started_at,
                    plants=moved,
                )
                if recorded and (stays or previous_phase != target_phase_key)
                else None,
            )
            run.current_phase_key = target_phase_key
            run.current_phase_started_at = now
            # In one step: a concurrent request must not find the run on the phase without its entry and add another.
            self._repo.enter_phase(
                run_key,
                run,
                revision=revision,
                closed=[self._ended(entry, now, reason="manual") for entry in open_entries],
                opened=opened if self._phase_repo else None,
            )
            return result
        finally:
            # After the run is stored, and also for the plants moved before a failure.
            follow_phase_changes(self._phase_change_follower, left, tenant_key=tenant_key)

    def _move_plants_with_run(
        self,
        run_key: PlantingRunKey,
        run: PlantingRun,
        target: ResolvedPhase | None,
        *,
        at: datetime,
        tenant_key: str,
        actor_user_key: str,
        left: dict[str, str | None],
    ) -> tuple[list[MovedPlant], list[dict[str, str]], bool]:
        """Move the run's standing plants forward to ``target``.

        Returns what changed on each plant that moved, the plants left with the reason, and whether that is all the
        transition changed. It is not when a failed request moved some plants before: the repeated one finds them on
        the phase and does not know what they were, so the transition cannot be undone (§4.3b).

        A plant that already stands on the phase keeps its history and is in neither list. One that stands further along
        the path of its own species stays, because a phase does not change backwards (REQ-003). The exception REQ-003
        makes for a perennial holds here too: when the run itself goes back, a plant that begins its next season with
        the phase follows it.

        What follows a plant's change runs right after that plant is written: a repeated request finds the plant on the
        phase and would not make up for it. Only the reminders wait for the run (``left``: plant -> the phase it left,
        filled plant by plant, so the caller knows them after a failure too).
        """
        moved: list[MovedPlant] = []
        skipped: list[dict[str, str]] = []
        recorded = True
        if self._phase_repo is None or target is None:
            return moved, skipped, False
        engine = PhaseTransitionEngine(self._phase_repo, self._plant_repo, phase_seq_repo=self._phase_seq_repo)
        run_phase = self._resolve_phase(run.current_phase_key)
        run_goes_back = run_phase is not None and run_phase.sequence_order > target.sequence_order
        path_of_species: dict[str, list[tuple[str, str]]] = {}
        # Built before the first write, so that a failure here leaves nothing behind.
        callbacks = self._plant_phase_callbacks() if self._plant_phase_callbacks is not None else []
        for row in self._repo.get_run_plants(run_key, include_detached=False):
            plant = self._owned_plant_of_row(row, tenant_key)
            if plant is None or plant.key is None or plant.removed_on is not None:
                continue
            own_phase = self._resolve_phase(plant.current_phase_key)
            if own_phase is not None and own_phase.is_off_path:
                skipped.append({"plant_key": plant.key, "reason": SKIPPED_BOLTED})
                continue
            if plant.species_key not in path_of_species:
                path_of_species[plant.species_key] = self._path_of_species(plant.species_key, tenant_key=tenant_key)
            path = path_of_species[plant.species_key]
            target_position = self._position_on_path(path, target)
            if target_position is None:
                skipped.append({"plant_key": plant.key, "reason": SKIPPED_NO_SUCH_PHASE})
                continue
            phase_key = path[target_position][0]
            if own_phase is not None and self._position_on_path(path, own_phase) == target_position:
                recorded = recorded and not self._was_moved_by_a_failed_request(plant, run)
                continue
            begins_next_season = run_goes_back and engine.is_cycle_restart(plant, phase_key)
            if self._is_ahead_of(path, own_phase, target) and not begins_next_season:
                skipped.append({"plant_key": plant.key, "reason": SKIPPED_AHEAD})
                continue
            waiting = self._task_repo.get_dormant_tasks_for_phase(plant.key, target.name) if self._task_repo else []
            change = engine.move_with_run(plant, phase_key, reason=RUN_TRANSITION_REASON, at=at)
            notify_phase_change(
                callbacks, plant.key, target.name, TransitionTrigger.MANUAL, actor_user_key=actor_user_key
            )
            left[plant.key] = change.previous_phase_key
            moved.append(change.model_copy(update={"started_tasks": self._started_of(waiting)}))
        return moved, skipped, recorded

    def _was_moved_by_a_failed_request(self, plant: PlantInstance, run: PlantingRun) -> bool:
        """Whether a run transition moved the plant although the run itself never reached the phase."""
        started_at, run_started_at = as_utc(plant.current_phase_started_at), as_utc(run.current_phase_started_at)
        if self._phase_repo is None or started_at is None:
            return False
        if plant.current_phase_key == run.current_phase_key or (run_started_at and started_at <= run_started_at):
            return False
        history = self._phase_repo.get_phase_history(plant.key or "")
        return any(entry.exited_at is None and entry.transition_reason == RUN_TRANSITION_REASON for entry in history)

    def _started_of(self, waiting: list[Task]) -> list[StartedTask]:
        """The tasks of ``waiting`` that wait no longer, with their due date before and after."""
        started: list[StartedTask] = []
        for before in waiting:
            after = self._task_repo.get_task_by_key(before.key) if self._task_repo and before.key else None
            if after is not None and after.key and after.status != TaskStatus.DORMANT:
                started.append(
                    StartedTask(task_key=after.key, previous_due_date=before.due_date, started_due_date=after.due_date)
                )
        return started

    def _is_ahead_of(
        self, path: list[tuple[str, str]], plant_phase: ResolvedPhase | None, run_phase: ResolvedPhase
    ) -> bool:
        """Whether a plant stands further along the path of its own species than its run (REQ-013 §4.3).

        Without a phase of the plant, or with a phase of either that the species does not know, it is not.
        """
        if plant_phase is None:
            return False
        position, run_position = self._position_on_path(path, plant_phase), self._position_on_path(path, run_phase)
        return position is not None and run_position is not None and position > run_position

    @staticmethod
    def _position_on_path(path: list[tuple[str, str]], phase: ResolvedPhase) -> int | None:
        """Where ``phase`` stands on ``path``: the phase itself, else the one of the same name; ``None`` if neither."""
        keys = [key for key, _name in path]
        if phase.key in keys:
            return keys.index(phase.key)
        return next((index for index, (_key, name) in enumerate(path) if name == phase.name), None)

    def _path_of_species(self, species_key: str, *, tenant_key: str) -> list[tuple[str, str]]:
        """Key and name of the phases a species runs through, in order; empty when it has none the tenant may read.

        The phase sequence is authoritative and the lifecycle the fallback, as in :meth:`_resolve_initial_phase`.
        """
        # A legacy plant may name a species the tenant cannot read; its phases are not followed.
        if not self._species_is_readable(species_key, tenant_key):
            return []
        phases: list[tuple[str, str]] = []
        sequence = self._phase_seq_repo.get_sequence_by_species(species_key) if self._phase_seq_repo else None
        if self._phase_seq_repo and sequence:
            for entry in linear_path(self._phase_seq_repo.get_entries_for_sequence(sequence.key or "")):
                definition = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                phases.append((entry.key or "", definition.name if definition else ""))
        if not phases and self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key or "")
                phases = [(gp.key or "", gp.name) for gp in sorted(growth_phases, key=lambda gp: gp.sequence_order)]
        return [(key, name) for key, name in phases if key]

    @source_change_batch()
    def batch_remove(
        self,
        run_key: PlantingRunKey,
        reason: str = "batch_remove",
        target_status: str | None = None,
        *,
        tenant_key: str,
    ) -> dict:
        """Remove all active plants from the run and transition to target status.

        If *target_status* is ``None`` the status is auto-determined:
        ``COMPLETED`` when the run is already in HARVESTING, ``CANCELLED``
        otherwise.
        """
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status not in (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING):
            raise InvalidRunStateError("batch_remove", run.status.value)

        requested = PlantingRunStatus(target_status) if target_status is not None else None
        if requested not in (None, PlantingRunStatus.COMPLETED, PlantingRunStatus.CANCELLED):
            raise InvalidRunStateError("batch_remove", requested.value)

        # A legacy edge to another tenant's plant is skipped (#2107 review SEC-001 sweep).
        plants = self._owned_run_plant_rows(run_key, tenant_key)
        removed = []
        for plant in plants:
            plant_key = plant.get("_key", "")
            try:
                existing = self._plant_repo.get_by_key(plant_key)
                if existing and existing.removed_on is None:
                    existing.removed_on = today_utc()
                    self._plant_repo.write_fields(plant_key, existing, ("removed_on",))
                    removed.append(plant_key)
            except Exception:
                pass

        def end(current: PlantingRun) -> RunChange:
            harvested = current.status == PlantingRunStatus.HARVESTING
            current.status = requested or (PlantingRunStatus.COMPLETED if harvested else PlantingRunStatus.CANCELLED)
            current.completed_at = datetime.now(UTC)
            return ("status", "completed_at"), None

        live = (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING)
        final = self._change_run(run_key, "batch_remove", live, end).status
        # A run that ended reserves nothing any more (GP-FR-066).
        if self._reservation_repo is not None:
            self._reservation_repo.drop_run_reservations(run_key, remove_layout_slots=False)

        return {
            "run_key": run_key,
            "removed_count": len(removed),
            "removed_keys": removed,
            "final_status": final.value,
        }

    # ── Phase summaries ─────────────────────────────────────────────

    def get_phase_summary(self, run_key: PlantingRunKey) -> dict:
        counts = self._repo.get_batch_phase_summaries([run_key]).get(run_key)
        return self._build_phase_summary(counts or RunPhaseCounts(own_phase=None, plants_per_phase={}))

    def get_batch_phase_summaries(self, run_keys: list[str]) -> dict[str, dict]:
        raw = self._repo.get_batch_phase_summaries(run_keys)
        return {k: self._build_phase_summary(v) for k, v in raw.items()}

    @staticmethod
    def _build_phase_summary(counts: RunPhaseCounts) -> dict:
        """The summary of a run; its phase is the one :meth:`get_plan_position` selects the dosages for (#3507)."""
        per_phase = counts.plants_per_phase
        dominant_phase = leading_phase(per_phase, lambda: counts.own_phase)
        return {
            "dominant_phase": dominant_phase,
            "dominant_phase_count": per_phase[dominant_phase] if dominant_phase is not None else 0,
            "total_plant_count": sum(per_phase.values()),
            "all_phases": per_phase,
        }

    def get_plan_position(self, run: PlantingRun, *, tenant_key: str) -> PlanPosition | None:
        """Where the plants of ``run`` stand for its nutrient plan (REQ-004 v3.10), or ``None`` without a phase.

        The phase is the one most plants are in; on a tie the run's own phase, else the first by name, so the
        answer does not depend on the read order. They may have entered it on different days; the middle
        plant's start counts, so a single straggler does not move the week of the whole run. ``run`` is
        taken as handed in — the caller read it under its tenant; its plants are read under ``tenant_key``.
        """
        return self._position_of(run, self._plants_by_phase(run, tenant_key), tenant_key=tenant_key)

    def get_plan_standing(self, run: PlantingRun, *, tenant_key: str) -> tuple[PlanPosition | None, RunRest]:
        """The position of ``run`` and its plants at rest, from one read of its plants (#3450)."""
        by_phase = self._plants_by_phase(run, tenant_key)
        return self._position_of(run, by_phase, tenant_key=tenant_key), self._rest_of(run, by_phase)

    def _position_of(
        self, run: PlantingRun, by_phase: dict[str, list[dict[str, Any]]], *, tenant_key: str
    ) -> PlanPosition | None:
        phase_name = self._leading_phase(run, by_phase)
        if phase_name is None:
            return None
        plants = by_phase[phase_name]
        histories = self._phase_repo.get_active_phase_histories([p["_key"] for p in plants]) if self._phase_repo else {}
        starts: list[date] = []
        for plant in plants:
            history = histories.get(plant["_key"])
            started_at = ensure_aware_utc(history.entered_at if history else plant.get("current_phase_started_at"))
            if started_at is not None:
                starts.append(started_at.date())
        run_start = ensure_aware_utc(run.started_at)
        return PlanPosition(
            phase_name=phase_name,
            phase_started_on=median_low(starts) if starts else None,
            growing_since=run_start.date() if run_start else None,
            hemisphere=hemisphere_of_placement(
                self._site_repo, tenant_key=tenant_key, site_key=None, location_key=run.location_key
            ),
        )

    def _plants_by_phase(self, run: PlantingRun, tenant_key: str) -> dict[str, list[dict[str, Any]]]:
        """The run's standing plants that are in a phase, by its name."""
        by_phase: dict[str, list[dict[str, Any]]] = {}
        for row in self._owned_run_plant_rows(run.key or "", tenant_key):
            if row.get("removed_on") is None and row.get("current_phase"):
                by_phase.setdefault(row["current_phase"], []).append(row)
        return by_phase

    def _leading_phase(self, run: PlantingRun, by_phase: dict[str, list[dict[str, Any]]]) -> str | None:
        """The phase of ``run`` by the rule of :func:`leading_phase`; ``None`` when no plant is in a phase."""

        def own_phase() -> str | None:
            resolved = self._resolve_phase(run.current_phase_key)
            return resolved.name if resolved is not None else None

        return leading_phase({name: len(rows) for name, rows in by_phase.items()}, own_phase)

    def _rest_of(self, run: PlantingRun, by_phase: dict[str, list[dict[str, Any]]]) -> RunRest:
        """The plants the plan does not serve now, by the rule of their care reminders (REQ-004 §4.7, #3450)."""
        dry: dict[str, str] = {}
        unfed: dict[str, str] = {}
        # Asked only where the winter care decides: spares the profiles of every growing plant.
        maybe_dry = [
            name for name in by_phase if ReminderType.WATERING in silenced_reminder_types(name, _NO_WATER_IN_WINTER)
        ]
        profiles = (
            self._care_repo.get_profiles_by_plant_keys([row["_key"] for name in maybe_dry for row in by_phase[name]])
            if maybe_dry and self._care_repo
            else {}
        )
        for phase_name, rows in by_phase.items():
            may_be_dry = phase_name in maybe_dry
            no_fertilizer = ReminderType.FERTILIZING in silenced_reminder_types(phase_name, CareProfile())
            for row in rows if may_be_dry or no_fertilizer else ():
                name = row.get("plant_name") or row.get("instance_id") or row["_key"]
                profile = profiles.get(row["_key"]) or CareProfile()
                if may_be_dry and ReminderType.WATERING in silenced_reminder_types(phase_name, profile):
                    dry[row["_key"]] = name
                elif no_fertilizer:
                    unfed[row["_key"]] = name
        if not dry and not unfed:
            return RunRest()
        leading = by_phase.get(self._leading_phase(run, by_phase) or "", [])
        return RunRest(
            dry=dry,
            stops_the_plan=all(row["_key"] in dry for row in leading),
            unfed=unfed,
            nobody_to_feed=all(
                row["_key"] in dry or row["_key"] in unfed for rows in by_phase.values() for row in rows
            ),
        )

    # ── Phase timeline ─────────────────────────────────────────────────

    def _resolve_growth_phases_for_timeline(self, species_key: str) -> tuple[list, str | None, str | None]:
        """Resolve growth phases for timeline rendering.

        Tries PhaseSequence first, falls back to LifecycleConfig.
        Returns (growth_phase_dicts, lifecycle_or_sequence_key, cycle_type_value).
        Each dict has: key, name, display_name, description, sequence_order,
        typical_duration_days, allows_harvest.
        """
        # Try PhaseSequence first
        if self._phase_seq_repo:
            seq = self._phase_seq_repo.get_sequence_by_species(species_key)
            if seq:
                # Off the linear path there is nothing to project (premature bolting, REQ-003 E6).
                entries = linear_path(entries_of_species(self._phase_seq_repo, seq))
                if entries:
                    phases = []
                    for entry in entries:
                        defn = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                        phases.append(
                            {
                                "key": entry.key or "",
                                "name": defn.name if defn else "",
                                "display_name": (defn.display_name if defn else "") or (defn.name if defn else ""),
                                "description": defn.description if defn else "",
                                "sequence_order": entry.sequence_order,
                                "typical_duration_days": (
                                    entry.override_duration_days or (defn.typical_duration_days if defn else 14)
                                ),
                            }
                        )
                    cycle_val = seq.cycle_type.value if hasattr(seq.cycle_type, "value") else seq.cycle_type
                    return phases, seq.key, str(cycle_val)

        # Fallback to LifecycleConfig
        if self._phase_repo:
            lifecycle = self._phase_repo.get_lifecycle_by_species(species_key)
            if lifecycle and lifecycle.key:
                growth_phases = self._phase_repo.get_phases_by_lifecycle(lifecycle.key)
                growth_phases.sort(key=lambda gp: gp.sequence_order)
                if growth_phases:
                    phases = [
                        {
                            "key": gp.key or "",
                            "name": gp.name,
                            "display_name": gp.display_name or gp.name,
                            "description": gp.description or "",
                            "sequence_order": gp.sequence_order,
                            "typical_duration_days": gp.typical_duration_days,
                        }
                        for gp in growth_phases
                    ]
                    cycle_val = (
                        lifecycle.cycle_type.value if hasattr(lifecycle.cycle_type, "value") else lifecycle.cycle_type
                    )
                    return phases, lifecycle.key, str(cycle_val)

        return [], None, None

    def get_phase_timeline(self, run_key: PlantingRunKey) -> list[dict]:
        """Build per-species phase timeline with completed/current/projected phases."""
        run = self.get_run(run_key)
        if self._phase_repo is None and self._phase_seq_repo is None:
            return []

        entries = self._repo.get_entries(run_key)
        plants_raw = self._repo.get_run_plants(run_key, include_detached=False)

        # Group plants by species_key
        species_plants: dict[str, list[dict]] = {}
        for p in plants_raw:
            sk = p.get("species_key", "")
            species_plants.setdefault(sk, []).append(p)

        # Unique species from entries; fall back to plants when no entries exist
        species_keys = list({e.species_key for e in entries})
        if not species_keys:
            species_keys = list({sk for sk in species_plants if sk})

        timelines = []
        for species_key in species_keys:
            sp_plants = species_plants.get(species_key, [])
            if not sp_plants:
                continue
            # A stored species key is not proof the run's tenant may read it (#1963): a
            # legacy entry (and the plants stamped from it) can name another tenant's
            # private species, whose phases and name must not reach this timeline.
            if not self._species_is_readable(species_key, run.tenant_key):
                continue

            # Get phases — prefer PhaseSequence, fallback to LifecycleConfig
            phase_dicts, config_key, cycle_type_val = self._resolve_growth_phases_for_timeline(species_key)
            if not phase_dicts or config_key is None:
                continue

            # Pick representative plant (first one)
            rep_plant = sp_plants[0]
            rep_key = rep_plant.get("_key", "")
            rep_current_phase = rep_plant.get("current_phase", "")

            # Load phase history for representative plant
            history = self._phase_repo.get_phase_history(rep_key) if self._phase_repo else []
            history_by_phase: dict[str, dict] = {}
            for h in history:
                history_by_phase[h.phase_name] = {
                    "entered_at": h.entered_at,
                    "exited_at": h.exited_at,
                    "actual_duration_days": h.actual_duration_days,
                }

            # Build timeline entries
            now = datetime.now(UTC)
            phase_entries = []
            last_end: datetime | None = None
            for gp in phase_dicts:
                gp_name = gp["name"]
                gp_key = gp["key"]
                typical_days = gp["typical_duration_days"]
                h = history_by_phase.get(gp_name)
                exited = h.get("exited_at") if h else None
                exited_in_past = exited is not None and (exited if exited.tzinfo else exited.replace(tzinfo=UTC)) <= now
                if h and exited_in_past:
                    # Completed phase (exited_at is in the past)
                    phase_entries.append(
                        {
                            "phase_key": gp_key,
                            "phase_name": gp_name,
                            "display_name": gp.get("display_name", gp_name),
                            "description": gp.get("description", ""),
                            "sequence_order": gp["sequence_order"],
                            "typical_duration_days": typical_days,
                            "status": "completed",
                            "actual_entered_at": h["entered_at"],
                            "actual_exited_at": h["exited_at"],
                            "actual_duration_days": h.get("actual_duration_days"),
                            "projected_start": None,
                            "projected_end": None,
                        }
                    )
                    last_end = h["exited_at"]
                elif gp_name == rep_current_phase or (h and h.get("entered_at") and not exited_in_past):
                    # Current phase
                    entered = h["entered_at"] if h else None
                    if entered is None:
                        started_str = rep_plant.get("current_phase_started_at")
                        if started_str:
                            if isinstance(started_str, str):
                                entered = datetime.fromisoformat(started_str)
                            else:
                                entered = started_str
                    proj_end_dt = (
                        exited
                        if (exited and not exited_in_past)
                        else ((entered + timedelta(days=typical_days)) if entered else None)
                    )
                    phase_entries.append(
                        {
                            "phase_key": gp_key,
                            "phase_name": gp_name,
                            "display_name": gp.get("display_name", gp_name),
                            "description": gp.get("description", ""),
                            "sequence_order": gp["sequence_order"],
                            "typical_duration_days": typical_days,
                            "status": "current",
                            "actual_entered_at": entered,
                            "actual_exited_at": exited if (exited and not exited_in_past) else None,
                            "actual_duration_days": None,
                            "projected_start": None,
                            "projected_end": proj_end_dt,
                        }
                    )
                    if proj_end_dt:
                        last_end = proj_end_dt
                    elif entered:
                        last_end = entered + timedelta(days=typical_days)
                else:
                    # Projected phase (future)
                    proj_start = last_end
                    proj_end = (proj_start + timedelta(days=typical_days)) if proj_start else None
                    phase_entries.append(
                        {
                            "phase_key": gp_key,
                            "phase_name": gp_name,
                            "display_name": gp.get("display_name", gp_name),
                            "description": gp.get("description", ""),
                            "sequence_order": gp["sequence_order"],
                            "typical_duration_days": typical_days,
                            "status": "projected",
                            "actual_entered_at": None,
                            "actual_exited_at": None,
                            "actual_duration_days": None,
                            "projected_start": proj_start,
                            "projected_end": proj_end,
                        }
                    )
                    if proj_end:
                        last_end = proj_end

            timelines.append(
                {
                    "species_key": species_key,
                    "species_name": None,
                    "lifecycle_key": config_key,
                    "cycle_type": cycle_type_val,
                    "plant_count": len(sp_plants),
                    "phases": phase_entries,
                }
            )

        return timelines

    # ── Batch phase date editing ─────────────────────────────────────

    @source_change_batch()
    def batch_update_phase_dates(
        self,
        run_key: PlantingRunKey,
        phase_key: str,
        entered_at: datetime | None = None,
        exited_at: datetime | None = None,
        *,
        tenant_key: str,
    ) -> dict:
        """Update phase history dates for ALL plants in the run that have a matching phase_key."""
        run = self._owned_run(run_key, tenant_key=tenant_key)
        if run.status not in (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING):
            raise InvalidRunStateError("batch_update_phase_dates", run.status.value)

        if self._phase_repo is None:
            raise ValueError("Phase repository not available")

        if entered_at is not None and exited_at is not None and entered_at >= exited_at:
            raise ValueError("entered_at must be before exited_at")

        # Phase history is the plant's: a legacy edge to another tenant's plant is
        # not followed (#2107 review SEC-001 sweep).
        plants_raw = self._owned_run_plant_rows(run_key, tenant_key)
        updated_count = 0
        skipped_count = 0

        for plant_data in plants_raw:
            plant_key = plant_data.get("_key", "")
            if not plant_key:
                skipped_count += 1
                continue

            history_entries = self._phase_repo.get_phase_history(plant_key)
            matched = None
            for h in history_entries:
                if h.phase_key == phase_key:
                    matched = h
                    break

            if matched is None or matched.key is None:
                skipped_count += 1
                continue

            before = copy(matched)
            if entered_at is not None:
                matched.entered_at = entered_at
            if exited_at is not None:
                matched.exited_at = exited_at

            # Recalculate duration
            if matched.exited_at is not None:
                delta = matched.exited_at - matched.entered_at
                matched.actual_duration_days = delta.days
            else:
                matched.actual_duration_days = None

            # The start of the open phase is also the plant's current_phase_started_at.
            starts_plant = matched.exited_at is None and entered_at is not None
            self._phase_repo.update_phase_history(
                matched.key, matched, before=before, plant_key=plant_key if starts_plant else None
            )

            updated_count += 1

        return {
            "run_key": run_key,
            "phase_key": phase_key,
            "updated_count": updated_count,
            "skipped_count": skipped_count,
        }

    # ── Plant management ──────────────────────────────────────────────

    def get_plants(self, run_key: PlantingRunKey, include_detached: bool = False) -> list[dict]:
        self.get_run(run_key)
        return self._repo.get_run_plants(run_key, include_detached)

    def detach_plant(
        self,
        run_key: PlantingRunKey,
        plant_key: PlantID,
        reason: str,
        category: str = "other",
        *,
        tenant_key: str,
    ) -> dict:
        """Detach a plant from the run, making it standalone.

        REQ-013 v2.0: Copies the run's current phase to the plant so it
        can be managed independently after detach.

        REQ-013 v2.2 W-009 (treatment snapshot scaffold): the detach
        flow records which active run-treatments would be inherited by
        the standalone plant. The actual edge-copying lands when the
        treatment-application repo gains the ``inherited_from_run`` /
        ``inherited_at`` fields.

        REQ-013 v2.3 W-010 (care-profile snapshot scaffold): the detach
        flow records the run-care-profile reference. Run-owned care
        profiles land with REQ-022; until then the snapshot field is
        only populated when the run already has a CareProfile attached
        via the standalone-plant code path.
        """
        run = self._owned_run(run_key, tenant_key=tenant_key)
        # The plant is resolved BEFORE the edge update (#2107 review, W1): unknown,
        # foreign and own-but-not-attached-to-this-run answer the same 404, so the
        # status code is no existence oracle and nothing is written for any of them.
        attached = {p.get("_key") for p in self._repo.get_run_plants(run_key, include_detached=False)}
        plant = self._owned_plant_or_none(plant_key, tenant_key) if plant_key in attached else None
        if plant is None or not tenant_key or plant.tenant_key != tenant_key:
            raise NotFoundError("PlantInstance", plant_key)

        # Copy run's current phase to the standalone plant.
        #
        # #1619 — ``plant_key`` is a second caller-supplied key and the edge
        # update silently no-ops for a plant that is not in the run, so
        # until this guard a grower could name a FOREIGN plant, reach this
        # branch and overwrite its ``current_phase_key`` /
        # ``current_phase_started_at`` and append a ``PhaseHistory`` row to it.
        # Verifying the run was never enough: the write below is aimed at the
        # plant, so the predicate belongs on the plant.
        #
        # A plant that bolted prematurely keeps its own phase (REQ-003 E6): the run never enters it, so
        # copying the run's phase would undo what was recorded for this plant. A run still on spinach's legacy
        # growth phase ``bolting`` (left there by migration v0116) hands it to no plant that stands elsewhere.
        # A plant further along than its run keeps its phase too: detaching sets no plant back (REQ-013 v2.13).
        copied_phase = None
        own_phase = self._resolve_phase(plant.current_phase_key)
        run_phase = self._resolve_phase(run.current_phase_key)
        keeps_own_phase = own_phase is not None and (
            own_phase.is_off_path
            or (run_phase is not None and run_phase.source == "growth_phase" and run_phase.name == BOLTING_PHASE_NAME)
            or (
                run_phase is not None
                and self._is_ahead_of(
                    self._path_of_species(plant.species_key, tenant_key=tenant_key), own_phase, run_phase
                )
            )
        )
        if run.current_phase_key and not keeps_own_phase:
            copied_phase = run.current_phase_key
            history = self._phase_repo.get_phase_history(plant_key) if self._phase_repo else []
            open_entries = [entry for entry in history if entry.exited_at is None]
            # A plant that already stands on the run's phase keeps its open entry; a second one would say nothing new.
            keeps_entry = plant.current_phase_key == run.current_phase_key and bool(open_entries)
            if not keeps_entry:
                # The plant takes over the start of the run's phase (REQ-013 detach): its days in the phase are the
                # run's. An own entry that began later ends where it began, so no entry starts before the previous ends.
                now = datetime.now(UTC)
                run_entered_at = min(as_utc(run.current_phase_started_at) or now, now)
                entered_at = self._close_open_histories(plant_key, run_entered_at, reason="detach_from_run")
                previous_phase_key = plant.current_phase_key
                plant.current_phase_key = run.current_phase_key
                plant.current_phase_started_at = entered_at
                self._plant_repo.write_phase(plant_key, plant)
                if self._phase_repo:
                    self._phase_repo.create_phase_history(
                        PhaseHistory(
                            plant_instance_key=plant_key,
                            phase_key=run.current_phase_key,
                            phase_name=run_phase.name if run_phase is not None else "",
                            entered_at=entered_at,
                            cycle_number=max((entry.cycle_number for entry in open_entries or history), default=1),
                            transition_reason="detach_from_run",
                        )
                    )
                follow_phase_changes(
                    self._phase_change_follower, {plant_key: previous_phase_key}, tenant_key=tenant_key
                )

        # Last: a phase change refused above because of a concurrent write leaves the plant in the run, so the request
        # can be repeated.
        self._repo.detach_plant(run_key, plant_key, reason)

        # W-009 / W-010 snapshot scaffolding — fields populated by the
        # follow-up that wires the treatment + care-profile repos.
        treatments_inherited: list[str] = []
        care_profile_snapshot: str | None = None

        return {
            "plant_key": plant_key,
            "detached_from_run": run_key,
            "copied_phase": copied_phase,
            "standalone": True,
            "treatments_inherited": treatments_inherited,
            "care_profile_snapshot": care_profile_snapshot,
        }

    def _close_open_histories(self, owner_key: str, at: datetime, *, reason: str) -> datetime:
        """Close every open phase-history entry of a plant or run at ``at``, never before the entry began.

        Returns the instant the next entry can begin: ``at``, or the end of a closed entry that begins after it.
        """
        latest = at
        if self._phase_repo is None:
            return latest
        for entry in self._phase_repo.get_phase_history(owner_key):
            if entry.exited_at is not None:
                continue
            ended = self._ended(entry, at, reason=reason)
            latest = max(latest, ended.exited_at or at)
            self._phase_repo.update_phase_history(entry.key or "", ended, before=entry)
        return latest

    @staticmethod
    def _ended(entry: PhaseHistory, at: datetime, *, reason: str) -> PhaseHistory:
        """``entry`` closed at ``at``, or at its own beginning when that is later."""
        entered_at = as_utc(entry.entered_at) or at
        exited_at = max(at, entered_at)
        days = (exited_at - entered_at).days
        return entry.model_copy(
            update={"exited_at": exited_at, "actual_duration_days": days, "transition_reason": reason}
        )

    def get_runs_for_plant(self, plant_key: PlantID) -> list[PlantingRun]:
        """Every run the plant belonged to, the ones it was detached from included."""
        return self._repo.get_runs_for_plant(plant_key, include_detached=True)

    # ── Nutrient plan assignment ───────────────────────────────────────

    def assign_nutrient_plan(
        self,
        run_key: PlantingRunKey,
        plan_key: str,
        assigned_by: str = "",
        *,
        tenant_key: str,
    ) -> dict:
        """Bind a run to a plan the caller's tenant may read (#950).

        The run side is verified here (``_owned_run``, #2107); the *plan* side was not
        checked anywhere, so the run's ``follows_plan`` edge could be pointed at
        another tenant's plan and read back through ``GET …/nutrient-plan``.
        Read access, not ownership — global system plans stay assignable (#324).
        """
        self._owned_run(run_key, tenant_key=tenant_key)
        # Fail closed without the plan repository (security review of #1872, S2):
        # the assignment used to be stored unchecked.
        if self._nutrient_plan_repo is None:
            raise NotFoundError("NutrientPlan", plan_key)
        self._readable_plan_or_raise(plan_key, tenant_key)
        return self._repo.assign_nutrient_plan(run_key, plan_key, assigned_by)

    def _readable_plan_or_raise(self, plan_key: str, tenant_key: str):  # type: ignore[no-untyped-def]
        """Resolve a plan through the repository's tenant read predicate (#950)."""
        if self._nutrient_plan_repo is None:
            return None
        return self._nutrient_plan_repo.get_readable_or_raise(plan_key, tenant_key=tenant_key)

    def get_nutrient_plan(self, run_key: PlantingRunKey, *, tenant_key: str) -> dict | None:
        """The plan assigned to a run, resolved through the tenant predicate (#950).

        This used to load the plan with a raw ``get_by_key`` and no tenant check
        at all — the most direct of the two routes #950 describes. A stored edge
        that points at a foreign plan (possible for rows written before #950)
        now answers "no plan" rather than handing the plan over.
        """
        self.get_run(run_key, tenant_key=tenant_key)
        plan_key = self._repo.get_run_nutrient_plan_key(run_key)
        if plan_key is None:
            return None
        if self._nutrient_plan_repo is not None:
            try:
                plan = self._readable_plan_or_raise(plan_key, tenant_key)
            except NotFoundError:
                return None
            if plan:
                return plan.model_dump(mode="json") if hasattr(plan, "model_dump") else plan
        return {"key": plan_key}

    def remove_nutrient_plan(self, run_key: PlantingRunKey, *, tenant_key: str) -> bool:
        self._owned_run(run_key, tenant_key=tenant_key)
        return self._repo.remove_nutrient_plan(run_key)

    def _build_channel_calendars(
        self,
        run_key: str,
        watering: AppliedWatering,
        today: date,
        days_ahead: int,
        *,
        tenant_key: str,
        rest: RunRest,
    ) -> list[dict[str, Any]]:
        """The dates of every channel that has a schedule of its own in the entry that applies today (#3450)."""
        return [
            {
                "channel_id": ch.channel_id,
                "label": ch.label or ch.channel_id,
                "application_method": ch.application_method.value,
                "phase_name": watering.phase_name,
                "dates": [
                    d.isoformat()
                    for d in self._schedule_engine.get_next_watering_dates(
                        ch.schedule,
                        today,
                        days_ahead,
                        self._last_watering(
                            run_key,
                            ch.channel_id,
                            ch.application_method,
                            tenant_key=tenant_key,
                            leaving_out=rest.left_out(feeds=ch.channel_id in watering.feeds),
                        ),
                    )
                ],
                "times_per_day": ch.schedule.times_per_day,
            }
            for ch in watering.channels
            if ch.schedule is not None
        ]

    def _planned_watering(self, run_key: PlantingRunKey, *, tenant_key: str) -> _PlannedWatering | None:
        """The readable plan of the run and what it waters today; ``None`` without such a plan."""
        run = self.get_run(run_key, tenant_key=tenant_key)
        plan_key = self._repo.get_run_nutrient_plan_key(run_key)
        if plan_key is None or self._nutrient_plan_repo is None:
            return None
        try:
            plan = self._nutrient_plan_repo.get_readable_or_raise(plan_key, tenant_key=tenant_key)
        except NotFoundError:
            return None
        entries = self._nutrient_plan_repo.get_phase_entries(plan_key)
        position, rest = self.get_plan_standing(run, tenant_key=tenant_key)
        applied = applied_watering(
            entries,
            position,
            plan.watering_schedule,
            plan.cycle_restart_from_sequence,
            today=today_utc(),
            rest=rest,
        )
        return _PlannedWatering(plan, plan_key, entries, applied, rest)

    def planned_application_method(
        self, run_key: PlantingRunKey, channel_id: str | None, *, tenant_key: str
    ) -> ApplicationMethod | None:
        """How the plan applies a watering of the channel, or of the whole run, that is confirmed today (#3450).

        ``None`` when the plan does not say: the channel is gone, or nothing is planned for the whole run.
        """
        planned = self._planned_watering(run_key, tenant_key=tenant_key)
        if planned is None:
            return None
        applied = planned.applied
        if channel_id is None:
            return applied.schedule.application_method if applied is not None and applied.schedule is not None else None
        # Today's entry first; a task of an earlier phase names a channel of another entry.
        channels = [
            *(applied.channels if applied is not None else ()),
            *(channel for entry in planned.entries for channel in entry.delivery_channels),
        ]
        return next((channel.application_method for channel in channels if channel.channel_id == channel_id), None)

    def plants_left_out(self, run_key: PlantingRunKey, channel_id: str | None, *, tenant_key: str) -> Collection[str]:
        """The plants a watering of the channel, or of the whole run, that is confirmed today did not reach (#3450)."""
        planned = self._planned_watering(run_key, tenant_key=tenant_key)
        if planned is None:
            return self.get_plan_standing(self.get_run(run_key, tenant_key=tenant_key), tenant_key=tenant_key)[1].dry
        applied = planned.applied or AppliedWatering()
        feeds = applied.task_feeds(channel_id, planned.entries, planned.plan.watering_schedule)
        return planned.rest.left_out(feeds=feeds)

    def _last_watering(
        self,
        run_key: str,
        channel_id: str | None,
        method: ApplicationMethod,
        *,
        tenant_key: str,
        leaving_out: Collection[str],
        entries: Sequence[NutrientPlanPhaseEntry] = (),
    ) -> date | None:
        """The answer the generator of the watering tasks uses, so dates and tasks agree (#3450)."""
        prefix = plan_task_prefix(run_key, channel_id)
        return last_watering(
            last_recorded_watering(
                self._watering_repo, run_key, channel_id, method, tenant_key=tenant_key, leaving_out=leaving_out
            ),
            last_settled_task_date(
                self._task_repo,
                run_key,
                prefix,
                tenant_key=tenant_key,
                other_channels=channels_of_another_kind(entries, method),
            ),
        )

    def get_watering_schedule(self, run_key: PlantingRunKey, days_ahead: int = 14, *, tenant_key: str) -> dict:
        """Get watering schedule calendar for the next N days.

        The dates follow the plan entry that applies today, like the watering tasks (#3450); a later change of phase
        is not predicted. ``tenant_key`` is required and keyword-only: it scopes the run lookup, the plan (#950) and
        the "last watered" probe the projection is anchored on (#927). The repository rejects the empty sentinel, so
        this method cannot be called tenant-blind.
        """
        none: dict[str, Any] = {"run_key": run_key, "has_schedule": False, "dates": []}
        planned = self._planned_watering(run_key, tenant_key=tenant_key)
        if planned is None or planned.applied is None:
            return none
        plan, plan_key, watering = planned.plan, planned.plan_key, planned.applied
        # Projected against the last watering, whose day is a UTC day, so this anchor is UTC too.
        today = today_utc()
        schedule = watering.schedule
        dates = []
        if schedule is not None:
            last_date = self._last_watering(
                run_key,
                None,
                schedule.application_method,
                tenant_key=tenant_key,
                leaving_out=planned.rest.left_out(feeds=None in watering.feeds),
                entries=planned.entries,
            )
            dates = self._schedule_engine.get_next_watering_dates(schedule, today, days_ahead, last_date)
        return {
            "run_key": run_key,
            "has_schedule": True,
            "plan_key": plan_key,
            "plan_name": plan.name,
            "schedule": schedule.model_dump(mode="json") if schedule else None,
            "dates": [d.isoformat() for d in dates],
            "channel_calendars": self._build_channel_calendars(
                run_key, watering, today, days_ahead, tenant_key=tenant_key, rest=planned.rest
            ),
            "times_per_day": schedule.times_per_day if schedule else 1,
        }
