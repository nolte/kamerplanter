"""F-30 acceptance-9 — the morning send claims in ``system_settings``.

One document per kind (``morning_claim_<kind>``) holding the newest claimed UTC day (``day``) and
the newest one whose send ran to the end (``finished_day``), next to the weather fetch status
and never inside the ``default`` settings singleton (the admin PUT rewrites that one whole). A fixed number of
documents, so nothing accumulates. ArangoDB and not Valkey: the dispatch needs ArangoDB anyway, and a claim store that
can be down on its own would allow a second dispatch.
"""

from datetime import UTC, date, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError

from app.data_access.arango import collections as col
from app.domain.interfaces.morning_claims import IMorningClaimRepository, MorningSend

#: ArangoDB: write-write conflict / unique constraint - a concurrent claim of the same document got there first.
_LOST_RACE = frozenset({1200, 1210})

_CLAIM_QUERY = """
UPSERT { _key: @key }
INSERT { _key: @key, day: @day, updated_at: @now }
UPDATE (OLD.day == null OR OLD.day < @day ? { day: @day, updated_at: @now } : {})
IN @@collection
RETURN OLD == null OR OLD.day == null OR OLD.day < @day
"""

_RELEASE_QUERY = """
FOR doc IN @@collection
  FILTER doc._key == @key AND doc.day == @day
  UPDATE doc WITH { day: null, updated_at: @now } IN @@collection OPTIONS { keepNull: true }
"""

_FINISH_QUERY = """
FOR doc IN @@collection
  FILTER doc._key == @key AND doc.day == @day
  UPDATE doc WITH { finished_day: @day, updated_at: @now } IN @@collection
"""

_IS_FINISHED_QUERY = """
FOR doc IN @@collection
  FILTER doc._key == @key
  RETURN doc.finished_day == @day
"""


class ArangoMorningClaimRepository(IMorningClaimRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def claim(self, kind: MorningSend, day: date) -> bool:
        try:
            cursor = cast(Cursor, self._db.aql.execute(_CLAIM_QUERY, bind_vars=self._binds(kind, day)))
        except AQLQueryExecuteError as exc:
            if exc.error_code in _LOST_RACE:
                return False
            raise
        return bool(next(iter(cursor), False))

    def release(self, kind: MorningSend, day: date) -> None:
        self._db.aql.execute(_RELEASE_QUERY, bind_vars=self._binds(kind, day))

    def finish(self, kind: MorningSend, day: date) -> None:
        self._db.aql.execute(_FINISH_QUERY, bind_vars=self._binds(kind, day))

    def is_finished(self, kind: MorningSend, day: date) -> bool:
        binds = {name: value for name, value in self._binds(kind, day).items() if name != "now"}
        cursor = cast(Cursor, self._db.aql.execute(_IS_FINISHED_QUERY, bind_vars=binds))
        return bool(next(iter(cursor), False))

    @staticmethod
    def _binds(kind: MorningSend, day: date) -> dict[str, Any]:
        return {
            "@collection": col.SYSTEM_SETTINGS,
            "key": f"morning_claim_{kind}",
            "day": day.isoformat(),
            "now": datetime.now(UTC).isoformat(),
        }
