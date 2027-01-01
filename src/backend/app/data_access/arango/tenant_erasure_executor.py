"""REQ-024 / REQ-025 — the one executor of the declared tenant-erasure inventory (#1769).

Nothing here names a tenant-scoped collection. Every collection, parent chain and
pseudonymisation comes off the plan (:meth:`TenantErasureEngine.build_plan`);
the edge collections and the residue scan come off the database itself, so an
edge collection or a legacy collection nobody declared is still reached.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase, TransactionDatabase

from app.common.log_privacy import log_tenant
from app.data_access.arango.species_tree import clear_stamps, read_for_users, rows_that_go, users_of
from app.domain.engines.erasure_engine import ANONYMIZED_MARKER, ErasureEngine
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.interfaces.tenant_erasure_executor import ITenantErasureExecutor
from app.domain.models.privacy import TOMBSTONE_REGEX
from app.domain.models.tenant_erasure import (
    TenantErasureEntry,
    TenantErasureOutcome,
    TenantErasurePlan,
    TenantErasurePseudonymization,
    TenantErasureReport,
)

logger = structlog.get_logger()


class _KnownKeys(dict[str, list[str]]):
    """The parent keys the tenant's rows are selected by, and which rows below its species go."""

    #: Ids of the rows below the tenant's species that nothing outside uses; set before the first of them goes.
    going: frozenset[str] = frozenset()


#: The same charset ``TenantService`` accepts for a storage prefix (SEC-004): an
#: empty or malformed key must never reach a filter.
_TENANT_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:@()=;$!*',+%-]+$")

#: Both tombstone generations, for AQL (the one definition, PRIV-201).
_TOMBSTONE_REGEX = TOMBSTONE_REGEX

_SELECT_KEYS = "FOR doc IN @@collection FILTER {match} RETURN doc._key"

#: One page of a collection whose rows go (the next page is selected after the removal).
_SELECT_KEYS_PAGE = "FOR doc IN @@collection FILTER {match} LIMIT @page RETURN doc._key"

#: One page of a collection whose rows stay (pseudonymised): a key cursor, since the rows still match.
_SELECT_KEYS_AFTER = (
    "FOR doc IN @@collection FILTER {match} AND doc._key > @after SORT doc._key LIMIT @page RETURN doc._key"
)

#: The tenant predicate is applied again inside the batch transaction (#1792 review SEC-003): a row selected a
#: moment ago may meanwhile have been granted to another tenant or re-parented, and removal by key alone
#: would delete it. Returns the ids actually removed, so only their edges are swept.
_REMOVE_MATCHING = """
FOR doc IN @@collection
  FILTER doc._key IN @keys AND {match}
  REMOVE doc IN @@collection
  RETURN OLD._id
"""

_REMOVE_EDGES = """
FOR edge IN @@collection
  FILTER edge._from IN @ids OR edge._to IN @ids
  REMOVE edge IN @@collection
  COLLECT WITH COUNT INTO affected
  RETURN affected
"""

_DISTINCT_VALUES = """
FOR doc IN @@collection
  FILTER doc._key IN @keys AND {match}
  RETURN DISTINCT doc[@field]
"""

# ``{[@field]: …}`` is AQL's computed attribute name; ``@mapping`` holds only the
# account keys found on these rows, each mapped to its tombstone hash.
_PSEUDONYMIZE = """
FOR doc IN @@collection
  FILTER doc._key IN @keys AND {match}
  LET current = doc[@field]
  LET replaced = IS_STRING(current) AND HAS(@mapping, current) ? @mapping[current] : current
  UPDATE doc WITH MERGE(@clear, {[@field]: replaced}) IN @@collection
  COLLECT WITH COUNT INTO affected
  RETURN affected
"""

_COUNT_UNPSEUDONYMIZED = """
FOR doc IN @@collection
  FILTER {match}
  LET value = doc[@field]
  FILTER (IS_STRING(value) AND value != "" AND value != @marker AND NOT REGEX_TEST(value, @tombstone))
    OR LENGTH(FOR name IN @clear_fields FILTER doc[name] != null AND doc[name] != "" RETURN 1) > 0
  COLLECT WITH COUNT INTO remaining
  RETURN remaining
"""

#: The rows below one page of parents, and whether the row above each is still there.
_ROWS_BELOW = """
FOR doc IN @@collection
  FILTER doc[@field] IN @keys
  LET there = LENGTH(FOR parent IN @@above FILTER parent._key == doc[@field] LIMIT 1 RETURN 1)
  RETURN { id: doc._id, above: CONCAT(@name, "/", doc[@field]), is_there: there > 0 }
"""

_SHARED_BELOW = """
FOR doc IN @@collection
  FILTER doc._key IN @keys
  FILTER LENGTH(FOR parent IN @@above FILTER parent._key == doc[@field] LIMIT 1 RETURN 1) > 0
  LET from = (FOR link IN @@edge FILTER link._to == doc._id AND IS_SAME_COLLECTION(@name, link._from) RETURN link._from)
  FILTER LENGTH(from) > 0 AND LENGTH(INTERSECTION(from, @parents)) == 0
  RETURN doc._key
"""

_COUNT_MATCHING = "FOR doc IN @@collection FILTER {match} COLLECT WITH COUNT INTO remaining RETURN remaining"

_ANY_STAMPED = "FOR doc IN @@collection FILTER doc.tenant_key == @tenant_key LIMIT 1 RETURN 1"

_REMOVE_TENANT = """
FOR doc IN @@collection
  FILTER doc._key == @key
  REMOVE doc IN @@collection
  COLLECT WITH COUNT INTO affected
  RETURN affected
"""


class TenantErasurePlanError(ValueError):
    """The plan cannot be executed as declared — raised before any write."""


def _match(
    entry: TenantErasureEntry,
    parent_keys: _KnownKeys,
    tenant_collection: str,
    *,
    honour_grants: bool = True,
) -> tuple[str, dict[str, Any]]:
    """The FILTER that selects the tenant's rows of *entry*, and its bind variables.

    A row is the tenant's when it carries the tenant's key or points at a parent
    row of the tenant — minus, with ``keep_if_granted_via``, a row another tenant
    was granted access to (#1769 code review). No field value spares a row that
    carries the tenant's key: a global seed has an empty one and is never selected. A row that is the tenant's
    only through its parent (``only_through_parents``) is never selected by its own stamp, and the erasure takes
    it only once that parent is gone and only if nothing that stays uses it (``_KnownKeys.going``,
    :func:`~app.data_access.arango.species_tree.rows_that_go`).
    Field names, keys and predicates are bound; the only thing formatted into
    the string is the clause index.
    """
    clauses = [] if entry.only_through_parents else ["doc[@tenant_field] == @tenant_key"]
    binds: dict[str, Any] = {} if entry.only_through_parents else {"tenant_field": entry.tenant_field}
    for index, parent in enumerate(entry.parents):
        keys = parent_keys.get(parent.collection) or []
        if not keys:
            continue
        # A child stamped with ANOTHER tenant that points at this tenant's parent
        # is that tenant's row (a past cross-tenant reference), never ours to
        # delete (#1769 review SEC-004).
        clause = f"doc[@field{index}] IN @keys{index} AND MATCHES(doc, @where{index})"
        if not entry.only_through_parents:
            clause += " AND (doc.tenant_key == null OR doc.tenant_key == '' OR doc.tenant_key == @tenant_key)"
        elif honour_grants:
            # The parents went first. One that is still there was kept for another tenant (F-62).
            clause += (
                f" AND LENGTH(FOR parent IN @@parent{index} FILTER parent._key == doc[@field{index}]"
                " LIMIT 1 RETURN 1) == 0"
            )
            binds[f"@parent{index}"] = parent.collection
        clauses.append(f"({clause})")
        binds[f"field{index}"] = parent.field
        binds[f"keys{index}"] = keys
        binds[f"where{index}"] = parent.where
    match = "(" + (" OR ".join(clauses) or "false") + ")"
    if entry.only_through_parents:
        match += " AND @tenant_key != null"  # the callers always bind it, and AQL refuses a bind nothing reads
        if honour_grants:
            match += " AND doc._id IN @going"
            binds["going"] = [row for row in parent_keys.going if row.startswith(f"{entry.collection}/")]
    if honour_grants and entry.keep_if_granted_via is not None:
        # A grant from any tenant but this one: that tenant's rows point here.
        match += (
            " AND LENGTH(FOR grant IN @@grants FILTER grant._to == doc._id"
            " AND grant._from != CONCAT(@tenant_collection, '/', @tenant_key) LIMIT 1 RETURN 1) == 0"
        )
        binds["@grants"] = entry.keep_if_granted_via
        binds["tenant_collection"] = tenant_collection
    return match, binds


def _keys_of(ids: Iterable[str], collection: str) -> set[str]:
    return {key for name, _, key in (row.partition("/") for row in ids) if name == collection}


def _children_last(entries: list[TenantErasureEntry]) -> list[TenantErasureEntry]:
    """What a species grows by goes after everything else of the garden that may point at it."""
    return sorted(entries, key=lambda entry: entry.only_through_parents)


def _also_read(entry: TenantErasureEntry) -> list[str]:
    """The collections :func:`_match` reads beside the entry's own; a transaction has to declare them."""
    read = [entry.keep_if_granted_via] if entry.keep_if_granted_via else []
    if entry.only_through_parents:
        read += [parent.collection for parent in entry.parents]
        read += read_for_users(entry.collection)
    return sorted(set(read))


def tenant_row_filter(
    entry: TenantErasureEntry, parent_keys: dict[str, list[str]], tenant_collection: str
) -> tuple[str, dict[str, Any]]:
    """The predicate that selects the tenant's rows of *entry* — the one the erasure deletes by.

    The tenant export (REQ-056 §8.3, #2138) reads with the same predicate, so an archive holds nothing the
    deletion would not reach. What only keeps a row from being deleted is dropped: one another tenant was
    granted access to, or a shared species uses as well, is still this tenant's row to export.
    """
    return _match(entry, _KnownKeys(parent_keys), tenant_collection, honour_grants=False)


class ArangoTenantErasureExecutor(ITenantErasureExecutor):
    """Erases one tenant in bounded ArangoDB transactions, then counts the residue.

    **Bounded, not atomic (#1792).** Until #1792 selection, edge sweep, removal,
    pseudonymisation and the tenant document ran in *one* stream transaction over
    every inventoried collection: for a large tenant that transaction can exceed
    the server's ``--transaction.streaming-max-transaction-size`` or idle limit,
    and because the failure is deterministic every retry failed the same way.
    Now each inventory entry is processed in turn and its rows are removed in
    batches of at most :attr:`batch_size` keys; **one batch is one transaction**
    declaring the entry's collection and every edge collection, so a batch's rows
    and the edges touching them go together or not at all. The tenant predicate is
    evaluated again inside that transaction (a row granted to another tenant since
    it was selected is not removed), and only the edges of the rows actually
    removed are swept. Memory is bounded by a page for every collection that is
    not a parent; a parent's keys are held (its children are selected through
    them) and persisted before its first row goes. The tenant document and
    the edges onto it are removed last, in their own transaction — a run that
    stopped earlier leaves the tenant document, which the deletion record and the
    memberships' freeze already cover.

    **Re-runnable at every point.** Every selection filters on the tenant, so a
    second run finds only what the first did not reach. A parent row (a site, a
    location) cannot be re-selected once it is deleted, so the resolved parent keys
    are handed to ``on_progress`` *before* the first row of a parent collection is
    removed, and the service persists them on the record.

    **Heartbeat.** ``on_progress`` is also called after every batch; the service
    uses it to refresh the claim on the record, so a long run is not claimed a
    second time and a crashed one is.

    **Completion is measured, not assumed.** After the last batch the executor
    counts, outside any transaction, what still holds the tenant: rows of every
    ``delete`` entry, account keys left on ``pseudonymize`` rows, the tenant
    document, and — in every collection the plan does not classify — rows stamped
    with the tenant's key. A row written concurrently after the selection shows up
    here, as does a collection nobody declared.
    """

    #: Rows removed per transaction. Small enough that one batch stays far below the
    #: server's transaction-size limit, large enough that a tenant of a million rows
    #: is a thousand transactions, not a million.
    DEFAULT_BATCH_SIZE = 1000

    def __init__(self, db: StandardDatabase, *, batch_size: int = DEFAULT_BATCH_SIZE) -> None:
        if batch_size < 1:
            msg = "batch_size must be at least 1"
            raise ValueError(msg)
        self._db = db
        self._batch_size = batch_size

    def run_tenant_erasure(
        self,
        plan: TenantErasurePlan,
        *,
        pseudonymize: Callable[[str], str],
        on_progress: Callable[[dict[str, list[str]]], None] | None = None,
    ) -> TenantErasureReport:
        self._refuse_unexecutable(plan)
        report = TenantErasureReport()
        progress = on_progress or (lambda _keys: None)

        existing = {c["name"]: c for c in self._db.collections() if not c["system"]}
        edge_collections = sorted(name for name, info in existing.items() if info["type"] == "edge")
        entries = _children_last([entry for entry in plan.entries if entry.collection in existing])
        report.absent_collections = [entry.collection for entry in plan.entries if entry.collection not in existing]
        tenant_id = f"{plan.tenant_collection}/{plan.tenant_key}"

        parent_collections = {parent.collection for entry in plan.entries for parent in entry.parents}
        parent_keys: dict[str, list[str]] = {}
        going: frozenset[str] | None = None
        shared = self._shared_rows_below(plan, entries)
        for entry in entries:
            known = self._with_known(plan, parent_keys)
            if entry.only_through_parents:
                if going is None:
                    going = self._rows_below_that_go(entries, known)
                known.going = going
            beat = lambda: progress(self._persistable(plan, parent_keys, parent_collections))  # noqa: E731
            if entry.collection in parent_collections:
                # A parent's keys are all held (its children are selected through them) and handed out before
                # the first of its rows goes: after that only these keys reach the children.
                keys = self._select_keys(entry, plan, known)
                parent_keys[entry.collection] = keys
                beat()
                matched, affected, edges = self._run_over_keys(
                    entry, plan, known, keys, edge_collections, pseudonymize, beat
                )
            else:
                # Everything else is selected, changed and re-selected one page at a time, so memory is
                # bounded by the page and not by the tenant (#1792 review SEC-002).
                matched, affected, edges = self._run_paged(entry, plan, known, edge_collections, pseudonymize, beat)
            report.edges_removed += edges
            report.outcomes.append(
                TenantErasureOutcome(
                    collection=entry.collection, action=entry.action, matched=matched, affected=affected
                )
            )

        if plan.tenant_collection in existing:
            removed, edges = self._remove_tenant_document(plan, tenant_id, edge_collections)
            report.tenant_document_removed = removed
            report.edges_removed += edges

        resolved = self._with_known(plan, parent_keys)
        # Asked again: whatever was written meanwhile counts for what is left.
        resolved.going = self._rows_below_that_go(entries, resolved)
        report.parent_keys = {name: keys for name, keys in resolved.items() if name in parent_collections and keys}
        report.unreached = self._residue(plan, entries, resolved, existing)
        self._count_kept(plan, entries, resolved, report, shared)
        logger.info(
            "tenant_erasure.arango_executed",
            tenant=log_tenant(plan.tenant_key),
            outcomes={o.collection: o.affected for o in report.outcomes if o.affected},
            edges_removed=report.edges_removed,
            tenant_document_removed=report.tenant_document_removed,
            kept={o.collection: o.kept for o in report.outcomes if o.kept},
            unreached=report.unreached,
        )
        return report

    def _shared_rows_below(self, plan: TenantErasurePlan, entries: list[TenantErasureEntry]) -> frozenset[str]:
        """Ids of the rows that name a row of the tenant as their parent and belong to another species all the same.

        ``PUT /growth-phases`` could move the field alone. The app reads the edge, so a row that no row of the tenant
        leads to, and another one does, is that other species'. Read before the first edge goes. In a run that is
        resumed the parent may be gone already; then the field decides, and nothing keeps the erased garden's stamp.
        """
        above = self._with_known(plan, {})
        shared: set[str] = set()
        for entry in entries:
            if not (entry.only_through_parents or entry.keep_if_granted_via):
                continue
            keys = {*self._select_keys(entry, plan, above, honour_grants=False)}
            for parent in entry.parents if entry.only_through_parents else ():
                (edge,) = (
                    name
                    for name, ends in TenantExportEngine.OWN_SPECIES_EDGES.items()
                    if ends == (parent.collection, entry.collection)
                )
                found = self._db.aql.execute(
                    _SHARED_BELOW,
                    bind_vars={
                        "@collection": entry.collection,
                        "@above": parent.collection,
                        "@edge": edge,
                        "name": parent.collection,
                        "field": parent.field,
                        "keys": sorted(keys),
                        "parents": [f"{parent.collection}/{key}" for key in above.get(parent.collection, [])],
                    },
                )
                others = {str(key) for key in cast("Cursor", found)}
                keys -= others
                shared |= {f"{entry.collection}/{key}" for key in others}
            above[entry.collection] = sorted({*above.get(entry.collection, []), *keys})
        return frozenset(shared)

    def _rows_below_that_go(self, entries: list[TenantErasureEntry], known: _KnownKeys) -> frozenset[str]:
        """Ids of the rows below the tenant's species that go: the row above is gone, and nothing that stays uses them.

        Asked once everything else of the tenant has gone, so whatever still uses one stays (F-62).
        """
        above: dict[str, str] = {}
        gone: set[str] = set()
        for entry in entries:
            for parent in entry.parents if entry.only_through_parents else ():
                keys = {*known.get(parent.collection, []), *_keys_of(above, parent.collection)}
                for start in range(0, len(keys), self._batch_size):
                    binds: dict[str, Any] = {
                        "@collection": entry.collection,
                        "@above": parent.collection,
                        "name": parent.collection,
                        "field": parent.field,
                        "keys": sorted(keys)[start : start + self._batch_size],
                    }
                    for row in cast("Cursor", self._db.aql.execute(_ROWS_BELOW, bind_vars=binds)):
                        above[row["id"]] = row["above"]
                        if not row["is_there"]:
                            gone.add(row["above"])
        return frozenset(rows_that_go(above, users_of(self._db, above), gone))

    # ── validation (before any write) ──────────────────────────────────

    @staticmethod
    def _refuse_unexecutable(plan: TenantErasurePlan) -> None:
        if not plan.tenant_key or not _TENANT_KEY_PATTERN.match(plan.tenant_key):
            # ``doc.tenant_key == ""`` matches every global catalogue row.
            msg = "the plan names no valid tenant key; an empty key would match every global catalogue row"
            raise TenantErasurePlanError(msg)
        seen: set[str] = set()
        for entry in plan.entries:
            for parent in entry.parents:
                if parent.collection not in seen:
                    msg = f"'{entry.collection}' is reached via '{parent.collection}', which the plan declares later"
                    raise TenantErasurePlanError(msg)
            seen.add(entry.collection)
        anonymized = {entry.collection for entry in plan.entries if entry.action == "pseudonymize"}
        ruled = {rule.collection for rule in plan.pseudonymizations}
        if anonymized - ruled:
            msg = f"anonymised collections without a pseudonymisation rule: {sorted(anonymized - ruled)}"
            raise TenantErasurePlanError(msg)

    # ── steps ──────────────────────────────────────────────────────────

    def _select_keys(
        self,
        entry: TenantErasureEntry,
        plan: TenantErasurePlan,
        known: _KnownKeys,
        *,
        honour_grants: bool = True,
    ) -> list[str]:
        """Every key of the tenant's rows of *entry* that go, or of all it has, read outside any transaction.

        For parent collections, and to count what was kept.
        """
        match, binds = _match(entry, known, plan.tenant_collection, honour_grants=honour_grants)
        cursor = self._db.aql.execute(
            _SELECT_KEYS.format(match=match),
            bind_vars={"@collection": entry.collection, "tenant_key": plan.tenant_key, **binds},
            batch_size=self._batch_size,
        )
        return [str(key) for key in cursor]

    def _page_to_remove(self, entry: TenantErasureEntry, plan: TenantErasurePlan, known: _KnownKeys) -> list[str]:
        """The next page of keys of the tenant's rows of *entry* that go (earlier pages are already removed)."""
        match, binds = _match(entry, known, plan.tenant_collection)
        cursor = self._db.aql.execute(
            _SELECT_KEYS_PAGE.format(match=match),
            bind_vars={
                "@collection": entry.collection,
                "tenant_key": plan.tenant_key,
                "page": self._batch_size,
                **binds,
            },
        )
        return [str(key) for key in cursor]

    def _page_to_pseudonymize(
        self, entry: TenantErasureEntry, plan: TenantErasurePlan, known: _KnownKeys, after: str
    ) -> list[str]:
        """The next page of keys (after the cursor *after*) of the tenant's rows of *entry* that stay."""
        match, binds = _match(entry, known, plan.tenant_collection)
        cursor = self._db.aql.execute(
            _SELECT_KEYS_AFTER.format(match=match),
            bind_vars={
                "@collection": entry.collection,
                "tenant_key": plan.tenant_key,
                "page": self._batch_size,
                "after": after,
                **binds,
            },
        )
        return [str(key) for key in cursor]

    def _run_over_keys(
        self,
        entry: TenantErasureEntry,
        plan: TenantErasurePlan,
        known: _KnownKeys,
        keys: list[str],
        edge_collections: list[str],
        pseudonymize: Callable[[str], str],
        beat: Callable[[], None],
    ) -> tuple[int, int, int]:
        """Apply the entry's action to already selected *keys*, one bounded batch per transaction."""
        affected = edges = 0
        for start in range(0, len(keys), self._batch_size):
            batch = keys[start : start + self._batch_size]
            if entry.action == "delete":
                removed, swept = self._delete_batch(entry, plan, known, batch, edge_collections)
                affected += removed
                edges += swept
            elif entry.action == "pseudonymize":
                affected += self._pseudonymize_batch(entry, plan, known, batch, pseudonymize)
            beat()
        return len(keys), affected, edges

    def _run_paged(
        self,
        entry: TenantErasureEntry,
        plan: TenantErasurePlan,
        known: _KnownKeys,
        edge_collections: list[str],
        pseudonymize: Callable[[str], str],
        beat: Callable[[], None],
    ) -> tuple[int, int, int]:
        """Apply the entry's action page by page; nothing but the current page is held."""
        matched = affected = edges = 0
        if entry.action == "retain":
            match, binds = _match(entry, known, plan.tenant_collection)
            matched = self._counted(
                self._db.aql.execute(
                    _COUNT_MATCHING.format(match=match),
                    bind_vars={"@collection": entry.collection, "tenant_key": plan.tenant_key, **binds},
                )
            )
            return matched, 0, 0
        after = ""
        while True:
            if entry.action == "delete":
                page = self._page_to_remove(entry, plan, known)
            else:
                page = self._page_to_pseudonymize(entry, plan, known, after)
            if not page:
                return matched, affected, edges
            matched += len(page)
            if entry.action == "delete":
                removed, swept = self._delete_batch(entry, plan, known, page, edge_collections)
                affected += removed
                edges += swept
                if removed == 0:
                    # The predicate re-checked inside the transaction refused every selected row (it no
                    # longer is the tenant's): another page would select the same rows again.
                    return matched, affected, edges
            else:
                affected += self._pseudonymize_batch(entry, plan, known, page, pseudonymize)
                after = page[-1]
            beat()

    def _delete_batch(
        self,
        entry: TenantErasureEntry,
        plan: TenantErasurePlan,
        known: _KnownKeys,
        keys: list[str],
        edge_collections: list[str],
    ) -> tuple[int, int]:
        """Remove one batch of rows and every edge touching the removed ones in ONE transaction; (rows, edges)."""
        match, binds = _match(entry, known, plan.tenant_collection)
        write = [entry.collection, *edge_collections]
        read = [name for name in _also_read(entry) if name not in write]
        transaction = self._db.begin_transaction(read=read, write=write, allow_implicit=False)
        try:
            if entry.only_through_parents:
                # Asked again inside the transaction: a plant may have entered a phase since.
                batch = {f"{entry.collection}/{key}" for key in keys}
                tenant = f"{plan.tenant_collection}/{plan.tenant_key}"
                users = users_of(transaction, batch)
                free = rows_that_go(dict.fromkeys(batch, tenant), users, {tenant, *(known.going - batch)})
                keys = [key for key in keys if f"{entry.collection}/{key}" in free]
            removed_ids = list(
                transaction.aql.execute(
                    _REMOVE_MATCHING.replace("{match}", match),
                    bind_vars={"@collection": entry.collection, "tenant_key": plan.tenant_key, "keys": keys, **binds},
                )
            )
            edges = 0
            if removed_ids:
                edges = sum(
                    self._counted(
                        transaction.aql.execute(
                            _REMOVE_EDGES, bind_vars={"@collection": edge_collection, "ids": removed_ids}
                        )
                    )
                    for edge_collection in edge_collections
                )
            transaction.commit_transaction()
        except BaseException:
            self._abort_quietly(transaction)
            raise
        return len(removed_ids), edges

    def _remove_tenant_document(
        self, plan: TenantErasurePlan, tenant_id: str, edge_collections: list[str]
    ) -> tuple[bool, int]:
        """Remove the tenant document and the edges onto it, last, in one transaction."""
        transaction = self._db.begin_transaction(
            write=[plan.tenant_collection, *edge_collections], allow_implicit=False
        )
        try:
            edges = sum(
                self._counted(
                    transaction.aql.execute(
                        _REMOVE_EDGES, bind_vars={"@collection": edge_collection, "ids": [tenant_id]}
                    )
                )
                for edge_collection in edge_collections
            )
            removed = bool(
                self._counted(
                    transaction.aql.execute(
                        _REMOVE_TENANT, bind_vars={"@collection": plan.tenant_collection, "key": plan.tenant_key}
                    )
                )
            )
            transaction.commit_transaction()
        except BaseException:
            self._abort_quietly(transaction)
            raise
        return removed, edges

    @staticmethod
    def _persistable(
        plan: TenantErasurePlan, parent_keys: dict[str, list[str]], parent_collections: set[str]
    ) -> dict[str, list[str]]:
        """The parent keys worth persisting for a retry: those of parent collections, earlier attempts' included."""
        merged = ArangoTenantErasureExecutor._with_known(plan, parent_keys)
        return {name: keys for name, keys in merged.items() if name in parent_collections and keys}

    @staticmethod
    def _with_known(plan: TenantErasurePlan, parent_keys: dict[str, list[str]]) -> _KnownKeys:
        """This run's parent keys united with those earlier attempts resolved (SEC-001)."""
        merged = _KnownKeys({name: list(keys) for name, keys in parent_keys.items()})
        for name, keys in plan.known_parent_keys.items():
            merged[name] = sorted({*merged.get(name, []), *keys})
        return merged

    @staticmethod
    def _rules_of(plan: TenantErasurePlan, collection: str) -> list[TenantErasurePseudonymization]:
        return [rule for rule in plan.pseudonymizations if rule.collection == collection]

    def _pseudonymize_batch(
        self,
        entry: TenantErasureEntry,
        plan: TenantErasurePlan,
        known: _KnownKeys,
        keys: list[str],
        pseudonymize: Callable[[str], str],
    ) -> int:
        """Replace every account key on one batch of rows with its tombstone; empty the free-text names."""
        match, binds = _match(entry, known, plan.tenant_collection)
        base = {"@collection": entry.collection, "tenant_key": plan.tenant_key, "keys": keys, **binds}
        write = [entry.collection]
        read = _also_read(entry)
        transaction = self._db.begin_transaction(read=read, write=write, allow_implicit=False)
        affected = 0
        try:
            for rule in self._rules_of(plan, entry.collection):
                values = transaction.aql.execute(
                    _DISTINCT_VALUES.replace("{match}", match), bind_vars={**base, "field": rule.user_field}
                )
                mapping = {
                    value: pseudonymize(value)
                    for value in values
                    if isinstance(value, str)
                    and value
                    and value != ANONYMIZED_MARKER
                    and not ErasureEngine.is_tombstone(value)
                }
                affected += self._counted(
                    transaction.aql.execute(
                        _PSEUDONYMIZE.replace("{match}", match),
                        bind_vars={
                            **base,
                            "field": rule.user_field,
                            "mapping": mapping,
                            "clear": dict.fromkeys(rule.clear_fields, ""),
                        },
                    )
                )
            transaction.commit_transaction()
        except BaseException:
            self._abort_quietly(transaction)
            raise
        return affected

    # ── the completion measurement (after the commit) ───────────────────

    def _residue(
        self,
        plan: TenantErasurePlan,
        entries: Iterable[TenantErasureEntry],
        parent_keys: _KnownKeys,
        existing: dict[str, dict[str, Any]],
    ) -> list[str]:
        unreached: list[str] = []
        for entry in entries:
            match, binds = _match(entry, parent_keys, plan.tenant_collection)
            binds = {"@collection": entry.collection, "tenant_key": plan.tenant_key, **binds}
            if entry.action == "delete":
                remaining = self._counted(self._db.aql.execute(_COUNT_MATCHING.format(match=match), bind_vars=binds))
            elif entry.action == "pseudonymize":
                remaining = sum(
                    self._counted(
                        self._db.aql.execute(
                            _COUNT_UNPSEUDONYMIZED.format(match=match),
                            bind_vars={
                                **binds,
                                "field": rule.user_field,
                                "clear_fields": list(rule.clear_fields),
                                "marker": ANONYMIZED_MARKER,
                                "tombstone": _TOMBSTONE_REGEX,
                            },
                        )
                    )
                    for rule in self._rules_of(plan, entry.collection)
                )
            else:
                remaining = 0
            if remaining:
                unreached.append(entry.collection)

        if plan.tenant_collection in existing and self._db.collection(plan.tenant_collection).has(plan.tenant_key):
            unreached.append(plan.tenant_collection)

        classified = {entry.collection for entry in plan.entries} | set(plan.residue_exempt)
        classified.add(plan.tenant_collection)
        for name in sorted(existing):
            if name in classified:
                continue
            stamped = list(
                self._db.aql.execute(_ANY_STAMPED, bind_vars={"@collection": name, "tenant_key": plan.tenant_key})
            )
            if stamped:
                unreached.append(f"undeclared:{name}")
        return unreached

    def _count_kept(
        self,
        plan: TenantErasurePlan,
        entries: Iterable[TenantErasureEntry],
        parent_keys: _KnownKeys,
        report: TenantErasureReport,
        shared: frozenset[str],
    ) -> None:
        """State on each outcome how many of the tenant's rows stayed because something outside uses them (F-62).

        Below a kept row everything is kept, so its key leads on to its children. A row of *shared*
        (:meth:`_shared_rows_below`) is not the tenant's: neither counted nor written.
        """
        outcomes = {outcome.collection: outcome for outcome in report.outcomes}
        above = _KnownKeys({name: list(keys) for name, keys in parent_keys.items()})
        for entry in entries:
            if not (entry.only_through_parents or entry.keep_if_granted_via):
                continue
            there = {
                key
                for key in self._select_keys(entry, plan, above, honour_grants=False)
                if f"{entry.collection}/{key}" not in shared
            }
            missed = self._select_keys(entry, plan, parent_keys)
            outcomes[entry.collection].kept = len(there - {*missed})
            above[entry.collection] = sorted({*above.get(entry.collection, []), *there})
            if entry.only_through_parents:
                clear_stamps(self._db, [f"{entry.collection}/{key}" for key in there - {*missed}])

    # ── helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _counted(cursor: Any) -> int:
        return int(next(iter(cursor), 0))

    @staticmethod
    def _abort_quietly(transaction: TransactionDatabase) -> None:
        try:
            transaction.abort_transaction()
        except Exception as exc:  # noqa: BLE001 — the primary error is the one to raise
            logger.warning("tenant_erasure.transaction_abort_failed", error_type=type(exc).__name__)
