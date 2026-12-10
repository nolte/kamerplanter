"""In-memory ``weather_forecasts`` double for the F-28 task tests.

Keyed like the Arango repository on ``(tenant, site, date, source)``. ``upsert_daily`` keeps an
earlier precipitation with its read time when an ``observed`` record arrives without one, and
``set_precipitation`` changes only the precipitation and its read time — the two rules of
:class:`ArangoWeatherForecastRepository`, which its own unit tests pin against the real class
(``tests/unit/data_access/arango/test_weather_forecast_repository.py``). Every call is
recorded so a test can assert that nothing else was written.
"""

from __future__ import annotations

from datetime import date, datetime

from app.domain.interfaces.weather_forecast_repository import IWeatherForecastRepository
from app.domain.models.weather import WeatherForecast


class InMemoryWeatherForecastRepo(IWeatherForecastRepository):
    def __init__(self, records: list[WeatherForecast] | None = None) -> None:
        self.rows: dict[tuple[str, str, date, str], WeatherForecast] = {}
        self.upserts: list[WeatherForecast] = []
        self.precipitation_writes: list[dict[str, object]] = []
        for record in records or []:
            self.rows[self._key(record)] = record

    @staticmethod
    def _key(record: WeatherForecast) -> tuple[str, str, date, str]:
        return (record.tenant_key, record.site_key, record.forecast_date, record.source)

    def upsert_daily(self, forecast: WeatherForecast) -> WeatherForecast:
        self.upserts.append(forecast)
        existing = self.rows.get(self._key(forecast))
        if (
            existing is not None
            and forecast.data_kind == "observed"
            and forecast.precipitation_mm is None
            and existing.precipitation_mm is not None
        ):
            forecast = forecast.model_copy(
                update={
                    "precipitation_mm": existing.precipitation_mm,
                    "precipitation_read_at": existing.precipitation_read_at or existing.fetched_at,
                }
            )
        self.rows[self._key(forecast)] = forecast
        return forecast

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
        self.precipitation_writes.append(
            {"site_key": site_key, "tenant_key": tenant_key, "forecast_date": forecast_date, "source": source}
        )
        key = (tenant_key, site_key, forecast_date, source)
        existing = self.rows.get(key)
        if existing is not None:
            updated = existing.model_copy(
                update={"precipitation_mm": precipitation_mm, "precipitation_read_at": read_at}
            )
        else:
            updated = WeatherForecast(
                site_key=site_key,
                tenant_key=tenant_key,
                forecast_date=forecast_date,
                source=source,
                fetched_at=read_at,
                data_kind="observed",
                is_current_conditions=is_current_conditions,
                precipitation_mm=precipitation_mm,
                precipitation_read_at=read_at,
            )
        self.rows[key] = updated
        return updated

    def find_by_site(self, site_key: str, tenant_key: str) -> list[WeatherForecast]:
        return sorted(
            (r for (t, s, _d, _src), r in self.rows.items() if t == tenant_key and s == site_key),
            key=lambda r: r.forecast_date,
        )

    def get(self, *, site_key: str, tenant_key: str, day: date, source: str) -> WeatherForecast | None:
        return self.rows.get((tenant_key, site_key, day, source))
