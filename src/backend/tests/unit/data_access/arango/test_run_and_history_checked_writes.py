"""#3440 — what a planting run and a phase-history entry write, and how a refused write is answered.

The driver is doubled at its boundary; that ArangoDB really refuses a changed row is measured in
``tests/integration/test_run_phase_undo_reach.py``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from arango.exceptions import AQLQueryExecuteError, DocumentUpdateError

from app.common.enums import PlantingRunStatus, PlantingRunType
from app.common.exceptions import NotFoundError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.domain.models.phase import PhaseHistory
from app.domain.models.planting_run import PlantingRun, PlantingRunEntry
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
