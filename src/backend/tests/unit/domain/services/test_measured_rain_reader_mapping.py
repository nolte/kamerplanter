"""F-28 acceptance-8: which mapping the morning read takes when a site has several."""

from __future__ import annotations

from app.domain.models.weather import HaSensorMapping, WeatherSourceConfig, WeatherSourceEntry, WeatherSourceHaConfig
from app.domain.services.measured_rain_reader import _rain_mapping


def _entry(mapping: HaSensorMapping, *, enabled: bool = True) -> WeatherSourceEntry:
    return WeatherSourceEntry(
        source_name="ha_weather",
        kind="home_assistant",
        enabled=enabled,
        config=WeatherSourceHaConfig(mode="sensor_mapping", sensor_mapping=mapping),
    )


_TEMPERATURE_ONLY = HaSensorMapping(temp_current_entity="sensor.temp")
_RAIN = HaSensorMapping(precipitation_entity="sensor.rain_today", precipitation_yesterday_entity="sensor.rain_yday")


def _config(*entries: WeatherSourceEntry, enabled: bool = True) -> WeatherSourceConfig:
    return WeatherSourceConfig(site_key="s1", tenant_key="t1", enabled=enabled, sources=list(entries))


def test_a_mapping_without_a_rain_helper_does_not_hide_the_one_behind_it() -> None:
    """The fetch reads every mapping; the morning read must find the rain helper of the second."""
    assert _rain_mapping(_config(_entry(_TEMPERATURE_ONLY), _entry(_RAIN))) == _RAIN


def test_without_any_rain_helper_there_is_nothing_to_read() -> None:
    assert _rain_mapping(_config(_entry(_TEMPERATURE_ONLY))) is None


def test_a_disabled_entry_or_configuration_is_never_read() -> None:
    assert _rain_mapping(_config(_entry(_RAIN, enabled=False))) is None
    assert _rain_mapping(_config(_entry(_RAIN), enabled=False)) is None
