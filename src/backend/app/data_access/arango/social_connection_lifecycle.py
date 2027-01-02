"""How a linked account ends (REQ-055 PS-MAS-024; F-46). Every way there is goes through :func:`end_connections`.

It only destroys the permission here. Telling the service needs the network, and no transaction waits for that.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.enums import (
    SocialAuditAction,
    SocialConnectionReason,
    SocialConnectionScope,
    SocialConnectionStatus,
)
from app.common.stored_documents import broken_fields
from app.data_access.arango import collections as col
from app.data_access.arango.transactions import StreamTransaction
from app.domain.engines.social_connection_engine import SocialConnectionEngine
from app.domain.models.social_connection import ENDED, SocialConnection, SocialConnectionChange

logger = structlog.get_logger(__name__)

_ENDED = [status.value for status in ENDED]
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
    write_connection_audit(
        txn,
        change.action,
        connection_key=change.connection.key or "",
        tenant_key=change.connection.tenant_key,
        scope=change.connection.scope,
        now=now,
        actor_key=actor_key,
    )


def connection_document(connection: SocialConnection) -> dict[str, Any]:
    # Without what is null: a sparse index leaves a document out only when the field is null or missing.
    return connection.model_dump(mode="json", exclude={"key"}, exclude_none=True)


def write_connection_audit(
    txn: StreamTransaction,
    action: SocialAuditAction,
    *,
    connection_key: str,
    tenant_key: str,
    scope: SocialConnectionScope | None,
    now: datetime,
    actor_key: str | None,
) -> None:
    event = SocialConnectionEngine.audit_event(
        action, connection_key=connection_key, tenant_key=tenant_key, scope=scope, now=now, actor_key=actor_key
    )
    txn.collection(col.SOCIAL_AUDIT_EVENTS).insert(event.model_dump(mode="json", exclude={"key"}, exclude_none=True))


def readable_connection(row: dict[str, Any]) -> SocialConnection | None:
    """``None`` for a document that does not satisfy its model any more; the log says which fields, never a value."""
    try:
        return SocialConnection.model_validate(row)
    except PydanticValidationError as exc:
        logger.warning("social_connection_unreadable", fields=broken_fields(exc))
        return None


def end_connection(
    txn: StreamTransaction, row: dict[str, Any], *, now: datetime, actor_key: str | None
) -> SocialConnection | None:
    """End the connection stored as ``row``, unless it has ended; returns it as it was.

    ``None`` as well for one that cannot be read. Its permission is destroyed all the same, or one broken document
    would keep a person, a plant or a garden from being erased; only the service is not told.
    """
    connection = readable_connection(row)
    if connection is None:
        _end_unreadable(txn, row, now=now, actor_key=actor_key)
        return None
    if connection.is_ended:
        return None
    store_connection_change(txn, SocialConnectionEngine.revoked(connection, now=now), now=now, actor_key=actor_key)
    return connection


def _end_unreadable(txn: StreamTransaction, row: dict[str, Any], *, now: datetime, actor_key: str | None) -> None:
    if row.get("access_token_encrypted") is None and row.get("status") in _ENDED:
        return
    ended: dict[str, Any] = {
        "_key": row["_key"],
        "access_token_encrypted": None,
        "identity_key": None,
        "status": SocialConnectionStatus.REVOKED.value,
        "status_reason": SocialConnectionReason.REMOTE_REVOKE_FAILED.value,
        "revoked_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    if row.get("identity_key") is not None:
        ended["former_identity_key"] = row["identity_key"]
    txn.collection(col.SOCIAL_CONNECTIONS).update(ended, keep_none=False)
    try:
        write_connection_audit(
            txn,
            SocialAuditAction.CONNECTION_REVOKED,
            connection_key=row["_key"],
            tenant_key=row.get("tenant_key", ""),
            scope=next((scope for scope in SocialConnectionScope if scope == row.get("scope")), None),
            now=now,
            actor_key=actor_key,
        )
    except PydanticValidationError as exc:  # no garden whose log could name it
        logger.warning("social_connection_end_not_audited", fields=broken_fields(exc))


def end_connections(
    txn: StreamTransaction, field: str, value: str, *, now: datetime
) -> tuple[list[SocialConnection], int]:
    """End every connection whose ``field`` is ``value``: those that can be read, as they were, and how many in all."""
    query = """
    FOR c IN @@connections
      FILTER c[@field] == @value AND (c.status NOT IN @ended OR c.access_token_encrypted != null)
      RETURN c
    """
    bind_vars: dict[str, Any] = {
        "@connections": col.SOCIAL_CONNECTIONS,
        "field": field,
        "value": value,
        "ended": _ENDED,
    }
    rows = list(txn.aql.execute(query, bind_vars=bind_vars))
    ended = [end_connection(txn, row, now=now, actor_key=None) for row in rows]
    return [connection for connection in ended if connection is not None], len(rows)
