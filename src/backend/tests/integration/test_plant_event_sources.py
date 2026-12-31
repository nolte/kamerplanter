"""REQ-055 §11.2, F-25 — every source of the plant event index, written by its own repository against a real ArangoDB.

:data:`SOURCES` is the measured inventory: source x created / edited / deleted x expected event.
``tests/unit/guards/test_plant_event_sources_are_recorded.py`` covers the writers that go past the shared methods.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import pytest
from arango import ArangoClient

from app.common.dependencies import bind_plant_event_recorder
from app.common.source_changes import SOURCE_COLLECTIONS, source_change_batch
from app.data_access.arango import collections as col
from app.data_access.arango.attachment_repository import ArangoAttachmentRepository
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.care_event_repository import ArangoCareEventRepository
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.erasure_executor import ArangoErasureExecutor
from app.data_access.arango.feeding_repository import ArangoFeedingRepository
from app.data_access.arango.harvest_repository import ArangoHarvestRepository
from app.data_access.arango.ipm_repository import ArangoIpmRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.personal_data_repository import ArangoPersonalDataRepository
from app.data_access.arango.pest_detection_repository import ArangoPestDetectionRepository
from app.data_access.arango.plant_diagnosis_repository import ArangoPlantDiagnosisRepository
from app.data_access.arango.plant_diary_repository import ArangoPlantDiaryRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.data_access.arango.watering_repository import ArangoWateringRepository
from app.data_access.repositories.propagation_repository import PropagationRepository
from app.domain.engines.data_export_engine import DataExportEngine
from app.domain.engines.erasure_engine import ErasureEngine
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.interfaces.cv_diagnosis_adapter import DiseaseClassification
from app.domain.interfaces.pest_detection_adapter import PestFinding
from app.domain.models.attachment import Attachment
from app.domain.models.care_event import CareEvent
from app.domain.models.care_reminder import CareConfirmation
from app.domain.models.feeding_event import FeedingEvent
from app.domain.models.harvest import HarvestBatch
from app.domain.models.ipm import Inspection, TreatmentApplication
from app.domain.models.pest_detection import PestDetection
from app.domain.models.phase import PhaseHistory
from app.domain.models.plant_diagnosis_request import PlantDiagnosisRequest
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.propagation import PropagationEvent
from app.domain.models.watering_event import WateringEvent
from app.domain.models.watering_log import WateringLog
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

DATABASE = run_database_name("plant_event_sources")
A, B, USER = "ten_a", "ten_b", "u_1"
AT = datetime(2026, 5, 4, 9, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    system.create_database(DATABASE)
    db = client.db(DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in col.DOCUMENT_COLLECTIONS:
        db.create_collection(name)
    for name in col.EDGE_COLLECTIONS:
        db.create_collection(name, edge=True)
    db.collection(col.PLANT_EVENTS).add_persistent_index(fields=col.PLANT_EVENT_SOURCE_INDEX_FIELDS, unique=True)
    bind_plant_event_recorder(db)
    yield db
    system.delete_database(DATABASE)


@pytest.fixture
def db(database):
    for name in (*SOURCE_COLLECTIONS, col.PLANT_EVENTS, col.CARE_EVENT_AT, col.CARE_EVENT_FOR, col.PLACED_IN):
        database.collection(name).truncate()
    put(database, col.SITES, _key="site_a", tenant_key=A, name="A")
    put(database, col.LOCATIONS, _key="bed", site_key="site_a", name="Bed")
    put(database, col.SPECIES, _key="sp", scientific_name="Solanum lycopersicum")
    put(database, col.TREATMENTS, _key="tr", name="Soap")
    put(database, col.PESTS, _key="pest", scientific_name="Aphis")
    for key in ("s1", "s2"):
        put(database, col.SLOTS, _key=key, location_key="bed", slot_id=key)
    for key, slot in (("p1", "s1"), ("p2", "s2")):
        put(database, col.PLANT_INSTANCES, **plant_row(key, slot_key=slot))
    put(database, col.PLANT_INSTANCES, **plant_row("foreign", tenant_key=B, location_key="bed_b"))
    return database


def put(db, collection: str, **document: Any) -> None:
    db.collection(collection).insert(document, overwrite=True)


def plant_row(key: str, **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": A,
        "instance_id": key,
        "species_key": "sp",
        "location_key": "bed",
        "planted_on": "2026-03-01",
        **fields,
    }


def events(db, *, gone: bool = False) -> list[dict[str, Any]]:
    """The events of the timeline (``gone``: those whose source was deleted), by plant and type."""
    rows = [e for e in db.collection(col.PLANT_EVENTS).all() if (e.get("source_deleted_at") is not None) is gone]
    return sorted(rows, key=lambda e: (e["plant_instance_key"], e["event_type"], e["occurred_at"]))


def seen(db) -> list[tuple[str, str]]:
    return [(e["plant_instance_key"], e["event_type"]) for e in events(db)]


@dataclass(frozen=True)
class Source:
    """One row of the inventory table."""

    collection: str
    create: Callable[[Any], str]
    edit: dict[str, Any]
    expected: list[tuple[str, str]]
    origin: str
    actor: dict[str, Any]
    delete: Callable[[Any, str], Any] | None = None


def _generic(db, collection: str) -> BaseArangoRepository:
    """The shared write methods on ``collection``, as every repository inherits them."""
    return BaseArangoRepository(db, collection, dict)


BY_USER = {"kind": "user", "user_key": USER}
NOBODY = {"kind": "unknown", "user_key": None, "label": None}


def _diary(db, **fields: Any) -> str:
    entry = {"entry_type": "observation", "text": "secret words", "title": "secret title", **fields}
    return (
        ArangoPlantDiaryRepository(db)
        .create(PlantDiaryEntry(tenant_key=A, plant_key="p1", created_by=USER, **entry))
        .key
    )


def _care(db, **fields: Any) -> str:
    data = {"category": "pruning", "summary": "secret words", "plant_keys": ["p1"], "performed_by_user_key": USER}
    event = CareEvent(tenant_key=A, site_key="site_a", location_key="bed", performed_at=AT, **(data | fields))
    return ArangoCareEventRepository(db).insert(event, tenant_key=A).key


def _plant(db) -> str:
    plant = PlantInstance(
        tenant_key=A, instance_id="new", species_key="sp", location_key="bed", planted_on=date(2026, 5, 4)
    )
    return ArangoPlantInstanceRepository(db).create(plant).key


def _photo(db) -> str:
    """An upload, then the gallery of p1 naming it: only the second makes an event."""
    attachment = Attachment(
        tenant_key=A,
        mime_type="image/jpeg",
        byte_size=1,
        sha256="x",
        original_filename="secret.jpg",
        created_by=USER,
        category="plant",
        storage_key="k",
        taken_on=AT.date(),
    )
    key = ArangoAttachmentRepository(db).create(attachment).key
    plants = ArangoPlantInstanceRepository(db)
    plant = plants.get_or_raise("p1")
    plant.photo_refs = [key, *plant.photo_refs]
    plants.write_fields("p1", plant, ("photo_refs",))
    return key


def _confirmation(db, **fields: Any) -> str:
    data = {"reminder_type": "pest_check", "action": "confirmed", "confirmed_at": AT, "care_profile_key": "cp"}
    return ArangoCareReminderRepository(db).create_confirmation(CareConfirmation(plant_key="p1", **(data | fields))).key


def _pest_finding(**fields: Any) -> PestFinding:
    data = {"label": "aphid", "category": "pest", "common_name": "Blattlaus", "confidence": 0.9, "mode": "detection"}
    return PestFinding.model_construct(**(data | fields))


SOURCES = [
    Source(
        col.PLANT_INSTANCES,
        _plant,
        {"planted_on": "2026-05-05"},
        [("NEW", "planted")],
        "unknown",
        NOBODY,
        delete=lambda db, key: ArangoPlantInstanceRepository(db).delete(key),
    ),
    Source(col.PLANT_DIARY_ENTRIES, _diary, {"text": "other words"}, [("p1", "journal_entry")], "user", BY_USER),
    Source(
        col.WATERING_EVENTS,
        lambda db: (
            ArangoWateringRepository(db)
            .create(WateringEvent(tenant_key=A, watered_at=AT, volume_liters=2, plant_keys=["p1", "p2"]))
            .key
        ),
        {"volume_liters": 3},
        [("p1", "watered"), ("p2", "watered")],
        "unknown",
        NOBODY,
    ),
    Source(
        col.WATERING_LOGS,
        lambda db: (
            ArangoWateringLogRepository(db)
            .create(
                WateringLog(
                    tenant_key=A, logged_at=AT, volume_liters=2, plant_keys=["p1", "p2"], performed_by_user_key=USER
                )
            )
            .key
        ),
        {"volume_liters": 3},
        [("p1", "watered"), ("p2", "watered")],
        "user",
        BY_USER,
        delete=lambda db, key: ArangoWateringLogRepository(db).delete(key),
    ),
    Source(
        col.FEEDING_EVENTS,
        lambda db: ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT)).key,
        {"volume_applied_liters": 3},
        [("p1", "fertilized")],
        "unknown",
        NOBODY,
        delete=lambda db, key: ArangoFeedingRepository(db).delete(key),
    ),
    Source(
        col.PHASE_HISTORIES,
        lambda db: (
            ArangoLifecycleRepository(db)
            .create_phase_history(
                PhaseHistory(
                    plant_instance_key="p1",
                    phase_key="ph",
                    phase_name="flowering",
                    entered_at=AT,
                    transition_reason="auto_time_based",
                )
            )
            .key
        ),
        {"entered_at": "2026-05-05T00:00:00Z"},
        [("p1", "phase_changed")],
        "system",
        {"kind": "system"},
    ),
    Source(col.ATTACHMENTS, _photo, {"taken_on": "2026-05-05"}, [("p1", "photo_added")], "user", BY_USER),
    Source(
        col.HARVEST_BATCHES,
        lambda db: (
            ArangoHarvestRepository(db)
            .create_batch(
                HarvestBatch(tenant_key=A, plant_key="p1", harvest_date=AT, wet_weight_g=50, harvested_by_key=USER)
            )
            .key
        ),
        {"wet_weight_g": 60},
        [("p1", "harvested")],
        "user",
        BY_USER,
    ),
    Source(
        col.CARE_CONFIRMATIONS,
        _confirmation,
        {"confirmed_at": "2026-05-05T00:00:00Z"},
        [("p1", "care_done")],
        "unknown",
        NOBODY,
    ),
    Source(col.CARE_EVENTS, _care, {"performed_at": "2026-05-05T00:00:00Z"}, [("p1", "pruned")], "user", BY_USER),
    Source(
        col.TREATMENT_APPLICATIONS,
        lambda db: (
            ArangoIpmRepository(db)
            .create_treatment_application(
                TreatmentApplication(tenant_key=A, treatment_key="tr", plant_key="p1", applied_at=AT, applied_by="Kim")
            )
            .key
        ),
        {"dosage": 2},
        [("p1", "treatment_applied")],
        "user",
        {"kind": "user", "user_key": None, "label": "Kim"},
    ),
    Source(
        col.INSPECTIONS,
        lambda db: (
            ArangoIpmRepository(db)
            .create_inspection(
                Inspection(
                    tenant_key=A, plant_key="p1", inspected_at=AT, detected_pest_keys=["pest"], inspected_by_key=USER
                )
            )
            .key
        ),
        {"pressure_level": "high"},
        [("p1", "pest_detected")],
        "user",
        BY_USER,
    ),
    Source(
        col.PEST_DETECTIONS,
        lambda db: (
            ArangoPestDetectionRepository(db)
            .create(
                PestDetection(
                    tenant_key=A,
                    user_key=USER,
                    plant_instance_key="p1",
                    findings=[{**_pest_finding().model_dump(), "mode": _mode()}],
                )
            )
            .key
        ),
        {"is_confident": False},
        [("p1", "pest_detected")],
        "ai",
        {"kind": "ai", "user_key": None},
    ),
    Source(
        col.PLANT_DIAGNOSIS_REQUESTS,
        lambda db: (
            ArangoPlantDiagnosisRepository(db)
            .create(
                PlantDiagnosisRequest(
                    tenant_key=A,
                    user_key=USER,
                    plant_instance_key="p1",
                    image_hash="h",
                    classifications=[DiseaseClassification(label="mildew", category="disease", probability=0.8)],
                )
            )
            .key
        ),
        {"is_confident": True},
        [("p1", "disease_detected")],
        "ai",
        {"kind": "ai", "user_key": None},
    ),
    Source(
        col.PROPAGATION_EVENTS,
        lambda db: (
            PropagationRepository(db)
            .create_event(
                PropagationEvent(
                    tenant_key=A, method="cutting", parent_plant_keys=["p1"], child_plant_keys=["p2"], happened_at=AT
                )
            )
            .key
        ),
        {"status": "rooted"},
        [("p1", "propagated"), ("p2", "propagated")],
        "unknown",
        NOBODY,
    ),
]


def _mode() -> str:
    from app.common.enums import PestFindingMode

    return next(iter(PestFindingMode)).value


def test_the_table_names_every_source() -> None:
    assert sorted(s.collection for s in SOURCES) == sorted(SOURCE_COLLECTIONS)


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.collection)
def test_created_edited_deleted(db, source: Source) -> None:
    key = source.create(db)

    expected = [(key if plant == "NEW" else plant, kind) for plant, kind in source.expected]
    created = events(db)
    assert seen(db) == expected
    for event in created:
        assert event["tenant_key"] == A
        assert event["source_ref"] == {"collection": source.collection, "key": key, "changed_at": None}
        assert event["payload_version"] == 1
        assert event["origin"] == source.origin
        assert source.actor.items() <= event["actor"].items()
        assert "secret" not in str(event), "free text of the source stays in the source"

    _generic(db, source.collection)._update_doc_fields(key, source.edit)
    edited = events(db)
    assert [e["_key"] for e in edited] == [e["_key"] for e in created], "the same event, not a second one"
    assert {e["payload_version"] for e in edited} == {2}
    assert {e["origin"] for e in edited} == {source.origin}

    (source.delete or (lambda d, k: _generic(d, source.collection)._delete_doc(k)))(db, key)
    assert seen(db) == []


class TestPlants:
    def _write(self, db, key: str = "p1", **fields: Any) -> None:
        plants = ArangoPlantInstanceRepository(db)
        plant = plants.get_or_raise(key).model_copy(update=fields)
        plants.write_fields(key, plant, tuple(fields))

    def test_removal_is_an_event_and_taking_it_back_removes_it(self, db) -> None:
        self._write(db, removed_on=date(2026, 6, 1), termination_type="harvested")
        (event,) = events(db)
        assert (event["event_type"], event["occurred_at"]) == ("removed", "2026-06-01T00:00:00Z")
        assert event["payload"]["termination_type"] == "harvested"

        self._write(db, removed_on=None, termination_type=None)
        assert seen(db) == []

    def test_every_slot_move_is_an_event_also_back_again(self, db) -> None:
        for slot in ("s2", "s1", "s2"):
            self._write(db, slot_key=slot)
        assert [e["payload"]["to_slot_key"] for e in events(db)] == ["s2", "s1", "s2"]

    def test_another_field_is_no_event(self, db) -> None:
        self._write(db, plant_name="Mona")
        assert seen(db) == []

    def test_a_photo_taken_out_of_the_gallery_leaves_the_timeline(self, db) -> None:
        _photo(db)
        assert seen(db) == [("p1", "photo_added")]
        self._write(db, photo_refs=[])
        assert seen(db) == []

    def test_deleting_the_plant_deletes_its_events_only(self, db) -> None:
        ArangoWateringRepository(db).create(
            WateringEvent(tenant_key=A, watered_at=AT, volume_liters=2, plant_keys=["p1", "p2"])
        )
        ArangoPlantInstanceRepository(db).delete("p1")
        assert [e["plant_instance_key"] for e in db.collection(col.PLANT_EVENTS).all()] == ["p2"]


class TestCareLog:
    def test_a_bed_wide_line_reaches_the_plants_standing_there_that_day(self, db) -> None:
        put(db, col.PLANT_INSTANCES, **plant_row("later", planted_on="2026-06-01"))
        put(db, col.PLANT_INSTANCES, **plant_row("before", removed_on="2026-04-01"))
        _care(db, plant_keys=[])
        assert seen(db) == [("p1", "pruned"), ("p2", "pruned")]

    def test_a_line_about_another_source_is_no_second_event_but_says_who(self, db) -> None:
        with source_change_batch():
            feeding = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT))
            _care(db, category="feeding", source_ref={"collection": col.FEEDING_EVENTS, "key": feeding.key})
        (event,) = events(db)
        assert (event["event_type"], event["origin"], event["actor"]["user_key"]) == ("fertilized", "user", USER)

    def test_a_line_written_later_says_who_too(self, db) -> None:
        feeding = ArangoFeedingRepository(db).create(FeedingEvent(tenant_key=A, plant_key="p1", timestamp=AT))
        _care(db, category="feeding", source_ref={"collection": col.FEEDING_EVENTS, "key": feeding.key})
        (event,) = events(db)
        assert (event["origin"], event["actor"]["user_key"], event["payload_version"]) == ("user", USER, 1)

    def test_a_correction_goes_on_with_the_event(self, db) -> None:
        key = _care(db)
        (before,) = events(db)
        correction = CareEvent(
            tenant_key=A,
            site_key="site_a",
            location_key="bed",
            category="transplant",
            plant_keys=["p1"],
            performed_at=AT,
            supersedes_key=key,
            performed_by_user_key=USER,
        )
        stored = ArangoCareEventRepository(db).supersede(key, correction, tenant_key=A)
        (after,) = events(db)
        assert (after["_key"], after["event_type"], after["payload_version"]) == (before["_key"], "repotted", 2)
        assert after["source_ref"]["key"] == stored.key

    def test_a_cancellation_is_a_deletion(self, db) -> None:
        key = _care(db)
        ArangoCareEventRepository(db).void(key, tenant_key=A, voided_by=USER, reason="undo", at=AT)
        assert seen(db) == []

    def test_a_redaction_takes_the_name_out_of_the_event(self, db) -> None:
        key = _care(db, performed_by_user_key=None, performed_by_label="Frau Kim")
        assert events(db)[0]["actor"]["label"] == "Frau Kim"
        ArangoCareEventRepository(db).redact(key, tenant_key=A, redacted_by=USER, reason="name", at=AT)
        assert "Kim" not in str(events(db))

    @pytest.mark.parametrize("category", ["soil_analysis", "bed_status_change", "note"])
    def test_a_line_about_the_bed_alone_is_no_event(self, db, category: str) -> None:
        fields = (
            {"measurements": [{"parameter": "ph", "value": 6.5, "unit": "pH"}]} if category == "soil_analysis" else {}
        )
        _care(db, category=category, plant_keys=[], **fields)
        assert seen(db) == []

    def test_a_confirmed_watering_is_the_watering_with_its_performer(self, db) -> None:
        """The task queue's order: confirmation and care line first, the watering document after them."""
        with source_change_batch():
            confirmation = _confirmation(db, reminder_type="watering")
            _care(db, category="watering", source_ref={"collection": col.CARE_CONFIRMATIONS, "key": confirmation})
            ArangoWateringLogRepository(db).create(
                WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, plant_keys=["p1"])
            )
        (event,) = events(db)
        assert (event["event_type"], event["actor"]["user_key"]) == ("watered", USER)

    @pytest.mark.parametrize("fields", [{"action": "skipped"}, {"action": "snoozed"}])
    def test_only_a_confirmed_reminder_is_an_event(self, db, fields: dict[str, Any]) -> None:
        _confirmation(db, **fields)
        assert seen(db) == []


class TestOtherSources:
    @pytest.mark.parametrize(
        ("name", "label"), [("seedling", "germinated"), ("flowering", "flowering_started"), ("bolting", None)]
    )
    def test_germination_and_flowering_are_labels_of_the_phase_change(self, db, name: str, label: str | None) -> None:
        ArangoLifecycleRepository(db).create_phase_history(
            PhaseHistory(plant_instance_key="p1", phase_name=name, entered_at=AT, transition_reason="bin so weit")
        )
        (event,) = events(db)
        assert (event["event_type"], event["payload"]["label"]) == ("phase_changed", label)
        assert (event["origin"], event["actor"]["kind"]) == ("unknown", "unknown"), "a free reason names nobody"

    def test_where_a_plant_starts_is_no_change_and_closing_a_phase_is_no_edit(self, db) -> None:
        histories = ArangoLifecycleRepository(db)
        start = histories.create_phase_history(
            PhaseHistory(plant_instance_key="p1", phase_name="seedling", entered_at=AT, transition_reason="initial")
        )
        closed = start.model_copy(update={"exited_at": AT, "transition_reason": "manual"})
        histories.update_phase_history(start.key, closed, before=start)
        assert seen(db) == []

        change = histories.create_phase_history(
            PhaseHistory(plant_instance_key="p1", phase_name="flowering", entered_at=AT, transition_reason="manual")
        )
        histories.update_phase_history(change.key, change.model_copy(update={"exited_at": AT}), before=change)
        assert [(e["payload_version"], e["origin"]) for e in events(db)] == [(1, "user")]
        histories.delete_phase_history(change.key, before=change.model_copy(update={"exited_at": AT}), plant_key="p1")
        assert seen(db) == []

    @pytest.mark.parametrize(
        ("kind", "expected"),
        [("new_leaf", "new_leaf"), ("flower", "flower"), ("first_root", "milestone"), (None, "milestone")],
    )
    def test_the_kind_of_a_milestone_is_the_kind_of_the_event(self, db, kind: str | None, expected: str) -> None:
        _diary(db, entry_type="milestone", milestone_kind=kind)
        assert seen(db) == [("p1", expected)]

    def test_an_entry_that_changes_its_type_keeps_its_event(self, db) -> None:
        key = _diary(db)
        entries = ArangoPlantDiaryRepository(db)
        entry = entries.get_by_key(key)
        entries.update(key, entry.model_copy(update={"entry_type": "problem"}))
        assert [(e["event_type"], e["payload_version"]) for e in events(db)] == [("problem_noted", 2)]

    def test_a_milestone_that_loses_its_kind_loses_it_in_the_database_too(self, db) -> None:
        key = _diary(db, entry_type="milestone", milestone_kind="new_leaf")
        entries = ArangoPlantDiaryRepository(db)
        entries.update(key, entries.get_by_key(key).model_copy(update={"milestone_kind": None}))
        assert entries.get_by_key(key).milestone_kind is None
        assert [(e["event_type"], e["payload_version"]) for e in events(db)] == [("milestone", 2)]

    def test_what_a_machine_adds_to_an_entry_is_no_edit(self, db) -> None:
        key = _diary(db)
        _generic(db, col.PLANT_DIARY_ENTRIES)._update_doc_fields(key, {"analysis_state": "requested"})
        assert events(db)[0]["payload_version"] == 1

    def test_a_clean_check_is_no_event_until_it_names_a_pest(self, db) -> None:
        key = ArangoIpmRepository(db).create_inspection(Inspection(tenant_key=A, plant_key="p1", inspected_at=AT)).key
        assert seen(db) == []
        _generic(db, col.INSPECTIONS)._update_doc_fields(key, {"detected_pest_keys": ["pest"]})
        assert seen(db) == [("p1", "pest_detected")]

    def test_an_edit_that_drops_a_plant_drops_its_event(self, db) -> None:
        logs = ArangoWateringLogRepository(db)
        log = logs.create(WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, plant_keys=["p1", "p2"]))
        logs.update_fields(log.key, {"plant_keys": ["p2"]})
        assert seen(db) == [("p2", "watered")]


class TestUnresolvedPlants:
    """An event belongs to a plant: without one nothing is written, and the source stays as it is."""

    def _log(self, db, **fields: Any) -> str:
        """As a request would have stored it before its plant went away: past the write's own ownership check."""
        log = WateringLog(tenant_key=A, logged_at=AT, volume_liters=1, **fields)
        return _generic(db, col.WATERING_LOGS)._insert_doc(log)["_key"]

    def test_a_plant_that_is_gone_gets_none_and_the_others_theirs(self, db) -> None:
        key = self._log(db, plant_keys=["gone", "p1"])
        assert seen(db) == [("p1", "watered")]
        assert db.collection(col.WATERING_LOGS).has(key)

    def test_a_slot_stands_for_the_plant_in_it_and_an_empty_one_for_none(self, db) -> None:
        put(db, col.SLOTS, _key="empty", location_key="bed", slot_id="empty")
        self._log(db, slot_keys=["empty"])
        assert db.collection(col.PLANT_EVENTS).count() == 0
        self._log(db, slot_keys=["empty", "s2"])
        assert seen(db) == [("p2", "watered")]

    def test_a_plant_of_another_tenant_gets_none(self, db) -> None:
        self._log(db, plant_keys=["foreign", "p1"])
        assert seen(db) == [("p1", "watered")]

    def test_an_edit_whose_plant_is_gone_takes_the_event_out_of_the_timeline(self, db) -> None:
        key = self._log(db, plant_keys=["p1"])
        _generic(db, col.WATERING_LOGS)._update_doc_fields(key, {"plant_keys": ["gone"]})
        assert events(db) == []
        assert [e["plant_instance_key"] for e in events(db, gone=True)] == ["p1"]


class TestPersonalData:
    """REQ-055 §17.6/§37, F-25 acceptance-6 — over the engines' own plans."""

    OTHER = "u_2"

    def _recorded(self, db) -> None:
        for user in (USER, self.OTHER):
            for collection in (col.PEST_DETECTIONS, col.PLANT_DIAGNOSIS_REQUESTS):
                finding = next(s for s in SOURCES if s.collection == collection).create(db)
                _generic(db, collection)._update_doc_fields(finding, {"user_key": user})
            _care(db, performed_by_user_key=user, performed_by_label=f"Name of {user}")

    def test_an_account_erasure_removes_the_actor_and_the_findings_of_the_account_only(self, db) -> None:
        self._recorded(db)
        db.collection(col.PLANT_EVENTS).update_match({"actor.user_key": USER}, {"actor": {"label": "Name of u_1"}})
        assert len(events(db)) == 6

        plan = ErasureEngine().build_erasure_plan(USER)
        ArangoErasureExecutor(db).run_erasure_plan(plan, tombstone="anon_" + "0" * 16)

        left = events(db)
        assert USER not in {e["actor"]["user_key"] for e in left}
        assert "Name of u_1" not in str(left)
        assert sorted(e["event_type"] for e in left) == ["disease_detected", "pest_detected", "pruned", "pruned"]
        (own, others) = sorted((e for e in left if e["event_type"] == "pruned"), key=lambda e: e["actor"]["user_key"])
        assert own["actor"] == {"kind": "user", "user_key": "_anonymized", "label": ""}
        assert others["actor"]["user_key"] == self.OTHER
        assert db.collection(col.PLANT_EVENTS).count() == 4, "the events of the findings are gone, not hidden"

    def test_the_data_export_lists_the_events_the_account_caused(self, db) -> None:
        self._recorded(db)
        source = next(s for s in DataExportEngine().build_export_manifest(USER) if s.collection == col.PLANT_EVENTS)
        rows = ArangoPersonalDataRepository(db).collect_for_user(source, USER, [A])
        assert [row["event_type"] for row in rows] == ["pruned"]
        assert ArangoPersonalDataRepository(db).collect_for_user(source, USER, [B]) == []

    def test_a_tenant_erasure_deletes_the_events_of_the_tenant_only(self, db) -> None:
        _care(db)
        row = db.collection(col.PLANT_EVENTS).all().next()
        foreign = {name: value for name, value in row.items() if not name.startswith("_")}
        put(db, col.PLANT_EVENTS, **foreign | {"_key": "b", "tenant_key": B, "source_ref": {"key": "b"}})
        put(db, "tenants", _key=A, name="A")
        ArangoTenantErasureExecutor(db).run_tenant_erasure(
            TenantErasureEngine().build_plan(A), pseudonymize=lambda key: "anon_" + "0" * 16
        )
        assert [e["tenant_key"] for e in db.collection(col.PLANT_EVENTS).all()] == [B]
