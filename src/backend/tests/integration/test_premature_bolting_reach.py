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

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from app.api.v1.phases.router import router as phases_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.membership_repository import ArangoMembershipRepository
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


def _create(client: TestClient, db: Any, species: str, phase: str) -> Response:
    species_key = next(iter(db.collection("species").find({"scientific_name": species})))["_key"]
    return client.post(
        f"/api/v1/t/{_SLUG}/plant-instances",
        json={
            "instance_id": f"{species}-{phase}".replace(" ", "-").upper()[:40],
            "species_key": species_key,
            "planted_on": "2026-05-01",
            "current_phase_key": _entry_key(db, species, phase),
        },
    )


def _plant(client: TestClient, db: Any, species: str, phase: str) -> str:
    response = _create(client, db, species, phase)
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
    _bolt(client, db, plant, species)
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


def test_a_new_plant_cannot_start_in_bolting(client: TestClient, db: Any) -> None:
    response = _create(client, db, "Lactuca sativa", "bolting")
    assert response.status_code == 422, response.text
    assert response.json()["details"][0]["code"] == "PHASE_NOT_IN_SEQUENCE"


def test_a_fresh_installation_declares_exactly_the_thirteen_species(db: Any) -> None:
    rows = db.aql.execute(
        "FOR s IN species FILTER LENGTH(s.premature_bolting_from_phases || []) > 0 RETURN s.scientific_name"
    )
    assert len(list(rows)) == 13
