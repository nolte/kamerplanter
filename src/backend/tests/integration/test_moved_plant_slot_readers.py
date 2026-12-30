"""#2774 — a plant that moved to another slot stands only on its new one, for every "currently on the slot" reader.

``ArangoPlantInstanceRepository.update`` adds the ``placed_in`` edge to a moved plant's new slot and keeps the edge to
the slot it left - that edge is the old slot's crop-rotation history (#2948). Measured here against a real ArangoDB,
with the moved state produced the way production produces it (``create`` on slot A, then ``update`` with slot B, so
both edges exist): sowing and thinning the old slot are not refused, the old slot has no occupant, the bed listing and
the bed clearing see the plant only in its new bed, the sown-slot read lists the old slot, and the slot of a plant is
its new one. A run relocation through ``PlantingRunService.update_run`` leaves the old bed's readers empty. A plant
moved before #2948 - its ``slot_key`` names the new slot, its only edge the old one - is found on its new slot by
every reader, which is why the readers select by ``slot_key`` and not through the edge.

Every "not there" assertion is paired with the control through the same reader: the plant on its new slot, or a
plant that never moved.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from arango import ArangoClient

from app.common.datetimes import today_utc
from app.common.enums import ApplicationMethod, PlantingRunStatus, PlantingRunType
from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.plant_state_repository import ArangoPlantStateRepository
from app.data_access.arango.planting_reservation_repository import ArangoPlantingReservationRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.data_access.arango.watering_repository import ArangoWateringRepository
from app.domain.engines.planting_run_engine import PlantingRunEngine
from app.domain.models.care_event import CareEvent
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_reservation import ClearBedWrite, SlotThinningWrite
from app.domain.models.planting_run import PlantingRun
from app.domain.models.watering_event import WateringEvent
from app.domain.services.planting_run_service import PlantingRunService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("moved_plant_slot_readers")
A = "ten_a"
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)
SOWN_AT = date(2026, 10, 1)


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    # The production schema, graph and indexes.
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)
    client.close()


def _location(key: str, name: str) -> dict[str, Any]:
    return {"_key": key, "site_key": "site_a", "name": name, "location_type_key": "bed", "area_m2": 2.0}


@pytest.fixture
def db(database):
    for entry in database.collections():
        if not entry["system"]:
            database.collection(entry["name"]).truncate()
    database.collection(col.SITES).insert(
        {"_key": "site_a", "tenant_key": A, "name": "A", "type": "outdoor", "total_area_m2": 0.0, "timezone": "UTC"}
    )
    database.collection(col.LOCATIONS).insert(_location("bed", "Bed 1"))
    database.collection(col.LOCATIONS).insert(_location("bed2", "Bed 2"))
    return database


@pytest.fixture
def plants(db) -> ArangoPlantInstanceRepository:
    return ArangoPlantInstanceRepository(db)


@pytest.fixture
def repo(db) -> ArangoPlantingReservationRepository:
    return ArangoPlantingReservationRepository(db)


def make_slot(db, key: str, location: str = "bed", role: str = "position", **fields: Any) -> str:
    db.collection(col.SLOTS).insert(
        {
            "_key": key,
            "slot_id": f"{location.upper()}_{key.upper()}",
            "location_key": location,
            "slot_role": role,
            "capacity_plants": 1,
            "currently_occupied": False,
            "archived_at": None,
            **fields,
        }
    )
    db.collection(col.HAS_SLOT).insert({"_from": f"locations/{location}", "_to": f"slots/{key}"})
    return key


def make_run(db, key: str, status: str = "active", location: str = "bed") -> str:
    db.collection(col.PLANTING_RUNS).insert(
        {
            "_key": key,
            "tenant_key": A,
            "name": key,
            "run_type": "monoculture",
            "status": status,
            "location_key": location,
        }
    )
    return key


def reserve(db, run: str, slot: str, entry: str = "e1") -> None:
    db.collection(col.RUN_PLANNED_AT).insert(
        {
            "_from": f"planting_runs/{run}",
            "_to": f"slots/{slot}",
            "entry_key": entry,
            "planned_species_key": "sp",
            "sequence": 1,
            "planned_from": (today_utc() - timedelta(days=30)).isoformat(),
            "planned_until": None,
        }
    )


def place(plants: ArangoPlantInstanceRepository, name: str, slot: str, location: str = "bed") -> str:
    """A plant created on ``slot`` the way the plant router creates it: ``create`` writes the ``placed_in`` edge."""
    created = plants.create(
        PlantInstance(
            tenant_key=A,
            instance_id=f"ID_{name}",
            species_key="sp",
            planted_on=date(2026, 5, 1),
            site_key="site_a",
            location_key=location,
            slot_key=slot,
        )
    )
    assert created.key is not None
    return created.key


def move(plants: ArangoPlantInstanceRepository, key: str, slot: str | None, location: str | None = None) -> None:
    """Move a plant the way ``PUT``/``PATCH`` and the run relocation do: ``write_fields`` keeps the old edge (#2948)."""
    plant = plants.get_by_key(key)
    assert plant is not None
    plant.slot_key = slot
    if location is not None:
        plant.location_key = location
    plants.write_fields(key, plant, ("slot_key", "location_key"))


def edge_targets(db, plant_key: str) -> list[str]:
    return sorted(e["_to"] for e in db.collection(col.PLACED_IN).find({"_from": f"plant_instances/{plant_key}"}))


def event(category: str, location: str = "bed") -> CareEvent:
    return CareEvent(
        tenant_key=A,
        site_key="site_a",
        location_key=location,
        category=category,
        summary=category,
        performed_at=NOW,
        trigger="system",
    )


def test_the_moved_state_keeps_both_edges(db, plants) -> None:
    """The precondition every test below relies on: production leaves the edge to the slot the plant left."""
    make_slot(db, "s1")
    make_slot(db, "t1", location="bed2")
    pi = place(plants, "pi", "s1")

    move(plants, pi, "t1", "bed2")

    assert edge_targets(db, pi) == ["slots/s1", "slots/t1"]
    moved = plants.get_by_key(pi)
    assert moved is not None and moved.slot_key == "t1"


class TestSowing:
    def test_the_slot_a_plant_left_can_be_sown(self, db, plants, repo) -> None:
        make_slot(db, "row1", role="row")
        make_slot(db, "row2", role="row")
        pi = place(plants, "pi", "row1")
        move(plants, pi, "row2")

        assert repo.mark_slot_sown("bed", "row1", sown_at=SOWN_AT, tenant_key=A)
        assert db.collection(col.SLOTS).get("row1")["sown_at"] == SOWN_AT.isoformat()
        # control: the slot the plant stands in now is still refused
        assert not repo.mark_slot_sown("bed", "row2", sown_at=SOWN_AT, tenant_key=A)
        assert db.collection(col.SLOTS).get("row2").get("sown_at") is None


class TestThinning:
    def arrange(self, db, plants) -> str:
        make_slot(db, "row1", role="row", sown_at=SOWN_AT.isoformat())
        make_slot(db, "row2", role="row")
        make_run(db, "run_a", status="planned")
        reserve(db, "run_a", "row1")
        return place(plants, "pi", "row1")

    def write(self) -> SlotThinningWrite:
        return SlotThinningWrite(
            location_key="bed",
            slot_key="row1",
            sown_at=SOWN_AT,
            run_key="run_a",
            entry_key="e1",
            tenant_key=A,
            plants=[],
            event=event("thinning"),
            phase_started_at=NOW,
            activate_run=False,
        )

    def test_the_slot_a_plant_left_is_thinned(self, db, plants, repo) -> None:
        pi = self.arrange(db, plants)
        move(plants, pi, "row2")

        repo.thin_sown_slot(self.write())

        stored = db.collection(col.SLOTS).get("row1")
        assert (stored.get("sown_at"), stored["currently_occupied"]) == (None, True)

    def test_a_plant_still_standing_in_the_slot_refuses_the_thinning(self, db, plants, repo) -> None:
        self.arrange(db, plants)

        with pytest.raises(WriteConflictError):
            repo.thin_sown_slot(self.write())

        assert db.collection(col.SLOTS).get("row1")["sown_at"] == SOWN_AT.isoformat()


class TestActivePlantsIn:
    def test_a_moved_plant_occupies_only_its_new_slot(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        move(plants, pi, "t1", "bed2")

        assert repo.active_plants_in(["s1"], tenant_key=A) == []
        (occupant,) = repo.active_plants_in(["s1", "t1"], tenant_key=A)
        assert (occupant.slot_key, occupant.plant_key) == ("t1", pi)


class TestListPlantings:
    def test_the_old_bed_does_not_list_a_moved_plant_and_the_new_one_lists_it_once(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "s2")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        stay = place(plants, "pi_stay", "s2")
        move(plants, pi, "t1", "bed2")

        old_bed = repo.list_plantings("bed", tenant_key=A, state=None, year=None)
        new_bed = repo.list_plantings("bed2", tenant_key=A, state=None, year=None)

        assert [(r.plant_key, r.slot_key) for r in old_bed] == [(stay, "s2")]
        assert [(r.plant_key, r.slot_key) for r in new_bed] == [(pi, "t1")]


class TestClearBed:
    def arrange(self, db, plants) -> tuple[str, str]:
        make_slot(db, "s1")
        make_slot(db, "s2")
        make_slot(db, "t1", location="bed2")
        moved = place(plants, "pi_moved", "s1")
        stay = place(plants, "pi_stay", "s2")
        move(plants, moved, "t1", "bed2")
        return moved, stay

    def write(self, location: str) -> ClearBedWrite:
        return ClearBedWrite(
            location_key=location,
            tenant_key=A,
            termination_type="senesced",
            removed_on=date(2026, 11, 13),
            event=event("clearing", location),
        )

    def test_clearing_the_old_bed_does_not_remove_a_plant_that_moved_away(self, db, plants, repo) -> None:
        moved, stay = self.arrange(db, plants)

        outcome = repo.clear_bed(self.write("bed"))

        assert outcome.removed_plant_keys == [stay]
        assert db.collection(col.PLANT_INSTANCES).get(moved).get("removed_on") is None
        assert db.collection(col.PLANT_INSTANCES).get(stay)["removed_on"] == "2026-11-13"

    def test_clearing_the_new_bed_removes_it(self, db, plants, repo) -> None:
        moved, stay = self.arrange(db, plants)

        outcome = repo.clear_bed(self.write("bed2"))

        assert outcome.removed_plant_keys == [moved]
        assert db.collection(col.PLANT_INSTANCES).get(moved)["removed_on"] == "2026-11-13"
        assert db.collection(col.PLANT_INSTANCES).get(stay).get("removed_on") is None


class TestSownSlots:
    def test_the_sown_slot_a_plant_left_is_listed_and_its_new_one_is_not(self, db, plants) -> None:
        make_slot(db, "row1", role="row", sown_at=SOWN_AT.isoformat())
        make_slot(db, "row2", role="row", sown_at=SOWN_AT.isoformat())
        make_run(db, "run_a", status="planned")
        reserve(db, "run_a", "row1")
        reserve(db, "run_a", "row2")
        pi = place(plants, "pi", "row1")
        move(plants, pi, "row2")

        sown = ArangoPlantStateRepository(db).list_sown_slots("bed", tenant_key=A)

        assert [s.slot_key for s in sown] == ["row1"]


class TestSlotForPlant:
    def test_the_slot_of_a_moved_plant_is_its_new_one(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        move(plants, pi, "t1", "bed2")

        slot = ArangoSiteRepository(db).get_slot_for_plant(pi, tenant_key=A)

        assert slot is not None and slot.key == "t1"

    def test_a_plant_that_never_moved_keeps_its_slot(self, db, plants) -> None:
        make_slot(db, "s1")
        pi = place(plants, "pi", "s1")

        slot = ArangoSiteRepository(db).get_slot_for_plant(pi, tenant_key=A)

        assert slot is not None and slot.key == "s1"

    def test_a_plant_taken_off_every_slot_has_none(self, db, plants) -> None:
        make_slot(db, "s1")
        pi = place(plants, "pi", "s1")
        move(plants, pi, None)

        assert ArangoSiteRepository(db).get_slot_for_plant(pi, tenant_key=A) is None


class TestRunRelocation:
    """A run moved to another bed (``update_run`` → ``_reassign_plant_slots``) leaves nothing in the old bed."""

    def arrange(self, db, plants) -> tuple[PlantingRunService, str, list[str]]:
        for slot in ("s1", "s2"):
            make_slot(db, slot, currently_occupied=True)
        for slot in ("t1", "t2"):
            make_slot(db, slot, location="bed2")
        run_repo = ArangoPlantingRunRepository(db)
        run = run_repo.create(
            PlantingRun(
                tenant_key=A,
                name="Lettuce",
                run_type=PlantingRunType.MONOCULTURE,
                status=PlantingRunStatus.ACTIVE,
                location_key="bed",
            )
        )
        run_key = run.key or ""
        keys = []
        for name, slot in (("pi_1", "s1"), ("pi_2", "s2")):
            key = place(plants, name, slot)
            keys.append(key)
            db.collection(col.RUN_CONTAINS).insert(
                {"_from": f"planting_runs/{run_key}", "_to": f"plant_instances/{key}"}
            )
        service = PlantingRunService(run_repo, plants, PlantingRunEngine(), site_repo=ArangoSiteRepository(db))
        return service, run_key, keys

    def test_the_old_beds_readers_no_longer_see_the_plants(self, db, plants, repo) -> None:
        service, run_key, keys = self.arrange(db, plants)

        service.update_run(run_key, {"location_key": "bed2"}, tenant_key=A)

        slot_of = {}
        for key in keys:
            plant = plants.get_by_key(key)
            assert plant is not None
            slot_of[key] = plant.slot_key
        assert sorted(slot_of.values()) == ["t1", "t2"]
        # the old slot keeps the edge: it is its crop-rotation history
        assert all(f"slots/{old}" in edge_targets(db, key) for key, old in zip(keys, ("s1", "s2"), strict=True))
        # the old bed: no occupant, no listed plant, the slots free, nothing for a clearing to remove
        assert repo.active_plants_in(["s1", "s2"], tenant_key=A) == []
        assert plants.get_active_by_slot("s1", tenant_key=A) == []
        assert [r.plant_key for r in repo.list_plantings("bed", tenant_key=A, state=None, year=None)] == []
        assert all(not db.collection(col.SLOTS).get(k)["currently_occupied"] for k in ("s1", "s2"))
        cleared = repo.clear_bed(
            ClearBedWrite(
                location_key="bed",
                tenant_key=A,
                termination_type="senesced",
                removed_on=date(2026, 11, 13),
                event=event("clearing"),
            )
        )
        assert cleared.removed_plant_keys == []
        assert all(db.collection(col.PLANT_INSTANCES).get(k).get("removed_on") is None for k in keys)
        # control: the new bed sees both, each on the slot it names
        occupants = repo.active_plants_in(["t1", "t2"], tenant_key=A)
        assert sorted((a.slot_key, a.plant_key) for a in occupants) == sorted((s, k) for k, s in slot_of.items())
        listed = repo.list_plantings("bed2", tenant_key=A, state=None, year=None)
        assert sorted(r.plant_key for r in listed) == sorted(keys)


def legacy_move(db, key: str, slot: str, location: str | None = None) -> None:
    """The state a plant moved before #2948 is left in: its ``slot_key`` names the new slot, its only ``placed_in``
    edge still points at the old one - ``update`` did not write an edge then. Written directly, not through
    ``update``, because no production path produces it any more."""
    fields: dict[str, Any] = {"_key": key, "slot_key": slot}
    if location is not None:
        fields["location_key"] = location
    db.collection(col.PLANT_INSTANCES).update(fields)


class TestLegacyMovedBeforeTheEdgeFix:
    """A plant moved before #2948 (``slot_key`` = new slot, edge only to the old one) stands on its new slot."""

    def test_the_precondition_is_the_pre_2948_state(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")

        legacy_move(db, pi, "t1", "bed2")

        assert edge_targets(db, pi) == ["slots/s1"]
        moved = plants.get_by_key(pi)
        assert moved is not None and moved.slot_key == "t1"

    def test_its_slot_cannot_be_sown_and_the_slot_it_left_can(self, db, plants, repo) -> None:
        make_slot(db, "row1", role="row")
        make_slot(db, "row2", role="row")
        pi = place(plants, "pi", "row1")
        legacy_move(db, pi, "row2")

        assert not repo.mark_slot_sown("bed", "row2", sown_at=SOWN_AT, tenant_key=A)
        assert db.collection(col.SLOTS).get("row2").get("sown_at") is None
        assert repo.mark_slot_sown("bed", "row1", sown_at=SOWN_AT, tenant_key=A)

    def test_its_slot_refuses_the_thinning(self, db, plants, repo) -> None:
        make_slot(db, "row0", role="row")
        make_slot(db, "row1", role="row", sown_at=SOWN_AT.isoformat())
        make_run(db, "run_a", status="planned")
        reserve(db, "run_a", "row1")
        pi = place(plants, "pi", "row0")
        legacy_move(db, pi, "row1")

        with pytest.raises(WriteConflictError):
            repo.thin_sown_slot(TestThinning().write())

        assert db.collection(col.SLOTS).get("row1")["sown_at"] == SOWN_AT.isoformat()

    def test_it_occupies_its_slot_and_not_the_one_it_left(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")

        assert repo.active_plants_in(["s1"], tenant_key=A) == []
        (occupant,) = repo.active_plants_in(["s1", "t1"], tenant_key=A)
        assert (occupant.slot_key, occupant.plant_key) == ("t1", pi)
        assert [p.key for p in plants.get_active_by_slot("t1", tenant_key=A)] == [pi]
        assert plants.get_active_by_slot("s1", tenant_key=A) == []

    def test_its_new_bed_lists_it_and_the_old_one_does_not(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")

        assert repo.list_plantings("bed", tenant_key=A, state=None, year=None) == []
        new_bed = repo.list_plantings("bed2", tenant_key=A, state=None, year=None)
        assert [(r.plant_key, r.slot_key) for r in new_bed] == [(pi, "t1")]

    def test_clearing_its_new_bed_removes_it_and_the_old_bed_keeps_it(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")

        assert repo.clear_bed(TestClearBed().write("bed")).removed_plant_keys == []
        assert db.collection(col.PLANT_INSTANCES).get(pi).get("removed_on") is None

        assert repo.clear_bed(TestClearBed().write("bed2")).removed_plant_keys == [pi]
        assert db.collection(col.PLANT_INSTANCES).get(pi)["removed_on"] == "2026-11-13"

    def test_its_sown_slot_is_not_listed_and_the_one_it_left_is(self, db, plants) -> None:
        make_slot(db, "row1", role="row", sown_at=SOWN_AT.isoformat())
        make_slot(db, "row2", role="row", sown_at=SOWN_AT.isoformat())
        make_run(db, "run_a", status="planned")
        reserve(db, "run_a", "row1")
        reserve(db, "run_a", "row2")
        pi = place(plants, "pi", "row1")
        legacy_move(db, pi, "row2")

        sown = ArangoPlantStateRepository(db).list_sown_slots("bed", tenant_key=A)

        assert [s.slot_key for s in sown] == ["row1"]

    def test_its_slot_is_the_new_one(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")

        slot = ArangoSiteRepository(db).get_slot_for_plant(pi, tenant_key=A)

        assert slot is not None and slot.key == "t1"


def test_the_plants_are_indexed_by_slot_key(database) -> None:
    """The occupancy readers select by ``slot_key``; ``ensure_collections`` gives them a persistent index (#2774)."""
    indexes = database.collection(col.PLANT_INSTANCES).indexes()

    assert any(i["type"] == "persistent" and i["fields"] == col.PLANT_INSTANCE_SLOT_INDEX_FIELDS for i in indexes)


class TestLegacyMoveEverOrNowReaders:
    """The readers of "any plant, ever or now" count a plant moved before #2948 on the slot it stands in."""

    def test_a_layout_slot_it_stands_in_is_not_removed_with_the_run_reservations(self, db, plants, repo) -> None:
        make_slot(db, "s1")
        make_slot(db, "lay", geometry_source="layout")
        make_slot(db, "free", geometry_source="layout")
        make_run(db, "run_a", status="planned")
        reserve(db, "run_a", "lay")
        reserve(db, "run_a", "free")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "lay")

        assert repo.drop_run_reservations("run_a", remove_layout_slots=True) == 2

        remaining = {s["_key"] for s in db.collection(col.SLOTS).all()}
        assert "lay" in remaining
        assert "free" not in remaining  # control: a slot nothing uses still goes

    def test_its_instance_id_is_taken_at_the_location_it_stands_in(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")
        runs = ArangoPlantingRunRepository(db)

        # wherever it stands: an id is unique per tenant
        assert runs.get_taken_instance_ids(["ID_", "OTHER_"], tenant_key=A) == {"ID_pi"}
        assert runs.get_taken_instance_ids(["OTHER_"], tenant_key=A) == set()
        assert runs.get_taken_instance_ids(["ID_"], tenant_key="somebody-else") == set()

    def test_the_last_watering_of_its_run_is_on_the_slot_it_stands_in(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        make_run(db, "run_a", location="bed2")
        pi = place(plants, "pi", "s1")
        db.collection(col.RUN_CONTAINS).insert({"_from": "planting_runs/run_a", "_to": f"plant_instances/{pi}"})
        legacy_move(db, pi, "t1", "bed2")
        logs = db.collection(col.WATERING_LOGS)
        logs.insert({"tenant_key": A, "slot_keys": ["t1"], "logged_at": "2026-09-01T08:00:00+00:00"})
        # a newer watering of the slot it left waters whatever stands there now, not this run
        logs.insert({"tenant_key": A, "slot_keys": ["s1"], "logged_at": "2026-10-01T08:00:00+00:00"})

        last = ArangoWateringRepository(db).get_last_watering_date_for_run("run_a", tenant_key=A)

        assert last == date(2026, 9, 1)


def water(db, *plant_keys: str, at: str, liters: float = 1.0, tenant: str = A) -> str:
    """A watering event as ``POST /watering-events`` writes it: the row plus one ``watered_plant`` edge per plant."""
    event = ArangoWateringRepository(db).create(
        WateringEvent(
            tenant_key=tenant,
            watered_at=datetime.fromisoformat(at),
            volume_liters=liters,
            plant_keys=list(plant_keys),
        )
    )
    assert event.key is not None
    return event.key


class TestLastWateringOfARun:
    """#3450: the watering tasks and the dates of a run count from one answer over both record collections."""

    @pytest.fixture
    def run(self, db, plants) -> list[str]:
        make_run(db, "run_a", location="bed")
        keys = []
        for name in ("p1", "p2", "p3"):
            make_slot(db, f"s_{name}")
            keys.append(place(plants, name, f"s_{name}"))
            db.collection(col.RUN_CONTAINS).insert(
                {"_from": "planting_runs/run_a", "_to": f"plant_instances/{keys[-1]}"}
            )
        return keys

    def _last(self, db, **scope: Any) -> date | None:
        return ArangoWateringRepository(db).get_last_watering_date_for_run("run_a", **({"tenant_key": A} | scope))

    def _log(self, db, at: str, **fields: Any) -> None:
        row = {"tenant_key": A, "logged_at": at, "application_method": "drench", "slot_keys": [], "plant_keys": []}
        db.collection(col.WATERING_LOGS).insert(row | fields)

    def test_the_newer_of_event_and_log_counts(self, db, run) -> None:
        assert self._last(db) is None

        water(db, *run, at="2026-09-01T08:00:00+00:00")
        assert self._last(db) == date(2026, 9, 1)

        self._log(db, "2026-09-03T08:00:00+00:00", plant_keys=run)
        assert self._last(db) == date(2026, 9, 3)
        assert self._last(db, tenant_key="somebody-else") is None

    def test_one_plant_of_three_does_not_water_the_run_but_two_on_one_day_do(self, db, run) -> None:
        water(db, run[0], at="2026-09-05T08:00:00+00:00")
        assert self._last(db) is None

        # by its slot and without a plant, as the log form of a slot writes it
        self._log(db, "2026-09-05T18:00:00+00:00", slot_keys=["s_p2"])
        assert self._last(db) == date(2026, 9, 5)

    def test_channel_and_kind_select_the_records(self, db, run) -> None:
        self._log(db, "2026-09-01T08:00:00+00:00", plant_keys=run)
        self._log(db, "2026-09-02T08:00:00+00:00", plant_keys=run, channel_id="tank")
        self._log(db, "2026-09-03T08:00:00+00:00", plant_keys=run, channel_id="leaf", application_method="foliar")

        water_kinds = [ApplicationMethod.DRENCH, ApplicationMethod.FERTIGATION]
        assert self._last(db, channel_id="tank", methods=water_kinds) == date(2026, 9, 2)
        assert self._last(db, channel_id="other", methods=water_kinds) == date(2026, 9, 1)
        assert self._last(db, methods=water_kinds) == date(2026, 9, 2)
        assert self._last(db, channel_id="leaf", methods=[ApplicationMethod.FOLIAR]) == date(2026, 9, 3)

    def test_a_supplemental_watering_does_not_count(self, db, run) -> None:
        water(db, *run, at="2026-09-01T08:00:00+00:00")
        self._log(db, "2026-09-02T08:00:00+00:00", plant_keys=run, is_supplemental=True)
        event = water(db, *run, at="2026-09-03T08:00:00+00:00")
        db.collection(col.WATERING_EVENTS).update({"_key": event, "is_supplemental": True})

        assert self._last(db) == date(2026, 9, 1)

    def test_a_removed_plant_is_not_part_of_the_run(self, db, run) -> None:
        water(db, run[0], at="2026-09-01T08:00:00+00:00")
        assert self._last(db) is None  # one of three

        db.collection(col.PLANT_INSTANCES).update({"_key": run[2], "removed_on": "2026-09-02"})
        assert self._last(db) == date(2026, 9, 1)  # one of two

        water(db, run[2], at="2026-09-03T08:00:00+00:00")
        assert self._last(db) == date(2026, 9, 1)

    def test_an_event_recorded_by_slot_counts(self, db, run) -> None:
        """The model copies the slot keys of such an event into ``plant_keys``."""
        ArangoWateringRepository(db).create(
            WateringEvent(
                tenant_key=A,
                watered_at=datetime(2026, 9, 4, 8, tzinfo=UTC),
                volume_liters=1.0,
                slot_keys=["s_p1", "s_p2"],
            )
        )

        assert self._last(db) == date(2026, 9, 4)

    def test_only_records_since_the_given_day_are_read(self, db, run) -> None:
        water(db, *run, at="2026-09-01T00:00:00+00:00")

        assert self._last(db, since=date(2026, 9, 1)) == date(2026, 9, 1)
        assert self._last(db, since=date(2026, 9, 2)) is None


class TestWateringEventsByLocation:
    """#2952: a watering event is listed and counted under the bed its plant stands in now, once.

    The event records no slot, so where the plant stood when it was watered is not known; the ``placed_in`` edges
    carry no time window (a move back to a slot writes no new edge). Read through the edges, a moved plant's events
    appeared under the old and the new bed, and a plant moved before #2948 only under the old one.
    """

    def _keys(self, db, location: str) -> list[str]:
        return [e.key for e in ArangoWateringRepository(db).get_by_location(location, tenant_key=A)]

    def _stats(self, db, location: str) -> tuple[int, float]:
        stats = ArangoWateringRepository(db).get_stats_by_location(location, tenant_key=A)
        return stats["total_events"], stats["total_volume"] or 0.0

    def test_a_moved_plants_events_are_under_its_new_bed_only(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        before = water(db, pi, at="2026-06-01T08:00:00+00:00", liters=2.0)
        move(plants, pi, "t1", "bed2")
        after = water(db, pi, at="2026-07-01T08:00:00+00:00", liters=3.0)

        assert self._keys(db, "bed2") == [after, before]
        assert self._stats(db, "bed2") == (2, 5.0)
        assert self._keys(db, "bed") == []
        assert self._stats(db, "bed") == (0, 0.0)

    def test_a_plant_moved_before_2948_is_attributed_to_its_new_bed(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "t1", location="bed2")
        pi = place(plants, "pi", "s1")
        legacy_move(db, pi, "t1", "bed2")
        event = water(db, pi, at="2026-07-01T08:00:00+00:00")

        assert self._keys(db, "bed2") == [event]
        assert self._keys(db, "bed") == []

    def test_one_event_watering_two_plants_of_the_bed_counts_once(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "s2")
        make_slot(db, "t1", location="bed2")
        a = place(plants, "a", "s1")
        b = place(plants, "b", "s2")
        c = place(plants, "c", "t1", location="bed2")
        both = water(db, a, b, c, at="2026-07-01T08:00:00+00:00", liters=4.0)

        assert self._keys(db, "bed") == [both]
        assert self._stats(db, "bed") == (1, 4.0)
        assert self._keys(db, "bed2") == [both]  # it watered a plant of that bed, too

    def test_another_tenants_event_on_the_same_plant_is_not_listed(self, db, plants) -> None:
        make_slot(db, "s1")
        pi = place(plants, "pi", "s1")
        own = water(db, pi, at="2026-07-01T08:00:00+00:00")
        db.collection(col.WATERING_EVENTS).update(
            {"_key": water(db, pi, at="2026-07-02T08:00:00+00:00"), "tenant_key": "other"}
        )

        assert self._keys(db, "bed") == [own]
        assert self._stats(db, "bed") == (1, 1.0)

    def test_the_page_window_applies_after_the_deduplication(self, db, plants) -> None:
        make_slot(db, "s1")
        make_slot(db, "s2")
        a = place(plants, "a", "s1")
        b = place(plants, "b", "s2")
        newest = water(db, a, b, at="2026-07-03T08:00:00+00:00")
        middle = water(db, a, b, at="2026-07-02T08:00:00+00:00")
        water(db, a, at="2026-07-01T08:00:00+00:00")

        page = ArangoWateringRepository(db).get_by_location("bed", 0, 2, tenant_key=A)

        assert [e.key for e in page] == [newest, middle]
