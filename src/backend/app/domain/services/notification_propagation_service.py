"""Synchronous source→notification feedback loop (REQ-030 §4.2/§5.2, Issue #742).

REQ-030 closes the delivery gap of REQ-006 (tasks) and REQ-022 (care reminders).
This service closes the *reverse* gap: when the **source** of a notification
changes — a task is moved, reassigned, completed or deleted, or a care reminder's
cycle is edited or confirmed — the associated in-app notification must follow
synchronously (updated, marked done or removed), without creating duplicates or
leaving orphans. The overdue escalation's stamp on the escalated row is the same
kind of write and lives here too (:meth:`on_notification_escalated`, ADR-008 F-8).

Design (why here / why sync):

* **In-app only, repository-scoped.** The in-app Notification Center (§5.2) reads
  persisted notification rows. Every propagation step is a pure repository write
  (locate by ``group_key`` → update / mark done / delete / create), so it runs
  **synchronously** inside the existing sync service layer. It deliberately does
  **not** re-dispatch through the async :class:`NotificationEngine`: channel
  delivery (Home Assistant / e-mail / Web Push) stays on the periodic/engine path,
  so a mere update or reschedule never fires a duplicate push. The opt-in e-mail digest reads the rows of the last
  24 hours, these included (``list_for_user_since``).
* **No layering cycle.** This service depends only on repositories (the notifications,
  and the memberships that decide who is told about a due task). ``TaskService`` / ``CareReminderService``
  depend on *this* service — an acyclic Service→Service edge.
* **Idempotent via ``group_key``.** Each source owns exactly one stable
  ``group_key`` (``task.due:{task_key}`` / ``task.assigned:{task_key}`` /
  ``care.{reminder_type}:{plant_key}``); a repeated update converges on a single
  row (any stray duplicate is pruned). ``task.due`` has one row **per recipient** (#3473).
* **Fail-closed tenant isolation.** Every operation requires a non-empty
  ``tenant_key`` and binds it into the lookup; an empty tenant is a no-op, never a
  cross-tenant scan (SEC-B4).
* **Two failure policies, one border (F-9).** Whether a failure may be swallowed depends on the edge, not on the hook:

  * **Best effort** everywhere else: a task that is moved, assigned, edited or deleted. A failure is logged and
    swallowed so a notification hiccup can never abort the underlying task/care mutation (NFR-007); the daily run
    catches up.
  * **All or nothing** where something is marked done, skipped or confirmed. :meth:`within` binds the service to the
    transaction of the transition; then every failure is raised and takes the whole transition back. A finished task
    whose reminder goes on is exactly what must not be stored.

  Channel delivery is outside both: nothing here sends, so nothing is sent for a transition that was taken back.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from copy import copy
from datetime import UTC, date, datetime
from enum import StrEnum
from functools import cached_property

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from app.common.datetimes import today_utc
from app.common.enums import ReminderType
from app.common.exceptions import DuplicateError, NotFoundError, WriteConflictError
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.interfaces.task_completion_repository import TransitionContext
from app.domain.models.notification import (
    EscalationPreference,
    Notification,
    NotificationAction,
    NotificationStatus,
    NotificationUrgency,
    is_watering_escalation,
)
from app.domain.models.task import Task

logger = structlog.get_logger()

#: Task statuses for which a live "due" notification should exist.
_ACTIONABLE_TASK_STATUSES: frozenset[str] = frozenset({"pending", "in_progress"})


def _task_due_group_key(task_key: str) -> str:
    return f"task.due:{task_key}"


def _task_assigned_group_key(task_key: str) -> str:
    return f"task.assigned:{task_key}"


def _task_group_keys(task_key: str) -> tuple[str, str]:
    """Both groups that announce the task itself."""
    return _task_due_group_key(task_key), _task_assigned_group_key(task_key)


def _care_group_key(reminder_type: ReminderType | str, plant_key: str) -> str:
    value = reminder_type.value if isinstance(reminder_type, ReminderType) else str(reminder_type)
    return f"care.{value}:{plant_key}"


def care_notification_data(
    *, plant_key: str, reminder_type: ReminderType | None, task_key: str | None, due_date: str | None
) -> dict[str, str | None]:
    """The ``data`` of a care notification — one statement for both senders (#3397).

    The plant's row this service maintains and the daily batch
    (:meth:`NotificationService.send_care_notifications`) announce the same thing, so a client must be able to tie
    either to its task. They were two literals, and the batch's lacked ``task_key``.
    """
    return {
        "plant_key": plant_key,
        "reminder_type": reminder_type.value if reminder_type is not None else None,
        "task_key": task_key,
        "due_date": due_date,
        "action_url": "/pflege",
    }


def care_notification_actions(*, plant_key: str, reminder_type: ReminderType | None) -> list[NotificationAction]:
    """The buttons of a care notification: ``confirm`` where there is a reminder to confirm, else none (§4.2)."""
    if not plant_key or reminder_type is None:
        return []
    return [NotificationAction(action_id="confirm", title="Done", uri="/pflege")]


def _due_label(due_date: datetime | None) -> str:
    """Render a task/care due date as an ISO date, or an empty string when unset."""
    if due_date is None:
        return ""
    return due_date.date().isoformat()


def utc_day(moment: datetime) -> date:
    """The UTC calendar day of *moment*; a value without an offset is UTC, as the beats read it."""
    return (moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)).astimezone(UTC).date()


def is_due_by_today(due_date: datetime | None) -> bool:
    """Whether a due date falls on today (UTC) or earlier; without a date nothing postpones the reminder."""
    return due_date is None or utc_day(due_date) <= today_utc()


def _escalation_level_already_passed(due_date: datetime | None) -> int:
    """The escalation level a reminder first announced today starts at, by its age (#3397).

    A reminder announced on its due day starts at 0 and escalates on schedule. One that is already overdue starts at
    the level its age corresponds to: the reader finds it unread, but gets no message for the days before the
    announcement (operator decision 2026-12-29).
    """
    if due_date is None:
        return 0
    age = (today_utc() - utc_day(due_date)).days
    return sum(days <= age for days in EscalationPreference().escalation_days)


def _confirmable_actions(
    plant_key: str, reminder_type: ReminderType, due_date: datetime | None, *, deferred: bool
) -> list[NotificationAction]:
    """ "Done" where the care can be confirmed: due, or due before the rain moved it (F-30). Else ``/act`` refuses."""
    if not is_due_by_today(due_date) and not deferred:
        return []
    return care_notification_actions(plant_key=plant_key, reminder_type=reminder_type)


class DueAnnouncement(StrEnum):
    """What :meth:`NotificationPropagationService.announce_due_care_notification` did."""

    WRITTEN = "written"
    UNCHANGED = "unchanged"
    #: Neither the row's recipient nor the task's assignee is an active member; nothing was written.
    NO_RECIPIENT = "no_recipient"


def _closed_before_due_day(row: Notification, due_date: datetime | None) -> bool:
    """Whether *row* was read or acted on before the day *due_date* falls on."""
    if due_date is None:
        return False
    return any(utc_day(stamp) < utc_day(due_date) for stamp in (row.read_at, row.acted_at) if stamp is not None)


def _due_row_key(group_key: str, user_key: str) -> str:
    return f"due-{hashlib.sha256(f'{group_key}:{user_key}'.encode()).hexdigest()[:32]}"


def _is_older_row(row: Notification) -> bool:
    """Whether a version before #3473 wrote the ``task.due`` row: that version left the key to the database."""
    return row.key != _due_row_key(row.group_key or "", row.user_key)


def _announced_day(row: Notification) -> date | None:
    """The due day a row names."""
    due_date = row.data.get("due_date")
    return utc_day(datetime.fromisoformat(due_date)) if due_date else None


def _task_display_name(task: Task) -> str:
    """Return the task's display name, German-first to mirror the UI.

    The task detail page and queue render ``name_de`` under the German default
    locale (REQ-021), so the in-app notification must carry the same label — an
    English ``name`` in the notification title would otherwise never match what
    the user sees on screen.
    """
    return task.name_de or task.name


def _group_kind(group_key: str | None) -> str | None:
    """The kind of a notification group key — its first segment — for a log line (#1830).

    Group keys embed the account key by construction (``care:<user_key>:…``,
    ``daily_summary:<user_key>:…``); the segment before the first ``:`` names
    only what kind of group it is (NFR-011 §3.4 L-1).
    """
    return group_key.split(":", 1)[0] if group_key else None


class DueRecipients:
    """Who is reminded of a tenant's due tasks (REQ-030 §3.8b, #3473); the members are read once, on first use.

    One rule for everybody named: an active membership of an active account a person signs in to, with a role that may
    edit tasks. Who fails it is passed over, as if nobody were named.
    """

    def __init__(
        self, memberships: IMembershipRepository | None, is_human_account: Callable[[str], bool], tenant_key: str
    ) -> None:
        self._memberships = memberships
        self._is_human_account = is_human_account
        self._tenant_key = tenant_key
        self._human: dict[str, bool] = {}

    @cached_property
    def _editors(self) -> list[str]:
        if self._memberships is None:
            return []
        members = self._memberships.active_memberships_of(tenant_key=self._tenant_key)
        return [member.user_key for member in members if MembershipEngine.can_edit_resource(member.role)]

    def of(self, task: Task, rows: list[Notification]) -> list[str]:
        """The acting user, else the assignee, else every member who may edit tasks.

        A row of a version before #3473 stands for the acting user that version did not store.
        """
        acting = [task.acting_user_key] if task.acting_user_key else [r.user_key for r in rows if _is_older_row(r)]
        for user_key in (*acting, task.assigned_to_user_key):
            if user_key and self._can_be_told(user_key):
                return [user_key]
        return [user_key for user_key in self._editors if self._is_person(user_key)]

    def _can_be_told(self, user_key: str) -> bool:
        return self._memberships is None or (user_key in self._editors and self._is_person(user_key))

    def _is_person(self, user_key: str) -> bool:
        if user_key not in self._human:
            self._human[user_key] = self._is_human_account(user_key)
        return self._human[user_key]


class NotificationPropagationService:
    """Keep in-app notifications in sync with their source task/care reminder."""

    def __init__(
        self,
        notification_repo: INotificationRepository,
        *,
        membership_repo: IMembershipRepository | None = None,
        is_human_account: Callable[[str], bool] = lambda _user_key: True,
    ) -> None:
        """Without *membership_repo* nobody's membership is asked and an unowned task has no recipient; the DI factory
        always supplies it."""
        self._repo = notification_repo
        self._memberships = membership_repo
        self._is_human_account = is_human_account
        #: Bound to a transaction (:meth:`within`): a failure is raised, never swallowed.
        self._all_or_nothing = False

    def within(self, context: TransitionContext) -> NotificationPropagationService:
        """This service writing in the transaction of *context*: what fails is raised and takes the transition back."""
        bound = copy(self)
        bound._repo = context.notifications
        bound._all_or_nothing = True
        return bound

    # ── Task hooks ────────────────────────────────────────────────────

    def sync_task_due_notification(self, task: Task, *, recipients: DueRecipients | None = None) -> None:
        """Bring the task's ``task.due`` rows in line with the task: one per recipient, from its due day on (#3473).

        The only place that announces a due task. Every path that creates, activates or changes a task calls it, and so
        does the morning dispatch for each task that is due by then. It may run any number of times:

        * **due today (UTC) or earlier**: every recipient (:class:`DueRecipients`) has one row. It becomes unread
          again when it was closed before the due day, while it waited for that day, or before the task was reopened.
          Whoever is no longer a recipient loses the row;
        * **due later**: nothing is announced. A row that already named another day is closed and waits. An unread one
          that names this day was written ahead by a version before #3473 and stays;
        * **finished or without a date**: the rows are closed for everybody;
        * **dormant, or a suggestion nobody accepted**: there is no reminder.

        Only what the care path tells about is left to it (:attr:`Task.is_told_by_the_care_path`,
        :meth:`sync_care_notification`), so no task has both rows or none; one moved in the task editor takes the
        plant's row along, if that row names it (#3397).

        A failing read or write is raised. A caller that must not fail with it uses :meth:`announce_task`.
        """
        if task.is_told_by_the_care_path:
            self._retime_care_row(task)
            return
        if not task.tenant_key or not task.key:
            return
        if task.status == "dormant" or task.suggested:
            self.withdraw_task_due(task.key, tenant_key=task.tenant_key)
            return

        rows = self._repo.list_by_group_key(_task_due_group_key(task.key), tenant_key=task.tenant_key)
        if task.status not in _ACTIONABLE_TASK_STATUSES or task.due_date is None:
            self._mark_group_done(rows)
            return
        if not is_due_by_today(task.due_date):
            for row in rows:
                moved = _announced_day(row) != utc_day(task.due_date)
                self._refresh_due_row([row], task, becomes_unread=False)
                if moved:
                    self._mark_group_done([row])
            return

        told = (recipients or self.due_recipients_of(task.tenant_key)).of(task, rows)
        if not told:
            self._mark_group_done(rows)
            return
        for row in rows:
            if row.user_key not in told:
                self._delete(row)
        for user_key in told:
            own = [row for row in rows if row.user_key == user_key]
            if own:
                self._refresh_due_row(own, task, becomes_unread=self._is_announced_again(own[0], task))
            else:
                self._announce_due(task, user_key)

    def announce_task(self, task: Task) -> None:
        """:meth:`sync_task_due_notification` for a writer whose own work must not fail with the notification."""
        try:
            self.sync_task_due_notification(task)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            logger.warning("notification_propagation_announce_failed", task_key=task.key, exc_info=True)

    def forget_task(self, task: Task) -> None:
        """:meth:`on_task_deleted` for a caller whose own work must not fail with the notification."""
        try:
            self.on_task_deleted(task)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            logger.warning("notification_propagation_withdrawal_failed", task_key=task.key, exc_info=True)

    def withdraw_task_due(self, task_key: str, *, tenant_key: str) -> None:
        """Remove the ``task.due`` rows of a task that waits for its phase again or is only a suggestion."""
        for row in self._safe_lookup(_task_due_group_key(task_key), tenant_key):
            self._delete(row)

    def due_recipients_of(self, tenant_key: str) -> DueRecipients:
        """Who can be reminded in the tenant; hand one to every task of a run, so the members are read once."""
        return DueRecipients(self._memberships, self._is_human_account, tenant_key)

    @staticmethod
    def _is_announced_again(row: Notification, task: Task) -> bool:
        waited = (_announced_day(row) or date.min) > today_utc()
        return waited or _closed_before_due_day(row, task.due_date) or row.acted_before(task.reopened_at)

    def _refresh_due_row(self, rows: list[Notification], task: Task, *, becomes_unread: bool) -> None:
        """Bring one recipient's row in line with the task; a second row of the same recipient is removed."""
        title, body, data = _task_display_name(task), self._task_due_body(task), self._task_due_data(task)
        row, *duplicates = rows
        becomes_unread = becomes_unread and (row.read_at is not None or row.acted_at is not None)
        if (row.title, row.body, row.data) != (title, body, data) or becomes_unread or duplicates:
            self._update_single(
                rows, user_key=row.user_key, title=title, body=body, data=data, reset_read=becomes_unread
            )

    def _announce_due(self, task: Task, user_key: str) -> None:
        """Create the row; its key is fixed by task and recipient, so two workers cannot write it twice."""
        group_key = _task_due_group_key(task.key or "")
        try:
            self._repo.create(
                Notification(
                    _key=_due_row_key(group_key, user_key),
                    tenant_key=task.tenant_key,
                    user_key=user_key,
                    notification_type="task.due",
                    title=_task_display_name(task),
                    body=self._task_due_body(task),
                    urgency=NotificationUrgency.NORMAL,
                    data=self._task_due_data(task),
                    group_key=group_key,
                    status=NotificationStatus.DELIVERED,
                )
            )
        except (DuplicateError, WriteConflictError) as exc:
            if self._all_or_nothing and isinstance(exc, WriteConflictError):
                raise
            # The other worker is writing this row. Should it roll back, the next morning run writes it.
            logger.info("notification_task_due_already_announced", task_key=task.key)

    def _retime_care_row(self, task: Task) -> None:
        """Let the plant's row follow a care task it already names: date, text and whether "Done" is offered.

        The read state and the escalation level stay, as for an interval edit. No row is created, and one naming
        another task is left to :meth:`announce_due_care_notification`.
        """
        if not task.tenant_key or not task.key or not task.entity_key or task.reminder_type is None:
            return
        if task.status not in _ACTIONABLE_TASK_STATUSES:
            return
        group = self._safe_lookup(_care_group_key(task.reminder_type, task.entity_key), task.tenant_key)
        existing = [row for row in group if not is_watering_escalation(row)]
        if not existing or existing[0].data.get("task_key") != task.key:
            return
        row = existing[0]
        data = care_notification_data(
            plant_key=task.entity_key,
            reminder_type=task.reminder_type,
            task_key=task.key,
            due_date=task.due_date.isoformat() if task.due_date else None,
        )
        postponed = task.postponed_from is not None and is_due_by_today(task.postponed_from)
        actions = _confirmable_actions(
            task.entity_key, task.reminder_type, task.due_date, deferred=postponed or task.watering_deferral is not None
        )
        if (row.data, row.actions) == (data, actions):
            return
        body = self._care_body(row.title, task.reminder_type, task.due_date)
        self._update_single(existing, user_key="", title=row.title, body=body, data=data, actions=actions)

    def on_task_reassigned(self, task: Task, *, previous_user_key: str | None) -> None:
        """Deliver an assignment notification to the newly assigned member.

        The previous assignee's ``task.assigned`` notification is removed (it no
        longer applies) and a fresh one is delivered to the new assignee. The
        task's ``task.due`` notification stays with its owner and is refreshed
        separately by the create/update path, so a reassignment never strips the
        owner of their in-app reminder. A no-op reassignment (same user) does
        nothing.
        """
        new_user_key = task.assigned_to_user_key or ""
        if (previous_user_key or "") == new_user_key:
            return
        if not task.tenant_key or not task.key:
            return

        assigned_group = _task_assigned_group_key(task.key)
        # Drop the previous assignee's assignment notification (no orphan).
        self._delete_group_for_user(assigned_group, task.tenant_key, previous_user_key or "")

        if not new_user_key:
            return

        # Deliver an assignment notification to the new member.
        data = {
            "task_key": task.key,
            "entity_key": task.entity_key,
            "entity_type": task.entity_type,
            "action_url": f"/aufgaben/tasks/{task.key}",
        }
        existing_assigned = self._safe_lookup(assigned_group, task.tenant_key)
        if existing_assigned:
            self._update_single(
                existing_assigned,
                user_key=new_user_key,
                title=_task_display_name(task),
                body=self._task_assigned_body(task),
                data=data,
                reset_read=True,
            )
        else:
            self._create(
                Notification(
                    tenant_key=task.tenant_key,
                    user_key=new_user_key,
                    notification_type="task.assigned",
                    title=task.name,
                    body=self._task_assigned_body(task),
                    urgency=NotificationUrgency.NORMAL,
                    data=data,
                    group_key=assigned_group,
                    status=NotificationStatus.DELIVERED,
                )
            )

    def on_task_completed(self, task: Task) -> None:
        """Mark the task's open due/assignment notifications done (badge drops).

        Covers both a generic task (its ``task.due``/``task.assigned`` notifications)
        and a care-reminder task completed via the task queue — the latter's
        per-plant ``care.<type>`` notification is closed too, so completing the
        watering task and confirming the reminder on the dashboard behave alike.
        """
        if not task.tenant_key or not task.key:
            return
        for gk in _task_group_keys(task.key):
            self._mark_group_done(self._safe_lookup(gk, task.tenant_key))

        if task.is_told_by_the_care_path and task.entity_key:
            reminder_type = task.reminder_type
            if reminder_type is not None:
                self.on_care_confirmed(
                    tenant_key=task.tenant_key,
                    plant_key=task.entity_key,
                    reminder_type=reminder_type,
                )

    def on_task_deleted(self, task: Task) -> None:
        """Remove the deleted task's orphaned notifications (no dead action_url).

        A plant's care-reminder task also closes the plant's ``care.<type>`` row —
        as :meth:`on_task_completed` does — but only while that row still announces
        this task: the occurrence is gone, and the row must not keep escalating as
        "overdue" for a task that no longer exists (#3135). The row is marked done,
        not deleted: the single-entry row is reused by the plant's next occurrence.
        """
        if not task.tenant_key or not task.key:
            return
        for gk in _task_group_keys(task.key):
            for notif in self._safe_lookup(gk, task.tenant_key):
                self._delete(notif)

        if task.is_told_by_the_care_path and task.entity_key:
            reminder_type = task.reminder_type
            if reminder_type is None:
                return
            group = self._safe_lookup(_care_group_key(reminder_type, task.entity_key), task.tenant_key)
            reminders = [row for row in group if not is_watering_escalation(row)]
            if reminders and reminders[0].data.get("task_key") == task.key:
                self._mark_group_done(group)

    # ── Care hooks ────────────────────────────────────────────────────

    def sync_care_notification(
        self,
        *,
        tenant_key: str,
        user_key: str,
        plant_key: str,
        plant_label: str,
        reminder_type: ReminderType,
        due_date: datetime | None,
        task_key: str | None = None,
        reset_read: bool = False,
        settle_escalations: bool = False,
        still_confirmable: bool | None = None,
    ) -> None:
        """Upsert the plant's single ``care.<type>`` notification with the new due.

        Guarantees exactly one entry per ``(plant, reminder type)``: a repeated
        interval edit updates the same row (any stray duplicate is pruned) rather
        than piling up a second ``care.watering`` note for the same period
        (TC-REQ-030-066). The notification carries an actionable ``confirm`` button
        driving the §4.2 one-tap callback.

        **A new occurrence is announced when it is due, not when it is created** (REQ-030 §7, #3397). Confirming a
        reminder creates the plant's next task at once. Until that task is due, the row stays what the reader left:
        read, acted on, naming the finished task. :meth:`announce_due_care_notification` puts the due task on it.

        Args:
            reset_read: Whether the call announces a **newly created** task rather than retiming the one the user
                already has. Due already, it takes the row over: unread, no action taken, a new escalation cycle.
                Not due yet, it only ends the previous occurrence: its row and its "Overdue" rows are marked done, and
                the row passes to ``user_key``. A plant without a row gets one that is already read and names no
                task, so the due announcement has a recipient. ``False`` retimes the row in place; the read state and
                the escalation levels already sent stay.

                The flag is not the only evidence (#3135): a call that names a different task than the row does
                announces a new occurrence whatever the caller passed.
            settle_escalations: Mark the "Overdue" rows already sent for this occurrence done **without** starting a
                new cycle (F-30 acceptance-4): the soil needs no water, so they describe nothing open, while the
                row keeps its read state and its escalation level.
            still_confirmable: Whether "Done" is offered although the new date lies ahead, because the care may be
                confirmed from the original day on. Follows ``settle_escalations`` unless given.
        """
        if not tenant_key or not plant_key:
            return

        group_key = _care_group_key(reminder_type, plant_key)
        data = care_notification_data(
            plant_key=plant_key,
            reminder_type=reminder_type,
            task_key=task_key,
            due_date=due_date.isoformat() if due_date else None,
        )
        title = plant_label or plant_key
        body = self._care_body(plant_label or plant_key, reminder_type, due_date)
        early = settle_escalations if still_confirmable is None else still_confirmable
        actions = _confirmable_actions(plant_key, reminder_type, due_date, deferred=early)

        # An escalation row shares the group but follows no source: it is never the
        # row kept, and never pruned as a duplicate of the one kept (#3135 — the
        # newest row of a retimed group used to be the escalation, and the reminder
        # itself was deleted). Only this group can hold one; the task groups cannot.
        group = self._safe_lookup(group_key, tenant_key)
        escalations = [row for row in group if is_watering_escalation(row)]
        existing = [row for row in group if not is_watering_escalation(row)]
        announced_task = existing[0].data.get("task_key") if existing else None
        new_occurrence = reset_read or bool(task_key and announced_task and announced_task != task_key)
        waits_until_due = new_occurrence and not is_due_by_today(due_date)
        if existing and waits_until_due:
            row = existing[0]
            if user_key and user_key != row.user_key:
                # Whoever did the care hears about the next one; the previous recipient may have left the tenant.
                self._update_single(existing, user_key=user_key, title=row.title, body=row.body, data=row.data)
                group = [*escalations, row]
            self._mark_group_done(group)
            return
        if new_occurrence or settle_escalations:
            # A new occurrence ends the previous one's escalation cycle (#3135), and a deferral (F-30) settles the
            # rows of the running one: either way its "Overdue" rows no longer describe anything open.
            self._mark_group_done(escalations)
        if existing:
            self._update_single(
                existing,
                user_key=user_key,
                title=title,
                body=body,
                data=data,
                actions=actions,
                reset_read=new_occurrence,
            )
            if new_occurrence:
                self._reset_escalation(existing[0], tenant_key, due_date)
            return

        # Nobody to address: a background retiming (no acting user) follows an
        # existing note but never invents one — the repository refuses a row
        # without a recipient anyway (MT-045.8). An escalation row of the group is
        # no recipient source either: its recipient may have left the tenant since
        # (#2114), and it announces nothing that a missing reminder would need.
        if not user_key:
            return

        if waits_until_due:
            # Remembers the recipient, and offers nothing: it must not name a task that is not due (#3397).
            data["task_key"] = None
        self._create(
            Notification(
                tenant_key=tenant_key,
                user_key=user_key,
                notification_type=f"care.{reminder_type.value}",
                title=title,
                body=body,
                urgency=NotificationUrgency.NORMAL,
                data=data,
                actions=actions,
                group_key=group_key,
                status=NotificationStatus.DELIVERED,
                read_at=datetime.now(UTC) if waits_until_due else None,
                escalation_level=_escalation_level_already_passed(due_date),
            )
        )

    def follow_care_task_date(self, task: Task) -> None:
        """Repair the care row of an open task that moved without it: a notification write that failed (F-8).

        Touches only a row that names this very task with another due date. A row that still names the occurrence
        before waits for its day (:meth:`announce_due_care_notification`), and none is created.
        """
        if not task.tenant_key or not task.entity_key or not task.key or task.reminder_type is None:
            return
        if task.due_date is None:
            return
        rows = self._safe_lookup(_care_group_key(task.reminder_type, task.entity_key), task.tenant_key)
        row = next((row for row in rows if not is_watering_escalation(row)), None)
        if row is None or row.data.get("task_key") != task.key or _announced_day(row) == utc_day(task.due_date):
            return
        first_day = task.watering_deferral.original_due_date if task.watering_deferral else task.postponed_from
        self.sync_care_notification(
            tenant_key=task.tenant_key,
            user_key="",
            plant_key=task.entity_key,
            plant_label=row.title,
            reminder_type=task.reminder_type,
            due_date=task.due_date,
            task_key=task.key,
            settle_escalations=not is_due_by_today(task.due_date),
            still_confirmable=first_day is not None and is_due_by_today(first_day),
        )

    def announce_due_care_notification(
        self,
        *,
        tenant_key: str,
        plant_key: str,
        plant_label: str,
        reminder_type: ReminderType,
        due_date: datetime | None,
        task_key: str,
        assignee_user_key: str,
        is_active_member: Callable[[str, str], bool],
        reopened_at: datetime | None = None,
    ) -> DueAnnouncement:
        """Announce an open care task that has become due on the plant's row: unread, with its action open (#3397).

        The one place where time, not a change at the source, makes a row unread. The morning dispatch calls it for
        every open care task due by the end of the day, the daily producer for the plant's open watering task. It may
        run any number of times. The row becomes unread

        * when it names a **different** task, or none and was closed before the due day. That is the usual case, the
          next occurrence after a confirmation, and also the repair of a lost announcement (#3135);
        * when it names this task, but was read or acted on **before the day it fell due**. Such a stamp says nothing
          about the due reminder. The escalation levels stay, the occurrence is the same;
        * when the task was reopened after the row was acted on: "Done" was tapped by mistake;
        * when it changes hands (see below): the new recipient has not read it, whoever did before.

        Otherwise it keeps its read state and is only brought in line with the task: a date moved in the task editor,
        the action a reminder retimed ahead of its due day did not offer. A row through which **this** task was
        confirmed is not written, unless the task was reopened since: it is the evidence that the care was recorded.

        **The recipient** is the row's own, while an active member of the tenant, else the task's assignee. With
        neither nothing is written. No row is created: without an acting user there is nobody to address.

        A failing read or write is raised, also after a second write conflict or when the row was deleted meanwhile:
        the caller announces many and counts.
        """
        if not tenant_key or not plant_key or not task_key or not is_due_by_today(due_date):
            return DueAnnouncement.UNCHANGED
        rows = self._repo.list_by_group_key(_care_group_key(reminder_type, plant_key), tenant_key=tenant_key)
        existing = [row for row in rows if not is_watering_escalation(row)]
        if not existing:
            return DueAnnouncement.UNCHANGED
        row = existing[0]
        announced_task = row.data.get("task_key")
        if announced_task == task_key and row.is_confirmed(reopened_at=reopened_at):
            return DueAnnouncement.UNCHANGED

        candidates = (row.user_key, assignee_user_key)
        recipient = next((user for user in candidates if user and is_active_member(user, tenant_key)), None)
        if recipient is None:
            return DueAnnouncement.NO_RECIPIENT

        closed_early = _closed_before_due_day(row, due_date)
        reopened = row.acted_before(reopened_at)
        new_occurrence = announced_task != task_key if announced_task else closed_early
        becomes_unread = new_occurrence or closed_early or reopened or recipient != row.user_key
        data = care_notification_data(
            plant_key=plant_key,
            reminder_type=reminder_type,
            task_key=task_key,
            due_date=due_date.isoformat() if due_date else None,
        )
        actions = care_notification_actions(plant_key=plant_key, reminder_type=reminder_type)
        if not becomes_unread and row.data == data and row.actions == actions:
            return DueAnnouncement.UNCHANGED

        if new_occurrence:
            self._mark_group_done([escalation for escalation in rows if is_watering_escalation(escalation)])
        if becomes_unread and row.key:
            # Before the row opens, so that no escalation run finds it open at the wrong level.
            passed = _escalation_level_already_passed(due_date)
            level = passed if new_occurrence else max(passed, row.escalation_level)
            self._repo.reset_escalation_level(row.key, tenant_key=tenant_key, level=level)
        written = self._update_single(
            existing,
            user_key=recipient,
            title=plant_label or plant_key,
            body=self._care_body(plant_label or plant_key, reminder_type, due_date),
            data=data,
            actions=actions,
            reset_read=becomes_unread,
        )
        if not written:
            raise WriteConflictError("notifications")
        return DueAnnouncement.WRITTEN

    def on_care_confirmed(
        self,
        *,
        tenant_key: str,
        plant_key: str,
        reminder_type: ReminderType,
    ) -> None:
        """Mark the plant's ``care.<type>`` notification done after confirmation."""
        if not tenant_key or not plant_key:
            return
        group_key = _care_group_key(reminder_type, plant_key)
        self._mark_group_done(self._safe_lookup(group_key, tenant_key))

    def on_run_watered(self, *, tenant_key: str, answered: Sequence[Task], plant_keys: Sequence[str]) -> None:
        """What :meth:`on_task_completed` does for each of ``answered`` and :meth:`on_care_confirmed` for the watering
        of each plant, in one read and one write: a run has hundreds of plants (#3493)."""
        if not tenant_key:
            return
        groups = [group for task in answered if task.key for group in _task_group_keys(task.key)]
        groups += [
            _care_group_key(task.reminder_type, task.entity_key)
            for task in answered
            if task.is_told_by_the_care_path and task.entity_key and task.reminder_type is not None
        ]
        groups += [_care_group_key(ReminderType.WATERING, plant_key) for plant_key in plant_keys]
        rows = self._repo.list_by_group_keys(groups, tenant_key=tenant_key)
        still_open = [row.key for row in rows if row.key and (row.read_at is None or row.acted_at is None)]
        self._repo.mark_done(still_open, datetime.now(UTC))

    # ── Escalation hook ───────────────────────────────────────────────

    def on_notification_escalated(
        self,
        notification: Notification,
        *,
        tenant_key: str,
        escalation_level: int,
    ) -> bool:
        """Follow an overdue escalation onto the escalated row (ADR-008 boundary 3, F-8).

        The overdue-watering escalation (:meth:`NotificationEngine.escalate_overdue`)
        sends a *new* escalation notification — an event, born in the engine — and
        has to record on the **existing** care row that this level has been reached,
        so the next run does not escalate the same level again. That second write
        follows a change instead of creating one: it is a propagation write, and the
        row it lands on is the same ``care.*`` row :meth:`sync_care_notification`
        maintains. One owner per row is why it lives here (the #548 two-writers shape).

        The stamp is the **claim** of the escalation: the engine only sends the
        escalation notification when this method returns ``True``.

        * **One conditional write.** :meth:`INotificationRepository.claim_escalation_level`
          filters on key, tenant and "level still below" and updates in the same
          statement, so of two overlapping runs that both read the row at the old
          level exactly one gets ``True``. The update is partial: ``read_at``,
          ``acted_at`` and every other field stay as stored.
        * **Still the selected occurrence.** The claim also requires the stored row
          to be unacted and to announce the due date of the row as passed in: a
          watering or a new occurrence between the overdue read and the claim
          writes nothing and sends nothing (#3135).
        * **Fail-closed per tenant.** An empty ``tenant_key``, a row without a key,
          or a row of another tenant — as passed in, or as stored — writes nothing
          and returns ``False``.
        * **No retry.** A failing write is logged and answered ``False``: the level
          stays unclaimed and the next run tries again, rather than an escalation
          being sent that was never recorded.

        Returns:
            ``True`` when this call raised the level and the escalation may be sent,
            ``False`` when nothing was written.
        """
        if not tenant_key or not notification.key or notification.tenant_key != tenant_key:
            return False
        # The occurrence the row was selected as: the claim only lands while the row
        # still announces it and is not acted on (#3135).
        due_date = notification.data.get("due_date") if isinstance(notification.data, dict) else None
        if not isinstance(due_date, str) or not due_date:
            return False
        try:
            claimed = self._repo.claim_escalation_level(
                notification.key,
                tenant_key=tenant_key,
                escalation_level=escalation_level,
                due_date=due_date,
            )
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            logger.warning("notification_propagation_escalation_claim_failed", key=notification.key)
            return False
        return claimed is not None

    # ── Internal helpers ──────────────────────────────────────────────

    @staticmethod
    def _task_due_data(task: Task) -> dict[str, str | None]:
        return {
            "task_key": task.key,
            "entity_key": task.entity_key,
            "entity_type": task.entity_type,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "action_url": f"/aufgaben/tasks/{task.key}",
        }

    @staticmethod
    def _task_due_body(task: Task) -> str:
        due = _due_label(task.due_date)
        return f"Task due{f' on {due}' if due else ''}: {task.name}"

    @staticmethod
    def _task_assigned_body(task: Task) -> str:
        due = _due_label(task.due_date)
        return f"You were assigned{f' (due {due})' if due else ''}: {task.name}"

    @staticmethod
    def _care_body(plant_label: str, reminder_type: ReminderType, due_date: datetime | None) -> str:
        due = _due_label(due_date)
        return f"{reminder_type.value} due{f' on {due}' if due else ''}: {plant_label}"

    def _safe_lookup(self, group_key: str, tenant_key: str) -> list[Notification]:
        try:
            return self._repo.list_by_group_key(group_key, tenant_key=tenant_key)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            if self._all_or_nothing:
                raise
            logger.warning("notification_propagation_lookup_failed", group_kind=_group_kind(group_key))
            return []

    def _create(self, notification: Notification) -> None:
        try:
            self._repo.create(notification)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            if self._all_or_nothing:
                raise
            logger.warning(
                "notification_propagation_create_failed",
                group_kind=_group_kind(notification.group_key),
            )

    def _delete(self, notification: Notification) -> None:
        if not notification.key:
            return
        try:
            self._repo.delete(notification.key)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            if self._all_or_nothing:
                raise
            logger.warning("notification_propagation_delete_failed", key=notification.key)

    def _reset_escalation(self, notification: Notification, tenant_key: str, due_date: datetime | None) -> None:
        """A new occurrence, a new escalation cycle (#3135) — its own conditional write.

        It starts at the level of the occurrence's age, 0 unless it is overdue already (#3397).

        The level of the previous occurrence would otherwise hold back (level 3:
        never again) or skip the first steps of this one. Not part of the refresh
        write: :meth:`INotificationRepository.update` leaves the level alone, so a
        claim that lands between the refresh's read and write is not undone.
        """
        if not notification.key:
            return
        try:
            level = _escalation_level_already_passed(due_date)
            self._repo.reset_escalation_level(notification.key, tenant_key=tenant_key, level=level)
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            if self._all_or_nothing:
                raise
            logger.warning("notification_propagation_escalation_reset_failed", key=notification.key)

    def _delete_group_for_user(self, group_key: str, tenant_key: str, user_key: str | None) -> None:
        for notif in self._safe_lookup(group_key, tenant_key):
            if user_key is None or notif.user_key == user_key:
                self._delete(notif)

    def _update_single(
        self,
        existing: list[Notification],
        *,
        user_key: str,
        title: str,
        body: str,
        data: dict,
        actions: list[NotificationAction] | None = None,
        reset_read: bool = False,
    ) -> bool:
        """Update the newest matching notification and prune any duplicates.

        Keeping only the newest row (the list is sorted newest-first) enforces the
        "exactly one" idempotency guarantee even if a stray duplicate slipped in.

        **The write is inline, deliberately.** Extracting it into a helper reads
        better and costs reach: the #1516 guard
        (``tests/unit/guards/test_merge_mode_repositories_reject_none_writes.py``)
        scans **per function** for "clears a field and then writes a full model", so a
        clear here plus a write one method over is invisible to it — the blind spot
        that file names in its own docstring, with v0050 as the live example. The
        ``read_at``/``acted_at`` clear below is one of the sites it watches, so the
        two stay in the same function.

        **The write retries once, and does not swallow what it cannot handle.** It sat
        in a bare ``except Exception: logger.warning(...)``, and #1515 then mapped
        ArangoDB's 1200 onto :class:`WriteConflictError` in exactly this path — so the
        broad clause silently began absorbing a *retryable* loss. A refresh that loses
        the race is not "logged and forgotten": the row keeps the previous
        occurrence's title, body and — under ``reset_read`` — its read state, which is
        the single-entry guarantee this class exists to give (#769).

        One retry, not a loop: the contending writer is another propagation of the
        same group, so a second conflict means sustained contention on one row and the
        answer is a warning with the attempt count, not a spin. Anything other than the
        two expected failures propagates — a propagation that fails for a reason
        nobody anticipated has to surface.

        Returns:
            Whether the row was written; ``False`` after a second conflict and for a row deleted meanwhile.
        """
        if not existing:
            return False
        keep, *duplicates = existing
        for dup in duplicates:
            self._delete(dup)
        if not keep.key:
            return False

        keep.user_key = user_key or keep.user_key
        keep.title = title
        keep.body = body
        keep.data = data
        if actions is not None:
            keep.actions = actions
        if reset_read:
            keep.read_at = None
            keep.acted_at = None
            keep.acted_action_id = None  # the choice was about the previous occurrence (#3397)

        for attempt in (1, 2):
            try:
                self._repo.update(keep.key, keep)
                return True
            except WriteConflictError:
                if self._all_or_nothing:
                    raise  # the transaction reads its own snapshot: a second attempt inside it cannot win
                if attempt == 1:
                    continue
                logger.warning("notification_propagation_update_conflict", key=keep.key, attempts=attempt)
            except NotFoundError:
                # The row was deleted between the lookup and this write (a concurrent
                # `on_task_deleted` / group prune). Nothing to refresh, and nothing wrong.
                logger.info("notification_propagation_update_vanished", key=keep.key)
                return False
        return False

    def _mark_group_done(self, notifications: list[Notification]) -> None:
        """Stamp ``read_at`` + ``acted_at`` so the group drops out of the badge."""
        now = datetime.now(UTC)
        for notif in notifications:
            if not notif.key:
                continue
            if notif.read_at is not None and notif.acted_at is not None:
                continue
            try:
                self._repo.mark_read(notif.key, now)
                self._repo.mark_acted(notif.key, now)
            except SoftTimeLimitExceeded:
                raise
            except Exception:
                if self._all_or_nothing:
                    raise
                logger.warning("notification_propagation_mark_done_failed", key=notif.key)
