"""REQ-046 §3.4 — ``HomeAssistantWeatherAdapter`` (the core value-add).

Turns an existing Home Assistant installation into a weather source through the
shared :class:`HomeAssistantClient` (REST). Two confirmed modes:

* **Mode A (``weather_entity``):** reads a native HA ``weather.*`` entity; its
  ``attributes.forecast[]`` yields daily :class:`WeatherForecast` records
  (``data_kind="forecast"``).
* **Mode B (``sensor_mapping``):** reads individually mapped ``sensor.*``
  entities and produces at most one *current-conditions* record for the site's
  local day (``is_current_conditions=True``, ``data_kind="observed"``). Unmapped
  fields and ``unavailable`` / ``unknown`` states collapse to ``None``; a record
  without any value is not produced. The rain helper (F-28) is read with a millimetre
  unit or without any unit, never with another one (:func:`read_rain_helper_mm`).

Requires a valid HA token (REQ-005). When HA is missing / off the resolver skips
this source and falls back to the next prioritised one (degradation, never a
hard error).
"""

import re
from datetime import UTC, datetime

import structlog

from app.common.datetimes import local_date
from app.common.log_privacy import loggable_error
from app.data_access.external.ha_client import HomeAssistantClient
from app.domain.engines.measured_rain_engine import rain_unit_counts_as_millimetre, rain_value_is_plausible
from app.domain.interfaces.weather_adapter import WeatherAdapter
from app.domain.models.weather import HaSensorMapping, WeatherForecast, WeatherSourceHaConfig
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry

logger = structlog.get_logger(__name__)

#: SEC-003 — a HA entity_id is interpolated into the REST path; only allow the
#: two intended domains with a strict slug so a crafted id cannot reach other
#: routes of the shared HA instance (path injection on the deployment-wide host).
_ENTITY_ID_RE = re.compile(r"^(weather|sensor)\.[a-z0-9_]+$")


#: The weather values of a record; a mode-B record with none of them is not written (F-28).
_VALUE_FIELDS: tuple[str, ...] = (
    "temp_min_c",
    "temp_max_c",
    "precipitation_mm",
    "wind_speed_kmh",
    "wind_gust_kmh",
    "humidity_percent",
)


def _valid_entity(entity_id: str | None, domain: str) -> bool:
    return bool(entity_id) and entity_id.startswith(f"{domain}.") and bool(_ENTITY_ID_RE.match(entity_id))


#: HA ``weather.*`` ``condition`` -> WMO weather code (string). Unknown -> None.
_HA_CONDITION_TO_WMO: dict[str, str] = {
    "sunny": "0",
    "clear-night": "0",
    "partlycloudy": "2",
    "cloudy": "3",
    "fog": "45",
    "hail": "96",
    "lightning": "95",
    "lightning-rainy": "95",
    "pouring": "65",
    "rainy": "61",
    "snowy": "71",
    "snowy-rainy": "66",
    "windy": "1",
    "windy-variant": "1",
    # "exceptional" intentionally unmapped -> None via dict.get
}


def _condition_to_wmo(condition: str | None) -> str | None:
    if not condition:
        return None
    return _HA_CONDITION_TO_WMO.get(condition)


@WeatherAdapterRegistry.register
class HomeAssistantWeatherAdapter(WeatherAdapter):
    """Weather source from a Home Assistant installation (REQ-046 §3.4)."""

    source_name = "ha_weather"
    kind = "home_assistant"
    requires_api_key = False  # reuses the existing HA token, no own secret

    def __init__(self, ha_client: HomeAssistantClient, *, timezone: str = "UTC") -> None:
        self._ha = ha_client
        # F-28 acceptance-4: a mode-B record counts for the site's local calendar day.
        self._timezone = timezone

    async def fetch_daily(
        self, *, latitude: float, longitude: float, config: object | None = None
    ) -> list[WeatherForecast]:
        if not isinstance(config, WeatherSourceHaConfig):
            return []
        if config.mode == "weather_entity":
            if not _valid_entity(config.weather_entity_id, "weather"):
                if config.weather_entity_id:
                    # F-28 acceptance-2: the entity id itself never reaches a log.
                    logger.warning("ha_weather_invalid_entity_id", field="weather_entity_id")
                return []
            return self._from_weather_entity(config.weather_entity_id)
        if config.sensor_mapping is None:
            return []
        return self._from_sensor_mapping(config.sensor_mapping)

    def _from_weather_entity(self, entity_id: str) -> list[WeatherForecast]:
        attrs = self._ha.get_state_attributes(entity_id)
        if not attrs:
            return []
        fetched_at = datetime.now(tz=UTC)
        out: list[WeatherForecast] = []
        for forecast in attrs.get("forecast", []) or []:
            raw_dt = forecast.get("datetime")
            if not raw_dt:
                continue
            try:
                forecast_date = datetime.fromisoformat(raw_dt).date()
            except ValueError:
                continue
            out.append(
                WeatherForecast(
                    site_key="",
                    forecast_date=forecast_date,
                    temp_max_c=_as_float(forecast.get("temperature")),
                    temp_min_c=_as_float(forecast.get("templow")),
                    precipitation_mm=_as_float(forecast.get("precipitation")),
                    wind_speed_kmh=_as_float(forecast.get("wind_speed")),
                    humidity_percent=_as_float(forecast.get("humidity")),
                    weather_code=_condition_to_wmo(forecast.get("condition")),
                    source=self.source_name,
                    fetched_at=fetched_at,
                    data_kind="forecast",
                    is_current_conditions=False,
                )
            )
        return out

    def _from_sensor_mapping(self, mapping: HaSensorMapping) -> list[WeatherForecast]:
        def read(field: str) -> float | None:
            entity_id = getattr(mapping, field)
            if not _valid_entity(entity_id, "sensor"):
                if entity_id:
                    logger.warning("ha_weather_invalid_sensor_id", field=field)
                return None
            state = self._ha.get_state(entity_id)
            if state is None:
                return None
            return state.get("value")

        fetched_at = datetime.now(tz=UTC)
        # Mode B reads bare ``sensor.*`` states, which carry no timestamp of their own,
        # so the record's day is stamped here. Since F-28 it is the site's *local* day
        # (acceptance-4): the measured daily sum is reset by its helper at local midnight
        # and pairs with the forecast record of the same calendar date. Before F-28 this
        # was the UTC day (#858), which let the frost warning see a temperature reading
        # on the UTC ``today`` it filters by. Known consequence for a mapping that also
        # binds temperature (F-28 acceptance-7 makes no promise for such a mapping): on a
        # site west of UTC, from UTC midnight until local midnight the record's date is the
        # UTC day before, so the readers that start their window at the UTC day — the frost
        # summary (``sensor_service`` → ``evaluate_forecast_frost_warning``), the frost
        # early warning and plant frost reason (``frost_forecast``), the season signal —
        # do not see that evening's measured temperature; the widget rows (local day) do.
        # East of UTC the record runs one day ahead of the UTC day for a few hours and is
        # still inside a frost horizon of two or more days.
        precipitation = read_rain_helper_mm(self._ha, mapping.precipitation_entity, field="precipitation_entity")
        record = WeatherForecast(
            site_key="",
            forecast_date=local_date(self._timezone, now=fetched_at),
            temp_min_c=read("temp_min_entity"),
            temp_max_c=read("temp_max_entity") or read("temp_current_entity"),
            precipitation_mm=precipitation,
            wind_speed_kmh=read("wind_speed_entity"),
            wind_gust_kmh=read("wind_gust_entity"),
            humidity_percent=read("humidity_entity"),
            weather_code=None,
            source=self.source_name,
            fetched_at=fetched_at,
            data_kind="observed",
            is_current_conditions=True,
            precipitation_read_at=fetched_at if precipitation is not None else None,
        )
        # F-28 acceptance-5: a record without any value is not written — it would only
        # make the site count as written and push nothing anyone can read.
        if all(getattr(record, name) is None for name in _VALUE_FIELDS):
            return []
        return [record]

    async def health_check(self, *, config: object | None = None) -> bool:
        try:
            records = await self.fetch_daily(latitude=0.0, longitude=0.0, config=config)
        except Exception as exc:  # noqa: BLE001 — probe must never raise outward
            logger.warning("ha_weather_health_check_failed", error=loggable_error(exc))
            return False
        return bool(records)


def read_rain_helper_mm(ha: HomeAssistantClient, entity_id: str | None, *, field: str) -> float | None:
    """The daily rain sum a Home Assistant helper reports, in millimetres — or ``None``.

    F-28 acceptance-5: Home Assistant delivers the unit with every value
    (``unit_of_measurement``). A millimetre unit (``mm``, ``l/m²``, ``l/m2``) and — operator
    decision of 2026-12-10 — no unit at all yield the value as millimetres
    (:func:`rain_unit_counts_as_millimetre`). With another unit, with a non-numeric,
    negative, non-finite or implausibly large state (above
    :data:`~app.domain.engines.measured_rain_engine.MAX_PLAUSIBLE_DAILY_RAIN_MM`, F-28 review I2)
    or for an unknown entity, nothing is read. A
    transport error of Home Assistant propagates (``httpx.HTTPError``), so the caller
    decides whether it skips this helper or the whole source. Never logs the entity id.
    """
    if not _valid_entity(entity_id, "sensor"):
        if entity_id:
            logger.warning("ha_weather_invalid_sensor_id", field=field)
        return None
    state = ha.get_state(str(entity_id))
    if not state:
        return None
    value = state.get("value")
    if value is None or not rain_value_is_plausible(value):
        return None
    if not rain_unit_counts_as_millimetre(state.get("unit")):
        logger.info("ha_weather_rain_unit_not_millimetre", field=field)
        return None
    return float(value)


def _as_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):  # fmt: skip
        return None
