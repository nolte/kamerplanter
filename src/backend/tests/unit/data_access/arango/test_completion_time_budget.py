"""The time budget of the completion transition grows with the answers it stores (F-9).

Measured: a batch of 200 care reminders (``MAX_BATCH_COMPLETION``) needs about 9 s inside the transaction on a local
server and was refused at the default budget of 10 s.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.data_access.arango import task_completion_repository
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.transactions import DEFAULT_TIME_BUDGET_SECONDS
from app.domain.models.task_completion import MAX_BATCH_COMPLETION


class _Opened(Exception):  # noqa: N818
    """The transaction would be open now."""


@pytest.fixture
def budgets(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    asked: list[float] = []

    def opened(_db: object, **kwargs: Any) -> None:
        asked.append(kwargs["time_budget_seconds"])
        raise _Opened

    monkeypatch.setattr(task_completion_repository, "stream_transaction", opened)
    return asked


@pytest.mark.parametrize("answers", [1, MAX_BATCH_COMPLETION])
def test_both_ways_into_the_transition_get_time_for_every_answer(budgets: list[float], answers: int) -> None:
    repo = ArangoTaskCompletionRepository(object())  # type: ignore[arg-type]

    with pytest.raises(_Opened), repo.transition(tenant_key="t", answers=answers):
        pytest.fail("opened")
    with pytest.raises(_Opened):
        repo.complete([SimpleNamespace()] * answers, tenant_key="t")  # type: ignore[list-item]

    expected = DEFAULT_TIME_BUDGET_SECONDS if answers == 1 else 4 * DEFAULT_TIME_BUDGET_SECONDS
    assert budgets == [expected, expected]
