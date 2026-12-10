"""REQ-046 — ArangoDB repository for ``:WeatherForecast`` records."""

from datetime import date, datetime

from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.interfaces.weather_forecast_repository import IWeatherForecastRepository
from app.domain.models.weather import WeatherForecast

#: What a stored document without ``data_kind`` (written before REQ-046) is: the model default.
_LEGACY_DATA_KIND: str = WeatherForecast.model_fields["data_kind"].default


class ArangoWeatherForecastRepository(BaseArangoRepository[WeatherForecast], IWeatherForecastRepository):
    """REQ-046 §2 — ``weather_forecasts`` repository (tenant-scoped)."""

    _model_cls = WeatherForecast
    is_tenant_scoped = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.WEATHER_FORECASTS)

    def upsert_daily(self, forecast: WeatherForecast) -> WeatherForecast:
        """Idempotent on ``(site_key, forecast_date, source, data_kind)`` within a tenant.

        ``data_kind`` is part of the identity (F-28 review H1): a Home Assistant weather entity
        (mode A, ``forecast``) and a sensor mapping (mode B, ``observed``) both write
        ``source="ha_weather"``, and the forecast of a day and its measurement are two records —
        never one merged record whose temperatures, rain and read time come from both.

        On the first insert the ``has_forecast`` edge (site → forecast) is
        persisted; subsequent updates of the same record do not duplicate it.

        F-28 acceptance-5: an ``observed`` record that arrives without a
        precipitation (its rain helper had no value, no millimetre unit, or HA did
        not answer for it) keeps the sum an earlier read of the day stored, **with
        that read's time** — so the 6-hour rule still measures the old read.
        """
        existing = self._find_existing(forecast)
        if existing is not None and existing.key:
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
            return super().update(existing.key, forecast)
        return self._create_with_edge(forecast)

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
        """Write only the precipitation and its read time of one ``observed`` record (F-28 acceptance-8).

        Only the ``observed`` record of the day is touched; a ``forecast`` record of the same
        source (a Home Assistant weather entity) keeps its own rain (review H1).

        Every other field of an existing record (a temperature from a mapping with
        temperature, ``fetched_at``) stays as the last fetch wrote it — a partial
        update, not the whole-document rewrite of :meth:`upsert_daily`. A missing
        record is created with the precipitation alone.
        """
        probe = WeatherForecast(
            site_key=site_key,
            tenant_key=tenant_key,
            forecast_date=forecast_date,
            source=source,
            fetched_at=read_at,
            data_kind="observed",
        )
        rain_only = probe.model_copy(
            update={
                "precipitation_mm": precipitation_mm,
                "precipitation_read_at": read_at,
                "is_current_conditions": is_current_conditions,
            }
        )
        existing = self._find_existing(probe)
        if existing is not None and existing.key:
            # Serialised like a full write, so the stored instant has the same shape.
            serialised = self._to_doc(rain_only)
            return self.update_fields(
                existing.key, {field: serialised[field] for field in ("precipitation_mm", "precipitation_read_at")}
            )
        return self._create_with_edge(rain_only)

    def _create_with_edge(self, forecast: WeatherForecast) -> WeatherForecast:
        created = super().create(forecast)
        if forecast.site_key and created.key:
            from_id = f"{col.SITES}/{forecast.site_key}"
            to_id = f"{col.WEATHER_FORECASTS}/{created.key}"
            self.create_edge(col.HAS_FORECAST, from_id, to_id)
        return created

    def _find_existing(self, forecast: WeatherForecast) -> WeatherForecast | None:
        """The stored record of the same ``(tenant, site, date, source, data_kind)``, or ``None``.

        A document written before REQ-046 carries no ``data_kind``; it reads as the model default
        ``forecast`` and is matched as one (``NOT_NULL``), so the next fetch updates it instead of
        inserting a duplicate beside it. The existing ``(site_key, forecast_date, source)``
        persistent index still narrows the scan to at most one record per kind.
        """
        query = """
        FOR f IN @@collection
          FILTER f.site_key == @site_key
             AND f.forecast_date == @forecast_date
             AND f.source == @source
             AND f.tenant_key == @tenant_key
             AND NOT_NULL(f.data_kind, @default_data_kind) == @data_kind
          LIMIT 1
          RETURN f
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@collection": col.WEATHER_FORECASTS,
                "site_key": forecast.site_key,
                "forecast_date": forecast.forecast_date.isoformat(),
                "source": forecast.source,
                "tenant_key": forecast.tenant_key,
                "data_kind": forecast.data_kind,
                "default_data_kind": _LEGACY_DATA_KIND,
            },
        )
        docs = [WeatherForecast(**self._from_doc(doc)) for doc in cursor]
        return docs[0] if docs else None

    def find_by_site(self, site_key: str, tenant_key: str) -> list[WeatherForecast]:
        query = """
        FOR f IN @@collection
          FILTER f.site_key == @site_key AND f.tenant_key == @tenant_key
          SORT f.forecast_date ASC
          RETURN f
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@collection": col.WEATHER_FORECASTS,
                "site_key": site_key,
                "tenant_key": tenant_key,
            },
        )
        return [WeatherForecast(**self._from_doc(doc)) for doc in cursor]
