"""F-61 (#3393, REQ-056 §8.4) — every reference of an archive is declared, and none ends up naming another document."""

from __future__ import annotations

from itertools import count

import pytest

from app.domain.engines.care_event_backfill_mapper import SOURCE_COLLECTIONS
from app.domain.engines.tenant_export_engine import (
    TenantArchiveError,
    TenantExportEngine,
    TenantReference,
    history_keys,
    settle_history,
)
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.engines.watering_task_purity import plan_task_channel
from app.domain.models.pest_image import PestImageContribution
from app.domain.models.task import Task
from app.domain.models.tenant_export import TenantArchive

SOURCE, TARGET = "ten-src", "ten-new"


def _engine(
    *, edges: dict[str, list[dict]] | None = None, level: str | None = "0123", **collections: list[dict]
) -> TenantImportEngine:
    archive = TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key=SOURCE,
        source_migration=level,
        tenant={"name": "Garden", "slug": "garden"},
        collections=collections,
        edges=edges or {},
    )
    TenantImportEngine.validate_structure(archive)
    keys = count(1)
    return TenantImportEngine(
        archive, target_tenant_key=TARGET, member_accounts={}, key_factory=lambda: f"new-{next(keys)}"
    )


def _row(engine: TenantImportEngine, collection: str, *, existing: frozenset[str] = frozenset()) -> dict:
    return engine.remap_document(
        collection,
        engine._archive.collections[collection][0],
        catalogue={row_id: row_id.split("/", 1)[1] for row_id in existing},
    )


def _event(**fields: object) -> dict:
    return {"_key": "ce", "tenant_key": SOURCE, "category": "feeding", **fields}


class TestTheCareLog:
    def test_an_own_fertilizer_is_followed(self) -> None:
        engine = _engine(
            fertilizers=[{"_key": "f1", "tenant_key": SOURCE}],
            care_events=[_event(product_ref={"kind": "fertilizer", "key": "f1"})],
        )

        new_key = engine.mapping["fertilizers"]["f1"]
        assert _row(engine, "care_events")["product_ref"] == {"kind": "fertilizer", "key": new_key}
        assert engine.catalogue_needs() == ({}, {})

    def test_a_shared_fertilizer_is_looked_up_and_kept(self) -> None:
        engine = _engine(care_events=[_event(product_ref={"kind": "fertilizer", "key": "f-global"})])

        assert engine.catalogue_needs() == ({"fertilizers": {"f-global"}}, {})
        row = _row(engine, "care_events", existing=frozenset({"fertilizers/f-global"}))
        assert row["product_ref"] == {"kind": "fertilizer", "key": "f-global"}
        assert engine.nulled_references == 0

    @pytest.mark.parametrize("collection", SOURCE_COLLECTIONS)
    def test_the_mirrored_document_is_followed(self, collection: str) -> None:
        engine = _engine(
            **{collection: [{"_key": "d1", "tenant_key": SOURCE}]},
            care_events=[_event(source_ref={"collection": collection, "key": "d1"})],
        )

        assert _row(engine, "care_events")["source_ref"] == {
            "collection": collection,
            "key": engine.mapping[collection]["d1"],
        }

    @pytest.mark.parametrize(
        "reference",
        [
            {"source_ref": {"collection": "feeding_events", "key": "gone"}},
            {"source_ref": {"collection": "users", "key": "u1"}},
            {"product_ref": {"kind": "potion", "key": "gone"}},
        ],
    )
    def test_an_unresolvable_reference_is_emptied_as_a_whole_and_counted(self, reference: dict) -> None:
        engine = _engine(care_events=[_event(**reference)])

        row = _row(engine, "care_events")

        assert row[next(iter(reference))] is None
        assert engine.nulled_references == 1
        assert engine.catalogue_requirements() == {}  # never refuses the archive


class TestTheOriginOfACopy:
    @pytest.mark.parametrize(
        ("collection", "field", "catalogue"),
        [
            ("nutrient_plans", "cloned_from_key", "nutrient_plans"),
            ("workflow_templates", "source_workflow_key", "workflow_templates"),
            ("task_templates", "source_template_key", "task_templates"),
        ],
    )
    def test_a_missing_origin_is_emptied_and_an_existing_one_kept(
        self, collection: str, field: str, catalogue: str
    ) -> None:
        engine = _engine(**{collection: [{"_key": "c", "tenant_key": SOURCE, field: "origin"}]})

        assert engine.catalogue_needs() == ({}, {catalogue: {"origin"}})
        assert _row(engine, collection, existing=frozenset({f"{catalogue}/origin"}))[field] == "origin"
        assert engine.nulled_references == 0
        assert _row(engine, collection)[field] is None
        assert engine.nulled_references == 1

    def test_the_edge_onto_a_missing_origin_does_not_refuse_the_archive(self) -> None:
        edge = {"_from": "nutrient_plans/c", "_to": "nutrient_plans/origin"}
        engine = _engine(nutrient_plans=[{"_key": "c", "tenant_key": SOURCE}], edges={"cloned_from": [edge]})

        assert engine.catalogue_needs() == ({}, {"nutrient_plans": {"origin"}})
        assert engine.remap_edge("cloned_from", edge, catalogue={}) is None


class TestWhatWasGiven:
    """A product deleted in the source is settled by its export; one the target lacks refuses (#3393)."""

    ROW = {
        "_key": "e",
        "product_key": "gone",
        "fertilizers_used": [
            {"fertilizer_key": "gone", "ml_applied": 4.0},
            {"fertilizer_key": "here", "ml_applied": 1.0},
        ],
    }

    def test_the_import_refuses_a_product_the_archive_still_names(self) -> None:
        engine = _engine(feeding_events=[{**self.ROW, "tenant_key": SOURCE}])

        assert engine.catalogue_needs() == ({"fertilizers": {"gone", "here"}}, {})

    def test_the_export_empties_what_is_gone_and_keeps_the_dose(self) -> None:
        assert history_keys("feeding_events", self.ROW) == {"fertilizers": {"gone", "here"}}

        settled, emptied = settle_history("feeding_events", self.ROW, {"fertilizers": {"here"}})

        assert settled == {
            "_key": "e",
            "product_key": None,
            "fertilizers_used": [
                {"fertilizer_key": "", "ml_applied": 4.0},
                {"fertilizer_key": "here", "ml_applied": 1.0},
            ],
        }
        assert emptied == 2
        assert self.ROW["product_key"] == "gone"  # the stored row is not touched

    def test_the_export_empties_the_product_of_a_care_event_as_a_whole(self) -> None:
        event = _event(product_ref={"kind": "fertilizer", "key": "gone"})

        assert history_keys("care_events", event) == {"fertilizers": {"gone"}}
        settled, emptied = settle_history("care_events", event, {"fertilizers": set()})
        assert (settled["product_ref"], emptied) == (None, 1)
        assert settle_history("care_events", event, {"fertilizers": {"gone"}}) == (event, 0)

    def test_an_older_archive_still_loses_only_the_product_of_a_care_event(self) -> None:
        """Before v0123 no export looked at the pair, so the archive cannot say whether its source had the product."""
        event = _event(product_ref={"kind": "fertilizer", "key": "gone"})

        for level in (None, "0122"):
            engine = _engine(level=level, care_events=[event])
            assert engine.catalogue_needs() == ({}, {"fertilizers": {"gone"}})
            assert _row(engine, "care_events")["product_ref"] is None
        assert _engine(care_events=[event]).catalogue_needs() == ({"fertilizers": {"gone"}}, {})

    def test_a_dose_of_a_plan_still_refuses(self) -> None:
        """A plan is applied, not remembered: losing its product would change what it doses."""
        dosage = {"fertilizer_key": "gone", "ml_per_liter": 1.0}
        entry = {"_key": "e", "plan_key": "p", "delivery_channels": [{"fertilizer_dosages": [dosage]}]}
        engine = _engine(nutrient_plans=[{"_key": "p", "tenant_key": SOURCE}], nutrient_plan_phase_entries=[entry])
        assert engine.catalogue_requirements() == {"fertilizers": {"gone"}}
        assert history_keys("nutrient_plan_phase_entries", entry) == {}


def test_a_plan_of_a_phase_sequence_asks_for_a_sequence_or_a_lifecycle() -> None:
    engine = _engine(workflow_templates=[{"_key": "w", "tenant_key": SOURCE, "lifecycle_key": "seq-1"}])

    assert engine.catalogue_requirements() == {"phase_sequences|lifecycle_configs": {"seq-1"}}


def test_a_plan_of_an_older_archive_is_never_joined_to_the_steps_of_another_garden() -> None:
    """Before F-61 the steps of an own copy had no owner and stayed behind; the source still holds them."""
    edge = {"_from": "workflow_templates/w", "_to": "task_templates/step"}
    engine = _engine(workflow_templates=[{"_key": "w", "tenant_key": SOURCE}], edges={"wf_contains": [edge]})

    assert engine.remap_edge("wf_contains", edge, catalogue={"task_templates/step": "step"}) is None
    assert engine.nulled_references == 1


@pytest.mark.parametrize(
    ("collection", "field", "plans"),
    [
        ("task_templates", "workflow_template_key", "workflow_templates"),
        ("workflow_phases", "workflow_template_key", "workflow_templates"),
        ("nutrient_plan_phase_entries", "plan_key", "nutrient_plans"),
    ],
)
class TestAPartOfAPlanTravelsWithItsPlan:
    """The readers of a plan select its parts by the plan alone: a part under a shared plan reaches every garden."""

    def test_a_part_of_a_plan_outside_the_archive_is_refused(self, collection: str, field: str, plans: str) -> None:
        engine = _engine(**{collection: [{"_key": "part", "tenant_key": SOURCE, field: "shared-plan"}]})

        with pytest.raises(TenantArchiveError) as refused:
            engine.validate_documents()

        assert refused.value.code == "IMPORT_FORMAT_UNSUPPORTED"
        assert refused.value.entries == [f"{collection}/part"]

    @pytest.mark.parametrize("plan", ["own-plan", None, ""])
    def test_a_part_of_an_archived_plan_or_of_none_is_taken(
        self, collection: str, field: str, plans: str, plan: str | None
    ) -> None:
        rows = {
            plans: [{"_key": "own-plan", "tenant_key": SOURCE}],
            collection: [{"_key": "part", "tenant_key": SOURCE, field: plan}],
        }

        _engine(**rows).validate_documents()


def test_the_marker_of_the_migration_stays_behind() -> None:
    """``down`` of v0123 empties the steps it marked in this installation, never an imported one."""
    engine = _engine(
        task_templates=[{"_key": "step", "tenant_key": SOURCE, "tenant_key_stamped_by": "v0123"}],
    )

    assert "tenant_key_stamped_by" not in _row(engine, "task_templates")


class TestPhotos:
    def test_a_pest_photo_follows_its_attachment(self) -> None:
        engine = _engine(
            attachments=[{"_key": "a1", "tenant_key": SOURCE}],
            pest_image_contributions=[{"_key": "i1", "tenant_key": SOURCE, "attachment_id": "a1"}],
        )
        assert _row(engine, "pest_image_contributions")["attachment_id"] == engine.mapping["attachments"]["a1"]

    def test_a_pest_photo_whose_picture_is_gone_names_nothing_and_stays_readable(self) -> None:
        """The field is required: an emptied one would refuse the whole archive, a kept one could name a foreign row."""
        engine = _engine(
            pest_image_contributions=[
                {"_key": "i1", "tenant_key": SOURCE, "attachment_id": "gone", "pest_key": "p", "contributed_by": "u"}
            ]
        )
        row = _row(engine, "pest_image_contributions", existing=frozenset({"pests/p"}))

        assert row["attachment_id"].startswith("new-") and row["attachment_id"] != row["_key"]
        assert PestImageContribution.model_validate(row)
        assert engine.nulled_references == 1

    def test_the_photos_an_analysis_looked_at_are_followed(self) -> None:
        engine = _engine(
            attachments=[{"_key": "a1", "tenant_key": SOURCE}],
            plant_diary_entries=[
                {"_key": "d", "tenant_key": SOURCE, "analysis": {"analyzed_photo_ids": ["a1", "gone"]}}
            ],
        )
        analysis = _row(engine, "plant_diary_entries")["analysis"]
        assert analysis["analyzed_photo_ids"] == [engine.mapping["attachments"]["a1"]]


def test_the_person_who_switched_a_device_is_no_account_of_the_target() -> None:
    engine = _engine(control_events=[{"_key": "e", "tenant_key": SOURCE, "triggered_by_user": "u-1"}])
    assert _row(engine, "control_events")["triggered_by_user"] == "_anonymized"


def test_a_watering_plan_task_is_still_recognised_as_one() -> None:
    """The generator reads the run and the channel off the name; with the old run key it would ask a second time."""
    engine = _engine(
        planting_runs=[{"_key": "r1", "tenant_key": SOURCE}],
        tasks=[
            {"_key": "t", "tenant_key": SOURCE, "planting_run_key": "r1", "name": "watering:r1:drip:2026-12-30"},
        ],
    )
    row = _row(engine, "tasks")
    assert row["name"] == f"watering:{engine.mapping['planting_runs']['r1']}:drip:2026-12-30"
    assert plan_task_channel(Task.model_validate(row)) == (True, "drip")


def test_the_edge_of_a_propagated_plant_does_not_refuse_the_archive() -> None:
    """#3468 rewrote ``propagation_event_key``, but the structure check still refused it as undeclared."""
    edge = {"_from": "plant_instances/a", "_to": "plant_instances/m", "propagation_event_key": "e1"}
    engine = _engine(
        plant_instances=[{"_key": "m", "tenant_key": SOURCE}, {"_key": "a", "tenant_key": SOURCE}],
        propagation_events=[{"_key": "e1", "tenant_key": SOURCE}],
        edges={"descended_from": [edge]},
    )
    rewritten = engine.remap_edge("descended_from", edge, catalogue={})
    assert rewritten is not None
    assert rewritten["propagation_event_key"] == engine.mapping["propagation_events"]["e1"]


class TestAnUndeclaredReferenceRefusesTheArchive:
    @pytest.mark.parametrize(
        ("row", "path"),
        [
            ({"origin": {"kind": "tank", "key": "t1"}}, "origin.key"),
            ({"links": [{"to": {"collection": "tanks", "key": "t1"}}]}, "links.to.key"),
            ({"picture": {"attachment_id": "a1"}}, "picture.attachment_id"),
        ],
    )
    def test_at_run_time(self, row: dict, path: str) -> None:
        with pytest.raises(TenantArchiveError) as refused:
            _engine(sites=[{"_key": "s1", "tenant_key": SOURCE, **row}])
        assert refused.value.code == "IMPORT_UNDECLARED_REFERENCE"
        assert refused.value.entries == [f"sites.{path}"]

    def test_what_a_person_typed_in_is_no_reference(self) -> None:
        typed = {"measurements": {"brix": {"kind": "refractometer", "key": "A"}}}
        engine = _engine(harvest_observations=[{"_key": "h", "plant_key": "p", **typed}])
        assert _row(engine, "harvest_observations")["measurements"] == typed["measurements"]


class TestTheContractOfTheDeclarations:
    @pytest.mark.parametrize(
        ("path", "reference"),
        [
            ("product_ref", TenantReference(kind="polymorphic", discriminator="kind", whole_object=True)),
            ("product_ref.key", TenantReference(kind="internal", targets=("tanks",), whole_object=True)),
            ("task_key", TenantReference(kind="internal", targets=("tasks",), required=True)),
        ],
    )
    def test_a_declaration_the_import_cannot_apply_is_refused(
        self, path: str, reference: TenantReference, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(TenantExportEngine, "COLLECTION_REFERENCES", {"care_events": {path: reference}})
        with pytest.raises(ValueError, match=rf"care_events\.{path}"):
            TenantExportEngine.validate()
