"""ArangoDB repository for notifications."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, ArangoServerError
from pydantic import BaseModel

from app.common.enums import TaskStatus
from app.common.exceptions import NotFoundError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.conflicts import DOCUMENT_NOT_FOUND, conflict_error_for
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.models.notification import (
    CARE_CONFIRM_ACTIONS,
    CARE_TYPE_PREFIX,
    DUE_DATE_SHAPE,
    WATERING_REMINDER_GROUP_PREFIX,
    WATERING_REMINDER_TYPE,
    Notification,
    NotificationStatus,
)

# Collection constants
NOTIFICATIONS = "notifications"

#: The instant R-48 counts from, as ``since``: ``read_at``, or ``created_at`` when nobody read the row. ``null``
#: unless it is a readable date string; a bare number is no time stamp this application ever wrote.
_RETENTION_CLOCK = (
    "LET stamp = doc.read_at != null ? doc.read_at : doc.created_at "
    "LET since = IS_STRING(stamp) ? DATE_TIMESTAMP(stamp) : null "
)

#: Task statuses after which a task's notification no longer stands for anything open.
_FINISHED_TASK_STATUSES = (TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value, TaskStatus.FAILED.value)


@contextmanager
def _held_row_as_conflict() -> Iterator[None]:
    """A row another transaction holds is a :class:`WriteConflictError`, never a 500.

    A completion holds the rows it closes until it commits (F-9), and the reader may tap one of them meanwhile.
    """
    try:
        yield
    except AQLQueryExecuteError as exc:
        mapped = conflict_error_for(exc, entity=NOTIFICATIONS)
        if mapped is None:
            raise
        raise mapped from exc


class ArangoNotificationRepository(BaseArangoRepository[Notification], INotificationRepository):
    """ArangoDB-backed notification repository."""

    _model_cls = Notification
    #: Every row belongs to exactly one tenant; a base list read without a
    #: ``tenant_key`` (or an explicit ``all_tenants=True``) raises (MT-023, #2119).
    is_tenant_scoped = True

    #: Full-replace null semantics for ``notifications`` (#1516).
    #:
    #: ``NotificationPropagationService._update_single`` nulls ``read_at`` and
    #: ``acted_at`` under ``reset_read`` so a notification that announces a new, due
    #: occurrence re-surfaces in the badge (#769, #3397). In the inherited merge mode both
    #: were dropped and the row stayed read — the re-surfacing never happened.
    #:
    #: **The one full-model writer starts from the stored notification**, so it
    #: cannot lose a field it never mentioned (re-measured 2026-11-26 over every
    #: ``update`` on this repository; a second writer, the overdue escalation's
    #: stamp in ``NotificationEngine.escalate_overdue``, became the partial
    #: ``claim_escalation_level`` in ADR-008 F-8):
    #:
    #: * ``NotificationPropagationService._update_single`` — ``_safe_lookup`` then
    #:   attribute assignment on the loaded row.
    #:
    #: ``mark_read``/``mark_acted`` write their fields only (:meth:`_stamp`); ``claim_escalation_level`` and the
    #: care-confirmation claim are hand-written AQL ``UPDATE ... WITH`` statements and set their field explicitly;
    #: every other engine path only ``create``s.
    _update_is_full_replace = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, NOTIFICATIONS)

    def _to_notification(self, doc: dict) -> Notification:
        """Convert ArangoDB document to Notification model."""
        return Notification(**self._from_doc(doc))

    def _insert_payload(self, model: BaseModel, *, default_now_fields: tuple[str, ...] = ()) -> dict[str, Any]:
        """Keep the key the engine gave the notification: the channels announced it before the row exists (#3466)."""
        data = super()._insert_payload(model, default_now_fields=default_now_fields)
        if isinstance(model, Notification) and model.key:
            data["_key"] = model.key
        return data

    # ── CRUD ──────────────────────────────────────────────────────────

    def create(self, model: Notification, *, default_now_fields: tuple[str, ...] = ()) -> Notification:
        """Insert a notification — never one without a recipient (MT-045.8, #2144).

        Every reader is per user (``doc.user_key == @user_key``): a row with an empty
        ``user_key`` lands in no inbox, and was readable and actionable by key for every
        member of the tenant until the readers failed closed. There is no tenant
        broadcast; the one choke point all five writers pass refuses the shape.
        """
        if not model.user_key:
            raise ValueError("A notification needs a recipient (user_key); there is no tenant broadcast.")
        return super().create(model, default_now_fields=default_now_fields)

    def get(self, key: str) -> Notification | None:
        return super().get_by_key(key)

    def stored_recipient(self, key: str) -> str | None:
        doc = self._get_doc(key)
        return None if doc is None else str(doc.get("user_key") or "")

    def update(self, key: str, model: Notification) -> Notification:
        """Rewrite a notification from a full model — except its ``escalation_level`` (#3135).

        The level is owned by two conditional statements, :meth:`claim_escalation_level`
        and :meth:`reset_escalation_level`. The one full-model writer
        (``NotificationPropagationService._update_single``) read the row before it
        writes and compares no ``_rev``; writing the level it read would undo a claim
        that landed in between, and the level would be sent a second time. Left out
        of the write, the stored level stays as it is at write time.
        """
        if self._verify_references_on_update:
            self._verify_changed_owned_references(key, model)
        return cast(Notification, self._wrap(self._update_doc(key, model, untouched=("escalation_level",))))

    # ── Queries ───────────────────────────────────────────────────────

    def list_for_user(
        self,
        user_key: str,
        tenant_key: str | None = None,
        status: NotificationStatus | None = None,
        notification_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Notification]:
        """List notifications for a user, sorted by created_at DESC.

        Supports optional filtering by tenant, status (for unread_only),
        and notification type.
        """
        filters = ["doc.user_key == @user_key"]
        bind_vars: dict = {
            "user_key": user_key,
            "limit": limit,
            "offset": offset,
        }

        if tenant_key is not None:
            filters.append("doc.tenant_key == @tenant_key")
            bind_vars["tenant_key"] = tenant_key

        if status is not None:
            # For unread_only: status=DELIVERED means read_at IS NULL
            filters.append("doc.read_at == null")

        if notification_type is not None:
            filters.append("doc.notification_type == @notification_type")
            bind_vars["notification_type"] = notification_type

        filter_clause = " AND ".join(filters)

        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER {filter_clause} "
            f"SORT DATE_TIMESTAMP(doc.created_at) DESC "
            f"LIMIT @offset, @limit "
            f"RETURN doc"
        )

        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._to_notification(doc) for doc in cursor]

    def list_for_user_since(
        self,
        user_key: str,
        since: datetime,
        limit: int = 100,
    ) -> list[Notification]:
        """List a user's notifications created at/after ``since``, newest first.

        Used by the daily email digest (REQ-030) to collect the notifications
        of the trailing window. A ``task.due`` that was announced after its due
        day (the catch-up, #3473) is left out, and the others fill only the room
        every other kind leaves: they never push a frost warning out of *limit*.
        """
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc.user_key == @user_key "
            f"AND DATE_TIMESTAMP(doc.created_at) != null "
            f"AND DATE_TIMESTAMP(doc.created_at) >= DATE_TIMESTAMP(@since) "
            f"LET is_task_due = doc.notification_type == 'task.due' "
            f"LET due = DATE_TIMESTAMP(doc.data.due_date) "
            f"FILTER NOT (is_task_due AND due != null "
            f"AND due < DATE_TIMESTAMP(DATE_TRUNC(doc.created_at, 'day'))) "
            f"SORT is_task_due, DATE_TIMESTAMP(doc.created_at) DESC "
            f"LIMIT @limit "
            f"SORT DATE_TIMESTAMP(doc.created_at) DESC "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "user_key": user_key,
                "since": since.isoformat(),
                "limit": limit,
            },
        )
        return [self._to_notification(doc) for doc in cursor]

    def mark_read(self, key: str, read_at: datetime) -> Notification | None:
        """Mark a notification as read; ``None`` when it is gone."""
        return self._stamp(key, {"read_at": read_at.isoformat()})

    def mark_acted(self, key: str, acted_at: datetime, action_id: str | None = None) -> Notification | None:
        """Mark a notification action as performed, and which one it was (#3397); ``None`` when it is gone.

        Without an ``action_id`` (the source was completed elsewhere) a stored one stays: closing the row
        does not undo what its reader chose.
        """
        chosen = {"acted_action_id": action_id} if action_id is not None else {}
        return self._stamp(key, {"acted_at": acted_at.isoformat(), **chosen})

    def mark_done(self, keys: Sequence[str], done_at: datetime) -> None:
        if not keys:
            return
        stamps = {"read_at": done_at.isoformat(), "acted_at": done_at.isoformat(), "updated_at": self._now()}
        try:
            self.collection.update_many([{"_key": key, **stamps} for key in keys], raise_on_document_error=True)
        except ArangoServerError as exc:
            if exc.error_code == DOCUMENT_NOT_FOUND:  # deleted since the caller listed it
                raise WriteConflictError(NOTIFICATIONS) from exc
            mapped = conflict_error_for(exc, entity=NOTIFICATIONS)
            if mapped is None:
                raise
            raise mapped from exc

    def _stamp(self, key: str, fields: dict[str, Any]) -> Notification | None:
        """Write *fields* through the document API; a row another transaction holds is a :class:`WriteConflictError`.

        Not AQL: a completion closes the rows of every reminder it answers in one transaction, and there each AQL
        ``UPDATE`` costs more the more the transaction wrote before (14 ms against 3 ms after 400 writes, #1061).
        """
        try:
            return self._to_notification(self._update_doc_fields(key, fields))
        except NotFoundError:
            return None

    def claim_care_confirmation(
        self, notification: Notification, action_id: str, claimed_at: datetime, *, reopened_at: datetime | None = None
    ) -> tuple[Notification, bool] | None:
        """See the interface. One statement over every row of the recipient that announces the same task (#3397).

        The plant's row and the daily batch's row can name one task. Both are written, the sibling with a new
        ``updated_at`` only: that is what makes two claims on *different* rows of the task collide (``1200``) instead
        of both reading "nobody confirmed yet". The row must still announce the task it was read with, so a claim
        that arrives after the next occurrence took the row over changes nothing.
        """
        query = (
            f"LET rows = (FOR doc IN {NOTIFICATIONS} "
            "FILTER doc.user_key == @user_key AND doc.tenant_key == @tenant_key "
            "AND (doc._key == @key OR (@names_task AND doc.data.task_key == @task_key)) RETURN doc) "
            "LET tapped = FIRST(rows[* FILTER CURRENT._key == @key]) "
            "FILTER tapped != null AND tapped.data.task_key == @task_key "
            "LET confirmed = rows[* FILTER CURRENT.acted_at != null AND CURRENT.acted_action_id IN @confirming "
            "AND (@reopened_at == null OR DATE_TIMESTAMP(CURRENT.acted_at) >= DATE_TIMESTAMP(@reopened_at))]._key "
            "FILTER @key NOT IN confirmed "
            "FOR doc IN rows "
            "UPDATE doc WITH (doc._key == @key "
            "? { read_at: NOT_NULL(doc.read_at, @now), acted_at: @now, acted_action_id: @action_id, updated_at: @now } "
            f": {{ updated_at: @now }}) IN {NOTIFICATIONS} "
            "RETURN { row: NEW, won: LENGTH(confirmed) == 0 }"
        )
        task_key = notification.data.get("task_key")
        with _held_row_as_conflict():
            cursor = cast(
                Cursor,
                self._db.aql.execute(
                    query,
                    bind_vars={
                        "key": notification.key or "",
                        "user_key": notification.user_key,
                        "tenant_key": notification.tenant_key,
                        "task_key": task_key,
                        "names_task": bool(task_key),
                        "confirming": sorted(CARE_CONFIRM_ACTIONS),
                        "action_id": action_id,
                        "now": claimed_at.isoformat(),
                        "reopened_at": reopened_at.isoformat() if reopened_at else None,
                    },
                ),
            )
            results = list(cursor)
        for result in results:
            if result["row"]["_key"] == notification.key:
                return self._to_notification(result["row"]), bool(result["won"])
        return None

    def claim_escalation_level(
        self, key: str, *, tenant_key: str, escalation_level: int, due_date: str
    ) -> Notification | None:
        """Raise ``escalation_level`` by exactly one step, atomically, only for the tenant's row (ADR-008 F-8).

        One AQL statement — filter and update are evaluated in the same write, so
        two overlapping escalation runs cannot both claim the same level (a
        read-then-update could, because :meth:`update` compares no ``_rev``). The
        stored level must be exactly ``escalation_level - 1`` (#3135): a run that
        read the row at an older level cannot jump it over a level another run has
        claimed meanwhile. A row stored without a level counts as level 0, the
        model's default, as in :meth:`find_overdue_watering`.

        The row must also still be the overdue occurrence the candidate was selected
        as (#3135): not acted on, and announcing the same ``data.due_date`` the
        caller read. Between :meth:`find_overdue_watering` and this claim the user
        can water the plant, or a sync can announce the next occurrence on the same
        row; the claim then writes nothing, and no "overdue" goes out for a watering
        that is done or for an occurrence that is not due. The ``UPDATE … WITH``
        is partial: ``read_at``/``acted_at`` and every other field stay as stored.
        An empty ``tenant_key`` claims nothing.
        """
        if not tenant_key or not key or not due_date:
            return None
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc._key == @key AND doc.tenant_key == @tenant_key "
            f"AND NOT_NULL(doc.escalation_level, 0) == @previous_level "
            f"AND doc.acted_at == null "
            f"AND doc.data.due_date == @due_date "
            f"UPDATE doc WITH {{ escalation_level: @level, updated_at: @now }} IN {NOTIFICATIONS} "
            f"RETURN NEW"
        )
        bind_vars: dict[str, Any] = {
            "key": key,
            "tenant_key": tenant_key,
            "level": escalation_level,
            "previous_level": escalation_level - 1,
            "due_date": due_date,
            "now": datetime.now(UTC).isoformat(),
        }
        with _held_row_as_conflict():
            cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        doc = next(cursor, None)
        if doc is None:
            return None
        return self._to_notification(doc)

    def find_overdue_watering(
        self,
        overdue_since: datetime,
        escalation_level: int,
        *,
        tenant_key: str,
    ) -> list[Notification]:
        """Find the tenant's watering reminders due before ``overdue_since`` at ``escalation_level``.

        Matches (#3135 — the reading :func:`~app.domain.models.notification.announced_due_date`
        describes, held for this statement and the unit fake by one case table,
        ``tests/support/overdue_watering_cases.py``):

        - ``tenant_key`` == the given tenant (an empty tenant matches nothing)
        - ``notification_type`` == ``care.watering`` exactly — the escalation rows
          (``care.watering.escalation``) it sends are never candidates themselves
        - ``group_key`` starts with ``care.watering:`` — the plant's one reminder row,
          the one the propagation owner keeps in step with the task and a watering
          closes; the due-care dispatch's per-day rows are delivery, not a reminder
        - ``acted_at`` IS NULL
        - the **announced due date** ``data.due_date`` is a string of
          :data:`~app.domain.models.notification.DUE_DATE_SHAPE` naming a real
          calendar date, and lies before the cutoff, compared as instants. Not
          ``created_at``: the row is reused across occurrences and keeps its
          creation time. Anything else is not proven overdue and not selected; the
          shape test runs first, so ``DATE_TIMESTAMP`` never sees an unreadable
          string (no warning, whatever ``failOnWarning`` the server runs with).
        - ``escalation_level`` == the given level, a row without one counting as 0
        """
        if not tenant_key:
            return []
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc.tenant_key == @tenant_key "
            f"AND doc.notification_type == @notification_type "
            f"AND STARTS_WITH(doc.group_key, @group_prefix) "
            f"AND doc.acted_at == null "
            f"AND NOT_NULL(doc.escalation_level, 0) == @level "
            f"AND IS_STRING(doc.data.due_date) "
            f"AND REGEX_TEST(doc.data.due_date, @due_shape) "
            f"AND LEFT(DATE_ISO8601(LEFT(doc.data.due_date, 10)), 10) == LEFT(doc.data.due_date, 10) "
            f"AND DATE_TIMESTAMP(doc.data.due_date) < DATE_TIMESTAMP(@cutoff) "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "cutoff": overdue_since.isoformat(),
                "due_shape": DUE_DATE_SHAPE,
                "group_prefix": WATERING_REMINDER_GROUP_PREFIX,
                "level": escalation_level,
                "notification_type": WATERING_REMINDER_TYPE,
                "tenant_key": tenant_key,
            },
        )
        return [self._to_notification(doc) for doc in cursor]

    def reset_escalation_level(self, key: str, *, tenant_key: str, level: int = 0) -> bool:
        """Set where the escalation cycle of the tenant's row starts: ``escalation_level`` to ``level`` (#3135).

        Its own conditional statement, not part of :meth:`update`: the full write
        of a reminder refresh leaves the level alone (it may hold a level a
        concurrent claim raised after the refresh read the row). Only announcing an
        occurrence sets it, and only here. ``level`` is above 0 for a reminder announced
        when it is overdue already (#3397). Returns whether a row was changed.
        """
        if not tenant_key or not key:
            return False
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc._key == @key AND doc.tenant_key == @tenant_key "
            f"AND NOT_NULL(doc.escalation_level, 0) != @level "
            f"UPDATE doc WITH {{ escalation_level: @level, updated_at: @now }} IN {NOTIFICATIONS} "
            f"RETURN 1"
        )
        bind_vars: dict[str, Any] = {
            "key": key,
            "tenant_key": tenant_key,
            "level": level,
            "now": datetime.now(UTC).isoformat(),
        }
        with _held_row_as_conflict():
            cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        return next(cursor, None) is not None

    def exists_by_group_key(self, group_key: str, *, tenant_key: str) -> bool:
        """Return whether the tenant has any notification carrying ``group_key``.

        Existence-only primitive: ``LIMIT 1 RETURN 1`` stops at the first match and
        maps no documents. Backs cross-run idempotency for producers that must emit
        a group at most once (e.g. one frost forecast warning per
        ``(site_key, forecast_date)``). Index-backed (Issue #409, F2) by the
        ``(group_key, tenant_key)`` persistent index.
        """
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc.group_key == @group_key AND doc.tenant_key == @tenant_key "
            f"LIMIT 1 "
            f"RETURN 1"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"group_key": group_key, "tenant_key": tenant_key},
        )
        return next(cursor, None) is not None

    def list_by_group_keys(self, group_keys: Sequence[str], *, tenant_key: str) -> list[Notification]:
        """:meth:`list_by_group_key` for many groups in one read; a row that cannot be read is left out as there."""
        if not group_keys:
            return []
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            "FILTER doc.group_key IN @group_keys AND doc.tenant_key == @tenant_key "
            "RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"group_keys": list(group_keys), "tenant_key": tenant_key})
        return list(self._wrap_each_or_skip([self._from_doc(doc) for doc in cast(Cursor, cursor)]))

    def list_by_group_key(self, group_key: str, *, tenant_key: str) -> list[Notification]:
        """Return every notification carrying ``(group_key, tenant_key)`` (newest first).

        Strictly tenant-scoped (SEC-B4): the ``tenant_key`` is bound into the filter
        so a source→notification mutation (Issue #742) can never reach another
        tenant's rows. Index-backed by the ``(group_key, tenant_key)`` persistent
        index (Issue #409, F2).

        A row that no longer satisfies the model is logged and left out: the caller lets the rows follow their
        source, and one broken row must not keep a task from ever being completed (#1061).
        """
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc.group_key == @group_key AND doc.tenant_key == @tenant_key "
            f"SORT DATE_TIMESTAMP(doc.created_at) DESC "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"group_key": group_key, "tenant_key": tenant_key},
        )
        return list(self._wrap_each_or_skip([self._from_doc(doc) for doc in cursor]))

    def find_notified_user_keys(self, group_key: str, *, tenant_key: str) -> set[str]:
        """Return the ``user_key`` set already notified for ``(group_key, tenant_key)``.

        Projected, index-backed read (``RETURN DISTINCT doc.user_key``) — full
        documents are never materialised. Backs the per-recipient top-up (Issue
        #409, F3): a later run sends only to members NOT already in this set. Rows
        without a ``user_key`` are ignored so they never poison the set.
        """
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"FILTER doc.group_key == @group_key AND doc.tenant_key == @tenant_key "
            f"AND doc.user_key != null "
            f"RETURN DISTINCT doc.user_key"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"group_key": group_key, "tenant_key": tenant_key},
        )
        return {user_key for user_key in cursor if user_key}

    def purge_expired(self, *, read_before: datetime, unread_before: datetime, batch: int) -> int:
        """See the interface. One statement: a row somebody else writes meanwhile makes it fail (``1200``) as a whole.

        Nothing of that batch is deleted then. The task does not retry a write conflict, like its siblings; the next
        nightly run selects anew.

        The row that follows a source carries ``<notification_type>:<source key>`` as its ``group_key``. The daily
        batch (``care:<user>:<type>``) and the frost warning do not, and an "Overdue" row names the reminder it was
        sent for: none of them follows a source, so age alone decides. ``DATE_TIMESTAMP`` of an unreadable value is
        ``null``, which would order below every cutoff, hence the explicit test. No edge is removed with a row:
        nothing writes ``notified_about_*`` (:meth:`create_edges` has no caller).
        """
        query = (
            f"FOR doc IN {NOTIFICATIONS} "
            f"{_RETENTION_CLOCK}"
            "FILTER since != null "
            "AND since < DATE_TIMESTAMP(doc.read_at != null ? @read_before : @unread_before) "
            "LET prefix = CONCAT(doc.notification_type, ':') "
            "LET source_key = doc.parent_notification_key == null AND STARTS_WITH(doc.group_key, prefix) "
            "? SUBSTRING(doc.group_key, LENGTH(prefix)) : null "
            "LET open_tasks = (FOR task IN @@tasks "
            "FILTER doc.notification_type IN @task_types AND task._key == source_key "
            "AND task.status NOT IN @finished LIMIT 1 RETURN 1) "
            "LET living_plants = (FOR plant IN @@plants "
            "FILTER STARTS_WITH(doc.notification_type, @care_prefix) AND plant._key == source_key "
            "AND plant.removed_on == null LIMIT 1 RETURN 1) "
            "FILTER LENGTH(open_tasks) == 0 AND LENGTH(living_plants) == 0 "
            "LIMIT @batch "
            f"REMOVE doc IN {NOTIFICATIONS} "
            "RETURN 1"
        )
        bind_vars: dict[str, Any] = {
            "@tasks": col.TASKS,
            "@plants": col.PLANT_INSTANCES,
            "read_before": read_before.astimezone(UTC).isoformat(),
            "unread_before": unread_before.astimezone(UTC).isoformat(),
            "task_types": ["task.due", "task.assigned"],
            "care_prefix": CARE_TYPE_PREFIX,
            "finished": list(_FINISHED_TASK_STATUSES),
            "batch": batch,
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        return sum(1 for _ in cursor)

    def count_undated(self) -> int:
        """See the interface."""
        query = f"RETURN LENGTH(FOR doc IN {NOTIFICATIONS} {_RETENTION_CLOCK}FILTER since == null RETURN 1)"
        return int(next(cast(Cursor, self._db.aql.execute(query)), 0))

    def count_unread(self, user_key: str, tenant_key: str | None = None) -> int:
        """Count unread notifications for a user."""
        filters = ["doc.user_key == @user_key", "doc.read_at == null"]
        bind_vars: dict = {"user_key": user_key}

        if tenant_key is not None:
            filters.append("doc.tenant_key == @tenant_key")
            bind_vars["tenant_key"] = tenant_key

        filter_clause = " AND ".join(filters)

        query = f"RETURN LENGTH(FOR doc IN {NOTIFICATIONS} FILTER {filter_clause} RETURN 1)"
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return next(cursor, 0)

    def create_edges(
        self,
        notification_key: str,
        task_keys: list[str],
        plant_keys: list[str],
    ) -> None:
        """Create edges from notification to related tasks and plants."""
        notif_id = f"{NOTIFICATIONS}/{notification_key}"

        for task_key in task_keys:
            task_id = f"{col.TASKS}/{task_key}"
            self.create_edge("notified_about_task", notif_id, task_id)

        for plant_key in plant_keys:
            plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
            self.create_edge("notified_about_plant", notif_id, plant_id)
