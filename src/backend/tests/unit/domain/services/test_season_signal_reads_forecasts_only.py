"""REQ-047 §1 / AC-30 (Issue #3275) — the season signal's live tier reads forecasts only.

A measured Home Assistant reading (sensor mapping, mode B) is one instant, not a daily minimum
and not a forecast; a reanalysis record (REQ-041) describes the past. Neither may become
``forecast_first_frost_date`` with the reason "Frost in the forecast". The records are reached
through the resolver's caller (:meth:`SeasonStateService.compute_site_state`) and the Home
Assistant record is built by the adapter itself, so the test cannot invent a shape production
never writes.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.common.enums import SeasonTriggerTier, SiteType
from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter
from app.domain.engines.season_state_engine import SeasonStateEngine
from app.domain.models.site import Site
from app.domain.models.weather import HaSensorMapping, WeatherForecast, WeatherSourceHaConfig
from app.domain.services.season_signal_resolver import SeasonSignalResolver
from app.domain.services.season_state_service import SeasonStateService
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo

TODAY = datetime.now(UTC).date()


def _site() -> Site:
    return Site(
        _key="s1",
        tenant_key="t1",
        name="Garden",
        type=SiteType.OUTDOOR,
        gps_coordinates=(52.5, 13.4),
        first_frost_date_avg=date(2026, 10, 20),
    )


def _sensor_mapping_record(temp_min: float) -> WeatherForecast:
    """The record a Home Assistant sensor mapping leaves in the store, built by the adapter."""
    ha = MagicMock()
    ha.get_state.return_value = {"value": temp_min}
    config = WeatherSourceHaConfig(
        mode="sensor_mapping", sensor_mapping=HaSensorMapping(temp_min_entity="sensor.outdoor_min")
    )
    records = asyncio.run(HomeAssistantWeatherAdapter(ha).fetch_daily(latitude=0.0, longitude=0.0, config=config))
    assert len(records) == 1
    record = records[0]
    # The shape the rule is about — if the adapter ever writes something else, this test says so.
    assert (record.temp_min_c, record.data_kind, record.is_current_conditions) == (temp_min, "observed", True)
    # Stamped the way ``fetch_weather_forecasts`` stamps it; the day pinned to the evaluation day.
    return record.model_copy(update={"site_key": "s1", "tenant_key": "t1", "forecast_date": TODAY})


def _reanalysis_record(temp_min: float) -> WeatherForecast:
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=TODAY,
        temp_min_c=temp_min,
        source="nasa-power",
        fetched_at=datetime.now(UTC),
        data_kind="reanalysis",
    )


def _forecast(days_ahead: int, temp_min: float) -> WeatherForecast:
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=TODAY + timedelta(days=days_ahead),
        temp_min_c=temp_min,
        source="open-meteo",
        fetched_at=datetime.now(UTC),
        data_kind="forecast",
    )


def _state_of(records: list[WeatherForecast]):
    season_repo = MagicMock()
    season_repo.get_by_site.return_value = None
    service = SeasonStateService(
        season_repo,
        SeasonSignalResolver(InMemoryWeatherForecastRepo(records)),
        SeasonStateEngine(),
        MagicMock(),  # materializer
        MagicMock(),  # dormancy_activator
        MagicMock(),  # care_service
        MagicMock(),  # overwintering_repo
        MagicMock(),  # plant_repo
        MagicMock(),  # site_repo
    )
    computed = service.compute_site_state(_site(), TODAY)
    assert computed is not None
    state, _transition = computed
    return state


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(lambda: _sensor_mapping_record(-4.0), id="home-assistant-sensor-mapping"),
        pytest.param(lambda: _reanalysis_record(-4.0), id="reanalysis"),
    ],
)
def test_a_freezing_non_forecast_record_does_not_make_a_frost_forecast(record) -> None:
    state = _state_of([record()])

    assert state.trigger_tier == SeasonTriggerTier.CLIMATOLOGICAL
    assert state.forecast_first_frost_date is None
    assert state.trigger_reason_i18n_key != "pages.season.trigger.frostForecast"
    assert state.last_min_temp_c is None


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param(lambda: _sensor_mapping_record(-4.0), id="home-assistant-sensor-mapping"),
        pytest.param(lambda: _reanalysis_record(-4.0), id="reanalysis"),
    ],
)
def test_beside_a_forecast_the_signal_is_the_forecasts_alone(extra) -> None:
    forecasts = [_forecast(1, 6.0), _forecast(2, 4.0)]

    without = _state_of(list(forecasts))
    with_extra = _state_of([*forecasts, extra()])

    assert with_extra.trigger_tier == SeasonTriggerTier.LIVE
    assert (
        with_extra.trigger_reason_i18n_key,
        with_extra.last_min_temp_c,
        with_extra.forecast_first_frost_date,
    ) == (without.trigger_reason_i18n_key, without.last_min_temp_c, without.forecast_first_frost_date)
    assert with_extra.forecast_first_frost_date is None
    assert with_extra.last_min_temp_c == 4.0


def test_a_forecast_frost_still_reaches_the_signal() -> None:
    state = _state_of([_sensor_mapping_record(8.0), _forecast(1, 6.0), _forecast(2, -1.0)])

    assert state.trigger_tier == SeasonTriggerTier.LIVE
    assert state.forecast_first_frost_date == TODAY + timedelta(days=2)
    assert state.trigger_reason_i18n_key == "pages.season.trigger.frostForecast"
