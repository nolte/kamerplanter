"""REQ-037 §4 — response schemas of the water-balance read endpoint (F-31).

The crop-coefficient provenance of a demand record (``kc_used``, ``kc_source``, ``kc_notes``) is deliberately not
part of the answer.
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.common.enums import PlantingRunStatus
from app.domain.calculators.evapotranspiration_calculator import Et0Method, Et0Quality
from app.domain.models.irrigation_demand import BalanceTier, FallbackReason, RainOrigin


class RainInputResponse(BaseModel):
    """One rain amount that went into a day's balance."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"day": "2026-07-06", "amount_mm": 4.2, "origin": "measured", "credited": True}]
        }
    )

    day: date
    amount_mm: float = Field(description="Measured or forecast amount in mm, uncut.")
    origin: RainOrigin = Field(description="`gap`: no value was available, computed with 0 mm.")
    credited: bool = Field(description="Whether rain counts at the run's location (false under glass or a roof).")


class WaterBalanceDayResponse(BaseModel):
    """The balance of one run on one day."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "demand_date": "2026-07-06",
                    "is_lookahead": False,
                    "et0_mm": 4.8,
                    "etc_mm": 5.0,
                    "et_method": "fao56_penman_monteith",
                    "quality": "high",
                    "rain_inputs": [{"day": "2026-07-06", "amount_mm": 4.2, "origin": "measured", "credited": True}],
                    "store_start_mm": 28.8,
                    "store_end_mm": 28.0,
                    "net_demand_mm": 20.0,
                    "recommended_volume_liters": 40.0,
                    "computed_at": "2026-07-06T06:40:03Z",
                }
            ]
        }
    )

    demand_date: date = Field(description="The balance day, a UTC calendar day.")
    is_lookahead: bool = Field(description="True for a following day of the look-ahead.")
    et0_mm: float
    etc_mm: float
    et_method: Et0Method
    quality: Et0Quality
    rain_inputs: list[RainInputResponse] = Field(
        description="One entry in the store path; up to two (previous day, current day) in the fallback."
    )
    store_start_mm: float | None = Field(description="Store level at the start of the day; null in the fallback.")
    store_end_mm: float | None = Field(description="Store level at the end of the day; null in the fallback.")
    net_demand_mm: float = Field(description="Net irrigation demand in mm, never negative.")
    recommended_volume_liters: float
    computed_at: datetime | None


class RunWaterBalanceResponse(BaseModel):
    """The balance of one planting run: today, then the following days."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "run_key": "4711",
                    "run_name": "Tomaten 2026",
                    "run_status": "active",
                    "location_key": "815",
                    "location_name": "Hochbeet Süd",
                    "balance_tier": "fallback",
                    "fallback_reason": "vessel",
                    "capacity_mm": None,
                    "days": [
                        {
                            "demand_date": "2026-07-06",
                            "is_lookahead": False,
                            "et0_mm": 4.8,
                            "etc_mm": 5.0,
                            "et_method": "hargreaves",
                            "quality": "medium",
                            "rain_inputs": [],
                            "store_start_mm": None,
                            "store_end_mm": None,
                            "net_demand_mm": 5.0,
                            "recommended_volume_liters": 10.0,
                            "computed_at": "2026-07-06T06:40:03Z",
                        }
                    ],
                }
            ]
        }
    )

    run_key: str
    run_name: str
    run_status: PlantingRunStatus
    location_key: str | None
    location_name: str | None
    balance_tier: BalanceTier | None = Field(description="Tier of the capacity chain; `fallback` keeps no store.")
    fallback_reason: FallbackReason | None = Field(description="The one reason of a fallback; null with a store.")
    capacity_mm: float | None = Field(description="Store capacity in mm; null in the fallback.")
    days: list[WaterBalanceDayResponse]


class PreviousDayRainResponse(BaseModel):
    """Measured and forecast rain of the site's last completed local day; a missing value is null."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "day": "2026-07-05",
                    "measured_mm": 0.0,
                    "measured_source": "ha_weather",
                    "forecast_mm": 20.0,
                    "forecast_source": "open-meteo",
                    "forecast_fetched_at": "2026-07-05T18:00:04Z",
                }
            ]
        }
    )

    day: date
    measured_mm: float | None
    measured_source: str | None
    forecast_mm: float | None = Field(description="The amount in the last stored state of that day's forecast.")
    forecast_source: str | None
    forecast_fetched_at: datetime | None = Field(description="When that forecast state was fetched (UTC).")


class SiteWaterBalanceResponse(BaseModel):
    """The water balance of a site. ``runs`` is empty when no run has a demand record of today."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "site_key": "42",
                    "timezone": "Europe/Berlin",
                    "today": "2026-07-06",
                    "runs": [],
                    "previous_day": {
                        "day": "2026-07-05",
                        "measured_mm": 0.0,
                        "measured_source": "ha_weather",
                        "forecast_mm": 20.0,
                        "forecast_source": "open-meteo",
                        "forecast_fetched_at": "2026-07-05T18:00:04Z",
                    },
                }
            ]
        }
    )

    site_key: str
    timezone: str = Field(description="IANA time zone of the site.")
    today: date = Field(description="The balance day the answer starts at, a UTC calendar day.")
    runs: list[RunWaterBalanceResponse]
    previous_day: PreviousDayRainResponse
