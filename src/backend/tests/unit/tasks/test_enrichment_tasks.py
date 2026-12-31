"""Unit tests for external-source enrichment Celery tasks (REQ-011).

The task module imports its dependency getter (``get_enrichment_engine``),
``AdapterRegistry`` and ``SyncTrigger`` at module level. Both the getter and
``AdapterRegistry`` are therefore module attributes of ``enrichment_tasks``
and are patched in place per test — the module is imported once and its
identity kept stable, so the Celery task instance bound to ``self`` at call
time is the same object the tests patch.

``sync_source_task`` is ``bind=True``; calling ``.run(...)`` invokes the
underlying function with the bound task instance as ``self``, so the task's
own ``retry`` is patched to make the retry branch observable.
"""

import json
import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def _task_module():
    import app.tasks.enrichment_tasks as module

    # ``get_enrichment_engine`` is imported into the task module's namespace,
    # so patch it there rather than re-importing the module (which would create
    # a fresh task instance and break the ``self.retry`` patch in the full
    # suite). ``deps`` exposes the patched getter for backwards compatibility.
    with patch.object(module, "get_enrichment_engine") as get_engine:
        yield module, SimpleNamespace(get_enrichment_engine=get_engine)


class TestSyncSourceTask:
    def test_returns_run_summary(self, _task_module):
        module, deps = _task_module
        run = SimpleNamespace(
            status=SimpleNamespace(value="success"),
            total_processed=10,
            new_mappings=4,
            updated_mappings=2,
        )
        engine = MagicMock()
        engine.sync_source.return_value = run
        deps.get_enrichment_engine.return_value = engine

        with patch.object(module, "AdapterRegistry") as registry:
            registry.get.return_value = MagicMock()

            result = module.sync_source_task.run("gbif", full_sync=False)

        assert result == {
            "source_key": "gbif",
            "status": "success",
            "total_processed": 10,
            "new_mappings": 4,
            "updated_mappings": 2,
        }
        engine.sync_source.assert_called_once()

    def test_retries_on_failure(self, _task_module):
        module, deps = _task_module
        deps.get_enrichment_engine.return_value = MagicMock()

        with (
            patch.object(module, "AdapterRegistry") as registry,
            patch.object(module.sync_source_task, "retry") as retry,
        ):
            registry.get.side_effect = RuntimeError("adapter boom")
            retry.side_effect = RuntimeError("retry-raised")

            with pytest.raises(RuntimeError, match="retry-raised"):
                module.sync_source_task.run("gbif")

            retry.assert_called_once()


class TestSyncAllSourcesTask:
    def test_dispatches_each_source(self, _task_module, monkeypatch):
        module, _deps = _task_module
        dispatch_mock = MagicMock()

        with patch.object(module, "AdapterRegistry") as registry:
            registry.all_keys.return_value = ["gbif", "perenual"]
            # Patch via monkeypatch so the substitution is reverted after the
            # test and does not leak into the rest of the suite.
            monkeypatch.setattr(module, "sync_source_task", dispatch_mock)

            result = module.sync_all_sources_task.run(full_sync=True)

        assert result == {"dispatched": ["gbif", "perenual"]}
        assert dispatch_mock.delay.call_count == 2
        dispatch_mock.delay.assert_any_call("gbif", full_sync=True)


class TestScheduledSyncSwitch:
    """#3472 — ``ENRICHMENT_SCHEDULED_SYNC_ENABLED=false``: no scheduled run contacts a source."""

    def test_the_dispatcher_queues_nothing_when_off(self, _task_module, monkeypatch):
        module, _deps = _task_module
        monkeypatch.setattr(module.settings, "enrichment_scheduled_sync_enabled", False)
        per_source = MagicMock()
        monkeypatch.setattr(module, "sync_source_task", per_source)

        result = module.sync_all_sources_task.run(full_sync=True)

        assert result == {"status": "skipped", "reason": "enrichment_scheduled_sync_disabled"}
        per_source.delay.assert_not_called()

    def test_a_run_still_in_the_queue_contacts_no_source_when_off(self, _task_module, monkeypatch):
        module, deps = _task_module
        monkeypatch.setattr(module.settings, "enrichment_scheduled_sync_enabled", False)

        result = module.sync_source_task.run("gbif")

        assert result["status"] == "skipped"
        deps.get_enrichment_engine.assert_not_called()

    def test_the_sync_an_admin_starts_does_not_read_the_switch(self, monkeypatch):
        from app.config.settings import settings
        from app.domain.services import enrichment_service as module

        monkeypatch.setattr(settings, "enrichment_scheduled_sync_enabled", False)
        engine = MagicMock()
        monkeypatch.setattr(module, "AdapterRegistry", MagicMock())

        module.EnrichmentService(MagicMock(), MagicMock(), MagicMock(), engine).trigger_sync("gbif")

        engine.sync_source.assert_called_once()

    @pytest.mark.parametrize(
        ("value", "expected"),
        [(None, ["enrichment-full-weekly", "enrichment-incremental-daily"]), ("false", [])],
    )
    def test_the_beat_entries_follow_the_switch(self, value, expected):
        """Read in a fresh interpreter: flagged beats are registered once, when ``app.tasks`` is imported."""
        script = (
            "import json; from app.tasks import celery_app\n"
            "print(json.dumps(sorted(n for n in celery_app.conf.beat_schedule if n.startswith('enrichment-'))))"
        )
        env = {k: v for k, v in os.environ.items() if k != "ENRICHMENT_SCHEDULED_SYNC_ENABLED"}
        if value is not None:
            env["ENRICHMENT_SCHEDULED_SYNC_ENABLED"] = value
        run = subprocess.run(  # noqa: S603 — this interpreter, a constant script
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True, timeout=60
        )
        assert json.loads(run.stdout.strip().splitlines()[-1]) == expected
