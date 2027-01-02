"""How a linked account ends (REQ-055 PS-MAS-024; F-46). Every way there is goes through :func:`end_connections`.

It only destroys the permission here. Telling the service needs the network, and no transaction waits for that.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.common.enums import SocialAuditAction
from app.data_access.arango import collections as col
from app.data_access.arango.transactions import StreamTransaction
from app.domain.engines.social_connection_engine import SocialConnectionEngine
from app.domain.models.social_connection import ENDED, SocialConnection, SocialConnectionChange

#: What a transaction that changes linked accounts declares for writing.
CONNECTION_WRITE: tuple[str, ...] = (col.SOCIAL_CONNECTIONS, col.SOCIAL_AUDIT_EVENTS)


def store_connection_change(
    txn: StreamTransaction, change: SocialConnectionChange, *, now: datetime, actor_key: str | None
) -> None:
    """Write the next state with its audit row. ``replace``: nothing of the old one stays, above all no permission."""
    if change.action is None:
        return
    document = connection_document(change.connection)
    txn.collection(col.SOCIAL_CONNECTIONS).replace({**document, "_key": change.connection.key})
    write_connection_audit(txn, change.connection, change.action, now=now, actor_key=actor_key)


def connection_document(connection: SocialConnection) -> dict[str, Any]:
    # Without what is null: a sparse index leaves a document out only when the field is null or missing.
    return connection.model_dump(mode="json", exclude={"key"}, exclude_none=True)


def write_connection_audit(
    txn: StreamTransaction,
    connection: SocialConnection,
    action: SocialAuditAction,
    *,
    now: datetime,
    actor_key: str | None,
) -> None:
    event = SocialConnectionEngine.audit_event(connection, action, now=now, actor_key=actor_key)
    txn.collection(col.SOCIAL_AUDIT_EVENTS).insert(event.model_dump(mode="json", exclude={"key"}, exclude_none=True))


def end_connections(txn: StreamTransaction, field: str, value: str, *, now: datetime) -> list[SocialConnection]:
    """End every live connection whose ``field`` is ``value``; returns them as they were."""
    query = "FOR c IN @@connections FILTER c[@field] == @value AND c.status NOT IN @ended RETURN c"
    bind_vars: dict[str, Any] = {
        "@connections": col.SOCIAL_CONNECTIONS,
        "field": field,
        "value": value,
        "ended": [status.value for status in ENDED],
    }
    found = [SocialConnection.model_validate(row) for row in txn.aql.execute(query, bind_vars=bind_vars)]
    for connection in found:
        store_connection_change(txn, SocialConnectionEngine.revoked(connection, now=now), now=now, actor_key=None)
    return found
