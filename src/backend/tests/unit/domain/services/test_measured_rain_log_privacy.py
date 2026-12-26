"""F-28 review S1 — a failed read of a rain helper logs no entity id.

An ``httpx.HTTPStatusError`` names the request URL, and the URL's path is the entity id
(``/api/states/<entity_id>``); ``loggable_error`` masks query strings and credentials, not a
path like this. The two log sites F-28 added — the unit check at bind time and the morning
read — therefore log the exception type and the status code only.

A real :class:`HomeAssistantClient` runs; only its one HTTP call (``_get``) answers from a
canned response, so ``raise_for_status`` builds the very error text production would log.
No network, no database.
"""

from __future__ import annotations

import ipaddress
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import httpx
import pytest
import structlog
from cryptography.fernet import Fernet

from app.api.v1.tenant_scoped.weather.schemas import (
    HaSensorMappingRequest,
    WeatherSourceConfigRequest,
    WeatherSourceEntryRequest,
    WeatherSourceHaConfigRequest,
)
from app.data_access.external.ha_client import HomeAssistantClient
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.models.site import Site
from app.domain.models.weather import (
    HaSensorMapping,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
)
from app.domain.services.measured_rain_reader import MeasuredRainReader
from app.domain.services.weather_source_service import WeatherSourceService
from tests.support.ha_entity_grants import grant_service
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo

TENANT = "t1"
#: Distinctive on purpose: any trace of it in a log line is a leak.
RAIN = "sensor.rain_gauge_backyard_secret"
SITE = Site(_key="s1", tenant_key=TENANT, name="Beet", gps_coordinates=(52.5, 13.4), timezone="UTC")


@pytest.fixture(autouse=True)
def _public_ha_address():
    """``ha.local`` resolves to a public address, so the client's SSRF check passes without DNS."""
    with patch("app.common.url_safety._resolved_addresses", return_value=[ipaddress.ip_address("93.184.216.34")]):
        yield


def _ha_answering(status: int) -> HomeAssistantClient:
    client = HomeAssistantClient("http://ha.local:8123", "llat-token", timeout=5)

    def _get(url: str, *, timeout: float) -> httpx.Response:  # noqa: ARG001 — signature of the real one
        return httpx.Response(status, json={}, request=httpx.Request("GET", url))

    client._get = _get  # type: ignore[method-assign]
    return client


def _leaks(logs: list[dict]) -> bool:
    return RAIN in repr(logs) or "rain_gauge_backyard_secret" in repr(logs)


@pytest.mark.parametrize("status", [401, 500])
def test_the_bind_time_unit_check_logs_type_and_status_only(status: int) -> None:
    client = _ha_answering(status)
    site_repo = MagicMock()
    site_repo.get_site_by_key.return_value = SITE
    config_repo = MagicMock()
    config_repo.get_by_site.return_value = None
    config_repo.upsert.side_effect = lambda cfg: cfg
    service = WeatherSourceService(
        weather_source_config_repo=config_repo,
        site_repo=site_repo,
        encryption_engine=EncryptionEngine(Fernet.generate_key().decode()),
        ha_client_factory=lambda: client,
        ha_entity_grants=grant_service({TENANT: {RAIN}}),
    )
    request = WeatherSourceConfigRequest(
        sources=[
            WeatherSourceEntryRequest(
                source_name="ha_weather",
                kind="home_assistant",
                ha_config=WeatherSourceHaConfigRequest(
                    mode="sensor_mapping", sensor_mapping=HaSensorMappingRequest(precipitation_entity=RAIN)
                ),
            )
        ]
    )

    with structlog.testing.capture_logs() as logs:
        saved = service.save_config("s1", TENANT, "user-1", request)

    assert saved.hints  # the unit could not be checked: accepted with a hint
    (entry,) = [e for e in logs if e["event"] == "ha_weather_rain_unit_unreadable"]
    assert entry["error_type"] == "HTTPStatusError"
    assert entry["status_code"] == status
    assert not _leaks(logs), logs


@pytest.mark.parametrize("status", [401, 500])
def test_the_morning_read_logs_type_and_status_only(status: int) -> None:
    client = _ha_answering(status)
    config = WeatherSourceConfig(
        site_key="s1",
        tenant_key=TENANT,
        sources=[
            WeatherSourceEntry(
                source_name="ha_weather",
                kind="home_assistant",
                config=WeatherSourceHaConfig(
                    mode="sensor_mapping", sensor_mapping=HaSensorMapping(precipitation_entity=RAIN)
                ),
            )
        ],
    )
    reader = MeasuredRainReader(
        InMemoryWeatherForecastRepo(), lambda: client, grant_service({TENANT: {RAIN}}).snapshot()
    )

    with structlog.testing.capture_logs() as logs:
        outcome = reader.read_morning(SITE, config, now=datetime.now(UTC))

    assert outcome.written == 0
    (entry,) = [e for e in logs if e["event"] == "measured_rain_helper_unreachable"]
    assert entry["error_type"] == "HTTPStatusError"
    assert entry["status_code"] == status
    assert not _leaks(logs), logs


def test_a_transport_error_logs_its_type_without_a_status() -> None:
    client = HomeAssistantClient("http://ha.local:8123", "llat-token", timeout=5)

    def _get(url: str, *, timeout: float) -> httpx.Response:  # noqa: ARG001
        raise httpx.ConnectError(f"connection refused for {url}")

    client._get = _get  # type: ignore[method-assign]
    config = WeatherSourceConfig(
        site_key="s1",
        tenant_key=TENANT,
        sources=[
            WeatherSourceEntry(
                source_name="ha_weather",
                kind="home_assistant",
                config=WeatherSourceHaConfig(
                    mode="sensor_mapping", sensor_mapping=HaSensorMapping(precipitation_entity=RAIN)
                ),
            )
        ],
    )
    reader = MeasuredRainReader(
        InMemoryWeatherForecastRepo(), lambda: client, grant_service({TENANT: {RAIN}}).snapshot()
    )

    with structlog.testing.capture_logs() as logs:
        reader.read_morning(SITE, config, now=datetime.now(UTC))

    (entry,) = [e for e in logs if e["event"] == "measured_rain_helper_unreachable"]
    assert entry == {
        "event": "measured_rain_helper_unreachable",
        "log_level": "warning",
        "field": "precipitation_entity",
        "error_type": "ConnectError",
        "status_code": None,
    }
    assert not _leaks(logs), logs
