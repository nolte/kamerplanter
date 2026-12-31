"""A broker that accepts a connection and never answers must not hold up who queues a task (F-26 review, M3)."""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator

import pytest
from celery import Celery

from app.tasks.routing import celery_queue_config

pytestmark = pytest.mark.allow_db_connection("the broker is a socket of this test that never answers")


@pytest.fixture
def silent_broker() -> Iterator[str]:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(50)  # the kernel completes the handshake; nobody ever reads
        yield f"redis://127.0.0.1:{server.getsockname()[1]}/0"


@pytest.mark.parametrize(
    "options",
    [
        {"retry": False},  # migration v0122
        {"retry": True, "retry_policy": {"max_retries": 1, "interval_start": 0, "interval_max": 1}},  # the API
    ],
)
def test_queueing_gives_up(silent_broker: str, options: dict) -> None:
    app = Celery("bounded", broker=silent_broker)
    app.conf.update(**celery_queue_config())
    raised: list[Exception] = []

    def send() -> None:
        try:
            app.send_task("plant_events.reconcile", **options)
        except Exception as exc:  # noqa: BLE001 - which one is the transport's business
            raised.append(exc)

    sender = threading.Thread(target=send, daemon=True)
    sender.start()
    sender.join(20)
    assert not sender.is_alive(), "still waiting for the broker after 20 s"
    assert raised, "the message was neither sent nor refused"
