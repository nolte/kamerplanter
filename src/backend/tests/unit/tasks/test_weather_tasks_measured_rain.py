"""F-28 — the weather fetch and the morning rain read, end to end inside the task.

The real resolver and the real Home Assistant adapter run against a stubbed HA client, a
stub public source and an in-memory ``weather_forecasts`` double; ``app.common.dependencies``
is replaced (it is imported lazily inside the tasks). No HTTP, no database.

* acceptance-1: observed + forecast per (site, day) for all three weather-relevant site types;
  a later fetch of the same day replaces the earlier measurement (nothing is summed).
* acceptance-5: a rain helper without a value or with a unit other than millimetres writes no
  precipitation, keeps an earlier sum with its read time (also when a temperature mapping
  rewrites the record), and counts the site as written only when the run wrote a record for it —
  never as failed. A helper without any unit counts as millimetres (operator decision of
  2026-12-10), in the fetch and in the morning read alike.
* acceptance-8: the morning read (``read_measured_rain``) replaces yesterday's sum with
  "Regen gestern", reads today's sum, changes nothing else and fetches no forecast.
* acceptance-9: an ungranted binding beside a public source is inert, the forecast runs and the
  site does not fail; as the site's only source the site counts once among the failed sites.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType
from unittest.mock import MagicMock

import httpx
import pytest

from app.common.datetimes import local_date
from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter
from app.domain.engines.measured_rain_engine import precipitation_is_fresh, select_daily_weather
from app.domain.interfaces.weather_adapter import WeatherAdapter
from app.domain.models.site import Site
from app.domain.models.weather import (
    HaSensorMapping,
    WeatherForecast,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
)
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry
from app.domain.services.weather_fetch_service import WeatherFetchService
from tests.support.ha_entity_grants import grant_service
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo
from tests.support.weather_fetch_doubles import (
    FakeWeatherFetchGate,
    InMemoryWeatherFetchStatusRepo,
    StaticWeatherFetchSettings,
)

TENANT = "t1"
RAIN_TODAY = "sensor.rain_today"
RAIN_YESTERDAY = "sensor.rain_yesterday"
OUTSIDE = "sensor.outside"
WEATHER = "weather.home"


class _PublicForecast(WeatherAdapter):
    source_name = "open-meteo"
    kind = "public"
    calls = 0

    def __init__(self, **_: object) -> None:
        pass

    async def fetch_daily(self, *, latitude, longitude, config=None):  # noqa: ARG002
        type(self).calls += 1
        today = datetime.now(UTC).date()
        return [
            WeatherForecast(
                site_key="",
                forecast_date=today + timedelta(days=offset),
                temp_min_c=11.0,
                temp_max_c=24.0,
                humidity_percent=55.0,
                wind_speed_kmh=9.0,
                precipitation_mm=6.0,
                source="open-meteo",
                fetched_at=datetime.now(UTC),
                data_kind="forecast",
            )
            for offset in (-1, 0, 1)
        ]


class _Ha:
    """A Home Assistant that answers from a dict; ``down`` makes every read fail."""

    def __init__(self, states: dict[str, dict] | None = None) -> None:
        self.states = states or {}
        self.attributes: dict[str, dict] = {}
        self.down = False
        self.asked: list[str] = []

    def get_state(self, entity_id: str, timeout: float | None = None) -> dict | None:  # noqa: ARG002
        self.asked.append(entity_id)
        if self.down:
            raise httpx.ConnectError("down")
        return self.states.get(entity_id)

    def get_state_attributes(self, entity_id: str) -> dict | None:
        """A ``weather.*`` entity's attributes (mode A reads its ``forecast`` list)."""
        self.asked.append(entity_id)
        if self.down:
            raise httpx.ConnectError("down")
        return self.attributes.get(entity_id)


@pytest.fixture(autouse=True)
def registry():
    original = WeatherAdapterRegistry._adapters.copy()
    WeatherAdapterRegistry.clear()
    _PublicForecast.calls = 0
    WeatherAdapterRegistry.register(_PublicForecast)
    WeatherAdapterRegistry.register(HomeAssistantWeatherAdapter)
    yield
    WeatherAdapterRegistry._adapters = original


class _World:
    def __init__(self) -> None:
        self.ha = _Ha()
        self.forecasts = InMemoryWeatherForecastRepo()
        self.granted: set[str] = {RAIN_TODAY, RAIN_YESTERDAY, OUTSIDE, WEATHER}
        self.configs: list[WeatherSourceConfig] = []
        self.sites: dict[str, Site] = {}
        self.status_repo = InMemoryWeatherFetchStatusRepo()

    def add_site(
        self,
        key: str,
        config_sources: list[WeatherSourceEntry],
        *,
        site_type: str = "outdoor",
        timezone: str = "UTC",
        gps: tuple[float, float] | None = (52.5, 13.4),
    ) -> None:
        self.sites[key] = Site(
            _key=key, tenant_key=TENANT, name=key, type=site_type, gps_coordinates=gps, timezone=timezone
        )
        self.configs.append(WeatherSourceConfig(site_key=key, tenant_key=TENANT, sources=config_sources))


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch):
    state = _World()
    deps = ModuleType("app.common.dependencies")
    config_repo = MagicMock()
    config_repo._db.aql.execute.side_effect = lambda *_a, **_k: iter(
        [c.model_dump(by_alias=True) for c in state.configs]
    )
    config_repo._from_doc.side_effect = lambda doc: doc
    deps.get_weather_source_config_repo = lambda: config_repo  # type: ignore[attr-defined]
    deps.get_weather_forecast_repo = lambda: state.forecasts  # type: ignore[attr-defined]
    deps.get_encryption_engine = MagicMock()  # type: ignore[attr-defined]
    deps.get_ha_client = lambda: state.ha  # type: ignore[attr-defined]
    deps.get_ha_entity_grant_service = lambda: grant_service({TENANT: state.granted})  # type: ignore[attr-defined]
    site_repo = MagicMock()
    site_repo.get_site_by_key.side_effect = lambda key: state.sites.get(key)
    deps.get_site_repo = lambda: site_repo  # type: ignore[attr-defined]
    deps.get_tenant_repo = MagicMock()  # type: ignore[attr-defined]  # a MagicMock tenant is active
    deps._effective_weather_settings = None  # type: ignore[attr-defined]  # env defaults
    deps.get_weather_fetch_service = lambda: WeatherFetchService(  # type: ignore[attr-defined]
        state.status_repo, FakeWeatherFetchGate(), StaticWeatherFetchSettings()
    )
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)

    import app.tasks.weather_tasks as module

    monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
    monkeypatch.setattr(module, "_dispatch_followups", MagicMock())
    return module, state


def _ha_entry(**mapping: str) -> WeatherSourceEntry:
    return WeatherSourceEntry(
        source_name="ha_weather",
        kind="home_assistant",
        config=WeatherSourceHaConfig(mode="sensor_mapping", sensor_mapping=HaSensorMapping(**mapping)),
    )


def _weather_entity_entry() -> WeatherSourceEntry:
    """Home Assistant mode A: a ``weather.*`` entity — a forecast source, ``source="ha_weather"``."""
    return WeatherSourceEntry(
        source_name="ha_weather",
        kind="home_assistant",
        config=WeatherSourceHaConfig(mode="weather_entity", weather_entity_id=WEATHER),
    )


def _public() -> WeatherSourceEntry:
    return WeatherSourceEntry(source_name="open-meteo", kind="public")


def _today() -> date:
    return local_date("UTC")


def _run(module) -> dict:  # noqa: ANN001
    return module.fetch_weather_forecasts("manual")


class TestObservedBesideForecast:
    @pytest.mark.parametrize("site_type", ["outdoor", "greenhouse", "balcony"])
    def test_both_records_per_site_and_day(self, world, site_type: str) -> None:
        module, state = world
        state.ha.states[RAIN_TODAY] = {"value": 3.0, "unit": "mm"}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()], site_type=site_type)

        result = _run(module)

        assert result["status"] == "ok"
        observed = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        forecast = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="open-meteo")
        assert observed is not None and observed.data_kind == "observed"
        assert forecast is not None and forecast.data_kind == "forecast"
        assert observed.precipitation_mm == 3.0

    def test_a_helper_without_a_unit_is_written_as_millimetres(self, world) -> None:
        """Operator decision of 2026-12-10: Home Assistant delivers no unit → the value counts as mm."""
        module, state = world
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": None}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])

        _run(module)

        observed = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert observed is not None
        assert observed.precipitation_mm == 2.0
        assert observed.precipitation_read_at == observed.fetched_at

    def test_a_later_fetch_of_the_same_day_replaces_the_measurement(self, world) -> None:
        module, state = world
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])
        state.ha.states[RAIN_TODAY] = {"value": 3.0, "unit": "mm"}
        _run(module)
        state.ha.states[RAIN_TODAY] = {"value": 7.5, "unit": "mm"}
        _run(module)

        observed = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert observed is not None
        assert observed.precipitation_mm == 7.5  # replaced, not 10.5: Kamerplanter does not sum
        assert len([r for r in state.forecasts.find_by_site("s1", TENANT) if r.source == "ha_weather"]) == 1


class TestRainWithoutValueOrInAnotherUnit:
    @pytest.mark.parametrize("state_value", [{"value": None, "unit": "mm"}, {"value": 2.0, "unit": "in"}])
    def test_beside_a_public_source_the_site_counts_as_written(self, world, state_value) -> None:
        module, state = world
        state.ha.states[RAIN_TODAY] = state_value
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])

        result = _run(module)

        assert result == {"status": "ok", "written": 3, "skipped": 0, "errors": 0}
        assert state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather") is None
        assert state.status_repo.get_status().last_run.sites_written == 1

    def test_ha_unreachable_the_forecast_is_still_fetched(self, world) -> None:
        module, state = world
        state.ha.down = True
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])

        result = _run(module)

        assert result["errors"] == 0
        assert {r.source for r in state.forecasts.find_by_site("s1", TENANT)} == {"open-meteo"}

    def test_as_the_only_source_the_site_counts_neither_written_nor_failed(self, world) -> None:
        module, state = world
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": "in"}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY)])
        state.add_site("s2", [_public()])

        _run(module)

        run = state.status_repo.get_status().last_run
        assert (run.sites, run.sites_written, run.sites_failed) == (2, 1, 0)
        assert state.forecasts.find_by_site("s1", TENANT) == []  # no record without any value

    def test_a_record_with_other_values_counts_the_site_as_written(self, world) -> None:
        """acceptance-5: the rain is not read, but the mapping's temperature still writes a record."""
        module, state = world
        state.ha.states[OUTSIDE] = {"value": 14.0, "unit": "°C"}
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": "in"}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY, temp_current_entity=OUTSIDE)])

        _run(module)

        run = state.status_repo.get_status().last_run
        assert (run.sites, run.sites_written, run.sites_failed) == (1, 1, 0)
        record = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert record is not None
        assert record.temp_max_c == 14.0
        assert record.precipitation_mm is None  # another unit: no rain is written

    def test_an_earlier_sum_stays_with_its_read_time_when_a_temperature_mapping_rewrites(self, world) -> None:
        module, state = world
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY, temp_current_entity=OUTSIDE), _public()])
        state.ha.states[OUTSIDE] = {"value": 14.0, "unit": "°C"}
        state.ha.states[RAIN_TODAY] = {"value": 4.0, "unit": "mm"}
        _run(module)
        first = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert first is not None
        first_read = first.precipitation_read_at

        state.ha.states[OUTSIDE] = {"value": 19.0, "unit": "°C"}
        state.ha.states[RAIN_TODAY] = {"value": 4.4, "unit": "cm"}  # unit changed in HA
        _run(module)

        second = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert second is not None
        assert second.temp_max_c == 19.0  # the record was rewritten …
        assert second.precipitation_mm == 4.0  # … but the earlier sum stays
        assert second.precipitation_read_at == first_read  # with its own read time
        # Six hours after that read the forecast takes over for the current day.
        later = first_read + timedelta(hours=6, minutes=1)
        assert not precipitation_is_fresh(second, later)
        records = state.forecasts.find_by_site("s1", TENANT)
        selected = select_daily_weather(records, day=_today(), current_day=_today(), now=later, source_priority=None)
        assert selected is not None
        assert selected.precipitation_data_kind == "forecast"


class TestUngrantedBinding:
    def test_beside_a_public_source_no_measurement_and_no_failure(self, world) -> None:
        module, state = world
        state.granted = set()
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": "mm"}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])

        result = _run(module)

        assert result["status"] == "ok"
        assert result["errors"] == 0
        assert {r.source for r in state.forecasts.find_by_site("s1", TENANT)} == {"open-meteo"}
        assert RAIN_TODAY not in state.ha.asked

    def test_as_the_only_source_the_site_fails_once_and_the_run_rule_stays(self, world) -> None:
        module, state = world
        state.granted = set()
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY, temp_current_entity=OUTSIDE)])
        state.add_site("s2", [_public()])

        result = _run(module)

        run = state.status_repo.get_status().last_run
        assert run.sites_failed == 1  # once per site and run, not once per entity
        assert result["errors"] == 1
        # F-13: one written site is a successful run.
        assert result["status"] == "ok"
        assert state.ha.asked == []

    def test_after_a_grant_the_binding_writes_without_a_new_bind(self, world) -> None:
        module, state = world
        state.granted = set()
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": "mm"}
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])
        _run(module)
        assert state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather") is None

        state.granted = {RAIN_TODAY}
        _run(module)

        observed = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert observed is not None and observed.precipitation_mm == 2.0


class TestMorningRead:
    def _site_with_both_helpers(self, state: _World, *, with_temperature: bool = False) -> None:
        mapping = {"precipitation_entity": RAIN_TODAY, "precipitation_yesterday_entity": RAIN_YESTERDAY}
        if with_temperature:
            mapping["temp_current_entity"] = OUTSIDE
        state.add_site("s1", [_ha_entry(**mapping), _public()])

    def test_yesterday_is_replaced_today_is_read_and_no_forecast_is_fetched(self, world) -> None:
        module, state = world
        self._site_with_both_helpers(state, with_temperature=True)
        today, yesterday = _today(), _today() - timedelta(days=1)
        old_read = datetime.now(UTC) - timedelta(hours=10)
        state.forecasts.put(
            WeatherForecast(
                site_key="s1",
                tenant_key=TENANT,
                forecast_date=yesterday,
                temp_max_c=21.0,
                precipitation_mm=1.0,
                precipitation_read_at=old_read,
                source="ha_weather",
                fetched_at=old_read,
                data_kind="observed",
                is_current_conditions=True,
            )
        )
        state.forecasts.put(
            WeatherForecast(
                site_key="s1",
                tenant_key=TENANT,
                forecast_date=today,
                temp_max_c=9.0,
                precipitation_mm=0.0,
                precipitation_read_at=old_read,
                source="ha_weather",
                fetched_at=old_read,
                data_kind="observed",
                is_current_conditions=True,
            )
        )
        state.ha.states[RAIN_YESTERDAY] = {"value": 6.5, "unit": "l/m²"}
        state.ha.states[RAIN_TODAY] = {"value": 0.8, "unit": "mm"}

        result = module.read_measured_rain()

        assert result["status"] == "ok"
        assert result["written"] == 2
        assert _PublicForecast.calls == 0  # no forecast fetched
        assert state.forecasts.upserts == []  # nothing rewritten whole
        assert OUTSIDE not in state.ha.asked  # only the two rain helpers are read
        before = yesterday
        prev = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=before, source="ha_weather")
        now = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=today, source="ha_weather")
        assert prev is not None and now is not None
        assert prev.precipitation_mm == 6.5  # "Regen gestern" replaced the last fetch's 1.0
        assert prev.temp_max_c == 21.0 and prev.fetched_at == old_read  # nothing else changed
        assert now.precipitation_mm == 0.8
        assert now.temp_max_c == 9.0 and now.fetched_at == old_read
        # Today's sum counts as fresh for the 6-hour rule after the morning read.
        assert precipitation_is_fresh(now, datetime.now(UTC))

    def test_a_missing_record_is_created_with_the_precipitation_alone(self, world) -> None:
        module, state = world
        self._site_with_both_helpers(state)
        state.ha.states[RAIN_YESTERDAY] = {"value": 2.0, "unit": "mm"}
        state.ha.states[RAIN_TODAY] = {"value": 0.0, "unit": "mm"}

        module.read_measured_rain()

        prev = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today() - timedelta(days=1), source="ha_weather"
        )
        assert prev is not None
        assert prev.precipitation_mm == 2.0
        assert (prev.temp_min_c, prev.temp_max_c, prev.humidity_percent) == (None, None, None)
        assert prev.data_kind == "observed"

    def test_without_the_second_helper_yesterday_stays(self, world) -> None:
        module, state = world
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()])
        yesterday = _today() - timedelta(days=1)
        kept = WeatherForecast(
            site_key="s1",
            tenant_key=TENANT,
            forecast_date=yesterday,
            precipitation_mm=1.0,
            source="ha_weather",
            fetched_at=datetime.now(UTC) - timedelta(hours=12),
            data_kind="observed",
        )
        state.forecasts.put(kept)
        state.ha.states[RAIN_TODAY] = {"value": 0.5, "unit": "mm"}

        module.read_measured_rain()

        assert state.forecasts.get(site_key="s1", tenant_key=TENANT, day=yesterday, source="ha_weather") == kept

    @pytest.mark.parametrize("failure", ["down", "no_value", "other_unit"])
    def test_ha_error_no_value_or_another_unit_writes_nothing_and_the_record_stays(self, world, failure: str) -> None:
        module, state = world
        self._site_with_both_helpers(state)
        yesterday = _today() - timedelta(days=1)
        kept = WeatherForecast(
            site_key="s1",
            tenant_key=TENANT,
            forecast_date=yesterday,
            precipitation_mm=1.0,
            source="ha_weather",
            fetched_at=datetime.now(UTC) - timedelta(hours=12),
            data_kind="observed",
        )
        state.forecasts.put(kept)
        if failure == "down":
            state.ha.down = True
        elif failure == "no_value":
            state.ha.states = {RAIN_YESTERDAY: {"value": None, "unit": "mm"}, RAIN_TODAY: {"value": None, "unit": "mm"}}
        else:
            state.ha.states = {RAIN_YESTERDAY: {"value": 3.0, "unit": "in"}, RAIN_TODAY: {"value": 1.0, "unit": "cm"}}

        result = module.read_measured_rain()

        assert result["written"] == 0
        assert state.forecasts.precipitation_writes == []
        assert state.forecasts.get(site_key="s1", tenant_key=TENANT, day=yesterday, source="ha_weather") == kept

    def test_helpers_without_a_unit_are_written_as_millimetres(self, world) -> None:
        """Operator decision of 2026-12-10: Home Assistant delivers no unit → the value counts as mm."""
        module, state = world
        self._site_with_both_helpers(state)
        state.ha.states = {RAIN_YESTERDAY: {"value": 3.0, "unit": None}, RAIN_TODAY: {"value": 1.0, "unit": ""}}

        result = module.read_measured_rain()

        assert result["written"] == 2
        yesterday = _today() - timedelta(days=1)
        prev = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=yesterday, source="ha_weather")
        now = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather")
        assert prev is not None and prev.precipitation_mm == 3.0
        assert now is not None and now.precipitation_mm == 1.0

    def test_an_ungranted_helper_is_not_read(self, world) -> None:
        module, state = world
        self._site_with_both_helpers(state)
        state.granted = {RAIN_TODAY}
        state.ha.states = {RAIN_YESTERDAY: {"value": 3.0, "unit": "mm"}, RAIN_TODAY: {"value": 1.0, "unit": "mm"}}

        result = module.read_measured_rain()

        assert result["written"] == 1
        assert RAIN_YESTERDAY not in state.ha.asked


class TestWeatherEntityBesideSensorMapping:
    """F-28 review H1: mode A (forecast) and mode B (observed) both write ``source="ha_weather"``.

    The forecast of the day and its measurement are two records, each with its own kind,
    temperatures, rain and read time — never one merged record.
    """

    def _arrange(self, state: _World) -> None:
        state.add_site(
            "s1", [_weather_entity_entry(), _ha_entry(precipitation_entity=RAIN_TODAY, temp_current_entity=OUTSIDE)]
        )
        state.ha.attributes[WEATHER] = {
            "forecast": [
                {
                    "datetime": f"{_today().isoformat()}T00:00:00+00:00",
                    "temperature": 25.0,
                    "templow": 12.0,
                    "precipitation": 8.0,
                }
            ]
        }
        state.ha.states[OUTSIDE] = {"value": 14.0, "unit": "°C"}
        state.ha.states[RAIN_TODAY] = {"value": 3.0, "unit": "mm"}

    def test_two_records_each_with_its_own_values(self, world) -> None:
        module, state = world
        self._arrange(state)

        result = _run(module)

        assert result["status"] == "ok"
        forecast = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="forecast"
        )
        observed = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="observed"
        )
        assert forecast is not None and observed is not None
        assert len(state.forecasts.find_by_site("s1", TENANT)) == 2
        assert (forecast.temp_min_c, forecast.temp_max_c, forecast.precipitation_mm) == (12.0, 25.0, 8.0)
        assert forecast.precipitation_read_at is None
        assert forecast.is_current_conditions is False
        assert (observed.temp_min_c, observed.temp_max_c, observed.precipitation_mm) == (None, 14.0, 3.0)
        assert observed.precipitation_read_at == observed.fetched_at
        assert observed.is_current_conditions is True

    def test_a_failed_rain_read_keeps_the_measured_sum_and_never_stamps_forecast_rain(self, world) -> None:
        module, state = world
        self._arrange(state)
        _run(module)
        first = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="observed"
        )
        assert first is not None
        state.ha.states[OUTSIDE] = {"value": 15.0, "unit": "°C"}
        state.ha.states[RAIN_TODAY] = {"value": None, "unit": "mm"}  # the rain read fails

        _run(module)

        observed = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="observed"
        )
        forecast = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="forecast"
        )
        assert observed is not None and forecast is not None
        assert observed.temp_max_c == 15.0
        assert observed.precipitation_mm == 3.0  # the measured sum, not the forecast's 8.0
        assert observed.precipitation_read_at == first.precipitation_read_at
        assert forecast.precipitation_mm == 8.0
        assert forecast.precipitation_read_at is None  # forecast rain is never stamped as read
        records = state.forecasts.find_by_site("s1", TENANT)
        selected = select_daily_weather(
            records, day=_today(), current_day=_today(), now=datetime.now(UTC), source_priority=["ha_weather"]
        )
        assert selected is not None
        assert (selected.precipitation_data_kind, selected.weather.precipitation_mm) == ("observed", 3.0)
        assert selected.weather.temp_max_c == 25.0  # the temperature of the forecast record

    def test_the_morning_read_writes_into_the_observed_record_only(self, world) -> None:
        module, state = world
        self._arrange(state)
        _run(module)
        state.ha.states[RAIN_TODAY] = {"value": 4.5, "unit": "mm"}

        module.read_measured_rain()

        forecast = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="forecast"
        )
        observed = state.forecasts.get(
            site_key="s1", tenant_key=TENANT, day=_today(), source="ha_weather", data_kind="observed"
        )
        assert forecast is not None and observed is not None
        assert (forecast.precipitation_mm, forecast.precipitation_read_at) == (8.0, None)
        assert observed.precipitation_mm == 4.5


class TestTheSiteTimezoneReachesTheAdapterAndTheReader:
    """F-28 review M2: every production call site passes the site's zone, not the UTC default.

    22:30 UTC on 6 July is 00:30 on 7 July in Berlin: the fetch's measurement and the morning
    read's "Regen heute" belong to 7 July, "Regen gestern" to 6 July. Red if ``timezone=`` is
    dropped anywhere between the resolver and the adapter, or the reader computes in UTC.
    """

    LATE_UTC = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)

    @pytest.fixture
    def frozen(self, world, monkeypatch: pytest.MonkeyPatch):
        module, state = world
        late = self.LATE_UTC

        class _Frozen(datetime):
            @classmethod
            def now(cls, tz=None):  # noqa: ANN001, ANN206 — datetime.now signature
                return late if tz is not None else late.replace(tzinfo=None)

        import app.data_access.external.home_assistant_weather_adapter as adapter_module

        monkeypatch.setattr(adapter_module, "datetime", _Frozen)
        monkeypatch.setattr(module, "now_utc", lambda: late)
        state.add_site(
            "s1",
            [
                _ha_entry(precipitation_entity=RAIN_TODAY, precipitation_yesterday_entity=RAIN_YESTERDAY),
                _public(),
            ],
            timezone="Europe/Berlin",
        )
        return module, state

    def test_the_fetch_writes_the_measurement_under_the_local_day(self, frozen) -> None:
        module, state = frozen
        state.ha.states[RAIN_TODAY] = {"value": 0.4, "unit": "mm"}

        _run(module)

        observed = [r for r in state.forecasts.find_by_site("s1", TENANT) if r.data_kind == "observed"]
        assert [r.forecast_date for r in observed] == [date(2026, 7, 7)]

    def test_the_morning_read_writes_today_and_yesterday_under_the_local_days(self, frozen) -> None:
        module, state = frozen
        state.ha.states[RAIN_TODAY] = {"value": 0.4, "unit": "mm"}
        state.ha.states[RAIN_YESTERDAY] = {"value": 5.0, "unit": "mm"}

        assert module.read_measured_rain()["written"] == 2

        written = {w["forecast_date"] for w in state.forecasts.precipitation_writes}
        assert written == {date(2026, 7, 7), date(2026, 7, 6)}
        today = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=date(2026, 7, 7), source="ha_weather")
        yesterday = state.forecasts.get(site_key="s1", tenant_key=TENANT, day=date(2026, 7, 6), source="ha_weather")
        assert today is not None and today.precipitation_mm == 0.4
        assert yesterday is not None and yesterday.precipitation_mm == 5.0


class TestUngrantedWeatherEntityAsTheOnlySource:
    """F-28 review L3 — REQ-046 "jede HA-Bindung": a mode-A entry counts like a mapping."""

    def test_the_site_counts_once_among_the_failed_sites(self, world) -> None:
        module, state = world
        state.granted = set()
        state.add_site("s1", [_weather_entity_entry()])
        state.add_site("s2", [_public()])

        result = _run(module)

        run = state.status_repo.get_status().last_run
        assert (run.sites, run.sites_written, run.sites_failed) == (2, 1, 1)
        assert result["errors"] == 1
        assert WEATHER not in state.ha.asked
        assert state.forecasts.find_by_site("s1", TENANT) == []


class TestTheMorningReadServesTheFetchsSites:
    """F-28 review L6: one site rule for the fetch and the morning read."""

    def test_a_site_without_gps_is_skipped_by_both(self, world) -> None:
        module, state = world
        state.add_site("s1", [_ha_entry(precipitation_entity=RAIN_TODAY), _public()], gps=None)
        state.ha.states[RAIN_TODAY] = {"value": 2.0, "unit": "mm"}

        fetched = _run(module)
        read = module.read_measured_rain()

        assert fetched["skipped"] == 1
        assert (read["sites"], read["skipped"], read["written"]) == (0, 1, 0)
        assert state.forecasts.precipitation_writes == []
        assert state.ha.asked == []
