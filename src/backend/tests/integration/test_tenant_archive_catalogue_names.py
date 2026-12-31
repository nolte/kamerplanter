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

from app.common.async_bridge import run_async
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS
from app.domain.services.tenant_export_service import StepUpFactors
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    LEAD,
    A,
    B,
    _export,
    _parts,
    _person,
    _request_and_run,
    _seed_tenant,
    _service,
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
    db.collection("instance_of").insert({"_from": f"plant_instances/{seeded['plant']}", "_to": f"species/{species}"})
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
    assert "species/dst-sp" in {edge["_to"] for edge in target.collection("instance_of").find({"_from": plant["_id"]})}
    targets = target.collection("garden_phase_targets").find(
        {"tenant_key": plant["tenant_key"], "species_key": "dst-sp"}
    )
    assert [row["phase_name"] for row in targets] == ["flowering"]
    assert target.collection("tenant_has_access").count() == 0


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
    assert _refused(source, archive, tmp_path) == ("IMPORT_AMBIGUOUS_CATALOG_ENTRIES", refusal)

    # Settled in the source and exported again, it goes through.
    source.collection("nutrient_plans").update({"_key": twin, "name": "Tomato on coco, old"})
    archive, notes = _exported(source, tmp_path)
    assert notes == []
    assert _imported(target, archive, tmp_path)["nutrient_plan_key"] == "np-dst"


def test_a_species_with_its_own_life_cycle_exports_with_a_note(source, target, tmp_path) -> None:  # noqa: F811
    """Until F-62 such rows do not travel; nothing in the target is taken instead."""
    seeded = _seed_tenant(source, A)
    source.collection("lifecycle_configs").insert({"_key": "lc-own", "species_key": seeded["sp-own"]})
    source.collection("growth_phases").insert({"_key": "gp-own", "lifecycle_key": "lc-own", "name": "vegetative"})
    source.collection("plant_instances").update(
        {"_key": seeded["plant"], "species_key": seeded["sp-own"], "current_phase_key": "gp-own"}
    )
    archive, notes = _exported(source, tmp_path)
    refusal = [("growth_phases", f"Capsicum {A} / vegetative", "own_species")]
    assert notes == refusal
    assert _refused(target, archive, tmp_path) == ("IMPORT_MISSING_CATALOG_ENTRIES", refusal)


# ── acceptance-6: the same installation, later ────────────────────────


def _without_own_species(db: Any, seeded: dict[str, str]) -> None:
    """A species of the garden itself cannot come back beside the one that is still there (F-62)."""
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
    # Somebody took the free name since: the plant still means the renamed plan.
    source.collection("nutrient_plans").insert({"_key": "np-2", "name": "Old name", "created_at": _LATER})
    before = _written(source)["nutrient_plans"]

    finished = _request_and_run(_service(source, tmp_path / "dst"), archive, {})

    assert finished.status == "completed", finished
    (plant,) = source.collection("plant_instances").find({"tenant_key": finished.target_tenant_key})
    assert plant["nutrient_plan_key"] == "np"
    assert _written(source)["nutrient_plans"] == before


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
