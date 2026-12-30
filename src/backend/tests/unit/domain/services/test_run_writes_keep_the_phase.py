"""#3440 — a write to a planting run keeps what somebody else wrote to it since it was read.

Every test lets a concurrent write commit after the service read the run and before it writes it. The doubles hold
rows with a revision, as the database does; the same interleavings run against ArangoDB in
``tests/integration/test_run_phase_undo_reach.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import PlantingRunStatus, PlantingRunType
from app.common.exceptions import DuplicateError, InvalidRunStateError, WriteConflictError
from app.domain.engines.planting_run_engine import PlantingRunEngine
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_run import PlantDraft, PlantingRun, PlantingRunEntry
from app.domain.services.phase_service import PhaseService
from app.domain.services.planting_run_service import PlantingRunService

TENANT = "t"
RUN = "run_1"
STARTED = datetime(2026, 5, 1, tzinfo=UTC)
UNDONE = {"current_phase_key": "veg", "current_phase_started_at": STARTED}


class _Runs:
    """One stored run. ``meanwhile`` is what another request writes right before the next write of the service."""

    def __init__(self, status: PlantingRunStatus = PlantingRunStatus.ACTIVE, **fields: Any) -> None:
        position = {"current_phase_key": "ripening", "current_phase_started_at": datetime(2026, 6, 1, tzinfo=UTC)}
        self.stored = PlantingRun(
            _key=RUN,
            tenant_key=TENANT,
            name="Salad",
            run_type=PlantingRunType.MONOCULTURE,
            status=status,
            **{**(position if status is not PlantingRunStatus.PLANNED else {}), **fields},
        )
        self.rev = 1
        self.meanwhile: dict[str, Any] = {}
        self.entries = [PlantingRunEntry(_key="e1", run_key=RUN, species_key="sp", quantity=2, id_prefix="SAL")]
        self.history: list[PhaseHistory] = []
        self.lost: Exception | None = None
        #: The plants of the run, the ids other plants of the tenant hold, and what the next starts are refused with.
        self.plants: list[str] = []
        self.taken: set[str] = set()
        self.refused: list[Exception] = []

    def _write(self, fields: dict[str, Any]) -> PlantingRun:
        self.stored = self.stored.model_copy(update=fields)
        self.rev += 1
        return self.stored.model_copy()

    def _somebody_else_writes(self) -> None:
        fields, self.meanwhile = self.meanwhile, {}
        if fields:
            self._write(fields)

    def get_or_raise(self, key: str) -> PlantingRun:
        return self.stored.model_copy()

    def revision(self, key: str) -> str:
        return str(self.rev)

    def update(self, key: str, run: PlantingRun) -> PlantingRun:
        """The write of the whole model the services must not use any more; as the database merges it."""
        self._somebody_else_writes()
        return self._write(run.model_dump(exclude_none=True, exclude={"key"}))

    def write_fields(self, key: str, run: PlantingRun, fields: Collection[str]) -> PlantingRun:
        self._somebody_else_writes()
        return self._write({name: getattr(run, name) for name in fields})

    def write_at_revision(
        self,
        key: str,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        closed: Sequence[PhaseHistory] = (),
        opened: PhaseHistory | None = None,
    ) -> None:
        self._somebody_else_writes()
        if revision != str(self.rev):
            raise WriteConflictError("planting_runs")
        if self.lost is not None:
            raise self.lost
        self._write({name: getattr(run, name) for name in fields})
        if opened is not None:
            self.history.append(opened)

    def start_with_plants(
        self,
        key: str,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        plants: Sequence[PlantDraft],
        opened: PhaseHistory | None = None,
    ) -> list[str]:
        """All or nothing, as the transaction of the repository is."""
        if self.refused:
            raise self.refused.pop(0)
        self.write_at_revision(key, run, fields, revision=revision, opened=opened)
        self.plants += [draft.plant.instance_id for draft in plants]
        return [draft.plant.instance_id for draft in plants]

    def get_taken_instance_ids(self, prefixes: Collection[str], *, tenant_key: str) -> set[str]:
        assert tenant_key == TENANT
        return {taken for taken in self.taken if taken.startswith(tuple(prefixes))}

    def get_entries(self, key: str) -> list[PlantingRunEntry]:
        return list(self.entries)

    def get_entry_or_raise(self, key: str) -> PlantingRunEntry:
        return self.entries[0].model_copy()

    def create_entry(self, entry: PlantingRunEntry) -> PlantingRunEntry:
        self.entries.append(entry)
        return entry

    def update_entry(self, key: str, entry: PlantingRunEntry) -> PlantingRunEntry:
        self.entries[0] = entry
        return entry

    def delete_entry(self, key: str) -> bool:
        return bool(self.entries.pop())

    def get_runs_for_plant(self, key: str, *, include_detached: bool = True) -> list[PlantingRun]:
        """``p_left`` was detached from a run that is still active; without the flag the runs it left count too."""
        former = PlantingRun(
            _key="former", tenant_key=TENANT, name="A", run_type="monoculture", status=PlantingRunStatus.ACTIVE
        )
        return [former] if key == "p_in" or (key == "p_left" and include_detached) else []

    def get_run_plants(self, key: str, include_detached: bool = False) -> list[dict[str, Any]]:
        return []

    def link_run_to_plant(self, run_key: str, plant_key: str) -> bool:
        """``p_back`` was in this run before."""
        return plant_key != "p_back"


def _service(runs: _Runs) -> PlantingRunService:
    plants, phases, engine = MagicMock(), MagicMock(), MagicMock()

    def create(plant: PlantInstance) -> PlantInstance:
        """The write of one plant after the other ``create-plants`` must not use any more."""
        runs.plants.append(plant.instance_id)
        return plant.model_copy(update={"key": plant.instance_id})

    plants.create.side_effect = create
    plants.get_by_key.side_effect = lambda key: PlantInstance(
        _key=key,
        instance_id=key,
        species_key="sp",
        planted_on=date(2026, 5, 1),
        tenant_key=TENANT,
        current_phase_key="seedling",
    )
    phases.get_lifecycle_by_species.return_value.key = "lc"
    phases.get_phases_by_lifecycle.return_value = [_growth_phase("germination")]
    phases.get_phase_by_key.side_effect = _growth_phase
    phases.create_phase_history.side_effect = runs.history.append
    engine.validate_run_type_constraints.return_value = None
    engine.id_prefix.side_effect = PlantingRunEngine.id_prefix
    engine.generate_plant_ids.side_effect = PlantingRunEngine().generate_plant_ids
    return PlantingRunService(
        run_repo=runs,  # type: ignore[arg-type]
        plant_repo=plants,
        engine=engine,
        phase_repo=phases,
        species_resolver=lambda key, *, tenant_key: None,
    )


def _growth_phase(key: str) -> Any:
    from app.domain.models.lifecycle import GrowthPhase

    return GrowthPhase(_key=key, name=key, lifecycle_key="lc", typical_duration_days=30, sequence_order=1)


# ── The phase of the run ─────────────────────────────────────────────────


def test_a_rename_keeps_an_undo_that_committed_in_between() -> None:
    runs = _Runs()
    runs.meanwhile = UNDONE
    updated = _service(runs).update_run(RUN, {"name": "Lettuce"}, tenant_key=TENANT)
    assert (updated.name, updated.current_phase_key) == ("Lettuce", "veg")
    assert (runs.stored.name, runs.stored.current_phase_key) == ("Lettuce", "veg")
    assert runs.stored.current_phase_started_at == STARTED


_ENTRY_WRITES: dict[str, Callable[[PlantingRunService], object]] = {
    "add": lambda service: service.add_entry(
        RUN, PlantingRunEntry(species_key="sp", quantity=3, id_prefix="SAL"), tenant_key=TENANT
    ),
    "update": lambda service: service.update_entry(RUN, "e1", {"quantity": 5}, tenant_key=TENANT),
    "delete": lambda service: service.delete_entry(RUN, "e1", tenant_key=TENANT),
}


@pytest.mark.parametrize(("write", "quantity"), [("add", 5), ("update", 5), ("delete", 0)])
def test_an_entry_write_does_not_take_back_the_start_of_the_run(write: str, quantity: int) -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.meanwhile = {"status": PlantingRunStatus.ACTIVE, "started_at": STARTED, **UNDONE}
    _ENTRY_WRITES[write](_service(runs))
    assert runs.stored.planned_quantity == quantity
    assert (runs.stored.status, runs.stored.current_phase_key) == (PlantingRunStatus.ACTIVE, "veg")


def test_adopting_a_plant_keeps_the_phase_and_the_count_written_in_between() -> None:
    runs = _Runs(actual_quantity=4)
    runs.meanwhile = {**UNDONE, "actual_quantity": 6}
    result = _service(runs).adopt_plants(RUN, ["p1"], tenant_key=TENANT)
    assert (result["adopted_count"], result["run_phase"]) == (1, "veg")
    assert (runs.stored.actual_quantity, runs.stored.current_phase_key) == (7, "veg")


# ── The status of the run ────────────────────────────────────────────────


def test_adopting_a_plant_does_not_reopen_a_run_that_ended_in_between() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.meanwhile = {"status": PlantingRunStatus.CANCELLED}
    with pytest.raises(InvalidRunStateError):
        _service(runs).adopt_plants(RUN, ["p1"], tenant_key=TENANT)
    assert runs.stored.status == PlantingRunStatus.CANCELLED


def test_ending_a_run_keeps_the_end_written_in_between() -> None:
    runs = _Runs()
    runs.meanwhile = {"status": PlantingRunStatus.COMPLETED, "completed_at": STARTED}
    with pytest.raises(InvalidRunStateError):
        _service(runs).batch_remove(RUN, tenant_key=TENANT)
    assert (runs.stored.status, runs.stored.completed_at) == (PlantingRunStatus.COMPLETED, STARTED)


def test_ending_a_run_keeps_an_undo_that_committed_in_between() -> None:
    runs = _Runs()
    runs.meanwhile = UNDONE
    assert _service(runs).batch_remove(RUN, tenant_key=TENANT)["final_status"] == "cancelled"
    assert (runs.stored.status, runs.stored.current_phase_key) == (PlantingRunStatus.CANCELLED, "veg")


# ── The start of the run ─────────────────────────────────────────────────


def test_a_run_starts_together_with_its_first_history_entry() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.meanwhile = {"name": "Lettuce"}
    _service(runs).create_plants(RUN, tenant_key=TENANT)
    assert (runs.stored.status, runs.stored.name) == (PlantingRunStatus.ACTIVE, "Lettuce")
    assert (runs.stored.current_phase_key, runs.stored.actual_quantity) == ("germination", 2)
    (entry,) = [entry for entry in runs.history if entry.plant_instance_key == RUN]
    assert (entry.phase_key, entry.entered_at) == ("germination", runs.stored.current_phase_started_at)


def test_a_run_whose_start_is_lost_stays_planned_without_plants() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    service = _service(runs)
    runs.lost = RuntimeError("write lost")

    def create(entry: PhaseHistory) -> None:
        if entry.plant_instance_key == RUN:
            raise RuntimeError("write lost")

    service._phase_repo.create_phase_history.side_effect = create  # type: ignore[union-attr]
    with pytest.raises(RuntimeError, match="write lost"):
        service.create_plants(RUN, tenant_key=TENANT)
    assert runs.stored.status == PlantingRunStatus.PLANNED
    assert runs.stored.current_phase_key is None
    assert runs.plants == []

    runs.lost = None
    assert service.create_plants(RUN, tenant_key=TENANT)["created_count"] == 2
    assert (len(runs.plants), runs.stored.status) == (2, PlantingRunStatus.ACTIVE)


def test_plants_for_a_run_that_started_in_between_are_refused_and_not_stored() -> None:
    """The second of two requests: the first one's plants are the run's plants (#3444)."""
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.meanwhile = {"status": PlantingRunStatus.ACTIVE, "started_at": STARTED, "actual_quantity": 1, **UNDONE}
    with pytest.raises(InvalidRunStateError):
        _service(runs).create_plants(RUN, tenant_key=TENANT)
    assert (runs.stored.actual_quantity, runs.stored.current_phase_key) == (1, "veg")
    assert runs.stored.started_at == STARTED
    assert (runs.plants, runs.history) == ([], [])


def test_an_id_another_planting_took_in_between_is_numbered_past() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    service = _service(runs)
    numbered = service._engine.generate_plant_ids.side_effect

    def taken_after_the_first_read(*args: Any) -> Any:
        ids = numbered(*args)
        if not runs.taken:
            runs.taken = {"LOC_SAL_01"}
            runs.refused = [DuplicateError("PlantInstance", "instance_id", "LOC_SAL_01")]
        return ids

    service._engine.generate_plant_ids.side_effect = taken_after_the_first_read  # type: ignore[method-assign]
    assert service.create_plants(RUN, tenant_key=TENANT)["instance_ids"] == ["LOC_SAL_02", "LOC_SAL_03"]


def test_a_start_that_is_refused_every_time_ends_with_the_conflict() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.refused = [WriteConflictError("planting_runs") for _ in range(3)]
    with pytest.raises(WriteConflictError):
        _service(runs).create_plants(RUN, tenant_key=TENANT)
    assert (runs.refused, runs.plants, runs.stored.status) == ([], [], PlantingRunStatus.PLANNED)


def test_a_second_run_without_a_location_numbers_past_the_first() -> None:
    runs = _Runs(PlantingRunStatus.PLANNED)
    runs.taken = {"LOC_SAL_01", "LOC_SAL_02", "LOC_SALT_03", "bed_SAL_03"}
    assert _service(runs).create_plants(RUN, tenant_key=TENANT)["instance_ids"] == ["LOC_SAL_03", "LOC_SAL_04"]


# ── Adopting a plant that left another run ───────────────────────────────


def test_a_plant_detached_from_an_active_run_can_be_adopted() -> None:
    runs = _Runs(actual_quantity=0)
    result = _service(runs).adopt_plants(RUN, ["p_left", "p_in"], tenant_key=TENANT)
    assert result["adopted_keys"] == ["p_left"]
    assert result["skipped"] == [{"plant_key": "p_in", "reason": "Already in an active run"}]


def test_a_run_that_keeps_changing_answers_a_conflict() -> None:
    runs = _Runs()
    runs.write_at_revision = MagicMock(side_effect=WriteConflictError("planting_runs"))  # type: ignore[method-assign]
    with pytest.raises(WriteConflictError):
        _service(runs).batch_remove(RUN, tenant_key=TENANT)
    assert runs.stored.status == PlantingRunStatus.ACTIVE


def test_a_refused_detach_leaves_the_plant_in_the_run() -> None:
    """The phase of the plant changed in between: the request ends with 409 and can be repeated."""
    runs = _Runs()
    runs.get_run_plants = MagicMock(return_value=[{"_key": "p1"}])  # type: ignore[method-assign]
    runs.detach_plant = MagicMock()  # type: ignore[attr-defined]
    service = _service(runs)
    phases: Any = service._phase_repo
    phases.get_phase_history.return_value = [
        PhaseHistory(_key="h1", plant_instance_key="p1", phase_key="seedling", entered_at=STARTED)
    ]
    phases.update_phase_history.side_effect = WriteConflictError("phase_histories")
    with pytest.raises(WriteConflictError):
        service.detach_plant(RUN, "p1", "sold", tenant_key=TENANT)
    runs.detach_plant.assert_not_called()  # type: ignore[attr-defined]


def test_a_plant_that_comes_back_to_its_run_is_not_counted_again() -> None:
    runs = _Runs(actual_quantity=2)
    result = _service(runs).adopt_plants(RUN, ["p_back", "p1"], tenant_key=TENANT)
    assert result["adopted_keys"] == ["p_back", "p1"]
    assert runs.stored.actual_quantity == 3


# ── Deleting the current phase of a plant ────────────────────────────────


class _Histories:
    """The entries of one plant. ``meanwhile`` is a phase change that commits after the entries were read."""

    def __init__(self) -> None:
        ended = {"exited_at": datetime(2026, 6, 1, tzinfo=UTC), "actual_duration_days": 31}
        self.stored = {
            "y": PhaseHistory(_key="y", plant_instance_key="p1", phase_key="veg", entered_at=STARTED, **ended),
            "x": self._open("x", "ripening"),
        }
        self.meanwhile = True

    @staticmethod
    def _open(key: str, phase: str) -> PhaseHistory:
        return PhaseHistory(
            _key=key, plant_instance_key="p1", phase_key=phase, entered_at=datetime(2026, 6, 1, tzinfo=UTC)
        )

    def get_phase_history(self, plant_key: str) -> list[PhaseHistory]:
        read = [self.stored[key].model_copy() for key in ("y", "x")]
        if self.meanwhile:
            self.stored["x"] = self.stored["x"].model_copy(update={"exited_at": datetime(2026, 7, 1, tzinfo=UTC)})
            self.stored["z"] = self._open("z", "senescence")
        return read

    def _check(self, before: PhaseHistory) -> None:
        if (self.stored[before.key or ""].exited_at is None) != (before.exited_at is None):
            raise WriteConflictError("phase_histories")

    def update_phase_history(
        self, key: str, history: PhaseHistory, *, before: PhaseHistory, plant_key: str | None = None
    ) -> PhaseHistory:
        self._check(before)
        self.stored[key] = history.model_copy()
        return history

    def delete_phase_history(
        self,
        key: str,
        *,
        before: PhaseHistory | None = None,
        reopened: tuple[PhaseHistory, PhaseHistory] | None = None,
        plant_key: str | None = None,
    ) -> None:
        self.plant_key = plant_key
        if before is not None:
            self._check(before)
        if reopened is not None:
            self.update_phase_history(reopened[1].key or "", reopened[1], before=reopened[0])
        del self.stored[key]


def _delete_current(histories: _Histories) -> MagicMock:
    plants = MagicMock()
    plants.get_or_raise.return_value = PlantInstance(
        _key="p1",
        instance_id="p1",
        species_key="sp",
        planted_on=date(2026, 5, 1),
        tenant_key=TENANT,
        current_phase_key="ripening",
    )
    PhaseService(histories, plants).delete_phase_history("p1", "x", tenant_key=TENANT)  # type: ignore[arg-type]
    return plants


def test_deleting_an_entry_a_phase_change_closed_in_between_is_refused() -> None:
    histories = _Histories()
    with pytest.raises(WriteConflictError):
        _delete_current(histories)
    assert sorted(histories.stored) == ["x", "y", "z"]
    assert [key for key, entry in histories.stored.items() if entry.exited_at is None] == ["z"]


def test_deleting_the_current_entry_reopens_the_one_before() -> None:
    histories = _Histories()
    histories.meanwhile = False
    plants = _delete_current(histories)
    assert [(key, entry.exited_at) for key, entry in histories.stored.items()] == [("y", None)]
    # The repository writes the phase of the plant with it (`test_run_and_history_checked_writes.py`).
    assert histories.plant_key == "p1"
    plants.update.assert_not_called()
    plants.write_phase.assert_not_called()
