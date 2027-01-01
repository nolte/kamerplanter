"""#3444 — a write to a plant keeps the phase somebody else gave it since it was read.

Every test lets the undo of a run's phase change commit after the service read the plant and before it writes it.
The same interleavings run against ArangoDB in ``tests/integration/test_run_phase_undo_reach.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import PlantingRunStatus, PlantingRunType, TerminationType
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_instance import EDITABLE_FIELDS, END_FIELDS, PHASE_FIELDS, PlantInstance
from app.domain.models.planting_run import PlantingRun
from app.domain.models.site import Location, Site, Slot
from app.domain.services.phase_service import PhaseService
from app.domain.services.plant_instance_service import PlantInstanceService
from app.domain.services.plant_photo_service import PlantPhotoService
from app.domain.services.planting_run_service import PlantingRunService
from tests.support.run_rows import run_row

TENANT = "t"
STARTED = datetime(2026, 5, 1, tzinfo=UTC)
RIPENED = datetime(2026, 6, 1, tzinfo=UTC)
UNDONE = {"current_phase_key": "veg", "current_phase_started_at": STARTED}


class _Plants:
    """One stored plant. The undo commits right before the first write of the service."""

    def __init__(self) -> None:
        self.stored = PlantInstance(
            _key="p1",
            instance_id="P1",
            species_key="sp",
            planted_on=date(2026, 5, 1),
            tenant_key=TENANT,
            site_key="s1",
            location_key="bed",
            slot_key="slot_1",
            photo_refs=["a1", "a2"],
            cover_photo_ref="a1",
            current_phase_key="ripening",
            current_phase_started_at=RIPENED,
        )
        self.undone = False
        self.writes: list[tuple[str, ...]] = []

    def _write(self, plant: PlantInstance, fields: Collection[str]) -> PlantInstance:
        if not self.undone:
            self.undone = True
            self.stored = self.stored.model_copy(update=UNDONE)
        self.writes.append(tuple(fields))
        self.stored = self.stored.model_copy(update={name: getattr(plant, name) for name in fields})
        return self.stored.model_copy(deep=True)

    def get_by_key(self, key: str) -> PlantInstance:
        return self.stored.model_copy(deep=True)

    get_or_raise = get_by_key

    def get_active_by_slot(self, slot_key: str, *, tenant_key: str) -> list[PlantInstance]:
        return [self.stored] if self.stored.slot_key == slot_key and self.stored.removed_on is None else []

    def update(self, key: str, plant: PlantInstance) -> PlantInstance:
        """The write of the whole model the services must not use any more."""
        return self._write(plant, PlantInstance.model_fields.keys())

    def write_fields(self, key: str, plant: PlantInstance, fields: Collection[str]) -> PlantInstance:
        assert not set(PHASE_FIELDS).intersection(fields)
        return self._write(plant, fields)

    def write_phase(self, key: str, plant: PlantInstance) -> PlantInstance:
        return self._write(plant, PHASE_FIELDS)


def _sites() -> MagicMock:
    sites = MagicMock()
    sites.get_site_by_key.side_effect = lambda key: Site(_key=key, tenant_key=TENANT, name=key, type="outdoor")
    sites.get_location_by_key.side_effect = lambda key: Location(_key=key, site_key="s1", name=key, area_m2=1.0)
    slots = {
        "slot_1": Slot(_key="slot_1", slot_id="BED_1", location_key="bed"),
        "slot_2": Slot(_key="slot_2", slot_id="BED2_1", location_key="bed2"),
    }
    sites.get_slot_by_key.side_effect = slots.get
    sites.get_slots_by_location.side_effect = lambda key: [s for s in slots.values() if s.location_key == key]
    return sites


def _histories() -> MagicMock:
    phases = MagicMock()
    phases.get_phase_history.side_effect = lambda key: [
        PhaseHistory(_key="h1", plant_instance_key=key, phase_key="veg", entered_at=STARTED, exited_at=RIPENED),
        PhaseHistory(_key="h2", plant_instance_key=key, phase_key="ripening", entered_at=RIPENED),
    ]
    phases.update_phase_history.side_effect = lambda _key, history, **_kwargs: history
    return phases


def _plant_service(plants: _Plants, **kwargs: Any) -> PlantInstanceService:
    return PlantInstanceService(plants, _sites(), MagicMock(), MagicMock(), **kwargs)  # type: ignore[arg-type]


def _run_service(plants: _Plants, phases: MagicMock | None = None) -> PlantingRunService:
    runs = MagicMock()
    run = PlantingRun(
        _key="r1",
        tenant_key=TENANT,
        name="Salad",
        run_type=PlantingRunType.MONOCULTURE,
        status=PlantingRunStatus.ACTIVE,
        location_key="bed",
    )
    runs.get_or_raise.side_effect = runs.get_by_key.side_effect = lambda key: run.model_copy()
    runs.get_run_plants.side_effect = lambda key, include_detached=False: [run_row("p1", TENANT, slot_key="slot_1")]
    return PlantingRunService(
        run_repo=runs,
        plant_repo=plants,  # type: ignore[arg-type]
        engine=MagicMock(),
        site_repo=_sites(),
        phase_repo=phases,
    )


def _photos(plants: _Plants) -> PlantPhotoService:
    return PlantPhotoService(plants, MagicMock(), MagicMock(), MagicMock())  # type: ignore[arg-type]


def _edit(plants: _Plants) -> None:
    changed = plants.get_by_key("p1")
    changed.plant_name = "Lettuce"
    _plant_service(plants).update_plant("p1", changed, tenant_key=TENANT)


def _die(plants: _Plants) -> None:
    # ``remove_plant`` hands a plant that died to ``terminate``, which stores its end in the same way.
    engine = PhaseTransitionEngine(_histories(), plants)  # type: ignore[arg-type]
    engine.terminate("p1", TerminationType.DIED)


_WRITES: dict[str, tuple[Callable[[_Plants], object], dict[str, Any]]] = {
    "edit": (_edit, {"plant_name": "Lettuce"}),
    "remove": (lambda plants: _plant_service(plants).remove_plant("p1", tenant_key=TENANT), {}),
    "die": (_die, {"termination_type": TerminationType.DIED}),
    "move-with-the-run": (
        lambda plants: _run_service(plants)._reassign_plant_slots("r1", "bed2", tenant_key=TENANT),
        {"location_key": "bed2", "slot_key": "slot_2"},
    ),
    "end-with-the-run": (lambda plants: _run_service(plants).batch_remove("r1", tenant_key=TENANT), {}),
    "cover-photo": (lambda plants: _photos(plants).set_cover("p1", "a2", tenant_key=TENANT), {"cover_photo_ref": "a2"}),
}


@pytest.mark.parametrize("write", _WRITES)
def test_a_plant_write_keeps_an_undo_that_committed_in_between(write: str) -> None:
    plants = _Plants()
    act, expected = _WRITES[write]
    act(plants)
    assert plants.undone, "the interleaving was never reached"
    assert {name: getattr(plants.stored, name) for name in UNDONE} == UNDONE
    assert {name: getattr(plants.stored, name) for name in expected} == expected
    if write in ("remove", "die", "end-with-the-run"):
        assert plants.stored.removed_on is not None


def test_an_edit_stores_only_what_it_changes() -> None:
    plants = _Plants()
    _edit(plants)
    assert plants.writes == [("plant_name",)]


def test_an_edit_that_names_its_fields_leaves_the_others_to_whoever_wrote_them() -> None:
    """``PATCH``: a field the request did not name came from an earlier read and may be out of date."""
    plants = _Plants()
    patched = plants.get_by_key("p1")
    patched.plant_name = "Lettuce"
    plants.stored = plants.stored.model_copy(update={"container_volume_liters": 11.0})
    _plant_service(plants).update_plant("p1", patched, tenant_key=TENANT, fields=["plant_name"])
    assert (plants.stored.plant_name, plants.stored.container_volume_liters) == ("Lettuce", 11.0)


_HISTORY_WRITES: dict[str, Callable[[_Plants, MagicMock], object]] = {
    "delete": lambda plants, phases: PhaseService(phases, plants).delete_phase_history(  # type: ignore[arg-type]
        "p1", "h2", tenant_key=TENANT
    ),
    "date": lambda plants, phases: PhaseService(phases, plants).update_phase_history_dates(  # type: ignore[arg-type]
        "p1", "h2", datetime(2026, 6, 3, tzinfo=UTC), None, tenant_key=TENANT
    ),
    "dates-of-the-run": lambda plants, phases: _run_service(plants, phases).batch_update_phase_dates(
        "r1", "ripening", datetime(2026, 6, 3, tzinfo=UTC), tenant_key=TENANT
    ),
}


@pytest.mark.parametrize("write", _HISTORY_WRITES)
def test_the_history_and_the_phase_of_the_plant_are_one_write(write: str) -> None:
    """The plant goes along to the repository, which stores both in one transaction; no second write follows."""
    plants, phases = _Plants(), _histories()
    _HISTORY_WRITES[write](plants, phases)
    assert plants.writes == []
    call = (phases.delete_phase_history if write == "delete" else phases.update_phase_history).call_args
    assert call.kwargs["plant_key"] == "p1"


def test_an_entry_that_is_not_the_current_one_leaves_the_plant_alone() -> None:
    plants, phases = _Plants(), _histories()
    PhaseService(phases, plants).delete_phase_history("p1", "h1", tenant_key=TENANT)  # type: ignore[arg-type]
    assert plants.writes == []
    assert phases.delete_phase_history.call_args.kwargs["plant_key"] is None


def test_the_field_groups_of_a_plant_do_not_overlap() -> None:
    groups = [set(PHASE_FIELDS), set(END_FIELDS), set(EDITABLE_FIELDS)]
    assert sum(map(len, groups)) == len(set.union(*groups))
    assert set.union(*groups) <= PlantInstance.model_fields.keys()
