"""Consumer-driven contract: one dashboard widget catalog for frontend and backend (REQ-045 §3.3a).

``src/frontend/src/contracts/dashboard-widgets.json`` is the source. The frontend reads it at runtime; the backend
image does not contain it, so ``dashboard_widget_catalog.py`` repeats the values and this test compares every field -
a comparison of the key set alone let the default size and the module of three widgets drift apart. The frontend half
is ``src/frontend/src/test/contracts/dashboardWidgets.contract.test.ts``.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.common.enums import ExperienceLevel
from app.domain.services.dashboard_widget_catalog import WIDGET_BY_KEY, WidgetMeta
from app.domain.services.user_preference_service import KNOWN_WIDGET_KEYS

_CONTRACT_PATH = (
    Path(__file__).resolve().parents[4] / "src" / "frontend" / "src" / "contracts" / "dashboard-widgets.json"
)


def _contract() -> dict[str, dict[str, Any]]:
    return json.loads(_CONTRACT_PATH.read_text(encoding="utf-8"))["widgets"]


def _published(meta: WidgetMeta) -> dict[str, Any]:
    """*meta* in the shape of the contract file; every field of the dataclass is in it, a new one too."""
    values = asdict(meta)
    del values["widget_key"]
    values["default_level"] = str(meta.default_level)
    values["config_schema"] = {
        name: {key: value for key, value in rule.items() if value is not None}
        for name, rule in values["config_schema"].items()
    }
    return values


class TestDashboardWidgetContract:
    def test_contract_file_is_present_and_nonempty(self) -> None:
        assert _contract(), "contract must list at least one widget"

    def test_known_widget_keys_match_contract(self) -> None:
        contract = set(_contract())
        missing = contract - KNOWN_WIDGET_KEYS
        extra = KNOWN_WIDGET_KEYS - contract
        assert not missing, f"frontend offers widget(s) {sorted(missing)} the backend does not register"
        assert not extra, f"backend registers widget(s) {sorted(extra)} the frontend catalog does not offer"

    def test_widget_metadata_equals_the_contract(self) -> None:
        assert {key: _published(meta) for key, meta in WIDGET_BY_KEY.items()} == _contract()

    def test_the_plant_tiles_belong_to_the_first_level(self) -> None:
        """F-24 acceptance-6; the frontend half names the same level."""
        assert WIDGET_BY_KEY["plant_grid"].default_level == ExperienceLevel.BEGINNER
        assert _contract()["plant_grid"]["default_level"] == "beginner"
