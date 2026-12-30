"""The one Home Assistant message that stands for a morning's care reminders (REQ-030 §3.2, #3466).

From two due plants on, the reminders of one recipient in one tenant become a single summary. It offers no confirm
action: the reminders it stands for travel in the event data, each with the key it can be confirmed by.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from app.common.enums import ReminderType
from app.domain.models.notification import CARE_TYPE_PREFIX, Notification, NotificationUrgency

CARE_SUMMARY_TYPE = "care_summary"
CARE_SUMMARY_EVENT = "kamerplanter_care_summary"

#: The text names at most this many plants; the event data always names all of them.
SUMMARY_PLANTS_NAMED_MAX = 10
SUMMARY_PLANT_NAME_MAX = 60

#: Event data the mobile push leaves out: push services cap a message at about 4 KB, and these grow per plant.
SUMMARY_LIST_FIELDS = frozenset({"plant_keys", "notification_keys", "reminders"})

#: Notifications that replace their predecessor in the Home Assistant UI instead of standing beside it.
_REPLACING_TYPES = frozenset({CARE_SUMMARY_TYPE, "system.daily_summary"})

#: The labels of the frontend's ``enums.reminderType`` (compared by a test).
REMINDER_LABELS: dict[str, dict[ReminderType, str]] = {
    "de": {
        ReminderType.WATERING: "Gießen",
        ReminderType.FERTILIZING: "Düngen",
        ReminderType.REPOTTING: "Umtopfen",
        ReminderType.PEST_CHECK: "Schädlingskontrolle",
        ReminderType.LOCATION_CHECK: "Standort-Check",
        ReminderType.HUMIDITY_CHECK: "Luftfeuchte-Check",
        ReminderType.DEADHEADING: "Verblühtes entfernen",
        ReminderType.WINTER_PROTECTION: "Winterschutz anbringen",
        ReminderType.SPRING_UNCOVER: "Winterschutz abnehmen",
        ReminderType.TUBER_DIG: "Knollen ausgraben",
        ReminderType.STORAGE_CHECK: "Lagerkontrolle",
        ReminderType.DORMANCY_HEALTH_CHECK: "Winterruhe-Kontrolle",
        ReminderType.QUARTER_CLIMATE_CHECK: "Winterquartier-Klima prüfen",
    },
    "en": {
        ReminderType.WATERING: "Watering",
        ReminderType.FERTILIZING: "Fertilizing",
        ReminderType.REPOTTING: "Repotting",
        ReminderType.PEST_CHECK: "Pest Check",
        ReminderType.LOCATION_CHECK: "Location Check",
        ReminderType.HUMIDITY_CHECK: "Humidity Check",
        ReminderType.DEADHEADING: "Deadheading",
        ReminderType.WINTER_PROTECTION: "Apply winter protection",
        ReminderType.SPRING_UNCOVER: "Remove winter protection",
        ReminderType.TUBER_DIG: "Lift tubers",
        ReminderType.STORAGE_CHECK: "Storage check",
        ReminderType.DORMANCY_HEALTH_CHECK: "Dormancy check",
        ReminderType.QUARTER_CLIMATE_CHECK: "Winter-quarter climate check",
    },
}
_TITLE = {"de": "Pflege-Zusammenfassung ({count} Aufgaben)", "en": "Care summary ({count} tasks)"}
_MORE = {"de": "- und {count} weitere", "en": "- and {count} more"}
_SPOKEN = {"de": "{title}. {count} Pflanzen brauchen Pflege.", "en": "{title}. {count} plants need care."}
_CARE = {"de": "Pflege", "en": "Care"}

_URGENCY_RANK = {urgency: rank for rank, urgency in enumerate(NotificationUrgency)}


def is_care_reminder(notification: Notification) -> bool:
    """Whether *notification* announces a plant's care."""
    return notification.notification_type.startswith(CARE_TYPE_PREFIX)


def _by_plant(reminders: Sequence[Notification]) -> list[list[Notification]]:
    """The reminders grouped by plant, in order. One that names no plant stands for itself."""
    groups: dict[tuple[str, str | int], list[Notification]] = {}
    for index, reminder in enumerate(reminders):
        plant_key = reminder.data.get("plant_key")
        groups.setdefault(("plant", str(plant_key)) if plant_key else ("none", index), []).append(reminder)
    return list(groups.values())


def needs_summary(reminders: Sequence[Notification]) -> bool:
    """Whether *reminders* concern at least two plants.

    Watering and fertilizing one plant stay two messages, each with its confirm action (#3466).
    """
    return len(_by_plant(reminders)) > 1


def _label(reminder: Notification, language: str) -> str:
    raw = reminder.data.get("reminder_type")
    known = {member.value: label for member, label in REMINDER_LABELS[language].items()}
    return known.get(str(raw), _CARE[language])


def _plant_name(reminder: Notification) -> str:
    """The user-given name on one line, cut."""
    return " ".join(reminder.title.split())[:SUMMARY_PLANT_NAME_MAX] or "-"


def _rank(reminder: Notification) -> int:
    return _URGENCY_RANK[reminder.urgency]


def _known(language: str) -> str:
    return language if language in REMINDER_LABELS else "de"


def spoken_text(notification: Notification, *, language: str) -> str:
    """What a speaker says: a summary's title and how many plants wait, not its list; else the text itself."""
    if notification.notification_type != CARE_SUMMARY_TYPE:
        return notification.body
    return _SPOKEN[_known(language)].format(title=notification.title, count=notification.data["plant_count"])


def build_care_summary(reminders: Sequence[Notification], *, language: str) -> Notification:
    """One notification for *reminders*, which share one tenant and one recipient."""
    language = _known(language)
    # Most urgent plants first, so the ones cut off the text are the least urgent; stable otherwise.
    plants = sorted(_by_plant(reminders), key=lambda group: -max(map(_rank, group)))
    lines = [
        f"- {_plant_name(group[0])}: {', '.join(dict.fromkeys(_label(r, language) for r in group))}"
        for group in plants[:SUMMARY_PLANTS_NAMED_MAX]
    ]
    if len(plants) > SUMMARY_PLANTS_NAMED_MAX:
        lines.append(_MORE[language].format(count=len(plants) - SUMMARY_PLANTS_NAMED_MAX))

    ordered = [reminder for group in plants for reminder in group]
    return Notification(
        tenant_key=reminders[0].tenant_key,
        user_key=reminders[0].user_key,
        notification_type=CARE_SUMMARY_TYPE,
        title=_TITLE[language].format(count=len(reminders)),
        body="\n".join(lines),
        urgency=max(reminders, key=_rank).urgency,
        data={
            "count": len(reminders),
            "plant_count": len(plants),
            "action_url": "/pflege",
            "plant_keys": [str(group[0].data["plant_key"]) for group in plants if group[0].data.get("plant_key")],
            "notification_keys": [reminder.key for reminder in ordered if reminder.key],
            "reminders": [
                {
                    "notification_key": reminder.key or "",
                    "type": reminder.notification_type,
                    "plant_name": _plant_name(reminder),
                    "urgency": reminder.urgency.value,
                    **{
                        field: reminder.data.get(field)
                        for field in ("plant_key", "reminder_type", "task_key", "due_date")
                    },
                }
                for reminder in ordered
            ],
        },
        group_key=CARE_SUMMARY_TYPE,
        ha_event_type=CARE_SUMMARY_EVENT,
    )


def summary_banner_id(notification: Notification) -> str:
    """The id of the summary banner of *notification*'s recipient in its tenant."""
    return _slot_id(notification, CARE_SUMMARY_TYPE)


def _slot_id(notification: Notification, kind: str, plant_key: str = "") -> str:
    slot = "\x00".join((notification.tenant_key, notification.user_key, kind, plant_key))
    return f"kamerplanter_{kind.replace('.', '_')}_{hashlib.sha256(slot.encode()).hexdigest()[:16]}"


def persistent_notification_id(notification: Notification) -> str:
    """The id of the banner in Home Assistant; a second one with the same id replaces the first.

    One Home Assistant serves every tenant, so the id separates tenants and recipients (hashed: it is shown to
    whoever uses that instance). A care reminder replaces the previous one of the same plant and kind, and a summary
    the previous summary, so banners do not pile up day by day. Any other notification keeps its own.
    """
    kind = notification.notification_type
    plant_key = notification.data.get("plant_key") if is_care_reminder(notification) else None
    if notification.key and not plant_key and kind not in _REPLACING_TYPES:
        return f"kamerplanter_{notification.key}"
    return _slot_id(notification, kind, str(plant_key or ""))
