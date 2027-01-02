"""The linked accounts and the registrations they were made with (REQ-055 §22.4, §22.5; F-46)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from itertools import islice
from typing import Any, cast

from arango.collection import StandardCollection
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.datetimes import now_utc
from app.common.enums import (
    IdentityStatus,
    SocialAuditAction,
    SocialConnectionReason,
    SocialConnectionScope,
    SocialConnectionStatus,
)
from app.common.exceptions import (
    ConnectionExistsError,
    ConnectionMissingError,
    DuplicateError,
    NotFoundError,
    WriteConflictError,
)
from app.common.stored_documents import owned_or_conflict
from app.common.types import PlantInstanceKey, SocialConnectionKey, SocialProviderAppKey, TenantKey, UserKey
from app.data_access.arango import collections as col
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.social_connection_lifecycle import (
    CONNECTION_WRITE,
    connection_document,
    end_connection,
    end_connections,
    readable_connection,
    store_connection_change,
    write_connection_audit,
)
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.interfaces.social_connection_repository import ISocialConnectionRepository
from app.domain.models.social_connection import (
    ENDED,
    ConnectionHolder,
    SocialConnection,
    SocialConnectionChange,
    SocialProviderApp,
    StoredSecret,
)

_ENTITY = "SocialConnection"

_LIST = """
FOR c IN @@connections
  FILTER c.tenant_key == @tenant_key
  SORT DATE_TIMESTAMP(c.created_at) DESC, c._key
  RETURN c
"""

_NOTE_REMOTE = """
FOR c IN @@connections
  FILTER c._key == @key AND c.tenant_key == @tenant_key AND c.status == @revoked AND c.status_reason == @failed
  UPDATE c WITH {status_reason: null} IN @@connections OPTIONS {keepNull: false}
"""

_LATEST_APP = """
FOR a IN @@apps
  FILTER a.provider_key == @provider AND a.instance_domain == @domain
  SORT a.app_version DESC
  LIMIT 1
  RETURN a
"""

_DROP_OF_THE_GONE = """
FOR c IN @@connections
  FILTER DOCUMENT(@@tenants, c.tenant_key) == null OR DOCUMENT(@@users, c.created_by) == null
  REMOVE c IN @@connections
  RETURN 1
"""

_PROFILES_THAT_ARE_GONE = """
FOR c IN @@connections
  FILTER c.identity_key != null
  LET profile = DOCUMENT(@@identities, c.identity_key)
  FILTER profile == null OR profile.status == @deleted
  RETURN c.identity_key
"""

_PURGE = """
FOR c IN @@connections
  FILTER c.status IN @ended AND DATE_TIMESTAMP(c.revoked_at) < DATE_TIMESTAMP(@before)
  REMOVE c IN @@connections
  RETURN 1
"""

_DROP_APPS = """
LET needed = (FOR c IN @@connections RETURN DISTINCT c.provider_app_key)
FOR a IN @@apps
  FILTER a._key NOT IN needed AND DATE_TIMESTAMP(a.created_at) < DATE_TIMESTAMP(@before)
  REMOVE a IN @@apps
  RETURN 1
"""

#: Where a secret of a linked account is stored.
_SECRET_FIELDS = {
    col.SOCIAL_PROVIDER_APPS: "client_secret_encrypted",
    col.SOCIAL_CONNECTIONS: "access_token_encrypted",
}

_SECRETS = """
FOR d IN @@rows
  FILTER d[@field] != null
  RETURN {key: d._key, ciphertext: d[@field]}
"""

_REPLACE_SECRET = """
FOR d IN @@rows
  FILTER d._key == @key AND d[@field] == @old
  UPDATE d WITH {[@field]: @new} IN @@rows
  RETURN 1
"""


class ArangoSocialConnectionRepository(ISocialConnectionRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def get(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> SocialConnection | None:
        found = self._stored(self._db, connection_key)
        return _own(found) if found and found.get("tenant_key") == tenant_key else None

    def get_of_plant(
        self, connection_key: SocialConnectionKey, *, plant_key: PlantInstanceKey, tenant_key: TenantKey
    ) -> SocialConnection | None:
        connection = self.get(connection_key, tenant_key=tenant_key)
        if connection is None or connection.identity_key is None:
            return None
        profile = self._document(self._db, col.PLANT_IDENTITIES, connection.identity_key)
        return connection if profile is not None and profile.get("plant_instance_key") == plant_key else None

    def garden_of(self, connection_key: SocialConnectionKey) -> TenantKey | None:
        found = self._stored(self._db, connection_key)
        if found is None or _is_of_plant(found):
            return None
        return cast("TenantKey | None", found.get("tenant_key"))

    def list_window(self, *, tenant_key: TenantKey, offset: int, limit: int) -> list[SocialConnection]:
        bind_vars: dict[str, Any] = {
            "@connections": col.SOCIAL_CONNECTIONS,
            "tenant_key": tenant_key,
        }
        rows = cast(Cursor, self._db.aql.execute(_LIST, bind_vars=bind_vars))
        # Counted here and not by the query: a page that is short for one that cannot be read would look like the last.
        found = (connection for row in rows if (connection := readable_connection(row)) is not None)
        return list(islice(found, offset, offset + limit))

    def create(self, connection: SocialConnection) -> SocialConnection:
        now = now_utc()
        stamped = connection.model_copy(update={"created_at": now, "updated_at": now})
        with self._alone(read=(col.PLANT_IDENTITIES,)) as txn:
            if connection.identity_key is not None:
                profile = self._document(txn, col.PLANT_IDENTITIES, connection.identity_key)
                if (
                    profile is None
                    or profile.get("tenant_key") != connection.tenant_key
                    or profile.get("status") == IdentityStatus.DELETED
                ):
                    raise NotFoundError("PlantIdentity", connection.identity_key)
            if self._document(txn, col.SOCIAL_PROVIDER_APPS, connection.provider_app_key) is None:
                raise NotFoundError("SocialProviderApp", connection.provider_app_key)
            try:
                stored = txn.collection(col.SOCIAL_CONNECTIONS).insert(connection_document(stamped), return_new=True)
            except DuplicateError, WriteConflictError:
                raise ConnectionExistsError from None
            created = SocialConnection.model_validate(stored["new"])
            write_connection_audit(
                txn,
                SocialAuditAction.CONNECTION_CREATED,
                connection_key=created.key or "",
                tenant_key=created.tenant_key,
                scope=created.scope,
                now=now,
                actor_key=created.created_by,
            )
        return created

    def change(
        self,
        connection_key: SocialConnectionKey,
        change: Callable[[SocialConnection], SocialConnectionChange],
        *,
        tenant_key: TenantKey,
        actor_key: UserKey,
    ) -> tuple[SocialConnection, SocialConnection]:
        with self._alone() as txn:
            found = self._stored(txn, connection_key)
            if found is None or found.get("tenant_key") != tenant_key:
                raise ConnectionMissingError
            before = _own(found)
            done = change(before)
            store_connection_change(txn, done, now=now_utc(), actor_key=actor_key)
        return before, done.connection

    def holder_of(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> ConnectionHolder | None:
        found = self._stored(self._db, connection_key)
        if found is None or found.get("tenant_key") != tenant_key:
            return None
        provider_key = found.get("provider_key")
        return ConnectionHolder(
            provider_key=provider_key if isinstance(provider_key, str) else None,
            is_of_plant=_is_of_plant(found),
            created_by=found.get("created_by"),
        )

    def end_one(
        self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey, actor_key: UserKey, now: datetime
    ) -> SocialConnection | None:
        with self._alone() as txn:
            found = self._stored(txn, connection_key)
            if found is None or found.get("tenant_key") != tenant_key:
                raise ConnectionMissingError
            return end_connection(txn, found, now=now, actor_key=actor_key)

    def note_remote_revoke(self, connection_key: SocialConnectionKey, *, tenant_key: TenantKey) -> None:
        bind_vars: dict[str, Any] = {
            "@connections": col.SOCIAL_CONNECTIONS,
            "key": connection_key,
            "tenant_key": tenant_key,
            "revoked": SocialConnectionStatus.REVOKED.value,
            "failed": SocialConnectionReason.REMOTE_REVOKE_FAILED.value,
        }
        with self._alone() as txn:
            txn.aql.execute(_NOTE_REMOTE, bind_vars=bind_vars)

    def end_all_of_user(self, user_key: UserKey, *, now: datetime) -> list[SocialConnection]:
        with self._alone() as txn:
            return end_connections(txn, "created_by", user_key, now=now)[0]

    def end_all_of_tenant(self, *, tenant_key: TenantKey, now: datetime) -> list[SocialConnection]:
        with self._alone() as txn:
            return end_connections(txn, "tenant_key", tenant_key, now=now)[0]

    def get_app(self, app_key: SocialProviderAppKey) -> SocialProviderApp | None:
        found = self._document(self._db, col.SOCIAL_PROVIDER_APPS, app_key)
        return SocialProviderApp.model_validate(found) if found else None

    def latest_app(self, provider_key: str, instance_domain: str) -> SocialProviderApp | None:
        bind_vars: dict[str, Any] = {
            "@apps": col.SOCIAL_PROVIDER_APPS,
            "provider": provider_key,
            "domain": instance_domain,
        }
        found = next(iter(cast(Cursor, self._db.aql.execute(_LATEST_APP, bind_vars=bind_vars))), None)
        return SocialProviderApp.model_validate(found) if found else None

    def add_app(self, app: SocialProviderApp) -> None:
        with stream_transaction(self._db, write=(col.SOCIAL_PROVIDER_APPS,), entity="SocialProviderApp") as txn:
            document = app.model_dump(mode="json", exclude={"key"})
            txn.collection(col.SOCIAL_PROVIDER_APPS).insert({**document, "_key": app.key})

    # ── Nightly ───────────────────────────────────────────────────────

    def settle_leftovers(self, *, now: datetime) -> int:
        rows: dict[str, Any] = {"@connections": col.SOCIAL_CONNECTIONS}
        gone = {**rows, "@tenants": col.TENANTS, "@users": col.USERS}
        with self._alone(read=(col.TENANTS, col.USERS)) as txn:
            settled = len(list(txn.aql.execute(_DROP_OF_THE_GONE, bind_vars=gone)))
        profiles = {**rows, "@identities": col.PLANT_IDENTITIES, "deleted": IdentityStatus.DELETED.value}
        for key in list(cast(Cursor, self._db.aql.execute(_PROFILES_THAT_ARE_GONE, bind_vars=profiles))):
            with self._alone() as txn:
                settled += end_connections(txn, "identity_key", key, now=now)[1]
        return settled

    def purge_ended(self, *, before: datetime) -> int:
        bind_vars: dict[str, Any] = {
            "@connections": col.SOCIAL_CONNECTIONS,
            "ended": [status.value for status in ENDED],
            "before": before.isoformat(),
        }
        with self._alone() as txn:
            return len(list(txn.aql.execute(_PURGE, bind_vars=bind_vars)))

    def drop_unused_apps(self, *, before: datetime) -> int:
        bind_vars: dict[str, Any] = {
            "@apps": col.SOCIAL_PROVIDER_APPS,
            "@connections": col.SOCIAL_CONNECTIONS,
            "before": before.isoformat(),
        }
        # Alone: no connection is made with a registration while it is being dropped.
        with self._alone() as txn:
            return len(list(txn.aql.execute(_DROP_APPS, bind_vars=bind_vars)))

    def secrets(self) -> list[StoredSecret]:
        return [
            StoredSecret(collection, row["key"], str(row["ciphertext"]))
            for collection, field in _SECRET_FIELDS.items()
            for row in cast(Cursor, self._db.aql.execute(_SECRETS, bind_vars={"@rows": collection, "field": field}))
        ]

    def replace_secret(self, secret: StoredSecret, ciphertext: str) -> bool:
        bind_vars: dict[str, Any] = {
            "@rows": secret.collection,
            "key": secret.key,
            "field": _SECRET_FIELDS[secret.collection],
            "old": secret.ciphertext,
            "new": ciphertext,
        }
        with self._alone() as txn:
            return bool(list(txn.aql.execute(_REPLACE_SECRET, bind_vars=bind_vars)))

    # ── Helpers ───────────────────────────────────────────────────────

    @contextmanager
    def _alone(self, *, read: Sequence[str] = ()) -> Iterator[StreamTransaction]:
        """Exclusive: who links, disconnects, pauses or renews takes turns, and each sees what the one before did."""
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(
                self._db,
                write=(*CONNECTION_WRITE, col.SOCIAL_PROVIDER_APPS),
                read=read,
                exclusive=(col.SOCIAL_CONNECTIONS,),
                entity=_ENTITY,
            ) as txn,
        ):
            yield txn

    @classmethod
    def _stored(cls, db: StandardDatabase | StreamTransaction, key: str) -> dict[str, Any] | None:
        return cls._document(db, col.SOCIAL_CONNECTIONS, key)

    @staticmethod
    def _document(db: StandardDatabase | StreamTransaction, collection: str, key: str) -> dict[str, Any] | None:
        return get_document(cast(StandardCollection, db.collection(collection)), key)


def _is_of_plant(stored: dict[str, Any]) -> bool:
    return stored.get("scope") == SocialConnectionScope.IDENTITY


def _own(stored: dict[str, Any]) -> SocialConnection:
    """The garden was compared already: a connection that cannot be read is its own, and the answer names the field."""
    read = owned_or_conflict(
        lambda: SocialConnection.model_validate(stored), lambda: True, entity=_ENTITY, key=stored["_key"]
    )
    return cast(SocialConnection, read)
