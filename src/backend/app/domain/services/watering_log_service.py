from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.common.datetimes import as_utc
from app.common.exceptions import ValidationError
from app.common.source_changes import source_change_batch
from app.common.stored_documents import naming_what_it_was_needed_for
from app.common.tenant_guard import require_owned_document
from app.domain.engines.nutrient_engine import RunoffAnalyzer
from app.domain.engines.watering_engine import WateringEngine
from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
from app.domain.interfaces.client_watering_repository import IClientWateringRepository
from app.domain.interfaces.fertilizer_repository import IFertilizerRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.task_completion_repository import (
    TransitionContext,
    require_transition,
    without_transaction,
)
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.interfaces.watering_log_repository import IWateringLogRepository
from app.domain.models.client_event import ClientEventStamp
from app.domain.models.watering_log import (
    WateringLog,
    WateringLogFertilizer,
    find_watering_log_violations,
)
from app.domain.services.answer_time import AnswerTime
from app.domain.services.feeding_references import (
    FillEventAnchors,
    require_owned_fill_event,
    require_readable_nutrient_plan,
)
from app.domain.services.fertilizer_references import assert_fertilizers_visible
from app.domain.services.location_ownership import resolve_owned_slot
from app.domain.services.run_watering_history import answer_tasks_of_the_run
from app.domain.services.run_watering_once import Answer, claim_client_event, confirm_once, stamp_fields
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
    from app.domain.services.care_reminder_service import CareAnswer, CareAnswered, CareReminderService


class WateringLogService:
    def __init__(
        self,
        repo: IWateringLogRepository,
        engine: WateringEngine,
        site_repo: ISiteRepository,
        run_repo: IPlantingRunRepository | None = None,
        task_repo: ITaskRepository | None = None,
        nutrient_plan_repo: INutrientPlanRepository | None = None,
        care_repo: ICareReminderRepository | None = None,
        care_service: CareReminderService | None = None,
        fertilizer_repo: IFertilizerRepository | None = None,
        fill_event_anchors: FillEventAnchors | None = None,
        planned_method: PlannedMethod | None = None,
        left_out: PlantsLeftOut | None = None,
        client_waterings: IClientWateringRepository | None = None,
    ) -> None:
        require_transition(care_service, repo, missing="care_service", service="WateringLogService")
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
        self._nutrient_plan_repo = nutrient_plan_repo
        self._care_repo = care_repo
        self._care_service = care_service
        self._runoff_analyzer = RunoffAnalyzer()

    # ── CRUD ─────────────────────────────────────────────────────────────

    @source_change_batch()
    def create_log(self, log: WateringLog, *, tenant_key: str) -> dict:
        """Create a watering log of ``tenant_key`` and return it with any warnings.

        Every ``fertilizers_used`` key must name a fertilizer the log's tenant can
        see — own or global — or the log is refused with 422 before anything is
        written (#1713).

        The tenant is stamped here rather than trusted from the model (#2107): every
        reference check below and the care-state block read ``log.tenant_key``, and
        an empty one would have resolved nothing as the caller's.
        """
        if not tenant_key:
            raise ValueError("create_log is tenant-scoped and requires a non-empty tenant_key (#2107).")
        time = AnswerTime("watering_log")
        log.tenant_key = tenant_key
        log.logged_at = as_utc(log.logged_at)  # compared with stored instants below
        self._assert_fertilizers_visible(log)
        # The stored references under the log's tenant (#1872 C6, C7).
        with naming_what_it_was_needed_for("the watering log"):
            if log.tank_fill_event_key:
                require_owned_fill_event(self._fill_event_anchors, log.tank_fill_event_key, log.tenant_key)
            if log.nutrient_plan_key:
                require_readable_nutrient_plan(self._nutrient_plan_repo, log.nutrient_plan_key, log.tenant_key)
        # Every slot under the log's tenant, before anything is read through it
        # or written (#1871 B4): the slots were taken as given — LOG_SLOT edges to
        # any tenant's slots, and the first one's location, read unscoped, shaped
        # the warnings (an oracle). resolve_owned_slot answers 404 alike for a
        # foreign and an unknown slot.
        with naming_what_it_was_needed_for("the watering log"):
            owned = [resolve_owned_slot(self._site_repo, key, log.tenant_key) for key in log.slot_keys]
        irrigation_system = owned[0][1].irrigation_system if owned else None

        # Reuse WateringEngine for validation
        plant_keys = log.plant_keys if log.plant_keys else ["_compat"]
        from app.domain.models.watering_event import WateringEvent

        compat_event = WateringEvent(
            watered_at=log.logged_at,
            application_method=log.application_method,
            volume_liters=log.volume_liters,
            plant_keys=plant_keys,
        )
        warnings = self._engine.validate_and_warn(compat_event, irrigation_system)

        if self._care_service is None:
            return {"log": self._repo.create(log), "warnings": warnings}
        # The entry answers the watering reminder of each of its plants exactly like ticking the task off (#548), in
        # one transaction with the log (F-9). A plant that is missing, belongs to another tenant (SEC-001) or has no
        # care profile is passed over without a word: nothing about it is written, and nothing is disclosed.
        care = self._care_service.for_one_action()
        log.logged_at = log.logged_at or datetime.now(UTC)
        prepared = [
            self._prepare_answer(care, log, plant_key, tenant_key=tenant_key, time=time)
            for plant_key in sorted(set(log.plant_keys) - {"_compat"})
        ]
        answers = [answer for answer in prepared if answer is not None]
        with care.transition(
            tenant_key=tenant_key,
            answers=len(answers),
            spent_seconds=time.spent(),
            watering_logs=self._repo,
        ) as context:
            created = context.watering_logs.create(log)
            answered = [
                self._write_answer(care, context, answer, tenant_key=tenant_key, log_key=created.key)
                for answer in answers
            ]
        for each in answered:
            care.learn_from(each, tenant_key=tenant_key)

        return {"log": created, "warnings": warnings}

    @staticmethod
    def _prepare_answer(
        care: CareReminderService, log: WateringLog, plant_key: str, *, tenant_key: str, time: AnswerTime
    ) -> CareAnswer | None:
        time.require_time_to_store()
        with naming_what_it_was_needed_for(f"the watering of plant '{plant_key}'"):
            return care.prepare_watering_log_answer(plant_key, log, tenant_key=tenant_key)

    @staticmethod
    def _write_answer(
        care: CareReminderService,
        context: TransitionContext,
        answer: CareAnswer,
        *,
        tenant_key: str,
        log_key: str | None,
    ) -> CareAnswered:
        with naming_what_it_was_needed_for(f"the watering of plant '{answer.confirmation.plant_key}'"):
            return care.write_care_answer(context, answer, tenant_key=tenant_key, watering_log_key=log_key)

    def _assert_fertilizers_visible(self, log: WateringLog) -> None:
        assert_fertilizers_visible(
            self._fertilizer_repo,
            (f.fertilizer_key for f in log.fertilizers_used),
            tenant_key=log.tenant_key,
            field="fertilizers_used",
            owner="WateringLogService",
        )

    def get_log(self, key: str, tenant_key: str = "") -> WateringLog:
        if not tenant_key:
            return self._repo.get_or_raise(key)
        return self._owned_log(key, tenant_key=tenant_key)

    def _owned_log(self, key: str, *, tenant_key: str) -> WateringLog:
        """The watering log ``key`` of ``tenant_key``, or 404 — the load every write starts with (#2107).

        :meth:`get_log` skips the check for an empty tenant; the writes used to
        call it without one and rely on the router's pre-check (check-then-act).
        """
        return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "WateringLog")

    def list_logs(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str = "",
    ) -> tuple[list[WateringLog], int]:
        return self._repo.get_all(offset, limit, tenant_key=tenant_key)

    def list_logs_window(
        self,
        *,
        tenant_key: str,
        offset: int = 0,
        limit: int = 50,
        after: str | None = None,
    ) -> list[WateringLog]:
        """One ``_key``-ordered page of the tenant's watering logs without the count query (MT-035, #2131).

        The list route answers a bare array, so the ``total`` :meth:`list_logs` pays a
        second scan for is never read; ``after`` pages by keyset instead of offset.
        """
        return self._repo.list_window(offset=offset, limit=limit, tenant_key=tenant_key, after=after)

    def update_log(self, key: str, data: dict, *, tenant_key: str) -> WateringLog:
        """Apply a partial update to a watering log of ``tenant_key``.

        Args:
            key: Document key of the log.
            data: Field subset to change; unknown and ``None`` values are dropped.
            tenant_key: The caller's tenant; a foreign or unknown log is a 404.

        Returns:
            The updated log (or the unchanged one, when nothing applies).

        Raises:
            ValidationError: The patch would break a cross-field rule of the log.
        """
        existing = self._owned_log(key, tenant_key=tenant_key)
        allowed_fields = {
            "application_method",
            "is_supplemental",
            "volume_liters",
            "ec_before",
            "ec_after",
            "ph_before",
            "ph_after",
            "runoff_ec",
            "runoff_ph",
            "runoff_volume_liters",
            "notes",
        }
        update_fields = {k: v for k, v in data.items() if k in allowed_fields and v is not None}
        if not update_fields:
            return existing

        # A patch is only ever valid against the *merged* state: ``is_supplemental``
        # and ``application_method`` can each arrive alone, so no request schema can
        # judge the pair. Checking here matters because the repository writes the
        # document first and rebuilds the domain model from it afterwards — an
        # invalid combination was persisted *and* answered with a 500, poisoning
        # every later read of that log (#970). Same rules as everywhere else, read
        # from the one place that states them.
        violations = find_watering_log_violations(
            is_supplemental=update_fields.get("is_supplemental", existing.is_supplemental),
            application_method=update_fields.get("application_method", existing.application_method),
            slot_keys=existing.slot_keys,
            plant_keys=existing.plant_keys,
        )
        if violations:
            raise ValidationError(
                violations[0].message,
                details=[
                    {"field": field, "reason": violation.message, "code": violation.code}
                    for violation in violations
                    for field in violation.fields
                ],
            )
        return self._repo.update_fields(key, update_fields)

    def delete_log(self, key: str, *, tenant_key: str) -> bool:
        self._owned_log(key, tenant_key=tenant_key)
        return self._repo.delete(key)

    # ── Queries ──────────────────────────────────────────────────────────

    def get_by_plant(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str = "",
    ) -> list[WateringLog]:
        """List a plant's watering logs, tenant-scoped (SEC-B4, #580).

        The per-plant Gießprotokoll view is tenant-bound just like the global list:
        ``tenant_key`` is forwarded to the repository so a caller can neither read
        another tenant's logs nor the orphaned empty-tenant logs the pre-fix
        care/task path produced.
        """
        return self._repo.get_by_plant(plant_key, offset, limit, tenant_key=tenant_key)

    def get_by_slot(
        self,
        slot_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringLog]:
        """A slot's watering logs, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_by_slot(slot_key, offset, limit, tenant_key=tenant_key)

    def get_by_location(
        self,
        location_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringLog]:
        """A location's watering logs, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_by_location(location_key, offset, limit, tenant_key=tenant_key)

    def get_stats(self, location_key: str, *, tenant_key: str) -> dict:
        """A location's watering-log statistics, scoped to ``tenant_key`` (#927)."""
        return self._repo.get_stats_by_location(location_key, tenant_key=tenant_key)

    def resolve_plant_names(self, plant_keys: list[str], *, tenant_key: str) -> dict[str, str]:
        """Batch-resolve plant keys → display names, inside ``tenant_key`` (#952)."""
        return self._repo.resolve_plant_names(plant_keys, tenant_key=tenant_key)

    def resolve_fertilizer_names(self, fert_keys: list[str], *, tenant_key: str) -> dict[str, str]:
        """Batch-resolve fertilizer keys → display names, visible to ``tenant_key`` (#1708)."""
        return self._repo.resolve_fertilizer_names(fert_keys, tenant_key=tenant_key)

    # ── Runoff analysis ──────────────────────────────────────────────────

    def analyze_runoff(self, key: str) -> dict:
        log = self.get_log(key)

        if (
            log.ec_before is None
            or log.runoff_ec is None
            or log.ph_before is None
            or log.runoff_ph is None
            or log.runoff_volume_liters is None
        ):
            return {"error": "Insufficient runoff data for analysis"}

        return self._runoff_analyzer.analyze(
            input_ec_ms=log.ec_before,
            runoff_ec_ms=log.runoff_ec,
            input_ph=log.ph_before,
            runoff_ph=log.runoff_ph,
            input_volume_liters=log.volume_liters,
            runoff_volume_liters=log.runoff_volume_liters,
        )

    # ── Confirm / Quick-confirm ──────────────────────────────────────────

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
        """Confirm a scheduled watering task: create ONE WateringLog, complete task.

        ``tenant_key`` (the confirming request's tenant, #580) is stamped onto the
        created ``WateringLog`` so this task-confirmation path — like the direct
        create path — produces a tenant-bound log that the global Gießprotokoll
        view (which filters strictly on ``tenant_key``) surfaces instead of
        silently dropping as an empty-tenant orphan. ``user_key`` is the caller, stored as the one who watered; it has
        no default, so no path can forget it.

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
            collection="watering_logs",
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
                "watering_log_key": stored.key,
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
            slot_keys = list({p.get("slot_key", "") for p in plants if p.get("slot_key")})
            if not slot_keys:
                slot_keys = ["default"]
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

        # Build fertilizers list from overrides or plan
        fertilizers_used: list[WateringLogFertilizer] = []
        if overrides and "fertilizers" in overrides:
            for f in overrides["fertilizers"]:
                fertilizers_used.append(
                    WateringLogFertilizer(
                        fertilizer_key=f["fertilizer_key"],
                        ml_per_liter=f["ml_per_liter"],
                    )
                )
        watering_log = WateringLog(
            tenant_key=tenant_key,
            performed_by_user_key=user_key,
            logged_at=now,
            application_method=application_method,
            volume_liters=volume_liters or 1.0,
            slot_keys=slot_keys,
            plant_keys=plant_keys,
            nutrient_plan_key=plan_key,
            ec_before=measured_ec,
            ph_before=measured_ph,
            task_key=own_task_key,
            channel_id=channel_id,
            fertilizers_used=fertilizers_used,
        )
        # The override lines come from the request (#1713): checked before the
        # log is written, like the direct create path.
        self._assert_fertilizers_visible(watering_log)
        with (
            answering_for_the_run(run_key),
            self._transition(tenant_key=tenant_key, plants=len(plant_keys), time=time) as context,
        ):
            claim_client_event(context, stamp, tenant_key=tenant_key)
            require_run_as_read(context, run, plants, tenant_key=tenant_key)
            answered = answer_tasks_of_the_run(
                context, task_doc, run_key, channel_id, tenant_key=tenant_key, watered_at=now
            )
            created_log = context.watering_logs.create(
                watering_log.model_copy(update=stamp_fields(stamp, closed_task=bool(answered)))
            )
            confirm_care_of_watered_plants(
                context,
                confirmations,
                application_method,
                care_service=self._care_service,
                answered=answered,
                tenant_key=tenant_key,
                confirmed_at=now,
                watering_log_key=created_log.key,
            )

        return {
            "watering_log_key": created_log.key or "",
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
                watering_logs=self._repo,
            )
        return without_transaction(
            tasks=self._task_repo,
            care=self._care_repo,
            watering_logs=self._repo,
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
        """Quick confirm using plan defaults -- no overrides."""
        return self.confirm_watering(
            run_key,
            task_key,
            channel_id=channel_id,
            tenant_key=tenant_key,
            user_key=user_key,
            client_event_id=client_event_id,
        )
