"""Key remapping of a tenant import (REQ-056 §8.4, #2138).

Pure logic, no I/O. An archive carries its source installation's keys. ArangoDB
generates ``_key`` per collection and it is unique across tenants, so a document
written back with its old key would collide with — or overwrite — a row of
another tenant in a shared database. The import therefore gives **every**
document a new key and rewrites every reference through one mapping table per
collection; which fields are references is declared once, in
:class:`~app.domain.engines.tenant_export_engine.TenantExportEngine`.

Rules per reference kind (``TenantReference.kind``):

* ``tenant`` — the source tenant's key becomes the new tenant's; any other tenant
  key refuses the archive (it names a tenant the archive does not own). Which
  rows *must* carry it is the tenant-erasure inventory's: a collection selected by
  ``tenant_key`` alone needs the source key on every row — an empty or absent one
  would be written as a global catalogue row every tenant reads, so it refuses
  the archive; a collection also selected through a parent (``locations`` via
  their site) needs the source key **or** a parent of the archive, and a supplied
  key is replaced by the new tenant's (SEC-001 of the PR #2267 review).
* ``internal`` — a row of the archive → its new key. A key the archive does not
  hold: a shared catalogue row when a target collection is a (hybrid) catalogue —
  collected first and looked up by the name the archive gives it
  (:mod:`app.domain.engines.tenant_catalogue_names`, F-56; one without a place here
  refuses the archive); otherwise a dangling pointer of the
  source, which is **cleared**, never kept (a kept key could name a row of
  another tenant in the target database). A reference declared as
  *provenance* (``TenantReference.provenance``: a bed's template and substrate,
  #2528) is resolved the same way — against the archive and, by name, the target's
  catalogue — but a key found in neither is cleared and counted instead of refusing the archive: it is collected in the
  optional half of :meth:`TenantImportEngine.catalogue_needs`, not in the
  refusing one.
* ``global`` — always a shared catalogue row, looked up by name like the above.
* ``account`` — an account the admin mapped → that account; anything else
  becomes the pseudonym ``_anonymized`` (§8.4 step 4). A pseudonym or an erasure
  tombstone stays as it is.
* ``storage`` / ``attachment`` — ``t/<source>/…`` becomes ``t/<new>/…``; any other
  object key, or one with a ``..`` segment, refuses the archive (SEC-004); an
  attachment id is mapped like an internal reference. Where the model needs one
  (``required``, a pest photo), an id the archive does not hold becomes a fresh key
  that names no document.
* ``polymorphic`` — the sibling discriminator names the collection, then as
  ``internal``; an unknown discriminator clears the reference. An object that names
  its own target (``whole_object``: product and source of a care event, F-61) is
  followed the same way; one whose target is no catalogue is emptied as a whole and
  counted. A product the target lacks refuses like any catalogue entry (#3393): the
  export empties what its own installation no longer had (``TenantReference.history``).
  Only an archive older than v0123, whose export never looked at the pair, loses it.
* a record of the garden's **past** - a completed task, a finished workflow, a watering, a tank fill - does without
  a shared template or nutrient plan that is missing here (#3510): the link is emptied and counted, the record kept.
  Which references these are, and when a record is past, is declared in
  :mod:`app.domain.engines.tenant_past_references`. They are catalogue needs like the others, because an entry that is
  here but not to be told apart still refuses; :meth:`TenantImportEngine.emptied_in_the_past` picks the missing ones.

Edges (SEC-002): only an edge collection of :attr:`TenantExportEngine.IMPORTABLE_EDGES`
is written, and only an edge with at least one end in the archive (or on the tenant
itself) — an edge between two global catalogue rows would change what every tenant
reads. For the same reason an edge that starts at a shared row needs to be one of
:attr:`TenantExportEngine.FROM_A_SHARED_ROW` (F-62), and both ends lie in the collections the named graph
declares for the edge (:meth:`TenantImportEngine.validate_edge_ends`). A ``tenant_key`` on an edge becomes the
new tenant's. What a species grows by (life cycle, phases, their targets and
transition rules, F-62) is stricter: every row has to hang on a species of the archive and both ends
of every edge between them have to be in it.

A reference path no declaration covers refuses the archive
(``IMPORT_UNDECLARED_REFERENCE``): writing it unchanged is the one thing the
import must never do. :meth:`TenantImportEngine.validate_documents` applies every
rule to every row and edge **before** anything is written;
:meth:`TenantImportEngine.validate_models` holds every row and ``tenant.json`` against
the data model (``IMPORT_DOCUMENT_INVALID``, F-32 — declarations in
:mod:`app.domain.engines.tenant_document_check`). Edges are not model-checked.
"""

from __future__ import annotations

import copy
import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from typing import Any

from app.common.enums import TaskCategory
from app.domain.engines.tenant_document_check import DOCUMENT_INVALID, DOCUMENT_INVALID_MESSAGE, archive_findings
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import (
    ANONYMIZED_ACCOUNT,
    RUN_HISTORY_OWNER,
    TenantArchiveError,
    TenantExportEngine,
    TenantReference,
    archive_document,
    is_tombstone_or_pseudonym,
)
from app.domain.engines.tenant_past_references import PAST_CATALOGUES, GardenPast, emptied_value
from app.domain.engines.watering_task_purity import plan_task_name_for_run
from app.domain.models.task import reminder_type_spelled_by_name
from app.domain.models.tenant_erasure import TenantErasureEntry
from app.domain.models.tenant_export import TenantArchive

#: The migration since which a stored ``false`` of a toxicity group is a sourced claim (#3456). In an older archive
#: it may as well be the former model default.
_TOXICITY_UNKNOWN_SINCE = "0121"

#: The migration since which an export empties the products its installation no longer has (F-61). An older archive
#: cannot say whether its source still had the product of a care event.
_HISTORY_SETTLED_SINCE = "0123"

#: Sentinel for "drop this value" while rewriting.
_CLEARED = object()


def new_document_key() -> str:
    """A fresh document key: random, so it can never equal a key the source or the target already uses."""
    return uuid.uuid4().hex


class TenantImportEngine:
    """Plans and applies the key mapping of one import."""

    def __init__(
        self,
        archive: TenantArchive,
        *,
        target_tenant_key: str,
        member_accounts: dict[str, str],
        key_factory: Callable[[], str] = new_document_key,
    ) -> None:
        self._archive = archive
        self._source = archive.source_tenant_key
        self._target = target_tenant_key
        self._members: dict[str, str] = dict(member_accounts)
        self._key_factory = key_factory
        self._exported = set(TenantExportEngine.exported_collections())
        self._entries: dict[str, TenantErasureEntry] = {
            entry.collection: entry for entry in TenantErasureEngine.INVENTORY
        }
        self._catalogues = TenantExportEngine.global_catalogues()
        self._hybrid = TenantExportEngine.HYBRID_CATALOGUES
        self.mapping: dict[str, dict[str, str]] = {}
        self.nulled_references = 0
        for collection, documents in archive.collections.items():
            table: dict[str, str] = {}
            for row in documents:
                document: dict[str, Any] = row
                old = document.get("_key")
                if isinstance(old, str) and old:
                    table[old] = key_factory()
            self.mapping[collection] = table

    @property
    def target_tenant_key(self) -> str:
        """The key of the tenant the rows are rewritten for."""
        return self._target

    # ── validation (before anything is written) ─────────────────────────

    @staticmethod
    def validate_structure(archive: TenantArchive) -> None:
        """Refuse an archive whose collections, keys or reference paths the import cannot place."""
        exported = set(TenantExportEngine.exported_collections())
        unknown = sorted(set(archive.collections) - exported)
        if unknown:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                "the archive carries collections a tenant import does not write",
                entries=unknown,
            )
        undeclared: set[str] = set()
        for collection, documents in archive.collections.items():
            seen: set[str] = set()
            for row in documents:
                document: dict[str, Any] = row
                key = document.get("_key")
                if not isinstance(key, str) or not key or key in seen:
                    raise TenantArchiveError(
                        "IMPORT_FORMAT_UNSUPPORTED", f"{collection}: a document without a unique _key"
                    )
                seen.add(key)
                undeclared.update(
                    f"{collection}.{path}"
                    for path in TenantExportEngine.undeclared_reference_paths(collection, document)
                )
        foreign_edges = sorted(set(archive.edges) - TenantExportEngine.IMPORTABLE_EDGES)
        if foreign_edges:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                "the archive carries edge collections a tenant import does not write",
                entries=foreign_edges,
            )
        for name, edges in archive.edges.items():
            for row in edges:
                edge: dict[str, Any] = row
                if not isinstance(edge.get("_from"), str) or not isinstance(edge.get("_to"), str):
                    raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{name}: an edge without _from/_to")
                fields: list[str] = list(edge)
                undeclared.update(
                    f"{name}.{field}"
                    for field in fields
                    if field[:1] != "_"
                    and TenantExportEngine.looks_like_reference(field)
                    and field != "tenant_key"
                    and field not in TenantExportEngine.EDGE_KEY_ATTRIBUTES
                )
        if undeclared:
            raise TenantArchiveError(
                "IMPORT_UNDECLARED_REFERENCE",
                "the archive carries reference fields this installation does not know how to rewrite",
                entries=sorted(undeclared),
            )

    def validate_documents(self) -> None:
        """Apply every ownership and rewrite rule to every row and edge, writing nothing (SEC-001/-002/-004).

        Run before the new tenant is founded: an archive that would fail half-way is
        refused as a whole. Catalogue rows count as absent here — this pass checks what
        the archive *claims*, the catalogue check is :meth:`catalogue_needs`.
        """
        for collection, documents in self._archive.collections.items():
            for row in documents:
                document: dict[str, Any] = row
                self._check_ownership(collection, document)
                self.remap_document(collection, document, catalogue={})
        for name, edges in self._archive.edges.items():
            for row in edges:
                edge: dict[str, Any] = row
                self.remap_edge(name, edge, catalogue={}, dry_run=True)
        self.nulled_references = 0

    def validate_edge_ends(self, declared: Mapping[str, tuple[frozenset[str], frozenset[str]]]) -> None:
        """Refuse an edge with an end in a collection the named graph does not declare for it (F-62).

        *declared* is ``edge collection -> (collections it starts in, collections it ends in)``.
        """
        for name, edges in self._archive.edges.items():
            for row in edges:
                edge: dict[str, Any] = row
                if not ends_are_declared(name, edge, declared):
                    raise _refused_edge(name, edge, "an edge between collections it does not connect")

    def validate_models(
        self,
        *,
        catalogue: Mapping[str, str],
        heartbeat: Callable[[], object] | None = None,
        finish: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        """Refuse an archive whose ``tenant.json`` or written rows the data model does not accept (REQ-056 §12.4).

        F-32: every model :data:`~app.domain.engines.tenant_document_check.DOCUMENT_MODELS` binds to a collection
        must accept each row **as the import writes it** — :meth:`remap_document` with the
        *catalogue* rows found here (the same table the write resolves with: an empty one would clear every catalogue
        reference and refuse valid rows), then *finish* (the service's last touches, an attachment's facts from
        its object). ``tenant.json`` must carry what the founding takes. The refusal (``IMPORT_DOCUMENT_INVALID``)
        lists ``<collection>/<archive key>: <field path>`` — at most 200, never a value. Edges are not
        model-checked (there are no edge models): :meth:`validate_documents` holds them to the importable-edge
        rules. Nothing is written; the archive's rows stay as they are.
        """

        def written(collection: str, document: dict[str, Any]) -> dict[str, Any]:
            row = self.remap_document(collection, document, catalogue=catalogue)
            return finish(collection, row) if finish is not None else row

        try:
            findings = archive_findings(
                self._archive.tenant, self._archive.collections, written=written, heartbeat=heartbeat
            )
        finally:
            self.nulled_references = 0  # a dry pass: the write counts its own clearings
        if findings:
            raise TenantArchiveError(DOCUMENT_INVALID, DOCUMENT_INVALID_MESSAGE, entries=findings)

    def _check_ownership(self, collection: str, document: dict[str, Any]) -> None:
        """The row belongs to the source tenant by its own key or through a parent row of the archive."""
        entry = self._entries.get(collection)
        if entry is None:
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", f"{collection}: not a collection of a tenant")
        self._check_plan_travels(entry, document)
        if collection == "phase_transition_rules":
            self._check_second_phase_travels(document)
        claimed = document.get(entry.tenant_field)
        # The life cycle, a phase or a target of a species has no owner of its own: the species has to be in the
        # archive, whatever the row claims (F-62).
        if claimed == self._source and not entry.only_through_parents:
            return
        if claimed not in (None, ""):
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive carries a row of another tenant")
        for parent in entry.parents:
            value = document.get(parent.field)
            where: dict[str, Any] = dict(parent.where)
            if (
                isinstance(value, str)
                and value in self._table(parent.collection)
                and all(document.get(name) == expected for name, expected in where.items())
            ):
                return
        raise TenantArchiveError(
            "IMPORT_FORMAT_UNSUPPORTED",
            f"{collection}: a row that belongs to no tenant of the archive (no tenant key, no parent row)",
            entries=[f"{collection}/{document.get('_key')}"],
        )

    def _check_plan_travels(self, entry: TenantErasureEntry, document: dict[str, Any]) -> None:
        """A part of a plan needs its plan in the archive (F-61), and what a species grows by needs the species (F-62).

        The readers select the parts by the plan alone, so a part under a shared plan of the target would show up in
        every garden there; a phase under a shared species likewise. An export cannot write one: a plan is deleted
        together with its parts.
        """
        for parent in entry.parents:
            plan_key = document.get(parent.field)
            if parent.collection in self._hybrid and plan_key and not self._carries(parent.collection, plan_key):
                raise TenantArchiveError(
                    "IMPORT_FORMAT_UNSUPPORTED",
                    f"{entry.collection}: a row whose parent in {parent.collection} is not in the archive",
                    entries=[f"{entry.collection}/{document.get('_key')}"],
                )

    def _check_second_phase_travels(self, rule: dict[str, Any]) -> None:
        """A transition rule ends at a phase of the archive too (F-62); the export leaves out one that does not."""
        target = rule.get("to_phase_key")
        if target and not self._carries("growth_phases", target):
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                "phase_transition_rules: a rule to a phase that is not in the archive",
                entries=[f"phase_transition_rules/{rule.get('_key')}"],
            )

    def _carries(self, collection: str, key: object) -> bool:
        """Whether *key* - a value of an untrusted archive, of any type - is a row of *collection* in it."""
        return isinstance(key, str) and key in self._table(collection)

    def catalogue_requirements(self) -> dict[str, set[str]]:
        """Every global catalogue row the archive points at and cannot do without: ``collection -> keys``.

        The service looks these up by name; one without a place here refuses the archive (F-56). A view of
        the first half of :meth:`catalogue_needs`, which walks the whole archive - a caller that needs both halves
        takes :meth:`catalogue_needs` once.
        """
        return self.catalogue_needs()[0]

    def catalogue_needs(self) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
        """``(catalogue_requirements, optional_catalogue_requirements)`` from one pass over the archive (D7).

        The one derivation: :meth:`catalogue_requirements` and :meth:`optional_catalogue_requirements` are views of
        its halves, each of which walks the whole archive - a caller that needs both takes this once.
        """
        return self._catalogue_needs()

    def optional_catalogue_requirements(self) -> dict[str, set[str]]:
        """The catalogue rows only *provenance* references point at: resolved like the others, never refusing.

        They are looked up by name as well; one without a place here is cleared by :meth:`remap_document` and counted
        in ``nulled_references`` (#2528). A view of the second half of :meth:`catalogue_needs` - a caller that needs
        both halves takes that once.
        """
        return self.catalogue_needs()[1]

    def _catalogue_needs(self) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
        """``(refusing, optional)`` catalogue keys of every row and edge of the archive."""
        needed: dict[str, set[str]] = {}
        optional: dict[str, set[str]] = {}
        for collection, documents in self._archive.collections.items():
            for row in documents:
                document: dict[str, Any] = row
                for reference, value, holder in TenantExportEngine.references_in(collection, document):
                    self._require_catalogue(
                        optional if self._is_cleared(reference) else needed, reference, value, holder
                    )
        for name, edges in self._archive.edges.items():
            for row in edges:
                edge: dict[str, Any] = row
                for end in ("_from", "_to"):
                    document_id: str = str(edge[end])
                    collection, _, key = document_id.partition("/")
                    if collection in self._catalogues or (
                        collection in self._hybrid and key not in self._table(collection)
                    ):
                        (optional if self._is_left_out(name, end) else needed).setdefault(collection, set()).add(key)
        return needed, optional

    def _is_cleared(self, reference: TenantReference) -> bool:
        """Whether a reference without a place here is emptied instead of refusing the archive."""
        settled = (self._archive.source_migration or "") >= _HISTORY_SETTLED_SINCE
        return reference.provenance or (reference.whole_object and not settled)

    @staticmethod
    def _is_left_out(edge_collection: str, end: str) -> bool:
        """Whether an edge whose *end* has no place here is dropped instead of refusing the archive."""
        origin = end == "_to" and edge_collection in TenantExportEngine.PROVENANCE_EDGES
        return origin or edge_collection in TenantExportEngine.SEEDED_ONTO_OWN_ROWS

    def dependants(
        self, rows: Collection[tuple[str, str]], *, missing: Collection[tuple[str, str]] = ()
    ) -> dict[tuple[str, str], set[str]]:
        """``(collection, archive key) -> ids`` of the garden's records that keep the import from doing without (F-57).

        Another pass over the archive, so only for a refusal. A record counts once however often it names the row, and
        an edge counts as the record at its other end when the archive carries that one: two catalogue rows tied to
        each other are none of the garden's. References that never refuse do not count, and those of a past record
        not for a row that is *missing* (#3510).
        """
        found: dict[tuple[str, str], set[str]] = {row: set() for row in rows}
        for row, record, past in self._dependencies(set(rows)):
            if record is not None and not (past and row in missing):
                found[row].add(record)
        return found

    def emptied_in_the_past(self, missing: Collection[tuple[str, str]]) -> dict[tuple[str, str], set[str]]:
        """Of the rows *missing* here those only past records refer to, each with the ids of these records (#3510)."""
        rows = {row for row in missing if row[0] in PAST_CATALOGUES}
        found: dict[tuple[str, str], set[str]] = {row: set() for row in rows}
        needed: set[tuple[str, str]] = set()
        for row, record, past in self._dependencies(rows) if rows else ():
            if record is None or not past:
                needed.add(row)
            else:
                found[row].add(record)
        return {row: records for row, records in found.items() if records and row not in needed}

    def _dependencies(self, wanted: set[tuple[str, str]]) -> Iterator[tuple[tuple[str, str], str | None, bool]]:
        """``(row, record, past)`` of every reference to one of *wanted* that may refuse the archive.

        *record* is ``None`` for an edge whose other end is none of the garden's records.
        """
        past = GardenPast(self._archive)
        for collection, documents in self._archive.collections.items():
            for row in documents:
                document: dict[str, Any] = row
                for path, reference, value, holder in TenantExportEngine.located_references_in(collection, document):
                    if self._is_cleared(reference):
                        continue
                    for target in TenantExportEngine.targets_of(reference, holder):
                        if (target, value) in wanted:
                            is_past = past.may_lose_field(collection, path, document)
                            yield (target, value), f"{collection}/{document['_key']}", is_past
        for name, edges in self._archive.edges.items():
            for row in edges:
                edge: dict[str, Any] = row
                for end, other in (("_from", "_to"), ("_to", "_from")):
                    document_id: str = str(edge[end])
                    collection, _, key = document_id.partition("/")
                    if (collection, key) not in wanted or self._is_left_out(name, end):
                        continue
                    other_id: str = str(edge[other])
                    other_collection, _, other_key = other_id.partition("/")
                    carried = self._new_key(other_collection, other_key) is not None
                    yield (
                        (collection, key),
                        other_id if carried else None,
                        carried and past.may_lose_edge(name, end, other_id),
                    )

    def _table(self, collection: str) -> dict[str, str]:
        return self.mapping.get(collection, {})

    def _require_catalogue(
        self, needed: dict[str, set[str]], reference: TenantReference, value: str, holder: dict[str, Any]
    ) -> None:
        capable = TenantExportEngine.catalogue_targets(reference, holder)
        targets = TenantExportEngine.targets_of(reference, holder)
        if capable and not any(value in self._table(target) for target in targets):
            needed.setdefault("|".join(capable), set()).add(value)

    # ── rewriting ──────────────────────────────────────────────────────

    def remap_document(
        self, collection: str, document: dict[str, Any], *, catalogue: Mapping[str, str]
    ) -> dict[str, Any]:
        """The document as the target stores it: new ``_key``, every declared reference rewritten.

        ``catalogue`` holds ``"<collection>/<archive key>" -> "<key here>"`` of every shared catalogue row the
        service found here by name (:class:`~app.domain.engines.tenant_catalogue_names.CatalogueResolver`). A
        reference it does not hold is cleared: a key of the archive never stays in a written row.
        """
        old_key = str(document["_key"])
        # A deep copy: ``archive_document`` copies the top level only, and the rewrite below assigns into nested
        # objects (``plan.underlay.attachment_key``, ``fertilizers_used.*``). The validation pass runs on the same
        # archive rows as the write pass, so a nested key rewritten in place was a *new* key the second pass could
        # no longer map - and cleared (found with the site plan's underlay, REQ-053 WP 7.14).
        rewritten = copy.deepcopy(archive_document(document, collection=collection))
        rewritten["_key"] = self.mapping[collection][old_key]
        references = TenantExportEngine.references_of(collection)
        for path, reference in references.items():
            dotted: str = path
            segments: list[str] = dotted.split(".")
            self._rewrite_path(rewritten, segments, reference, rewritten, catalogue)
            # Only a reference that was there: an archive's own ``null`` stays one and meets the model check.
            if document.get(dotted) and rewritten.get(dotted) is None:
                rewritten[dotted] = emptied_value(collection, dotted)
        if collection == "sites":
            _drop_unresolved_underlay(rewritten)
        if collection == "tasks":
            _fill_reminder_type(rewritten)
            _rename_plan_task(rewritten, document.get("planting_run_key"))
        if collection == "species" and (self._archive.source_migration or "") < _TOXICITY_UNKNOWN_SINCE:
            _forget_unsourced_all_clear(rewritten)
        entry = self._entries.get(collection)
        if entry is not None and entry.tenant_field in rewritten:
            # SEC-001 — whatever the archive said, a row the import writes is the new tenant's.
            rewritten[entry.tenant_field] = self._target
        elif entry is not None and not entry.parents:
            rewritten[entry.tenant_field] = self._target
        return rewritten

    def remap_edge(
        self, name: str, edge: dict[str, Any], *, catalogue: Mapping[str, str], dry_run: bool = False
    ) -> dict[str, Any] | None:
        """The edge of collection *name* with both ends rewritten, or ``None`` when an end has no place in the target.

        Refuses (SEC-002) an edge none of whose ends is a row of the archive or the tenant itself:
        such an edge relates rows the tenant does not own. Between a species and what it grows by, both ends have to
        be rows of the archive (:attr:`TenantExportEngine.OWN_SPECIES_EDGES`, F-62).
        """
        self._check_own_species_edge(name, edge)
        if not any(self._owned_end(str(edge.get(end, ""))) for end in ("_from", "_to")):
            raise _refused_edge(name, edge, "an edge between rows that are not the tenant's")
        if not self._owned_end(str(edge["_from"])) and name not in TenantExportEngine.FROM_A_SHARED_ROW:
            if name not in TenantExportEngine.SEEDED_ONTO_OWN_ROWS:
                raise _refused_edge(name, edge, "an edge that starts at a row the archive does not bring")
            if not dry_run:
                self.nulled_references += 1
            return None
        if dry_run:
            if "tenant_key" in edge:
                self._rewrite_tenant(edge["tenant_key"])
            return None
        if self._names_a_foreign_step(edge):
            self.nulled_references += 1
            return None
        ends: dict[str, str] = {}
        for end in ("_from", "_to"):
            resolved = self._resolve_id(str(edge[end]), catalogue)
            if resolved is None:
                self.nulled_references += 1
                return None
            ends[end] = resolved
        rewritten = {name: value for name, value in edge.items() if name not in ("_id", "_rev", "_key", "_from", "_to")}
        rewritten.update(ends)
        if "tenant_key" in rewritten:
            self._rewrite_tenant(rewritten["tenant_key"])
            rewritten["tenant_key"] = self._target
        for attribute, collection in TenantExportEngine.EDGE_KEY_ATTRIBUTES.items():
            if attribute in rewritten:
                # Empty rather than gone when the row is not in the archive: an edge without the attribute is the
                # clonal-pup spawn's (``has_clonal_pup``).
                rewritten[attribute] = self._new_key(collection, str(rewritten[attribute])) or ""
        return rewritten

    def _check_own_species_edge(self, name: str, edge: dict[str, Any]) -> None:
        """Both ends of an edge between a species and what it grows by are rows of the archive (F-62)."""
        expected = TenantExportEngine.OWN_SPECIES_EDGES.get(name)
        if expected is None:
            return
        source: str = str(edge.get("_from", ""))
        target: str = str(edge.get("_to", ""))
        from_carried, to_carried = self._carried_end(source, expected[0]), self._carried_end(target, expected[1])
        if from_carried and to_carried:
            return
        if expected[0] == "species" and from_carried and target.startswith(f"{expected[1]}/"):
            # An archive from before F-62 carries this edge of an own species but not the row behind it.
            raise TenantArchiveError(
                "IMPORT_FORMAT_OUTDATED",
                "The archive leaves out what a species of its garden grows by. Export the garden again.",
            )
        raise _refused_edge(name, edge, "an edge to a row that is not in the archive")

    def _carried_end(self, document_id: str, wanted: str) -> bool:
        """Whether *document_id* is a row of the collection *wanted* that the archive brings along."""
        collection, _, key = document_id.partition("/")
        return collection == wanted and key in self._table(wanted)

    def _names_a_foreign_step(self, edge: dict[str, Any]) -> bool:
        """A plan of the archive whose step is not in it (F-61).

        A step belongs to exactly one plan, so a row of the target under that key is another garden's step. An archive
        written before F-61 has such edges: the steps of a garden's own plan copy carried no owner and stayed behind.
        """
        plan, _, plan_key = str(edge["_from"]).partition("/")
        step, _, step_key = str(edge["_to"]).partition("/")
        return (
            (plan, step) == ("workflow_templates", "task_templates")
            and plan_key in self._table(plan)
            and step_key not in self._table(step)
        )

    def _owned_end(self, document_id: str) -> bool:
        collection, _, key = document_id.partition("/")
        if collection == "tenants":
            return key == self._source
        return self._new_key(collection, key) is not None

    def _new_key(self, collection: str, key: str) -> str | None:
        """The target's key of an edge end; the end ``plant_instances/<run key>`` of a run's history is the run's."""
        mapped = self._table(collection).get(key)
        if mapped is None and collection == RUN_HISTORY_OWNER:
            return self._table("planting_runs").get(key)
        return mapped

    def rewrite_storage_key(self, value: str) -> str:
        """``t/<source>/…`` → ``t/<new>/…``; anything else (or a ``..`` / empty segment) refuses (SEC-004)."""
        prefix = f"t/{self._source}/"
        tail = value[len(prefix) :] if value.startswith(prefix) else ""
        if not tail or any(segment in ("", ".", "..") for segment in tail.split("/")):
            raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "an object key outside the source tenant's namespace")
        return f"t/{self._target}/{tail}"

    # ── internals ──────────────────────────────────────────────────────

    def _rewrite_path(
        self,
        node: Any,
        segments: list[str],
        reference: TenantReference,
        document: dict[str, Any],
        catalogue: Mapping[str, str],
    ) -> None:
        if isinstance(node, list):
            for item in node:
                self._rewrite_path(item, segments, reference, document, catalogue)
            return
        if not isinstance(node, dict) or segments[0] not in node:
            return
        head, rest = segments[0], segments[1:]
        whole = reference.whole_object and len(rest) == 1
        if rest and not whole:
            self._rewrite_path(node[head], rest, reference, document, catalogue)
            return

        def rewritten(value: Any) -> Any:
            if whole:
                return self._rewrite_object(value, rest[0], reference, catalogue)
            return self._rewrite_value(value, reference, document, catalogue)

        value = node[head]
        if isinstance(value, list):
            kept = [rewritten(item) for item in value]
            node[head] = [item for item in kept if item is not _CLEARED]
        else:
            result = rewritten(value)
            node[head] = None if result is _CLEARED else result

    def _rewrite_object(self, value: Any, field: str, reference: TenantReference, catalogue: Mapping[str, str]) -> Any:
        """An object that names its target (F-61) with its key rewritten, or cleared as a whole."""
        if not isinstance(value, dict) or field not in value:
            return value
        key = self._rewrite_value(value[field], reference, value, catalogue)
        return _CLEARED if key is _CLEARED else {**value, field: key}

    def _rewrite_value(
        self, value: Any, reference: TenantReference, holder: dict[str, Any], catalogue: Mapping[str, str]
    ) -> Any:
        if not isinstance(value, str) or not value:
            return value
        kind = reference.kind
        if kind == "opaque":
            return value
        if kind == "tenant":
            return self._rewrite_tenant(value)
        if kind == "account":
            if value.startswith("anon2_"):
                # PRIV-238: a second-generation pseudonym is bound to the tenant that wrote it; carried
                # into another tenant it would link rows across tenants, so it becomes the marker.
                return ANONYMIZED_ACCOUNT
            if is_tombstone_or_pseudonym(value):
                return value
            return self._members.get(value, ANONYMIZED_ACCOUNT)
        text: str = value
        if kind == "storage":
            return self.rewrite_storage_key(text)
        if kind == "attachment":
            if "/" in text:
                return self.rewrite_storage_key(value)
            return self._internal(value, ("attachments",), catalogue, required=reference.required)
        targets = TenantExportEngine.targets_of(reference, holder)
        if not targets:
            self.nulled_references += 1
            return _CLEARED
        return self._internal(value, targets, catalogue)

    def _internal(
        self, value: str, targets: tuple[str, ...], catalogue: Mapping[str, str], *, required: bool = False
    ) -> Any:
        for target in targets:
            mapped = self.mapping.get(target, {}).get(value)
            if mapped is not None:
                return mapped
        for target in targets:
            here = catalogue.get(f"{target}/{value}")
            if here is not None:
                return here
        self.nulled_references += 1
        return self._key_factory() if required else _CLEARED

    def _rewrite_tenant(self, value: Any) -> Any:
        if value in (None, ""):
            return value
        if value == self._source:
            return self._target
        raise TenantArchiveError("IMPORT_FORMAT_UNSUPPORTED", "the archive carries a row of another tenant")

    def _resolve_id(self, document_id: str, catalogue: Mapping[str, str]) -> str | None:
        collection, _, key = document_id.partition("/")
        if collection == "tenants":
            return f"tenants/{self._target}" if key == self._source else None
        mapped = self._new_key(collection, key)
        if mapped is not None:
            return f"{collection}/{mapped}"
        here = catalogue.get(document_id)
        return f"{collection}/{here}" if here is not None else None


def ends_are_declared(
    name: str, edge: Mapping[str, Any], declared: Mapping[str, tuple[frozenset[str], frozenset[str]]]
) -> bool:
    """Whether both ends of *edge* lie in the collections *declared* for the edge collection *name*."""
    starts, ends = declared.get(name, (frozenset(), frozenset()))
    source: str = str(edge["_from"])
    target: str = str(edge["_to"])
    return source.partition("/")[0] in starts and target.partition("/")[0] in ends


def _refused_edge(name: str, edge: Mapping[str, Any], why: str) -> TenantArchiveError:
    return TenantArchiveError(
        "IMPORT_FORMAT_UNSUPPORTED", f"{name}: {why}", entries=[f"{edge.get('_from')} -> {edge.get('_to')}"]
    )


def _fill_reminder_type(task: dict[str, Any]) -> None:
    """Type a care task of an archive older than the field (v0117, #3398).

    Archive rows are inserted as they are and no migration runs over them afterwards, so the type a care task's name
    spells is written here once, as v0117 does for stored rows. An unreadable name leaves the row without a type.
    """
    if task.get("category") != TaskCategory.CARE_REMINDER.value or task.get("reminder_type") is not None:
        return
    spelled = reminder_type_spelled_by_name(str(task.get("name") or ""))
    if spelled is not None:
        task["reminder_type"] = spelled.value


def _rename_plan_task(task: dict[str, Any], source_run_key: Any) -> None:
    """Follow the run in the name of a watering-plan task (F-61).

    The generator writes the run's key into the name and reads it back to tell what it already asked for; under the
    old key every open task of a restored run would be asked for a second time.
    """
    run_key, name = task.get("planting_run_key"), task.get("name")
    if isinstance(source_run_key, str) and isinstance(run_key, str) and isinstance(name, str):
        task["name"] = plan_task_name_for_run(name, source_run_key, run_key)


def _forget_unsourced_all_clear(species: dict[str, Any]) -> None:
    """Make the "not toxic" of an archive older than v0121 unknown (REQ-001, #3456).

    No migration runs over imported rows, and an archive does not say whether a ``false`` was researched. A tenant's
    own species never had a way to enter one, so nothing a person stated is lost. ``True`` is kept.
    """
    toxicity = species.get("toxicity")
    if not isinstance(toxicity, dict):
        return
    unsourced = [g for g in ("is_toxic_cats", "is_toxic_dogs", "is_toxic_children") if toxicity.get(g) is False]
    for group in unsourced:
        del toxicity[group]
    if unsourced and toxicity.get("severity") == "none":
        del toxicity["severity"]


def _drop_unresolved_underlay(site: dict[str, Any]) -> None:
    """A site plan whose underlay attachment is not in the archive keeps no underlay (REQ-053 GP-FR-033).

    The reference rewrite clears an attachment key it cannot resolve to ``None``, but the underlay's other fields
    (the calibration, the placement) would stay: ``SiteUnderlay.attachment_key`` is a required string, so such a
    plan could not be read and every read of the tenant's sites would fail. The picture is presentation, so the
    honest import is a plan without one.
    """
    plan = site.get("plan")
    if not isinstance(plan, dict):
        return
    underlay = plan.get("underlay")
    if isinstance(underlay, dict) and not underlay.get("attachment_key"):
        del plan["underlay"]
