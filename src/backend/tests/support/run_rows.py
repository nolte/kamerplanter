"""The rows ``IPlantingRunRepository.get_run_plants`` returns: the stored plant with the name of its phase."""

from __future__ import annotations

from typing import Any


def run_row(key: str, tenant_key: str, **fields: Any) -> dict[str, Any]:
    stored = {"instance_id": key.upper(), "species_key": "sp_1", "planted_on": "2026-01-01"}
    return {"_key": key, "tenant_key": tenant_key} | stored | fields
