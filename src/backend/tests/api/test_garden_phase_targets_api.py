"""REQ-003 §3a (F-58, #3460) - ``/t/{slug}/species/{key}/phase-targets`` through the deployed app."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.common.auth import get_current_tenant
from app.common.dependencies import get_auth_provider, get_phase_target_service
from app.common.enums import TenantRole
from app.domain.models.tenant_context import TenantContext
from app.domain.services.phase_target_service import PhaseTargetService
from tests.support.phase_target_fakes import FakeGardenPhaseTargetRepository, FakePhaseCatalogue, FakeSpeciesOwners

_VEG = {"phase_name": "vegetative"}


@pytest.fixture
def repo() -> FakeGardenPhaseTargetRepository:
    return FakeGardenPhaseTargetRepository()


@pytest.fixture
def catalogue() -> FakePhaseCatalogue:
    catalogue = FakePhaseCatalogue()
    catalogue.add(
        "tomato",
        "vegetative",
        light_ppfd_target=400,
        photoperiod_hours=18.0,
        temperature_day_c=24.0,
        temperature_night_c=19.0,
        humidity_day_percent=65,
        vpd_target_kpa=1.0,
    )
    catalogue.add("secret", "vegetative")
    catalogue.names["tomato"] = {"ripening"}
    return catalogue


@pytest.fixture
def client(repo: FakeGardenPhaseTargetRepository, catalogue: FakePhaseCatalogue) -> Iterator[TestClient]:
    from app.main import app

    def _ctx(request: Request) -> TenantContext:
        slug = request.path_params["tenant_slug"]
        role = TenantRole(request.headers.get("X-Test-Role", "grower"))
        return TenantContext(tenant_key=f"key-{slug}", tenant_slug=slug, user_key="ana", role=role)

    app.dependency_overrides[get_current_tenant] = _ctx
    app.dependency_overrides[get_auth_provider] = lambda: SimpleNamespace()
    app.dependency_overrides[get_phase_target_service] = lambda: PhaseTargetService(
        catalogue,  # type: ignore[arg-type]
        repo,
        FakeSpeciesOwners(tomato="", secret="key-club"),  # type: ignore[arg-type]
    )
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def _url(species: str = "tomato", garden: str = "garden", tail: str = "/phase") -> str:
    return f"/api/v1/t/{garden}/species/{species}/phase-targets{tail}"


def _patch(client: TestClient, body: dict[str, Any], phase: str = "vegetative", role: str = "grower", **where: str):
    return client.patch(_url(**where), params={"phase_name": phase}, json=body, headers={"X-Test-Role": role})


@pytest.mark.parametrize("role", ["grower", "lead"])
def test_a_grower_and_a_lead_set_and_reset(
    client: TestClient, repo: FakeGardenPhaseTargetRepository, catalogue: FakePhaseCatalogue, role: str
) -> None:
    changed = _patch(client, {"photoperiod_hours": 16, "co2_ppm": 700}, role=role)

    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["targets"]["photoperiod_hours"] == {"value": 16, "catalogue_value": 18, "source": "garden"}
    assert body["targets"]["light_ppfd_target"] == {"value": 400, "catalogue_value": 400, "source": "catalogue"}
    assert body["has_own_values"] is True
    assert client.get(_url(), params=_VEG).json() == body

    catalogue.add("tomato", "vegetative", photoperiod_hours=17.0, vpd_target_kpa=1.0)
    one = _patch(client, {"photoperiod_hours": None}, role=role).json()
    assert one["targets"]["photoperiod_hours"] == {"value": 17, "catalogue_value": 17, "source": "catalogue"}
    assert one["targets"]["co2_ppm"] == {"value": 700, "catalogue_value": None, "source": "garden"}

    last = _patch(client, {"co2_ppm": None}, role=role).json()
    assert last["has_own_values"] is False
    assert repo.records == {}


def test_a_viewer_reads_and_does_not_write(client: TestClient, repo: FakeGardenPhaseTargetRepository) -> None:
    viewer = {"X-Test-Role": "viewer"}

    assert _patch(client, {"photoperiod_hours": 16}, role="viewer").status_code == 403
    assert repo.writes == 0
    assert client.get(_url(), params=_VEG, headers=viewer).status_code == 200
    assert client.get(_url(tail=""), headers=viewer).status_code == 200


def test_another_garden_keeps_the_catalogue(client: TestClient) -> None:
    _patch(client, {"photoperiod_hours": 16})

    other = client.get(_url(garden="club"), params=_VEG).json()
    assert other["targets"]["photoperiod_hours"]["value"] == 18
    assert client.get(_url(garden="club", tail="")).json() == {"phases": []}


@pytest.mark.parametrize("species", ["secret", "unknown"])
def test_a_species_the_garden_cannot_see_is_not_found(
    client: TestClient, repo: FakeGardenPhaseTargetRepository, species: str
) -> None:
    assert client.get(_url(species), params=_VEG).status_code == 404
    assert client.get(_url(species, tail="")).status_code == 404
    assert _patch(client, {"photoperiod_hours": 16}, species=species).status_code == 404
    assert repo.writes == 0
    assert _patch(client, {"photoperiod_hours": 16}, species="secret", garden="club").status_code == 200


def test_values_of_a_species_no_longer_readable_can_only_be_reset(
    client: TestClient, repo: FakeGardenPhaseTargetRepository
) -> None:
    repo.change("secret", "vegetative", {"photoperiod_hours": 16.0}, tenant_key="key-garden")

    assert _patch(client, {"photoperiod_hours": 15}, species="secret").status_code == 404
    assert _patch(client, {"photoperiod_hours": None, "co2_ppm": 900}, species="secret").status_code == 404
    assert _patch(client, {}, species="secret").status_code == 404
    assert _patch(client, {"photoperiod_hours": None}, species="secret", role="viewer").status_code == 403
    assert _patch(client, {"photoperiod_hours": None}, species="secret").status_code == 200

    assert repo.records == {}
    assert _patch(client, {"photoperiod_hours": None}, species="secret").status_code == 404, "nothing stored any more"


def test_an_unknown_phase_is_not_found(client: TestClient, repo: FakeGardenPhaseTargetRepository) -> None:
    assert client.get(_url(), params={"phase_name": "nope"}).status_code == 404
    assert _patch(client, {"photoperiod_hours": 16}, phase="nope").status_code == 404
    assert _patch(client, {"photoperiod_hours": None}, phase="nope").status_code == 404
    assert repo.writes == 0


def test_a_phase_without_a_catalogue_value_takes_an_own_one(client: TestClient) -> None:
    body = _patch(client, {"temperature_day_c": 21}, phase="ripening").json()

    assert body["has_catalogue_profile"] is False
    assert body["targets"]["temperature_day_c"] == {"value": 21, "catalogue_value": None, "source": "garden"}
    assert body["targets"]["co2_ppm"]["source"] == "none"


@pytest.mark.parametrize(
    "body",
    [
        {"light_ppfd_target": 2001},
        {"photoperiod_hours": 24.5},
        {"temperature_day_c": 46},
        {"temperature_night_c": -11},
        {"humidity_day_percent": 101},
        {"vpd_target_kpa": 5.1},
        {"co2_ppm": 2001},
        {"vpd_target_kpa": 1.0, "no_vpd_target": True},
        {"light_spectrum": {"red": 1}},
    ],
)
def test_impossible_values_are_refused(
    client: TestClient, repo: FakeGardenPhaseTargetRepository, body: dict[str, Any]
) -> None:
    assert _patch(client, body).status_code == 422
    assert repo.writes == 0


def test_a_night_not_cooler_than_the_effective_day_is_refused_with_both_values(
    client: TestClient, repo: FakeGardenPhaseTargetRepository
) -> None:
    refused = _patch(client, {"temperature_night_c": 24})

    assert refused.status_code == 422
    (detail,) = refused.json()["details"]
    assert (detail["field"], detail["code"]) == ("temperature_night_c", "NIGHT_NOT_COOLER")
    assert "24 °C, garden" in detail["reason"]
    assert "24 °C, catalogue" in detail["reason"]
    assert repo.writes == 0
    assert _patch(client, {"temperature_night_c": 24, "temperature_day_c": 27}).status_code == 200
    assert _patch(client, {"temperature_day_c": None}).status_code == 422, "the reset would break the pair"


def test_a_pair_the_catalogue_broke_does_not_block_another_field(
    client: TestClient, catalogue: FakePhaseCatalogue
) -> None:
    _patch(client, {"temperature_night_c": 20})
    catalogue.add("tomato", "vegetative", temperature_day_c=20.0, temperature_night_c=15.0)

    body = client.get(_url(), params=_VEG).json()
    (note,) = [n for n in body["notes"] if n["code"] == "night_not_cooler"]
    assert (note["value"], note["reference_value"]) == (20, 20)
    assert _patch(client, {"photoperiod_hours": 17}).status_code == 200


def test_a_far_value_is_stored_with_a_note(client: TestClient) -> None:
    body = _patch(client, {"light_ppfd_target": 900}).json()

    assert body["targets"]["light_ppfd_target"]["value"] == 900
    (note,) = body["notes"]
    assert (note["code"], note["field"]) == ("far_from_catalogue", "light_ppfd_target")


def test_no_vpd_target_differs_from_not_set(client: TestClient) -> None:
    none = _patch(client, {"no_vpd_target": True}).json()["targets"]["vpd_target_kpa"]
    assert none == {"value": None, "catalogue_value": 1, "source": "garden"}

    number = _patch(client, {"vpd_target_kpa": 1.1}).json()["targets"]["vpd_target_kpa"]
    assert number["value"] == 1.1

    _patch(client, {"no_vpd_target": True})
    reset = _patch(client, {"no_vpd_target": False}).json()
    assert reset["targets"]["vpd_target_kpa"]["source"] == "catalogue"
    assert reset["has_own_values"] is False


def test_resetting_the_vpd_target_also_ends_no_vpd_target(
    client: TestClient, repo: FakeGardenPhaseTargetRepository
) -> None:
    _patch(client, {"no_vpd_target": True})

    reset = _patch(client, {"vpd_target_kpa": None}).json()

    assert reset["targets"]["vpd_target_kpa"]["source"] == "catalogue"
    assert repo.records == {}


def test_a_refused_night_states_both_temperatures_as_numbers(client: TestClient) -> None:
    (detail,) = _patch(client, {"temperature_night_c": 24.5}).json()["details"]

    assert (detail["value"], detail["reference_value"]) == (24.5, 24)


def test_values_of_a_phase_that_is_gone_are_listed_and_only_removable(
    client: TestClient, repo: FakeGardenPhaseTargetRepository, catalogue: FakePhaseCatalogue
) -> None:
    _patch(client, {"photoperiod_hours": 16})
    del catalogue.profiles[("tomato", "vegetative")]

    (orphan,) = client.get(_url(tail="")).json()["phases"]
    assert (orphan["phase_name"], orphan["phase_exists"]) == ("vegetative", False)
    assert orphan["targets"]["photoperiod_hours"]["value"] == 16
    assert _patch(client, {"photoperiod_hours": 15}).status_code == 404
    assert _patch(client, {"photoperiod_hours": None}).status_code == 200
    assert repo.records == {}
