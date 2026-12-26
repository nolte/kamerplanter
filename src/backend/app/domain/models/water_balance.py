"""REQ-037 §4 — read models of a site's water balance (F-31).

Nothing here is stored: the values are the irrigation-demand records of today and the following days, grouped by
planting run, beside the measured and the forecast rain of the site's last completed day.
"""

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.common.enums import PlantingRunStatus
from app.domain.models.irrigation_demand import IrrigationDemand


class CompletedDayRain(BaseModel):
    """Measured and forecast rain of one completed local day of a site.

    A side without a value is ``None`` in all of its fields. ``forecast_fetched_at`` is the instant (UTC) of the
    fetch the stored forecast amount comes from.
    """

    day: date
    measured_mm: float | None = None
    measured_source: str | None = None
    forecast_mm: float | None = None
    forecast_source: str | None = None
    forecast_fetched_at: datetime | None = None


class RunWaterBalance(BaseModel):
    """The balance of one planting run: today's record first, then the following days of the look-ahead."""

    run_key: str
    run_name: str
    run_status: PlantingRunStatus
    location_key: str | None = None
    location_name: str | None = None
    #: Never empty; ``days[0]`` is today's actual record. A run in the fallback has only that one.
    days: list[IrrigationDemand] = Field(min_length=1)


class SiteWaterBalance(BaseModel):
    """The water balance of a site as the site detail page shows it."""

    site_key: str
    timezone: str
    #: The balance day: a UTC calendar day (REQ-037 §2.2).
    today: date
    runs: list[RunWaterBalance] = Field(default_factory=list)
    #: The site's last completed **local** day.
    previous_day: CompletedDayRain
