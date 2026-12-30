"""F-35 acceptance-6: after a manual change into ``bolting`` the loss dialog suggests that cause - on the real path.

The catalogue is written by the real seed run, the plant stands on a key of its phase sequence, the change and the
query go through the real routers, services and repositories. No repository is a double and no key is one of a legacy
growth phase: the E6 tests before F-35 had both and stayed green while the marker never arrived in production. Only the
authentication is replaced; tenant, membership and role are read from the database.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_premature_bolting_reach.py -v
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from app.api.v1.phases.router import router as phases_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.api.v1.planting_runs.tenant_router import router as runs_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.domain.models.membership import Membership
from app.domain.models.user import User
from app.migrations.framework.runner import run_pending_migrations
from app.migrations.seeds.registry import run_seeds
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the seeded catalogue, the plant and its history live on a real server"),
]

_USER = User.model_validate({"_key": "u-grower", "email": "grower@example.com", "display_name": "Grower"})
_TENANT, _SLUG = "t-garden", "garden"


@pytest.fixture(scope="module")
def db():  # type: ignore[no-untyped-def]
    """A fresh installation as the first boot leaves it: migrations, then every seed job."""
    name = run_database_name("premature_bolting_reach")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        run_pending_migrations(database)
        run_seeds(database)
        database.collection("users").insert(
            {"_key": _USER.key, "email": _USER.email, "display_name": "Grower", "is_active": True}
        )
        tenant = {"_key": _TENANT, "name": "Garden", "slug": _SLUG, "tenant_type": "organization", "status": "active"}
        database.collection("tenants").insert({**tenant, "owner_user_key": _USER.key, "max_members": 10})
        ArangoMembershipRepository(database).create(
            Membership(user_key=_USER.key or "", tenant_key=_TENANT, role=TenantRole.GROWER, is_active=True)
        )
        yield database
        system.delete_database(name)


@pytest.fixture(scope="module")
def client(db: Any) -> TestClient:
    app = FastAPI()
    app.include_router(phases_router, prefix="/api/v1")
    app.include_router(plants_router, prefix="/api/v1/t/{tenant_slug}")
    app.include_router(runs_router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: _USER
    return TestClient(app, headers={ACTIVE_TENANT_HEADER: _SLUG})


def _entry_key(db: Any, species: str, phase: str) -> str:
    """The key of ``phase`` in the sequence the species is bound to."""
    rows = db.aql.execute(
        """
        FOR s IN species FILTER s.scientific_name == @species
          FOR sequence IN 1..1 OUTBOUND s has_phase_sequence
            FOR e IN phase_sequence_entries FILTER e.phase_sequence_key == sequence._key
              FILTER DOCUMENT("phase_definitions", e.phase_definition_key).name == @phase
              RETURN e._key
        """,
        bind_vars={"species": species, "phase": phase},
    )
    (key,) = list(rows)
    return str(key)


def _create(client: TestClient, db: Any, species: str, phase: str, tag: str = "") -> Response:
    species_key = next(iter(db.collection("species").find({"scientific_name": species})))["_key"]
    return client.post(
        f"/api/v1/t/{_SLUG}/plant-instances",
        json={
            "instance_id": f"{tag}{species}-{phase}".replace(" ", "-").upper()[:40],
            "species_key": species_key,
            "planted_on": "2026-05-01",
            "current_phase_key": _entry_key(db, species, phase),
        },
    )


def _plant(client: TestClient, db: Any, species: str, phase: str, tag: str = "") -> str:
    response = _create(client, db, species, phase, tag)
    assert response.status_code == 201, response.text
    key: str = response.json()["key"]
    return key


def _bolt(client: TestClient, db: Any, plant: str, species: str) -> None:
    response = client.post(
        f"/api/v1/plant-instances/{plant}/phases/transition",
        json={"target_phase_key": _entry_key(db, species, "bolting")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["current_phase"] == "bolting"


def _suggested(client: TestClient, plant: str) -> str | None:
    response = client.get(f"/api/v1/t/{_SLUG}/plant-instances/{plant}/termination-options")
    assert response.status_code == 200, response.text
    cause: str | None = response.json()["suggested_cause"]
    return cause


def _open_entry(db: Any, plant: str) -> dict[str, Any]:
    rows = db.aql.execute(
        "FOR h IN 1..1 OUTBOUND CONCAT('plant_instances/', @p) phase_history_edge FILTER h.exited_at == null RETURN h",
        bind_vars={"p": plant},
    )
    (entry,) = list(rows)
    return dict(entry)


@pytest.mark.parametrize("species", ["Lactuca sativa", "Spinacia oleracea"])
def test_bolting_out_of_the_harvest_phase_suggests_the_cause(client: TestClient, db: Any, species: str) -> None:
    plant = _plant(client, db, species, "ripening")
    assert _suggested(client, plant) is None
    assert client.get(f"/api/v1/plant-instances/{plant}/phases/current").json()["is_off_path"] is False
    _bolt(client, db, plant, species)
    # What the page needs to stop promising a harvest date.
    assert client.get(f"/api/v1/plant-instances/{plant}/phases/current").json()["is_off_path"] is True
    assert _open_entry(db, plant)["is_premature"] is True
    assert _suggested(client, plant) == "bolting"


@pytest.mark.parametrize(
    ("species", "phase"),
    [
        # On the same sequence as lettuce, but not one of the thirteen.
        ("Satureja hortensis", "ripening"),
        # One of the thirteen, from a phase it does not name.
        ("Spinacia oleracea", "seedling"),
    ],
)
def test_outside_the_declaration_the_change_is_accepted_and_suggests_nothing(
    client: TestClient, db: Any, species: str, phase: str
) -> None:
    plant = _plant(client, db, species, phase)
    _bolt(client, db, plant, species)
    assert _open_entry(db, plant)["is_premature"] is False
    assert _suggested(client, plant) is None


@pytest.mark.parametrize(
    "body",
    [{}, {"termination_type": "harvested"}, {"termination_type": "died", "termination_cause": "bolting"}],
    ids=["removed", "harvested", "died"],
)
def test_a_bolted_plant_ends_like_any_other(client: TestClient, db: Any, body: dict[str, str]) -> None:
    """acceptance-5: the off-path phase is no dead end; the plant can be harvested, removed or recorded as a loss."""
    plant = _plant_in(client, db, f"ENDS-{body.get('termination_type', 'removed')}".upper(), "ripening")
    _bolt(client, db, plant, "Lactuca sativa")
    response = client.post(f"/api/v1/t/{_SLUG}/plant-instances/{plant}/remove", json=body)
    assert response.status_code == 200, response.text
    assert db.collection("plant_instances").get(plant)["removed_on"] is not None


def test_a_new_plant_cannot_start_in_bolting(client: TestClient, db: Any) -> None:
    response = _create(client, db, "Lactuca sativa", "bolting")
    assert response.status_code == 422, response.text
    assert response.json()["details"][0]["code"] == "PHASE_NOT_IN_SEQUENCE"


def test_a_fresh_installation_declares_exactly_the_thirteen_species(db: Any) -> None:
    rows = db.aql.execute(
        "FOR s IN species FILTER LENGTH(s.premature_bolting_from_phases || []) > 0 RETURN s.scientific_name"
    )
    assert len(list(rows)) == 13


def test_the_declaration_of_another_tenants_private_species_is_not_read(db: Any) -> None:
    private = {"_key": "sp-private", "scientific_name": "Lactuca privata", "tenant_key": "t-other"}
    db.collection("species").insert({**private, "premature_bolting_from_phases": ["vegetative"]})
    repo = ArangoPhaseSequenceRepository(db)
    assert repo.get_premature_bolting_phases("sp-private", tenant_key="t-other") == ["vegetative"]
    assert repo.get_premature_bolting_phases("sp-private", tenant_key=_TENANT) == []
    db.collection("tenant_has_access").insert({"_from": f"tenants/{_TENANT}", "_to": "species/sp-private"})
    assert repo.get_premature_bolting_phases("sp-private", tenant_key=_TENANT) == ["vegetative"]


def _put_run(db: Any, key: str, species: str, phase: str, plants: list[str]) -> str:
    """An active run of ``plants`` standing on ``phase``; returns its URL."""
    species_key = next(iter(db.collection("species").find({"scientific_name": species})))["_key"]
    started = "2026-05-01T00:00:00+00:00"
    run = {"_key": key, "tenant_key": _TENANT, "name": key, "run_type": "monoculture", "status": "active"}
    phase_key = _entry_key(db, species, phase)
    db.collection("planting_runs").insert(
        {**run, "current_phase_key": phase_key, "current_phase_started_at": started, "started_at": started}
    )
    entry = {"run_key": key, "tenant_key": _TENANT, "species_key": species_key, "quantity": max(len(plants), 1)}
    db.collection("planting_run_entries").insert({**entry, "id_prefix": "SAL"})
    for plant in plants:
        db.collection("run_contains").insert({"_from": f"planting_runs/{key}", "_to": f"plant_instances/{plant}"})
    return f"/api/v1/t/{_SLUG}/planting-runs/{key}"


def _plant_in(client: TestClient, db: Any, name: str, phase: str) -> str:
    species_key = next(iter(db.collection("species").find({"scientific_name": "Lactuca sativa"})))["_key"]
    body = {"instance_id": name, "species_key": species_key, "planted_on": "2026-05-01"}
    response = client.post(
        f"/api/v1/t/{_SLUG}/plant-instances",
        json={**body, "current_phase_key": _entry_key(db, "Lactuca sativa", phase)},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["key"])


def test_a_run_owned_plant_bolts_alone_and_keeps_its_phase_on_detach(client: TestClient, db: Any) -> None:
    bolted, other = _plant_in(client, db, "RUN-A1", "ripening"), _plant_in(client, db, "RUN-A2", "vegetative")
    run = _put_run(db, "run-a", "Lactuca sativa", "ripening", [bolted, other])
    # The one change of a single plant an active run leaves to it (REQ-003 §3 1a).
    _bolt(client, db, bolted, "Lactuca sativa")
    listed = {p["key"]: p["current_phase"] for p in client.get(f"{run}/plants").json()}
    assert listed == {bolted: "bolting", other: "vegetative"}

    entry, replaced = _open_entry(db, bolted), _open_entry(db, other)
    # The plant is in its second cycle and stands on its phase longer than the run on the run's.
    db.collection("phase_histories").update(
        {"_key": replaced["_key"], "cycle_number": 2, "entered_at": "2026-04-20T00:00:00+00:00"}
    )
    db.collection("planting_runs").update({"_key": "run-a", "current_phase_started_at": "2026-05-10T00:00:00+00:00"})
    for plant in (bolted, other):
        response = client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"})
        assert response.status_code == 200, response.text
    plants = db.collection("plant_instances")
    assert plants.get(bolted)["current_phase_key"] == _entry_key(db, "Lactuca sativa", "bolting")
    assert _open_entry(db, bolted) == entry
    assert _suggested(client, bolted) == "bolting"
    # Every other plant takes the phase of its run, in one open entry that carries the name.
    assert plants.get(other)["current_phase_key"] == _entry_key(db, "Lactuca sativa", "ripening")
    opened, closed = _open_entry(db, other), db.collection("phase_histories").get(replaced["_key"])
    assert (opened["phase_name"], opened["cycle_number"]) == ("ripening", 2)
    # The plant takes over the start of the run's phase (REQ-013); its own entry ends there, twenty days long.
    assert closed["exited_at"] == opened["entered_at"] == plants.get(other)["current_phase_started_at"]
    assert datetime.fromisoformat(opened["entered_at"]) == datetime(2026, 5, 10, tzinfo=UTC)
    assert closed["actual_duration_days"] == 20
    assert closed["transition_reason"] == "detach_from_run"


def test_detaching_sets_no_plant_back(client: TestClient, db: Any) -> None:
    """REQ-013: further along is read from the plant's own sequence; the flowering carrot is behind ``ripening``."""
    ahead, behind = _plant_in(client, db, "RUN-P1", "senescence"), _plant_in(client, db, "RUN-P2", "vegetative")
    carrot_ahead, carrot_behind = (
        _plant(client, db, "Daucus carota", phase, "RUN-P-") for phase in ("senescence", "flowering")
    )
    members = [ahead, behind, carrot_ahead, carrot_behind]
    run = _put_run(db, "run-p", "Lactuca sativa", "ripening", members)
    db.collection("planting_runs").update({"_key": "run-p", "current_phase_started_at": "2026-05-10T00:00:00+00:00"})
    for plant in members:
        entry = {"_key": _open_entry(db, plant)["_key"], "entered_at": "2026-04-20T00:00:00+00:00"}
        db.collection("phase_histories").update(entry)
    plants = db.collection("plant_instances")
    kept = {plant: (plants.get(plant), _entries(db, plant)) for plant in (ahead, carrot_ahead)}
    copied = {}
    for plant in members:
        response = client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"})
        assert response.status_code == 200, response.text
        copied[plant] = response.json()["copied_phase"]
    ripening = _entry_key(db, "Lactuca sativa", "ripening")
    assert copied == {ahead: None, behind: ripening, carrot_ahead: None, carrot_behind: ripening}
    assert {plant: (plants.get(plant), _entries(db, plant)) for plant in kept} == kept
    for plant in (behind, carrot_behind):
        opened = _open_entry(db, plant)
        assert opened["phase_name"] == "ripening"
        assert opened["entered_at"] == plants.get(plant)["current_phase_started_at"]
        assert datetime.fromisoformat(opened["entered_at"]) == datetime(2026, 5, 10, tzinfo=UTC)
    edges = db.collection("run_contains").find({"_from": "planting_runs/run-p"})
    assert all(edge.get("detached_at") for edge in edges)


def test_detaching_never_begins_an_entry_before_the_end_of_the_previous_one(client: TestClient, db: Any) -> None:
    plant = _plant_in(client, db, "RUN-F1", "vegetative")
    run = _put_run(db, "run-f", "Lactuca sativa", "ripening", [plant])
    replaced = _open_entry(db, plant)["_key"]
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    db.collection("phase_histories").update({"_key": replaced, "entered_at": tomorrow})
    assert client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"}).status_code == 200
    closed, opened = db.collection("phase_histories").get(replaced), _open_entry(db, plant)
    assert datetime.fromisoformat(closed["exited_at"]) == datetime.fromisoformat(tomorrow)
    assert opened["entered_at"] == closed["exited_at"]


def test_a_run_left_on_the_legacy_bolting_hands_it_to_no_healthy_plant(client: TestClient, db: Any) -> None:
    """Migration v0116 leaves such a run where it stands (``runs_left``)."""
    db.collection("growth_phases").insert(
        {
            "_key": "gp-legacy-bolting",
            "name": "bolting",
            "lifecycle_key": "lc-legacy",
            "typical_duration_days": 21,
            "sequence_order": 3,
        }
    )
    plant = _plant_in(client, db, "RUN-G1", "vegetative")
    run = _put_run(db, "run-g", "Lactuca sativa", "vegetative", [plant])
    db.collection("planting_runs").update({"_key": "run-g", "current_phase_key": "gp-legacy-bolting"})
    entry = _open_entry(db, plant)
    response = client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"})
    assert response.status_code == 200, response.text
    assert response.json()["copied_phase"] is None
    assert db.collection("plant_instances").get(plant)["current_phase_key"] == _entry_key(
        db, "Lactuca sativa", "vegetative"
    )
    assert _open_entry(db, plant) == entry


def test_detaching_a_plant_on_the_phase_of_its_run_leaves_its_history(client: TestClient, db: Any) -> None:
    plant = _plant_in(client, db, "RUN-C1", "ripening")
    run = _put_run(db, "run-c", "Lactuca sativa", "ripening", [plant])
    entry = _open_entry(db, plant)
    assert client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"}).status_code == 200
    assert _open_entry(db, plant) == entry


def test_a_run_takes_its_phase_from_the_first_adopted_plant_on_the_path(client: TestClient, db: Any) -> None:
    bolted, other = _plant_in(client, db, "RUN-D1", "ripening"), _plant_in(client, db, "RUN-D2", "vegetative")
    _bolt(client, db, bolted, "Lactuca sativa")
    run = _put_run(db, "run-d", "Lactuca sativa", "vegetative", [])
    db.collection("planting_runs").update({"_key": "run-d", "current_phase_key": None})
    response = client.post(f"{run}/adopt-plants", json={"plant_keys": [bolted, other]})
    assert response.status_code == 200, response.text
    assert response.json()["adopted_count"] == 2
    phase_key = db.collection("planting_runs").get("run-d")["current_phase_key"]
    assert phase_key == _entry_key(db, "Lactuca sativa", "vegetative")


def test_a_run_does_not_bolt_and_its_own_change_closes_the_previous_entry(client: TestClient, db: Any) -> None:
    run = _put_run(db, "run-b", "Lactuca sativa", "vegetative", [])
    bolting = {"target_phase_key": _entry_key(db, "Lactuca sativa", "bolting")}
    refused = client.post(f"{run}/transition", json=bolting)
    assert refused.status_code == 422, refused.text
    assert refused.json()["details"][0]["code"] == "PHASE_NOT_IN_SEQUENCE"
    for phase in ("ripening", "senescence"):
        response = client.post(f"{run}/transition", json={"target_phase_key": _entry_key(db, "Lactuca sativa", phase)})
        assert response.status_code == 200, response.text
        assert _open_entry(db, "run-b")["phase_key"] == _entry_key(db, "Lactuca sativa", phase)


@pytest.mark.parametrize("target", ["unknown", "foreign"])
def test_a_run_refuses_a_phase_that_is_unknown_or_of_another_species(client: TestClient, db: Any, target: str) -> None:
    name = f"run-e-{target}"
    run = _put_run(db, name, "Lactuca sativa", "vegetative", [])
    opened = client.post(f"{run}/transition", json={"target_phase_key": _entry_key(db, "Lactuca sativa", "ripening")})
    assert opened.status_code == 200, opened.text
    stored, entry = db.collection("planting_runs").get(name), _open_entry(db, name)
    key = "no-such-phase" if target == "unknown" else _entry_key(db, "Solanum lycopersicum", "vegetative")
    refused = client.post(f"{run}/transition", json={"target_phase_key": key})
    assert refused.status_code == 422, refused.text
    assert refused.json()["details"][0]["code"] == "PHASE_NOT_IN_SEQUENCE"
    assert db.collection("planting_runs").get(name) == stored
    assert _open_entry(db, name) == entry


def _transition(client: TestClient, plant: str, phase_key: str, **body: Any) -> Response:
    url = f"/api/v1/plant-instances/{plant}/phases/transition"
    return client.post(url, json={"target_phase_key": phase_key, **body})


def _entries(db: Any, plant: str) -> list[dict[str, Any]]:
    query = (
        "FOR h IN 1..1 OUTBOUND CONCAT('plant_instances/', @p) phase_history_edge SORT h.entered_at, h._key RETURN h"
    )
    return [dict(row) for row in db.aql.execute(query, bind_vars={"p": plant})]


@pytest.mark.parametrize("force", [False, True], ids=["plain", "force"])
def test_a_plant_of_an_active_run_does_not_change_phase_alone(client: TestClient, db: Any, force: bool) -> None:
    """REQ-003 §3 1a. ``force`` lifts the order of the phases, not the ownership of the run."""
    name = f"run-h-{force}".lower()
    plant = _plant_in(client, db, name.upper(), "vegetative")
    _put_run(db, name, "Lactuca sativa", "vegetative", [plant])
    stored, entries = db.collection("plant_instances").get(plant), _entries(db, plant)
    refused = _transition(client, plant, _entry_key(db, "Lactuca sativa", "ripening"), force=force)
    assert refused.status_code == 409, refused.text
    body = refused.json()
    assert body["error_code"] == "phase.run_owned"
    detail = body["details"][0]
    assert (detail["code"], detail["run_key"], detail["plant_key"]) == ("phase.run_owned", name, plant)
    assert detail["remediation"] == f"POST /api/v1/t/{{tenant_slug}}/planting-runs/{name}/transition"
    assert db.collection("plant_instances").get(plant) == stored
    assert _entries(db, plant) == entries


def test_the_bolting_of_another_sequence_is_no_exception(client: TestClient, db: Any) -> None:
    plant = _plant_in(client, db, "RUN-I1", "vegetative")
    _put_run(db, "run-i", "Lactuca sativa", "vegetative", [plant])
    foreign = _entry_key(db, "Daucus carota", "bolting")
    assert foreign != _entry_key(db, "Lactuca sativa", "bolting")
    assert _transition(client, plant, foreign).status_code == 409


@pytest.mark.parametrize("state", ["planned", "harvesting", "completed", "cancelled", "detached", "foreign"])
def test_only_an_attached_plant_of_an_active_own_run_is_blocked(client: TestClient, db: Any, state: str) -> None:
    name = f"run-j-{state}"
    plant = _plant_in(client, db, name.upper(), "vegetative")
    run = _put_run(db, name, "Lactuca sativa", "vegetative", [plant])
    if state == "detached":
        assert client.post(f"{run}/plants/{plant}/detach", json={"reason": "own bed"}).status_code == 200
    elif state == "foreign":
        # A legacy edge of another tenant's run is not followed, and its key is not disclosed.
        db.collection("planting_runs").update({"_key": name, "tenant_key": "t-other"})
    else:
        db.collection("planting_runs").update({"_key": name, "status": state})
    response = _transition(client, plant, _entry_key(db, "Lactuca sativa", "ripening"))
    assert response.status_code == 200, response.text
    assert response.json()["current_phase"] == "ripening"


def test_a_run_takes_its_plants_along(client: TestClient, db: Any) -> None:
    """REQ-013 §4.3: one instant, one closed and one new entry per plant; bolted, removed and further plants stay."""
    behind, ahead, there, bolted, gone, detached = (
        _plant_in(client, db, f"RUN-K{index}", phase)
        for index, phase in enumerate(["vegetative", "senescence", "ripening", "ripening", "vegetative", "vegetative"])
    )
    run = _put_run(db, "run-k", "Lactuca sativa", "vegetative", [behind, ahead, there, bolted, gone, detached])
    _bolt(client, db, bolted, "Lactuca sativa")
    db.collection("plant_instances").update({"_key": gone, "removed_on": "2026-06-01"})
    assert client.post(f"{run}/plants/{detached}/detach", json={"reason": "own bed"}).status_code == 200
    db.collection("phase_histories").update({"_key": _open_entry(db, behind)["_key"], "cycle_number": 2})
    waiting = {"status": "dormant", "entity_type": "plant_instance", "trigger_phase": "ripening", "tenant_key": _TENANT}
    db.collection("tasks").insert({**waiting, "_key": "task-k", "name": "Check heads", "entity_key": behind})
    untouched = {plant: _entries(db, plant) for plant in (ahead, there, bolted, gone, detached)}
    stored_ahead = db.collection("plant_instances").get(ahead)

    ripening = _entry_key(db, "Lactuca sativa", "ripening")
    response = client.post(f"{run}/transition", json={"target_phase_key": ripening})
    assert response.status_code == 200, response.text
    assert response.json()["moved_plant_keys"] == [behind]
    assert {row["plant_key"]: row["reason"] for row in response.json()["skipped"]} == {
        ahead: "ahead_of_run",
        bolted: "bolted",
    }
    assert db.collection("plant_instances").get(ahead) == stored_ahead

    started = db.collection("planting_runs").get("run-k")["current_phase_started_at"]
    stored = db.collection("plant_instances").get(behind)
    assert (stored["current_phase_key"], stored["current_phase_started_at"]) == (ripening, started)
    closed, opened = _entries(db, behind)
    assert closed["exited_at"] == opened["entered_at"] == started
    assert opened.get("exited_at") is None
    assert (opened["phase_key"], opened["phase_name"]) == (ripening, "ripening")
    assert closed["transition_reason"] == opened["transition_reason"] == "run_transition"
    assert opened["is_premature"] is False
    assert opened["cycle_number"] == 2
    assert {plant: _entries(db, plant) for plant in untouched} == untouched
    # What waits for the phase of a plant starts as it does when the plant changes alone.
    assert db.collection("tasks").get("task-k")["status"] == "pending"

    listed = {p["key"]: p["current_phase"] for p in client.get(f"{run}/plants").json() if p["removed_on"] is None}
    assert listed == {behind: "ripening", ahead: "senescence", there: "ripening", bolted: "bolting"}


def test_a_plant_of_another_species_takes_the_phase_of_that_name(client: TestClient, db: Any) -> None:
    """A run holds one species (REQ-013 §2); a legacy mixed run moves each plant along its own sequence."""
    lettuce = _plant_in(client, db, "RUN-L1", "seedling")
    carrot = _plant(client, db, "Daucus carota", "seedling")
    houseplant = _plant(client, db, "Monstera deliciosa", "establishment")
    run = _put_run(db, "run-l", "Lactuca sativa", "seedling", [lettuce, carrot, houseplant])
    entries = _entries(db, houseplant)
    target = _entry_key(db, "Lactuca sativa", "vegetative")
    response = client.post(f"{run}/transition", json={"target_phase_key": target})
    assert response.status_code == 200, response.text
    assert sorted(response.json()["moved_plant_keys"]) == sorted([lettuce, carrot])
    assert response.json()["skipped"] == [{"plant_key": houseplant, "reason": "phase_not_in_sequence"}]
    own = _entry_key(db, "Daucus carota", "vegetative")
    assert own != target
    assert _open_entry(db, lettuce)["phase_key"] == target
    assert _open_entry(db, carrot)["phase_key"] == db.collection("plant_instances").get(carrot)["current_phase_key"]
    assert _open_entry(db, carrot)["phase_key"] == own
    assert _entries(db, houseplant) == entries


@pytest.mark.parametrize(("repository", "failing_write"), [("plant", 2), ("run", 1)], ids=["second-plant", "run"])
def test_repeating_a_failed_run_transition_loses_nothing(
    client: TestClient, db: Any, repository: str, failing_write: int
) -> None:
    """The plants written before the failure are complete: the repeated request finds them there and skips them."""
    name = f"run-q-{repository}"
    members = [_plant_in(client, db, f"{name}-{index}".upper(), "vegetative") for index in range(3)]
    run = _put_run(db, name, "Lactuca sativa", "vegetative", members)
    tasks, plants = db.collection("tasks"), db.collection("plant_instances")
    waiting = {"status": "dormant", "entity_type": "plant_instance", "trigger_phase": "ripening", "tenant_key": _TENANT}
    for plant in members:
        tasks.insert({**waiting, "_key": f"task-{plant}", "name": "Check heads", "entity_key": plant})
    ripening = _entry_key(db, "Lactuca sativa", "ripening")

    targets: dict[str, tuple[Any, str]] = {
        "plant": (ArangoPlantInstanceRepository, "write_phase"),
        "run": (ArangoPlantingRunRepository, "enter_phase"),
    }
    owner, method = targets[repository]
    write, writes = getattr(owner, method), []

    def failing_update(self: Any, key: str, model: Any, **kwargs: Any) -> Any:
        writes.append(key)
        if len(writes) == failing_write:
            raise RuntimeError("write lost")
        return write(self, key, model, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, method, failing_update)
        with pytest.raises(RuntimeError, match="write lost"):
            client.post(f"{run}/transition", json={"target_phase_key": ripening})
    early = [plant for plant in members if plants.get(plant)["current_phase_key"] == ripening]
    assert len(early) == (1 if repository == "plant" else 3)
    assert db.collection("planting_runs").get(name)["current_phase_key"] != ripening
    entries = {plant: _entries(db, plant) for plant in early}

    response = client.post(f"{run}/transition", json={"target_phase_key": ripening})
    assert response.status_code == 200, response.text
    assert sorted(response.json()["moved_plant_keys"]) == sorted(set(members) - set(early))
    assert db.collection("planting_runs").get(name)["current_phase_key"] == ripening
    for plant in members:
        assert plants.get(plant)["current_phase_key"] == ripening
        opened = [entry for entry in _entries(db, plant) if entry.get("exited_at") is None]
        assert [entry["phase_key"] for entry in opened] == [ripening]
        assert tasks.get(f"task-{plant}")["status"] == "pending"
    # They keep the instant of the failed request (REQ-013 §4.3).
    assert {plant: _entries(db, plant) for plant in early} == entries


def test_further_along_is_read_from_the_sequence_of_the_plant(client: TestClient, db: Any) -> None:
    """``ripening`` is the fourth phase of lettuce and the seventh of carrot; ``flowering`` of carrot is its sixth."""
    lettuce = _plant_in(client, db, "RUN-M1", "vegetative")
    before, after, there = (_plant(client, db, "Daucus carota", p) for p in ("flowering", "senescence", "ripening"))
    order = {
        (species, phase): db.collection("phase_sequence_entries").get(_entry_key(db, species, phase))["sequence_order"]
        for species, phase in [("Lactuca sativa", "ripening"), ("Daucus carota", "flowering")]
    }
    # The position in the run's sequence would call the flowering carrot further along.
    assert order["Daucus carota", "flowering"] > order["Lactuca sativa", "ripening"]
    run = _put_run(db, "run-m", "Lactuca sativa", "vegetative", [lettuce, before, after, there])
    untouched = {plant: _entries(db, plant) for plant in (after, there)}
    response = client.post(f"{run}/transition", json={"target_phase_key": _entry_key(db, "Lactuca sativa", "ripening")})
    assert response.status_code == 200, response.text
    assert sorted(response.json()["moved_plant_keys"]) == sorted([lettuce, before])
    assert response.json()["skipped"] == [{"plant_key": after, "reason": "ahead_of_run"}]
    assert _open_entry(db, before)["phase_key"] == _entry_key(db, "Daucus carota", "ripening")
    assert {plant: _entries(db, plant) for plant in untouched} == untouched


def test_a_run_set_back_takes_no_plant_back(client: TestClient, db: Any) -> None:
    plant = _plant_in(client, db, "RUN-N1", "ripening")
    run = _put_run(db, "run-n", "Lactuca sativa", "ripening", [plant])
    entries, vegetative = _entries(db, plant), _entry_key(db, "Lactuca sativa", "vegetative")
    response = client.post(f"{run}/transition", json={"target_phase_key": vegetative})
    assert response.status_code == 200, response.text
    assert response.json()["moved_plant_keys"] == []
    assert response.json()["skipped"] == [{"plant_key": plant, "reason": "ahead_of_run"}]
    assert db.collection("planting_runs").get("run-n")["current_phase_key"] == vegetative
    assert _entries(db, plant) == entries


@pytest.mark.parametrize(
    ("run_phase", "restarts"), [("maintenance", True), ("establishment", False)], ids=["next-season", "catching-up"]
)
def test_only_a_run_that_begins_its_next_season_takes_a_perennial_back(
    client: TestClient, db: Any, run_phase: str, restarts: bool
) -> None:
    """REQ-003: the season restart is the one change that may lead back. A run merely behind its plant is none."""
    species, name = "Monstera deliciosa", f"run-o-{run_phase}"
    done, growing = (_plant(client, db, species, phase, f"{run_phase}-") for phase in ("maintenance", "flowering"))
    run = _put_run(db, name, species, run_phase, [done, growing])
    target = _entry_key(db, species, "active_growth")
    # What the run dialog reads to offer the restart: a terminal phase, and the entry its sequence restarts at.
    entries = db.collection("phase_sequence_entries")
    sequence = db.collection("phase_sequences").get(entries.get(target)["phase_sequence_key"])
    assert sequence["cycle_restart_entry_order"] == entries.get(target)["sequence_order"]
    assert entries.get(_entry_key(db, species, run_phase))["is_terminal"] is restarts
    body = {"target_phase_key": target, "target_phase_name": "active_growth"}
    response = client.post(f"{run}/transition", json=body)
    assert response.status_code == 200, response.text
    stays = [growing] if restarts else [done, growing]
    assert response.json()["moved_plant_keys"] == ([done] if restarts else [])
    assert {row["plant_key"]: row["reason"] for row in response.json()["skipped"]} == dict.fromkeys(
        stays, "ahead_of_run"
    )
    assert _open_entry(db, done)["cycle_number"] == (2 if restarts else 1)
    assert (_open_entry(db, done)["phase_key"] == target) is restarts
    assert db.collection("planting_runs").get(name)["current_phase_key"] == target


@pytest.mark.parametrize("module", ["seed_plant_info", "seed_plant_info_extended"])
def test_the_plant_info_seeds_keep_a_stored_declaration(db: Any, module: str) -> None:
    """Each of them writes whole species rows; asserted right after it, not after the job that would restore it."""
    from app.migrations import seed_plant_info, seed_plant_info_extended

    species = db.collection("species")
    name = {"seed_plant_info": "Apium graveolens var. rapaceum", "seed_plant_info_extended": "Allium cepa"}[module]
    stored = next(iter(species.find({"scientific_name": name})))
    assert stored["premature_bolting_from_phases"]
    if module == "seed_plant_info":
        seed_plant_info.run_seed_plant_info()
    else:
        seed_plant_info_extended.run_seed_plant_info_extended()
    after = species.get(stored["_key"])
    assert after["premature_bolting_from_phases"] == stored["premature_bolting_from_phases"]
