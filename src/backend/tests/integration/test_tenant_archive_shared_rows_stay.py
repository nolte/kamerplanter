"""F-62 (#3393) - a row that anything outside the garden points at survives the garden, and a failed import leaves none.

Whose a phase, a target or a sign of ripeness is, its fields say; what the app reads, the edges say. Where the two
disagree, the deletion keeps the row: a shared species would lose what it grows by. Every edge definition of the named
graph that can end at such a row is tried, so a new one is covered without a line here.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.common.async_bridge import run_async
from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.species_tree import NAMED_BY_FIELD
from app.data_access.arango.tenant_export_store import ArangoTenantDataStore
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import PhaseTransitionRule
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
    _database,
    _parts,
    _prechecked,
    _request_and_run,
    _seed_catalogue,
    _service,
    _start,
    source,
    target,
)
from tests.support.arango_integration import run_database_name
from tests.support.plant_identity_world import ME, service_over
from tests.support.species_rows import naming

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


@pytest.mark.parametrize("stamp", ["", B], ids=["shared", "another-garden"])
@pytest.mark.parametrize(("holder", "field", "kind"), NAMED_BY_FIELD)
def test_what_another_gardens_row_names_by_a_field_stays_and_is_reported(source, holder, field, kind, stamp) -> None:  # noqa: F811
    """The species was shared and the share withdrawn: the other garden's plant still stands in the phase (SF3)."""
    garden = _garden_with_own_species(source)
    source.collection(holder).insert({"_key": "outside", "tenant_key": stamp, **naming(field, garden[kind])})
    source.collection(kind).update({"_key": garden[kind], "tenant_key": A})

    report = run_async(_erase(source, A))

    kept = source.collection(kind).get(garden[kind])
    assert kept is not None
    assert "tenant_key" not in kept, "the stamp names a garden that is gone"
    assert _kept(report)[kind] >= 1
    assert report.unreached == []
    assert not source.collection("species").has(garden["sp-own"])


def test_the_phases_a_kept_phase_leads_to_stay_as_well(source) -> None:  # noqa: F811
    garden = _garden_with_own_species(source)
    lifecycles = ArangoLifecycleRepository(source)
    third, before = (
        lifecycles.create_phase(
            GrowthPhase(lifecycle_key=garden["lifecycle_configs"], name=name, typical_duration_days=9, sequence_order=n)
        ).key
        for n, name in ((3, "ripening"), (0, "germination"))
    )
    for first, second in ((garden["second_phase"], third), (before, garden["growth_phases"])):
        lifecycles.create_transition_rule(PhaseTransitionRule(from_phase_key=first or "", to_phase_key=second or ""))
    source.collection("plant_instances").insert(
        {"_key": "outside", "tenant_key": B, "current_phase_key": garden["growth_phases"]}
    )

    report = run_async(_erase(source, A))

    phases = source.collection("growth_phases")
    assert [phases.has(key) for key in (garden["growth_phases"], garden["second_phase"], third)] == [True] * 3
    assert not phases.has(before), "nothing that stays leads back to it"
    assert _kept(report)["growth_phases"] == 3
    names = [link for link in source.collection("next_phase") if link["_from"].endswith(f"/{garden['growth_phases']}")]
    assert len(names) == 1


def test_every_field_that_is_asked_for_has_an_index(source) -> None:  # noqa: F811
    missing = [
        (holder, field)
        for holder, field, _kind in NAMED_BY_FIELD
        if not any(index["fields"][0].replace("[*]", "") == field for index in source.collection(holder).indexes())
    ]
    assert missing == []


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
    assert _kept(report) == {}, "it was never the garden's"


def test_a_shared_row_keeps_its_stamp_and_everything_below_it_goes_uncounted(source) -> None:  # noqa: F811
    """Only the garden's own rows are counted and written (L-C): this phase belongs to another garden's species."""
    garden, shared = _garden_with_own_species(source), _shared_species(source)
    source.collection("growth_phases").update(
        {"_key": shared["growth_phases"], "lifecycle_key": garden["lifecycle_configs"], "tenant_key": B}
    )
    before = source.collection("growth_phases").get(shared["growth_phases"])
    report = run_async(_erase(source, A))
    assert source.collection("growth_phases").get(shared["growth_phases"]) == before
    assert _kept(report) == {}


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


#: Every write step of the import fails once; each case takes every n-th of them, so no single case gets long. An undo
#: whose first removal fails leaves far more to the garden deletion, so its cases take fewer.
_CHUNKS, _CHUNKS_OF_THE_SLOW_UNDO = 6, 20

#: What the comparison leaves out: the record of the run itself, and what is kept about it by law.
_RECORDS = {"tenant_import_requests", "security_audit_log", "tenant_erasure_records"}


def _fails_after(step: int | None, calls: list[str]) -> Any:
    """``insert_documents`` that commits and then reports a failure, at the write number *step*."""
    insert = ArangoTenantDataStore.insert_documents

    def write(self: ArangoTenantDataStore, collection: str, documents: list[dict[str, Any]]) -> list[str]:
        keys = insert(self, collection, documents)
        if documents:
            calls.append(collection)
            if step is not None and len(calls) == step + 1:
                raise TimeoutError("read timed out")
        return keys

    return write


def _refuses_once(tried: list[str], failing: str | None) -> Any:
    """``remove_documents`` that fails once: for *failing*, or for the first collection it is asked for."""
    remove = ArangoTenantDataStore.remove_documents

    def take(self: ArangoTenantDataStore, collection: str, keys: list[str]) -> int:
        if not tried and failing in (None, collection):
            tried.append(collection)
            raise TimeoutError("read timed out")
        return remove(self, collection, keys)

    return take


def _left(before: dict[str, Any], after: dict[str, Any]) -> dict[str, int]:
    """How many rows came or went, per collection."""
    changed = {name: after[name].keys() ^ before[name].keys() for name in after if name not in _RECORDS}
    return {name: len(keys) for name, keys in changed.items() if keys}


def _attempt(service: Any, checked: Any, patch: Any, step: int | None, *undo: Any) -> tuple[str, list[str]]:
    """One import that fails at the write number *step*; *undo* replaces the removal. Its status and its writes."""
    calls: list[str] = []
    with patch.context() as during:
        during.setattr(ArangoTenantDataStore, "insert_documents", _fails_after(step, calls))
        for removal in undo:
            during.setattr(ArangoTenantDataStore, "remove_documents", removal)
        finished = run_async(service.run_import(_start(service, checked.key or "", {}).key or ""))
    assert finished is not None
    return finished.status, calls


@pytest.fixture(scope="module")
def own_archive(tmp_path_factory) -> bytes:
    """One archive for every case: a garden with an own species, an inspection, and a plant with a profile, whose
    import also writes a log row that is in no archive."""
    name = run_database_name("own_species_archive")
    system, database = _database(name)
    _seed_catalogue(database)
    garden = _garden_with_own_species(database)
    service_over(database).create(garden["plant"], {"public_slug": "own-tomato"}, tenant_key=A, actor=ME)
    database.collection("inspections").insert(
        {"tenant_key": A, "plant_key": garden["plant"], "inspected_at": "2026-04-01T00:00:00+00:00"}
    )
    archive, _ = _exported(database, tmp_path_factory.mktemp("own"))
    system.delete_database(name)
    return archive


@pytest.fixture(scope="module")
def last_write(own_archive, tmp_path_factory) -> int:
    """The number of the last write of an import of ``own_archive``, taken from one that completes."""
    name = run_database_name("own_species_last_write")
    system, database = _database(name)
    _seed_catalogue(database)
    service = _service(database, tmp_path_factory.mktemp("count"))
    with pytest.MonkeyPatch.context() as patch:
        status, calls = _attempt(service, _prechecked(service, own_archive), patch, None)
    system.delete_database(name)
    assert status == "completed"
    assert {
        *_BELOW,
        *TenantExportEngine.OWN_SPECIES_EDGES,
        "species",
        "inspections",
        "plant_identities",
        "social_audit_events",
    } <= set(calls)
    return len(calls) - 1


@pytest.fixture(scope="module")
def untouched() -> Iterator[Any]:
    """One target for all the cases below: each of them leaves it as it was, which is what it checks."""
    name = run_database_name("own_species_untouched")
    system, database = _database(name)
    _seed_catalogue(database)
    yield database
    system.delete_database(name)


@pytest.mark.parametrize("chunk", range(_CHUNKS))
def test_a_failure_after_any_write_leaves_the_database_as_it_was(
    untouched, tmp_path, monkeypatch, own_archive, last_write, chunk
) -> None:
    """The write commits and the client sees an error: the run does not know these keys, the rollback still finds them.

    Every collection is compared with before.
    """
    service = _service(untouched, tmp_path / "dst")
    checked = _prechecked(service, own_archive)
    before = _everything(untouched)
    steps = range(chunk, last_write + 1, _CHUNKS)
    assert steps
    for step in steps:
        status, calls = _attempt(service, checked, monkeypatch, step)
        assert (status, len(calls)) == ("awaiting_start", step + 1), calls[-1]
        assert _left(before, _everything(untouched)) == {}, calls[-1]


@pytest.mark.parametrize("chunk", range(_CHUNKS_OF_THE_SLOW_UNDO))
def test_a_removal_that_fails_as_well_leaves_nothing_either(
    untouched, tmp_path, monkeypatch, own_archive, last_write, chunk
) -> None:
    """The undo stops at the removal that fails, and the inventory keeps what a garden has to keep by law: one that
    never existed has nothing to keep (SF1).

    What is left where the undo stops is everything written up to there, whichever later write had failed. So every
    removal fails once right after its own write, and those of the edges below a species after the last write as well.
    """
    service = _service(untouched, tmp_path / "dst")
    checked = _prechecked(service, own_archive)
    before = _everything(untouched)
    steps = range(chunk, last_write + 1, _CHUNKS_OF_THE_SLOW_UNDO)
    assert steps
    for step in steps:
        tried: list[str] = []
        status, calls = _attempt(service, checked, monkeypatch, step, _refuses_once(tried, None))
        assert (status, len(calls), len(tried)) == ("awaiting_start", step + 1, 1), calls[-1]
        assert _left(before, _everything(untouched)) == {}, (calls[-1], tried)


@pytest.mark.parametrize("failing", sorted({*TenantExportEngine.OWN_SPECIES_EDGES, "inspections"}))
def test_a_removal_that_fails_after_the_last_write_leaves_nothing_either(
    untouched, tmp_path, monkeypatch, own_archive, last_write, failing
) -> None:
    service = _service(untouched, tmp_path / "dst")
    checked = _prechecked(service, own_archive)
    before = _everything(untouched)
    tried: list[str] = []
    status, calls = _attempt(service, checked, monkeypatch, last_write, _refuses_once(tried, failing))
    assert (status, len(calls), tried) == ("awaiting_start", last_write + 1, [failing])
    assert _left(before, _everything(untouched)) == {}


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


@pytest.mark.parametrize("edge", sorted(TenantExportEngine.SEEDED_ONTO_OWN_ROWS))
@pytest.mark.parametrize("fish", ["fish-shared", "fish-unknown-here"])
def test_what_the_seed_hung_on_an_own_species_is_left_out_and_counted(target, tmp_path, edge, fish) -> None:  # noqa: F811
    """Archives of develop carry them: the seed wrote an edge from every fish onto every species (L1)."""
    target.collection("fish_species").insert({"_key": "fish-shared", "scientific_name": "Piscis communis"})
    edges = _own_edges() | {edge: [{"_from": f"fish_species/{fish}", "_to": "species/own-sp"}]}
    finished = _request_and_run(_service(target, tmp_path), _crafted(_own_rows(), edges), {})
    assert finished.status == "completed", finished
    assert finished.report["nulled_references"] == 1
    assert target.collection(edge).count() == 0


# ── the number of links left out ───────────────────────────────────────


def test_the_export_does_not_tell_how_much_another_garden_uses_a_shared_species(source, tmp_path) -> None:  # noqa: F811
    garden, theirs = _garden_with_own_species(source), _garden_with_own_species(source, B)
    own, other = f"species/{garden['sp-own']}", f"species/{theirs['sp-own']}"
    source.collection("tenant_has_access").insert({"_from": f"tenants/{B}", "_to": own})
    _exported(source, tmp_path / "alone")
    (request,) = source.collection("tenant_export_requests")
    alone = request["counts"].get("omitted_edges", 0)
    source.collection("tenant_export_requests").truncate()
    for number in range(7):
        source.collection("planting_run_entries").insert({"_key": f"theirs-{number}", "species_key": garden["sp-own"]})
        source.collection("entry_for_species").insert({"_from": f"planting_run_entries/theirs-{number}", "_to": own})
    source.collection("cultivars").insert(
        {"_key": "theirs", "tenant_key": B, "name": "Theirs", "species_key": garden["sp-own"]}
    )
    source.collection("has_cultivar").insert({"_from": own, "_to": "cultivars/theirs"})
    source.collection("compatible_with").insert({"_from": other, "_to": own})
    source.collection("incompatible_with").insert({"_from": own, "_to": other})
    source.collection("task_templates").insert({"_key": "theirs", "tenant_key": B, "name": "Theirs"})
    source.collection("requires_phase").insert(
        {"_from": "task_templates/theirs", "_to": f"growth_phases/{garden['growth_phases']}"}
    )

    _exported(source, tmp_path / "shared")

    (request,) = source.collection("tenant_export_requests")
    assert request["counts"].get("omitted_edges", 0) == alone


def test_a_link_of_the_garden_that_does_not_travel_is_still_counted(source, tmp_path) -> None:  # noqa: F811
    """Its own cultivar of a species another garden no longer shares, and an edge that leads nowhere."""
    garden, theirs = _garden_with_own_species(source), _garden_with_own_species(source, B)
    source.collection("compatible_with").insert({"_from": f"species/{garden['sp-own']}", "_to": "species/gone"})
    source.collection("cultivars").insert(
        {"_key": "ours", "tenant_key": A, "name": "Ours", "species_key": garden["sp-own"]}
    )
    source.collection("has_cultivar").insert({"_from": f"species/{theirs['sp-own']}", "_to": "cultivars/ours"})
    _exported(source, tmp_path)
    (request,) = source.collection("tenant_export_requests")
    assert request["counts"]["omitted_edges"] == 2
