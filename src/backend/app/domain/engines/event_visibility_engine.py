"""Which events of a plant its profile may show, before the profile itself is asked (REQ-055 PS-SOC-004a; F-44). Pure.

Three things decide, in this order: the level somebody chose for the one event, whether it was told after the fact,
and the rule for its kind. ``PublicProjectionEngine`` then holds the result to the level of the profile.
"""

from __future__ import annotations

from collections.abc import Collection

from app.common.enums import EventMode, EventVisibility, ReminderType, TaskCategory
from app.domain.models.event_policy import EventPolicy
from app.domain.models.plant_event import PlantEvent, is_photo_or_milestone
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.domain.models.public_projection import EventTexts

#: Payload fields the application fills from a closed list. An archive may hold any text in them: then they stay.
_KNOWN_VALUES: dict[str, frozenset[str]] = {
    "care_category": frozenset({*TaskCategory, *ReminderType}),
    "unit": frozenset({"g"}),
}
#: Payload fields that hold a name from a model or an archive: judged like a text somebody typed.
_NAMES = ("pest_name", "label")


class EventVisibilityEngine:
    @classmethod
    def level(cls, event: PlantEvent, policy: EventPolicy) -> EventVisibility:
        """The level of the event itself. What applies is never above the level of the profile (PS-PRI-001)."""
        if event.visibility_set_by_hand:
            return event.visibility
        if event.never_posts:
            return EventVisibility.INTERNAL
        is_told = cls._appears_at_once(event, policy) or policy.rules[event.event_type].mode is EventMode.AUTO
        return EventVisibility.PUBLIC if is_told else EventVisibility.INTERNAL

    @staticmethod
    def _appears_at_once(event: PlantEvent, policy: EventPolicy) -> bool:
        """An account that is erased consents to nothing any more: its photo follows the rule of its kind."""
        return (
            policy.show_own_actions_immediately
            and event.released_by_own_action
            and event.actor.user_key != ANONYMIZED_MARKER
            and is_photo_or_milestone(event.event_type, event.payload)
        )

    @classmethod
    def at_its_level(cls, event: PlantEvent, policy: EventPolicy) -> PlantEvent:
        return event.model_copy(update={"visibility": cls.level(event, policy)})

    @staticmethod
    def released(event: PlantEvent, policy: EventPolicy) -> frozenset[str]:
        """The fields the garden opened for this kind of event, without values the application does not know."""
        opened = policy.rules[event.event_type].disclose
        return frozenset(
            name
            for name in opened
            if name not in _KNOWN_VALUES or event.payload.get(name) in (None, *_KNOWN_VALUES[name])
        )

    @staticmethod
    def texts(event: PlantEvent, texts: EventTexts, released: Collection[str]) -> dict[str, str]:
        """What a person or an archive wrote, as far as it is released: it goes through the hints (PS-SOC-072)."""
        written = {"title": texts.title, "caption": texts.caption, **{name: event.payload.get(name) for name in _NAMES}}
        return {name: str(text) for name, text in written.items() if name in released and text}
