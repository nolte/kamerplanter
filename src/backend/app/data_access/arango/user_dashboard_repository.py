"""REQ-045 v2.0 — ArangoDB repository for the personal dashboards (``dashboards``)."""

from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, DocumentInsertError

from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.interfaces.user_dashboard_repository import IUserDashboardRepository
from app.domain.models.user_dashboard import UserDashboard
from app.domain.models.user_preference import DashboardLayout

_WRITE_CONFLICT = 1200


class ArangoUserDashboardRepository(BaseArangoRepository[UserDashboard], IUserDashboardRepository):
    _model_cls = UserDashboard
    is_tenant_scoped = True
    #: Tries of one statement against a concurrent write of the same document before it is a 409.
    _WRITE_ATTEMPTS = 3

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.DASHBOARDS)

    def list_for_user(self, user_key: str, *, tenant_key: str) -> list[UserDashboard]:
        self._require_tenant_key(tenant_key, "user_dashboard_list")
        cursor = self._db.aql.execute(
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
