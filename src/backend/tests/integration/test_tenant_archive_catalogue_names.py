"""F-56 (#3393, REQ-056 §8.4, AK-69) - what a garden archive does when a catalogue entry has no single place.

Refusals name the entry as the archive does and write nothing; the export of a garden succeeds although only an admin
can settle an entry. The move between two seeded installations is in ``test_tenant_import_foreign_installation.py``.
"""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

import pytest

from app.api.v1.tenant_exports.schemas import TenantExportResponse
from app.common.async_bridge import run_async
from app.common.exceptions import NotFoundError
from app.domain.engines import tenant_export_engine
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS
from app.domain.engines.tenant_export_engine import manifest_signature
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import TenantExportRequest
from app.domain.services.tenant_export_service import StepUpFactors
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    LEAD,
    SIGNING_KEY,
    A,
    B,
    _export,
    _parts,
    _person,
    _prechecked,
    _request_and_run,
    _seed_tenant,
    _service,
    _start,
    source,
    target,
)

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]


def _written(db: Any) -> dict[str, Any]:
    """Everything an import could have touched: the tenants, the grants and every row of every catalogue."""
    names = ("tenants", "memberships", "tenant_has_access", *CATALOGUE_KEYS)
    return {name: {row["_key"]: row["_rev"] for row in db.collection(name)} for name in names}


def _refused(db: Any, archive: bytes, tmp_path: Any) -> tuple[str | None, list[tuple[str, str, str]]]:
    before = _written(db)
    finished = _request_and_run(_service(db, tmp_path / "dst"), archive, {})
    assert finished.status == "failed", finished
    assert finished.target_tenant_key is None
    assert _written(db) == before
    listed = [(r.catalogue, r.name, r.reason) for r in finished.catalogue_refusals]
    assert finished.failure_entries == sorted(f"{catalogue}/{name}" for catalogue, name, _ in listed)
    return finished.failure_reason, listed


def _imported(db: Any, archive: bytes, tmp_path: Any) -> dict[str, Any]:
    """The garden's one plant after an import that completed."""
    finished = _request_and_run(_service(db, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    (plant,) = db.collection("plant_instances").find({"tenant_key": finished.target_tenant_key})
    return dict(plant)


def _exported(db: Any, tmp_path: Any) -> tuple[bytes, list[tuple[str, str, str]]]:
    archive = _export(_service(db, tmp_path / "src"), db, A)
    newest = max(db.collection("tenant_export_requests"), key=lambda row: row["requested_at"])
    return archive, [(n["catalogue"], n["name"], n["reason"]) for n in newest.get("catalogue_notes", [])]


def _twin(db: Any, collection: str, key: str) -> str:
    """A second shared row with the same name, as an installation from before F-55 may hold one."""
    row = {name: value for name, value in db.collection(collection).get(key).items() if name[:1] != "_"}
    # The stored identity is unique; a row the migration could not settle stands without it.
    row.pop("catalogue_identity", None)
    return str(db.collection(collection).insert(row)["_key"])


# ── acceptance-3: missing or doubled in the target ────────────────────


def test_a_missing_entry_refuses_and_leaves_the_target_as_it_was(source, target, tmp_path) -> None:  # noqa: F811
    _seed_tenant(source, A)
    archive, notes = _exported(source, tmp_path)
    target.collection("pests").delete("pest-1")
    assert notes == []
    assert _refused(target, archive, tmp_path) == (
        "IMPORT_MISSING_CATALOG_ENTRIES",
        [("pests", "Tetranychus urticae", "missing")],
    )


def test_an_entry_the_target_has_twice_refuses(source, target, tmp_path) -> None:  # noqa: F811
    seeded = _seed_tenant(source, A)
    plan = {"name": "Tomato on coco", "tenant_key": ""}
    source.collection("nutrient_plans").insert({"_key": "np-src", **plan})
    source.collection("plant_instances").update({"_key": seeded["plant"], "nutrient_plan_key": "np-src"})
    target.collection("nutrient_plans").insert({"_key": "np-dst", **plan})
    _twin(target, "nutrient_plans", "np-dst")
    archive, _ = _exported(source, tmp_path)
    assert _refused(target, archive, tmp_path) == (
        "IMPORT_AMBIGUOUS_CATALOG_ENTRIES",
        [("nutrient_plans", "Tomato on coco", "ambiguous")],
    )


def _borrow(db: Any) -> tuple[str, str]:
    """Garden B shares a species and its cultivar with garden A, whose plant uses both."""
    seeded, _ = _seed_tenant(db, A), _seed_tenant(db, B)
    species = f"{B}-sp-own"
    db.collection("cultivars").insert({"_key": "cv-b", "species_key": species, "name": "Rara", "tenant_key": B})
    for row_id in (f"species/{species}", "cultivars/cv-b"):
        db.collection("tenant_has_access").insert({"_from": f"tenants/{A}", "_to": row_id})
    plant = {"_key": seeded["plant"], "species_key": species, "cultivar_key": "cv-b"}
    db.collection("plant_instances").update(plant)
    db.collection("compatible_with").insert({"_from": f"species/{seeded['sp-own']}", "_to": f"species/{species}"})
    db.collection("garden_phase_targets").insert(
        {"tenant_key": A, "species_key": species, "phase_name": "flowering", "photoperiod_hours": 12.0}
    )
    return species, "cv-b"


def test_a_shared_species_and_cultivar_are_found_in_the_shared_catalogue(source, target, tmp_path) -> None:  # noqa: F811
    _borrow(source)
    names = {"scientific_name": f"Capsicum {B}", "scientific_name_normalized": f"capsicum {B}"}
    target.collection("species").insert({"_key": "dst-sp", **names, "tenant_key": ""})
    target.collection("cultivars").insert({"_key": "dst-cv", "species_key": "dst-sp", "name": "Rara"})
    archive, notes = _exported(source, tmp_path)
    # In the source nobody has them in the shared catalogue: an import there would refuse, and the export says so.
    assert sorted(notes) == [
        ("cultivars", f"Capsicum {B} / Rara", "missing"),
        ("species", f"Capsicum {B}", "missing"),
    ]

    plant = _imported(target, archive, tmp_path)

    assert (plant["species_key"], plant["cultivar_key"]) == ("dst-sp", "dst-cv")
    (beside,) = target.collection("compatible_with").find({"_to": "species/dst-sp"})
    own = target.collection("species").get(beside["_from"])
    assert (own["scientific_name"], own["tenant_key"]) == (f"Capsicum {A}", plant["tenant_key"])
    targets = target.collection("garden_phase_targets").find(
        {"tenant_key": plant["tenant_key"], "species_key": "dst-sp"}
    )
    assert [row["phase_name"] for row in targets] == ["flowering"]
    assert target.collection("tenant_has_access").count() == 0


def test_control_profiles_point_at_the_species_of_the_target(source, target, tmp_path) -> None:  # noqa: F811
    """F-60: another garden's species and a shared one have other keys in the target; the profile follows the name."""
    species, _ = _borrow(source)
    names = {"scientific_name": f"Capsicum {B}", "scientific_name_normalized": f"capsicum {B}"}
    target.collection("species").insert({"_key": "dst-sp", **names, "tenant_key": ""})
    target.collection("cultivars").insert({"_key": "dst-cv", "species_key": "dst-sp", "name": "Rara"})
    shared = target.collection("species").get("sp-global")
    target.collection("species").delete("sp-global")
    target.collection("species").insert(
        {"_key": "dst-global", **{name: value for name, value in shared.items() if name[:1] != "_"}}
    )
    target.collection("lifecycle_configs").update({"_key": "lc-global", "species_key": "dst-global"})
    for key in (species, "sp-global"):
        source.collection("phase_control_profiles").insert(
            {"tenant_key": A, "name": key, "species_key": key, "phase_name": "flowering", "transition_days": 7}
        )
    archive, _ = _exported(source, tmp_path)

    garden = _imported(target, archive, tmp_path)["tenant_key"]

    arrived = target.collection("phase_control_profiles").find({"tenant_key": garden})
    assert {row["name"]: row["species_key"] for row in arrived} == {species: "dst-sp", "sp-global": "dst-global"}


@pytest.mark.parametrize("owner", [None, "ten-somebody"], ids=["absent", "another-garden-has-it"])
def test_a_shared_species_without_a_shared_namesake_refuses(source, target, tmp_path, owner) -> None:  # noqa: F811
    """A row of another garden of the target is none to take, and the refusal does not tell that it is there."""
    _borrow(source)
    if owner:
        target.collection("species").insert({"scientific_name": f"Capsicum {B}", "tenant_key": owner})
    archive, _ = _exported(source, tmp_path)
    reason, listed = _refused(target, archive, tmp_path)
    assert reason == "IMPORT_MISSING_CATALOG_ENTRIES"
    assert sorted(listed) == [("cultivars", f"Capsicum {B} / Rara", "missing"), ("species", f"Capsicum {B}", "missing")]


def test_a_species_no_longer_shared_gets_no_name(source, tmp_path) -> None:  # noqa: F811
    """The other garden's name stays with it: the export ends as before F-56 and names only the garden's own key."""
    species, _ = _borrow(source)
    source.collection("tenant_has_access").truncate()
    service = _service(source, tmp_path / "src")
    request = service.request_export(
        requester=_person(f"{A}-{LEAD}"),
        authenticated_with_api_key=False,
        origin="tenant_management",
        factors=StepUpFactors(password="pw"),
        client_ip=None,
        slug=source.collection("tenants").get(A)["slug"],
    )

    done = run_async(service.run_export(request.key or ""))

    assert done is not None and (done.status, done.failure_reason) == ("failed", "not_importable")
    assert done.failure_entries == ["cultivars/cv-b", f"species/{species}"]
    assert f"Capsicum {B}" not in repr(source.collection("tenant_export_requests").get(request.key))


def test_an_edge_to_a_shared_species_nothing_else_refers_to_stays_behind(source, target, tmp_path) -> None:  # noqa: F811
    seeded, _ = _seed_tenant(source, A), _seed_tenant(source, B)
    theirs = f"species/{B}-sp-own"
    source.collection("tenant_has_access").insert({"_from": f"tenants/{A}", "_to": theirs})
    source.collection("compatible_with").insert({"_from": f"species/{seeded['sp-own']}", "_to": theirs})

    archive, notes = _exported(source, tmp_path)

    assert notes == []
    assert f"Capsicum {B}" not in repr(_parts(archive))
    newest = max(source.collection("tenant_export_requests"), key=lambda row: row["requested_at"])
    # Companions are stored in both directions, so the other garden may have written it: not counted (F-62).
    assert "omitted_edges" not in newest["counts"]
    _imported(target, archive, tmp_path)


# ── the catalogue changes between the check and the write ─────────────


def test_an_entry_deleted_after_the_check_founds_no_garden(source, target, tmp_path, monkeypatch) -> None:  # noqa: F811
    _seed_tenant(source, A)
    archive, _ = _exported(source, tmp_path)
    dst = _service(target, tmp_path / "dst")
    founded: list[str] = []
    found = dst._tenant_service.found_imported_tenant

    def found_and_lose_the_pest(**kwargs: Any) -> Any:
        founded.append(kwargs["tenant_key"])
        target.collection("pests").delete("pest-1")
        return found(**kwargs)

    monkeypatch.setattr(dst._tenant_service, "found_imported_tenant", found_and_lose_the_pest)

    finished = _request_and_run(dst, archive, {})

    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_MISSING_CATALOG_ENTRIES")
    assert [(r.name, r.reason) for r in finished.catalogue_refusals] == [("Tetranychus urticae", "missing")]
    assert finished.target_tenant_key is None
    (tenant_key,) = founded
    assert not target.collection("tenants").has(tenant_key)
    assert not list(target.collection("plant_instances").find({"tenant_key": tenant_key}))


# ── acceptance-5: an archive from before the names ────────────────────


def _format_1(archive: bytes) -> bytes:
    """*archive* as the version before F-56 wrote it: no ``catalogue.jsonl``, format 1, signed by this installation."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        manifest = json.loads(opened.read("manifest.json"))
        manifest.pop("signature")
        files = manifest["files"]
        files.pop("catalogue.jsonl")
        manifest["format"] = "kamerplanter-tenant-export/1"
        manifest["signature"] = {"alg": "HMAC-SHA256", "value": manifest_signature(manifest, SIGNING_KEY)}
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as written:
            for name in files:
                written.writestr(name, opened.read(name))
            written.writestr("manifest.json", json.dumps(manifest))
    return buffer.getvalue()


def test_an_export_finished_before_the_update_is_marked_outdated(source, tmp_path) -> None:  # noqa: F811
    _seed_tenant(source, A)
    _export(_service(source, tmp_path / "src"), source, A)
    stored = max(source.collection("tenant_export_requests"), key=lambda row: row["requested_at"])
    before_the_update = {name: value for name, value in stored.items() if name != "archive_format"}

    def answer(row: dict[str, Any]) -> bool:
        return TenantExportResponse.from_request(TenantExportRequest(**row)).format_outdated

    assert answer(stored) is False
    assert answer(before_the_update) is True
    assert answer({**before_the_update, "status": "running"}) is False


def test_an_uploaded_format_1_archive_is_refused(source, tmp_path) -> None:  # noqa: F811
    _seed_tenant(source, A)
    archive, _ = _exported(source, tmp_path)
    assert _refused(source, _format_1(archive), tmp_path) == ("IMPORT_FORMAT_OUTDATED", [])


def test_a_format_1_archive_checked_before_the_update_ends_at_its_start(source, target, tmp_path, monkeypatch) -> None:  # noqa: F811
    """No restart could succeed: the record ends and the upload is deleted, instead of waiting for another start."""
    _seed_tenant(source, A)
    archive = _format_1(_exported(source, tmp_path)[0])
    dst = _service(target, tmp_path / "dst")
    with monkeypatch.context() as before_the_update:
        before_the_update.setattr(tenant_export_engine, "OUTDATED_FORMATS", frozenset())
        before_the_update.setattr(tenant_export_engine, "ARCHIVE_FORMAT", "kamerplanter-tenant-export/1")
        # The old version looked the entries up by their keys.
        before_the_update.setattr(dst, "_catalogue_rows", lambda _archive, _needs: ({}, []))
        before_the_update.setattr(TenantImportEngine, "validate_models", lambda *_args, **_kwargs: None)
        checked = _prechecked(dst, archive)
    assert (checked.status, checked.verified) == ("awaiting_start", True), checked
    before = _written(target)
    started = _start(dst, checked.key or "", {}, None)

    ended = run_async(dst.run_import(started.key or ""))

    assert ended is not None and (ended.status, ended.failure_reason) == ("failed", "IMPORT_FORMAT_OUTDATED")
    assert ended.upload_storage_key is None
    with pytest.raises(NotFoundError):
        run_async(dst._storage.get_object(checked.upload_storage_key or ""))
    assert _written(target) == before


# ── acceptance-4: ambiguous in the source ─────────────────────────────


def test_a_name_the_source_has_twice_exports_with_a_note_and_is_refused_everywhere(source, target, tmp_path) -> None:  # noqa: F811
    seeded = _seed_tenant(source, A)
    plan = {"name": "Tomato on coco", "tenant_key": ""}
    source.collection("nutrient_plans").insert({"_key": "np-src", **plan})
    source.collection("plant_instances").update({"_key": seeded["plant"], "nutrient_plan_key": "np-src"})
    target.collection("nutrient_plans").insert({"_key": "np-dst", **plan})
    twin = _twin(source, "nutrient_plans", "np-src")

    archive, notes = _exported(source, tmp_path)

    refusal = [("nutrient_plans", "Tomato on coco", "ambiguous_in_source")]
    assert notes == refusal
    assert _refused(target, archive, tmp_path) == ("IMPORT_AMBIGUOUS_CATALOG_ENTRIES", refusal)
    # Beside the garden it came from, the name of its own species is taken as well (F-62).
    both = [("species", f"Capsicum {A}", "already_exists"), *refusal]
    assert _refused(source, archive, tmp_path) == ("IMPORT_SPECIES_ALREADY_EXISTS", both)

    # Settled in the source and exported again, it goes through.
    source.collection("nutrient_plans").update({"_key": twin, "name": "Tomato on coco, old"})
    archive, notes = _exported(source, tmp_path)
    assert notes == []
    assert _imported(target, archive, tmp_path)["nutrient_plan_key"] == "np-dst"


def test_a_species_with_its_own_life_cycle_travels_with_it(source, target, tmp_path) -> None:  # noqa: F811
    """Since F-62 such rows are the garden's own: no note, and the plant stands in the phase that came along."""
    seeded = _seed_tenant(source, A)
    source.collection("lifecycle_configs").insert({"_key": "lc-own", "species_key": seeded["sp-own"]})
    source.collection("growth_phases").insert(
        {
            "_key": "gp-own",
            "lifecycle_key": "lc-own",
            "name": "vegetative",
            "typical_duration_days": 30,
            "sequence_order": 0,
        }
    )
    source.collection("plant_instances").update(
        {"_key": seeded["plant"], "species_key": seeded["sp-own"], "current_phase_key": "gp-own"}
    )
    archive, notes = _exported(source, tmp_path)
    assert notes == []
    plant = _imported(target, archive, tmp_path)
    phase = target.collection("growth_phases").get(plant["current_phase_key"])
    assert phase["_key"] != "gp-own"
    assert target.collection("lifecycle_configs").get(phase["lifecycle_key"])["species_key"] == plant["species_key"]


def test_a_harvest_indicator_of_an_own_species_travels_with_it(source, target, tmp_path) -> None:  # noqa: F811
    """Until F-62 took it in, such a row exported with the note ``own_species`` and every import refused it."""
    seeded = _seed_tenant(source, A)
    source.collection("harvest_indicators").insert(
        {"_key": "hi-own", "species_key": seeded["sp-own"], "indicator_type": "color", "measurement_unit": "f62"}
    )
    source.collection("harvest_observations").insert(
        {"_key": "ho-own", "tenant_key": A, "plant_key": seeded["plant"], "indicator_key": "hi-own"}
    )
    archive, notes = _exported(source, tmp_path)
    assert notes == []
    plant = _imported(target, archive, tmp_path)
    (observed,) = target.collection("harvest_observations").find({"plant_key": plant["_key"]})
    sign = target.collection("harvest_indicators").get(observed["indicator_key"])
    (species,) = target.collection("species").find({"tenant_key": plant["tenant_key"]})
    assert sign["_key"] != "hi-own" and sign["species_key"] == species["_key"]


# ── acceptance-6: the same installation, later ────────────────────────


def _without_own_species(db: Any, seeded: dict[str, str]) -> None:
    """A garden with a species of its own is refused beside the garden it came from: the name is taken (F-62)."""
    db.collection("species").delete(seeded["sp-own"])
    db.collection("garden_phase_targets").delete_match({"species_key": seeded["sp-own"]})
    db.collection("belongs_to_family").delete_match({"_from": f"species/{seeded['sp-own']}"})


_THEN, _LATER = "2026-01-01T00:00:00.123456+00:00", "2026-06-01T00:00:00.654321+00:00"


def test_a_renamed_entry_is_found_in_the_installation_that_wrote_the_archive(source, tmp_path) -> None:  # noqa: F811
    seeded = _seed_tenant(source, A)
    _without_own_species(source, seeded)
    source.collection("nutrient_plans").insert({"_key": "np", "name": "Old name", "created_at": _THEN})
    source.collection("plant_instances").update({"_key": seeded["plant"], "nutrient_plan_key": "np"})
    archive, _ = _exported(source, tmp_path)
    source.collection("nutrient_plans").update({"_key": "np", "name": "New name"})
    before = _written(source)["nutrient_plans"]

    finished = _request_and_run(_service(source, tmp_path / "dst"), archive, {})

    assert finished.status == "completed", finished
    (plant,) = source.collection("plant_instances").find({"tenant_key": finished.target_tenant_key})
    assert plant["nutrient_plan_key"] == "np"
    assert _written(source)["nutrient_plans"] == before


def test_a_renamed_entry_whose_old_name_another_one_has_is_refused(source, target, tmp_path) -> None:  # noqa: F811
    """Name and entry lead to different places: neither is picked. A reference that only states an origin is cleared."""
    seeded = _seed_tenant(source, A)
    _without_own_species(source, seeded)
    substrate = {"type": "coco", "tenant_key": ""}
    for db in (source, target):
        # The two databases were restored from one dump.
        db.collection("nutrient_plans").insert({"_key": "np", "name": "Old name", "created_at": _THEN})
        db.collection("substrates").insert({"_key": "sub", **substrate, "name_de": "Kokos", "created_at": _THEN})
    source.collection("locations").insert(
        {
            "_key": "bed-f56",
            "site_key": seeded["site"],
            "name": "Bed",
            "area_m2": 1.0,
            "soil_profile": {"substrate_key": "sub"},
        }
    )
    source.collection("plant_instances").update({"_key": seeded["plant"], "nutrient_plan_key": "np"})
    archive, _ = _exported(source, tmp_path)
    unchanged = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert unchanged.status == "completed", unchanged
    for collection, field, extra in (("nutrient_plans", "name", {}), ("substrates", "name_de", substrate)):
        (row,) = target.collection(collection).find({"created_at": _THEN})
        target.collection(collection).update({"_key": row["_key"], field: "New name"})
        target.collection(collection).insert({**extra, field: row[field], "created_at": _LATER})

    assert _refused(target, archive, tmp_path) == (
        "IMPORT_AMBIGUOUS_CATALOG_ENTRIES",
        [("nutrient_plans", "Old name", "name_reused")],
    )

    # Settled for the plan; the substrate is only where the bed's soil came from.
    target.collection("nutrient_plans").delete_match({"created_at": _LATER})
    finished = _request_and_run(_service(target, tmp_path / "dst"), archive, {})
    assert finished.status == "completed", finished
    # One more than before the renames: the seeded garden holds a dangling plant key of its own.
    assert finished.report["nulled_references"] == unchanged.report.get("nulled_references", 0) + 1
    sites = {site["_key"] for site in target.collection("sites").find({"tenant_key": finished.target_tenant_key})}
    (bed,) = [row for row in target.collection("locations").find({"name": "Bed"}) if row["site_key"] in sites]
    assert not bed["soil_profile"].get("substrate_key")


def test_another_entry_under_the_old_key_is_not_taken(source, tmp_path) -> None:  # noqa: F811
    seeded = _seed_tenant(source, A)
    _without_own_species(source, seeded)
    source.collection("nutrient_plans").insert({"_key": "np", "name": "Old name", "created_at": _THEN})
    source.collection("plant_instances").update({"_key": seeded["plant"], "nutrient_plan_key": "np"})
    archive, _ = _exported(source, tmp_path)
    source.collection("nutrient_plans").delete("np")
    source.collection("nutrient_plans").insert({"_key": "np", "name": "Something else", "created_at": _LATER})
    assert _refused(source, archive, tmp_path) == (
        "IMPORT_MISSING_CATALOG_ENTRIES",
        [("nutrient_plans", "Old name", "missing")],
    )


# ── the part itself ───────────────────────────────────────────────────


def test_the_names_are_covered_by_the_signature_and_hold_nothing_of_another_garden(source, tmp_path) -> None:  # noqa: F811
    _seed_tenant(source, A)
    _seed_tenant(source, B, marker="secret")
    archive, _ = _exported(source, tmp_path)
    parts = _parts(archive)
    assert {(line["collection"], line["key"]) for line in parts["catalogue.jsonl"]} == {
        ("botanical_families", "fam-1"),
        ("growth_phases", "gp-veg"),
        ("pests", "pest-1"),
        ("species", "sp-global"),
    }
    assert B not in repr(parts["catalogue.jsonl"])
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        manifest = json.loads(opened.read("manifest.json"))
    assert "catalogue.jsonl" in manifest["files"] and manifest["signature"]
