"""F-55: every catalogue a seed loader writes x every way its rows can look on the day of the update.

The state before v0124 is built from the real seeds: rows as the loaders wrote them, without the identity and without
``shipped_as``, and beside them what people did. Then the update and two starts run, as on an installation. What a
person wrote must be the same afterwards, no row may be lost, none may come back, no garden may point at nothing.

One database serves all combinations: each takes a shipped row of its own.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import count
from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD, comparison_key
from app.migrations.framework import tracking
from app.migrations.seed_plant_info_extended import YAML_FILES
from app.migrations.seeds.registry import run_seeds
from app.migrations.versions.v0124_catalogue_identity import migration
from app.migrations.yaml_loader import load_yaml
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("three full seed runs over the stored catalogue"),
]

GARDEN = "garden_a"

#: What a person changed in the row beside its name; fields the loader of the catalogue writes, so a loss shows.
OWN_CONTENT: dict[str, dict[str, Any]] = {
    col.CULTIVARS: {"breeder": "EIGEN"},
    col.SUBSTRATES: {"irrigation_strategy": "infrequent"},
    col.PHASE_SEQUENCES: {"description": "EIGEN"},
    col.GROWTH_PHASES: {"description": "EIGEN", "typical_duration_days": 77},
    col.NUTRIENT_PLANS: {"description": "EIGEN"},
    col.WORKFLOW_PHASES: {"duration_days": 77},
    col.TASK_TEMPLATES: {"instruction": "EIGEN"},
}
#: What hangs on a row and belongs to it: collection, field naming the row, a value of the person's own.
CHILDREN: dict[str, tuple[str, str, dict[str, Any]]] = {
    col.PHASE_SEQUENCES: (col.PHASE_SEQUENCE_ENTRIES, "phase_sequence_key", {"override_duration_days": 77}),
    col.NUTRIENT_PLANS: (col.NUTRIENT_PLAN_PHASE_ENTRIES, "plan_key", {"notes": "EIGEN"}),
    col.GROWTH_PHASES: (col.REQUIREMENT_PROFILES, "phase_key", {"light_ppfd_target": 77}),
}
SNAPSHOT = (
    *NATURAL_KEYS,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
    col.REQUIREMENT_PROFILES,
    col.NUTRIENT_PROFILES,
    col.PLANT_INSTANCES,
)
#: What the update and a loader may write on a row they know: never what the row says.
BOOKKEEPING = {"_rev", IDENTITY_FIELD}
SHIPPED_BOOKKEEPING = {*BOOKKEEPING, SHIPPED_FIELD, "updated_at"}

CASES = (
    "exact",
    "case_variant_only",
    "exact_and_case_variant_with_the_lowest_key",
    "renamed_before_the_update_and_shipped_again",
    "renamed_before_the_update",
    "renamed_after_the_update",
    "case_changed_after_the_update",
    "private_row_of_a_garden",
)


@dataclass(frozen=True)
class Loader:
    """The rows one loader ships, as ``(name, key of the stored row)`` - each combination takes one."""

    collection: str
    rows: list[str]


def _species(db: Any) -> dict[str, str]:
    return {row["scientific_name"]: row["_key"] for row in db.collection(col.SPECIES).all()}


def _cultivar_loaders(db: Any) -> dict[str, Loader]:
    species = _species(db)
    stored = {(row["species_key"], row["name"]): row["_key"] for row in db.collection(col.CULTIVARS).all()}
    files = {
        "seed_data": ["species.yaml"],
        "plant_info": ["plant_info.yaml"],
        "plant_info_extended": list(YAML_FILES),
        "adventskalender": ["adventskalender.yaml"],
    }
    shipped = {
        loader: {
            (species.get(name, ""), entry["name"])
            for file in names
            for name, entries in (load_yaml(file).get("cultivars") or {}).items()
            for entry in entries
        }
        for loader, names in files.items()
    }
    return {
        f"cultivars:{loader}": Loader(
            col.CULTIVARS,
            [
                stored[pair]
                for pair in sorted(pairs)
                if pair in stored and not any(pair in other for name, other in shipped.items() if name != loader)
            ],
        )
        for loader, pairs in shipped.items()
    }


def _growth_phase_loaders(db: Any) -> dict[str, Loader]:
    """The first phase of a species each: a loader decides by it whether the species has its phases already."""
    species = _species(db)
    lifecycles = {row["species_key"]: row["_key"] for row in db.collection(col.LIFECYCLE_CONFIGS).all()}
    phases = {(row["lifecycle_key"], row["name"]): row["_key"] for row in db.collection(col.GROWTH_PHASES).all()}
    first: dict[str, list[tuple[str, str]]] = {
        "outdoor": [
            (entry["scientific_name"], entry["phases"][0]["name"])
            for entry in load_yaml("lifecycles_outdoor.yaml")["lifecycles"]
            if entry.get("phases")
        ]
    }
    for loader, files in {
        "plant_info": ["plant_info.yaml"],
        "plant_info_extended": list(YAML_FILES),
        "adventskalender": ["adventskalender.yaml"],
    }.items():
        first[loader] = [
            (name, entries[0].get("phase", entries[0])["name"])
            for file in files
            for name, entries in (load_yaml(file).get("growth_phases") or {}).items()
            if not any(entry.get("patches_existing_phase") for entry in entries)
        ]
    owned = {name for loader, rows in first.items() if loader != "outdoor" for name, _phase in rows}
    first["outdoor"] = [row for row in first["outdoor"] if row[0] not in owned]
    return {
        f"growth_phases:{loader}": Loader(
            col.GROWTH_PHASES,
            [
                phases[place]
                for name, phase in rows
                if (place := (lifecycles.get(species.get(name, ""), ""), phase)) in phases
            ],
        )
        for loader, rows in first.items()
    }


def _loaders(db: Any) -> dict[str, Loader]:
    def named(collection: str, names: set[str]) -> Loader:
        rows = sorted(db.collection(collection).all(), key=lambda row: str(row["name"]))
        return Loader(collection, [row["_key"] for row in rows if row["name"] in names])

    plan_files = {
        # Two files with too few plans for the combinations; every plan loader writes through one function.
        "fertilizers_and_hydro": ["fertilizers.yaml", "nutrient_plans_hydro.yaml"],
        "plagron": ["plagron.yaml"],
        "gardol": ["gardol.yaml"],
        "ro": ["nutrient_plans_ro.yaml"],
        "outdoor": ["nutrient_plans_outdoor.yaml"],
    }
    plans = {
        f"nutrient_plans:{loader}": named(
            col.NUTRIENT_PLANS, {plan["name"] for file in files for plan in load_yaml(file)["nutrient_plans"]}
        )
        for loader, files in plan_files.items()
    }
    workflows = load_yaml("workflows.yaml")
    substrates = [row for row in db.collection(col.SUBSTRATES).all() if row.get("name_de") and row.get("brand")]
    steps = {row["name"] for row in workflows["task_templates"] if row["workflow_name"] == "Tank Anmischen"}
    return {
        **_cultivar_loaders(db),
        **_growth_phase_loaders(db),
        **plans,
        "substrates": Loader(col.SUBSTRATES, [row["_key"] for row in substrates]),
        "phase_sequences": named(
            col.PHASE_SEQUENCES, {row["name"] for row in load_yaml("phase_sequences.yaml")["phase_sequences"]}
        ),
        "workflow_phases": named(col.WORKFLOW_PHASES, {row["name"] for row in workflows["workflow_phases"]}),
        "task_templates": named(col.TASK_TEMPLATES, steps),
    }


LOADERS = (
    "cultivars:seed_data",
    "cultivars:plant_info",
    "cultivars:plant_info_extended",
    "cultivars:adventskalender",
    "growth_phases:outdoor",
    "growth_phases:plant_info",
    "growth_phases:plant_info_extended",
    "growth_phases:adventskalender",
    "nutrient_plans:fertilizers_and_hydro",
    "nutrient_plans:plagron",
    "nutrient_plans:gardol",
    "nutrient_plans:ro",
    "nutrient_plans:outdoor",
    "substrates",
    "phase_sequences",
    "workflow_phases",
    "task_templates",
)
#: Combinations a catalogue cannot have, and why.
IMPOSSIBLE = {("phase_sequences", "private_row_of_a_garden"): "a phase sequence never belongs to a garden"}


def _name_field(row: dict[str, Any], collection: str) -> str:
    return "name_de" if collection == col.SUBSTRATES else "name"


def _other_case(name: str) -> str:
    changed = name.swapcase()
    if comparison_key(changed) != comparison_key(name) or changed == name:
        changed = name.lower() if name != name.lower() else name.upper()
    assert changed != name
    assert comparison_key(changed) == comparison_key(name), name
    return changed


@dataclass
class World:
    """The installation and what is known about each row of it."""

    db: Any
    #: ``_id`` -> the combination the row belongs to.
    told: dict[str, tuple[str, str]] = field(default_factory=dict)
    #: Rows a person wrote; the others are shipped.
    own: set[str] = field(default_factory=set)
    #: Combination -> how many rows the first start may add.
    may_add: dict[tuple[str, str], int] = field(default_factory=dict)
    problems: dict[tuple[str, str], list[str]] = field(default_factory=lambda: defaultdict(list))
    #: Combinations that were built.
    built: set[tuple[str, str]] = field(default_factory=set)
    #: The rows as the seeds wrote them.
    shipped_rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    numbers: Iterator[int] = field(default_factory=lambda: count(1))

    def get(self, collection: str, key: str) -> dict[str, Any]:
        return self.db.collection(collection).get(key)

    def change(self, collection: str, key: str, values: dict[str, Any]) -> None:
        self.db.collection(collection).update({"_key": key, **values})

    def children(self, collection: str, key: str) -> list[dict[str, Any]]:
        if collection not in CHILDREN:
            return []
        child, reference, _values = CHILDREN[collection]
        return sorted(self.db.collection(child).find({reference: key}), key=lambda row: row["_key"])

    def own_up(self, combination: tuple[str, str], collection: str, key: str) -> None:
        """The row and what hangs on it is a person's: give both contents of their own and a garden plant on it."""
        self.change(collection, key, OWN_CONTENT[collection])
        self.mark(combination, collection, key, own=True)
        for child in self.children(collection, key):
            name, _reference, values = CHILDREN[collection]
            self.change(name, child["_key"], values)
            self.told[child["_id"]] = combination
            self.own.add(child["_id"])

    def mark(self, combination: tuple[str, str], collection: str, key: str, *, own: bool = False) -> None:
        self.built.add(combination)
        self.told[f"{collection}/{key}"] = combination
        if own:
            self.own.add(f"{collection}/{key}")
        for child in self.children(collection, key):
            self.told[child["_id"]] = combination
        plant = {
            col.CULTIVARS: lambda: {"cultivar_key": key},
            col.GROWTH_PHASES: lambda: {"current_phase_key": key},
            col.PHASE_SEQUENCES: lambda: {"current_phase_key": self.children(collection, key)[0]["_key"]},
        }.get(collection)
        if plant is not None:
            meta = self.db.collection(col.PLANT_INSTANCES).insert(
                {"instance_id": f"P{next(self.numbers)}", "tenant_key": GARDEN, "removed_on": None, **plant()}
            )
            self.told[meta["_id"]] = combination
            self.own.add(meta["_id"])

    def copy(self, collection: str, key: str, values: dict[str, Any], *, with_edges: bool = True) -> str:
        """A second row like ``key``, with a low key, in the same places of the graph and with children of its own."""
        new = f"0{next(self.numbers):04d}"
        source = {name: value for name, value in self.get(collection, key).items() if not name.startswith("_")}
        self.db.collection(collection).insert({**source, "_key": new, **values})
        children = self.children(collection, key)
        renamed = {f"{collection}/{key}": f"{collection}/{new}"}
        for child in children:
            name, reference, _values = CHILDREN[collection]
            renamed[child["_id"]] = f"{name}/{new}{child['_key']}"
            body = {field: value for field, value in child.items() if not field.startswith("_")}
            self.db.collection(name).insert({**body, "_key": f"{new}{child['_key']}", reference: new})
        if with_edges:
            for edges in self.db.collections():
                if edges["type"] != "edge" or edges["system"] or edges["name"] == col.HAS_PHASE_SEQUENCE:
                    continue
                for edge in self.db.aql.execute(
                    "FOR e IN @@edges FILTER e._from IN @ids OR e._to IN @ids RETURN e",
                    bind_vars={"@edges": edges["name"], "ids": list(renamed)},
                ):
                    body = {field: value for field, value in edge.items() if field not in ("_id", "_key", "_rev")}
                    body["_from"] = renamed.get(edge["_from"], edge["_from"])
                    body["_to"] = renamed.get(edge["_to"], edge["_to"])
                    self.db.collection(edges["name"]).insert(body)
        return new


def _garden_parent(world: World, collection: str) -> dict[str, Any]:
    """The fields that make a copy of a row a garden's own."""
    db = world.db
    if collection == col.GROWTH_PHASES:
        name = f"Hortus proprius {next(world.numbers)}"
        species = db.collection(col.SPECIES).insert(
            {"scientific_name": name, "scientific_name_normalized": name.lower(), "tenant_key": GARDEN}
        )
        lifecycle = db.collection(col.LIFECYCLE_CONFIGS).insert(
            {"species_key": species["_key"], "cycle_type": "annual"}
        )
        db.collection(col.HAS_LIFECYCLE).insert({"_from": species["_id"], "_to": lifecycle["_id"]})
        return {"lifecycle_key": lifecycle["_key"]}
    if collection in (col.WORKFLOW_PHASES, col.TASK_TEMPLATES):
        workflow = db.collection(col.WORKFLOW_TEMPLATES).insert(
            {"name": f"Eigener Plan {next(world.numbers)}", "tenant_key": GARDEN}
        )
        own = {"workflow_template_key": workflow["_key"]}
        return own if collection == col.WORKFLOW_PHASES else {**own, "tenant_key": GARDEN}
    return {"tenant_key": GARDEN}


def _before_the_update(world: World, loader: str, shipped: Loader) -> None:
    """Build every combination of the loader that exists before the update; four shipped rows are enough."""
    collection, rows = shipped.collection, shipped.rows
    assert len(rows) >= 4, f"{loader} ships {len(rows)} rows"
    exact, variant_only, beside_variant, renamed = rows[:4]

    def name_of(key: str) -> str:
        return str(world.get(collection, key)[_name_field({}, collection)])

    def named(name: str) -> dict[str, str]:
        return {_name_field({}, collection): name}

    # The private and the renamed copies first: both start from the row as it was shipped.
    if (loader, "private_row_of_a_garden") not in IMPOSSIBLE:
        private = world.copy(collection, exact, _garden_parent(world, collection), with_edges=False)
        world.own_up((loader, "private_row_of_a_garden"), collection, private)
    earlier = world.copy(collection, exact, named(f"Frueher umbenannt {next(world.numbers)}"))
    world.own_up((loader, "renamed_before_the_update_and_shipped_again"), collection, earlier)
    world.mark((loader, "exact"), collection, exact)

    world.change(collection, variant_only, named(_other_case(name_of(variant_only))))
    world.own_up((loader, "case_variant_only"), collection, variant_only)

    both = (loader, "exact_and_case_variant_with_the_lowest_key")
    variant = world.copy(collection, beside_variant, named(_other_case(name_of(beside_variant))))
    world.own_up(both, collection, variant)
    world.mark(both, collection, beside_variant)

    before = (loader, "renamed_before_the_update")
    if collection == col.SUBSTRATES:
        # The old loader told substrates apart by type and German name, so this one was never created again.
        world.change(collection, renamed, {"brand": "Andere Marke"})
        world.mark(before, collection, renamed)
        return
    world.change(collection, renamed, named(f"Umbenannt vor dem Update {next(world.numbers)}"))
    world.own_up(before, collection, renamed)
    # Nothing tells a row renamed since the last start from someone's own: the shipped one is created once more. A
    # species keeps its phases as they are, so there nothing is added.
    world.may_add[before] = 0 if collection == col.GROWTH_PHASES else 1


def _strip(db: Any) -> None:
    for collection in NATURAL_KEYS:
        for index in db.collection(collection).indexes():
            if index["fields"] == [IDENTITY_FIELD]:
                db.collection(collection).delete_index(index["id"])
        db.aql.execute(
            "FOR d IN @@c UPDATE d WITH { [@i]: null, [@s]: null } IN @@c OPTIONS { keepNull: false }",
            bind_vars={"@c": collection, "i": IDENTITY_FIELD, "s": SHIPPED_FIELD},
        )


def _snapshot(db: Any) -> dict[str, dict[str, Any]]:
    return {row["_id"]: _plain(row) for collection in SNAPSHOT for row in db.collection(collection).all()}


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    """The row in one spelling: a model writes ``Z`` for ``+00:00``, and leaves an empty inner value out or in."""
    created = row.get("created_at")
    if isinstance(created, str):
        row = {**row, "created_at": created.replace("+00:00", "Z")}
    return {name: _stated(value) for name, value in row.items()}


def _stated(value: Any) -> Any:
    if isinstance(value, dict):
        return {name: _stated(inner) for name, inner in value.items() if inner is not None}
    return [_stated(inner) for inner in value] if isinstance(value, list) else value


def _compare(
    world: World, before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]], *, first_start: bool
) -> None:
    def tell(row_id: str, problem: str) -> None:
        world.problems[world.told.get(row_id, ("elsewhere", "untouched"))].append(f"{row_id}: {problem}")

    for row_id in before.keys() - after.keys():
        tell(row_id, "lost")
    for row_id in before.keys() & after.keys():
        ignored = BOOKKEEPING if row_id in world.own else SHIPPED_BOOKKEEPING
        old, new = before[row_id], after[row_id]
        changed = {name for name in old.keys() | new.keys() if name not in ignored and old.get(name) != new.get(name)}
        if changed:
            tell(row_id, "changed " + ", ".join(f"{n}: {old.get(n)!r} -> {new.get(n)!r}" for n in sorted(changed)))
    names = {
        (row_id.split("/")[0], comparison_key(row.get(_name_field(row, row_id.split("/")[0])))): combination
        for row_id, combination in world.told.items()
        if (row := world.shipped_rows.get(row_id))
    }
    added: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row_id in after.keys() - before.keys():
        collection = row_id.split("/")[0]
        if collection not in NATURAL_KEYS or collection == col.PHASE_SEQUENCE_ENTRIES:
            continue  # what hangs on a new row; the row itself is counted
        row = after[row_id]
        phase = row.get("workflow_phase_key") if collection == col.TASK_TEMPLATES else None
        if phase and f"{col.WORKFLOW_PHASES}/{phase}" not in before:
            continue  # a step of a workflow phase that is new itself
        combination = names.get((collection, comparison_key(row.get(_name_field(row, collection)))))
        added[combination or ("elsewhere", "untouched")].append(f"{row_id} {row.get('name')!r}")
    for combination in added.keys() | (world.may_add.keys() if first_start else set()):
        allowed = world.may_add.get(combination, 0) if first_start else 0
        if len(added[combination]) != allowed:
            rows = added[combination]
            world.problems[combination].append(f"{len(rows)} rows added, not {allowed}: {rows}")
    keys = {row_id.split("/")[1] for row_id in after}
    for row_id, row in after.items():
        for reference in ("current_phase_key", "cultivar_key"):
            if row_id.startswith(f"{col.PLANT_INSTANCES}/") and row.get(reference) and row[reference] not in keys:
                tell(row_id, f"{reference} points at nothing")


def _start(world: World) -> None:
    run_seeds(world.db)
    failed = (tracking.seed_run_marker(world.db) or {}).get("failed_jobs")
    if failed:
        world.problems["elsewhere", "untouched"].append(f"failed jobs: {failed}")


@pytest.fixture(scope="module")
def world() -> Iterator[World]:
    name = run_database_name("catalogue_seed_matrix")
    system, db = create_database(name)
    patch = pytest.MonkeyPatch()
    try:
        bind_database(patch, db)
        world = World(db)
        _start(world)
        _start(world)  # the second start fills in what the first could not resolve yet (one fertilizer of one plan)
        assert not world.problems
        loaders = _loaders(db)
        assert set(loaders) == set(LOADERS)
        world.shipped_rows = _snapshot(db)

        _strip(db)
        for loader, shipped in loaders.items():
            _before_the_update(world, loader, shipped)
        _a_step_of_the_same_name_in_another_phase(world)
        # What nobody changed must stay, too.
        before = _snapshot(db)

        migration.up(db)
        _start(world)
        after = _snapshot(db)
        _compare(world, before, after, first_start=True)

        for loader, shipped in loaders.items():
            _after_the_update(world, loader, shipped, before, after)
        before = _snapshot(db)
        _start(world)
        _compare(world, before, _snapshot(db), first_start=False)
        yield world
    finally:
        patch.undo()
        system.delete_database(name)


TWIN = ("task_templates", "same_name_in_another_phase")


def _a_step_of_the_same_name_in_another_phase(world: World) -> None:
    """The phase is part of what names a step, so both may exist - whichever of them is read first."""
    step = next(row for row in world.db.collection(col.TASK_TEMPLATES).all() if row["name"] == "Defoliation")
    phases = world.db.collection(col.WORKFLOW_PHASES).find({"workflow_template_key": step["workflow_template_key"]})
    other = next(row["_key"] for row in phases if row["_key"] != step["workflow_phase_key"])
    twin = world.copy(col.TASK_TEMPLATES, step["_key"], {"workflow_phase_key": other, "sequence_order": 0})
    world.own_up(TWIN, col.TASK_TEMPLATES, twin)
    world.mark(TWIN, col.TASK_TEMPLATES, step["_key"])


def _after_the_update(
    world: World, loader: str, shipped: Loader, before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]
) -> None:
    """Renames of rows the first start has marked as shipped."""
    from app.data_access.arango.catalogue_identity import write_catalogue_row

    collection = shipped.collection
    field_name = _name_field({}, collection)

    def rename(case: str, key: str, name: str) -> None:
        world.built.add((loader, case))
        world.told[f"{collection}/{key}"] = (loader, case)
        write_catalogue_row(
            world.db, collection, {field_name: name}, lambda row: world.change(collection, key, row), key=key
        )

    exact, *_others = shipped.rows
    rename("renamed_after_the_update", exact, f"Umbenannt nach dem Update {next(world.numbers)}")
    if len(shipped.rows) > 4:
        key = shipped.rows[4]
    else:
        # Four rows are all this loader ships: the one the first start created for the renamed one is a shipped row.
        name = world.shipped_rows[f"{collection}/{shipped.rows[3]}"][field_name]
        created = (i for i in after.keys() - before.keys() if i.startswith(f"{collection}/"))
        key = next((i.split("/")[1] for i in created if after[i][field_name] == name), shipped.rows[2])
    rename("case_changed_after_the_update", key, _other_case(str(world.get(collection, key)[field_name])))


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("loader", LOADERS)
def test_the_start_after_the_update_leaves_every_row_as_it_was(world: World, loader: str, case: str) -> None:
    if (loader, case) in IMPOSSIBLE:
        assert (loader, case) not in world.built
        return
    assert (loader, case) in world.built
    assert world.problems.get((loader, case), []) == []


def test_a_step_of_the_same_name_in_another_phase_stays(world: World) -> None:
    assert world.problems.get(TWIN, []) == []


def test_no_job_fails_and_no_other_row_changes(world: World) -> None:
    assert world.problems.get(("elsewhere", "untouched"), []) == []
