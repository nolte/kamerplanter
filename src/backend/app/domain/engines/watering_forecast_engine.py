"""Pure domain engine for projecting future watering dates from a CareProfile."""

from datetime import date

from pydantic import BaseModel, Field

from app.domain.engines.care_reminder_engine import watering_interval_days, winter_care_stops_watering
from app.domain.engines.recurrence_engine import RecurrenceEngine
from app.domain.engines.season_state_engine import is_calendar_winter
from app.domain.engines.watering_interval_resolver import NO_PHASE, PhaseWatering, resolve_watering_interval
from app.domain.models.care_reminder import CareProfile


class PhaseInterval(BaseModel):
    """A time span in one phase, with what the phase and the species say about the interval (#3465)."""

    phase_name: str
    start_date: date
    end_date: date
    #: The value of the phase itself.
    interval_days: int | None = Field(default=None, ge=1, le=90)
    #: The value of the cultivar or species for this phase.
    species_days: int | None = None
    #: The general value of their watering guide.
    guide_days: int | None = None

    @property
    def watering(self) -> PhaseWatering:
        return PhaseWatering(
            self.phase_name,
            species_days=self.species_days,
            phase_days=self.interval_days,
            guide_days=self.guide_days,
        )


def phase_on(day: date, phase_intervals: list[PhaseInterval] | None) -> PhaseWatering:
    """What the phase of *day* says about the interval; nothing on a day outside every span."""
    return next((pi.watering for pi in phase_intervals or [] if pi.start_date <= day <= pi.end_date), NO_PHASE)


class WateringForecastEngine:
    """Generate projected watering dates within a date range.

    Uses the CareProfile interval with seasonal/winter adjustments
    to project forward from the last watering confirmation.

    ``phase_intervals`` says which phase the plant is in on which day; which source then decides is the rule of
    the reminder itself (:mod:`app.domain.engines.watering_interval_resolver`).
    """

    def generate_forecast(
        self,
        profile: CareProfile,
        last_watering_date: date,
        forecast_start: date,
        forecast_end: date,
        hemisphere: str = "north",
        phase_intervals: list[PhaseInterval] | None = None,
        winter_care_until: date = date.max,
    ) -> list[date]:
        """Generate projected watering dates within the date range.

        Active winter care of the profile (REQ-047 §3.5) governs the days before ``winter_care_until`` the way it
        governs the reminder: its setting is the interval, and ``none`` names no day.
        """
        if forecast_start > forecast_end:
            return []

        dates: list[date] = []
        current = last_watering_date

        # Walk forward from last watering until we pass forecast_end
        max_iterations = 500  # safety cap
        for _ in range(max_iterations):
            interval = self._interval_for_date(
                profile,
                current,
                hemisphere,
                phase_intervals,
                winter_care=current < winter_care_until,
            )
            current = RecurrenceEngine.after_interval(current, interval)

            if current > forecast_end:
                break
            if current < winter_care_until and winter_care_stops_watering(profile):
                continue
            if current >= forecast_start:
                dates.append(current)

        return dates

    @staticmethod
    def _interval_for_date(
        profile: CareProfile,
        ref_date: date,
        hemisphere: str,
        phase_intervals: list[PhaseInterval] | None = None,
        *,
        winter_care: bool = False,
    ) -> int:
        """Get the watering interval applicable at a given date.

        Winter multiplier, or the winter care setting, is applied to the resolved interval; where winter care
        stops the watering, the base keeps the walk going and the caller leaves the day out.
        """
        base = resolve_watering_interval(profile, phase_on(ref_date, phase_intervals))
        is_winter = is_calendar_winter(ref_date.month, hemisphere)
        return watering_interval_days(profile, base, is_winter=is_winter, winter_care=winter_care) or base
