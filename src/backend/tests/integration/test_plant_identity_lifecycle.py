"""REQ-055 PS-PI-015, F-39 acceptance-5 — the profile follows its plant out of the garden, in one transaction."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.common.enums import IdentityStatus, TerminationType
from app.common.source_changes import bind_source_listener
from app.data_access.arango import collections as col
from app.data_access.arango import plant_instance_repository, planting_reservation_repository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_reservation_repository import ArangoPlantingReservationRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.planting_reservation import ClearBedWrite
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import ME, A, B, audit, lay_out, profile_of, put, service_over
from tests.support.seed_boot import create_database

pytestmark = pytest.mark.usefixtures("arango_db")

LEFT = date(2026, 11, 13)


@pytest.fixture(scope="module")
def database():
    name = run_database_name("plant_identity_life")
    system, db = create_database(name)
    yield db
    system.delete_database(name)


@pytest.fixture
def db(database):
    lay_out(database)
    service = service_over(database)
    for plant in ("p1", "p2"):
        service.create(plant, {}, tenant_key=A, actor=ME)
    return database


def _remove(db, key: str = "p1") -> None:
    plants = ArangoPlantInstanceRepository(db)
    plant = plants.get_or_raise(key)
    plant.removed_on, plant.termination_type = LEFT, TerminationType.SENESCED
    plants.write_fields(key, plant, ("removed_on", "termination_type"))


def _whole(db) -> None:
    plants = ArangoPlantInstanceRepository(db)
    plant = plants.get_or_raise("p1")
    plant.removed_on = LEFT
    plants.update("p1", plant)


def _fields(db) -> None:
    ArangoPlantInstanceRepository(db).update_fields("p1", {"removed_on": LEFT.isoformat()})


def _clear(db) -> None:
    put(db, col.SITES, _key="site", tenant_key=A, name="Hof")
    put(db, col.LOCATIONS, _key="bed", site_key="site", name="Beet")
    db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "location_key": "bed"})
    try:
        cleared = ArangoPlantingReservationRepository(db).clear_bed(
            ClearBedWrite(
                location_key="bed",
                tenant_key=A,
                termination_type="senesced",
                removed_on=LEFT,
                event=CareEvent(
                    tenant_key=A,
                    site_key="site",
                    location_key="bed",
                    category="clearing",
                    performed_at=datetime(2026, 11, 13, tzinfo=UTC),
                ),
            )
        )
        assert cleared.removed_plant_keys == ["p1"]
    finally:
        db.collection(col.SITES).delete("site")
        db.collection(col.LOCATIONS).delete("bed")


@pytest.mark.parametrize("remove", [_remove, _whole, _fields, _clear], ids=lambda way: way.__name__.strip("_"))
def test_a_plant_that_leaves_takes_its_profile_to_the_archive(db, remove) -> None:
    remove(db)
    stored = profile_of(db, "p1")
    assert (stored["status"], stored["status_reason"]) == ("archived", "plant_removed")
    assert stored["publication_epoch"] == 1
    assert profile_of(db, "p2")["status"] == "active"
    row = audit(db)[-1]
    assert (row["action"], row["actor"]) == ("identity.status_changed", {"kind": "system"})


def test_a_write_that_removes_nobody_leaves_the_profile_alone(db) -> None:
    plants = ArangoPlantInstanceRepository(db)
    plant = plants.get_or_raise("p1")
    plant.plant_name = "Mona"
    plants.write_fields("p1", plant, ("plant_name",))
    assert profile_of(db, "p1")["status"] == "active"


def test_a_paused_profile_is_archived_and_a_blocked_one_stays_blocked(db) -> None:
    service_over(db).set_status("p2", IdentityStatus.PAUSED, tenant_key=A, actor=ME)
    db.collection(col.PLANT_IDENTITIES).update_match(
        {"plant_instance_key": "p1"}, {"status": "suspended", "status_reason": "operator"}
    )
    _remove(db)
    _remove(db, "p2")
    assert profile_of(db, "p1")["status"] == "suspended"
    assert profile_of(db, "p2")["status"] == "archived"


@pytest.mark.parametrize("way", ["remove", "clear", "delete"])
def test_neither_the_plant_nor_the_profile_changes_when_one_of_them_cannot(db, monkeypatch, way) -> None:
    def broken(*args, **kwargs):
        raise RuntimeError("store")

    monkeypatch.setattr(plant_instance_repository, "archive_profiles_of", broken)
    monkeypatch.setattr(plant_instance_repository, "delete_profile_of", broken)
    monkeypatch.setattr(planting_reservation_repository, "archive_profiles_of", broken)
    act = {"remove": _remove, "clear": _clear, "delete": lambda db: ArangoPlantInstanceRepository(db).delete("p1")}
    with pytest.raises(RuntimeError, match="store"):
        act[way](db)
    assert db.collection(col.PLANT_INSTANCES).get("p1").get("removed_on") is None
    assert profile_of(db, "p1")["status"] == "active"


def test_a_deleted_plant_leaves_only_the_blocked_address(db) -> None:
    before = profile_of(db, "p1")
    assert ArangoPlantInstanceRepository(db).delete("p1")
    left = db.collection(col.PLANT_IDENTITIES).get(before["_key"])
    assert {name for name in left if not name.startswith("_")} == {
        "tenant_key",
        "former_plant_instance_key",
        "public_slug",
        "held_slugs",
        "status",
        "deleted_at",
        "updated_at",
    }
    assert (left["status"], left["public_slug"]) == ("deleted", before["public_slug"])


def test_the_removal_is_reported_after_the_commit(db) -> None:
    """The write runs in a transaction now; whoever listens to plant writes hears of it once, when it is stored."""
    heard = []
    bind_source_listener(
        db,
        lambda changes: heard.extend(
            (change.collection, change.key, profile_of(db, "p1")["status"]) for change in changes
        ),
    )
    _remove(db)
    assert heard == [("plant_instances", "p1", "archived")]


def test_a_plant_of_another_garden_is_not_reached(db) -> None:
    service_over(db).create("b1", {}, tenant_key=B, actor=ME)
    _remove(db)
    assert profile_of(db, "b1")["status"] == "active"
