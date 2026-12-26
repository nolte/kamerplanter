"""F-31 acceptance-1 — ``GET /t/{slug}/sites/{key}/water-balance`` through the deployed app.

The real ``app.main`` app, tenant resolution, service and weather-source service; only the storage is faked.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.common.auth import get_current_user
from app.common.dependencies import get_tenant_service, get_water_balance_service
from app.common.enums import PlantingRunStatus, PlantingRunType, TenantRole
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.planting_run import PlantingRun
from app.domain.models.user import User
from app.domain.models.weather import WeatherForecast
from app.domain.services.water_balance_service import WaterBalanceService
from app.domain.services.weather_source_service import WeatherSourceService
from tests.api.test_location_and_slot_references_api import _Repo as _SiteRepo
from tests.api.test_location_and_slot_references_api import _Tenants as _LeadTenants
from tests.support.soil_water_balance_doubles import InMemoryIrrigationDemandRepo
from tests.unit.domain.services.test_site_service_location_tenant import OWN

_URL = "/api/v1/t/own/sites/{}/water-balance"


class _Repo(_SiteRepo):
    def get_locations_by_keys(self, keys):  # noqa: ANN001, ANN201
        return [self._locations[key] for key in keys if key in self._locations]


def _demand(run: str, day: date, *, lookahead: bool = False, **fields: Any) -> IrrigationDemand:
    values: dict[str, Any] = {
        "tenant_key": OWN,
        "site_key": "site_own",
        "run_key": run,
        "demand_date": day,
        "et0_mm": 4.0,
        "et_method": "fao56_penman_monteith",
        "quality": "high",
        "kc_used": 1.1,
        "kc_source": "phase",
        "kc_notes": ["open_field_kc"],
        "etc_mm": 4.4,
        "net_demand_mm": 0.0,
        "net_demand_mm_capped": 0.0,
        "recommended_volume_liters": 0.0,
        "is_lookahead": lookahead,
        "computed_at": datetime.now(UTC),
    }
    return IrrigationDemand(**(values | fields))


def _store_day(day: date, end: float, *, today: date, origin: str) -> IrrigationDemand:
    demand = 48.0 - end if 48.0 - end >= 19.2 else 0.0
    return _demand(
        "run_store",
        day,
        lookahead=day > today,
        balance_tier="soil_texture",
        capacity_mm=48.0,
        root_depth_cm=30.0,
        store_start_mm=end + 4.4,
        store_end_mm=end,
        net_demand_mm=demand,
        net_demand_mm_capped=demand,
        recommended_volume_liters=demand * 2,
        rain_inputs=[{"day": day, "amount_mm": 0.0, "origin": origin, "credited": True}],
    )


@pytest.fixture
def world() -> SimpleNamespace:
    today = datetime.now(UTC).date()  # the test site's zone is UTC, so its local day is the same
    yesterday = today - timedelta(days=1)
    demands = [
        _store_day(today + timedelta(days=offset), 34.0 - 4.4 * offset, today=today, origin=origin)
        for offset, origin in enumerate(["measured", "forecast", "forecast", "gap"])
    ]
    demands.append(
        _demand(
            "run_pot",
            today,
            balance_tier="fallback",
            fallback_reason="vessel",
            net_demand_mm=-0.4,
            rain_inputs=[
                {"day": yesterday, "amount_mm": 3.0, "origin": "measured", "credited": False},
                {"day": today, "amount_mm": 1.5, "origin": "forecast", "credited": False},
            ],
        )
    )
    fetched = datetime.combine(yesterday, datetime.min.time(), tzinfo=UTC) + timedelta(hours=18)
    rain = {"site_key": "site_own", "tenant_key": OWN, "forecast_date": yesterday, "fetched_at": fetched}
    records = [
        WeatherForecast(**rain, source="open-meteo", precipitation_mm=20.0),
        WeatherForecast(**rain, source="ha_weather", precipitation_mm=0.0, data_kind="observed"),
    ]
    runs = [
        PlantingRun(
            _key=key,
            tenant_key=OWN,
            name=name,
            run_type=PlantingRunType.MONOCULTURE,
            status=PlantingRunStatus.ACTIVE,
            location_key="loc_own",
        )
        for key, name in (("run_store", "Tomaten"), ("run_pot", "Zitrone"))
    ]
    return SimpleNamespace(today=today, yesterday=yesterday, demands=demands, records=records, runs=runs)


@pytest.fixture
def as_role(world: SimpleNamespace) -> Iterator[Any]:
    from app.main import app

    def _service() -> WaterBalanceService:
        sites = _Repo()
        run_repo, forecast_repo, config_repo = MagicMock(), MagicMock(), MagicMock()
        run_repo.get_runs_at_site.side_effect = lambda _site, *, tenant_key: world.runs if tenant_key == OWN else []
        forecast_repo.find_by_site.return_value = world.records
        config_repo.get_by_site.return_value = None
        return WaterBalanceService(
            demand_repo=InMemoryIrrigationDemandRepo(world.demands),
            run_repo=run_repo,
            site_repo=sites,  # type: ignore[arg-type]
            weather_forecast_repo=forecast_repo,
            weather_sources=WeatherSourceService(
                weather_source_config_repo=config_repo,
                site_repo=sites,  # type: ignore[arg-type]
                encryption_engine=EncryptionEngine(Fernet.generate_key().decode()),
                ha_client_factory=lambda: None,
            ),
        )

    def _client(role: TenantRole | None) -> TestClient:
        class _Tenants(_LeadTenants):
            def get_membership(self, user_key: str, tenant_key: str) -> SimpleNamespace | None:
                return SimpleNamespace(role=role, admin_scopes=[], is_active=True) if role is not None else None

        app.dependency_overrides[get_current_user] = lambda: User(_key="u", email="u@example.org", display_name="U")
        app.dependency_overrides[get_tenant_service] = _Tenants
        app.dependency_overrides[get_water_balance_service] = _service
        return TestClient(app)

    try:
        yield _client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("role", [TenantRole.VIEWER, TenantRole.GROWER, TenantRole.LEAD])
def test_every_member_reads(as_role, role: TenantRole) -> None:  # noqa: ANN001
    assert as_role(role).get(_URL.format("site_own")).status_code == 200


def test_a_location_with_a_store_has_today_and_the_following_days(as_role, world) -> None:  # noqa: ANN001
    body = as_role(TenantRole.VIEWER).get(_URL.format("site_own")).json()

    assert body["today"] == world.today.isoformat()
    run = next(r for r in body["runs"] if r["run_key"] == "run_store")
    assert (run["run_name"], run["location_name"]) == ("Tomaten", "Beet A")
    assert (run["balance_tier"], run["fallback_reason"], run["capacity_mm"]) == ("soil_texture", None, 48.0)
    assert [d["demand_date"] for d in run["days"]] == [
        (world.today + timedelta(days=offset)).isoformat() for offset in range(4)
    ]
    assert [d["is_lookahead"] for d in run["days"]] == [False, True, True, True]
    assert [d["rain_inputs"][0]["origin"] for d in run["days"]] == ["measured", "forecast", "forecast", "gap"]
    assert all(d["rain_inputs"][0]["credited"] for d in run["days"])
    assert [d["store_end_mm"] for d in run["days"]] == pytest.approx([34.0, 29.6, 25.2, 20.8])
    last = run["days"][-1]
    assert (last["net_demand_mm"], last["recommended_volume_liters"]) == pytest.approx((27.2, 54.4))
    assert (last["et0_mm"], last["etc_mm"], last["et_method"], last["quality"]) == (
        4.0,
        4.4,
        "fao56_penman_monteith",
        "high",
    )


def test_a_location_in_the_fallback_has_today_only_with_both_amounts(as_role, world) -> None:  # noqa: ANN001
    body = as_role(TenantRole.VIEWER).get(_URL.format("site_own")).json()

    run = next(r for r in body["runs"] if r["run_key"] == "run_pot")
    assert (run["balance_tier"], run["fallback_reason"], run["capacity_mm"]) == ("fallback", "vessel", None)
    (day,) = run["days"]
    assert (day["store_start_mm"], day["store_end_mm"]) == (None, None)
    assert day["net_demand_mm"] == 0.0  # the surplus of the stored -0.4 mm is no negative demand
    assert day["rain_inputs"] == [
        {"day": world.yesterday.isoformat(), "amount_mm": 3.0, "origin": "measured", "credited": False},
        {"day": world.today.isoformat(), "amount_mm": 1.5, "origin": "forecast", "credited": False},
    ]


def test_the_kc_provenance_is_not_part_of_the_answer(as_role) -> None:  # noqa: ANN001
    text = as_role(TenantRole.LEAD).get(_URL.format("site_own")).text
    assert "kc_" not in text


@pytest.mark.parametrize("with_runs", [True, False])
def test_yesterdays_rain_pair_also_without_a_run(as_role, world, with_runs: bool) -> None:  # noqa: ANN001
    if not with_runs:
        world.runs.clear()
        world.demands.clear()

    body = as_role(TenantRole.VIEWER).get(_URL.format("site_own")).json()

    assert bool(body["runs"]) is with_runs
    assert body["timezone"] == "UTC"
    assert body["previous_day"] == {
        "day": world.yesterday.isoformat(),
        "measured_mm": 0.0,
        "measured_source": "ha_weather",
        "forecast_mm": 20.0,
        "forecast_source": "open-meteo",
        "forecast_fetched_at": f"{world.yesterday.isoformat()}T18:00:00Z",
    }


def test_a_foreign_site_answers_like_an_unknown_one(as_role) -> None:  # noqa: ANN001
    client = as_role(TenantRole.LEAD)
    foreign = client.get(_URL.format("site_foreign"))
    unknown = client.get(_URL.format("site_nowhere"))

    assert foreign.status_code == unknown.status_code == 404
    assert str(foreign.json()["details"]) == str(unknown.json()["details"]).replace("nowhere", "foreign")


def test_a_non_member_of_the_tenant_reads_nothing(as_role) -> None:  # noqa: ANN001
    """The tenant resolution every tenant-scoped route shares refuses first, with 403, before the site is looked up."""
    response = as_role(None).get(_URL.format("site_own"))
    assert response.status_code == 403
    assert "Tomaten" not in response.text
