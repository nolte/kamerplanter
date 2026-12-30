"""#3440, #3444 — what a planting run, a phase-history entry and a plant write, and how a refused write is answered.

The driver is doubled at its boundary; that ArangoDB really refuses a changed row is measured in
``tests/integration/test_run_phase_undo_reach.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest
from arango.exceptions import AQLQueryExecuteError, DocumentUpdateError

from app.common.enums import PlantingRunStatus, PlantingRunType
from app.common.exceptions import NotFoundError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_instance import EDITABLE_FIELDS, END_FIELDS, PlantInstance
from app.domain.models.planting_run import PlantDraft, PlantingRun, PlantingRunEntry
from tests.unit.data_access.arango.test_care_profile_linked_write import _Request, _Response

BEGAN = datetime(2026, 5, 1, tzinfo=UTC)
ENDED = datetime(2026, 5, 11, tzinfo=UTC)


def _run() -> PlantingRun:
    return PlantingRun(
        _key="r1", name="Salad", run_type=PlantingRunType.MONOCULTURE, current_phase_key="ph", notes="stale"
    )


def _entry() -> PhaseHistory:
    return PhaseHistory(_key="h1", plant_instance_key="p1", phase_key="ph", entered_at=BEGAN, performance_score=80)


def _closed() -> PhaseHistory:
    return _entry().model_copy(update={"exited_at": ENDED, "actual_duration_days": 10, "transition_reason": "manual"})


# ── The run ──────────────────────────────────────────────────────────────


def test_a_field_write_names_only_its_fields() -> None:
    db = MagicMock()
    collection = db.collection.return_value
    collection.update.return_value = {"new": _run().model_dump(by_alias=True, mode="json")}
    ArangoPlantingRunRepository(db).write_fields("r1", _run(), ["name"])
    assert set(collection.update.call_args.args[0]) == {"_key", "name", "updated_at"}


@pytest.mark.parametrize("field", ["status", "current_phase_key", "current_phase_started_at"])
def test_status_and_phase_are_not_written_without_a_revision(field: str) -> None:
    db = MagicMock()
    with pytest.raises(ValueError, match=field):
        ArangoPlantingRunRepository(db).write_fields("r1", _run(), ["name", field])
    db.collection.return_value.update.assert_not_called()


def test_a_checked_write_carries_the_revision_and_its_fields() -> None:
    db = MagicMock()
    run = _run().model_copy(update={"status": PlantingRunStatus.CANCELLED})
    ArangoPlantingRunRepository(db).write_at_revision("r1", run, ["status"], revision="7")
    update = db.begin_transaction.return_value.collection.return_value.update
    row = update.call_args.args[0]
    assert {name: row[name] for name in row if name != "updated_at"} == {
        "_key": "r1",
        "_rev": "7",
        "status": "cancelled",
    }
    assert update.call_args.kwargs == {"check_rev": True}


@pytest.mark.parametrize(("gone", "error"), [("run", NotFoundError), ("entry", WriteConflictError)])
def test_a_deletion_between_read_and_write_is_no_server_error(gone: str, error: type[Exception]) -> None:
    db = MagicMock()
    missing = DocumentUpdateError(_Response(1202, "document not found"), _Request())
    update = db.begin_transaction.return_value.collection.return_value.update
    update.side_effect = [missing] if gone == "run" else [{"_key": "r1"}, missing]
    with pytest.raises(error):
        ArangoPlantingRunRepository(db).enter_phase("r1", _run(), revision="7", closed=[_closed()])
    db.begin_transaction.return_value.commit_transaction.assert_not_called()


@pytest.mark.parametrize("write", ["assign", "remove"])
def test_a_plan_of_a_run_deleted_in_between_is_not_found(write: str) -> None:
    db = MagicMock()
    db.aql.execute.side_effect = lambda *_args, **_kwargs: iter(["plan"] if write == "remove" else [])
    db.collection.return_value.update.side_effect = DocumentUpdateError(_Response(1202, "not found"), _Request())
    repo = ArangoPlantingRunRepository(db)
    repo.get_run_plants = MagicMock(return_value=[])  # type: ignore[method-assign]
    with pytest.raises(NotFoundError):
        repo.assign_nutrient_plan("r1", "plan", "u") if write == "assign" else repo.remove_nutrient_plan("r1")


def test_an_entry_deleted_in_between_is_not_found() -> None:
    db = MagicMock()
    db.collection.return_value.update.side_effect = DocumentUpdateError(_Response(1202, "not found"), _Request())
    entry = PlantingRunEntry(_key="e1", run_key="r1", species_key="sp", quantity=1, id_prefix="SAL")
    with pytest.raises(NotFoundError):
        ArangoPlantingRunRepository(db).update_entry("e1", entry)


# ── The history entry ────────────────────────────────────────────────────


def test_closing_an_entry_writes_only_what_closes_it() -> None:
    db = MagicMock()
    db.aql.execute.return_value = iter([_closed().model_dump(by_alias=True, mode="json")])
    stored = ArangoLifecycleRepository(db).update_phase_history("h1", _closed(), before=_entry())
    assert stored.exited_at == ENDED
    bound = db.aql.execute.call_args.kwargs["bind_vars"]
    assert set(bound["changed"]) == {"exited_at", "actual_duration_days", "transition_reason", "updated_at"}
    assert bound["was_open"] is True


def test_reopening_an_entry_clears_its_end() -> None:
    db = MagicMock()
    db.aql.execute.return_value = iter([_entry().model_dump(by_alias=True, mode="json")])
    reopened = _closed().model_copy(update={"exited_at": None, "actual_duration_days": None})
    ArangoLifecycleRepository(db).update_phase_history("h1", reopened, before=_closed())
    bound = db.aql.execute.call_args.kwargs["bind_vars"]
    assert {k: v for k, v in bound["changed"].items() if k != "updated_at"} == {
        "exited_at": None,
        "actual_duration_days": None,
    }
    assert bound["was_open"] is False
    # A cleared field is removed, not stored as null, like every full write of an entry.
    assert "OPTIONS {keepNull: false}" in db.aql.execute.call_args.args[0]


@pytest.mark.parametrize(("there", "error"), [(True, WriteConflictError), (False, NotFoundError)])
def test_an_entry_that_changed_or_went_is_told_apart(there: bool, error: type[Exception]) -> None:
    db = MagicMock()
    db.aql.execute.return_value = iter([])
    db.collection.return_value.get.return_value = _entry().model_dump(by_alias=True, mode="json") if there else None
    with pytest.raises(error):
        ArangoLifecycleRepository(db).update_phase_history("h1", _closed(), before=_entry())


def _transaction(*answers: list[dict]) -> tuple[MagicMock, MagicMock]:
    db = MagicMock()
    raw = db.begin_transaction.return_value
    raw.aql.execute.side_effect = [iter(answer) for answer in answers]
    return db, raw


def test_deleting_the_current_entry_and_reopening_the_one_before_is_one_transaction() -> None:
    row = _entry().model_dump(by_alias=True, mode="json")
    db, raw = _transaction([row], [row], [])
    ended = _closed().model_copy(update={"key": "h0"})
    reopened = ended.model_copy(update={"exited_at": None, "actual_duration_days": None})
    ArangoLifecycleRepository(db).delete_phase_history("h1", before=_entry(), reopened=(ended, reopened))
    removed, updated, edges = [call.kwargs["bind_vars"] for call in raw.aql.execute.call_args_list]
    assert (removed["key"], removed["was_open"]) == ("h1", True)
    assert (updated["key"], updated["was_open"], updated["changed"]["exited_at"]) == ("h0", False, None)
    assert edges == {"@edge": col.PHASE_HISTORY_EDGE, "history": f"{col.PHASE_HISTORIES}/h1"}
    raw.commit_transaction.assert_called_once()
    db.aql.execute.assert_not_called()


@pytest.mark.parametrize("changed", ["deleted", "reopened"])
def test_a_delete_is_refused_as_a_whole(changed: str) -> None:
    row = _entry().model_dump(by_alias=True, mode="json")
    db, raw = _transaction(*([[]] if changed == "deleted" else [[row], []]))
    db.collection.return_value.get.return_value = row
    with pytest.raises(WriteConflictError):
        ArangoLifecycleRepository(db).delete_phase_history("h1", before=_entry(), reopened=(_closed(), _entry()))
    raw.commit_transaction.assert_not_called()
    raw.abort_transaction.assert_called_once()


def test_a_write_write_conflict_on_an_entry_is_a_conflict() -> None:
    db = MagicMock()
    db.aql.execute.side_effect = AQLQueryExecuteError(_Response(1200, "conflict"), _Request())
    with pytest.raises(WriteConflictError) as caught:
        ArangoLifecycleRepository(db).update_phase_history("h1", _closed(), before=_entry())
    assert col.PHASE_HISTORIES in caught.value.message


# ── The entry and the phase of its plant ─────────────────────────────────


@pytest.mark.parametrize("first", [False, True], ids=["reopens-the-one-before", "was-the-only-one"])
def test_deleting_the_current_entry_writes_the_phase_of_the_plant_in_the_transaction(first: bool) -> None:
    row = _entry().model_dump(by_alias=True, mode="json")
    db, raw = _transaction(*([[row], []] if first else [[row], [row], []]))
    reopened = None if first else (_closed(), _entry())
    ArangoLifecycleRepository(db).delete_phase_history("h1", before=_entry(), reopened=reopened, plant_key="p1")
    raw.collection.assert_called_once_with(col.PLANT_INSTANCES)
    update = raw.collection.return_value.update
    position = {k: v for k, v in update.call_args.args[0].items() if k != "updated_at"}
    assert position == {
        "_key": "p1",
        "current_phase_key": None if first else "ph",
        "current_phase_started_at": None if first else BEGAN.isoformat(),
    }
    # A cleared phase is removed, not stored as null, as every other write of a plant does.
    assert update.call_args.kwargs == {"keep_none": False}
    raw.commit_transaction.assert_called_once()
    db.collection.return_value.update.assert_not_called()


def test_a_new_start_of_the_current_entry_is_the_plants_start_too() -> None:
    db, raw = _transaction([_entry().model_dump(by_alias=True, mode="json")])
    moved = _entry().model_copy(update={"entered_at": ENDED})
    ArangoLifecycleRepository(db).update_phase_history("h1", moved, before=_entry(), plant_key="p1")
    row = raw.collection.return_value.update.call_args.args[0]
    assert set(row) == {"_key", "current_phase_started_at", "updated_at"}
    assert row["current_phase_started_at"] == ENDED.isoformat()
    raw.commit_transaction.assert_called_once()


@pytest.mark.parametrize("write", ["delete", "date"])
def test_an_entry_whose_plant_is_gone_stays(write: str) -> None:
    row = _entry().model_dump(by_alias=True, mode="json")
    db, raw = _transaction([row], [])
    raw.collection.return_value.update.side_effect = DocumentUpdateError(_Response(1202, "not found"), _Request())
    repo = ArangoLifecycleRepository(db)
    with pytest.raises(NotFoundError):
        if write == "delete":
            repo.delete_phase_history("h1", before=_entry(), plant_key="p1")
        else:
            repo.update_phase_history("h1", _entry(), before=_entry(), plant_key="p1")
    raw.commit_transaction.assert_not_called()
    raw.abort_transaction.assert_called_once()


# ── The plant ────────────────────────────────────────────────────────────


def _plant(**fields: Any) -> PlantInstance:
    plant = {"instance_id": "P1", "species_key": "sp", "planted_on": date(2026, 5, 1), "tenant_key": "t"}
    return PlantInstance(**{**plant, "current_phase_key": "stale", **fields})


def _plants() -> tuple[ArangoPlantInstanceRepository, MagicMock]:
    db = MagicMock()
    db.collection.return_value.update.return_value = {"new": _plant().model_dump(by_alias=True, mode="json")}
    return ArangoPlantInstanceRepository(db), db.collection.return_value.update


@pytest.mark.parametrize("fields", [EDITABLE_FIELDS, END_FIELDS, ("photo_refs",)], ids=["edit", "end", "photos"])
def test_a_plant_write_names_only_its_fields(fields: tuple[str, ...]) -> None:
    repo, update = _plants()
    repo.write_fields("p1", _plant(), fields)
    assert set(update.call_args.args[0]) == {"_key", "updated_at", *fields}
    assert update.call_args.kwargs["keep_none"] is False


def test_the_phase_of_a_plant_is_not_written_with_other_fields() -> None:
    repo, update = _plants()
    with pytest.raises(ValueError, match="current_phase_key"):
        repo.write_fields("p1", _plant(), ["plant_name", "current_phase_key"])
    with pytest.raises(ValueError, match="plant_nme"):
        repo.write_fields("p1", _plant(), ["plant_nme"])
    update.assert_not_called()


def test_a_change_of_phase_writes_only_the_phase() -> None:
    repo, update = _plants()
    repo.write_phase("p1", _plant(plant_name="stale"))
    assert set(update.call_args.args[0]) == {
        "_key",
        "current_phase_key",
        "current_phase_started_at",
        "reversion_count",
        "updated_at",
    }


# ── The start of a run ───────────────────────────────────────────────────


def _start(raw: MagicMock, db: MagicMock) -> list[str]:
    """Two plants, one on a slot, one with a history; the run gets one too."""
    drafts = [
        PlantDraft(plant=_plant(instance_id="A", slot_key="s1"), history=_entry().model_copy(update={"key": None})),
        PlantDraft(plant=_plant(instance_id="B"), history=None),
    ]
    run = _run().model_copy(update={"tenant_key": "t", "status": PlantingRunStatus.ACTIVE})
    first = _entry().model_copy(update={"key": None, "plant_instance_key": "r1"})
    return ArangoPlantingRunRepository(db).start_with_plants(
        "r1", run, ["status"], revision="7", plants=drafts, opened=first
    )


def _recording() -> tuple[MagicMock, MagicMock, list[tuple[str, Any]]]:
    db = MagicMock()
    raw, log = db.begin_transaction.return_value, []

    def collection(name: str) -> MagicMock:
        def insert_many(rows: list[dict], **_kwargs: Any) -> list[dict]:
            log.append((name, rows))
            return [{"_key": f"{name}-{i}", "_id": f"{name}/{name}-{i}"} for i, _ in enumerate(rows)]

        double = MagicMock()
        double.update.side_effect = lambda row, **kwargs: log.append((name, row)) or row
        double.insert_many.side_effect = insert_many
        return double

    raw.collection.side_effect = collection
    return db, raw, log


def test_a_run_is_claimed_before_its_plants_are_stored() -> None:
    db, raw, log = _recording()
    assert _start(raw, db) == ["plant_instances-0", "plant_instances-1"]
    assert [name for name, _ in log] == [
        col.PLANTING_RUNS,
        col.PLANT_INSTANCES,
        col.RUN_CONTAINS,
        col.PLACED_IN,
        col.PHASE_HISTORIES,
        col.PHASE_HISTORY_EDGE,
    ]
    written = dict(log)
    assert (written[col.PLANTING_RUNS]["_rev"], written[col.PLANTING_RUNS]["status"]) == ("7", "active")
    assert [edge["_to"] for edge in written[col.RUN_CONTAINS]] == [
        "plant_instances/plant_instances-0",
        "plant_instances/plant_instances-1",
    ]
    assert [(edge["_from"], edge["_to"]) for edge in written[col.PLACED_IN]] == [
        ("plant_instances/plant_instances-0", "slots/s1")
    ]
    assert [row["plant_instance_key"] for row in written[col.PHASE_HISTORIES]] == ["plant_instances-0", "r1"]
    assert [edge["_from"] for edge in written[col.PHASE_HISTORY_EDGE]] == [
        "plant_instances/plant_instances-0",
        "plant_instances/r1",
    ]
    assert raw.aql.execute.call_args.kwargs["bind_vars"]["keys"] == ["s1"]
    raw.commit_transaction.assert_called_once()


def test_a_run_somebody_else_started_gets_no_plants() -> None:
    db, raw, log = _recording()
    runs = MagicMock()
    runs.update.side_effect = DocumentUpdateError(_Response(1200, "conflict"), _Request())
    record = raw.collection.side_effect
    raw.collection.side_effect = lambda name: runs if name == col.PLANTING_RUNS else record(name)
    with pytest.raises(WriteConflictError):
        _start(raw, db)
    assert log == []
    raw.commit_transaction.assert_not_called()
    raw.abort_transaction.assert_called_once()


@pytest.mark.parametrize("is_new", [True, False], ids=["new", "comes-back"])
def test_adopting_attaches_a_plant_again_and_does_not_double_the_edge(is_new: bool) -> None:
    db = MagicMock()
    db.aql.execute.return_value = iter([is_new])
    assert ArangoPlantingRunRepository(db).link_run_to_plant("r1", "p1") is is_new
    query = db.aql.execute.call_args.args[0]
    assert "UPSERT {_from: @run, _to: @plant}" in query and "detached_at: null" in query
    assert "RETURN OLD == null" in query
    db.collection.return_value.insert.assert_not_called()
