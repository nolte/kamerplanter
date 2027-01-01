from abc import abstractmethod
from collections.abc import Sequence
from datetime import datetime

from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.notification import Notification, NotificationStatus


class INotificationRepository(IStoredOwner):
    def stored_recipient(self, key: str) -> str | None:
        """The ``user_key`` stored on the notification ``key``, also of one that no longer satisfies its model."""
        return None

    @abstractmethod
    def create(self, notification: Notification) -> Notification: ...

    @abstractmethod
    def get(self, key: str) -> Notification | None: ...

    @abstractmethod
    def update(self, key: str, notification: Notification) -> Notification: ...

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Hard-delete one notification by key. Returns True when a row was removed.

        Backs orphan removal (Issue #742): when a source task/care reminder is
        deleted, its in-app notification must not linger with a dead ``action_url``.
        """
        ...

    @abstractmethod
    def list_by_group_keys(self, group_keys: Sequence[str], *, tenant_key: str) -> list[Notification]:
        """The tenant's rows of many groups in one read, in no particular order; else :meth:`list_by_group_key`."""

    @abstractmethod
    def mark_done(self, keys: Sequence[str], done_at: datetime) -> None:
        """Stamp the rows read and acted on in one request; a stored ``acted_action_id`` stays."""

    @abstractmethod
    def list_by_group_key(self, group_key: str, *, tenant_key: str) -> list[Notification]:
        """Return every notification carrying ``(group_key, tenant_key)`` (newest first).

        Index-backed by the ``(group_key, tenant_key)`` persistent index. Backs the
        synchronous source→notification feedback loop (Issue #742): a task/care
        mutation locates the single per-source notification via its stable
        ``group_key`` to update, mark done or remove it. Strictly tenant-scoped so a
        mutation can never touch another tenant's notifications (SEC-B4).
        """
        ...

    @abstractmethod
    def list_for_user(
        self,
        user_key: str,
        tenant_key: str | None = None,
        status: NotificationStatus | None = None,
        notification_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Notification]: ...

    @abstractmethod
    def list_for_user_since(
        self,
        user_key: str,
        since: datetime,
        limit: int = 100,
    ) -> list[Notification]:
        """Return the user's notifications created at/after ``since`` (newest first)."""
        ...

    @abstractmethod
    def mark_read(self, key: str, read_at: datetime) -> Notification | None: ...

    @abstractmethod
    def mark_acted(self, key: str, acted_at: datetime, action_id: str | None = None) -> Notification | None: ...

    @abstractmethod
    def claim_care_confirmation(
        self, notification: Notification, action_id: str, claimed_at: datetime, *, reopened_at: datetime | None = None
    ) -> tuple[Notification, bool] | None:
        """Stamp *notification* confirmed in ONE conditional write and say whether this call may record the care.

        Returns ``(row, True)`` for the one call that may record it, ``(row, False)`` when another row of the same
        recipient already confirmed the task, and ``None`` when the row is confirmed already or announces another
        task than *notification* did when it was read. A confirmation older than *reopened_at* does not count: the
        task was reopened since.

        Raises:
            WriteConflictError: a concurrent claim held one of the rows; claim again.
        """
        ...

    @abstractmethod
    def claim_escalation_level(
        self, key: str, *, tenant_key: str, escalation_level: int, due_date: str
    ) -> Notification | None:
        """Raise the row's ``escalation_level`` to ``escalation_level`` in ONE conditional write.

        Writes only when the row exists, belongs to ``tenant_key``, stands at
        exactly ``escalation_level - 1`` (a missing level counts as 0, #3135), is
        not acted on and still announces ``due_date`` — the occurrence the caller
        selected (#3135);
        returns the updated row, else ``None``. A partial update — no other field
        is touched. Two concurrent callers cannot both get a row back for the same
        level: that is the escalation claim (ADR-008 F-8).
        """
        ...

    @abstractmethod
    def reset_escalation_level(self, key: str, *, tenant_key: str, level: int = 0) -> bool:
        """Set the tenant's row to the ``escalation_level`` its cycle starts at in ONE conditional write (#3135).

        A new occurrence starts a new escalation cycle, at 0 or, announced when overdue already, at the ``level`` of
        its age (#3397). :meth:`update` never writes the level, so this is the only way it goes down. ``True`` when a
        row was changed.
        """
        ...

    @abstractmethod
    def find_overdue_watering(
        self,
        overdue_since: datetime,
        escalation_level: int,
        *,
        tenant_key: str,
    ) -> list[Notification]:
        """The tenant's unacted watering reminder rows at ``escalation_level`` whose announced
        due date (:func:`~app.domain.models.notification.announced_due_date`) is before
        ``overdue_since`` (#3135). Only the plant's reminder row (``care.watering`` in a
        ``care.watering:<plant>`` group) is returned — never an escalation row, never a
        due-care dispatch row; an empty tenant returns nothing.
        """
        ...

    @abstractmethod
    def exists_by_group_key(self, group_key: str, *, tenant_key: str) -> bool:
        """Return whether the tenant has any notification carrying ``group_key``.

        Existence-only primitive (no document materialisation) backing cross-run
        idempotency for producers that must emit a group at most once. Index-backed
        (Issue #409, F2) by the ``(group_key, tenant_key)`` persistent index.
        """
        ...

    @abstractmethod
    def find_notified_user_keys(self, group_key: str, *, tenant_key: str) -> set[str]:
        """Return the ``user_key`` set already notified for ``(group_key, tenant_key)``.

        Projected read (``RETURN DISTINCT doc.user_key``) — never materialises full
        documents. Backs the per-recipient top-up (Issue #409, F3): a later run
        sends only to members NOT already in this set, so mid-event joiners receive
        the already-announced warning without duplicating it for prior recipients.
        """
        ...

    @abstractmethod
    def purge_expired(self, *, read_before: datetime, unread_before: datetime, batch: int) -> int:
        """Hard-delete up to ``batch`` notifications past NFR-011 R-48, across tenants; the number removed (#3426).

        Past its period is a row read before ``read_before``, and a row nobody read created before
        ``unread_before``. Two kinds of row stay whatever their age, because something still hangs on them:

        * the ``task.due`` / ``task.assigned`` row of a task that is not finished: without it, the next edit of the
          task would create the row anew, unread;
        * the ``care.<type>`` row of a plant that has not been removed. It is reused for every occurrence, so its
          ``created_at`` is that of the first one, and it is the only record of whom to tell: the next due reminder
          is announced on this row or not at all
          (:meth:`NotificationPropagationService.announce_due_care_notification`).

        A row whose decisive time stamp is missing or unreadable is not proven old and stays (:meth:`count_undated`).
        """
        ...

    @abstractmethod
    def count_undated(self) -> int:
        """Rows :meth:`purge_expired` can never select, because the time stamp that decides cannot be read."""
        ...

    @abstractmethod
    def count_unread(self, user_key: str, tenant_key: str | None = None) -> int: ...

    @abstractmethod
    def create_edges(
        self,
        notification_key: str,
        task_keys: list[str],
        plant_keys: list[str],
    ) -> None: ...
