"""F-31 acceptance-1 — ``WaterBalanceService``: today and the following days per run, and yesterday's rain pair.

The real service over the real ``WeatherSourceService`` (which sources are active, and in which order) with
in-memory repositories; only the storage is faked.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet

from app.common.enums import PlantingRunStatus, PlantingRunType
from app.common.exceptions import NotFoundError
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.planting_run import PlantingRun
from app.domain.models.site import Location, Site
from app.domain.models.weather import WeatherForecast, WeatherSourceConfig, WeatherSourceEntry
from app.domain.services.water_balance_service import WaterBalanceService
from app.domain.services.weather_source_service import WeatherSourceService
from tests.support.soil_water_balance_doubles import InMemoryIrrigationDemandRepo

T = "t1"
SITE = "site1"
#: 10:00 in Berlin: the UTC day and the local day are both 6 July.
NOW = datetime(2026, 7, 6, 8, 0, tzinfo=UTC)
TODAY = date(2026, 7, 6)
YESTERDAY = date(2026, 7, 5)


def _demand(run: str, day: date, *, lookahead: bool = False, **fields: Any) -> IrrigationDemand:
    values: dict[str, Any] = {
        "tenant_key": T,
        "site_key": SITE,
        "run_key": run,
        "demand_date": day,
        "et0_mm": 4.0,
        "et_method": "hargreaves",
        "kc_used": 1.0,
        "etc_mm": 4.0,
        "net_demand_mm": 0.0,
        "net_demand_mm_capped": 0.0,
        "recommended_volume_liters": 0.0,
        "is_lookahead": lookahead,
    }
    return IrrigationDemand(**(values | fields))


def _run(key: str, name: str, location: str = "loc1", status: PlantingRunStatus = PlantingRunStatus.ACTIVE):  # noqa: ANN202
    return PlantingRun(
        _key=key,
        tenant_key=T,
        name=name,
        run_type=PlantingRunType.MONOCULTURE,
        status=status,
        location_key=location,
    )


def _record(
    day: date,
    mm: float | None,
    *,
    source: str = "open-meteo",
    kind: str = "forecast",
    fetched: datetime = datetime(2026, 7, 5, 16, 0, tzinfo=UTC),
) -> WeatherForecast:
    return WeatherForecast(
        site_key=SITE,
        tenant_key=T,
        forecast_date=day,
        precipitation_mm=mm,
        source=source,
        fetched_at=fetched,
        data_kind=kind,
        is_current_conditions=kind == "observed",
    )


def _config(*sources: tuple[str, bool], enabled: bool = True) -> WeatherSourceConfig:
    return WeatherSourceConfig(
        site_key=SITE,
        tenant_key=T,
        enabled=enabled,
        sources=[
            WeatherSourceEntry(
                source_name=name, kind="home_assistant" if name == "ha_weather" else "public", enabled=active
            )
            for name, active in sources
        ],
    )


def _service(
    *,
    demands: list[IrrigationDemand] | None = None,
    runs: list[PlantingRun] | None = None,
    records: list[WeatherForecast] | None = None,
    config: WeatherSourceConfig | None = None,
    timezone: str = "Europe/Berlin",
    weather_sources: Any = None,
    forecast_repo: Any = None,
) -> WaterBalanceService:
    site_repo = MagicMock()
    site_repo.get_site_by_key.side_effect = lambda key: (
        Site(_key=SITE, tenant_key=T, name="Garten", type="outdoor", timezone=timezone) if key == SITE else None
    )
    locations = {"loc1": Location(_key="loc1", name="Beet Süd", area_m2=2.0, site_key=SITE)}
    site_repo.get_locations_by_keys.side_effect = lambda keys: [locations[k] for k in keys if k in locations]
    run_repo = MagicMock()
    run_repo.get_runs_at_site.side_effect = lambda site_key, *, tenant_key: (
        list(runs or []) if (site_key, tenant_key) == (SITE, T) else []
    )
    forecast_repo = forecast_repo if forecast_repo is not None else MagicMock()
    forecast_repo.find_by_site.side_effect = lambda site_key, tenant_key: (
        list(records or []) if (site_key, tenant_key) == (SITE, T) else []
    )
    config_repo = MagicMock()
    config_repo.get_by_site.return_value = config
    return WaterBalanceService(
        demand_repo=InMemoryIrrigationDemandRepo(demands),
        run_repo=run_repo,
        site_repo=site_repo,
        weather_forecast_repo=forecast_repo,
        weather_sources=weather_sources
        or WeatherSourceService(
            weather_source_config_repo=config_repo,
            site_repo=site_repo,
            encryption_engine=EncryptionEngine(Fernet.generate_key().decode()),
            ha_client_factory=lambda: None,
        ),
    )


def _rain(now: datetime = NOW, **setup: Any):  # noqa: ANN202
    return _service(**setup).get_site_balance(SITE, tenant_key=T, now=now).previous_day


class TestRuns:
    def test_today_and_the_following_days_per_run(self) -> None:
        balance = _service(
            demands=[
                _demand("r1", date(2026, 7, 8), lookahead=True),
                _demand("r1", date(2026, 7, 7), lookahead=True),
                _demand("r1", TODAY),
                _demand("r1", YESTERDAY),
                _demand("r2", TODAY),
            ],
            runs=[_run("r2", "Zucchini"), _run("r1", "Tomaten")],
        ).get_site_balance(SITE, tenant_key=T, now=NOW)

        assert balance.today == TODAY
        assert [(r.run_name, r.location_name, [d.demand_date.day for d in r.days]) for r in balance.runs] == [
            ("Tomaten", "Beet Süd", [6, 7, 8]),
            ("Zucchini", "Beet Süd", [6]),
        ]

    def test_a_run_not_computed_today_has_no_balance(self) -> None:
        """Yesterday's following day carries today's date; it never stands in for today's own computation."""
        balance = _service(
            demands=[
                _demand("r1", YESTERDAY),
                _demand("r1", TODAY, lookahead=True),
                _demand("r1", date(2026, 7, 7), lookahead=True),
            ],
            runs=[_run("r1", "Tomaten")],
        ).get_site_balance(SITE, tenant_key=T, now=NOW)

        assert balance.runs == []

    def test_a_run_no_longer_at_the_site_is_left_out(self) -> None:
        balance = _service(demands=[_demand("gone", TODAY)], runs=[_run("r1", "Tomaten")]).get_site_balance(
            SITE, tenant_key=T, now=NOW
        )
        assert balance.runs == []

    def test_completed_runs_come_last(self) -> None:
        balance = _service(
            demands=[_demand("r1", TODAY), _demand("r2", TODAY)],
            runs=[_run("r1", "Ackerbohne", status=PlantingRunStatus.COMPLETED), _run("r2", "Tomaten")],
        ).get_site_balance(SITE, tenant_key=T, now=NOW)
        assert [r.run_key for r in balance.runs] == ["r2", "r1"]

    @pytest.mark.parametrize(("site", "tenant"), [("nowhere", T), (SITE, "other"), (SITE, "")])
    def test_an_unknown_and_a_foreign_site_are_the_same_404(self, site: str, tenant: str) -> None:
        service = _service(demands=[_demand("r1", TODAY)], runs=[_run("r1", "Tomaten")])
        with pytest.raises(NotFoundError) as refused:
            service.get_site_balance(site, tenant_key=tenant, now=NOW)
        assert site in str(refused.value)

    @pytest.mark.parametrize("tenant", ["other", ""])
    def test_the_service_itself_refuses_a_foreign_site_before_any_read(self, tenant: str) -> None:
        """The source service checks ownership too and raises the same error; with it out of the way, the
        refusal is the balance service's own, and it comes before the first read."""
        sources, forecasts = MagicMock(), MagicMock()
        sources.active_source_priority.return_value = None
        service = _service(
            demands=[_demand("r1", TODAY)],
            runs=[_run("r1", "Tomaten")],
            weather_sources=sources,
            forecast_repo=forecasts,
        )

        with pytest.raises(NotFoundError):
            service.get_site_balance(SITE, tenant_key=tenant, now=NOW)

        forecasts.find_by_site.assert_not_called()
        sources.active_source_priority.assert_not_called()


class TestPreviousDayRain:
    def test_measured_beside_forecast_without_a_run(self) -> None:
        rain = _rain(records=[_record(YESTERDAY, 20.0), _record(YESTERDAY, 0.0, source="ha_weather", kind="observed")])

        assert (rain.day, rain.measured_mm, rain.measured_source) == (YESTERDAY, 0.0, "ha_weather")
        assert (rain.forecast_mm, rain.forecast_source) == (20.0, "open-meteo")
        assert rain.forecast_fetched_at == datetime(2026, 7, 5, 16, 0, tzinfo=UTC)

    @pytest.mark.parametrize(
        ("timezone", "now", "expected"),
        [
            # 00:30 on 7 July in Berlin while UTC still has 6 July: yesterday is 6 July.
            ("Europe/Berlin", datetime(2026, 7, 6, 22, 30, tzinfo=UTC), date(2026, 7, 6)),
            # 22:00 on 5 July in New York while UTC has 6 July: yesterday is 4 July.
            ("America/New_York", datetime(2026, 7, 6, 2, 0, tzinfo=UTC), date(2026, 7, 4)),
        ],
    )
    def test_yesterday_is_the_sites_local_day(self, timezone: str, now: datetime, expected: date) -> None:
        records = [_record(date(2026, 7, day), float(day)) for day in (4, 5, 6, 7)]

        rain = _rain(now, records=records, timezone=timezone)

        assert (rain.day, rain.forecast_mm) == (expected, float(expected.day))

    def test_a_state_overwritten_after_local_midnight_counts_with_its_later_time(self) -> None:
        """DWD fetches from the UTC day on: at 00:30 local it rewrites the record of the local yesterday."""
        overwritten = datetime(2026, 7, 5, 22, 30, tzinfo=UTC)  # 00:30 on 6 July in Berlin

        rain = _rain(
            records=[_record(YESTERDAY, 7.5, source="dwd", fetched=overwritten)], config=_config(("dwd", True))
        )

        assert (rain.forecast_mm, rain.forecast_fetched_at) == (7.5, overwritten)

    def test_two_enabled_sources_the_higher_priority_counts(self) -> None:
        records = [
            _record(YESTERDAY, 3.0, source="open-meteo", fetched=datetime(2026, 7, 5, 20, tzinfo=UTC)),
            _record(YESTERDAY, 18.0, source="dwd"),
        ]

        first = _rain(records=records, config=_config(("dwd", True), ("open-meteo", True)))
        second = _rain(records=records, config=_config(("open-meteo", True), ("dwd", True)))

        assert (first.forecast_mm, first.forecast_source) == (18.0, "dwd")
        assert (second.forecast_mm, second.forecast_source) == (3.0, "open-meteo")

    def test_an_inactive_source_does_not_count(self) -> None:
        records = [
            _record(YESTERDAY, 18.0, source="dwd"),
            _record(YESTERDAY, 4.0, source="ha_weather", kind="observed"),
        ]
        rain = _rain(records=records, config=_config(("dwd", False), ("ha_weather", False), ("open-meteo", True)))
        assert (rain.forecast_mm, rain.forecast_fetched_at, rain.measured_mm) == (None, None, None)

    def test_a_reanalysis_record_is_no_forecast(self) -> None:
        records = [_record(YESTERDAY, 18.0, source="nasa-power", kind="reanalysis")]
        assert _rain(records=records).forecast_mm is None
        assert _rain(records=[*records, _record(YESTERDAY, 2.0)]).forecast_mm == 2.0

    def test_a_missing_amount_is_no_value(self) -> None:
        rain = _rain(records=[_record(YESTERDAY, None), _record(YESTERDAY, None, source="ha_weather", kind="observed")])
        assert (rain.measured_mm, rain.measured_source) == (None, None)
        assert (rain.forecast_mm, rain.forecast_source, rain.forecast_fetched_at) == (None, None, None)
