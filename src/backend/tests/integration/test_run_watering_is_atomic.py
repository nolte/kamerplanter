"""#3493 - confirming the watering of a whole run: all of it is stored, or nothing, and the same task only once.

Every write the confirmation makes is recorded at the driver (``tests/support/write_arms.py``) and then lets the
confirmation fail in turn, so a write added later is tested without being named here. What is compared is every
document of every collection. Real services over a real ArangoDB, wired by :mod:`app.common.dependencies`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest
from arango import ArangoClient
from arango.collection import StandardCollection
from arango.exceptions import DocumentInsertError
from arango.http import DefaultHTTPClient
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.feeding_events.tenant_router import router as feeding_router
from app.api.v1.harvest.tenant_router import router as harvest_router
from app.api.v1.post_harvest.tenant_router import router as post_harvest_router
from app.api.v1.tanks.tenant_router import router as tanks_router
from app.api.v1.watering_events.tenant_router import router as watering_events_router
from app.api.v1.watering_logs.tenant_router import router as watering_logs_router
from app.common import dependencies as deps
from app.common.auth import get_current_tenant
from app.common.enums import ReminderType, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import (
    KamerplanterError,
    StoredDocumentInvalidError,
    TaskAlreadyClosedError,
    TransactionTimeBudgetExceededError,
    WriteConflictError,
)
from app.common.source_changes import SourceChange, _listeners, bind_source_listener
from app.data_access.arango import collections as col
from app.data_access.arango import task_completion_repository
from app.domain.engines.notification_engine import NotificationEngine
from app.domain.models.task_completion import MAX_ANSWER_SECONDS
from app.domain.models.tenant_context import TenantContext
from app.domain.services import answer_time
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.run_watering_world import A_DAY, OTHER, RUN, USER, RunWorld, T, day, everything, insert
from tests.support.write_arms import ForcedWriteError, recorded_writes

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("whether a failing write leaves something behind is the server's answer"),
]

TEST_DATABASE = run_database_name("run_watering_atomic")

#: The two services that confirm the watering of a run, and the collection each records it in.
RECORDS = {"events": col.WATERING_EVENTS, "logs": col.WATERING_LOGS}

WORLDS = {
    "one plant, no plan": RunWorld(1, None),
    "one plant, a plan": RunWorld(1, ""),
    "one plant, a channel": RunWorld(1, "tank"),
    "three plants, no plan": RunWorld(3, None),
    "three plants, a plan": RunWorld(3, ""),
    "three plants, a channel": RunWorld(3, "tank"),
}


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def db(database, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(deps, "get_db", lambda: database)
    return database


def _service(path: str) -> Any:
    return deps.get_watering_service() if path == "events" else deps.get_watering_log_service()


QUICK = pytest.mark.parametrize("quick", [False, True], ids=["confirm", "quick"])
#: The UI always sends an id, other callers need not.
WITH_ID = pytest.mark.parametrize("with_id", [False, True], ids=["no id", "an id"])


def _confirm(
    path: str, world: RunWorld, task_key: str, *, quick: bool = False, with_id: bool = False, service: Any = None
) -> dict[str, Any]:
    service = service or _service(path)
    confirm = service.quick_confirm_watering if quick else service.confirm_watering
    return confirm(
        RUN,
        task_key,
        channel_id=world.channel or None,
        tenant_key=T,
        user_key=USER,
        client_event_id=uuid4() if with_id else None,
    )


@QUICK
@pytest.mark.parametrize("named", [True, False], ids=["a task", "a day"])
@pytest.mark.parametrize("which", WORLDS)
@pytest.mark.parametrize("path", RECORDS)
@WITH_ID
def test_no_single_failing_write_leaves_anything_behind(
    db, path: str, which: str, named: bool, quick: bool, with_id: bool
) -> None:
    world = WORLDS[which]
    run: Callable[[], Any] = lambda: _confirm(  # noqa: E731
        path, world, world.named_task if named else A_DAY, quick=quick, with_id=with_id
    )
    world.fill(db)
    with recorded_writes() as unhindered:
        run()
    written = {write.collection for write in unhindered.writes}
    expected = {RECORDS[path], col.TASKS, col.CARE_CONFIRMATIONS, col.NOTIFICATIONS}
    if path == "events" and world.channel is not None:
        expected |= {col.FEEDING_EVENTS, col.FED_BY}
    assert expected <= written, "the confirmation does not write what it is here for"

    world.fill(db)
    before = everything(db)
    left_behind = []
    for index, arm in enumerate(unhindered.writes):
        with recorded_writes(fail_at=index), suppress(Exception):  # judged by what is stored
            run()
        after = everything(db)
        if after != before:
            changed = sorted(name for name in before | after if after.get(name) != before.get(name))
            left_behind.append((f"{arm.collection}.{arm.method}", changed))
            world.fill(db)
            before = everything(db)
    assert left_behind == []

    with recorded_writes(fail_commit=True), pytest.raises(ForcedWriteError):
        run()
    assert everything(db) == before, "a write of the confirmation is made beside its transaction"
    assert unhindered.commits == 1


def _open(db, collection: str, **match: Any) -> list[str]:
    rows = db.collection(collection).all()
    return sorted(row["_key"] for row in rows if all(row.get(name) == value for name, value in match.items()))


@pytest.mark.parametrize("named", [True, False], ids=["a task", "a day"])
@pytest.mark.parametrize("path", RECORDS)
def test_what_a_confirmation_stores(db, path: str, named: bool) -> None:
    """The same as before it was one transaction: this passed against the single writes too."""
    world = RunWorld(3, "tank")
    world.fill(db)
    db.collection(col.CARE_PROFILES).delete("cp_p2")
    insert(
        db,
        col.PLANT_INSTANCES,
        _key="foreign",
        tenant_key=OTHER,
        instance_id="F",
        species_key="sp1",
        planted_on="2026-01-01",
    )
    insert(db, col.RUN_CONTAINS, _from=f"{col.PLANTING_RUNS}/{RUN}", _to=f"{col.PLANT_INSTANCES}/foreign")
    db.collection(col.TASKS).update({"_key": "water_p1", "watering_deferral": {"original_due_date": day(-1)}})
    task_key = world.named_task if named else None

    answer = _confirm(path, world, task_key or A_DAY)

    (record,) = db.collection(RECORDS[path]).all()
    assert (record["plant_keys"], record.get("task_key")) == (world.plant_keys, task_key)
    assert (record["channel_id"], record["application_method"]) == ("tank", "fertigation")
    assert _open(db, col.TASKS, status="pending") == ["water_p2"]  # no care profile, no reminder to answer
    assert {task["completed_at"] for task in db.collection(col.TASKS).all() if task["status"] == "completed"} == {
        record["watered_at" if path == "events" else "logged_at"].replace("Z", "+00:00")
    }
    # Only the plants with a care profile have a reminder to confirm.
    confirmations = {row["plant_key"]: row for row in db.collection(col.CARE_CONFIRMATIONS).all()}
    assert sorted(confirmations) == ["p0", "p1"]
    assert {key: row["closes_deferred_task"] for key, row in confirmations.items()} == {"p0": False, "p1": True}
    assert {row.get("task_key") for row in confirmations.values()} == {task_key}
    assert {row.get("watering_log_key") for row in confirmations.values()} == {
        record["_key"] if path == "logs" else None
    }
    assert {row["interval_base_days"] for row in confirmations.values()} == {7}
    notes = {row["_key"]: row for row in db.collection(col.NOTIFICATIONS).all()}
    assert {key for key, row in notes.items() if not (row.get("read_at") and row.get("acted_at"))} == {"n_water_p2"}
    if path == "events":
        feedings = list(db.collection(col.FEEDING_EVENTS).all())
        assert sorted(row["plant_key"] for row in feedings) == world.plant_keys
        assert {row["watering_event_key"] for row in feedings} == {record["_key"]}
        assert db.collection(col.FED_BY).count() == db.collection(col.WATERED_PLANT).count() == 3
        assert answer == {
            "watering_event_key": record["_key"],
            "feeding_events_created": 3,
            "task_completed": True,
            "warnings": [],
        }
    else:
        assert db.collection(col.LOG_PLANT).count() == db.collection(col.LOG_SLOT).count() == 3
        assert answer == {"watering_log_key": record["_key"], "task_completed": True, "warnings": []}


class TestTheSameTaskTwice:
    @pytest.mark.parametrize("second", RECORDS)
    @pytest.mark.parametrize("status", ["completed", "skipped"])
    @pytest.mark.parametrize("path", RECORDS)
    def test_a_settled_task_answers_409_and_stores_nothing(self, db, path: str, second: str, status: str) -> None:
        world = RunWorld(2, "")
        world.fill(db)
        if status == "completed":
            _confirm(path, world, world.named_task)
        else:
            deps.get_task_service().skip_task(world.named_task, tenant_key=T)
        before = everything(db)

        with pytest.raises(TaskAlreadyClosedError) as refused:
            _confirm(second, world, world.named_task)

        assert (refused.value.status_code, refused.value.error_code) == (409, "task.already_closed")
        assert everything(db) == before

    def test_a_task_opened_again_can_be_confirmed_again(self, db) -> None:
        world = RunWorld(1, "")
        world.fill(db)
        _confirm("events", world, world.named_task)
        deps.get_task_service().reopen_task(world.named_task, tenant_key=T)

        _confirm("events", world, world.named_task)

        assert db.collection(col.WATERING_EVENTS).count() == 2

    @pytest.mark.parametrize("second", RECORDS)
    @pytest.mark.parametrize("path", RECORDS)
    def test_two_at_the_same_time_give_one_watering(self, db, path: str, second: str) -> None:
        """Both have read the open task before either writes."""
        world = RunWorld(2, "")
        world.fill(db)
        services = [_service(path), _service(second)]
        both_have_read = Barrier(2, timeout=20)
        plants_of_the_run = type(services[0]._run_repo).get_run_plants

        def read(self: Any, *args: Any, **kwargs: Any) -> Any:
            rows = plants_of_the_run(self, *args, **kwargs)
            with suppress(Exception):  # the plants are read several times per confirmation
                both_have_read.wait(timeout=1)
            return rows

        def confirm(service: Any) -> Any:
            try:
                return service.confirm_watering(RUN, world.named_task, tenant_key=T, user_key=USER)
            except KamerplanterError as exc:
                return exc

        with (
            patch.object(type(services[0]._run_repo), "get_run_plants", read),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            answers = list(pool.map(confirm, services))

        stored = sum(db.collection(name).count() for name in RECORDS.values())
        refused = [answer for answer in answers if isinstance(answer, KamerplanterError)]
        assert stored == 1
        assert [each.status_code for each in refused] == [409]
        assert db.collection(col.CARE_CONFIRMATIONS).count() == 2

    @pytest.mark.parametrize("path", RECORDS)
    @QUICK
    @WITH_ID
    def test_a_task_settled_while_the_confirmation_reads_is_found_in_the_transaction(
        self, db, path: str, quick: bool, with_id: bool
    ) -> None:
        world = RunWorld(2, "")
        world.fill(db)
        service = _service(path)
        planned = service._planned_method

        def settled_meanwhile(*args: Any, **kwargs: Any) -> Any:
            db.collection(col.TASKS).update({"_key": world.named_task, "status": "skipped"})
            return planned(*args, **kwargs)

        service._planned_method = settled_meanwhile
        with pytest.raises(TaskAlreadyClosedError):
            _confirm(path, world, world.named_task, quick=quick, with_id=with_id, service=service)

        assert db.collection(RECORDS[path]).count() == 0
        assert _open(db, col.TASKS, status="pending") == ["plan_older", "water_p0", "water_p1"]

    @pytest.mark.parametrize("path", RECORDS)
    def test_a_day_is_recorded_as_often_as_it_is_confirmed(self, db, path: str) -> None:
        """Watering twice a day is allowed, and a day names no task: nothing tells a repeat from a second watering."""
        world = RunWorld(1, "")
        world.fill(db)

        answers = [_confirm(path, world, A_DAY) for _ in range(2)]

        assert db.collection(RECORDS[path]).count() == 2
        assert [answer["task_completed"] for answer in answers] == [True, False]


def test_the_reminders_of_many_plants_are_the_ones_read_for_each(db) -> None:
    """One read for the run (#3493) must choose like :meth:`find_open_care_task` does for a single plant."""
    RunWorld(3, None).fill(db)
    care = {key: value for key, value in db.collection(col.TASKS).get("water_p0").items() if key[0] != "_"}
    insert(db, col.TASKS, **(care | {"entity_key": "p1", "tenant_key": OTHER, "due_date": day(3)}), _key="foreign")
    insert(db, col.TASKS, **(care | {"entity_key": "p1", "reminder_type": "fertilizing"}), _key="fertilizing")
    db.collection(col.TASKS).update({"_key": "water_p2", "status": "skipped"})
    repo = deps.get_task_repo()

    many = repo.find_open_care_tasks(["p0", "p1", "p2"], ReminderType.WATERING, tenant_key=T)

    assert {plant: task.key for plant, task in many.items()} == {"p0": "water_p0", "p1": "water_p1"}
    for plant in ("p0", "p1", "p2"):
        one = repo.find_open_care_task(plant, ReminderType.WATERING, T, include_completed_today=False)
        assert many.get(plant) == one


@pytest.mark.parametrize("path", RECORDS)
@QUICK
@WITH_ID
def test_a_document_the_confirmation_needs_and_cannot_read_refuses_it_by_name(
    db, path: str, quick: bool, with_id: bool
) -> None:
    broken = {
        "profile": (col.CARE_PROFILES, "cp_p1", {"watering_interval_days": "often"}),
        "plant": (col.PLANT_INSTANCES, "p1", {"planted_on": "long ago"}),
        "open reminder": (col.TASKS, "water_p1", {"priority": "retired"}),
    }
    for collection, key, damage in broken.values():
        world = RunWorld(2, "")
        world.fill(db)
        db.collection(collection).update({"_key": key, **damage})
        before = everything(db)

        with pytest.raises(StoredDocumentInvalidError, match=RUN):
            _confirm(path, world, world.named_task, quick=quick, with_id=with_id)

        assert everything(db) == before


@pytest.mark.parametrize("path", RECORDS)
def test_what_follows_a_confirmation_hears_of_it_only_when_it_is_stored(db, path: str) -> None:
    """The channels are never asked, and the plant's timeline is told after the commit."""
    world = RunWorld(2, "")
    world.fill(db)
    heard: list[SourceChange] = []
    bind_source_listener(db, heard.extend)
    try:
        with patch.object(NotificationEngine, "__init__", side_effect=AssertionError("a channel was asked")):
            with recorded_writes(fail_commit=True), pytest.raises(ForcedWriteError):
                _confirm(path, world, world.named_task)
            assert heard == []

            _confirm(path, world, world.named_task)
    finally:
        _listeners.pop(db)
    told = {RECORDS[path]: 1, col.CARE_CONFIRMATIONS: 2} | ({col.FEEDING_EVENTS: 2} if path == "events" else {})
    assert Counter(change.collection for change in heard) == told


# ── A stored record that no longer satisfies its model, over the routes ──

#: Route -> (collection, a readable record, what breaks it, its requests by key).
SINGLE_ROW_ROUTES: dict[str, tuple[str, dict[str, Any], dict[str, Any], tuple[str, ...]]] = {
    "watering-logs": (
        col.WATERING_LOGS,
        {"volume_liters": 1.0, "plant_keys": ["p0"], "slot_keys": ["s0"], "application_method": "drench"},
        {"volume_liters": "much"},
        ("read", "edit", "delete", "runoff"),
    ),
    "watering-events": (
        col.WATERING_EVENTS,
        {"volume_liters": 1.0, "plant_keys": ["p0"], "watered_at": day(0), "application_method": "drench"},
        {"volume_liters": "much"},
        ("read",),
    ),
    "feeding-events": (
        col.FEEDING_EVENTS,
        {"plant_key": "p0", "timestamp": day(0), "application_method": "drench", "volume_applied_liters": 1.0},
        {"volume_applied_liters": "much"},
        ("read", "edit", "delete", "runoff"),
    ),
    "tanks": (
        col.TANKS,
        {"name": "Tank", "tank_type": "nutrient", "volume_liters": 50.0},
        {"volume_liters": "much"},
        ("read", "edit", "delete"),
    ),
    "harvest/batches": (col.HARVEST_BATCHES, {"plant_key": "p0"}, {"wet_weight_g": "much"}, ("read", "edit")),
    "post-harvest": (
        col.POST_HARVEST_BATCHES,
        {"harvest_batch_key": "h1", "plant_key": "p0"},
        {"start_weight_g": "much"},
        ("read", "delete"),
    ),
}
REQUESTS: dict[str, tuple[str, str, dict[str, Any] | None]] = {
    "read": ("GET", "", None),
    "edit": ("PUT", "", {"notes": "x"}),
    "delete": ("DELETE", "", None),
    "runoff": ("GET", "/runoff", None),
}
ROUTES = [(name, request) for name, (*_, requests) in SINGLE_ROW_ROUTES.items() for request in requests]


@pytest.fixture
def client(db) -> TestClient:
    app = FastAPI()
    for router in (
        watering_logs_router,
        watering_events_router,
        feeding_router,
        tanks_router,
        harvest_router,
        post_harvest_router,
    ):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key=T, tenant_slug="a", user_key=USER, role=TenantRole.LEAD
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(("name", "request_kind"), ROUTES)
def test_a_broken_record_of_another_tenant_answers_like_a_missing_one(
    db, client: TestClient, name: str, request_kind: str
) -> None:
    RunWorld(1, None).fill(db)
    collection, record, damage, _ = SINGLE_ROW_ROUTES[name]
    method, suffix, body = REQUESTS[request_kind]
    insert(db, collection, _key="foreign", tenant_key=OTHER, **{**record, **damage})
    insert(db, collection, _key="own", tenant_key=T, **{**record, **damage})

    def ask(key: str) -> tuple[int, dict[str, Any]]:
        response = client.request(method, f"/api/v1/t/a/{name}/{key}{suffix}", json=body)
        if response.status_code == 500:
            return 500, {}  # a bare text, not the error contract
        return response.status_code, {k: v for k, v in response.json().items() if k not in ("error_id", "timestamp")}

    missing_status, missing = ask("missing")
    foreign_status, foreign = ask("foreign")

    assert (missing_status, foreign_status) == (404, 404)
    assert str(foreign).replace("foreign", "missing") == str(missing)
    # Its owner learns that it exists and which field is broken, instead of a bare 500.
    status, own = ask("own")
    assert (status, own.get("error_code")) == (409, "STORED_DOCUMENT_INVALID")
    assert db.collection(collection).count() == 2


@pytest.mark.parametrize("path", RECORDS)
def test_the_api_answers_a_repeated_confirmation_like_a_repeated_completion(db, client: TestClient, path: str) -> None:
    world = RunWorld(1, "")
    world.fill(db)
    body = {"run_key": RUN, "task_key": world.named_task}

    first, repeat = (client.post(f"/api/v1/t/a/watering-{path}/confirm", json=body) for _ in range(2))

    assert (first.status_code, first.json()["task_completed"]) == (201, True)
    assert (repeat.status_code, repeat.json()["error_code"]) == (409, "task.already_closed")
    assert db.collection(RECORDS[path]).count() == 1


# ── Large runs, the time limit, refused rows and what changes meanwhile (review of #3493) ──


@pytest.mark.parametrize("phase", ["", "dormancy"], ids=["growing", "at winter rest"])
@pytest.mark.parametrize("path", RECORDS)
@WITH_ID
def test_the_number_of_requests_does_not_grow_with_the_plants(db, path: str, phase: str, with_id: bool) -> None:
    """Read one by one, a run of 1500 plants ran into the time limit and could not be confirmed at all."""

    def requests_for(plants: int) -> int:
        world = RunWorld(plants, "")
        world.fill(db)
        if phase:
            insert(
                db,
                col.GROWTH_PHASES,
                _key="phase",
                name=phase,
                lifecycle_key="lc",
                sequence_order=1,
                typical_duration_days=90,
            )
            db.collection(col.PLANT_INSTANCES).update_match({"tenant_key": T}, {"current_phase_key": "phase"})
        send = DefaultHTTPClient.send_request
        with patch.object(DefaultHTTPClient, "send_request", autospec=True, side_effect=send) as sent:
            _confirm(path, world, world.named_task, with_id=with_id)
        assert db.collection(col.CARE_CONFIRMATIONS).count() == plants
        return sent.call_count

    assert requests_for(60) == requests_for(3)


@pytest.mark.parametrize("where", ["while reading", "while storing"])
@pytest.mark.parametrize("path", RECORDS)
@QUICK
@WITH_ID
def test_a_confirmation_that_takes_too_long_stores_nothing_and_does_not_ask_to_split_the_run(
    db, path: str, where: str, quick: bool, with_id: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = RunWorld(3, "")
    world.fill(db)
    before = everything(db)
    if where == "while reading":
        started = iter([0.0])
        monkeypatch.setattr(answer_time, "clock", lambda: next(started, MAX_ANSWER_SECONDS / 2 + 1))
    else:
        monkeypatch.setattr(task_completion_repository, "_time_budget", lambda *_: 0.001)

    with pytest.raises(TransactionTimeBudgetExceededError, match="Nothing was stored; try again later") as refused:
        _confirm(path, world, world.named_task, quick=quick, with_id=with_id)

    assert (refused.value.status_code, refused.value.error_code) == (422, "TRANSACTION_TIME_BUDGET_EXCEEDED")
    assert "split" not in refused.value.message
    assert everything(db) == before


@pytest.mark.parametrize("path", RECORDS)
@QUICK
@WITH_ID
def test_one_refused_row_of_a_batch_refuses_the_whole_confirmation(db, path: str, quick: bool, with_id: bool) -> None:
    """The server answers a batch row by row and reports a refused one in the answer, not as a failed request."""
    world = RunWorld(3, "")

    def confirm(damaged: int | None) -> list[str]:
        batches: list[str] = []

        def spoiled(method: str) -> Any:
            original = getattr(StandardCollection, method)

            def write(self: StandardCollection, documents: Any, *args: Any, **kwargs: Any) -> Any:
                batches.append(f"{self.name}.{method}")
                if len(batches) - 1 == damaged:
                    # A key the collection does not have (update) and one it cannot store (insert).
                    documents = [*documents[:-1], {**documents[-1], "_key": "gone" if method == "update_many" else "/"}]
                return original(self, documents, *args, **kwargs)

            return patch.object(StandardCollection, method, write)

        with spoiled("insert_many"), spoiled("update_many"):
            _confirm(path, world, world.named_task, quick=quick, with_id=with_id)
        return batches

    world.fill(db)
    batches = confirm(None)
    assert {f"{col.CARE_CONFIRMATIONS}.insert_many", f"{col.NOTIFICATIONS}.update_many"} <= set(batches)
    for index, batch in enumerate(batches):
        world.fill(db)
        before = everything(db)
        # A notification deleted since it was listed is a conflict: the repeated request does not list it any more.
        expected = WriteConflictError if batch == f"{col.NOTIFICATIONS}.update_many" else DocumentInsertError
        with pytest.raises(expected):
            confirm(index)
        assert everything(db) == before, batch


def _changed_before_storing(service: Any, change: Callable[[], Any]) -> None:
    """Let *change* happen between the last read of the confirmation and its transaction."""
    transition = service._care_service.transition

    def after_the_change(**kwargs: Any) -> Any:
        change()
        return transition(**kwargs)

    service._care_service.transition = after_the_change


@pytest.mark.parametrize(
    ("change", "answer"),
    [
        ("a plant is removed", (409, "WRITE_CONFLICT")),
        ("a plant is detached", (409, "WRITE_CONFLICT")),
        ("a plant is deleted", (409, "WRITE_CONFLICT")),
        ("the run is ended", (409, "WRITE_CONFLICT")),
        ("the run is deleted", (404, "ENTITY_NOT_FOUND")),
    ],
)
@pytest.mark.parametrize("path", RECORDS)
@QUICK
@WITH_ID
def test_a_run_that_changed_since_it_was_read_is_not_watered(
    db, path: str, change: str, answer: tuple[int, str], quick: bool, with_id: bool
) -> None:
    world = RunWorld(3, "")
    world.fill(db)
    (edge,) = db.collection(col.RUN_CONTAINS).find({"_to": f"{col.PLANT_INSTANCES}/p1"})
    changes: dict[str, Callable[[], Any]] = {
        "a plant is removed": lambda: db.collection(col.PLANT_INSTANCES).update(
            {"_key": "p1", "removed_on": "2026-12-31"}
        ),
        "a plant is detached": lambda: db.collection(col.RUN_CONTAINS).update(
            {"_key": edge["_key"], "detached_at": day(0)}
        ),
        "a plant is deleted": lambda: deps.get_plant_repo().delete("p1"),
        "the run is ended": lambda: db.collection(col.PLANTING_RUNS).update({"_key": RUN, "status": "completed"}),
        "the run is deleted": lambda: db.collection(col.PLANTING_RUNS).delete(RUN),
    }
    stored: list[dict[str, Any]] = []
    service = _service(path)
    _changed_before_storing(service, lambda: (changes[change](), stored.append(everything(db))))

    with pytest.raises(KamerplanterError) as refused:
        _confirm(path, world, world.named_task, quick=quick, with_id=with_id, service=service)

    assert (refused.value.status_code, refused.value.error_code) == answer
    assert [everything(db)] == stored


@pytest.mark.parametrize("path", RECORDS)
@QUICK
@WITH_ID
def test_a_plant_added_or_a_care_profile_deleted_meanwhile_does_not_refuse_the_watering(
    db, path: str, quick: bool, with_id: bool
) -> None:
    world = RunWorld(2, "")
    world.fill(db)
    db.collection(col.RUN_CONTAINS).delete_match({"_to": f"{col.PLANT_INSTANCES}/p1"})
    # Removed before it was read and still in the run: watered with it as before.
    db.collection(col.PLANT_INSTANCES).update({"_key": "p0", "removed_on": "2026-12-01"})
    service = _service(path)

    def change() -> None:
        insert(db, col.RUN_CONTAINS, _from=f"{col.PLANTING_RUNS}/{RUN}", _to=f"{col.PLANT_INSTANCES}/p1")
        db.collection(col.CARE_PROFILES).delete("cp_p0")

    _changed_before_storing(service, change)
    _confirm(path, world, world.named_task, quick=quick, with_id=with_id, service=service)

    (record,) = db.collection(RECORDS[path]).all()
    assert record["plant_keys"] == ["p0"]


def test_the_care_profiles_of_many_plants_are_the_ones_read_for_each(db) -> None:
    RunWorld(3, None).fill(db)
    db.collection(col.CARE_PROFILES).delete("cp_p1")
    repo = deps.get_care_reminder_repo()

    many = repo.get_profiles_by_plant_keys(["p0", "p1", "p2"])

    assert sorted(many) == ["p0", "p2"]
    assert all(many.get(plant) == repo.get_profile_by_plant_key(plant) for plant in ("p0", "p1", "p2"))
    assert repo.get_profiles_by_plant_keys([]) == {}
