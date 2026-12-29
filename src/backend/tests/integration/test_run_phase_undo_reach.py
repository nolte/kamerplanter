"""Undo of a planting run's last phase change through the real routes, services and database (REQ-013 §4.3b, #3420).

The catalogue is written by the real seed run. Only the authentication is replaced; tenant, membership and role are
read from the database.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_run_phase_undo_reach.py -v
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI, Header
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
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.domain.models.membership import Membership
from app.domain.models.user import User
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
    app.include_router(plants_router, prefix="/api/v1/t/{tenant_slug}")
    app.include_router(runs_router, prefix="/api/v1/t/{tenant_slug}")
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


_RECORDS: dict[str, tuple[str, dict[str, Any], str]] = {
    "harvest": ("harvest_batches", {"batch_id": "B-{plant}", "harvest_date": "now"}, "harvest_batch"),
    "ripeness": ("harvest_observations", {"observed_at": "now"}, "harvest_observation"),
    "treatment": ("treatment_applications", {"applied_at": "now"}, "treatment"),
    "ec-check": (
        "care_events",
        {
            "plant_keys": ["{plant}"],
            "category": "ec_check",
            "measurements": [{"parameter": "ec"}],
            "performed_at": "now",
        },
        "measurement",
    ),
    "runoff": ("watering_logs", {"plant_keys": ["{plant}"], "runoff_ec": 1.4, "logged_at": "now"}, "measurement"),
    "feeding": ("feeding_events", {"measured_ph_after": 6.1, "timestamp": "now"}, "measurement"),
}


def _record(db: Any, kind: str, plant: str, *, when: str) -> None:
    collection, fields, _expected = _RECORDS[kind]

    def fill(value: Any) -> Any:
        if isinstance(value, list):
            return [fill(item) for item in value]
        return when if value == "now" else value.replace("{plant}", plant) if isinstance(value, str) else value

    row = {name: fill(value) for name, value in fields.items()}
    if "plant_keys" not in row:
        row["plant_key"] = plant
    db.collection(collection).insert({**row, "tenant_key": "t-garden", "created_at": when})


@pytest.mark.parametrize("kind", sorted(_RECORDS))
def test_records_of_the_new_phase_rule_the_undo_out(client: TestClient, db: Any, kind: str) -> None:
    run = Run(client, db, f"undo-j-{kind}")
    # What was recorded before the change belongs to the phase the run goes back to.
    _record(db, kind, run.plants[0], when=_iso(timedelta(days=-2)))
    run.advance()
    assert run.status()["available"] is True
    _record(db, kind, run.plants[1], when=_iso())
    collection = db.collection(_RECORDS[kind][0])
    stored = collection.count()
    assert run.refused("data_recorded")["records"] == [_RECORDS[kind][2]]
    assert collection.count() == stored


def test_a_watering_without_a_measurement_does_not_stand_in_the_way(client: TestClient, db: Any) -> None:
    run = Run(client, db, "undo-k")
    run.advance()
    log = {"tenant_key": "t-garden", "plant_keys": run.plants, "volume_liters": 1, "ec_before": 1.2}
    stored = db.collection("watering_logs").insert({**log, "logged_at": _iso(), "created_at": _iso()})
    assert run.undo().status_code == 200
    assert db.collection("watering_logs").get(stored["_key"])["_rev"] == stored["_rev"]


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

    def failing(self: Any, key: str, model: Any) -> Any:
        raise RuntimeError("write lost")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ArangoPlantingRunRepository, "update", failing)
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
