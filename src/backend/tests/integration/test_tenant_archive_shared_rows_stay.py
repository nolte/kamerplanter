"""F-62 (#3393) - a row that anything outside the garden points at survives the garden, and a failed import leaves none.

Whose a phase, a target or a sign of ripeness is, its fields say; what the app reads, the edges say. Where the two
disagree, the deletion keeps the row: a shared species would lose what it grows by. Every edge definition of the named
graph that can end at such a row is tried, so a new one is covered without a line here.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.common.async_bridge import run_async
from app.data_access.arango import collections as col
from app.data_access.arango.tenant_export_store import ArangoTenantDataStore
from tests.integration.test_tenant_archive_catalogue_names import _exported
from tests.integration.test_tenant_archive_own_species import (
    _BELOW,
    _crafted,
    _erase,
    _everything,
    _garden_with_own_species,
    _grow,
    _meaning,
    _own_edges,
    _own_rows,
)
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    A,
    B,
    _parts,
    _prechecked,
    _request_and_run,
    _service,
    _start,
    source,
    target,
)
from tests.support.plant_identity_world import ME, service_over

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]

#: Every ``(edge collection, where it starts, the kind of row below a species it ends at)``.
_POINTERS = [
    (str(definition["edge_collection"]), start, end)
    for definition in col.GRAPH_EDGE_DEFINITIONS
    for start in definition["from_vertex_collections"]
    for end in definition["to_vertex_collections"]
    if end in _BELOW
]


def _kept(report: Any) -> dict[str, int]:
    return {outcome.collection: kept for outcome in report.outcomes if (kept := getattr(outcome, "kept", 0))}


@pytest.mark.parametrize("stamp", ["", B], ids=["shared", "another-garden"])
@pytest.mark.parametrize(("edge", "start", "kind"), _POINTERS)
def test_what_something_outside_points_at_stays_and_is_reported(source, edge, start, kind, stamp) -> None:  # noqa: F811
    garden = _garden_with_own_species(source)
    source.collection(start).insert(
        {
            "_key": "outside",
            "tenant_key": stamp,
            "scientific_name": "Extra hortum",
            "scientific_name_normalized": "extra",
        }
    )
    source.collection(edge).insert({"_from": f"{start}/outside", "_to": f"{kind}/{garden[kind]}"})

    report = run_async(_erase(source, A))

    assert source.collection(kind).has(garden[kind])
    assert _kept(report)[kind] >= 1
    assert report.unreached == []


def test_every_kind_of_row_has_an_edge_that_can_keep_it() -> None:
    assert {kind for _, _, kind in _POINTERS} == set(_BELOW)


def _bare_species(db: Any) -> None:
    row = {"_key": "sp-shared", "scientific_name": "Shared reader", "scientific_name_normalized": "shared reader"}
    db.collection("species").insert({**row, "tenant_key": ""})


def _shared_species(db: Any) -> dict[str, str]:
    _bare_species(db)
    return _grow(db, "sp-shared")


def test_a_shared_phase_that_names_a_life_cycle_of_the_garden_stays(source) -> None:  # noqa: F811
    """The phase is the shared species' by its edge; its field was moved (``PUT /growth-phases``)."""
    garden, shared = _garden_with_own_species(source), _shared_species(source)
    meaning = _meaning(source, "sp-shared")
    source.collection("growth_phases").update(
        {"_key": shared["growth_phases"], "lifecycle_key": garden["lifecycle_configs"]}
    )

    report = run_async(_erase(source, A))

    assert _meaning(source, "sp-shared") == meaning
    assert not source.collection("growth_phases").has(garden["growth_phases"])
    assert _kept(report)["growth_phases"] == 1


def test_a_life_cycle_a_shared_species_reads_stays_with_everything_below_it(source) -> None:  # noqa: F811
    garden = _garden_with_own_species(source)
    _bare_species(source)
    source.collection("has_lifecycle").insert(
        {"_from": "species/sp-shared", "_to": f"lifecycle_configs/{garden['lifecycle_configs']}"}
    )

    report = run_async(_erase(source, A))

    left = {name for name in _BELOW if source.collection(name).has(garden[name])}
    assert left == set(_BELOW) - {"harvest_indicators"}
    assert source.collection("growth_phases").has(garden["second_phase"])
    assert _kept(report) == {
        "lifecycle_configs": 1,
        "growth_phases": 2,
        "requirement_profiles": 1,
        "nutrient_profiles": 1,
        "phase_transition_rules": 1,
    }


def test_a_legacy_stamp_on_a_shared_life_cycle_does_not_give_its_phases_away(source) -> None:  # noqa: F811
    """A key stamped on a shared life cycle is no ownership (#1397); what it points at stays."""
    garden, shared = _garden_with_own_species(source), _shared_species(source)
    source.collection("lifecycle_configs").update({"_key": shared["lifecycle_configs"], "tenant_key": A})
    source.collection("growth_phases").update(
        {"_key": shared["growth_phases"], "lifecycle_key": garden["lifecycle_configs"]}
    )
    run_async(_erase(source, A))
    assert source.collection("growth_phases").has(shared["growth_phases"])


def test_a_deletion_that_keeps_nothing_says_so(source) -> None:  # noqa: F811
    _garden_with_own_species(source)
    assert _kept(run_async(_erase(source, A))) == {}


def test_a_phase_another_species_reads_does_not_travel_as_the_gardens(source, tmp_path) -> None:  # noqa: F811
    """The app never shows it below the own species, so the archive must not hang it there; it is counted."""
    garden, shared = _garden_with_own_species(source), _shared_species(source)
    source.collection("growth_phases").update(
        {"_key": shared["growth_phases"], "lifecycle_key": garden["lifecycle_configs"]}
    )
    archive, notes = _exported(source, tmp_path)
    phases = {phase["_key"] for phase in _parts(archive)["collections/growth_phases.jsonl"]}
    assert phases == {garden["growth_phases"], garden["second_phase"]}
    (request,) = source.collection("tenant_export_requests")
    assert request["counts"]["skipped:growth_phases"] == 1
    assert notes == []


# ── a failed import leaves nothing ─────────────────────────────────────


def test_a_failure_after_any_write_leaves_the_database_as_it_was(source, target, tmp_path, monkeypatch) -> None:  # noqa: F811
    """The write commits and the client sees an error: the run does not know these keys, the rollback still finds them.

    Every write step of the import fails once, and every collection is compared with before. The plant has a profile,
    whose import also writes a log row that is in no archive.
    """
    garden = _garden_with_own_species(source)
    service_over(source).create(garden["plant"], {"public_slug": "own-tomato"}, tenant_key=A, actor=ME)
    archive, _ = _exported(source, tmp_path)
    service = _service(target, tmp_path / "dst")
    checked = _prechecked(service, archive)
    before = _everything(target)
    insert = ArangoTenantDataStore.insert_documents
    records = {"tenant_import_requests", "security_audit_log", "tenant_erasure_records"}
    failed: list[str] = []
    for step in range(200):
        calls: list[str] = []

        def committed_but_timed_out(
            self: ArangoTenantDataStore,
            collection: str,
            documents: list[dict[str, Any]],
            calls: list[str] = calls,
            step: int = step,
        ) -> list[str]:
            keys = insert(self, collection, documents)
            if documents:
                calls.append(collection)
                if len(calls) == step + 1:
                    raise TimeoutError("read timed out")
            return keys

        monkeypatch.setattr(ArangoTenantDataStore, "insert_documents", committed_but_timed_out)
        finished = run_async(service.run_import(_start(service, checked.key or "", {}).key or ""))
        assert finished is not None
        if finished.status == "completed":
            break
        assert finished.status == "awaiting_start", (calls[-1], finished)
        after = _everything(target)
        left = {name: after[name].keys() ^ before[name].keys() for name in after if name not in records}
        assert {name: keys for name, keys in left.items() if keys} == {}, calls[-1]
        failed.append(calls[-1])
    assert {*_BELOW, "species", "has_lifecycle", "consists_of", "plant_identities", "social_audit_events"} <= set(
        failed
    )


# ── a forged archive ───────────────────────────────────────────────────


@pytest.mark.parametrize("value", [["own-lc"], {"key": "own-lc"}, 7], ids=["list", "object", "number"])
@pytest.mark.parametrize(
    ("collection", "field"),
    [
        ("growth_phases", "lifecycle_key"),
        ("harvest_indicators", "species_key"),
        ("phase_transition_rules", "to_phase_key"),
    ],
)
def test_a_parent_that_is_no_text_is_refused_like_any_other(target, tmp_path, collection, field, value) -> None:  # noqa: F811
    rows = _own_rows()
    rows[collection][0][field] = value
    finished = _request_and_run(_service(target, tmp_path), _crafted(rows, _own_edges()), {})
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_FORMAT_UNSUPPORTED"), finished


@pytest.mark.parametrize("second", ["Capsicum craftum", "capsicum  Craftum"], ids=["same", "same-when-normalised"])
def test_two_species_of_one_name_are_refused_before_anything_is_founded(target, tmp_path, second: str) -> None:  # noqa: F811
    rows = _own_rows()
    rows["species"].append({**rows["species"][0], "_key": "own-twin", "scientific_name": second})
    before = _everything(target)
    finished = _request_and_run(_service(target, tmp_path), _crafted(rows, _own_edges()), {})
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_AMBIGUOUS_CATALOG_ENTRIES"), finished
    assert [(r.catalogue, r.reason) for r in finished.catalogue_refusals] == [("species", "ambiguous_in_source")]
    assert _everything(target)["tenants"] == before["tenants"]


@pytest.mark.parametrize(
    ("edge", "start", "end"),
    [
        ("has_phase_sequence", "species/sp-global", "growth_phases/own-p1"),
        ("requires_phase", "task_templates/tt-shared", "growth_phases/own-p1"),
        ("has_harvest_indicator", "species/sp-global", "harvest_indicators/own-sign"),
        ("compatible_fish_plant", "fish_species/fish-shared", "species/own-sp"),
        ("belongs_to_family", "species/sp-global", "species/own-sp"),
        ("has_cultivar", "species/sp-global", "growth_phases/own-p1"),
    ],
)
def test_an_edge_that_would_change_a_shared_row_is_refused(target, tmp_path, edge, start, end) -> None:  # noqa: F811
    target.collection("task_templates").insert({"_key": "tt-shared", "name": "Shared", "tenant_key": ""})
    target.collection("fish_species").insert({"_key": "fish-shared", "scientific_name": "Piscis communis"})
    before = _everything(target)
    forged = _own_edges() | {edge: [*_own_edges().get(edge, []), {"_from": start, "_to": end}]}
    finished = _request_and_run(_service(target, tmp_path), _crafted(_own_rows(), forged), {})
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_FORMAT_UNSUPPORTED"), finished
    after = _everything(target)
    assert {name for name in after if after[name] != before[name]} <= {"tenant_import_requests", "security_audit_log"}
