"""F-55: every catalogue a seed loader writes x every way its rows can look on the day of the update.

The state before v0124 is built from the real seeds: rows as the loaders wrote them, without the identity and without
``shipped_as``, and beside them what people did. What a person wrote must be the same afterwards, no row and no edge
may be lost, none may be added to what is theirs, none may come back, no garden may point at nothing. The stages:

* ``update`` - the update and its first start; then people rename, edit and extend shipped rows, and a second start.
* ``interrupted_after_the_first_write``, ``interrupted_in_the_middle`` - from the same state before the update, every
  loader is cut off there, once, and the start then runs in full. Cut off after its *last* write a loader leaves what
  a finished one leaves, so the full start after them is that case.
* ``down_and_up`` - the migration is taken back and applied again after all that.

One database serves all combinations of a stage: each takes a shipped row of its own.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from itertools import count
from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD, comparison_key
from app.migrations.framework import tracking
from app.migrations.seed_plant_info_extended import YAML_FILES
from app.migrations.seeds import registry
from app.migrations.seeds.registry import run_seeds
from app.migrations.versions.v0124_catalogue_identity import migration
from app.migrations.yaml_loader import load_yaml
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("full seed runs over the stored catalogue"),
]

GARDEN = "garden_a"

#: What a person changed in the row beside its name; fields the loader of the catalogue writes, so a loss shows.
OWN_CONTENT: dict[str, dict[str, Any]] = {
    col.CULTIVARS: {"breeder": "EIGEN", "days_to_maturity": 77},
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
    col.WORKFLOW_PHASES: (col.TASK_TEMPLATES, "workflow_phase_key", {"instruction": "EIGEN"}),
}
#: Every field by which a row belongs to another one: a row added below a person's entry is reported there.
BELONGS_TO: dict[str, tuple[str, str]] = {
    col.PHASE_SEQUENCE_ENTRIES: (col.PHASE_SEQUENCES, "phase_sequence_key"),
    col.NUTRIENT_PLAN_PHASE_ENTRIES: (col.NUTRIENT_PLANS, "plan_key"),
    col.REQUIREMENT_PROFILES: (col.GROWTH_PHASES, "phase_key"),
    col.NUTRIENT_PROFILES: (col.GROWTH_PHASES, "phase_key"),
    col.PHASE_TRANSITION_RULES: (col.GROWTH_PHASES, "from_phase_key"),
    col.TASK_TEMPLATES: (col.WORKFLOW_PHASES, "workflow_phase_key"),
}
#: Loader -> an outdated value of a field it writes on every start. The others leave an existing row alone.
REFRESHED: dict[str, dict[str, Any]] = {
    "cultivars:seed_data": {"days_to_maturity": 77},
    "growth_phases:plant_info": {"typical_duration_days": 77},
    "growth_phases:plant_info_extended": {"typical_duration_days": 77},
    "nutrient_plans:fertilizers_and_hydro": {"description": "ALT"},
    "nutrient_plans:plagron": {"description": "ALT"},
    "nutrient_plans:gardol": {"description": "ALT"},
    "nutrient_plans:ro": {"description": "ALT"},
    "nutrient_plans:outdoor": {"description": "ALT"},
    "phase_sequences": {"description": "ALT"},
    "workflow_phases": {"duration_days": 77},
    "task_templates": {"instruction": "ALT"},
}
SNAPSHOT = (
    *NATURAL_KEYS,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
    col.REQUIREMENT_PROFILES,
    col.NUTRIENT_PROFILES,
    col.PHASE_TRANSITION_RULES,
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
    "own_phase_with_a_generic_name",
)
#: Cases that start from a row the update has marked, so an interrupted first start does not have them.
AFTER_THE_UPDATE = {"renamed_after_the_update", "case_changed_after_the_update", "own_phase_with_a_generic_name"}
INTERRUPTED = {
    "interrupted_after_the_first_write": lambda writes: 1,
    "interrupted_in_the_middle": lambda writes: (writes + 1) // 2,
}
STAGES = ("update", *INTERRUPTED, "down_and_up")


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
IMPOSSIBLE = {
    ("phase_sequences", "private_row_of_a_garden"): "a phase sequence never belongs to a garden",
    **{
        (loader, "own_phase_with_a_generic_name"): "only the loaders that replace a species' phases ask for this"
        for loader in LOADERS
        if not loader.startswith("growth_phases:") or loader == "growth_phases:outdoor"
    },
}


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
    #: Species of a garden this test made; like every species without one they are bound to a phase sequence.
    unbound: set[str] = field(default_factory=set)
    #: Combination -> how many rows the first start may add.
    may_add: dict[tuple[str, str], int] = field(default_factory=dict)
    #: Stage -> combination -> what went wrong.
    found: dict[str, dict[tuple[str, str], list[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(list))
    )
    stage: str = "update"
    updated: bool = False
    #: Combinations that were built.
    built: set[tuple[str, str]] = field(default_factory=set)
    #: The rows as the seeds wrote them.
    shipped_rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    numbers: Iterator[int] = field(default_factory=lambda: count(1))

    @property
    def problems(self) -> dict[tuple[str, str], list[str]]:
        return self.found[self.stage]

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
        added = self.own_child(collection, key)
        if added:
            self.told[added] = combination
            self.own.add(added)

    def own_child(self, collection: str, key: str) -> str | None:
        """Something a person added below the row, in the graph as well; returns its ``_id``."""
        from app.data_access.arango.catalogue_identity import write_catalogue_row

        if collection == col.GROWTH_PHASES:
            # Nothing hangs on a phase in a list; what a person decides there is that a transition does not happen.
            for rule in self.db.collection(col.PHASE_TRANSITION_RULES).find({"from_phase_key": key}):
                self.db.collection(col.PHASE_TRANSITION_RULES).delete(rule["_key"])
                self.db.aql.execute(
                    "FOR e IN @@edges FILTER e._to == @id REMOVE e IN @@edges",
                    bind_vars={"@edges": col.GOVERNED_BY, "id": rule["_id"]},
                )
            return None
        children = self.children(collection, key)
        if not children:
            return None
        child, _reference, _values = CHILDREN[collection]
        ignored = {IDENTITY_FIELD, SHIPPED_FIELD}
        body = {k: v for k, v in children[0].items() if not k.startswith("_") and k not in ignored}
        body["_key"] = f"own{next(self.numbers):04d}"
        row_id, own_id = f"{collection}/{key}", f"{child}/{body['_key']}"
        if collection == col.PHASE_SEQUENCES:
            used = {entry["phase_definition_key"] for entry in children}
            definitions = sorted(row["_key"] for row in self.db.collection(col.PHASE_DEFINITIONS).all())
            body |= {"phase_definition_key": next(k for k in definitions if k not in used), "sequence_order": 900}
            edges = {
                col.SEQ_HAS_ENTRY: (row_id, own_id),
                col.ENTRY_USES_DEFINITION: (own_id, f"{col.PHASE_DEFINITIONS}/{body['phase_definition_key']}"),
            }
        elif collection == col.NUTRIENT_PLANS:
            body["sequence_order"] = 99
            edges = {col.HAS_PHASE_ENTRY: (row_id, own_id)}
        else:
            body |= {"name": f"Eigener Schritt {next(self.numbers)}", "sequence_order": 99}
            edges = {col.WF_CONTAINS: (f"{col.WORKFLOW_TEMPLATES}/{body['workflow_template_key']}", own_id)}
        if self.updated and child in NATURAL_KEYS:
            write_catalogue_row(self.db, child, body, self.db.collection(child).insert)
        else:
            self.db.collection(child).insert(body)
        for name, (start, end) in edges.items():
            self.db.collection(name).insert({"_from": start, "_to": end})
        return own_id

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
            if collection == col.WORKFLOW_PHASES and "workflow_template_key" in values:
                body |= {"workflow_template_key": values["workflow_template_key"], "tenant_key": GARDEN}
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
        world.unbound.add(species["_id"])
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


@dataclass(frozen=True)
class Snapshot:
    rows: dict[str, dict[str, Any]]
    #: ``(edge collection, _from, _to, content)`` -> how often. A loader may write an edge anew: its key says nothing.
    edges: Counter[tuple[str, str, str, str]]


def _snapshot(db: Any) -> Snapshot:
    return Snapshot(
        {row["_id"]: _plain(row) for collection in SNAPSHOT for row in db.collection(collection).all()},
        Counter(
            (name, edge["_from"], edge["_to"], json.dumps(_content(edge), sort_keys=True))
            for name in col.EDGE_COLLECTIONS
            for edge in db.collection(name).all()
        ),
    )


def _content(edge: dict[str, Any]) -> dict[str, Any]:
    ignored = {"created_at", "updated_at"}
    return {k: v for k, v in _plain(edge).items() if not k.startswith("_") and k not in ignored and v is not None}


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


def _compare(world: World, old_state: Snapshot, new_state: Snapshot, may_add: dict[tuple[str, str], int]) -> None:
    before, after = old_state.rows, new_state.rows

    def tell(row_id: str, problem: str) -> None:
        world.problems[world.told.get(row_id, ("elsewhere", "untouched"))].append(f"{row_id}: {problem}")

    for row_id in before.keys() - after.keys():
        tell(row_id, "lost")
    for row_id in before.keys() & after.keys():
        ignored = BOOKKEEPING if row_id in world.own else SHIPPED_BOOKKEEPING
        if world.stage == "down_and_up":
            ignored = {*ignored, SHIPPED_FIELD}  # the way back takes the marks away
        old, new = before[row_id], after[row_id]
        changed = {name for name in old.keys() | new.keys() if name not in ignored and old.get(name) != new.get(name)}
        if changed:
            tell(row_id, "changed " + ", ".join(f"{n}: {old.get(n)!r} -> {new.get(n)!r}" for n in sorted(changed)))
        fresh = world.shipped_rows.get(row_id, {}).get(SHIPPED_FIELD)
        if fresh and row_id not in world.own and new.get(SHIPPED_FIELD) != fresh:
            tell(row_id, f"shipped as {new.get(SHIPPED_FIELD)!r}, on a fresh installation as {fresh!r}")
    names = {
        (row_id.split("/")[0], comparison_key(row.get(_name_field(row, row_id.split("/")[0])))): combination
        for row_id, combination in world.told.items()
        if (row := world.shipped_rows.get(row_id))
    }
    added: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row_id in after.keys() - before.keys():
        collection = row_id.split("/")[0]
        row = after[row_id]
        if collection in BELONGS_TO and row.get(BELONGS_TO[collection][1]):
            owner, reference = BELONGS_TO[collection]
            parent = f"{owner}/{row[reference]}"
            if parent not in before:
                continue  # what hangs on a new row; the row itself is counted
            if collection != col.TASK_TEMPLATES or parent in world.own:
                tell(parent, f"{row_id} added below it")
                continue
        combination = names.get((collection, comparison_key(row.get(_name_field(row, collection)))))
        added[combination or ("elsewhere", "untouched")].append(f"{row_id} {row.get('name')!r}")
    for combination in added.keys() | may_add.keys():
        allowed = may_add.get(combination, 0)
        if len(added[combination]) != allowed:
            rows = added[combination]
            world.problems[combination].append(f"{len(rows)} rows added, not {allowed}: {rows}")
    keys = {row_id.split("/")[1] for row_id in after}
    for row_id, row in after.items():
        for reference in ("current_phase_key", "cultivar_key"):
            if row_id.startswith(f"{col.PLANT_INSTANCES}/") and row.get(reference) and row[reference] not in keys:
                tell(row_id, f"{reference} points at nothing")
    for (name, start, end, _content), times in (old_state.edges - new_state.edges).items():
        tell(start if start in world.told else end, f"{times} edge(s) {name} {start} -> {end} lost")
    for (name, start, end, _content), times in (new_state.edges - old_state.edges).items():
        if any(place.split("/")[0] in SNAPSHOT and place not in before for place in (start, end)):
            continue  # an edge of a new row
        if name == col.HAS_PHASE_SEQUENCE and start in world.unbound:
            continue
        tell(start if start in world.told else end, f"{times} edge(s) {name} {start} -> {end} added")


def _start(world: World) -> None:
    """One start of the application, as far as the catalogue is concerned."""
    run_seeds(world.db)
    failed = (tracking.seed_run_marker(world.db) or {}).get("failed_jobs")
    if failed:
        world.problems["elsewhere", "untouched"].append(f"failed jobs: {failed}")


class Interrupted(BaseException):
    """The process ends here: nothing in the loaders may catch it."""


WRITES = re.compile(r"\b(INSERT|UPDATE|UPSERT|REPLACE|REMOVE)\b")


@contextmanager
def _writes(db: Any, stop_after: int | None = None) -> Iterator[Callable[[], int]]:
    """Count the write requests to the database and end the process after the given one."""
    connection, seen = db.conn, 0
    send = connection.send_request

    def is_write(request: Any) -> bool:
        if request.endpoint.startswith("/_api/cursor"):
            return bool(isinstance(request.data, dict) and WRITES.search(str(request.data.get("query"))))
        writes = {"post", "put", "patch", "delete"}
        return request.endpoint.startswith("/_api/document") and request.method in writes

    def counted(request: Any) -> Any:
        nonlocal seen
        response = send(request)
        if is_write(request):
            seen += 1
            if seen == stop_after:
                raise Interrupted
        return response

    connection.send_request = counted
    try:
        yield lambda: seen
    finally:
        del connection.send_request


def _counting(jobs: list[registry.SeedJob], counts: dict[str, int]) -> list[registry.SeedJob]:
    def counted(job: registry.SeedJob) -> Callable[[Any], object]:
        def run(db: Any) -> object:
            with _writes(db) as seen:
                result = job.run(db)
            counts[job.name] = seen()
            return result

        return run

    return [replace(job, run=counted(job)) for job in jobs]


def _copy_database(source: Any, name: str) -> Any:
    _system, target = create_database(name)
    for collection in source.collections():
        if not collection["system"] and (rows := list(source.collection(collection["name"]).all())):
            target.collection(collection["name"]).import_bulk(rows, on_duplicate="replace", halt_on_error=True)
    return target


@dataclass
class Installation:
    """The stages' findings and what the interrupted starts begin with."""

    world: World
    interrupted: dict[str, World]
    #: Loader job -> how many writes its first start after the update takes.
    writes: dict[str, int]
    before: Snapshot


@pytest.fixture(scope="module")
def installation() -> Iterator[Installation]:
    names = {stage: run_database_name(f"catalogue_seed_{stage[-12:]}") for stage in ("update", *INTERRUPTED)}
    system, db = create_database(names["update"])
    patch = pytest.MonkeyPatch()
    try:
        bind_database(patch, db)
        world = World(db)
        _start(world)
        _start(world)  # the second start fills in what the first could not resolve yet (one fertilizer of one plan)
        assert not world.problems
        loaders = _loaders(db)
        assert set(loaders) == set(LOADERS)
        world.shipped_rows = _snapshot(db).rows

        _strip(db)
        for loader, shipped in loaders.items():
            _before_the_update(world, loader, shipped)
        _a_step_of_the_same_name_in_another_phase(world)
        _an_edited_default_phase(world)
        # What nobody changed must stay, too.
        before = _snapshot(db)
        interrupted = {
            stage: World(
                _copy_database(db, names[stage]),
                told=dict(world.told),
                own=set(world.own),
                unbound=world.unbound,
                may_add=dict(world.may_add),
                built=set(world.built),
                shipped_rows=world.shipped_rows,
                stage=stage,
            )
            for stage in INTERRUPTED
        }

        migration.up(db)
        world.updated = True
        counts: dict[str, int] = {}
        build = registry._build_jobs
        with pytest.MonkeyPatch.context() as counting:
            counting.setattr(registry, "_build_jobs", lambda: _counting(build(), counts))
            _start(world)
        after = _snapshot(db)
        _compare(world, before, after, world.may_add)

        for loader, shipped in loaders.items():
            _after_the_update(world, loader, shipped, before.rows, after.rows)
        second = _snapshot(db)
        # A shipped row nobody renamed says after a start what its file says, whatever it said before.
        for loader, outdated in REFRESHED.items():
            world.change(loaders[loader].collection, loaders[loader].rows[2], outdated)
        _start(world)
        _compare(world, second, _snapshot(db), {})

        world.stage = "down_and_up"
        third = _snapshot(db)
        migration.down(db)
        migration.up(db)
        _start(world)
        # Without the marks a renamed row is someone's own: the shipped one comes back beside it, once.
        come_back = {
            (loader, "renamed_after_the_update"): int(shipped.collection != col.GROWTH_PHASES)
            for loader, shipped in loaders.items()
        }
        _compare(world, third, _snapshot(db), come_back)
        yield Installation(world, interrupted, counts, before)
    finally:
        patch.undo()
        for name in names.values():
            system.delete_database(name, ignore_missing=True)


@pytest.fixture(scope="module")
def stages(installation: Installation) -> dict[str, World]:
    """Every stage's world; the interrupted starts run here."""
    for stage, world in installation.interrupted.items():
        with pytest.MonkeyPatch.context() as patch:
            bind_database(patch, world.db)
            migration.up(world.db)
            for job in registry._build_jobs():
                writes = installation.writes[job.name]
                if writes:
                    with _writes(world.db, INTERRUPTED[stage](writes)), pytest.raises(Interrupted):
                        job.run(world.db)
                job.run(world.db)
            _start(world)
            _compare(world, installation.before, _snapshot(world.db), world.may_add)
    return {"update": installation.world, "down_and_up": installation.world, **installation.interrupted}


TWIN = ("task_templates", "same_name_in_another_phase")
EDITED_DEFAULT = ("growth_phases:seed_data", "edited_default_phase")


def _an_edited_default_phase(world: World) -> None:
    """A person edited one of the phases ``seed_data`` gives a species no file has phases for."""
    from app.migrations.seed_phase_ownership import species_with_seeded_phases

    outdoor = {entry["scientific_name"] for entry in load_yaml("lifecycles_outdoor.yaml")["lifecycles"]}
    named = {row["name"] for row in load_yaml("species.yaml")["default_phases"]}
    lifecycles = {row["species_key"]: row["_key"] for row in world.db.collection(col.LIFECYCLE_CONFIGS).all()}
    for name, key in sorted(_species(world.db).items()):
        if name in species_with_seeded_phases() | outdoor or key not in lifecycles:
            continue
        phases = sorted(
            world.db.collection(col.GROWTH_PHASES).find({"lifecycle_key": lifecycles[key]}),
            key=lambda row: row["sequence_order"],
        )
        if {row["name"] for row in phases} == named and not any(row["_id"] in world.told for row in phases):
            world.own_up(EDITED_DEFAULT, col.GROWTH_PHASES, phases[1]["_key"])
            return
    raise AssertionError("no species has the default phases")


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
    """What people do to rows the first start has marked as shipped: rename them, edit them, add to them."""
    from app.data_access.arango.catalogue_identity import write_catalogue_row

    collection = shipped.collection
    field_name = _name_field({}, collection)

    def rename(case: str, key: str, name: str) -> None:
        world.built.add((loader, case))
        world.told[f"{collection}/{key}"] = (loader, case)
        write_catalogue_row(
            world.db, collection, {field_name: name}, lambda row: world.change(collection, key, row), key=key
        )
        world.own_up((loader, case), collection, key)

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
    if (loader, "own_phase_with_a_generic_name") not in IMPOSSIBLE:
        assert key != shipped.rows[-1] and len(shipped.rows) > 4, loader
        _own_phase_with_a_generic_name(world, loader, shipped.rows[-1])


def _own_phase_with_a_generic_name(world: World, loader: str, first_phase: str) -> None:
    """A person took the first shipped phase of a species away and added one called like a default phase."""
    from app.common.dependencies import get_lifecycle_repo
    from app.data_access.arango.catalogue_identity import write_catalogue_row

    combination = (loader, "own_phase_with_a_generic_name")
    phases = world.db.collection(col.GROWTH_PHASES)
    first = phases.get(first_phase)
    get_lifecycle_repo().delete_phase(first_phase)
    siblings = list(phases.find({"lifecycle_key": first["lifecycle_key"]}))
    held = {row["name"] for row in siblings}
    ignored = {IDENTITY_FIELD, SHIPPED_FIELD}
    own = {k: v for k, v in first.items() if not k.startswith("_") and k not in ignored} | {
        "_key": f"own{next(world.numbers):04d}",
        "name": next(name for name in ("seedling", "vegetative", "flowering") if name not in held | {first["name"]}),
        **OWN_CONTENT[col.GROWTH_PHASES],
    }
    write_catalogue_row(world.db, col.GROWTH_PHASES, own, phases.insert)
    world.db.collection(col.CONSISTS_OF).insert(
        {"_from": f"{col.LIFECYCLE_CONFIGS}/{first['lifecycle_key']}", "_to": f"{col.GROWTH_PHASES}/{own['_key']}"}
    )
    for sibling in siblings:
        world.told[sibling["_id"]] = combination
    world.mark(combination, col.GROWTH_PHASES, str(own["_key"]), own=True)


@pytest.mark.parametrize("stage", STAGES)
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("loader", LOADERS)
def test_a_start_leaves_every_row_as_it_was(stages: dict[str, World], loader: str, case: str, stage: str) -> None:
    world = stages[stage]
    if (loader, case) in IMPOSSIBLE or (stage in INTERRUPTED and case in AFTER_THE_UPDATE):
        assert (loader, case) not in world.built
        return
    assert (loader, case) in world.built
    assert world.found[stage].get((loader, case), []) == []


@pytest.mark.parametrize("stage", STAGES)
def test_a_step_of_the_same_name_in_another_phase_stays(stages: dict[str, World], stage: str) -> None:
    assert stages[stage].found[stage].get(TWIN, []) == []


@pytest.mark.parametrize("stage", STAGES)
def test_an_edited_default_phase_stays_a_persons_own(stages: dict[str, World], stage: str) -> None:
    assert stages[stage].found[stage].get(EDITED_DEFAULT, []) == []


@pytest.mark.parametrize("stage", STAGES)
def test_no_job_fails_and_no_other_row_changes(stages: dict[str, World], stage: str) -> None:
    assert stages[stage].found[stage].get(("elsewhere", "untouched"), []) == []


def test_every_loader_was_cut_off(installation: Installation) -> None:
    jobs = {"core_data", "adventskalender", "plant_info", "plant_info_extended", "phase_sequences", "plagron", "gardol"}
    assert not {job for job in jobs if installation.writes[job] < 3}, installation.writes
    assert installation.writes["substrates"], "one statement marks them all"
