"""REQ-003 §3a — ArangoDB repository for a garden's own phase targets (``garden_phase_targets``, #3460)."""

from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, DocumentRevisionError, DocumentUpdateError

from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.interfaces.garden_phase_target_repository import IGardenPhaseTargetRepository
from app.domain.models.garden_phase_targets import (
    TARGET_FIELDS,
    GardenPhaseTargets,
    unreadable_targets,
    vpd_statement_replaced,
)

logger = structlog.get_logger()

_WRITE_CONFLICT = 1200
_UNIQUE_CONSTRAINT = 1210
_NOT_FOUND = 1202
_WRITABLE = frozenset({*TARGET_FIELDS, "no_vpd_target"})


class ArangoGardenPhaseTargetRepository(BaseArangoRepository[GardenPhaseTargets], IGardenPhaseTargetRepository):
    _model_cls = GardenPhaseTargets
    is_tenant_scoped = True
    #: Tries of one statement against a concurrent write of the same record before it is a 409.
    _WRITE_ATTEMPTS = 3

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.GARDEN_PHASE_TARGETS)

    def get_for_phase(self, species_key: str, phase_name: str, *, tenant_key: str) -> GardenPhaseTargets | None:
        doc = self._row_of_phase(species_key, phase_name, tenant_key)
        return self.wrap_document(doc) if doc else None

    def get_readable_for_phase(
        self, species_key: str, phase_name: str, *, tenant_key: str
    ) -> tuple[GardenPhaseTargets | None, frozenset[str]]:
        doc = self._row_of_phase(species_key, phase_name, tenant_key)
        return (self._readable(doc), unreadable_targets(doc)) if doc else (None, frozenset())

    def _readable(self, doc: dict[str, Any]) -> GardenPhaseTargets:
        broken = unreadable_targets(doc)
        if broken:
            logger.warning("garden_phase_targets.unreadable", key=doc["_key"], fields=sorted(broken))
        return cast(
            "GardenPhaseTargets", self.wrap_document({name: value for name, value in doc.items() if name not in broken})
        )

    def _row_of_phase(self, species_key: str, phase_name: str, tenant_key: str) -> dict[str, Any] | None:
        self._require_tenant_key(tenant_key, "garden_phase_targets_get")
        cursor = self._db.aql.execute(
            """
            FOR t IN @@collection
              FILTER t.tenant_key == @tenant_key AND t.species_key == @species_key AND t.phase_name == @phase_name
              LIMIT 1
              RETURN t
            """,
            bind_vars={
                "@collection": self._collection_name,
                "tenant_key": tenant_key,
                "species_key": species_key,
                "phase_name": phase_name,
            },
        )
        return cast("dict[str, Any] | None", next(iter(cast("Cursor", cursor)), None))

    def list_for_species(self, species_key: str, *, tenant_key: str) -> list[GardenPhaseTargets]:
        self._require_tenant_key(tenant_key, "garden_phase_targets_list")
        cursor = self._db.aql.execute(
            """
            FOR t IN @@collection
              FILTER t.tenant_key == @tenant_key AND t.species_key == @species_key
              SORT t.phase_name
              RETURN t
            """,
            bind_vars={"@collection": self._collection_name, "tenant_key": tenant_key, "species_key": species_key},
        )
        return [self._readable(doc) for doc in cast("Cursor", cursor)]

    def change(
        self, species_key: str, phase_name: str, changes: dict[str, Any], *, tenant_key: str
    ) -> GardenPhaseTargets | None:
        self._require_tenant_key(tenant_key, "garden_phase_targets_change")
        written: dict[str, Any] = vpd_statement_replaced(changes)
        if unknown := written.keys() - _WRITABLE:
            raise ValueError(f"Not a target of a phase: {sorted(unknown)}")
        doc = self._write_valid(species_key, phase_name, written, tenant_key)
        stored = cast("GardenPhaseTargets", self.wrap_document(doc))
        if not stored.is_empty:
            return stored
        self._remove_if_empty(str(doc["_key"]))
        return None

    def _write_valid(
        self, species_key: str, phase_name: str, written: dict[str, Any], tenant_key: str
    ) -> dict[str, Any]:
        """Write, then reset what else in the row is not valid, unless another member changed the row in between."""
        for _attempt in range(self._WRITE_ATTEMPTS):
            doc = self._write(species_key, phase_name, written, tenant_key)
            broken = unreadable_targets(doc)
            if not broken:
                return doc
            reset = {"_key": doc["_key"], "_rev": doc["_rev"], **{name: None for name in broken}}
            try:
                result = self._db.collection(self._collection_name).update(
                    reset, return_new=True, keep_none=False, check_rev=True
                )
            except DocumentRevisionError:
                continue
            except DocumentUpdateError as exc:
                if exc.error_code not in (_WRITE_CONFLICT, _NOT_FOUND):
                    raise
                continue
            logger.info("garden_phase_targets.unreadable_reset", key=doc["_key"], fields=sorted(broken))
            return cast("dict[str, Any]", cast("dict[str, Any]", result)["new"])
        raise WriteConflictError(self._collection_name)

    def _write(self, species_key: str, phase_name: str, written: dict[str, Any], tenant_key: str) -> dict[str, Any]:
        for _attempt in range(self._WRITE_ATTEMPTS):
            try:
                cursor = self._db.aql.execute(
                    """
                    UPSERT { tenant_key: @tenant_key, species_key: @species_key, phase_name: @phase_name }
                    INSERT MERGE(@values, {
                      tenant_key: @tenant_key, species_key: @species_key, phase_name: @phase_name,
                      created_at: @now, updated_at: @now
                    })
                    UPDATE MERGE(@written, { updated_at: @now })
                    IN @@collection
                    OPTIONS { keepNull: false }
                    RETURN NEW
                    """,
                    bind_vars={
                        "@collection": self._collection_name,
                        "tenant_key": tenant_key,
                        "species_key": species_key,
                        "phase_name": phase_name,
                        "values": {name: value for name, value in written.items() if value is not None},
                        "written": written,
                        "now": self._now(),
                    },
                )
                return cast("dict[str, Any]", next(iter(cast("Cursor", cursor))))
            except AQLQueryExecuteError as exc:
                # Two first writes of one phase race for the unique index; the loser updates on the next try.
                if exc.error_code not in (_WRITE_CONFLICT, _UNIQUE_CONSTRAINT):
                    raise
        raise WriteConflictError(self._collection_name)

    def _remove_if_empty(self, key: str) -> None:
        """Remove the record unless another member set a value since; a conflicting write means one did."""
        try:
            self._db.aql.execute(
                """
                FOR t IN @@collection
                  FILTER t._key == @key AND t.no_vpd_target != true
                  FILTER @fields ALL IN (FOR name IN @fields FILTER t[name] == null RETURN name)
                  REMOVE t IN @@collection
                """,
                bind_vars={"@collection": self._collection_name, "key": key, "fields": list(TARGET_FIELDS)},
            )
        except AQLQueryExecuteError as exc:
            if exc.error_code != _WRITE_CONFLICT:
                raise

    def delete_for_species(self, species_key: str) -> int:
        cursor = self._db.aql.execute(
            """
            FOR t IN @@collection
              FILTER t.species_key == @species_key
              REMOVE t IN @@collection
              RETURN 1
            """,
            bind_vars={"@collection": self._collection_name, "species_key": species_key},
        )
        return len(list(cast("Cursor", cursor)))
