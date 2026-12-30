"""#3433 — the salt check reaches a plant whose phase is an entry of a phase sequence.

``check_runoff_trends`` selects the plants in ``vegetative`` / ``flowering`` in AQL. It looked ``current_phase_key`` up
in ``growth_phases`` only, a key space no sequence-driven plant has a key in, so such a plant was never checked and got
no flush task. The database double below holds one plant whose phase key exists in ``phase_sequence_entries`` alone and
answers with it only when the query looks there; the query itself runs against a real server in
``tests/integration/test_sequence_phase_readers.py``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common import dependencies
from app.common.enums import TaskStatus, TenantStatus
from app.data_access.arango import collections as col
from app.data_access.arango.tank_repository import ArangoTankRepository
from app.domain.models.task import Task
from app.tasks.tank_maintenance_tasks import check_runoff_trends


class _PlantOnASequenceEntry:
    """Finds the plant only through the key space its phase key belongs to."""

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.aql = SimpleNamespace(execute=self._execute)

    def _execute(self, query: str, bind_vars: dict[str, Any] | None = None) -> Any:
        self.queries.append(query)
        found = f"'{col.PHASE_SEQUENCE_ENTRIES}/'" in query and f"'{col.PHASE_DEFINITIONS}/'" in query
        return iter([{"key": "plant_1", "tenant_key": "tenant_1", "label": "Basil"}] if found else [])


def test_a_plant_on_a_sequence_entry_gets_its_flush_task(monkeypatch: pytest.MonkeyPatch) -> None:
    feeding = MagicMock()
    feeding.get_recent_runoff_events.return_value = [SimpleNamespace(runoff_ec=1.4, measured_ec_before=1.0)] * 3
    tasks = MagicMock()
    tasks.find_open_task_by_name.return_value = None
    tasks.find_last_settled_task_by_name.return_value = None
    tenants = MagicMock()
    tenants.get_by_key.return_value = SimpleNamespace(status=TenantStatus.ACTIVE, is_active=True)
    database = _PlantOnASequenceEntry()
    for name, double in (
        ("get_db", database),
        ("get_feeding_repo", feeding),
        ("get_task_repo", tasks),
        ("get_tenant_repo", tenants),
    ):
        monkeypatch.setattr(dependencies, name, lambda double=double: double)

    result = check_runoff_trends()

    assert result == {"plants_checked": 1, "created": 1, "skipped": 0}
    assert tasks.create_task.call_args.args[0].name == "flush:runoff_trend:plant_1"


def test_the_plans_of_a_tank_name_the_phase_in_either_key_space() -> None:
    """The same lookup in ``get_active_nutrient_plans``: without a phase name no plan entry matches, so no dosage."""
    database = _PlantOnASequenceEntry()

    ArangoTankRepository(database).get_active_nutrient_plans("tank_1", tenant_key="tenant_1")  # type: ignore[arg-type]

    (query,) = database.queries
    assert f"'{col.PHASE_SEQUENCE_ENTRIES}/'" in query
    assert f"'{col.GROWTH_PHASES}/'" in query


class _Feedings:
    """The plant's runoff readings, high ones; filters as ``ArangoFeedingRepository.get_recent_runoff_events``."""

    def __init__(self) -> None:
        self.taken_at: list[datetime] = []

    def get_recent_runoff_events(
        self, plant_key: str, limit: int = 5, *, tenant_key: str, since: datetime | None = None
    ) -> list[SimpleNamespace]:
        taken = sorted((at for at in self.taken_at if since is None or at > since), reverse=True)
        return [SimpleNamespace(runoff_ec=1.6, measured_ec_before=1.0, timestamp=at) for at in taken[:limit]]


class _Tasks:
    def __init__(self) -> None:
        self.rows: list[Task] = []

    def create_task(self, task: Task) -> None:
        self.rows.append(task)

    def find_open_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        return next((t for t in self.rows if t.name == name and t.status == TaskStatus.PENDING), None)

    def find_last_settled_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        settled = [t for t in self.rows if t.name == name and t.completed_at]
        return max(settled, key=lambda t: t.completed_at or datetime.min.replace(tzinfo=UTC), default=None)


@pytest.fixture
def salt(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    feedings, tasks, tenants = _Feedings(), _Tasks(), MagicMock()
    tenants.get_by_key.return_value = SimpleNamespace(status=TenantStatus.ACTIVE, is_active=True)
    for name, double in (("get_feeding_repo", feedings), ("get_task_repo", tasks), ("get_tenant_repo", tenants)):
        monkeypatch.setattr(dependencies, name, lambda double=double: double)
    monkeypatch.setattr(dependencies, "get_db", _PlantOnASequenceEntry)
    return SimpleNamespace(feedings=feedings, tasks=tasks, now=datetime.now(UTC))


def _created() -> int:
    return int(check_runoff_trends()["created"])


@pytest.mark.parametrize(("oldest_day", "created"), [(13, 1), (15, 0)])
def test_a_reading_counts_for_fourteen_days(salt: SimpleNamespace, oldest_day: int, created: int) -> None:
    salt.feedings.taken_at = [salt.now - timedelta(days=day) for day in (1, 2, oldest_day)]
    assert _created() == created


@pytest.mark.parametrize("status", [TaskStatus.COMPLETED, TaskStatus.SKIPPED])
def test_a_settled_flush_comes_back_only_for_new_readings(salt: SimpleNamespace, status: TaskStatus) -> None:
    salt.feedings.taken_at = [salt.now - timedelta(days=day) for day in (2, 3, 4, 5)]
    assert _created() == 1
    assert _created() == 0, "one open task per plant"

    done = salt.now - timedelta(days=1)
    salt.tasks.rows[0].status = status
    salt.tasks.rows[0].completed_at = done
    # The flush's own reading, taken no later than its completion.
    salt.feedings.taken_at.append(done)
    assert _created() == 0

    salt.feedings.taken_at += [done + timedelta(hours=hours) for hours in (1, 2)]
    assert _created() == 0, "two new high readings are not a trend"
    salt.feedings.taken_at.append(done + timedelta(hours=3))
    assert _created() == 1


def test_the_flush_task_names_its_plant(salt: SimpleNamespace) -> None:
    salt.feedings.taken_at = [salt.now - timedelta(days=day) for day in (1, 2, 3)]
    check_runoff_trends()
    (task,) = salt.tasks.rows
    assert (task.entity_type, task.entity_key) == ("plant_instance", "plant_1")
    assert task.name_de == "Substrat spülen: Basil"
    assert "Basil" in task.instruction and "3 of the last 3" in task.instruction
    assert "Basil" in task.instruction_de and "3 der letzten 3" in task.instruction_de
