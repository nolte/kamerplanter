"""REQ-046 §3.5 — ``WeatherSourceResolver`` (public-vs-HA fallback chain).

Walks a site's prioritised :class:`WeatherSourceConfig.sources` and returns the
*forecast* of the first forecast source that yields data, degrading to the next
source on unavailability (HA off, API 5xx/timeout, an answer that is no JSON, empty
response). When a site has no configuration, or an enabled one without any enabled
entry, it falls back to the default public source
(``settings.weather_default_public_source``, D5); a disabled configuration resolves
nothing. Which sources are active is decided in one place,
:func:`~app.domain.engines.measured_rain_engine.active_source_entries`, which the
per-day choice of the irrigation demand and the widget asks as well.

**Measurement beside the forecast (F-28, REQ-046 §3.5a).** A Home Assistant sensor
mapping (mode B) yields a *measurement* (``data_kind="observed"``), not a forecast:
it no longer wins the chain and displaces the public forecast. Every enabled mapping
is read, and its record is returned **beside** the forecast of the first forecast
source, so a day can carry both an ``observed`` and a ``forecast`` record. A mapping
that is the site's only source and of which no entity is granted makes the site fail
(:class:`HaWeatherEntitiesNotGrantedError`, acceptance-9); beside a public source it
is skipped silently.

Adapter construction is centralised here (not in the registry, which only holds
classes) because different sources need different constructor dependencies:

* keyless public sources (open-meteo / dwd) -> ``AdapterCls()``
* openweathermap -> the Fernet **ciphertext** in ``config.api_key_ref`` is
  decrypted here (the resolver owns the :class:`EncryptionEngine`) and the
  **plaintext** key is passed to ``AdapterCls(api_key=...)``
* ha_weather -> built from the ``ha_client_factory``; when it returns ``None``
  (no HA token) the source is treated as unavailable and skipped. Only the
  entities granted to the configuration's tenant are read (MT-015, #2112): an
  ungranted mapped sensor is left unmapped, an ungranted ``weather.*`` entity
  makes the source unavailable — the fallback chain continues either way.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING

import httpx
import structlog

from app.common.log_privacy import loggable_error
from app.domain.engines.encryption_engine import SecretKeyMismatchError
from app.domain.engines.measured_rain_engine import active_source_entries
from app.domain.interfaces.weather_adapter import WeatherAdapter
from app.domain.models.weather import (
    HaSensorMapping,
    WeatherForecast,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
    WeatherSourcePublicConfig,
)
from app.domain.services.ha_entity_grant_service import DenyAllHaEntityGate, HaEntityGate
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry
from app.domain.services.weather_settings_service import (
    EffectiveWeatherSettings,
    env_effective_weather_settings,
)

if TYPE_CHECKING:
    from app.data_access.external.ha_client import HomeAssistantClient
    from app.domain.engines.encryption_engine import EncryptionEngine
    from app.domain.models.site import Site

logger = structlog.get_logger(__name__)


class HaWeatherEntitiesNotGrantedError(Exception):
    """A site's only sources are Home Assistant entries none of whose entities is granted (F-28 acceptance-9).

    The fetch counts the site once among the failed sites of the run. Value-free: neither
    the entity ids nor the tenant are part of the message.
    """

    def __init__(self) -> None:
        super().__init__("No Home Assistant entity of the site's weather source is released for its tenant.")


# Keyless public adapters built with just (base_url, timeout). ``nasa-power``
# (REQ-041) joins them so the resolver injects the effective base URL/timeout
# instead of falling through to the bare zero-arg constructor.
_KEYLESS_PUBLIC = {"open-meteo", "dwd", "nasa-power"}


class WeatherSourceResolver:
    """Resolves the effective daily weather for a site along its source priority."""

    def __init__(
        self,
        encryption: EncryptionEngine,
        ha_client_factory: Callable[[], HomeAssistantClient | None],
        weather_settings_provider: Callable[[], EffectiveWeatherSettings] | None = None,
        ha_entity_gate: HaEntityGate | None = None,
    ) -> None:
        self._encryption = encryption
        self._ha_client_factory = ha_client_factory
        # MT-015 (#2112): absent, no Home Assistant entity is granted (fail-closed).
        self._ha_entity_gate: HaEntityGate = ha_entity_gate or DenyAllHaEntityGate()
        # DB-backed effective provider config (base URL, timeout, enable flags,
        # global OWM fallback key). When absent, falls back to the env defaults so
        # the resolver stays usable in isolation.
        self._weather_settings_provider = weather_settings_provider

    def _effective(self) -> EffectiveWeatherSettings:
        if self._weather_settings_provider is not None:
            return self._weather_settings_provider()
        return env_effective_weather_settings()

    def _build(
        self, entry: WeatherSourceEntry, effective: EffectiveWeatherSettings, *, timezone: str = "UTC"
    ) -> WeatherAdapter | None:
        adapter_cls = WeatherAdapterRegistry.get(entry.source_name)
        if adapter_cls is None:
            logger.warning("weather_source_unknown", source=entry.source_name)
            return None

        provider = effective.provider(entry.source_name)
        # A centrally disabled public provider is skipped entirely.
        if provider is not None and not provider.enabled:
            logger.info("weather_source_provider_disabled", source=entry.source_name)
            return None

        if entry.source_name in _KEYLESS_PUBLIC:
            return self._build_public(adapter_cls, provider, effective)

        if entry.source_name == "openweathermap":
            api_key: str | None = None
            if isinstance(entry.config, WeatherSourcePublicConfig) and entry.config.api_key_ref:
                api_key = self._encryption.decrypt(entry.config.api_key_ref)
            # No per-site key -> fall back to the instance-wide global key.
            if not api_key:
                api_key = effective.openweathermap_global_api_key
            return self._build_public(adapter_cls, provider, effective, api_key=api_key)

        if entry.source_name == "ha_weather":
            ha_client = self._ha_client_factory()
            if ha_client is None:
                logger.info("weather_source_ha_unavailable", detail="no HA client — skipping ha_weather")
                return None
            # F-28 acceptance-4: a mode-B measurement counts for the site's local day.
            # The registry types the class as the ABC; only the HA adapter takes the client and the zone.
            return adapter_cls(ha_client, timezone=timezone)  # type: ignore[call-arg]

        # Any other registered public adapter (e.g. REQ-041 nasa-power) with a
        # zero-argument constructor.
        return adapter_cls()

    def _only_granted_entities(self, entry: WeatherSourceEntry, tenant_key: str) -> WeatherSourceEntry | None:
        """The HA entry reduced to the entities granted to ``tenant_key``; ``None`` when nothing is left.

        Logs how many references were dropped — never which (MT-015, #2112).
        """
        config = entry.config
        if not isinstance(config, WeatherSourceHaConfig):
            return entry
        refused = 0
        weather_entity_id = config.weather_entity_id
        if weather_entity_id and not self._ha_entity_gate.is_granted(tenant_key, weather_entity_id):
            weather_entity_id = None
            refused += 1
        mapping = config.sensor_mapping
        if mapping is not None:
            fields = mapping.model_dump()
            for field, entity_id in fields.items():
                if entity_id and not self._ha_entity_gate.is_granted(tenant_key, entity_id):
                    fields[field] = None
                    refused += 1
            mapping = HaSensorMapping(**fields)
        if refused:
            logger.info("weather_source_ha_entities_not_granted", source=entry.source_name, refused_count=refused)
        if config.mode == "weather_entity" and not weather_entity_id:
            return None
        if config.mode == "sensor_mapping" and (mapping is None or not any(mapping.model_dump().values())):
            return None
        reduced = config.model_copy(update={"weather_entity_id": weather_entity_id, "sensor_mapping": mapping})
        return entry.model_copy(update={"config": reduced})

    @staticmethod
    def _build_public(
        adapter_cls: type[WeatherAdapter],
        provider: object | None,
        effective: EffectiveWeatherSettings,
        *,
        api_key: str | None = None,
    ) -> WeatherAdapter:
        """Build a public adapter with the effective base URL + timeout."""
        kwargs: dict[str, object] = {"timeout_s": float(effective.fetch_timeout_s)}
        if provider is not None:
            kwargs["base_url"] = provider.base_url  # type: ignore[attr-defined]
        if api_key is not None:
            kwargs["api_key"] = api_key
        return adapter_cls(**kwargs)  # type: ignore[arg-type]

    async def resolve_daily(self, site: Site, cfg: WeatherSourceConfig | None) -> list[WeatherForecast]:
        """The forecast of the first forecast source with data plus every mapping's measurement.

        Raises:
            HaWeatherEntitiesNotGrantedError: nothing was resolved, and every enabled source is
                a Home Assistant entry of which no entity is granted to the site's tenant.
        """
        if site.gps_coordinates is None:
            return []
        latitude, longitude = site.gps_coordinates

        effective = self._effective()
        # The same decision the per-day choice makes (F-28 review H2): a disabled configuration
        # has no source, an enabled one without an enabled entry the default public source.
        entries = active_source_entries(cfg, default_public_source=effective.default_public_source)
        if not entries:
            return []

        tenant_key = cfg.tenant_key if cfg is not None else ""
        forecasts: list[WeatherForecast] = []
        measurements: list[WeatherForecast] = []
        refused_ha_entries = 0
        for entry in entries:
            is_measurement = _is_measurement(entry)
            if forecasts and not is_measurement:
                continue  # the forecast is decided; only measurements are still read
            if entry.kind == "home_assistant":
                granted_entry = self._only_granted_entities(entry, tenant_key)
                if granted_entry is None:
                    refused_ha_entries += 1
                    continue
                entry = granted_entry
            records = await self._fetch(entry, effective, latitude, longitude, site.timezone)
            if is_measurement:
                measurements.extend(records)
            elif records:
                forecasts = records
        if not forecasts and not measurements and refused_ha_entries and refused_ha_entries == len(entries):
            raise HaWeatherEntitiesNotGrantedError
        return [*forecasts, *measurements]

    async def _fetch(
        self,
        entry: WeatherSourceEntry,
        effective: EffectiveWeatherSettings,
        latitude: float,
        longitude: float,
        timezone: str,
    ) -> list[WeatherForecast]:
        """One source's records; ``[]`` when it is unavailable (never raises for a provider error)."""
        try:
            adapter = self._build(entry, effective, timezone=timezone)
        except SecretKeyMismatchError:
            # The per-site key was encrypted with another FERNET_KEY (#1859).
            # Skip this source loudly rather than abort the whole chain or
            # fall back to the global key unseen.
            logger.error("weather_source_key_undecryptable", source=entry.source_name)
            return []
        if adapter is None:
            return []
        try:
            return await adapter.fetch_daily(latitude=latitude, longitude=longitude, config=entry.config)
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            logger.warning("weather_source_fetch_failed", source=entry.source_name, error=loggable_error(exc))
            return []
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            # Only the two errors ``httpx.Response.json`` raises: any other ``ValueError`` (a
            # ``pydantic.ValidationError`` from an adapter's own mapping) is a defect and stays loud.
            # An answer that is no JSON (a proxy's HTML page, a truncated body) is an unavailable
            # source like a transport error: the other sources' records — the forecast beside a
            # measurement — are still written (F-28 acceptance-5, review M1). Only the type is
            # logged; a decode error's text quotes the body.
            logger.warning("weather_source_answer_unreadable", source=entry.source_name, error_type=type(exc).__name__)
            return []


def _is_measurement(entry: WeatherSourceEntry) -> bool:
    """A Home Assistant sensor mapping (mode B): a measurement beside the forecast, not a forecast source."""
    config = entry.config
    return (
        entry.kind == "home_assistant" and isinstance(config, WeatherSourceHaConfig) and config.mode == "sensor_mapping"
    )
