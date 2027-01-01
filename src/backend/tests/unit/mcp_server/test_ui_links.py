"""#3516 — the ``ui`` links of the MCP tools: the page, the record on it, and the garden.

``tests/unit/guards/test_mcp_ui_links_reach_a_page.py`` holds that every path exists in the frontend.
It cannot see whether the key in the path belongs to the record the page shows, nor what the link says
about the garden; these cases do.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import TenantRole
from app.domain.models.mcp import McpToolLink, McpToolResponse
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.mcp_server.base import ToolBase
from app.mcp_server.context import ToolContext
from app.mcp_server.principal import McpPrincipal, McpTenantMembership
from app.mcp_server.registry import load_tools

_HOME = McpTenantMembership(tenant_key="t-1", tenant_slug="home", tenant_name="Home", role=TenantRole.LEAD)
_CLUB = McpTenantMembership(tenant_key="t-2", tenant_slug="club", tenant_name="Club", role=TenantRole.LEAD)
_PLANT = "/pflanzen/plant-instances/p-1"


def _ctx(membership: McpTenantMembership = _HOME, **services: Any) -> ToolContext:
    principal = McpPrincipal(account_key="acc-1", display_name="bot", memberships=(_HOME, _CLUB))
    return ToolContext(principal, membership, services=services)


def _record(key: str, **values: Any) -> MagicMock:
    """A stored record: its own key differs from every key it refers to."""
    return MagicMock(key=key, **values)


def _diary_entry(**values: Any) -> PlantDiaryEntry:
    return PlantDiaryEntry(**{"_key": "de-1", "tenant_key": "t-1", "entry_type": "observation", "text": "x", **values})


def _returning(**results: Any) -> MagicMock:
    service = MagicMock()
    for method, result in results.items():
        getattr(service, method).return_value = result
    return service


_CASES: dict[str, tuple[str, dict[str, Any], dict[str, Any], str]] = {
    "a created site opens itself, not the list": (
        "create_site",
        {"name": "Garten"},
        {"site_service": _returning(create_site=_record("s-1"))},
        "/standorte/sites/s-1",
    ),
    "a location opens its own page, not its site": (
        "get_location",
        {"location_key": "l-1"},
        {"site_service": _returning(get_location=_record("l-1", site_key="s-1"))},
        "/standorte/locations/l-1",
    ),
    "an archived plant opens its page": (
        "archive_plant",
        {"plant_key": "p-1"},
        {"plant_instance_service": _returning(remove_plant=_record("p-1"))},
        _PLANT,
    ),
    "a moved plant opens its page": (
        "set_plant_location",
        {"plant_key": "p-1", "site_key": "s-1"},
        {
            "plant_instance_service": _returning(get_plant=_record("p-1"), update_plant=_record("p-1")),
            "site_service": MagicMock(),
        },
        _PLANT,
    ),
    "a confirmed care task opens the plant's history": (
        "confirm_care_task",
        {"plant_key": "p-1", "reminder_type": "watering"},
        {
            "plant_instance_service": _returning(get_plant=_record("p-1")),
            "care_reminder_service": _returning(confirm_reminder=_record("c-1")),
        },
        f"{_PLANT}#timeline",
    ),
    "a plan assignment is read on the plant": (
        "get_plant_nutrient_plan",
        {"plant_key": "p-1"},
        {
            "plant_instance_service": _returning(get_plant=_record("p-1")),
            "nutrient_plan_service": _returning(get_plant_plan=None),
        },
        f"{_PLANT}#nutrient-plan",
    ),
    "a phase history opens the phases of the plant": (
        "get_plant_phase_history",
        {"plant_key": "p-1"},
        {
            "plant_instance_service": _returning(get_plant=_record("p-1")),
            "phase_service": _returning(get_phase_history=[]),
        },
        f"{_PLANT}#phases",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(_CASES))
async def test_the_link_opens_the_record_the_answer_is_about(case: str) -> None:
    name, args, services, expected = _CASES[case]
    tool = load_tools().get(name)

    response = await (tool.execute if tool.write else tool.run)(_ctx(**services), tool.Input(**args))

    assert [link.url for link in response.links if link.type == "ui"] == [expected]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("anchor", "expected"),
    [({"plant_key": "p-1"}, f"{_PLANT}#diary"), ({"location_key": "l-1"}, "/tagebuch")],
)
async def test_an_entry_without_a_plant_opens_the_diary_of_the_garden(anchor: dict[str, str], expected: str) -> None:
    tool = load_tools().get("get_diary_entry")
    services = {
        "plant_diary_service": _returning(get_entry_for_tenant=_diary_entry(**anchor)),
        "plant_instance_service": _returning(get_plant=None),
    }

    response = await tool.run(_ctx(**services), tool.Input(entry_key="de-1"))

    assert [link.url for link in response.links] == [expected]


@pytest.mark.parametrize("membership", [_HOME, _CLUB], ids=["home", "club"])
def test_a_ui_link_names_the_garden_it_acts_in_beside_the_address(membership: McpTenantMembership) -> None:
    """The interface has no route below ``/t/``; the garden is a field the agent can pass on."""
    ctx = _ctx(membership)

    assert ctx.ui_link("/kalender") == {"type": "ui", "url": "/kalender", "tenant": membership.tenant_slug}


def test_the_payload_of_an_api_link_keeps_its_shape() -> None:
    ctx = _ctx()
    payload = ToolBase._response("s", links=[ctx.ui_link("/kalender"), ctx.api_link("/tasks")]).to_payload()

    assert payload["links"] == [
        {"type": "ui", "url": "/kalender", "tenant": "home"},
        {"type": "api", "url": "/api/v1/t/home/tasks"},
    ]


def test_an_answer_stored_before_the_field_existed_can_still_be_replayed() -> None:
    stored = {"summary": "s", "data": {}, "links": [{"type": "ui", "url": "/t/home/care"}]}

    assert McpToolResponse(**stored).links == [McpToolLink(type="ui", url="/t/home/care")]
