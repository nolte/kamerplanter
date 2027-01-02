"""#3516 — the links of the MCP tools: the page, the record on it, and the garden.

``tests/unit/guards/test_mcp_ui_links_reach_a_page.py`` holds that every path exists in the frontend.
It cannot see whether the key in the path belongs to the record the page shows, nor what the link says
about the garden; these cases do.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import PestPressureLevel, TenantRole
from app.domain.engines.plant_event_engine import PlantEventEngine
from app.domain.models.ipm import Inspection
from app.domain.models.mcp import McpToolLink, McpToolResponse
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.mcp_server.base import ToolBase
from app.mcp_server.context import ToolContext
from app.mcp_server.principal import McpPrincipal, McpTenantMembership
from app.mcp_server.registry import load_tools

_HOME = McpTenantMembership(tenant_key="t-1", tenant_slug="home", tenant_name="Home", role=TenantRole.LEAD)
_CLUB = McpTenantMembership(tenant_key="t-2", tenant_slug="club", tenant_name="Club", role=TenantRole.LEAD)
_PLANT = "/t/home/pflanzen/plant-instances/p-1"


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
        "/t/home/standorte/sites/s-1",
    ),
    "a location opens its own page, not its site": (
        "get_location",
        {"location_key": "l-1"},
        {"site_service": _returning(get_location=_record("l-1", site_key="s-1"))},
        "/t/home/standorte/locations/l-1",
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
    [({"plant_key": "p-1"}, f"{_PLANT}#diary"), ({"location_key": "l-1"}, "/t/home/tagebuch")],
)
async def test_an_entry_without_a_plant_opens_the_diary_of_the_garden(anchor: dict[str, str], expected: str) -> None:
    tool = load_tools().get("get_diary_entry")
    services = {
        "plant_diary_service": _returning(get_entry_for_tenant=_diary_entry(**anchor)),
        "plant_instance_service": _returning(get_plant=None),
    }

    response = await tool.run(_ctx(**services), tool.Input(entry_key="de-1"))

    assert [link.url for link in response.links] == [expected]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("finding", "fragment"),
    [
        ({}, ""),  # a clean check is no event of the plant's history
        ({"symptoms_observed": ["spots"]}, ""),
        ({"detected_pest_keys": ["pest-1"]}, "#timeline"),
        ({"detected_disease_keys": ["dis-1"]}, "#timeline"),
        ({"pressure_level": PestPressureLevel.LOW}, "#timeline"),
    ],
    ids=["clean", "symptom", "pest", "disease", "pressure"],
)
async def test_an_inspection_opens_the_history_only_if_it_appears_there(finding: dict[str, Any], fragment: str) -> None:
    created = Inspection(**{"_key": "i-1", "tenant_key": "t-1", "plant_key": "p-1", "inspector": "x", **finding})
    services = {
        "plant_instance_service": _returning(get_plant=_record("p-1")),
        "ipm_service": _returning(create_inspection=created, get_inspections=([created], 1)),
    }
    tool = load_tools().get("create_inspection")

    response = await tool.execute(_ctx(**services), tool.Input(plant_key="p-1"))

    assert [link.url for link in response.links if link.type == "ui"] == [f"{_PLANT}{fragment}"]
    # The rule is the one of the history itself, not a second opinion on it.
    shown = PlantEventEngine._read_inspection(created.model_dump()) is not None
    assert shown is bool(fragment)


@pytest.mark.parametrize("membership", [_HOME, _CLUB], ids=["home", "club"])
def test_a_link_to_a_header_scoped_route_names_the_garden(membership: McpTenantMembership) -> None:
    """``/api/v1/plant-instances/…`` takes the garden from ``X-Active-Tenant``; the path cannot carry it."""
    link = _ctx(membership).global_link("/plant-instances/p-1/phases/current")

    assert link == {
        "type": "api",
        "url": "/api/v1/plant-instances/p-1/phases/current",
        "tenant": membership.tenant_slug,
    }


@pytest.mark.parametrize("named", ["club", "t-2"])
def test_a_catalogue_link_names_the_garden_the_call_named(named: str) -> None:
    """Without the header a garden's own species answers 404; slug and key both resolve to the slug."""
    ctx = ToolContext(McpPrincipal(account_key="a", display_name="b", memberships=(_HOME, _CLUB)))

    assert ctx.global_link("/species/sp-1", tenant=named)["tenant"] == "club"
    assert ctx.global_link("/species/sp-1") == {"type": "api", "url": "/api/v1/species/sp-1"}


@pytest.mark.parametrize("membership", [_HOME, _CLUB], ids=["home", "club"])
def test_a_ui_link_names_the_garden_it_acts_in(membership: McpTenantMembership) -> None:
    """In the address, where the interface reads it (#3518), and as a field for the agent."""
    ctx = _ctx(membership)

    slug = membership.tenant_slug
    assert ctx.ui_link("/kalender") == {"type": "ui", "url": f"/t/{slug}/kalender", "tenant": slug}


def test_the_payload_of_an_api_link_keeps_its_shape() -> None:
    ctx = _ctx()
    payload = ToolBase._response("s", links=[ctx.ui_link("/kalender"), ctx.api_link("/tasks")]).to_payload()

    assert payload["links"] == [
        {"type": "ui", "url": "/t/home/kalender", "tenant": "home"},
        {"type": "api", "url": "/api/v1/t/home/tasks"},
    ]


def test_an_answer_stored_before_the_field_existed_can_still_be_replayed() -> None:
    stored = {"summary": "s", "data": {}, "links": [{"type": "ui", "url": "/t/home/care"}]}

    assert McpToolResponse(**stored).links == [McpToolLink(type="ui", url="/t/home/care")]
