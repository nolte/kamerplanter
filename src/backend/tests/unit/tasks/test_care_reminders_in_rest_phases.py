"""#3446 — a plant's rest phase silences the same care reminders on the dashboard and in the generated tasks.

Operator decision 2026-12-30 (REQ-022 §3, "Ruhephasen"): ``dormancy``/``dry_storage`` leave inspection only,
``winter_rest``/``rest_phase``/``maintenance`` silence fertilizing, ``senescence``/``hardening_off``/
``acclimatization`` silence nothing.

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

from app.common.enums import ReminderType, TaskCategory, TaskStatus, WinterWatering
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

TENANT = "tenant-1"
PLANT = "plant-1"
#: A month in which fertilizing is active, so that only the phase can silence it.
NOW = datetime(2026, 6, 15, 8, 0, tzinfo=UTC)

W, F, P = ReminderType.WATERING, ReminderType.FERTILIZING, ReminderType.PEST_CHECK
#: What the plant of this file is reminded of while nothing is silenced.
EVERYTHING = {W, F, P, ReminderType.REPOTTING, ReminderType.HUMIDITY_CHECK}

EXPECTED = {
    "dormancy": {P},
    "dry_storage": {P},
    "winter_rest": EVERYTHING - {F},
    "rest_phase": EVERYTHING - {F},
    "maintenance": EVERYTHING - {F},
    "senescence": EVERYTHING,
    "hardening_off": EVERYTHING,
    "acclimatization": EVERYTHING,
    "vegetative": EVERYTHING,
}


def _open_task(reminder_type: ReminderType, *, status: TaskStatus = TaskStatus.PENDING, **extra: Any) -> Task:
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
        self.service = CareReminderService(
            self.care_repo,
            CareReminderEngine(),
            self.tasks,
            plant_repo=self.plant_repo,
            lifecycle_repo=self.lifecycle_repo,
            phase_seq_repo=self.sequence_repo,
            species_repo=MagicMock(get_by_key=MagicMock(return_value=None)),
            nutrient_plan_repo=self.nutrient_plans,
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


def test_no_path_creates_a_watering_task_for_a_dormant_plant() -> None:
    """A watering logged in dormancy is recorded; it does not schedule the next one."""
    world = _World("dormancy")

    assert world.service.advance_watering_task_after_log(PLANT, tenant_key=TENANT) is None
    assert world.tasks.store == []


def test_the_phase_wins_over_the_winter_quarter_watering_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dormancy", dormancy_care_mode=True, dormancy_watering=WinterWatering.MINIMAL.value)

    world.run_daily(monkeypatch)

    assert W not in world.open_types()
    # Inspection is what remains, the winter control included.
    assert ReminderType.DORMANCY_HEALTH_CHECK in world.open_types()


# ── tasks that are open when the plant enters or leaves the phase ───────────


def test_entering_dormancy_closes_the_open_tasks_it_silences(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dormancy", tasks=[_open_task(W), _open_task(F), _open_task(P)])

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


def test_leaving_dormancy_brings_the_reminders_back(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _World("dormancy", tasks=[_open_task(W), _open_task(F)])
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
    world = _World("dormancy", tasks=[task])

    world.run_daily(monkeypatch)

    assert [t.status for t in world.stored(W)] == [task.status]


def test_the_season_switch_closes_the_watering_task_at_once() -> None:
    """The season moves the plant into dormancy and re-determines its task in the same pass (#1061)."""
    world = _World(
        "dormancy", tasks=[_open_task(W)], dormancy_care_mode=True, dormancy_watering=WinterWatering.MINIMAL.value
    )

    world.service.redetermine_open_care_task(PLANT, W, tenant_key=TENANT)

    assert [t.status for t in world.stored(W)] == [TaskStatus.SKIPPED]
