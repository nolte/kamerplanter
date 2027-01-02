"""The water values the site form presets are known to the backend, which marks them for MCP agents (#3514).

A guard because it reads the frontend: only this folder runs on a pull request that changes nothing but the form.
"""

import re
from pathlib import Path

from app.domain.models.site import RO_WATER_FORM_PRESET, TAP_WATER_FORM_PRESET


def test_the_backends_idea_of_the_form_preset_is_the_forms():
    source = Path(__file__).resolve().parents[4] / "frontend/src/components/water/WaterSourceSection.tsx"
    text = source.read_text(encoding="utf-8")

    def preset(name: str) -> dict[str, float]:
        block = re.search(rf"export const {name} = \{{(.*?)\}};", text, re.S)
        assert block, f"{name} is gone from {source.name}"
        return {field: float(value) for field, value in re.findall(r"(\w+): ([\d.]+)", block.group(1))}

    assert preset("TAP_WATER_DEFAULTS") == TAP_WATER_FORM_PRESET.model_dump(exclude_none=True)
    assert preset("RO_WATER_DEFAULTS") == RO_WATER_FORM_PRESET.model_dump(exclude_none=True)
