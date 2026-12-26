"""F-28 — binding the rain helpers through ``PUT /sites/{key}/weather-source`` (and the test route).

The real :class:`WeatherSourceService` behind the router, with mocked repositories, a
stubbed Home Assistant client that answers ``get_state_attributes`` and the real grant
service over an in-memory allowlist (full mode and light mode).

* acceptance-2: lead only (403), ungranted 422, light mode grants at bind, the millimetre units
  pass, other units 422 and — in light mode — leave no grant; same order on the test route;
  no unit → accepted as millimetres with a hint (operator decision of 2026-12-10); unit not
  checkable (HA down, entity unknown, no client) → accepted with a hint; an existing granted
  binding in another unit fails the save; a missing/other ``device_class`` is a hint only.
* acceptance-8: the second helper "Regen gestern" binds under the same rules, never alone.
* acceptance-9: an unchanged, ungranted (imported) binding does not block a save in full mode
  and is not unit-checked; in light mode the save is a bind (unit first, then grant); a changed
  id is checked like a new one; GET shows "Freigabe fehlt" as field names only.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.tenant_scoped.weather.tenant_router import router as weather_router
from app.common.auth import get_current_tenant
from app.common.dependencies import get_weather_source_service
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.models.ha_entity_grant import HaEntityGrantSource
from app.domain.models.site import Site
from app.domain.models.tenant_context import TenantContext
from app.domain.models.weather import (
    HaSensorMapping,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
)
from app.domain.services.ha_entity_grant_service import HaEntityGrantService
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry
from app.domain.services.weather_source_service import WeatherSourceService
from tests.support.ha_entity_grants import InMemoryHaEntityGrantRepository

TENANT = "t-rain"
SITE = "site-rain"
BASE = "/api/v1/t/rain"
RAIN = "sensor.rain_today"
RAIN_YESTERDAY = "sensor.rain_yesterday"
PUT = f"{BASE}/sites/{SITE}/weather-source"
TEST = f"{BASE}/sites/{SITE}/weather-sources/test"


class _Ha:
    def __init__(self, attributes: dict[str, dict | None] | None = None, *, down: bool = False) -> None:
        self.attributes = attributes or {}
        self.down = down

    def get_state_attributes(self, entity_id: str) -> dict | None:
        if self.down:
            raise httpx.ConnectError("down")
        return self.attributes.get(entity_id)

    def get_state(self, entity_id: str, timeout: float | None = None) -> dict | None:  # noqa: ARG002
        attrs = self.attributes.get(entity_id) or {}
        return {"value": 1.0, "unit": attrs.get("unit_of_measurement")}


def _rain_attrs(unit: str | None = "mm", device_class: str | None = "precipitation") -> dict:
    return {"unit_of_measurement": unit, "device_class": device_class}


class _World:
    def __init__(self, *, light: bool = False, granted: set[str] | None = None) -> None:
        self.grants = InMemoryHaEntityGrantRepository({TENANT: granted if granted is not None else set()})
        self.light = light
        self.ha = _Ha()
        self.stored: WeatherSourceConfig | None = None
        self.role = TenantRole.LEAD

    def app(self) -> FastAPI:
        site_repo = MagicMock()
        site_repo.get_site_by_key.return_value = Site(
            _key=SITE, tenant_key=TENANT, name="Beet", gps_coordinates=(52.5, 13.4)
        )
        config_repo = MagicMock()
        config_repo.get_by_site.side_effect = lambda *_: self.stored

        def _upsert(config: WeatherSourceConfig) -> WeatherSourceConfig:
            self.stored = config
            return config

        config_repo.upsert.side_effect = _upsert
        service = WeatherSourceService(
            weather_source_config_repo=config_repo,
            site_repo=site_repo,
            encryption_engine=EncryptionEngine(Fernet.generate_key().decode()),
            ha_client_factory=lambda: self.ha,
            ha_entity_grants=HaEntityGrantService(self.grants, grant_on_use=self.light),
        )
        app = FastAPI()
        app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
        app.include_router(weather_router, prefix=BASE)
        app.dependency_overrides[get_weather_source_service] = lambda: service
        app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
            tenant_key=TENANT, tenant_slug="rain", user_key="u1", role=self.role
        )
        return app

    def granted(self) -> frozenset[str]:
        return self.grants.granted_entity_ids(tenant_key=TENANT)


def _body(mapping: dict[str, str], *, public: bool = False) -> dict:
    sources = [
        {
            "source_name": "ha_weather",
            "kind": "home_assistant",
            "enabled": True,
            "ha_config": {"mode": "sensor_mapping", "sensor_mapping": mapping},
        }
    ]
    if public:
        sources.append({"source_name": "open-meteo", "kind": "public", "enabled": True})
    return {"enabled": True, "sources": sources}


def _stored(mapping: dict[str, str]) -> WeatherSourceConfig:
    return WeatherSourceConfig(
        site_key=SITE,
        tenant_key=TENANT,
        sources=[
            WeatherSourceEntry(
                source_name="ha_weather",
                kind="home_assistant",
                config=WeatherSourceHaConfig(mode="sensor_mapping", sensor_mapping=HaSensorMapping(**mapping)),
            )
        ],
    )


@pytest.fixture
def ha_registered():
    original = WeatherAdapterRegistry._adapters.copy()
    WeatherAdapterRegistry.clear()
    WeatherAdapterRegistry.register(HomeAssistantWeatherAdapter)
    yield
    WeatherAdapterRegistry._adapters = original


class TestBindRules:
    @pytest.mark.parametrize("role", [TenantRole.GROWER, TenantRole.VIEWER])
    def test_non_lead_is_refused(self, role: TenantRole) -> None:
        world = _World(granted={RAIN})
        world.role = role

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 403

    def test_ungranted_is_422_in_full_mode(self) -> None:
        world = _World(granted=set())
        world.ha.attributes[RAIN] = _rain_attrs()

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 422
        assert RAIN not in resp.text

    def test_light_mode_grants_at_bind(self) -> None:
        world = _World(light=True)
        world.ha.attributes[RAIN] = _rain_attrs()

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 200
        assert RAIN in world.granted()

    @pytest.mark.parametrize("unit", ["mm", "l/m²", "l/m2", " MM "])
    def test_millimetre_units_are_accepted(self, unit: str) -> None:
        world = _World(granted={RAIN})
        world.ha.attributes[RAIN] = _rain_attrs(unit)

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 200
        assert resp.json()["hints"] == []

    @pytest.mark.parametrize("unit", ["in", "cm", "mm/h"])
    def test_other_units_are_422(self, unit: str) -> None:
        world = _World(granted={RAIN})
        world.ha.attributes[RAIN] = _rain_attrs(unit)

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 422
        assert "HA_RAIN_UNIT_NOT_MILLIMETRE" in resp.text
        assert RAIN not in resp.text
        assert world.stored is None

    @pytest.mark.parametrize("unit", ["in", "cm", "mm/h"])
    def test_a_refused_unit_leaves_no_grant_in_light_mode(self, unit: str) -> None:
        world = _World(light=True)
        world.ha.attributes[RAIN] = _rain_attrs(unit)

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 422
        assert world.granted() == frozenset()

    def test_the_test_route_checks_the_unit_before_the_light_mode_grant(self, ha_registered) -> None:
        world = _World(light=True)
        world.ha.attributes[RAIN] = _rain_attrs("in")
        entry = _body({"precipitation_entity": RAIN})["sources"][0]

        resp = TestClient(world.app()).post(TEST, json=entry)

        assert resp.status_code == 422
        assert world.granted() == frozenset()

    @pytest.mark.parametrize("unit", [None, ""])
    def test_no_unit_is_accepted_as_millimetres_with_a_hint(self, unit: str | None) -> None:
        """Operator decision of 2026-12-10: Home Assistant answers without a unit → counts as mm."""
        world = _World(granted={RAIN})
        world.ha.attributes[RAIN] = _rain_attrs(unit)

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 200
        assert resp.json()["hints"] == [
            {
                "source_index": 0,
                "field": "sensor_mapping.precipitation_entity",
                "code": "unit_missing_counts_as_millimetre",
            }
        ]
        assert world.stored is not None

    @pytest.mark.parametrize(
        "ha_state",
        ["down", "unknown_entity", "no_client"],
    )
    def test_unit_not_determinable_is_accepted_with_a_hint(self, ha_state: str) -> None:
        world = _World(granted={RAIN})
        if ha_state == "down":
            world.ha.down = True
        elif ha_state == "no_client":
            world.ha = None  # type: ignore[assignment]

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 200
        hints = resp.json()["hints"]
        assert {
            "source_index": 0,
            "field": "sensor_mapping.precipitation_entity",
            "code": "unit_not_determinable",
        } in hints
        assert {hint["code"] for hint in hints} == {"unit_not_determinable"}
        assert world.stored is not None

    def test_an_existing_granted_binding_in_another_unit_fails_the_save(self) -> None:
        world = _World(granted={RAIN})
        world.stored = _stored({"precipitation_entity": RAIN})
        world.ha.attributes[RAIN] = _rain_attrs("in")  # changed in HA since the bind

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}, public=True))

        assert resp.status_code == 422

    @pytest.mark.parametrize("device_class", [None, "humidity"])
    def test_a_missing_or_other_device_class_is_only_a_hint(self, device_class: str | None) -> None:
        world = _World(granted={RAIN})
        world.ha.attributes[RAIN] = _rain_attrs("mm", device_class)

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}))

        assert resp.status_code == 200
        assert resp.json()["hints"] == [
            {
                "source_index": 0,
                "field": "sensor_mapping.precipitation_entity",
                "code": "device_class_not_precipitation",
            }
        ]


class TestSecondHelper:
    def test_bound_together_with_the_first_under_the_same_rules(self) -> None:
        world = _World(granted={RAIN, RAIN_YESTERDAY})
        world.ha.attributes = {RAIN: _rain_attrs(), RAIN_YESTERDAY: _rain_attrs("in")}

        refused = TestClient(world.app()).put(
            PUT, json=_body({"precipitation_entity": RAIN, "precipitation_yesterday_entity": RAIN_YESTERDAY})
        )
        assert refused.status_code == 422
        assert "sensor_mapping.precipitation_yesterday_entity" in refused.text

        world.ha.attributes[RAIN_YESTERDAY] = _rain_attrs("mm")
        accepted = TestClient(world.app()).put(
            PUT, json=_body({"precipitation_entity": RAIN, "precipitation_yesterday_entity": RAIN_YESTERDAY})
        )
        assert accepted.status_code == 200
        mapping = accepted.json()["sources"][0]["ha_config"]["sensor_mapping"]
        assert mapping["precipitation_yesterday_entity"] == RAIN_YESTERDAY

    def test_ungranted_second_helper_is_422(self) -> None:
        world = _World(granted={RAIN})
        world.ha.attributes = {RAIN: _rain_attrs(), RAIN_YESTERDAY: _rain_attrs()}

        resp = TestClient(world.app()).put(
            PUT, json=_body({"precipitation_entity": RAIN, "precipitation_yesterday_entity": RAIN_YESTERDAY})
        )

        assert resp.status_code == 422

    def test_without_the_first_helper_it_is_422(self) -> None:
        world = _World(granted={RAIN_YESTERDAY})
        world.ha.attributes = {RAIN_YESTERDAY: _rain_attrs()}

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_yesterday_entity": RAIN_YESTERDAY}))

        assert resp.status_code == 422
        assert world.stored is None


class TestImportedBindingWithoutGrant:
    def test_full_mode_saves_with_an_added_public_source_without_unit_check(self) -> None:
        world = _World(granted=set())
        world.stored = _stored({"precipitation_entity": RAIN})
        world.ha.attributes[RAIN] = _rain_attrs("in")  # would be refused if it were checked

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}, public=True))

        assert resp.status_code == 200
        body = resp.json()
        assert body["sources"][0]["ha_config"]["sensor_mapping"]["precipitation_entity"] == RAIN  # kept
        assert body["sources"][0]["ha_config"]["ungranted_fields"] == ["sensor_mapping.precipitation_entity"]
        assert world.granted() == frozenset()  # still without effect

    def test_light_mode_save_is_a_bind_unit_first_then_grant(self) -> None:
        world = _World(light=True)
        world.stored = _stored({"precipitation_entity": RAIN})
        world.ha.attributes[RAIN] = _rain_attrs("in")

        refused = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}, public=True))
        assert refused.status_code == 422
        assert world.granted() == frozenset()

        world.ha.attributes[RAIN] = _rain_attrs("mm")
        accepted = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": RAIN}, public=True))
        assert accepted.status_code == 200
        assert RAIN in world.granted()

    def test_a_changed_entity_id_is_checked_like_a_new_one(self) -> None:
        world = _World(granted=set())
        world.stored = _stored({"precipitation_entity": RAIN})

        resp = TestClient(world.app()).put(PUT, json=_body({"precipitation_entity": "sensor.other_gauge"}, public=True))

        assert resp.status_code == 422

    @pytest.mark.parametrize("with_public", [True, False])
    def test_get_shows_grant_missing_as_field_names_only(self, with_public: bool) -> None:
        world = _World(granted=set())
        world.stored = _stored({"precipitation_entity": RAIN})
        if with_public:
            world.stored.sources.append(WeatherSourceEntry(source_name="open-meteo", kind="public"))
        world.role = TenantRole.VIEWER

        resp = TestClient(world.app()).get(PUT)

        assert resp.status_code == 200
        ha = resp.json()["sources"][0]["ha_config"]
        assert ha["ungranted_fields"] == ["sensor_mapping.precipitation_entity"]

    def test_after_the_grant_the_field_is_no_longer_missing(self) -> None:
        world = _World(granted=set())
        world.stored = _stored({"precipitation_entity": RAIN})
        world.grants.grant(TENANT, [RAIN], source=HaEntityGrantSource.ADMIN)  # a platform admin releases it

        resp = TestClient(world.app()).get(PUT)

        assert resp.json()["sources"][0]["ha_config"]["ungranted_fields"] == []
