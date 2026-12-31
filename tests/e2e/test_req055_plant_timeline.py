"""E2E tests for REQ-055 §10 — the "Verlauf" tab of a plant (F-27).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-055.md):
  TC-055-006  ->  TC-055-006  Verlauf zeigt bisherige Ereignisse mit Herkunftssymbolen
                  partial: see the test's docstring

The plant, its waterings and its diary entry are created through the API of the running application, which
has the event recorder, so their events carry the origin "Mensch" and not "nachgetragen" (F-26).
"""

from __future__ import annotations

import re
from datetime import datetime

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from ._garden_plan_helpers import species, tenant_get, tenant_request, unique_tag, utc_today
from .pages import PlantTimelinePage

pytestmark = [pytest.mark.requires_auth, pytest.mark.requires_desktop]

EXACT_TIME = re.compile(r"^\d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}$")


@pytest.fixture
def timeline(browser: WebDriver, base_url: str) -> PlantTimelinePage:
    return PlantTimelinePage(browser, base_url)


def _created(base_url: str, seed: dict, path: str, data: dict) -> dict:
    status, body = tenant_request(base_url, seed, "POST", path, data)
    assert status == 201 and isinstance(body, dict), (
        f"Self-provisioning failed: POST {path} answered {status}: {body!r}"
    )
    return body


@pytest.fixture
def plant_with_history(base_url: str, e2e_seed_data: dict) -> str:
    """A fresh plant with two waterings and one diary entry; its key."""
    tag = unique_tag()
    basil = species(base_url, e2e_seed_data, "Ocimum basilicum")
    plant = _created(
        base_url,
        e2e_seed_data,
        "/plant-instances",
        {
            "instance_id": f"TL-{tag}",
            "species_key": basil["key"],
            "plant_name": f"Verlauf {tag}",
            "planted_on": utc_today().isoformat(),
        },
    )
    key = plant["key"]
    for volume in (0.5, 0.7):
        _created(
            base_url,
            e2e_seed_data,
            "/watering-logs",
            {"plant_keys": [key], "volume_liters": volume},
        )
    _created(
        base_url,
        e2e_seed_data,
        f"/plant-instances/{key}/diary",
        {"entry_type": "milestone", "milestone_kind": "new_leaf", "text": "Ein neues Blatt."},
    )
    return key


def test_tc_055_006_timeline_shows_events_with_their_origin(
    timeline: PlantTimelinePage,
    plant_with_history: str,
    base_url: str,
    e2e_seed_data: dict,
    screenshot,
) -> None:
    """TC-055-006 — rows newest first with symbol, date, origin and status; "Gegossen" shows waterings only.

    Not covered here: the time-based phase change with the origin "Kamerplanter". No route makes one and
    ``check_auto_transitions`` is not scheduled on purpose; the vitest suite of the tab covers that origin.
    """
    served = tenant_get(base_url, e2e_seed_data, f"/plant-instances/{plant_with_history}/timeline")
    by_type: dict[str, list[str]] = {}
    for event in served["items"]:
        by_type.setdefault(event["event_type"], []).append(event["key"])
    assert len(by_type.get("watered", [])) == 2 and len(by_type.get("new_leaf", [])) == 1, (
        f"TC-055-006: two waterings and one leaf must be recorded, the API lists {by_type}"
    )

    timeline.open(plant_with_history)
    screenshot("055_006_01_timeline", "Tab Verlauf mit Gießen und Tagebucheintrag")
    assert timeline.is_tab_selected(), "TC-055-006: '#timeline' must select the tab 'Verlauf'"

    leaf = by_type["new_leaf"][0]
    # Rows of one kind share a card, which stands where its newest event stands; within a card and
    # between the cards' newest events the order is newest first.
    waterings = [key for key in timeline.item_keys() if key in by_type["watered"]]
    assert waterings == by_type["watered"], "TC-055-006: the waterings must be newest first"
    assert timeline.item_keys().index(leaf) < timeline.item_keys().index(waterings[0]), (
        "TC-055-006: the diary entry was written last and must stand above the waterings"
    )

    assert timeline.has_type_icon(leaf, "new_leaf"), (
        "TC-055-006: a row needs the symbol of its kind"
    )
    assert EXACT_TIME.match(timeline.tooltip_of(timeline.time(leaf))), (
        "TC-055-006: the tooltip of the date must give the exact time"
    )
    for key in (leaf, waterings[0]):
        assert "Mensch" in timeline.tooltip_of(timeline.origin(key)), (
            f"TC-055-006: {key} was entered by a person, its origin must say so"
        )
        assert "Nicht gezeigt" in timeline.status(key).text, (
            f"TC-055-006: {key} is shown nowhere and must say so"
        )

    timeline.filter_by("watered", waterings)
    screenshot("055_006_02_filtered", "Filter Gegossen")
    instants = [datetime.fromisoformat(value) for value in timeline.instants()]
    assert instants == sorted(instants, reverse=True), (
        "TC-055-006: filtered rows must be newest first"
    )
