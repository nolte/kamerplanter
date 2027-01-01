"""Confirming the watering of a run once per ``client_event_id`` (#3493), by the replay rule of REQ-053 WP 9.3.

A day can be watered any number of times, so nothing but the id of the client tells a repeated request from a second
watering. The watering itself carries the id and the digest of its request; a repeat is answered from it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog

from app.common.exceptions import ClientEventMismatchError, TaskAlreadyClosedError
from app.domain.models.client_event import ClientEventStamp, client_event_digest, same_digest
from app.domain.models.watering_event import WateringEvent
from app.domain.models.watering_log import WateringLog
from app.domain.services.client_event_writes import insert_or_read_winner

if TYPE_CHECKING:
    from app.domain.interfaces.client_watering_repository import ClientWatering, IClientWateringRepository
    from app.domain.interfaces.task_completion_repository import TransitionContext

logger = structlog.get_logger(__name__)

type Answer = dict[str, Any]


def confirm_once(
    stored_waterings: IClientWateringRepository | None,
    client_event_id: UUID | None,
    request: dict[str, Any],
    *,
    collection: str,
    tenant_key: str,
    user_key: str,
    store: Callable[[ClientEventStamp | None], Answer],
    answer: Callable[[ClientWatering], Answer],
) -> Answer:
    """Run ``store``; with an id only when it has stored nothing yet, else ``answer`` what it has stored.

    ``request`` is everything the client sent beside the id. The same id with another request, by another member or
    for the other ``collection`` names a different watering.

    Raises:
        ClientEventMismatchError: 409 - the id belongs to another request.
        ClientEventDeletedError: 404 - what the id stored was deleted since.
        WriteConflictError: 409 - another request with the id is still storing; it can be repeated.
    """
    if client_event_id is None:
        return store(None)
    if stored_waterings is None:
        raise ValueError("a client_event_id needs the repository of the stored waterings")
    stamp = ClientEventStamp(
        str(client_event_id),
        client_event_digest({"user": user_key, "collection": collection, "request": request}),
    )

    def first_answer() -> Answer | None:
        found = stored_waterings.find(stamp.client_event_id, tenant_key=tenant_key)
        if found is None:
            return None
        if found.collection != collection or not same_digest(found.digest, stamp.digest):
            raise ClientEventMismatchError()
        logger.info("run_watering.replayed", collection=collection, key=found.key)
        return answer(found)

    replayed = first_answer()
    if replayed is not None:
        return replayed
    try:
        outcome = insert_or_read_winner(lambda: store(stamp), first_answer)
    except TaskAlreadyClosedError:
        # A named task may have been closed by the first request with this id, between the look above and its read.
        replayed = first_answer()
        if replayed is None:
            raise
        return replayed
    written = outcome.written if outcome.written is not None else outcome.replayed
    if written is None:  # pragma: no cover - exactly one of the two is set
        raise AssertionError("unreachable")
    return written


def claim_client_event(context: TransitionContext, stamp: ClientEventStamp | None, *, tenant_key: str) -> None:
    """Take the id for the transaction, before it writes anything."""
    if stamp is not None and context.client_waterings is not None:
        context.client_waterings.claim(stamp.client_event_id, tenant_key=tenant_key)


def stamped[W: (WateringEvent, WateringLog)](watering: W, stamp: ClientEventStamp | None, *, closed_task: bool) -> W:
    """``watering`` with the id, the digest and what its answer says; unchanged without an id."""
    if stamp is None:
        return watering
    return watering.model_copy(
        update={
            "client_event_id": stamp.client_event_id,
            "client_event_digest": stamp.digest,
            "client_event_closed_task": closed_task,
        }
    )
