"""REQ-055 PS-UX-016 — looks at a public profile are counted beside the answers, a few at a time, in a bounded queue."""

from __future__ import annotations

import threading
from typing import Any

import anyio
import pytest

from app.api.v1.public_plants import router
from app.observability.metrics import REGISTRY


class _Counter:
    """A count that takes until ``turn`` is set."""

    def __init__(self, *, succeeds: bool = True) -> None:
        self.turn = threading.Event()
        self._lock = threading.Lock()
        self._succeeds = succeeds
        self.running = self.most = self.counted = 0

    def count_view(self, identity_key: str, tenant_key: str) -> bool:
        assert (identity_key, tenant_key) == ("id_1", "a")
        with self._lock:
            self.running += 1
            self.most = max(self.most, self.running)
        self.turn.wait(30)
        with self._lock:
            self.running -= 1
            self.counted += 1
        return self._succeeds


def _uncounted() -> float:
    return REGISTRY.get_sample_value("kp_social_views_uncounted_total") or 0


async def _look(counter: _Counter, times: int) -> None:
    service: Any = counter
    async with anyio.create_task_group() as looks:
        for _ in range(times):
            looks.start_soon(router._count_view, service, "id_1", "a")
        await anyio.sleep(0.2)
        counter.turn.set()


@pytest.mark.parametrize("_loop", [1, 2])  # a second event loop in the same process, as in every test client
def test_few_looks_are_counted_at_once_and_none_is_lost(_loop: int) -> None:
    counter, before = _Counter(), _uncounted()
    anyio.run(_look, counter, 20)
    assert (counter.most, counter.counted, _uncounted() - before) == (2, 20, 0)


def test_a_look_that_finds_too_many_waiting_is_dropped_and_said_so() -> None:
    counter, before = _Counter(), _uncounted()
    fitting = router._VIEWS_AT_ONCE + router._MAX_WAITING_VIEWS
    anyio.run(_look, counter, fitting + 7)
    assert (counter.counted, _uncounted() - before) == (fitting, 7)


def test_a_look_that_could_not_be_counted_is_said_so() -> None:
    counter, before = _Counter(succeeds=False), _uncounted()
    anyio.run(_look, counter, 3)
    assert _uncounted() - before == 3
