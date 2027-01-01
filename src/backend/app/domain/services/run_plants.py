"""The plants of a planting run as ``IPlantingRunRepository.get_run_plants`` returns them."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.domain.models.plant_instance import PlantInstance


def own_plant(row: Mapping[str, Any], tenant_key: str) -> PlantInstance | None:
    """The plant a row stands for, or ``None`` when it is not ``tenant_key``'s; an empty tenant owns none.

    A ``run_contains`` edge is no proof of ownership, a legacy one can point at another tenant's plant. The row is the
    stored plant itself, so its own ``tenant_key`` decides without a read per plant (#3493). One that no longer
    satisfies the model raises for its owner only.
    """
    if not tenant_key or not row.get("_key") or row.get("tenant_key") != tenant_key:
        return None
    return PlantInstance.model_validate(row)
