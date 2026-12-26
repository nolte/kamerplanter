"""Task-tier fixtures: a task that queues another one records the message instead of asking for a broker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from app.tasks import celery_app


@dataclass(frozen=True)
class SentTask:
    name: str
    kwargs: dict[str, Any]
    options: dict[str, Any]


@pytest.fixture(autouse=True)
def sent_tasks(monkeypatch: pytest.MonkeyPatch) -> list[SentTask]:
    """The messages ``celery_app.send_task`` was given, in order."""
    sent: list[SentTask] = []

    def _record(name: str, args: Any = None, kwargs: dict[str, Any] | None = None, **options: Any) -> None:  # noqa: ARG001
        sent.append(SentTask(name, dict(kwargs or {}), options))

    monkeypatch.setattr(celery_app, "send_task", _record)
    return sent
