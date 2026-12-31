"""F-30 — deferring a watering reminder, its notification, taking it back, and what the rest of the care logic
does with a deferred task (REQ-037 §3.4, acceptance-1..5).

The real deferral, care and notification-propagation services over the stateful in-memory repositories.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from inspect import signature
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ConfirmAction, ReminderType, TaskOrigin, TaskStatus
from app.common.exceptions import NotFoundError, TaskNotDeferredError
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.dependency_resolver import DependencyResolver
from app.domain.models.care_reminder import CareConfirmation
from app.domain.models.irrigation_demand import IrrigationDemand, RainInput
from app.domain.models.notification import WATERING_ESCALATION_TYPE, Notification, NotificationStatus
from app.domain.models.task import Task, WateringDeferral
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.task_service import TaskService
from app.domain.services.watering_deferral_service import WateringDeferralService, answers_deferred_reminder
from tests.support.soil_water_balance_doubles import InMemoryIrrigationDemandRepo
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo
from tests.unit.domain.services.test_care_notification_read_state import (
    CARE_GROUP_KEY,
    PLANT_KEY,
    PLANT_LABEL,
    TENANT,
    USER,
    _due_watering_task,
    _profile,
    _seed_care_notification,
    _service,
)

TODAY = datetime.now(UTC).date()
DUE = datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=UTC)
RUN = "run1"


def _demand(net: float = 0.0, *, first: date | None = None, tenant_key: str = TENANT) -> IrrigationDemand:
    return IrrigationDemand(
        tenant_key=tenant_key,
        site_key="s1",
        run_key=RUN,
        demand_date=TODAY,
        et0_mm=4.0,
        et_method="hargreaves",
        weather_source="open-meteo",
        kc_used=1.0,
        etc_mm=4.0,
        net_demand_mm=0.0,
        net_demand_mm_capped=0.0,
        recommended_volume_liters=0.0,
        balance_tier="soil_texture",
        deferral_net_demand_mm=net,
        deferral_first_demand_date=first,
        deferral_rain_inputs=[RainInput(day=TODAY, amount_mm=12.0, origin="measured", credited=True)],
    )


class _World:
    def __init__(self, *tasks: Task, demand: IrrigationDemand | None = None) -> None:
        self.tasks = FakeTaskRepo(list(tasks))
        self.notifications = FakeNotificationRepo()
        self.demands = InMemoryIrrigationDemandRepo([demand] if demand else [])
        self.plant = SimpleNamespace(
            species_key=None,
            cultivar_key=None,
            key=PLANT_KEY,
            plant_name=PLANT_LABEL,
            instance_id="MON-1",
            tenant_key=TENANT,
            removed_on=None,
        )
        plants = MagicMock()
        plants.get_by_key.side_effect = lambda key: self.plant if key == PLANT_KEY else None
        runs = MagicMock()
        runs.get_run_refs_for_plants.side_effect = lambda keys, *, tenant_key: (
            {key: [{"key": RUN, "name": "Run", "status": "active"}] for key in keys} if tenant_key == TENANT else {}
        )
        self.service = WateringDeferralService(
            self.tasks,  # type: ignore[arg-type]
            runs,
            self.demands,
            plants,
            NotificationPropagationService(self.notifications),  # type: ignore[arg-type]
            MagicMock(),
        )

    def defer(self) -> int:
        return self.service.defer_for_tenant(tenant_key=TENANT, today=TODAY).moved

    @property
    def task(self) -> Task:
        (task,) = self.tasks.store
        return task


def _deferred_task(days: int = 2, **fields: Any) -> Task:
    task = _due_watering_task()
    return task.model_copy(
        update={
            "due_date": DUE + timedelta(days=days),
            "watering_deferral": WateringDeferral(original_due_date=DUE, rain_mm=12.0, rain_day=TODAY),
        }
        | fields
    )


class TestDefer:
    def test_the_task_moves_with_its_note_and_no_second_one_appears(self) -> None:
        world = _World(_due_watering_task(), demand=_demand(first=TODAY + timedelta(days=2)))

        assert world.defer() == 1

        assert world.task.due_date == DUE + timedelta(days=2)
        assert world.task.watering_deferral == WateringDeferral(original_due_date=DUE, rain_mm=12.0, rain_day=TODAY)
        assert world.tasks.created == []

    def test_a_second_pass_changes_nothing(self) -> None:
        world = _World(_due_watering_task(), demand=_demand())
        world.defer()

        assert world.defer() == 0

    @pytest.mark.parametrize(
        "task",
        [
            _due_watering_task().model_copy(update={"status": TaskStatus.IN_PROGRESS}),
            _due_watering_task().model_copy(update={"reminder_type": ReminderType.FERTILIZING}),
            _due_watering_task().model_copy(update={"due_date": DUE + timedelta(days=1)}),
            _due_watering_task().model_copy(update={"tenant_key": "tenant-B"}),
        ],
        ids=["being worked on", "another reminder type", "not due yet", "another tenant"],
    )
    def test_it_leaves_other_tasks_alone(self, task: Task) -> None:
        world = _World(task, demand=_demand())

        assert world.defer() == 0
        assert world.task == task

    def test_a_plant_that_was_removed_or_belongs_to_another_tenant_is_left_alone(self) -> None:
        world = _World(_due_watering_task(), demand=_demand())
        world.plant.removed_on = TODAY
        assert world.defer() == 0
        world.plant.removed_on = None
        world.plant.tenant_key = "tenant-B"
        assert world.defer() == 0

    def test_a_completion_between_read_and_write_wins(self) -> None:
        world = _World(_due_watering_task(), demand=_demand())
        read = world.tasks.list_deferrable_watering_tasks

        def _read_then_complete(**kwargs: Any) -> list[Task]:
            selected = read(**kwargs)
            world.tasks.store[0] = world.tasks.store[0].model_copy(update={"status": TaskStatus.COMPLETED})
            return selected

        world.tasks.list_deferrable_watering_tasks = _read_then_complete  # type: ignore[method-assign]

        assert world.defer() == 0
        assert (world.task.status, world.task.due_date) == (TaskStatus.COMPLETED, DUE)


class TestNotification:
    def test_the_reminder_follows_and_sent_overdue_rows_are_settled_without_a_level_reset(self) -> None:
        world = _World(_due_watering_task(), demand=_demand(first=TODAY + timedelta(days=2)))
        row = _seed_care_notification(world.notifications, due_date=DUE)
        row.data["task_key"] = "task-due"
        row.escalation_level = 1
        row.read_at = DUE
        overdue = world.notifications.create(
            Notification(
                tenant_key=TENANT,
                user_key=USER,
                notification_type=WATERING_ESCALATION_TYPE,
                title="Overdue",
                body="Overdue",
                group_key=CARE_GROUP_KEY,
                status=NotificationStatus.DELIVERED,
            )
        )

        world.defer()

        assert row.key is not None and overdue.key is not None
        kept, settled = world.notifications.get(row.key), world.notifications.get(overdue.key)
        assert kept is not None and settled is not None
        assert kept.data["due_date"] == (DUE + timedelta(days=2)).isoformat()
        assert (kept.escalation_level, kept.read_at) == (1, DUE)
        assert settled.acted_at is not None
        assert len(world.notifications.all_rows()) == 2

    def test_no_row_is_invented(self) -> None:
        world = _World(_due_watering_task(), demand=_demand())
        world.defer()

        assert world.notifications.all_rows() == []

    def test_a_failing_notification_does_not_undo_the_deferral(self) -> None:
        world = _World(_due_watering_task(), demand=_demand())
        world.service._notifications = MagicMock()
        world.service._notifications.sync_care_notification.side_effect = RuntimeError("down")

        assert world.defer() == 1


class TestRestore:
    def test_it_goes_back_to_the_original_date_and_stays_there_today(self) -> None:
        world = _World(_deferred_task(), demand=_demand())

        restored = world.service.restore("task-due", tenant_key=TENANT)

        assert (restored.due_date, restored.watering_deferral, restored.deferral_restored_on) == (DUE, None, TODAY)
        assert world.defer() == 0

    def test_another_tenants_task_does_not_exist(self) -> None:
        world = _World(_deferred_task())

        with pytest.raises(NotFoundError):
            world.service.restore("task-due", tenant_key="tenant-B")
        assert world.task.watering_deferral is not None

    @pytest.mark.parametrize("task", [_due_watering_task(), _deferred_task(status=TaskStatus.COMPLETED)])
    def test_a_task_that_is_not_deferred_or_closed_is_a_conflict(self, task: Task) -> None:
        with pytest.raises(TaskNotDeferredError):
            _World(task).service.restore("task-due", tenant_key=TENANT)

    def test_the_name_of_another_tenants_plant_does_not_reach_the_notification(self) -> None:
        world = _World(_deferred_task())
        world.plant.tenant_key = "tenant-B"
        world.service._notifications = MagicMock()

        world.service.restore("task-due", tenant_key=TENANT)

        (call,) = world.service._notifications.sync_care_notification.call_args_list
        assert call.kwargs["plant_label"] == PLANT_KEY


def _confirmation(service: Any) -> CareConfirmation:
    """The one confirmation the care service wrote, whichever of the two repository methods it used."""
    calls = [
        *service._repo.create_confirmation.call_args_list,
        *service._repo.create_confirmation_logged.call_args_list,
    ]
    (call,) = calls
    return call.args[0]


def _history(*, marked: bool) -> list[CareConfirmation]:
    # Newest first, as ``get_confirmation_history`` answers.
    return [
        CareConfirmation(
            plant_key=PLANT_KEY,
            care_profile_key="cp-1",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=DUE - timedelta(days=days),
            closes_deferred_task=marked and days == 0,
        )
        for days in (0, 14, 21, 28, 35)
    ]


class TestCareServiceKeepsTheDeferral:
    """acceptance-5: the task decides — neither the dashboard nor a cadence change puts the reminder back."""

    def test_the_dashboard_lists_the_reminder_at_its_deferred_date(self) -> None:
        plant = {"plant_key": PLANT_KEY, "plant_name": PLANT_LABEL, "tenant_key": TENANT, "species_name": None}

        def _watering(task: Task) -> list[Any]:
            service = _service(FakeTaskRepo([task]), FakeNotificationRepo())
            entries = service.get_care_dashboard([plant], tenant_key=TENANT)
            return [e for e in entries if e.reminder_type == ReminderType.WATERING and e.urgency != "upcoming"]

        assert len(_watering(_due_watering_task())) == 1  # the cadence itself calls it due
        assert _watering(_deferred_task()) == []

    def test_an_interval_edit_does_not_move_a_deferred_task(self) -> None:
        tasks = FakeTaskRepo([_deferred_task()])
        service = _service(tasks, FakeNotificationRepo())

        service._reschedule_pending_care_task(
            _profile(watering_interval_days=3), ReminderType.WATERING, tenant_key=TENANT
        )

        assert tasks.store[0].due_date == DUE + timedelta(days=2)

    def test_a_confirmation_closes_the_deferred_task_and_teaches_nothing(self) -> None:
        tasks = FakeTaskRepo([_deferred_task()])
        service = _service(tasks, FakeNotificationRepo(), profile=_profile(adaptive_learning_enabled=True))
        # A history that teaches a longer interval, were it asked.
        service._repo.get_confirmation_history.return_value = _history(marked=False)  # type: ignore[attr-defined]

        service.confirm_reminder(PLANT_KEY, ReminderType.WATERING, tenant_key=TENANT, user_key=USER)

        assert _confirmation(service).closes_deferred_task is True
        learned = [c.args[1].watering_interval_learned for c in service._repo.update_profile.call_args_list]  # type: ignore[attr-defined]
        assert set(learned) <= {None}
        assert len(tasks.completed_care_tasks(ReminderType.WATERING)) == 1

    def test_completing_the_task_itself_marks_the_confirmation_too(self) -> None:
        task = _deferred_task(status=TaskStatus.COMPLETED, completed_at=datetime.now(UTC))
        service = _service(FakeTaskRepo([task]), FakeNotificationRepo())

        service.record_care_task_completion(task, tenant_key=TENANT, user_key=USER)

        assert _confirmation(service).closes_deferred_task is True


@pytest.mark.parametrize(
    ("task", "expected"),
    [
        (_due_watering_task(), False),
        (_deferred_task(), True),
        (_due_watering_task().model_copy(update={"deferral_restored_on": TODAY}), True),
    ],
    ids=["never deferred", "deferred", "taken back"],
)
def test_what_the_watering_log_paths_ask_before_they_confirm(task: Task, expected: bool) -> None:
    repo: Any = FakeTaskRepo([task])

    assert answers_deferred_reminder(repo, PLANT_KEY, ReminderType.WATERING, tenant_key=TENANT) is expected
    assert not answers_deferred_reminder(repo, PLANT_KEY, ReminderType.FERTILIZING, tenant_key=TENANT)


def test_the_learned_interval_ignores_an_interval_that_ends_at_a_deferred_task() -> None:
    """acceptance-4: 7, 7, 7 days by the user, then 14 days because it rained — the interval stays 7."""

    def _learned(history: list[CareConfirmation]) -> int | None:
        return CareReminderEngine().apply_adaptive_learning(
            _profile(adaptive_learning_enabled=True), ReminderType.WATERING, history
        )

    assert _learned(_history(marked=False)) not in (None, 7)  # without the mark the rain teaches a longer interval
    assert _learned(_history(marked=True)) in (None, 7)


def test_the_users_own_due_date_replaces_the_deferral() -> None:
    tasks = FakeTaskRepo([_deferred_task()])
    service = TaskService(tasks, MagicMock(), MagicMock())  # type: ignore[arg-type]
    previous = tasks.get_task("task-due")
    assert previous is not None
    edited = previous.model_copy(update={"due_date": DUE + timedelta(days=1)})

    updated = service.update_task("task-due", edited, previous=previous, actor_user_key=USER)

    assert (updated.watering_deferral, updated.deferral_restored_on) == (None, TODAY)


def test_a_producer_that_posts_a_new_due_date_replaces_the_deferral() -> None:
    tasks = FakeTaskRepo([_deferred_task(origin=TaskOrigin.PIPELINE, source="ha", external_ref="r1")])
    tasks.find_task_by_external_ref = lambda **_k: tasks.get_task("task-due")  # type: ignore[attr-defined]
    service = TaskService(tasks, MagicMock(), MagicMock())  # type: ignore[arg-type]
    stored = tasks.store[0]

    unchanged, _ = service.create_task_idempotent(stored.model_copy(update={"watering_deferral": None}))
    moved, _ = service.create_task_idempotent(stored.model_copy(update={"due_date": DUE + timedelta(days=4)}))

    assert unchanged.watering_deferral is not None  # the same date again is no new date
    assert (moved.watering_deferral, moved.deferral_restored_on) == (None, TODAY)
    assert moved.due_date == DUE + timedelta(days=4)


def test_a_dependent_task_moved_by_a_late_completion_loses_the_deferral() -> None:
    first = _due_watering_task().model_copy(
        update={"key": "first", "name": "Umtopfen", "category": "maintenance", "due_date": DUE - timedelta(days=3)}
    )
    dependent = _deferred_task()
    tasks = FakeTaskRepo([first, dependent])
    tasks.get_tasks_for_entity = lambda *_a: list(tasks.store)  # type: ignore[attr-defined]
    tasks.get_blocking_tasks = lambda _key: [{"key": "task-due"}]  # type: ignore[attr-defined]
    tasks.get_task_by_key = tasks.get_task  # type: ignore[attr-defined]
    service = TaskService(tasks, MagicMock(), DependencyResolver())  # type: ignore[arg-type]

    service._reschedule_dependents("first", first.model_copy(update={"completed_at": DUE}))

    moved = tasks.get_task("task-due")
    assert moved is not None and moved.due_date is not None and dependent.due_date is not None
    assert moved.due_date > dependent.due_date
    assert (moved.watering_deferral, moved.deferral_restored_on) == (None, TODAY)


def test_the_inert_suppression_of_the_reminder_engine_is_gone() -> None:
    """#3266, acceptance-5: no second place takes the irrigation demand to decide over a watering reminder."""
    assert not [n for n in signature(CareReminderEngine.should_generate_reminder).parameters if "demand" in n]
