"""What a profile tells by itself, for each kind of event (REQ-055 §12.3, F-44).

Without a linked account a mode says only whether an event appears on the profile: ``auto`` it does, ``review`` and
``none`` not until somebody releases that one event (PS-SOC-004a).
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.common.enums import EventMode, PlantEventType
from app.domain.models.plant_event import disclosable_fields

#: §11.2. What is not in here tells nothing. ``watered`` waits for the weekly digest (F-51): single waterings never
#: appear by themselves.
DEFAULT_MODES: Mapping[PlantEventType, EventMode] = {
    event_type: EventMode.NONE for event_type in PlantEventType
} | dict.fromkeys(
    (
        PlantEventType.PLANTED,
        PlantEventType.PHASE_CHANGED,
        PlantEventType.REPOTTED,
        PlantEventType.PRUNED,
        PlantEventType.NEW_LEAF,
        PlantEventType.FLOWER,
        PlantEventType.FRUIT,
        PlantEventType.RECOVERED,
        PlantEventType.MILESTONE,
        PlantEventType.PHOTO_ADDED,
        PlantEventType.HARVESTED,
        PlantEventType.PROPAGATED,
        PlantEventType.REMOVED,
    ),
    EventMode.REVIEW,
)


class EventRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: EventMode = EventMode.NONE
    #: The ``optional`` fields that are shown with every event of this kind that appears.
    disclose: list[str] = Field(default_factory=list)


class EventPolicy(BaseModel):
    """Complete: a kind of event that is not named tells nothing (§12.3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rules: dict[PlantEventType, EventRule] = Field(default_factory=dict, validate_default=True)
    show_own_actions_immediately: bool = True

    @field_validator("rules")
    @classmethod
    def _complete_and_disclosable(cls, rules: dict[PlantEventType, EventRule]) -> dict[PlantEventType, EventRule]:
        for event_type, rule in rules.items():
            if refused := set(rule.disclose) - disclosable_fields(event_type):
                raise ValueError(f"{sorted(refused)} cannot be released for {event_type}")
        return {
            event_type: EventRule(mode=rule.mode, disclose=sorted(set(rule.disclose)))
            for event_type in PlantEventType
            for rule in [rules.get(event_type, EventRule())]
        }

    @property
    def told_types(self) -> frozenset[PlantEventType]:
        """The kinds of event that appear by themselves, whoever recorded them."""
        return frozenset(event_type for event_type, rule in self.rules.items() if rule.mode is EventMode.AUTO)


DEFAULT_POLICY = EventPolicy(rules={event_type: EventRule(mode=mode) for event_type, mode in DEFAULT_MODES.items()})
