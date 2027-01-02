"""REQ-055 PS-EVT-015, F-25 — what a slow or unreachable event index may cost the actions that write to it."""

from __future__ import annotations

from collections.abc import Callable
from threading import Barrier, Thread
from typing import Any
from unittest.mock import MagicMock

import pytest
from structlog.testing import capture_logs

from app.common.source_changes import SourceAction, SourceChange, bind_source_listener, publish
from app.domain.engines.plant_event_engine import PlantEventEngine
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.models.plant_event import EventPlan
from app.domain.models.plant_instance import PlantInstance
from app.domain.services import plant_event_recorder
from app.domain.services.onboarding_service import OnboardingService
from app.domain.services.plant_event_recorder import MAX_RECORDING_SECONDS, PlantEventRecorder
from app.domain.services.task_service import TaskService


class _Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


class _Index(IPlantEventRepository):
    """An index that uses up the whole deadline, or answers."""

    def __init__(self, clock: _Clock) -> None:
        self.clock = clock
        self.error: Exception | None = TimeoutError("too slow")
        self.written = 0
        self.asked = 0

    def load_sources(self, keys, *, until: float) -> dict[tuple[str, str], dict[str, Any]]:
        return {}

    def apply(self, plan: EventPlan, *, now, until: float, is_shown) -> list[tuple[str, Exception]]:
        self.asked += 1
        if self.error is not None:
            self.clock.now = until
            raise self.error
        self.written += len(plan.drafts)
        return []

    def list_timeline(self, plant_key, criteria, *, tenant_key, limit, after):  # noqa: ANN001, ANN201
        raise AssertionError("the recorder reads no timeline")


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    clock = _Clock()
    monkeypatch.setattr(plant_event_recorder, "monotonic", clock)
    return clock


@pytest.fixture
def index(clock, monkeypatch) -> _Index:
    # The recorder writes; what else the index can do later is no concern of these tests.
    monkeypatch.setattr(_Index, "__abstractmethods__", frozenset())
    return _Index(clock)


@pytest.fixture
def failures() -> list[int]:
    return []


@pytest.fixture
def recorder(index, failures) -> PlantEventRecorder:
    return PlantEventRecorder(
        index, PlantEventEngine(), on_failure=lambda: failures.append(1), is_shown=lambda row: True
    )


def _feeding(key: str) -> SourceChange:
    document = {"_key": key, "tenant_key": "t", "plant_key": "p", "timestamp": "2026-05-04T09:30:00+00:00"}
    return SourceChange("feeding_events", key, SourceAction.CREATED, document)


@pytest.mark.parametrize("error", [TimeoutError("too slow"), ConnectionAbortedError("no host")])
def test_two_hundred_writes_wait_for_one_deadline_and_recording_resumes(
    clock, index, recorder, failures, error: Exception
) -> None:
    index.error = error
    started = clock.now
    with capture_logs() as logs:
        for number in range(200):
            recorder.record([_feeding(str(number))])
        assert clock.now - started <= MAX_RECORDING_SECONDS
        assert index.asked == 1
        assert len(failures) == 200, "each action left out is counted"

        index.error = None
        clock.now += plant_event_recorder.PAUSE_SECONDS
        recorder.record([_feeding("later")])
    assert index.written == 1
    names = [line["event"] for line in logs]
    assert names == ["plant_event_recording_failed", "plant_event_recording_paused", "plant_event_recording_resumed"]
    assert logs[-1]["left_out"] == 199


def test_an_index_that_is_still_slow_pauses_again(clock, index, recorder) -> None:
    for _ in range(3):
        for number in range(10):
            recorder.record([_feeding(str(number))])
        clock.now += plant_event_recorder.PAUSE_SECONDS
    assert index.asked == 3


def test_any_other_failure_pauses_nothing(index, recorder, failures) -> None:
    index.error = ValueError("a statement the server refuses")
    for number in range(3):
        recorder.record([_feeding(str(number))])
    assert (index.asked, len(failures)) == (3, 3)


def test_threads_count_what_they_leave_out_together(clock, index, recorder, failures) -> None:
    recorder.record([_feeding("first")])
    barrier = Barrier(8)

    def work() -> None:
        barrier.wait()
        for number in range(50):
            recorder.record([_feeding(str(number))])

    threads = [Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    index.error = None
    clock.now += plant_event_recorder.PAUSE_SECONDS
    with capture_logs() as logs:
        recorder.record([_feeding("later")])
    assert [line["left_out"] for line in logs if "left_out" in line] == [400]
    assert index.asked == 2


class TestOneActionIsOneRecording:
    """An action over many tasks or plants hands its writes over together."""

    @pytest.fixture
    def heard(self) -> tuple[Callable[..., Any], list[int]]:
        class _Handle:
            pass

        handle, calls = _Handle(), []
        bind_source_listener(handle, lambda changes: calls.append(len(changes)))

        def write(*args: Any, **kwargs: Any) -> MagicMock:
            publish(handle, [_feeding(str(len(args)) + str(id(args)))])
            return MagicMock(key="k")

        write.handle = handle  # type: ignore[attr-defined]  # keeps the weakly referenced handle alive
        return write, calls

    def test_reopening_tasks(self, heard) -> None:
        write, calls = heard
        service = MagicMock(reopen_task=write)
        done, _ = TaskService.batch_reopen(service, ["1", "2", "3"], tenant_key="t")
        assert (done, calls) == (["1", "2", "3"], [3])

    def test_changing_the_status_of_tasks(self, heard) -> None:
        write, calls = heard
        service = MagicMock(skip_task=write)
        done, _ = TaskService.batch_status_change(service, ["1", "2", "3"], "skip", tenant_key="t")
        assert (done, calls) == (["1", "2", "3"], [3])

    def test_the_plants_of_the_onboarding(self, heard, monkeypatch) -> None:
        write, calls = heard

        def create(plant: PlantInstance, **kwargs: Any) -> MagicMock:
            return write(plant)

        monkeypatch.setattr(
            "app.common.dependencies.get_plant_instance_service", lambda: MagicMock(create_plant=create)
        )
        created, skipped = OnboardingService._create_plants(MagicMock(), [], ["a", "b", "c"], None, "t")
        assert (len(created), skipped, calls) == (3, [], [3])
