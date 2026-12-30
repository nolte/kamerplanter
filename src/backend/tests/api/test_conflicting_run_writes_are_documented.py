"""#3440 — the writes that can lose against another request say so in the API description (409)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from app.api.v1.harvest.tenant_router import router as harvest_router
from app.api.v1.phases.router import router as phases_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.api.v1.planting_runs.tenant_router import router as runs_router

_RUN = "/planting-runs/{key}"
_HISTORY = "/plant-instances/{plant_key}/phases/history/{history_key}"


@pytest.fixture(scope="module")
def paths() -> dict[str, dict]:
    app = FastAPI()
    for router in (phases_router, runs_router, plants_router, harvest_router):
        app.include_router(router)
    return app.openapi()["paths"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("patch", _HISTORY),
        ("delete", _HISTORY),
        ("post", f"{_RUN}/create-plants"),
        ("post", f"{_RUN}/adopt-plants"),
        ("post", f"{_RUN}/transition"),
        ("patch", f"{_RUN}/batch-update-phase-dates"),
        ("post", f"{_RUN}/batch-remove"),
        ("post", f"{_RUN}/plants/{{plant_key}}/detach"),
        ("post", "/plant-instances/{key}/remove"),
        ("post", "/harvest/plants/{plant_key}/complete"),
        ("post", "/harvest/runs/{run_key}/complete"),
    ],
)
def test_the_route_documents_its_conflict(paths: dict[str, dict], method: str, path: str) -> None:
    assert "409" in paths[path][method]["responses"]
