"""MCP ``list_sites`` and ``get_site`` through the real dispatcher and a real ``SiteService`` (#3514, REQ-033 §2.1).

The sites are built from stored documents, not from keyword arguments a test author filled in, because the point
of half of these tests is what the answer says about a field the document does *not* carry.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.common.enums import McpPermission, TenantRole
from app.common.exceptions import NotFoundError, ValidationError
from app.domain.models.site import RO_WATER_FORM_PRESET, TAP_WATER_FORM_PRESET, Site
from app.domain.services.site_service import SiteService
from app.mcp_server.audit import MCPAuditLogger
from app.mcp_server.dispatcher import ToolDispatcher
from app.mcp_server.idempotency import IdempotencyStore
from app.mcp_server.principal import McpPrincipal, McpTenantMembership
from app.mcp_server.registry import load_tools
from tests.unit.mcp_server.test_dispatcher import _FakeAuditRepo, _FakeIdempotencyRepo

TENANT = "home"

#: Values that say where somebody lives; none of them may appear anywhere in an answer.
_LATITUDE, _LONGITUDE = 48.137154, 11.576124
_CLIMATE_TEXT = "Muenchen Schwabing, Hinterhof"
_SOURCE_NOTE = "Stadtwerke Muenchen 2026"

_FULL: dict[str, Any] = {
    "_key": "site_full",
    "tenant_key": TENANT,
    "name": "Garten",
    "type": "outdoor",
    "gps_coordinates": [_LATITUDE, _LONGITUDE],
    "climate_zone": _CLIMATE_TEXT,
    "total_area_m2": 120.5,
    "timezone": "Europe/Berlin",
    "hardiness_zone": "7b",
    "hardiness_zone_source": "derived_gps",
    "mean_annual_minimum_c": -13.37,
    "last_frost_date_avg": "2026-05-15",
    "last_frost_date_source": "manual",
    "first_frost_date_avg": "2026-10-20",
    "first_frost_date_source": "zone",
    "eisheilige_date": "2026-05-15",
    "weather_source_priority": ["station-10865"],
    "water_config": {
        "has_ro_system": True,
        "tap_water_profile": {
            "ec_ms": 0.5,
            "ph": 7.2,
            "alkalinity_ppm": 180,
            "calcium_ppm": 80,
            "magnesium_ppm": 0,
            "measurement_date": "2026-03-01",
            "source_note": _SOURCE_NOTE,
        },
        "ro_water_profile": {"ec_ms": 0.03, "ph": 6.0},
    },
}
#: A document with nothing but what identifies it.
_BARE: dict[str, Any] = {"_key": "site_bare", "tenant_key": TENANT, "name": "Balkon"}
_FOREIGN: dict[str, Any] = {"_key": "site_foreign", "tenant_key": "other", "name": "Woanders", "type": "outdoor"}


class _Repo:
    """Stored documents, read into the model the way the repository reads them."""

    def __init__(self, *docs: dict[str, Any]) -> None:
        self._docs = {doc["_key"]: doc for doc in docs}

    def get_all_sites(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> tuple[list[Site], int]:
        own = [Site(**doc) for doc in self._docs.values() if doc["tenant_key"] == tenant_key]
        return own[offset : offset + limit], len(own)

    def get_site_or_raise(self, key: str) -> Site:
        if key not in self._docs:
            raise NotFoundError("Site", key)
        return Site(**self._docs[key])


async def _call(tool: str, args: dict[str, Any], *docs: dict[str, Any]):
    dispatcher = ToolDispatcher(
        load_tools(),
        MCPAuditLogger(_FakeAuditRepo()),
        IdempotencyStore(_FakeIdempotencyRepo()),
        services={"site_service": SiteService(_Repo(*(docs or (_FULL, _BARE, _FOREIGN))))},
    )
    membership = McpTenantMembership(tenant_key=TENANT, tenant_slug=TENANT, tenant_name="Home", role=TenantRole.VIEWER)
    principal = McpPrincipal(account_key="sa-1", display_name="bot", is_service_account=True, memberships=(membership,))
    return await dispatcher.dispatch(principal, tool, args)


@pytest.mark.parametrize("tool", ["list_sites", "get_site"])
def test_both_tools_are_tenant_bound_reads(tool: str):
    registered = load_tools().get(tool)
    assert registered.permission is McpPermission.READ
    assert "tenant" in registered.spec().input_schema["properties"]


@pytest.mark.asyncio
async def test_every_site_of_the_tenant_is_listed_and_no_foreign_one():
    response = await _call("list_sites", {})

    # No plant exists anywhere in this setup: a site does not need one to be found.
    assert response.data == {
        "total": 2,
        "items": [
            {"site_key": "site_full", "name": "Garten", "type": "outdoor"},
            {"site_key": "site_bare", "name": "Balkon", "type": None},
        ],
    }


@pytest.mark.asyncio
async def test_the_list_is_paged_and_names_the_total():
    response = await _call("list_sites", {"offset": 1, "limit": 1})

    assert response.data["total"] == 2
    assert [item["site_key"] for item in response.data["items"]] == ["site_bare"]
    with pytest.raises(ValidationError):
        await _call("list_sites", {"limit": 101})


@pytest.mark.asyncio
async def test_a_configured_site_answers_with_its_own_values():
    response = await _call("get_site", {"site_key": "site_full"})

    assert response.data == {
        "site_key": "site_full",
        "name": "Garten",
        "type": "outdoor",
        "timezone": "Europe/Berlin",
        "timezone_is_default": False,
        "total_area_m2": 120.5,
        "has_coordinates": True,
        "hardiness_zone": "7b",
        "hardiness_zone_source": "derived_gps",
        "last_frost_date_avg": "2026-05-15",
        "last_frost_date_source": "manual",
        "first_frost_date_avg": "2026-10-20",
        "first_frost_date_source": "zone",
        "eisheilige_date": "2026-05-15",
        "water_config": {
            "has_ro_system": True,
            "tap_water_profile": {
                "ec_ms": 0.5,
                "ph": 7.2,
                "alkalinity_ppm": 180,
                "gh_ppm": None,
                "calcium_ppm": 80,
                "magnesium_ppm": None,
                "chlorine_ppm": None,
                "chloramine_ppm": None,
                "measurement_date": "2026-03-01",
                "is_form_preset": False,
            },
            "ro_water_profile": {"ec_ms": 0.03, "ph": 6.0, "is_form_preset": False},
        },
    }


@pytest.mark.asyncio
async def test_what_is_not_stored_is_null_and_never_the_models_default():
    response = await _call("get_site", {"site_key": "site_bare"})

    data = response.data
    assert (data.pop("site_key"), data.pop("name"), data.pop("has_coordinates")) == ("site_bare", "Balkon", False)
    assert data and set(data.values()) == {None}, data


@pytest.mark.asyncio
async def test_an_area_of_zero_is_an_area_nobody_entered():
    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "total_area_m2": 0.0})

    assert response.data["total_area_m2"] is None


@pytest.mark.asyncio
async def test_the_timezone_every_new_site_starts_with_is_marked():
    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "timezone": "UTC"})

    assert (response.data["timezone"], response.data["timezone_is_default"]) == ("UTC", True)


@pytest.mark.asyncio
async def test_a_source_without_a_zone_is_not_reported():
    # Every site created without a zone is stored with ``hardiness_zone_source: "manual"``.
    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "hardiness_zone_source": "manual"})

    assert response.data["hardiness_zone"] is None
    assert response.data["hardiness_zone_source"] is None


@pytest.mark.asyncio
async def test_the_zone_chosen_in_the_site_form_is_reported_as_manual():
    # The form stores the zone in ``climate_zone`` and leaves ``hardiness_zone`` empty.
    response = await _call(
        "get_site", {"site_key": "site_bare"}, {**_BARE, "climate_zone": "8a", "hardiness_zone_source": "manual"}
    )

    assert response.data["hardiness_zone"] == "8a"
    assert response.data["hardiness_zone_source"] == "manual"


@pytest.mark.asyncio
async def test_a_stored_hardiness_zone_wins_over_the_one_of_the_form():
    # The precedence of the frost dates: the answer names the zone they belong to.
    zones = {"climate_zone": "8a", "hardiness_zone": "7b", "hardiness_zone_source": "derived_gps"}

    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, **zones})

    assert (response.data["hardiness_zone"], response.data["hardiness_zone_source"]) == ("7b", "derived_gps")


@pytest.mark.asyncio
async def test_a_frost_date_of_unknown_origin_keeps_its_null_source():
    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "last_frost_date_avg": "2026-05-01"})

    assert response.data["last_frost_date_avg"] == "2026-05-01"
    assert response.data["last_frost_date_source"] is None


@pytest.mark.asyncio
async def test_the_water_values_the_site_form_presets_are_marked():
    water = {
        "has_ro_system": False,
        "tap_water_profile": TAP_WATER_FORM_PRESET.model_dump(mode="json"),
        "ro_water_profile": RO_WATER_FORM_PRESET.model_dump(mode="json"),
    }

    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "water_config": water})

    assert response.data["water_config"]["tap_water_profile"]["is_form_preset"] is True
    assert response.data["water_config"]["ro_water_profile"]["is_form_preset"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("entered", [{"calcium_ppm": 80.0}, {"source_note": "from the label"}])
async def test_a_value_entered_beside_them_does_not_make_the_preset_ec_and_ph_measured(entered: dict[str, Any]):
    water = {"tap_water_profile": {**TAP_WATER_FORM_PRESET.model_dump(mode="json"), **entered}}

    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "water_config": water})

    assert response.data["water_config"]["tap_water_profile"]["is_form_preset"] is True


@pytest.mark.asyncio
async def test_an_emptied_ec_of_the_tap_water_is_not_reported_as_zero():
    # The form turns an emptied EC field into 0.
    water = {"tap_water_profile": {"ec_ms": 0.0, "ph": 7.4}}

    response = await _call("get_site", {"site_key": "site_bare"}, {**_BARE, "water_config": water})

    tap = response.data["water_config"]["tap_water_profile"]
    assert (tap["ec_ms"], tap["ph"], tap["is_form_preset"]) == (None, 7.4, False)


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["list_sites", "get_site"])
async def test_nothing_in_an_answer_says_where_somebody_lives(tool: str):
    response = await _call(tool, {"site_key": "site_full"} if tool == "get_site" else {})

    answer = json.dumps(response.model_dump(mode="json"))
    for given_away in (str(_LATITUDE), str(_LONGITUDE), "48.", _CLIMATE_TEXT, _SOURCE_NOTE, "station-10865", "13.37"):
        assert given_away not in answer


@pytest.mark.asyncio
async def test_a_foreign_site_answers_like_an_unknown_one():
    answers = []
    for key in ("site_foreign", "site_nowhere"):
        with pytest.raises(NotFoundError) as refusal:
            await _call("get_site", {"site_key": key})
        answers.append((refusal.value.error_code, refusal.value.status_code, refusal.value.message.replace(key, "?")))
    assert answers[0] == answers[1]
    assert answers[0][2].startswith("Site "), "the refusal is the site's, not that of an unknown tool"
