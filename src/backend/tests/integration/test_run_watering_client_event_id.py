"""#3493 - a watering of a run confirmed with a ``client_event_id`` is stored once, however often it is sent.

A day names no task, so only the id tells a repeated request from a second watering. Real services and routes over a
real ArangoDB; what must not change is compared over every document of every collection.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from arango import ArangoClient
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.watering_events.tenant_router import router as watering_events_router
from app.api.v1.watering_logs.tenant_router import router as watering_logs_router
from app.common import dependencies as deps
from app.common.auth import get_current_tenant
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango import collections as col
from app.data_access.arango import planting_run_repository
from app.domain.models.tenant_context import TenantContext
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.run_watering_world import A_DAY, OTHER, RUN, USER, RunWorld, T, everything, insert
from tests.support.write_arms import ForcedWriteError, recorded_writes

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("a unique index and two transactions decide which request is stored"),
]

TEST_DATABASE = run_database_name("run_watering_client_event")
RECORDS = {"events": col.WATERING_EVENTS, "logs": col.WATERING_LOGS}
KEY_OF = {"events": "watering_event_key", "logs": "watering_log_key"}
PATHS = pytest.mark.parametrize("path", RECORDS)
QUICK = pytest.mark.parametrize("quick", [False, True], ids=["confirm", "quick"])
ID = UUID("6f1c2a3e-8d4b-4c5e-9f00-1a2b3c4d5e6f")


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
    database.collection(col.CLIENT_EVENT_TOMBSTONES).truncate()
    return database


@pytest.fixture
def caller() -> dict[str, str]:
    return {"tenant": T, "user": USER}


@pytest.fixture
def client(db, caller: dict[str, str]) -> TestClient:
    app = FastAPI()
    for router in (watering_logs_router, watering_events_router):
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key=caller["tenant"], tenant_slug="a", user_key=caller["user"], role=TenantRole.LEAD
    )
    return TestClient(app, raise_server_exceptions=False)


def _post(client: TestClient, path: str, *, quick: bool = False, **body: Any) -> Any:
    route = f"/api/v1/t/a/watering-{path}/{'quick-confirm' if quick else 'confirm'}"
    return client.post(route, json={"run_key": RUN, "task_key": A_DAY} | body)


def _stored(db) -> int:
    return sum(db.collection(name).count() for name in RECORDS.values())


def _code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error_code"]


@pytest.mark.parametrize("which", [None, "", "tank"], ids=["no plan", "a plan", "a channel"])
@QUICK
@PATHS
def test_a_repeat_gets_the_first_answer_and_stores_nothing(
    db, client: TestClient, path: str, quick: bool, which: str | None
) -> None:
    """The answer of the first was lost after its commit, or the button was pressed twice."""
    world = RunWorld(2, which)
    world.fill(db)
    body = {"client_event_id": str(ID)} | ({"channel_id": which} if which else {})
    first = _post(client, path, quick=quick, **body)
    assert first.status_code == 201
    assert first.json()["task_completed"] is True
    after_the_first = everything(db)

    repeats = [_post(client, path, quick=quick, **body) for _ in range(2)]

    assert [(each.status_code, each.json()) for each in repeats] == [(201, first.json())] * 2
    assert everything(db) == after_the_first


@PATHS
def test_a_repeat_says_too_that_no_task_was_closed(db, client: TestClient, path: str) -> None:
    RunWorld(1, "").fill(db)
    _post(client, path)  # closes the task of the day
    first = _post(client, path, client_event_id=str(ID))
    assert first.json()["task_completed"] is False

    assert _post(client, path, client_event_id=str(ID)).json() == first.json()


@PATHS
def test_a_named_task_is_answered_and_not_refused_when_repeated(db, client: TestClient, path: str) -> None:
    world = RunWorld(1, "")
    world.fill(db)
    body = {"task_key": world.named_task, "client_event_id": str(ID)}
    first = _post(client, path, **body)

    again = _post(client, path, **body)

    assert (again.status_code, again.json()) == (201, first.json())
    # Another id is another watering, and that task is done.
    assert _code(_post(client, path, **body | {"client_event_id": str(uuid4())})) == (409, "task.already_closed")
    assert _stored(db) == 1


@PATHS
def test_the_first_request_that_stored_nothing_leaves_the_id_free(db, client: TestClient, path: str) -> None:
    RunWorld(1, "").fill(db)
    before = everything(db)
    with recorded_writes(fail_commit=True), suppress(ForcedWriteError):
        _post(client, path, client_event_id=str(ID))
    assert everything(db) == before

    assert _post(client, path, client_event_id=str(ID)).status_code == 201
    assert _stored(db) == 1


@QUICK
@PATHS
def test_without_an_id_everything_is_as_before(db, client: TestClient, path: str, quick: bool) -> None:
    RunWorld(1, "").fill(db)

    answers = [_post(client, path, quick=quick) for _ in range(2)]

    assert [each.status_code for each in answers] == [201, 201]
    rows = list(db.collection(RECORDS[path]).all())
    assert len(rows) == 2
    assert not [name for row in rows for name in row if name.startswith("client_event") and row[name] is not None]


@PATHS
def test_two_ids_on_one_day_are_two_waterings(db, client: TestClient, path: str) -> None:
    RunWorld(1, "").fill(db)
    for _ in range(2):
        assert _post(client, path, client_event_id=str(uuid4())).status_code == 201
    assert _stored(db) == 2


#: Each part of a request, with a value other than the first request's.
OTHER_CONTENT: dict[str, dict[str, Any]] = {
    "another run": {"run_key": "run2"},
    "another date": {"task_key": "2026-12-01"},
    "another channel": {"channel_id": "drip"},
    "another amount": {"volume_liters": 3.0},
    "no amount": {"volume_liters": None},
    "another EC": {"measured_ec": 1.9},
    "another pH": {"measured_ph": 6.6},
    "other fertilizers": {"overrides": {"fertilizers": [{"fertilizer_key": "f2", "ml_per_liter": 1.0}]}},
}
CONTENT = {"volume_liters": 2.0, "measured_ec": 1.5, "measured_ph": 6.0}


@pytest.mark.parametrize("what", OTHER_CONTENT)
@PATHS
def test_the_same_id_with_other_content_is_refused(db, client: TestClient, path: str, what: str) -> None:
    RunWorld(1, "").fill(db)
    assert _post(client, path, client_event_id=str(ID), **CONTENT).status_code == 201
    before = everything(db)

    refused = _post(client, path, client_event_id=str(ID), **CONTENT | OTHER_CONTENT[what])

    assert _code(refused) == (409, "client_event.payload_mismatch")
    assert everything(db) == before


@pytest.mark.parametrize(
    ("first", "again", "status"),
    [
        ({"note": 1, "dose": {"ml": 2}}, {"dose": {"ml": 2.0}, "note": 1.0}, 201),
        ({"note": "a", "dose": None}, {"note": "a"}, 201),
        ({}, None, 201),
        ({"note": 10**400}, {"note": 10**400}, 201),
        ({"note": "a"}, {"note": "b"}, 409),
        ({"note": True}, {"note": 1}, 409),
        ({"rows": [None, 1]}, {"rows": [1]}, 409),
    ],
)
def test_untyped_overrides_are_compared_by_value(
    db, client: TestClient, first: dict[str, Any], again: dict[str, Any] | None, status: int
) -> None:
    RunWorld(1, "").fill(db)
    assert _post(client, "events", client_event_id=str(ID), overrides=first).status_code == 201

    assert _post(client, "events", client_event_id=str(ID), overrides=again).status_code == status
    assert _stored(db) == 1


@pytest.mark.parametrize("what", [{"task_key": "2026-12-01"}, {"run_key": "run2"}, {"channel_id": "drip"}], ids=str)
@PATHS
def test_the_same_id_for_another_quick_confirmation_is_refused(
    db, client: TestClient, path: str, what: dict[str, str]
) -> None:
    RunWorld(1, "").fill(db)
    assert _post(client, path, quick=True, client_event_id=str(ID)).status_code == 201

    refused = _post(client, path, quick=True, client_event_id=str(ID), **what)

    assert _code(refused) == (409, "client_event.payload_mismatch")
    assert _stored(db) == 1


@pytest.mark.parametrize(("first", "second"), [("events", "logs"), ("logs", "events")])
def test_the_same_id_on_the_other_path_is_refused(db, client: TestClient, first: str, second: str) -> None:
    RunWorld(1, "").fill(db)
    assert _post(client, first, client_event_id=str(ID)).status_code == 201

    assert _code(_post(client, second, client_event_id=str(ID))) == (409, "client_event.payload_mismatch")
    assert _stored(db) == 1


@PATHS
def test_another_member_cannot_read_the_answer(db, client: TestClient, caller: dict[str, str], path: str) -> None:
    RunWorld(1, "").fill(db)
    _post(client, path, client_event_id=str(ID))
    caller["user"] = "somebody"

    refused = _post(client, path, client_event_id=str(ID))

    assert _code(refused) == (409, "client_event.payload_mismatch")
    assert _stored(db) == 1


@PATHS
def test_an_id_of_another_garden_neither_collides_nor_shows(db, client: TestClient, path: str) -> None:
    RunWorld(1, "").fill(db)
    for name in RECORDS.values():
        insert(db, name, tenant_key=OTHER, client_event_id=str(ID), client_event_digest="x", volume_liters=1.0)
    insert(db, col.CLIENT_EVENT_TOMBSTONES, tenant_key=OTHER, client_event_id=str(ID), kind="run_watering")

    assert _post(client, path, client_event_id=str(ID)).status_code == 201

    assert db.collection(RECORDS[path]).count() == 2


@pytest.mark.parametrize("read_first", [True, False], ids=["both read before either stores", "as they come"])
@pytest.mark.parametrize(
    ("first", "second"), [("events", "events"), ("logs", "logs"), ("events", "logs"), ("logs", "events")]
)
def test_two_at_the_same_time_are_stored_once(
    db, client: TestClient, first: str, second: str, read_first: bool
) -> None:
    RunWorld(2, "").fill(db)
    both = Barrier(2, timeout=20)
    repository = planting_run_repository.ArangoPlantingRunRepository
    plants_of_the_run = repository.get_run_plants

    def read(self: Any, *args: Any, **kwargs: Any) -> Any:
        rows = plants_of_the_run(self, *args, **kwargs)
        if read_first:
            with suppress(Exception):  # read several times per confirmation
                both.wait(timeout=1)
        return rows

    with patch.object(repository, "get_run_plants", read), ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(lambda path: _post(client, path, client_event_id=str(ID)), (first, second)))

    assert _stored(db) == 1
    assert db.collection(col.CARE_CONFIRMATIONS).count() == 2
    assert db.collection(col.CLIENT_EVENT_TOMBSTONES).count() == 0
    codes = sorted(answer.status_code for answer in answers)
    if first == second:
        # The other one reads what was stored; a conflict that can be repeated is allowed.
        assert codes in ([201, 201], [201, 409])
        assert all(_code(each) == (409, "WRITE_CONFLICT") for each in answers if each.status_code == 409)
        keys = {each.json()[KEY_OF[first]] for each in answers if each.status_code == 201}
        assert len(keys) == 1
    else:
        assert codes == [201, 409]


@PATHS
def test_a_repeat_that_began_before_the_first_was_stored_finds_it(db, client: TestClient, path: str) -> None:
    """It has found nothing, then the first one commits; the transaction looks again."""
    RunWorld(1, "").fill(db)
    service = deps.get_client_watering_repo()
    find, first = type(service).find, []

    def found_nothing_yet(self: Any, *args: Any, **kwargs: Any) -> Any:
        answer = find(self, *args, **kwargs)
        if not first:
            first.append(None)
            first[0] = _post(client, path, client_event_id=str(ID))
        return answer

    with patch.object(type(service), "find", found_nothing_yet):
        second = _post(client, path, client_event_id=str(ID))

    assert (second.status_code, second.json()) == (201, first[0].json())
    assert _stored(db) == 1


@QUICK
def test_a_deleted_watering_is_not_brought_back(db, client: TestClient, quick: bool) -> None:
    RunWorld(1, "").fill(db)
    key = _post(client, "logs", quick=quick, client_event_id=str(ID)).json()["watering_log_key"]
    assert client.delete(f"/api/v1/t/a/watering-logs/{key}").status_code == 204

    for path in RECORDS:
        refused = _post(client, path, quick=quick, client_event_id=str(ID))
        assert _code(refused) == (404, "client_event.deleted")
    assert _stored(db) == 0


def test_a_watering_whose_id_cannot_be_remembered_is_not_deleted(db, client: TestClient) -> None:
    RunWorld(1, "").fill(db)
    key = _post(client, "logs", client_event_id=str(ID)).json()["watering_log_key"]

    with recorded_writes(fail_at=0), suppress(ForcedWriteError):
        assert client.delete(f"/api/v1/t/a/watering-logs/{key}").status_code >= 500

    assert db.collection(col.WATERING_LOGS).has(key)


def test_a_corrected_watering_keeps_its_correction(db, client: TestClient) -> None:
    RunWorld(1, "").fill(db)
    first = _post(client, "logs", client_event_id=str(ID), volume_liters=2.0)
    key = first.json()["watering_log_key"]
    assert client.put(f"/api/v1/t/a/watering-logs/{key}", json={"volume_liters": 5.0}).status_code == 200

    again = _post(client, "logs", client_event_id=str(ID), volume_liters=2.0)

    assert (again.status_code, again.json()) == (201, first.json())
    (row,) = db.collection(col.WATERING_LOGS).all()
    assert row["volume_liters"] == 5.0


@QUICK
@PATHS
def test_an_id_that_is_no_uuid_is_refused(db, client: TestClient, path: str, quick: bool) -> None:
    assert _post(client, path, quick=quick, client_event_id="again").status_code == 422


@PATHS
def test_the_id_is_not_part_of_what_a_watering_shows(db, client: TestClient, path: str) -> None:
    RunWorld(1, "").fill(db)
    key = _post(client, path, client_event_id=str(ID)).json()[KEY_OF[path]]

    shown = client.get(f"/api/v1/t/a/watering-{path}/{key}")

    assert shown.status_code == 200
    assert "client_event" not in shown.text


def test_the_index_decides_even_without_the_claim(db) -> None:
    for name in RECORDS.values():
        indexes = [
            each for each in db.collection(name).indexes() if each["fields"] == ["tenant_key", "client_event_id"]
        ]
        assert [(each["unique"], each["sparse"]) for each in indexes] == [(True, True)]
