"""REQ-046 §4.3 — tenant-scoped weather-source endpoints.

Mounted under ``/t/{tenant_slug}`` by the tenant-scoped parent router, so the
paths declared here are already tenant-scoped (no ``/t`` prefix). Reads use
``get_current_tenant`` and stay open to every member. Choosing which sources a
site uses — saving the configuration and connection-testing a candidate — is
the lead's decision (REQ-049 §2.10 / §4.4, #2181), so both writes require the
``lead`` role (``require_tenant_role``). The router stays thin — all logic lives in
:class:`WeatherSourceService`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.v1.tenant_scoped.weather.schemas import (
    AvailableSourceItem,
    AvailableSourcesResponse,
    ClimateNormalResponse,
    HaEntityItem,
    HaSensorMappingResponse,
    SiteClimateResponse,
    SiteWeatherForecastResponse,
    WeatherSourceConfigRequest,
    WeatherSourceConfigResponse,
    WeatherSourceEntryRequest,
    WeatherSourceEntryResponse,
    WeatherSourceHaConfigResponse,
    WeatherSourceHintResponse,
    WeatherSourcePublicConfigResponse,
    WeatherTestPreviewItem,
    WeatherTestResponse,
)
from app.common.auth import get_current_tenant, require_admin_scope, require_tenant_role
from app.common.dependencies import get_sensor_service, get_weather_source_service
from app.common.enums import AdminScope, TenantRole
from app.common.openapi_responses import NOT_FOUND_RESPONSE
from app.data_access.external.weather_attributions import WEATHER_ATTRIBUTIONS
from app.domain.models.tenant_context import TenantContext
from app.domain.models.weather import (
    ClimateNormal,
    WeatherForecast,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
    WeatherSourcePublicConfig,
)
from app.domain.services.sensor_service import SensorService
from app.domain.services.weather_source_service import (
    AvailableWeatherSources,
    WeatherSourceHint,
    WeatherSourceService,
    WeatherTestResult,
)

router = APIRouter(tags=["weather"], responses=NOT_FOUND_RESPONSE)


# ── Response mapping (masking happens here — no secret ever leaves) ────────


def _entry_response(entry: WeatherSourceEntry, ungranted_fields: list[str] | None = None) -> WeatherSourceEntryResponse:
    public_config = None
    ha_config = None
    if isinstance(entry.config, WeatherSourcePublicConfig):
        public_config = WeatherSourcePublicConfigResponse(
            api_key_set=bool(entry.config.api_key_ref),
            units_hint=entry.config.units_hint,
        )
    elif isinstance(entry.config, WeatherSourceHaConfig):
        mapping = None
        if entry.config.sensor_mapping is not None:
            mapping = HaSensorMappingResponse(**entry.config.sensor_mapping.model_dump())
        ha_config = WeatherSourceHaConfigResponse(
            mode=entry.config.mode,
            weather_entity_id=entry.config.weather_entity_id,
            sensor_mapping=mapping,
            ungranted_fields=ungranted_fields or [],
        )
    return WeatherSourceEntryResponse(
        source_name=entry.source_name,
        kind=entry.kind,
        enabled=entry.enabled,
        public_config=public_config,
        ha_config=ha_config,
    )


def _config_response(
    site_key: str,
    config: WeatherSourceConfig | None,
    *,
    ungranted: list[list[str]] | None = None,
    hints: list[WeatherSourceHint] | None = None,
) -> WeatherSourceConfigResponse:
    if config is None:
        return WeatherSourceConfigResponse(site_key=site_key, enabled=True, sources=[])
    per_entry = ungranted or []
    return WeatherSourceConfigResponse(
        site_key=config.site_key,
        enabled=config.enabled,
        sources=[
            _entry_response(entry, per_entry[index] if index < len(per_entry) else None)
            for index, entry in enumerate(config.sources)
        ],
        updated_at=config.updated_at,
        updated_by=config.updated_by,
        hints=[WeatherSourceHintResponse(**hint.model_dump()) for hint in hints or []],
    )


def _available_response(result: AvailableWeatherSources) -> AvailableSourcesResponse:
    return AvailableSourcesResponse(
        sources=[
            AvailableSourceItem(source_name=s.source_name, kind=s.kind, requires_api_key=s.requires_api_key)
            for s in result.sources
        ],
        ha_token_set=result.ha_token_set,
    )


def _preview_item(record: WeatherForecast) -> WeatherTestPreviewItem:
    return WeatherTestPreviewItem(
        forecast_date=record.forecast_date,
        temp_min_c=record.temp_min_c,
        temp_max_c=record.temp_max_c,
        precipitation_mm=record.precipitation_mm,
        wind_speed_kmh=record.wind_speed_kmh,
        humidity_percent=record.humidity_percent,
        source=record.source,
        data_kind=record.data_kind,
        is_current_conditions=record.is_current_conditions,
    )


def _test_response(result: WeatherTestResult) -> WeatherTestResponse:
    return WeatherTestResponse(
        reachable=result.reachable,
        preview=[_preview_item(record) for record in result.preview],
        error=result.error,
    )


# ── Endpoints ──────────────────────────────────────────────────────────────


@router.get("/sites/{site_key}/weather-source", response_model=WeatherSourceConfigResponse)
def get_weather_source(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """Read the site's weather-source configuration (masked, AC-8).

    Each Home Assistant entry names its bound fields without a grant (``ungranted_fields``,
    "Freigabe fehlt", F-28 acceptance-9).
    """
    config = service.get_config(site_key, ctx.tenant_key)
    return _config_response(site_key, config, ungranted=service.ungranted_ha_fields(config))


@router.put("/sites/{site_key}/weather-source", response_model=WeatherSourceConfigResponse)
def put_weather_source(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    body: WeatherSourceConfigRequest,
    ctx: TenantContext = Depends(require_tenant_role(TenantRole.LEAD)),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """Store the site's weather-source configuration (encrypts new OWM keys).

    Lead only: the selection per site belongs to the garden's lead, growers see
    it but do not change it (REQ-049 §2.10, #2181).
    """
    saved = service.save_config(site_key, ctx.tenant_key, ctx.user_key, body)
    return _config_response(
        site_key, saved.config, ungranted=service.ungranted_ha_fields(saved.config), hints=saved.hints
    )


@router.get("/sites/{site_key}/weather-forecast", response_model=SiteWeatherForecastResponse)
def get_site_weather_forecast(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    ctx: TenantContext = Depends(get_current_tenant),
    sensor_service: SensorService = Depends(get_sensor_service),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """Read the site's in-horizon daily forecast plus the frost early-warning.

    Backs the dashboard/per-site ``WeatherForecastWidget`` (Issue #392, R7): the
    daily forecast rows (with ``source`` / ``data_kind`` provenance) and the
    proactive frost summary (``forecast_frost_warning`` / ``forecast_expected_date``
    / ``forecast_min_temperature`` / ``forecast_source``). Graceful for owned sites:
    no source, no coordinates, or ``weather_enabled`` off → empty ``forecasts`` +
    ``None`` summary, never a 500. Site ownership is enforced at the API layer
    (404 for an unknown and a foreign site alike), consistent with the sibling weather-source
    endpoints — defense-in-depth on top of the tenant-scoped service read (R10).
    """
    service.verify_site_owned(site_key, ctx.tenant_key)
    # F-28: one row per day, chosen along the site's enabled sources.
    source_priority = service.active_source_priority(site_key, ctx.tenant_key)
    result = sensor_service.get_site_weather_forecast(site_key, ctx.tenant_key, source_priority=source_priority)
    return SiteWeatherForecastResponse(**result)


def _climate_normal_response(normal: ClimateNormal) -> ClimateNormalResponse:
    return ClimateNormalResponse(
        source=normal.source,
        # REQ-041 licence gate — the CC-BY attribution travels with the payload so
        # the UI can always render it next to the climate data.
        attribution=WEATHER_ATTRIBUTIONS.get(normal.source, ""),
        period_start_year=normal.period_start_year,
        period_end_year=normal.period_end_year,
        monthly_temp_min_c=normal.monthly_temp_min_c,
        monthly_temp_max_c=normal.monthly_temp_max_c,
        monthly_temp_avg_c=normal.monthly_temp_avg_c,
        monthly_precip_mm=normal.monthly_precip_mm,
        monthly_solar_mj_m2=normal.monthly_solar_mj_m2,
        coldest_month_min_c=normal.coldest_month_min_c,
        annual_temp_avg_c=normal.annual_temp_avg_c,
        annual_precip_mm=normal.annual_precip_mm,
        fetched_at=normal.fetched_at,
    )


@router.get("/sites/{site_key}/climate-normals", response_model=SiteClimateResponse)
def get_site_climate_normals(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """REQ-041 — the site's long-term climate normals (NASA POWER) for the
    "Klima am Standort" section.

    Site ownership is enforced in the service (404 for an unknown and a foreign site alike);
    graceful for owned sites with no populated normals yet (empty ``normals``).
    Each record carries its source's CC-BY attribution string.
    """
    normals = service.get_climate_normals(site_key, ctx.tenant_key)
    return SiteClimateResponse(
        site_key=site_key,
        normals=[_climate_normal_response(n) for n in normals],
    )


@router.get("/weather-sources/available", response_model=AvailableSourcesResponse)
def list_available_sources(
    ctx: TenantContext = Depends(get_current_tenant),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """List selectable public sources plus the HA option and token status."""
    return _available_response(service.available_sources(ctx.tenant_key))


@router.post("/sites/{site_key}/weather-sources/test", response_model=WeatherTestResponse)
async def test_weather_source(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    body: WeatherSourceEntryRequest,
    ctx: TenantContext = Depends(require_tenant_role(TenantRole.LEAD)),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """Test an unsaved source configuration (reachability + preview, AC-7).

    Same gate as the save: testing a candidate is part of choosing it, and it
    makes an outbound call on the tenant's behalf (REQ-049 §2.10, #2181).
    """
    result = await service.test_source(site_key, ctx.tenant_key, body)
    return _test_response(result)


@router.get("/ha/weather-entities", response_model=list[HaEntityItem])
def list_ha_weather_entities(
    ctx: TenantContext = Depends(require_admin_scope(AdminScope.TECHNICAL)),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """List the tenant's granted HA ``weather.*`` entities for mode A (empty when HA is unavailable).

    TECHNICAL scope only (MT-015, #2112): the instance is the operator's, and only
    the entities the platform admin granted to this tenant are listed.
    """
    return [HaEntityItem(**item) for item in service.list_ha_weather_entities(tenant_key=ctx.tenant_key)]


@router.get("/ha/sensor-entities", response_model=list[HaEntityItem])
def list_ha_sensor_entities(
    ctx: TenantContext = Depends(require_admin_scope(AdminScope.TECHNICAL)),
    service: WeatherSourceService = Depends(get_weather_source_service),
):
    """List the tenant's granted HA ``sensor.*`` entities for mode B (empty when HA is unavailable).

    TECHNICAL scope only (MT-015, #2112), filtered to the tenant's grants.
    """
    return [HaEntityItem(**item) for item in service.list_ha_sensor_entities(tenant_key=ctx.tenant_key)]
