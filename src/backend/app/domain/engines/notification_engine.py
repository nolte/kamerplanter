"""Notification engine — orchestrates delivery across channels."""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from app.common.datetimes import today_utc
from app.common.log_privacy import log_subject, log_tenant, loggable_error, mask_url_paths
from app.domain.engines.notification_channel_registry import NotificationChannelRegistry
from app.domain.interfaces.notification_preference_repository import (
    INotificationPreferenceRepository,
)
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.models.notification import (
    EMAIL_RECIPIENT_KEYS,
    WATERING_ESCALATION_TYPE,
    ChannelPreference,
    ChannelResult,
    EscalationPreference,
    Notification,
    NotificationPreferences,
    NotificationStatus,
    NotificationUrgency,
    QuietHoursPreference,
)
from app.domain.services.notification_propagation_service import NotificationPropagationService

logger = structlog.get_logger()

# Notification types that bypass quiet hours. ``frost_forecast_warning`` is the
# proactive early-warning (Issue #409, F4): high-urgency, so it is delivered
# immediately rather than held until the quiet-hours flush, consistent with the
# reactive ``weather.frost``.
_QUIET_HOURS_BYPASS_TYPES: frozenset[str] = frozenset({"sensor.alert", "weather.frost", "frost_forecast_warning"})

# Dedup key TTL in seconds (24 hours)
_DEDUP_TTL_SECONDS: int = 86400

# Redis key prefix for dedup
_DEDUP_PREFIX: str = "kp:notif:dedup:"


def overdue_cutoff(today: date, days: int) -> datetime:
    """The instant a reminder must be due before to be ``days`` days overdue on ``today`` (#3135).

    Calendar days in UTC: a reminder due on day D reaches ``days`` days overdue on
    day D + ``days``, whatever time of day it is due and whatever time the beat
    runs — everything due before the start of the UTC day ``today - days + 1``.
    Measuring 48 h from the due instant instead would put a reminder due after the
    beat's hour on day +3.
    """
    return datetime.combine(today - timedelta(days=days - 1), time.min, tzinfo=UTC)


class NotificationEngine:
    """Orchestrates notification delivery across channels.

    Responsibilities:
    - Deduplication via Redis
    - Quiet hours enforcement (timezone-aware)
    - Channel resolution from user preferences
    - Fault-tolerant delivery (channel failures are isolated)
    - Escalation of overdue watering reminders
    """

    def __init__(
        self,
        notification_repo: INotificationRepository,
        preference_repo: INotificationPreferenceRepository,
        channel_registry: NotificationChannelRegistry,
        redis_client: object,
        *,
        user_repo: IUserRepository,
        propagation: NotificationPropagationService | None = None,
    ) -> None:
        self._notification_repo = notification_repo
        self._preference_repo = preference_repo
        self._channel_registry = channel_registry
        self._user_repo = user_repo
        self._redis = redis_client
        # ADR-008 boundary 3 (F-8): a write that follows an existing row — the
        # escalation stamp — goes through the propagation owner. Defaulting to one
        # over the same repository keeps every construction site on that path; no
        # engine instance can be built that writes the row directly.
        self._propagation = propagation or NotificationPropagationService(notification_repo)

    # ── Public API ────────────────────────────────────────────────────

    async def notify(
        self,
        user_key: str,
        tenant_key: str,
        notification: Notification,
    ) -> dict:
        """Send a notification to a user.

        Steps:
        1. Dedup check (Redis, 24h TTL)
        2. Load preferences (or defaults)
        3. Quiet hours check — queue for morning if active
        4. Resolve channels (type overrides or default active channels)
        5. Send via each channel (errors caught, not propagated)
        6. Persist notification in DB
        7. Set dedup key in Redis
        """
        # Every line of this run inherits the binding, so the tenant goes in as
        # its salted reference: beside ``subject`` the raw key would join the
        # pseudonym to the tenant (#1989, NFR-011 L-1).
        log = logger.bind(
            subject=log_subject(user_key),
            tenant=log_tenant(tenant_key),
            notification_type=notification.notification_type,
        )

        # 1. Dedup check
        dedup_key = self._build_dedup_key(
            user_key,
            notification.notification_type,
            self._dedup_group(notification),
        )
        if await self._is_duplicate(dedup_key):
            # Not the dedup key: it embeds the account key (#1830, NFR-011 §3.4 L-1).
            # ``subject`` and ``notification_type`` are bound on ``log`` already.
            log.info("notification_deduplicated")
            return {"status": "deduplicated", "channels_sent": [], "channels_failed": []}

        # 2. Preferences
        prefs = self._load_preferences(user_key)

        # 3. Quiet hours
        if self._is_quiet_hours(prefs) and not self._ignores_quiet_hours(notification, prefs):
            log.info("notification_queued_quiet_hours")
            notification.status = NotificationStatus.PENDING
            notification.user_key = user_key
            notification.tenant_key = tenant_key
            notification.data = {**notification.data, "_queued_reason": "quiet_hours"}
            # notification-write-ok: event: quiet hours park this inbound event as PENDING
            # for later channel delivery. The row is BORN here; it follows no change at a
            # source, so it is not the propagation service's to write.
            saved = self._notification_repo.create(notification)
            return {
                "status": "queued_quiet_hours",
                "notification_key": saved.key,
                "channels_sent": [],
                "channels_failed": [],
            }

        # 4. Resolve channels
        channel_keys = self._resolve_channels(notification, prefs)
        if not channel_keys:
            log.warning("no_channels_available")
            notification.status = NotificationStatus.FAILED
            notification.user_key = user_key
            notification.tenant_key = tenant_key
            # notification-write-ok: event: the event reached no deliverable channel. The row
            # is still born here so the in-app centre shows it — again a first
            # materialisation, not a source change being followed.
            saved = self._notification_repo.create(notification)
            return {
                "status": "no_channels",
                "notification_key": saved.key,
                "channels_sent": [],
                "channels_failed": [],
            }

        # 5. Send through each channel — owned by the recipient already, so a
        # channel can attribute its work (the Apprise resolver share, #1995).
        self._own(notification, user_key, tenant_key)
        channels_sent: list[str] = []
        channels_failed: list[str] = []
        results: list[ChannelResult] = []

        for channel_key in channel_keys:
            result = await self._send_to_channel(user_key, channel_key, notification, prefs)
            results.append(result)
            if result.success:
                channels_sent.append(channel_key)
            else:
                channels_failed.append(channel_key)

        # 6. Persist
        notification.user_key = user_key
        notification.tenant_key = tenant_key
        notification.channels_sent = channels_sent
        notification.channels_failed = channels_failed
        notification.status = NotificationStatus.DELIVERED if channels_sent else NotificationStatus.FAILED
        # notification-write-ok: event: the first materialisation of an inbound event
        # after channel dispatch (REQ-030 §4.1). NotificationPropagationService owns the
        # reverse direction — an existing row following its source — not this one.
        saved = self._notification_repo.create(notification)

        # 7. Dedup key
        await self._set_dedup_key(dedup_key)

        log.info(
            "notification_sent",
            notification_key=saved.key,
            channels_sent=channels_sent,
            channels_failed=channels_failed,
        )

        return {
            "status": "delivered" if channels_sent else "failed",
            "notification_key": saved.key,
            "channels_sent": channels_sent,
            "channels_failed": channels_failed,
            "results": [r.model_dump() for r in results],
        }

    async def notify_batch(
        self,
        user_key: str,
        tenant_key: str,
        notifications: list[Notification],
    ) -> dict:
        """Send batch notifications to a user.

        If a channel supports batching, notifications are grouped.
        Otherwise, each notification is sent individually.
        """
        if not notifications:
            return {"status": "empty", "sent": 0, "failed": 0}

        prefs = self._load_preferences(user_key)
        channel_keys = self._resolve_channels(notifications[0], prefs)
        for notif in notifications:  # owned before sending, as in ``notify`` (#1995)
            self._own(notif, user_key, tenant_key)
            notif.channels_sent = []
            notif.channels_failed = []

        total_sent = 0
        total_failed = 0

        def record(channel_key: str, failed: list[Notification]) -> None:
            """Give every member its own result on *channel_key*: a batch can fail for some of them only (#3466)."""
            nonlocal total_sent, total_failed
            failed_ids = {id(notif) for notif in failed}
            for notif in notifications:
                if id(notif) in failed_ids:
                    notif.channels_failed.append(channel_key)
                    total_failed += 1
                else:
                    notif.channels_sent.append(channel_key)
                    total_sent += 1

        for channel_key in channel_keys:
            channel = self._channel_registry.get(channel_key)
            if channel is None:
                record(channel_key, notifications)
                continue

            try:
                channel_config = self.get_channel_config(user_key, channel_key, prefs)
            except Exception:
                # Another channel may have delivered already; see the write below.
                record(channel_key, notifications)
                logger.exception("batch_channel_config_failed", channel=channel_key)
                continue

            if channel.supports_batching:
                try:
                    result = await channel.send_batch(notifications, channel_config)
                    self.prune_expired_subscriptions(user_key, result)
                    if result.success:
                        record(channel_key, [])
                    else:
                        failed_keys = result.failed_notification_keys
                        record(channel_key, [n for n in notifications if not failed_keys or n.key in failed_keys])
                        logger.warning(
                            "batch_channel_failed",
                            channel=channel_key,
                            # A channel's detail can carry a push endpoint, whose
                            # path is the device token (#1796): host only.
                            error=loggable_error(mask_url_paths(result.error or "")),
                        )
                except Exception:
                    record(channel_key, notifications)
                    logger.exception("batch_channel_exception", channel=channel_key)
            else:
                failed = []
                for notif in notifications:
                    result = await self._send_to_channel(user_key, channel_key, notif, prefs)
                    if not result.success:
                        failed.append(notif)
                record(channel_key, failed)

        # The messages are out. A write that fails is logged, never raised: an escaping error costs the remaining rows
        # and users, and can release the morning's claim, which sends everything again (#3466).
        for notif in notifications:
            notif.status = NotificationStatus.DELIVERED if notif.channels_sent else NotificationStatus.FAILED
            try:
                # notification-write-ok: event: batch materialisation, one row per inbound event
                # of the digest. Same class as the single-event path above.
                self._notification_repo.create(notif)
            except SoftTimeLimitExceeded:
                raise  # the run is out of time; the beat keeps its claim
            except Exception as exc:
                logger.error(
                    "batch_notification_not_stored",
                    subject=log_subject(user_key),
                    tenant=log_tenant(tenant_key),
                    notification_type=notif.notification_type,
                    error=loggable_error(exc, user_key=user_key),
                )

        return {"status": "batch_complete", "sent": total_sent, "failed": total_failed}

    async def escalate_overdue(self, tenant_key: str, *, is_active_member: Callable[[str, str], bool]) -> dict:
        """Escalate the tenant's overdue watering reminders.

        Escalation levels, counted in UTC calendar days from the due date the
        reminder announces (REQ-030 §1.2, "Tag 0 = fällig"; never from the row's
        ``created_at``, #3135):
        - Day +2: urgency -> HIGH
        - Day +4: urgency -> CRITICAL
        - Day +7: final warning

        Only the run's own tenant is read (the overdue query is tenant-scoped; an
        empty tenant escalates nothing). One row that fails is logged and skipped —
        it does not abort the tenant's remaining rows.

        A row moves **one level per run**: a reminder first seen long overdue (after
        an outage, or a due date set in the past) is not walked through every level
        in one go — the later levels would hit the 24 h dedup and be recorded as
        reached without ever being sent, the final warning included.

        Args:
            is_active_member: ``(user_key, tenant_key) -> bool`` — whether the row's
                recipient is still an active member of the tenant (#2114). A row of a
                former or deactivated member is neither claimed nor sent. Required on
                purpose: the beat passes the same membership check the due-care
                dispatch uses, and no caller can forget it.

        Returns:
            ``{"escalated": n}`` — the escalation notifications actually written
            (delivered, failed on every channel, queued for quiet hours or kept in-app
            without a channel — each is a row in the user's centre). A claimed level
            whose send the dedup suppressed is not counted, nor one whose send raised;
            either stays claimed (at most once per level, decision 2026-11-27).
        """
        if not tenant_key:
            return {"escalated": 0}

        escalation_config = EscalationPreference()
        escalation_days = escalation_config.escalation_days  # [2, 4, 7]

        escalated_count = 0
        moved_this_run: set[str] = set()
        today = today_utc()

        for level, days in enumerate(escalation_days):
            cutoff = overdue_cutoff(today, days)
            overdue = self._notification_repo.find_overdue_watering(
                overdue_since=cutoff,
                escalation_level=level,
                tenant_key=tenant_key,
            )

            for notif in overdue:
                if notif.key in moved_this_run:
                    continue
                try:
                    if await self._escalate_one(notif, level, tenant_key, is_active_member):
                        escalated_count += 1
                except Exception as exc:  # noqa: BLE001 — one row must not abort the tenant's run
                    logger.warning(
                        "escalation_row_failed",
                        tenant=log_tenant(tenant_key),
                        notification_key=notif.key,
                        escalation_level=level + 1,
                        error=loggable_error(exc),
                    )
                finally:
                    if notif.key:
                        moved_this_run.add(notif.key)

        logger.info(
            "escalation_complete",
            tenant=log_tenant(tenant_key),
            escalated_count=escalated_count,
        )

        return {"escalated": escalated_count}

    async def _escalate_one(
        self,
        notif: Notification,
        level: int,
        tenant_key: str,
        is_active_member: Callable[[str, str], bool],
    ) -> bool:
        """Escalate one overdue row by one level; ``True`` when an escalation notification was written."""
        # #2114 — only an active member of the row's tenant is told about its plants.
        if not is_active_member(notif.user_key, tenant_key):
            return False

        # Check user preferences for watering escalation
        prefs = self._load_preferences(notif.user_key)
        if not prefs.escalation.watering_enabled:
            return False

        new_urgency = NotificationUrgency.HIGH if level == 0 else NotificationUrgency.CRITICAL

        escalation_notif = Notification(
            tenant_key=notif.tenant_key,
            user_key=notif.user_key,
            notification_type=WATERING_ESCALATION_TYPE,
            title=notif.title,
            body=f"Overdue: {notif.body}",
            urgency=new_urgency,
            data={
                **notif.data,
                "escalation_level": level + 1,
                "original_notification_key": notif.key,
            },
            group_key=notif.group_key,
            escalation_level=level + 1,
            parent_notification_key=notif.key,
        )

        # Claim the level on the escalated row FIRST, through the owner of that row
        # (ADR-008 boundary 3, F-8). The stamp is a propagation write — the row
        # already exists and follows the escalation — so it is not this engine's to
        # make. The claim is one conditional write: of two overlapping runs exactly
        # one sends, and a row of another tenant is never claimed. A claimed level
        # whose send then fails stays claimed (logged by the caller): a missed
        # escalation is preferred over a double one.
        claimed = self._propagation.on_notification_escalated(
            notif,
            tenant_key=tenant_key,
            escalation_level=level + 1,
        )
        if not claimed:
            return False

        result = await self.notify(
            user_key=notif.user_key,
            tenant_key=notif.tenant_key,
            notification=escalation_notif,
        )
        # A deduplicated send wrote and sent nothing (#3135: it was counted as escalated).
        return bool(result.get("notification_key"))

    # ── Channel resolution ────────────────────────────────────────────

    def _resolve_channels(
        self,
        notification: Notification,
        prefs: NotificationPreferences,
    ) -> list[str]:
        """Resolve channel keys from type overrides or default preferences.

        Type overrides take precedence. Otherwise, enabled channels are
        returned sorted by priority (highest first).
        """
        # Check type-specific overrides
        override = prefs.type_overrides.get(notification.notification_type)
        if override and override.channels:
            available = self._channel_registry.all_keys()
            return [ch for ch in override.channels if ch in available]

        # Fall back to enabled channels sorted by priority
        enabled: list[tuple[str, int]] = []
        for channel_key, channel_pref in prefs.channels.items():
            if channel_pref.enabled and self._channel_registry.get(channel_key) is not None:
                enabled.append((channel_key, channel_pref.priority))

        # Sort by priority descending (higher priority first)
        enabled.sort(key=lambda x: x[1], reverse=True)
        return [ch for ch, _ in enabled]

    # ── Quiet hours ───────────────────────────────────────────────────

    def _is_quiet_hours(self, prefs: NotificationPreferences) -> bool:
        """Check if current time falls within quiet hours (timezone-aware)."""
        if not prefs.quiet_hours.enabled:
            return False

        try:
            tz = ZoneInfo(prefs.quiet_hours.timezone)
        except (KeyError, ValueError):  # fmt: skip
            tz = ZoneInfo("Europe/Berlin")

        now_local = datetime.now(tz).time()
        start = self._parse_time(prefs.quiet_hours.start)
        end = self._parse_time(prefs.quiet_hours.end)

        # Handle overnight ranges (e.g. 22:00 - 07:00)
        if start <= end:
            return start <= now_local <= end
        return now_local >= start or now_local <= end

    def _ignores_quiet_hours(
        self,
        notification: Notification,
        prefs: NotificationPreferences,
    ) -> bool:
        """Check if notification type bypasses quiet hours."""
        # Global bypass types
        if notification.notification_type in _QUIET_HOURS_BYPASS_TYPES:
            return True

        # Type-specific override with ignore_quiet_hours flag
        override = prefs.type_overrides.get(notification.notification_type)
        return bool(override and override.ignore_quiet_hours)

    # ── Default preferences ───────────────────────────────────────────

    @staticmethod
    def _default_preferences() -> NotificationPreferences:
        """Build default preferences for users without configuration."""
        return NotificationPreferences(
            channels={
                "home_assistant": ChannelPreference(enabled=True, priority=10),
            },
            quiet_hours=QuietHoursPreference(
                enabled=True,
                start="22:00",
                end="07:00",
                timezone="Europe/Berlin",
            ),
        )

    # ── Private helpers ───────────────────────────────────────────────

    @staticmethod
    def _own(notification: Notification, user_key: str, tenant_key: str) -> None:
        """Give *notification* its recipient, tenant and key before a channel sees it.

        The row is written after the sends, but a channel hands the key out: Home Assistant confirms a reminder by
        the ``notification_key`` of its event, which was always empty (#3466).
        """
        notification.user_key = user_key
        notification.tenant_key = tenant_key
        notification.key = notification.key or uuid.uuid4().hex

    def _load_preferences(self, user_key: str) -> NotificationPreferences:
        """Load user preferences or return defaults."""
        prefs = self._preference_repo.get_by_user(user_key)
        if prefs is not None:
            return prefs
        return self._default_preferences()

    async def _send_to_channel(
        self,
        user_key: str,
        channel_key: str,
        notification: Notification,
        prefs: NotificationPreferences,
    ) -> ChannelResult:
        """Send a notification through a single channel with error isolation; prune what expired."""
        channel = self._channel_registry.get(channel_key)
        if channel is None:
            return ChannelResult(
                channel_key=channel_key,
                success=False,
                error=f"Channel '{channel_key}' not registered",
            )

        channel_config = self.get_channel_config(user_key, channel_key, prefs)

        try:
            result = await channel.send(notification, channel_config)
        except Exception as exc:
            logger.exception(
                "channel_send_failed",
                channel=channel_key,
                notification_type=notification.notification_type,
            )
            return ChannelResult(
                channel_key=channel_key,
                success=False,
                error=str(exc),
            )
        self.prune_expired_subscriptions(user_key, result)
        return result

    def prune_expired_subscriptions(self, user_key: str, result: ChannelResult) -> int:
        """Remove the push subscriptions *result* reports as gone from *user_key*'s preferences (#1827).

        A push service answers 404/410 for a subscription that no longer
        exists; until #1827 the endpoint was reported and kept, and dialled again
        on every notification. Every sender of a channel result calls this — the
        engine's single and batch paths and the test notification. The removal
        is one atomic update in the repository that never creates a document
        (#1892 security review: a read-then-upsert could overwrite a concurrent
        subscribe, or recreate preferences an erasure had just removed). A
        failed write is logged and not raised: the notification was delivered or
        not independently of it. Logs a count, never an endpoint (its path is
        the device's push token).

        Returns:
            How many subscriptions were removed.
        """
        if not result.expired_endpoints:
            return 0
        try:
            pruned = self._preference_repo.remove_subscriptions(
                user_key, result.channel_key, list(dict.fromkeys(result.expired_endpoints))
            )
        except Exception as exc:
            logger.warning(
                "push_subscription_prune_failed",
                subject=log_subject(user_key),
                channel=result.channel_key,
                error_type=type(exc).__name__,
            )
            return 0
        if pruned:
            logger.info(
                "push_subscriptions_pruned", subject=log_subject(user_key), channel=result.channel_key, pruned=pruned
            )
        return pruned

    def resolve_email_recipient(self, user_key: str) -> str | None:
        """The one address the e-mail channel may mail for *user_key*, or ``None`` (#1885).

        Only the account's own address, and only while it is confirmed: a
        live, human account whose owner *proved* the address (``email_confirmed_at``,
        #1948) — ``email_verified`` alone is not proof, because registration with
        ``REQUIRE_EMAIL_VERIFICATION=false`` stamps it without a confirmation. A recipient typed into
        the preferences is never consulted, so nobody can aim the operator's
        sender reputation at a third party's inbox. ``None`` means "mail
        nothing", never "fall back to something else".
        """
        try:
            user = self._user_repo.get_by_key(user_key)
        except Exception:
            # Fail closed, and keep the failure inside this channel: a lookup
            # error must not abort the delivery to the other channels.
            logger.exception("email_recipient_lookup_failed", subject=log_subject(user_key))
            return None
        if user is None or not user.email_verified or user.email_confirmed_at is None or not user.is_active:
            return None
        if user.account_type != "human":
            return None
        return str(user.email)

    def get_channel_config(
        self,
        user_key: str,
        channel_key: str,
        prefs: NotificationPreferences,
    ) -> dict:
        """Per-channel config for one delivery; the e-mail recipient comes from the account, not the preferences."""
        channel_pref = prefs.channels.get(channel_key)
        config = dict(channel_pref.config) if channel_pref is not None else {}
        if channel_key == "email":
            # Whatever a stored row or a request carried under these keys is not
            # a recipient; the account address replaces it or nothing remains.
            for legacy in EMAIL_RECIPIENT_KEYS:
                config.pop(legacy, None)
            address = self.resolve_email_recipient(user_key)
            if address is not None:
                config["email"] = address
        elif channel_key == "home_assistant":
            config["locale"] = self._recipient_language(user_key)
            config["batching"] = prefs.batching.enabled
        return config

    def _recipient_language(self, user_key: str) -> str:
        """``de`` or ``en`` from the account; German when it cannot be read — a text must not stop a delivery."""
        try:
            user = self._user_repo.get_by_key(user_key)
        except Exception:
            logger.exception("recipient_language_lookup_failed", subject=log_subject(user_key))
            return "de"
        return "en" if user is not None and str(user.locale).lower().startswith("en") else "de"

    @staticmethod
    def _dedup_group(notification: Notification) -> str | None:
        """The group part of the dedup key; an escalation's names its level and occurrence (#3135).

        An escalation shares its reminder's ``group_key``, and the beat moves a row
        one level per day. With the plain group, level n+1 met the still-live 24 h
        key of level n whenever the run reached the row earlier than the day before:
        the level was claimed and never sent — the final warning included. Each
        level of each announced occurrence is its own event, so the key says which.
        """
        if notification.escalation_level <= 0:
            return notification.group_key
        due = notification.data.get("due_date") if isinstance(notification.data, dict) else None
        return f"{notification.group_key or 'default'}:escalation:{notification.escalation_level}:{due or ''}"

    def _build_dedup_key(
        self,
        user_key: str,
        notification_type: str,
        group_key: str | None,
    ) -> str:
        """Build a Redis dedup key."""
        effective_group = group_key or "default"
        return f"{_DEDUP_PREFIX}{user_key}:{notification_type}:{effective_group}"

    async def _is_duplicate(self, dedup_key: str) -> bool:
        """Check if a dedup key exists in Redis."""
        try:
            result = self._redis.get(dedup_key)
            return result is not None
        except Exception:
            # The key embeds the account key (#1830); the failure is the Redis outage, not the key.
            logger.warning("redis_dedup_check_failed")
            # Redis failure: allow the notification through (graceful degradation)
            return False

    async def _set_dedup_key(self, dedup_key: str) -> None:
        """Set a dedup key in Redis with TTL."""
        try:
            self._redis.set(dedup_key, "1", ex=_DEDUP_TTL_SECONDS)
        except Exception:
            logger.warning("redis_dedup_set_failed")
            # Redis failure: non-blocking (graceful degradation)

    @staticmethod
    def _parse_time(time_str: str) -> time:
        """Parse HH:MM string to time object."""
        parts = time_str.split(":")
        return time(int(parts[0]), int(parts[1]))
