"""#3403: ``GET /plant-instances/{key}/phases/current`` names the next phase - on the real path.

The catalogue is written by the real seed run and the plants stand on keys of its phase sequences. The route, the
service and the repositories are the production ones; only the authentication is replaced, tenant and membership are
read from the database. The last tests run the auto-transition task on the same plants: where the snapshot announces
nothing the task leaves the plant alone, and a plant the task moves goes where the snapshot says. The one exception is
an indeterminate species in its productive phase (REQ-003 E4): the task holds the plant there, the snapshot still names
the next phase of the sequence, because a change by hand or by the run leads to it.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_current_phase_next_phase_reach.py -v
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.phases.router import router as phases_router
from app.api.v1.planting_runs.tenant_router import router as runs_router
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.domain.models.membership import Membership
from app.domain.models.phase import PhaseTransitionRule
from app.domain.models.user import User
from app.migrations.framework.runner import run_pending_migrations
from app.migrations.seeds.registry import run_seeds
from app.tasks.phase_transitions import check_auto_transitions
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the seeded catalogue, the plants and their history live on a real server"),
]

_USER = User.model_validate({"_key": "u-grower", "email": "grower@example.com", "display_name": "Grower"})
_TENANT, _SLUG = "t-garden", "garden"
_ANNUAL, _PERENNIAL, _INDETERMINATE = "Lactuca sativa", "Fragaria x ananassa", "Solanum lycopersicum"
#: Longer than any phase of the catalogue, so the auto-transition task finds every plant due.
_LONG_AGO = (datetime.now(UTC) - timedelta(days=5000)).isoformat()


@pytest.fixture(scope="module")
def db():  # type: ignore[no-untyped-def]
    """A fresh installation as the first boot leaves it: migrations, then every seed job."""
    name = run_database_name("current_phase_next_phase")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        run_pending_migrations(database)
        run_seeds(database)
        database.collection("users").insert(
            {"_key": _USER.key, "email": _USER.email, "display_name": "Grower", "is_active": True}
        )
        tenant = {"name": "Garden", "tenant_type": "organization", "status": "active", "max_members": 10}
        for key, slug in ((_TENANT, _SLUG), ("t-other", "other")):
            database.collection("tenants").insert(
                {**tenant, "_key": key, "slug": slug, "owner_user_key": _USER.key if key == _TENANT else "u-other"}
            )
        ArangoMembershipRepository(database).create(
            Membership(user_key=_USER.key or "", tenant_key=_TENANT, role=TenantRole.GROWER, is_active=True)
        )
        yield database
        system.delete_database(name)


@pytest.fixture(scope="module")
def client(db: Any) -> TestClient:
    app = FastAPI()
    app.include_router(phases_router, prefix="/api/v1")
    app.include_router(runs_router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: _USER
    return TestClient(app, headers={ACTIVE_TENANT_HEADER: _SLUG})


@pytest.fixture(autouse=True)
def _no_plants_or_runs_of_another_test(db: Any) -> None:
    plants = ("plant_instances", "phase_histories", "phase_history_edge")
    for name in (*plants, "planting_runs", "planting_run_entries", "run_contains"):
        db.collection(name).truncate()


def _species_key(db: Any, name: str) -> str:
    return str(next(iter(db.collection("species").find({"scientific_name": name})))["_key"])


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


def _put(db: Any, key: str, species_key: str, phase_key: str | None, *, cycle_number: int = 1, **fields: Any) -> str:
    """A stored plant with its open history entry, long enough on its phase to be due."""
    db.collection("plant_instances").insert(
        {
            "_key": key,
            "instance_id": key.upper(),
            "tenant_key": _TENANT,
            "species_key": species_key,
            "planted_on": "2026-05-01",
            "removed_on": None,
            "current_phase_key": phase_key,
            "current_phase_started_at": _LONG_AGO if phase_key else None,
            **fields,
        }
    )
    if phase_key:
        db.collection("phase_histories").insert(
            {
                "_key": f"h-{key}",
                "plant_instance_key": key,
                "phase_key": phase_key,
                "entered_at": _LONG_AGO,
                "exited_at": None,
                "cycle_number": cycle_number,
            }
        )
        db.collection("phase_history_edge").insert(
            {"_from": f"plant_instances/{key}", "_to": f"phase_histories/h-{key}"}
        )
    return key


def _current(client: TestClient, plant: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/plant-instances/{plant}/phases/current")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize(
    ("species", "phase", "expected"),
    [
        (_ANNUAL, "vegetative", "ripening"),
        # Harvest phase: the next entry on the path is senescence, not the off-path bolting.
        (_ANNUAL, "ripening", "senescence"),
        # The last phase of an annual; bolting is the next entry by order and must not be named.
        (_ANNUAL, "senescence", None),
        # Off the path: nothing follows.
        (_ANNUAL, "bolting", None),
        (_PERENNIAL, "vegetative", "flowering"),
        # The runner sequence restarts at sprouting, not at its first entry establishment.
        (_PERENNIAL, "dormancy", "sprouting"),
    ],
)
def test_a_plant_on_a_sequence_names_what_follows(
    client: TestClient, db: Any, species: str, phase: str, expected: str | None
) -> None:
    plant = _put(db, "p1", _species_key(db, species), _entry_key(db, species, phase))
    current = _current(client, plant)
    assert (current["phase"], current["next_phase"]) == (phase, expected)
    assert current["is_off_path"] is (phase == "bolting")


def test_a_plant_that_bolts_by_hand_stops_naming_a_next_phase(client: TestClient, db: Any) -> None:
    plant = _put(db, "p1", _species_key(db, _ANNUAL), _entry_key(db, _ANNUAL, "vegetative"))
    assert _current(client, plant)["next_phase"] == "ripening"
    response = client.post(
        f"/api/v1/plant-instances/{plant}/phases/transition",
        json={"target_phase_key": _entry_key(db, _ANNUAL, "bolting")},
    )
    assert response.status_code == 200, response.text
    current = _current(client, plant)
    assert (current["phase"], current["next_phase"]) == ("bolting", None)


def test_a_plant_of_an_active_run_names_where_its_run_takes_it(client: TestClient, db: Any) -> None:
    """REQ-003 §3 1a locks the direct change of a run plant, not its development: the run or the automatic change
    still takes it to the next phase of its sequence, so the snapshot keeps naming it."""
    vegetative, ripening = (_entry_key(db, _ANNUAL, phase) for phase in ("vegetative", "ripening"))
    plant = _put(db, "p1", _species_key(db, _ANNUAL), vegetative)
    run = {"_key": "run-1", "tenant_key": _TENANT, "name": "Bed", "run_type": "monoculture", "status": "active"}
    phase = {"current_phase_key": vegetative, "current_phase_started_at": _LONG_AGO, "started_at": _LONG_AGO}
    db.collection("planting_runs").insert({**run, **phase})
    db.collection("planting_run_entries").insert(
        {"run_key": "run-1", "tenant_key": _TENANT, "species_key": _species_key(db, _ANNUAL), "quantity": 1}
        | {"id_prefix": "SAL"}
    )
    db.collection("run_contains").insert({"_from": "planting_runs/run-1", "_to": f"plant_instances/{plant}"})

    assert _current(client, plant)["next_phase"] == "ripening"
    body = {"target_phase_key": ripening}
    refused = client.post(f"/api/v1/plant-instances/{plant}/phases/transition", json=body)
    assert (refused.status_code, refused.json()["error_code"]) == (409, "phase.run_owned")

    moved = client.post(f"/api/v1/t/{_SLUG}/planting-runs/run-1/transition", json=body)
    assert moved.status_code == 200, moved.text
    assert moved.json()["moved_plant_keys"] == [plant]
    current = _current(client, plant)
    assert (current["phase"], current["next_phase"]) == ("ripening", "senescence")


def test_a_perennial_grown_as_an_annual_names_no_restart(client: TestClient, db: Any) -> None:
    dormancy = _entry_key(db, _PERENNIAL, "dormancy")
    plant = _put(db, "p1", _species_key(db, _PERENNIAL), dormancy, cultivation_cycle_type="annual")
    assert _current(client, plant)["next_phase"] is None


@pytest.fixture
def _lifecycle_fields(db: Any):  # type: ignore[no-untyped-def]
    """Set fields on the lifecycle of the perennial species for one test."""
    lifecycles = db.collection("lifecycle_configs")
    stored = ArangoLifecycleRepository(db).get_lifecycle_by_species(_species_key(db, _PERENNIAL))
    assert stored is not None
    before = lifecycles.get(stored.key)
    yield lambda **fields: lifecycles.update({"_key": stored.key, **fields})
    lifecycles.replace(before, check_rev=False)


@pytest.mark.parametrize(
    ("fields", "cycle_number", "expected"),
    [
        ({"cultivation_cycle_type": "annual"}, 1, None),
        ({"max_seasons": 3}, 2, "sprouting"),
        ({"max_seasons": 3}, 3, None),
    ],
    ids=["species-grown-as-annual", "season-left", "last-season"],
)
def test_the_lifecycle_of_the_species_decides_on_the_restart(
    client: TestClient, db: Any, _lifecycle_fields: Any, fields: dict[str, Any], cycle_number: int, expected: str | None
) -> None:
    _lifecycle_fields(**fields)
    dormancy = _entry_key(db, _PERENNIAL, "dormancy")
    plant = _put(db, "p1", _species_key(db, _PERENNIAL), dormancy, cycle_number=cycle_number)
    assert _current(client, plant)["next_phase"] == expected
    # The auto-transition task takes the same decision.
    assert check_auto_transitions()["errors"] == 0
    assert _current(client, plant)["phase"] == (expected or "dormancy")


@pytest.mark.parametrize("species", ["sp-legacy", "bound"])
def test_a_plant_on_a_legacy_growth_phase_keeps_its_transition_rule(client: TestClient, db: Any, species: str) -> None:
    """Also when its species is bound to a sequence by now: the sequence does not know the key, the rule does."""
    phases = db.collection("growth_phases")
    base = {"lifecycle_key": "lc-legacy", "typical_duration_days": 21}
    phases.insert({**base, "_key": "gp-a", "name": "vegetative", "sequence_order": 1}, overwrite=True)
    phases.insert({**base, "_key": "gp-b", "name": "flushing", "sequence_order": 2}, overwrite=True)
    ArangoLifecycleRepository(db).create_transition_rule(
        PhaseTransitionRule(from_phase_key="gp-a", to_phase_key="gp-b")
    )
    species_key = _species_key(db, _ANNUAL) if species == "bound" else species
    assert _current(client, _put(db, "p1", species_key, "gp-a"))["next_phase"] == "flushing"
    # A legacy phase without a rule still names none.
    assert _current(client, _put(db, "p2", species_key, "gp-b"))["next_phase"] is None


def test_a_species_without_a_sequence_names_none(client: TestClient, db: Any) -> None:
    db.collection("species").insert({"_key": "sp-bare", "scientific_name": "Planta nuda"}, overwrite=True)
    # Without a phase at all, and on an entry that belongs to the sequence of another species.
    unset = _put(db, "p1", "sp-bare", None)
    foreign = _put(db, "p2", "sp-bare", _entry_key(db, _ANNUAL, "vegetative"))
    assert _current(client, unset)["next_phase"] is None
    current = _current(client, foreign)
    assert (current["phase"], current["next_phase"]) == ("vegetative", None)


def test_the_plant_of_another_tenant_is_not_found(client: TestClient, db: Any) -> None:
    entry = _entry_key(db, _ANNUAL, "vegetative")
    plant = _put(db, "p1", _species_key(db, _ANNUAL), entry, tenant_key="t-other")
    assert client.get(f"/api/v1/plant-instances/{plant}/phases/current").status_code == 404


def test_the_auto_transition_moves_each_plant_where_the_snapshot_says(client: TestClient, db: Any) -> None:
    cases = [(s, p) for s in (_ANNUAL, _PERENNIAL) for p in ("vegetative", "flowering", "senescence", "dormancy")]
    cases += [(_ANNUAL, "ripening"), (_ANNUAL, "bolting")]
    on_sequence = {
        (row["species"], row["phase"])
        for row in db.aql.execute(
            """
            FOR s IN species FILTER s.scientific_name IN @species
              FOR sequence IN 1..1 OUTBOUND s has_phase_sequence
                FOR e IN phase_sequence_entries FILTER e.phase_sequence_key == sequence._key
                  RETURN {species: s.scientific_name, phase: DOCUMENT("phase_definitions", e.phase_definition_key).name}
            """,
            bind_vars={"species": [_ANNUAL, _PERENNIAL]},
        )
    }
    announced: dict[str, tuple[str, str | None]] = {}
    for number, (species, phase) in enumerate(c for c in cases if c in on_sequence):
        plant = _put(db, f"p{number}", _species_key(db, species), _entry_key(db, species, phase))
        announced[plant] = (phase, _current(client, plant)["next_phase"])
    assert len(announced) >= 6
    assert check_auto_transitions()["errors"] == 0
    moved = {plant: _current(client, plant)["phase"] for plant in announced}
    assert moved == {plant: following or phase for plant, (phase, following) in announced.items()}


def test_an_indeterminate_plant_is_held_by_the_task_and_still_names_what_follows(client: TestClient, db: Any) -> None:
    """REQ-003 E4: a tomato keeps flowering and fruiting, so no automatic change ends that phase; a person can."""
    species = _species_key(db, _INDETERMINATE)
    held = _put(db, "p1", species, _entry_key(db, _INDETERMINATE, "flowering"))
    # The control: the same species, as long on its phase, but not yet productive.
    growing = _put(db, "p2", species, _entry_key(db, _INDETERMINATE, "vegetative"))
    following = _current(client, held)["next_phase"]
    assert following == "flushing"
    assert _current(client, growing)["next_phase"] == "flowering"

    assert check_auto_transitions()["errors"] == 0
    assert _current(client, growing)["phase"] == "flowering"
    current = _current(client, held)
    assert (current["phase"], current["next_phase"]) == ("flowering", following)

    body = {"target_phase_key": _entry_key(db, _INDETERMINATE, following)}
    response = client.post(f"/api/v1/plant-instances/{held}/phases/transition", json=body)
    assert response.status_code == 200, response.text
    assert _current(client, held)["phase"] == following
