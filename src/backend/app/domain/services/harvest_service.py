from datetime import date, datetime
from uuid import uuid4

from app.common.datetimes import ensure_aware_utc, now_utc
from app.common.enums import TerminationType
from app.common.exceptions import KarenzViolationError
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document
from app.data_access.arango.base_repository import read_all_pages
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.engines.quality_scoring_engine import QualityScoringEngine
from app.domain.engines.readiness_engine import ReadinessEngine
from app.domain.interfaces.harvest_repository import IHarvestRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.models.harvest import (
    HarvestBatch,
    HarvestIndicator,
    HarvestObservation,
    QualityAssessment,
    YieldMetric,
)
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.ipm_service import IpmService


class HarvestService:
    def __init__(
        self,
        repo: IHarvestRepository,
        ipm_service: IpmService,
        readiness_engine: ReadinessEngine,
        quality_engine: QualityScoringEngine,
        plant_repo: IPlantInstanceRepository | None = None,
        run_repo: IPlantingRunRepository | None = None,
        phase_engine: PhaseTransitionEngine | None = None,
    ) -> None:
        self._repo = repo
        self._ipm = ipm_service
        self._readiness = readiness_engine
        self._quality = quality_engine
        # REQ-007 / REQ-003 E5 — the explicit "Ernte abschließen" action ends a
        # plant's lifecycle through the phase engine. Optional so the batch/karenz
        # tests can build the service without them; the complete-* methods raise a
        # clear error if invoked while unwired.
        self._plant_repo = plant_repo
        self._run_repo = run_repo
        self._phase_engine = phase_engine

    # ── Indicators ──

    def list_indicators(self, offset: int = 0, limit: int = 50) -> tuple[list[HarvestIndicator], int]:
        return self._repo.get_all_indicators(offset, limit)

    def list_indicators_window(self, offset: int = 0, limit: int = 50) -> list[HarvestIndicator]:
        """One ``_key``-ordered page of the indicator catalogue without the count query (MT-035, #2131)."""
        return self._repo.list_indicators_window(offset, limit)

    def create_indicator(self, indicator: HarvestIndicator) -> HarvestIndicator:
        return self._repo.create_indicator(indicator)

    def get_indicators_for_species(self, species_key: str) -> list[HarvestIndicator]:
        return self._repo.get_indicators_for_species(species_key)

    # ── Observations ──

    def record_observation(
        self,
        plant_key: str,
        observation: HarvestObservation,
        *,
        tenant_key: str,
    ) -> HarvestObservation:
        """Record a harvest observation about a plant of ``tenant_key`` (#948).

        ``tenant_key`` is required and keyword-only; the repository fails closed
        with 404 for a plant outside it, so an observation can no longer be
        attributed to another tenant's crop — and therefore can no longer move
        that tenant's ``assess_readiness`` verdict, which reads observations back.
        """
        observation.plant_key = plant_key
        return self._repo.create_observation(observation, tenant_key=tenant_key)

    def get_observations(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> tuple[list[HarvestObservation], int]:
        """A plant's harvest observations, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_observations_for_plant(plant_key, offset, limit, tenant_key=tenant_key)

    def get_observations_window(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[HarvestObservation]:
        """One page of a plant's observations without the count query (MT-035, #2131).

        The list route answers a bare array; the ``total`` :meth:`get_observations`
        pays a second scan for was never read there.
        """
        return self._repo.get_observations_for_plant_window(plant_key, offset, limit, tenant_key=tenant_key)

    # ── Readiness Assessment ──

    def assess_readiness(self, plant_key: str, *, tenant_key: str) -> dict:
        """Harvest readiness of a plant of ``tenant_key`` (#927).

        A foreign plant key has no observations to assess and falls through to
        the "immature / score 0" answer rather than reporting on another
        tenant's crop.
        """
        observations = self._repo.get_latest_observations_by_indicator(plant_key, tenant_key=tenant_key)
        if not observations:
            return {
                "overall_score": 0,
                "recommendation": "immature",
                "estimated_days": None,
                "indicators": [],
            }

        indicator_keys = {obs.indicator_key for obs in observations if obs.indicator_key}
        # Build reliability map
        reliabilities: dict[str, float] = {}
        for obs in observations:
            if obs.indicator_key:
                reliabilities[obs.indicator_key] = 0.5  # Default

        # Actual reliability scores from the indicators: read every indicator once.
        # The read used to sit inside a loop over ``indicator_keys`` and fetch one
        # fixed page of 1000 per key; an observed indicator past that page kept the
        # 0.5 default (#2025).
        if indicator_keys:
            for ind in read_all_pages(self._repo.get_all_indicators):
                if ind.key in indicator_keys:
                    reliabilities[ind.key or ""] = ind.reliability_score

        obs_dicts = [
            {
                "indicator_key": obs.indicator_key,
                "ripeness_assessment": obs.ripeness_assessment,
                "days_to_harvest_estimate": obs.days_to_harvest_estimate,
            }
            for obs in observations
        ]
        return self._readiness.assess_readiness(obs_dicts, reliabilities)

    # ── Harvest Batches (with Karenz-Gate) ──

    def list_batches(self, offset: int = 0, limit: int = 50, tenant_key: str = "") -> tuple[list[HarvestBatch], int]:
        return self._repo.get_all_batches(offset, limit, tenant_key=tenant_key)

    def list_batches_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[HarvestBatch]:
        """One ``_key``-ordered page of the tenant's harvest batches without the count query (MT-035, #2131)."""
        return self._repo.list_batches_window(offset, limit, tenant_key=tenant_key)

    def get_batch(self, key: str, tenant_key: str = "") -> HarvestBatch:
        if not tenant_key:
            return self._repo.get_batch_or_raise(key)
        return self._owned_batch(key, tenant_key=tenant_key)

    def _owned_batch(self, key: str, *, tenant_key: str) -> HarvestBatch:
        """The harvest batch ``key`` of ``tenant_key``, or 404 — the load every write starts with (#2107).

        :meth:`get_batch` skips the check for an empty tenant; the writes used to
        call it without one and rely on the router's pre-check (check-then-act).
        """
        return require_owned_document(self._repo.get_batch_or_raise, self._repo, key, tenant_key, "HarvestBatch")

    def create_harvest_batch(self, plant_key: str, batch: HarvestBatch, *, tenant_key: str) -> HarvestBatch:
        """Create a harvest batch of ``tenant_key`` -- enforces Karenz-Gate.

        The tenant is stamped here and an empty one refused (#2107 review SEC-003):
        the Karenz gate, the batch-id lookup and the repository's ``plant_key``
        ownership check all read ``batch.tenant_key``.

        When the caller leaves ``batch_id`` blank a deterministic, collision-free
        identifier is generated so a second batch for the same plant on the same
        day no longer trips the unique ``batch_id`` index (issue #744).
        """
        if not tenant_key:
            raise ValueError("create_harvest_batch is tenant-scoped and requires a non-empty tenant_key (#2107).")
        batch.tenant_key = tenant_key
        batch.plant_key = plant_key
        harvest_date = ensure_aware_utc(batch.harvest_date) or now_utc()
        # The date the Karenz gate checked is the harvest date the row keeps: NFR-011
        # R-16 counts its five years from it, and a batch stored without one could
        # never be purged (/code-review of #1789).
        batch.harvest_date = harvest_date

        # KARENZ-GATE: check safety intervals
        can_harvest, blocking = self._ipm.check_harvest_safety(plant_key, harvest_date, tenant_key=batch.tenant_key)
        if not can_harvest:
            first_blocker = blocking[0]
            raise KarenzViolationError(
                first_blocker["active_ingredient"],
                first_blocker["days_remaining"],
            )

        # batch_id is nullable since the ""->None model normalization; treat
        # None and blank alike and always persist a generated identifier.
        if not (batch.batch_id or "").strip():
            batch.batch_id = self._generate_batch_id(plant_key, harvest_date, tenant_key=batch.tenant_key)

        return self._repo.create_batch(batch)

    def require_karenz_clear(self, plant_keys: list[str], harvest_date: datetime, *, tenant_key: str) -> None:
        """The Karenz gate of :meth:`create_harvest_batch` for every plant of a bed-level harvest.

        Used by the atomic task completion (REQ-053 WP 4.3), which writes the batch inside its own transaction and
        must not bypass the safety interval. A foreign plant answers 404 (``IpmService._require_own_plant``).

        Raises:
            KarenzViolationError: a treatment's safety interval still runs on one of the plants.
        """
        if not tenant_key:
            raise ValueError("require_karenz_clear is tenant-scoped and requires a non-empty tenant_key (#2107).")
        when = ensure_aware_utc(harvest_date) or now_utc()
        for plant_key in plant_keys:
            can_harvest, blocking = self._ipm.check_harvest_safety(plant_key, when, tenant_key=tenant_key)
            if not can_harvest:
                first_blocker = blocking[0]
                raise KarenzViolationError(first_blocker["active_ingredient"], first_blocker["days_remaining"])

    def next_batch_id(
        self, plant_key: str, harvest_date: datetime, *, tenant_key: str, taken: set[str] | None = None
    ) -> str:
        """The generated ``batch_id`` a blank-labelled batch gets, skipping ``taken`` (ids of the same write).

        ``taken`` lets a caller that stores several batches in one transaction keep them apart before any of them
        is in the database; the unique ``(tenant_key, batch_id)`` index stays the backstop against a concurrent race.
        """
        if not tenant_key:
            raise ValueError("next_batch_id is tenant-scoped and requires a non-empty tenant_key (#2107).")
        used = taken if taken is not None else set()
        base = self._generate_batch_id(plant_key, ensure_aware_utc(harvest_date) or now_utc(), tenant_key=tenant_key)
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}-t{suffix}"
            suffix += 1
        used.add(candidate)
        return candidate

    def _generate_batch_id(self, plant_key: str, harvest_date: datetime, *, tenant_key: str) -> str:
        """Build a deterministic, collision-free ``batch_id`` for a blank input.

        Base form is ``HARVEST-<YYYYMMDD>-<plant_key>``. If a batch for the same
        plant already exists on that day, a numeric suffix (``-2``, ``-3`` …) is
        appended until a free identifier is found; an exhausted range falls back
        to a short random suffix. The unique ``(tenant_key, batch_id)`` index stays
        the authoritative backstop against concurrent races (#2065).
        """
        day = harvest_date.strftime("%Y%m%d")
        base = f"HARVEST-{day}-{plant_key or 'unassigned'}"
        if not self._repo.batch_id_exists(base, tenant_key=tenant_key):
            return base
        for suffix in range(2, 1000):
            candidate = f"{base}-{suffix}"
            if not self._repo.batch_id_exists(candidate, tenant_key=tenant_key):
                return candidate
        return f"{base}-{uuid4().hex[:8]}"

    def update_batch(self, key: str, data: dict, *, tenant_key: str) -> HarvestBatch:
        existing = self._owned_batch(key, tenant_key=tenant_key)
        allowed = {
            "harvest_type",
            "wet_weight_g",
            "estimated_dry_weight_g",
            "actual_dry_weight_g",
            "quality_grade",
            "harvester",
            "notes",
        }
        for field, value in data.items():
            if field in allowed:
                setattr(existing, field, value)
        return self._repo.update_batch(key, existing)

    # ── Explicit harvest completion (REQ-007 / REQ-003 E5) ──

    def complete_harvest(
        self,
        plant_key: str,
        *,
        tenant_key: str,
        on_date: date | None = None,
    ) -> PlantInstance:
        """Explicitly finish a plant's harvest and end its lifecycle.

        This is the operator's explicit "done" signal. It transitions the plant
        instance to its terminal ``harvested`` state through the phase engine —
        which freezes the open phase-history entry and sets
        ``termination_type=HARVESTED`` + ``removed_on`` — never a raw state write
        and never a backward transition. Creating harvest batches never
        auto-terminates: partial/multiple harvests (several open batches) stay
        allowed and are independent of this call (Karenz is gated per batch, not
        here). Idempotent: an already-terminated or already-removed plant is
        returned unchanged, so a double-complete cannot re-terminate it.
        """
        if self._plant_repo is None or self._phase_engine is None:
            raise RuntimeError("complete_harvest requires plant_repo and phase_engine to be wired")

        plant = require_owned_document(
            self._plant_repo.get_by_key, self._plant_repo, plant_key, tenant_key, "PlantInstance"
        )

        if plant.termination_type is not None or plant.removed_on is not None:
            return plant

        return self._phase_engine.terminate(plant_key, TerminationType.HARVESTED, on_date=on_date)

    def _owned_plant_or_none(self, plant_key: str, tenant_key: str) -> PlantInstance | None:
        plants = self._plant_repo
        if plants is None:
            return None
        return owned_or_conflict(
            lambda: plants.get_by_key(plant_key),
            lambda: plants.stored_owner(plant_key) == tenant_key,
            entity="PlantInstance",
            key=plant_key,
        )

    def complete_harvest_for_run(
        self,
        run_key: str,
        *,
        tenant_key: str,
        on_date: date | None = None,
    ) -> dict:
        """Explicitly finish a whole run's harvest.

        Terminates every *still-active* instance of the run as ``harvested`` via
        the phase engine. An instance counts as active while neither
        ``removed_on`` nor ``termination_type`` is set; already-terminated or
        removed instances are skipped (no double-/backward transition). Detached
        (standalone) plants are excluded — they are managed on their own path.

        The run's plants come from graph edges, not from the caller: a legacy edge
        to another tenant's plant is skipped, never terminated (#2107). Only the
        run was checked before, so such an edge ended a foreign plant's lifecycle.
        """
        if self._run_repo is None or self._plant_repo is None or self._phase_engine is None:
            raise RuntimeError("complete_harvest_for_run requires run_repo, plant_repo and phase_engine to be wired")

        require_owned_document(self._run_repo.get_or_raise, self._run_repo, run_key, tenant_key, "PlantingRun")

        completed: list[str] = []
        for row in self._run_repo.get_run_plants(run_key, include_detached=False):
            plant_key = row.get("_key") or row.get("key", "")
            if not plant_key:
                continue
            plant = self._owned_plant_or_none(plant_key, tenant_key)
            if plant is None or plant.tenant_key != tenant_key:
                continue
            if plant.termination_type is not None or plant.removed_on is not None:
                continue
            self._phase_engine.terminate(plant_key, TerminationType.HARVESTED, on_date=on_date)
            completed.append(plant_key)

        return {
            "run_key": run_key,
            "completed_count": len(completed),
            "completed_keys": completed,
        }

    # ── Quality Assessment ──

    def create_quality_assessment(
        self, batch_key: str, assessment: QualityAssessment, *, tenant_key: str
    ) -> QualityAssessment:
        self._owned_batch(batch_key, tenant_key=tenant_key)
        assessment.batch_key = batch_key

        score, grade = self._quality.calculate_overall_score(
            assessment.appearance_score,
            assessment.aroma_score,
            assessment.color_score,
            assessment.defects,
        )
        assessment.overall_score = score
        assessment.grade = grade
        return self._repo.create_quality_assessment(assessment)

    def get_quality(self, batch_key: str) -> QualityAssessment | None:
        return self._repo.get_quality_for_batch(batch_key)

    # ── Yield Metrics ──

    def create_yield_metric(self, batch_key: str, metric: YieldMetric, *, tenant_key: str) -> YieldMetric:
        self._owned_batch(batch_key, tenant_key=tenant_key)
        metric.batch_key = batch_key
        return self._repo.create_yield_metric(metric)

    def get_yield(self, batch_key: str) -> YieldMetric | None:
        return self._repo.get_yield_for_batch(batch_key)

    def get_yield_stats(self, species_key: str, days_back: int = 365, *, tenant_key: str) -> dict:
        return self._repo.get_yield_statistics_for_species(species_key, days_back, tenant_key=tenant_key)
