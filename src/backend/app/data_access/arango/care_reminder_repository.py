from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.enums import ConfirmAction, ReminderType, TaskCategory, TaskStatus
from app.common.types import CareProfileKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository, FilterTriple, get_all_pages
from app.data_access.arango.care_event_repository import CARE_EVENT_WRITE_COLLECTIONS, write_care_event
from app.data_access.arango.transactions import stream_transaction
from app.domain.interfaces.care_reminder_repository import ICareReminderRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.care_reminder import CareConfirmation, CareProfile

logger = structlog.get_logger()

#: The one predicate for "a stored plant that has no ``CareProfile``" (#1444).
#:
#: **The link is the ``plant_key`` FIELD on the profile document, not the
#: ``has_care_profile`` edge.** Both are written together — since #1292 inside one
#: transaction, by :meth:`ArangoCareReminderRepository.create_linked_profile` — but
#: only the field is ever read
#: back: the lookup is ``get_profile_by_plant_key`` →
#: ``find_one_by_field("plant_key", …)``, and the nightly generator iterates
#: ``get_all_profiles()`` and reads ``profile.plant_key``. Counting through the edge
#: would answer a question nothing acts on — a profile with a lost edge still
#: produces reminders, a profile with an edge and a wrong ``plant_key`` does not.
#:
#: ``removed_on == null`` mirrors the generator, which skips a removed plant's
#: profile (``care_tasks.py``): a removed plant needs no reminder, so counting it as
#: missing would inflate the figure a migration is sized against.
#:
#: Shared as a string rather than duplicated because the audit script, the nightly
#: warning and the later backfill migration must select the SAME population. A
#: second copy is a second answer to "how many plants are affected".
_UNPROFILED_PLANTS = """
FOR plant IN @@plants
  FILTER plant.removed_on == null
  FILTER LENGTH(
    FOR profile IN @@profiles
      FILTER profile.plant_key == plant._key
      LIMIT 1
      RETURN 1
  ) == 0
"""


def unprofiled_plants_by_tenant_aql() -> str:
    """Per-tenant breakdown of plants with no care profile: ``{tenant_key, missing}``.

    Grouped on the plant's own ``tenant_key`` — the plant document is the authority
    on its tenant, the same rule ``generate_due_care_reminders`` follows, because a
    ``CareProfile`` carries no ``tenant_key`` at all. Tenantless plants (the stored
    ``""`` sentinel) collect into their own row instead of being dropped: they are
    invisible to every scoped run and are exactly the rows an audit must not hide.
    """
    return (
        _UNPROFILED_PLANTS
        + """
  COLLECT tenant_key = plant.tenant_key WITH COUNT INTO missing
  SORT missing DESC, tenant_key
  RETURN {tenant_key: tenant_key, missing: missing}
"""
    )


def unprofiled_plant_keys_aql() -> str:
    """The unprofiled plants themselves, capped by ``@limit``, for a manual look.

    Same predicate as the counts above — deliberately, because a listing built from
    a second, slightly different FILTER is how an operator ends up spot-checking a
    population the count never included.
    """
    return (
        _UNPROFILED_PLANTS
        + """
  SORT plant.tenant_key, plant._key
  LIMIT @limit
  RETURN {
    key: plant._key,
    tenant_key: plant.tenant_key,
    instance_id: plant.instance_id,
    plant_name: plant.plant_name,
    planted_on: plant.planted_on,
    created_at: plant.created_at
  }
"""
    )


def unprofiled_plant_count_aql(*, scoped: bool) -> str:
    """Total count of plants with no care profile, optionally bound to one tenant.

    ``scoped`` is keyword-only and has no default so every call site says whether
    it is counting one tenant or the whole installation; a default would make the
    unscoped, cross-tenant read the answer a caller gets by saying nothing.
    """
    tenant_filter = "  FILTER plant.tenant_key == @tenant_key\n" if scoped else ""
    return (
        _UNPROFILED_PLANTS
        + tenant_filter
        + """
  COLLECT WITH COUNT INTO missing
  RETURN missing
"""
    )


class ArangoCareReminderRepository(BaseArangoRepository[CareProfile], ICareReminderRepository):
    _model_cls = CareProfile

    #: A ``None`` on a written ``CareProfile`` means "clear this field" (#1506).
    #:
    #: Inherited as ``False``, this repository merged: :meth:`_update_doc` dumped the
    #: model with ``exclude_none=True``, so a field a writer had set to ``None`` never
    #: reached the payload and the stored value survived an update that meant to clear
    #: it. Measured — ``reset_profile`` could not drop the note it was replacing,
    #: ``DormancyCareActivator.deactivate`` could not drop the winter watering regime,
    #: and v0050 had to clear the learned intervals in a second ``update_fields`` write.
    #:
    #: **Why the flag and not a per-call ``update_fields``.** Every writer of a care
    #: profile builds a *full* model from the stored one before handing it to
    #: :meth:`update_profile`, so none of them can lose a field it never mentioned
    #: (measured 2026-09-18 over all five call sites):
    #:
    #: * ``CareReminderService.update_profile`` — ``CareProfile(**{**stored.model_dump(), **updates})``
    #: * ``CareReminderService.reset_profile`` — ``CareProfile(**{**stored.model_dump(), **presets})``
    #: * ``CareReminderService.confirm_reminder`` (×2, adaptive learning) —
    #:   ``CareProfile(**{**stored.model_dump(), <learned interval>})``
    #: * ``DormancyCareActivator.activate``/``deactivate`` — ``stored.model_copy(update={...})``
    #: * the v0050 repair migration (``_merge``) — recomputed profile plus its
    #:   ``_PRESERVED_FIELDS`` (identity, ``created_at``, the three dormancy fields)
    #:   read off the stored one
    #:
    #: The alternative — each caller routing its nullable fields through
    #: ``update_fields(..., keep_none=True)`` — is the #948 class: a guard opted into
    #: at the call site, which the next writer silently does not opt into. This flag
    #: is a property of the collection, so it cannot drift between siblings.
    #:
    #: Note that full-replace mode is still a *merge* at the storage level: an
    #: attribute the model does not know keeps its stored value either way. What
    #: changes is only that an explicit ``None`` now removes the attribute.
    #:
    #: ``tests/integration/test_care_profile_null_clearing.py`` measures this against
    #: a real server — no double may invent ``keepNull`` semantics — and
    #: ``tests/unit/guards/test_merge_mode_repositories_reject_none_writes.py`` keeps
    #: the repositories that stayed in merge mode honest.
    _update_is_full_replace = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.CARE_PROFILES)
        self._confirmations = BaseArangoRepository[CareConfirmation](db, col.CARE_CONFIRMATIONS, CareConfirmation)

    # ── CareProfile ────────────────────────────────────────────────────

    def get_profile_by_key(self, key: CareProfileKey) -> CareProfile | None:
        return super().get_by_key(key)

    def get_profile_by_plant_key(self, plant_key: str) -> CareProfile | None:
        return self.find_one_by_field("plant_key", plant_key)

    def get_profiles_by_plant_keys(self, plant_keys: Sequence[str]) -> dict[str, CareProfile]:
        if not plant_keys:
            return {}
        query = "FOR doc IN @@col FILTER doc.plant_key IN @keys SORT doc._key DESC RETURN doc"
        bind_vars: dict[str, Any] = {"@col": self._collection_name, "keys": list(plant_keys)}
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        # Of two profiles of one plant the lowest key wins.
        return {doc["plant_key"]: self._wrap(self._from_doc(doc)) for doc in cursor}

    def update_profile(self, key: CareProfileKey, profile: CareProfile) -> CareProfile:
        return super().update(key, profile)

    def get_all_profiles(self) -> list[CareProfile]:
        # System read by design: every profile of every tenant, for the care-reminder beat task
        # (this was an excluded finding of test_tenant_scoped_reads_are_derived; the guard no
        # longer sees it because the read goes through get_all_pages, not a direct get_all).
        # Page by page: the daily care beat task evaluates each one, and a
        # single 10000-row window would silently stop evaluating past it (#2012).
        return get_all_pages(self)

    # ── CareConfirmation ───────────────────────────────────────────────

    def create_confirmation(self, confirmation: CareConfirmation) -> CareConfirmation:
        return self._confirmations.create(confirmation)

    def create_confirmations(self, confirmations: Sequence[CareConfirmation]) -> None:
        self._confirmations.create_many(confirmations)

    def create_confirmation_logged(
        self,
        confirmation: CareConfirmation,
        *,
        profile_key: str,
        plant_key: str,
        event_for: Callable[[str], CareEvent | None],
    ) -> CareConfirmation:
        """The confirmation, its two edges and its care event in ONE stream transaction (REQ-053 GP-FR-106, WP 8.3).

        The confirmation document is inserted first (the database assigns its key), ``event_for`` builds the care
        event from that key, and :func:`write_care_event` stores it with its edges inside the same transaction. Any
        failure aborts all of it. The event carries ``source_ref = care_confirmations/<key>``, the marker the
        unique-sparse index holds, so the backfill and the consistency job see it as already logged.
        """
        data = self._confirmations.insert_payload(confirmation)
        with stream_transaction(
            self._db,
            write=[col.CARE_CONFIRMATIONS, col.CONFIRMS_CARE, *CARE_EVENT_WRITE_COLLECTIONS],
            entity=col.CARE_CONFIRMATIONS,
        ) as transaction:
            written = transaction.collection(col.CARE_CONFIRMATIONS).insert(data, return_new=True)
            inserted = cast(dict[str, Any], written)["new"]
            key = str(inserted["_key"])
            now = self._now()
            if profile_key:
                confirmation_id = f"{col.CARE_CONFIRMATIONS}/{key}"
                transaction.collection(col.CONFIRMS_CARE).insert(
                    {"_from": confirmation_id, "_to": f"{col.CARE_PROFILES}/{profile_key}", "created_at": now}
                )
                transaction.collection(col.CARE_EVENT_FOR).insert(
                    {"_from": confirmation_id, "_to": f"{col.PLANT_INSTANCES}/{plant_key}", "created_at": now}
                )
            event = event_for(key)
            if event is not None:
                write_care_event(transaction, event, now)
        stored: CareConfirmation = self._confirmations._wrap(self._confirmations._from_doc(inserted))  # noqa: SLF001
        return stored

    def find_confirmation_by_completion(
        self, plant_key: str, completion_client_event_id: str
    ) -> CareConfirmation | None:
        found = self._confirmations.find_by_field(
            "plant_key",
            plant_key,
            sort="confirmed_at",
            sort_direction="ASC",
            offset=0,
            limit=1,
            extra_filters=[("completion_client_event_id", "==", completion_client_event_id)],
        )
        return found[0] if found else None

    def get_confirmations_by_plant(
        self,
        plant_key: str,
        reminder_type: ReminderType | None = None,
        limit: int = 50,
    ) -> list[CareConfirmation]:
        """See the interface. An entry that no longer satisfies the model is logged and left out (#1061).

        An answer reads the history only to learn from it; one broken old entry must not refuse every later answer.
        :meth:`get_last_confirmation` decides when care is due and does not pass one over.
        """
        filters: list[FilterTriple] = [("plant_key", "==", plant_key)]
        if reminder_type:
            filters += [("reminder_type", "==", reminder_type.value)]
        docs = self._confirmations._find_docs(  # noqa: SLF001 — its own repository of the confirmations
            filters, sort="confirmed_at", sort_direction="DESC", offset=0, limit=limit
        )
        return list(self._confirmations._wrap_each_or_skip(docs))  # noqa: SLF001

    def get_last_confirmation(
        self,
        plant_key: str,
        reminder_type: ReminderType,
    ) -> CareConfirmation | None:
        results = self._confirmations.find_by_field(
            "plant_key",
            plant_key,
            sort="confirmed_at",
            sort_direction="DESC",
            offset=0,
            limit=1,
            extra_filters=[("reminder_type", "==", reminder_type.value)],
        )
        return results[0] if results else None

    def last_confirmation_key(self, plant_key: str, reminder_type: ReminderType) -> str | None:
        """See the interface."""
        docs = self._confirmations._find_docs(  # noqa: SLF001 - its own repository of the confirmations
            [("plant_key", "==", plant_key), ("reminder_type", "==", reminder_type.value)],
            sort="confirmed_at",
            sort_direction="DESC",
            offset=0,
            limit=1,
        )
        return str(docs[0]["_key"]) if docs else None

    def was_confirmed_since(self, plant_key: str, reminder_type: ReminderType, since: datetime) -> bool:
        """See the interface. An existence query: no page a run of snoozes could push the confirmation out of."""
        cursor = cast(
            Cursor,
            self._db.aql.execute(
                f"FOR doc IN {col.CARE_CONFIRMATIONS} "
                "FILTER doc.plant_key == @plant_key AND doc.reminder_type == @reminder_type "
                "AND doc.action == @confirmed "
                "AND DATE_TIMESTAMP(doc.confirmed_at) >= DATE_TIMESTAMP(@since) "
                "LIMIT 1 RETURN true",
                bind_vars={
                    "plant_key": plant_key,
                    "reminder_type": reminder_type.value,
                    "confirmed": ConfirmAction.CONFIRMED.value,
                    "since": since.isoformat(),
                },
            ),
        )
        return next(cursor, None) is not None

    # ── Unprofiled plants (#1444) ──────────────────────────────────────

    def count_plants_without_profile(self, *, tenant_key: str | None) -> int:
        """Count non-removed plants that have no ``CareProfile`` (#1444).

        ``tenant_key`` is keyword-only and has no default. ``None`` means "the whole
        installation", which is what the nightly beat run needs, and the empty string
        is refused rather than read as ``None``: the sentinel that a tenantless caller
        would pass by accident must not silently become a cross-tenant read (SEC-B4).

        The population is the one the nightly generator can never see. It iterates
        stored profiles, so a plant without one is not "skipped" — it is absent from
        the iteration, and no counter in that task was reached by it.
        """
        if tenant_key is not None:
            self._require_tenant_key(tenant_key, "count_plants_without_profile")
        bind_vars: dict = {"@plants": col.PLANT_INSTANCES, "@profiles": col.CARE_PROFILES}
        if tenant_key is not None:
            bind_vars["tenant_key"] = tenant_key
        cursor = self._db.aql.execute(
            unprofiled_plant_count_aql(scoped=tenant_key is not None),
            bind_vars=bind_vars,
        )
        return int(next(cursor, 0) or 0)

    # ── Dashboard count (REQ-009) ──────────────────────────────────────

    def count_due_on(self, tenant_key: str, today: date) -> int:
        """Count care reminders actionable for ``tenant_key`` on ``today``.

        Care reminders are not stored as standalone documents — a ``CareProfile``
        carries no ``tenant_key`` or ``due_date``, and the live reminder view is
        computed on the fly. Their *persisted, tenant-scoped, due-dated* form is a
        care-reminder ``Task`` (``category == care_reminder``), created by the
        care-reminder engine/service. This count therefore reads the tenant's open
        care-reminder tasks that are due today **or overdue** (``due_date <=
        today``), matching REQ-009 R3 (a single care count, so overdue is
        included).

        The tasks collection is bound via ``@@tasks`` (never interpolated) and
        filtered on ``tenant_key``; the empty-tenant sentinel is rejected up-front
        (SEC-B4). ``due_date`` is a datetime stored as an ISO string, compared on
        its ten-character calendar-date prefix so the count is timezone-offset
        agnostic; null due dates are excluded. Orphaned plant tasks (removed or
        missing plant) are excluded to match the user-facing queue.
        """
        self._require_tenant_key(tenant_key, "count_due_on")
        query = """
        RETURN LENGTH(
          FOR doc IN @@tasks
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category == @care_category
            FILTER doc.status IN @open_statuses
            FILTER doc.due_date != null
            FILTER LEFT(doc.due_date, 10) <= @today
            LET _plant = doc.entity_type == 'plant_instance'
              ? DOCUMENT(CONCAT(@plant_col, '/', doc.entity_key))
              : null
            FILTER doc.entity_type != 'plant_instance'
              OR (_plant != null AND _plant.removed_on == null)
            RETURN 1
        )
        """
        bind_vars = {
            "@tasks": col.TASKS,
            "tenant_key": tenant_key,
            "care_category": TaskCategory.CARE_REMINDER.value,
            "open_statuses": [TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value],
            "today": today.isoformat(),
            "plant_col": col.PLANT_INSTANCES,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    # ── Edge operations ────────────────────────────────────────────────

    def create_linked_profile(self, profile: CareProfile, plant_key: str) -> CareProfile:
        """Insert the profile document **and** its ``has_care_profile`` edge atomically.

        The single writer of a care profile, and the reason it is single (#1292).
        The pair used to be two calls — ``create_profile`` then ``create_profile_edge``
        — and between them the document was committed, indexed and readable while
        nothing linked it yet. ``get_profile_by_plant_key`` reads the ``plant_key``
        *field*, which carries no unique index, so any concurrent caller landing in
        that window answered with a document that a moment later was deleted again
        as a lost racer's orphan. Measured on 2026-09-16 in the required
        ``Integration tests (ArangoDB)`` lane of PR #1498: four racers, three
        answering ``11772`` and one answering ``11770``, with the surviving edge and
        the surviving document both being ``11772``.

        A **stream transaction** closes the window rather than narrowing it. Both
        inserts go through one transaction handle and nothing is visible to another
        connection until the commit, so there is no instant at which an unlinked
        care profile exists for anyone to read. Measured against ArangoDB 3.12.8: a
        second connection querying ``plant_key`` between the two inserts sees ``[]``,
        and an aborted transaction leaves no document behind — which is why the
        loser has nothing to clean up any more.

        A rejection from the unique ``_from`` index on ``has_care_profile`` reaches
        the caller as :class:`DuplicateError` (``1210``, the winner already
        committed) or :class:`WriteConflictError` (``1200``, the winner is still
        open — measured as ``timeout waiting to lock key``), typed by
        ``stream_transaction`` (REQ-053 WP 1.2) with the same ``1210``/``1200``
        verdict the non-transactional paths get from
        :meth:`BaseArangoRepository._mapped_insert_error`. ``CareReminderService``
        resolves either by re-reading the edge.
        """
        # This create does not go through ``BaseArangoRepository.create``, so the two
        # things that method does for every other insert have to be invoked by hand:
        # the declared foreign-reference ownership check (#948 — ``create_profile``
        # inherited it and the first draft of this method silently dropped it), and
        # the validate-and-stamp preamble.
        self._verify_owned_references(profile)
        data = self._insert_payload(profile)
        edge_from = f"{col.PLANT_INSTANCES}/{plant_key}"

        # Commit-once, abort-on-anything, typed conflicts (insert *and* commit) and
        # the time budget all live in ``stream_transaction`` (REQ-053 WP 1.2); this
        # method only says what to write. The handle is named ``transaction`` because
        # the write-route detector pins this method's sink by receiver name
        # (``test_write_route_gates.py``, ``_CARE_PROFILE_SINKS``).
        with stream_transaction(
            self._db, write=[col.CARE_PROFILES, col.HAS_CARE_PROFILE], entity=col.HAS_CARE_PROFILE
        ) as transaction:
            # The ``cast`` is deliberately a SEPARATE statement rather than a
            # wrapper around the call: the driver types every write as
            # "dict | AsyncJob | BatchJob | bool" (a union only the batch/async
            # executors can produce, while this repository holds a synchronous
            # ``StandardDatabase``), but wrapping the call in ``cast(...)`` nests
            # it one level deeper than the edge insert below, and the write-route
            # detector walks breadth-first and records the FIRST sink it reaches
            # per function. Written as a wrapper, the sink this method is pinned
            # by in ``test_write_route_gates.py`` silently became the edge insert.
            written = transaction.collection(col.CARE_PROFILES).insert(data, return_new=True)
            inserted = cast(dict[str, Any], written)
            edge_data = {
                "_from": edge_from,
                "_to": f"{col.CARE_PROFILES}/{inserted['new']['_key']}",
                "created_at": self._now(),
            }
            transaction.collection(col.HAS_CARE_PROFILE).insert(edge_data)
        stored: CareProfile = self._wrap(self._from_doc(inserted["new"]))
        return stored

    def get_linked_profile(self, plant_key: str) -> CareProfile | None:
        """Return the profile reachable from *plant_key* over ``has_care_profile``.

        Deliberately **not** the same lookup as :meth:`get_profile_by_plant_key`,
        which reads the ``plant_key`` field — a field carrying no unique index, so
        it cannot say which of two documents is the linked one. The edge can: its
        ``_from`` index is unique (``collections.py``), which is precisely what
        makes "one care profile per plant" an enforced invariant rather than a
        convention. After a lost creation race the field query may see both the
        winner's and the loser's document and answer with either; this one answers
        with the winner or with ``None``.
        """
        edges = self.get_edges(col.HAS_CARE_PROFILE, f"{col.PLANT_INSTANCES}/{plant_key}")
        if not edges:
            return None
        profile_id = edges[0]["edge"]["_to"]
        return self.get_profile_by_key(profile_id.split("/", 1)[-1])

    def create_confirmation_edges(
        self,
        confirmation_key: str,
        profile_key: str,
        plant_key: str,
    ) -> None:
        confirmation_id = f"{col.CARE_CONFIRMATIONS}/{confirmation_key}"
        profile_id = f"{col.CARE_PROFILES}/{profile_key}"
        plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
        self.create_edge(col.CONFIRMS_CARE, confirmation_id, profile_id)
        self.create_edge(col.CARE_EVENT_FOR, confirmation_id, plant_id)
