"""In-memory ``weather_forecasts`` double for the F-28 task tests.

Keyed like the Arango repository on ``(tenant, site, date, source, data_kind)`` — a Home
Assistant weather entity's forecast and a sensor mapping's measurement of the same day are two
records although both carry ``source="ha_weather"`` (review H1).

``upsert_daily`` **merges** like the real repository: ``BaseArangoRepository.update`` dumps the
model with ``exclude_none=True`` and ArangoDB merges the patch, so a field the new record leaves
``None`` keeps its stored value. On top of that, an ``observed`` record arriving without a
precipitation keeps the stored one **with its read time** (``precipitation_read_at``, else the
stored ``fetched_at`` for a legacy record). ``set_precipitation`` changes only the precipitation
and its read time of the ``observed`` record. Both rules are pinned against the real class in
``tests/unit/data_access/arango/test_weather_forecast_repository.py``. Every call is recorded so a
test can assert that nothing else was written.
"""

from __future__ import annotations

from datetime import date, datetime

from app.domain.interfaces.weather_forecast_repository import IWeatherForecastRepository
from app.domain.models.weather import WeatherForecast

RowKey = tuple[str, str, date, str, str]


class InMemoryWeatherForecastRepo(IWeatherForecastRepository):
    def __init__(self, records: list[WeatherForecast] | None = None) -> None:
        self.rows: dict[RowKey, WeatherForecast] = {}
        self.upserts: list[WeatherForecast] = []
        self.precipitation_writes: list[dict[str, object]] = []
        for record in records or []:
            self.put(record)

    @staticmethod
    def _key(record: WeatherForecast) -> RowKey:
        return (record.tenant_key, record.site_key, record.forecast_date, record.source, record.data_kind)

    def put(self, record: WeatherForecast) -> None:
        """Store *record* as it is (a test's arrangement), replacing one of the same identity."""
        self.rows[self._key(record)] = record

    def upsert_daily(self, forecast: WeatherForecast) -> WeatherForecast:
        self.upserts.append(forecast)
        existing = self.rows.get(self._key(forecast))
        if existing is None:
            self.rows[self._key(forecast)] = forecast
            return forecast
        if (
            forecast.data_kind == "observed"
            and forecast.precipitation_mm is None
            and existing.precipitation_mm is not None
        ):
            forecast = forecast.model_copy(
                update={
                    "precipitation_mm": existing.precipitation_mm,
                    "precipitation_read_at": existing.precipitation_read_at or existing.fetched_at,
                }
            )
        merged = existing.model_copy(update=forecast.model_dump(exclude_none=True, exclude={"key"}))
        self.rows[self._key(merged)] = merged
        return merged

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
        key: RowKey = (tenant_key, site_key, forecast_date, source, "observed")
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
            (r for (t, s, *_rest), r in self.rows.items() if t == tenant_key and s == site_key),
            key=lambda r: r.forecast_date,
        )

    def get(
        self, *, site_key: str, tenant_key: str, day: date, source: str, data_kind: str | None = None
    ) -> WeatherForecast | None:
        """The record of the identity; without *data_kind* the only one of the day and source.

        Raises:
            AssertionError: *data_kind* is omitted and the day and source carry records of
                several kinds — the test must say which one it means.
        """
        if data_kind is not None:
            return self.rows.get((tenant_key, site_key, day, source, data_kind))
        matches = [
            r for (t, s, d, src, _kind), r in self.rows.items() if (t, s, d, src) == (tenant_key, site_key, day, source)
        ]
        assert len(matches) <= 1, f"{len(matches)} records of {source} on {day}: name the data_kind"
        return matches[0] if matches else None
