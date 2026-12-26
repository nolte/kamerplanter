"""Unit tests for watering Celery tasks (Gießplan-Workflow).

Mocks ``app.common.dependencies`` and the ``WateringScheduleEngine`` before the
task runs so no ArangoDB / Redis connection is opened. Collaborators are
doubled with ``MagicMock``. Tests assert observable behaviour: the result dict
and which repo methods are invoked with which task payloads.
"""

import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _mock_dependencies(monkeypatch):
    """Install a mock ``app.common.dependencies`` module."""
    mock_deps = ModuleType("app.common.dependencies")
    mock_deps.get_planting_run_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_task_repo = MagicMock()  # type: ignore[attr-defined]
    mock_deps.get_nutrient_plan_repo = MagicMock()  # type: ignore[attr-defined]
    # #2166 — the beat asks the run's tenant; a MagicMock tenant is truthy, so every tenant here is active.
    mock_deps.get_tenant_repo = MagicMock()  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "app.common.dependencies", mock_deps)

    yield mock_deps


def _legacy_run(**overrides):
    """A single-plan run row as returned by get_active_runs_with_schedule."""
    data = {
        "run_key": "run_1",
        "run_name": "Tomatoes",
        "tenant_key": "tenant_1",
        "watering_schedule": {
            "schedule_mode": "interval",
            "interval_days": 2,
            "preferred_time": "08:00",
        },
        "plan_key": None,
    }
    data.update(overrides)
    return data


class TestGenerateWateringTasks:
    def test_no_active_runs(self, _mock_dependencies):
        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = []
        _mock_dependencies.get_planting_run_repo.return_value = run_repo
        _mock_dependencies.get_task_repo.return_value = MagicMock()
        _mock_dependencies.get_nutrient_plan_repo.return_value = MagicMock()

        from app.tasks.watering_tasks import generate_watering_tasks

        result = generate_watering_tasks()

        assert result == {"created": 0, "skipped": 0}

    def test_skips_run_with_invalid_schedule(self, _mock_dependencies):
        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [
            _legacy_run(watering_schedule={"interval_days": "not-a-number"})
        ]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo
        _mock_dependencies.get_task_repo.return_value = MagicMock()
        _mock_dependencies.get_nutrient_plan_repo.return_value = MagicMock()

        from app.tasks.watering_tasks import generate_watering_tasks

        result = generate_watering_tasks()

        assert result == {"created": 0, "skipped": 0}

    def test_creates_legacy_task_when_due(self, _mock_dependencies):
        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [_legacy_run()]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = []  # no completed history, no existing task
        _mock_dependencies.get_task_repo.return_value = task_repo

        _mock_dependencies.get_nutrient_plan_repo.return_value = MagicMock()

        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = True

            from app.tasks.watering_tasks import generate_watering_tasks

            result = generate_watering_tasks()

        assert result == {"created": 1, "skipped": 0}
        task_repo.create.assert_called_once()
        created = task_repo.create.call_args.args[0]
        assert created.name.startswith("watering:run_1:")
        assert created.tenant_key == "tenant_1"
        assert created.instruction == "Scheduled watering for run Tomatoes"

    def test_not_due_creates_nothing(self, _mock_dependencies):
        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [_legacy_run()]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = []
        _mock_dependencies.get_task_repo.return_value = task_repo
        _mock_dependencies.get_nutrient_plan_repo.return_value = MagicMock()

        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = False

            from app.tasks.watering_tasks import generate_watering_tasks

            result = generate_watering_tasks()

        assert result == {"created": 0, "skipped": 0}
        task_repo.create.assert_not_called()

    def test_multi_channel_creates_per_channel_task(self, _mock_dependencies):
        from types import SimpleNamespace

        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [_legacy_run(plan_key="plan_1")]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = []
        _mock_dependencies.get_task_repo.return_value = task_repo

        channel = SimpleNamespace(
            channel_id="root",
            enabled=True,
            label="Root zone",
            schedule=SimpleNamespace(preferred_time="07:30"),
            application_method=SimpleNamespace(value="fertigation"),
        )
        nutrient_plan_repo = MagicMock()
        nutrient_plan_repo.get_phase_entries.return_value = [SimpleNamespace(delivery_channels=[channel])]
        _mock_dependencies.get_nutrient_plan_repo.return_value = nutrient_plan_repo

        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = True

            from app.tasks.watering_tasks import generate_watering_tasks

            result = generate_watering_tasks()

        assert result == {"created": 1, "skipped": 0}
        task_repo.create.assert_called_once()
        created = task_repo.create.call_args.args[0]
        assert created.name.startswith("watering:run_1:root:")
        assert "Root zone" in created.instruction

    def test_multi_channel_skips_disabled_channel(self, _mock_dependencies):
        from types import SimpleNamespace

        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [_legacy_run(plan_key="plan_1")]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = []
        _mock_dependencies.get_task_repo.return_value = task_repo

        channel = SimpleNamespace(channel_id="root", enabled=False, schedule=None)
        nutrient_plan_repo = MagicMock()
        nutrient_plan_repo.get_phase_entries.return_value = [SimpleNamespace(delivery_channels=[channel])]
        _mock_dependencies.get_nutrient_plan_repo.return_value = nutrient_plan_repo

        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = True

            from app.tasks.watering_tasks import generate_watering_tasks

            result = generate_watering_tasks()

        assert result == {"created": 0, "skipped": 0}
        task_repo.create.assert_not_called()

    def test_idempotent_skip_when_task_already_exists(self, _mock_dependencies):
        run_repo = MagicMock()
        run_repo.get_active_runs_with_schedule.return_value = [_legacy_run()]
        _mock_dependencies.get_planting_run_repo.return_value = run_repo

        task_repo = MagicMock()

        def _find_by_field(field, value):
            # No completed history for the date lookup; a duplicate for the name check.
            if field == "name":
                return [{"_key": "existing"}]
            return []

        task_repo.find_by_field.side_effect = _find_by_field
        _mock_dependencies.get_task_repo.return_value = task_repo
        _mock_dependencies.get_nutrient_plan_repo.return_value = MagicMock()

        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = True

            from app.tasks.watering_tasks import generate_watering_tasks

            result = generate_watering_tasks()

        assert result == {"created": 0, "skipped": 1}
        task_repo.create.assert_not_called()


class TestFindLastCompletedDate:
    def test_returns_none_when_no_completed_tasks(self, _mock_dependencies):
        from app.tasks.watering_tasks import _find_last_completed_date

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = []

        result = _find_last_completed_date(task_repo, "run_1", "watering:run_1:")

        assert result is None

    def test_returns_date_of_latest_completed_task(self, _mock_dependencies):
        from datetime import UTC, date, datetime

        from app.common.enums import TaskCategory, TaskStatus
        from app.domain.models.task import Task
        from app.tasks.watering_tasks import _find_last_completed_date

        task_repo = MagicMock()
        # Regression #456: the repository returns Pydantic ``Task`` models, not dicts.
        task_repo.find_by_field.return_value = [
            Task(
                name="watering:run_1:2026-06-10",
                instruction="Scheduled watering for run run_1",
                category=TaskCategory.FEEDING,
                planting_run_key="run_1",
                status=TaskStatus.COMPLETED,
                completed_at=datetime(2026, 6, 10, 8, 0, tzinfo=UTC),
            ),
        ]

        result = _find_last_completed_date(task_repo, "run_1", "watering:run_1:")

        assert result == date(2026, 6, 10)

    def test_returns_latest_of_multiple_and_tolerates_missing_completed_at(self, _mock_dependencies):
        """Sorting must pick the most recent date and not raise on tasks lacking completed_at."""
        from datetime import UTC, date, datetime

        from app.common.enums import TaskCategory, TaskStatus
        from app.domain.models.task import Task
        from app.tasks.watering_tasks import _find_last_completed_date

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = [
            Task(
                name="watering:run_1:pending",
                instruction="Scheduled watering for run run_1",
                category=TaskCategory.FEEDING,
                planting_run_key="run_1",
                status=TaskStatus.PENDING,
                completed_at=None,
            ),
            Task(
                name="watering:run_1:2026-06-08",
                instruction="Scheduled watering for run run_1",
                category=TaskCategory.FEEDING,
                planting_run_key="run_1",
                status=TaskStatus.COMPLETED,
                completed_at=datetime(2026, 6, 8, 8, 0, tzinfo=UTC),
            ),
            Task(
                name="watering:run_1:2026-06-12",
                instruction="Scheduled watering for run run_1",
                category=TaskCategory.FEEDING,
                planting_run_key="run_1",
                status=TaskStatus.COMPLETED,
                completed_at=datetime(2026, 6, 12, 8, 0, tzinfo=UTC),
            ),
        ]

        result = _find_last_completed_date(task_repo, "run_1", "watering:run_1:")

        assert result == date(2026, 6, 12)

    def test_ignores_non_matching_prefix(self, _mock_dependencies):
        from datetime import UTC, datetime

        from app.common.enums import TaskCategory, TaskStatus
        from app.domain.models.task import Task
        from app.tasks.watering_tasks import _find_last_completed_date

        task_repo = MagicMock()
        task_repo.find_by_field.return_value = [
            Task(
                name="watering:run_1:ch_a:2026-06-10",
                instruction="Scheduled watering for run run_1",
                category=TaskCategory.FEEDING,
                planting_run_key="run_1",
                status=TaskStatus.COMPLETED,
                completed_at=datetime(2026, 6, 10, 8, 0, tzinfo=UTC),
            ),
        ]

        result = _find_last_completed_date(task_repo, "run_1", "watering:run_1:ch_b:")

        assert result is None
        # The history lookup must query by planting_run_key — a changed field
        # would silently match the wrong tasks.
        task_repo.find_by_field.assert_called_once_with("planting_run_key", "run_1")


class TestDeferredTask:
    """F-30 acceptance-8: no second task beside a deferred one, and a new one is held against today's balance."""

    @staticmethod
    def _generate(deps, *tasks, channel="tap", enabled=True, monkeypatch=None):
        from types import SimpleNamespace

        from app.tasks import watering_tasks

        monkeypatch.setattr(watering_tasks, "morning_chain_enabled", lambda: enabled)
        entries = []
        if channel is not None:
            schedule = SimpleNamespace(preferred_time="07:30")
            method = SimpleNamespace(value="drench")
            row = SimpleNamespace(
                channel_id=channel, enabled=True, label="", schedule=schedule, application_method=method
            )
            entries = [SimpleNamespace(delivery_channels=[row])]
        deps.get_planting_run_repo.return_value.get_active_runs_with_schedule.return_value = [
            _legacy_run(plan_key="plan_1")
        ]
        deps.get_nutrient_plan_repo.return_value.get_phase_entries.return_value = entries
        deps.get_task_repo.return_value.find_by_field.side_effect = lambda field, _value: (
            list(tasks) if field == "planting_run_key" else []
        )
        with patch("app.domain.engines.watering_schedule_engine.WateringScheduleEngine") as engine_cls:
            engine_cls.return_value.is_watering_due.return_value = True
            return watering_tasks.generate_watering_tasks()["created"]

    @staticmethod
    def _task(channel="tap", **fields):
        from datetime import UTC, datetime, timedelta

        from app.common.enums import TaskCategory
        from app.domain.models.task import Task, WateringDeferral

        now = datetime.now(UTC)
        original = now - timedelta(days=2)
        middle = "" if channel is None else f"{channel}:"
        values = {
            "name": f"watering:run_1:{middle}{original.date().isoformat()}",
            "category": TaskCategory.FEEDING,
            "planting_run_key": "run_1",
            "due_date": now,
            "watering_deferral": WateringDeferral(original_due_date=original),
        }
        return Task(**(values | fields))

    @pytest.mark.parametrize("channel", ["tap", None], ids=["channel", "run without channels"])
    def test_an_open_deferred_task_stands_alone(self, _mock_dependencies, monkeypatch, channel):
        task = self._task(channel)

        assert self._generate(_mock_dependencies, task, channel=channel, monkeypatch=monkeypatch) == 0

    def test_another_channel_still_gets_its_task(self, _mock_dependencies, monkeypatch):
        assert self._generate(_mock_dependencies, self._task("feed"), monkeypatch=monkeypatch) == 1

    @pytest.mark.parametrize(("days_ago", "created"), [(0, 0), (1, 1)], ids=["today", "yesterday"])
    @pytest.mark.parametrize("status", ["completed", "skipped"])
    def test_closed_it_stands_for_the_day_it_was_closed(
        self, _mock_dependencies, monkeypatch, status, days_ago, created
    ):
        from datetime import UTC, datetime, timedelta

        task = self._task(status=status, completed_at=datetime.now(UTC) - timedelta(days=days_ago))

        assert self._generate(_mock_dependencies, task, monkeypatch=monkeypatch) == created

    @pytest.mark.parametrize(("days_ago", "created"), [(0, 0), (1, 1)], ids=["today", "yesterday"])
    def test_taken_back_it_stands_for_that_day(self, _mock_dependencies, monkeypatch, days_ago, created):
        from datetime import UTC, datetime, timedelta

        restored_on = (datetime.now(UTC) - timedelta(days=days_ago)).date()
        task = self._task(watering_deferral=None, deferral_restored_on=restored_on)

        assert self._generate(_mock_dependencies, task, monkeypatch=monkeypatch) == created

    @pytest.mark.parametrize(("enabled", "queued"), [(True, 1), (False, 0)])
    def test_a_new_task_is_held_against_the_balance_at_once(
        self, _mock_dependencies, monkeypatch, sent_tasks, enabled, queued
    ):
        self._generate(_mock_dependencies, enabled=enabled, monkeypatch=monkeypatch)

        assert [m.name for m in sent_tasks] == ["app.tasks.watering_deferral_tasks.defer_watering_tasks"] * queued
