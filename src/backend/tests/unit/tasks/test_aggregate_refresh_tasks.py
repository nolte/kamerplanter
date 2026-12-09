"""#3243 — the beat that catches up the aggregate refreshes deletes left pending in the outbox.

Mocks ``app.common.dependencies`` (imported lazily inside the task body) like the ingestion task's tests; no
TimescaleDB is touched. The outbox logic itself is tested on the repository
(``tests/unit/timescale/test_observation_repository.py``) and against a real TimescaleDB
(``tests/integration/test_timescale_delete_refresh_outbox.py``).
"""

import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest
from celery.exceptions import SoftTimeLimitExceeded

from app.domain.models.observation import PendingRefreshRun


@pytest.fixture
def task_module(monkeypatch):
    deps = ModuleType("app.common.dependencies")
    deps.get_observation_repo = MagicMock()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)

    import app.tasks.aggregate_refresh_tasks as module

    return module, deps


def test_without_timescaledb_the_run_is_skipped_and_reads_nothing(task_module, monkeypatch) -> None:
    module, deps = task_module
    monkeypatch.setattr(module.settings, "timescaledb_enabled", False, raising=False)

    assert module.catch_up_aggregate_refreshes() == {"status": "skipped", "reason": "timescaledb_disabled"}
    deps.get_observation_repo.assert_not_called()


def test_a_run_processes_one_batch_and_reports_it(task_module, monkeypatch) -> None:
    module, deps = task_module
    monkeypatch.setattr(module.settings, "timescaledb_enabled", True, raising=False)
    repo = deps.get_observation_repo.return_value
    repo.process_pending_refreshes.return_value = PendingRefreshRun(refreshed=3, failed=1)

    assert module.catch_up_aggregate_refreshes() == {"status": "ok", "refreshed": 3, "failed": 1, "deferred": False}
    repo.process_pending_refreshes.assert_called_once_with(
        limit=module.CATCH_UP_BATCH, stop_on=(SoftTimeLimitExceeded,)
    )


def test_a_run_an_import_holds_off_says_so(task_module, monkeypatch) -> None:
    module, deps = task_module
    monkeypatch.setattr(module.settings, "timescaledb_enabled", True, raising=False)
    repo = deps.get_observation_repo.return_value
    repo.process_pending_refreshes.return_value = PendingRefreshRun(refreshed=0, failed=0, deferred=True)

    assert module.catch_up_aggregate_refreshes()["deferred"] is True


def test_the_soft_time_limit_ends_the_run_quietly_for_the_next_beat(task_module, monkeypatch) -> None:
    """#3243 review S1 — the limit is not a row failure: the repository re-raises it, the task ends the run."""
    module, deps = task_module
    monkeypatch.setattr(module.settings, "timescaledb_enabled", True, raising=False)
    deps.get_observation_repo.return_value.process_pending_refreshes.side_effect = SoftTimeLimitExceeded()

    assert module.catch_up_aggregate_refreshes() == {"status": "time_limit"}


def test_a_refresh_error_outside_a_row_fails_the_run_for_the_next_beat(task_module, monkeypatch) -> None:
    """An outbox that cannot be read (the database is down) raises: nothing was taken, the next beat tries again."""
    module, deps = task_module
    monkeypatch.setattr(module.settings, "timescaledb_enabled", True, raising=False)
    deps.get_observation_repo.return_value.process_pending_refreshes.side_effect = RuntimeError("down")

    with pytest.raises(RuntimeError, match="down"):
        module.catch_up_aggregate_refreshes()


def test_the_beat_is_scheduled_only_with_timescaledb() -> None:
    """Read from the source like the beat guards: the entry sits in the ``timescaledb_enabled`` block."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[3] / "app" / "tasks" / "__init__.py").read_text(encoding="utf-8")
    block = source.split("if settings.timescaledb_enabled:", 1)[1].split("\nif ", 1)[0]
    assert '"task": "app.tasks.aggregate_refresh_tasks.catch_up_aggregate_refreshes"' in block
