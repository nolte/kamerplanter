"""Undo of a planting run's last phase change through the real routes, services and database (REQ-013 §4.3b, #3420).

The catalogue is written by the real seed run. Only the authentication is replaced; tenant, membership and role are
read from the database.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_run_phase_undo_reach.py -v
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from httpx import Response

from app.api.v1.care_events.tenant_router import router as care_events_router
from app.api.v1.feeding_events.tenant_router import router as feeding_router
from app.api.v1.harvest.tenant_router import router as harvest_router
from app.api.v1.ipm.tenant_router import router as ipm_router
from app.api.v1.phases.router import router as phases_router
from app.api.v1.plant_instances.tenant_router import router as plants_router
from app.api.v1.planting_runs.tenant_router import router as runs_router
from app.api.v1.tasks.tenant_router import router as tasks_router
from app.api.v1.watering_events.tenant_router import router as watering_events_router
from app.api.v1.watering_logs.tenant_router import router as watering_logs_router
from app.common import dependencies
from app.common.auth import ACTIVE_TENANT_HEADER, get_current_user
from app.common.enums import ConfirmAction, ReminderType, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.data_access.arango.transactions import TransactionCollection
from app.domain.engines.run_phase_undo_engine import RunPhaseUndoEngine
from app.domain.models.care_event import ANONYMIZED_MARKER, PERFORMED_BY_ANONYMISED
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.membership import Membership
from app.domain.models.user import User
from app.domain.services.care_reminder_service import build_care_reminder_task
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.planting_run_service import PlantingRunService
from app.migrations.framework.runner import run_pending_migrations
from app.migrations.seeds.registry import run_seeds
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("runs, plants and their histories live on a real server"),
]

_SPECIES = "Lactuca sativa"
_STARTED = "2026-05-01T00:00:00+00:00"
_USERS = {
    role: User.model_validate({"_key": f"u-{role}", "email": f"{role}@example.com", "display_name": role.title()})
    for role in ("lead", "grower", "viewer")
}


@pytest.fixture(scope="module")
def db() -> Iterator[Any]:
    name = run_database_name("run_phase_undo_reach")
    with pytest.MonkeyPatch.context() as patch:
        system, database = create_database(name)
        bind_database(patch, database)
        run_pending_migrations(database)
        run_seeds(database)
        for role, user in _USERS.items():
            database.collection("users").insert(
                {"_key": user.key, "email": user.email, "display_name": user.display_name, "is_active": True}
            )
            for tenant in ("t-garden", "t-other"):
                ArangoMembershipRepository(database).create(
                    Membership(user_key=user.key or "", tenant_key=tenant, role=TenantRole(role), is_active=True)
                )
        for tenant, slug in (("t-garden", "garden"), ("t-other", "other")):
            row = {"_key": tenant, "name": slug, "slug": slug, "tenant_type": "organization", "status": "active"}
            database.collection("tenants").insert({**row, "owner_user_key": "u-lead", "max_members": 10})
        yield database
        system.delete_database(name)


@pytest.fixture(scope="module")
def client(db: Any) -> TestClient:
    app = FastAPI()
    app.include_router(phases_router, prefix="/api/v1")
    recording = (care_events_router, feeding_router, harvest_router, ipm_router, tasks_router)
    for router in (plants_router, runs_router, *recording, watering_events_router, watering_logs_router):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]

    def current_user(x_role: str = Header(default="lead")) -> User:
        return _USERS[x_role]

    app.dependency_overrides[get_current_user] = current_user
    return TestClient(app, headers={ACTIVE_TENANT_HEADER: "garden"})


def _phase(db: Any, name: str, species: str = _SPECIES) -> str:
    rows = db.aql.execute(
        """
        FOR s IN species FILTER s.scientific_name == @species
          FOR sequence IN 1..1 OUTBOUND s has_phase_sequence
            FOR e IN phase_sequence_entries FILTER e.phase_sequence_key == sequence._key
              FILTER DOCUMENT("phase_definitions", e.phase_definition_key).name == @phase
              RETURN e._key
        """,
        bind_vars={"species": species, "phase": name},
    )
    (key,) = list(rows)
    return str(key)


def _species_key(db: Any, species: str = _SPECIES) -> str:
    return str(next(iter(db.collection("species").find({"scientific_name": species})))["_key"])


def _entries(db: Any, owner: str) -> list[dict[str, Any]]:
    query = """
        FOR h IN 1..1 OUTBOUND CONCAT("plant_instances/", @o) phase_history_edge
          SORT DATE_TIMESTAMP(h.entered_at), h._key
          RETURN h
    """
    return [dict(row) for row in db.aql.execute(query, bind_vars={"o": owner})]


def _instant(value: Any) -> Any:
    if not isinstance(value, str) or "T" not in value:
        return value
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return value


class Run:
    """An active run whose plants all began ``vegetative`` on the first of May, as ``create-plants`` leaves it."""

    def __init__(self, client: TestClient, db: Any, name: str, plants: int = 2, phases: tuple[str, ...] = ()) -> None:
        self.client, self.db, self.key = client, db, name
        self.url = f"/api/v1/t/garden/planting-runs/{name}"
        run = {"_key": name, "tenant_key": "t-garden", "name": name, "run_type": "monoculture", "status": "active"}
        vegetative = _phase(db, "vegetative")
        position = {"current_phase_key": vegetative, "current_phase_started_at": _STARTED}
        db.collection("planting_runs").insert({**run, **position, "started_at": _STARTED})
        entry = {"run_key": name, "tenant_key": "t-garden", "species_key": _species_key(db), "quantity": plants}
        db.collection("planting_run_entries").insert({**entry, "id_prefix": "SAL"})
        self._history(name, vegetative)
        self.plants = [self.add(f"{name}-{i}", (phases or ("vegetative",) * plants)[i]) for i in range(plants)]

    def _history(self, owner: str, phase_key: str) -> None:
        phase = next(p for p in ("vegetative", "ripening", "senescence", "seedling") if _phase(self.db, p) == phase_key)
        row = {"plant_instance_key": owner, "phase_key": phase_key, "phase_name": phase, "entered_at": _STARTED}
        stored = self.db.collection("phase_histories").insert(
            {**row, "exited_at": None, "cycle_number": 1, "transition_reason": "initial", "created_at": _STARTED}
        )
        self.db.collection("phase_history_edge").insert({"_from": f"plant_instances/{owner}", "_to": stored["_id"]})

    def add(self, name: str, phase: str) -> str:
        phase_key = _phase(self.db, phase)
        plant = {"_key": name, "tenant_key": "t-garden", "instance_id": name.upper(), "planted_on": "2026-05-01"}
        position = {"current_phase_key": phase_key, "current_phase_started_at": _STARTED}
        self.db.collection("plant_instances").insert(
            {**plant, **position, "species_key": _species_key(self.db), "removed_on": None, "reversion_count": 0}
        )
        self._history(name, phase_key)
        self.db.collection("run_contains").insert(
            {"_from": f"planting_runs/{self.key}", "_to": f"plant_instances/{name}"}
        )
        return name

    def advance(self, phase: str = "ripening", **kwargs: Any) -> Response:
        body = {"target_phase_key": _phase(self.db, phase), "target_phase_name": phase}
        response = self.client.post(f"{self.url}/transition", json=body, **kwargs)
        assert response.status_code == 200, response.text
        return response

    def undo(self, role: str = "lead") -> Response:
        return self.client.post(f"{self.url}/phase-transitions/undo", headers={"x-role": role})

    def status(self) -> dict[str, Any]:
        response = self.client.get(self.url, headers={"x-role": "viewer"})
        assert response.status_code == 200, response.text
        return dict(response.json()["phase_undo"])

    def age(self, delta: timedelta) -> None:
        """Put the last transition of the run ``delta`` into the past."""
        (entry,) = [e for e in _entries(self.db, self.key) if e.get("exited_at") is None]
        record = {**entry["run_transition"], "transitioned_at": (datetime.now(UTC) - delta).isoformat()}
        self.db.collection("phase_histories").update({"_key": entry["_key"], "run_transition": record})

    def snapshot(self) -> dict[str, Any]:
        """Run, plants and tasks as stored, and the history without the entries that were undone."""
        ignored = {"_rev", "updated_at"}
        owners = [self.key, *self.plants]
        rows = [self.db.collection("planting_runs").get(self.key)]
        rows += [self.db.collection("plant_instances").get(plant) for plant in self.plants]
        rows += [entry for owner in owners for entry in _entries(self.db, owner) if not entry.get("undone_at")]
        rows += list(self.db.aql.execute("FOR t IN tasks FILTER t.entity_key IN @k RETURN t", bind_vars={"k": owners}))
        # A field that is null and one that is missing say the same; so do two spellings of one instant.
        return {
            row["_id"]: {k: _instant(v) for k, v in row.items() if k not in ignored and v is not None} for row in rows
        }

    def refused(self, reason: str) -> dict[str, Any]:
        """The undo answers 422 for ``reason``, writes nothing, and the run said so before."""
        status = self.status()
        assert (status["available"], status["unavailable_reason"]) == (False, reason)
        assert status["available_until"] is None
        before = self.snapshot()
        response = self.undo()
        assert response.status_code == 422, response.text
        assert response.json()["error_code"] == f"run.undo_{reason}"
        assert self.snapshot() == before
        detail: dict[str, Any] = response.json()["details"][0]
        assert detail["run_key"] == self.key
        return detail


def test_undo_restores_the_state_before_the_transition(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-a", plants=3, phases=("vegetative", "vegetative", "senescence"))
    behind, other, ahead = run.plants
    task = {"status": "dormant", "entity_type": "plant_instance", "trigger_phase": "ripening", "tenant_key": "t-garden"}
    db.collection("tasks").insert(
        {**task, "_key": "undo-a-task", "name": "Check heads", "entity_key": behind, "due_date": "2026-06-20T08:00:00Z"}
    )
    before = run.snapshot()
    assert run.status()["unavailable_reason"] == "nothing_to_undo"

    moved = run.advance().json()
    assert sorted(moved["moved_plant_keys"]) == sorted([behind, other])
    assert db.collection("tasks").get("undo-a-task")["status"] == "pending"
    reminders = {"group_key": "task.due:undo-a-task"}
    assert [row["user_key"] for row in db.collection("notifications").find(reminders)] == ["u-lead"]  # #3473
    status = run.status()
    assert status["available"] is True
    assert (status["undoes_phase_name"], status["restores_phase_name"]) == ("ripening", "vegetative")
    assert status["moved_plant_count"] == 2
    period = datetime.fromisoformat(status["available_until"]) - datetime.fromisoformat(moved["transitioned_at"])
    assert period == timedelta(hours=24)

    response = run.undo()
    assert response.status_code == 200, response.text
    body = response.json()
    assert sorted(body["restored_plant_keys"]) == sorted([behind, other])
    assert body["returned_task_keys"] == ["undo-a-task"]
    assert body["restored_phase_name"] == "vegetative"
    assert datetime.fromisoformat(body["restored_phase_started_at"]) == datetime.fromisoformat(_STARTED)

    assert list(db.collection("notifications").find(reminders)) == []
    # Run, plants, histories and the task are what they were, the original start of the phase included.
    after = run.snapshot()
    assert set(after) == set(before)
    assert {key: {name: row.get(name) for name in before[key]} for key, row in after.items()} == before
    # The models write their defaults on the way; nothing of the transition may be among what was added.
    added = {name for key, row in after.items() for name in set(row) - set(before[key])}
    assert not added & {"exited_at", "actual_duration_days", "undone_at", "undone_by_user_key", "run_transition"}
    current = client.get(f"/api/v1/plant-instances/{behind}/phases/current").json()
    assert current["phase"] == "vegetative"
    assert current["days_in_phase"] == (datetime.now(UTC) - datetime.fromisoformat(_STARTED)).days


def test_the_history_keeps_the_undone_change_and_names_the_lead(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-b")
    run.advance()
    assert run.undo().status_code == 200
    for owner in (run.key, *run.plants):
        kept = [entry for entry in _entries(db, owner) if entry.get("undone_at")]
        assert [entry["phase_name"] for entry in kept] == ["ripening"]
        assert kept[0]["undone_by_user_key"] == "u-lead"
        assert kept[0]["exited_at"] == kept[0]["undone_at"]
    last = run.status()["last_undo"]
    assert (last["undone_by"], last["undone_phase_name"]) == ("Lead", "ripening")
    assert "u-lead" not in client.get(run.url).text

    url = f"/api/v1/plant-instances/{run.plants[0]}/phases/history"
    assert [entry["phase_name"] for entry in client.get(url).json()] == ["vegetative"]
    shown = client.get(url, params={"include_undone": True}).json()
    assert [(entry["phase_name"], entry["undone_at"] is not None) for entry in shown] == [
        ("vegetative", False),
        ("ripening", True),
    ]


def test_the_record_of_an_undone_change_is_not_deleted_or_edited(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-s")
    run.advance()
    assert run.undo().status_code == 200
    (kept,) = [entry for entry in _entries(db, run.plants[0]) if entry.get("undone_at")]
    url = f"/api/v1/plant-instances/{run.plants[0]}/phases/history/{kept['_key']}"
    assert client.delete(url).status_code == 404
    assert client.patch(url, json={"entered_at": _STARTED}).status_code == 404
    assert db.collection("phase_histories").get(kept["_key"]) == kept


def test_undo_ends_after_twenty_four_hours(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-c")
    run.advance()
    run.age(timedelta(hours=23, minutes=59))
    assert run.status()["available"] is True
    run.age(timedelta(hours=24))
    run.refused("expired")


@pytest.mark.parametrize("role", ["grower", "viewer"])
def test_only_a_lead_undoes(client: TestClient, db: Any, role: str) -> None:
    run = Run(client, db, f"undo-d-{role}")
    run.advance()
    before = run.snapshot()
    response = run.undo(role)
    assert response.status_code == 403, response.text
    assert run.snapshot() == before
    assert run.status()["available"] is True


def test_a_run_of_another_tenant_is_not_found(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-e")
    run.advance()
    before = run.snapshot()
    foreign = client.post(f"/api/v1/t/other/planting-runs/{run.key}/phase-transitions/undo")
    unknown = client.post("/api/v1/t/other/planting-runs/no-such-run/phase-transitions/undo")
    assert (foreign.status_code, unknown.status_code) == (404, 404)
    assert foreign.json()["error_code"] == unknown.json()["error_code"]
    assert run.snapshot() == before


def test_an_undo_is_not_undone_and_does_not_reach_further_back(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-f")
    run.advance("ripening")
    run.advance("senescence")
    assert run.undo().status_code == 200
    assert db.collection("planting_runs").get(run.key)["current_phase_key"] == _phase(db, "ripening")
    run.refused("already_undone")
    # The next change is a last change again.
    run.advance("senescence")
    assert run.undo().status_code == 200


def test_two_undos_at_once_undo_once(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-g", plants=4)
    run.advance()
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = sorted(response.status_code for response in pool.map(lambda _i: run.undo(), range(4)))
    assert codes[0] == 200
    assert set(codes[1:]) <= {409, 422}
    for owner in (run.key, *run.plants):
        entries = _entries(db, owner)
        assert [entry["phase_name"] for entry in entries if entry.get("exited_at") is None] == ["vegetative"]
        assert len([entry for entry in entries if entry.get("undone_at")]) == 1


def _bolt(run: Run, plant: str) -> None:
    url = f"/api/v1/plant-instances/{plant}/phases/transition"
    response = run.client.post(url, json={"target_phase_key": _phase(run.db, "bolting")})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("change", ["moved-plant-bolts", "other-plant-bolts", "entry-deleted", "previous-deleted"])
def test_a_later_change_of_a_plant_rules_the_undo_out(client: TestClient, db: Any, change: str) -> None:
    run = Run(client, db, f"undo-h-{change}", phases=("vegetative", "ripening"))
    moved, there = run.plants
    run.advance()
    if change == "moved-plant-bolts":
        _bolt(run, moved)
    elif change == "other-plant-bolts":
        _bolt(run, there)
    else:
        previous, opened = _entries(db, moved)
        key = (opened if change == "entry-deleted" else previous)["_key"]
        assert client.delete(f"/api/v1/plant-instances/{moved}/phases/history/{key}").status_code == 204
    run.refused("phase_changed")


@pytest.mark.parametrize("departure", ["detached", "removed"])
def test_a_moved_plant_that_left_rules_the_undo_out(client: TestClient, db: Any, departure: str) -> None:
    run = Run(client, db, f"undo-i-{departure}")
    run.advance()
    if departure == "detached":
        response = client.post(f"{run.url}/plants/{run.plants[0]}/detach", json={"reason": "own bed"})
        assert response.status_code == 200, response.text
    else:
        db.collection("plant_instances").update({"_key": run.plants[0], "removed_on": "2026-12-29"})
    run.refused("plant_left")


def _iso(delta: timedelta = timedelta()) -> str:
    return (datetime.now(UTC) + delta).isoformat()


def _bed(db: Any, run: Run, *, below: bool = False) -> str:
    """A bed the run's plants stand in; with ``below``, they stand in a sub-location of it."""
    bed, site = f"{run.key}-bed", f"{run.key}-site"
    db.collection("sites").insert({"_key": site, "tenant_key": "t-garden", "name": site})
    db.collection("locations").insert({"_key": bed, "site_key": site, "name": bed, "area_m2": 2.0})
    stands_in = bed
    if below:
        stands_in = f"{bed}-row"
        db.collection("locations").insert(
            {"_key": stands_in, "site_key": site, "name": stands_in, "area_m2": 1.0, "parent_location_key": bed}
        )
    for plant in run.plants:
        db.collection("plant_instances").update({"_key": plant, "location_key": stands_in, "site_key": site})
    return bed


def _post(run: Run, path: str, **body: Any) -> dict[str, Any]:
    response = run.client.post(f"/api/v1/t/garden{path}", json=body)
    assert response.status_code in (200, 201), response.text
    return dict(response.json())


def _care(run: Run, bed: str, **body: Any) -> dict[str, Any]:
    return _post(run, "/care-events", location_key=bed, summary="Noted", performed_at=_iso(), **body)


def _treatment(run: Run) -> None:
    treatment = next(iter(run.db.collection("treatments").all()))["_key"]
    _post(run, f"/ipm/plants/{run.plants[1]}/treatment-applications", treatment_key=treatment)


def _harvest_task(run: Run) -> None:
    """One completed task for both plants: its batch names no plant, only the care event does."""
    key, bed = f"{run.key}-harvest-task-{run.db.collection('tasks').count()}", f"{run.key}-bed"
    task = {"_key": key, "tenant_key": "t-garden", "name": "Harvest", "category": "harvest", "status": "pending"}
    run.db.collection("tasks").insert({**task, "location_key": bed, "entity_type": "location", "entity_key": bed})
    # The bed itself is asked for its plants; those of a sub-location are covered by "the whole bed".
    named = [] if run.db.collection("locations").has(f"{bed}-row") else run.plants
    before = run.db.collection("harvest_batches").count()
    _post(run, f"/tasks/{key}/complete", plant_keys=named, quantity=250, unit="g")
    assert run.db.collection("harvest_batches").count() == before + 1
    assert not [b for b in run.db.collection("harvest_batches").all() if b["plant_key"] in run.plants]


_EC = [{"parameter": "ec", "value": 1.6, "unit": "mS/cm"}]

#: Every record is written by the route a user records it with; the kinds the refusal names.
_WRITERS: dict[str, tuple[Callable[[Run], Any], list[str]]] = {
    "harvest": (
        lambda run: _post(run, f"/harvest/plants/{run.plants[1]}/batches", harvest_type="partial", wet_weight_g=5),
        ["harvest_batch"],
    ),
    "ripeness": (lambda run: _post(run, f"/harvest/plants/{run.plants[1]}/observations"), ["harvest_observation"]),
    "treatment": (_treatment, ["treatment"]),
    "feeding": (
        lambda run: _post(
            run, "/feeding-events", plant_key=run.plants[1], volume_applied_liters=1, measured_ph_after=6.1
        ),
        ["measurement"],
    ),
    "watering-log": (
        lambda run: _post(run, "/watering-logs", plant_keys=[run.plants[1]], volume_liters=1, runoff_ec=1.4),
        ["measurement"],
    ),
    "watering-event": (
        lambda run: _post(run, "/watering-events", plant_keys=[run.plants[1]], volume_liters=1, runoff_ph=6.2),
        ["measurement"],
    ),
    "harvest-task": (_harvest_task, ["harvest_batch"]),
    "bed-ec-check": (
        lambda run: _care(run, f"{run.key}-bed", category="ec_check", measurements=_EC),
        ["measurement"],
    ),
    "bed-harvest": (
        lambda run: _care(run, f"{run.key}-bed", category="harvest"),
        ["harvest_batch"],
    ),
    "plant-protection": (
        lambda run: _care(
            run,
            run.db.collection("plant_instances").get(run.plants[1])["location_key"],
            category="pest_control",
            plant_keys=[run.plants[1]],
        ),
        ["treatment"],
    ),
}


@pytest.mark.parametrize("below", [False, True], ids=["in-the-bed", "in-a-sub-location"])
@pytest.mark.parametrize("kind", sorted(_WRITERS))
def test_records_of_the_new_phase_rule_the_undo_out(client: TestClient, db: Any, kind: str, below: bool) -> None:
    run = Run(client, db, f"undo-j-{kind}-{below}".lower())
    _bed(db, run, below=below)
    write, expected = _WRITERS[kind]
    # What was recorded before the change belongs to the phase the run goes back to.
    write(run)
    run.advance()
    assert run.status()["available"] is True
    write(run)
    names = ("harvest_batches", "harvest_observations", "treatment_applications", "care_events", "feeding_events")
    stored = {name: db.collection(name).count() for name in (*names, "watering_logs", "watering_events")}
    assert run.refused("data_recorded")["records"] == expected
    assert {name: db.collection(name).count() for name in stored} == stored


def test_a_record_of_another_bed_or_a_cancelled_one_does_not_stand_in_the_way(client: TestClient, db: Any) -> None:
    run, neighbour = Run(client, db, "undo-j2"), Run(client, db, "undo-j2-neighbour")
    bed, other_bed = _bed(db, run), _bed(db, neighbour)
    run.advance()
    _care(run, other_bed, category="ec_check", measurements=_EC)
    event = _care(run, bed, category="ec_check", measurements=_EC)
    assert run.status()["unavailable_reason"] == "data_recorded"
    db.collection("care_events").update({"_key": event["key"], "voided_at": datetime.now(UTC).isoformat()})
    assert run.undo().status_code == 200


def test_a_watering_without_a_measurement_does_not_stand_in_the_way(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-k")
    run.advance()
    log = _post(run, "/watering-logs", plant_keys=run.plants, volume_liters=1, ec_before=1.2)
    key = (log.get("log") or log)["key"]
    stored = db.collection("watering_logs").get(key)
    _post(run, "/watering-events", plant_keys=run.plants, volume_liters=1, measured_ec=1.2)
    assert run.undo().status_code == 200
    assert db.collection("watering_logs").get(key) == stored


@pytest.mark.parametrize(
    ("change", "allowed"),
    [({"status": "completed"}, False), ({"due_date": "2027-01-15T08:00:00+00:00"}, False), (None, True)],
    ids=["completed", "rescheduled", "deleted"],
)
def test_a_started_task_somebody_worked_on_rules_the_undo_out(
    client: TestClient, db: Any, change: dict[str, str] | None, allowed: bool
) -> None:
    name = f"undo-l-{next(iter(change)) if change else 'deleted'}"
    run = Run(client, db, name)
    tasks = db.collection("tasks")
    task = {"status": "dormant", "entity_type": "plant_instance", "trigger_phase": "ripening", "tenant_key": "t-garden"}
    tasks.insert({**task, "_key": f"{name}-task", "name": "Check heads", "entity_key": run.plants[0]})
    run.advance()
    if change is None:
        tasks.delete(f"{name}-task")
    else:
        tasks.update({"_key": f"{name}-task", **change})
    if allowed:
        response = run.undo()
        assert (response.status_code, response.json()["returned_task_keys"]) == (200, [])
        assert not tasks.has(f"{name}-task")
    else:
        run.refused("task_changed")


def test_a_change_written_before_the_record_existed_is_not_undone(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-m")
    run.advance()
    (entry,) = [e for e in _entries(db, run.key) if e.get("exited_at") is None]
    db.collection("phase_histories").update({"_key": entry["_key"], "run_transition": None})
    run.refused("not_recorded")


def test_a_repeated_request_after_a_failure_is_not_undone(client: TestClient, db: Any) -> None:
    """The repeated request does not know what the plants of the failed one were, so nothing is offered."""
    run = Run(client, db, "undo-n")

    def failing(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("write lost")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ArangoPlantingRunRepository, "enter_phase", failing)
        with pytest.raises(RuntimeError, match="write lost"):
            run.advance()
    run.advance()
    run.refused("not_recorded")


def test_an_ended_run_is_not_undone(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-o")
    run.advance()
    db.collection("planting_runs").update({"_key": run.key, "status": "completed"})
    run.refused("run_ended")


def test_a_harvesting_run_is_undone(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-p")
    db.collection("planting_runs").update({"_key": run.key, "status": "harvesting"})
    run.advance()
    assert run.undo().status_code == 200
    assert db.collection("planting_runs").get(run.key)["status"] == "harvesting"


def test_the_undo_opens_no_backward_transition(client: TestClient, db: Any) -> None:
    """REQ-003: outside the undo a phase still does not change backwards, for the plant and for its run."""
    run = Run(client, db, "undo-q")
    run.advance()
    back = {"target_phase_key": _phase(db, "vegetative")}
    assert client.post(f"{run.url}/transition", json=back).json()["moved_plant_keys"] == []
    assert db.collection("plant_instances").get(run.plants[0])["current_phase_key"] == _phase(db, "ripening")
    db.collection("planting_runs").update({"_key": run.key, "status": "completed"})
    single = client.post(f"/api/v1/plant-instances/{run.plants[0]}/phases/transition", json=back)
    assert single.status_code >= 400
    assert "Backward transition not allowed" in single.text


def test_the_calendar_does_not_read_an_undone_phase(client: TestClient, db: Any) -> None:
    from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository

    run = Run(client, db, "undo-r")
    run.advance()
    assert run.undo().status_code == 200
    rows = ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key="t-garden")
    phases = {row["plant_key"]: [h["phase_name"] for h in row["phase_histories"]] for row in rows}
    assert phases[run.plants[0]] == ["vegetative"]


# ── A snapshot that names something else than what the change wrote ──────


def _edit_record(db: Any, run: Run, change: Callable[[dict[str, Any]], None]) -> None:
    (entry,) = [e for e in _entries(db, run.key) if e.get("exited_at") is None]
    record = entry["run_transition"]
    change(record)
    db.collection("phase_histories").update({"_key": entry["_key"], "run_transition": record})


@pytest.mark.parametrize("owner", ["run", "plant"])
@pytest.mark.parametrize("key", ["foreign", "missing"])
def test_a_history_key_that_is_not_the_runs_own_is_refused(client: TestClient, db: Any, owner: str, key: str) -> None:
    run = Run(client, db, f"undo-t-{owner}-{key}")
    run.advance()
    row = {"plant_instance_key": "x", "phase_key": _phase(db, "vegetative"), "entered_at": _STARTED}
    foreign = db.collection("phase_histories").insert({**row, "exited_at": _iso(), "tenant_key": "t-other"})["_key"]

    def change(record: dict[str, Any]) -> None:
        holder = record if owner == "run" else record["plants"][0]
        holder["closed_entries"][0]["history_key"] = foreign if key == "foreign" else "no-such-entry"

    _edit_record(db, run, change)
    before = db.collection("phase_histories").get(foreign)
    run.refused("phase_changed")
    assert db.collection("phase_histories").get(foreign) == before


@pytest.mark.parametrize("belongs", ["other-tenant", "other-plant"])
def test_a_task_that_is_not_the_plants_own_is_refused(client: TestClient, db: Any, belongs: str) -> None:
    run = Run(client, db, f"undo-u-{belongs}")
    run.advance()
    tenant = "t-other" if belongs == "other-tenant" else "t-garden"
    entity = "somebody" if belongs == "other-plant" else run.plants[0]
    task = {"tenant_key": tenant, "entity_type": "plant_instance", "entity_key": entity, "status": "pending"}
    db.collection("tasks").insert({**task, "_key": f"{run.key}-task", "name": "Not yours"})
    started = {"task_key": f"{run.key}-task", "previous_due_date": None, "started_due_date": None}
    _edit_record(db, run, lambda record: record["plants"][0].update(started_tasks=[started]))
    before = db.collection("tasks").get(f"{run.key}-task")
    run.refused("task_changed")
    assert db.collection("tasks").get(f"{run.key}-task") == before


def test_a_write_that_reaches_less_than_the_plan_leaves_everything_as_it_was(client: TestClient, db: Any) -> None:
    """The writes check for themselves: a decision that let a wrong key through still writes nothing."""
    run = Run(client, db, "undo-v")
    run.advance()
    _edit_record(db, run, lambda record: record["closed_entries"][0].update(history_key="no-such-entry"))
    before = run.snapshot()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(RunPhaseUndoEngine, "_reopens_what_it_closed", staticmethod(lambda state, record: True))
        response = run.undo()
    assert (response.status_code, response.json()["error_code"]) == (422, "run.undo_phase_changed")
    assert run.snapshot() == before


@pytest.mark.parametrize("tenant", ["t-other", ""])
def test_a_transition_does_not_start_a_task_of_another_tenant(client: TestClient, db: Any, tenant: str) -> None:
    run = Run(client, db, f"undo-w-{tenant or 'none'}")
    task = {"status": "dormant", "entity_type": "plant_instance", "trigger_phase": "ripening", "name": "Waits"}
    key = db.collection("tasks").insert({**task, "entity_key": run.plants[0], "tenant_key": tenant})["_key"]
    before = db.collection("tasks").get(key)
    run.advance()
    assert db.collection("tasks").get(key) == before
    assert run.undo().status_code == 200
    assert db.collection("tasks").get(key) == before


# ── The change that can be undone stays the last one ─────────────────────


def test_repeating_the_transition_keeps_the_change_undoable(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-x")
    first = run.advance().json()
    before = run.snapshot()
    again = run.advance().json()
    assert again["moved_plant_keys"] == [] and again["previous_phase"] == again["new_phase"]
    assert set(again) == set(first)
    assert datetime.fromisoformat(again["transitioned_at"]) == datetime.fromisoformat(first["transitioned_at"])
    assert run.snapshot() == before
    assert run.undo().status_code == 200
    assert db.collection("planting_runs").get(run.key)["current_phase_key"] == _phase(db, "vegetative")


def test_a_repeated_request_completes_a_history_left_unfinished(client: TestClient, db: Any) -> None:
    """A run an earlier version left on a phase without its entry: the repeated request writes it, without an undo."""
    run = Run(client, db, "undo-y")
    ripening = _phase(db, "ripening")
    db.collection("planting_runs").update({"_key": run.key, "current_phase_key": ripening})
    run.advance()
    assert [e["phase_key"] for e in _entries(db, run.key) if e.get("exited_at") is None] == [ripening]
    run.refused("not_recorded")


def test_a_failed_history_write_leaves_the_run_on_its_phase(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-y2")
    stored = db.collection("planting_runs").get(run.key)
    entries = _entries(db, run.key)

    def lost(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("write lost")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(TransactionCollection, "insert", lost)
        with pytest.raises(RuntimeError, match="write lost"):
            run.advance()
    assert db.collection("planting_runs").get(run.key) == stored
    assert _entries(db, run.key) == entries


def _transition(run: Run, phase: str) -> Response:
    body = {"target_phase_key": _phase(run.db, phase), "target_phase_name": phase}
    return run.client.post(f"{run.url}/transition", json=body)


@pytest.mark.parametrize("moment", ["before-the-plants", "after-the-plants"])
def test_an_undo_during_a_transition_leaves_one_winner(client: TestClient, db: Any, moment: str) -> None:
    run = Run(client, db, f"undo-z-{moment}")
    run.advance("ripening")
    move, undone = PlantingRunService._move_plants_with_run, []

    def interleaved(self: PlantingRunService, *args: Any, **kwargs: Any) -> Any:
        if moment == "before-the-plants":
            undone.append(run.undo())
        moved = move(self, *args, **kwargs)
        if moment == "after-the-plants":
            undone.append(run.undo())
        return moved

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(PlantingRunService, "_move_plants_with_run", interleaved)
        response = _transition(run, "senescence")
    codes = (undone[0].status_code, response.status_code)
    assert codes == ((200, 409) if moment == "before-the-plants" else (422, 200))
    # Whoever lost, repeating the transition brings the run and its plants together, each with one open entry.
    assert _transition(run, "senescence").status_code == 200
    senescence = _phase(db, "senescence")
    assert db.collection("planting_runs").get(run.key)["current_phase_key"] == senescence
    for owner in (run.key, *run.plants):
        assert [e["phase_key"] for e in _entries(db, owner) if e.get("exited_at") is None] == [senescence]


@pytest.mark.parametrize("moment", ["before-the-commit", "after-the-run"])
def test_a_double_click_opens_one_history_entry(client: TestClient, db: Any, moment: str) -> None:
    """The second request arrives while the first one writes the run and its history."""
    run = Run(client, db, f"undo-double-{moment}")
    second: list[Response] = []
    owner, method = {
        "before-the-commit": (TransactionCollection, "insert"),
        "after-the-run": (ArangoPlantingRunRepository, "enter_phase"),
    }[moment]
    write = getattr(owner, method)

    def interleaved(self: Any, *args: Any, **kwargs: Any) -> Any:
        first = not second
        if first and moment == "before-the-commit":
            second.append(_transition(run, "ripening"))
        written = write(self, *args, **kwargs)
        if first and moment == "after-the-run":
            # Marks the slot before the call, so that the second request does not interleave a third.
            second.append(Response(0))
            second[0] = _transition(run, "ripening")
        return written

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, method, interleaved)
        response = _transition(run, "ripening")
    assert (response.status_code, second[0].status_code) == (200, 409 if moment == "before-the-commit" else 200)
    entered = [entry for entry in _entries(db, run.key) if entry["phase_key"] == _phase(db, "ripening")]
    assert len(entered) == 1
    assert entered[0].get("exited_at") is None and entered[0]["run_transition"]
    assert run.undo().status_code == 200


# ── Writes that meet an undo (§4.3c, #3440) ──────────────────────────────


def _during(patch: pytest.MonkeyPatch, owner: type, method: str, interrupt: Callable[[], Any]) -> list[Any]:
    """Let ``interrupt`` commit right before the first call of ``owner.method``; what it answered."""
    write, answers, calls = getattr(owner, method), [], []

    def interleaved(self: Any, *args: Any, **kwargs: Any) -> Any:
        # Counted before the interruption: it may call the same method itself.
        calls.append(method)
        if len(calls) == 1:
            answers.append(interrupt())
        return write(self, *args, **kwargs)

    patch.setattr(owner, method, interleaved)
    return answers


def _open_phases(db: Any, owner: str) -> list[str]:
    return [entry["phase_key"] for entry in _entries(db, owner) if entry.get("exited_at") is None]


def test_a_rename_does_not_take_back_an_undo(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-w-rename")
    run.advance()
    with pytest.MonkeyPatch.context() as patch:
        undone = _during(patch, PlantingRunService, "_require_reservation_unmoved", run.undo)
        renamed = client.put(run.url, json={"name": "Lettuce"})
    assert (undone[0].status_code, renamed.status_code) == (200, 200), renamed.text
    stored = db.collection("planting_runs").get(run.key)
    assert (stored["name"], stored["current_phase_key"]) == ("Lettuce", _phase(db, "vegetative"))
    assert _instant(stored["current_phase_started_at"]) == _instant(_STARTED)


def test_ending_a_run_does_not_take_back_an_undo(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-w-end")
    run.advance()
    with pytest.MonkeyPatch.context() as patch:
        undone = _during(patch, PlantingRunService, "_owned_run_plant_rows", run.undo)
        ended = client.post(f"{run.url}/batch-remove", json={"reason": "frost"})
    assert (undone[0].status_code, ended.status_code) == (200, 200), ended.text
    stored = db.collection("planting_runs").get(run.key)
    assert (stored["status"], stored["current_phase_key"]) == ("cancelled", _phase(db, "vegetative"))


def test_adopting_a_plant_does_not_take_back_an_undo(client: TestClient, db: Any) -> None:
    giver, run = Run(client, db, "undo-w-giver", plants=1), Run(client, db, "undo-w-adopt")
    (plant,) = giver.plants
    assert client.post(f"{giver.url}/plants/{plant}/detach", json={"reason": "moved"}).status_code == 200
    run.advance()
    with pytest.MonkeyPatch.context() as patch:
        undone = _during(patch, ArangoPlantingRunRepository, "link_run_to_plant", run.undo)
        adopted = client.post(f"{run.url}/adopt-plants", json={"plant_keys": [plant]})
    assert (undone[0].status_code, adopted.status_code) == (200, 200), adopted.text
    assert adopted.json()["adopted_keys"] == [plant]
    stored = db.collection("planting_runs").get(run.key)
    assert (stored["actual_quantity"], stored["current_phase_key"]) == (1, _phase(db, "vegetative"))


def test_an_undo_inside_a_plants_change_leaves_one_open_entry(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-w-close")
    run.advance("ripening")
    with pytest.MonkeyPatch.context() as patch:
        undone = _during(patch, ArangoLifecycleRepository, "update_phase_history", run.undo)
        response = _transition(run, "senescence")
    assert (undone[0].status_code, response.status_code) == (200, 409), response.text
    vegetative = _phase(db, "vegetative")
    for owner in (run.key, *run.plants):
        assert _open_phases(db, owner) == [vegetative]
        assert [entry["phase_name"] for entry in _entries(db, owner) if entry.get("undone_at")] == ["ripening"]
    assert _transition(run, "senescence").status_code == 200
    for owner in (run.key, *run.plants):
        assert _open_phases(db, owner) == [_phase(db, "senescence")]


@pytest.mark.parametrize("other", ["undo", "transition"])
@pytest.mark.parametrize("edit", ["date", "delete"])
def test_an_edit_of_an_entry_does_not_take_back_a_phase_change(
    client: TestClient, db: Any, edit: str, other: str
) -> None:
    run = Run(client, db, f"undo-w-{edit}-{other}")
    run.advance()
    plant = run.plants[0]
    (current,) = [entry for entry in _entries(db, plant) if entry.get("exited_at") is None]
    url = f"/api/v1/plant-instances/{plant}/phases/history/{current['_key']}"
    read, answers = ArangoLifecycleRepository.get_phase_history, []

    def interleaved(self: ArangoLifecycleRepository, *args: Any, **kwargs: Any) -> Any:
        history = read(self, *args, **kwargs)
        if not answers:
            # Marks the slot first: the phase change reads histories as well.
            answers.append(Response(0))
            answers[0] = run.undo() if other == "undo" else _transition(run, "senescence")
        return history

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ArangoLifecycleRepository, "get_phase_history", interleaved)
        body = {"entered_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat()}
        response = client.delete(url) if edit == "delete" else client.patch(url, json=body)
    assert (answers[0].status_code, response.status_code) == (200, 409), response.text
    phase = _phase(db, "vegetative" if other == "undo" else "senescence")
    assert _open_phases(db, plant) == [phase]
    assert db.collection("phase_histories").get(current["_key"])["exited_at"]
    assert db.collection("plant_instances").get(plant)["current_phase_key"] == phase


def test_deleting_the_current_entry_reopens_the_one_before(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-w-deleted")
    run.advance()
    plant = run.plants[0]
    (current,) = [entry for entry in _entries(db, plant) if entry.get("exited_at") is None]
    response = client.delete(f"/api/v1/plant-instances/{plant}/phases/history/{current['_key']}")
    assert response.status_code == 204, response.text
    assert [entry["phase_key"] for entry in _entries(db, plant)] == [_phase(db, "vegetative")]
    assert _open_phases(db, plant) == [_phase(db, "vegetative")]
    assert db.collection("phase_histories").get(current["_key"]) is None
    edges = db.collection("phase_history_edge").find({"_to": current["_id"]})
    assert list(edges) == []


def test_a_run_deleted_during_a_transition_is_not_found(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-w-gone")
    with pytest.MonkeyPatch.context() as patch:
        _during(
            patch, ArangoPlantingRunRepository, "enter_phase", lambda: db.collection("planting_runs").delete(run.key)
        )
        response = _transition(run, "ripening")
    assert response.status_code == 404, response.text


def _planned_run(db: Any, name: str, prefix: str) -> str:
    """A planned run of two plants without a location; the url of its ``create-plants``."""
    run = {"_key": name, "tenant_key": "t-garden", "name": name, "run_type": "monoculture", "status": "planned"}
    db.collection("planting_runs").insert(run)
    entry = {"run_key": name, "tenant_key": "t-garden", "species_key": _species_key(db), "quantity": 2}
    db.collection("planting_run_entries").insert({**entry, "id_prefix": prefix})
    return f"/api/v1/t/garden/planting-runs/{name}/create-plants"


def _instance_ids(db: Any, prefix: str) -> list[str]:
    query = (
        "FOR p IN plant_instances FILTER STARTS_WITH(p.instance_id, @prefix) SORT p.instance_id RETURN p.instance_id"
    )
    return list(db.aql.execute(query, bind_vars={"prefix": prefix}))


@pytest.mark.parametrize("lost", [True, False], ids=["history-lost", "history-stored"])
def test_a_run_starts_together_with_its_history(client: TestClient, db: Any, lost: bool) -> None:
    name = f"undo-w-start-{lost}".lower()
    url = _planned_run(db, name, "LOST" if lost else "KEPT")
    insert = TransactionCollection.insert_many

    def losing(self: TransactionCollection, *args: Any, **kwargs: Any) -> Any:
        if self.name == "phase_histories":
            raise RuntimeError("write lost")
        return insert(self, *args, **kwargs)

    if lost:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(TransactionCollection, "insert_many", losing)
            with pytest.raises(RuntimeError, match="write lost"):
                client.post(url)
        assert db.collection("planting_runs").get(name)["status"] == "planned"
        assert _entries(db, name) == []
        # Nothing of the start is left, so the request can simply be repeated (#3444).
        assert list(db.collection("run_contains").find({"_from": f"planting_runs/{name}"})) == []
        assert _instance_ids(db, "LOC_LOST_") == []
    response = client.post(url)
    assert response.status_code == 201, response.text
    stored = db.collection("planting_runs").get(name)
    assert (stored["status"], stored["actual_quantity"]) == ("active", 2)
    assert _open_phases(db, name) == [stored["current_phase_key"]]


def test_two_requests_that_start_a_run_create_its_plants_once(client: TestClient, db: Any) -> None:
    url = _planned_run(db, "undo-w-twice", "TWICE")
    with pytest.MonkeyPatch.context() as patch:
        first = _during(patch, ArangoPlantingRunRepository, "start_with_plants", lambda: client.post(url))
        second = client.post(url)
    assert (first[0].status_code, second.status_code) == (201, 409), second.text
    assert second.json()["error_code"] == "INVALID_RUN_STATE"
    assert _instance_ids(db, "LOC_TWICE_") == ["LOC_TWICE_01", "LOC_TWICE_02"]
    assert db.collection("planting_runs").get("undo-w-twice")["actual_quantity"] == 2
    assert len(_open_phases(db, "undo-w-twice")) == 1


def test_a_run_renamed_while_it_starts_still_gets_its_plants(client: TestClient, db: Any) -> None:
    url = _planned_run(db, "undo-w-named", "NAMED")
    rename = url.removesuffix("/create-plants")
    with pytest.MonkeyPatch.context() as patch:
        _during(
            patch, ArangoPlantingRunRepository, "start_with_plants", lambda: client.put(rename, json={"name": "New"})
        )
        response = client.post(url)
    assert response.status_code == 201, response.text
    stored = db.collection("planting_runs").get("undo-w-named")
    assert (stored["name"], stored["status"], stored["actual_quantity"]) == ("New", "active", 2)
    assert _instance_ids(db, "LOC_NAMED_") == ["LOC_NAMED_01", "LOC_NAMED_02"]


# ── Plant writes that meet an undo (§4.3c, #3444) ────────────────────────


@pytest.mark.parametrize("write", ["edit", "remove"])
def test_a_plant_write_does_not_take_back_an_undo(client: TestClient, db: Any, write: str) -> None:
    run = Run(client, db, f"undo-p-{write}", plants=1)
    (plant,) = run.plants
    run.advance()
    url = f"/api/v1/t/garden/plant-instances/{plant}"
    with pytest.MonkeyPatch.context() as patch:
        undone = _during(patch, ArangoPlantInstanceRepository, "write_fields", run.undo)
        response = (
            client.patch(url, json={"plant_name": "Lettuce"}) if write == "edit" else client.post(f"{url}/remove")
        )
    assert undone[0].status_code == 200, undone[0].text
    assert response.status_code == 200, response.text
    stored = db.collection("plant_instances").get(plant)
    assert stored["current_phase_key"] == _phase(db, "vegetative")
    assert _instant(stored["current_phase_started_at"]) == _instant(_STARTED)
    assert stored.get("plant_name") == ("Lettuce" if write == "edit" else None)
    assert (stored.get("removed_on") is not None) == (write == "remove")


def test_a_detached_plant_comes_back_to_the_run_it_left(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-p-back", plants=1)
    (plant,) = run.plants
    for _ in range(2):
        assert client.post(f"{run.url}/plants/{plant}/detach", json={"reason": "moved"}).status_code == 200
        adopted = client.post(f"{run.url}/adopt-plants", json={"plant_keys": [plant]})
        assert adopted.json()["adopted_keys"] == [plant], adopted.text
    (edge,) = db.collection("run_contains").find({"_to": f"plant_instances/{plant}"})
    assert edge.get("detached_at") is None and edge.get("detach_reason") is None
    # A plant the run already counted is not counted again (the row of ``Run`` starts without a count).
    assert db.collection("planting_runs").get(run.key).get("actual_quantity", 0) == 0


def test_the_calendar_names_the_run_a_plant_is_in_now(client: TestClient, db: Any) -> None:
    from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository

    former, run = Run(client, db, "undo-c-former", plants=1), Run(client, db, "undo-c-now", plants=1)
    (plant,) = former.plants

    def run_of_the_plant() -> list[str | None]:
        rows = ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key="t-garden")
        return [row["run_key"] for row in rows if row["plant_key"] == plant]

    assert run_of_the_plant() == [former.key]
    assert client.post(f"{former.url}/plants/{plant}/detach", json={"reason": "moved"}).status_code == 200
    assert run_of_the_plant() == [None]
    # The end of the run it left does not take the plant out of the calendar.
    db.collection("planting_runs").update({"_key": former.key, "status": "completed"})
    assert run_of_the_plant() == [None]
    assert client.post(f"{run.url}/adopt-plants", json={"plant_keys": [plant]}).json()["adopted_keys"] == [plant]
    assert run_of_the_plant() == [run.key]
    assert db.collection("planting_runs").get(run.key)["actual_quantity"] == 1


# ── Legacy histories ─────────────────────────────────────────────────────


def test_an_unreadable_history_does_not_fail_the_run(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-legacy-null")
    run.advance()
    closed = next(e for e in _entries(db, run.key) if e.get("exited_at"))
    db.collection("phase_histories").update({"_key": closed["_key"], "phase_key": None})
    run.refused("not_recorded")


def test_a_history_with_naive_instants_is_read_as_utc(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-legacy-naive")
    run.advance()
    assert run.undo().status_code == 200
    (current,) = [e for e in _entries(db, run.key) if e.get("exited_at") is None]
    db.collection("phase_histories").update({"_key": current["_key"], "entered_at": "2026-05-01T00:00:00"})
    run.refused("already_undone")


def test_the_status_of_an_erased_account_reads_anonymised(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-erased")
    run.advance()
    assert run.undo().status_code == 200
    for owner in (run.key, *run.plants):
        for entry in _entries(db, owner):
            if entry.get("undone_by_user_key"):
                db.collection("phase_histories").update(
                    {"_key": entry["_key"], "undone_by_user_key": ANONYMIZED_MARKER}
                )
    assert run.status()["last_undo"]["undone_by"] == PERFORMED_BY_ANONYMISED


# --- The open watering task follows every way a phase changes (ADR-008 F-8 acceptance-4) ---

#: Watering interval per phase; the species states none of its own here.
_DAYS = {"vegetative": 4, "ripening": 9}


def _with_open_watering(db: Any, run: Run) -> str:
    """A plant of the run, watered yesterday, with the watering task and note its phase asks for."""
    plant = run.plants[0]
    for phase, days in _DAYS.items():
        entry = db.collection("phase_sequence_entries").get(_phase(db, phase))
        db.collection("phase_sequence_entries").update({"_key": entry["_key"], "override_watering_interval_days": None})
        db.collection("phase_definitions").update(
            {"_key": entry["phase_definition_key"], "watering_interval_days": days}
        )
    db.collection("species").update({"_key": _species_key(db), "watering_guide": None}, keep_none=False)
    watered = datetime.now(UTC) - timedelta(days=1)
    due = (watered + timedelta(days=_DAYS["vegetative"])).replace(hour=0, minute=0, second=0, microsecond=0)
    profile = CareProfile(
        plant_key=plant, watering_interval_days=7, watering_interval_source="template", winter_watering_multiplier=1.0
    )
    profile = ArangoCareReminderRepository(db).create_linked_profile(profile, plant)
    ArangoCareReminderRepository(db).create_confirmation(
        CareConfirmation(
            plant_key=plant,
            care_profile_key=profile.key or "",
            reminder_type=ReminderType.WATERING,
            action=ConfirmAction.CONFIRMED,
            confirmed_at=watered,
        )
    )
    task = ArangoTaskRepository(db).create_task(
        build_care_reminder_task(
            plant_key=plant,
            plant_label=plant,
            tenant_key="t-garden",
            reminder_type=ReminderType.WATERING,
            due_date=due,
        )
    )
    NotificationPropagationService(ArangoNotificationRepository(db)).sync_care_notification(
        tenant_key="t-garden",
        plant_key=plant,
        reminder_type=ReminderType.WATERING,
        plant_label=plant,
        due_date=due,
        task_key=task.key,
        user_key="u-lead",
    )
    return plant


def _watering_days(db: Any, plant: str) -> tuple[int, int]:
    """Days from the last watering to the open task, and to the day its note names."""
    (task,) = db.collection("tasks").find({"entity_key": plant, "status": "pending"})
    (note,) = db.collection("notifications").find({"group_key": f"care.watering:{plant}"})
    watered = datetime.now(UTC).date() - timedelta(days=1)
    task_day, note_day = (
        datetime.fromisoformat(value).date() for value in (task["due_date"], note["data"]["due_date"])
    )
    return (task_day - watered).days, (note_day - watered).days


def test_the_watering_task_follows_the_run_and_its_undo(client: TestClient, db: Any) -> None:
    run = Run(client, db, "water-run")
    plant = _with_open_watering(db, run)
    assert _watering_days(db, plant) == (4, 4)

    run.advance()
    assert _watering_days(db, plant) == (9, 9)

    assert run.undo().status_code == 200
    assert _watering_days(db, plant) == (4, 4)


def test_the_watering_task_follows_a_single_plant_and_the_deleted_entry(client: TestClient, db: Any) -> None:
    run = Run(client, db, "water-single")
    plant = _with_open_watering(db, run)
    db.collection("run_contains").delete_match({"_to": f"plant_instances/{plant}"})

    body = {"target_phase_key": _phase(db, "ripening"), "target_phase_name": "ripening", "force": True}
    response = client.post(f"/api/v1/plant-instances/{plant}/phases/transition", json=body)
    assert response.status_code in (200, 201), response.text
    assert _watering_days(db, plant) == (9, 9)

    (current,) = [entry for entry in _entries(db, plant) if entry.get("exited_at") is None]
    response = client.delete(f"/api/v1/plant-instances/{plant}/phases/history/{current['_key']}")
    assert response.status_code == 204, response.text
    assert _watering_days(db, plant) == (4, 4)


def test_the_watering_task_follows_the_phase_a_plant_takes_from_its_run(client: TestClient, db: Any) -> None:
    run = Run(client, db, "water-detach")
    plant = _with_open_watering(db, run)
    db.collection("planting_runs").update({"_key": run.key, "current_phase_key": _phase(db, "ripening")})

    response = client.post(f"{run.url}/plants/{plant}/detach", json={"reason": "moved"})

    assert response.status_code == 200, response.text
    assert db.collection("plant_instances").get(plant)["current_phase_key"] == _phase(db, "ripening")
    assert _watering_days(db, plant) == (9, 9)


def test_a_task_completed_while_the_run_changes_phase_stays_completed(
    client: TestClient, db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Run(client, db, "water-race")
    plant = _with_open_watering(db, run)
    find = ArangoTaskRepository.find_open_care_task
    completed: list[str] = []

    def find_then_somebody_completes(self: ArangoTaskRepository, *args: Any, **kwargs: Any) -> Any:
        task = find(self, *args, **kwargs)
        if task is not None and not completed:
            db.collection("tasks").update({"_key": task.key, "status": "completed"})
            completed.append(task.key or "")
        return task

    monkeypatch.setattr(ArangoTaskRepository, "find_open_care_task", find_then_somebody_completes)
    run.advance()

    assert db.collection("tasks").get(completed[0])["status"] == "completed"
    (note,) = ArangoNotificationRepository(db).list_by_group_key(f"care.watering:{plant}", tenant_key="t-garden")
    assert (datetime.fromisoformat(note.data["due_date"]).date() - datetime.now(UTC).date()).days == 3, "as before"


@pytest.mark.parametrize("way", ["transition", "undo"])
def test_the_reminders_of_a_run_follow_together_once_the_run_is_stored(
    client: TestClient, db: Any, monkeypatch: pytest.MonkeyPatch, way: str
) -> None:
    """Whether a plan waters a plant depends on the phase of the run, and is read once for all its plants."""
    run = Run(client, db, f"water-shared-{way}")
    for _plant in list(run.plants):
        run.plants.insert(0, run.plants.pop())
        _with_open_watering(db, run)
    if way == "undo":
        run.advance()
    read_on: list[str] = []

    def plan_set(_tenant_key: str) -> set[str]:
        read_on.append(db.collection("planting_runs").get(run.key)["current_phase_key"])
        return set()

    monkeypatch.setattr(dependencies, "_plants_watered_by_a_plan", plan_set)
    if way == "undo":
        assert run.undo().status_code == 200
    else:
        run.advance()

    assert read_on == [_phase(db, "vegetative" if way == "undo" else "ripening")]
    assert {_watering_days(db, plant) for plant in run.plants} == {(4, 4) if way == "undo" else (9, 9)}
