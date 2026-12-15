"""REQ-046 §4.3 — request/response schemas for the weather-source API.

Three model families are deliberately kept apart (D1, AC-8):

* **Request** schemas carry the OpenWeatherMap key as **plaintext** input
  (:class:`WeatherSourcePublicConfigRequest.api_key`). They are FastAPI body
  models, so malformed payloads produce ``422`` (never a raw
  ``pydantic.ValidationError`` bubbling up as ``500``).
* The **storage** model is :class:`app.domain.models.weather.WeatherSourceConfig`
  (holds the Fernet **ciphertext** in ``api_key_ref``); never exposed here.
* **Response** schemas are **masked** — a public source only reports
  ``api_key_set: bool`` and never the plaintext or the ciphertext.
"""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.models.weather import HaWeatherMode, WeatherSourceKind

# SEC-003/SEC-004: HA entity ids are interpolated into the HA REST path, so bound
# them to the intended domain + a strict slug (empty string = unmapped) and cap
# their length. Defense-in-depth alongside the adapter-level guard.
SensorEntityId = Annotated[str | None, Field(default=None, max_length=255, pattern=r"^(sensor\.[a-z0-9_]+)?$")]
WeatherEntityId = Annotated[str | None, Field(default=None, max_length=255, pattern=r"^(weather\.[a-z0-9_]+)?$")]

# ── Request schemas (plaintext in) ────────────────────────────────────────


class HaSensorMappingRequest(BaseModel):
    """HA ``sensor.*`` field mapping (all optional, unmapped stays ``None``).

    ``precipitation_yesterday_entity`` ("Regen gestern", F-28 acceptance-8) is bound only
    together with ``precipitation_entity`` ("Regen heute"); alone it is a 422.
    """

    temp_min_entity: SensorEntityId = None
    temp_max_entity: SensorEntityId = None
    temp_current_entity: SensorEntityId = None
    humidity_entity: SensorEntityId = None
    precipitation_entity: SensorEntityId = None
    wind_speed_entity: SensorEntityId = None
    wind_gust_entity: SensorEntityId = None
    pressure_entity: SensorEntityId = None
    precipitation_yesterday_entity: SensorEntityId = None

    @model_validator(mode="after")
    def _yesterday_only_with_today(self) -> HaSensorMappingRequest:
        if self.precipitation_yesterday_entity and not self.precipitation_entity:
            raise ValueError("'precipitation_yesterday_entity' can only be bound together with 'precipitation_entity'.")
        return self


class WeatherSourceHaConfigRequest(BaseModel):
    """Home-Assistant source configuration (mode A / mode B)."""

    mode: HaWeatherMode
    weather_entity_id: WeatherEntityId = None
    sensor_mapping: HaSensorMappingRequest | None = None


class WeatherSourcePublicConfigRequest(BaseModel):
    """Public-service source configuration.

    ``api_key`` is the **plaintext** OpenWeatherMap key as typed by the user. An
    empty / ``None`` / masked value means "unchanged" — the service keeps the
    previously stored ciphertext (see :meth:`WeatherSourceService.save_config`).
    """

    api_key: str | None = None
    units_hint: str | None = None


class WeatherSourceEntryRequest(BaseModel):
    """One prioritised source entry in the request body.

    ``public_config`` / ``ha_config`` are explicit (rather than a discriminated
    union) so the frontend can populate exactly the branch matching ``kind``.
    """

    source_name: str
    kind: WeatherSourceKind
    enabled: bool = True
    public_config: WeatherSourcePublicConfigRequest | None = None
    ha_config: WeatherSourceHaConfigRequest | None = None


class WeatherSourceConfigRequest(BaseModel):
    """PUT body — the full prioritised source list for a site."""

    enabled: bool = True
    # SEC-004: cap the priority list (well above the number of registered sources).
    sources: list[WeatherSourceEntryRequest] = Field(default_factory=list, max_length=16)


# ── Response schemas (masked out) ─────────────────────────────────────────


class HaSensorMappingResponse(BaseModel):
    temp_min_entity: str | None = None
    temp_max_entity: str | None = None
    temp_current_entity: str | None = None
    humidity_entity: str | None = None
    precipitation_entity: str | None = None
    wind_speed_entity: str | None = None
    wind_gust_entity: str | None = None
    pressure_entity: str | None = None
    precipitation_yesterday_entity: str | None = None


class WeatherSourceHaConfigResponse(BaseModel):
    mode: HaWeatherMode
    weather_entity_id: str | None = None
    sensor_mapping: HaSensorMappingResponse | None = None
    #: F-28 acceptance-9 — the bound fields whose entity is not released for the tenant
    #: ("Freigabe fehlt"), e.g. ``sensor_mapping.precipitation_entity``. Field names only:
    #: it says nothing about an entity beyond the ids this response already carries.
    ungranted_fields: list[str] = Field(default_factory=list)


class WeatherSourcePublicConfigResponse(BaseModel):
    """Masked public config — ``api_key_set`` replaces the secret (AC-8)."""

    api_key_set: bool = False
    units_hint: str | None = None


class WeatherSourceEntryResponse(BaseModel):
    source_name: str
    kind: WeatherSourceKind
    enabled: bool = True
    public_config: WeatherSourcePublicConfigResponse | None = None
    ha_config: WeatherSourceHaConfigResponse | None = None


class WeatherSourceHintResponse(BaseModel):
    """A non-blocking finding of the save about one bound rain helper (F-28 acceptance-2).

    ``code``: ``unit_missing_counts_as_millimetre`` — Home Assistant delivers the entity
    without a unit; the binding is kept and its value counts as millimetres (operator
    decision of 2026-12-10). ``unit_not_determinable`` — the unit could not be checked (no
    Home Assistant client, Home Assistant not reachable, entity unknown there); the binding
    is kept, and a later read writes nothing while the helper reports another unit.
    ``device_class_not_precipitation`` — the entity has no or another ``device_class``.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"source_index": 0, "field": "sensor_mapping.precipitation_entity", "code": "unit_not_determinable"}
            ]
        }
    )

    source_index: int
    field: str
    code: str


class WeatherSourceConfigResponse(BaseModel):
    site_key: str
    enabled: bool = True
    sources: list[WeatherSourceEntryResponse] = Field(default_factory=list)
    updated_at: datetime | None = None
    updated_by: str = ""
    #: Only on the response of a save (PUT); empty on a read.
    hints: list[WeatherSourceHintResponse] = Field(default_factory=list)


# ── Available sources ─────────────────────────────────────────────────────


class AvailableSourceItem(BaseModel):
    source_name: str
    kind: str
    requires_api_key: bool = False


class AvailableSourcesResponse(BaseModel):
    sources: list[AvailableSourceItem] = Field(default_factory=list)
    ha_token_set: bool = False


# ── Connection test ───────────────────────────────────────────────────────


class WeatherTestPreviewItem(BaseModel):
    forecast_date: date
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    precipitation_mm: float | None = None
    wind_speed_kmh: float | None = None
    humidity_percent: float | None = None
    source: str
    data_kind: str
    is_current_conditions: bool = False


class WeatherTestResponse(BaseModel):
    reachable: bool
    preview: list[WeatherTestPreviewItem] = Field(default_factory=list)
    error: str | None = None


# ── Forecast read (Issue #392 — dashboard WeatherForecastWidget) ───────────


class SiteWeatherForecastDay(BaseModel):
    """One in-horizon daily forecast row for the per-site forecast widget.

    Carries the REQ-046 provenance (``source`` / ``data_kind``) so the frontend
    can render the ``WeatherProvenanceBadge``.
    """

    forecast_date: date
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    precipitation_mm: float | None = None
    #: F-28 — where the row's rain comes from (a measurement beside the forecast, or the
    #: forecast); ``None`` when the row has no rain value.
    precipitation_source: str | None = None
    precipitation_data_kind: str | None = None
    wind_speed_kmh: float | None = None
    humidity_percent: float | None = None
    weather_code: str | None = None
    source: str
    data_kind: str = "forecast"


class SiteWeatherForecastResponse(BaseModel):
    """Per-site weather forecast plus the proactive frost early-warning summary.

    Graceful: when no forecast source is available (no coordinates,
    ``weather_enabled`` off, or no persisted record) ``forecasts`` is empty and
    every ``forecast_*`` summary field is ``None`` — never a 500.
    """

    site_key: str
    forecasts: list[SiteWeatherForecastDay] = Field(default_factory=list)
    forecast_frost_warning: bool | None = None
    forecast_min_temperature: float | None = None
    forecast_expected_date: date | None = None
    forecast_source: str | None = None


# ── Climate normals (REQ-041 — "Klima am Standort") ────────────────────────


class ClimateNormalResponse(BaseModel):
    """One long-term climate-normal record for a site (one per source).

    Carries the twelve monthly averages plus the annual aggregates and the
    attribution string of the producing source (CC-BY visibility, REQ-041 licence
    gate). Empty ``monthly_*`` lists mean the source did not report that series.
    """

    source: str
    attribution: str
    period_start_year: int | None = None
    period_end_year: int | None = None
    monthly_temp_min_c: list[float] = Field(default_factory=list)
    monthly_temp_max_c: list[float] = Field(default_factory=list)
    monthly_temp_avg_c: list[float] = Field(default_factory=list)
    monthly_precip_mm: list[float] = Field(default_factory=list)
    monthly_solar_mj_m2: list[float] = Field(default_factory=list)
    coldest_month_min_c: float | None = None
    annual_temp_avg_c: float | None = None
    annual_precip_mm: float | None = None
    fetched_at: datetime


class SiteClimateResponse(BaseModel):
    """Per-site climate-normal payload for the "Klima am Standort" section.

    Graceful: an empty ``normals`` list means no source has populated climate
    normals for the site yet (fetch beat pending) — never a ``500``.
    """

    site_key: str
    normals: list[ClimateNormalResponse] = Field(default_factory=list)


# ── HA entity pickers ─────────────────────────────────────────────────────


class HaEntityItem(BaseModel):
    entity_id: str
    friendly_name: str
    state: str | None = None
    unit_of_measurement: str | None = None
    device_class: str | None = None
