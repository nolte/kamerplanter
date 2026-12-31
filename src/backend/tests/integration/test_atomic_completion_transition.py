"""F-9 acceptance-2/-4/-5/-6/-7 - done, skipped or confirmed: all of it is stored, or nothing.

One table: every way to complete, skip or confirm x every single write that way makes. The writes are recorded at the
driver (``tests/support/write_arms.py``), so an arm added later is tested without being named here. Real services over
a real ArangoDB, wired by :mod:`app.common.dependencies`.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from threading import Timer
from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest
from arango import ArangoClient
from celery.app.task import Task as CeleryTask
from pydantic import ValidationError as PydanticValidationError

from app.api.v1.notifications.tenant_router import mark_acted
from app.common import dependencies as deps
from app.common.datetimes import today_utc
from app.common.enums import ReminderType, TenantRole
from app.common.exceptions import (
    KamerplanterError,
    NotFoundError,
    StoredDocumentInvalidError,
    TransactionTimeBudgetExceededError,
    WriteConflictError,
)
from app.common.plant_ownership import require_owned_plant
from app.common.source_changes import SOURCE_COLLECTIONS, _listeners, bind_source_listener
from app.data_access.arango import collections as col
from app.data_access.arango import task_completion_repository
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.engines.notification_engine import NotificationEngine
from app.domain.models.task import Task
from app.domain.models.task_completion import CompletionActor, TaskCompletionDetails
from app.domain.models.tenant_context import TenantContext
from app.domain.models.watering_log import WateringLog
from app.domain.services import answer_time
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.species_visibility import readable_cultivar
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.write_arms import ForcedWriteError, recorded_writes

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("whether a failing write leaves something behind is the server's answer"),
]

TEST_DATABASE = run_database_name("atomic_completion")
T, USER = "ten_a", "u1"
ACTOR = CompletionActor(user_key=USER, role=TenantRole.LEAD)
CLIENT_ID = UUID("1b2c3d4e-5f60-4718-8a9b-0c1d2e3f4a5b")

#: What is written once the transition is committed: the learned interval (operator decision 2026-12-25).
AFTER_THE_COMMIT = {col.CARE_PROFILES}


def _day(days: int) -> str:
    return f"{(today_utc() + timedelta(days=days)).isoformat()}T00:00:00+00:00"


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


def _insert(db, collection: str, **document: Any) -> None:
    db.collection(collection).insert(document)


def _notification(db, key: str, kind: str, source: str, task_key: str, **fields: Any) -> None:
    _insert(
        db,
        col.NOTIFICATIONS,
        _key=key,
        tenant_key=T,
        user_key=USER,
        notification_type=kind,
        title=key,
        body="",
        urgency="normal",
        status="delivered",
        group_key=f"{kind}:{source}",
        data={"task_key": task_key, "due_date": _day(0)},
        created_at=_day(-1),
        **fields,
    )


def _garden(db) -> None:
    filled = "FOR c IN COLLECTIONS() FILTER LEFT(c.name, 1) != '_' AND COLLECTION_COUNT(c.name) > 0 RETURN c.name"
    for name in list(db.aql.execute(filled)):
        db.collection(name).truncate()
    _insert(db, col.TENANTS, _key=T, name="A", slug="a", tenant_type="personal", owner_user_key=USER, status="active")
    _insert(db, col.USERS, _key=USER, email="u1@example.com", display_name="U")
    _insert(db, col.MEMBERSHIPS, _key="m1", user_key=USER, tenant_key=T, role="lead", admin_scopes=[], is_active=True)
    _insert(db, col.SITES, _key="S1", tenant_key=T, name="Site")
    _insert(db, col.LOCATIONS, _key="L1", site_key="S1", name="Bed", area_m2=2.0)
    _insert(db, col.SLOTS, _key="s1", location_key="L1", slot_id="BED_A1")
    for plant in ("p1", "p2"):
        _insert(
            db,
            col.PLANT_INSTANCES,
            _key=plant,
            tenant_key=T,
            instance_id=plant.upper(),
            species_key="sp1",
            site_key="S1",
            location_key="L1",
            planted_on="2026-01-01",
        )
        _insert(
            db,
            col.CARE_PROFILES,
            _key=f"cp_{plant}",
            plant_key=plant,
            watering_interval_days=7,
            watering_interval_source="template",
            winter_watering_multiplier=1.0,
            auto_create_watering_task=True,
            adaptive_learning_enabled=True,
            created_at=_day(-60),
        )
        _insert(db, col.HAS_CARE_PROFILE, _from=f"{col.PLANT_INSTANCES}/{plant}", _to=f"{col.CARE_PROFILES}/cp_{plant}")
        for number, days in enumerate((-15, -10, -5)):
            _insert(
                db,
                col.CARE_CONFIRMATIONS,
                _key=f"c_{plant}_{number}",
                plant_key=plant,
                care_profile_key=f"cp_{plant}",
                reminder_type="watering",
                action="confirmed",
                confirmed_at=_day(days),
                interval_at_time=7,
                interval_base_days=7,
            )
        _care_task(db, f"water_{plant}", plant, "watering")
        _notification(db, f"n_water_{plant}", "care.watering", plant, f"water_{plant}", escalation_level=1)
    _care_task(db, "feed_p1", "p1", "fertilizing", recurrence_rule="FREQ=DAILY;INTERVAL=14")
    _notification(db, "n_feed", "care.fertilizing", "p1", "feed_p1")
    _insert(
        db,
        col.TASKS,
        _key="series",
        tenant_key=T,
        name="Bed care",
        category="watering",
        entity_type="location",
        entity_key="L1",
        status="pending",
        due_date=_day(0),
        recurrence_rule="FREQ=DAILY;INTERVAL=3",
        assigned_to_user_key=USER,
        acting_user_key=USER,
    )
    _notification(db, "n_series", "task.due", "series", "series")
    _notification(db, "n_series_assigned", "task.assigned", "series", "series")


def _care_task(db, key: str, plant: str, reminder_type: str, **fields: Any) -> None:
    _insert(
        db,
        col.TASKS,
        _key=key,
        tenant_key=T,
        name=f"{plant} — {reminder_type}",
        category="care_reminder",
        reminder_type=reminder_type,
        entity_type="plant_instance",
        entity_key=plant,
        source="care_automation",
        status="pending",
        due_date=_day(0),
        **fields,
    )


@pytest.fixture
def db(database, monkeypatch: pytest.MonkeyPatch):
    _garden(database)
    monkeypatch.setattr(deps, "get_db", lambda: database)
    return database


def _complete(key: str, client_id: UUID | None = None) -> Any:
    return deps.get_task_service().complete_task_once(key, tenant_key=T, client_event_id=client_id, actor=ACTOR)


def _confirm(reminder_type: ReminderType) -> Any:
    return deps.get_care_reminder_service().confirm_reminder(
        "p1", reminder_type, volume_liters=2.0, tenant_key=T, user_key=USER
    )


def _log(*plants: str, days: int = 0, **fields: Any) -> Any:
    return deps.get_watering_log_service().create_log(
        WateringLog(
            logged_at=datetime.now(UTC) + timedelta(days=days),
            volume_liters=1.0,
            plant_keys=list(plants),
            slot_keys=["s1"],
            performed_by_user_key=USER,
            **fields,
        ),
        tenant_key=T,
    )


def _batch(*keys: str, action: str) -> Any:
    return deps.get_task_service().batch_status_change(list(keys), action, tenant_key=T, actor=ACTOR)


#: Every way to say "done", "skipped" or "confirmed", with what it must have written at least.
PATHS: dict[str, tuple[Callable[[], Any], set[str]]] = {
    "complete a series": (lambda: _complete("series"), {col.TASKS, col.CARE_EVENTS, col.HAS_TASK, col.NOTIFICATIONS}),
    "complete a watering reminder": (
        lambda: _complete("water_p1"),
        {col.TASKS, col.CARE_CONFIRMATIONS, col.CARE_EVENTS, col.WATERING_LOGS, col.NOTIFICATIONS},
    ),
    "complete a reminder that is a series": (
        lambda: _complete("feed_p1", CLIENT_ID),
        {col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.NOTIFICATIONS},
    ),
    "skip a reminder": (
        lambda: deps.get_task_service().skip_task("water_p1", tenant_key=T),
        {col.TASKS, col.CARE_CONFIRMATIONS, col.CONFIRMS_CARE, col.NOTIFICATIONS},
    ),
    "skip a series": (
        lambda: deps.get_task_service().skip_task("series", tenant_key=T, reason="rain"),
        {col.TASKS, col.NOTIFICATIONS},
    ),
    "confirm a watering": (
        lambda: _confirm(ReminderType.WATERING),
        {col.TASKS, col.HAS_TASK, col.CARE_CONFIRMATIONS, col.CARE_EVENTS, col.WATERING_LOGS, col.NOTIFICATIONS},
    ),
    "confirm a reminder that is a series": (
        lambda: _confirm(ReminderType.FERTILIZING),
        {col.TASKS, col.HAS_TASK, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.NOTIFICATIONS},
    ),
    "log a watering of two plants": (
        lambda: _log("p1", "p2"),
        {col.TASKS, col.HAS_TASK, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.LOG_PLANT, col.NOTIFICATIONS},
    ),
    "complete a batch": (
        lambda: _batch("series", "water_p1", "water_p2", action="complete"),
        {col.TASKS, col.HAS_TASK, col.CARE_CONFIRMATIONS, col.CARE_EVENTS, col.WATERING_LOGS, col.NOTIFICATIONS},
    ),
}


def _stored(db, collections: set[str]) -> dict[str, list[dict[str, Any]]]:
    return {name: sorted(db.collection(name).all(), key=lambda doc: doc["_key"]) for name in collections}


@pytest.mark.parametrize("path", PATHS)
def test_no_single_failing_write_leaves_anything_behind(db, path: str) -> None:
    run, expected = PATHS[path]
    with recorded_writes() as unhindered:
        run()
    collections = {write.collection for write in unhindered.writes}
    assert expected <= collections, "the path does not write what it is here for"
    arms = {
        index: write
        for index, write in enumerate(unhindered.writes)
        if not (write.after_commit and write.collection in AFTER_THE_COMMIT)
    }
    _garden(db)
    before = _stored(db, collections)

    left_behind = []
    for index, arm in arms.items():
        with recorded_writes(fail_at=index), suppress(Exception):  # judged by what is stored
            run()
        after = _stored(db, collections)
        if after != before:
            changed = sorted(name for name in collections if after[name] != before[name])
            left_behind.append((f"{arm.collection}.{arm.method}", changed))
            _garden(db)
            before = _stored(db, collections)
    assert left_behind == []

    with recorded_writes(fail_commit=True), pytest.raises(ForcedWriteError):
        run()
    assert _stored(db, collections) == before, "a write of the path is made beside its transaction"
    assert unhindered.commits == 1


#: A stored document that no longer satisfies its model x what may not be able to read it (#1061).
BROKEN: dict[str, tuple[str, str, dict[str, Any]]] = {
    "the watering note": (col.NOTIFICATIONS, "n_water_p1", {"status": "retired"}),
    "the feeding note": (col.NOTIFICATIONS, "n_feed", {"status": "retired"}),
    "the note of the series": (col.NOTIFICATIONS, "n_series", {"status": "retired"}),
    "an old confirmation": (col.CARE_CONFIRMATIONS, "c_p1_1", {"action": "retired"}),
    "a membership": (col.MEMBERSHIPS, "m1", {"role": "retired"}),
    "an account": (col.USERS, USER, {"email": 5}),
}


@pytest.mark.parametrize("broken", BROKEN)
@pytest.mark.parametrize("path", PATHS)
def test_a_broken_document_the_answer_can_do_without_does_not_refuse_it(db, path: str, broken: str) -> None:
    def answered() -> dict[str, int]:
        PATHS[path][0]()
        tasks = db.collection(col.TASKS).all()
        counts = {name: db.collection(name).count() for name in (col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS)}
        return {**counts, "closed": sum(task["status"] in ("completed", "skipped") for task in tasks)}

    # Due again today, so that the members are asked who is told.
    overdue = {"_key": "series", "due_date": _day(-3)}
    db.collection(col.TASKS).update(overdue)
    healthy = answered()
    _garden(db)
    db.collection(col.TASKS).update(overdue)
    collection, key, damage = BROKEN[broken]
    db.collection(collection).update({"_key": key, **damage})

    assert answered() == healthy


def test_members_that_cannot_be_read_do_not_refuse_a_series_that_is_due_again_today(db) -> None:
    """Only then is somebody told of the next task at once. Within the last hour of the day it is due tomorrow."""
    db.collection(col.MEMBERSHIPS).update({"_key": "m1", "role": "retired"})
    db.collection(col.TASKS).update({"_key": "series", "recurrence_rule": "FREQ=HOURLY", "assigned_to_user_key": None})

    _complete("series")

    (following,) = [t for t in db.collection(col.TASKS).all() if t.get("parent_recurring_task_key") == "series"]
    assert following["status"] == "pending"


#: What the care state cannot be computed without: nothing is stored, and the refusal says why.
NEEDED: dict[str, tuple[str, str, dict[str, Any]]] = {
    "care profile": (col.CARE_PROFILES, "cp_p1", {"watering_interval_days": "often"}),
    "plant": (col.PLANT_INSTANCES, "p1", {"planted_on": "long ago"}),
}


class TestABrokenDocumentTheAnswerNeeds:
    @pytest.mark.parametrize("needed", NEEDED)
    @pytest.mark.parametrize(
        "path", ["complete a watering reminder", "skip a reminder", "log a watering of two plants"]
    )
    def test_a_single_answer_is_refused_by_name_with_nothing_stored(self, db, path: str, needed: str) -> None:
        collection, key, damage = NEEDED[needed]
        db.collection(collection).update({"_key": key, **damage})
        before = _stored(db, {col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.NOTIFICATIONS})

        with pytest.raises(StoredDocumentInvalidError, match="p1") as refused:
            PATHS[path][0]()

        assert refused.value.details[0]["field"] in damage
        assert _stored(db, set(before)) == before

    @pytest.mark.parametrize("needed", NEEDED)
    def test_a_batch_names_the_task_and_completes_the_others(self, db, needed: str) -> None:
        collection, key, damage = NEEDED[needed]
        db.collection(collection).update({"_key": key, **damage})

        succeeded, failed = _batch("series", "water_p1", "water_p2", action="complete")

        assert succeeded == ["series", "water_p2"]
        assert [(each["key"], each["code"]) for each in failed] == [("water_p1", "STORED_DOCUMENT_INVALID")]
        assert db.collection(col.TASKS).get("water_p1")["status"] == "pending"

    def test_a_document_that_breaks_while_the_batch_is_stored_refuses_it_and_names_the_task(self, db) -> None:
        store = CareReminderService.write_care_answer

        def broken(self: CareReminderService, context: Any, answer: Any, **kwargs: Any) -> Any:
            if answer.confirmation.plant_key == "p2":
                Task.model_validate({"name": []})
            return store(self, context, answer, **kwargs)

        before = _stored(db, {col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.NOTIFICATIONS})
        with (
            patch.object(CareReminderService, "write_care_answer", broken),
            pytest.raises(StoredDocumentInvalidError, match="water_p2"),
        ):
            _batch("series", "water_p1", "water_p2", action="complete")
        assert _stored(db, set(before)) == before


# ── Every way to answer x every document it reads x whose document it is ──

CTX = TenantContext(tenant_key=T, tenant_slug="a", user_key=USER, role=TenantRole.LEAD)
OTHER = "ten_b"


def _card(occurrence: str | None = None) -> Any:
    """The care card: the gate of the route and what the route calls."""
    require_owned_plant("p1", CTX, deps.get_plant_instance_service())
    return deps.get_care_reminder_service().confirm_reminder(
        "p1", ReminderType.WATERING, tenant_key=T, user_key=USER, occurrence=occurrence
    )


def _tap(task_key: str | None = None, action: str = "confirm") -> Any:
    return mark_acted(
        "n_water_p1",
        action_id=action,
        task_key=task_key,
        ctx=CTX,
        service=deps.get_notification_service(),
        care_service=deps.get_care_reminder_service(),
    )


#: All of them answer the watering reminder of ``p1``, the last three that of ``p2`` as well.
ANSWERS: dict[str, Callable[[], Any]] = {
    "complete": lambda: _complete("water_p1"),
    "complete, offline client": lambda: _complete("water_p1", CLIENT_ID),
    "skip": lambda: deps.get_task_service().skip_task("water_p1", tenant_key=T),
    "care card": _card,
    "care card naming the occurrence": lambda: _card("watering:c_p1_2"),
    "notification": _tap,
    "notification naming the task": lambda: _tap("water_p1"),
    "complete a batch": lambda: _batch("water_p2", "water_p1", action="complete"),
    "skip a batch": lambda: _batch("water_p2", "water_p1", action="skip"),
    "watering log": lambda: _log("p1", "p2"),
}

#: Document: where it is, what makes it unreadable, and what makes it another tenant's.
READ: dict[str, tuple[str, str, dict[str, Any], tuple[str, str, dict[str, Any]] | None]] = {
    "plant": (col.PLANT_INSTANCES, "p1", {"planted_on": "long ago"}, (col.PLANT_INSTANCES, "p1", {})),
    "profile": (col.CARE_PROFILES, "cp_p1", {"watering_interval_days": "often"}, (col.PLANT_INSTANCES, "p1", {})),
    "species": (col.SPECIES, "sp1", {"scientific_name": 5}, (col.SPECIES, "sp1", {})),
    "location": (col.LOCATIONS, "L1", {"area_m2": "wide"}, (col.SITES, "S1", {})),
    "site": (col.SITES, "S1", {"type": "retired"}, (col.SITES, "S1", {})),
    "slot": (col.SLOTS, "s1", {"slot_id": 5}, (col.SITES, "S1", {})),
    "task": (col.TASKS, "water_p1", {"priority": "retired"}, (col.TASKS, "water_p1", {})),
    "newest confirmation": (col.CARE_CONFIRMATIONS, "c_p1_2", {"action": "retired"}, (col.PLANT_INSTANCES, "p1", {})),
    "older confirmation": (col.CARE_CONFIRMATIONS, "c_p1_1", {"action": "retired"}, (col.PLANT_INSTANCES, "p1", {})),
    "notification": (col.NOTIFICATIONS, "n_water_p1", {"status": "retired"}, (col.NOTIFICATIONS, "n_water_p1", {})),
    "membership": (col.MEMBERSHIPS, "m1", {"role": "retired"}, (col.MEMBERSHIPS, "m1", {})),
    "account": (col.USERS, USER, {"email": 5}, None),  # an account belongs to no tenant
}
#: What an answer can do without. A notification only as long as it is not the one that is tapped.
PASSED_OVER = {"newest confirmation", "older confirmation", "notification", "membership", "account"}
ANSWER_STATE = {
    col.TASKS,
    col.CARE_CONFIRMATIONS,
    col.CARE_EVENTS,
    col.WATERING_LOGS,
    col.NOTIFICATIONS,
    col.CARE_PROFILES,
}


def _answerable_garden(db) -> None:
    _garden(db)
    _insert(db, col.SPECIES, _key="sp1", tenant_key="", scientific_name="Ocimum basilicum", common_names=["Basil"])
    for plant in ("p1", "p2"):
        data = {"task_key": f"water_{plant}", "due_date": _day(0), "plant_key": plant, "reminder_type": "watering"}
        db.collection(col.NOTIFICATIONS).update({"_key": f"n_water_{plant}", "data": data})
        db.collection(col.PLANT_INSTANCES).update({"_key": plant, "slot_key": "s1"})


def _outline(db, *, without: str = "") -> dict[str, Any]:
    """What an answer stored, without keys and times: comparable between two runs."""
    tasks = db.collection(col.TASKS).all()
    confirmations = db.collection(col.CARE_CONFIRMATIONS).all()
    # The garden's own: beside a note that cannot be read, the next reminder gets a new one.
    notes = [n for n in db.collection(col.NOTIFICATIONS).all() if n["_key"].startswith("n_") and n["_key"] != without]
    return {
        "tasks": sorted((t["entity_key"], str(t.get("reminder_type")), t["status"]) for t in tasks),
        "confirmations": sorted((c["plant_key"], c["_key"].startswith("c_")) for c in confirmations),
        "logs": sorted(tuple(log["plant_keys"]) for log in db.collection(col.WATERING_LOGS).all()),
        "events": db.collection(col.CARE_EVENTS).count(),
        "notes": sorted((n["_key"], bool(n.get("read_at")), bool(n.get("acted_at"))) for n in notes),
    }


def _answer(answer: str) -> Any:
    """What the caller is told: ``None`` when it was stored, the typed refusal, or what a batch says of its tasks."""
    try:
        said = ANSWERS[answer]()
    except KamerplanterError as refused:  # anything else is a 500 and fails the test
        return refused.status_code, refused.error_code, refused.message, refused.details
    if not answer.endswith("a batch"):
        return None
    return said if said[1] else None


class TestEveryAnswerOverEveryBrokenDocument:
    @pytest.mark.parametrize("document", READ)
    @pytest.mark.parametrize("answer", ANSWERS)
    def test_the_tenants_own_is_passed_over_or_named_and_repairing_it_is_enough(
        self, db, answer: str, document: str
    ) -> None:
        _answerable_garden(db)
        assert _answer(answer) is None, "control: it can be answered"
        healthy = _outline(db)
        _answerable_garden(db)
        collection, key, damage, _ = READ[document]
        intact = db.collection(collection).get(key)
        db.collection(collection).update({"_key": key, **damage})
        before = _stored(db, ANSWER_STATE)

        said = _answer(answer)

        if document in PASSED_OVER and not (document == "notification" and answer.startswith("notification")):
            assert said is None
        if said is None:
            without = key if document == "notification" else ""
            assert _outline(db, without=without) == {
                **healthy,
                "notes": [note for note in healthy["notes"] if note[0] != without],
            }
            return
        if answer.endswith("a batch"):
            succeeded, failed = said
            both_need = {"species", "location", "site", "slot"}
            refused = {"water_p1", "water_p2"} if document in both_need else {"water_p1"}
            assert {each["key"]: each["code"] for each in failed} == dict.fromkeys(refused, "STORED_DOCUMENT_INVALID")
            assert succeeded == sorted({"water_p1", "water_p2"} - refused)
            assert db.collection(col.TASKS).get("water_p1")["status"] == "pending"
            assert [c for c in db.collection(col.CARE_CONFIRMATIONS).find({"plant_key": "p1"})] == [
                c for c in before[col.CARE_CONFIRMATIONS] if c["plant_key"] == "p1"
            ]
            assert _plant_row(db) == next(n for n in before[col.NOTIFICATIONS] if n["_key"] == "n_water_p1")
        else:
            assert said[:2] == (409, "STORED_DOCUMENT_INVALID")
            assert {detail["field"] for detail in said[3]} == set(damage)
            assert _stored(db, ANSWER_STATE) == before

        db.collection(collection).replace(intact, check_rev=False)
        _answer(answer)
        assert _outline(db) == healthy

    @pytest.mark.parametrize("document", [name for name, read in READ.items() if read[3] is not None])
    @pytest.mark.parametrize("answer", ANSWERS)
    def test_another_tenants_is_answered_like_an_unknown_key(self, db, answer: str, document: str) -> None:
        collection, key, damage, anchor = READ[document]
        assert anchor is not None

        def answered(change: Callable[[], Any]) -> tuple[Any, Mapping[str, Any]]:
            _answerable_garden(db)
            db.collection(anchor[0]).update({"_key": anchor[1], "tenant_key": OTHER, **anchor[2]})
            change()
            said = _answer(answer)
            return said, _outline(db, without=key)

        unknown = answered(lambda: db.collection(collection).delete(key))
        readable = answered(lambda: None)
        broken = answered(lambda: db.collection(collection).update({"_key": key, **damage}))

        # The outline of a deleted task or confirmation lacks that document itself.
        assert broken == readable
        assert broken[0] == unknown[0]


def test_a_broken_task_beside_it_does_not_answer_a_stored_completion_with_an_error(db) -> None:
    db.collection(col.TASKS).update({"_key": "water_p1", "due_date": _day(-2)})
    db.collection(col.TASKS).update({"_key": "feed_p1", "priority": "retired"})

    assert _complete("water_p1").task.status == "completed"


def test_an_entry_without_a_zone_is_read_as_utc(db) -> None:
    entered = datetime.now(UTC).replace(tzinfo=None, microsecond=0) - timedelta(days=8)

    deps.get_watering_log_service().create_log(
        WateringLog(logged_at=entered, volume_liters=1.0, plant_keys=["p1"], slot_keys=["s1"]), tenant_key=T
    )

    assert datetime.fromisoformat(_confirmed_now(db)["confirmed_at"]) == entered.replace(tzinfo=UTC)


class TestTheReaderTapsANoteACompletionHolds:
    """A completion holds the rows it closes until it commits (#1061): a conflict, never a 500."""

    @pytest.fixture
    def held(self, db):
        other = db.begin_transaction(write=[col.NOTIFICATIONS])
        other.collection(col.NOTIFICATIONS).update({"_key": "n_water_p1", "title": "held"})
        yield other
        with suppress(Exception):  # the test may have ended it
            other.abort_transaction()

    WRITES: dict[str, Callable[[ArangoNotificationRepository, Any], Any]] = {
        "mark_read": lambda repo, row: repo.mark_read(row.key, datetime.now(UTC)),
        "mark_acted": lambda repo, row: repo.mark_acted(row.key, datetime.now(UTC), "dismiss"),
        "claim": lambda repo, row: repo.claim_care_confirmation(row, "confirm", datetime.now(UTC)),
        "reset_escalation": lambda repo, row: repo.reset_escalation_level(row.key, tenant_key=T, level=0),
        "claim_escalation": lambda repo, row: repo.claim_escalation_level(
            row.key, tenant_key=T, escalation_level=2, due_date=_day(0)
        ),
    }

    @pytest.mark.parametrize("write", WRITES)
    def test_every_write_says_conflict(self, db, write: str) -> None:
        repo = ArangoNotificationRepository(db)
        row = repo.get("n_water_p1")
        other = db.begin_transaction(write=[col.NOTIFICATIONS])
        try:
            other.collection(col.NOTIFICATIONS).update({"_key": "n_water_p1", "title": "held"})
            with pytest.raises(WriteConflictError):
                self.WRITES[write](repo, row)
        finally:
            other.abort_transaction()

    @pytest.mark.parametrize("tap", ["read", "dismiss"])
    def test_a_tap_waits_for_a_short_one(self, db, held, tap: str) -> None:
        service = deps.get_notification_service()
        release = Timer(0.2, held.commit_transaction)
        release.start()
        try:
            if tap == "read":
                row = service.mark_read("n_water_p1", T, user_key=USER)
            else:
                row = service.mark_acted("n_water_p1", T, "dismiss", user_key=USER)
        finally:
            release.join()

        assert row is not None
        assert row.title == "held"
        assert (row.read_at if tap == "read" else row.acted_at) is not None

    @pytest.mark.parametrize("tap", ["read", "dismiss", "confirm"])
    def test_a_tap_answers_within_a_few_seconds_and_leaves_nothing_behind(self, db, tap: str) -> None:
        _answerable_garden(db)
        held = db.begin_transaction(write=[col.NOTIFICATIONS])
        held.collection(col.NOTIFICATIONS).update({"_key": "n_water_p1", "title": "held"})
        try:
            before = _stored(db, ANSWER_STATE)
            started = time.monotonic()

            with pytest.raises(WriteConflictError):
                if tap == "read":
                    deps.get_notification_service().mark_read("n_water_p1", T, user_key=USER)
                elif tap == "dismiss":
                    _tap(None, action="dismiss")
                else:
                    _tap("water_p1")

            assert time.monotonic() - started < 4  # about 2 s: two attempts of the second the server waits for the row
        finally:
            held.abort_transaction()
        assert _stored(db, ANSWER_STATE) == before
        _tap("water_p1")
        assert db.collection(col.TASKS).get("water_p1")["status"] == "completed"


def test_an_oversized_log_is_refused_whole_and_told_to_split(db, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(task_completion_repository, "_time_budget", lambda *_: 1e-6)
    before = _stored(db, {col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS, col.NOTIFICATIONS})

    with pytest.raises(TransactionTimeBudgetExceededError, match="split the request"):
        _log("p1", "p2")

    assert _stored(db, set(before)) == before


#: What a watering log can name besides its plants: the document, its damage, and the document that has the tenant.
NAMED: dict[str, tuple[dict[str, str], str, str, dict[str, Any], tuple[str, str]]] = {
    "fill event": (
        {"tank_fill_event_key": "f1"},
        col.TANK_FILL_EVENTS,
        "f1",
        {"volume_liters": "much"},
        (col.TANKS, "tank1"),
    ),
    "tank": ({"tank_fill_event_key": "f1"}, col.TANKS, "tank1", {"volume_liters": "much"}, (col.TANKS, "tank1")),
    "plan": ({"nutrient_plan_key": "n1"}, col.NUTRIENT_PLANS, "n1", {"name": 5}, (col.NUTRIENT_PLANS, "n1")),
}


@pytest.mark.parametrize("named", NAMED)
def test_what_a_watering_log_names_is_the_tenants_or_unknown(db, named: str) -> None:
    fields, collection, key, damage, anchor = NAMED[named]
    db.collection(col.TANKS).insert(
        {"_key": "tank1", "tenant_key": T, "name": "Tank", "tank_type": "nutrient", "volume_liters": 50.0}
    )
    db.collection(col.TANK_FILL_EVENTS).insert(
        {"_key": "f1", "tank_key": "tank1", "fill_type": "full_change", "volume_liters": 40.0, "filled_at": _day(0)}
    )
    db.collection(col.NUTRIENT_PLANS).insert({"_key": "n1", "tenant_key": T, "name": "Plan"})
    _log("p1", **fields)  # control: all of it can be read
    db.collection(collection).update({"_key": key, **damage})

    with pytest.raises(StoredDocumentInvalidError):
        _log("p1", **fields)

    db.collection(anchor[0]).update({"_key": anchor[1], "tenant_key": OTHER})
    with pytest.raises(NotFoundError) as foreign:
        _log("p1", **fields)
    db.collection(collection).delete(key)
    with pytest.raises(NotFoundError) as unknown:
        _log("p1", **fields)
    assert (foreign.value.message, foreign.value.details) == (unknown.value.message, unknown.value.details)


def test_a_cultivar_nobody_can_read_is_an_error_for_its_tenant_alone(db) -> None:
    _insert(db, col.CULTIVARS, _key="cv1", tenant_key=T, species_key="sp1", name=5)
    species = deps.get_species_repo()

    with pytest.raises(PydanticValidationError):
        readable_cultivar(species, "cv1", T)
    assert readable_cultivar(species, "cv1", OTHER) is None


@pytest.mark.parametrize("document", ["plant", "profile", "species", "site"])
def test_a_repeated_completion_is_answered_from_the_stored_one_whatever_broke_since(db, document: str) -> None:
    _answerable_garden(db)
    _complete("water_p1", CLIENT_ID)
    collection, key, damage, _ = READ[document]
    db.collection(collection).update({"_key": key, **damage})
    before = _stored(db, ANSWER_STATE)

    _complete("water_p1", CLIENT_ID)

    assert _stored(db, ANSWER_STATE) == before


def test_a_repeated_completion_names_the_task_that_can_no_longer_be_read(db) -> None:
    _answerable_garden(db)
    _complete("water_p1", CLIENT_ID)
    db.collection(col.TASKS).update({"_key": "water_p1", "priority": "retired"})
    before = _stored(db, ANSWER_STATE)

    with pytest.raises(StoredDocumentInvalidError):
        _complete("water_p1", CLIENT_ID)

    assert _stored(db, ANSWER_STATE) == before


def test_a_repeated_batch_reports_the_unreadable_task_and_answers_the_others(db) -> None:
    def batch() -> Any:
        return deps.get_task_service().batch_status_change(
            ["water_p1", "water_p2"], "complete", tenant_key=T, actor=ACTOR, client_event_id=CLIENT_ID
        )

    batch()
    db.collection(col.TASKS).update({"_key": "water_p1", "priority": "retired"})
    before = _stored(db, ANSWER_STATE)

    succeeded, failed = batch()

    assert succeeded == ["water_p2"]
    assert [entry["key"] for entry in failed] == ["water_p1"]
    assert _stored(db, ANSWER_STATE) == before


class _Clock:
    """The clock of ``AnswerTime``; it stands still until a test moves it."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class TestPreparingAndStoringShareTheBound:
    """REQ-022 "Obergrenze der Dauer": 45 s for both, and half of it for preparing (#1061)."""

    ANSWERS: dict[str, Callable[[], Any]] = {
        "complete": lambda: _complete("water_p1"),
        "complete, offline client": lambda: _complete("water_p1", CLIENT_ID),
        "complete a batch": lambda: _batch("water_p1", "water_p2", action="complete"),
        "watering log": lambda: _log("p1", "p2"),
    }

    @pytest.fixture
    def clock(self, monkeypatch: pytest.MonkeyPatch) -> _Clock:
        clock = _Clock()
        monkeypatch.setattr(answer_time, "clock", clock)
        return clock

    @staticmethod
    def _each_answer_takes(monkeypatch: pytest.MonkeyPatch, clock: _Clock, seconds: float) -> None:
        prepare = CareReminderService._care_answer

        def slowly(self: Any, *args: Any, **kwargs: Any) -> Any:
            clock.now += seconds
            return prepare(self, *args, **kwargs)

        monkeypatch.setattr(CareReminderService, "_care_answer", slowly)

    @pytest.mark.parametrize("answer", ANSWERS)
    def test_what_preparing_took_is_taken_off(self, db, monkeypatch, clock: _Clock, answer: str) -> None:
        self._each_answer_takes(monkeypatch, clock, 5.0)
        budget, spent = task_completion_repository._time_budget, []

        def recorded(answers: int, spent_seconds: float = 0.0) -> float:
            spent.append(spent_seconds)
            return budget(answers, spent_seconds)

        monkeypatch.setattr(task_completion_repository, "_time_budget", recorded)

        self.ANSWERS[answer]()

        assert spent == [10.0 if answer in ("complete a batch", "watering log") else 5.0]

    @pytest.mark.parametrize("answer", ["complete a batch", "watering log"])
    def test_a_request_that_is_still_preparing_after_half_of_it_is_refused(
        self, db, monkeypatch, clock: _Clock, answer: str
    ) -> None:
        self._each_answer_takes(monkeypatch, clock, 23.0)
        before = _stored(db, ANSWER_STATE)

        with pytest.raises(TransactionTimeBudgetExceededError) as refused:
            self.ANSWERS[answer]()

        assert refused.value.details[0]["reason"] == "took 23.00 s against a budget of 22.5 s"
        assert _stored(db, ANSWER_STATE) == before

    def test_a_lost_race_does_not_start_the_time_again(self, db, monkeypatch, clock: _Clock) -> None:
        self._each_answer_takes(monkeypatch, clock, 5.0)
        complete, spent = task_completion_repository.ArangoTaskCompletionRepository.complete, []

        def loses_once(self: Any, *args: Any, spent_seconds: float = 0.0, **kwargs: Any) -> Any:
            spent.append(spent_seconds)
            if len(spent) == 1:
                raise WriteConflictError(col.TASKS)
            return complete(self, *args, spent_seconds=spent_seconds, **kwargs)

        monkeypatch.setattr(task_completion_repository.ArangoTaskCompletionRepository, "complete", loses_once)

        _complete("water_p1", CLIENT_ID)

        assert spent == [5.0, 10.0]


def _plant_row(db, plant: str = "p1") -> dict[str, Any]:
    return db.collection(col.NOTIFICATIONS).get(f"n_water_{plant}")


def _open_watering(db, plant: str = "p1") -> list[dict[str, Any]]:
    return [
        task
        for task in db.collection(col.TASKS).all()
        if task["entity_key"] == plant and task["reminder_type"] == "watering" and task["status"] == "pending"
    ]


def _confirmed_now(db, plant: str = "p1") -> dict[str, Any]:
    (new,) = [
        c
        for c in db.collection(col.CARE_CONFIRMATIONS).all()
        if c["plant_key"] == plant and not c["_key"].startswith("c_")
    ]
    return new


#: The three ways to say that a plant was watered (operator decision 2026-12-25).
WATERED: dict[str, Callable[[], Any]] = {
    "care reminder": lambda: _confirm(ReminderType.WATERING),
    "task list": lambda: _complete("water_p1"),
    "watering log": lambda: _log("p1"),
}


class TestEveryWayToConfirmAWateringDoesTheSame:
    """acceptance-1 and -4."""

    @pytest.mark.parametrize("way", WATERED)
    def test_it_learns_schedules_the_next_one_and_closes_the_note(self, db, way: str) -> None:
        WATERED[way]()

        assert db.collection(col.CARE_PROFILES).get("cp_p1")["watering_interval_learned"] == 6  # 7, one step to 5
        (following,) = _open_watering(db)
        assert following["due_date"][:10] == (today_utc() + timedelta(days=6)).isoformat()
        assert db.collection(col.TASKS).get("water_p1")["status"] == "completed"
        row = _plant_row(db)
        assert row["read_at"] and row["acted_at"]  # stays closed until the next watering is due (#3397)

    @pytest.mark.parametrize("way", WATERED)
    @pytest.mark.parametrize("deferral", ["watering_deferral", "deferral_restored_on"])
    def test_a_watering_the_rain_deferred_teaches_nothing(self, db, way: str, deferral: str) -> None:
        moved = {"original_due_date": _day(-2)}
        value = moved if deferral == "watering_deferral" else today_utc().isoformat()
        db.collection(col.TASKS).update({"_key": "water_p1", deferral: value})

        WATERED[way]()

        assert _confirmed_now(db)["closes_deferred_task"] is True
        assert db.collection(col.CARE_PROFILES).get("cp_p1").get("watering_interval_learned") is None

    @pytest.mark.parametrize("extra", [{"application_method": "foliar"}, {"is_supplemental": True}])
    def test_a_leaf_spray_or_an_extra_watering_teaches_nothing_now_or_later(self, db, extra: dict[str, Any]) -> None:
        _log("p1", days=-1, **extra)
        assert _confirmed_now(db).get("interval_base_days") is None

        _log("p1")

        assert db.collection(col.CARE_PROFILES).get("cp_p1").get("watering_interval_learned") is None

    def test_a_series_goes_on_whichever_way_its_reminder_is_answered(self, db) -> None:
        for answer in (lambda: _confirm(ReminderType.FERTILIZING), lambda: _complete("feed_p1")):
            _garden(db)
            answer()
            following = [t for t in db.collection(col.TASKS).all() if t.get("parent_recurring_task_key") == "feed_p1"]
            assert [t["due_date"][:10] for t in following] == [(today_utc() + timedelta(days=14)).isoformat()]


def test_two_reminders_of_one_plant_in_a_batch_each_keep_what_they_taught(db) -> None:
    db.collection(col.CARE_PROFILES).update({"_key": "cp_p1", "fertilizing_interval_days": 14})
    for number, days in enumerate((-36, -24, -12)):
        _insert(
            db,
            col.CARE_CONFIRMATIONS,
            _key=f"c_feed_{number}",
            plant_key="p1",
            care_profile_key="cp_p1",
            reminder_type="fertilizing",
            action="confirmed",
            confirmed_at=_day(days),
            interval_at_time=14,
        )

    _batch("water_p1", "feed_p1", action="complete")

    profile = db.collection(col.CARE_PROFILES).get("cp_p1")
    assert (profile["watering_interval_learned"], profile["fertilizing_interval_learned"]) == (6, 13)


class TestAnEntryMadeUpForAnEarlierDay:
    def _waterings(self, db, *days: int) -> None:
        for number, day in enumerate(days):
            db.collection(col.CARE_CONFIRMATIONS).update({"_key": f"c_p1_{number}", "confirmed_at": _day(day)})

    def test_it_is_learned_from_the_day_it_names(self, db) -> None:
        self._waterings(db, -21, -14, -7)

        _log("p1", days=-4)

        # 7, 7 and 3 days apart teach 6; counted from today it would be 7, 7 and 7.
        assert db.collection(col.CARE_PROFILES).get("cp_p1")["watering_interval_learned"] == 6
        assert _confirmed_now(db)["confirmed_at"][:10] == _day(-4)[:10]
        (following,) = _open_watering(db)
        assert following["due_date"][:10] == _day(2)[:10]

    def test_a_task_done_earlier_counts_from_that_day_too(self, db) -> None:
        deps.get_task_service().complete_task_once(
            "water_p1",
            tenant_key=T,
            client_event_id=None,
            actor=ACTOR,
            details=TaskCompletionDetails(performed_at=datetime.now(UTC) - timedelta(days=2)),
        )

        assert _confirmed_now(db)["confirmed_at"][:10] == _day(-2)[:10]
        (following,) = _open_watering(db)
        assert following["due_date"][:10] == _day(4)[:10]

    def test_an_entry_from_before_the_last_watering_answers_nothing_that_is_open(self, db) -> None:
        _log("p1", days=-8)

        assert [task["_key"] for task in _open_watering(db)] == ["water_p1"]
        assert _plant_row(db).get("acted_at") is None
        assert _confirmed_now(db)["confirmed_at"][:10] == _day(-8)[:10]  # recorded all the same


class TestARepeatedRequest:
    """acceptance-7."""

    @pytest.mark.parametrize("key", ["series", "water_p1", "feed_p1"])
    def test_the_same_id_answers_what_is_stored_and_writes_nothing(self, db, key: str) -> None:
        first = _complete(key, CLIENT_ID)
        with recorded_writes() as repeated:
            second = _complete(key, CLIENT_ID)

        assert (first.replayed, second.replayed) == (False, True)
        assert repeated.writes == []

    def test_a_lost_race_over_the_next_occurrence_is_tried_again_and_stores_one(self, db) -> None:
        create, attempts = ArangoTaskRepository.create_task, []

        def lost_once(self: ArangoTaskRepository, task: Task) -> Task:
            attempts.append(task)
            if len(attempts) == 1:
                raise WriteConflictError(col.TASKS)
            return create(self, task)

        with patch.object(ArangoTaskRepository, "create_task", lost_once):
            outcome = _complete("series", CLIENT_ID)

        assert len(attempts) == 2
        assert not outcome.replayed
        following = [t for t in db.collection(col.TASKS).all() if t.get("parent_recurring_task_key") == "series"]
        assert len(following) == 1


def test_somebody_elses_open_write_to_the_note_refuses_the_answer_and_a_second_try_stores_it(db) -> None:
    before = _stored(db, {col.TASKS, col.CARE_CONFIRMATIONS, col.WATERING_LOGS})
    other = db.begin_transaction(write=[col.NOTIFICATIONS])
    try:
        other.collection(col.NOTIFICATIONS).update({"_key": "n_water_p1", "title": "held"})
        with pytest.raises(WriteConflictError):
            _confirm(ReminderType.WATERING)
        assert _stored(db, set(before)) == before
    finally:
        other.abort_transaction()

    _confirm(ReminderType.WATERING)

    assert _plant_row(db)["acted_at"]


class TestTheChannels:
    """acceptance-6: a guard; it holds because nothing in the transition knows a channel."""

    @pytest.mark.parametrize("path", PATHS)
    def test_nothing_is_sent_by_a_transition_stored_or_taken_back(self, db, path: str) -> None:
        run = PATHS[path][0]
        sent: list[str] = []

        def spy(owner: type, name: str) -> Any:
            return patch.object(owner, name, lambda *_a, **_k: sent.append(f"{owner.__name__}.{name}"))

        with (
            spy(NotificationEngine, "notify"),
            spy(NotificationEngine, "notify_batch"),
            spy(NotificationEngine, "_send_to_channel"),
            spy(CeleryTask, "apply_async"),
        ):
            with recorded_writes(fail_commit=True), pytest.raises(ForcedWriteError):
                run()
            run()

        assert sent == []


def test_the_plant_event_recorder_hears_of_each_source_once_and_only_after_the_commit(database, db) -> None:
    heard: list[tuple[str, str]] = []
    bind_source_listener(database, lambda changes: heard.extend((c.collection, c.key) for c in changes))
    try:
        for way in WATERED:
            _garden(db)
            heard.clear()
            with recorded_writes(fail_commit=True), pytest.raises(ForcedWriteError):
                WATERED[way]()
            assert heard == [], way

            WATERED[way]()

            stored = {
                (name, doc["_key"])
                for name in SOURCE_COLLECTIONS & {col.CARE_CONFIRMATIONS, col.CARE_EVENTS, col.WATERING_LOGS}
                for doc in db.collection(name).all()
                if not doc["_key"].startswith("c_")
            }
            assert sorted(heard) == sorted(stored), way
    finally:
        _listeners.pop(database, None)


def test_a_failing_follow_up_of_the_learned_interval_does_not_undo_the_answer(db) -> None:
    with recorded_writes() as unhindered:
        _confirm(ReminderType.WATERING)
    learned = next(i for i, write in enumerate(unhindered.writes) if write.collection == col.CARE_PROFILES)
    assert unhindered.writes[learned].after_commit
    _garden(db)

    with recorded_writes(fail_at=learned):
        _confirm(ReminderType.WATERING)

    assert _confirmed_now(db)["action"] == "confirmed"
    assert db.collection(col.CARE_PROFILES).get("cp_p1").get("watering_interval_learned") is None
