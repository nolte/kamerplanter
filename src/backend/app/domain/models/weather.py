"""REQ-046 — Weather data-source domain models (foundation).

This module is the SSOT for the shared weather-source infrastructure introduced
by REQ-046:

* :class:`WeatherForecast` — the result records produced by every weather
  adapter (public services or Home Assistant). Extends the REQ-005 base model
  with the additive provenance fields ``data_kind`` / ``is_current_conditions``.
* :class:`ClimateNormal` — a *minimal* foundation model; REQ-041 (NASA POWER)
  owns and extends the full climate-normal schema.
* The user-facing configuration models (:class:`WeatherSourceConfig` and its
  embedded entries) that let a grower choose, per site, whether weather data
  comes from a public service or from Home Assistant sensors (REQ-046 §2).
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

#: Provenance classification of a weather record (REQ-046 §2.3).
WeatherDataKind = Literal["forecast", "observed", "reanalysis"]

#: Coarse class of a weather source, used for UI switching / config
#: discrimination (REQ-046 §2.2).
WeatherSourceKind = Literal["public", "home_assistant"]

#: The two confirmed Home Assistant operating modes (REQ-046 §2.2).
HaWeatherMode = Literal["weather_entity", "sensor_mapping"]


class WeatherForecast(BaseModel):
    """Daily weather record produced by a :class:`WeatherAdapter`.

    Collection ``weather_forecasts`` (REQ-005 §2). All numeric weather fields
    are optional: Home Assistant sensor mapping leaves unmapped fields as
    ``None``, and ``unavailable``/``unknown`` HA states also collapse to
    ``None``.
    """

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    site_key: str
    forecast_date: date
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    precipitation_mm: float | None = None
    wind_speed_kmh: float | None = None
    wind_gust_kmh: float | None = None
    humidity_percent: float | None = None
    weather_code: str | None = None
    source: str
    fetched_at: datetime
    # ── REQ-046 additive provenance (defaults keep legacy records valid) ──
    data_kind: WeatherDataKind = "forecast"
    is_current_conditions: bool = False
    #: Populated by the REQ-041 (NASA POWER) adapter; declared here only as an
    #: additive field on the shared result model.
    solar_radiation_mj_m2: float | None = None
    #: F-28 — when ``precipitation_mm`` of an ``observed`` record was read from its
    #: Home Assistant helper. The 6-hour freshness rule measures here, not at
    #: ``fetched_at``: the morning read changes only the precipitation and this
    #: instant, and a fetch whose rain read fails keeps an earlier sum with its own
    #: read time. ``None`` on legacy records (the rule then falls back to ``fetched_at``).
    precipitation_read_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @property
    def is_daily_forecast(self) -> bool:
        """Whether this stored record is a forecast of a day — the only kind a prediction may read.

        A plain property (not a computed field), so it is never persisted or dumped.
        Both consumers that claim a prediction read this one predicate:

        * REQ-046 §3.6 / AC-10 (Issue #3258) — the proactive frost early warning. A
          current reading (``is_current_conditions``, what a Home Assistant sensor
          mapping writes) is one measured instant, not a daily minimum. Read at noon it
          would call a frost night frost-free; read at night it would announce as
          "expected" what is already there. The reactive frost warning is the place for
          a measured temperature.
        * REQ-047 §1 / AC-30 (Issue #3275) — the live tier of the season signal.

        A reanalysis record (REQ-041, NASA POWER) describes the past and is no forecast
        either. The kind is an allow-list (``forecast`` only) rather than a list of the
        kinds known today, so an ``observed`` record without the flag stays out as well.
        """
        return self.data_kind == "forecast" and not self.is_current_conditions


class ClimateNormal(BaseModel):
    """Long-term monthly climate normals for a site (REQ-041 §2.2).

    REQ-046 introduced the minimal foundation (``monthly_temp_min_c`` /
    ``monthly_temp_max_c`` / ``coldest_month_min_c``) so the adapter contract
    (``fetch_climate_normals``) could compile; REQ-041 (NASA POWER) owns the full
    schema and extends it here **additively** — every REQ-041 field carries a
    default so existing REQ-046 records stay valid and no migration backfill is
    required.

    All ``monthly_*`` lists hold twelve values (January … December) once a source
    has populated them; the coarse foundation lists may be empty for a record that
    predates a fully-populating adapter.
    """

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    site_key: str
    source: str
    fetched_at: datetime
    monthly_temp_min_c: list[float] = Field(default_factory=list)
    monthly_temp_max_c: list[float] = Field(default_factory=list)
    coldest_month_min_c: float | None = None
    # ── REQ-041 additive full schema (defaults keep REQ-046 records valid) ──
    #: Stable business id (``<site_key>:<source>``) so a record is addressable
    #: independent of the ArangoDB ``_key``.
    climate_normal_id: str = ""
    #: The reanalysis reference period the normals were averaged over (e.g.
    #: 2001–2020 for NASA POWER), or ``None`` when the source does not report it.
    period_start_year: int | None = None
    period_end_year: int | None = None
    monthly_temp_avg_c: list[float] = Field(default_factory=list)
    monthly_precip_mm: list[float] = Field(default_factory=list)
    monthly_solar_mj_m2: list[float] = Field(default_factory=list)
    annual_temp_avg_c: float | None = None
    annual_precip_mm: float | None = None

    model_config = {"populate_by_name": True}


class HaSensorMapping(BaseModel):
    """Mapping of individual Home Assistant ``sensor.*`` entities onto the
    :class:`WeatherForecast` fields (REQ-046 §2.2). All optional — unmapped
    fields stay ``None``.
    """

    temp_min_entity: str | None = None
    temp_max_entity: str | None = None
    temp_current_entity: str | None = None
    humidity_entity: str | None = None
    precipitation_entity: str | None = None
    wind_speed_entity: str | None = None
    wind_gust_entity: str | None = None
    pressure_entity: str | None = None
    #: F-28 acceptance-8 — the helper holding the closed previous local day's rain
    #: sum ("Regen gestern"), read only by the morning read step. Bound only together
    #: with ``precipitation_entity``. Optional, so stored configurations and tenant
    #: archives without it stay valid.
    precipitation_yesterday_entity: str | None = None


#: The mapping fields that name a rain helper: both carry a daily sum in millimetres (F-28).
RAIN_HELPER_FIELDS: tuple[str, ...] = ("precipitation_entity", "precipitation_yesterday_entity")


class WeatherSourceHaConfig(BaseModel):
    """Home-Assistant-specific configuration of a weather source (REQ-046 §2.2)."""

    mode: HaWeatherMode
    weather_entity_id: str | None = None
    sensor_mapping: HaSensorMapping | None = None


class WeatherSourcePublicConfig(BaseModel):
    """Public-service-specific configuration of a weather source (REQ-046 §2.2).

    ``api_key_ref`` references a Fernet-encrypted secret (REQ-023) — never the
    plaintext key. ``None`` for key-free services (DWD / Open-Meteo).
    """

    api_key_ref: str | None = None
    units_hint: str | None = None


class WeatherSourceEntry(BaseModel):
    """One prioritised weather source of a site (REQ-046 §2.2, embedded).

    The ``config`` union is discriminated at use-time by ``kind`` /
    ``source_name``; the two config models have disjoint fields, so Pydantic v2
    smart-union resolution is sufficient (no formal discriminator needed).
    """

    source_name: str
    kind: WeatherSourceKind
    enabled: bool = True
    config: WeatherSourcePublicConfig | WeatherSourceHaConfig | None = None


class WeatherSourceConfig(BaseModel):
    """Per-site user configuration of weather data sources (REQ-046 §2.1).

    Collection ``weather_source_configs`` (1:1 per site). Tenant-scoped: inherits
    ``tenant_key`` from the owning site (REQ-024). ``sources`` is an ordered
    priority list — index 0 has the highest priority.
    """

    key: str | None = Field(default=None, alias="_key")
    weather_source_config_id: str = ""
    site_key: str
    tenant_key: str = ""
    enabled: bool = True
    sources: list[WeatherSourceEntry] = Field(default_factory=list)
    updated_at: datetime | None = None
    updated_by: str = ""

    model_config = {"populate_by_name": True}
