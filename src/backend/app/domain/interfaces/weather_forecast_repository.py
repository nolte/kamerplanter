"""REQ-046 — ``:WeatherForecast`` repository interface."""

from abc import ABC, abstractmethod
from datetime import date, datetime

from app.domain.models.weather import WeatherForecast


class IWeatherForecastRepository(ABC):
    @abstractmethod
    def upsert_daily(self, forecast: WeatherForecast) -> WeatherForecast:
        """Idempotently persist one daily record on ``(site_key, forecast_date,
        source, data_kind)`` — updates the existing record or inserts a new one. A
        stored record without ``data_kind`` counts as ``forecast``."""

    @abstractmethod
    def set_precipitation(
        self,
        *,
        site_key: str,
        tenant_key: str,
        forecast_date: date,
        source: str,
        precipitation_mm: float,
        read_at: datetime,
        is_current_conditions: bool,
    ) -> WeatherForecast:
        """Write only the precipitation and its read time of the ``observed`` record of
        ``(site_key, forecast_date, source)``; create it with the precipitation alone when
        absent (F-28 acceptance-8)."""

    @abstractmethod
    def find_by_site(self, site_key: str, tenant_key: str) -> list[WeatherForecast]: ...
