"""#3477: ``GET /plant-instances/{key}/phases/current/targets`` - the lookup rule on a real ArangoDB.

A plant on a phase sequence gets the climate and nutrient targets of its species' growth phase of the same name, if
exactly one has it; a plant without one those of the growth phase its key names, if its species has that phase.
Route, service and repositories are the production ones, only the authentication is replaced. The garden planner answers
from the same rule, so every case also compares its light hours.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.phases.router import router as phases_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.garden_plan_repository import ArangoGardenPlanRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.models.membership import Membership
from app.domain.models.user import User
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the lookup is AQL over the catalogue graph"),
]

_USER = User.model_validate({"_key": "u-grower", "email": "grower@example.com", "display_name": "Grower"})
_TENANT, _SLUG, _OTHER = "t-garden", "garden", "t-other"
_CATALOGUE = (
    "species",
    "lifecycle_configs",
    "growth_phases",
    "requirement_profiles",
    "nutrient_profiles",
    "phase_definitions",
    "phase_sequence_entries",
    "has_lifecycle",
    "consists_of",
    "requires_profile",
    "uses_nutrients",
    "tenant_has_access",
    "plant_instances",
)


@pytest.fixture(scope="module")
def database():  # type: ignore[no-untyped-def]
    name = run_database_name("plant_phase_targets")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        database.collection("users").insert(
            {"_key": _USER.key, "email": _USER.email, "display_name": "Grower", "is_active": True}
        )
        tenant = {"name": "Garden", "tenant_type": "organization", "status": "active", "max_members": 10}
        for key, slug in ((_TENANT, _SLUG), (_OTHER, "other")):
            database.collection("tenants").insert(
                {**tenant, "_key": key, "slug": slug, "owner_user_key": _USER.key if key == _TENANT else "u-other"}
            )
        ArangoMembershipRepository(database).create(
            Membership(user_key=_USER.key or "", tenant_key=_TENANT, role=TenantRole.VIEWER, is_active=True)
        )
        yield database
        system.delete_database(name)


@pytest.fixture
def db(database: Any) -> Any:
    """A tomato with ``vegetative`` (18 h, EC 1.4), a pepper with ``vegetative`` (16 h, EC 2.2), one shared sequence."""
    for name in _CATALOGUE:
        database.collection(name).truncate()
    _species(database, "tomato")
    _growth_phase(database, "gp-tomato-veg", "vegetative", "tomato", hours=18.0, ec=1.4)
    _species(database, "pepper")
    _growth_phase(database, "gp-pepper-veg", "vegetative", "pepper", hours=16.0, ec=2.2)
    _entry(database, "e-veg", "vegetative", order=1)
    return database


@pytest.fixture(scope="module")
def client(database: Any) -> TestClient:
    app = FastAPI()
    app.include_router(phases_router, prefix="/api/v1")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: _USER
    return TestClient(app, headers={ACTIVE_TENANT_HEADER: _SLUG})


def _link(db: Any, edges: str, source: str, target: str) -> None:
    db.collection(edges).insert({"_from": source, "_to": target})


def _species(db: Any, key: str, *, tenant: str = "") -> None:
    db.collection("species").insert(
        {
            "_key": key,
            "scientific_name": f"Planta {key}",
            "scientific_name_normalized": f"planta {key}",
            "tenant_key": tenant,
        }
    )
    _lifecycle(db, f"lc-{key}", key)


def _lifecycle(db: Any, key: str, species: str) -> None:
    db.collection("lifecycle_configs").insert({"_key": key, "species_key": species})
    _link(db, "has_lifecycle", f"species/{species}", f"lifecycle_configs/{key}")


def _growth_phase(
    db: Any, key: str, name: str, species: str, *, hours: float | None, ec: float | None, lifecycle: str | None = None
) -> None:
    lifecycle = lifecycle or f"lc-{species}"
    db.collection("growth_phases").insert(
        {"_key": key, "name": name, "lifecycle_key": lifecycle, "typical_duration_days": 30, "sequence_order": 1}
    )
    _link(db, "consists_of", f"lifecycle_configs/{lifecycle}", f"growth_phases/{key}")
    if hours is not None:
        db.collection("requirement_profiles").insert(
            {"_key": f"rp-{key}", "phase_key": key, "photoperiod_hours": hours}
        )
        _link(db, "requires_profile", f"growth_phases/{key}", f"requirement_profiles/rp-{key}")
    if ec is not None:
        db.collection("nutrient_profiles").insert({"_key": f"np-{key}", "phase_key": key, "target_ec_ms": ec})
        _link(db, "uses_nutrients", f"growth_phases/{key}", f"nutrient_profiles/np-{key}")


def _entry(db: Any, key: str, phase: str, *, order: int) -> None:
    db.collection("phase_definitions").insert(
        {"_key": f"def-{phase}", "name": phase, "typical_duration_days": 30}, overwrite=True
    )
    db.collection("phase_sequence_entries").insert(
        {
            "_key": key,
            "phase_sequence_key": "seq-shared",
            "phase_definition_key": f"def-{phase}",
            "sequence_order": order,
        }
    )


def _targets(
    client: TestClient, db: Any, species: str, phase_key: str
) -> tuple[str | None, float | None, float | None]:
    """``(growth phase, light hours, EC)`` the route answers; the planner must state the same light hours."""
    db.collection("plant_instances").insert(
        {
            "_key": "p1",
            "instance_id": "P1",
            "tenant_key": _TENANT,
            "species_key": species,
            "location_key": "bed",
            "planted_on": "2026-05-01",
            "removed_on": None,
            "current_phase_key": phase_key,
        },
        overwrite=True,
    )
    response = client.get("/api/v1/plant-instances/p1/phases/current/targets")
    assert response.status_code == 200, response.text
    body = response.json()
    climate, nutrients = body["requirement_profile"], body["nutrient_profile"]
    hours = climate and climate["photoperiod_hours"]

    (row,) = ArangoGardenPlanRepository(db).load_location_photoperiods("bed", tenant_key=_TENANT)
    assert row.photoperiod_hours == hours, "the planner and the page disagree"
    return body["growth_phase_key"], hours, nutrients and nutrients["target_ec_ms"]


def test_a_plant_on_a_sequence_gets_the_targets_of_its_own_species(client: TestClient, db: Any) -> None:
    assert _targets(client, db, "tomato", "e-veg") == ("gp-tomato-veg", 18.0, 1.4)
    assert _targets(client, db, "pepper", "e-veg") == ("gp-pepper-veg", 16.0, 2.2)


def test_a_plant_without_a_sequence_gets_the_phase_its_key_names(client: TestClient, db: Any) -> None:
    assert _targets(client, db, "tomato", "gp-tomato-veg") == ("gp-tomato-veg", 18.0, 1.4)


def test_a_renamed_growth_phase_has_no_value_for_the_sequence_plant_only(client: TestClient, db: Any) -> None:
    db.collection("growth_phases").update({"_key": "gp-tomato-veg", "name": "leafy"})

    assert _targets(client, db, "tomato", "e-veg") == (None, None, None)
    assert _targets(client, db, "tomato", "gp-tomato-veg") == ("gp-tomato-veg", 18.0, 1.4)


def test_two_growth_phases_of_the_name_are_not_guessed(client: TestClient, db: Any) -> None:
    _lifecycle(db, "lc-tomato-2", "tomato")
    _growth_phase(db, "gp-tomato-veg-2", "vegetative", "tomato", hours=12.0, ec=0.8, lifecycle="lc-tomato-2")

    assert _targets(client, db, "tomato", "e-veg") == (None, None, None)


def test_an_entry_key_shared_with_a_foreign_growth_phase_does_not_reach_it(client: TestClient, db: Any) -> None:
    _growth_phase(db, "4711", "flowering", "pepper", hours=12.0, ec=2.9)
    _entry(db, "4711", "vegetative", order=2)
    assert _targets(client, db, "tomato", "4711") == ("gp-tomato-veg", 18.0, 1.4)

    # The same shared key for a phase the species does not have.
    _growth_phase(db, "4712", "flowering", "pepper", hours=12.0, ec=2.9, lifecycle="lc-pepper")
    _entry(db, "4712", "ripening", order=3)
    assert _targets(client, db, "tomato", "4712") == (None, None, None)


def test_a_phase_without_profiles_has_no_value(client: TestClient, db: Any) -> None:
    _growth_phase(db, "gp-tomato-seedling", "seedling", "tomato", hours=None, ec=None)
    _entry(db, "e-seedling", "seedling", order=2)

    assert _targets(client, db, "tomato", "e-seedling") == ("gp-tomato-seedling", None, None)


def test_the_private_species_of_another_tenant_gives_nothing_until_it_is_granted(client: TestClient, db: Any) -> None:
    _species(db, "secret", tenant=_OTHER)
    _growth_phase(db, "gp-secret-veg", "vegetative", "secret", hours=13.0, ec=1.1)
    assert _targets(client, db, "secret", "e-veg") == (None, None, None)

    _link(db, "tenant_has_access", f"tenants/{_TENANT}", "species/secret")
    assert _targets(client, db, "secret", "e-veg") == ("gp-secret-veg", 13.0, 1.1)


def test_a_growth_phase_of_another_species_gives_nothing(client: TestClient, db: Any) -> None:
    """The plant's species was changed and its phase key kept: the key names a phase of the former species."""
    assert _targets(client, db, "pepper", "gp-tomato-veg") == (None, None, None)

    (row,) = ArangoGardenPlanRepository(db).load_location_photoperiods("bed", tenant_key=_TENANT)
    assert (row.phase_code, row.phase_name) == ("vegetative", "vegetative"), "the phase itself keeps its name"


def test_a_growth_phase_of_an_unreadable_species_gives_nothing_until_it_is_granted(client: TestClient, db: Any) -> None:
    _species(db, "secret", tenant=_OTHER)
    _growth_phase(db, "gp-secret-veg", "vegetative", "secret", hours=13.0, ec=1.1)
    assert _targets(client, db, "secret", "gp-secret-veg") == (None, None, None)
    assert _targets(client, db, "tomato", "gp-secret-veg") == (None, None, None)

    _link(db, "tenant_has_access", f"tenants/{_TENANT}", "species/secret")
    assert _targets(client, db, "secret", "gp-secret-veg") == ("gp-secret-veg", 13.0, 1.1)


def test_a_growth_phase_linked_twice_is_still_the_one_the_key_names(client: TestClient, db: Any) -> None:
    _link(db, "consists_of", "lifecycle_configs/lc-tomato", "growth_phases/gp-tomato-veg")

    assert _targets(client, db, "tomato", "gp-tomato-veg") == ("gp-tomato-veg", 18.0, 1.4)


def test_of_two_profiles_the_page_and_the_planner_take_the_same(client: TestClient, db: Any) -> None:
    for key, hours in (("a", 11.0), ("zz", 9.0)):
        db.collection("requirement_profiles").insert(
            {"_key": key, "phase_key": "gp-tomato-veg", "photoperiod_hours": hours}
        )
        _link(db, "requires_profile", "growth_phases/gp-tomato-veg", f"requirement_profiles/{key}")

    assert _targets(client, db, "tomato", "e-veg") == ("gp-tomato-veg", 11.0, 1.4)


def test_the_plant_of_another_tenant_is_not_found(client: TestClient, db: Any) -> None:
    _targets(client, db, "tomato", "e-veg")
    db.collection("plant_instances").update({"_key": "p1", "tenant_key": _OTHER})

    assert client.get("/api/v1/plant-instances/p1/phases/current/targets").status_code == 404
