"""F-62 (#3393, REQ-056 §8.3/§8.4, AK-70 to AK-73) - a garden's own species travel with everything they grow by.

* the move: a species with its life cycle, phases, climate and nutrient targets and a transition rule arrives in another
  seeded installation, and the plant, its history and the garden's own targets lead to the phases that came along;
* the boundary: an archive is untrusted. Every field and every edge end that says what a phase, a target or a rule
  hangs on is pointed at a shared row, at another garden's and at nothing, and each such archive is refused;
* the name: a species whose scientific name is taken here refuses before anything is founded, also when the name is
  taken only while the import writes;
* the deletion: it reaches the same rows, and leaves those of a species that stays for another garden.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

import pytest

from app.common.async_bridge import run_async
from app.data_access.arango import collections as col
from app.data_access.arango.harvest_repository import ArangoHarvestRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.tenant_erasure_executor import ArangoTenantErasureExecutor
from app.data_access.arango.tenant_export_store import ArangoTenantDataStore
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.models.harvest import HarvestIndicator, HarvestObservation
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import NutrientProfile, PhaseTransitionRule, RequirementProfile
from app.domain.services.tenant_export_service import TenantExportService
from tests.integration.test_tenant_archive_catalogue_names import _exported, _imported, _refused
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    LEAD,
    A,
    B,
    _crafted,
    _export,
    _parts,
    _prechecked,
    _request_and_run,
    _seed_catalogue,
    _seed_tenant,
    _service,
    _start,
    source,
    target,
)
from tests.integration.test_tenant_import_foreign_installation import _install
from tests.support.arango_integration import run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]

#: The six collections no row of which names a garden, parents first.
_BELOW = (
    "lifecycle_configs",
    "growth_phases",
    "requirement_profiles",
    "nutrient_profiles",
    "phase_transition_rules",
    "harvest_indicators",
)
_EDGES = tuple(TenantExportEngine.OWN_SPECIES_EDGES)


def _grow(db: Any, species: str) -> dict[str, str]:
    """Life cycle, two phases, both targets of the first, a rule between them and a sign of ripeness, as the app writes
    them."""
    lifecycles = ArangoLifecycleRepository(db)
    cycle = lifecycles.create_lifecycle(LifecycleConfig(species_key=species, typical_lifespan_years=3))
    first, second = (
        lifecycles.create_phase(
            GrowthPhase(lifecycle_key=cycle.key or "", name=name, typical_duration_days=days, sequence_order=order)
        )
        for order, (name, days) in enumerate((("vegetative", 40), ("flowering", 60)))
    )
    climate = lifecycles.create_requirement_profile(
        RequirementProfile(phase_key=first.key or "", light_ppfd_target=512, light_spectrum={"red": 0.7, "blue": 0.3})
    )
    food = lifecycles.create_nutrient_profile(
        NutrientProfile(phase_key=first.key or "", npk_ratio=(5, 2, 4), target_ec_ms=1.3)
    )
    rule = lifecycles.create_transition_rule(
        PhaseTransitionRule(
            from_phase_key=first.key or "", to_phase_key=second.key or "", required_conditions={"min_height_cm": 30}
        )
    )
    sign = ArangoHarvestRepository(db).create_indicator(
        HarvestIndicator(species_key=species, indicator_type="color", measurement_unit="f62", reliability_score=0.8)
    )
    return {
        "lifecycle_configs": cycle.key or "",
        "growth_phases": first.key or "",
        "second_phase": second.key or "",
        "requirement_profiles": climate.key or "",
        "nutrient_profiles": food.key or "",
        "phase_transition_rules": rule.key or "",
        "harvest_indicators": sign.key or "",
    }


def _garden_with_own_species(db: Any, tenant: str = A) -> dict[str, str]:
    """A garden whose plant grows by the garden's own species; its targets and a control profile name phases."""
    seeded = _seed_tenant(db, tenant)
    grown = _grow(db, seeded["sp-own"])
    plant = {"_key": seeded["plant"], "species_key": seeded["sp-own"], "current_phase_key": grown["growth_phases"]}
    db.collection("plant_instances").update(plant)
    db.collection("phase_histories").insert(
        {
            "_key": f"{tenant}-history",
            "tenant_key": tenant,
            "plant_instance_key": seeded["plant"],
            "phase_key": grown["growth_phases"],
            "phase_name": "vegetative",
            "entered_at": "2026-03-01T00:00:00+00:00",
        }
    )
    db.collection("current_phase").insert(
        {"_from": f"plant_instances/{seeded['plant']}", "_to": f"growth_phases/{grown['growth_phases']}"}
    )
    ArangoHarvestRepository(db).create_observation(
        HarvestObservation(plant_key=seeded["plant"], indicator_key=grown["harvest_indicators"]), tenant_key=tenant
    )
    db.collection("phase_control_profiles").insert(
        {
            "tenant_key": tenant,
            "name": "Own",
            "species_key": seeded["sp-own"],
            "phase_name": "flowering",
            "transition_days": 7,
            "is_template": False,
            "photoperiod_is_critical": True,
        }
    )
    return seeded | grown


def _everything(db: Any) -> dict[str, dict[str, str]]:
    """Every row of every collection, edges included: ``collection -> key -> revision``."""
    names = sorted(info["name"] for info in db.collections() if not info["system"])
    # One query for all of them: some tests ask dozens of times, and one request per collection took most of their time.
    rows = ", ".join(f"`{name}`: (FOR row IN `{name}` RETURN [row._key, row._rev])" for name in names)
    (found,) = db.aql.execute(f"RETURN {{{rows}}}")
    return {name: dict(found[name]) for name in names}


def _meaning(db: Any, species: str) -> dict[str, Any]:
    """What a species grows by, read the way the app reads it and without a single key."""
    lifecycles = ArangoLifecycleRepository(db)
    bookkeeping = {"key", "created_at", "updated_at", "species_key", "lifecycle_key", "phase_key"}
    plain = lambda model: model.model_dump(mode="json", exclude=bookkeeping) if model else None  # noqa: E731
    cycle = lifecycles.get_lifecycle_by_species(species)
    assert cycle is not None and cycle.key and cycle.species_key == species
    phases = lifecycles.get_phases_by_lifecycle(cycle.key)
    names = {phase.key: phase.name for phase in phases}
    described = []
    for phase in phases:
        key = phase.key or ""
        rules = lifecycles.get_transition_rules(key)
        climate, food = lifecycles.get_requirement_profile(key), lifecycles.get_nutrient_profile(key)
        assert {owner.phase_key for owner in (climate, food) if owner} <= {key}
        chain = list(db.collection("next_phase").find({"_from": f"growth_phases/{key}"}))
        described.append(
            {
                "phase": plain(phase),
                "climate": plain(climate),
                "food": plain(food),
                "rules": [
                    plain(rule)
                    | {"from_phase_key": names[rule.from_phase_key], "to_phase_key": names[rule.to_phase_key]}
                    for rule in rules
                ],
                "next": [names[edge["_to"].partition("/")[2]] for edge in chain],
                "next_by_its_rule": [edge["transition_rule_key"] for edge in chain] == [rule.key for rule in rules],
            }
        )
    signs = [plain(sign) for sign in ArangoHarvestRepository(db).get_indicators_for_species(species)]
    assert len(list(db.collection("has_harvest_indicator").find({"_from": f"species/{species}"}))) == len(signs)
    return {"cycle": plain(cycle), "phases": described, "signs": signs}


# ── acceptance-1: the move ────────────────────────────────────────────


@pytest.fixture(scope="module")
def seeded_installations() -> Iterator[tuple[Any, Any]]:
    """Two installations migrated and seeded apart from each other, as two first starts leave them."""
    names = run_database_name("own_species_source"), run_database_name("own_species_other")
    with pytest.MonkeyPatch.context() as patch:
        (system, first), (_, second) = (_install(patch, name) for name in names)
        yield first, second
        for name in names:
            system.delete_database(name)


def test_an_own_species_arrives_with_everything_it_grows_by(seeded_installations, tmp_path) -> None:
    here, there = seeded_installations
    here.collection("botanical_families").insert({"_key": "fam-1", "name": "Solanaceae F-62"})
    there.collection("botanical_families").insert({"name": "Solanaceae F-62"})
    here.collection("species").insert({"_key": "sp-global", "scientific_name": "Plantago sexaginta", "tenant_key": ""})
    there.collection("species").insert({"scientific_name": "Plantago sexaginta", "tenant_key": ""})
    here.collection("pests").insert({"_key": "pest-1", "scientific_name": "Pestis sexaginta"})
    there.collection("pests").insert({"scientific_name": "Pestis sexaginta"})
    seeded = _garden_with_own_species(here)
    archive, notes = _exported(here, tmp_path)
    assert notes == []
    (request,) = here.collection("tenant_export_requests")
    assert not {name for name in request["counts"] if name.startswith("skipped:")} | {"omitted_edges"} & set(
        request["counts"]
    )
    before = _everything(there)

    plant = _imported(there, archive, tmp_path)

    assert plant["species_key"] != seeded["sp-own"]
    assert _meaning(there, plant["species_key"]) == _meaning(here, seeded["sp-own"])
    assert [phase["next_by_its_rule"] for phase in _meaning(there, plant["species_key"])["phases"]] == [True, True]
    garden = plant["tenant_key"]
    (history,) = there.collection("phase_histories").find({"tenant_key": garden})
    (edge,) = there.collection("current_phase").find({"_from": plant["_id"]})
    phase = there.collection("growth_phases").get(plant["current_phase_key"])
    assert phase["name"] == "vegetative"
    assert (history["phase_key"], edge["_to"]) == (phase["_key"], phase["_id"])
    # So does the observation, by its field and by its edge, to the sign of ripeness.
    (observed,) = there.collection("harvest_observations").find({"plant_key": plant["_key"]})
    (used,) = there.collection("uses_indicator").find({"_from": observed["_id"]})
    sign = there.collection("harvest_indicators").get(observed["indicator_key"])
    assert (sign["species_key"], used["_to"]) == (plant["species_key"], sign["_id"])
    # What the garden itself says about the species names a phase: it finds the one that came along (F-58, F-60).
    lifecycles = ArangoLifecycleRepository(there)
    for collection, name in (("garden_phase_targets", "vegetative"), ("phase_control_profiles", "flowering")):
        (own,) = there.collection(collection).find({"tenant_key": garden, "species_key": plant["species_key"]})
        assert own["phase_name"] == name
        found = lifecycles.get_growth_phase_by_name(name, species_key=plant["species_key"], tenant_key=garden)
        assert (
            found is not None
            and there.collection("lifecycle_configs").get(found.lifecycle_key)["species_key"] == (plant["species_key"])
        )
    after = _everything(there)
    assert {name: len(after[name]) - len(before[name]) for name in _BELOW} == {
        "lifecycle_configs": 1,
        "growth_phases": 2,
        "requirement_profiles": 1,
        "nutrient_profiles": 1,
        "phase_transition_rules": 1,
        "harvest_indicators": 1,
    }
    # No row that was there has changed.
    for name, rows in before.items():
        if name not in ("tenants", "tenant_import_requests", "security_audit_log"):
            assert rows.items() <= after[name].items(), name


def test_what_cannot_travel_is_counted(source, tmp_path) -> None:  # noqa: F811
    """A rule into another species' phase and a target only an edge belongs to the phase: left out and said so."""
    seeded = _garden_with_own_species(source)
    lifecycles = ArangoLifecycleRepository(source)
    lifecycles.create_transition_rule(PhaseTransitionRule(from_phase_key=seeded["second_phase"], to_phase_key="gp-veg"))
    loose = lifecycles.create_requirement_profile(RequirementProfile())
    source.collection("requires_profile").insert(
        {"_from": f"growth_phases/{seeded['second_phase']}", "_to": f"requirement_profiles/{loose.key}"}
    )

    parts = _parts(_export(_service(source, tmp_path), source, A))

    (request,) = source.collection("tenant_export_requests")
    assert request["counts"]["skipped:phase_transition_rules"] == 1
    # The rule's two edges and the loose target's one.
    assert request["counts"]["omitted_edges"] == 3
    assert len(parts["collections/phase_transition_rules.jsonl"]) == 1
    assert len(parts["collections/requirement_profiles.jsonl"]) == 1


def test_an_edge_that_leads_nowhere_is_counted(source, tmp_path) -> None:  # noqa: F811
    """One whose other end is gone is counted; one to another garden's species would tell about that garden."""
    seeded, theirs = _garden_with_own_species(source), _garden_with_own_species(source, B)
    own = f"species/{seeded['sp-own']}"
    for other in ("species/gone", f"species/{theirs['sp-own']}"):
        source.collection("compatible_with").insert({"_from": own, "_to": other})

    parts = _parts(_export(_service(source, tmp_path), source, A))

    (request,) = source.collection("tenant_export_requests")
    assert request["counts"]["omitted_edges"] == 1
    assert not parts.get("edges/compatible_with.jsonl")


def test_a_legacy_stamp_decides_nothing(source, target, tmp_path) -> None:  # noqa: F811
    """The species says whose a phase is (#1397): a key stamped on a row neither hides it nor makes it the garden's."""
    seeded = _garden_with_own_species(source)
    source.collection("growth_phases").update({"_key": seeded["growth_phases"], "tenant_key": "default"})
    source.collection("growth_phases").update({"_key": "gp-veg", "tenant_key": A})

    archive, _ = _exported(source, tmp_path)

    phases = _parts(archive)["collections/growth_phases.jsonl"]
    assert {phase["_key"] for phase in phases} == {seeded["growth_phases"], seeded["second_phase"]}
    assert not [phase for phase in phases if "tenant_key" in phase]
    plant = _imported(target, archive, tmp_path)
    assert "tenant_key" not in target.collection("growth_phases").get(plant["current_phase_key"])


# ── acceptance-2: nothing hangs on a species the archive does not bring ──

_SRC = "ten-src"
_FAMILY = "Capsicum craftum"


def _own_rows() -> dict[str, list[dict[str, Any]]]:
    return {
        "species": [
            {"_key": "own-sp", "tenant_key": _SRC, "scientific_name": _FAMILY, "scientific_name_normalized": "c"}
        ],
        "lifecycle_configs": [{"_key": "own-lc", "species_key": "own-sp"}],
        "growth_phases": [
            {
                "_key": key,
                "lifecycle_key": "own-lc",
                "name": key,
                "typical_duration_days": 30,
                "sequence_order": order,
            }
            for order, key in enumerate(("own-p1", "own-p2"))
        ],
        "requirement_profiles": [{"_key": "own-req", "phase_key": "own-p1"}],
        "nutrient_profiles": [{"_key": "own-nut", "phase_key": "own-p1"}],
        "phase_transition_rules": [{"_key": "own-rule", "from_phase_key": "own-p1", "to_phase_key": "own-p2"}],
        "harvest_indicators": [
            {"_key": "own-sign", "species_key": "own-sp", "indicator_type": "color", "measurement_unit": "f62"}
        ],
    }


def _own_edges() -> dict[str, list[dict[str, Any]]]:
    return {
        "has_lifecycle": [{"_from": "species/own-sp", "_to": "lifecycle_configs/own-lc"}],
        "consists_of": [{"_from": "lifecycle_configs/own-lc", "_to": f"growth_phases/own-p{n}"} for n in (1, 2)],
        "next_phase": [
            {"_from": "growth_phases/own-p1", "_to": "growth_phases/own-p2", "transition_rule_key": "own-rule"}
        ],
        "governed_by": [{"_from": "growth_phases/own-p1", "_to": "phase_transition_rules/own-rule"}],
        "requires_profile": [{"_from": "growth_phases/own-p1", "_to": "requirement_profiles/own-req"}],
        "uses_nutrients": [{"_from": "growth_phases/own-p1", "_to": "nutrient_profiles/own-nut"}],
        "has_harvest_indicator": [{"_from": "species/own-sp", "_to": "harvest_indicators/own-sign"}],
    }


#: What a row below a species hangs on, by field: ``(collection, field, collection it points into)``.
_FIELDS = [
    ("lifecycle_configs", "species_key", "species"),
    ("growth_phases", "lifecycle_key", "lifecycle_configs"),
    ("requirement_profiles", "phase_key", "growth_phases"),
    ("nutrient_profiles", "phase_key", "growth_phases"),
    ("phase_transition_rules", "from_phase_key", "growth_phases"),
    ("phase_transition_rules", "to_phase_key", "growth_phases"),
    ("harvest_indicators", "species_key", "species"),
]
_OWNERS = ("shared", "foreign", "unknown")
#: Every field pointed at something else. A rule may lack a second phase: it then names nobody's row.
_STRAYS = [
    (*field, owner)
    for field in _FIELDS
    for owner in (*_OWNERS, "empty", "absent")
    if field[1] != "to_phase_key" or owner in _OWNERS
]


@pytest.fixture(scope="module")
def boundary() -> Iterator[tuple[Any, dict[str, dict[str, str]]]]:
    """A target with a shared and another garden's row of every kind: ``owner -> collection -> key``."""
    from tests.integration.test_tenant_export_roundtrip import _database

    name = run_database_name("own_species_boundary")
    system, database = _database(name)
    _seed_catalogue(database)
    shared = {"species": "sp-global"} | _grow_second_cycle(database)
    foreign = _garden_with_own_species(database, B)
    yield (
        database,
        {
            "shared": shared,
            "foreign": foreign | {"species": foreign["sp-own"]},
            "unknown": dict.fromkeys(("species", *_BELOW), "nowhere"),
        },
    )
    system.delete_database(name)


def _grow_second_cycle(db: Any) -> dict[str, str]:
    """What the catalogue's species grows by, in place of the bare rows of ``_seed_catalogue``."""
    for collection in ("lifecycle_configs", "growth_phases"):
        db.collection(collection).truncate()
    return _grow(db, "sp-global")


def _named(collection: str, key: str) -> list[dict[str, Any]]:
    """``catalogue.jsonl`` says what the key is, so the way through the names is open as well."""
    names = {
        "lifecycle_configs": {},
        "growth_phases": {"name": "vegetative"},
        "harvest_indicators": {"indicator_type": "color", "measurement_unit": "f62"},
    }
    if collection not in names:
        return []
    return [{"collection": collection, "key": key, "name": {"species_key": "sp-global", **names[collection]}}]


def _assert_refused_untouched(db: Any, archive: bytes, tmp_path: Any) -> None:
    before = _everything(db)
    finished = _request_and_run(_service(db, tmp_path), archive, {})
    assert finished.status == "failed", finished
    assert finished.failure_reason in ("IMPORT_FORMAT_UNSUPPORTED", "IMPORT_FORMAT_OUTDATED"), finished
    after = _everything(db)
    records = {"tenant_import_requests", "security_audit_log"}
    assert {name for name in after if after[name] != before.get(name)} <= records


def test_the_crafted_garden_is_importable_when_everything_is_its_own(boundary, tmp_path) -> None:
    """The control of the two tests below: they change exactly one end of this archive."""
    database, _ = boundary
    service = _service(database, tmp_path)
    finished = _request_and_run(service, _crafted(_own_rows(), _own_edges()), {})
    assert finished.status == "completed", finished
    assert "nulled_references" not in finished.report
    (species,) = database.collection("species").find({"scientific_name": _FAMILY})
    assert [phase["next"] for phase in _meaning(database, species["_key"])["phases"]] == [["own-p2"], []]
    run_async(_erase(database, finished.target_tenant_key or ""))
    assert not list(database.collection("species").find({"scientific_name": _FAMILY}))


@pytest.mark.parametrize("stamped", [False, True], ids=["plain", "stamped-with-the-source-key"])
@pytest.mark.parametrize(("collection", "field", "points_into", "owner"), _STRAYS)
def test_a_row_that_hangs_on_something_else_is_refused(
    boundary, tmp_path, collection: str, field: str, points_into: str, owner: str, stamped: bool
) -> None:
    database, keys = boundary
    rows = _own_rows()
    row = {**rows[collection][0], "_key": "intruder"}
    key = "" if owner == "empty" else keys.get(owner, {}).get(points_into, "")
    row[field] = key
    if owner == "absent":
        del row[field]
    if stamped:
        row["tenant_key"] = _SRC
    rows[collection] = [*rows[collection], row]
    _assert_refused_untouched(database, _crafted(rows, _own_edges(), _named(points_into, key)), tmp_path)


@pytest.mark.parametrize("owner", _OWNERS)
@pytest.mark.parametrize("end", ["_from", "_to", "both"])
@pytest.mark.parametrize("edge", _EDGES)
def test_an_edge_that_leads_out_of_the_archive_is_refused(boundary, tmp_path, edge: str, end: str, owner: str) -> None:
    database, keys = boundary
    edges = _own_edges()
    intruder = dict(edges[edge][0])
    named: list[dict[str, Any]] = []
    for side in ("_from", "_to") if end == "both" else (end,):
        collection = intruder[side].partition("/")[0]
        intruder[side] = f"{collection}/{keys[owner][collection]}"
        named += _named(collection, keys[owner][collection])
    edges[edge] = [*edges[edge], intruder]
    unique = list({(line["collection"], line["key"]): line for line in named}.values())
    _assert_refused_untouched(database, _crafted(_own_rows(), edges, unique), tmp_path)


@pytest.mark.parametrize("edge", _EDGES)
def test_an_edge_to_an_own_row_of_another_kind_is_refused(boundary, tmp_path, edge: str) -> None:
    database, _ = boundary
    edges = _own_edges()
    edges[edge] = [*edges[edge], {**edges[edge][0], "_to": "species/own-sp"}]
    _assert_refused_untouched(database, _crafted(_own_rows(), edges), tmp_path)


def test_every_field_and_edge_is_in_the_matrix() -> None:
    """A new way to hang something on a species needs a line above."""
    fields = {
        (entry.collection, path)
        for entry in TenantErasureEngine.INVENTORY
        if entry.only_through_parents
        for path, reference in TenantExportEngine.references_of(entry.collection).items()
        if path in _field_names(entry.collection) and reference.kind == "internal"
    }
    assert fields == {(collection, field) for collection, field, _ in _FIELDS}
    assert {entry.collection for entry in TenantErasureEngine.INVENTORY if entry.only_through_parents} == set(_BELOW)
    between = {
        definition["edge_collection"]
        for definition in col.GRAPH_EDGE_DEFINITIONS
        if set(definition["to_vertex_collections"]) <= set(_BELOW)
        and set(definition["from_vertex_collections"]) <= {"species", *_BELOW}
    }
    assert between == set(_EDGES)


def _field_names(collection: str) -> set[str]:
    from app.domain.engines.tenant_document_check import DOCUMENT_MODELS

    return {name for model in DOCUMENT_MODELS[collection] for name in model.model_fields}


@pytest.mark.parametrize(
    ("edge", "line"),
    [
        ("has_lifecycle", {"collection": "lifecycle_configs", "key": "own-lc", "name": {"species_key": "own-sp"}}),
        (
            "has_harvest_indicator",
            {
                "collection": "harvest_indicators",
                "key": "own-sign",
                "name": {"species_key": "own-sp", "indicator_type": "color", "measurement_unit": "f62"},
            },
        ),
    ],
    ids=["life-cycle", "harvest-indicator"],
)
def test_an_archive_from_before_these_rows_travelled_has_to_be_exported_again(target, tmp_path, edge, line) -> None:  # noqa: F811
    """Format 2 as F-56 wrote it: the edge onto a row below an own species, the row itself only by name."""
    rows, edges, named = {"species": _own_rows()["species"]}, {edge: _own_edges()[edge]}, [line]
    before = _everything(target)
    finished = _request_and_run(_service(target, tmp_path), _crafted(rows, edges, named), {})
    assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_FORMAT_OUTDATED")
    assert _everything(target)["species"] == before["species"]


# ── acceptance-3: the name is taken ───────────────────────────────────

_TAKEN = ("IMPORT_SPECIES_ALREADY_EXISTS", [("species", f"Capsicum {A}", "already_exists")])


def test_a_name_the_target_has_refuses_the_same_way_whoever_has_it(source, target, tmp_path) -> None:  # noqa: F811
    _garden_with_own_species(source)
    archive, _ = _exported(source, tmp_path)
    other = {"_key": "taken", "scientific_name": f"Capsicum {A}", "scientific_name_normalized": "taken"}
    answers = []
    for owner in ("", "some-other-garden"):
        target.collection("species").insert({**other, "tenant_key": owner})
        answers.append(_refused(target, archive, tmp_path))
        request = max(target.collection("tenant_import_requests"), key=lambda row: row["requested_at"])
        assert "some-other-garden" not in str(request)
        assert request["missing_catalog_entries"] == []
        target.collection("species").delete("taken")
    assert answers == [_TAKEN, _TAKEN]


def test_a_copy_beside_the_garden_it_came_from_is_refused(source, tmp_path) -> None:  # noqa: F811
    _garden_with_own_species(source)
    archive, _ = _exported(source, tmp_path)
    assert _refused(source, archive, tmp_path) == _TAKEN


def test_a_deleted_garden_comes_back_with_its_species(source, tmp_path) -> None:  # noqa: F811
    """What the deletion left of a species would now stand in the way of the name or double its phases."""
    seeded = _garden_with_own_species(source)
    meaning = _meaning(source, seeded["sp-own"])
    archive, _ = _exported(source, tmp_path)
    run_async(_erase(source, A))
    assert _meaning(source, _imported(source, archive, tmp_path)["species_key"]) == meaning


@pytest.mark.parametrize("moment", ["before the first row", "at the species itself"])
def test_a_name_taken_during_the_import_leaves_no_garden(source, target, tmp_path, monkeypatch, moment: str) -> None:  # noqa: F811
    _garden_with_own_species(source)
    archive, _ = _exported(source, tmp_path)
    service = _service(target, tmp_path / "dst")
    checked = _prechecked(service, archive)
    assert checked.status == "awaiting_start", checked
    before = _everything(target)
    _take_the_name(monkeypatch, target, service, moment)

    started = _start(service, checked.key or "", {})
    finished = run_async(service.run_import(started.key or ""))

    assert finished is not None and finished.status == "awaiting_start", finished
    assert (finished.failure_reason, [(r.catalogue, r.name, r.reason) for r in finished.catalogue_refusals]) == _TAKEN
    after = _everything(target)
    grown = {name for name in after if after[name] != before[name]}
    assert grown <= {"species", "tenant_import_requests", "security_audit_log", "tenant_erasure_records"}
    assert after["species"].keys() - before["species"].keys() == {"taken"}

    # The name is free again: the same record starts, and now it goes through.
    monkeypatch.undo()
    target.collection("species").delete("taken")
    again = _start(service, checked.key or "", {})
    done = run_async(service.run_import(again.key or ""))
    assert done is not None and done.status == "completed", done


def _take_the_name(monkeypatch: Any, db: Any, service: TenantExportService, moment: str) -> None:
    def take() -> None:
        if not db.collection("species").has("taken"):
            db.collection("species").insert(
                {"_key": "taken", "scientific_name": f"Capsicum {A}", "scientific_name_normalized": "taken"}
            )

    if moment == "before the first row":
        found = service._tenant_service.found_imported_tenant

        def founded(**kwargs: Any) -> Any:
            take()
            return found(**kwargs)

        monkeypatch.setattr(service._tenant_service, "found_imported_tenant", founded)
        return
    insert = ArangoTenantDataStore.insert_documents

    def inserted(self: ArangoTenantDataStore, collection: str, documents: list[dict[str, Any]]) -> list[str]:
        if collection == "species":
            take()
        return insert(self, collection, documents)

    monkeypatch.setattr(ArangoTenantDataStore, "insert_documents", inserted)


# ── acceptance-4: the deletion reaches what the archive carries ───────


async def _erase(db: Any, tenant: str, *, during: Callable[[str], None] | None = None) -> Any:
    """The inventory as the deletion runs it; *during* is called with each collection before its rows go."""
    executor = ArangoTenantErasureExecutor(db)
    if during is not None:
        for step in ("_run_over_keys", "_run_paged"):
            setattr(executor, step, partial(_announced, getattr(executor, step), during))
    return executor.run_tenant_erasure(
        TenantErasureEngine().build_plan(tenant), pseudonymize=lambda key: "anon_" + "0" * 16
    )


def _announced(step: Callable[..., Any], during: Callable[[str], None], entry: Any, *args: Any) -> Any:
    during(entry.collection)
    return step(entry, *args)


def _gone(before: dict[str, dict[str, str]], after: dict[str, dict[str, str]]) -> dict[str, set[str]]:
    gone = {name: rows.keys() - after[name].keys() for name, rows in before.items()}
    return {name: keys for name, keys in gone.items() if keys}


def _own_part(db: Any, garden: dict[str, str]) -> dict[str, set[str]]:
    """The rows and edges of what a garden's species grows by: ``collection -> keys``."""
    part = {name: {garden[name]} for name in _BELOW}
    part["growth_phases"].add(garden["second_phase"])
    ids = {f"{name}/{key}" for name, keys in part.items() for key in keys}
    for edge in _EDGES:
        part[edge] = {row["_key"] for row in db.collection(edge) if {row["_from"], row["_to"]} & ids}
    return part


def test_a_deletion_takes_what_the_own_species_grows_by_and_nothing_shared(source) -> None:  # noqa: F811
    garden, neighbour = _garden_with_own_species(source), _garden_with_own_species(source, B)
    _grow_second_cycle_beside(source)
    own, theirs = _own_part(source, garden), _own_part(source, neighbour)
    before = _everything(source)

    report = run_async(_erase(source, A))

    assert report.unreached == []
    after = _everything(source)
    gone = _gone(before, after)
    assert {name: gone.get(name) for name in own} == own
    assert gone["species"] == {garden["sp-own"]}
    assert all(keys <= after[name].keys() for name, keys in theirs.items())
    # Nothing that stayed was written either, but for the rows the law keeps: they lose their person.
    kept_by_law = {entry.collection for entry in TenantErasureEngine.INVENTORY if entry.action == "pseudonymize"}
    for name, rows in before.items():
        if name in kept_by_law:
            continue
        assert {key: rev for key, rev in rows.items() if key in after[name]}.items() <= after[name].items(), name
    for name, keys in gone.items():
        assert all(_is_of(name, key, garden, own) for key in keys), (name, keys)


def _grow_second_cycle_beside(db: Any) -> None:
    """Full catalogue rows beside the bare ones, so that the deletion has shared ones to spare."""
    shared = {"_key": "sp-shared", "scientific_name": "Ocimum basilicum", "scientific_name_normalized": "ocimum"}
    db.collection("species").insert({**shared, "tenant_key": ""})
    _grow(db, "sp-shared")


def _is_of(name: str, key: str, garden: dict[str, str], own: dict[str, set[str]]) -> bool:
    """A collection of the species tree loses exactly the garden's rows; the others are covered by the reach tests."""
    return key in own[name] if name in own else name != "species" or key == garden["sp-own"]


@pytest.mark.parametrize("moment", ["before", "while the rows go"])
def test_a_species_another_garden_was_granted_keeps_what_it_grows_by(source, moment: str) -> None:  # noqa: F811
    garden = _garden_with_own_species(source)
    _seed_tenant(source, B)
    own = _own_part(source, garden)
    meaning = _meaning(source, garden["sp-own"])
    grant = {"_from": f"tenants/{B}", "_to": f"species/{garden['sp-own']}"}

    def granted(collection: str) -> None:
        if collection == "species" and not list(source.collection("tenant_has_access")):
            source.collection("tenant_has_access").insert(grant)

    if moment == "before":
        granted("species")
    before = _everything(source)
    report = run_async(_erase(source, A, during=granted))

    assert report.unreached == []
    gone = _gone(before, _everything(source))
    assert not {name: gone[name] & keys for name, keys in own.items() if name in gone and gone[name] & keys}
    assert "species" not in gone
    assert _meaning(source, garden["sp-own"]) == meaning


def test_a_second_attempt_takes_what_the_first_did_not_reach(source) -> None:  # noqa: F811
    """The species is gone, its phases are not: the keys the first attempt handed out still lead to them."""
    garden = _garden_with_own_species(source)
    own = _own_part(source, garden)
    known: dict[str, list[str]] = {}

    class StoppedError(Exception):
        pass

    def stop(collection: str) -> None:
        if collection == "growth_phases":
            raise StoppedError

    executor = ArangoTenantErasureExecutor(source)
    steps = executor._run_over_keys
    executor._run_over_keys = partial(_announced, steps, stop)  # type: ignore[method-assign]
    plan = TenantErasureEngine().build_plan(A)
    with pytest.raises(StoppedError):
        executor.run_tenant_erasure(plan, pseudonymize=lambda key: "anon_" + "0" * 16, on_progress=known.update)
    assert not source.collection("species").has(garden["sp-own"])
    assert source.collection("growth_phases").has(garden["growth_phases"])

    plan = plan.model_copy(update={"known_parent_keys": known})
    report = ArangoTenantErasureExecutor(source).run_tenant_erasure(plan, pseudonymize=lambda key: "anon_" + "0" * 16)

    assert report.unreached == []
    after = _everything(source)
    assert {name: keys & after[name].keys() for name, keys in own.items()} == dict.fromkeys(own, set())


def test_what_another_species_uses_too_stays(source) -> None:  # noqa: F811
    garden = _garden_with_own_species(source)
    target_id = f"requirement_profiles/{garden['requirement_profiles']}"
    source.collection("requires_profile").insert({"_from": "growth_phases/gp-veg", "_to": target_id})
    sign_id = f"harvest_indicators/{garden['harvest_indicators']}"
    source.collection("has_harvest_indicator").insert({"_from": "species/sp-global", "_to": sign_id})
    report = run_async(_erase(source, A))
    assert report.unreached == []
    assert source.collection("requirement_profiles").has(garden["requirement_profiles"])
    assert not source.collection("nutrient_profiles").has(garden["nutrient_profiles"])
    assert source.collection("harvest_indicators").has(garden["harvest_indicators"])
