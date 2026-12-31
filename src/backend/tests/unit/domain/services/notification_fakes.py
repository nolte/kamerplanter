"""Stateful in-memory notification repository for propagation tests (#742/#769).

The source→notification feedback loop is a *sequence* of repository writes on one
``group_key``: a care confirmation marks the row read, the follow-up reschedule
updates the same row. A stateless mock hides that composition — each hook looks
correct in isolation while the persisted row ends up in a state no query returns
(#769: read, therefore invisible to the badge). :class:`FakeNotificationRepo`
therefore models the repository's *state*, so a write is visible to the very next
lookup exactly as in ArangoDB.

It mirrors the parts of ``ArangoNotificationRepository`` the propagation service
touches:

* ``list_by_group_key`` is tenant-scoped and returns newest first (the ordering
  :meth:`NotificationPropagationService._update_single` relies on to pick the row
  it keeps),
* ``mark_read`` / ``mark_acted`` stamp the fields the unread list and the badge
  count filter on (``FILTER doc.read_at == null``).

:meth:`unread_for` reproduces exactly that badge predicate, so a test can assert
what the user actually sees instead of re-deriving it from field values.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.common.exceptions import DuplicateError
from app.domain.models.notification import (
    WATERING_ESCALATION_TYPE,
    WATERING_REMINDER_GROUP_PREFIX,
    WATERING_REMINDER_TYPE,
    Notification,
    NotificationStatus,
    announced_due_date,
)


class FakeNotificationRepo:
    """In-memory ``INotificationRepository`` slice used by the propagation tests."""

    def __init__(self) -> None:
        self._store: dict[str, Notification] = {}
        self._seq = 0
        #: What ``purge_expired`` looks up beside the rows: the tasks not finished and the plants not removed.
        self.unfinished_tasks: set[str] = set()
        self.living_plants: set[str] = set()

    # ── writes ──
    def create(self, notification: Notification) -> Notification:
        self._seq += 1
        # A key the writer chose is kept and taken only once, as in ArangoDB (#3473).
        key = notification.key or f"n{self._seq}"
        if key in self._store:
            raise DuplicateError("notifications", "_key", key)
        notification.key = key
        notification.created_at = datetime.now(UTC) + timedelta(seconds=self._seq)
        self._store[key] = notification
        return notification

    def update(self, key: str, notification: Notification) -> Notification:
        """Full rewrite — except ``escalation_level``, as ``ArangoNotificationRepository.update`` (#3135).

        The stored level stays as it is at write time; only the claim and the reset
        move it. A caller holding a stale copy cannot write its level back.
        """
        notification.key = key
        stored = self._store.get(key)
        if stored is not None:
            notification.escalation_level = stored.escalation_level
        self._store[key] = notification
        return notification

    def reset_escalation_level(self, key: str, *, tenant_key: str, level: int = 0) -> bool:
        row = self._store.get(key)
        if not tenant_key or row is None or row.tenant_key != tenant_key or row.escalation_level == level:
            return False
        row.escalation_level = level
        return True

    def delete(self, key: str) -> bool:
        return self._store.pop(key, None) is not None

    def mark_read(self, key: str, read_at: datetime) -> Notification | None:
        notif = self._store.get(key)
        if notif is None:
            return None
        notif.read_at = read_at
        return notif

    def mark_acted(self, key: str, acted_at: datetime, action_id: str | None = None) -> Notification | None:
        notif = self._store.get(key)
        if notif is None:
            return None
        notif.acted_at = acted_at
        notif.acted_action_id = action_id
        return notif

    def claim_care_confirmation(
        self, notification: Notification, action_id: str, claimed_at: datetime, *, reopened_at: datetime | None = None
    ) -> tuple[Notification, bool] | None:
        """One thread at a time; the simultaneous case is measured on ArangoDB.

        See ``tests/integration/test_care_notification_actions_reach.py``.
        """
        task_key = notification.data.get("task_key")
        tapped = self._store.get(notification.key or "")
        if tapped is None or tapped.data.get("task_key") != task_key:
            return None

        def confirmed(row: Notification) -> bool:
            return row.is_confirmed(reopened_at=reopened_at)

        if confirmed(tapped):
            return None
        won = not any(
            confirmed(row)
            for row in self._store.values()
            if task_key
            and row.data.get("task_key") == task_key
            and (row.user_key, row.tenant_key) == (tapped.user_key, tapped.tenant_key)
        )
        # A new object: the caller still holds the row as it read it, and a release puts those stamps back.
        stamps = {"read_at": tapped.read_at or claimed_at, "acted_at": claimed_at, "acted_action_id": action_id}
        self._store[notification.key or ""] = tapped.model_copy(update=stamps)
        return self._store[notification.key or ""], won

    def release_care_confirmation(self, notification: Notification, claimed_at: datetime) -> None:
        row = self._store.get(notification.key or "")
        if row is not None and row.acted_at == claimed_at:
            row.read_at, row.acted_at = notification.read_at, notification.acted_at
            row.acted_action_id = notification.acted_action_id

    def purge_expired(self, *, read_before: datetime, unread_before: datetime, batch: int) -> int:
        """The rule of ``ArangoNotificationRepository.purge_expired``, held to the same case table (#3426)."""

        def expired(row: Notification) -> bool:
            since, cutoff = (row.read_at, read_before) if row.read_at else (row.created_at, unread_before)
            return since is not None and since < cutoff and not self._follows_a_live_source(row)

        keys = [key for key, row in self._store.items() if expired(row)][:batch]
        for key in keys:
            del self._store[key]
        return len(keys)

    def _follows_a_live_source(self, row: Notification) -> bool:
        kind, _, source = (row.group_key or "").partition(":")
        if row.parent_notification_key is not None or kind != row.notification_type:
            return False
        if kind in ("task.due", "task.assigned"):
            return source in self.unfinished_tasks
        return kind.startswith("care.") and source in self.living_plants

    def count_undated(self) -> int:
        return sum(row.read_at is None and row.created_at is None for row in self._store.values())

    # ── reads ──
    def get(self, key: str) -> Notification | None:
        return self._store.get(key)

    def list_by_group_key(self, group_key: str, *, tenant_key: str) -> list[Notification]:
        rows = [n for n in self._store.values() if n.group_key == group_key and n.tenant_key == tenant_key]
        rows.sort(key=lambda n: n.created_at or datetime.min.replace(tzinfo=UTC), reverse=True)
        return rows

    # ── test helpers ──
    def all_rows(self) -> list[Notification]:
        return list(self._store.values())

    def unread_for(self, user_key: str, tenant_key: str) -> list[Notification]:
        """Return what the unread list / badge count would show for the user.

        Mirrors the ``FILTER doc.read_at == null`` predicate shared by
        ``ArangoNotificationRepository.list_by_user(status=...)`` and
        ``count_unread`` — the single reason a row that keeps its ``read_at``
        never reaches the user (#769).
        """
        return [
            n
            for n in self._store.values()
            if n.user_key == user_key and n.tenant_key == tenant_key and n.read_at is None
        ]


def is_overdue_watering_candidate(
    row: Notification, overdue_since: datetime, escalation_level: int, *, tenant_key: str
) -> bool:
    """The filter of ``ArangoNotificationRepository.find_overdue_watering``, clause by clause (#3135).

    ``tenant_key`` (empty: nothing) · ``notification_type == care.watering`` exactly ·
    ``group_key`` starts with ``care.watering:`` · ``acted_at == null`` ·
    ``data.due_date`` of the shared shape, a real date, before the cutoff as instants
    (:func:`announced_due_date`) · ``escalation_level == level`` (the model reads a
    missing or null level as 0, as ``NOT_NULL`` does). Held to the same case table
    as the AQL.
    """
    due = announced_due_date(row)
    return (
        bool(tenant_key)
        and row.tenant_key == tenant_key
        and row.notification_type == WATERING_REMINDER_TYPE
        and (row.group_key or "").startswith(WATERING_REMINDER_GROUP_PREFIX)
        and row.acted_at is None
        and due is not None
        and due < overdue_since
        and row.escalation_level == escalation_level
    )


class EscalationNotificationRepo(FakeNotificationRepo):
    """The fake plus the escalation surface, modelled on the real AQL (ADR-008 F-8).

    * Every read returns a fresh copy, as ArangoDB materialises a new model per
      document — so a caller holding a stale row is representable.
    * :meth:`find_overdue_watering` applies :func:`is_overdue_watering_candidate`,
      the Python reading of the AQL filter. Both are held to one case table
      (``tests/support/overdue_watering_cases.py``): the unit test
      ``test_overdue_watering_fake_matches_the_case_table`` runs it against this
      fake, the integration test ``test_overdue_watering_candidates`` against
      ArangoDB — so the fake cannot select a row the real statement would not.
    * :meth:`claim_escalation_level` is the single conditional write: key, tenant
      and "level exactly one below", "not acted on" and "still announces the selected
      due date" are checked and the level is raised in one step,
      touching no other field. A sequential fake cannot interleave inside it, and
      neither can the real statement — that is the property being modelled, not
      assumed away. Full-model ``update`` calls are recorded so a test can assert
      the escalation path makes none.
    """

    def __init__(self) -> None:
        super().__init__()
        self.updates: list[str] = []
        self.claims: list[tuple[str, int]] = []

    def get(self, key: str) -> Notification | None:
        row = super().get(key)
        return row.model_copy(deep=True) if row is not None else None

    def list_by_group_key(self, group_key: str, *, tenant_key: str) -> list[Notification]:
        """Fresh copies, as ArangoDB materialises a new model per document (#3135).

        Handing out the stored objects let a refresh "see" a claim made after its
        read, so a test of the read-then-write race could not fail.
        """
        return [row.model_copy(deep=True) for row in super().list_by_group_key(group_key, tenant_key=tenant_key)]

    def update(self, key: str, notification: Notification) -> Notification:
        self.updates.append(key)
        return super().update(key, notification.model_copy(deep=True))

    def claim_escalation_level(
        self, key: str, *, tenant_key: str, escalation_level: int, due_date: str
    ) -> Notification | None:
        row = self._store.get(key)
        if not tenant_key or not due_date or row is None or row.tenant_key != tenant_key:
            return None
        if row.escalation_level != escalation_level - 1:  # exactly one step, as the AQL (#3135)
            return None
        if row.acted_at is not None or row.data.get("due_date") != due_date:  # still the selected occurrence
            return None
        row.escalation_level = escalation_level
        self.claims.append((key, escalation_level))
        return row.model_copy(deep=True)

    def find_overdue_watering(
        self, overdue_since: datetime, escalation_level: int, *, tenant_key: str
    ) -> list[Notification]:
        return [
            row.model_copy(deep=True)
            for row in self._store.values()
            if is_overdue_watering_candidate(row, overdue_since, escalation_level, tenant_key=tenant_key)
        ]

    def escalations(self) -> list[Notification]:
        return [row for row in self._store.values() if row.notification_type == WATERING_ESCALATION_TYPE]

    def seed_overdue_care_row(
        self,
        *,
        tenant_key: str,
        user_key: str,
        days_old: int = 3,
        group_key: str = "care.watering:plant-1",
    ) -> str:
        """A care note announcing a watering due *days_old* days ago, not acted on (level-0 overdue only).

        The age is the announced due date (``data.due_date``), the field the overdue
        query reads (#3135); ``created_at`` is set to the same instant only so a
        test that sorts by it still sees this row as the older one.
        """
        due = datetime.now(UTC) - timedelta(days=days_old)
        row = self.create(
            Notification(
                tenant_key=tenant_key,
                user_key=user_key,
                notification_type="care.watering",
                title="Monstera",
                body="watering due: Monstera",
                data={"due_date": due.isoformat()},
                group_key=group_key,
                status=NotificationStatus.DELIVERED,
            )
        )
        row.created_at = due
        return row.key or ""
