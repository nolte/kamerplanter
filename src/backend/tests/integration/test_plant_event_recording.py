"""REQ-055 PS-EVT-015, F-25 — the recorder beside real writes: after the commit, never in the way of the action."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from arango import ArangoClient
from arango.aql import AQL

from app.common import dependencies
from app.common.source_changes import source_change_batch, source_changes_suspended
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango import plant_event_repository
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
from app.data_access.arango.tenant_export_store import ArangoTenantDataStore
from app.data_access.arango.transactions import stream_transaction
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.engines.plant_event_engine import PlantEventEngine
from app.domain.models.watering_log import WateringLog
from app.domain.services import plant_event_recorder
from app.observability.metrics import REGISTRY
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the provider of the API process and the Celery worker is what is measured"),
]

DATABASE = run_database_name("plant_event_recording")
A = "ten_a"
AT = datetime(2026, 5, 4, 9, 30, tzinfo=UTC)
FAILURES = "kp_social_recorder_failures_total"


@pytest.fixture
def db(monkeypatch):
    """The handle as the application opens it: ``get_db()``, with the recorder bound by ``get_connection()``."""
    system = ArangoClient(hosts=ARANGO_URL).db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    system.create_database(DATABASE)
    monkeypatch.setattr(settings, "arangodb_database", DATABASE)
    monkeypatch.setattr(settings, "arangodb_username", ARANGO_USERNAME)
    monkeypatch.setattr(settings, "arangodb_password", ARANGO_PASSWORD)
    monkeypatch.setattr(dependencies, "_connection", None)
    database = dependencies.get_db()
    for name in (*col.DOCUMENT_COLLECTIONS, *col.EDGE_COLLECTIONS):
        database.create_collection(name, edge=name in col.EDGE_COLLECTIONS)
    database.collection(col.PLANT_EVENTS).add_persistent_index(fields=col.PLANT_EVENT_SOURCE_INDEX_FIELDS, unique=True)
    for key in ("p1", "p2"):
        with source_changes_suspended():
            database.collection(col.PLANT_INSTANCES).insert(
                {"_key": key, "tenant_key": A, "instance_id": key, "planted_on": "2020-01-01", "location_key": "bed"}
            )
    yield database
    system.delete_database(DATABASE)


def _log(**fields: Any) -> WateringLog:
    return WateringLog(**({"tenant_key": A, "logged_at": AT, "volume_liters": 1, "plant_keys": ["p1"]} | fields))


def _event_count(db) -> int:
    return db.collection(col.PLANT_EVENTS).count()


def _fail(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("the index is down")


class TestAFailingRecorder:
    @pytest.fixture(autouse=True)
    def _down(self, monkeypatch) -> None:
        monkeypatch.setattr(ArangoPlantEventRepository, "apply", _fail)

    def test_leaves_the_action_stored_and_is_counted(self, db) -> None:
        before = REGISTRY.get_sample_value(FAILURES) or 0
        stored = ArangoWateringLogRepository(db).create(_log())
        assert db.collection(col.WATERING_LOGS).has(stored.key)
        assert _event_count(db) == 0
        assert REGISTRY.get_sample_value(FAILURES) == before + 1

    def test_does_not_reach_out_of_a_batch_or_a_transaction(self, db) -> None:
        with (
            source_change_batch(),
            stream_transaction(db, write=[col.WATERING_LOGS]) as txn,
        ):
            txn.collection(col.WATERING_LOGS).insert({"_key": "w", "tenant_key": A, "plant_keys": ["p1"]})
        with stream_transaction(db, write=[col.WATERING_LOGS]) as txn:
            txn.collection(col.WATERING_LOGS).update({"_key": "w", "volume_liters": 2})
        assert db.collection(col.WATERING_LOGS).get("w")["volume_liters"] == 2


class TestOneBadSource:
    """A document the index cannot take costs its own event only, and is counted."""

    def _two(self, db, monkeypatch, target: str, name: str) -> float:
        before = REGISTRY.get_sample_value(FAILURES) or 0
        real = getattr(target, name)

        def refuse(*args: Any, **kwargs: Any):
            if "bad" in str((args, kwargs)):
                raise ValueError("unreadable")
            return real(*args, **kwargs)

        monkeypatch.setattr(target, name, staticmethod(refuse))
        logs = ArangoWateringLogRepository(db)
        with source_change_batch():
            logs.create(_log(plant_keys=["p1"], nutrient_plan_key="bad", fertilizers_used=[self.BAD]))
            logs.create(_log(plant_keys=["p2"]))
        return (REGISTRY.get_sample_value(FAILURES) or 0) - before

    BAD = {"fertilizer_key": "bad", "ml_per_liter": 1}

    @pytest.mark.parametrize(
        ("target", "name"),
        [(PlantEventEngine, "_read_watering_log"), (ArangoPlantEventRepository, "_event")],
        ids=["reading", "payload"],
    )
    def test_does_not_take_the_others_along(self, db, monkeypatch, target: Any, name: str) -> None:
        assert self._two(db, monkeypatch, target, name) == 1
        assert [e["plant_instance_key"] for e in db.collection(col.PLANT_EVENTS).all()] == ["p2"]


class TestTheTimeOfARecording:
    def test_a_statement_the_server_ends_pauses_the_recording(self, db, monkeypatch) -> None:
        """Measured on the driver's own error: the server kills the statement, no second one is tried."""
        monkeypatch.setattr(plant_event_repository, "MAX_STATEMENT_SECONDS", 0.2)
        monkeypatch.setattr(plant_event_repository, "_RESOLVE", "FOR d IN @drafts RETURN SLEEP(3)")
        before = REGISTRY.get_sample_value(FAILURES) or 0
        logs = ArangoWateringLogRepository(db)
        logs.create(_log())
        monkeypatch.undo()
        logs.create(_log())
        assert _event_count(db) == 0, "the second write falls into the pause"
        assert REGISTRY.get_sample_value(FAILURES) == before + 2

    def test_is_limited_as_a_whole(self, db, monkeypatch) -> None:
        """Statements that each stay under their own limit still end at the limit of the recording."""
        clock = [100.0]
        limits: list[float] = []
        execute = AQL.execute

        def slow(self, query, *args: Any, **kwargs: Any):
            if "max_runtime" in kwargs:
                limits.append(kwargs["max_runtime"])
                clock[0] += 1.5
            return execute(self, query, *args, **kwargs)

        for module in (plant_event_recorder, plant_event_repository):
            monkeypatch.setattr(module, "monotonic", lambda: clock[0])
        monkeypatch.setattr(AQL, "execute", slow)
        before = REGISTRY.get_sample_value(FAILURES) or 0
        logs = ArangoWateringLogRepository(db)
        log = logs.create(_log())
        limits.clear()
        logs.update_fields(log.key, {"volume_liters": 2, "plant_keys": ["p1", "p2"]})
        assert sum(limits) >= 3
        assert limits[-1] < plant_event_repository.MAX_STATEMENT_SECONDS
        assert len(limits) == 2, "1.5 s each: the third would start after the limit"
        assert REGISTRY.get_sample_value(FAILURES) == before + 1
        assert db.collection(col.WATERING_LOGS).get(log.key)["volume_liters"] == 2


class TestRolledBack:
    ROW = {"tenant_key": A, "logged_at": AT.isoformat(), "volume_liters": 1}

    def test_a_batch_reports_what_was_committed_and_nothing_that_was_rolled_back(self, db) -> None:
        with pytest.raises(ValueError), source_change_batch():
            ArangoWateringLogRepository(db).create(_log(plant_keys=["p1"]))
            with stream_transaction(db, write=[col.WATERING_LOGS]) as txn:
                txn.collection(col.WATERING_LOGS).insert({**self.ROW, "plant_keys": ["p2"]})
                raise ValueError("a later step of the action")
        assert db.collection(col.WATERING_LOGS).count() == 1
        assert [e["plant_instance_key"] for e in db.collection(col.PLANT_EVENTS).all()] == ["p1"]

    def test_nothing_is_recorded_before_the_commit(self, db) -> None:
        with stream_transaction(db, write=[col.WATERING_LOGS]) as txn:
            txn.collection(col.WATERING_LOGS).insert({**self.ROW, "plant_keys": ["p1"]})
            assert _event_count(db) == 0
        assert _event_count(db) == 1


@pytest.fixture
def unbound():
    """The same database through a handle nobody listens to: the driver's answer as it was before F-25."""
    return ArangoClient(hosts=ARANGO_URL).db(DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)


class TestAnswers:
    """What a repository gets back does not depend on whether somebody listens."""

    @pytest.mark.parametrize("asked", [{}, {"return_new": True}, {"return_old": True}])
    @pytest.mark.parametrize("method", ["update", "replace", "update_many"])
    def test_of_a_transaction(self, db, unbound, method: str, asked: dict[str, bool]) -> None:
        answers = []
        for handle in (db, unbound):
            with stream_transaction(handle, write=[col.WATERING_LOGS]) as txn:
                logs = txn.collection(col.WATERING_LOGS)
                logs.insert({"_key": "w", "tenant_key": A}, overwrite=True)
                row = {"_key": "w", "tenant_key": A, "volume_liters": 2}
                answer = getattr(logs, method)([row] if method.endswith("many") else row, **asked)
            answers.append(_without_revisions(answer))
        assert answers[0] == answers[1]

    @pytest.mark.parametrize("collection", [col.WATERING_LOGS, col.TASKS])
    def test_of_a_repository(self, db, unbound, collection: str) -> None:
        answers = []
        for handle in (db, unbound):
            repository = BaseArangoRepository(handle, collection, dict)
            handle.collection(collection).insert({"_key": "w", "tenant_key": A}, overwrite=True)
            changed = repository._update_doc_fields("w", {"volume_liters": 2})
            answers.append((_without_revisions(changed), repository._delete_doc("w")))
        assert answers[0] == answers[1]


def _without_revisions(answer: Any) -> Any:
    if isinstance(answer, list):
        return [_without_revisions(item) for item in answer]
    if isinstance(answer, dict):
        return {k: _without_revisions(v) for k, v in answer.items() if k not in ("_rev", "_old_rev", "updated_at")}
    return answer


class TestBackgroundWrites:
    def test_a_celery_task_is_recorded_like_a_request(self, db) -> None:
        """The worker opens its handle through the same provider (``test_database_connections_come_from_the_provider``).

        The task that anonymises old bed log lines edits a source: the name leaves the event with it.
        """
        from app.tasks.retention_tasks import anonymize_expired_care_events

        long_ago = datetime.now(UTC) - timedelta(days=365 * 12)
        with stream_transaction(db, write=[col.CARE_EVENTS]) as txn:
            txn.collection(col.CARE_EVENTS).insert(
                {
                    "_key": "c",
                    "tenant_key": A,
                    "site_key": "s",
                    "location_key": "bed",
                    "category": "pruning",
                    "summary": "x",
                    "plant_keys": ["p1"],
                    "performed_at": long_ago.isoformat(),
                    "performed_by_label": "Frau Kim",
                }
            )
        (event,) = db.collection(col.PLANT_EVENTS).all()
        assert event["actor"]["label"] == "Frau Kim"

        assert anonymize_expired_care_events.apply().get()

        assert "Kim" not in str(db.collection(col.CARE_EVENTS).get("c")), "positive control: the task reached the line"
        (event,) = db.collection(col.PLANT_EVENTS).all()
        assert "Kim" not in str(event)

    def test_a_tenant_import_records_nothing(self, db) -> None:
        """Excluded: the archive leaves the derived index out, and what happened then did not happen today."""
        row = _log().model_dump(by_alias=True, mode="json", exclude_none=True) | {"_key": "imported"}
        assert ArangoTenantDataStore(db).insert_documents(col.WATERING_LOGS, [row]) == ["imported"]
        assert _event_count(db) == 0
