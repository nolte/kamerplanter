"""REQ-055 PS-SOC-004a (F-44) — which of four things decides the level of an event."""

from __future__ import annotations

from itertools import product
from typing import Any

import pytest

from app.common.enums import EventMode, EventVisibility, PlantEventType
from app.domain.engines.event_visibility_engine import EventVisibilityEngine
from app.domain.models.event_policy import DEFAULT_MODES, DEFAULT_POLICY, EventPolicy, EventRule
from app.domain.models.plant_event import PlantEvent, disclosable_fields
from app.domain.models.plant_identity import PlantIdentity

OWN_KINDS = ["photo_added", "new_leaf", "flower", "fruit", "recovered", "milestone"]


def _event(kind: str = "watered", **fields: Any) -> PlantEvent:
    return PlantEvent.model_validate(
        {
            "tenant_key": "t",
            "plant_instance_key": "p",
            "event_type": kind,
            "occurred_at": "2026-05-04T09:30:00Z",
            "recorded_at": "2026-05-04T09:30:00Z",
            "origin": "user",
            "actor": {"kind": "user", "user_key": "me"},
            "source_ref": {"collection": "watering_logs", "key": "w"},
            **fields,
        }
    )


PROFILE = {"tenant_key": "t", "plant_instance_key": "p", "public_slug": "mona", "display_name": "Mona"}


def _all(mode: EventMode, *, since: str = "2026-05-01T00:00:00Z", **fields: Any) -> PlantIdentity:
    """A profile whose rules say ``mode`` for every kind of event."""
    policy = EventPolicy(rules={kind: EventRule(mode=mode) for kind in PlantEventType}, **fields)
    return PlantIdentity(**PROFILE, policy=policy, created_at=since)


@pytest.mark.parametrize("chosen", EventVisibility)
@pytest.mark.parametrize("mode", EventMode)
@pytest.mark.parametrize("told", [{}, {"origin": "backfill"}, {"origin": "import"}, {"released_by_own_action": True}])
def test_a_level_chosen_by_hand_decides_alone(chosen, mode, told) -> None:
    event = _event("new_leaf", visibility=chosen, visibility_set_by_hand=True, **told)
    assert EventVisibilityEngine.level(event, _all(mode)) == chosen


@pytest.mark.parametrize("told", [{"origin": "backfill"}, {"origin": "import"}, {"recovered_by_reconcile": True}])
def test_no_rule_raises_what_was_told_after_the_fact(told) -> None:
    for kind, own in product(OWN_KINDS, (False, True)):
        event = _event(kind, visibility="public", released_by_own_action=own, **told)
        assert EventVisibilityEngine.level(event, _all(EventMode.AUTO)) == "internal"


@pytest.mark.parametrize("mode", EventMode)
def test_my_own_photo_or_milestone_does_not_wait_for_the_mode(mode) -> None:
    own = {"released_by_own_action": True}
    for kind in OWN_KINDS:
        assert EventVisibilityEngine.level(_event(kind, **own), _all(mode)) == "public"
    by_mode = "public" if mode is EventMode.AUTO else "internal"
    off = _all(mode, show_own_actions_immediately=False)
    assert EventVisibilityEngine.level(_event("new_leaf", **own), off) == by_mode
    assert EventVisibilityEngine.level(_event("watered", **own), _all(mode)) == by_mode
    erased = _event("new_leaf", **own, actor={"kind": "user", "user_key": "_anonymized"})
    assert EventVisibilityEngine.level(erased, _all(mode)) == by_mode


@pytest.mark.parametrize("own", [True, False])
def test_what_was_recorded_while_the_profile_rested_waits_for_a_hand(own) -> None:
    event = _event("new_leaf", waits_for_release=True, released_by_own_action=own)
    profile = _all(EventMode.AUTO)
    assert EventVisibilityEngine.level(event, profile) == "internal"
    assert EventVisibilityEngine.is_waiting(event, profile)
    chosen = event.model_copy(update={"visibility": EventVisibility.PUBLIC, "visibility_set_by_hand": True})
    assert EventVisibilityEngine.level(chosen, profile) == "public"
    assert not EventVisibilityEngine.is_waiting(chosen, profile)
    kept = _all(EventMode.NONE, show_own_actions_immediately=False)
    assert not EventVisibilityEngine.is_waiting(event, kept), "nothing would show it"


def test_a_stored_level_nobody_chose_says_nothing() -> None:
    assert EventVisibilityEngine.level(_event(visibility="public"), None) == "internal"


@pytest.mark.parametrize(("since", "level"), [("2026-05-04T09:30:00Z", "public"), ("2026-05-04T09:30:01Z", "internal")])
def test_my_own_photo_was_meant_for_the_profile_there_was(since, level) -> None:
    """PS-PI-019: a profile made later does not take it over, whatever the event still says."""
    own = _event("photo_added", released_by_own_action=True)
    assert EventVisibilityEngine.level(own, _all(EventMode.NONE, since=since)) == level
    assert EventVisibilityEngine.level(own, None) == "internal"


def test_every_kind_of_event_has_a_rule_and_the_default_releases_nothing() -> None:
    assert set(DEFAULT_POLICY.rules) == set(DEFAULT_MODES) == set(PlantEventType)
    assert EventMode.AUTO not in DEFAULT_MODES.values()
    assert not any(rule.disclose for rule in DEFAULT_POLICY.rules.values())
    assert DEFAULT_MODES[PlantEventType.WATERED] is EventMode.NONE


def test_a_profile_from_before_the_rules_has_the_default_ones() -> None:
    assert PlantIdentity(**PROFILE).event_policy == DEFAULT_POLICY


def test_only_optional_fields_can_be_released() -> None:
    for kind in PlantEventType:
        EventPolicy(rules={kind: EventRule(mode="auto", disclose=sorted(disclosable_fields(kind)))})
        with pytest.raises(ValueError, match="cannot be released"):
            EventPolicy(rules={kind: EventRule(mode="auto", disclose=["text"])})
