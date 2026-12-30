"""#3467 — the frost dates of a site through the API, and what the sowing calendar tells about them.

The deployed ``app.main`` app and the real services over a repository double: the path the site form takes.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.calendar import tenant_router as calendar_router_module
from app.common.auth import get_current_tenant, get_current_user
from app.common.dependencies import get_site_service, get_tenant_service
from app.common.enums import FrostTolerance, TenantRole
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.models.site import Site
from app.domain.models.species import GrowingPeriod, Species
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.calendar_service import CalendarService
from app.domain.services.site_service import SiteService
from tests.api.test_location_and_slot_references_api import _Tenants
from tests.api.test_site_edit_keeps_server_maintained_fields import _Repo as _RecordingRepo

_SITE = "/api/v1/t/own/sites/site_own"


class _Repo(_RecordingRepo):
    """Stores as the merging site repository does: a ``None`` is not written, a cleared field is."""

    def update_site(self, key: str, site: Site, *, cleared: tuple[str, ...] = (), **_options: Any) -> Site:
        written = {name: value for name, value in site if value is not None and name != "key"}
        self._sites[key] = self._sites[key].model_copy(update=written | dict.fromkeys(cleared))
        return self._sites[key]


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    repo = _Repo()
    app.dependency_overrides[get_current_user] = lambda: User(_key="lead", email="lead@example.org", display_name="L")
    app.dependency_overrides[get_tenant_service] = _Tenants
    app.dependency_overrides[get_site_service] = lambda: SiteService(repo)  # type: ignore[arg-type]
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _put(client: TestClient, **fields: Any) -> dict[str, Any]:
    response = client.put(_SITE, json={"name": "Garten", "type": "outdoor", **fields})
    assert response.status_code == 200, response.text
    return response.json()


def test_a_date_is_entered_kept_and_cleared(client: TestClient) -> None:
    entered = _put(client, last_frost_date_avg="2000-04-20", eisheilige_date="2000-05-13")
    assert (entered["last_frost_date_avg"], entered["last_frost_date_source"]) == ("2000-04-20", "manual")

    kept = _put(client)
    assert (kept["last_frost_date_avg"], kept["last_frost_date_source"]) == ("2000-04-20", "manual")
    assert kept["eisheilige_date"] == "2000-05-13"

    cleared = _put(client, last_frost_date_avg=None)
    assert (cleared["last_frost_date_avg"], cleared["last_frost_date_source"]) == (None, None)
    assert cleared["eisheilige_date"] == "2000-05-13"


def test_a_body_cannot_claim_an_origin(client: TestClient) -> None:
    entered = _put(client, last_frost_date_avg="2000-04-20", last_frost_date_source="zone")

    assert entered["last_frost_date_source"] == "manual"


def test_the_calendar_names_assumed_dates_and_a_window_the_frost_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    species = Species(
        _key="sp",
        scientific_name="Testus tener",
        frost_sensitivity=FrostTolerance.SENSITIVE,
        growing_periods=[
            GrowingPeriod(label="A", direct_sow_months=[3, 4], harvest_months=[8]),
            GrowingPeriod(label="B", direct_sow_months=[4, 5, 6], harvest_months=[9]),
        ],
    )
    catalogue = MagicMock()
    catalogue.get_all.return_value = ([species], 1)
    service = CalendarService(MagicMock(), CalendarAggregationEngine(), MagicMock(), species_repo=catalogue)
    monkeypatch.setattr(calendar_router_module, "get_calendar_service", lambda: service)
    app = FastAPI()
    app.include_router(calendar_router_module.router, prefix="/t/own")
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key="t", tenant_slug="own", user_key="u", role=TenantRole.GROWER
    )

    body = TestClient(app).get("/t/own/calendar/sowing?year=2027").json()

    assert body["frost_config"] == {
        "last_frost_date": "2027-05-15",
        "first_frost_date": None,
        "eisheilige_date": "2027-05-15",
        "last_frost_source": "default",
        "eisheilige_assumed": True,
        "protected_site": False,
    }
    entries = {entry["species_key"]: entry for entry in body["entries"]}
    assert entries["sp_0"]["notes"] == ["sowing_months_before_frost_end"]
    assert [bar["phase"] for bar in entries["sp_0"]["bars"]] == ["harvest"]
    planting = next(bar for bar in entries["sp_1"]["bars"] if bar["phase"] == "outdoor_planting")
    assert planting["start_date"] == date(2027, 5, 16).isoformat()
    # A row per growing period has its own key; the link needs the species itself.
    assert {entry["link_species_key"] for entry in body["entries"]} == {"sp"}
