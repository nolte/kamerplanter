import time
from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from copy import copy
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cache
from itertools import takewhile
from typing import Any, NamedTuple

import structlog
from celery.exceptions import SoftTimeLimitExceeded
from pydantic import ValidationError as PydanticValidationError

from app.common.datetimes import today_utc
from app.common.enums import (
    ApplicationMethod,
    CareStyleType,
    ConfirmAction,
    ReminderType,
    SeasonPhase,
    TaskCategory,
    TaskPriority,
    TaskStatus,
)
from app.common.exceptions import (
    CareReminderAnsweredError,
    DuplicateError,
    NotFoundError,
    ValidationError,
    WriteConflictError,
)
from app.common.log_privacy import log_tenant, loggable_error
from app.common.source_changes import source_change_batch
from app.common.stored_documents import naming_what_it_was_needed_for, owned_or_conflict
from app.data_access.arango.base_repository import get_all_pages
from app.domain.engines.care_event_backfill_mapper import CARE_CONFIRMATIONS, TRIGGER_REMINDER, BedAnchor, map_document
from app.domain.engines.care_reminder_engine import CARE_STYLE_PRESETS, CareReminderEngine, silenced_reminder_types
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.recurrence_engine import RecurrenceEngine
from app.domain.engines.watering_interval_resolver import (
    NO_PHASE,
    IntervalSource,
    OwnPhase,
    PhaseWatering,
    decide_watering_interval,
    phase_watering,
    unlearned_interval,
)
from app.domain.engines.watering_task_purity import applications_of_the_same_kind
from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
from app.domain.interfaces.feeding_repository import IFeedingRepository
from app.domain.interfaces.fertilizer_repository import IFertilizerRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.overwintering_profile_repository import IOverwinteringProfileRepository
from app.domain.interfaces.overwintering_profile_template_repository import (
    IOverwinteringProfileTemplateRepository,
)
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.interfaces.task_completion_repository import (
    ITaskCompletionRepository,
    TransitionContext,
    require_transition,
    without_transaction,
)
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.interfaces.watering_log_repository import IWateringLogRepository
from app.domain.interfaces.watering_repository import IWateringRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.care_reminder import (
    SEASON_STATE_FIELDS,
    CareConfirmation,
    CareDashboardEntry,
    CareProfile,
)
from app.domain.models.client_event import is_client_event_conflict
from app.domain.models.overwintering_profile import OverwinteringProfile
from app.domain.models.overwintering_profile_template import OverwinteringProfileTemplate
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.species import Cultivar, Species, WateringGuide
from app.domain.models.species_names import CANONICAL_NAME_LANGUAGE, localized_common_name
from app.domain.models.task import CARE_AUTOMATION_SOURCE, Task
from app.domain.models.watering_log import WateringLog, WateringLogFertilizer
from app.domain.services.fertilizer_references import assert_fertilizers_visible
from app.domain.services.location_ownership import (
    LocationTreeSource,
    find_owned_location,
    owned_location_subtree,
    read_slot,
)
from app.domain.services.notification_propagation_service import (
    DueAnnouncement,
    NotificationPropagationService,
    is_due_by_today,
    utc_day,
)
from app.domain.services.phase_change_follower import PhaseChangeFollower
from app.domain.services.plant_hemisphere import Hemisphere, HemisphereCache, hemisphere_of_plant
from app.domain.services.species_visibility import readable_cultivar, readable_species
from app.domain.services.watering_deferral_service import answers_deferred_reminder

logger = structlog.get_logger()

#: Which winter/spring reminder types a SeasonState transition into a given phase
#: owns (REQ-047 §3.2). Used to create them the moment the site enters the phase.
#: Key under which a dashboard row carries the hemisphere of its plant's site (REQ-022, #3201).
#: Stamped by this service for every row it verified; a caller-supplied value is overwritten.
_ROW_HEMISPHERE = "hemisphere"
#: Likewise the plant itself, for what its phase and species say about the watering interval (#3465).
_ROW_PLANT = "plant"

#: The occurrence of a reminder nobody answered yet (F-24).
_FIRST_OCCURRENCE = "first"
#: "Every open care task": an upper bound no due date reaches.
_ANY_DUE_DATE = datetime(9999, 12, 31, tzinfo=UTC)

_SEASON_PHASE_REMINDERS: dict[SeasonPhase, tuple[ReminderType, ...]] = {
    SeasonPhase.PRE_WINTER: (ReminderType.WINTER_PROTECTION, ReminderType.TUBER_DIG),
    SeasonPhase.PRE_SPRING: (ReminderType.SPRING_UNCOVER,),
}

#: CareProfile interval field → the care-reminder type whose pending task must be
#: re-terminated when that field is edited (#622). Editing e.g.
#: ``watering_interval_days`` recomputes the pending watering task's due date and
#: refreshes its "every N days" instruction; the same wiring covers fertilizing,
#: pest-check, humidity-check and repotting.
_INTERVAL_FIELD_REMINDERS: dict[str, ReminderType] = {
    "watering_interval_days": ReminderType.WATERING,
    "fertilizing_interval_days": ReminderType.FERTILIZING,
    "pest_check_interval_days": ReminderType.PEST_CHECK,
    "humidity_check_interval_days": ReminderType.HUMIDITY_CHECK,
    "repotting_interval_months": ReminderType.REPOTTING,
}


@dataclass(frozen=True)
class CareInputs:
    """What ``CareReminderEngine.auto_generate_profile`` needs about a species.

    ``family_name`` is the botanical family **name** — the value
    ``FAMILY_CARE_MAP`` is keyed by — never the ``_key`` the species stores.
    ``watering_guide`` is the engine's tier-1 source, the cultivar's override
    ahead of the species' own.
    """

    family_name: str | None = None
    watering_guide: WateringGuide | None = None


def resolve_care_inputs(
    species: Species | None,
    cultivar: Cultivar | None = None,
    *,
    resolve_family_name: Callable[[str], str | None],
) -> CareInputs:
    """``species → CareInputs`` — the one resolution, shared by every caller (#1489).

    Three places knew this resolution before and the one path every new plant walks
    did not: the v0048 backfill (``family_key → botanical_families.name``), the AI
    context builder (``dependencies._resolve_family``) and nothing else — while
    ``_bootstrap_care_profile`` handed the engine ``species.family_key`` verbatim.
    That is the recurring shape in this repository: the rule exists, the sibling was
    never served. So this is a module-level function taking its catalogue lookup as
    a callable: the service passes its memoised repository read, and the v0050
    repair migration passes a lookup into the family index it already batched — no
    caller can resolve it a fourth way.

    The ``watering_guide`` travels with it. Until #1481 no production caller passed
    one, so the tier ``auto_generate_profile``'s docstring calls "highest priority"
    existed only in that docstring and every stored profile came from the family
    preset or the ``TROPICAL`` fallback.

    A ``family_key`` that names no document is used **verbatim as the name** when it
    is not numeric — an installation whose species carry family names in that field
    is then served, which is the behaviour v0048 shipped with. A numeric key that
    resolves to nothing is dropped: it is a dangling reference, it can only mean
    ``TROPICAL``, and passing it on is the #1489 defect wearing a different value
    (the engine refuses it outright).
    """
    guide = _watering_guide_of(species, cultivar)

    if species is None or not species.family_key:
        return CareInputs(watering_guide=guide)

    family_key = species.family_key
    family_name = resolve_family_name(family_key)
    if family_name is None:
        family_name = None if family_key.strip().isdigit() else family_key
        logger.info(
            "care_profile_family_key_unresolved",
            family_key=family_key,
            species_key=species.key,
            used_verbatim=family_name is not None,
        )
    return CareInputs(family_name=family_name, watering_guide=guide)


def _watering_guide_of(species: Species | None, cultivar: Cultivar | None) -> WateringGuide | None:
    """The guide that governs this plant — the cultivar's override first (#1481).

    The precedence is ``WateringService.get_volume_suggestion``'s
    (``watering_service.py:321-325``), not a new one: ``cultivar_seed`` fills
    ``watering_guide_override`` from the plant-info YAML, and two services
    disagreeing about which guide governs one plant is the class this group closes.
    """
    if cultivar is not None and cultivar.watering_guide_override is not None:
        return cultivar.watering_guide_override
    return species.watering_guide if species is not None else None


def _is_due(task: Task) -> bool:
    """Return whether a care task is due today or overdue (#768).

    A deferred watering reminder (F-30) and one the user postponed count by their **original** due date: the reminder
    moved, not the occurrence, so care confirmed in the meantime serves it.

    A task without a ``due_date`` counts as due — it carries no schedule that
    could postpone it. Comparison is on the calendar day in UTC, matching the
    ``LEFT(completed_at, 10)`` day granularity the dedup helper uses.
    """
    return is_due_by_today(_confirmable_from(task))


def _confirmable_from(task: Task) -> datetime | None:
    if task.postponed_from is not None:
        return task.postponed_from
    return task.watering_deferral.original_due_date if task.watering_deferral else task.due_date


def care_reminder_instruction(reminder_type: ReminderType, plant_label: str) -> str:
    """Human-readable task instruction for a care-reminder type (shared, REQ-022).

    Single source of the per-reminder-type instruction text (P4). Consumed by both
    the service path (:meth:`CareReminderService._ensure_care_task`) and the daily
    Celery producer (``generate_due_care_reminders``) via
    :func:`build_care_reminder_task`, so the two paths can never drift on wording.
    """
    return {
        ReminderType.FERTILIZING: f"Fertilize {plant_label} according to care profile.",
        ReminderType.REPOTTING: f"Check if {plant_label} needs repotting.",
        ReminderType.PEST_CHECK: f"Inspect {plant_label} for pests and diseases.",
        ReminderType.LOCATION_CHECK: f"Check if {plant_label} needs a location change.",
        ReminderType.HUMIDITY_CHECK: f"Check humidity around {plant_label}.",
        ReminderType.WINTER_PROTECTION: f"Apply winter protection for {plant_label}.",
        ReminderType.SPRING_UNCOVER: f"Uncover / reactivate {plant_label} for spring.",
        ReminderType.TUBER_DIG: f"Dig up and store the tubers/bulbs of {plant_label}.",
        ReminderType.STORAGE_CHECK: f"Check the stored tubers/bulbs of {plant_label}.",
        ReminderType.DEADHEADING: f"Deadhead spent blooms on {plant_label}.",
    }.get(reminder_type, f"Care reminder: {reminder_type.value} for {plant_label}.")


def build_care_reminder_task(
    *,
    plant_key: str,
    plant_label: str,
    tenant_key: str,
    reminder_type: ReminderType,
    due_date: datetime,
    instruction: str | None = None,
    priority: TaskPriority = TaskPriority.MEDIUM,
) -> Task:
    """Build the care-reminder ``Task`` shared by the service and Celery paths (P4).

    Single construction point so the dashboard-confirmation path, the seasonal
    winter path (:meth:`CareReminderService._ensure_care_task`), the auto-watering
    path (:meth:`CareReminderService.ensure_next_watering_task`) and the daily
    ``generate_due_care_reminders`` producer can never drift on task shape.

    ``instruction`` defaults to the shared per-type text from
    :func:`care_reminder_instruction`; the watering path passes its
    interval-specific instruction explicitly. ``priority`` defaults to
    ``MEDIUM``; the daily producer raises it to ``HIGH`` for overdue reminders.
    """
    return Task(
        name=f"{plant_label} — {reminder_type.value}",
        instruction=(instruction if instruction is not None else care_reminder_instruction(reminder_type, plant_label)),
        category=TaskCategory.CARE_REMINDER,
        reminder_type=reminder_type,
        # What tells this task from one a user created; only such a task is closed when the phase silences it (#3446).
        source=CARE_AUTOMATION_SOURCE,
        entity_key=plant_key,
        entity_type="plant_instance",
        tenant_key=tenant_key,
        due_date=due_date,
        status=TaskStatus.PENDING,
        priority=priority,
    )


def create_care_reminder_task(
    task_repo: ITaskRepository,
    task: Task,
    *,
    reminder_type: ReminderType,
) -> Task | None:
    """Insert a care-reminder task, resolving a lost creation race to ``None`` (#1301).

    The single insertion point for every care-reminder producer — the seasonal
    path (:meth:`CareReminderService._ensure_care_task`), the watering follow-up
    (:meth:`CareReminderService.ensure_next_watering_task`), the quarter-climate
    service and the daily ``generate_due_care_reminders`` Celery producer. All
    four first ask :meth:`ITaskRepository.find_open_care_task` whether an
    equivalent task is already open; that read-then-create is not atomic, so two
    overlapping producers (the 06:00 beat and a manual
    ``POST /t/{slug}/tasks/generate-care-reminders``, or two E2E workers) both
    read "none open" and both insert.

    The ``tasks`` collection carries a **unique sparse index over the open
    care-reminder dedup key** (``ensure_care_task_dedup_index``), so exactly one
    of the two inserts lands and the other is rejected. ``reminder_type`` is
    keyword-only and has no default because it is what the rejected insert has to
    be re-read by.

    **The rejection arrives as one of two different answers, and they do not mean
    the same thing** (#1436). Both are HTTP 409 from ArangoDB and both are easy to
    mistake for each other:

    ``1210`` — *unique constraint violated*, surfaced as :class:`DuplicateError`.
        A statement about the **data**: the winner is committed and visible, so
        an equivalent open task demonstrably exists. That is precisely the
        question the loser was asking, so the answer is ``None`` — the same
        outcome as the ``existing is not None`` branch its racing read missed by
        microseconds. Never an error, and never a 409 leaking out of a generation
        endpoint.

        Why this one is not narrowed further: ``tasks`` carries exactly one unique
        index, this one, so on this collection code ``1210`` can only be it. That
        assumption is pinned by
        ``tests/integration/test_care_task_dedup_concurrency.py::test_tasks_carries_exactly_one_unique_index``
        — add a second unique index to ``tasks`` and it reddens rather than
        letting a genuinely different conflict be swallowed as "already exists".

    ``1200`` — *write-write conflict*, surfaced as :class:`WriteConflictError`.
        A statement about **timing**, not about the data: a concurrent
        transaction held the same unique-index entry and this insert could not be
        serialized against it. It says nothing about whether that transaction
        committed — it may have rolled back — so the "tasks carries exactly one
        unique index" argument above does **not** carry over: it establishes
        *which* index was contended, not that anything is now stored in it.
        Swallowing it blind would report "an equivalent task already exists" for
        a task that may exist nowhere, and the plant would silently never be
        watered. So this branch re-reads through the very predicate the index
        mirrors and decides on what it finds: an open task → the loser's answer,
        ``None``; nothing → re-raise, because an unexplained 1200 is a real
        failure.

    The re-read passes ``include_completed_today=False`` deliberately. The
    default recency rule also matches a task *completed today*, which the sparse
    index does not count (its computed value is null unless the task is
    pending/in_progress) — accepting one as "the winner" would absorb a genuine
    conflict.
    """
    try:
        return task_repo.create_task(task)
    except DuplicateError:
        logger.info(
            "care_reminder_task_dedup_race_lost",
            entity_key=task.entity_key,
            tenant=log_tenant(task.tenant_key),
            task_name=task.name,
            conflict="unique_constraint",
        )
        return None
    except WriteConflictError:
        winner = task_repo.find_open_care_task(
            task.entity_key or "",
            reminder_type,
            task.tenant_key,
            include_completed_today=False,
        )
        if winner is None:
            raise
        logger.info(
            "care_reminder_task_dedup_race_lost",
            entity_key=task.entity_key,
            tenant=log_tenant(task.tenant_key),
            task_name=task.name,
            conflict="write_write",
        )
        return None


def _template_to_profile(
    template: OverwinteringProfileTemplate | None,
    plant_key: str,
) -> OverwinteringProfile | None:
    """Adapt a shared species template into a transient per-plant profile.

    Returns ``None`` when there is no template or the template carries no timed
    winter action (``winter_action_month`` is ``None`` — e.g. a house plant that
    simply stays indoors), so no phantom winter reminder is scheduled.
    """
    if template is None or template.winter_action_month is None:
        return None
    return OverwinteringProfile(
        plant_key=plant_key,
        hardiness_zone_min=template.hardiness_zone_min,
        hardiness_rating=template.hardiness_rating,
        winter_action=template.winter_action,
        winter_action_month=template.winter_action_month,
        spring_action=template.spring_action,
        spring_action_month=template.spring_action_month,
        auto_generated=True,
        **template.winter_quarter_fields(),
    )


#: How many times a ``1200`` loser re-reads the ``has_care_profile`` edge, and how
#: long it waits between reads (#1292 / SCR-001). Six reads 50 ms apart bound the
#: wait at 250 ms — long enough to outlive a two-insert transaction's commit,
#: short enough that a genuinely failed write still answers the request promptly.
#: A ``1210`` loser uses one read; see :meth:`CareReminderService._resolve_lost_profile_race`.
_RACE_REREAD_ATTEMPTS = 6
_RACE_REREAD_INTERVAL_SECONDS = 0.05


def _NO_EVENT(_confirmation_key: str) -> CareEvent | None:  # noqa: N802 - a constant function, named like one
    """The ``event_for`` of a confirmation that has nothing to log in a bed."""
    return None


#: What a defect in one plant's own data raises while its reminders are worked out (a pydantic error is a
#: ``ValueError``). A failing database is none of them: it must fail the request, not empty the list.
_PLANT_DATA_ERRORS = (ValueError, TypeError, AttributeError, LookupError)


class WateringIntervalInForce(NamedTuple):
    """The watering interval the plant's reminders use now."""

    #: Before season and winter care.
    days: int
    source: IntervalSource
    #: What the next reminder is dated with, season and winter care included; ``None`` when no watering is due.
    days_now: int | None
    #: A nutrient plan waters the plant today, so the interval dates nothing.
    by_plan: bool = False
    #: The day the watering reminder is due, after a postponement too; ``None`` where ``days_now`` is.
    next_on: date | None = None


class _PhaseValue(NamedTuple):
    """The watering interval a phase states, whichever key space the phase lives in."""

    name: str | None = None
    days: int | None = None
    #: Set when the phase is defined for this species alone.
    species_key: str | None = None


class PlantInPhase(NamedTuple):
    """A plant a caller has already read, with the name of its current phase, so that neither is read again."""

    plant: PlantInstance
    phase_name: str | None


class WateringOutlook(NamedTuple):
    """What the date of the plant's next watering depends on beside its history, read before the transition opens."""

    current: PlantInPhase
    hemisphere: Hemisphere
    phase: PhaseWatering
    #: A nutrient plan waters the plant, so no reminder follows.
    by_plan: bool


@dataclass(frozen=True)
class CareAnswer:
    """One answer to a care reminder - done or skipped - with everything its transition needs to know beforehand."""

    profile: CareProfile
    confirmation: CareConfirmation
    tenant_key: str
    plant_label: str
    #: Who hears about the plant's next reminder; empty for an account no person signs in to.
    recipient: str
    #: ``None``: this way of confirming logs no care event of its own.
    event_for: Callable[[str], CareEvent | None] | None = None
    watering_log: WateringLog | None = None
    #: ``None`` when no watering can follow: another reminder, or a skip.
    outlook: WateringOutlook | None = None
    phase: PhaseWatering = NO_PHASE
    #: Whether the interval may be learned from it: not from a leaf spray or an extra watering in the watering log.
    teaches: bool = True
    #: The next task of the series the open task belongs to, stored if the answer closes that task.
    next_in_series: Task | None = None


@dataclass(frozen=True)
class CareAnswered:
    """What the transition stored for a :class:`CareAnswer`, and the interval to learn from it once committed."""

    answer: CareAnswer
    confirmation: CareConfirmation
    closed_task: Task | None
    next_task: Task | None = None
    learned_profile: CareProfile | None = None
    earlier: Sequence[CareConfirmation] = ()


def _require_answer_of(answer: CareAnswer, tenant_key: str) -> None:
    """An answer is written only for the tenant whose plant it was prepared for (#2107)."""
    if not tenant_key or answer.tenant_key != tenant_key:
        raise NotFoundError("CareProfile", answer.profile.key or "")


class CareReminderService:
    def __init__(
        self,
        care_repo: ICareReminderRepository,
        engine: CareReminderEngine,
        task_repo: ITaskRepository | None = None,
        watering_log_repo: IWateringLogRepository | None = None,
        plant_repo: IPlantInstanceRepository | None = None,
        lifecycle_repo: IPhaseRepository | None = None,
        phase_seq_repo: IPhaseSequenceRepository | None = None,
        species_repo: ISpeciesRepository | None = None,
        nutrient_plan_repo: INutrientPlanRepository | None = None,
        overwintering_repo: IOverwinteringProfileRepository | None = None,
        overwintering_template_repo: IOverwinteringProfileTemplateRepository | None = None,
        recurrence: RecurrenceEngine | None = None,
        notification_propagation: NotificationPropagationService | None = None,
        family_name_resolver: Callable[[str], str | None] | None = None,
        fertilizer_repo: IFertilizerRepository | None = None,
        site_repo: LocationTreeSource | None = None,
        is_human_account: Callable[[str], bool] | None = None,
        plants_watered_by_a_plan: Callable[[str], set[str]] | None = None,
        completion: ITaskCompletionRepository | None = None,
        next_in_series: Callable[[Task], Task | None] | None = None,
    ) -> None:
        require_transition(completion, care_repo, task_repo, missing="completion", service="CareReminderService")
        self._repo = care_repo
        #: The one transition of done, skipped and confirmed (F-9, ADR-008): every answer is stored through it.
        self._completion = completion
        #: Task -> the next task of its series, built and not stored (``TaskService``).
        self._next_in_series = next_in_series
        #: Whether a user key belongs to a person. A service account that confirms care (MCP, Home Assistant) is the
        #: performer of the event, but reads no notifications: the plant's row stays with its recipient (#3397).
        self._is_human_account = is_human_account
        #: Tenant key -> the plants a nutrient plan waters today: they get no watering or fertilizing reminder (#3450).
        self._plants_watered_by_a_plan = plants_watered_by_a_plan
        #: REQ-053 GP-FR-106 (WP 8.3): resolves the bed (location -> site -> tenant) a confirmation is logged in.
        #: Without it no care event is written - the optional-collaborator rule of this service.
        self._site_repo = site_repo
        self._fertilizer_repo = fertilizer_repo
        self._engine = engine
        self._recurrence = recurrence or RecurrenceEngine()
        self._task_repo = task_repo
        #: Optional REQ-030 §4.2 coupling (Issue #742): a rescheduled/confirmed care
        #: reminder synchronously updates/closes its in-app notification. Guarded at
        #: every call site so the core care flow is unaffected when it is absent.
        self._notifications = notification_propagation
        self._watering_log_repo = watering_log_repo
        self._plant_repo = plant_repo
        self._lifecycle_repo = lifecycle_repo
        self._phase_seq_repo = phase_seq_repo
        self._species_repo = species_repo
        self._nutrient_plan_repo = nutrient_plan_repo
        self._overwintering_repo = overwintering_repo
        self._overwintering_template_repo = overwintering_template_repo
        #: ``botanical_families._key`` → name. A callable rather than a repository
        #: because the same lookup serves the AI context builder
        #: (``dependencies.get_family_name_resolver``) and the v0050 migration, which
        #: reads its families in one batched AQL pass.
        self._family_name_resolver = family_name_resolver
        self._family_name_cache: dict[str, str | None] = {}
        #: Species read back during ONE service lifetime (the service is built per
        #: request). The tenant dashboard resolved a species for its own listing and
        #: the preset resolution then read the same document again per unprofiled
        #: plant — two reads of one row inside one call (#1489 review, SCR-009).
        #: Keyed by ``(tenant_key, species_key)``: whether a species is readable depends
        #: on the tenant asking, so the key alone would hand one tenant's answer to
        #: another within a service lifetime (#2082).
        self._species_cache: dict[tuple[str, str], Species | None] = {}
        #: Phase key → its name, interval and the species it is defined for alone (#3465); many plants share a phase.
        self._phase_values: dict[str, _PhaseValue] = {}
        #: Species key → the phases of its own lifecycle. Filled only for a species the plant's tenant may read.
        self._own_phases: dict[str, list[OwnPhase]] = {}
        #: Keyed by ``(tenant_key, cultivar_key)``, like the species.
        self._cultivar_cache: dict[tuple[str, str], Cultivar | None] = {}

    # ── the care inputs (#1489/#1481) ────────────────────────────────────────

    def _family_name(self, family_key: str) -> str | None:
        """``botanical_families._key`` → name, memoised for this service instance.

        The catalogue is small and static, the service is built per request
        (``dependencies.get_care_reminder_service`` constructs a new one), and the
        dashboard generates presets for every unprofiled plant of the tenant in a
        single call — so the memo bounds that to one read per distinct family.
        """
        if self._family_name_resolver is None:
            # Not silent. The parameter is optional because 30-odd tests construct
            # this service directly, but a *production* instance without it resolves
            # no family and hands the engine `None` — which is #1489's outcome
            # wearing a different cause. `tests/unit/guards/
            # test_care_profile_resolver_is_wired.py` requires the injection in
            # `dependencies.py`; this log is what an installation that got past the
            # guard would show.
            logger.warning(
                "care_family_resolver_missing",
                family_key=family_key,
                consequence="care presets fall back to TROPICAL",
            )
            return None
        if family_key not in self._family_name_cache:
            self._family_name_cache[family_key] = self._family_name_resolver(family_key)
        return self._family_name_cache[family_key]

    def care_inputs_for_plant(self, plant_key: str) -> CareInputs:
        """The care inputs of a plant, resolved here rather than taken from a caller.

        Taken from the caller is what drifted (#1489): the creation bootstrap passed
        ``species.family_key`` — a numeric document key against a name-keyed map —
        the tenant dashboard passed a hard-coded ``None``, and the four internal
        ``may_create=True`` call sites passed nothing at all. Four callers, four
        answers, one of them right. Resolving from the plant is the only shape in
        which they cannot disagree.
        """
        species = None
        cultivar = None
        if self._plant_repo is not None and self._species_repo is not None:
            plant = self._plant_repo.get_by_key(plant_key)
            if plant is not None:
                species = self._resolve_species(plant.species_key, self._species_cache, plant.tenant_key)
                # A stored cultivar key is no proof of read access either (#3254): the watering guide
                # override and the traits of another tenant's private cultivar stay out of the preset.
                cultivar = self._resolve_cultivar(plant.cultivar_key, plant.tenant_key)
        return resolve_care_inputs(species, cultivar, resolve_family_name=self._family_name)

    # ── the tenant predicate (#2107, MT-010) ───────────────────────────────────

    def _owned_plant(self, plant_key: str, tenant_key: str) -> PlantInstance | None:
        """The plant behind *plant_key* when *tenant_key* owns it, else ``None``.

        The single ownership predicate of every care write (#2107, SEC-001). A
        ``CareProfile`` carries no tenant of its own — it is anchored on its plant,
        as ``Location``/``Slot`` are on their site — so the plant document is the
        only authority, and it is read here rather than trusted from a caller.

        Fails **closed** on every way the answer could be unknown: an unknown
        plant, a plant of another tenant, an empty ``tenant_key`` (the
        :func:`~app.common.tenant_guard.verify_tenant_ownership` rule — ``""`` means
        "no tenant", never "every tenant"), and a service built without a
        ``plant_repo``, which cannot verify anything and therefore owns nothing.
        Until #2107 the last two *skipped* the check — the inert-guard shape this
        predicate replaces. A plant that can no longer be read is refused by its model
        only for its own tenant (:func:`~app.common.stored_documents.owned_or_conflict`).
        """
        plants = self._plant_repo
        if not tenant_key or plants is None:
            return None
        plant = owned_or_conflict(
            lambda: plants.get_by_key(plant_key),
            lambda: plants.stored_owner(plant_key) == tenant_key,
            entity="PlantInstance",
            key=plant_key,
        )
        if plant is None or plant.tenant_key != tenant_key:
            return None
        return plant

    def _owned_in_phase(self, plant_key: str, tenant_key: str) -> PlantInPhase | None:
        """:meth:`_owned_plant` together with the plant's current phase."""
        plant = self._owned_plant(plant_key, tenant_key)
        return PlantInPhase(plant, self.current_phase_name(plant)) if plant is not None else None

    def _require_owned_plant(self, plant_key: str, tenant_key: str) -> PlantInstance:
        """:meth:`_owned_plant` for a request-driven write: refuse with ``NotFoundError``.

        404, never 403 — a foreign key is answered exactly like an unknown one, so
        the existence of another tenant's plant is not disclosed (REQ-049 §2.4).
        """
        plant = self._owned_plant(plant_key, tenant_key)
        if plant is None:
            raise NotFoundError("PlantInstance", plant_key)
        return plant

    # ── the plant's hemisphere (REQ-022, #3201) ────────────────────────────────

    def _hemisphere_of(self, plant: PlantInstance | None, cache: HemisphereCache | None = None) -> Hemisphere:
        """The hemisphere of the site *plant* stands on — the season of its watering interval.

        Read from the plant's own site, never taken from a caller (#3201): until then
        every path here passed a literal ``"north"``, so a southern garden got the
        northern winter. North when the plant has no site or the site no coordinates.
        """
        return hemisphere_of_plant(self._site_repo, plant, cache=cache)

    def _hemisphere_for_plant_key(self, plant_key: str) -> Hemisphere:
        """:meth:`_hemisphere_of` for a caller that holds the plant's key only."""
        plant = self._plant_repo.get_by_key(plant_key) if self._plant_repo is not None and plant_key else None
        return self._hemisphere_of(plant)

    def get_or_create_profile(
        self,
        plant_key: str,
        *,
        may_create: bool,
        tenant_key: str,
    ) -> CareProfile:
        """Return the plant's care profile, persisting a generated one only if allowed.

        ``tenant_key`` is keyword-only without a default (#2107): the plant is
        verified to belong to it first (:meth:`_require_owned_plant`), and a foreign
        or unknown plant answers ``NotFoundError`` before anything is read or
        written. The body lives in :meth:`_get_or_create_profile`, which the
        callers inside this service reach after they ran the predicate themselves.
        """
        self._require_owned_plant(plant_key, tenant_key)
        return self._get_or_create_profile(plant_key, may_create=may_create)

    def _get_or_create_profile(
        self,
        plant_key: str,
        *,
        may_create: bool,
    ) -> CareProfile:
        """Return the care profile of an already verified plant, persisting only if allowed.

        **``may_create`` is keyword-only and has no default**, so every call site
        states whether it is a read or a write. A default would have been an opt-in,
        and an opt-in on a persisting call is the #948 shape: the two paths that must
        not write would have inherited the permissive answer by saying nothing.

        Reads get the generated profile **without it being stored**. That is the
        behaviour change and it is the point: until #1422's second review,
        ``GET .../profile`` and the tenant care dashboard both persisted a
        ``CareProfile`` and a profile edge for any plant that had none — the dashboard
        for *every* plant of the tenant, on a plain read, by any member including a
        viewer. A read that writes is the defect; refusing the write while still
        answering with the presets keeps the UI working and leaves the database alone.

        **The presets are resolved here, not passed in** (#1489/#1481) — see
        :meth:`care_inputs_for_plant`. The resolution costs two reads and is reached
        only when a profile has to be generated, which after the v0048 backfill and
        the creation bootstrap is the exception rather than the rule.
        """
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is not None:
            return profile

        new_profile = self._generate_profile(plant_key)
        if not may_create:
            # Generated, not stored. The caller is reading.
            return new_profile

        try:
            return self._repo.create_linked_profile(new_profile, plant_key)
        except (DuplicateError, WriteConflictError) as conflict:
            # How many times the edge is re-read is decided by WHICH rejection this
            # is, because the two say different things about the winner (SCR-001):
            # ``1210`` is a statement about committed data, so one read settles it;
            # ``1200`` says only that somebody HELD the entry, and the holder's
            # commit may still be in flight. Measured after the transactional write
            # landed: 90 of 90 losers in a 30-burst four-way race got ``1200`` and
            # none got ``1210`` — the transaction holds the unique-index entry from
            # the edge insert until the commit, so ``1200`` is now the normal loser
            # answer and this is the branch that carries the flow.
            attempts = 1 if isinstance(conflict, DuplicateError) else _RACE_REREAD_ATTEMPTS
            winner = self._resolve_lost_profile_race(plant_key, attempts=attempts)
            if winner is None:
                # The conflict was not a lost race — keep it propagating (409).
                raise
            return winner

    def _generate_profile(self, plant_key: str) -> CareProfile:
        """The profile the presets give the plant, not stored."""
        inputs = self.care_inputs_for_plant(plant_key)
        return self._engine.auto_generate_profile(
            botanical_family=inputs.family_name,
            plant_key=plant_key,
            watering_guide=inputs.watering_guide,
        )

    def _resolve_lost_profile_race(self, plant_key: str, *, attempts: int) -> CareProfile | None:
        """Answer a profile-creation race this caller lost, or re-raise (#1292).

        The ``has_care_profile`` edge carries a unique index over ``_from``, so it
        is the storage-level statement of "one care profile per plant". A ``1200``
        from that index means a concurrent request held the same entry while this
        one tried to take it — measured on ``GET /care-reminders/plants/{key}/profile``
        in the 2026-09-14 nightly, where it surfaced as a raw ``DocumentInsertError``
        and a 500.

        Both of ArangoDB's rejections reach here, because both were measured on
        that one index: ``1200`` in the nightly above, ``1210`` (unique constraint
        violated, surfaced as :class:`DuplicateError`) from the four-way race in
        ``tests/integration/test_care_profile_edge_concurrency.py``. Which one a
        loser gets is the server's decision about how far the winner had got, so
        handling one and not the other would leave the 500 in place half the time.

        Two branches either way, for the reason :class:`WriteConflictError`
        documents: ``1200`` is about timing, not about data, so it may never be
        swallowed on its own — the other transaction may have rolled back. The
        re-read below is what settles it, and it is correct for ``1210`` too.

        * the edge resolves to a profile → that is the winner, and it is this
          caller's answer too.
        * the edge resolves to nothing → the winner did not commit. ``None`` is
          returned and the caller re-raises, because reporting success here would
          hand back a profile whose link does not exist.

        **The loser has nothing to clean up.** It used to: the two writes were not
        atomic, so a loser had already committed a profile document that no edge
        referenced, and this method deleted it — after a fourth caller had had the
        chance to read it through the non-unique ``plant_key`` field and answer with
        it. That is the defect this whole change removes:
        :meth:`ICareReminderRepository.create_linked_profile` writes both inside one
        transaction, an aborted transaction leaves nothing behind, and so there is
        no orphan to delete and never was a document for anyone to see.

        The read is deliberately :meth:`get_linked_profile` and not
        ``get_profile_by_plant_key``: the field carries no unique index and cannot
        say which document is the linked one, the edge can.

        **Why ``attempts`` and why it is keyword-only without a default.** For a
        ``1210`` caller one read is not merely enough, it is exact: the winner is
        committed by the time that code is produced. For a ``1200`` caller it is
        not, and the atomic write made that worse rather than better — the unique
        ``_from`` entry is now held from the edge insert until
        ``commit_transaction`` instead of for the microseconds a bare insert took,
        so a loser can be told "conflict" while the winner's commit is still in
        flight and a single read would answer ``None`` and re-raise a 409 for a
        profile that exists a moment later. The caller states which case it is; a
        default would quietly give one of them the other's answer.

        **This loop really waits.** It is worth saying because a retry loop that
        re-creates the bad moment on every iteration is inert and looks robust
        (the shape that has cost this project time before). Nothing here is
        re-attempted: the write is not retried, the same read is repeated against
        state *another transaction is committing*, so each iteration is a genuinely
        later observation. It is bounded at
        ``_RACE_REREAD_ATTEMPTS * _RACE_REREAD_INTERVAL_SECONDS`` and then gives up,
        because a winner that never appears is a real failure and must stay one.
        Sleeping is safe here: every caller of this path is a synchronous route
        (FastAPI runs those in a worker thread) or a Celery task.

        Measured local frequency of the case the loop exists for: **0 in 90 losers**
        across 30 four-way bursts — the lock wait usually outlives the winner's
        commit, so the first read already finds it. The loop is defence for the
        widened window, not a repair of an observed local failure, and this number
        is recorded here rather than implied.
        """
        for attempt in range(attempts):
            winner = self._repo.get_linked_profile(plant_key)
            if winner is not None:
                return winner
            if attempt + 1 < attempts:
                time.sleep(_RACE_REREAD_INTERVAL_SECONDS)
        return None

    def _propagate(self, action: Callable[[NotificationPropagationService], object]) -> None:
        """Run a notification-propagation ``action`` when the coupling is wired.

        Best-effort (NFR-007): a notification-centre failure is logged and swallowed
        so it can never abort the underlying care mutation. What ``action`` returns
        is ignored.
        The annotation is also what lets the write-route call graph type the
        lambdas passed here and link them to the propagation service (#3144).
        """
        if self._notifications is None:
            return
        try:
            action(self._notifications)
        except SoftTimeLimitExceeded:
            raise  # an ``Exception`` too: the beat run is out of time
        except Exception:  # pragma: no cover - defensive; propagation is best-effort
            import structlog

            structlog.get_logger().warning("care_notification_propagation_failed")

    def transition(
        self,
        *,
        tenant_key: str,
        answers: int = 1,
        spent_seconds: float = 0.0,
        watering_logs: IWateringLogRepository | None = None,
        watering_events: IWateringRepository | None = None,
        feeding_events: IFeedingRepository | None = None,
    ) -> AbstractContextManager[TransitionContext]:
        """The transaction an answer is stored in (:meth:`ITaskCompletionRepository.transition`).

        The repositories are used only by a service built without it.
        """
        if self._completion is not None:
            return self._completion.transition(tenant_key=tenant_key, answers=answers, spent_seconds=spent_seconds)
        return without_transaction(
            tasks=self._task_repo,
            care=self._repo,
            watering_logs=watering_logs or self._watering_log_repo,
            watering_events=watering_events,
            feeding_events=feeding_events,
        )

    def _tell(self, context: TransitionContext, action: Callable[[NotificationPropagationService], object]) -> None:
        """Let the notification follow inside the transition: a failure takes the whole answer back (F-9)."""
        if self._notifications is None or not context.atomic:
            self._propagate(action)
            return
        action(self._notifications.within(context))

    def update_profile(self, plant_key: str, updates: dict, *, tenant_key: str, user_key: str = "") -> CareProfile:
        """Persist care-profile edits and re-terminate the affected pending tasks.

        The plant must belong to ``tenant_key`` (keyword-only, no default, #2107);
        a foreign or unknown plant answers ``NotFoundError`` before anything is
        written. Until #2107 that check lived only in the router's
        ``require_owned_plant`` dependency.

        Beyond writing the fields, an edit to any task-interval field
        (``watering_interval_days`` and its fertilizing/pest/humidity/repotting
        siblings) reschedules the corresponding **pending** care task so its due
        date and "every N days" instruction reflect the new cadence immediately —
        instead of staying stale until the next confirmation regenerates the task
        (#622). Only pending tasks are touched; completed/skipped history is never
        revived and no duplicates are created (the tenant-aware dedup helper is the
        single predicate). An explicit interval edit also resets the matching
        adaptive-learned interval, so the edited base value — not a stale learned
        value — drives the new schedule.

        ``use_own_watering_interval`` in *updates* is a request, not a field (#3465). ``True`` makes the watering
        interval the user's, also one equal to the stored value; ``False`` gives an own interval back for the
        generated one. Without it only a changed interval becomes the user's, so a client that sends the whole
        profile back claims nothing.
        """
        use_own = updates.get("use_own_watering_interval")
        updates = {field: value for field, value in updates.items() if field != "use_own_watering_interval"}
        # Bootstrap rather than refuse. `GET .../profile` stopped materialising a
        # profile in #1422 round 2 — reads do not write — so a plant that has never
        # been confirmed or snoozed has no stored profile, and this path used to
        # answer 404 for it. That is a write path: creating what it is about to edit
        # is exactly what it may do, and it is what the read path may not.
        self._require_owned_plant(plant_key, tenant_key)
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            profile = self._get_or_create_profile(plant_key, may_create=True)

        generated_source = None
        stored_style = profile.care_style
        if use_own is False and profile.watering_interval_source == "user":
            generated = self._generate_profile(plant_key)
            updates["watering_interval_days"] = generated.watering_interval_days
            generated_source = generated.watering_interval_source
            stored_style = generated.care_style  # the generated template is the one of the family's style
        style = updates.get("care_style", profile.care_style)
        if (
            style not in (stored_style, CareStyleType.CUSTOM)
            and use_own is not True
            and (generated_source or profile.watering_interval_source) == "template"
            and (use_own is False or updates.get("watering_interval_days") in (None, profile.watering_interval_days))
        ):
            # The template of another style is not the template of this one.
            updates["watering_interval_days"] = CARE_STYLE_PRESETS[style]["watering_interval_days"]
            generated_source = "template"

        # Which task-interval fields actually change (a no-op write is not a change).
        changed_reminders = {
            reminder_type
            for field, reminder_type in _INTERVAL_FIELD_REMINDERS.items()
            if field in updates and updates[field] != getattr(profile, field)
        }
        becomes_own = use_own is True and profile.watering_interval_source != "user"
        if becomes_own or generated_source is not None:
            changed_reminders.add(ReminderType.WATERING)

        data = profile.model_dump()
        data.update(updates)

        # A profile a user edited is no longer auto-generated (#1489 review, SCR-007).
        # `auto_generated` used to survive every edit, which made it useless as
        # provenance — the v0050 repair migration therefore cannot use it as more
        # than a necessary condition and falls back to comparing values, so a user
        # who happens to set exactly the fallback values would have their edit
        # overwritten. This marks edits from here on; it does not rewrite history,
        # which is why v0050's criterion stays value-based.
        #
        # Only a change flips it: a PATCH that sets a field to the value it already
        # holds is not an edit, and the round-trip the frontend's care dialog makes
        # (load the profile, save it back untouched) must not silently re-label
        # every profile in the installation.
        if becomes_own or any(field in data and data[field] != getattr(profile, field) for field in updates):
            data["auto_generated"] = False

        # An explicit interval edit takes precedence over the adaptive-learned
        # value: reset the learned interval (unless the caller set it in the same
        # request) so the freshly edited base interval drives scheduling (#622).
        if ReminderType.WATERING in changed_reminders:
            data["watering_interval_source"] = generated_source or "user"
            if "watering_interval_learned" not in updates:
                data["watering_interval_learned"] = None
                data["watering_interval_learned_base"] = None
        if ReminderType.FERTILIZING in changed_reminders and "fertilizing_interval_learned" not in updates:
            data["fertilizing_interval_learned"] = None

        updated = CareProfile(**data)
        saved = self._repo.update_profile(profile.key or "", updated)

        for reminder_type in changed_reminders:
            self._reschedule_pending_care_task(saved, reminder_type, tenant_key=tenant_key, user_key=user_key)

        return saved

    def _reschedule_pending_care_task(
        self, profile: CareProfile, reminder_type: ReminderType, *, tenant_key: str, user_key: str = ""
    ) -> None:
        """Re-terminate the plant's pending care task after an interval edit (#622).

        Routes through the single tenant-aware dedup helper
        (:meth:`ITaskRepository.find_open_care_task`) with
        ``include_completed_today=False`` so only a still-open task is considered —
        completed/skipped history is never revived. Only a ``PENDING`` task is
        rescheduled in place (an ``IN_PROGRESS`` task is being worked on and is left
        untouched). When no pending task exists, the opted-in watering path
        materialises the next occurrence via :meth:`ensure_next_watering_task`
        (which respects ``auto_create_watering_task`` and its own dedup); every
        other reminder type is left as-is, so no duplicates are created.
        """
        if self._task_repo is None:
            return

        plant_key = profile.plant_key
        task = self._task_repo.find_open_care_task(
            plant_key,
            reminder_type,
            tenant_key,
            include_completed_today=False,
        )

        if task is not None:
            if task.status != TaskStatus.PENDING:
                return
            self._retime_care_task(profile, reminder_type, task, tenant_key=tenant_key, user_key=user_key)
            return

        # No pending task to re-terminate. Only the opted-in watering path creates
        # the next occurrence here; ensure_next_watering_task's own dedup prevents
        # a duplicate when a task was already completed today.
        if reminder_type == ReminderType.WATERING:
            self._materialise_next_watering_task(profile, tenant_key=tenant_key, user_key=user_key)

    def _watered_by_a_plan(self, tenant_key: str) -> set[str]:
        """The tenant's plants a nutrient plan waters today, as the daily run reads them (#3450)."""
        if self._plants_watered_by_a_plan is None or not tenant_key:
            return set()
        return self._plants_watered_by_a_plan(tenant_key)

    def _plan_waters(self, plant_key: str, tenant_key: str) -> bool:
        return plant_key in self._watered_by_a_plan(tenant_key)

    def _materialise_next_watering_task(self, profile: CareProfile, *, tenant_key: str, user_key: str) -> Task | None:
        """Create the plant's next watering task where none is open — and announce it on its note.

        The opted-in path only (``auto_create_watering_task``);
        :meth:`ensure_next_watering_task` keeps its own dedup, so a task completed
        today or still open is never duplicated. The note is updated as a **new**
        occurrence (#769): it reaches the badge once it is due (#3397). With
        no existing note and no acting user nothing is invented.

        Returns:
            The created task, or ``None`` when nothing was created.
        """
        if not profile.auto_create_watering_task or self._plan_waters(profile.plant_key, tenant_key):
            return None
        created = self.ensure_next_watering_task(profile, tenant_key=tenant_key)
        if created is not None:
            # A brand-new occurrence, not a retiming — it must reach the badge once it is due (#769).
            self._propagate_care_reschedule(
                profile,
                ReminderType.WATERING,
                tenant_key,
                user_key,
                created.due_date,
                created.key,
                announces_new_task=True,
            )
        return created

    def _retime_care_task(
        self,
        profile: CareProfile,
        reminder_type: ReminderType,
        task: Task,
        *,
        tenant_key: str,
        user_key: str,
        only_if_changed: bool = False,
        never_into_the_past: bool = False,
        never_sooner: bool = False,
    ) -> Task | None:
        """Move a pending care task to the cadence *profile* now yields — and its note with it.

        The two halves are one step on purpose (#622 + #742, ADR-008 F-8): the task's
        due date and its in-app care notification move in the same call, so no
        caller can retime the one and forget the other.

        Args:
            task: The pending task. One that carries a deferral (F-30) is left where it is, note included: a cadence
                that changed for another reason does not lift a deferral (acceptance-5); only the soil-water
                balance or the user moves it.
            only_if_changed: Skip both writes when the recomputed due date equals
                the stored one. The comparison is on the date only: a text that
                differs is no cadence change. An explicit interval edit always writes (its prior
                behaviour).
            never_into_the_past: A shorter interval makes the reminder due today at the earliest, not overdue after
                the fact, and leaves one that is due already where it is.
            never_sooner: Only a later day is written; an earlier one leaves the task where it is.

        Returns:
            The task as stored, or ``None`` when nothing was written: no other date, or the task was completed,
            started or moved since it was read. What the user did meanwhile stays, and so does the notification.
        """
        if self._task_repo is None or task.watering_deferral is not None:
            return None
        due_dt, instruction = self._compute_care_reschedule(profile, reminder_type, profile.plant_key)
        if due_dt is None:
            return None
        if task.due_date is not None and utc_day(due_dt) < utc_day(task.due_date):
            if never_sooner:
                return None
            if never_into_the_past:
                today = today_utc()
                due_dt = max(due_dt, datetime(today.year, today.month, today.day, tzinfo=UTC))
                if utc_day(due_dt) >= utc_day(task.due_date):
                    return None
        new_instruction = instruction if instruction is not None else task.instruction
        no_longer_due = is_due_by_today(task.due_date) and not is_due_by_today(due_dt)
        if only_if_changed and task.due_date == due_dt:
            return None
        written = self._task_repo.write_pending_due_date(
            task, tenant_key=tenant_key, due_date=due_dt, instruction=new_instruction
        )
        if written is None:
            return None
        # #742 — the in-app care notification follows the new cycle (single entry).
        # The occurrence itself is unchanged (only its date moved), so the note is
        # retimed in place and keeps whatever read state the user gave it (#769).
        self._propagate_care_reschedule(
            profile,
            reminder_type,
            tenant_key,
            user_key,
            due_dt,
            task.key,
            announces_new_task=False,
            settles_overdue=no_longer_due,
        )
        return written

    def for_one_action(self) -> CareReminderService:
        """This service for all plants of one action: which plants a plan waters is read once for it."""
        shared = copy(self)
        if self._plants_watered_by_a_plan is not None:
            shared._plants_watered_by_a_plan = cache(self._plants_watered_by_a_plan)
        return shared

    def phase_change_follower(self) -> PhaseChangeFollower:
        """:meth:`follow_phase_change` for all plants of one change."""
        return self.for_one_action().follow_phase_change

    def follow_phase_change(self, plant_key: str, *, previous_phase_key: str | None, tenant_key: str) -> Task | None:
        """Retime the open watering task and its notification after the plant changed phase (F-8 acceptance-4).

        Called once the plant stands in its new phase, whichever way it got there: alone, with its run, detached from
        it, or back by an undo. See :meth:`_follow_changed_interval` for what stays. Nothing is created and nothing
        closed here: that is left to the daily run (REQ-022 "Ruhephasen"), so a phase change never adds a watering.
        """
        plant = self._owned_plant(plant_key, tenant_key)
        if plant is None or not previous_phase_key or previous_phase_key == plant.current_phase_key:
            return None
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            return None
        previous_phase = self._phase_watering(plant.model_copy(update={"current_phase_key": previous_phase_key}))
        return self._follow_changed_interval(
            profile,
            ReminderType.WATERING,
            was=self._interval_now(profile, ReminderType.WATERING, phase=previous_phase),
            answers=None,
            tenant_key=tenant_key,
        )

    def _follow_changed_interval(
        self,
        profile: CareProfile,
        reminder_type: ReminderType,
        *,
        was: int | None,
        answers: Sequence[CareConfirmation] | None,
        tenant_key: str,
    ) -> Task | None:
        """Move the plant's open task to the interval *profile* yields now, where it was *was* before (F-8).

        The one decision for every change nobody made by editing the interval: phase, season and learning.
        Only a task that waits on the date the reminders gave it is moved. It stays where the user or the rain put it:
        postponed, taken back from a deferral, deferred, reopened, in progress, a series, or on any date that does not
        follow from an answer to the reminder. An unchanged interval therefore never resets a date set by hand, and a
        changed one does not either. One case cannot be told apart: an overdue task moved by hand to a day up to today
        looks like one a shorter interval made due there; a longer interval then moves it on, which waters less.

        Args:
            answers: The plant's answers to this reminder up to the change; read here when ``None``.
        """
        now = self._interval_now(profile, reminder_type)
        if self._task_repo is None or was is None or now is None or was == now:
            return None
        plant_key = profile.plant_key
        task = self._task_repo.find_open_care_task(plant_key, reminder_type, tenant_key, include_completed_today=False)
        if task is None or task.status != TaskStatus.PENDING or task.recurrence_rule or task.reopened_at is not None:
            return None
        if task.postponed_from is not None or task.was_deferred:
            return None
        if answers is None:
            answers = self._repo.get_confirmations_by_plant(plant_key, reminder_type, limit=10)
        moves = self._stands_on_a_generated_date(task, answers, was)
        if not moves and not self._stands_on_a_generated_date(task, answers, now):
            return None
        if reminder_type in (ReminderType.WATERING, ReminderType.FERTILIZING) and self._plan_waters(
            plant_key, tenant_key
        ):
            return None
        plant = self._owned_plant(plant_key, tenant_key)
        if plant is None:
            return None
        silenced = reminder_type in silenced_reminder_types(self.current_phase_name(plant), profile)
        if silenced and task.is_from_care_automation:
            return None
        if moves:
            retimed = self._retime_care_task(
                profile,
                reminder_type,
                task,
                tenant_key=tenant_key,
                user_key="",
                only_if_changed=True,
                never_into_the_past=True,
                # The daily run does not close a task it did not create, so an earlier day would water a dry plant.
                never_sooner=silenced,
            )
            if retimed is not None:
                return retimed
        # Moved by an earlier run whose notification write may have failed; a repeat makes up for it.
        self._repair_notification_date(plant_key, reminder_type, tenant_key)
        return None

    def _repair_notification_date(self, plant_key: str, reminder_type: ReminderType, tenant_key: str) -> None:
        """Bring the notification of the plant's open care task to the task's date where it names another one.

        Reads the task again: the caller's copy may be older than a write that just won over it.
        """
        if self._task_repo is None:
            return
        task = self._task_repo.find_open_care_task(plant_key, reminder_type, tenant_key, include_completed_today=False)
        if task is not None:
            self._propagate(lambda p: p.follow_care_task_date(task))

    @staticmethod
    def _stands_on_a_generated_date(task: Task, answers: Sequence[CareConfirmation], interval: int) -> bool:
        """Whether the task's date follows from an answer and *interval*.

        It does one interval after an answer. It also does on any day after that up to today: a reminder whose day had
        passed when the interval became shorter was made due on the day of the change, and stays there until it is done.
        """
        latest = max(answers, key=lambda answer: answer.confirmed_at, default=None)
        if task.due_date is None or latest is None or latest.action == ConfirmAction.SNOOZED:
            return False
        day = utc_day(task.due_date)
        if (day - utc_day(latest.confirmed_at)).days > interval and day <= today_utc():
            return True
        return any(
            (day - utc_day(answer.confirmed_at)).days in (interval, answer.interval_at_time)
            for answer in answers
            if answer.action != ConfirmAction.SNOOZED
        )

    def redetermine_open_care_task(
        self,
        plant_key: str,
        reminder_type: ReminderType,
        *,
        was: int | None,
        tenant_key: str,
    ) -> Task | None:
        """Retime the plant's open care task after an ENGINE-driven interval change (F-8 AC-4).

        The interval edit by a user (:meth:`update_profile`) has always retimed the
        pending task and its notification. A cadence that changes *without* a user —
        the REQ-047 season state machine switching the plant into or out of the
        dormancy-care regime, which :meth:`CareReminderEngine._get_interval_days`
        reads — left the open task on the old date until it was completed, and its
        notification with it. This is that edge: the caller has just changed what
        the engine answers, and the open task and its note follow in the same pass.

        ``was`` is the interval before the change (:meth:`watering_days_now`). Which task moves and how far decides
        :meth:`_follow_changed_interval`, as for a phase change: a date set by hand, postponed or deferred stays, and
        a shorter interval makes nothing overdue. The notification is retimed in
        place and keeps its recipient and read state; with no existing note there is nothing to follow and none is
        created.

        Two watering outcomes are not a retiming (operator decision 2026-11-27, #1061):

        * **The cadence is gone** — the dormancy regime ``dormancy_watering="none"``
          makes the engine answer no watering interval. The open ``PENDING`` task is
          closed as ``SKIPPED`` and its notification is marked done
          (:meth:`_close_care_task_without_care`). Left standing, it kept its
          pre-dormancy date and its note kept escalating as overdue all winter.
          A phase that silences watering (#3446) closes it as well, but only a task
          the care automation created; any other follows the interval.
        * **The cadence is back and no task is open** — leaving that regime. The
          task closed on the way in is not revived; the next occurrence is created
          through the opted-in producer path (:meth:`_materialise_next_watering_task`)
          instead of waiting for the next daily producer run.

        ``tenant_key`` is keyword-only without a default (#2107): a plant the tenant
        does not own — or an empty tenant — writes nothing.

        Returns:
            The retimed, closed or created task, or ``None`` when nothing was written.
        """
        plant = self._owned_plant(plant_key, tenant_key)
        if self._task_repo is None or plant is None:
            return None
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            return None
        task = self._task_repo.find_open_care_task(
            plant_key,
            reminder_type,
            tenant_key,
            include_completed_today=False,
        )
        if reminder_type == ReminderType.WATERING and (
            self._watering_interval_now(profile) is None
            or (task is not None and task.is_from_care_automation and self._phase_silences_watering(plant, profile))
        ):
            if task is None or task.status != TaskStatus.PENDING:
                return None
            return self._close_care_task_without_care(task)
        if task is None:
            if reminder_type == ReminderType.WATERING:
                return self._materialise_next_watering_task(profile, tenant_key=tenant_key, user_key="")
            return None
        return self._follow_changed_interval(profile, reminder_type, was=was, answers=None, tenant_key=tenant_key)

    def close_silenced_care_tasks(self, current: PlantInPhase, profile: CareProfile, *, tenant_key: str) -> list[Task]:
        """Close the plant's open care tasks its current phase silences (REQ-022 "Ruhephasen", #3446).

        The #1061 rule for every silenced type: a task whose reminder no longer applies ends as ``SKIPPED`` with its
        notification, instead of escalating as overdue through the whole rest phase. When the plant leaves the phase
        the daily run creates the next occurrence. Left open: a task the care automation did not create, one in
        progress, and one the user reopened — closing that again every day would overrule the user.

        ``tenant_key`` must own the plant (#2107); otherwise nothing is written.
        """
        plant_key = current.plant.key
        if self._task_repo is None or not plant_key or not tenant_key or current.plant.tenant_key != tenant_key:
            return []
        closed: list[Task] = []
        for reminder_type in silenced_reminder_types(current.phase_name, profile):
            task = self._task_repo.find_open_care_task(
                plant_key, reminder_type, tenant_key, include_completed_today=False
            )
            if task is None or not task.is_from_care_automation:
                continue
            if task.status != TaskStatus.PENDING or task.reopened_at is not None:
                continue
            skipped = self._close_care_task_without_care(task)
            if skipped is not None:
                closed.append(skipped)
        return closed

    def _phase_silences_watering(self, plant: PlantInstance, profile: CareProfile) -> bool:
        return ReminderType.WATERING in silenced_reminder_types(self.current_phase_name(plant), profile)

    def watering_days_now(self, plant_key: str, *, tenant_key: str) -> int | None:
        """The interval the plant is watered at now, season and winter care included; ``None`` without one."""
        if self._owned_plant(plant_key, tenant_key) is None:
            return None
        profile = self._repo.get_profile_by_plant_key(plant_key)
        return self._watering_interval_now(profile) if profile is not None else None

    def _watering_interval_now(self, profile: CareProfile) -> int | None:
        """The watering interval the engine answers for *profile* now; ``None`` means no watering cadence."""
        return self._interval_now(profile, ReminderType.WATERING)

    def watering_interval_in_force(self, profile: CareProfile, *, tenant_key: str) -> WateringIntervalInForce:
        """The interval the plant's watering reminders use now, its source and the next date, for whoever shows it.

        The date is the reminder's own, so a page adds no interval to a date itself (#3465, #1061).
        No next reminder is dated while a nutrient plan of ``tenant_key`` waters the plant or its phase silences it.
        """
        decided = decide_watering_interval(profile, self._phase_watering_of(profile.plant_key))
        by_plan = self._plan_waters(profile.plant_key, tenant_key)
        plant = self._owned_plant(profile.plant_key, tenant_key)
        silent = by_plan or (plant is not None and self._phase_silences_watering(plant, profile))
        days_now = None if silent else self._watering_interval_now(profile)
        next_on = None if days_now is None else self._due_day_now(profile, ReminderType.WATERING, tenant_key)
        return WateringIntervalInForce(decided.days, decided.source, days_now, by_plan, next_on)

    def _interval_now(
        self, profile: CareProfile, reminder_type: ReminderType, *, phase: PhaseWatering | None = None
    ) -> int | None:
        """The interval the reminder of this type uses for the plant today, season and winter care included.

        In the plant's own phase, unless *phase* names another.
        """
        if reminder_type != ReminderType.WATERING:
            phase = NO_PHASE
        return self._engine._get_interval_days(
            profile,
            reminder_type,
            self._hemisphere_for_plant_key(profile.plant_key),
            phase=phase if phase is not None else self._phase_watering_of(profile.plant_key),
        )

    def close_care_tasks_replaced_by_the_plan(self, plant_key: str, *, tenant_key: str) -> list[Task]:
        """Close the watering and fertilizing tasks a nutrient plan replaces once it waters the plant's run (#3450).

        The plan silences both reminders; a task left open from the time without an applying entry would ask for the
        same watering beside the plan task. Only a task the care automation generated is closed. One in progress, one
        the user opened again and a series stay open, as when a phase silences a reminder (#3446).
        """
        if self._task_repo is None or self._owned_plant(plant_key, tenant_key) is None:
            return []
        closed: list[Task] = []
        for reminder_type in (ReminderType.WATERING, ReminderType.FERTILIZING):
            task = self._task_repo.find_open_care_task(
                plant_key, reminder_type, tenant_key, include_completed_today=False
            )
            if task is None or not task.is_from_care_automation or task.recurrence_rule:
                continue
            if task.status != TaskStatus.PENDING or task.reopened_at is not None:
                continue
            skipped = self._close_care_task_without_care(task)
            if skipped is not None:
                closed.append(skipped)
        return closed

    def _close_care_task_without_care(self, task: Task) -> Task | None:
        """Close an open care task that will not be done — ``SKIPPED``, and its notes done (#1061).

        ``SKIPPED`` is the existing "closed, not done" status: the task-queue skip
        (:meth:`TaskService.skip_task`) and the dismissed suggestion
        (:meth:`TaskService.dismiss_suggestion`) end a task with it and stamp
        ``completed_at`` as the closing time. The task stays in the history; every
        open-task reader (``find_open_care_task``, the due-care dispatch, the
        dependency resolver) treats it as closed.

        Deliberately **not** a care event: unlike ``skip_task`` no ``CareConfirmation``
        is written (a ``SKIPPED`` confirmation would become the anchor
        :meth:`get_last_confirmation` returns and enter the adaptive learner's
        history) and no watering log — the plant was not watered, and the next
        cadence after dormancy is measured from the last real watering.

        The notifications follow through the propagation owner, the same hook the
        task-queue skip uses (:meth:`NotificationPropagationService.on_task_completed`):
        the task's ``task.due``/``task.assigned`` rows and the plant's
        ``care.watering`` row (escalations share its group) are stamped read and
        acted, which is what takes them out of the overdue escalation.
        """
        # The care automation writes no recurrence rule: such a task is the user's series, and a skip here ends it.
        if self._task_repo is None or task.recurrence_rule:
            return None
        closed = self._task_repo.skip_pending_task(task, tenant_key=task.tenant_key)
        if closed is None:
            return None  # completed, started or moved since the read: that change wins
        self._propagate(lambda p: p.on_task_completed(closed))
        logger.info("care_task_closed_no_cadence", plant_key=task.entity_key, task_key=task.key)
        return closed

    def _propagate_care_reschedule(
        self,
        profile: CareProfile,
        reminder_type: ReminderType,
        tenant_key: str,
        user_key: str,
        due_date: datetime | None,
        task_key: str | None,
        *,
        announces_new_task: bool,
        settles_overdue: bool = False,
        still_confirmable: bool = False,
    ) -> None:
        """Upsert the plant's care notification to the new cycle (#742, single entry).

        Args:
            announces_new_task: Whether this update announces a **newly created**
                care task rather than retiming the one the user already has. Such an
                occurrence reaches the unread badge when it is due (#769, #3397):
                at once if it is due already, otherwise through
                :meth:`announce_due_reminders`; until then the row stays as the
                preceding confirmation left it.
                A pure retiming keeps the read state — resurfacing a note the user
                deliberately dealt with would be a defect in its own right, and the
                task path behaves the same way (moving a task's due date via
                ``sync_task_due_notification`` also leaves the read state alone).
            settles_overdue: Mark the "Overdue" notifications of the occurrence done: it is not due any more.
            still_confirmable: Keep offering "Done" although the new date lies ahead (a postponed reminder).
        """
        plant_label = self._resolve_plant_label(profile.plant_key)
        if user_key and self._is_human_account is not None and not self._is_human_account(user_key):
            user_key = ""
        self._propagate(
            lambda p: p.sync_care_notification(
                tenant_key=tenant_key,
                user_key=user_key,
                plant_key=profile.plant_key,
                plant_label=plant_label,
                reminder_type=reminder_type,
                due_date=due_date,
                task_key=task_key,
                reset_read=announces_new_task,
                settle_escalations=settles_overdue,
                still_confirmable=still_confirmable,
            )
        )

    def _compute_care_reschedule(
        self,
        profile: CareProfile,
        reminder_type: ReminderType,
        plant_key: str,
    ) -> tuple[datetime | None, str | None]:
        """Compute the ``(due_date, instruction)`` for a rescheduled care task (#622).

        Reuses the existing scheduling machinery so the interval edit never
        duplicates cadence math: the watering path routes through the same
        :meth:`_next_watering_due_date` (RecurrenceEngine) and interval authority
        (:meth:`CareReminderEngine._get_interval_days`) as
        :meth:`ensure_next_watering_task`; every other reminder type reuses the
        engine's :meth:`CareReminderEngine.calculate_due_date`. Both cases anchor on
        the last confirmation (or the profile bootstrap when none exists).
        """
        last = self._repo.get_last_confirmation(plant_key, reminder_type)
        plant_label = self._resolve_plant_label(plant_key)

        if reminder_type == ReminderType.WATERING:
            phase = self._phase_watering_of(plant_key)
            hemisphere = self._hemisphere_for_plant_key(plant_key)
            due_dt = self._next_watering_due_date(
                profile,
                last,
                hemisphere=hemisphere,
                phase=phase,
            )
            interval = self._engine._get_interval_days(
                profile,
                ReminderType.WATERING,
                hemisphere,
                phase=phase,
            )
            instruction = f"Water {plant_label} (every {interval} days)." if interval is not None else None
            return due_dt, instruction

        # Non-watering reminders: the engine owns the cadence and the instruction is
        # the shared per-type text (no interval baked into the string).
        due_date = self._engine.calculate_due_date(profile, reminder_type, last)
        if due_date is None:
            return None, None
        due_dt = datetime(due_date.year, due_date.month, due_date.day, tzinfo=UTC)
        return due_dt, care_reminder_instruction(reminder_type, plant_label)

    def _resolve_plant_label(self, plant_key: str) -> str:
        """Resolve a plant's display label (name → instance id → key) for task text."""
        if self._plant_repo is None:
            return plant_key
        plant = self._plant_repo.get_by_key(plant_key)
        if plant is None:
            return plant_key
        return plant.plant_name or plant.instance_id or plant_key

    def _bed_event_for(
        self,
        plant: PlantInstance | None,
        reminder_type: ReminderType,
        *,
        tenant_key: str,
        performed_at: datetime,
        user_key: str,
        volume_liters: float | None = None,
    ) -> Callable[[str], CareEvent | None]:
        """The care event of a confirmation (REQ-053 GP-FR-106, WP 8.3), as a function of the stored confirmation's key.

        A plant that stands in no bed - a house plant without a location, a location whose site is not the tenant's
        - has nothing to log: the function answers ``None`` and the confirmation is stored alone, with no error.
        Otherwise the bed is the plant's location, tenant and site are the **site's**, and the event is made by
        the mapper of the M4 backfill (``trigger = reminder``): one mapping per source, whoever writes it.
        ``volume_liters`` is the volume the caller typed; none is invented.

        ``user_key`` is the confirming caller and becomes the event's performer and author (REQ-053 §32.8 Pkt. 2,
        #2517). It has no default: every entry path - REST, the notification action, the task queue, MCP - must
        name its caller, so a new path cannot store a confirmation without a performer by forgetting it.
        """
        if plant is None or self._site_repo is None:
            return _NO_EVENT
        # The bed is the plant's location; a plant placed in a slot only (written before v0100) stands in the
        # slot's location - the same walk the backfill scan makes, so live and backfilled lines agree.
        location_key = plant.location_key
        if not location_key and plant.slot_key:
            slot = read_slot(self._site_repo, plant.slot_key, tenant_key)
            location_key = slot.location_key if slot is not None else None
        if not location_key:
            return _NO_EVENT
        location = find_owned_location(self._site_repo, location_key, tenant_key)
        site = self._site_repo.get_site_by_key(location.site_key) if location is not None else None
        if location is None or site is None or not site.tenant_key or site.tenant_key != tenant_key:
            return _NO_EVENT
        plant_key = plant.key or ""
        anchor = BedAnchor(
            tenant_key=site.tenant_key,
            site_key=location.site_key,
            location_key=location.key or location_key,
            plant_keys=(plant_key,) if plant_key else (),
        )

        def build(confirmation_key: str) -> CareEvent | None:
            try:
                return map_document(
                    CARE_CONFIRMATIONS,
                    {"_key": confirmation_key, "reminder_type": reminder_type.value},
                    anchor,
                    performed_at,
                    trigger=TRIGGER_REMINDER,
                    performed_by_user_key=user_key or None,
                    # The confirming caller recorded the line and may correct it (GP-NFR-054, GP-API-036).
                    created_by=user_key or None,
                    quantity=volume_liters,
                    unit="l" if volume_liters else None,
                )
            except ValueError as exc:  # pydantic's ValidationError is one
                # The care log is a mirror of the confirmation: a line the model refuses must not block the user's
                # confirmation. The consistency job (WP 8.2) closes the gap with the same mapper.
                logger.error(
                    "care_confirmation.event_refused", reminder_type=reminder_type.value, error_type=type(exc).__name__
                )
                return None

        return build

    @source_change_batch()
    def confirm_reminder(
        self,
        plant_key: str,
        reminder_type: ReminderType,
        notes: str | None = None,
        *,
        volume_liters: float | None = None,
        fertilizers_used: list[dict] | None = None,
        measured_ec: float | None = None,
        measured_ph: float | None = None,
        tenant_key: str,
        user_key: str,
        occurrence: str | None = None,
        announced_task_key: str | None = None,
        answered_since: datetime | None = None,
        claim: Callable[[TransitionContext], bool] | None = None,
    ) -> CareConfirmation:
        """Confirm a care reminder for a plant ``tenant_key`` owns.

        ``occurrence`` is what the caller's dashboard entry carried (F-24). A reminder answered since is refused with
        :class:`CareReminderAnsweredError` and nothing is written; without it every call confirms, as before.
        ``announced_task_key``, ``answered_since`` and ``claim`` refuse the same way
        (:meth:`confirm_announced_reminder`).

        ``user_key`` (keyword-only, no default) is the confirming caller: the performer of the care event the
        confirmation logs (REQ-053 §32.8 Pkt. 2, #2517) and the recipient of the follow-up care notification.

        SEC-001 / #2107: the plant is verified against ``tenant_key`` (keyword-only,
        no default) before any care state is touched. A foreign or unknown key
        fails closed with ``NotFoundError`` (404, never 403), so a plant's
        existence is not disclosed across the boundary. Until #2107 the check ran
        only ``if tenant_key`` — an opt-in the REST route did not opt into for months.
        """
        needed_for = f"the {reminder_type.value} of plant '{plant_key}'"
        with naming_what_it_was_needed_for(needed_for):
            plant = self._require_owned_plant(plant_key, tenant_key)

        # #1713: the fertilizer lines are request values and end up on the
        # WateringLog below. Checked against the tenant the log will carry, and
        # before the care profile may be created, so a refusal writes nothing.
        if reminder_type in (ReminderType.WATERING, ReminderType.FERTILIZING) and self._watering_log_repo is not None:
            assert_fertilizers_visible(
                self._fertilizer_repo,
                (f.get("fertilizer_key") for f in (fertilizers_used or [])),
                tenant_key=tenant_key,
                field="fertilizers_used",
                owner="CareReminderService",
            )

        with naming_what_it_was_needed_for(needed_for):
            profile = self._get_or_create_profile(plant_key, may_create=True)
        answer_id = self._claim_occurrence(plant_key, reminder_type, occurrence)
        now = datetime.now(UTC)
        is_feeding_type = reminder_type in (ReminderType.WATERING, ReminderType.FERTILIZING)
        watering_log: WateringLog | None = None
        if is_feeding_type and self._watering_log_repo is not None:
            watering_log = WateringLog(
                # Stamp the tenant so the confirmation's log is visible in the
                # global Gießprotokoll view, which filters strictly on tenant_key
                # (#580). The tenant was verified to own the plant above.
                tenant_key=tenant_key,
                performed_by_user_key=user_key or None,
                logged_at=now,
                application_method=ApplicationMethod.DRENCH,
                volume_liters=volume_liters or 1.0,
                slot_keys=[plant.slot_key or "default"],
                plant_keys=[plant_key],
                ec_before=measured_ec,
                ph_before=measured_ph,
                fertilizers_used=[
                    WateringLogFertilizer(fertilizer_key=f["fertilizer_key"], ml_per_liter=f["ml_applied"])
                    for f in (fertilizers_used or [])
                ],
                notes=notes,
            )
        with naming_what_it_was_needed_for(needed_for):
            answer = self._care_answer(
                plant,
                profile,
                reminder_type,
                ConfirmAction.CONFIRMED,
                now,
                tenant_key=tenant_key,
                user_key=user_key,
                notes=notes,
                completion_client_event_id=answer_id,
                watering_log=watering_log,
                event_for=self._bed_event_for(
                    plant,
                    reminder_type,
                    tenant_key=tenant_key,
                    performed_at=now,
                    user_key=user_key,
                    volume_liters=volume_liters if is_feeding_type else None,
                ),
                next_in_series=self._series_after(plant_key, reminder_type, tenant_key=tenant_key),
            )
        answered: CareAnswered | None = None
        try:
            with self.transition(tenant_key=tenant_key) as context, naming_what_it_was_needed_for(needed_for):
                may_record = claim is None or claim(context)
                if may_record and not self._is_answered(
                    context, plant_key, reminder_type, announced_task_key, answered_since, tenant_key=tenant_key
                ):
                    answered = self.write_care_answer(context, answer, tenant_key=tenant_key)
        except (DuplicateError, WriteConflictError) as exc:
            # Another request answered at the same time: its watering counts, and of this one nothing is stored. After a
            # 1200 it may still be uncommitted, so that stays a conflict the caller can repeat.
            if answer_id and is_client_event_conflict(exc.details):
                raise CareReminderAnsweredError from exc
            raise
        if answered is None:
            raise CareReminderAnsweredError  # after the commit: what ``claim`` stamped stays
        self.learn_from(answered, tenant_key=tenant_key)
        return answered.confirmation

    def _is_answered(
        self,
        context: TransitionContext,
        plant_key: str,
        reminder_type: ReminderType,
        announced_task_key: str | None,
        since: datetime | None,
        *,
        tenant_key: str,
    ) -> bool:
        """Whether somebody else answered the announced reminder, read in the transaction that would answer it again.

        Asked before the transaction only, a confirmation committed in between was recorded a second time (#1061).
        """
        if self._names_completed_reminder(context.tasks, announced_task_key, plant_key, tenant_key=tenant_key):
            return True
        return since is not None and context.care.was_confirmed_since(plant_key, reminder_type, since)

    # ── The care half of the completion transition (F-9, ADR-008) ──
    #
    # Every way to answer a care reminder takes the same three steps: an answer is prepared (reads only), written
    # inside the one transaction, and learned from after the commit. ``TaskService`` runs them for a task ticked off
    # or skipped in the task list, ``WateringLogService`` for an entry in the watering log.

    def _care_answer(
        self,
        plant: PlantInstance,
        profile: CareProfile,
        reminder_type: ReminderType,
        action: ConfirmAction,
        done_at: datetime,
        *,
        tenant_key: str,
        user_key: str,
        task_key: str | None = None,
        notes: str | None = None,
        completion_client_event_id: str | None = None,
        watering_log: WateringLog | None = None,
        event_for: Callable[[str], CareEvent | None] | None = None,
        teaches: bool = True,
        next_in_series: Task | None = None,
    ) -> CareAnswer:
        plant_key = plant.key or profile.plant_key
        is_watering = reminder_type == ReminderType.WATERING
        outlook: WateringOutlook | None = None
        if is_watering and action == ConfirmAction.CONFIRMED:
            outlook = self._watering_outlook(PlantInPhase(plant, self.current_phase_name(plant)), profile, tenant_key)
        return CareAnswer(
            profile=profile,
            confirmation=CareConfirmation(
                plant_key=plant_key,
                care_profile_key=profile.key or "",
                reminder_type=reminder_type,
                action=action,
                confirmed_at=done_at,
                task_key=task_key,
                notes=notes,
                interval_at_time=self._interval_now(profile, reminder_type),
                # Without a base no later watering learns from it either (:meth:`_learned_interval`).
                interval_base_days=self._base_to_record(profile, reminder_type) if teaches else None,
                completion_client_event_id=completion_client_event_id,
            ),
            tenant_key=tenant_key,
            plant_label=self._resolve_plant_label(plant_key),
            recipient=self._person(user_key),
            event_for=event_for,
            watering_log=watering_log,
            outlook=outlook,
            phase=self._phase_watering(plant) if is_watering else NO_PHASE,
            teaches=teaches,
            next_in_series=next_in_series,
        )

    def _person(self, user_key: str) -> str:
        """*user_key* if a person reads its notifications, else nobody: a service account reads none (#3397)."""
        if not user_key or self._is_human_account is None:
            return user_key
        try:
            return user_key if self._is_human_account(user_key) else ""
        except PydanticValidationError:
            # Whom a notification goes to does not decide whether the care counts (#1061).
            logger.warning("care_notification_recipient_unreadable")
            return ""

    def _watering_outlook(self, current: PlantInPhase, profile: CareProfile, tenant_key: str) -> WateringOutlook:
        plant = current.plant
        return WateringOutlook(
            current=current,
            # The season of the interval is the season at the plant's site (#3201).
            hemisphere=self._hemisphere_of(plant),
            phase=self._phase_watering(plant),
            by_plan=profile.auto_create_watering_task and self._plan_waters(profile.plant_key, tenant_key),
        )

    def _series_after(self, plant_key: str, reminder_type: ReminderType, *, tenant_key: str) -> Task | None:
        """The next task of the series the plant's open reminder belongs to, ``None`` for a single task."""
        if self._task_repo is None or self._next_in_series is None:
            return None
        task = self._task_repo.find_open_care_task(plant_key, reminder_type, tenant_key, include_completed_today=False)
        if task is None or not task.recurrence_rule:
            return None
        return self._next_in_series(task)

    def write_care_answer(
        self,
        context: TransitionContext,
        answer: CareAnswer,
        *,
        tenant_key: str,
        closed_task: Task | None = None,
        watering_log_key: str | None = None,
    ) -> CareAnswered:
        """Store *answer* in the transaction of *context*: confirmation, log, task, notification and next reminder.

        Args:
            closed_task: The task the caller closed in this transaction (task list). Without it the plant's open
                reminder is closed here, if it is due.
            watering_log_key: The log the caller stored in this transaction (watering log).
        """
        _require_answer_of(answer, tenant_key)
        confirmation = answer.confirmation
        plant_key, reminder_type = confirmation.plant_key, confirmation.reminder_type
        in_task_list = closed_task is not None
        if answer.watering_log is not None and not in_task_list:
            watering_log_key = context.watering_logs.create(answer.watering_log).key
        # Asked before the task is closed: a deferred watering teaches nothing, on every path (F-30 acceptance-4).
        deferred = (
            closed_task.was_deferred
            if closed_task is not None
            else answers_deferred_reminder(context.tasks, plant_key, reminder_type, tenant_key=tenant_key)
        )
        done = confirmation.action == ConfirmAction.CONFIRMED
        created = self._store_confirmation(
            context,
            answer,
            confirmation.model_copy(
                update={"watering_log_key": watering_log_key, "closes_deferred_task": done and deferred}
            ),
        )
        if not done:
            return CareAnswered(answer, created, closed_task)
        if answer.watering_log is not None and in_task_list:
            context.watering_logs.create(answer.watering_log)

        learns = answer.teaches and answer.profile.adaptive_learning_enabled and not deferred
        backdated = utc_day(confirmation.confirmed_at) < today_utc()
        history: list[CareConfirmation] = []
        if learns or backdated:
            history = list(context.care.get_confirmations_by_plant(plant_key, reminder_type, limit=10))
        profile = learned = None
        if learns:
            profile = learned = self._profile_learned_from(answer, history)
        profile = profile or answer.profile

        # An entry made up for a day before the last confirmation answers nothing that is open now.
        answered_since = backdated and any(
            c.action == ConfirmAction.CONFIRMED and c.confirmed_at > confirmation.confirmed_at for c in history
        )
        if not in_task_list and not answered_since:
            closed_task = self._complete_pending_care_task(
                context.tasks, plant_key, reminder_type, tenant_key=tenant_key
            )
            if closed_task is not None and answer.next_in_series is not None:
                self._continue_series(context.tasks, closed_task, answer.next_in_series, tenant_key=tenant_key)
        if not in_task_list and not answered_since:
            # #742 — mark the plant's in-app care notification done (badge drops).
            self._tell(
                context,
                lambda p: p.on_care_confirmed(tenant_key=tenant_key, plant_key=plant_key, reminder_type=reminder_type),
            )

        base: CareConfirmation | None = None if in_task_list else created
        if backdated:
            confirmed = [c for c in history if c.action == ConfirmAction.CONFIRMED]
            base = max(confirmed, key=lambda c: c.confirmed_at, default=created)
        next_task = self._write_next_watering(context, answer, profile, base, closed_task)
        return CareAnswered(
            answer,
            created,
            closed_task,
            next_task=next_task,
            learned_profile=learned,
            earlier=[c for c in history if c.key != created.key] if learned is not None else (),
        )

    @staticmethod
    def _store_confirmation(
        context: TransitionContext, answer: CareAnswer, confirmation: CareConfirmation
    ) -> CareConfirmation:
        profile_key = answer.profile.key or ""
        if answer.event_for is not None:
            return context.care.create_confirmation_logged(
                confirmation,
                profile_key=profile_key,
                plant_key=confirmation.plant_key,
                event_for=answer.event_for,
            )
        created = context.care.create_confirmation(confirmation)
        if created.key and profile_key:
            context.care.create_confirmation_edges(created.key, profile_key, confirmation.plant_key)
        return created

    @staticmethod
    def _continue_series(tasks: ITaskRepository, closed: Task, following: Task, *, tenant_key: str) -> None:
        """The next task of a series, once per closed task: a reopened one may have its successor already (#3367)."""
        if following.parent_recurring_task_key != closed.key:
            return
        if closed.reopened_at is not None and tasks.has_recurrence_follow_up(closed.key or "", tenant_key=tenant_key):
            return
        tasks.create_task(following)

    def _write_next_watering(
        self,
        context: TransitionContext,
        answer: CareAnswer,
        profile: CareProfile,
        last_confirmation: CareConfirmation | None,
        closed_task: Task | None,
    ) -> Task | None:
        """The plant's next watering reminder and its notification; ``None`` for every other reminder.

        The task closed in this transaction is handed on, so that the completed-today rule cannot take it for the
        next one and end the plant's reminders (#761/#768). The note stays read: the next watering takes it over when
        it is due (:meth:`announce_due_reminders`), at once only if it is due already (#3397).
        """
        if answer.outlook is None or answer.outlook.by_plan or not profile.auto_create_watering_task:
            return None
        next_task = self.ensure_next_watering_task(
            profile,
            last_confirmation,
            just_completed_task=closed_task,
            tenant_key=answer.tenant_key,
            outlook=answer.outlook,
            context=context,
        )
        if next_task is not None:
            self._tell(
                context,
                lambda p: p.sync_care_notification(
                    tenant_key=answer.tenant_key,
                    user_key=answer.recipient,
                    plant_key=profile.plant_key,
                    plant_label=answer.plant_label,
                    reminder_type=ReminderType.WATERING,
                    due_date=next_task.due_date,
                    task_key=next_task.key,
                    reset_read=True,
                ),
            )
        return next_task

    def _profile_learned_from(self, answer: CareAnswer, history: Sequence[CareConfirmation]) -> CareProfile | None:
        """The profile with the interval *history* teaches, ``None`` when it teaches nothing. Stored by nobody yet."""
        reminder_type, base_days = answer.confirmation.reminder_type, answer.confirmation.interval_base_days
        learned = self._learned_interval(answer.profile, reminder_type, history, base_days, phase=answer.phase)
        if learned is None:
            return None
        changes: dict[str, int | None] = {"fertilizing_interval_learned": learned}
        if reminder_type == ReminderType.WATERING:
            changes = {"watering_interval_learned": learned, "watering_interval_learned_base": base_days}
        return CareProfile(**{**answer.profile.model_dump(), **changes})

    def learn_from(self, answered: CareAnswered, *, tenant_key: str) -> None:
        """Store the learned interval and let an open reminder that is not due yet follow it (F-8), after the commit.

        The answer is stored: a failure here is logged and the next one learns again. Raised, it would make the user
        repeat an answer that counts.
        """
        learned, answer = answered.learned_profile, answered.answer
        _require_answer_of(answer, tenant_key)
        if learned is None:
            return
        reminder_type = answer.confirmation.reminder_type
        try:
            # Read again: another reminder of the plant answered in the same batch, or its owner, wrote it meanwhile.
            profile = self._repo.get_profile_by_plant_key(learned.plant_key)
            if profile is None:
                return
            if reminder_type == ReminderType.WATERING:
                if profile.watering_interval_source == "user":
                    return  # the user set an interval since, which nothing learned replaces (#3465)
                profile.watering_interval_learned = learned.watering_interval_learned
                profile.watering_interval_learned_base = learned.watering_interval_learned_base
            else:
                profile.fertilizing_interval_learned = learned.fertilizing_interval_learned
            self._repo.update_profile(profile.key or "", profile)
            if answered.closed_task is None:
                self._follow_changed_interval(
                    profile,
                    reminder_type,
                    was=answer.confirmation.interval_at_time,
                    answers=answered.earlier,
                    tenant_key=tenant_key,
                )
        except SoftTimeLimitExceeded:
            raise
        except Exception as exc:  # noqa: BLE001 - see above
            logger.warning("care_interval_not_learned", plant_key=learned.plant_key, error=loggable_error(exc))

    def _learned_interval(
        self,
        profile: CareProfile,
        reminder_type: ReminderType,
        history: Sequence[CareConfirmation],
        base_days: int | None,
        *,
        phase: PhaseWatering,
    ) -> int | None:
        """The interval learned from the plant's confirmations, ``None`` when they teach nothing.

        Watering counts the latest confirmations that followed the interval in force (#3465). One from another phase,
        or from before the base was recorded, answered a reminder that came at another rhythm; learning from it would
        carry the short interval of a phase over into the species' own.
        """
        if reminder_type == ReminderType.WATERING:
            confirmed = sorted(
                (c for c in history if c.action == ConfirmAction.CONFIRMED), key=lambda c: c.confirmed_at, reverse=True
            )
            if len(confirmed) > 1 and utc_day(confirmed[0].confirmed_at) == utc_day(confirmed[1].confirmed_at):
                return None  # a second watering on the day ends no new interval
            history = list(takewhile(lambda c: c.interval_base_days == base_days, confirmed))
        return self._engine.apply_adaptive_learning(profile, reminder_type, list(history), phase=phase)

    def confirm_announced_reminder(
        self,
        plant_key: str,
        reminder_type: ReminderType,
        *,
        announced_task_key: str | None,
        tenant_key: str,
        user_key: str,
        answered_since: datetime | None = None,
        claim: Callable[[TransitionContext], bool] | None = None,
    ) -> CareConfirmation | None:
        """Confirm the reminder a notification announces — once per announced task (REQ-030 §4.2, #3397).

        A notification can outlive its occurrence: the daily batch writes a row of its own, which completing the task
        does not close. Its button would then log the same watering a second time. A row that names a task already
        **completed** therefore records nothing; every other row (open, skipped or unnamed task) is confirmed.

        Args:
            answered_since: Record nothing either if the reminder was confirmed at or after this instant. For a row
                that names no task, nothing else tells that somebody confirmed the same care just now.
            claim: Stamps the notification in the transaction of the confirmation and says whether this call may
                record the care. A confirmation that fails takes the stamp back with it (#1061).

        Returns:
            The confirmation, or ``None`` when the announced reminder was answered before. Both are asked inside the
            transaction that stores the confirmation.
        """
        try:
            return self.confirm_reminder(
                plant_key,
                reminder_type,
                tenant_key=tenant_key,
                user_key=user_key,
                announced_task_key=announced_task_key,
                answered_since=answered_since,
                claim=claim,
            )
        except CareReminderAnsweredError:
            return None

    def is_completed_reminder(self, task_key: str | None, plant_key: str, *, tenant_key: str) -> bool:
        """Whether *task_key* names a completed task of this plant and tenant."""
        return self._names_completed_reminder(self._task_repo, task_key, plant_key, tenant_key=tenant_key)

    @staticmethod
    def _named_task(tasks: ITaskRepository | None, task_key: str | None, *, tenant_key: str) -> Task | None:
        """The tenant's task behind the key a notification names; ``None`` for an unknown or a foreign one."""
        if not task_key or tasks is None:
            return None
        task = owned_or_conflict(
            lambda: tasks.get_task_by_key(task_key),
            lambda: tasks.stored_owner(task_key) == tenant_key,
            entity="Task",
            key=task_key,
        )
        return task if task is not None and task.tenant_key == tenant_key else None

    @classmethod
    def _names_completed_reminder(
        cls, tasks: ITaskRepository | None, task_key: str | None, plant_key: str, *, tenant_key: str
    ) -> bool:
        task = cls._named_task(tasks, task_key, tenant_key=tenant_key)
        return task is not None and task.entity_key == plant_key and task.status == TaskStatus.COMPLETED.value

    def reopened_at(self, task_key: str | None, *, tenant_key: str) -> datetime | None:
        """When the tenant's task was last reopened, ``None`` if never: a confirmation from before is taken back."""
        task = self._named_task(self._task_repo, task_key, tenant_key=tenant_key)
        return task.reopened_at if task is not None else None

    def require_due_reminder(
        self, task_key: str | None, plant_key: str, reminder_type: ReminderType, *, tenant_key: str
    ) -> None:
        """Refuse (422) to confirm an open reminder ahead of its due day through its notification (#3397).

        Such a confirmation would leave the task open (only a due one is completed) and could be repeated on the due
        day, so "once per task" would not hold. Early care is recorded in the care overview, which names no task.
        Without *task_key* the plant's open reminder of the type counts. A deferred reminder counts by its original
        date, see :func:`_is_due`.
        """
        if self._task_repo is None:
            return
        if task_key:
            task = self._named_task(self._task_repo, task_key, tenant_key=tenant_key)
        else:
            task = self._task_repo.find_open_care_task(
                plant_key, reminder_type, tenant_key, include_completed_today=False
            )
        if task is None or task.tenant_key != tenant_key or task.entity_key != plant_key:
            return
        due_date = _confirmable_from(task)
        if due_date and task.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS) and not is_due_by_today(due_date):
            raise ValidationError(
                "This reminder is not due yet. Record care you did early in the care overview.",
                details=[
                    {
                        "field": "task_key",
                        "reason": "The reminder is not due yet.",
                        "code": "reminder_not_due",
                        "due_date": utc_day(due_date).isoformat(),
                    }
                ],
            )

    def confirmed_since(self, plant_key: str, reminder_type: ReminderType, since: datetime, *, tenant_key: str) -> bool:
        """Whether this reminder of the tenant's plant was confirmed at or after *since*, on any path."""
        if self._owned_plant(plant_key, tenant_key) is None:
            return False
        return self._repo.was_confirmed_since(plant_key, reminder_type, since)

    def _resolve_care_task_context(
        self,
        task: Task,
        tenant_key: str,
    ) -> tuple[str, CareProfile, ReminderType] | None:
        """Resolve and tenant-verify the plant, profile and reminder type of a care task.

        The single gate both task-queue bridges (:meth:`record_care_task_completion`
        and :meth:`record_care_task_skip`) pass through, so neither can write into a
        foreign tenant's care state. Returns ``None`` — a silent no-op for the
        caller — when any of these does not hold:

        * the task is a ``care_reminder`` on a ``plant_instance`` and names a plant;
        * the task itself belongs to ``tenant_key`` (defence in depth: the router
          already verifies it, but the service must not depend on that);
        * the plant belongs to ``tenant_key`` (:meth:`_owned_plant`) — the
          check the completion bridge was missing (SEC-001): ``entity_key`` is
          caller-supplied at task creation and is *not* validated against the
          creating tenant, so a task in tenant A can point at a plant in tenant B;
        * the plant has a care profile and the task has a ``reminder_type``.
        """
        if task.category != TaskCategory.CARE_REMINDER or task.entity_type != "plant_instance":
            return None
        plant_key = task.entity_key
        if not plant_key:
            return None
        if task.tenant_key != tenant_key:
            return None
        if self._owned_plant(plant_key, tenant_key) is None:
            return None

        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            return None

        if task.reminder_type is None:
            return None
        return plant_key, profile, task.reminder_type

    def prepare_watering_log_answer(self, plant_key: str, log: WateringLog, *, tenant_key: str) -> CareAnswer | None:
        """What an entry in the watering log means for the reminder of one of its plants (#548, F-9).

        The same as ticking the watering off: the open task is closed, the next one scheduled and announced, and the
        interval learned - from the day the entry names, not from the moment it is typed in. ``None`` (nothing is
        written for the plant) for a plant of another tenant or an unknown one, and for one without a care profile.
        """
        plant = self._owned_plant(plant_key, tenant_key)
        profile = self._repo.get_profile_by_plant_key(plant_key) if plant is not None else None
        if plant is None or profile is None:
            return None
        return self._care_answer(
            plant,
            profile,
            ReminderType.WATERING,
            ConfirmAction.CONFIRMED,
            log.logged_at or datetime.now(UTC),
            tenant_key=tenant_key,
            user_key=log.performed_by_user_key or "",
            teaches=not log.is_supplemental
            and log.application_method in applications_of_the_same_kind(ApplicationMethod.DRENCH),
            next_in_series=self._series_after(plant_key, ReminderType.WATERING, tenant_key=tenant_key),
        )

    @source_change_batch()
    def record_care_task_completion(
        self,
        task: Task,
        *,
        tenant_key: str,
        user_key: str,
        completion_client_event_id: str | None = None,
    ) -> Task | None:
        """Mirror a completed care-reminder task into the plant's care state (REQ-022).

        The task-queue completion bridge: when a ``care_reminder`` task on a plant
        instance is completed from the task queue, the plant's care state must move
        exactly as it does on the dashboard-confirmation path — a ``CareConfirmation``
        (plus its graph edges) is written, a watering/fertilizing log is
        materialised, and for watering the next occurrence is scheduled and the
        interval learned (:meth:`write_care_answer`, :meth:`learn_from`).

        ``TaskService`` runs those steps itself, inside the transaction of the completion (F-9). This method is for
        its replay: a completion stored by an earlier version may have lost its care half.

        ``tenant_key`` (the completing request's tenant, #580) is stamped onto the
        generated log so it surfaces in the global Gießprotokoll view. It is also
        the tenant every write is verified against: a task or plant belonging to
        another tenant is refused (:meth:`_resolve_care_task_context`, SEC-001).

        ``user_key`` (keyword-only, no default) is the completing caller and becomes the performer of the care event
        the confirmation logs, exactly as on the dashboard path (REQ-053 §32.8 Pkt. 2, #2517).

        Non-care tasks, non-plant entities, foreign tasks/plants and plants without
        a care profile are no-ops. Returns the newly scheduled follow-up watering
        task, or ``None``.

        REQ-053 WP 9.3: a buffered completion (``completion_client_event_id``, the id of the completing *request* -
        never read from the task, whose stored id may be an earlier completion's) confirms exactly once. Its replay
        runs this again - a first attempt may have died between the commit and this follow-up - and a confirmation
        that is there already is written neither twice nor with a second watering log. The next occurrence keeps
        its own dedup (#768) and is tried again.
        """
        found = self._resolve_care_task_context(task, tenant_key)
        if found is None:
            return None
        plant_key, _profile, reminder_type = found
        completion_id = completion_client_event_id
        if completion_id and self._repo.find_confirmation_by_completion(plant_key, completion_id) is not None:
            return self._next_watering_after(task, plant_key, reminder_type, tenant_key=tenant_key)
        answer = self.prepare_care_task_completion(
            task, tenant_key=tenant_key, user_key=user_key, completion_client_event_id=completion_id
        )
        if answer is None:
            return None
        try:
            with self.transition(tenant_key=tenant_key) as context:
                answered = self.write_care_answer(context, answer, tenant_key=tenant_key, closed_task=task)
        except DuplicateError as exc:
            # A concurrent replay of the same completion confirmed first (the unique index of v0106).
            if not (completion_id and is_client_event_conflict(exc.details)):
                raise
            return self._next_watering_after(task, plant_key, reminder_type, tenant_key=tenant_key)
        except WriteConflictError:
            # 1200: the twin's confirmation may still be uncommitted - only a confirmation that is there now counts.
            if not completion_id or self._repo.find_confirmation_by_completion(plant_key, completion_id) is None:
                raise
            return self._next_watering_after(task, plant_key, reminder_type, tenant_key=tenant_key)
        self.learn_from(answered, tenant_key=tenant_key)
        return answered.next_task

    def prepare_care_task_completion(
        self, task: Task, *, tenant_key: str, user_key: str, completion_client_event_id: str | None
    ) -> CareAnswer | None:
        """What completing *task* means for the plant's care state; ``None`` when it answers no care reminder.

        *task* is the task as the completion stores it: its ``completed_at`` is the day the care was done.
        """
        found = self._resolve_care_task_context(task, tenant_key)
        plant = self._owned_plant(found[0], tenant_key) if found is not None else None
        if found is None or plant is None:
            return None
        plant_key, profile, reminder_type = found
        done_at = task.completed_at or datetime.now(UTC)
        watering_log: WateringLog | None = None
        if self._watering_log_repo is not None and reminder_type in (ReminderType.WATERING, ReminderType.FERTILIZING):
            watering_log = WateringLog(
                tenant_key=tenant_key,
                performed_by_user_key=user_key or None,
                logged_at=done_at,
                application_method=ApplicationMethod.DRENCH,
                volume_liters=1.0,
                slot_keys=self._resolve_slot_keys(plant_key) or ["default"],
                plant_keys=[plant_key],
                notes=f"Auto-created from task completion ({task.key}).",
            )
        return self._care_answer(
            plant,
            profile,
            reminder_type,
            ConfirmAction.CONFIRMED,
            done_at,
            tenant_key=tenant_key,
            user_key=user_key,
            task_key=task.key,
            notes=task.completion_notes,
            completion_client_event_id=completion_client_event_id,
            watering_log=watering_log,
            event_for=self._bed_event_for(
                plant, reminder_type, tenant_key=tenant_key, performed_at=done_at, user_key=user_key
            ),
        )

    def _next_watering_after(
        self, task: Task, plant_key: str, reminder_type: ReminderType, *, tenant_key: str
    ) -> Task | None:
        """The next watering after a completion confirmed before, if a version before F-9 lost it."""
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if reminder_type != ReminderType.WATERING or profile is None or not profile.auto_create_watering_task:
            return None
        if self._plan_waters(plant_key, tenant_key):
            return None
        return self.ensure_next_watering_task(profile, just_completed_task=task, tenant_key=tenant_key)

    def record_care_task_skip(
        self,
        task: Task,
        *,
        tenant_key: str,
    ) -> CareConfirmation | None:
        """Mirror a skipped care-reminder task into the plant's care state (REQ-022).

        The skip sibling of :meth:`record_care_task_completion`: skipping a
        ``care_reminder`` task from the task queue records a ``SKIPPED``
        :class:`CareConfirmation` (plus its graph edges) so the plant's care
        history shows the deliberate omission and the adaptive interval learner
        sees it. Unlike a completion it materialises no log and schedules no
        follow-up — a skip is not a care event.

        This composition used to live inline in the API layer, reaching around the
        service into its repository and engine (NFR-001 violation); that also made
        it bypass the tenant guard. It now shares the single gate
        (:meth:`_resolve_care_task_context`), so a task or plant belonging to
        another tenant is refused (SEC-001).

        Returns the persisted confirmation, or ``None`` when the task is not a
        tenant-owned care reminder on a profiled plant.
        """
        answer = self.prepare_care_task_skip(task, tenant_key=tenant_key)
        if answer is None:
            return None
        with self.transition(tenant_key=tenant_key) as context:
            return self.write_care_answer(context, answer, tenant_key=tenant_key, closed_task=task).confirmation

    def prepare_care_task_skip(self, task: Task, *, tenant_key: str) -> CareAnswer | None:
        """What skipping *task* means for the plant's care state; ``None`` when it answers no care reminder."""
        found = self._resolve_care_task_context(task, tenant_key)
        plant = self._owned_plant(found[0], tenant_key) if found is not None else None
        if found is None or plant is None:
            return None
        _plant_key, profile, reminder_type = found
        return self._care_answer(
            plant,
            profile,
            reminder_type,
            ConfirmAction.SKIPPED,
            datetime.now(UTC),
            tenant_key=tenant_key,
            user_key="",
            task_key=task.key,
        )

    def _phase_watering_of(self, plant_key: str) -> PhaseWatering:
        """:meth:`_phase_watering` for a caller that holds the plant's key only."""
        plant = self._plant_repo.get_by_key(plant_key) if self._plant_repo is not None and plant_key else None
        return self._phase_watering(plant) if plant is not None else NO_PHASE

    def _phase_watering(self, plant: PlantInstance) -> PhaseWatering:
        """What the plant's current phase, its species and its cultivar say about the watering interval (#3465).

        Species and cultivar only as far as the plant's tenant may read them, as everywhere in this service.
        """
        phase = self._phase_value(plant.current_phase_key)
        species = self._resolve_species(plant.species_key, self._species_cache, plant.tenant_key)
        cultivar = self._resolve_cultivar(plant.cultivar_key, plant.tenant_key)
        guide = _watering_guide_of(species, cultivar)
        return phase_watering(
            phase.name,
            phase.days,
            is_species_phase=phase.species_key is not None and phase.species_key == plant.species_key,
            own_phases=self._phases_of_the_species(species.key) if species is not None and species.key else (),
            cultivar_overrides=cultivar.phase_watering_overrides if cultivar is not None else None,
            guide_days=guide.interval_days if guide is not None else None,
        )

    def _phase_value(self, phase_key: str | None) -> _PhaseValue:
        """Name and interval of a phase: the entry of a phase sequence, else a growth phase of a lifecycle."""
        if not phase_key:
            return _PhaseValue()
        if phase_key not in self._phase_values:
            self._phase_values[phase_key] = self._read_phase_value(phase_key)
        return self._phase_values[phase_key]

    def _read_phase_value(self, phase_key: str) -> _PhaseValue:
        sequences = self._phase_seq_repo
        entry = sequences.get_entry_by_key(phase_key) if sequences is not None else None
        if sequences is not None and entry is not None:
            definition = sequences.get_definition_by_key(entry.phase_definition_key)
            if definition is None:
                return _PhaseValue()
            species_key = None
            if not definition.is_system:
                sequence = sequences.get_sequence_by_key(entry.phase_sequence_key)
                if sequence is not None and not sequence.is_system:
                    species_key = sequence.species_key or None
            return _PhaseValue(definition.name, definition.watering_interval_days, species_key)
        phase = self._lifecycle_repo.get_phase_by_key(phase_key) if self._lifecycle_repo is not None else None
        return _PhaseValue(phase.name, phase.watering_interval_days) if phase is not None else _PhaseValue()

    def _phases_of_the_species(self, species_key: str) -> list[OwnPhase]:
        if self._lifecycle_repo is None:
            return []
        if species_key not in self._own_phases:
            lifecycle = self._lifecycle_repo.get_lifecycle_by_species(species_key)
            phases = (
                self._lifecycle_repo.get_phases_by_lifecycle(lifecycle.key)
                if lifecycle is not None and lifecycle.key
                else []
            )
            self._own_phases[species_key] = [(phase.name, phase.watering_interval_days) for phase in phases]
        return self._own_phases[species_key]

    def watering_base_days(self, profile: CareProfile, plant: PlantInstance | None = None) -> int:
        """The unlearned interval that applies to the plant now; a watering confirmation records it (#3465).

        ``plant`` is the profile's plant when the caller has read it already, for a whole run at once (#3493).
        """
        phase = self._phase_watering(plant) if plant is not None else self._phase_watering_of(profile.plant_key)
        return unlearned_interval(profile, phase)

    def _base_to_record(self, profile: CareProfile, reminder_type: ReminderType) -> int | None:
        return self.watering_base_days(profile) if reminder_type == ReminderType.WATERING else None

    def _resolve_slot_keys(self, plant_key: str) -> list[str]:
        """Look up the slot_key for a plant instance."""
        if self._plant_repo is None:
            return []
        plant = self._plant_repo.get_by_key(plant_key)
        if plant is not None and plant.slot_key:
            return [plant.slot_key]
        return []

    @staticmethod
    def _complete_pending_care_task(
        tasks: ITaskRepository | None,
        plant_key: str,
        reminder_type: ReminderType,
        *,
        tenant_key: str,
    ) -> Task | None:
        """Auto-complete the matching *due* pending care task; return it (#761/#768).

        Routes through the single tenant-aware dedup helper
        (:meth:`ITaskRepository.find_open_care_task`) so it can only ever complete
        a still-open task of ``tenant_key`` — the tenant the caller verified to own
        the plant (#509, #2107). A task that
        was already completed earlier today is intentionally excluded here
        (``include_completed_today=False``): only an open task is completed.

        Only a task that is **due** (``due_date <= today``) is completed. A task
        scheduled for a later day is the *follow-up* of an earlier confirmation on
        the same day; closing it would collapse the whole reminder cycle into a
        single day.

        Returns:
            The task this call closed, or ``None`` when nothing open was due.
            Callers that schedule the follow-up occurrence pass it on as
            ``just_completed_task`` so the recency rule cannot self-block: without
            it that lookup finds the task this call just completed and the
            follow-up is never scheduled (#761/#768).
        """
        if tasks is None:
            return None
        task = tasks.find_open_care_task(
            plant_key,
            reminder_type,
            tenant_key,
            include_completed_today=False,
        )
        if task is None or not _is_due(task):
            return None
        task.status = TaskStatus.COMPLETED.value
        task.completed_at = datetime.now(UTC)
        tasks.update_task(task.key or "", task)
        return task

    def end_answered_by_run_watering(
        self,
        context: TransitionContext,
        *,
        answered: Sequence[Task],
        reminders: Sequence[Task],
        tenant_key: str,
        watered_at: datetime,
    ) -> None:
        """Complete the plants' open watering ``reminders`` a watering of their run reached (#3450), and end the
        notifications of those and of the run's tasks it has ``answered`` (#3473), in its transaction (#3493).

        Unlike :meth:`write_care_answer` this schedules nothing: whether the plan or the reminder waters
        the plant next is decided by the daily run, from the confirmation just written. So a task due on a later day is
        completed too, its date was counted from the watering before. Only a task the care automation generated is
        touched: never one in progress, one the user opened again or a series.
        """
        closed = context.tasks.complete_tasks_unless_settled(
            [
                task
                for task in reminders
                if task.is_from_care_automation
                and not task.recurrence_rule
                and task.status == TaskStatus.PENDING
                and task.reopened_at is None
            ],
            tenant_key=tenant_key,
            completed_at=watered_at,
        )
        plant_keys = [task.entity_key for task in closed if task.entity_key]
        self._tell(context, lambda p: p.on_run_watered(tenant_key=tenant_key, answered=answered, plant_keys=plant_keys))

    def snooze_reminder(
        self,
        plant_key: str,
        reminder_type: ReminderType,
        snooze_days: int = 1,
        *,
        tenant_key: str,
        occurrence: str | None = None,
    ) -> CareConfirmation:
        """Snooze a care reminder of a plant ``tenant_key`` owns (404 otherwise, #2107).

        The reminder moves to ``snooze_days`` after the later of today and its due day, and its open task and
        notification with it (REQ-022 §4, F-37). The same request again on the same day changes nothing and answers
        with the first confirmation. ``occurrence`` as in :meth:`confirm_reminder`.
        """
        self._require_owned_plant(plant_key, tenant_key)
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            profile = self._get_or_create_profile(plant_key, may_create=True)
        claim = self._claim_occurrence(plant_key, reminder_type, occurrence)
        due_day = self._due_day_now(profile, reminder_type, tenant_key)
        last = self._repo.get_last_confirmation(plant_key, reminder_type)
        if last is not None and self._is_repeated_snooze(last, snooze_days, due_day):
            self._repair_notification_date(plant_key, reminder_type, tenant_key)
            return last
        days = self._engine.snooze_days(due_day, snooze_days)

        confirmation = CareConfirmation(
            plant_key=plant_key,
            care_profile_key=profile.key or "",
            reminder_type=reminder_type,
            action=ConfirmAction.SNOOZED,
            confirmed_at=datetime.now(UTC),
            snooze_days=days,
            snooze_requested_days=snooze_days,
            completion_client_event_id=claim,
        )
        try:
            created = self._repo.create_confirmation(confirmation)
        except (DuplicateError, WriteConflictError) as exc:
            if occurrence and isinstance(exc, DuplicateError) and is_client_event_conflict(exc.details):
                raise CareReminderAnsweredError from exc
            raise
        if created.key and profile.key:
            self._repo.create_confirmation_edges(created.key, profile.key, plant_key)
        target = self._recurrence.after_interval(today_utc(), days)
        self._postpone_open_care_task(profile, reminder_type, target, tenant_key=tenant_key)
        return created

    @staticmethod
    def _is_repeated_snooze(last: CareConfirmation, asked: int, due_day: date | None) -> bool:
        """Whether *last* postponed the reminder by the same days today, and it still stands where that put it."""
        if last.action != ConfirmAction.SNOOZED or not last.snooze_days or utc_day(last.confirmed_at) != today_utc():
            return False
        return (
            asked == (last.snooze_requested_days or last.snooze_days)
            and due_day is not None
            and (due_day - today_utc()).days == last.snooze_days
        )

    def _due_day_now(self, profile: CareProfile, reminder_type: ReminderType, tenant_key: str) -> date | None:
        """The day the reminder is due: its open task's, else the one the cadence yields (as the dashboard lists it)."""
        task = (
            self._task_repo.find_open_care_task(
                profile.plant_key, reminder_type, tenant_key, include_completed_today=False
            )
            if self._task_repo is not None
            else None
        )
        due = (
            task.due_date
            if task is not None
            else self._compute_care_reschedule(profile, reminder_type, profile.plant_key)[0]
        )
        return utc_day(due) if due is not None else None

    @staticmethod
    def _occurrence_of(reminder_type: ReminderType, last_key: str | None) -> str:
        """The name of the reminder that is open after the answer *last_key*: every answer opens the next one."""
        return f"{reminder_type.value}:{last_key or _FIRST_OCCURRENCE}"

    def _claim_occurrence(self, plant_key: str, reminder_type: ReminderType, occurrence: str | None) -> str | None:
        """The id that makes the answer to *occurrence* unique per plant in the store, or ``None`` without one.

        A reminder answered before is refused here; of two answers at the same time the unique index of
        ``completion_client_event_id`` admits one. Only the key of the last answer is asked for: one that can no
        longer be read must not refuse the next (#1061).
        """
        if occurrence is None:
            return None
        if occurrence != self._occurrence_of(reminder_type, self._repo.last_confirmation_key(plant_key, reminder_type)):
            raise CareReminderAnsweredError
        return f"reminder:{occurrence}"

    def _postpone_open_care_task(
        self, profile: CareProfile, reminder_type: ReminderType, target: date, *, tenant_key: str
    ) -> None:
        """Move the open care task to *target*, never to an earlier day; the user's date replaces a rain deferral."""
        if self._task_repo is None:
            return
        task = self._task_repo.find_open_care_task(
            profile.plant_key, reminder_type, tenant_key, include_completed_today=False
        )
        if task is None or (task.due_date is not None and utc_day(task.due_date) >= target):
            return
        due = datetime(target.year, target.month, target.day, tzinfo=UTC)
        task.postponed_from = _confirmable_from(task)
        restored_on = today_utc() if task.watering_deferral is not None else task.deferral_restored_on
        # Conditional, so a task completed in the meantime is not opened again.
        moved = self._task_repo.write_watering_deferral(
            task, tenant_key=tenant_key, due_date=due, deferral=None, restored_on=restored_on, status=task.status
        )
        if moved is not None:
            self._propagate_care_reschedule(
                profile,
                reminder_type,
                tenant_key,
                "",
                due,
                task.key,
                announces_new_task=False,
                settles_overdue=True,
                still_confirmable=is_due_by_today(task.postponed_from),
            )

    def get_care_dashboard(
        self,
        plant_data: list[dict],
        *,
        tenant_key: str,
    ) -> list[CareDashboardEntry]:
        """Build care dashboard from plant data.

        ``plant_data`` is caller-supplied, so every ``plant_key`` in it is verified
        against ``tenant_key`` (keyword-only, no default, #2107); a row naming a
        foreign or unknown plant is dropped — a list read answers with less, not
        with a 404 that would tell which key exists.

        plant_data: list of dicts with keys: plant_key, plant_name, species_name,
                    current_phase, has_nutrient_plan, frost_sensitivity,
                    cultivar_traits

        ``botanical_family`` used to be one of them and both builders filled it with
        a hard-coded ``None`` (#1489) — a caller-supplied preset input that no caller
        supplied. The presets are resolved from the plant now, so the key is gone
        rather than kept as a slot nobody fills.

        The hemisphere of the seasonal watering interval is not one of them either:
        it is read per plant from the plant's site (#3201), so a row cannot choose it.
        """
        site_hemispheres: HemisphereCache = {}
        owned: list[dict[str, Any]] = []
        for row in plant_data:
            plant = self._owned_plant(row["plant_key"], tenant_key)
            if plant is not None:
                owned.append({**row, _ROW_PLANT: plant, _ROW_HEMISPHERE: self._hemisphere_of(plant, site_hemispheres)})
        return self._dashboard_entries(owned, tenant_key=tenant_key)

    def _open_care_tasks(self, tenant_key: str) -> dict[tuple[str, str], Task]:
        """(Plant key, reminder type) → its open care task, in one read for the tenant."""
        if self._task_repo is None or not tenant_key:
            return {}
        return {
            (task.entity_key, task.reminder_type): task
            for task in self._task_repo.list_open_care_reminders_due(tenant_key=tenant_key, due_until=_ANY_DUE_DATE)
            if task.entity_key and task.reminder_type
        }

    def _location_name(self, location_key: str | None, tenant_key: str, names: dict[str, str | None]) -> str | None:
        """The name of a location of the tenant; *names* holds the ones of this listing."""
        if not location_key or self._site_repo is None:
            return None
        if location_key not in names:
            location = find_owned_location(self._site_repo, location_key, tenant_key)
            names[location_key] = location.name if location is not None else None
        return names[location_key]

    def _dashboard_entries(
        self,
        plant_data: list[dict[str, Any]],
        *,
        tenant_key: str,
        reminder_types: Collection[ReminderType] | None = None,
        range_days: int | None = None,
    ) -> list[CareDashboardEntry]:
        """The dashboard rows of plants the caller has already verified for its tenant.

        Each row carries the hemisphere of its plant's site under ``_ROW_HEMISPHERE``,
        stamped by the two builders in this service (REQ-022, #3201).

        A reminder with an open task is listed at the date the task carries, not at the one the cadence yields
        (REQ-022 §4): the task list shows that date, and the dashboard cannot call due what the balance deferred
        (F-30 acceptance-5).
        """
        entries: list[CareDashboardEntry] = []
        open_tasks = self._open_care_tasks(tenant_key) if plant_data else {}
        location_names: dict[str, str | None] = {}
        wanted = [rt for rt in ReminderType if not reminder_types or rt in reminder_types]

        watered_by_plan = self._watered_by_a_plan(tenant_key) if plant_data else set()

        for plant in plant_data:
            try:
                for entry in self._entries_of_plant(plant, open_tasks, watered_by_plan, wanted, range_days):
                    entry.location_name = self._location_name(entry.location_key, tenant_key, location_names)
                    entries.append(entry)
            except _PLANT_DATA_ERRORS:
                # One plant with unusable data must not take the list of the whole tenant down (#3465).
                logger.warning("care_dashboard_plant_skipped", plant_key=plant["plant_key"], exc_info=True)

        # Sort: overdue first, then due_today, then upcoming
        urgency_order = {"overdue": 0, "due_today": 1, "upcoming": 2}
        entries.sort(key=lambda e: urgency_order.get(e.urgency, 3))
        return entries

    def _entries_of_plant(
        self,
        plant: dict[str, Any],
        open_tasks: dict[tuple[str, str], Task],
        watered_by_plan: set[str],
        reminder_types: Sequence[ReminderType],
        range_days: int | None,
    ) -> list[CareDashboardEntry]:
        """The dashboard rows of one plant."""
        instance: PlantInstance = plant[_ROW_PLANT]
        entries: list[CareDashboardEntry] = []
        plant_key = plant["plant_key"]
        hemisphere = plant[_ROW_HEMISPHERE]
        phase = self._phase_watering(instance)
        # `may_create=False`: the dashboard is a READ. Until #1422's second review
        # it persisted a `CareProfile` and a profile edge for *every* plant of the
        # tenant that had none — on a plain GET, for any member including a viewer,
        # and it thereby also pre-empted the narrower route's refusal by making the
        # profile exist. The generated presets are what the dashboard needs; storing
        # them was never part of that.
        profile = self._get_or_create_profile(plant_key, may_create=False)

        # REQ-022 §3.2 — the winter-protection reminder types are gated by the
        # plant's OverwinteringProfile + frost sensitivity; without these the
        # engine suppresses every winter reminder (B1).
        overwintering_profile = self._resolve_overwintering_profile(plant_key)
        frost_sensitivity = plant.get("frost_sensitivity")
        cultivar_traits = plant.get("cultivar_traits")

        for rt in reminder_types:
            if not self._engine.should_generate_reminder(
                profile,
                rt,
                plant.get("current_phase"),
                hemisphere,
                has_active_watering_plan=plant_key in watered_by_plan,
                has_nutrient_plan=plant.get("has_nutrient_plan", False),
                overwintering_profile=overwintering_profile,
                frost_sensitivity=frost_sensitivity,
                cultivar_traits=cultivar_traits,
            ):
                continue

            last = self._repo.get_last_confirmation(plant_key, rt)
            due_date = self._engine.calculate_due_date(
                profile,
                rt,
                last,
                plant.get("current_phase"),
                hemisphere,
                phase=phase,
                overwintering_profile=overwintering_profile,
            )
            task = open_tasks.get((plant_key, rt.value))
            if task is not None and task.due_date is not None:
                due_date = utc_day(task.due_date)
            urgency = self._engine.calculate_urgency(due_date, range_days)

            if urgency in ("overdue", "due_today", "upcoming"):
                entries.append(
                    CareDashboardEntry(
                        plant_key=plant_key,
                        plant_name=plant.get("plant_name", ""),
                        species_name=plant.get("species_name"),
                        reminder_type=rt,
                        urgency=urgency,
                        due_date=due_date.isoformat() if due_date else None,
                        care_profile_key=profile.key or "",
                        task_key=task.key if task is not None else None,
                        location_key=instance.location_key,
                        photo_ref=instance.cover_photo_ref or next(iter(instance.photo_refs), None),
                        rain_deferred=(
                            task is not None and task.watering_deferral is not None and urgency == "upcoming"
                        ),
                        occurrence=self._occurrence_of(rt, last.key if last is not None else None),
                    )
                )
        return entries

    def get_care_dashboard_for_tenant(
        self,
        *,
        tenant_key: str,
        language: str = CANONICAL_NAME_LANGUAGE,
        location_key: str | None = None,
        reminder_types: Collection[ReminderType] | None = None,
        range_days: int | None = None,
    ) -> list[CareDashboardEntry]:
        """Build the care dashboard for all active plants of a tenant.

        ``location_key`` narrows it to the plants at that location and below it, a location the tenant does not own
        is a ``NotFoundError``; ``reminder_types`` to those types (none: all); ``range_days`` lists what comes due
        within that many days instead of the engine's two (REQ-022 §4, F-24).

        ``language`` words the species names (the request's locale, #2902); a caller
        without a request keeps the canonical language.

        Loads the tenant's plant instances (excluding removed plants), resolves
        the contextual data each plant needs (species name, current growth phase,
        nutrient-plan assignment) and delegates to :meth:`get_care_dashboard`.

        Tenant isolation is enforced by passing ``tenant_key`` to the plant
        repository; plants of other tenants are never loaded, which is why the rows
        go straight to :meth:`_dashboard_entries` without a second plant read each.
        ``tenant_key`` is keyword-only without a default (#2107): an empty tenant
        lists nothing (:meth:`_build_plant_data_for_tenant`).
        """
        location_keys: set[str] | None = None
        if location_key is not None:
            if self._site_repo is None:
                raise NotFoundError("Location", location_key)
            location_keys = set(owned_location_subtree(self._site_repo, location_key, tenant_key))
        plant_data = self._build_plant_data_for_tenant(tenant_key, language=language, location_keys=location_keys)
        return self._dashboard_entries(
            plant_data, tenant_key=tenant_key, reminder_types=reminder_types, range_days=range_days
        )

    def _build_plant_data_for_tenant(
        self,
        tenant_key: str,
        *,
        language: str = CANONICAL_NAME_LANGUAGE,
        location_keys: set[str] | None = None,
    ) -> list[dict]:
        """Assemble ``plant_data`` dicts for the tenant's active plants, at ``location_keys`` when given.

        Each dict carries the fields :meth:`get_care_dashboard` consumes:
        ``plant_key``, ``plant_name``, ``species_name``, ``current_phase`` and
        ``has_nutrient_plan``, plus the hemisphere of the plant's site (#3201). Missing
        context resolves to ``None``/``False`` so a single broken record never aborts
        the dashboard.
        """
        if self._plant_repo is None or not tenant_key:
            return []

        plants = get_all_pages(self._plant_repo, tenant_key=tenant_key)  # every plant, not the first 500 (#2015)
        active_plants = [
            p for p in plants if p.removed_on is None and (location_keys is None or p.location_key in location_keys)
        ]

        # The service's own cache, not a local one: the preset resolution reads the
        # same species again for every unprofiled plant in this listing (SCR-009).
        species_cache = self._species_cache
        cultivar_traits_cache: dict[tuple[str, str], list[str]] = {}
        site_hemispheres: HemisphereCache = {}
        phase_names: dict[str | None, str | None] = {}
        plant_data: list[dict] = []

        for plant in active_plants:
            plant_key = plant.key or ""
            if not plant_key:
                continue

            try:
                if plant.current_phase_key not in phase_names:
                    phase_names[plant.current_phase_key] = self.current_phase_name(plant)
                species = self._resolve_species(plant.species_key, species_cache, tenant_key)
                plant_data.append(
                    {
                        "plant_key": plant_key,
                        "plant_name": plant.plant_name or plant.instance_id or "",
                        # In the request's language (#2902).
                        "species_name": (
                            localized_common_name(
                                species.common_names,
                                species.common_names_i18n,
                                species.scientific_name,
                                language,
                            )
                            or None
                            if species
                            else None
                        ),
                        "current_phase": phase_names[plant.current_phase_key],
                        "has_nutrient_plan": self._has_nutrient_plan(plant_key, plant.tenant_key),
                        # REQ-022 §3.2 winter-reminder gating context (B1).
                        "frost_sensitivity": (species.frost_sensitivity if species else None),
                        "cultivar_traits": self._resolve_cultivar_traits(
                            plant.cultivar_key, cultivar_traits_cache, tenant_key
                        ),
                        _ROW_HEMISPHERE: self._hemisphere_of(plant, site_hemispheres),
                        _ROW_PLANT: plant,
                    }
                )
            except _PLANT_DATA_ERRORS:
                logger.warning("care_dashboard_plant_skipped", plant_key=plant_key, exc_info=True)

        return plant_data

    def _resolve_species(
        self, species_key: str | None, cache: dict[tuple[str, str], Species | None], tenant_key: str
    ) -> Species | None:
        """Resolve (and cache per call) the species ``tenant_key`` may read.

        A stored species key is no proof the plant's tenant may read that species: a
        legacy planting run can have copied another tenant's private key (#2081). An
        unreadable species resolves like an unknown one (``None``): no name, no frost
        gating, a generic preset — never the foreign data.
        """
        if not species_key or self._species_repo is None:
            return None
        cache_key = (tenant_key, species_key)
        if cache_key not in cache:
            cache[cache_key] = readable_species(self._species_repo, species_key, tenant_key)
        return cache[cache_key]

    def _resolve_cultivar(self, cultivar_key: str | None, tenant_key: str) -> Cultivar | None:
        """Resolve (and cache) the cultivar ``tenant_key`` may read; an unreadable one is unknown (#3254)."""
        if not cultivar_key or self._species_repo is None:
            return None
        cache_key = (tenant_key, cultivar_key)
        if cache_key not in self._cultivar_cache:
            self._cultivar_cache[cache_key] = readable_cultivar(self._species_repo, cultivar_key, tenant_key)
        return self._cultivar_cache[cache_key]

    def _resolve_cultivar_traits(
        self, cultivar_key: str | None, cache: dict[tuple[str, str], list[str]], tenant_key: str
    ) -> list[str] | None:
        """Resolve the traits (as strings) of a cultivar ``tenant_key`` may read (deadheading guard, B1).

        The stored ``cultivar_key`` of a plant is no proof its tenant may read that cultivar (#3254): a
        legacy row can name another tenant's private one. An unreadable cultivar resolves like an unknown
        one (no traits), and the cache is keyed by tenant so one tenant's answer never serves another.
        """
        if not cultivar_key or self._species_repo is None:
            return None
        cache_key = (tenant_key, cultivar_key)
        if cache_key not in cache:
            cultivar = self._resolve_cultivar(cultivar_key, tenant_key)
            cache[cache_key] = [t.value for t in cultivar.traits] if cultivar else []
        return cache[cache_key]

    def resolve_overwintering_profile(self, plant_key: str) -> OverwinteringProfile | None:
        """Public accessor for the per-instance/shared-template overwintering profile.

        Encapsulates the N:1 template fallback so collaborators (e.g. the season
        state service) no longer reach into the private resolver (C3).
        """
        return self._resolve_overwintering_profile(plant_key)

    def ensure_seasonal_winter_tasks(self, plant_key: str, season_phase: SeasonPhase, *, tenant_key: str) -> list[Task]:
        """REQ-047 §3.2 — create the winter/spring tasks a SeasonState transition owns.

        Primary trigger for ``winter_protection`` / ``tuber_dig`` (on ``pre_winter``)
        and ``spring_uncover`` (on ``pre_spring``): the season phase drives them, not
        the calendar month. Idempotent — an equivalent active/recent task is never
        duplicated. The month-based path in the engine stays the fallback for sites
        without a SeasonState. Returns the tasks that were created.

        ``tenant_key`` is keyword-only without a default (#2107): the season beat
        passes the tenant of the site it evaluates, and a plant that tenant does not
        own gets no task (``[]``, silently — a beat has no one to answer a 404 to).
        """
        if self._task_repo is None or self._plant_repo is None:
            return []
        reminder_types = _SEASON_PHASE_REMINDERS.get(season_phase, ())
        if not reminder_types:
            return []

        plant = self._owned_plant(plant_key, tenant_key)
        if plant is None or plant.removed_on is not None:
            return []

        profile = self._repo.get_profile_by_plant_key(plant_key) or self._get_or_create_profile(
            plant_key, may_create=True
        )
        overwintering_profile = self._resolve_overwintering_profile(plant_key)
        species = self._resolve_species(plant.species_key, self._species_cache, plant.tenant_key)
        frost_sensitivity = species.frost_sensitivity if species else None
        cultivar_traits = self._resolve_cultivar_traits(plant.cultivar_key, {}, plant.tenant_key)

        created: list[Task] = []
        for reminder_type in reminder_types:
            if not self._engine.should_generate_reminder(
                profile,
                reminder_type,
                overwintering_profile=overwintering_profile,
                frost_sensitivity=frost_sensitivity,
                cultivar_traits=cultivar_traits,
                season_phase=season_phase,
            ):
                continue
            task = self._ensure_care_task(plant, reminder_type)
            if task is not None:
                created.append(task)
        return created

    def _ensure_care_task(self, plant, reminder_type: ReminderType) -> Task | None:  # noqa: ANN001 — PlantInstance
        """Create one care-reminder Task idempotently (single tenant-aware dedup).

        Skips when the tenant-scoped dedup helper reports an equivalent task that
        is already PENDING/IN_PROGRESS or was completed today — the same predicate
        the daily ``generate_due_care_reminders`` producer uses (#509).
        """
        if self._task_repo is None:
            return None
        plant_key = plant.key or ""
        if self._task_repo.find_open_care_task(plant_key, reminder_type, plant.tenant_key) is not None:
            return None

        plant_label = plant.plant_name or plant.instance_id or plant_key
        today = today_utc()
        task = build_care_reminder_task(
            plant_key=plant_key,
            plant_label=plant_label,
            tenant_key=plant.tenant_key,
            reminder_type=reminder_type,
            due_date=datetime(today.year, today.month, today.day, tzinfo=UTC),
        )
        return create_care_reminder_task(self._task_repo, task, reminder_type=reminder_type)

    def _resolve_overwintering_profile(self, plant_key: str) -> OverwinteringProfile | None:
        """Load the plant's overwintering profile (one lookup per subject, B1).

        A per-instance profile wins (user override); otherwise the plant may reuse a
        shared species-level template (N:1), which is adapted into a transient
        profile so the winter-reminder gates fire identically for shared and
        per-instance subjects.
        """
        if self._overwintering_repo is not None:
            profile = self._overwintering_repo.get_profile_by_plant_key(plant_key)
            if profile is not None:
                return profile
        if self._overwintering_template_repo is not None:
            template = self._overwintering_template_repo.get_template_for_subject(plant_key=plant_key)
            return _template_to_profile(template, plant_key)
        return None

    def current_phase_name(self, plant: PlantInstance) -> str | None:
        """The name of the plant's current phase, from its phase sequence or its older growth phases (#3446).

        The one answer behind every "does the phase silence this reminder?"; ``None`` for a plant without a phase.
        """
        if not plant.current_phase_key or self._lifecycle_repo is None:
            return None
        resolver = PhaseKeyResolver(self._lifecycle_repo, self._phase_seq_repo)
        return resolver.resolve_name(plant.current_phase_key) or None

    def _has_nutrient_plan(self, plant_key: str, tenant_key: str) -> bool:
        """Return whether the plant has a nutrient plan assigned.

        ``tenant_key`` is the plant's own, forwarded to the tenant-scoped
        repository lookup (#927). Without one the answer is ``False`` rather than
        an unscoped read.
        """
        if self._nutrient_plan_repo is None or not tenant_key:
            return False
        return self._nutrient_plan_repo.get_plant_plan(plant_key, tenant_key=tenant_key) is not None

    def reset_profile(self, plant_key: str, *, tenant_key: str) -> CareProfile:
        """Reset the profile to the species/family defaults, resolved from the plant.

        The two client-supplied values this used to take (``species_name``,
        ``botanical_family``) are gone: measured 2026-09-17, the frontend's
        ``resetProfile`` sends neither, so this route re-seeded every profile from
        the ``TROPICAL`` fallback — the creation bootstrap's defect again, on the
        one path a user reaches *because* the presets looked wrong (#1489).

        **The REQ-047 season state is not reset** (``SEASON_STATE_FIELDS``, #1506
        review SCR-001). ``dormancy_care_mode`` / ``dormancy_watering`` /
        ``dormancy_check_interval_days`` are toggled by the season state machine on
        the ``winter_dormancy`` and ``pre_spring`` transitions; a recomputation of
        the family presets knows nothing about the season and may not answer for it.
        The v0050 repair migration already carried them over for the same reason
        (``_PRESERVED_FIELDS``, which is this set plus the profile's identity).

        Before #1506 two of the three were already being overwritten here — a live
        winter state became "not dormant, 30-day control" on any reset — while
        ``dormancy_watering`` survived only by accident, because the merge-mode
        repository dropped the ``None``. Making the repository honest would have made
        the overwrite complete; excluding the set makes all three deliberate.

        The plant must belong to ``tenant_key`` (keyword-only, no default, #2107);
        a foreign or unknown plant answers ``NotFoundError`` before anything is written.
        """
        # Bootstrap rather than refuse. `GET .../profile` stopped materialising a
        # profile in #1422 round 2 — reads do not write — so a plant that has never
        # been confirmed or snoozed has no stored profile, and this path used to
        # answer 404 for it. That is a write path: creating what it is about to edit
        # is exactly what it may do, and it is what the read path may not.
        self._require_owned_plant(plant_key, tenant_key)
        profile = self._repo.get_profile_by_plant_key(plant_key)
        if profile is None:
            profile = self._get_or_create_profile(plant_key, may_create=True)

        new_profile = self._generate_profile(plant_key)
        new_data = new_profile.model_dump(exclude={"key", "created_at", "updated_at"} | SEASON_STATE_FIELDS)
        saved = self._repo.update_profile(profile.key or "", CareProfile(**{**profile.model_dump(), **new_data}))
        # The open tasks follow, as after an edit (#622): the interval they were dated with is gone.
        for reminder_type in _INTERVAL_FIELD_REMINDERS.values():
            if self._interval_now(saved, reminder_type) != self._interval_now(profile, reminder_type):
                self._reschedule_pending_care_task(saved, reminder_type, tenant_key=tenant_key)
        return saved

    def get_confirmation_history(
        self,
        plant_key: str,
        reminder_type: ReminderType | None = None,
        limit: int = 50,
    ) -> list[CareConfirmation]:
        return self._repo.get_confirmations_by_plant(plant_key, reminder_type, limit)

    def ensure_next_watering_task(
        self,
        profile: CareProfile,
        last_confirmation: CareConfirmation | None = None,
        *,
        tenant_key: str,
        just_completed_task: Task | None = None,
        current: PlantInPhase | None = None,
        outlook: WateringOutlook | None = None,
        context: TransitionContext | None = None,
    ) -> Task | None:
        """Ensure exactly one pending watering task exists for this plant.

        Called after watering confirmation and by the daily Celery task.

        Args:
            profile: The plant's care profile (supplies the watering cadence).
            last_confirmation: Confirmation the next due date is measured from;
                looked up when omitted.
            tenant_key: The tenant that must own the profile's plant (#2107,
                keyword-only, no default). A foreign or unknown plant gets no
                task; the daily producer passes the tenant of the plant it loaded.
            just_completed_task: The watering task the *calling operation itself*
                closed a moment ago (dashboard confirmation, watering log, task
                queue). Its presence narrows the dedup question to "is another
                task still open?" — see the guard below (#761/#768). Every caller
                that did not close a task leaves it ``None`` and keeps the
                completed-today recency rule (#509), which is what the producer
                paths (daily Celery run, interval edit) rely on.
            current: The profile's plant and its phase when the caller has read
                them already (the daily run); read here otherwise. The tenant is
                checked either way.
            outlook: Given together with ``context`` by a transition, which reads nothing but its own collections.
            context: The transaction the lookup and the create belong to (F-9).

        **Concurrency (#1301).** The dedup lookup below plus the create is a
        read-then-create, which holds sequentially and not concurrently: the 06:00
        beat and a manual ``POST /t/{slug}/tasks/generate-care-reminders`` are
        different processes, so no in-process lock spans them and both used to read
        "none open" and both insert. The promise in this docstring's first line is
        therefore enforced in *storage*, by the unique sparse index over the open
        care-reminder dedup key (``ensure_care_task_dedup_index``); the loser of
        the race is turned back into "another task already satisfies the reminder"
        by :func:`create_care_reminder_task`. The lookup below stays — it is what
        keeps the normal, uncontended case free of a rejected insert.

        Returns:
            The created task, or ``None`` when another task already satisfies the
            reminder (whether the lookup found it or the storage constraint did),
            the plant's phase silences watering (#3446) or no due date can be computed.
        """
        tasks = context.tasks if context is not None else self._task_repo
        care = context.care if context is not None else self._repo
        if tasks is None:
            return None

        plant_key = profile.plant_key

        # The tenant predicate (#2107) up front: the tenant_key scopes the dedup
        # lookup and stamps the task, so it must be verified before the
        # idempotency check (#509). An unverifiable plant gets no task.
        current = outlook.current if outlook is not None else current or self._owned_in_phase(plant_key, tenant_key)
        if current is None or not tenant_key:
            return None
        plant = current.plant
        if plant.tenant_key != tenant_key:
            return None
        if ReminderType.WATERING in silenced_reminder_types(current.phase_name, profile):
            return None
        plant_label = plant.plant_name or plant.instance_id or plant_key

        # Single tenant-aware dedup: skip when an equivalent watering task is
        # already open or was completed today (#509 recency rule).
        #
        # #761/#768 — when the caller closed the satisfying task itself in this very
        # operation, that recency rule is self-blocking: the "task completed today"
        # it would find IS the task just closed, so the follow-up the advance exists
        # to schedule would never be created. In that case the dedup question
        # narrows to "is another task still OPEN?"; a task completed today no longer
        # counts, because the occurrence being scheduled is due in the *future*, not
        # today. Only callers that closed a task opt in — the daily producer and the
        # interval reschedule keep the recency rule unchanged.
        existing = tasks.find_open_care_task(
            plant_key,
            ReminderType.WATERING,
            tenant_key,
            include_completed_today=just_completed_task is None,
        )
        if existing is not None:
            return None

        # The season of the interval is the season at the plant's site (#3201).
        hemisphere = outlook.hemisphere if outlook is not None else self._hemisphere_of(plant)
        phase = outlook.phase if outlook is not None else self._phase_watering(plant)

        # Calculate next due date
        if last_confirmation is None:
            last_confirmation = care.get_last_confirmation(
                plant_key,
                ReminderType.WATERING,
            )

        due_dt = self._next_watering_due_date(
            profile,
            last_confirmation,
            hemisphere=hemisphere,
            phase=phase,
        )
        if due_dt is None:
            return None

        interval = self._engine._get_interval_days(profile, ReminderType.WATERING, hemisphere, phase=phase)

        task = build_care_reminder_task(
            plant_key=plant_key,
            plant_label=plant_label,
            tenant_key=tenant_key,
            reminder_type=ReminderType.WATERING,
            due_date=due_dt,
            instruction=f"Water {plant_label} (every {interval} days).",
        )
        return create_care_reminder_task(tasks, task, reminder_type=ReminderType.WATERING)

    def ensure_and_announce_next_watering_task(
        self,
        profile: CareProfile,
        *,
        tenant_key: str,
        is_active_member: Callable[[str, str], bool],
        current: PlantInPhase | None = None,
    ) -> Task | None:
        """:meth:`ensure_next_watering_task` for the daily producer, announced like every other creator (#3135).

        The beat used to create the plant's next watering task without telling the
        plant's care reminder row, so the row kept announcing the previous
        occurrence — open, at its old escalation level — while the new task had no
        reminder at all. The created task now goes through the same propagation as
        the confirmation, the watering log and the season paths: the row is reused
        as a **new** occurrence (read state cleared, escalation cycle restarted)
        if the task is due, and closed until it is otherwise (#3397).
        There is no acting user, so a plant without a reminder row gets none
        invented (``sync_care_notification`` never addresses nobody).

        **Catch-up.** A task that is already open is announced once it is due
        (:meth:`announce_due_reminders`), which also repairs an announcement an
        earlier run lost (propagation failed, worker died). Until then its
        notification is brought to the task's date if it names another one.
        """
        created = self.ensure_next_watering_task(
            profile,
            tenant_key=tenant_key,
            current=current,
        )
        if self._task_repo is None or self._notifications is None or not tenant_key:
            return created
        if created is not None and not is_due_by_today(created.due_date):
            self._propagate_care_reschedule(
                profile,
                ReminderType.WATERING,
                tenant_key,
                "",
                created.due_date,
                created.key,
                announces_new_task=True,
            )
            return created
        due_task = created or self._task_repo.find_open_care_task(
            profile.plant_key, ReminderType.WATERING, tenant_key, include_completed_today=False
        )
        if due_task is not None and not is_due_by_today(due_task.due_date):
            self._propagate(lambda p: p.follow_care_task_date(due_task))
        elif due_task is not None:
            self.announce_due_reminders([due_task], tenant_key=tenant_key, is_active_member=is_active_member)
        return created

    def announce_due_reminders(
        self, tasks: Sequence[Task], *, tenant_key: str, is_active_member: Callable[[str, str], bool]
    ) -> None:
        """Announce the tenant's open care tasks that are due on their plants' notifications (#3397).

        A confirmation leaves the plant's notification read; this makes it unread again for the next occurrence, when
        that one is due. Idempotent, see :meth:`NotificationPropagationService.announce_due_care_notification`. Passed
        over: a task that is not due or names no reminder type, a plant of another tenant and one that was removed.

        One task that fails is logged and counted and does not keep the others, or the caller's own work, from going
        on; only the time limit of the run ends it. A plant whose notification has no active member to go to is
        counted as well.

        Args:
            is_active_member: ``(user_key, tenant_key) -> bool``. Required on purpose, as for the escalation (#2114).
        """
        if self._notifications is None:
            return
        failed = without_recipient = 0
        for task in tasks:
            try:
                outcome = self._announce_due(self._notifications, task, tenant_key, is_active_member)
            except SoftTimeLimitExceeded:
                raise
            except Exception:  # noqa: BLE001 — one task must not cost the tenant its morning dispatch
                failed += 1
                logger.warning("care_due_announcement_failed", task_key=task.key, exc_info=True)
            else:
                without_recipient += outcome is DueAnnouncement.NO_RECIPIENT
        if failed or without_recipient:
            logger.warning(
                "care_due_announcements_incomplete",
                tenant=log_tenant(tenant_key),
                failed=failed,
                without_recipient=without_recipient,
            )

    def _announce_due(
        self,
        notifications: NotificationPropagationService,
        listed: Task,
        tenant_key: str,
        is_active_member: Callable[[str, str], bool],
    ) -> DueAnnouncement:
        if not listed.key or not is_due_by_today(listed.due_date) or self._task_repo is None:
            return DueAnnouncement.UNCHANGED
        # Read again: the list may be minutes old, and a task completed or moved since is not announced.
        task = self._task_repo.get_task_by_key(listed.key)
        if (
            task is None
            or task.tenant_key != tenant_key
            or task.status not in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
            or not task.is_told_by_the_care_path
            or task.reminder_type is None
            or not task.entity_key
        ):
            return DueAnnouncement.UNCHANGED
        plant = self._owned_plant(task.entity_key, tenant_key)
        if plant is None or plant.removed_on is not None:
            return DueAnnouncement.UNCHANGED
        outcome = notifications.announce_due_care_notification(
            tenant_key=tenant_key,
            plant_key=task.entity_key,
            plant_label=plant.plant_name or plant.instance_id or task.entity_key,
            reminder_type=task.reminder_type,
            due_date=task.due_date,
            task_key=listed.key,
            assignee_user_key=task.assigned_to_user_key or "",
            is_active_member=lambda user_key, tenant: self._can_be_told(user_key, tenant, is_active_member),
            reopened_at=task.reopened_at,
        )
        if outcome is DueAnnouncement.WRITTEN:
            # Completed while the row was being written: the completion closed the row before it was opened here.
            # Whoever completes it from now on finds the row open and closes it.
            current = self._task_repo.get_task_by_key(listed.key)
            if current is None:
                notifications.on_task_deleted(task)
            elif current.status not in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS):
                notifications.on_task_completed(current)
        return outcome

    def _can_be_told(self, user_key: str, tenant_key: str, is_active_member: Callable[[str, str], bool]) -> bool:
        """Whether a due care may be announced to this account: an active member a person reads as.

        A service account holds an ordinary active membership, so the membership alone would keep a row it
        once took over, or hand it one as the task's assignee, and no person would hear of the plant.
        """
        if self._is_human_account is not None and not self._is_human_account(user_key):
            return False
        return is_active_member(user_key, tenant_key)

    def _next_watering_due_date(
        self,
        profile: CareProfile,
        last_confirmation: CareConfirmation | None,
        *,
        hemisphere: str,
        phase: PhaseWatering,
    ) -> datetime | None:
        """Compute the next watering due date, reusing the Task recurrence engine.

        For the fixed-interval case — a prior ``CONFIRMED`` confirmation exists —
        the cadence is expressed as a ``FREQ=DAILY;INTERVAL=n`` rule and advanced
        by the shared :class:`RecurrenceEngine`, the same machinery the generic
        recurring-task path uses (#510). The care engine stays the interval
        authority: it still computes the season/phase/adaptive interval ``n``.

        The two other cases are the care engine's to decide, not a second date rule
        (F-7): after a ``SNOOZED`` confirmation the days it postponed replace the
        interval, and the same ``RecurrenceEngine`` turns them into the date; without
        any confirmation nothing recurs yet, and the reminder is due on the profile's
        creation date.
        """
        is_fixed_interval = last_confirmation is not None and not (
            last_confirmation.action == ConfirmAction.SNOOZED and last_confirmation.snooze_days
        )
        if is_fixed_interval:
            interval_days = self._engine._get_interval_days(
                profile,
                ReminderType.WATERING,
                hemisphere,
                phase=phase,
            )
            rule = self._recurrence.fixed_interval_rule(interval_days)
            if rule is None:
                return None
            base = last_confirmation.confirmed_at.date()
            base_dt = datetime(base.year, base.month, base.day, tzinfo=UTC)
            return self._recurrence.next_occurrence(rule, base_dt)

        # Snooze / bootstrap: the care engine says what counts instead of the interval.
        due_date = self._engine.calculate_due_date(
            profile,
            ReminderType.WATERING,
            last_confirmation,
            hemisphere=hemisphere,
            phase=phase,
        )
        if due_date is None:
            return None
        return datetime(due_date.year, due_date.month, due_date.day, tzinfo=UTC)
