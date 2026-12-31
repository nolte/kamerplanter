"""Notification service — coordinates engine, repositories and channels."""

from __future__ import annotations

import random
import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from app.common.datetimes import as_utc
from app.common.enums import ReminderType
from app.common.exceptions import ValidationError, WriteConflictError
from app.common.log_privacy import log_subject, log_tenant, loggable_endpoint_host, loggable_error
from app.common.notification_targets import ha_channel_grant_references, validate_ha_channel_config
from app.common.stored_documents import naming_what_it_was_needed_for, owned_or_conflict
from app.common.url_safety import validate_apprise_urls, validate_push_endpoint
from app.domain.engines.apprise_url_secrets import APPRISE_CHANNEL, URLS, URLS_ENCRYPTED, resolve_masked_urls
from app.domain.engines.notification_engine import NotificationEngine
from app.domain.interfaces.notification_preference_repository import (
    INotificationPreferenceRepository,
)
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.models.notification import (
    CARE_TYPE_PREFIX,
    DISMISS_ACTION,
    ChannelPreference,
    Notification,
    NotificationPreferences,
    NotificationStatus,
    NotificationUrgency,
)
from app.domain.services.ha_entity_grant_service import DenyAllHaEntityGate, HaEntityGate, require_granted
from app.domain.services.notification_propagation_service import care_notification_actions, care_notification_data

if TYPE_CHECKING:
    from app.domain.services.care_reminder_service import CareReminderService

logger = structlog.get_logger()

# SEC-003 — per-user cap on stored Web Push subscriptions. When exceeded by a
# new endpoint, the oldest subscription is evicted (FIFO) so the newest device
# always works.
MAX_PWA_SUBSCRIPTIONS_PER_USER = 20
#: The frost warning names at most this many beds in its text and carries at most this many keys (WP 8.20).
FROST_BEDS_NAMED_MAX = 5
FROST_BEDS_DATA_MAX = 50
FROST_BED_NAME_MAX = 60


def _frost_bed_label(name: str) -> str:
    """A user-given bed name as it appears in a notification text: control characters and line breaks out, cut."""
    clean = "".join(ch if ch.isprintable() else " " for ch in name).strip()
    return clean[:FROST_BED_NAME_MAX] or "-"


#: How long a confirmation that names no task counts as a repetition of the last one (#3397). Clients retry within
#: seconds: Home Assistant gives a request up after 30 s, and a person taps again when nothing seems to happen. No
#: reminder recurs in less than a day, so the window cannot swallow the confirmation of a later occurrence.
CONFIRM_REPLAY_WINDOW = timedelta(minutes=5)

#: Attempts at a write a person waits for while other calls write the same rows.
_ATTEMPTS = 8
#: No attempt begins later than this. One attempt at a row somebody else holds takes the second the server waits for
#: the lock, which no request can shorten: the second one still begins, and the reader has an answer after about 2 s.
_LAST_ATTEMPT_AFTER_SECONDS = 1.2


def _again_after_a_conflict[T](write: Callable[[], T]) -> T:
    """*write*, repeated for a short while when another call holds its documents; the last refusal is raised.

    The pause is random. Two claims on different rows of one task each write both rows, so they can refuse each
    other; with equal pauses they did so again on every attempt and both callers got the conflict.
    """
    started = time.monotonic()
    for attempt in range(1, _ATTEMPTS):
        try:
            return write()
        except WriteConflictError:
            if time.monotonic() - started > _LAST_ATTEMPT_AFTER_SECONDS:
                raise
            time.sleep(random.uniform(0.01, 0.05) * attempt)  # noqa: S311 — spacing, not a secret
    return write()


def require_accepted_action(notification: Notification, action_id: str) -> None:
    """Refuse an ``action_id`` the notification does not know (422, #3397): it is stored and shown to clients.

    Until #3397 any text was taken, stamped the row as acted and was dropped.
    """
    if not notification.accepts_action(action_id):
        raise ValidationError(
            "This notification does not offer that action.",
            details=[{"field": "action_id", "reason": "Not an action of this notification.", "code": "unknown_action"}],
        )


class NotificationService:
    """Service layer for notification operations.

    Thin orchestration layer between API endpoints and the
    NotificationEngine. Handles CRUD for notifications and preferences,
    delegates delivery logic to the engine.
    """

    def __init__(
        self,
        engine: NotificationEngine,
        notification_repo: INotificationRepository,
        preference_repo: INotificationPreferenceRepository,
        ha_entity_grants: HaEntityGate | None = None,
    ) -> None:
        self._engine = engine
        self._notification_repo = notification_repo
        self._preference_repo = preference_repo
        # MT-015 (#2112): a Home Assistant destination must be granted to the tenant
        # it is saved in. Absent, nothing is granted (fail-closed).
        self._ha_entity_gate: HaEntityGate = ha_entity_grants or DenyAllHaEntityGate()

    # ── Sending ───────────────────────────────────────────────────────

    async def send_notification(
        self,
        user_key: str,
        tenant_key: str,
        notification_type: str,
        title: str,
        body: str,
        *,
        urgency: NotificationUrgency = NotificationUrgency.NORMAL,
        data: dict | None = None,
        actions: list[dict] | None = None,
        image_url: str | None = None,
        group_key: str | None = None,
        ha_event_type: str | None = None,
    ) -> dict:
        """Create and send a notification to a user."""
        from app.domain.models.notification import NotificationAction

        parsed_actions = []
        if actions:
            parsed_actions = [NotificationAction(**a) for a in actions]

        notification = Notification(
            notification_type=notification_type,
            title=title,
            body=body,
            urgency=urgency,
            data=data or {},
            actions=parsed_actions,
            image_url=image_url,
            group_key=group_key,
            ha_event_type=ha_event_type,
        )

        return await self._engine.notify(user_key, tenant_key, notification)

    async def send_care_notifications(
        self,
        tenant_key: str,
        due_tasks: list[dict],
    ) -> dict:
        """Send notifications for due care tasks (called by Celery).

        Groups tasks by user_key and sends batched notifications.

        due_tasks: list of dicts with keys:
            user_key, task_key, plant_key, plant_name, reminder_type, urgency, due_date

        A care task of no known type (``reminder_type`` ``None``) is announced as ``care.reminder`` without a
        confirming action: there is nothing the tap could record.

        A user who cannot be served is logged and skipped. Only when nobody could be served is the last error raised:
        nothing was sent then, so the caller may start again (#3466).
        """
        if not due_tasks:
            return {"status": "empty", "users_notified": 0}

        # Group by user
        by_user: dict[str, list[dict]] = defaultdict(list)
        for task in due_tasks:
            by_user[task["user_key"]].append(task)

        users_notified = 0
        total_sent = 0
        failure: Exception | None = None

        for user_key, tasks in by_user.items():
            try:
                result = await self._engine.notify_batch(
                    user_key=user_key,
                    tenant_key=tenant_key,
                    notifications=self._due_care_notifications(user_key, tasks),
                )
            except SoftTimeLimitExceeded:
                raise
            except Exception as exc:
                failure = exc
                logger.error(
                    "care_notifications_user_failed",
                    subject=log_subject(user_key),
                    tenant=log_tenant(tenant_key),
                    error=loggable_error(exc, user_key=user_key),
                )
                continue
            users_notified += 1
            total_sent += result.get("sent", 0)

        if failure is not None and not users_notified:
            raise failure

        logger.info(
            "care_notifications_sent",
            tenant=log_tenant(tenant_key),
            users_notified=users_notified,
            total_sent=total_sent,
        )

        return {
            "status": "complete",
            "users_notified": users_notified,
            "total_sent": total_sent,
        }

    @staticmethod
    def _due_care_notifications(user_key: str, tasks: list[dict[str, Any]]) -> list[Notification]:
        """One notification per due care task of *user_key*."""
        notifications = []
        for task in tasks:
            urgency_map = {
                "overdue": NotificationUrgency.HIGH,
                "due_today": NotificationUrgency.NORMAL,
                "upcoming": NotificationUrgency.LOW,
            }
            urgency = urgency_map.get(task.get("urgency", "normal"), NotificationUrgency.NORMAL)

            raw_type = task.get("reminder_type")
            reminder_type = ReminderType(raw_type) if raw_type else None
            kind = reminder_type.value if reminder_type is not None else "reminder"
            plant_key = task.get("plant_key") or ""

            notification = Notification(
                notification_type=f"{CARE_TYPE_PREFIX}{kind}",
                title=f"{task.get('plant_name', 'Plant')}",
                body=f"{kind} due: {task.get('plant_name', '')}",
                urgency=urgency,
                data=care_notification_data(
                    plant_key=plant_key,
                    reminder_type=reminder_type,
                    task_key=task.get("task_key"),
                    due_date=task.get("due_date"),
                ),
                actions=care_notification_actions(plant_key=plant_key, reminder_type=reminder_type),
                group_key=f"care:{user_key}:{kind}",
            )
            notifications.append(notification)
        return notifications

    async def send_frost_forecast_notifications(
        self,
        tenant_key: str,
        user_keys: list[str],
        *,
        site_key: str,
        site_name: str,
        expected_date: date,
        min_temp: float | None,
        source: str | None,
        frost_beds: Sequence[tuple[str, str]] = (),
    ) -> dict:
        """Emit a proactive frost early-warning to a tenant's users (Issue #392).

        Idempotent per ``(site_key, expected frost date)`` via ``group_key``. Rather
        than a group-wide once-only guard, recipients are tracked per event
        (Issue #409, F3): the set of members already announced for this
        ``(group_key, tenant_key)`` is derived from persisted notification rows and
        only *newly-eligible* members are topped up on later runs — so a member who
        joins after the first daily run but before the frost date still receives the
        already-announced warning, and prior recipients are never re-notified. A new
        or earlier frost date yields a new ``group_key`` and therefore a fresh
        announcement. User notification preferences are honoured by the underlying
        ``send_notification`` path.

        Args:
            tenant_key: Owning tenant of the site (R10 tenant isolation).
            user_keys: Recipient user keys (the tenant's active members).
            site_key: Site the frost is expected for (idempotency key part).
            site_name: Human-readable site name for the message body.
            expected_date: Earliest in-horizon frost date (idempotency key part).
            min_temp: Expected minimum temperature in °C for that night.
            source: Provenance of the forecast (e.g. ``open-meteo``).
            frost_beds: ``(key, name)`` of the beds the warning names (``frost_risk = high``, WP 8.20); the
                idempotency key is unchanged, the list does not re-announce a warning.

        Returns:
            ``{"status": "deduplicated"|"empty"|"complete", "users_notified": int}``.
            ``users_notified`` counts only genuinely delivered sends (Issue #409, F5).
        """
        group_key = f"frost-forecast:{site_key}:{expected_date.isoformat()}"

        # F3 (Issue #409) — per-recipient top-up: the members already announced for
        # this (site_key, forecast_date) event are derived from persisted rows via
        # the index-backed projected read, so only newly-eligible members are sent
        # to (mid-event joiners included) without re-notifying prior recipients.
        already_notified = self._notification_repo.find_notified_user_keys(group_key, tenant_key=tenant_key)
        pending = [user_key for user_key in user_keys if user_key not in already_notified]

        if not pending:
            if already_notified:
                logger.info(
                    "frost_forecast_notification_deduplicated",
                    tenant=log_tenant(tenant_key),
                    site_key=site_key,
                    group_key=group_key,
                    already_notified=len(already_notified),
                )
                return {"status": "deduplicated", "users_notified": 0}
            return {"status": "empty", "users_notified": 0}

        temp_text = f"{min_temp} °C" if min_temp is not None else "unknown"
        title = "Frost warning"
        body = f"Frost is expected for {site_name} on the night of {expected_date.isoformat()} (min. {temp_text})."
        shown = [_frost_bed_label(name) for _key, name in frost_beds[:FROST_BEDS_NAMED_MAX]]
        if shown:
            more = len(frost_beds) - len(shown)
            body += f" Beds at frost risk: {', '.join(shown)}" + (f" and {more} more." if more > 0 else ".")
        data = {
            "site_key": site_key,
            "expected_date": expected_date.isoformat(),
            "min_temp": min_temp,
            "source": source,
            "frost_bed_keys": [key for key, _name in frost_beds[:FROST_BEDS_DATA_MAX]],
        }

        users_notified = 0
        for user_key in pending:
            result = await self.send_notification(
                user_key=user_key,
                tenant_key=tenant_key,
                notification_type="frost_forecast_warning",
                title=title,
                body=body,
                urgency=NotificationUrgency.HIGH,
                data=data,
                group_key=group_key,
            )
            # F5 (Issue #409) — only a genuine delivery counts as reach; deduplicated,
            # queued_quiet_hours, no_channels and failed sends must not inflate the metric.
            if result.get("status") == "delivered":
                users_notified += 1

        logger.info(
            "frost_forecast_notifications_sent",
            tenant=log_tenant(tenant_key),
            site_key=site_key,
            expected_date=expected_date.isoformat(),
            recipients=len(pending),
            users_notified=users_notified,
        )
        return {"status": "complete", "users_notified": users_notified}

    async def send_email_digest(
        self,
        user_key: str,
        since: datetime,
        *,
        tenant_is_active: Callable[[str], bool] | None = None,
    ) -> dict:
        """Send one digest email summarising the user's notifications since ``since``.

        Collects all notifications created in the window and delivers them as a
        single batch email through the registered ``email`` channel, reusing its
        batch HTML rendering (REQ-030).

        The recipient is the account's confirmed address (#1885), resolved here
        and not accepted from the caller. Returns a dict
        ``{"status": "sent"|"empty"|"failed"|"no_confirmed_address", "count": int}``.
        An empty window sends no mail; an account without a confirmed address
        gets none (``"no_confirmed_address"``); a missing/unhealthy channel or a
        failed send returns ``"failed"`` without raising.

        ``tenant_is_active`` (REQ-056 §5.2) drops every notification about a tenant
        it answers ``False`` for — a suspended or pending-deletion tenant resolves
        for nobody, and the digest would otherwise deliver what was created about it
        before the suspension. The beat hands it the recipient's membership rule
        (#2114): a tenant the user is no longer an active member of is dropped too.
        A notification without a tenant (account-level) stays. A window left empty
        by the filter sends no mail.
        """
        notifications = self._notification_repo.list_for_user_since(user_key, since)
        if tenant_is_active is not None:
            notifications = [n for n in notifications if not n.tenant_key or tenant_is_active(n.tenant_key)]
        if not notifications:
            return {"status": "empty", "count": 0}

        channel = self._engine._channel_registry.get("email")
        if channel is None:
            logger.warning("email_digest_channel_unavailable", subject=log_subject(user_key))
            return {"status": "failed", "count": 0}

        to_email = self._engine.resolve_email_recipient(user_key)
        if to_email is None:
            logger.warning("email_digest_no_confirmed_address", subject=log_subject(user_key))
            return {"status": "no_confirmed_address", "count": len(notifications)}

        result = await channel.send_batch(notifications, {"email": to_email})
        if not result.success:
            logger.warning(
                "email_digest_send_failed",
                subject=log_subject(user_key),
                error=loggable_error(result.error or "", user_key=user_key),
            )
            return {"status": "failed", "count": len(notifications)}

        logger.info("email_digest_sent", subject=log_subject(user_key), count=len(notifications))
        return {"status": "sent", "count": len(notifications)}

    # ── Read operations ───────────────────────────────────────────────

    def list_notifications(
        self,
        user_key: str,
        tenant_key: str | None = None,
        limit: int = 50,
        offset: int = 0,
        *,
        unread_only: bool = False,
    ) -> list[Notification]:
        """List notifications for a user."""
        status_filter = None
        if unread_only:
            status_filter = NotificationStatus.DELIVERED

        return self._notification_repo.list_for_user(
            user_key=user_key,
            tenant_key=tenant_key,
            status=status_filter,
            limit=limit,
            offset=offset,
        )

    def count_unread(
        self,
        user_key: str,
        tenant_key: str | None = None,
    ) -> int:
        """Count unread notifications for a user."""
        return self._notification_repo.count_unread(user_key, tenant_key)

    def get_notification(
        self,
        notification_key: str,
        tenant_key: str,
        user_key: str | None = None,
    ) -> Notification | None:
        """Fetch one notification, enforcing tenant + owner scoping (fail-closed).

        Returns ``None`` when the notification is absent, belongs to another tenant
        or (when ``user_key`` is given) to another user — never disclosing the
        difference, so a foreign key is indistinguishable from a missing one
        (SEC-B4). A row without a recipient is nobody's (MT-045.8, #2144): it used
        to pass the owner check for every member, although no inbox lists it.
        Backs the §4.2 actionable callback, which must inspect the
        notification's source before confirming it. A row that no longer satisfies the
        model is a 409 for its recipient and absent for everybody else (#1061).
        """
        repo = self._notification_repo
        notif = owned_or_conflict(
            lambda: repo.get(notification_key),
            lambda: (
                repo.stored_owner(notification_key) == tenant_key
                and (user_key is None or repo.stored_recipient(notification_key) == user_key)
            ),
            entity="Notification",
            key=notification_key,
        )
        if notif is None:
            return None
        if notif.tenant_key != tenant_key:
            return None
        if user_key is not None and notif.user_key != user_key:
            return None
        return notif

    def mark_read(self, notification_key: str, tenant_key: str, user_key: str | None = None) -> Notification | None:
        """Mark a notification as read. Returns None if not found or ownership check fails."""
        if self.get_notification(notification_key, tenant_key, user_key) is None:
            return None
        # notification-write-ok: user-action: the reader marked their own row read
        # (REQ-030 §5.2). Nothing at the source changed — the reader did — so this write
        # is not on the propagation path.
        return _again_after_a_conflict(lambda: self._notification_repo.mark_read(notification_key, datetime.now(UTC)))

    def mark_acted(
        self,
        notification_key: str,
        tenant_key: str,
        action_id: str,
        user_key: str | None = None,
    ) -> Notification | None:
        """Mark a notification action as performed, and the row read. None if not found or ownership check fails.

        The latest action is the one stored, with one exception: a dismissal does not replace an action already
        taken, so a confirmed reminder does not read as dismissed afterwards (#3397).

        Raises:
            ValidationError: the notification does not know the action (422).
        """
        notif = self.get_notification(notification_key, tenant_key, user_key)
        if notif is None:
            return None
        require_accepted_action(notif, action_id)
        keeps_its_action = (
            action_id == DISMISS_ACTION and notif.acted_at is not None and notif.acted_action_id is not None
        )
        return _again_after_a_conflict(
            lambda: self._stamp_acted(notification_key, datetime.now(UTC), None if keeps_its_action else action_id)
        )

    def _stamp_acted(self, notification_key: str, now: datetime, action_id: str | None) -> Notification | None:
        """Mark the reader's row read, and acted on with *action_id*; ``None`` leaves a stored action as it is."""
        # notification-write-ok: user-action: the reader acted on their own row (REQ-030 §5.2), as in mark_read.
        read = self._notification_repo.mark_read(notification_key, now)
        if action_id is None:
            return read
        # notification-write-ok: user-action: the same tap
        return self._notification_repo.mark_acted(notification_key, now, action_id)

    def confirm_care_notification(
        self,
        notification: Notification,
        action_id: str,
        *,
        care: CareReminderService,
        task_key_given: bool,
        user_key: str,
    ) -> Notification:
        """Record the care *notification* announces, at most once, and return the row as it is afterwards (#3397).

        *notification* is the row as the caller read it; it accepts *action_id* (:func:`require_accepted_action`).

        **Once per announced task.** The row is claimed for the task it named when it was read. Of any number of
        calls, at the same time or one after the other and on any of the recipient's rows for that task, one records.
        Claim and care are stored in one transaction (F-9): a confirmation that fails leaves no claim behind.
        A task that was reopened after it was confirmed can be confirmed again.

        **Not before it is due.** A row that names a task whose day has not come refuses the confirmation (422) and
        stays as it is (:meth:`CareReminderService.require_due_reminder`).

        **The next occurrence.** The row stays read and acted on until the plant's next reminder is due and takes it
        over (:meth:`NotificationPropagationService.announce_due_care_notification`). A repeated call that names its
        task (``task_key_given``) is told apart by the route. One that names none looks like a confirmation of
        the next watering; it is taken for a repetition while the last confirmation is younger than
        :data:`CONFIRM_REPLAY_WINDOW` and the task the row names was not reopened since.

        Raises:
            StoredDocumentInvalidError: a document the confirmation needs can no longer be read; nothing is stored.
            WriteConflictError: somebody else held one of the documents for about two seconds; nothing is stored.
        """
        reminder = notification.confirmable_reminder()
        if reminder is None:
            raise ValueError("Not a confirmable care notification; call require_accepted_action first.")
        plant_key, reminder_type = reminder
        with naming_what_it_was_needed_for(f"the {reminder_type.value} of plant '{plant_key}'"):
            self._confirm_care(
                notification,
                action_id,
                plant_key,
                reminder_type,
                care=care,
                task_key_given=task_key_given,
                user_key=user_key,
            )
        return self._notification_repo.get(notification.key or "") or notification

    def _confirm_care(
        self,
        notification: Notification,
        action_id: str,
        plant_key: str,
        reminder_type: ReminderType,
        *,
        care: CareReminderService,
        task_key_given: bool,
        user_key: str,
    ) -> None:
        tenant_key = notification.tenant_key
        task_key = notification.data.get("task_key")
        now = datetime.now(UTC)
        reopened_at = as_utc(care.reopened_at(task_key, tenant_key=tenant_key))
        if notification.is_confirmed(reopened_at=reopened_at):
            return
        # A call that names no task has only the window to tell a repetition; a reopened task was taken back.
        since = now if task_key_given else max(now - CONFIRM_REPLAY_WINDOW, reopened_at or now - CONFIRM_REPLAY_WINDOW)
        if not task_key_given and care.confirmed_since(plant_key, reminder_type, since, tenant_key=tenant_key):
            if task_key and not care.is_completed_reminder(task_key, plant_key, tenant_key=tenant_key):
                return  # it announces the next occurrence, which stays open
            _again_after_a_conflict(
                lambda: self._claim(self._notification_repo, notification, action_id, now, reopened_at)
            )
            return
        care.require_due_reminder(task_key, plant_key, reminder_type, tenant_key=tenant_key)

        # The claim holds the rows until the care is stored or refused. A second call waits for them, and its next
        # attempt sees what the first one stored; care recorded meanwhile on another path records nothing either.
        _again_after_a_conflict(
            lambda: care.confirm_announced_reminder(
                plant_key,
                reminder_type,
                announced_task_key=task_key,
                tenant_key=tenant_key,
                user_key=user_key,
                answered_since=since,
                claim=lambda context: self._claim(
                    context.notifications if context.atomic else self._notification_repo,
                    notification,
                    action_id,
                    now,
                    reopened_at,
                ),
            )
        )

    @staticmethod
    def _claim(
        notification_repo: INotificationRepository,
        notification: Notification,
        action_id: str,
        now: datetime,
        reopened_at: datetime | None,
    ) -> bool:
        """Stamp the row confirmed; whether this call is the one that may record the care."""
        # notification-write-ok: user-action: the user taps "Done" on their own notification (REQ-030 §4.2)
        claimed = notification_repo.claim_care_confirmation(notification, action_id, now, reopened_at=reopened_at)
        return claimed is not None and claimed[1]

    # ── Preferences ───────────────────────────────────────────────────

    def get_preferences(self, user_key: str) -> NotificationPreferences:
        """Get user notification preferences (or defaults)."""
        prefs = self._preference_repo.get_by_user(user_key)
        if prefs is not None:
            return prefs
        return NotificationEngine._default_preferences()

    def update_preferences(
        self,
        user_key: str,
        preferences: NotificationPreferences,
        *,
        tenant_key: str,
    ) -> NotificationPreferences:
        """Create or update user notification preferences.

        An Apprise channel's ``urls`` must stay inside the scheme allow-list
        (#1947) and a Home Assistant channel's ``notify_service`` /
        ``tts_entity_id`` / ``tts_service`` inside their shape (#1985) —
        refused with a value-free 422 before anything is stored.

        A Home Assistant ``notify_service`` or ``tts_entity_id`` that *changes*
        must be granted to ``tenant_key`` — the tenant the preferences are saved
        in (MT-015, #2112). An unchanged value is not re-checked, so a user can
        still edit quiet hours with a destination stored before the allowlist;
        the send path checks every destination against the notification's own
        tenant regardless.
        """
        apprise = preferences.channels.get(APPRISE_CHANNEL)
        if apprise is not None:
            # #2113: the stored form is derived from ``urls`` only; and a masked
            # placeholder the client sends back stands for the stored URL.
            apprise.config.pop(URLS_ENCRYPTED, None)
            if URLS in apprise.config:
                apprise.config[URLS] = resolve_masked_urls(apprise.config[URLS], self._stored_apprise_urls(user_key))
                validate_apprise_urls(apprise.config[URLS], owner_key=user_key)
        home_assistant = preferences.channels.get("home_assistant")
        if home_assistant is not None:
            validate_ha_channel_config(home_assistant.config)
            self._require_granted_ha_destinations(user_key, tenant_key, home_assistant.config)
        return self._store_preferences(user_key, preferences)

    def _require_granted_ha_destinations(self, user_key: str, tenant_key: str, config: dict[str, Any]) -> None:
        stored = self._preference_repo.get_by_user(user_key)
        stored_channel = stored.channels.get("home_assistant") if stored is not None else None
        stored_refs = (
            ha_channel_grant_references(stored_channel.config, include_defaults=False) if stored_channel else {}
        )
        changed = {
            f"channels.home_assistant.config.{key}": grant_id
            for key, grant_id in ha_channel_grant_references(config, include_defaults=False).items()
            if stored_refs.get(key) != grant_id
        }
        require_granted(self._ha_entity_gate, tenant_key, changed)
        if self._ha_entity_gate.admits_on_use():
            # Light mode: the destination a send will dial — the default broadcast
            # service included — is granted when the channel is saved.
            require_granted(
                self._ha_entity_gate, tenant_key, ha_channel_grant_references(config, include_defaults=True)
            )

    def _stored_apprise_urls(self, user_key: str) -> list[str]:
        """The decrypted Apprise URLs stored for *user_key* — what a masked placeholder resolves to."""
        stored = self._preference_repo.get_by_user(user_key)
        apprise = stored.channels.get(APPRISE_CHANNEL) if stored is not None else None
        urls = apprise.config.get(URLS) if apprise is not None else None
        return [url for url in urls if isinstance(url, str)] if isinstance(urls, list) else []

    def _store_preferences(
        self,
        user_key: str,
        preferences: NotificationPreferences,
    ) -> NotificationPreferences:
        """Persist preferences without re-validating the Apprise URLs.

        The Web Push subscribe/unsubscribe paths rewrite the whole document; a
        legacy Apprise URL stored before the allow-list must not make a device
        registration fail. Such a URL is never *sent* (the channel re-checks).
        """
        preferences.user_key = user_key
        preferences.updated_at = datetime.now(UTC)
        return self._preference_repo.upsert(preferences)

    # ── Web Push (PWA) subscriptions ──────────────────────────────────

    def subscribe_pwa(
        self,
        user_key: str,
        endpoint: str,
        p256dh: str,
        auth: str,
        user_agent: str | None = None,
    ) -> str:
        """Register a Web Push subscription for the user's ``pwa`` channel.

        Creates the ``pwa`` channel preference if missing, enables it and
        deduplicates subscriptions by ``endpoint``. Persists via the existing
        preferences update path. The endpoint is then removed from every other
        account (#2117): one endpoint, one holder.

        The endpoint is validated against SSRF before being stored (SEC-001):
        it must be https and must not resolve to an internal/non-routable
        address. The number of stored subscriptions is capped per user
        (SEC-003): when a new endpoint exceeds the cap, the oldest subscription
        is evicted (FIFO) so the newest device always works.

        Args:
            user_key: Owning user.
            endpoint: Push service endpoint URL (the subscription identity).
            p256dh: Client public key (base64url).
            auth: Client auth secret (base64url).
            user_agent: Optional originating user agent (stored for display).

        Returns:
            The stored subscription endpoint.

        Raises:
            ValidationError: if the endpoint fails SSRF validation (HTTP 422).
        """
        # SEC-001 — reject SSRF-unsafe endpoints before they are ever dialed.
        validate_push_endpoint(endpoint)

        prefs = self.get_preferences(user_key)
        channel_pref = prefs.channels.get("pwa")
        if channel_pref is None:
            channel_pref = ChannelPreference()
            prefs.channels["pwa"] = channel_pref

        subscriptions = channel_pref.config.setdefault("subscriptions", [])
        # Dedupe by endpoint — replace any existing entry for the same endpoint.
        subscriptions = [s for s in subscriptions if s.get("endpoint") != endpoint]
        subscription: dict = {"endpoint": endpoint, "p256dh": p256dh, "auth": auth}
        if user_agent:
            subscription["user_agent"] = user_agent
        subscriptions.append(subscription)

        # SEC-003 — enforce the per-user cap, evicting oldest first (FIFO).
        if len(subscriptions) > MAX_PWA_SUBSCRIPTIONS_PER_USER:
            evicted = subscriptions[:-MAX_PWA_SUBSCRIPTIONS_PER_USER]
            subscriptions = subscriptions[-MAX_PWA_SUBSCRIPTIONS_PER_USER:]
            logger.info(
                "pwa_subscriptions_evicted",
                subject=log_subject(user_key),
                evicted=len(evicted),
                cap=MAX_PWA_SUBSCRIPTIONS_PER_USER,
            )

        channel_pref.config["subscriptions"] = subscriptions
        channel_pref.enabled = True

        self._store_preferences(user_key, prefs)
        # #2117 — the endpoint is this browser on this device; whoever subscribed it
        # before (the previous user of a shared device) stops receiving through it.
        taken = self._preference_repo.remove_endpoint_from_other_users("pwa", endpoint, user_key)
        logger.info(
            "pwa_subscription_added",
            subject=log_subject(user_key),
            endpoint_host=loggable_endpoint_host(endpoint),
            taken_from_another_account=bool(taken),
        )
        return endpoint

    def unsubscribe_pwa(self, user_key: str, endpoint: str) -> bool:
        """Remove a Web Push subscription identified by ``endpoint``.

        Args:
            user_key: Owning user.
            endpoint: Push service endpoint URL to remove.

        Returns:
            True if a matching subscription was removed, else False.
        """
        prefs = self.get_preferences(user_key)
        channel_pref = prefs.channels.get("pwa")
        if channel_pref is None:
            return False

        subscriptions = channel_pref.config.get("subscriptions", [])
        remaining = [s for s in subscriptions if s.get("endpoint") != endpoint]
        if len(remaining) == len(subscriptions):
            return False

        channel_pref.config["subscriptions"] = remaining
        self._store_preferences(user_key, prefs)
        logger.info(
            "pwa_subscription_removed", subject=log_subject(user_key), endpoint_host=loggable_endpoint_host(endpoint)
        )
        return True

    # ── Channel status ────────────────────────────────────────────────

    async def get_channel_status(self) -> list[dict]:
        """Health status of all registered channels."""
        channels = self._engine._channel_registry.get_available()
        statuses = []
        for channel in channels:
            try:
                healthy = await channel.health_check()
            except Exception:
                healthy = False
                logger.exception("channel_health_check_failed", channel=channel.channel_key)

            statuses.append(
                {
                    "channel_key": channel.channel_key,
                    "healthy": healthy,
                    "supports_actions": channel.supports_actions,
                    "supports_batching": channel.supports_batching,
                }
            )
        return statuses

    # ── Test notification ─────────────────────────────────────────────

    async def send_test(
        self,
        user_key: str,
        tenant_key: str,
        channel_key: str,
    ) -> dict:
        """Send a test notification through a specific channel."""
        notification = Notification(
            user_key=user_key,
            tenant_key=tenant_key,
            notification_type="system.test",
            title="Test Notification",
            body="This is a test notification from Kamerplanter.",
            urgency=NotificationUrgency.LOW,
            data={"test": True},
            group_key=f"test:{user_key}:{channel_key}",
        )

        # Override channel resolution — force specific channel
        channel = self._engine._channel_registry.get(channel_key)
        if channel is None:
            return {"status": "error", "error": f"Channel '{channel_key}' not found"}

        prefs = self._engine._load_preferences(user_key)
        channel_config = self._engine.get_channel_config(user_key, channel_key, prefs)

        try:
            result = await channel.send(notification, channel_config)
            self._engine.prune_expired_subscriptions(user_key, result)
            return {
                "status": "delivered" if result.success else "failed",
                "channel_key": channel_key,
                "success": result.success,
                "error": result.error,
            }
        except Exception as exc:
            logger.exception("test_notification_failed", channel=channel_key)
            return {
                "status": "error",
                "channel_key": channel_key,
                "success": False,
                "error": str(exc),
            }

    # ── Availability ──────────────────────────────────────────────────

    async def is_available(self) -> bool:
        """Return True if at least one channel is registered and healthy."""
        channels = self._engine._channel_registry.get_available()
        if not channels:
            return False

        for channel in channels:
            try:
                if await channel.health_check():
                    return True
            except Exception:
                continue
        return False
