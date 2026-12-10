"""F-28 acceptance-5 (last sentence) — the plan export still leaves out the rain helper's entity id.

The plan file (GP-API-004) carries the site's structure only; neither the weather-source
configuration nor any Home Assistant entity id is part of its schema. A pin on the schema:
every field of :class:`GardenPlanExport` and of the models nested in it is walked, so a field
added later that could carry the binding fails here.
"""

from __future__ import annotations

import types
import typing

from pydantic import BaseModel

from app.domain.models.garden_plan_export import GardenPlanExport


def _models(model: type[BaseModel], seen: set[type[BaseModel]]) -> None:
    if model in seen:
        return
    seen.add(model)
    for field in model.model_fields.values():
        stack: list[object] = [field.annotation]
        while stack:
            annotation = stack.pop()
            if isinstance(annotation, type) and issubclass(annotation, BaseModel):
                _models(annotation, seen)
            stack.extend(typing.get_args(annotation))
            if isinstance(annotation, types.UnionType):
                stack.extend(annotation.__args__)


def test_no_field_of_the_plan_file_can_carry_the_rain_binding() -> None:
    seen: set[type[BaseModel]] = set()
    _models(GardenPlanExport, seen)

    names = {name for model in seen for name in model.model_fields}
    assert len(seen) > 3, "the walk found no nested models — it would prove nothing"
    forbidden = {
        name
        for name in names
        if "weather" in name or "precipitation" in name or "sensor_mapping" in name or name.endswith("entity")
    }
    assert forbidden == set()
