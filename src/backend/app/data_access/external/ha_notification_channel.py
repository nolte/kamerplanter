"""Home Assistant notification channel adapter.

Delivers notifications via the HA REST API using four mechanisms:
1. Custom event firing (for HA automations)
2. Persistent notifications (HA UI banner)
3. Mobile push via notify service
4. TTS announcements via tts.speak service
"""

from __future__ import annotations

from typing import Any

import structlog

from app.common.log_privacy import loggable_error
from app.common.notification_targets import (
    HA_DEFAULT_NOTIFY_SERVICE,
    HA_DEFAULT_TTS_SERVICE,
    ha_notify_grant_id,
    ha_notify_service_slug,
    ha_tts_entity_id,
    ha_tts_service_slug,
)
from app.data_access.external.ha_care_summary import (
    CARE_SUMMARY_TYPE,
    SUMMARY_LIST_FIELDS,
    build_care_summary,
    is_care_reminder,
    needs_summary,
    persistent_notification_id,
    spoken_text,
    summary_banner_id,
)
from app.data_access.external.ha_client import HomeAssistantClient
from app.domain.interfaces.ha_entity_gate import DenyAllHaEntityGate, HaEntityGate
from app.domain.interfaces.notification_channel import INotificationChannel
from app.domain.models.notification import (
    ChannelResult,
    Notification,
    NotificationUrgency,
)

logger = structlog.get_logger(__name__)

_URGENCY_TO_IMPORTANCE: dict[NotificationUrgency, str] = {
    NotificationUrgency.LOW: "low",
    NotificationUrgency.NORMAL: "default",
    NotificationUrgency.HIGH: "high",
    NotificationUrgency.CRITICAL: "high",
}


def _tap_identity(notification: Notification) -> dict[str, Any]:
    """What lets a tap on a button of the mobile push name *notification* and its task (REQ-030 §3.2, #3503).

    The Companion App hands back different fields per platform in ``mobile_app_notification_action``: iOS only
    ``action_data``; Android the push data, but Home Assistant's push relay passes a fixed list of fields that has
    ``tag`` and neither ``notification_key`` nor ``task_key``. Those two arrive with local delivery only. A push
    replaces the one with the same ``tag``, so the tag is the key, which differs per notification.
    """
    if not notification.key:
        return {}
    identity = {"notification_key": notification.key}
    task_key = notification.data.get("task_key")
    return {
        **identity,
        "tag": notification.key,
        "action_data": {**identity, **({"task_key": task_key} if task_key else {})},
    }


class HomeAssistantNotificationChannel(INotificationChannel):
    """Delivers notifications through Home Assistant services."""

    def __init__(self, ha_client: HomeAssistantClient, ha_entity_grants: HaEntityGate | None = None) -> None:
        self._ha = ha_client
        # MT-015 (#2112): a notify service or TTS entity of the operator's instance
        # is dialled only when it is granted to the notification's tenant. Absent,
        # nothing is granted (fail-closed).
        self._ha_entity_gate: HaEntityGate = ha_entity_grants or DenyAllHaEntityGate()

    @property
    def channel_key(self) -> str:
        return "home_assistant"

    @property
    def supports_actions(self) -> bool:
        return True

    @property
    def supports_batching(self) -> bool:
        return True

    # ── Public API ───────────────────────────────────────────────────

    async def send(
        self,
        notification: Notification,
        channel_config: dict,
    ) -> ChannelResult:
        errors: list[str] = []

        # 1. Fire HA event (always — enables automations)
        await self._fire_event(notification, errors)

        # 2. Persistent notification (default: on — matches frontend default)
        if channel_config.get("persistent_notification", True):
            await self._create_persistent(notification, errors)

        # 3. Mobile push (default: on — matches frontend default)
        if channel_config.get("mobile_push", True):
            await self._send_mobile_push(notification, channel_config, errors)

        # 4. TTS (opt-in via config)
        if channel_config.get("tts_enabled", False) and channel_config.get("tts_entity_id"):
            await self._send_tts(notification, channel_config, errors)

        success = len(errors) == 0
        return ChannelResult(
            channel_key=self.channel_key,
            success=success,
            error="; ".join(errors) if errors else None,
        )

    async def send_batch(
        self,
        notifications: list[Notification],
        channel_config: dict,
    ) -> ChannelResult:
        if not notifications:
            return ChannelResult(channel_key=self.channel_key, success=True)

        # One user in one tenant per batch is the engine's contract; a summary must not depend on it.
        by_owner: dict[tuple[str, str], list[Notification]] = {}
        for notification in notifications:
            by_owner.setdefault((notification.tenant_key, notification.user_key), []).append(notification)

        errors: list[str] = []
        failed_keys: list[str] = []
        for owned in by_owner.values():
            messages = self._messages(owned, channel_config)
            for message, members in messages:
                result = await self.send(message, channel_config)
                if not result.success:
                    errors.append(result.error or "send failed")
                    failed_keys.extend(member.key for member in members if member.key)
            if any(is_care_reminder(message) for message, _ in messages):
                await self._dismiss_summary(owned[0], channel_config)

        return ChannelResult(
            channel_key=self.channel_key,
            success=not errors,
            error="; ".join(errors) if errors else None,
            failed_notification_keys=failed_keys,
        )

    async def health_check(self) -> bool:
        try:
            await self._ha.fire_event("kamerplanter_health_check", {})
            return True
        except Exception:
            logger.warning("ha_notification_health_check_failed", exc_info=True)
            return False

    # ── Internal helpers ─────────────────────────────────────────────

    @staticmethod
    def _messages(
        notifications: list[Notification], channel_config: dict[str, Any]
    ) -> list[tuple[Notification, list[Notification]]]:
        """What to send for one recipient's *notifications*, each message with the notifications it stands for."""
        care = [n for n in notifications if is_care_reminder(n)]
        if not channel_config.get("batching", True) or not needs_summary(care):
            return [(n, [n]) for n in notifications]
        summary = build_care_summary(care, language=channel_config.get("locale", "de"))
        return [(summary, care), *((n, [n]) for n in notifications if not is_care_reminder(n))]

    async def _fire_event(
        self,
        notification: Notification,
        errors: list[str],
    ) -> None:
        event_type = notification.ha_event_type or "kamerplanter_notification"
        event_data = {
            "notification_key": notification.key or "",
            "type": notification.notification_type,
            "title": notification.title,
            "body": notification.body,
            "urgency": notification.urgency.value,
            "data": notification.data,
        }
        if notification.actions:
            event_data["actions"] = [a.model_dump() for a in notification.actions]

        try:
            await self._ha.fire_event(event_type, event_data)
            logger.debug(
                "ha_event_fired",
                event_type=event_type,
                notification_key=notification.key,
            )
        except Exception as exc:
            msg = f"fire_event failed: {exc}"
            logger.error("ha_fire_event_failed", error=loggable_error(exc), exc_info=True)
            errors.append(msg)

    async def _dismiss_summary(self, reminder: Notification, channel_config: dict[str, Any]) -> None:
        """Take down an earlier morning's summary, which single reminders have outdated. Cosmetic: never a failure."""
        if not channel_config.get("persistent_notification", True):
            return
        try:
            await self._ha.dismiss_persistent_notification(summary_banner_id(reminder))
        except Exception as exc:
            logger.warning("ha_summary_banner_not_dismissed", error=loggable_error(exc))

    async def _create_persistent(
        self,
        notification: Notification,
        errors: list[str],
    ) -> None:
        notification_id = persistent_notification_id(notification)
        try:
            await self._ha.create_persistent_notification(
                title=notification.title,
                message=notification.body,
                notification_id=notification_id,
            )
            logger.debug(
                "ha_persistent_notification_created",
                notification_type=notification.notification_type,
            )
        except Exception as exc:
            msg = f"persistent_notification failed: {exc}"
            logger.error("ha_persistent_notification_failed", error=loggable_error(exc), exc_info=True)
            errors.append(msg)

    async def _send_mobile_push(
        self,
        notification: Notification,
        channel_config: dict,
        errors: list[str],
    ) -> None:
        # The service comes from a user-editable preference: re-checked here, so a
        # row stored before the shape rule is never dialled (#1985).
        notify_service = ha_notify_service_slug(channel_config.get("notify_service") or HA_DEFAULT_NOTIFY_SERVICE)
        if notify_service is None:
            logger.warning("ha_destination_refused_at_send", key="notify_service", refused_count=1)
            errors.append("mobile_push refused: notify_service is not allowed")
            return
        if not self._ha_entity_gate.is_granted(notification.tenant_key, ha_notify_grant_id(notify_service)):
            logger.warning("ha_destination_not_granted_at_send", key="notify_service", refused_count=1)
            errors.append("mobile_push refused: notify_service is not released for this tenant")
            return
        data = notification.data
        if notification.notification_type == CARE_SUMMARY_TYPE:
            data = {field: value for field, value in data.items() if field not in SUMMARY_LIST_FIELDS}
        importance = _URGENCY_TO_IMPORTANCE.get(notification.urgency, "default")
        service_data: dict = {
            "title": notification.title,
            "message": notification.body,
            "data": {
                "importance": importance,
                "channel": "kamerplanter",
                "group": notification.group_key or notification.notification_type,
                **data,
            },
        }
        if notification.image_url:
            service_data["data"]["image"] = notification.image_url
        if notification.actions:
            service_data["data"]["actions"] = [
                {"action": a.action_id, "title": a.title, **({"uri": a.uri} if a.uri else {})}
                for a in notification.actions
            ]
            service_data["data"].update(_tap_identity(notification))

        try:
            await self._ha.call_service("notify", notify_service, service_data)
            logger.debug(
                "ha_mobile_push_sent",
                notify_service=notify_service,
                notification_key=notification.key,
            )
        except Exception as exc:
            msg = f"mobile_push failed: {exc}"
            logger.error("ha_mobile_push_failed", error=loggable_error(exc), exc_info=True)
            errors.append(msg)

    async def _send_tts(
        self,
        notification: Notification,
        channel_config: dict,
        errors: list[str],
    ) -> None:
        entity_id = ha_tts_entity_id(channel_config["tts_entity_id"])
        tts_service = ha_tts_service_slug(channel_config.get("tts_service") or HA_DEFAULT_TTS_SERVICE)
        if entity_id is None or tts_service is None:
            logger.warning("ha_destination_refused_at_send", key="tts", refused_count=1)
            errors.append("tts refused: destination is not allowed")
            return
        if not self._ha_entity_gate.is_granted(notification.tenant_key, entity_id):
            logger.warning("ha_destination_not_granted_at_send", key="tts", refused_count=1)
            errors.append("tts refused: destination is not released for this tenant")
            return
        service_data = {
            "entity_id": entity_id,
            "message": spoken_text(notification, language=channel_config.get("locale", "de")),
        }
        try:
            await self._ha.call_service("tts", tts_service, service_data)
            logger.debug(
                "ha_tts_sent",
                entity_id=entity_id,
                notification_key=notification.key,
            )
        except Exception as exc:
            msg = f"tts failed: {exc}"
            logger.error("ha_tts_failed", error=loggable_error(exc), exc_info=True)
            errors.append(msg)
