"""MCP ``list_sites`` / ``get_site`` end to end over a real ArangoDB (#3514, REQ-033 §2.1)."""

from __future__ import annotations

import pytest

from app.common.enums import TenantRole
from app.common.exceptions import NotFoundError
from tests.support.arango_integration import run_database_name
from tests.support.boundary_harness import TENANT_A, TENANT_B, open_env

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture(scope="module")
def env():
    e = open_env(run_database_name("mcp_site_reads"))
    yield e
    e.close()


@pytest.fixture
def sites(env):
    from app.data_access.arango import collections as col

    collection = env.db.collection(col.SITES)
    collection.truncate()
    env.db.collection(col.PLANT_INSTANCES).truncate()
    collection.insert({"_key": "site-a", "tenant_key": TENANT_A, "name": "A", "type": "outdoor"})
    collection.insert({"_key": "site-b", "tenant_key": TENANT_B, "name": "B", "type": "outdoor"})
    return collection


async def _call(tool: str, args: dict, role: TenantRole = TenantRole.VIEWER):
    from app.common.dependencies import get_mcp_dispatcher
    from app.mcp_server.principal import McpPrincipal, McpTenantMembership

    member = McpTenantMembership(tenant_key=TENANT_A, tenant_slug="alice", tenant_name="Alice", role=role)
    principal = McpPrincipal(account_key="user-a", display_name="Alice", is_service_account=True, memberships=(member,))
    return await get_mcp_dispatcher().dispatch(principal, tool, args)


@pytest.mark.asyncio
async def test_a_site_without_plants_is_listed_and_a_foreign_one_is_not(sites):
    response = await _call("list_sites", {})

    assert response.data == {"total": 1, "items": [{"site_key": "site-a", "name": "A", "type": "outdoor"}]}


@pytest.mark.asyncio
async def test_a_stored_document_without_settings_reads_as_null(sites):
    data = (await _call("get_site", {"site_key": "site-a"})).data

    assert data["has_coordinates"] is False
    unset = {k: v for k, v in data.items() if k not in ("site_key", "name", "type", "has_coordinates")}
    assert unset and set(unset.values()) == {None}, unset


@pytest.mark.asyncio
async def test_a_site_created_over_mcp_is_found_and_read_without_invented_values(sites):
    created = await _call("create_site", {"name": "Neu", "type": "outdoor"}, role=TenantRole.LEAD)

    listed = await _call("list_sites", {})
    assert created.data["site_key"] in [item["site_key"] for item in listed.data["items"]]
    data = (await _call("get_site", {"site_key": created.data["site_key"]})).data
    for field in ("total_area_m2", "hardiness_zone", "hardiness_zone_source", "last_frost_date_avg", "water_config"):
        assert data[field] is None, field


@pytest.mark.asyncio
async def test_a_stored_water_profile_is_readable(sites):
    # The read half of REQ-033 AC-10.
    sites.update({"_key": "site-a", "water_config": {"tap_water_profile": {"ec_ms": 0.5, "ph": 7.2}}})

    water = (await _call("get_site", {"site_key": "site-a"})).data["water_config"]

    assert (water["tap_water_profile"]["ec_ms"], water["tap_water_profile"]["ph"]) == (0.5, 7.2)
    assert water["has_ro_system"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["site-b", "site-nowhere"])
async def test_a_foreign_and_an_unknown_site_are_not_found(sites, key: str):
    with pytest.raises(NotFoundError, match="^Site "):
        await _call("get_site", {"site_key": key})
