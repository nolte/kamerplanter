"""The plan position carries the hemisphere of the plant's own site (#3427): ``calendar_year`` entries need it."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.domain.services.plant_instance_service import PlantInstanceService
from app.domain.services.planting_run_service import PlantingRunService


def _site_repo(latitude: float, tenant: str = "t1") -> MagicMock:
    repo = MagicMock()
    repo.get_location_by_key.return_value = SimpleNamespace(site_key="s1")
    repo.get_site_by_key.return_value = SimpleNamespace(tenant_key=tenant, gps_coordinates=(latitude, 10.0))
    return repo


@pytest.mark.parametrize(
    ("latitude", "tenant", "expected"), [(-33.9, "t1", "south"), (52.5, "t1", "north"), (-33.9, "t2", "north")]
)
def test_a_plant_and_a_run_read_it_from_their_site(latitude: float, tenant: str, expected: str) -> None:
    sites = _site_repo(latitude, tenant)
    plants = PlantInstanceService(MagicMock(), sites, MagicMock(), MagicMock())
    plants.resolve_phase_name = lambda _key: "vegetative"
    plant = SimpleNamespace(
        key="p1",
        tenant_key="t1",
        site_key="s1",
        location_key=None,
        slot_key=None,
        planted_on=date(2026, 1, 1),
        current_phase_key="x",
        current_phase_started_at=None,
    )
    runs = PlantingRunService(MagicMock(), MagicMock(), MagicMock(), site_repo=sites)
    runs._owned_run_plant_rows = lambda *_: [{"_key": "p1", "current_phase": "vegetative"}]
    run = SimpleNamespace(key="r1", location_key="l1", current_phase_key=None, started_at=None)

    assert plants.get_plan_position(plant).hemisphere == expected
    position = runs.get_plan_position(run, tenant_key="t1")
    assert position is not None and position.hemisphere == expected
