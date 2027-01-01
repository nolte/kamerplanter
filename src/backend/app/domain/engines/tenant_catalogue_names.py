"""The one place that names shared catalogue rows in a garden archive and finds them again (F-56, #3393).

A key says nothing outside the installation that assigned it. The export writes a line per shared row the archive
refers to (``catalogue.jsonl``, :class:`~app.domain.models.tenant_export.ArchivedCatalogueEntry`), and the import looks
the row up by that name among the **shared** rows of the target. What names a row and how names are compared is declared
once, in :mod:`~app.domain.engines.catalogue_identity`.

Pure logic: a :class:`SharedRows` reads each catalogue at most once, whatever an archive lists, and no name of an
archive ever reaches a query.

Rules of :class:`CatalogueResolver`, in this order:

1. several shared rows had the name in the source, or have it here: refused, nobody can say which one is meant;
2. exactly one shared row has the name: that one - unless the row under the same key, created at the same instant, is
   another one. It is the row of the source, renamed since, and somebody else has its name: refused as well;
3. no row has the name, and the row under the same key was created at the same instant: that one, renamed since. A key
   alone never counts;
4. otherwise the row is missing. Nothing similar is taken, and nothing is created.

A row below another one (a phase of a life cycle, a step of a plan) is named through its parents, so the rules apply at
every level.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from app.domain.engines.catalogue_identity import (
    CATALOGUE_KEYS,
    name_identity,
    name_parts,
    natural_name,
    shared_identity,
)
from app.domain.models.tenant_export import ArchivedCatalogueEntry, CatalogueRefusal, CatalogueRefusalReason

type Row = Mapping[str, Any]

#: Where the shared care plans stand.
_PLANS = "workflow_templates"


def fields_read(collection: str) -> list[str]:
    """The fields of a row of *collection* that naming it needs."""
    declared = CATALOGUE_KEYS[collection]
    fields = {"_key", "created_at", "tenant_key"}
    fields |= {part.through[0] if part.through else part.field for part in declared.parts}
    fields |= {declared.owner_through[0][0]} if declared.owner_through else set()
    fields |= {declared.fixed_key_flag} if declared.fixed_key_flag else set()
    # What the rows below it are named and owned through.
    for name in CATALOGUE_KEYS:
        below = CATALOGUE_KEYS[name]
        fields |= {part.field for part in below.parts if part.through and part.through[1] == collection}
        steps = below.owner_through
        fields |= {after[0] for before, after in zip(steps, steps[1:], strict=False) if before[1] == collection}
    return sorted(fields)


class SharedRows:
    """The shared rows of an installation, read one catalogue at a time and only when asked for."""

    def __init__(self, read: Callable[[str], Iterable[Row]]) -> None:
        self._read = read
        self._rows: dict[str, dict[str, Row]] = {}
        self._holders: dict[str, dict[str, list[str]]] = {}

    def _of(self, collection: str) -> dict[str, Row]:
        if collection not in self._rows:
            self._rows[collection] = {str(row["_key"]): row for row in self._read(collection)}
        return self._rows[collection]

    def row(self, collection: str, key: str) -> Row | None:
        """The row; one below a garden's row included, which :meth:`identity` tells apart."""
        return self._of(collection).get(key)

    def identity(self, collection: str, key: str) -> str | None:
        """The comparable name of the row; ``None`` when it is not shared or nothing names it."""
        row = self.row(collection, key)
        return None if row is None else shared_identity(collection, row, self.row)

    def holders(self, collection: str, identity: str | None) -> list[str]:
        """The keys of every shared row with this name."""
        if collection not in self._holders:
            held: dict[str, list[str]] = {}
            for key in self._of(collection):
                found = self.identity(collection, key)
                if found is not None:
                    held.setdefault(found, []).append(key)
            self._holders[collection] = held
        return self._holders[collection].get(identity or "", [])


class CatalogueNamer:
    """Writes the lines of ``catalogue.jsonl`` for the rows an archive refers to."""

    def __init__(
        self,
        shared: SharedRows,
        *,
        granted: Callable[[str, str], Row | None],
        own: Callable[[str, str], bool],
    ) -> None:
        """*granted* reads a row another garden shares with this one, *own* says whether the archive carries the row."""
        self._shared = shared
        self._granted = granted
        self._own = own
        self._entries: dict[tuple[str, str], ArchivedCatalogueEntry] = {}

    @property
    def entries(self) -> list[ArchivedCatalogueEntry]:
        return [self._entries[key] for key in sorted(self._entries)]

    def add(self, targets: Iterable[str], key: str) -> None:
        """Name the row *key* of the first of *targets* that has it; a key no target has gets no line.

        The order is the one the app reads a phase key in (:class:`PhaseKeyResolver`): the first is the row shown.
        """
        for collection in targets:
            if collection in CATALOGUE_KEYS and self._entry(collection, key) is not None:
                return

    def _row(self, collection: str, key: str) -> Row | None:
        if not key:
            return None
        row = self._shared.row(collection, key)
        return row if row is not None else self._granted(collection, key)

    def _entry(self, collection: str, key: str) -> ArchivedCatalogueEntry | None:
        if (collection, key) not in self._entries:
            row = self._row(collection, key)
            if row is None:
                return None
            self._entries[collection, key] = self._named(collection, key, row)
        return self._entries[collection, key]

    def _named(self, collection: str, key: str, row: Row) -> ArchivedCatalogueEntry:
        created_at = row.get("created_at")
        stated = str(created_at) if created_at else None
        name = natural_name(collection, row, self._row)
        parts = name_parts(collection, name) or ()
        ambiguous = len(self._shared.holders(collection, self._shared.identity(collection, key))) > 1
        for part in parts:
            parent = name[part.field]
            if part.refers_to is None or not parent or self._own(part.refers_to, parent):
                continue
            above = self._entry(part.refers_to, parent)
            if above is None or above.name is None:
                # Gone, or a row of a garden that does not share it: its name is not ours to state.
                return ArchivedCatalogueEntry(collection=collection, key=key, created_at=stated)
            ambiguous = ambiguous or above.ambiguous
        if name_identity(collection, name) is None:
            return ArchivedCatalogueEntry(collection=collection, key=key, created_at=stated)
        return ArchivedCatalogueEntry(collection=collection, key=key, name=name, created_at=stated, ambiguous=ambiguous)


@dataclass(frozen=True)
class _Refused:
    reason: CatalogueRefusalReason


class CatalogueResolver:
    """Finds the rows an archive names among the shared rows of the installation that reads it."""

    def __init__(
        self,
        entries: Iterable[ArchivedCatalogueEntry],
        shared: SharedRows,
        *,
        own_name: Callable[[str, str], str | None],
    ) -> None:
        """*own_name*: what a record of the archive itself is called; ``None`` when the archive does not carry it."""
        self._entries: dict[tuple[str, str], ArchivedCatalogueEntry] = {
            (entry.collection, entry.key): entry for entry in entries
        }
        self._shared = shared
        self._own_name = own_name
        self._refused: dict[tuple[str, str], CatalogueRefusalReason | None] = {}
        #: ``"<collection>/<archive key>" -> "<key here>"`` of every row found so far.
        self.targets: dict[str, str] = {}

    def resolve(self, targets: Iterable[str], key: str) -> CatalogueRefusal | None:
        """Place the row a reference names; the refusal when it has no place here.

        A reference that may point into several catalogues means the first one the archive names the key for.
        """
        candidates = list(targets)
        collection = next((name for name in candidates if (name, key) in self._entries), None)
        if collection is None:
            # The export names every row it finds, so no line means: no row there either.
            return CatalogueRefusal(catalogue=candidates[0], name=key, reason="missing", named=False)
        reason = self._place(collection, key)
        if reason is None:
            return None
        spoken = self.spoken(collection, key)
        return CatalogueRefusal(
            catalogue=collection,
            name=spoken or key,
            reason=reason,
            named=bool(spoken),
            care_plan=self._missing_plan(collection, key) if reason == "missing" else None,
        )

    def _missing_plan(self, collection: str, key: str) -> str | None:
        """The name of the shared plan the row is or belongs to, when the plan itself is what is missing (F-57)."""
        entry = self._entries[collection, key]
        plan_key: str | None = key
        if collection != _PLANS:
            above = next((p.field for p in CATALOGUE_KEYS[collection].parts if p.refers_to == _PLANS), None)
            plan_key = entry.name.get(above) if above and entry.name else None
        if not plan_key or self._own_name(_PLANS, plan_key) is not None or self._place(_PLANS, plan_key) != "missing":
            return None
        return self.spoken(_PLANS, plan_key) or None

    def lists(self, targets: Iterable[str], key: str) -> bool:
        """Whether the archive has a line for the row a reference names."""
        return any((name, key) in self._entries for name in targets)

    def spoken(self, collection: str, key: str) -> str:
        """The row as the archive names it, never as anything here is called."""
        entry = self._entries.get((collection, key))
        if entry is None or entry.name is None:
            return ""
        words: list[str] = []
        for part in name_parts(collection, entry.name) or ():
            value = entry.name[part.field]
            if part.refers_to and value:
                value = self._own_name(part.refers_to, value) or self.spoken(part.refers_to, value)
            if value.strip() and part.spoken:
                words.append(value.strip())
        # A step in a phase of a plan names the plan twice: itself and through the phase.
        said = [word for at, word in enumerate(words) if not any(w.startswith(f"{word} / ") for w in words[at + 1 :])]
        return " / ".join(said)

    def _place(self, collection: str, key: str) -> CatalogueRefusalReason | None:
        """Look the row up, each at most once; ``None`` when it was found (:attr:`targets`)."""
        if (collection, key) not in self._refused:
            entry = self._entries.get((collection, key))
            found = self._search(entry) if entry is not None else _Refused("missing")
            if isinstance(found, _Refused):
                self._refused[collection, key] = found.reason
            else:
                self._refused[collection, key] = None
                self.targets[f"{collection}/{key}"] = found
        return self._refused[collection, key]

    def _search(self, entry: ArchivedCatalogueEntry) -> str | _Refused:
        if entry.name is None:
            return _Refused("unnamed")
        if entry.ambiguous:
            return _Refused("ambiguous_in_source")
        here: dict[str, str] | None = dict(entry.name)
        for part in name_parts(entry.collection, entry.name) or ():
            above = entry.name[part.field]
            if part.refers_to is None or not above:
                continue
            if self._own_name(part.refers_to, above) is not None:
                return _Refused("own_species")
            reason = self._place(part.refers_to, above)
            if reason == "missing":
                here = None
            elif reason is not None:
                return _Refused(reason)
            elif here is not None:
                here[part.field] = self.targets[f"{part.refers_to}/{above}"]
        holders = self._shared.holders(entry.collection, name_identity(entry.collection, here)) if here else []
        if len(holders) > 1:
            return _Refused("ambiguous")
        renamed_since = entry.key not in holders and self._is_the_same_row(entry)
        if holders:
            return _Refused("name_reused") if renamed_since else holders[0]
        return entry.key if renamed_since else _Refused("missing")

    def _is_the_same_row(self, entry: ArchivedCatalogueEntry) -> bool:
        """The row under the same key was created at the same instant (microseconds, set once and never changed)."""
        row = self._shared.row(entry.collection, entry.key)
        return (
            row is not None
            and bool(entry.created_at)
            and str(row.get("created_at") or "") == entry.created_at
            and self._shared.identity(entry.collection, entry.key) is not None
        )
