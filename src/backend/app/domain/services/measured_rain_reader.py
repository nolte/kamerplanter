"""F-28 acceptance-8 — the morning read of a site's Home Assistant rain helpers.

A step of its own, separately callable (Celery task
``app.tasks.weather_tasks.read_measured_rain``): it reads the two rain helpers of a site's
weather source and writes **only** the precipitation and its read time of the ``observed``
records — never a forecast, never any other value:

* "Regen gestern" (``precipitation_yesterday_entity``) holds the closed previous local day's
  sum. Its value replaces the sum the day's last fetch read, so rain that fell after that fetch
  counts.
* "Regen heute" (``precipitation_entity``) is read alongside, so this morning's sum is fresh for
  the 6-hour rule of the demand.

A helper whose entity is not granted to the site's tenant is not read (MT-015, the same rule as
the fetch). A missing value, a unit other than millimetres (``read_rain_helper_mm``; a helper
without any unit counts as millimetres, operator decision of 2026-12-10) or an unreachable Home
Assistant leaves that helper's record as it was. Whether anything runs after
this step (demand, deferral, dispatch) is not decided here — the chain is F-30's.

Source code is English only (NFR-003); no entity id reaches a log.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

import httpx
import structlog

from app.common.datetimes import local_date
from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter, read_rain_helper_mm
from app.domain.models.weather import HaSensorMapping, WeatherSourceConfig, WeatherSourceHaConfig

if TYPE_CHECKING:
    from app.data_access.external.ha_client import HomeAssistantClient
    from app.domain.interfaces.ha_entity_gate import HaEntityGate
    from app.domain.interfaces.weather_forecast_repository import IWeatherForecastRepository
    from app.domain.models.site import Site

logger = structlog.get_logger(__name__)


@dataclass
class MorningRainRead:
    """What one morning read wrote for one site."""

    today_written: bool = False
    yesterday_written: bool = False

    @property
    def written(self) -> int:
        return int(self.today_written) + int(self.yesterday_written)


class MeasuredRainReader:
    """Reads the rain helpers of a site's weather source and writes only the precipitation."""

    def __init__(
        self,
        forecast_repo: IWeatherForecastRepository,
        ha_client_factory: Callable[[], HomeAssistantClient | None],
        ha_entity_gate: HaEntityGate,
    ) -> None:
        self._forecasts = forecast_repo
        self._ha_client_factory = ha_client_factory
        self._gate = ha_entity_gate

    def read_morning(self, site: Site, config: WeatherSourceConfig, *, now: datetime) -> MorningRainRead:
        """Read "Regen gestern" and "Regen heute" of *site* and write their precipitation (acceptance-8).

        The caller guarantees that *config* belongs to *site* (same tenant); every write is scoped
        to ``site.tenant_key``.
        """
        outcome = MorningRainRead()
        mapping = _rain_mapping(config)
        if mapping is None or not site.key or not mapping.precipitation_entity:
            return outcome  # no "Regen heute" bound: "Regen gestern" is never read alone
        client = self._ha_client_factory()
        if client is None:
            return outcome
        today = local_date(site.timezone, now=now)
        outcome.today_written = self._read_into(
            client, site, mapping.precipitation_entity, "precipitation_entity", day=today, now=now, current=True
        )
        if mapping.precipitation_yesterday_entity:
            outcome.yesterday_written = self._read_into(
                client,
                site,
                mapping.precipitation_yesterday_entity,
                "precipitation_yesterday_entity",
                day=today - timedelta(days=1),
                now=now,
                current=False,
            )
        return outcome

    def _read_into(
        self,
        client: HomeAssistantClient,
        site: Site,
        entity_id: str,
        field: str,
        *,
        day: date,
        now: datetime,
        current: bool,
    ) -> bool:
        if not self._gate.is_granted(site.tenant_key, entity_id):
            logger.info("measured_rain_helper_not_granted", field=field)
            return False
        try:
            value = read_rain_helper_mm(client, entity_id, field=field)
        except (httpx.HTTPError, ValueError) as exc:
            # F-28 review S1: an httpx error's text names the request URL, whose path is the
            # entity id (``/api/states/<entity_id>``) — so only the type and the status are logged.
            logger.warning(
                "measured_rain_helper_unreachable",
                field=field,
                error_type=type(exc).__name__,
                status_code=exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None,
            )
            return False
        if value is None:
            return False
        self._forecasts.set_precipitation(
            site_key=site.key or "",
            tenant_key=site.tenant_key,
            forecast_date=day,
            source=HomeAssistantWeatherAdapter.source_name,
            precipitation_mm=value,
            read_at=now,
            is_current_conditions=current,
        )
        return True


def _rain_mapping(config: WeatherSourceConfig) -> HaSensorMapping | None:
    """The sensor mapping of the first enabled Home Assistant mode-B entry that binds a rain helper.

    A configuration may hold several mode-B entries (one for temperature, one for rain); the fetch
    reads every one of them, so the morning read must not stop at an entry without a rain helper.
    """
    if not config.enabled:
        return None
    for entry in config.sources:
        if not entry.enabled or entry.kind != "home_assistant":
            continue
        ha = entry.config
        if not isinstance(ha, WeatherSourceHaConfig) or ha.mode != "sensor_mapping":
            continue
        if ha.sensor_mapping is not None and ha.sensor_mapping.precipitation_entity:
            return ha.sensor_mapping
    return None
