"""#3446 — a plant's rest phase silences the same care reminders on the dashboard and in the generated tasks.

Operator decisions 2026-12-30 (REQ-022 §3, "Ruhephasen"): ``dry_storage``/``winter_hull_change`` leave inspection only;
``dormancy`` as well, but there the winter care of the plant decides about watering; the other rest phases silence
fertilizing; ``senescence``/``hardening_off``/``acclimatization`` silence nothing.

The service, the engine and the daily task are the real ones; only the repositories are doubles. The phase is stored
once as an entry of a phase sequence and once as an older growth phase.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ReminderType, TaskCategory, TaskOrigin, TaskStatus, WinterWatering
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.models.notification import Notification, NotificationStatus
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService, PlantInPhase
from app.domain.services.notification_propagation_service import NotificationPropagationService
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo

TENANT = "tenant-1"
PLANT = "plant-1"
#: A month in which fertilizing is active, so that only the phase can silence it.
NOW = datetime(2026, 6, 15, 8, 0, tzinfo=UTC)

W, F, P = ReminderType.WATERING, ReminderType.FERTILIZING, ReminderType.PEST_CHECK
#: What the plant of this file is reminded of while nothing is silenced.
EVERYTHING = {W, F, P, ReminderType.REPOTTING, ReminderType.HUMIDITY_CHECK}

EXPECTED = {
    "dormancy": {P, W},
    "dry_storage": {P},
    "winter_hull_change": {P},
    "winter_rest": EVERYTHING - {F},
    "rest_phase": EVERYTHING - {F},
    "maintenance": EVERYTHING - {F},
    "summer_rest": EVERYTHING - {F},
    "cool_rest": EVERYTHING - {F},
    "rest_after_bloom": EVERYTHING - {F},
    "summer_dormancy": EVERYTHING - {F},
    "winter_dormancy": EVERYTHING - {F},
    "senescence": EVERYTHING,
    "hardening_off": EVERYTHING,
    "acclimatization": EVERYTHING,
    "vegetative": EVERYTHING,
}


def _open_task(reminder_type: ReminderType, *, status: TaskStatus = TaskStatus.PENDING, **extra: Any) -> Task:
    """An open task as the care automation creates it, unless ``extra`` says otherwise."""
    extra.setdefault("source", "care_automation")
    return Task(
        _key=f"task-{reminder_type.value}",
        name=f"Dahlia — {reminder_type.value}",
        reminder_type=reminder_type,
        instruction="",
        category=TaskCategory.CARE_REMINDER,
        entity_key=PLANT,
        entity_type="plant_instance",
        tenant_key=TENANT,
        status=status,
        due_date=NOW - timedelta(days=1),
        **extra,
    )


class _World:
    """One plant with a real care service; ``space`` says which model its phase key belongs to."""

    def __init__(self, phase: str, space: str = "sequence", tasks: list[Task] | None = None, **profile: Any) -> None:
        self.phase = phase
        self.tasks = FakeTaskRepo(tasks)
        self.plant = PlantInstance(
            _key=PLANT,
            tenant_key=TENANT,
            instance_id="DAH-1",
            species_key="species-1",
            plant_name="Dahlia",
            planted_on=date(2024, 1, 1),
            current_phase_key="phase-key",
        )
        care_profile = CareProfile(
            _key="cp-1",
            plant_key=PLANT,
            humidity_check_enabled=True,
            auto_create_watering_task=True,
            created_at=datetime(2024, 1, 1, tzinfo=UTC),
            **profile,
        )
        self.profile = care_profile
        self.care_repo = MagicMock()
        self.care_repo.get_profile_by_plant_key.return_value = care_profile
        self.care_repo.get_all_profiles.return_value = [care_profile]
        self.care_repo.count_plants_without_profile.return_value = 0
        self.care_repo.get_last_confirmation.return_value = None
        self.plant_repo = MagicMock()
        self.plant_repo.get_by_key.return_value = self.plant
        self.plant_repo.get_all.return_value = ([self.plant], 1)
        self.sequence_repo = MagicMock()
        self.sequence_repo.get_entry_by_key.side_effect = lambda _key: (
            SimpleNamespace(
                key="phase-key",
                phase_definition_key="definition",
                phase_sequence_key="sequence",
                sequence_order=1,
                is_terminal=False,
                is_off_path=False,
            )
            if space == "sequence"
            else None
        )
        self.sequence_repo.get_definition_by_key.side_effect = lambda _key: SimpleNamespace(
            name=self.phase, watering_interval_days=14
        )
        self.lifecycle_repo = MagicMock()
        self.lifecycle_repo.get_phase_by_key.side_effect = lambda _key: (
            SimpleNamespace(
                key="phase-key",
                name=self.phase,
                watering_interval_days=14,
                sequence_order=1,
                is_terminal=False,
                lifecycle_key="lifecycle",
            )
            if space == "growth_phase"
            else None
        )
        self.nutrient_plans = MagicMock()
        self.notifications = FakeNotificationRepo()
        self.service = CareReminderService(
            self.care_repo,
            CareReminderEngine(),
            self.tasks,
            plant_repo=self.plant_repo,
            lifecycle_repo=self.lifecycle_repo,
            phase_seq_repo=self.sequence_repo,
            species_repo=MagicMock(get_by_key=MagicMock(return_value=None)),
            nutrient_plan_repo=self.nutrient_plans,
            notification_propagation=NotificationPropagationService(self.notifications),
        )

    def note_for(self, reminder_type: ReminderType) -> Notification:
        """The unread notification of the plant's open task of this type."""
        return self.notifications.create(
            Notification(
                tenant_key=TENANT,
                user_key="user-1",
                notification_type=f"care.{reminder_type.value}",
                title="Dahlia",
                body="due",
                data={"plant_key": PLANT, "task_key": f"task-{reminder_type.value}"},
                group_key=f"care.{reminder_type.value}:{PLANT}",
                status=NotificationStatus.DELIVERED,
            )
        )

    def dashboard(self) -> set[ReminderType]:
        return {entry.reminder_type for entry in self.service.get_care_dashboard_for_tenant(tenant_key=TENANT)}

    def run_daily(self, monkeypatch: pytest.MonkeyPatch) -> None:
        run_repo = MagicMock()
        run_repo.get_plant_keys_with_active_schedule.return_value = set()
        dependencies: Any = ModuleType("app.common.dependencies")
        dependencies.get_care_reminder_service = lambda: self.service
        dependencies.get_lifecycle_repo = lambda: self.lifecycle_repo
        dependencies.get_membership_repo = MagicMock()
        dependencies.get_nutrient_plan_repo = lambda: self.nutrient_plans
        dependencies.get_phase_sequence_repo = lambda: self.sequence_repo
        dependencies.get_plant_repo = lambda: self.plant_repo
        dependencies.get_planting_run_repo = lambda: run_repo
        dependencies.get_season_state_repo = MagicMock()
        dependencies.get_task_repo = lambda: self.tasks
        dependencies.get_tenant_repo = MagicMock()
        monkeypatch.setitem(sys.modules, "app.common.dependencies", dependencies)
        monkeypatch.setattr("app.tasks.tenant_gate.ActiveTenants", lambda _repo: lambda _tenant: True)

        from app.tasks.care_tasks import generate_due_care_reminders

        generate_due_care_reminders()

    def open_types(self) -> set[ReminderType | None]:
        return {t.reminder_type for t in self.tasks.store if t.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)}

    def stored(self, reminder_type: ReminderType) -> list[Task]:
        return [t for t in self.tasks.store if t.reminder_type == reminder_type]


@pytest.fixture(autouse=True)
def _in_june():  # noqa: ANN202
    with freeze_time(NOW):
        yield


# ── one rule, both paths, both phase models ─────────────────────────────────


@pytest.mark.parametrize("space", ["sequence", "growth_phase"])
@pytest.mark.parametrize("phase", EXPECTED)
def test_the_dashboard_lists_what_the_phase_leaves(phase: str, space: str) -> None:
    assert _World(phase, space).dashboard() == EXPECTED[phase]


@pytest.mark.parametrize("space", ["sequence", "growth_phase"])
@pytest.mark.parametrize("phase", EXPECTED)
def test_the_daily_run_generates_what_the_phase_leaves(phase: str, space: str, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World(phase, space)

    world.run_daily(monkeypatch)

    assert world.open_types() == EXPECTED[phase]


def test_no_path_creates_a_watering_task_for_a_plant_in_dry_storage() -> None:
    """A watering logged in dry storage is recorded; it does not schedule the next one."""
    world = _World("dry_storage")

    assert world.service.advance_watering_task_after_log(PLANT, tenant_key=TENANT) is None
    assert world.tasks.store == []


#: Winter care off, on without a setting, and each setting; whether a dormant plant is reminded of watering.
_WINTER_CARE = {
    "no winter care": ({}, True),
    "a setting left over after winter care": ({"dormancy_watering": "none"}, True),
    "no setting": ({"dormancy_care_mode": True}, True),
    "none": ({"dormancy_care_mode": True, "dormancy_watering": "none"}, False),
    "minimal": ({"dormancy_care_mode": True, "dormancy_watering": "minimal"}, True),
    "reduced": ({"dormancy_care_mode": True, "dormancy_watering": "reduced"}, True),
    "normal": ({"dormancy_care_mode": True, "dormancy_watering": "normal"}, True),
}


@pytest.mark.parametrize("case", _WINTER_CARE)
def test_winter_care_decides_whether_a_dormant_plant_is_watered(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    profile, watered = _WINTER_CARE[case]
    world = _World("dormancy", tasks=[_open_task(W), _open_task(F)], **profile)

    assert (W in world.dashboard()) is watered
    world.run_daily(monkeypatch)

    assert (W in world.open_types()) is watered
    assert F not in world.open_types()
    assert P in world.open_types()


def test_dry_storage_is_never_watered_whatever_winter_care_says(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dry_storage", dormancy_care_mode=True, dormancy_watering=WinterWatering.NORMAL.value)

    assert W not in world.dashboard()
    world.run_daily(monkeypatch)

    assert W not in world.open_types()
    # Inspection is what remains, the winter control included.
    assert ReminderType.DORMANCY_HEALTH_CHECK in world.open_types()


# ── tasks that are open when the plant enters or leaves the phase ───────────


def test_entering_dry_storage_closes_the_open_tasks_it_silences(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dry_storage", tasks=[_open_task(W), _open_task(F), _open_task(P)])

    world.run_daily(monkeypatch)

    assert [t.status for t in world.stored(W)] == [TaskStatus.SKIPPED]
    assert [t.status for t in world.stored(F)] == [TaskStatus.SKIPPED]
    assert [t.status for t in world.stored(P)] == [TaskStatus.PENDING]
    # Closed, not cared for: nothing the adaptive interval or the next due date could read as a watering.
    world.care_repo.create_confirmation.assert_not_called()


def test_entering_winter_rest_closes_fertilizing_and_keeps_watering(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("winter_rest", tasks=[_open_task(W), _open_task(F)])

    world.run_daily(monkeypatch)

    assert [t.status for t in world.stored(W)] == [TaskStatus.PENDING]
    assert [t.status for t in world.stored(F)] == [TaskStatus.SKIPPED]


def test_leaving_dry_storage_brings_the_reminders_back(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dry_storage", tasks=[_open_task(W), _open_task(F)])
    world.run_daily(monkeypatch)
    assert world.open_types() == {P}

    world.phase = "sprouting"
    world.run_daily(monkeypatch)

    assert world.open_types() == EVERYTHING
    assert world.dashboard() == EVERYTHING


@pytest.mark.parametrize(
    "task",
    [_open_task(W, status=TaskStatus.IN_PROGRESS), _open_task(W, reopened_at=NOW - timedelta(days=2))],
    ids=["in progress", "reopened by the user"],
)
def test_a_task_somebody_works_on_is_left_open(task: Task, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dry_storage", tasks=[task])

    world.run_daily(monkeypatch)

    assert [t.status for t in world.stored(W)] == [task.status]


def test_the_season_switch_closes_the_watering_task_at_once() -> None:
    """The season moves the plant into its rest phase and re-determines its task in the same pass (#1061)."""
    world = _World(
        "dry_storage", tasks=[_open_task(W)], dormancy_care_mode=True, dormancy_watering=WinterWatering.MINIMAL.value
    )

    world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT)

    assert [t.status for t in world.stored(W)] == [TaskStatus.SKIPPED]


def test_closing_a_silenced_task_ends_its_notification_and_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("winter_rest", tasks=[_open_task(F), _open_task(P)])
    world.note_for(F)
    world.note_for(P)

    world.run_daily(monkeypatch)

    acted = {row.notification_type: row.acted_at is not None for row in world.notifications.all_rows()}
    assert acted == {"care.fertilizing": True, "care.pest_check": False}


@pytest.mark.parametrize("tenant", ["tenant-2", ""], ids=["another tenant", "no tenant"])
def test_only_the_plants_own_tenant_closes_its_tasks(tenant: str) -> None:
    """Nor does a tenant close a task of its own on the strength of another tenant's plant and phase."""
    theirs = _open_task(W).model_copy(update={"key": "task-theirs", "tenant_key": tenant})
    world = _World("dry_storage", tasks=[_open_task(W), theirs])

    closed = world.service.close_silenced_care_tasks(
        PlantInPhase(world.plant, "dry_storage"), world.profile, tenant_key=tenant
    )

    assert closed == []
    assert [t.status for t in world.stored(W)] == [TaskStatus.PENDING, TaskStatus.PENDING]


@pytest.mark.parametrize("theirs", [TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS])
@pytest.mark.parametrize("path", ["daily run", "season switch"])
def test_a_task_the_user_changes_meanwhile_keeps_the_users_state(
    path: str, theirs: TaskStatus, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The user completes or starts the task between the read and the write of the closing."""
    world = _World("dry_storage", tasks=[_open_task(W)])
    world.note_for(W)
    read = world.tasks.find_open_care_task

    def read_then_the_user_acts(*args: Any, **kwargs: Any) -> Task | None:
        found = read(*args, **kwargs)
        if found is not None and found.reminder_type == W:
            world.tasks.store[0] = world.tasks.store[0].model_copy(update={"status": theirs})
        return found

    monkeypatch.setattr(world.tasks, "find_open_care_task", read_then_the_user_acts)

    if path == "daily run":
        world.service.close_silenced_care_tasks(
            PlantInPhase(world.plant, "dry_storage"), world.profile, tenant_key=TENANT
        )
    else:
        assert world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT) is None

    assert [t.status for t in world.stored(W)] == [theirs]
    assert world.notifications.all_rows()[0].acted_at is None


@pytest.mark.parametrize("path", ["daily run", "season switch"])
def test_a_recurring_task_is_not_ended(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The care automation writes no recurrence rule; closing the task would end the user's series."""
    world = _World("dry_storage", tasks=[_open_task(W, recurrence_rule="FREQ=WEEKLY")])

    if path == "daily run":
        world.run_daily(monkeypatch)
    else:
        world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT)

    assert [t.status for t in world.stored(W)] == [TaskStatus.PENDING]


def test_the_daily_run_reads_each_plant_and_phase_once(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dry_storage")

    world.run_daily(monkeypatch)

    assert world.plant_repo.get_by_key.call_count == 1
    # Once for the watering interval, once for the name.
    assert world.sequence_repo.get_definition_by_key.call_count == 2


# ── whose task it is ────────────────────────────────────────────────────────

_NOT_GENERATED = [
    pytest.param({"source": ""}, id="by a user, or before the marker existed"),
    pytest.param({"origin": TaskOrigin.PIPELINE}, id="by a service account that names the same source"),
]


def test_a_generated_task_is_marked_and_closed_later(monkeypatch: pytest.MonkeyPatch) -> None:
    """The marker the closing asks for is the one the real producers write."""
    world = _World("vegetative")
    world.run_daily(monkeypatch)
    assert world.open_types() == EVERYTHING

    world.phase = "dry_storage"
    world.run_daily(monkeypatch)

    assert world.open_types() == {P}


@pytest.mark.parametrize("made", _NOT_GENERATED)
def test_a_task_the_automation_did_not_create_stays_open(made: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    repotting = ReminderType.REPOTTING
    world = _World("dry_storage", tasks=[_open_task(W, **made), _open_task(repotting, **made)])

    world.run_daily(monkeypatch)

    assert [t.status for t in world.stored(W)] == [TaskStatus.PENDING]
    assert [t.status for t in world.stored(repotting)] == [TaskStatus.PENDING]


@pytest.mark.parametrize("made", _NOT_GENERATED)
def test_the_season_switch_retimes_a_watering_task_the_automation_did_not_create(made: dict[str, Any]) -> None:
    """The phase alone does not close it; it follows the cadence as before."""
    world = _World(
        "dry_storage",
        tasks=[_open_task(W, **made)],
        dormancy_care_mode=True,
        dormancy_watering=WinterWatering.MINIMAL.value,
    )
    before = world.stored(W)[0].due_date

    world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT)

    task = world.stored(W)[0]
    assert task.status == TaskStatus.PENDING
    assert task.due_date != before


def test_the_season_switch_to_no_watering_closes_the_task_whoever_created_it() -> None:
    """#1061 — ``dormancy_watering="none"`` leaves no cadence at all; this rule never asked for the creator."""
    world = _World(
        "dry_storage",
        tasks=[_open_task(W, source="")],
        dormancy_care_mode=True,
        dormancy_watering=WinterWatering.NONE.value,
    )

    world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT)

    assert [t.status for t in world.stored(W)] == [TaskStatus.SKIPPED]


@pytest.mark.parametrize("source", ["", "care_automation"])
def test_an_open_task_satisfies_the_reminder_whoever_created_it(source: str, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("vegetative", tasks=[_open_task(W, source=source), _open_task(F, source=source)])

    world.run_daily(monkeypatch)

    assert len(world.stored(W)) == 1
    assert len(world.stored(F)) == 1
