"""The time budget of the completion transition grows with the answers it stores, up to a bound (F-9).

Measured on a local server: a batch of 200 care reminders (``MAX_BATCH_COMPLETION``) needs 14 to 18 s inside the
transaction and was refused at the default budget of 10 s. The proxy ends a request after 60 s.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.common.exceptions import TransactionTimeBudgetExceededError
from app.data_access.arango import task_completion_repository
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.transactions import DEFAULT_TIME_BUDGET_SECONDS
from app.domain.models.task_completion import MAX_ANSWER_SECONDS, MAX_BATCH_COMPLETION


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


@pytest.mark.parametrize("answers", [1, MAX_BATCH_COMPLETION, 5000])
def test_both_ways_into_the_transition_get_time_for_every_answer(budgets: list[float], answers: int) -> None:
    repo = ArangoTaskCompletionRepository(object())  # type: ignore[arg-type]

    with pytest.raises(_Opened), repo.transition(tenant_key="t", answers=answers):
        pytest.fail("opened")
    with pytest.raises(_Opened):
        repo.complete([SimpleNamespace()] * answers, tenant_key="t")  # type: ignore[list-item]

    expected = {1: DEFAULT_TIME_BUDGET_SECONDS, MAX_BATCH_COMPLETION: 4 * DEFAULT_TIME_BUDGET_SECONDS}
    assert budgets == [expected.get(answers, MAX_ANSWER_SECONDS)] * 2


def test_what_the_request_spent_before_counts(budgets: list[float]) -> None:
    repo = ArangoTaskCompletionRepository(object())  # type: ignore[arg-type]

    with pytest.raises(_Opened), repo.transition(tenant_key="t", answers=5000, spent_seconds=12.0):
        pytest.fail("opened")

    with pytest.raises(_Opened):
        repo.complete([SimpleNamespace()] * 5000, tenant_key="t", spent_seconds=12.0)  # type: ignore[list-item]

    assert budgets == [MAX_ANSWER_SECONDS - 12.0] * 2


@pytest.mark.parametrize("spent", [MAX_ANSWER_SECONDS, MAX_ANSWER_SECONDS + 1])
def test_nothing_is_opened_when_preparing_took_all_of_it(budgets: list[float], spent: float) -> None:
    repo = ArangoTaskCompletionRepository(object())  # type: ignore[arg-type]

    with (
        pytest.raises(TransactionTimeBudgetExceededError),
        repo.transition(tenant_key="t", answers=1, spent_seconds=spent),
    ):
        pytest.fail("opened")
    with pytest.raises(TransactionTimeBudgetExceededError):
        repo.complete([SimpleNamespace()], tenant_key="t", spent_seconds=spent)  # type: ignore[list-item]

    assert budgets == []


def test_the_bound_ends_before_the_proxy_gives_up() -> None:
    conf = (Path(__file__).parents[5] / "frontend" / "nginx.conf").read_text()
    api = conf.split("location /api/ {")[1].split("}")[0]

    assert "proxy_read_timeout" not in api, "the default of 60 s was changed: check MAX_ANSWER_SECONDS"
    assert MAX_ANSWER_SECONDS < 60
