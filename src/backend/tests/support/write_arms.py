"""Every single write of one operation, seen at the driver: record them, or let the n-th one fail (F-9 acceptance-2).

The arms of a transition are what the database is really asked to write, not a list somebody keeps: a write added
later is one arm more without anybody naming it. Recorded below the repositories, so a write that goes past the
transaction shows up as well.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import patch

from arango.aql import AQL
from arango.collection import StandardCollection
from arango.database import TransactionDatabase

_COLLECTION_WRITES = (
    "insert",
    "update",
    "replace",
    "delete",
    "insert_many",
    "update_many",
    "replace_many",
    "delete_many",
    "update_match",
    "replace_match",
    "delete_match",
    "import_bulk",
    "truncate",
)
_AQL_WRITE = re.compile(r"\b(INSERT|UPDATE|REPLACE|REMOVE|UPSERT)\b")


class ForcedWriteError(RuntimeError):
    """The write the test lets fail."""


@dataclass(frozen=True)
class Write:
    collection: str
    method: str
    #: Whether a transaction had been committed when this was written.
    after_commit: bool


@dataclass
class Recorder:
    writes: list[Write] = field(default_factory=list)
    commits: int = 0

    def before_commit(self) -> list[Write]:
        return [write for write in self.writes if not write.after_commit]

    def after_commit(self) -> list[Write]:
        return [write for write in self.writes if write.after_commit]


def _written_by(query: str, bind_vars: dict[str, Any]) -> str:
    named = [value for name, value in bind_vars.items() if name.startswith("@")]
    found = re.findall(r"\b(?:IN|INTO)\s+([a-z_]+)\s+(?:OPTIONS|RETURN)|\b(?:IN|INTO)\s+([a-z_]+)\s*$", query)
    literal = [first or second for first, second in found]
    return (literal or named or ["?"])[-1]


@contextmanager
def recorded_writes(*, fail_at: int | None = None, fail_commit: bool = False) -> Iterator[Recorder]:
    """Record every write; the one at index ``fail_at`` (or the first commit) raises instead of being made."""
    recorder = Recorder()

    def note(collection: str, method: str) -> None:
        index = len(recorder.writes)
        recorder.writes.append(Write(collection, method, recorder.commits > 0))
        if index == fail_at:
            raise ForcedWriteError(f"{collection}.{method}")

    def collection_write(name: str) -> Any:
        original = getattr(StandardCollection, name)

        def write(self: StandardCollection, *args: Any, **kwargs: Any) -> Any:
            note(self.name, name)
            return original(self, *args, **kwargs)

        return write

    execute, commit = AQL.execute, TransactionDatabase.commit_transaction

    def aql_execute(self: AQL, query: str, *args: Any, **kwargs: Any) -> Any:
        if _AQL_WRITE.search(query):
            note(_written_by(query, kwargs.get("bind_vars") or {}), "aql")
        return execute(self, query, *args, **kwargs)

    def commit_transaction(self: TransactionDatabase) -> bool:
        if fail_commit:
            self.abort_transaction()  # a refused commit ends the transaction on the server; its locks must go
            raise ForcedWriteError("commit")
        committed = commit(self)
        recorder.commits += 1
        return committed

    patches = [
        patch.object(StandardCollection, name, collection_write(name))
        for name in _COLLECTION_WRITES
        if hasattr(StandardCollection, name)
    ]
    patches += [
        patch.object(AQL, "execute", aql_execute),
        patch.object(TransactionDatabase, "commit_transaction", commit_transaction),
    ]
    for each in patches:
        each.start()
    try:
        yield recorder
    finally:
        for each in reversed(patches):
            each.stop()
