"""#2138 (REQ-056 §8.4) — every key is new, every reference is rewritten, nothing foreign is carried."""

from __future__ import annotations

import io
import json
import zipfile
from itertools import count
from typing import Any

import pytest

from app.domain.engines.tenant_export_engine import TenantArchiveError, TenantArchiveWriter, read_tenant_archive
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import TenantArchive

SOURCE, TARGET = "ten-src", "ten-new"


def _archive(**collections: list[dict]) -> TenantArchive:
    return TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key=SOURCE,
        tenant={"name": "Garden", "slug": "garden"},
        collections=collections,
    )


def _engine(archive: TenantArchive, members: dict[str, str] | None = None) -> TenantImportEngine:
    keys = count(1)
    return TenantImportEngine(
        archive,
        target_tenant_key=TARGET,
        member_accounts=members or {},
        key_factory=lambda: f"new-{next(keys)}",
    )


def test_every_document_gets_a_new_key_and_internal_references_follow() -> None:
    archive = _archive(
        sites=[{"_key": "s1", "tenant_key": SOURCE}],
        locations=[{"_key": "l1", "site_key": "s1", "parent_location_key": "l1"}],
    )
    engine = _engine(archive)

    location = engine.remap_document("locations", archive.collections["locations"][0], catalogue={})

    site_key = engine.mapping["sites"]["s1"]
    assert location["_key"] == engine.mapping["locations"]["l1"] != "l1"
    assert location["site_key"] == site_key
    assert location["parent_location_key"] == location["_key"]


def test_a_row_of_another_tenant_refuses_the_archive() -> None:
    archive = _archive(sites=[{"_key": "s1", "tenant_key": "ten-foreign"}])
    with pytest.raises(TenantArchiveError):
        _engine(archive).remap_document("sites", archive.collections["sites"][0], catalogue={})


def test_accounts_are_mapped_or_pseudonymised() -> None:
    archive = _archive(
        plant_instances=[{"_key": "p1", "tenant_key": SOURCE}],
        plant_diary_entries=[
            {"_key": "d1", "tenant_key": SOURCE, "plant_key": "p1", "created_by": "old-lead"},
            {"_key": "d2", "tenant_key": SOURCE, "plant_key": "p1", "created_by": "old-grower"},
        ],
    )
    engine = _engine(archive, {"old-lead": "acc-lead"})
    rows = [
        engine.remap_document("plant_diary_entries", d, catalogue={})
        for d in archive.collections["plant_diary_entries"]
    ]

    assert [row["created_by"] for row in rows] == ["acc-lead", "_anonymized"]


def test_a_first_generation_tombstone_is_kept_but_a_tenant_bound_pseudonym_becomes_the_marker() -> None:
    """PRIV-238: an ``anon2_`` value is bound to its source tenant; in the target it would link tenants."""
    archive = _archive(
        plant_instances=[{"_key": "p1", "tenant_key": SOURCE}],
        plant_diary_entries=[
            {"_key": "d1", "tenant_key": SOURCE, "plant_key": "p1", "created_by": "anon_0123456789abcdef"},
            {"_key": "d2", "tenant_key": SOURCE, "plant_key": "p1", "created_by": "anon2_0123456789abcdef"},
        ],
    )
    engine = _engine(archive)
    rows = [
        engine.remap_document("plant_diary_entries", d, catalogue={})
        for d in archive.collections["plant_diary_entries"]
    ]

    assert [row["created_by"] for row in rows] == ["anon_0123456789abcdef", "_anonymized"]


def test_a_dangling_internal_pointer_is_cleared_never_kept() -> None:
    archive = _archive(plant_instances=[{"_key": "p1", "tenant_key": SOURCE, "mother_key": "gone", "slot_keys": []}])
    engine = _engine(archive)

    plant = engine.remap_document("plant_instances", archive.collections["plant_instances"][0], catalogue={})

    assert plant["mother_key"] is None
    assert engine.nulled_references == 1


def test_a_hybrid_catalogue_reference_is_kept_only_when_the_target_has_the_global_row() -> None:
    archive = _archive(plant_instances=[{"_key": "p1", "tenant_key": SOURCE, "species_key": "sp-1"}])
    engine = _engine(archive)
    assert engine.catalogue_requirements() == {"species": {"sp-1"}}

    kept = engine.remap_document(
        "plant_instances", archive.collections["plant_instances"][0], catalogue={"species/sp-1": "sp-1"}
    )
    cleared = engine.remap_document("plant_instances", archive.collections["plant_instances"][0], catalogue={})

    assert kept["species_key"] == "sp-1"
    assert cleared["species_key"] is None


def test_polymorphic_and_storage_references() -> None:
    archive = _archive(
        plant_instances=[{"_key": "p1", "tenant_key": SOURCE, "photo_refs": ["a1", f"t/{SOURCE}/plant/x.jpg"]}],
        attachments=[{"_key": "a1", "tenant_key": SOURCE, "storage_key": f"t/{SOURCE}/plant/2026/10/a1.jpg"}],
        tasks=[{"_key": "k1", "tenant_key": SOURCE, "entity_type": "plant_instance", "entity_key": "p1"}],
    )
    engine = _engine(archive)

    task = engine.remap_document("tasks", archive.collections["tasks"][0], catalogue={})
    attachment = engine.remap_document("attachments", archive.collections["attachments"][0], catalogue={})
    plant = engine.remap_document("plant_instances", archive.collections["plant_instances"][0], catalogue={})

    assert task["entity_key"] == engine.mapping["plant_instances"]["p1"]
    assert attachment["storage_key"] == f"t/{TARGET}/plant/2026/10/a1.jpg"
    assert plant["photo_refs"] == [engine.mapping["attachments"]["a1"], f"t/{TARGET}/plant/x.jpg"]


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (None, {"is_toxic_cats": True}),
        ("0120", {"is_toxic_cats": True}),
        ("0121", {"is_toxic_cats": True, "is_toxic_dogs": False, "severity": "none"}),
    ],
)
def test_an_older_archive_brings_no_unsourced_all_clear(level: str | None, expected: dict[str, object]) -> None:
    """Before v0121 a ``false`` could be the model default, and no migration runs over imported rows (#3456)."""
    stored = {"is_toxic_cats": True, "is_toxic_dogs": False, "severity": "none"}
    archive = _archive(species=[{"_key": "s", "tenant_key": SOURCE, "scientific_name": "Hedera", "toxicity": stored}])
    engine = _engine(archive.model_copy(update={"source_migration": level}))

    row = engine.remap_document("species", archive.collections["species"][0], catalogue={})

    assert row["toxicity"] == expected


def test_a_care_task_of_an_older_archive_gets_its_reminder_type() -> None:
    """The rows are inserted raw, and v0117 has already run on the target (#3398)."""
    care = {"tenant_key": SOURCE, "category": "care_reminder"}
    archive = _archive(
        tasks=[
            {"_key": "old", "name": "Monstera — watering", **care},
            {"_key": "renamed", "name": "Water the big one", "reminder_type": "watering", **care},
            {"_key": "unreadable", "name": "Water the big one", **care},
            {"_key": "other", "name": "Notes — watering", "tenant_key": SOURCE, "category": "maintenance"},
        ]
    )
    engine = _engine(archive)

    types = {
        row["_key"]: engine.remap_document("tasks", dict(row), catalogue={}).get("reminder_type")
        for row in archive.collections["tasks"]
    }

    assert types == {"old": "watering", "renamed": "watering", "unreadable": None, "other": None}


def test_an_undeclared_key_field_refuses_the_archive() -> None:
    archive = _archive(sites=[{"_key": "s1", "tenant_key": SOURCE, "brand_new_key": "x"}])
    with pytest.raises(TenantArchiveError) as refused:
        TenantImportEngine.validate_structure(archive)
    assert refused.value.code == "IMPORT_UNDECLARED_REFERENCE"
    assert refused.value.entries == ["sites.brand_new_key"]


def test_a_collection_the_import_never_writes_refuses_the_archive() -> None:
    archive = _archive(users=[{"_key": "u1", "email": "x@example.com"}])
    with pytest.raises(TenantArchiveError) as refused:
        TenantImportEngine.validate_structure(archive)
    assert refused.value.entries == ["users"]


def test_edges_keep_only_ends_with_a_place_in_the_target() -> None:
    archive = _archive(sites=[{"_key": "s1", "tenant_key": SOURCE}], locations=[{"_key": "l1", "site_key": "s1"}])
    engine = _engine(archive)

    inside = engine.remap_edge("contains", {"_key": "e1", "_from": "sites/s1", "_to": "locations/l1"}, catalogue={})
    to_tenant = {"_from": f"tenants/{SOURCE}", "_to": "sites/s1"}
    onto_tenant = engine.remap_edge("belongs_to_tenant", to_tenant, catalogue={})
    with pytest.raises(TenantArchiveError, match="starts at a row the archive does not bring"):
        engine.remap_edge("has_membership", {"_from": "users/u1", "_to": "sites/s1"}, catalogue={})
    onto_nothing = engine.remap_edge("located_in_zone", {"_from": "sites/s1", "_to": "hardiness_zones/z"}, catalogue={})

    assert inside == {
        "_from": f"sites/{engine.mapping['sites']['s1']}",
        "_to": f"locations/{engine.mapping['locations']['l1']}",
    }
    assert onto_tenant is not None and onto_tenant["_from"] == f"tenants/{TARGET}"
    assert onto_nothing is None


class TestTheArchiveFormat:
    def _write(self) -> bytes:
        buffer = io.BytesIO()
        writer = TenantArchiveWriter(buffer, max_bytes=None)
        writer.write_json("tenant.json", {"name": "Garden", "slug": "garden"})
        writer.write_lines("collections/sites.jsonl", [[{"_key": "s1", "tenant_key": SOURCE}]])
        writer.finish({"format": "kamerplanter-tenant-export/2", "source_tenant_key": SOURCE})
        return buffer.getvalue()

    def test_a_written_archive_reads_back(self) -> None:
        archive = read_tenant_archive(io.BytesIO(self._write()), max_uncompressed_bytes=10**6)
        assert archive.collections == {"sites": [{"_key": "s1", "tenant_key": SOURCE}]}

    def test_a_tampered_part_fails_its_checksum(self) -> None:
        source = zipfile.ZipFile(io.BytesIO(self._write()))
        tampered = io.BytesIO()
        with zipfile.ZipFile(tampered, "w") as out:
            for name in source.namelist():
                data = source.read(name)
                if name == "collections/sites.jsonl":
                    data = json.dumps({"_key": "s1", "tenant_key": "ten-foreign"}).encode() + b"\n"
                out.writestr(name, data)
        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(tampered.getvalue()), max_uncompressed_bytes=10**6)
        assert refused.value.code == "IMPORT_CHECKSUM_MISMATCH"

    def test_an_unknown_format_is_refused(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as out:
            out.writestr("manifest.json", json.dumps({"format": "kamerplanter-tenant-export/99", "files": {}}))
        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(buffer.getvalue()), max_uncompressed_bytes=10**6)
        assert refused.value.code == "IMPORT_FORMAT_UNSUPPORTED"

    def test_a_zip_bomb_is_refused_by_its_directory(self) -> None:
        with pytest.raises(TenantArchiveError):
            read_tenant_archive(io.BytesIO(self._write()), max_uncompressed_bytes=10)


def _site_with_underlay(attachment_key: str) -> dict:
    return {
        "_key": "s1",
        "tenant_key": SOURCE,
        "plan": {"plan_revision": 1, "underlay": {"attachment_key": attachment_key, "opacity": 0.5}},
    }


def test_an_underlay_follows_its_attachment_to_the_new_key() -> None:
    archive = _archive(sites=[_site_with_underlay("a1")], attachments=[{"_key": "a1", "tenant_key": SOURCE}])
    engine = _engine(archive)

    site = engine.remap_document("sites", archive.collections["sites"][0], catalogue={})

    assert site["plan"]["underlay"]["attachment_key"] == engine.mapping["attachments"]["a1"] != "a1"


def test_an_underlay_whose_attachment_is_not_in_the_archive_is_dropped_not_half_kept() -> None:
    archive = _archive(sites=[_site_with_underlay("missing")])
    engine = _engine(archive)

    site = engine.remap_document("sites", archive.collections["sites"][0], catalogue={})

    assert "underlay" not in site["plan"] and site["plan"]["plan_revision"] == 1


def test_remapping_a_row_twice_gives_the_same_row_because_the_archive_is_not_rewritten_in_place() -> None:
    """The validation pass and the write pass run on the same rows; a nested key must map both times."""
    archive = _archive(sites=[_site_with_underlay("a1")], attachments=[{"_key": "a1", "tenant_key": SOURCE}])
    engine = _engine(archive)
    row = archive.collections["sites"][0]

    first = engine.remap_document("sites", row, catalogue={})
    second = engine.remap_document("sites", row, catalogue={})

    assert first == second and row["plan"]["underlay"]["attachment_key"] == "a1"


class TestProvenanceReferences:
    """#2528: a bed's template and substrate are provenance - resolved like any catalogue key, never refusing."""

    @staticmethod
    def _bed_archive(**bed: object) -> TenantArchive:
        return _archive(
            sites=[{"_key": "s1", "tenant_key": SOURCE}],
            locations=[{"_key": "l1", "site_key": "s1", **bed}],
            plant_instances=[{"_key": "p1", "tenant_key": SOURCE, "species_key": "sp-1"}],
        )

    def test_a_provenance_key_is_optional_and_a_species_key_still_refuses(self) -> None:
        engine = _engine(self._bed_archive(template_key="tpl-gone", soil_profile={"substrate_key": "sub-gone"}))

        assert engine.catalogue_requirements() == {"species": {"sp-1"}}
        assert engine.optional_catalogue_requirements() == {
            "bed_templates": {"tpl-gone"},
            "substrates": {"sub-gone"},
        }

    def test_the_single_views_are_the_halves_of_catalogue_needs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """#2513 review R5: the two single views read :meth:`catalogue_needs` - one derivation, not two."""
        engine = _engine(self._bed_archive(template_key="tpl-gone"))
        pair = ({"species": {"sp-x"}}, {"bed_templates": {"tpl-x"}})
        monkeypatch.setattr(engine, "catalogue_needs", lambda: pair)

        assert engine.catalogue_requirements() is pair[0]
        assert engine.optional_catalogue_requirements() is pair[1]

    def test_a_provenance_key_held_by_the_archive_needs_no_catalogue(self) -> None:
        archive = self._bed_archive(template_key="tpl-1")
        archive.collections["bed_templates"] = [{"_key": "tpl-1", "tenant_key": SOURCE}]

        engine = _engine(archive)
        bed = engine.remap_document("locations", archive.collections["locations"][0], catalogue={})

        assert engine.optional_catalogue_requirements() == {}
        assert bed["template_key"] == engine.mapping["bed_templates"]["tpl-1"]
        assert engine.nulled_references == 0

    def test_a_missing_provenance_key_is_cleared_and_counted(self) -> None:
        archive = self._bed_archive(template_key="tpl-gone", soil_profile={"substrate_key": "sub-gone"})
        engine = _engine(archive)

        bed = engine.remap_document("locations", archive.collections["locations"][0], catalogue={})

        assert bed["template_key"] is None and bed["soil_profile"]["substrate_key"] is None
        assert engine.nulled_references == 2

    def test_an_existing_system_template_is_kept(self) -> None:
        archive = self._bed_archive(template_key="sys_bed_2x1", soil_profile={"substrate_key": "sub-global"})
        engine = _engine(archive)

        bed = engine.remap_document(
            "locations",
            archive.collections["locations"][0],
            catalogue={"bed_templates/sys_bed_2x1": "sys_bed_2x1", "substrates/sub-global": "sub-global"},
        )

        assert bed["template_key"] == "sys_bed_2x1" and bed["soil_profile"]["substrate_key"] == "sub-global"
        assert engine.nulled_references == 0


# ── F-32 (REQ-056 §12.4) — every row against the data model, a copy, the field never the value ──

_FORGED = "forged-value-xyz"
_VALID_TENANT = {"name": "Garden", "slug": "garden", "settings": {}}


def _modelled(tenant: dict | None = None, edges: dict[str, list[dict]] | None = None, **collections: list[dict]):
    return TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key=SOURCE,
        tenant=_VALID_TENANT if tenant is None else tenant,
        collections=collections,
        edges=edges or {},
    )


def _plant(key: str = "p1", **fields: object) -> dict:
    return {
        "_key": key,
        "tenant_key": SOURCE,
        "instance_id": f"PI-{key}",
        "species_key": "sp-1",
        "planted_on": "2026-03-01",
        **fields,
    }


def _bed(key: str = "l1", **fields: object) -> dict:
    return {"_key": key, "site_key": "s1", "name": "Bed", "area_m2": 2.0, **fields}


#: The target's catalogue rows the rows below name (the write resolves against the same set).
_CATALOGUE = {"species/sp-1": "sp-1"}
_SITE = {"_key": "s1", "tenant_key": SOURCE, "name": "Garden"}


def _check(archive: TenantArchive, **kwargs: object) -> None:
    """The document check as the service runs it: every row rewritten against the target's catalogue."""
    _engine(archive).validate_models(catalogue=_CATALOGUE, **kwargs)  # type: ignore[arg-type]


def _refusal(archive: TenantArchive, **kwargs: object) -> TenantArchiveError:
    with pytest.raises(TenantArchiveError) as caught:
        _check(archive, **kwargs)
    assert caught.value.code == "IMPORT_DOCUMENT_INVALID"
    return caught.value


class TestTheDocumentCheck:
    @pytest.mark.parametrize(
        ("collection", "row", "entry"),
        [
            ("plant_instances", _plant(failure_cause_class=_FORGED), "plant_instances/p1: failure_cause_class"),
            (
                "locations",
                _bed(soil_hazards=[{"hazard": _FORGED, "confirmed_at": "2026-01-01", "source": "lab_test"}]),
                "locations/l1: soil_hazards[0].hazard",
            ),
            (
                "plant_instances",
                {k: v for k, v in _plant().items() if k != "planted_on"},
                "plant_instances/p1: planted_on",
            ),
            ("locations", _bed(area_m2=[_FORGED]), "locations/l1: area_m2"),
        ],
        ids=["enum", "nested-enum", "missing-required", "wrong-type"],
    )
    def test_a_row_the_model_refuses_is_named_by_its_field(self, collection: str, row: dict, entry: str) -> None:
        refusal = _refusal(_modelled(sites=[_SITE], **{collection: [row]}))

        assert refusal.entries == [entry]
        assert _FORGED not in str(refusal) + repr(refusal.entries)

    def test_a_value_quoted_by_a_validator_message_stays_out(self) -> None:
        # ``BedSoilHazard._a_plausible_day`` quotes the date in its message; only the field path is kept.
        row = _bed(soil_hazards=[{"hazard": "clubroot", "confirmed_at": "2999-01-01", "source": "lab_test"}])

        refusal = _refusal(_modelled(sites=[_SITE], locations=[row]))

        assert refusal.entries == ["locations/l1: soil_hazards[0].confirmed_at"]
        assert "2999" not in repr(refusal.entries) + str(refusal)

    def test_every_bound_model_must_accept_the_row(self) -> None:
        from pydantic import BaseModel

        from app.domain.engines.tenant_document_check import archive_findings

        class Lenient(BaseModel):
            name: str

        class Strict(BaseModel):
            name: str
            colour: int

        rows = {"sites": [{"_key": "s1", "name": "Garden", "colour": _FORGED}]}

        assert archive_findings(_VALID_TENANT, rows, models={"sites": (Lenient,)}) == []
        assert archive_findings(_VALID_TENANT, rows, models={"sites": (Lenient, Strict)}) == ["sites/s1: colour"]

    def test_an_unchanged_row_passes_also_without_fields_added_later(self) -> None:
        # A plant from before F-19 and a bed from before F-20: no failure class, no soil hazards, no lighting.
        _check(
            _modelled(
                sites=[_SITE],
                plant_instances=[_plant()],
                locations=[_bed()],
            )
        )

    def test_the_check_validates_a_copy_and_changes_no_row(self) -> None:
        from pydantic import BaseModel, model_validator

        from app.domain.engines.tenant_document_check import archive_findings

        class Normalising(BaseModel):
            name: str

            @model_validator(mode="before")
            @classmethod
            def _strip(cls, data: dict) -> dict:
                data["name"] = data["name"].strip()  # mutates its input, as a careless validator may
                data["added"] = True
                return data

        row = {"_key": "s1", "name": "  Garden  "}
        before = json.dumps(row, sort_keys=True)

        assert archive_findings(_VALID_TENANT, {"sites": [row]}, models={"sites": (Normalising,)}) == []
        assert json.dumps(row, sort_keys=True) == before

    def test_the_entries_are_capped_at_200(self) -> None:
        rows = [_plant(f"p{i:03d}", failure_cause_class=_FORGED) for i in range(250)]

        refusal = _refusal(_modelled(plant_instances=rows))

        assert len(refusal.entries) == 200
        assert refusal.entries[0] == "plant_instances/p000: failure_cause_class"

    def test_the_check_beats_while_it_reads(self, monkeypatch) -> None:
        from app.domain.engines import tenant_document_check

        monkeypatch.setattr(tenant_document_check, "BEAT_EVERY_ROWS", 2)
        beats: list[int] = []

        _check(_modelled(plant_instances=[_plant(f"p{i}") for i in range(7)]), heartbeat=lambda: beats.append(1))

        assert len(beats) == 3

    def test_edges_are_not_model_checked(self) -> None:
        """acceptance-4 — no edge model exists; an edge's extra field is the importable-edge rules' business."""
        edge = {"_key": "e1", "_from": "sites/s1", "_to": "locations/l1", "anything": {"nested": [_FORGED]}}

        _check(_modelled(edges={"contains": [edge]}))

    def test_a_collection_no_code_writes_is_refused_not_imported(self) -> None:
        """Review SCR-003: ``diagnosis_requests`` has no model and no writer; an archive carrying it is forged."""
        from app.domain.engines.tenant_document_check import UNCHECKED_COLLECTIONS
        from app.domain.engines.tenant_export_engine import TenantExportEngine

        assert "diagnosis_requests" not in UNCHECKED_COLLECTIONS
        assert "diagnosis_requests" in TenantExportEngine.EXCLUDED
        with pytest.raises(TenantArchiveError) as caught:
            TenantImportEngine.validate_structure(
                _modelled(diagnosis_requests=[{"_key": "d1", "tenant_key": SOURCE, "whatever": _FORGED}])
            )
        assert caught.value.code == "IMPORT_FORMAT_UNSUPPORTED"
        assert caught.value.entries == ["diagnosis_requests"]

    def test_a_reference_the_rewrite_clears_is_checked_as_written(self) -> None:
        """Review SCR-001: a ``plant_key`` naming no plant of the archive is written as ``null``; refused here."""
        row = {
            "_key": "f1",
            "tenant_key": SOURCE,
            "plant_key": "ghost",
            "timestamp": "2026-03-01T10:00:00Z",
            "volume_applied_liters": 1.0,
        }

        refusal = _refusal(_modelled(feeding_events=[row]))

        assert refusal.entries == ["feeding_events/f1: plant_key"]

    def test_a_catalogue_reference_the_target_has_is_kept(self) -> None:
        """No dry run against an empty catalogue: the species the target has is no finding."""
        _check(_modelled(plant_instances=[_plant()]))
        with pytest.raises(TenantArchiveError) as caught:
            _engine(_modelled(plant_instances=[_plant()])).validate_models(catalogue={})
        assert caught.value.entries == ["plant_instances/p1: species_key"]  # what an empty set would have refused

    def test_a_dict_key_or_a_forbidden_field_name_never_shows(self) -> None:
        """Review SCR-002: a key of a ``dict`` field and an unknown field of a strict model are the archive's text."""
        rows = {
            "activities": [
                {"_key": "a1", "tenant_key": SOURCE, "name": "Prune", "recovery_days_by_species": {_FORGED: "x"}}
            ],
            "locations": [_bed(lighting={_FORGED: 1})],
            "sites": [_SITE],
        }

        refusal = _refusal(_modelled(**rows))

        assert _FORGED not in repr(refusal.entries)
        assert "locations/l1: lighting" in refusal.entries
        assert any(entry.startswith("activities/a1: recovery_days_by_species[key]") for entry in refusal.entries)

    def test_a_validator_that_breaks_refuses_the_row_without_its_text(self) -> None:
        """Review SCR-004: a ``TypeError`` from a validator is ``IMPORT_DOCUMENT_INVALID``, not ``IMPORT_FAILED``."""
        from pydantic import BaseModel, field_validator

        from app.domain.engines.tenant_document_check import archive_findings

        class Brittle(BaseModel):
            name: str

            @field_validator("name")
            @classmethod
            def _breaks(cls, value: str) -> str:
                raise TypeError(f"cannot handle {value}")

        rows = {"sites": [{"_key": "s1", "name": _FORGED}]}

        assert archive_findings(_VALID_TENANT, rows, models={"sites": (Brittle,)}) == ["sites/s1: (document)"]

    def test_the_entries_of_one_row_are_capped_by_the_budget(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Review SCR-006: one row with many refused fields does not format more than the list can hold."""
        from pydantic import BaseModel

        from app.domain.engines import tenant_document_check
        from app.domain.engines.tenant_document_check import archive_findings

        class Wide(BaseModel):
            values: list[int]

        formatted: list[object] = []
        real = tenant_document_check.field_path

        def counting(*args: Any, **kwargs: Any) -> str:
            formatted.append(args[0])
            return real(*args, **kwargs)

        monkeypatch.setattr(tenant_document_check, "field_path", counting)
        rows = {"sites": [{"_key": "s1", "values": [_FORGED] * 500}]}

        assert len(archive_findings(_VALID_TENANT, rows, models={"sites": (Wide,)}, limit=7)) == 7
        assert len(formatted) == 7, "the 500 errors of the row must be cut to the budget before they are formatted"


class TestTheTenantPartIsChecked:
    """acceptance-6 — ``tenant.json`` is taken as stated or refused, never replaced by a default."""

    @pytest.mark.parametrize(
        ("tenant", "entry"),
        [
            ({"slug": "garden", "settings": {}}, "tenant.json: name"),
            ({"name": 7, "slug": "garden", "settings": {}}, "tenant.json: name"),
            ({"name": " ", "slug": "garden", "settings": {}}, "tenant.json: name"),
            ({"name": "Garden", "settings": {}}, "tenant.json: slug"),
            ({"name": "Garden", "slug": "garden", "description": 7, "settings": {}}, "tenant.json: description"),
            ({"name": "Garden", "slug": "garden"}, "tenant.json: settings"),
            ({"name": "Garden", "slug": "garden", "settings": [_FORGED]}, "tenant.json: settings"),
            (
                {"name": "Garden", "slug": "garden", "settings": {"ai_features_enabled": [_FORGED]}},
                "tenant.json: settings.ai_features_enabled",
            ),
        ],
        ids=[
            "no-name",
            "name-type",
            "blank-name",
            "no-slug",
            "description-type",
            "no-settings",
            "settings-type",
            "settings-value",
        ],
    )
    def test_a_missing_or_mistyped_value_refuses(self, tenant: dict, entry: str) -> None:
        refusal = _refusal(_modelled(tenant=tenant))

        assert refusal.entries == [entry]
        assert _FORGED not in repr(refusal.entries)

    def test_an_absent_description_and_a_setting_that_is_not_imported_pass(self) -> None:
        # The export leaves out a description the tenant has none of; record_keeping is dropped before the founding.
        _check(_modelled(tenant={"name": "Garden", "slug": "garden", "settings": {"record_keeping": _FORGED}}))
