"""#3433 — the salt check reaches a plant whose phase is an entry of a phase sequence.

``check_runoff_trends`` selects the plants in ``vegetative`` / ``flowering`` in AQL. It looked ``current_phase_key`` up
in ``growth_phases`` only, a key space no sequence-driven plant has a key in, so such a plant was never checked and got
no flush task. The database double below holds one plant whose phase key exists in ``phase_sequence_entries`` alone and
answers with it only when the query looks there; the query itself runs against a real server in
``tests/integration/test_sequence_phase_readers.py``.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common import dependencies
from app.common.enums import TenantStatus
from app.data_access.arango import collections as col
from app.data_access.arango.tank_repository import ArangoTankRepository
from app.tasks.tank_maintenance_tasks import check_runoff_trends


class _PlantOnASequenceEntry:
    """Finds the plant only through the key space its phase key belongs to."""

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.aql = SimpleNamespace(execute=self._execute)

    def _execute(self, query: str, bind_vars: dict[str, Any] | None = None) -> Any:
        self.queries.append(query)
        found = f"'{col.PHASE_SEQUENCE_ENTRIES}/'" in query and f"'{col.PHASE_DEFINITIONS}/'" in query
        return iter([{"key": "plant_1", "tenant_key": "tenant_1"}] if found else [])


def test_a_plant_on_a_sequence_entry_gets_its_flush_task(monkeypatch: pytest.MonkeyPatch) -> None:
    feeding = MagicMock()
    feeding.get_recent_runoff_events.return_value = [SimpleNamespace(runoff_ec=1.4, measured_ec_before=1.0)] * 3
    tasks = MagicMock()
    tasks.find_open_task_by_name.return_value = None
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
