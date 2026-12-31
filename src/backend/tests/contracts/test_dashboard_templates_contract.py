"""Consumer-driven contract: the dashboard templates against the backend's widget catalogue (REQ-045 §3.11, F-53).

A template is resolved in the browser (light mode has no server for it) and arrives here as an ordinary layout. What
the server would refuse in it, or never show, fails here. The frontend half is
``src/frontend/src/test/contracts/dashboardTemplates.contract.test.tsx``; both answer the same availability cases.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.common.enums import ModuleVisibilityState
from app.domain.models.user_preference import CORE_MODULE_KEYS
from app.domain.services.dashboard_widget_catalog import (
    WIDGET_BY_KEY,
    resolve_widget_catalog,
    widget_config_errors,
)

_CONTRACTS = Path(__file__).resolve().parents[4] / "src" / "frontend" / "src" / "contracts"


def _read(name: str) -> dict[str, Any]:
    return json.loads((_CONTRACTS / name).read_text(encoding="utf-8"))


TEMPLATES: dict[str, list[dict[str, Any]]] = {
    template["key"]: template["widgets"] for template in _read("dashboard-templates.json")["templates"]
}
CASES: list[dict[str, Any]] = _read("dashboard-template-availability.json")["cases"]
USED = {widget["widget_key"] for widgets in TEMPLATES.values() for widget in widgets}


def test_the_five_templates_are_there() -> None:
    assert list(TEMPLATES) == ["houseplants", "balcony", "vegetable_garden", "greenhouse", "hydroponics"]


@pytest.mark.parametrize(
    ("template", "widget"),
    [pytest.param(key, widget, id=f"{key}-{widget['widget_key']}") for key, ws in TEMPLATES.items() for widget in ws],
)
def test_every_widget_exists_shows_data_and_takes_its_preset(template: str, widget: dict[str, Any]) -> None:
    meta = WIDGET_BY_KEY[widget["widget_key"]]
    assert meta.shows_data, f"{template}: {meta.widget_key} has no data source"
    assert widget_config_errors(meta.widget_key, widget["config"]) == {}
    # Operator decision 2026-12-26: a template shows the whole garden.
    assert not {"location", "location_key"} & set(widget["config"])
    size = widget.get("size", meta.default_size)
    for side in ("w", "h"):
        assert meta.min_size[side] <= size[side] <= meta.max_size[side]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_the_server_leaves_out_what_the_dialog_names(case: dict[str, Any]) -> None:
    resolved = resolve_widget_catalog(
        mode=case["mode"],
        module_visibility=dict.fromkeys(case["disabled_modules"], ModuleVisibilityState.DISABLED),
        ai_available=case["ai_available"],
    )
    assert {
        entry.meta.widget_key: entry.unavailable_reason
        for entry in resolved
        if not entry.available and entry.meta.widget_key in USED
    } == case["left_out"]


def test_the_cases_cover_every_module_a_template_needs() -> None:
    needed = {WIDGET_BY_KEY[key].required_module for key in USED} - CORE_MODULE_KEYS - {None}
    assert needed == {module for case in CASES for module in case["disabled_modules"]}
