from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog

from app.common.datetimes import today_utc
from app.common.exceptions import NotFoundError, ValidationError
from app.common.log_privacy import loggable_error
from app.common.source_changes import source_change_batch
from app.common.tenant_guard import require_owned_document
from app.common.types import LocationKey, PlantInstanceKey, WateringEventKey
from app.domain.engines.watering_engine import WateringEngine
from app.domain.engines.watering_volume_engine import VolumeSuggestion, WateringVolumeEngine
from app.domain.interfaces.client_watering_repository import IClientWateringRepository
from app.domain.interfaces.fertilizer_repository import IFertilizerRepository
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.task_completion_repository import (
    TransitionContext,
    require_transition,
    without_transaction,
)
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.interfaces.watering_repository import IWateringRepository
from app.domain.models.client_event import ClientEventStamp
from app.domain.models.feeding_event import FeedingEvent
from app.domain.models.watering_event import WateringEvent
from app.domain.services.answer_time import AnswerTime
from app.domain.services.feeding_references import (
    FillEventAnchors,
    require_owned_fill_event,
    require_readable_nutrient_plan,
)
from app.domain.services.fertilizer_references import assert_fertilizers_visible
from app.domain.services.phase_target_service import PhaseTargetService
from app.domain.services.run_watering_history import answer_tasks_of_the_run
from app.domain.services.run_watering_once import Answer, claim_client_event, confirm_once, stamp_fields
from app.domain.services.species_visibility import readable_cultivar, readable_species
from app.domain.services.watering_care_confirmation import (
    confirm_care_of_watered_plants,
    prepare_care_of_watered_plants,
)
from app.domain.services.watering_confirmation_scope import (
    PlannedMethod,
    PlantsLeftOut,
    answering_for_the_run,
    confirmed_channel,
    confirmed_method,
    own_run_plants,
    own_task_or_none,
    readable_run_plan,
    require_channel_of_the_plan,
    require_confirmable_run,
    require_open_task,
    require_run_as_read,
    watered_run_plants,
)

if TYPE_CHECKING:
    from app.domain.services.care_reminder_service import CareReminderService

logger = structlog.get_logger(__name__)

# ── Soil-moisture sensor override (REQ-005) ────────────────────────────────
# The metric_type a soil-moisture sensor is registered under (free-form on the
# Sensor model). A live reading for the plant's location beats the static default.
SOIL_MOISTURE_METRIC = "soil_moisture"
# Volumetric water content (% VWC) thresholds. At/above WET the root zone is
# saturated → suppress the event; at/below DRY the full recommended volume stands;
# in between the volume scales linearly. Deliberately conservative — the override
# only ever *reduces* volume, so the waterlogging cap remains the upper bound.
_SENSOR_WET_MOISTURE_PCT = 70.0
_SENSOR_DRY_MOISTURE_PCT = 30.0


class WateringService:
    def __init__(
        self,
        repo: IWateringRepository,
        engine: WateringEngine,
        site_repo: ISiteRepository,
        run_repo=None,
        task_repo: ITaskRepository | None = None,
        feeding_repo=None,
        nutrient_plan_repo=None,
        care_repo=None,
        volume_engine: WateringVolumeEngine | None = None,
        plant_repo=None,
        species_repo=None,
        substrate_repo=None,
        lifecycle_repo=None,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
        sensor_service=None,
        irrigation_demand_repo=None,
        fertilizer_repo: IFertilizerRepository | None = None,
        fill_event_anchors: FillEventAnchors | None = None,
        planned_method: PlannedMethod | None = None,
        left_out: PlantsLeftOut | None = None,
        client_waterings: IClientWateringRepository | None = None,
        care_service: CareReminderService | None = None,
        phase_targets: PhaseTargetService | None = None,
    ) -> None:
        require_transition(care_service, repo, missing="care_service", service="WateringService")
        # The phase's targets as they apply in the garden (REQ-003 §3a, #3460).
        self._phase_targets = phase_targets
        self._repo = repo
        self._client_waterings = client_waterings
        # The plants of the run no plan waters now (#3450).
        self._left_out = left_out
        # How the run's plan applies what is confirmed (#3450).
        self._planned_method = planned_method
        # #1872 C6: a fill event's tenant is its tank's.
        self._fill_event_anchors = fill_event_anchors
        self._fertilizer_repo = fertilizer_repo
        self._engine = engine
        self._site_repo = site_repo
        self._run_repo = run_repo
        self._task_repo = task_repo
        self._feeding_repo = feeding_repo
        self._nutrient_plan_repo = nutrient_plan_repo
        self._care_repo = care_repo
        self._care_service = care_service
        self._volume_engine = volume_engine or WateringVolumeEngine()
        self._plant_repo = plant_repo
        self._species_repo = species_repo
        self._substrate_repo = substrate_repo
        self._lifecycle_repo = lifecycle_repo
        self._phase_seq_repo = phase_seq_repo
        self._sensor_service = sensor_service
        self._irrigation_demand_repo = irrigation_demand_repo

    # ── Create ─────────────────────────────────────────────────────────

    def create_event(self, event: WateringEvent, *, tenant_key: str) -> dict:
        """Create a watering event of ``tenant_key`` and return it with any warnings.

        A ``fertilizers_used`` line's ``product_key`` must name a fertilizer the
        event's tenant can see (#1713); a line without one is a free-text product
        and references nothing.

        The tenant is stamped here, not trusted from the model, and an empty one is
        refused (#2107): every reference check below reads ``event.tenant_key``.
        """
        if not tenant_key:
            raise ValueError("create_event is tenant-scoped and requires a non-empty tenant_key (#2107).")
        event.tenant_key = tenant_key
        if not event.plant_keys:
            reason = "A watering event needs at least one plant."
            raise ValidationError(
                reason, details=[{"field": "plant_keys", "reason": reason, "code": "WATERING_WITHOUT_PLANTS"}]
            )
        assert_fertilizers_visible(
            self._fertilizer_repo,
            (f.product_key for f in event.fertilizers_used),
            tenant_key=event.tenant_key,
            field="fertilizers_used",
            owner="WateringService",
        )
        # The stored references under the event's tenant (#1872 C6, C7).
        if event.tank_fill_event_key:
            require_owned_fill_event(self._fill_event_anchors, event.tank_fill_event_key, event.tenant_key)
        if event.nutrient_plan_key:
            require_readable_nutrient_plan(self._nutrient_plan_repo, event.nutrient_plan_key, event.tenant_key)
        # Look up irrigation system from the first plant's placement
        irrigation_system = None
        first_plant_key = event.plant_keys[0]
        # The event carries the creating tenant (stamped by the endpoint); the
        # slot lookup is tenant-scoped since #927.
        slot = self._slot_for_plant(first_plant_key, event.tenant_key)
        if slot is not None:
            location = self._site_repo.get_location_by_key(slot.location_key)
            if location is not None:
                irrigation_system = location.irrigation_system

        warnings = self._engine.validate_and_warn(event, irrigation_system)
        created = self._repo.create(event)
        return {"event": created, "warnings": warnings}

    # ── Read ───────────────────────────────────────────────────────────

    def get_event(self, key: WateringEventKey, tenant_key: str = "") -> WateringEvent:
        if not tenant_key:
            return self._repo.get_or_raise(key)
        return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "WateringEvent")

    def list_events(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str = "",
    ) -> tuple[list[WateringEvent], int]:
        return self._repo.get_all(offset, limit, tenant_key=tenant_key)

    def list_events_window(
        self,
        *,
        tenant_key: str,
        offset: int = 0,
        limit: int = 50,
        after: str | None = None,
    ) -> list[WateringEvent]:
        """One ``_key``-ordered page of the tenant's watering events without the count query (MT-035, #2131).

        The list route answers a bare array, so the ``total`` :meth:`list_events` pays a
        second scan for is never read; ``after`` pages by keyset instead of offset.
        """
        return self._repo.list_window(offset=offset, limit=limit, tenant_key=tenant_key, after=after)

    def get_by_plant(
        self,
        plant_key: PlantInstanceKey,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringEvent]:
        """A plant's watering events, scoped to ``tenant_key`` (#927).

        ``plant_key`` arrives straight from the URL and is never resolved against
        the caller's tenant here — the repository's tenant predicate is what makes
        a foreign key return an empty list instead of another tenant's history.
        """
        return self._repo.get_by_plant(plant_key, offset, limit, tenant_key=tenant_key)

    def get_by_location(
        self,
        location_key: LocationKey,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringEvent]:
        """A location's watering events, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_by_location(location_key, offset, limit, tenant_key=tenant_key)

    def get_stats(self, location_key: LocationKey, *, tenant_key: str) -> dict:
        """A location's watering statistics, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_stats_by_location(location_key, tenant_key=tenant_key)

    # ── Confirm / Quick-confirm ─────────────────────────────────────────

    @source_change_batch()
    def confirm_watering(
        self,
        run_key: str,
        task_key: str,
        measured_ec: float | None = None,
        measured_ph: float | None = None,
        volume_liters: float | None = None,
        overrides: dict | None = None,
        channel_id: str | None = None,
        *,
        tenant_key: str,
        user_key: str,
        client_event_id: UUID | None = None,
    ) -> dict:
        """Confirm a scheduled watering task: create WateringEvent + FeedingEvents, complete task.

        ``tenant_key`` is the confirming request's tenant (#951) and is stamped
        onto **both** the ``WateringEvent`` and the derived ``FeedingEvent``s.
        Neither carried it before: both models default the field to ``""`` and
        ``BaseArangoRepository.create`` does not stamp it afterwards.

        That was invisible while nothing filtered on the field. #947 correctly
        added the predicate to ``get_by_plant``, ``get_by_location`` and
        ``get_stats_by_location``, at which point every row this live UI path
        produces — ``WateringConfirmDialog``, ``PlantingRunDetailPage`` — would
        have dropped out of all three reads. The twin
        ``WateringLogService.confirm_watering`` was given the same treatment under
        #580; this one was simply missed, and nothing noticed because no read
        filtered. Migration ``v0034`` repairs the rows already written.

        ``user_key`` is the caller, stored on both as the one who did the work; it has no default, so no path can
        forget it.

        With a ``client_event_id`` the same request is stored once, however often it is sent (:func:`confirm_once`).
        """
        time = AnswerTime("run_watering")  # one bound for all attempts of this request
        return confirm_once(
            self._client_waterings,
            client_event_id,
            {
                "run": run_key,
                "task": task_key,
                "channel": channel_id,
                "ec": measured_ec,
                "ph": measured_ph,
                "volume": volume_liters,
                "overrides": overrides,
            },
            collection="watering_events",
            tenant_key=tenant_key,
            user_key=user_key,
            store=lambda stamp: self._store_confirmed_watering(
                run_key,
                task_key,
                measured_ec,
                measured_ph,
                volume_liters,
                overrides,
                channel_id,
                tenant_key=tenant_key,
                user_key=user_key,
                stamp=stamp,
                time=time,
            ),
            answer=lambda stored: {
                "watering_event_key": stored.key,
                "feeding_events_created": stored.fed_plants,
                "task_completed": stored.closed_task,
                "warnings": [],
            },
        )

    def _store_confirmed_watering(
        self,
        run_key: str,
        task_key: str,
        measured_ec: float | None,
        measured_ph: float | None,
        volume_liters: float | None,
        overrides: dict[str, Any] | None,
        channel_id: str | None,
        *,
        tenant_key: str,
        user_key: str,
        stamp: ClientEventStamp | None,
        time: AnswerTime,
    ) -> Answer:
        """:meth:`confirm_watering` once: read everything, then store it in one transaction."""
        if self._run_repo is None or self._task_repo is None:
            raise ValueError("confirm_watering requires run_repo and task_repo")
        # Everything is read before the transaction (F-9): the documents are locked in it.
        with answering_for_the_run(run_key):
            # The run comes from the request body: resolve it under the tenant before
            # anything is read through it or written (#1864 sweep, L8).
            run = require_confirmable_run(self._run_repo, run_key, tenant_key=tenant_key)

            # The task is resolved before anything stores its key (security review of
            # #1872, S1): only the tenant's own task is completed *and recorded*; any
            # other value (a foreign key, or the date the schedule UI sends) is kept
            # off the event, the log and the confirmations.
            task_doc = own_task_or_none(self._task_repo, task_key, tenant_key=tenant_key)
            require_open_task(task_doc)
            own_task_key = task_key if task_doc else None
            # A plan task names its channel; the caller need not.
            task_channel = confirmed_channel(task_doc, run_key)

            # The run's plan only when the tenant may read it (#2107 review SEC-002):
            # an unreadable plan is no plan — its schedule and key are not used.
            plan_key, plan = readable_run_plan(self._run_repo, self._nutrient_plan_repo, run_key, tenant_key=tenant_key)
            watering_schedule = getattr(plan, "watering_schedule", None) if plan is not None else None
            # A task keeps the channel it was made for, even when that has left the plan since.
            if channel_id and channel_id != task_channel:
                require_channel_of_the_plan(self._nutrient_plan_repo, plan_key, channel_id)
            channel_id = channel_id or task_channel

            # The run's own plants only: a legacy edge to another tenant's plant is
            # left out of the event/log and of every derived write (SEC-001 sweep).
            plants = own_run_plants(self._run_repo, run_key, tenant_key=tenant_key)
            plants = watered_run_plants(plants, self._left_out, run_key, channel_id, tenant_key=tenant_key)
            plant_keys = [p["_key"] for p in plants if p.get("_key")]
            if not plant_keys:
                reason = "No plant of this planting run was watered: none is active, or all were left out."
                raise ValidationError(
                    reason, details=[{"field": "run_key", "reason": reason, "code": "RUN_WITHOUT_ACTIVE_PLANTS"}]
                )
            application_method = confirmed_method(
                self._planned_method, watering_schedule, run_key, channel_id, tenant_key=tenant_key
            )
            now = datetime.now(UTC)
            confirmations = prepare_care_of_watered_plants(
                plants,
                tenant_key=tenant_key,
                care_repo=self._care_repo,
                care_service=self._care_service,
                confirmed_at=now,
                task_key=own_task_key,
            )

        # Create watering event
        event = WateringEvent(
            tenant_key=tenant_key,
            performed_by_user_key=user_key,
            watered_at=now,
            application_method=application_method,
            volume_liters=volume_liters or 1.0,
            plant_keys=plant_keys,
            nutrient_plan_key=plan_key,
            measured_ec=measured_ec,
            measured_ph=measured_ph,
            task_key=own_task_key,
            channel_id=channel_id,
        )
        # A run with a plan is fed: one feeding event per plant
        feedings = [
            FeedingEvent(
                tenant_key=tenant_key,
                performed_by_user_key=user_key,
                plant_key=plant_key,
                timestamp=now,
                application_method=application_method,
                volume_applied_liters=volume_liters or 1.0,
                channel_id=channel_id,
            )
            for plant_key in (plant_keys if self._feeding_repo and plan else [])
        ]
        with (
            answering_for_the_run(run_key),
            self._transition(tenant_key=tenant_key, plants=len(plant_keys), time=time) as context,
        ):
            claim_client_event(context, stamp, tenant_key=tenant_key)
            require_run_as_read(context, run, plants, tenant_key=tenant_key)
            answered = answer_tasks_of_the_run(
                context, task_doc, run_key, channel_id, tenant_key=tenant_key, watered_at=now
            )
            created_event = context.watering_events.create(
                event.model_copy(update=stamp_fields(stamp, closed_task=bool(answered)))
            )
            if feedings:
                context.feeding_events.create_many(
                    [feeding.model_copy(update={"watering_event_key": created_event.key}) for feeding in feedings]
                )
            confirm_care_of_watered_plants(
                context,
                confirmations,
                application_method,
                care_service=self._care_service,
                answered=answered,
                tenant_key=tenant_key,
                confirmed_at=now,
            )

        return {
            "watering_event_key": created_event.key or "",
            "feeding_events_created": len(feedings),
            "task_completed": bool(answered),
            "warnings": [],
        }

    def _transition(
        self, *, tenant_key: str, plants: int, time: AnswerTime
    ) -> AbstractContextManager[TransitionContext]:
        """The one transaction of the confirmation (F-9); its time grows with the plants."""
        time.require_time_to_store()
        if self._care_service is not None:
            return self._care_service.transition(
                tenant_key=tenant_key,
                answers=plants,
                spent_seconds=time.spent(),
                watering_events=self._repo,
                feeding_events=self._feeding_repo,
            )
        return without_transaction(
            tasks=self._task_repo,
            care=self._care_repo,
            watering_events=self._repo,
            feeding_events=self._feeding_repo,
        )

    def quick_confirm_watering(
        self,
        run_key: str,
        task_key: str,
        *,
        channel_id: str | None = None,
        tenant_key: str,
        user_key: str,
        client_event_id: UUID | None = None,
    ) -> dict:
        """Quick confirm using plan defaults — no overrides."""
        return self.confirm_watering(
            run_key,
            task_key,
            channel_id=channel_id,
            tenant_key=tenant_key,
            user_key=user_key,
            client_event_id=client_event_id,
        )

    # ── Volume suggestion ─────────────────────────────────────────────

    def suggest_volume(
        self,
        plant_key: PlantInstanceKey,
        reference_date: date | None = None,
        hemisphere: str = "north",
        et_net_demand_ml: float | None = None,
        *,
        tenant_key: str,
    ) -> VolumeSuggestion:
        """Suggest a watering volume for a plant based on its phase, species, substrate, and container.

        ``tenant_key`` is required and keyword-only (#952). It has to be the
        *caller's* verified tenant, not the record's. Before this fix the method
        took no tenant at all: it loaded the plant straight from the URL key and
        then fed ``plant.tenant_key`` into the reads #947 had just scoped, so the
        filter compared the record's tenant with itself. A tautology is not a
        filter — ``GET /t/{slug}/plant-instances/{plant_key}/watering-volume-suggestion``
        answered 200 for a foreign key, with a recommendation and ``adjustments``
        notes derived from the other tenant's plant, substrate and sensor data.

        ``_get_plant`` now resolves the plant through ``verify_tenant_ownership``,
        so a foreign key is a 404 before any of that runs, and the tenant handed
        to the scoped reads below is the one the caller was authenticated for.
        This is the shape ``PlantInstanceService.remove_plant`` already uses:
        ``plant.tenant_key`` is read only *after* the ownership check, by which
        point it is equal to the caller's anyway.

        Gathers all relevant data from repositories and delegates to WateringVolumeEngine,
        then applies the REQ-005/037 override precedence — ``ET/sensor > static default``,
        with the ``waterlogging_tolerance`` cap (applied inside the resolver) as the
        upper bound:

        * ``et_net_demand_ml`` is the **REQ-037 evapotranspiration seam** — a computed
          net irrigation demand (ml) that, when supplied, replaces the static per-event
          volume. When it is ``None`` and an irrigation-demand repository is wired, the
          latest materialised :class:`IrrigationDemand` for the plant's run is resolved
          and its recommended volume is split across the run's active plants (REQ-037).
          A capped demand of ``0`` means "rain covered it — irrigate nothing".
        * a live soil-moisture sensor reading for the plant's location (REQ-005) scales
          the recommended volume down when the root zone is already wet.
        """

        plant = self._get_plant(plant_key, tenant_key)
        # Live fallback, not dead code: ``reference_date`` is an optional query
        # parameter on ``GET …/watering-volume-suggestion`` and is ``None`` on
        # every call that omits it. UTC per §12a — the date drives the seasonal
        # adjustment that the ET/sensor overrides (UTC-stamped) are blended with.
        ref_date = reference_date or today_utc()

        # Gather species watering guide + root-zone waterlogging tolerance
        species_vol_min: int | None = None
        species_vol_max: int | None = None
        species_seasonal: list[dict] | None = None
        waterlogging_tolerance: str | None = None
        if self._species_repo and plant.species_key:
            species = readable_species(self._species_repo, plant.species_key, tenant_key)
            if species:
                waterlogging_tolerance = getattr(species, "waterlogging_tolerance", None)
                # Check cultivar override first
                guide = None
                if plant.cultivar_key:
                    # A stored key is no proof of read access (#3254): the watering guide of another
                    # tenant's private cultivar does not shape this tenant's suggestion.
                    cultivar = readable_cultivar(self._species_repo, plant.cultivar_key, tenant_key)
                    if cultivar and cultivar.watering_guide_override:
                        guide = cultivar.watering_guide_override
                if guide is None and species.watering_guide:
                    guide = species.watering_guide
                if guide:
                    species_vol_min = guide.volume_ml_min
                    species_vol_max = guide.volume_ml_max
                    species_seasonal = (
                        [adj.model_dump() for adj in guide.seasonal_adjustments] if guide.seasonal_adjustments else None
                    )

        # Gather substrate properties
        water_retention = None
        water_holding_capacity = None
        irrigation_strategy = None
        substrate_type = plant.substrate_type_override
        if self._substrate_repo and plant.substrate_key:
            substrate = self._substrate_repo.get_substrate_by_key(plant.substrate_key)
            if substrate:
                substrate_type = substrate_type or substrate.type
                water_retention = substrate.water_retention
                water_holding_capacity = substrate.water_holding_capacity_percent
                irrigation_strategy = substrate.irrigation_strategy

        # Gather phase requirement profile — prefer PhaseSequence, fallback to LifecycleConfig
        phase_name: str | None = None
        phase_irrigation_vol: int | None = None
        if plant.current_phase_key:
            resolved_from_seq = False

            # Try PhaseSequence first: current_phase_key may be a PhaseSequenceEntry key
            if self._phase_seq_repo:
                entry = self._phase_seq_repo.get_entry_by_key(plant.current_phase_key)
                if entry:
                    # The key is an entry's: whether or not its definition exists, it names no growth phase (#3477).
                    resolved_from_seq = True
                    defn = self._phase_seq_repo.get_definition_by_key(entry.phase_definition_key)
                    if defn:
                        phase_name = defn.name

            # Fallback to LifecycleConfig
            if not resolved_from_seq and self._lifecycle_repo:
                lifecycle_repo: IPhaseRepository = self._lifecycle_repo
                growth_phase = lifecycle_repo.get_phase_by_key(plant.current_phase_key)
                if growth_phase:
                    phase_name = growth_phase.name
                if growth_phase and self._phase_targets is not None:
                    req_profile = self._phase_targets.resolve(
                        growth_phase,
                        species_key=plant.species_key,
                        phase_name=growth_phase.name,
                        tenant_key=tenant_key,
                    ).requirement
                    if req_profile and req_profile.irrigation_volume_ml_per_plant > 0:
                        phase_irrigation_vol = req_profile.irrigation_volume_ml_per_plant

        suggestion = self._volume_engine.suggest_volume(
            container_volume_liters=plant.container_volume_liters,
            substrate_type=substrate_type,
            water_retention=water_retention,
            water_holding_capacity_percent=water_holding_capacity,
            irrigation_strategy=irrigation_strategy,
            phase_name=phase_name,
            phase_irrigation_volume_ml=phase_irrigation_vol,
            species_volume_ml_min=species_vol_min,
            species_volume_ml_max=species_vol_max,
            species_seasonal_adjustments=species_seasonal,
            waterlogging_tolerance=waterlogging_tolerance,
            reference_date=ref_date,
            hemisphere=hemisphere,
        )

        # ── ET override (REQ-037 seam) — beats the static default when supplied ──
        if et_net_demand_ml is None:
            et_net_demand_ml = self._latest_irrigation_demand_ml(plant, tenant_key)
        if et_net_demand_ml is not None and et_net_demand_ml >= 0:
            suggestion = self._apply_volume_override(
                suggestion,
                new_volume_ml=et_net_demand_ml,
                source="evapotranspiration_demand",
                note=f"et_net_demand={round(et_net_demand_ml)}ml",
                allow_zero=True,  # an ET demand of 0 means "irrigate nothing", not 10 ml
            )

        # ── Live soil-moisture sensor override (REQ-005) — reduces when wet ──
        moisture = self._latest_soil_moisture_percent(plant_key, tenant_key)
        if moisture is not None:
            factor = self._moisture_volume_factor(moisture)
            if factor < 1.0:
                suggestion = self._apply_volume_override(
                    suggestion,
                    new_volume_ml=suggestion.volume_ml * factor,
                    source="sensor_soil_moisture",
                    note=f"soil_moisture={round(moisture)}%→x{factor:.2f}",
                    allow_zero=True,
                )

        return suggestion

    # ── Override helpers (REQ-005/037) ─────────────────────────────────────

    def _latest_irrigation_demand_ml(self, plant, tenant_key: str) -> float | None:  # noqa: ANN001 — PlantInstance
        """Per-plant ET net demand (ml) from the latest run-level IrrigationDemand.

        Resolves the plant's most recent planting run, reads the latest materialised
        :class:`IrrigationDemand` for it and splits the run's recommended volume
        (litres for the whole growing area) evenly across the run's active plants.
        Returns ``None`` when no repo/run/demand is available — the caller then keeps
        the static recommendation. A capped demand of ``0`` returns ``0.0`` (suppress).

        ``tenant_key`` is the caller's, passed in rather than read off ``plant``
        (#952): taking it from the record would make the demand lookup's tenant
        filter compare the record with itself.
        """
        if self._irrigation_demand_repo is None or self._run_repo is None or not tenant_key:
            return None
        plant_key = plant.key if hasattr(plant, "key") else None
        if not plant_key:
            return None
        try:
            runs = self._run_repo.get_runs_for_plant(plant_key, include_detached=False)
        except Exception as exc:  # noqa: BLE001 — never fail volume suggestion on lookup error
            logger.warning("irrigation_demand_run_lookup_failed", plant_key=plant_key, error=loggable_error(exc))
            return None
        for run in runs:
            if not run.key:
                continue
            # Up to today (UTC) only, and never a look-ahead record (REQ-037 §3.3): a following day is no
            # "latest demand", not even once its date has become today and the day's computation has not run.
            demand = self._irrigation_demand_repo.get_latest_for_run(run.key, tenant_key, on_or_before=today_utc())
            if demand is None:
                continue
            plants = self._run_repo.get_run_plants(run.key, include_detached=False)
            plant_count = max(1, len([p for p in plants if p.get("_key")]))
            per_plant_liters = demand.recommended_volume_liters / plant_count
            return per_plant_liters * 1000.0
        return None

    def _slot_for_plant(self, plant_key: PlantInstanceKey, tenant_key: str):  # type: ignore[no-untyped-def]
        """Tenant-scoped ``placed_in`` lookup, or ``None`` without a tenant (#927).

        The repository rejects the empty ``tenant_key`` sentinel, so a plant whose
        tenant could not be established resolves to "no slot" — the same answer an
        unplaced plant gives — rather than to an unscoped traversal.
        """
        if not tenant_key:
            return None
        return self._site_repo.get_slot_for_plant(plant_key, tenant_key=tenant_key)

    def _latest_soil_moisture_percent(self, plant_key: PlantInstanceKey, tenant_key: str) -> float | None:
        """Latest live soil-moisture reading (% VWC) for the plant's location, or None.

        Resolves plant → slot → location, finds a ``soil_moisture`` sensor there and
        read-throughs its live Home Assistant state (REQ-005 semi-automatic tier).
        Returns None when no sensor service, location, sensor, or live value is available
        — the caller then falls back to the static recommendation.

        Reads the **derived single-value view** on purpose (Issue #977): a volume
        suggestion needs one number, and "what is the moisture right now" is best
        answered by the probe that reported most recently. Where a bed carries
        several probes, all of them remain in the live state's ``readings`` map;
        picking a different one (the driest, say) would be a product decision
        about watering, not a consequence of this lookup.
        """
        if self._sensor_service is None:
            return None
        slot = self._slot_for_plant(plant_key, tenant_key)
        if slot is None or not getattr(slot, "location_key", None):
            return None
        try:
            sensors = self._sensor_service.get_sensors_for_location(slot.location_key)
        except Exception as exc:
            # Don't fail the volume suggestion on a sensor-lookup error — fall back to
            # the static recommendation, but log so a real outage is distinguishable
            # from "location has no soil-moisture sensor".
            logger.warning(
                "soil_moisture_sensor_lookup_failed",
                plant_key=plant_key,
                location_key=slot.location_key,
                error=loggable_error(exc),
            )
            return None
        moisture_sensors = [
            s for s in sensors if s.metric_type == SOIL_MOISTURE_METRIC and getattr(s, "is_active", True)
        ]
        if not moisture_sensors:
            return None
        live = self._sensor_service.get_live_state_for_sensors(moisture_sensors, tenant_key=tenant_key)
        entry = (live.get("values") or {}).get(SOIL_MOISTURE_METRIC)
        value = entry.get("value") if entry else None
        # Avoid a tuple-except (a known ruff-format 0.15.x mangling trap) — narrow by type.
        if isinstance(value, bool):
            return None
        if isinstance(value, int | float):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None
        return None

    @staticmethod
    def _moisture_volume_factor(moisture_percent: float) -> float:
        """Map a soil-moisture reading (% VWC) to a volume factor in [0, 1]."""
        if moisture_percent >= _SENSOR_WET_MOISTURE_PCT:
            return 0.0
        if moisture_percent <= _SENSOR_DRY_MOISTURE_PCT:
            return 1.0
        span = _SENSOR_WET_MOISTURE_PCT - _SENSOR_DRY_MOISTURE_PCT
        return (_SENSOR_WET_MOISTURE_PCT - moisture_percent) / span

    @staticmethod
    def _apply_volume_override(
        suggestion: VolumeSuggestion,
        *,
        new_volume_ml: float,
        source: str,
        note: str,
        allow_zero: bool = False,
    ) -> VolumeSuggestion:
        """Return a copy of the suggestion with an override applied to the volume.

        Scales min/max by the same ratio so the range keeps its shape, records the
        override in ``adjustments`` and re-labels ``source`` so the API surfaces which
        input drove the recommendation.
        """
        floor = 0 if allow_zero else 10
        new_ml = max(floor, round(new_volume_ml))
        prev_ml = suggestion.volume_ml
        scale = (new_ml / prev_ml) if prev_ml > 0 else 1.0
        return suggestion.model_copy(
            update={
                "volume_ml": new_ml,
                "volume_ml_min": max(floor, round(suggestion.volume_ml_min * scale)),
                "volume_ml_max": max(floor, round(suggestion.volume_ml_max * scale)),
                "source": source,
                "adjustments": [*suggestion.adjustments, note],
            }
        )

    def _get_plant(self, plant_key: PlantInstanceKey, tenant_key: str):
        """Look up a plant instance **of the caller's tenant** (#952).

        The key comes straight from a URL, so the ownership check has to happen
        here rather than being assumed. ``verify_tenant_ownership`` raises
        :class:`NotFoundError` → HTTP 404 for a foreign plant, never 403: a 403
        would confirm that the plant exists in another tenant.
        """
        if self._plant_repo is None:
            raise NotFoundError("PlantInstance", plant_key)
        plants = self._plant_repo
        return require_owned_document(plants.get_by_key, plants, plant_key, tenant_key, "PlantInstance")
