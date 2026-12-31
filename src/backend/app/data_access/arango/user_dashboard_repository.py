"""REQ-045 v2.0 — ArangoDB repository for the personal dashboards (``dashboards``)."""

from collections.abc import Callable
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, DocumentInsertError, TransactionInitError

from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.transactions import StreamTransaction, TransactionCollection, stream_transaction
from app.domain.interfaces.user_dashboard_repository import IUserDashboardRepository
from app.domain.models.user_dashboard import UserDashboard
from app.domain.models.user_preference import DashboardLayout

_WRITE_CONFLICT = 1200
_LOCK_TIMEOUT = 18


class ArangoUserDashboardRepository(BaseArangoRepository[UserDashboard], IUserDashboardRepository):
    _model_cls = UserDashboard
    is_tenant_scoped = True
    #: Tries of one statement against a concurrent write of the same document before it is a 409.
    _WRITE_ATTEMPTS = 3

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.DASHBOARDS)

    def list_for_user(self, user_key: str, *, tenant_key: str) -> list[UserDashboard]:
        return self._list(self._db, user_key, tenant_key)

    def _list(self, db: StandardDatabase | StreamTransaction, user_key: str, tenant_key: str) -> list[UserDashboard]:
        self._require_tenant_key(tenant_key, "user_dashboard_list")
        cursor = db.aql.execute(
            """
            FOR d IN @@collection
              FILTER d.tenant_key == @tenant_key AND d.user_key == @user_key
              SORT d.order, d._key
              RETURN d
            """,
            bind_vars={"@collection": self._collection_name, "tenant_key": tenant_key, "user_key": user_key},
        )
        return [self.wrap_document(doc) for doc in cast("Cursor", cursor)]

    def insert_with_key(self, dashboard: UserDashboard) -> UserDashboard:
        self._require_tenant_key(dashboard.tenant_key, "user_dashboard_insert")
        data = {**self._insert_payload(dashboard), "_key": dashboard.key}
        try:
            result = cast("dict[str, Any]", self.collection.insert(data, return_new=True))
        except DocumentInsertError as exc:
            mapped = self._mapped_insert_error(exc, self._collection_name, data)
            if mapped is not None:
                raise mapped from exc
            raise
        return cast("UserDashboard", self.wrap_document(result["new"]))

    def update_view_layout(
        self,
        key: str,
        view_id: str,
        *,
        layout: DashboardLayout | None,
        base_revision: int,
        user_key: str,
        tenant_key: str,
    ) -> UserDashboard | None:
        self._require_tenant_key(tenant_key, "user_dashboard_view_write")
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "key": key,
            "view_id": view_id,
            "layout": layout.model_dump(mode="json") if layout is not None else None,
            "base_revision": base_revision,
            "user_key": user_key,
            "tenant_key": tenant_key,
            "now": self._now(),
        }
        # The statement compares the revision in the document it writes. A write that commits in between makes it
        # fail with 1200; the retry then compares against the new state.
        for _attempt in range(self._WRITE_ATTEMPTS):
            try:
                cursor = self._db.aql.execute(
                    """
                    FOR d IN @@collection
                      FILTER d._key == @key AND d.tenant_key == @tenant_key AND d.user_key == @user_key
                      FILTER LENGTH(
                        FOR v IN d.views FILTER v.view_id == @view_id AND v.revision == @base_revision RETURN 1
                      ) == 1
                      LET views = (
                        FOR v IN d.views
                          RETURN v.view_id == @view_id
                            ? MERGE(v, { layout: @layout, revision: v.revision + 1 })
                            : v
                      )
                      UPDATE d WITH { views: views, updated_at: @now } IN @@collection
                        OPTIONS { mergeObjects: false }
                      RETURN NEW
                    """,
                    bind_vars=bind_vars,
                )
            except AQLQueryExecuteError as exc:
                if exc.error_code != _WRITE_CONFLICT:
                    raise
                continue
            docs = list(cast("Cursor", cursor))
            return self.wrap_document(docs[0]) if docs else None
        raise WriteConflictError(self._collection_name)

    def change_dashboards(
        self, user_key: str, change: Callable[[list[UserDashboard]], list[UserDashboard]], *, tenant_key: str
    ) -> list[UserDashboard]:
        name = self._collection_name
        try:
            with stream_transaction(self._db, write=[name], exclusive=[name]) as txn:
                stored = self._list(txn, user_key, tenant_key)
                wanted = change([dashboard.model_copy(deep=True) for dashboard in stored])
                self._write_difference(txn.collection(name), stored, wanted)
                return self._list(txn, user_key, tenant_key)
        except TransactionInitError as exc:
            if exc.error_code == _LOCK_TIMEOUT:
                raise WriteConflictError(name) from exc
            raise

    def _write_difference(
        self, collection: TransactionCollection, stored: list[UserDashboard], wanted: list[UserDashboard]
    ) -> None:
        before = {dashboard.key: dashboard for dashboard in stored}
        for gone in before.keys() - {dashboard.key for dashboard in wanted}:
            collection.delete(cast("str", gone))
        for dashboard in wanted:
            old = before.get(dashboard.key)
            if old is None:
                collection.insert({**self._insert_payload(dashboard), "_key": dashboard.key})
            elif old != dashboard:
                values = dashboard.model_dump(mode="json", include={"name", "order", "is_default", "views"})
                collection.update(
                    {"_key": dashboard.key, **values, "updated_at": self._now()}, merge=False, keep_none=True
                )

    def delete_by_user(self, user_key: str, *, tenant_key: str) -> int:
        if not user_key or not tenant_key:
            return 0
        cursor = self._db.aql.execute(
            """
            FOR d IN @@collection
              FILTER d.tenant_key == @tenant_key AND d.user_key == @user_key
              REMOVE d IN @@collection
              RETURN 1
            """,
            bind_vars={"@collection": self._collection_name, "tenant_key": tenant_key, "user_key": user_key},
        )
        return len(list(cast("Cursor", cursor)))
