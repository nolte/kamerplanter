"""REQ-053 WP 1.8 (#2327) — the garden-plan batch and read model against a real ArangoDB.

What no double can decide, measured here: that the revision check and the writes are **one** stream
transaction (a failure after the first write leaves nothing behind, and a stale revision writes nothing),
that the two-tenant site join of ``load_structure`` really hides a foreign site's rows (the open item of
WP 1.7), that a location delete cascades through slots and every edge written on them, and that moving a
bed leaves its slot documents byte-identical (GP-ACC-005).

Every "nothing is there" assertion is paired with the positive control in the same test — the tenant's
own row read through the same path — so an empty answer cannot be a reader that sees nothing at all.
"""

from __future__ import annotations

import gc
import math
import statistics
import time
from datetime import UTC, date, datetime, timedelta

import pytest
from arango import ArangoClient

from app.common.enums import AttachmentCategory, TenantRole
from app.common.exceptions import (
    NotFoundError,
    PlanError,
    PlanRevisionConflictError,
    PlanValidationError,
    WriteConflictError,
)
from app.common.gc_policy import freeze_startup_heap
from app.data_access.arango import collections as col
from app.data_access.arango.attachment_repository import _REFERENCE_READ, ArangoAttachmentRepository
from app.data_access.arango.garden_plan_repository import _BATCH_WRITE, ArangoGardenPlanRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.garden_plan import PlanBatchWrite
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.site import Location, SiteUnderlay, SunProfile
from app.domain.services.garden_plan_service import GardenPlanService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("garden_plan_repository")
A, B = "ten_a", "ten_b"
USER = "u_sabine"

_DOCUMENTS = (
    col.SITES,
    col.LOCATIONS,
    col.SLOTS,
    col.GARDEN_OBJECTS,
    col.GARDEN_PLAN_AUDIT,
    col.CARE_EVENTS,
    # The batch unlinks a deleted water source from its zones (REQ-053 WP 7.1), so the transaction declares it.
    col.IRRIGATION_ZONES,
    col.LOCATION_TYPES,
    col.USERS,
    col.SPECIES,
    col.PLANT_INSTANCES,
    col.TASKS,
    # the plan read model asks when a bed was last watered (REQ-053 WP 7.3)
    col.WATERING_EVENTS,
    # the plan read model announces the slots a live run reserves, read from the runs of the beds (GP-FR-074)
    col.PLANTING_RUNS,
    # the underlay names an attachment, and its removal scans every carrier in one transaction (#2545)
    col.ATTACHMENTS,
    # an attachment removal writes the tombstone of a client_event_id in the same transaction (#2743)
    col.CLIENT_EVENT_TOMBSTONES,
    # the bed list download names the members a bed is assigned to (REQ-053 WP 8.25)
    col.MEMBERSHIPS,
    col.LOCATION_ASSIGNMENTS,
    *_REFERENCE_READ,
)
#: Every edge collection the batch transaction declares — derived, so a relation added to the graph later is
#: created here and the cascade tests below see it.
_EDGES = tuple(
    definition["edge_collection"]
    for definition in col.GRAPH_EDGE_DEFINITIONS
    if definition["edge_collection"] in _BATCH_WRITE
)
#: Measured 2026-10-17 at ≈ 0.85 MB for the "large" class (see the test); the spec
#: target (GP-NFR-031, REQ-053 v1.5/E-13) is ≈ 1 MB uncompressed.
LARGE_PLAN_RESPONSE_CEILING_BYTES = 1_000_000
_BOUNDARY = {"kind": "rect", "origin": [0, 0], "width_m": 10, "length_m": 10, "rotation_deg": 0}


def rect(x, y, w=2, h=1, rotation=0):
    return {"kind": "rect", "origin": [x, y], "width_m": w, "length_m": h, "rotation_deg": rotation}


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in dict.fromkeys(_DOCUMENTS):
        db.create_collection(name)
    for name in dict.fromkeys(_EDGES):
        db.create_collection(name, edge=True)
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def db(database):
    for entry in database.collections():
        if not entry["system"]:
            database.collection(entry["name"]).truncate()
    database.collection(col.USERS).insert({"_key": USER, "display_name": "Sabine"})
    database.collection(col.LOCATION_TYPES).insert({"_key": "bed", "name": "Bed", "is_bed": True})
    database.collection(col.LOCATION_TYPES).insert({"_key": "greenhouse", "name": "GH", "is_bed": False})
    database.collection(col.SITES).insert(
        {
            "_key": "site_a",
            "tenant_key": A,
            "name": "Garten A",
            "type": "outdoor",
            "total_area_m2": 0.0,
            "timezone": "UTC",
        }
    )
    database.collection(col.SITES).insert(
        {
            "_key": "site_b",
            "tenant_key": B,
            "name": "Garten B",
            "type": "outdoor",
            "total_area_m2": 0.0,
            "timezone": "UTC",
        }
    )
    return database


@pytest.fixture
def service(db) -> GardenPlanService:
    return GardenPlanService(ArangoSiteRepository(db), ArangoGardenPlanRepository(db))


def seed_large_garden(db) -> None:
    """The "large" class of §25.1 in ``site_a``: 150 beds, 300 objects, 3 000 slots, 2 000 plants (GP-NFR-002/031)."""
    locations = db.collection(col.LOCATIONS)
    beds = locations.insert_many(
        [
            {
                "name": f"Beet {n}",
                "site_key": "site_a",
                "location_type_key": "bed",
                "depth": 0,
                "path": f"beet_{n}",
                "area_m2": 2.0,
                "bed_status": "active",
                "geometry": rect(0.1 + (n % 15) * 0.65, 0.1 + (n // 15) * 0.9, 0.6, 0.8),
                "bbox": [0.0, 0.0, 1.0, 1.0],
                # The worst case for the read model (#2538): every projected site condition known on every bed,
                # each with its longest projected literal ("unknown" is not projected) and a two-decimal hour.
                "site_conditions": {
                    "sun_profile": {
                        "sun_window": "afternoon",
                        "direct_sun_hours_summer": 12.75,
                        "foliage_shade_in_summer": True,
                        "source": "computed",
                    },
                    "microclimate": {"frost_risk": "normal", "cold_air_pocket": True, "heat_retention": "building"},
                    "wind_exposure": "sheltered",
                },
                "soil_profile": {"drainage": "moderate", "soil_texture": "loam", "ph": 6.5},
            }
            for n in range(150)
        ]
    )
    bed_keys = [b["_key"] for b in beds]
    db.collection(col.GARDEN_OBJECTS).insert_many(
        [
            {
                "site_key": "site_a",
                "object_type": "path",
                "label": f"Weg {n}",
                "geometry": {
                    "kind": "polyline",
                    "points": [[0.5, 9 + n * 0.001], [9, 9 + n * 0.001]],
                    "width_m": 0.3,
                },
                "bbox": [0.0, 0.0, 1.0, 1.0],
                "props": {"object_type": "path", "surface": "gravel"},
            }
            for n in range(300)
        ]
    )
    slot_docs = []
    for n in range(3000):
        slot_docs.append(
            {
                "slot_id": f"BEET{n // 20}_R{n % 20}",
                "location_key": bed_keys[n // 20],
                "slot_role": "position",
                "geometry": {"kind": "point", "origin": [0.1 + (n % 5) * 0.1, 0.1 + (n % 7) * 0.1]},
                "capacity_plants": 1,
                "currently_occupied": n < 2000,
                "row_index": n % 7,
                "sequence": n % 20 + 1,
            }
        )
    db.collection(col.SLOTS).insert_many(slot_docs)
    db.collection(col.PLANT_INSTANCES).insert_many(
        [
            {
                "tenant_key": A,
                "instance_id": f"TOM-{n:04d}",
                "species_key": "species_solanum_lycopersicum",
                "location_key": bed_keys[n // 20],
                "slot_key": f"{n + 1000000}",
                "current_phase_key": "growth_phase_vegetative",
                "removed_on": None,
            }
            for n in range(2000)
        ]
    )


def batch(service, ops, *, site="site_a", tenant=A, revision=0, role=TenantRole.LEAD):
    return service.apply_batch(
        site, tenant_key=tenant, user_key=USER, role=role, expected_revision=revision, operations=ops, body_bytes=100
    )


def first_save(service, *, site="site_a", tenant=A):
    from app.domain.models.garden_plan import SetBoundaryOp

    return service.set_boundary(
        site,
        tenant_key=tenant,
        user_key=USER,
        role=TenantRole.LEAD,
        operation=SetBoundaryOp(op="set_boundary", boundary=_BOUNDARY),
        expected_revision=None,
    )


def create(temp, geometry, **data):
    return {
        "op": "create_location",
        "temp_key": temp,
        "data": {"name": f"Beet {temp}", "location_type_key": "bed", "geometry": geometry, **data},
    }


class TestTheFirstSaveGpAcc001:
    def test_it_creates_the_plan_with_revision_one_and_a_derived_area(self, db, service) -> None:
        result = first_save(service)

        assert result.plan_revision == 1
        stored = db.collection(col.SITES).get("site_a")
        assert stored["plan"]["plan_revision"] == 1 and stored["plan"]["plan_updated_by"] == USER
        assert stored["total_area_m2"] == 100.0
        assert stored["plan"]["boundary"] == {**_BOUNDARY, "origin": [0.0, 0.0], "width_m": 10.0, "length_m": 10.0}
        # The audit row of the boundary change was written in the same transaction.
        (audit,) = list(db.collection(col.GARDEN_PLAN_AUDIT).all())
        assert (audit["op"], audit["revision"], audit["tenant_key"], audit["user_key"]) == ("set_boundary", 1, A, USER)

    def test_a_second_save_with_a_polygon_leaves_no_rect_keys_behind(self, db, service) -> None:
        first_save(service)
        from app.domain.models.garden_plan import SetBoundaryOp

        triangle = {"kind": "polygon", "points": [[0, 0], [10, 0], [0, 10]]}
        service.set_boundary(
            "site_a",
            tenant_key=A,
            user_key=USER,
            role=TenantRole.LEAD,
            operation=SetBoundaryOp(op="set_boundary", boundary=triangle),
            expected_revision=1,
        )
        stored = db.collection(col.SITES).get("site_a")["plan"]["boundary"]
        assert set(stored) == {"kind", "points", "rotation_deg"}  # ``merge=False``: nothing of the rect survives
        service.get_plan("site_a", tenant_key=A)  # and the document still parses


class TestTheBatchIsOneTransaction:
    def test_a_created_bed_has_its_contains_edge_and_the_site_moves_to_revision_two(self, db, service) -> None:
        first_save(service)
        result = batch(service, [create("t1", rect(4, 4))], revision=1)

        assert result.plan_revision == 2
        (key,) = result.key_map.values()
        location = db.collection(col.LOCATIONS).get(key)
        assert location["site_key"] == "site_a" and location["area_m2"] == 2.0 and location["depth"] == 0
        edges = list(db.collection(col.CONTAINS).find({"_to": f"{col.LOCATIONS}/{key}"}))
        assert [e["_from"] for e in edges] == [f"{col.SITES}/site_a"]

    def test_a_child_gets_its_parents_real_key_and_an_edge_from_it(self, db, service) -> None:
        first_save(service)
        result = batch(
            service,
            [
                create("house", rect(1, 1, 5, 5))
                | {"data": {**create("house", rect(1, 1, 5, 5))["data"], "location_type_key": "greenhouse"}},
                create("child", rect(2, 2, 1, 1), parent_location_key="house"),
            ],
            revision=1,
        )
        child = db.collection(col.LOCATIONS).get(result.key_map["child"])
        assert child["parent_location_key"] == result.key_map["house"] and child["depth"] == 1
        (edge,) = list(db.collection(col.CONTAINS).find({"_to": f"{col.LOCATIONS}/{result.key_map['child']}"}))
        assert edge["_from"] == f"{col.LOCATIONS}/{result.key_map['house']}"

    def test_a_failure_after_the_first_write_leaves_nothing_behind(self, db) -> None:
        """The atomicity claim itself: a created bed, an update of a document that is gone, one abort."""
        repo = ArangoGardenPlanRepository(db)
        first_save(GardenPlanService(ArangoSiteRepository(db), repo))
        write = PlanBatchWrite(
            site_key="site_a",
            tenant_key=A,
            editor_key=USER,
            expected_revision=1,
            basis_revision=1,
            location_inserts=[("t", Location(name="Neu", site_key="site_a", area_m2=0, geometry=rect(4, 4)))],
            location_updates=[("ghost", {"name": "Weg"})],
        )
        with pytest.raises(WriteConflictError):
            repo.apply_plan_batch(write)

        assert list(db.collection(col.LOCATIONS).all()) == []
        assert list(db.collection(col.CONTAINS).all()) == []
        assert db.collection(col.SITES).get("site_a")["plan"]["plan_revision"] == 1
        # Positive control: the same repository does write when nothing fails.
        repo.apply_plan_batch(
            PlanBatchWrite(
                site_key="site_a",
                tenant_key=A,
                editor_key=USER,
                expected_revision=1,
                basis_revision=1,
                location_inserts=[("t", Location(name="Neu", site_key="site_a", area_m2=0, geometry=rect(4, 4)))],
            )
        )
        assert len(list(db.collection(col.LOCATIONS).all())) == 1

    def test_the_sun_profile_write_keeps_the_rest_of_the_site_conditions(self, db) -> None:
        """SCR-001 (#2538): the batch writes ``site_conditions.sun_profile`` only. A frost risk and wind that
        ``PATCH /locations`` stored after the batch's read survive; a bed without site conditions gets them."""
        repo = ArangoGardenPlanRepository(db)
        first_save(GardenPlanService(ArangoSiteRepository(db), repo))
        locations = db.collection(col.LOCATIONS)
        conditions = {
            "sun_profile": {"sun_window": "midday", "direct_sun_hours_summer": 4.0, "source": "computed"},
            "microclimate": {"frost_risk": "high", "cold_air_pocket": True},
            "wind_exposure": "exposed",
        }
        locations.insert({"_key": "known", "name": "A", "site_key": "site_a", "site_conditions": conditions})
        locations.insert({"_key": "bare", "name": "B", "site_key": "site_a", "site_conditions": None})
        sun = {
            "sun_window": "afternoon",
            "direct_sun_hours_summer": None,
            "foliage_shade_in_summer": True,
            "source": "manual",
        }
        repo.apply_plan_batch(
            PlanBatchWrite(
                site_key="site_a",
                tenant_key=A,
                editor_key=USER,
                expected_revision=1,
                basis_revision=1,
                location_sun_profiles=[("known", sun), ("bare", sun)],
            )
        )

        known = locations.get("known")["site_conditions"]
        assert known["microclimate"] == {"frost_risk": "high", "cold_air_pocket": True}
        assert known["wind_exposure"] == "exposed"
        # ``keep_none=False`` removes the cleared hours; the rest of the sun profile is the batch's.
        assert known["sun_profile"] == {"sun_window": "afternoon", "foliage_shade_in_summer": True, "source": "manual"}
        # A stored ``null`` is replaced by the object; ArangoDB keeps a nested ``null`` there (measured), which
        # reads back as "not entered" all the same.
        bare = locations.get("bare")["site_conditions"]
        assert set(bare) == {"sun_profile"} and bare["sun_profile"].get("direct_sun_hours_summer") is None
        assert SunProfile(**bare["sun_profile"]).sun_window == "afternoon"

    def test_a_stale_revision_writes_nothing_gp_acc_010(self, db, service) -> None:
        first_save(service)
        winner = batch(service, [create("a", rect(1, 1))], revision=1)
        assert winner.plan_revision == 2
        with pytest.raises(PlanRevisionConflictError) as conflict:
            batch(service, [create("b", rect(6, 6))], revision=1)

        assert conflict.value.current_revision == 2
        assert conflict.value.details[0]["changed_by"] == "Sabine"
        assert [loc["name"] for loc in db.collection(col.LOCATIONS).all()] == ["Beet a"]
        assert db.collection(col.SITES).get("site_a")["plan"]["plan_revision"] == 2

    def test_the_revision_changed_between_the_read_and_the_transaction_is_a_conflict(self, db) -> None:
        repo = ArangoGardenPlanRepository(db)
        first_save(GardenPlanService(ArangoSiteRepository(db), repo))
        write = PlanBatchWrite(
            site_key="site_a", tenant_key=A, editor_key=USER, expected_revision=1, basis_revision=0
        )  # the service validated against revision 0, the client expects 1, the store says 1
        with pytest.raises(PlanRevisionConflictError):
            repo.apply_plan_batch(write)

    def test_another_tenants_site_is_not_found_inside_the_transaction_too(self, db) -> None:
        repo = ArangoGardenPlanRepository(db)
        with pytest.raises(NotFoundError):
            repo.apply_plan_batch(
                PlanBatchWrite(site_key="site_b", tenant_key=A, editor_key=USER, expected_revision=0, basis_revision=0)
            )
        with pytest.raises(NotFoundError):
            repo.apply_plan_batch(
                PlanBatchWrite(site_key="site_b", tenant_key="", editor_key=USER, expected_revision=0, basis_revision=0)
            )


class TestTheTwoTenantSiteJoin:
    def test_a_foreign_sites_structure_is_invisible_and_the_own_is_not(self, db, service) -> None:
        first_save(service, site="site_a", tenant=A)
        first_save(service, site="site_b", tenant=B)
        batch(service, [create("a", rect(1, 1))], site="site_a", tenant=A, revision=1)
        batch(service, [create("b", rect(1, 1))], site="site_b", tenant=B, revision=1)
        repo = ArangoGardenPlanRepository(db)

        own_locations, _ = repo.load_structure("site_a", tenant_key=A)
        foreign_locations, _ = repo.load_structure("site_a", tenant_key=B)

        assert [loc.name for loc in own_locations] == ["Beet a"]  # positive control
        assert foreign_locations == []
        assert repo.load_structure("site_b", tenant_key=A) == ([], [])
        with pytest.raises(ValueError, match="tenant_key"):
            repo.load_structure("site_a", tenant_key="")  # an empty tenant is no tenant

    def test_the_service_answers_404_for_the_foreign_site_on_every_method(self, db, service) -> None:
        first_save(service, site="site_b", tenant=B)
        for call in (
            lambda: service.get_plan("site_b", tenant_key=A),
            lambda: service.list_audit("site_b", tenant_key=A),
            lambda: batch(service, [create("a", rect(1, 1))], site="site_b", tenant=A, revision=1),
        ):
            with pytest.raises(NotFoundError):
                call()
        assert service.get_plan("site_b", tenant_key=B).plan_revision == 1  # positive control
        assert list(db.collection(col.LOCATIONS).all()) == []

    def test_a_key_of_the_other_tenants_site_cannot_be_referenced(self, db, service) -> None:
        first_save(service, site="site_a", tenant=A)
        first_save(service, site="site_b", tenant=B)
        theirs = batch(service, [create("b", rect(1, 1))], site="site_b", tenant=B, revision=1).key_map["b"]
        from app.common.exceptions import PlanValidationError

        with pytest.raises(PlanValidationError) as refused:
            batch(
                service,
                [{"op": "delete", "entity": "location", "key": theirs}],
                site="site_a",
                tenant=A,
                revision=1,
            )
        assert refused.value.codes == ["reference.not_found"]
        assert db.collection(col.LOCATIONS).get(theirs) is not None  # theirs is untouched


class TestMovingABedLeavesItsSlotsAloneGpAcc005:
    def test_the_slot_documents_are_byte_identical_and_the_read_model_transforms_them(self, db, service) -> None:
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        slots = db.collection(col.SLOTS)
        for n in range(12):
            created = slots.insert(
                {
                    "slot_id": f"BED_P{n}",
                    "location_key": bed,
                    "slot_role": "position",
                    "geometry": {"kind": "point", "origin": [0.1 * n, 0.2]},
                    "capacity_plants": 1,
                    "currently_occupied": False,
                    "sequence": n + 1,
                }
            )
            db.collection(col.HAS_SLOT).insert(
                {"_from": f"{col.LOCATIONS}/{bed}", "_to": f"{col.SLOTS}/{created['_key']}"}
            )
        before = sorted(slots.all(), key=lambda d: d["_key"])

        batch(
            service,
            [{"op": "update_geometry", "entity": "location", "key": bed, "geometry": rect(1, 1.5, 2, 1, 90)}],
            revision=2,
        )

        after = sorted(slots.all(), key=lambda d: d["_key"])
        assert after == before  # including ``_rev``: not a single slot document was rewritten
        view = service.get_plan("site_a", tenant_key=A)
        by_id = {slot.slot_id: slot for slot in view.slots}
        assert len(view.slots) == 12
        # p_plan = origin + R(90°)·p_bed with origin (1, 1.5): slot P0 (0, 0.2) → (1 - 0.2, 1.5 + 0)
        assert by_id["BED_P0"].plan_geometry["origin"] == pytest.approx([0.8, 1.5])
        assert by_id["BED_P10"].plan_geometry["origin"] == pytest.approx([0.8, 2.5])


class TestDeleteCascade:
    def _seed(self, db, service):
        first_save(service)
        result = batch(
            service,
            [
                create("house", rect(1, 1, 6, 6), location_type_key="greenhouse"),
                create("row", rect(2, 2, 1, 1), parent_location_key="house"),
                {
                    "op": "create_garden_object",
                    "temp_key": "inside",
                    "data": {
                        "object_type": "path",
                        "parent_location_key": "house",
                        "geometry": {"kind": "polyline", "points": [[2, 5], [6, 5]], "width_m": 0.5},
                    },
                },
                {
                    "op": "create_garden_object",
                    "temp_key": "outside",
                    "data": {
                        "object_type": "path",
                        "geometry": {"kind": "polyline", "points": [[0.5, 9], [9, 9]], "width_m": 0.5},
                    },
                },
            ],
            revision=1,
        )
        keys = result.key_map
        slot = db.collection(col.SLOTS).insert({"slot_id": "ROW_P1", "location_key": keys["row"]})
        other = db.collection(col.SLOTS).insert({"slot_id": "ROW_P2", "location_key": keys["row"]})
        db.collection(col.HAS_SLOT).insert({"_from": f"{col.LOCATIONS}/{keys['row']}", "_to": slot["_id"]})
        db.collection(col.ADJACENT_TO).insert({"_from": slot["_id"], "_to": other["_id"]})
        db.collection(col.ADJACENT_TO).insert({"_from": other["_id"], "_to": slot["_id"]})
        db.collection(col.HAS_TASK).insert(
            {"_from": f"{col.GARDEN_OBJECTS}/{keys['inside']}", "_to": f"{col.TASKS}/t1"}
        )
        return keys

    def test_the_subtree_its_slots_and_every_edge_go_in_one_transaction_and_are_audited(self, db, service) -> None:
        keys = self._seed(db, service)
        result = batch(service, [{"op": "delete", "entity": "location", "key": keys["house"]}], revision=2)

        assert sorted(result.deleted) == sorted([keys["house"], keys["row"], keys["inside"]])
        assert list(db.collection(col.LOCATIONS).all()) == []
        assert list(db.collection(col.SLOTS).all()) == []
        for edge in (col.CONTAINS, col.HAS_SLOT, col.ADJACENT_TO, col.HAS_TASK):
            assert [
                e
                for e in db.collection(edge).all()
                if "garden_objects/" in e["_from"] + e["_to"]
                or "slots/" in e["_from"] + e["_to"]
                or "locations/" in e["_from"] + e["_to"]
            ] == [], edge
        # Positive control: the object outside the house survived, with its site edge.
        assert [o["_key"] for o in db.collection(col.GARDEN_OBJECTS).all()] == [keys["outside"]]
        assert len(list(db.collection(col.HAS_GARDEN_OBJECT).all())) == 1
        audit = {(a["op"], a["key"]): a for a in db.collection(col.GARDEN_PLAN_AUDIT).find({"revision": 3})}
        assert set(audit) == {
            ("delete", keys["house"]),
            ("delete_cascade", keys["row"]),
            ("delete_cascade", keys["inside"]),
        }
        assert all(a["tenant_key"] == A and a["user_key"] == USER for a in audit.values())

    def test_a_plant_standing_in_the_subtree_blocks_the_delete_and_nothing_goes(self, db, service) -> None:
        keys = self._seed(db, service)
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": "p1",
                "tenant_key": A,
                "instance_id": "T-1",
                "species_key": "sp",
                "location_key": keys["row"],
                "removed_on": None,
            }
        )
        with pytest.raises(PlanError) as refused:
            batch(service, [{"op": "delete", "entity": "location", "key": keys["house"]}], revision=2)
        assert refused.value.status_code == 409 and refused.value.details[0]["active_plant_count"] == 1
        assert len(list(db.collection(col.LOCATIONS).all())) == 2
        # A removed plant does not block (positive control for the predicate).
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": "2026-10-01"})
        assert batch(service, [{"op": "delete", "entity": "location", "key": keys["house"]}], revision=2).deleted

    def test_the_transaction_rechecks_plants_a_stale_service_read_would_miss(self, db, service) -> None:
        keys = self._seed(db, service)
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": "p1",
                "tenant_key": A,
                "instance_id": "T-1",
                "species_key": "sp",
                "location_key": keys["row"],
                "removed_on": None,
            }
        )
        repo = ArangoGardenPlanRepository(db)
        with pytest.raises(PlanError):  # the service would have refused; here the repository is driven directly
            repo.apply_plan_batch(
                PlanBatchWrite(
                    site_key="site_a",
                    tenant_key=A,
                    editor_key=USER,
                    expected_revision=2,
                    basis_revision=2,
                    location_deletes=[keys["row"]],
                )
            )
        assert len(list(db.collection(col.LOCATIONS).all())) == 2

    def test_deleting_an_object_cuts_its_edges_and_audits_it(self, db, service) -> None:
        keys = self._seed(db, service)
        batch(service, [{"op": "delete", "entity": "garden_object", "key": keys["inside"]}], revision=2)
        assert db.collection(col.GARDEN_OBJECTS).get(keys["inside"]) is None
        assert list(db.collection(col.HAS_TASK).all()) == []
        assert [e["_to"] for e in db.collection(col.HAS_GARDEN_OBJECT).all()] == [
            f"{col.GARDEN_OBJECTS}/{keys['outside']}"
        ]


class TestAreas:
    """REQ-053 GP-UX-071 (#2913): the tool "Bereich" creates an area location; what the server does with it."""

    def test_an_area_type_is_neither_a_bed_nor_a_layout_type(self, db, service) -> None:
        """Breaks if a bed type, a layout type such as a tent, or a type named by a location only counts as an area,
        or if a greenhouse or terrace does not."""
        db.collection(col.LOCATION_TYPES).insert_many(
            [
                {"_key": "tent", "name": "Tent", "is_bed": False, "supports_layout": True},
                {"_key": "terrace", "name": "Terrasse", "is_bed": False, "supports_layout": False},
            ]
        )
        first_save(service)
        house = batch(service, [create("gh", rect(0, 0, 6, 4), location_type_key="greenhouse")], revision=1).key_map[
            "gh"
        ]

        view = service.get_plan("site_a", tenant_key=A)

        assert ArangoGardenPlanRepository(db).area_type_keys() == ["greenhouse", "terrace"]
        assert "tent" not in ArangoGardenPlanRepository(db).bed_type_keys()
        assert "bed" in view.bed_type_keys and "terrace" not in view.bed_type_keys
        assert view.area_type_keys == frozenset({"greenhouse", "terrace"})
        assert [loc.key for loc in view.locations if loc.location_type_key in view.area_type_keys] == [house]

    def test_a_bed_drawn_inside_an_area_afterwards_is_its_child(self, db, service) -> None:
        """The parent rule: the client sends the area as the parent of a bed drawn inside it; the server keeps it."""
        first_save(service)
        area = batch(service, [create("gh", rect(0, 0, 6, 4), location_type_key="greenhouse")], revision=1).key_map[
            "gh"
        ]
        bed = batch(service, [create("b", rect(1, 1, 2, 1), parent_location_key=area)], revision=2).key_map["b"]

        stored = {loc.key: loc for loc in service.get_plan("site_a", tenant_key=A).locations}
        assert stored[bed].parent_location_key == area

    def test_an_area_drawn_around_existing_beds_is_accepted_and_moves_none_of_them(self, db, service) -> None:
        """Measured behaviour behind the tool's notice: no overlap rule refuses the area (V-05 holds among beds), and
        the beds that were there keep their parent - there is no re-parent operation."""
        first_save(service)
        bed = batch(service, [create("b", rect(1, 1, 2, 1))], revision=1).key_map["b"]
        area = batch(service, [create("gh", rect(0, 0, 6, 4), location_type_key="greenhouse")], revision=2).key_map[
            "gh"
        ]

        stored = {loc.key: loc for loc in service.get_plan("site_a", tenant_key=A).locations}
        assert stored[area].parent_location_key is None
        assert stored[bed].parent_location_key is None

    def test_deleting_an_area_removes_its_children_and_leaves_what_lay_inside_before(self, db, service) -> None:
        """The delete the confirmation describes: the subtree goes (``TestDeleteCascade``), a bed that was there
        before the area was drawn around it is no child and stays - it is neither deleted nor orphaned."""
        first_save(service)
        before = batch(service, [create("b0", rect(1, 1, 1, 1))], revision=1).key_map["b0"]
        area = batch(service, [create("gh", rect(0, 0, 6, 4), location_type_key="greenhouse")], revision=2).key_map[
            "gh"
        ]
        child = batch(service, [create("b1", rect(3, 1, 1, 1), parent_location_key=area)], revision=3).key_map["b1"]

        assert batch(service, [{"op": "delete", "entity": "location", "key": area}], revision=4).deleted

        stored = {loc.key: loc for loc in service.get_plan("site_a", tenant_key=A).locations}
        assert area not in stored and child not in stored
        assert stored[before].parent_location_key is None


class TestTheReadModel:
    def test_plants_and_open_task_counts_ride_in_the_same_read(self, db, service) -> None:
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": "p1",
                "tenant_key": A,
                "instance_id": "T-1",
                "species_key": "sp",
                "location_key": bed,
                "removed_on": None,
                "slot_key": "s",
            }
        )
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": "p2",
                "tenant_key": A,
                "instance_id": "T-2",
                "species_key": "sp",
                "location_key": bed,
                "removed_on": "2026-01-01",
            }
        )
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": "p3",
                "tenant_key": B,
                "instance_id": "X-1",
                "species_key": "sp",
                "location_key": bed,
                "removed_on": None,
            }
        )
        tasks = db.collection(col.TASKS)
        tasks.insert(
            {
                "tenant_key": A,
                "entity_type": "location",
                "entity_key": bed,
                "status": "pending",
                "due_date": "2020-01-01T00:00:00+00:00",
            }
        )
        tasks.insert(
            {
                "tenant_key": A,
                "entity_type": "plant_instance",
                "entity_key": "p1",
                "status": "in_progress",
                "due_date": "2999-01-01T00:00:00+00:00",
            }
        )
        tasks.insert({"tenant_key": A, "entity_type": "location", "entity_key": bed, "status": "completed"})
        tasks.insert(
            {"tenant_key": A, "entity_type": "location", "entity_key": bed, "status": "pending", "suggested": True}
        )
        tasks.insert({"tenant_key": B, "entity_type": "location", "entity_key": bed, "status": "pending"})

        view = service.get_plan("site_a", tenant_key=A)

        assert [p.key for p in view.plants] == ["p1"]  # removed and foreign plants stay out
        assert view.task_counters[bed].open_task_count == 2
        assert view.task_counters[bed].overdue_task_count == 1
        assert view.season_states == {bed: "planted"}
        assert view.plan_updated_by_name == "Sabine"

    def test_a_garden_objects_open_tasks_ride_in_the_same_read_and_a_foreign_tenant_does_not_leak(
        self, db, service
    ) -> None:
        first_save(service)
        keys = batch(
            service,
            [
                {
                    "op": "create_garden_object",
                    "temp_key": "compost",
                    "data": {"object_type": "compost", "geometry": rect(8, 8, 1, 1)},
                }
            ],
            revision=1,
        ).key_map
        compost = keys["compost"]
        tasks = db.collection(col.TASKS)
        tasks.insert(
            {
                "tenant_key": A,
                "entity_type": "garden_object",
                "entity_key": compost,
                "status": "pending",
                "due_date": "2020-01-01T00:00:00+00:00",
            }
        )
        tasks.insert({"tenant_key": A, "entity_type": "garden_object", "entity_key": compost, "status": "completed"})
        tasks.insert(
            {
                "tenant_key": A,
                "entity_type": "garden_object",
                "entity_key": compost,
                "status": "pending",
                "suggested": True,
            }
        )
        tasks.insert({"tenant_key": B, "entity_type": "garden_object", "entity_key": compost, "status": "pending"})

        view = service.get_plan("site_a", tenant_key=A)

        assert view.object_task_counters[compost].open_task_count == 1  # open, own tenant, not a suggestion
        assert view.object_task_counters[compost].overdue_task_count == 1
        assert service.get_plan("site_a", tenant_key=A, include=frozenset({"plants"})).object_task_counters == {}

    def test_archived_slots_stay_out_of_the_plan(self, db, service) -> None:
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        db.collection(col.SLOTS).insert(
            {"slot_id": "BED_P1", "location_key": bed, "geometry": {"kind": "point", "origin": [0, 0]}}
        )
        db.collection(col.SLOTS).insert(
            {"slot_id": "BED_P2", "location_key": bed, "archived_at": "2026-01-01T00:00:00+00:00"}
        )
        assert [s.slot_id for s in service.get_plan("site_a", tenant_key=A).slots] == ["BED_P1"]

    def test_a_watering_on_an_archived_slot_still_dates_its_bed(self, db, service) -> None:
        """#2526: the read model maps watered slots to beds from its own slot read, archived slots included.

        Before #2526 ``last_waterings`` queried the slot-to-bed map itself over every slot of the beds; the read
        model now hands in the map it built from the one slot query. The archived slot's watering must still date
        the bed (a slot archived after the run closed was watered while it stood), and another tenant's watering
        on the same slot must not.
        """
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        live = db.collection(col.SLOTS).insert({"slot_id": "BED_P1", "location_key": bed})["_key"]
        archived = db.collection(col.SLOTS).insert(
            {"slot_id": "BED_P2", "location_key": bed, "archived_at": "2026-01-01T00:00:00+00:00"}
        )["_key"]
        recent = datetime.now(UTC) - timedelta(days=3)
        events = db.collection(col.WATERING_EVENTS)
        events.insert({"tenant_key": A, "watered_at": recent.isoformat(), "slot_keys": [archived]})
        events.insert({"tenant_key": B, "watered_at": datetime.now(UTC).isoformat(), "slot_keys": [archived, live]})

        view = service.get_plan("site_a", tenant_key=A)

        assert [s.key for s in view.slots] == [live]  # positive control: the archived slot is history, not a slot
        assert view.last_watered == {bed: recent.replace(microsecond=recent.microsecond // 1000 * 1000)}
        assert service.get_plan("site_a", tenant_key=A, include=frozenset({"plants"})).last_watered == {}

    def test_the_audit_list_is_newest_first_and_names_the_editor(self, db, service) -> None:
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        batch(service, [{"op": "delete", "entity": "location", "key": bed}], revision=2)
        entries = service.list_audit("site_a", tenant_key=A)
        assert [(e.revision, e.op) for e in entries] == [(3, "delete"), (1, "set_boundary")]
        assert entries[0].changed_by_name == "Sabine" and entries[0].summary == "Beet bed"
        assert service.list_audit("site_a", tenant_key=A, offset=1, limit=1)[0].revision == 1

    def test_a_large_garden_fits_the_response_budget_and_the_time_budget(self, db, service) -> None:
        """GP-NFR-002/031: 150 beds, 300 objects, 3 000 slots, 2 000 plants.

        Every bed carries a known sun profile, frost risk and drainage (#2538), the largest shape the lean site
        conditions take (the longest projected literals, a two-decimal hour): measured 2026-10-30 at 918 525
        bytes, against 888 225 bytes without them.

        **Measured against a ceiling, not against the spec's 500 KB.** The "large" class of §25.1 comes to
        about 0.85 MB of compact JSON in this shape (3 000 slots ≈ 0.43 MB, 2 000 plants ≈ 0.28 MB), because
        every slot and plant is an object with named fields. The ceiling below is the *measured* size with
        a margin: it stops the response from growing, it does not certify GP-NFR-031. The gap is a spec
        decision (compact encoding, paginated plants as §25.1 foresees from the load limit, or a larger
        budget) and is tracked in the issue named in the work package's report.
        """
        from app.api.v1.garden_plan.tenant_router import _plan_response

        first_save(service)
        seed_large_garden(db)
        started = time.perf_counter()
        view = service.get_plan("site_a", tenant_key=A)
        response = _plan_response(view)
        elapsed = time.perf_counter() - started
        size = len(response.model_dump_json(exclude_none=True).encode())

        assert (len(view.locations), len(view.garden_objects), len(view.slots), len(view.plants)) == (
            150,
            300,
            3000,
            2000,
        )
        assert size <= LARGE_PLAN_RESPONSE_CEILING_BYTES, f"{size} bytes"
        # A single sample on a shared CI runner (0.5-0.7 s measured there) cannot certify the 300 ms p95 of
        # GP-NFR-002; the p95 over 20 runs is `TestGetPlanBenchmark` below (WP 5.4). This bound only catches
        # an order-of-magnitude regression such as a per-slot query.
        assert elapsed <= 3.0, f"{elapsed:.3f} s (single sample, not a p95)"


#: GP-ACC-034: ``GET /plan`` runs 20 times on the "large" class; GP-NFR-030 / GP-NFR-002: p95 <= 300 ms.
BENCHMARK_RUNS = 20
GET_PLAN_P95_SPEC_SECONDS = 0.300
#: The regression ceiling: set 2026-10-20 at p95 0.82 s (median 0.54 s, unfrozen heap) against the `arangodb:3.12`
#: service container on a developer machine. Since #2526 the runs are measured with the start-up heap frozen
#: (2026-11-07: p95 0.18 s locally), so the ceiling is a coarse order-of-magnitude bound - an AQL scan per slot, a
#: per-plant query - and GP-NFR-030 itself, the test after it, is the one that catches a slower read.
GET_PLAN_P95_CEILING_SECONDS = 1.5


def p95(samples: list[float]) -> float:
    """Nearest-rank 95th percentile: with 20 runs this is the 19th value, so one slow run is tolerated."""
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def measure_get_plan(db, service) -> tuple[list[float], int]:
    """Seed the "large" class and run ``GET /plan`` ``BENCHMARK_RUNS`` times: the durations and the one body size.

    What is timed is the server's own work for the request: the read model (`get_plan`, the AQL and the
    domain views) and the response model with its JSON encoding - everything `GET /plan` does between the router
    receiving the request and the bytes leaving it. One untimed warm-up run first (the query plan and the
    connection pool are cold on the first request; the budget is a steady-state one).

    Under the process's GC policy: the server freezes its start-up heap at the end of the lifespan
    (:func:`app.common.gc_policy.freeze_startup_heap`, #2526), so the timed runs freeze what is alive before
    them - the test process's heap standing in for the server's start-up heap - and unfreeze it afterwards so
    the rest of the suite is collected as usual.
    """
    from app.api.v1.garden_plan.tenant_router import _plan_response

    first_save(service)
    seed_large_garden(db)

    def one_request() -> tuple[float, int]:
        started = time.perf_counter()
        view = service.get_plan("site_a", tenant_key=A)
        body = _plan_response(view).model_dump_json(exclude_none=True).encode()
        return time.perf_counter() - started, len(body)

    # Frozen before the warm-up, as the server freezes before its first request: what the first request leaves
    # alive (pool state, caches) stays collectable here exactly as it does there.
    already_frozen = gc.get_freeze_count() > 0
    freeze_startup_heap()
    try:
        one_request()
        runs = [one_request() for _ in range(BENCHMARK_RUNS)]
    finally:
        if not already_frozen:  # leave a policy someone else set in this process as it was
            gc.unfreeze()
    sizes = {size for _, size in runs}
    assert len(sizes) == 1, f"the same plan answered with different sizes: {sorted(sizes)}"
    return [duration for duration, _ in runs], sizes.pop()


class TestThePlanAsOfADay:
    """GP-API-001 ``as_of`` (#2901): ``planted_on <= as_of < removed_on``, inside the tenant-scoped statement.

    The plants are written through the production writer (``ArangoPlantInstanceRepository.create``), so the
    stored date format the AQL string comparison relies on is the one production stores, not one the test chose.
    The writer assigns the document key, so the plants are named by ``instance_id``.
    """

    @staticmethod
    def _plant(db, name: str, *, tenant: str, location: str, planted_on: date, removed_on: date | None) -> None:
        ArangoPlantInstanceRepository(db).create(
            PlantInstance(
                tenant_key=tenant,
                instance_id=name,
                species_key="sp",
                location_key=location,
                planted_on=planted_on,
                removed_on=removed_on,
                current_phase_key="ph_today",
            )
        )

    @pytest.fixture
    def bed(self, db, service) -> str:
        db.collection(col.SPECIES).insert({"_key": "sp", "scientific_name": "Solanum lycopersicum"})
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        self._plant(db, "tomato", tenant=A, location=bed, planted_on=date(2025, 5, 1), removed_on=date(2025, 6, 1))
        self._plant(db, "bean", tenant=A, location=bed, planted_on=date(2025, 6, 1), removed_on=None)
        # Another tenant's plant naming the bed through the whole window: the tenant predicate must hold it out.
        self._plant(db, "intruder", tenant=B, location=bed, planted_on=date(2025, 1, 1), removed_on=None)
        # A legacy row without ``planted_on`` cannot be dated and is never "standing on" a day.
        db.collection(col.PLANT_INSTANCES).insert(
            {"tenant_key": A, "instance_id": "undated", "species_key": "sp", "location_key": bed}
        )
        return bed

    @pytest.mark.parametrize(
        ("as_of", "expected"),
        [
            (date(2025, 4, 30), []),  # before planting
            (date(2025, 5, 1), ["tomato"]),  # the planting day counts
            (date(2025, 5, 31), ["tomato"]),  # during
            (date(2025, 6, 1), ["bean"]),  # the removal day no longer counts
            (date(2025, 12, 24), ["bean"]),  # after removal; the open removal counts as standing
        ],
    )
    def test_the_plants_that_stood_on_that_day(self, service, bed, as_of, expected) -> None:
        view = service.get_plan("site_a", tenant_key=A, as_of=as_of)

        assert sorted(p.instance_id for p in view.plants) == sorted(expected)
        assert all(p.phase_key is None for p in view.plants)  # today's phase is not that day's
        assert view.season_states == {bed: "planted" if expected else "empty"}
        assert [loc.key for loc in view.locations] == [bed]  # the structure is today's

    def test_without_as_of_the_read_is_todays_with_the_phase(self, service, bed) -> None:
        view = service.get_plan("site_a", tenant_key=A)
        # Unchanged reading: what stands now, with today's phase - the undated legacy row included, as before.
        assert sorted((p.instance_id, p.phase_key) for p in view.plants) == [("bean", "ph_today"), ("undated", None)]

    def test_the_other_tenant_reads_nothing_of_the_site_on_any_day(self, service, bed) -> None:
        with pytest.raises(NotFoundError):
            service.get_plan("site_a", tenant_key=B, as_of=date(2025, 5, 15))
        # Positive control: the owner reads the same day.
        owner = service.get_plan("site_a", tenant_key=A, as_of=date(2025, 5, 15))
        assert [p.instance_id for p in owner.plants] == ["tomato"]

    def test_the_repository_holds_the_foreign_plant_out_inside_the_statement(self, db, bed) -> None:
        """The read below the service: the date window and the tenant predicate are one statement."""
        data = ArangoGardenPlanRepository(db).load_read_model(
            "site_a", tenant_key=A, include_plants=True, include_tasks=False, as_of=date(2025, 3, 1)
        )
        assert data.plants == []  # the intruder stood there since January - of tenant B


class TestGetPlanBenchmark:
    """GP-ACC-034 / GP-NFR-030 / GP-NFR-031 / GP-NFR-040 as assertions, not as prose (WP 5.4, E-13)."""

    def test_get_plan_on_the_large_class_fits_one_megabyte_and_does_not_regress(self, db, service) -> None:
        """Size <= 1 000 000 bytes (GP-NFR-031, E-13) and p95 under the regression ceiling.

        Breaks if the answer grows past the 1 MB of E-13, or if the read slows past the ceiling: an AQL scan
        per slot, a per-plant query, or a much heavier response model.
        """
        durations, size = measure_get_plan(db, service)

        assert size <= LARGE_PLAN_RESPONSE_CEILING_BYTES, f"{size} bytes (ceiling {LARGE_PLAN_RESPONSE_CEILING_BYTES})"
        measured = p95(durations)
        assert measured <= GET_PLAN_P95_CEILING_SECONDS, (
            f"p95 {measured * 1000:.0f} ms over {BENCHMARK_RUNS} runs (regression ceiling "
            f"{GET_PLAN_P95_CEILING_SECONDS * 1000:.0f} ms); median {statistics.median(durations) * 1000:.0f} ms, "
            f"max {max(durations) * 1000:.0f} ms, {size} bytes"
        )

    def test_get_plan_on_the_large_class_meets_the_spec_p95_of_300_ms(self, db, service) -> None:
        """The spec value itself (GP-NFR-030): p95 <= 300 ms over 20 runs, under the process's GC policy (#2526)."""
        durations, _size = measure_get_plan(db, service)

        measured = p95(durations)
        assert measured <= GET_PLAN_P95_SPEC_SECONDS, (
            f"p95 {measured * 1000:.0f} ms over {BENCHMARK_RUNS} runs (spec {GET_PLAN_P95_SPEC_SECONDS * 1000:.0f} ms)"
        )


class TestAStaleReadCannotOverwriteWhatAnotherPathChanged:
    """Review F-01 — the batch writes the fields it changed, not the whole model it read earlier."""

    def test_a_z_order_change_leaves_a_status_set_after_the_read_alone(self, db) -> None:
        repo = ArangoGardenPlanRepository(db)
        service = GardenPlanService(ArangoSiteRepository(db), repo)
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        stale = repo.load_structure

        def read_then_change_elsewhere(site_key, *, tenant_key):
            result = stale(site_key, tenant_key=tenant_key)
            # PUT /locations, a status route, a soil edit … run outside the plan revision (GP-NFR-007).
            db.collection(col.LOCATIONS).update(
                {"_key": bed, "bed_status": "retired", "irrigation_zone_key": "zone_1", "soil_profile": {"ph": 6.5}}
            )
            return result

        repo.load_structure = read_then_change_elsewhere  # type: ignore[method-assign]
        batch(service, [{"op": "set_z_order", "entity": "location", "key": bed, "z_order": 9}], revision=2)

        stored = db.collection(col.LOCATIONS).get(bed)
        assert stored["z_order"] == 9
        assert (stored["bed_status"], stored["irrigation_zone_key"], stored["soil_profile"]) == (
            "retired",
            "zone_1",
            {"ph": 6.5},
        )

    def test_a_geometry_that_changes_kind_leaves_none_of_the_old_kinds_keys(self, db, service) -> None:
        first_save(service)
        bed = batch(service, [create("bed", rect(1, 1, 2, 1))], revision=1).key_map["bed"]
        triangle = {"kind": "polygon", "points": [[1, 1], [4, 1], [1, 4]]}
        batch(service, [{"op": "update_geometry", "entity": "location", "key": bed, "geometry": triangle}], revision=2)
        assert set(db.collection(col.LOCATIONS).get(bed)["geometry"]) == {"kind", "points", "rotation_deg"}
        service.get_plan("site_a", tenant_key=A)  # parses


class TestEveryRelationOfADeletedVertexGoes:
    """Review F-02 — the cascade is derived from the graph, not from the list ``delete_location`` carries."""

    def test_reservations_care_events_and_zone_links_do_not_dangle(self, db, service) -> None:
        first_save(service)
        keys = batch(
            service,
            [
                create("bed", rect(1, 1, 3, 2)),
                {
                    "op": "create_garden_object",
                    "temp_key": "barrel",
                    "data": {
                        "object_type": "water_source",
                        "geometry": {"kind": "point", "origin": [8, 8]},
                        "props": {"water_source_kind": "rain_barrel"},
                    },
                },
            ],
            revision=1,
        ).key_map
        slot = db.collection(col.SLOTS).insert({"slot_id": "BED_P1", "location_key": keys["bed"]})
        bed_id, barrel_id = f"{col.LOCATIONS}/{keys['bed']}", f"{col.GARDEN_OBJECTS}/{keys['barrel']}"
        relations = {
            col.RUN_PLANNED_AT: {"_from": "planting_runs/run_1", "_to": slot["_id"]},  # a run's reservation
            col.CARE_EVENT_AT: {"_from": "care_events/ev_1", "_to": bed_id},
            col.ZONE_COVERS: {"_from": "irrigation_zones/z_1", "_to": bed_id},
            col.ZONE_SUPPLIED_BY: {"_from": "irrigation_zones/z_1", "_to": barrel_id},
            col.PLACED_IN: {"_from": "plant_instances/historic", "_to": slot["_id"]},
        }
        for edge, doc in relations.items():
            db.collection(edge).insert(doc)
        survivor = db.collection(col.ZONE_COVERS).insert(
            {"_from": "irrigation_zones/z_1", "_to": "locations/elsewhere"}
        )

        batch(
            service,
            [
                {"op": "delete", "entity": "location", "key": keys["bed"]},
                {"op": "delete", "entity": "garden_object", "key": keys["barrel"]},
            ],
            revision=2,
        )

        for edge in relations:
            ends = {e["_from"] for e in db.collection(edge).all()} | {e["_to"] for e in db.collection(edge).all()}
            assert not ends & {bed_id, barrel_id, slot["_id"]}, f"{edge} still points at a deleted vertex"
        assert db.collection(col.ZONE_COVERS).get(survivor["_key"]) is not None  # positive control: other edges stay


class _LosesTheRace(ArangoGardenPlanRepository):
    """A repository whose transaction is overtaken: a rival commits between its read and its first write."""

    def __init__(self, db, rival) -> None:
        super().__init__(db)
        self._rival = rival

    def _take_revision(self, txn, write, revision) -> None:
        self._rival()
        super()._take_revision(txn, write, revision)


class TestTwoWritersAtOneRevisionGpAcc010:
    def test_the_loser_is_told_the_revision_conflict_not_a_write_conflict(self, db) -> None:
        winner_repo = ArangoGardenPlanRepository(db)
        winner = GardenPlanService(ArangoSiteRepository(db), winner_repo)
        first_save(winner)

        def rival() -> None:
            batch(winner, [create("winner", rect(1, 1))], revision=1)

        loser = GardenPlanService(ArangoSiteRepository(db), _LosesTheRace(db, rival))
        with pytest.raises(PlanRevisionConflictError) as conflict:
            batch(loser, [create("loser", rect(6, 6))], revision=1)

        assert conflict.value.current_revision == 2 and conflict.value.details[0]["changed_by"] == "Sabine"
        assert [loc["name"] for loc in db.collection(col.LOCATIONS).all()] == ["Beet winner"]
        assert db.collection(col.SITES).get("site_a")["plan"]["plan_revision"] == 2


def _underlay_record(key: str, *, tenant: str = A, category: str = AttachmentCategory.GARDEN_PLAN_UNDERLAY.value):
    return {
        "_key": key,
        "tenant_key": tenant,
        "mime_type": "image/png",
        "byte_size": 10,
        "sha256": key.ljust(64, "0"),
        "original_filename": "plan.png",
        "created_by": USER,
        "category": category,
        "storage_key": f"t/{tenant}/{category}/2026/10/{key}.png",
    }


class TestTheUnderlayIsWrittenOutsideTheRevision:
    """REQ-053 WP 7.14 (#2480): ``set_site_underlay`` merges one field, keeps the rest of the plan, obeys the tenant."""

    @staticmethod
    def _underlay(attachment_key: str = "att_1") -> SiteUnderlay:
        return SiteUnderlay.model_validate(
            {
                "attachment_key": attachment_key,
                "calibration": {"p1_px": [100, 200], "p2_px": [500, 200], "distance_m": 4.0},
                "origin": [1.0, 5.0],
                "rotation_deg": 30.0,
                "opacity": 0.4,
            }
        )

    def _plan(self, db, site_key: str = "site_a") -> dict:
        for key in ("att_1", "att_2"):
            if not db.collection(col.ATTACHMENTS).has(key):
                db.collection(col.ATTACHMENTS).insert(_underlay_record(key))
        db.collection(col.SITES).update(
            {
                "_key": site_key,
                "plan": {"boundary": _BOUNDARY, "plan_revision": 7, "north_angle_deg": 12.0, "default_grid_m": 0.1},
            }
        )
        return db.collection(col.SITES).get(site_key)["plan"]

    def test_it_sets_the_underlay_and_leaves_revision_boundary_and_the_rest_of_the_plan_alone(self, db) -> None:
        self._plan(db)
        repo = ArangoGardenPlanRepository(db)

        written, previous = repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay())

        plan = db.collection(col.SITES).get("site_a")["plan"]
        assert (written, previous) == (True, None)
        assert plan["underlay"]["attachment_key"] == "att_1" and plan["underlay"]["rotation_deg"] == 30.0
        assert plan["plan_revision"] == 7 and plan["boundary"] == _BOUNDARY and plan["north_angle_deg"] == 12.0
        assert db.collection(col.GARDEN_PLAN_AUDIT).count() == 0

    def test_a_second_write_replaces_it_whole_and_names_the_previous_picture(self, db) -> None:
        self._plan(db)
        repo = ArangoGardenPlanRepository(db)
        repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay("att_1"))

        written, previous = repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay("att_2"))

        assert (written, previous) == (True, "att_1")
        assert db.collection(col.SITES).get("site_a")["plan"]["underlay"]["attachment_key"] == "att_2"

    def test_none_removes_the_attribute_instead_of_storing_a_null(self, db) -> None:
        self._plan(db)
        repo = ArangoGardenPlanRepository(db)
        repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay())

        written, previous = repo.set_site_underlay("site_a", tenant_key=A, underlay=None)

        plan = db.collection(col.SITES).get("site_a")["plan"]
        assert (written, previous) == (True, "att_1")
        assert "underlay" not in plan and plan["plan_revision"] == 7

    def test_a_foreign_tenant_writes_nothing_and_the_owner_still_can(self, db) -> None:
        self._plan(db)
        repo = ArangoGardenPlanRepository(db)

        assert repo.set_site_underlay("site_a", tenant_key=B, underlay=self._underlay()) == (False, None)
        assert "underlay" not in db.collection(col.SITES).get("site_a")["plan"]
        assert repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay()) == (True, None)

    def test_a_site_without_a_plan_is_not_written(self, db) -> None:
        repo = ArangoGardenPlanRepository(db)

        assert repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay()) == (False, None)
        assert "plan" not in db.collection(col.SITES).get("site_a")

    def test_an_empty_tenant_is_refused(self, db) -> None:
        with pytest.raises(ValueError, match="tenant_key"):
            ArangoGardenPlanRepository(db).set_site_underlay("site_a", tenant_key="", underlay=None)

    def test_the_plan_batch_keeps_the_underlay_when_it_rewrites_the_plan(self, db) -> None:
        self._plan(db)
        repo = ArangoGardenPlanRepository(db)
        repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay())
        service = GardenPlanService(ArangoSiteRepository(db), repo)

        batch(service, [create("x", rect(1, 1))], revision=7)

        plan = db.collection(col.SITES).get("site_a")["plan"]
        assert plan["plan_revision"] == 8 and plan["underlay"]["attachment_key"] == "att_1"

    def test_the_named_attachment_is_touched_and_a_missing_foreign_or_other_record_is_refused(self, db) -> None:
        self._plan(db)
        db.collection(col.ATTACHMENTS).insert(_underlay_record("att_b", tenant=B))
        db.collection(col.ATTACHMENTS).insert(_underlay_record("att_plant", category=AttachmentCategory.PLANT.value))
        repo = ArangoGardenPlanRepository(db)

        for key in ("att_missing", "att_b", "att_plant"):
            with pytest.raises(PlanValidationError):
                repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay(key))
        assert "underlay" not in db.collection(col.SITES).get("site_a")["plan"]

        repo.set_site_underlay("site_a", tenant_key=A, underlay=self._underlay("att_1"))
        assert db.collection(col.ATTACHMENTS).get("att_1").get("updated_at")  # positive control: the bind writes


_UNDERLAY = TestTheUnderlayIsWrittenOutsideTheRevision._underlay


class _RemovalOvertaken(ArangoAttachmentRepository):
    """A removal whose reference scan has run when a rival commits, before its own remove."""

    def __init__(self, db, rival) -> None:
        super().__init__(db)
        self._rival = rival

    def _unreferenced_in(self, txn, attachment_id, tenant_key) -> bool:
        answer = super()._unreferenced_in(txn, attachment_id, tenant_key)
        self._rival()
        return answer


class _BindOvertaken(ArangoGardenPlanRepository):
    """An underlay write that has read the site when a rival commits, before it binds the attachment."""

    def __init__(self, db, rival) -> None:
        super().__init__(db)
        self._rival = rival

    def _bind_underlay_attachment(self, txn, attachment_key, *, tenant_key, now) -> None:
        self._rival()
        super()._bind_underlay_attachment(txn, attachment_key, tenant_key=tenant_key, now=now)


class TestTheReferenceCheckAndTheRemoveCannotBeSplit2545:
    """#2545 item 2: site B sets picture X while site A lets go of it - X is never deleted under B's reference.

    Before, the scan and the delete were two calls and the underlay write only read X: B's write landing between
    them left B naming a deleted picture. Now the scan and the remove are one transaction and the write touches X
    in its own, so the second of the two to commit conflicts. Both interleavings are driven here.
    """

    def _sites(self, db) -> None:
        db.collection(col.ATTACHMENTS).insert(_underlay_record("att_x"))
        db.collection(col.SITES).update({"_key": "site_a", "plan": {"plan_revision": 1}})
        db.collection(col.SITES).insert(
            {"_key": "site_c", "tenant_key": A, "name": "Garten C", "type": "outdoor", "plan": {"plan_revision": 1}}
        )

    def _names_x(self, db) -> bool:
        return (db.collection(col.SITES).get("site_c")["plan"].get("underlay") or {}).get("attachment_key") == "att_x"

    def test_a_bind_committed_after_the_scan_makes_the_remove_conflict_and_x_stays(self, db) -> None:
        self._sites(db)

        def rival() -> None:  # site C takes X after A's scan saw no reference
            ArangoGardenPlanRepository(db).set_site_underlay("site_c", tenant_key=A, underlay=_UNDERLAY("att_x"))

        with pytest.raises(WriteConflictError):
            _RemovalOvertaken(db, rival).remove_if_unreferenced("att_x", A)

        assert self._names_x(db)  # the race really happened
        assert db.collection(col.ATTACHMENTS).get("att_x") is not None
        # positive control: with C's reference visible, a later removal refuses without a conflict
        assert ArangoAttachmentRepository(db).remove_if_unreferenced("att_x", A) is None

    def test_a_remove_committed_after_the_bind_read_the_site_refuses_the_bind(self, db) -> None:
        self._sites(db)

        def rival() -> None:  # A removes X (nothing names it yet) while C's write is between its read and its bind
            assert ArangoAttachmentRepository(db).remove_if_unreferenced("att_x", A) is not None

        with pytest.raises(WriteConflictError):  # measured: the touch of a record removed meanwhile is 1200
            _BindOvertaken(db, rival).set_site_underlay("site_c", tenant_key=A, underlay=_UNDERLAY("att_x"))

        assert db.collection(col.ATTACHMENTS).get("att_x") is None  # the race really happened
        assert not self._names_x(db)

    def test_without_a_race_an_unreferenced_record_is_removed_and_a_referenced_one_stays(self, db) -> None:
        self._sites(db)
        db.collection(col.ATTACHMENTS).insert(_underlay_record("att_y"))
        ArangoGardenPlanRepository(db).set_site_underlay("site_c", tenant_key=A, underlay=_UNDERLAY("att_x"))
        repo = ArangoAttachmentRepository(db)

        removed = repo.remove_if_unreferenced("att_y", A)

        assert removed is not None and removed.key == "att_y"
        assert db.collection(col.ATTACHMENTS).get("att_y") is None
        assert repo.remove_if_unreferenced("att_x", A) is None and db.collection(col.ATTACHMENTS).get("att_x")
        assert repo.remove_if_unreferenced("att_y", A) is None  # idempotent
        assert repo.remove_if_unreferenced("att_x", B) is None  # another tenant's key removes nothing


class _UnderlayInsideTheBatch(ArangoGardenPlanRepository):
    """A plan batch at whose given step an underlay write of another request runs."""

    def __init__(self, db, rival, *, at: str) -> None:
        super().__init__(db)
        self._rival = rival
        self._at = at
        self.rival_error: Exception | None = None

    def _run_rival(self) -> None:
        try:
            self._rival()
        except Exception as exc:  # noqa: BLE001 - the rival's outcome is what the test inspects
            self.rival_error = exc

    def _take_revision(self, txn, write, revision) -> None:
        if self._at == "before_the_first_write":
            self._run_rival()
        super()._take_revision(txn, write, revision)

    def _write_site(self, txn, write, stored_plan, new_revision, now) -> None:
        if self._at == "while_the_batch_holds_the_site":
            self._run_rival()
        super()._write_site(txn, write, stored_plan, new_revision, now)


class TestTheBatchCannotOverwriteAParallelUnderlay2545:
    """#2545 item 5: ``_write_site`` writes the plan it read inside its transaction (``merge=False``).

    Measured, not assumed: an underlay committed after that read makes the batch's first write conflict (409, the
    underlay survives), and an underlay write while the batch holds the site conflicts itself (409 - it used to
    leak the driver's 1200 as a 500); the batch then keeps the underlay that was stored. No interleaving loses a
    write silently.
    """

    def _setup(self, db) -> GardenPlanService:
        TestTheUnderlayIsWrittenOutsideTheRevision()._plan(db)
        ArangoGardenPlanRepository(db).set_site_underlay("site_a", tenant_key=A, underlay=_UNDERLAY("att_1"))
        return GardenPlanService(ArangoSiteRepository(db), ArangoGardenPlanRepository(db))

    def _rival(self, db):
        def write() -> None:
            ArangoGardenPlanRepository(db).set_site_underlay("site_a", tenant_key=A, underlay=_UNDERLAY("att_2"))

        return write

    def test_an_underlay_committed_after_the_batch_read_survives_and_the_batch_is_told_to_reload(self, db) -> None:
        self._setup(db)
        repo = _UnderlayInsideTheBatch(db, self._rival(db), at="before_the_first_write")
        service = GardenPlanService(ArangoSiteRepository(db), repo)

        with pytest.raises(PlanRevisionConflictError):
            batch(service, [create("x", rect(1, 1))], revision=7)

        plan = db.collection(col.SITES).get("site_a")["plan"]
        assert repo.rival_error is None  # the rival committed inside the batch's window
        assert plan["underlay"]["attachment_key"] == "att_2" and plan["plan_revision"] == 7
        assert db.collection(col.LOCATIONS).count() == 0

    def test_an_underlay_write_while_the_batch_holds_the_site_is_a_conflict_not_a_500(self, db) -> None:
        self._setup(db)
        repo = _UnderlayInsideTheBatch(db, self._rival(db), at="while_the_batch_holds_the_site")
        service = GardenPlanService(ArangoSiteRepository(db), repo)

        batch(service, [create("x", rect(1, 1))], revision=7)

        assert isinstance(repo.rival_error, WriteConflictError), repo.rival_error
        plan = db.collection(col.SITES).get("site_a")["plan"]
        assert plan["plan_revision"] == 8 and plan["underlay"]["attachment_key"] == "att_1"
        assert db.collection(col.ATTACHMENTS).get("att_2").get("updated_at") is None  # the refused bind left nothing


# ── the bed list download (REQ-053 WP 8.25, #2668) ──────────────────────────────────────────────────


class TestTheBedListLabels:
    """The three reads the CSV bed list adds: type names, zone names and the members a bed is assigned to."""

    @pytest.fixture
    def seeded(self, db):
        db.collection(col.LOCATION_TYPES).update({"_key": "bed", "name_en": "Bed (en)"})
        db.collection(col.LOCATION_TYPES).update({"_key": "greenhouse", "name": "Gewächshaus"})
        db.collection(col.IRRIGATION_ZONES).insert_many(
            [
                {"_key": "zone_a", "tenant_key": A, "site_key": "site_a", "name": "Tropf Ost"},
                {"_key": "zone_b", "tenant_key": B, "site_key": "site_b", "name": "Bobs Zone"},
                # a zone stamped with another tenant on A's site is not A's
                {"_key": "zone_x", "tenant_key": B, "site_key": "site_a", "name": "Fremd"},
            ]
        )
        db.collection(col.USERS).insert_many(
            [{"_key": "u_ben", "display_name": "Ben"}, {"_key": "u_bob", "display_name": "Bob"}]
        )
        db.collection(col.MEMBERSHIPS).insert_many(
            [
                {"_key": "m_sabine", "user_key": USER, "tenant_key": A, "is_active": True},
                {"_key": "m_ben", "user_key": "u_ben", "tenant_key": A, "is_active": False},
                {"_key": "m_bob", "user_key": "u_bob", "tenant_key": B, "is_active": True},
                {"_key": "m_gone_user", "user_key": "u_gone", "tenant_key": A, "is_active": True},
            ]
        )
        db.collection(col.LOCATION_ASSIGNMENTS).insert_many(
            [
                {"membership_key": "m_sabine", "location_key": "bed_1", "tenant_key": A},
                {"membership_key": "m_ben", "location_key": "bed_1", "tenant_key": A},  # an ended membership
                {"membership_key": "m_bob", "location_key": "bed_1", "tenant_key": A},  # a foreign membership
                {"membership_key": "m_bob", "location_key": "bed_1", "tenant_key": B},  # a foreign assignment
                {"membership_key": "m_gone_user", "location_key": "bed_2", "tenant_key": A},
                {"membership_key": "m_missing", "location_key": "bed_2", "tenant_key": A},
            ]
        )
        return ArangoGardenPlanRepository(db)

    def test_the_type_names_in_both_languages(self, seeded) -> None:
        names = seeded.location_type_names(["bed", "greenhouse", "unknown"])

        assert {key: (value.name, value.name_en) for key, value in names.items()} == {
            "bed": ("Bed", "Bed (en)"),
            "greenhouse": ("Gewächshaus", None),
        }

    def test_the_zone_names_of_the_tenants_site_only(self, seeded) -> None:
        assert seeded.irrigation_zone_names("site_a", tenant_key=A) == {"zone_a": "Tropf Ost"}
        assert seeded.irrigation_zone_names("site_b", tenant_key=A) == {}

    def test_the_assignees_of_active_memberships_of_the_tenant(self, seeded) -> None:
        rows = seeded.location_assignees(["bed_1", "bed_2"], tenant_key=A)

        assert sorted((row.location_key, row.user_key, row.display_name) for row in rows) == [
            ("bed_1", USER, "Sabine"),
            ("bed_2", "u_gone", None),  # the account is gone: the service names it "anonymisiert"
        ]

    def test_an_empty_tenant_is_refused(self, seeded) -> None:
        with pytest.raises(ValueError):
            seeded.location_assignees(["bed_1"], tenant_key="")
        with pytest.raises(ValueError):
            seeded.irrigation_zone_names("site_a", tenant_key="")
