"""REQ-055 PS-EVT-006/021/022/023, F-26 — the past of a plant, told from its sources against a real ArangoDB.

The sources are those of ``test_plant_event_sources``: what the recorder writes when they are created is what the
backfill has to write when it finds them.
"""

from __future__ import annotations

import contextlib
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from arango.aql import AQL

from app.common.exceptions import NotFoundError
from app.common.source_changes import SourceAction, SourceChange, publish, source_change_batch, source_changes_suspended
from app.data_access.arango import collections as col
from app.data_access.arango import plant_event_repository
from app.data_access.arango.care_event_repository import ArangoCareEventRepository
from app.data_access.arango.erasure_executor import ArangoErasureExecutor
from app.data_access.arango.feeding_repository import ArangoFeedingRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.plant_event_repository import ArangoPlantEventRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.engines.erasure_engine import ErasureEngine
from app.domain.engines.plant_event_engine import PlantEventEngine
from app.domain.engines.plant_event_recall_engine import PlantEventRecallEngine
from app.domain.interfaces.plant_event_run_lock import IPlantEventRunLock
from app.domain.models.care_event import CareEvent
from app.domain.models.feeding_event import FeedingEvent
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_event import PlantEvent
from app.domain.models.watering_log import WateringLog
from app.domain.services import plant_event_backfill_service
from app.domain.services.plant_event_backfill_service import PlantEventBackfillService
from tests.integration.test_plant_event_sources import (
    AT,
    SOURCES,
    USER,
    A,
    B,
    Source,
    _care,
    _confirmation,
    _generic,
    _photo,
    database,  # noqa: F401 - the module's fixture
    events,
    plant_row,
    put,
    seen,
)
from tests.integration.test_plant_event_sources import db as sources_db  # noqa: F401 - used by the fixture below

pytestmark = pytest.mark.usefixtures("arango_db")


@pytest.fixture
def db(sources_db):  # noqa: F811
    for name in (col.USERS, col.ERASURE_REQUESTS, col.PHASE_HISTORY_EDGE):
        sources_db.collection(name).truncate()
    put(sources_db, col.USERS, _key=USER, display_name="Kai")
    return sources_db


class MemoryLock(IPlantEventRunLock):
    def __init__(self) -> None:
        self.held: dict[str, str] = {}

    def hold(self, name: str, token: str, *, seconds: int) -> bool:
        return self.held.setdefault(name, token) == token

    def release(self, name: str, token: str) -> None:
        if self.held.get(name) == token:
            del self.held[name]


class Backfill:
    """The service over the real repository, with its queue as a list."""

    def __init__(self, db, active: Callable[[str], bool] = lambda key: True) -> None:
        self.lock = MemoryLock()
        self.queued: list[dict[str, Any]] = []
        self.repository = ArangoPlantEventRepository(db)
        self.service = PlantEventBackfillService(
            self.repository,
            ArangoPlantInstanceRepository(db),
            PlantEventRecallEngine(PlantEventEngine()),
            self.lock,
            dispatch_plant=lambda plant, tenant, token: self.queued.append({"plant": plant, "token": token}),
            dispatch_tenant=lambda tenant, *, after, token: self.queued.append(
                {"tenant": tenant, "after": after, "token": token}
            ),
            tenant_is_active=active,
        )

    def plant(self, key: str = "p1"):
        return self.service.run_plant(key, tenant_key=A, token="t")

    def all(self, *plants: str) -> None:
        for key in plants or ("p1", "p2"):
            self.plant(key)

    def night(self) -> int:
        return self.service.reconcile_tenant(A)


@pytest.fixture
def backfill(db) -> Backfill:
    return Backfill(db)


def _facts(db, *, without: tuple[str, ...] = ("planted",)) -> list[dict[str, Any]]:
    """The visible events without what a backfill may write differently."""
    own = ("_id", "_key", "_rev", "recorded_at", "created_at", "updated_at", "origin")
    return [{k: v for k, v in e.items() if k not in own} for e in events(db) if e["event_type"] not in without]


def _forget(db) -> None:
    db.collection(col.PLANT_EVENTS).truncate()


def _erase(db) -> None:
    plan = ErasureEngine().build_erasure_plan(USER)
    ArangoErasureExecutor(db).run_erasure_plan(plan, tombstone="anon_" + "0" * 16)


@pytest.mark.parametrize("collection", [col.PEST_DETECTIONS, col.PLANT_DIAGNOSIS_REQUESTS])
@pytest.mark.parametrize("told", ["recorded", "backfilled", "reconciled", "attributed"])
def test_an_account_erasure_removes_the_events_of_its_findings(db, backfill: Backfill, told: str, collection) -> None:
    """Gone, not hidden, however the event was written (REQ-055 PS-PRI-052)."""
    create = next(s for s in SOURCES if s.collection == collection).create
    if told == "reconciled":
        backfill.all("p1")
    with contextlib.nullcontext() if told == "recorded" else source_changes_suspended():
        key = create(db)
    if told == "reconciled":
        backfill.night()
    elif told != "recorded":
        backfill.plant()
    if told == "attributed":  # a care line that points at the finding says who acted
        db.collection(col.PLANT_EVENTS).update_match(
            {"source_ref.collection": collection}, {"actor": {"kind": "user", "user_key": "u_2", "label": ""}}
        )
    (event,) = [e for e in events(db) if e["source_ref"]["collection"] == collection]
    assert event["source_ref"]["key"] == key
    assert (event["origin"], event["recovered_by_reconcile"]) == {
        "recorded": ("ai", False),
        "reconciled": ("ai", True),
    }.get(told, ("backfill", False))
    _erase(db)
    assert db.collection(col.PLANT_EVENTS).find({"source_ref.collection": collection}).count() == 0


def _complete(db, backfill: Backfill, *plants: str) -> None:
    """A timeline the recorder has kept from the start: complete, and nothing in it was backfilled."""
    backfill.all(*plants)
    db.aql.execute(f"FOR e IN {col.PLANT_EVENTS} UPDATE e WITH {{origin: 'unknown'}} IN {col.PLANT_EVENTS}")


# ── The same events as live, once ────────────────────────────────────────────


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.collection)
def test_a_backfilled_event_is_the_recorded_one_but_for_origin_and_recording_time(
    db, backfill: Backfill, source: Source
) -> None:
    key = source.create(db)
    ignored = () if source.collection == col.PLANT_INSTANCES else ("planted",)
    recorded = _facts(db, without=ignored)
    assert recorded
    plants = [key] if source.collection == col.PLANT_INSTANCES else ["p1", "p2"]
    _forget(db)

    backfill.all(*plants)
    assert _facts(db, without=ignored) == recorded
    assert {(e["origin"], e["recovered_by_reconcile"], e["visibility"]) for e in events(db)} == {
        ("backfill", False, "internal")
    }

    before = {e["_key"]: e["_rev"] for e in events(db)}
    backfill.all(*plants)
    assert {e["_key"]: e["_rev"] for e in events(db)} == before, "a second run writes nothing"


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.collection)
def test_what_the_garden_knows_is_counted_the_same_before_and_after_it_is_told(
    db, backfill: Backfill, source: Source
) -> None:
    """F-43: "Dein Verlauf ist schon da" must not depend on whether the timeline was opened before."""
    key = source.create(db)
    plant = key if source.collection == col.PLANT_INSTANCES else "p1"
    visible = Counter(e["event_type"] for e in events(db) if e["plant_instance_key"] == plant)
    known = backfill.service.count_known(plant, tenant_key=A)
    _forget(db)
    untold = backfill.service.count_known(plant, tenant_key=A)
    assert events(db) == [], "counting writes nothing"
    backfill.plant(plant)
    told = backfill.service.count_known(plant, tenant_key=A)
    assert known == untold == told
    assert visible.items() <= known.items()
    with pytest.raises(NotFoundError):
        backfill.service.count_known(plant, tenant_key=B)


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.collection)
def test_what_was_recorded_live_is_left_as_it_is(db, backfill: Backfill, source: Source) -> None:
    key = source.create(db)
    recorded = {e["_key"]: e["_rev"] for e in events(db)}
    backfill.all(*([key] if source.collection == col.PLANT_INSTANCES else ["p1", "p2"]))
    after = {e["_key"]: e["_rev"] for e in events(db)}
    assert recorded.items() <= after.items()
    added = [e for e in events(db) if e["_key"] not in recorded]
    assert {e["event_type"] for e in added} <= {"planted"}


@pytest.mark.parametrize(
    "source",
    [s for s in SOURCES if s.delete is None or s.collection != col.PLANT_INSTANCES],
    ids=lambda s: s.collection,
)
def test_the_recorder_arriving_second_adds_nothing(db, backfill: Backfill, source: Source) -> None:
    with source_changes_suspended():
        key = source.create(db)
    backfill.all()
    count = db.collection(col.PLANT_EVENTS).count()
    document = db.collection(source.collection).get(key)
    if source.collection == col.ATTACHMENTS:
        plant = db.collection(col.PLANT_INSTANCES).get("p1")
        change = SourceChange(col.PLANT_INSTANCES, "p1", SourceAction.EDITED, plant, {**plant, "photo_refs": []})
    else:
        change = SourceChange(source.collection, key, SourceAction.CREATED, document)
    publish(db, [change])
    assert db.collection(col.PLANT_EVENTS).count() == count


def test_a_plant_that_was_removed_has_both_ends_and_no_move(db, backfill: Backfill) -> None:
    put(db, col.PLANT_INSTANCES, **plant_row("old", slot_key="s2", removed_on="2026-06-01", termination_type="died"))
    put(db, col.PLACED_IN, _from="plant_instances/old", _to="slots/s1", created_at="2026-03-01T00:00:00Z")
    put(db, col.PLACED_IN, _from="plant_instances/old", _to="slots/s2", created_at="2026-04-01T00:00:00Z")
    backfill.plant("old")
    assert [(e["event_type"], e["occurred_at"][:10]) for e in events(db)] == [
        ("planted", "2026-03-01"),
        ("removed", "2026-06-01"),
    ]


class TestDocumentsOfOneAction:
    """The recorder saw them in one batch; the backfill has to find them together again."""

    def _same(self, db, backfill: Backfill) -> None:
        recorded = _facts(db)
        assert len(recorded) == 1
        _forget(db)
        backfill.plant()
        assert _facts(db) == recorded

    def test_a_feeding_and_its_care_line(self, db, backfill: Backfill) -> None:
        with source_change_batch():
            feeding = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT))
            _care(db, category="feeding", source_ref={"collection": col.FEEDING_EVENTS, "key": feeding.key})
        self._same(db, backfill)

    @pytest.mark.parametrize("reminder", ["watering", "fertilizing"])
    @pytest.mark.parametrize("named", [True, False], ids=["log named", "same action"])
    def test_a_confirmed_reminder(self, db, backfill: Backfill, reminder: str, named: bool) -> None:
        with source_change_batch():
            log = ArangoWateringLogRepository(db).create(
                WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, plant_keys=["p1"])
            )
            key = _confirmation(db, reminder_type=reminder, watering_log_key=log.key if named else None)
            _care(db, category="watering", source_ref={"collection": col.CARE_CONFIRMATIONS, "key": key})
        self._same(db, backfill)

    def test_a_confirmation_of_another_day_is_an_event_of_its_own(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            ArangoWateringLogRepository(db).create(
                WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, plant_keys=["p1"])
            )
            key = _confirmation(db, reminder_type="watering")
        earlier = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        db.collection(col.CARE_CONFIRMATIONS).update({"_key": key, "created_at": earlier})
        backfill.plant()
        assert seen(db) == [("p1", "care_done"), ("p1", "planted"), ("p1", "watered")]

    def test_a_corrected_care_line_is_its_last_version(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            key = _care(db)
            data = {"category": "transplant", "plant_keys": ["p1"], "supersedes_key": key, "performed_at": AT}
            ArangoCareEventRepository(db).supersede(
                key, CareEvent(tenant_key=A, site_key="site_a", location_key="bed", **data), tenant_key=A
            )
        backfill.plant()
        assert seen(db) == [("p1", "planted"), ("p1", "repotted")]


# ── Nothing invented ─────────────────────────────────────────────────────────


class TestPlacesOfThen:
    """PS-EVT-021: a source that names a slot or bed only."""

    def _log(self, db, **fields: Any) -> None:
        log = WateringLog(tenant_key=A, volume_liters=1, slot_keys=["s1"], **({"logged_at": AT} | fields))
        with source_changes_suspended():
            _generic(db, col.WATERING_LOGS)._insert_doc(log)

    def _last_written(self, db, at: datetime | None) -> None:
        stamp = at.isoformat() if at else None
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "updated_at": stamp}, keep_none=True)

    def test_a_plant_not_changed_since_stood_there(self, db, backfill: Backfill) -> None:
        self._last_written(db, AT - timedelta(days=1))
        self._log(db)
        backfill.plant()
        (event,) = [e for e in events(db) if e["event_type"] == "watered"]
        assert (event["plant_instance_key"], event["place_key"]) == ("p1", "s1")

    @pytest.mark.parametrize("last", [AT + timedelta(seconds=1), None], ids=["changed since", "unknown"])
    def test_one_that_may_have_come_later_gets_nothing_and_it_is_counted(self, db, backfill: Backfill, last) -> None:
        self._last_written(db, last)
        self._log(db)
        assert backfill.service.preview("p1", tenant_key=A).left_out == 1
        backfill.plant()
        assert seen(db) == [("p1", "planted")]

    def test_a_bed_wide_care_line_follows_the_same_rule(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            _care(db, plant_keys=[])
        self._last_written(db, AT + timedelta(days=1))
        db.collection(col.PLANT_INSTANCES).update({"_key": "p2", "updated_at": "2026-03-01T00:00:00+00:00"})
        backfill.all()
        assert seen(db) == [("p1", "planted"), ("p2", "planted"), ("p2", "pruned")]

    def test_what_was_recorded_when_it_could_be_known_stays(self, db, backfill: Backfill) -> None:
        log = WateringLog(tenant_key=A, volume_liters=1, slot_keys=["s1"], logged_at=AT)
        _generic(db, col.WATERING_LOGS)._insert_doc(log)
        self._last_written(db, AT + timedelta(days=1))
        backfill.plant()
        assert seen(db) == [("p1", "planted"), ("p1", "watered")]


class TestPhases:
    """PS-EVT-022: closing an entry overwrites why it began."""

    def _entry(self, db, name: str, day: int, reason: str, ended: int | None = None) -> str:
        histories = ArangoLifecycleRepository(db)
        entered = datetime(2026, 4, day, tzinfo=UTC)
        entry = histories.create_phase_history(
            PhaseHistory(plant_instance_key="p1", phase_name=name, entered_at=entered, transition_reason=reason)
        )
        if ended is not None:
            self._close(db, entry, ended, reason)
        return entry

    def _close(self, db, entry: PhaseHistory, day: int, reason: str) -> None:
        closed = entry.model_copy(update={"exited_at": datetime(2026, 4, day, tzinfo=UTC), "transition_reason": reason})
        ArangoLifecycleRepository(db).update_phase_history(entry.key, closed, before=entry)

    def _changes(self, db) -> list[str]:
        found = [e for e in events(db) if e["event_type"] == "phase_changed"]
        return [e["payload"]["to_phase_label"] for e in sorted(found, key=lambda e: e["occurred_at"])]

    def test_a_whole_course_reads_as_it_was_recorded(self, db, backfill: Backfill) -> None:
        start = self._entry(db, "seedling", 1, "initial")
        self._close(db, start, 5, "manual")
        second = self._entry(db, "vegetative", 5, "manual")
        self._close(db, second, 9, "auto_time_based")
        self._entry(db, "flowering", 9, "auto_time_based")
        recorded = _facts(db)
        assert self._changes(db) == ["vegetative", "flowering"]
        _forget(db)
        backfill.plant()
        assert _facts(db) == recorded

    def test_a_closed_entry_without_one_before_is_left_out(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            self._entry(db, "seedling", 1, "manual", ended=5)
        assert backfill.service.preview("p1", tenant_key=A).left_out == 1
        backfill.plant()
        assert self._changes(db) == []

    def test_a_start_after_leaving_a_run_is_no_change(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            start = self._entry(db, "seedling", 1, "initial")
            self._close(db, start, 5, "detach_from_run")
            copied = self._entry(db, "vegetative", 5, "detach_from_run")
            self._close(db, copied, 9, "manual")
            self._entry(db, "flowering", 9, "manual")
        backfill.plant()
        assert self._changes(db) == ["flowering"]

    def test_a_reopened_start_carries_the_reason_of_the_deleted_one_and_is_left_out(
        self, db, backfill: Backfill
    ) -> None:
        with source_changes_suspended():
            start = self._entry(db, "seedling", 1, "initial")
        later = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        db.collection(col.PHASE_HISTORIES).update(
            {"_key": start.key, "transition_reason": "manual", "updated_at": later}
        )
        backfill.plant()
        assert self._changes(db) == []

    def test_a_phase_a_migration_began_is_no_change(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            start = self._entry(db, "vegetative", 1, "initial")
            self._close(db, start, 5, "migration:v0116")
            moved = self._entry(db, "leaf_growth", 5, "migration:v0116")
            self._close(db, moved, 9, "manual")
            self._entry(db, "flowering", 9, "manual")
        backfill.plant()
        assert self._changes(db) == ["flowering"]

    def test_a_gap_between_two_entries_is_a_change_by_nobody_known(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            self._entry(db, "seedling", 1, "manual", ended=4)
            self._entry(db, "vegetative", 6, "manual", ended=9)
        backfill.plant()
        assert self._changes(db) == ["vegetative"]


# ── Reconciliation ───────────────────────────────────────────────────────────


class TestReconciliation:
    def test_what_the_recorder_missed_is_there_after_the_night_once(self, db, backfill: Backfill) -> None:
        _complete(db, backfill)
        with source_changes_suspended():
            log = ArangoWateringLogRepository(db).create(
                WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, plant_keys=["p1"], performed_by_user_key=USER)
            )
        for _ in range(2):
            backfill.night()
            (event,) = [e for e in events(db) if e["event_type"] == "watered"]
            assert event["source_ref"]["key"] == log.key
            assert (event["origin"], event["recovered_by_reconcile"]) == ("user", True)
            assert PlantEvent(**event).never_posts

    def test_a_deleted_event_comes_back_once(self, db, backfill: Backfill) -> None:
        _complete(db, backfill)
        ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT))
        db.collection(col.PLANT_EVENTS).delete_match({"event_type": "fertilized"})
        backfill.night()
        backfill.night()
        assert seen(db) == [("p1", "fertilized"), ("p1", "planted"), ("p2", "planted")]

    def test_a_missed_edit_is_made_up_for_and_keeps_the_marks(self, db, backfill: Backfill) -> None:
        key = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT)).key
        _forget(db)
        backfill.all()
        with source_changes_suspended():
            _generic(db, col.FEEDING_EVENTS)._update_doc_fields(key, {"volume_applied_liters": 9})
        backfill.night()
        (event,) = [e for e in events(db) if e["event_type"] == "fertilized"]
        assert (event["payload"]["total_volume_liters"], event["payload_version"]) == (9, 2)
        assert event["origin"] == "backfill"

    def test_a_missed_deletion_hides_the_event_and_a_hidden_one_stays_hidden(self, db, backfill: Backfill) -> None:
        feedings = ArangoFeedingRepository(db)
        gone = feedings.create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT)).key
        _complete(db, backfill)
        with source_changes_suspended():
            feedings.delete(gone)
        backfill.night()
        assert ("p1", "fertilized") not in seen(db)

        photo = _photo(db)
        db.collection(col.PLANT_EVENTS).update_match(
            {"event_type": "photo_added"},
            {"source_deleted_at": AT.isoformat(), "occurred_at": "2020-01-01T00:00:00+00:00"},
        )
        backfill.night()
        assert backfill.plant().completed
        assert [e["source_ref"]["key"] for e in events(db, gone=True) if e["event_type"] == "photo_added"] == [photo]
        assert ("p1", "photo_added") not in seen(db)

    @pytest.mark.parametrize("missed", ["void", "photo", "removal"])
    def test_a_source_that_records_nothing_any_more(self, db, backfill: Backfill, missed: str) -> None:
        plants = db.collection(col.PLANT_INSTANCES)
        if missed == "void":
            key = _care(db)
        elif missed == "photo":
            _photo(db)
        else:
            plants.update({"_key": "p1", "removed_on": "2026-06-01"})
        _complete(db, backfill)
        before = len(seen(db))
        with source_changes_suspended():
            if missed == "void":
                ArangoCareEventRepository(db).void(key, tenant_key=A, voided_by=USER, reason="undo", at=AT)
            else:
                plants.update({"_key": "p1", "removed_on": None, "photo_refs": []}, keep_none=True)
        backfill.night()
        assert len(seen(db)) == before - 1

    def test_a_move_is_neither_found_nor_taken_away(self, db, backfill: Backfill) -> None:
        plants = ArangoPlantInstanceRepository(db)
        moved = plants.get_or_raise("p1").model_copy(update={"slot_key": "s2"})
        plants.write_fields("p1", moved, ("slot_key",))
        assert seen(db) == [("p1", "moved")]
        backfill.plant()
        backfill.night()
        assert [kind for plant, kind in seen(db) if plant == "p1"] == ["moved", "planted"]

    def test_beyond_the_window_only_a_plant_of_its_own_run_is_read(self, db, backfill: Backfill) -> None:
        _complete(db, backfill)
        with source_changes_suspended():
            key = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT)).key
        db.collection(col.FEEDING_EVENTS).update(
            {"_key": key, "created_at": "2026-05-04T00:00:00+00:00", "updated_at": "2026-05-04T00:00:00+00:00"}
        )
        backfill.night()
        assert ("p1", "fertilized") not in seen(db)
        backfill.plant()
        assert ("p1", "fertilized") in seen(db)


def test_a_later_edit_leaves_the_mark_of_a_backfilled_event(db, backfill: Backfill) -> None:
    """Every way the recorder writes origin: an edit, an edit in place, an attribution."""
    with source_changes_suspended():
        care = _care(db)
        feeding = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT))
        photo = _photo(db)
    backfill.plant()
    _generic(db, col.CARE_EVENTS)._update_doc_fields(care, {"performed_at": "2026-05-05T00:00:00Z"})
    _generic(db, col.ATTACHMENTS)._update_doc_fields(photo, {"taken_on": "2026-05-05"})
    _care(db, category="feeding", source_ref={"collection": col.FEEDING_EVENTS, "key": feeding.key})
    changed = [e for e in events(db) if e["event_type"] != "planted"]
    assert {e["origin"] for e in changed} == {"backfill"}
    assert [e["actor"]["user_key"] for e in changed] == [USER] * 3
    assert all(PlantEvent(**e).never_posts for e in changed)


# ── Bounded and resumable ────────────────────────────────────────────────────


class TestSlices:
    def test_a_run_ends_with_its_time_and_the_next_goes_on_behind_the_last_plant(
        self, db, backfill: Backfill, monkeypatch
    ) -> None:
        clock = iter(range(0, 10_000, 25))  # every look at the clock costs 25 s, a slice has 60
        monkeypatch.setattr(plant_event_backfill_service, "monotonic", lambda: float(next(clock)))
        monkeypatch.setattr(plant_event_backfill_service, "_PLANTS_PER_READ", 1)
        monkeypatch.setattr(PlantEventBackfillService, "_catch_up", lambda *args: None)
        assert backfill.night() == 1
        (following,) = backfill.queued
        assert (following["tenant"], following["after"]) == (A, "p1")

        assert backfill.night() == 0, "another run leaves the garden to the one at work"
        assert backfill.service.reconcile_tenant(A, after="p1", token=following["token"]) == 1

    def test_a_run_that_died_goes_on_where_nothing_is_yet(self, db, backfill: Backfill, monkeypatch) -> None:
        """``planted`` is written last: without it the plant is read whole again."""
        SOURCES[1].create(db)
        _forget(db)
        write = ArangoPlantEventRepository.write_recall

        def die(self, *args: Any, **kwargs: Any):
            write(self, *args, **kwargs)
            raise RuntimeError("the worker was killed")

        monkeypatch.setattr(ArangoPlantEventRepository, "write_recall", die)
        with pytest.raises(RuntimeError):
            backfill.plant()
        assert seen(db) == [("p1", "journal_entry")]
        monkeypatch.undo()
        backfill.night()
        assert [(kind, origin) for kind, origin in _origins(db, "p1")] == [
            ("journal_entry", "backfill"),
            ("planted", "backfill"),
        ]

    def test_one_plant_that_fails_does_not_stop_the_garden(self, db, backfill: Backfill, monkeypatch) -> None:
        load = ArangoPlantEventRepository.load_history

        def fail(self, plant_key: str, **kwargs: Any):
            if plant_key == "p1":
                raise RuntimeError("unreadable")
            return load(self, plant_key, **kwargs)

        monkeypatch.setattr(ArangoPlantEventRepository, "load_history", fail)
        backfill.night()
        assert seen(db) == [("p2", "planted")]
        assert backfill.lock.held == {}

    def test_an_unreadable_source_costs_its_own_event_only(self, db, backfill: Backfill) -> None:
        put(
            db,
            col.PROPAGATION_EVENTS,
            _key="bad",
            tenant_key=A,
            parent_plant_keys=["p1"],
            method="magic",
            happened_at=AT.isoformat(),
        )
        result = backfill.plant()
        assert (result.completed, result.unreadable) == (True, 1)
        assert seen(db) == [("p1", "planted")]


def _origins(db, plant: str) -> list[tuple[str, str]]:
    return [(e["event_type"], e["origin"]) for e in events(db) if e["plant_instance_key"] == plant]


# ── While others write and delete ────────────────────────────────────────────


class TestMeanwhile:
    """Something happens between the read of the sources and the write of the events."""

    def _between(self, monkeypatch, action: Callable[[], Any]) -> None:
        write, done = ArangoPlantEventRepository.write_recall, []

        def interrupted(self, *args: Any, **kwargs: Any):
            if not done:
                done.append(True)
                action()
            return write(self, *args, **kwargs)

        monkeypatch.setattr(ArangoPlantEventRepository, "write_recall", interrupted)

    def _feeding(self, db) -> str:
        with source_changes_suspended():
            return ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT)).key

    def test_a_changed_source_is_read_again(self, db, backfill: Backfill, monkeypatch) -> None:
        key = self._feeding(db)
        self._between(
            monkeypatch,
            lambda: _generic(db, col.FEEDING_EVENTS)._update_doc_fields(key, {"volume_applied_liters": 7}),
        )
        assert backfill.plant().completed
        (event,) = [e for e in events(db) if e["event_type"] == "fertilized"]
        # Never written as it was read first: version 1 is the changed one.
        assert (event["payload"]["total_volume_liters"], event["payload_version"]) == (7, 1)

    def test_an_event_recorded_meanwhile_is_kept_as_the_only_one(self, db, backfill: Backfill, monkeypatch) -> None:
        self._feeding(db)
        self._between(monkeypatch, lambda: Backfill(db).plant())
        assert backfill.plant().completed
        assert sorted(seen(db)) == [("p1", "fertilized"), ("p1", "planted")]

    def test_a_deleted_source_gives_no_event(self, db, backfill: Backfill, monkeypatch) -> None:
        key = self._feeding(db)
        self._between(monkeypatch, lambda: ArangoFeedingRepository(db).delete(key))
        backfill.plant()
        assert seen(db) == [("p1", "planted")]
        assert events(db, gone=True) == []

    def test_a_deleted_plant_gets_nothing_back(self, db, backfill: Backfill, monkeypatch) -> None:
        self._feeding(db)
        self._between(monkeypatch, lambda: ArangoPlantInstanceRepository(db).delete("p1"))
        backfill.plant()
        assert db.collection(col.PLANT_EVENTS).count() == 0

    @pytest.mark.parametrize("state", ["deleted", "erasure running"])
    def test_a_deleted_account_is_not_named_again(self, db, backfill: Backfill, monkeypatch, state: str) -> None:
        with source_changes_suspended():
            _care(db)

        def erase() -> None:
            if state == "deleted":
                db.collection(col.USERS).delete(USER)
            else:
                put(db, col.ERASURE_REQUESTS, _key="e", user_key=USER, status="in_progress")

        self._between(monkeypatch, erase)
        backfill.plant()
        (event,) = [e for e in events(db) if e["event_type"] == "pruned"]
        assert (event["actor"]["user_key"], event["actor"]["label"]) == ("_anonymized", "")
        rev = event["_rev"]
        backfill.plant()
        assert next(e for e in events(db) if e["event_type"] == "pruned")["_rev"] == rev

    @pytest.mark.parametrize(
        ("gone", "left"), [("source", ["planted"]), ("plant", []), ("account", ["planted", "pruned"])]
    )
    def test_what_is_deleted_while_the_insert_commits(
        self, db, backfill: Backfill, monkeypatch, gone: str, left: list[str]
    ) -> None:
        with source_changes_suspended():
            key = _care(db)
        execute = AQL.execute
        target = {"source": (col.CARE_EVENTS, key), "plant": (col.PLANT_INSTANCES, "p1"), "account": (col.USERS, USER)}

        def delete_before_the_second_look(self, query: str, *args: Any, **kwargs: Any):
            if query == plant_event_repository._SETTLE:
                collection, document = target[gone]
                db.collection(collection).delete(document, ignore_missing=True)
            return execute(self, query, *args, **kwargs)

        monkeypatch.setattr(AQL, "execute", delete_before_the_second_look)
        backfill.plant()
        assert USER not in str(events(db))
        assert [kind for _, kind in seen(db)] == left

    @pytest.mark.parametrize("collection", [col.PEST_DETECTIONS, col.PLANT_DIAGNOSIS_REQUESTS])
    @pytest.mark.parametrize("owner", ["erasure running", "deleted"])
    def test_a_finding_of_an_account_being_erased_gets_no_event(
        self, db, backfill: Backfill, owner: str, collection: str
    ) -> None:
        with source_changes_suspended():
            next(s for s in SOURCES if s.collection == collection).create(db)
        if owner == "deleted":
            db.collection(col.USERS).delete(USER)
        else:
            put(db, col.ERASURE_REQUESTS, _key="e", user_key=USER, status="in_progress")
        assert dict(backfill.service.preview("p1", tenant_key=A).by_type) == {"planted": 1}
        assert backfill.plant().completed
        assert seen(db) == [("p1", "planted")]
        assert backfill.service.preview("p1", tenant_key=A).total == 0

    def test_a_finding_that_names_no_account_is_an_event(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            key = next(s for s in SOURCES if s.collection == col.PEST_DETECTIONS).create(db)
            _generic(db, col.PEST_DETECTIONS)._update_doc_fields(key, {"user_key": ""})
        assert backfill.plant().completed
        assert sorted(kind for _, kind in seen(db)) == ["pest_detected", "planted"]

    def test_a_photo_added_after_the_plant_was_read_stays(self, db, backfill: Backfill, monkeypatch) -> None:
        _complete(db, backfill)
        execute, done = AQL.execute, []

        def add_a_photo_first(self, query: str, *args: Any, **kwargs: Any):
            if query == plant_event_repository._EVENTS_OF_PLANT and not done:
                done.append(True)
                _photo(db)
            return execute(self, query, *args, **kwargs)

        monkeypatch.setattr(AQL, "execute", add_a_photo_first)
        assert backfill.plant().completed
        assert ("p1", "photo_added") in seen(db)

    def test_an_event_that_moved_on_to_the_corrected_line_stays(self, db, backfill: Backfill, monkeypatch) -> None:
        old = _care(db)
        _complete(db, backfill)
        with source_changes_suspended():  # the state between the two writes of a correction
            _generic(db, col.CARE_EVENTS)._update_doc_fields(old, {"voided_at": AT.isoformat()})

        def move_on() -> None:
            with source_changes_suspended():
                new = _care(db)
            db.collection(col.PLANT_EVENTS).update_match(
                {"event_type": "pruned"},
                {"source_ref": {"collection": col.CARE_EVENTS, "key": new, "changed_at": None}},
            )

        self._between(monkeypatch, move_on)
        assert backfill.plant().completed
        assert ("p1", "pruned") in seen(db)
        assert events(db, gone=True) == []

    def test_a_source_restored_meanwhile_keeps_its_event(self, db, backfill: Backfill, monkeypatch) -> None:
        key = _care(db)
        _complete(db, backfill)
        with source_changes_suspended():
            _generic(db, col.CARE_EVENTS)._update_doc_fields(key, {"voided_at": AT.isoformat()})
        self._between(monkeypatch, lambda: _generic(db, col.CARE_EVENTS)._update_doc_fields(key, {"voided_at": None}))
        assert backfill.plant().completed
        assert ("p1", "pruned") in seen(db)

    def test_a_garden_that_is_not_active_is_left_alone(self, db) -> None:
        closed = Backfill(db, active=lambda key: False)
        assert closed.plant() is None
        assert closed.night() == 0
        assert db.collection(col.PLANT_EVENTS).count() == 0

    def test_a_plant_another_run_has_is_left_to_it(self, db, backfill: Backfill) -> None:
        backfill.lock.held["plant:p1"] = "other"
        assert backfill.plant() is None
        backfill.night()
        assert seen(db) == [("p2", "planted")]


class TestPreview:
    def test_counts_what_a_run_writes_and_writes_nothing(self, db, backfill: Backfill) -> None:
        with source_changes_suspended():
            for source in SOURCES[1:]:
                source.create(db)
        preview = backfill.service.preview("p1", tenant_key=A)
        assert db.collection(col.PLANT_EVENTS).count() == 0
        backfill.plant()
        kinds = [kind for _, kind in seen(db)]
        assert preview.total == len(kinds)
        assert preview.by_type == {kind: kinds.count(kind) for kind in sorted(set(kinds))}
        assert backfill.service.preview("p1", tenant_key=A).total == 0

    def test_a_plant_of_another_garden_is_not_read(self, db, backfill: Backfill) -> None:
        assert backfill.repository.load_history("foreign", tenant_key=A, since=None, until=1e12) is None
        assert backfill.service.run_plant("foreign", tenant_key=A, token="t") is None
        assert B not in {e["tenant_key"] for e in db.collection(col.PLANT_EVENTS).all()}


def test_no_lookup_reads_a_whole_collection(db, backfill: Backfill, monkeypatch) -> None:
    """With the indexes of the bootstrap every source of a plant is found by an index."""
    from arango.aql import AQL

    for collection, field in col.PLANT_EVENT_LOOKUP_INDEXES:
        db.collection(collection).add_persistent_index(fields=[field], sparse="[*]" not in field)
    for collection, field in (
        (col.FEEDING_EVENTS, "plant_key"),
        (col.HARVEST_BATCHES, "plant_key"),
        (col.INSPECTIONS, "plant_key"),
        (col.TREATMENT_APPLICATIONS, "plant_key"),
        (col.PLANT_DIARY_ENTRIES, "plant_key"),
        (col.PEST_DETECTIONS, "plant_instance_key"),
        (col.PLANT_DIAGNOSIS_REQUESTS, "plant_instance_key"),
        (col.WATERING_LOGS, "plant_keys[*]"),
        (col.WATERING_LOGS, "slot_keys[*]"),
        (col.ERASURE_REQUESTS, "user_key"),
    ):
        db.collection(collection).add_persistent_index(fields=[field])
    db.collection(col.CARE_EVENTS).add_persistent_index(fields=col.CARE_EVENT_LOCATION_HISTORY_INDEX_FIELDS)
    db.collection(col.CARE_EVENTS).add_persistent_index(
        fields=col.CARE_EVENT_SOURCE_REF_INDEX_FIELDS, unique=True, sparse=True
    )
    db.collection(col.PLANT_EVENTS).add_persistent_index(fields=["plant_instance_key", "occurred_at"])
    db.collection(col.PLANT_INSTANCES).add_persistent_index(fields=col.TENANT_KEY_ORDER_INDEX_FIELDS)
    with source_changes_suspended():
        for source in SOURCES[1:]:
            source.create(db)
    sent: list[tuple[str, dict[str, Any]]] = []
    execute = AQL.execute

    def spy(self, query, *args: Any, **kwargs: Any):
        sent.append((query, kwargs.get("bind_vars") or {}))
        return execute(self, query, *args, **kwargs)

    monkeypatch.setattr(AQL, "execute", spy)
    backfill.night()
    monkeypatch.undo()
    assert len(sent) > 20
    scans = {
        (node["collection"], query)
        for query, bind_vars in sent
        for node in db.aql.explain(query, bind_vars=bind_vars)["nodes"]
        if node["type"] == "EnumerateCollectionNode"
    }
    assert scans == set()


def test_the_day_a_plant_was_planted_is_its_first_event(db, backfill: Backfill) -> None:
    put(db, col.PLANT_INSTANCES, **plant_row("mine", planted_on=date(2020, 2, 3).isoformat()))
    backfill.plant("mine")
    (event,) = events(db)
    assert (event["event_type"], event["occurred_at"]) == ("planted", "2020-02-03T00:00:00Z")
