"""#1957 — the nutrient-plan seed loaders only ever match a *global* plan, and see all of them.

The loaders matched a seed to a row through ``{p.name: p}`` over
``get_all(limit=100|200, all_tenants=True)``. ``nutrient_plans.name`` is not
unique, so a tenant's plan named like a seed was found by name and rewritten from
the seed model as global (its own phase entries outside the YAML deleted), and a
seed past row 100/200 of the name-sorted catalogue was not found and created again
on every boot.
"""

from __future__ import annotations

import pytest

from app.migrations.seed_fertilizers import run_seed_fertilizers
from app.migrations.seed_gardol import run_seed_gardol
from app.migrations.seed_nutrient_plans_hydro import run_seed_nutrient_plans_hydro
from app.migrations.seed_nutrient_plans_outdoor import run_seed_nutrient_plans_outdoor
from app.migrations.seed_nutrient_plans_ro import run_seed_nutrient_plans_ro
from app.migrations.seed_plagron import run_seed_plagron
from app.migrations.versions.v0066_reset_legacy_seed_tenant_stamps import seed_identities
from app.migrations.yaml_loader import load_yaml
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the plan loaders are measured against a real server"),
]

_DB_NAME = run_database_name("seed_plan_loaders_ownership")
_LOADERS = (
    run_seed_fertilizers,
    run_seed_plagron,
    run_seed_gardol,
    run_seed_nutrient_plans_outdoor,
    run_seed_nutrient_plans_ro,
    run_seed_nutrient_plans_hydro,
)
_TENANT = "t-grower"
#: More than the largest ``limit`` any loader used (200), all sorting before every real name.
_FILLER = 230


@pytest.fixture
def db(monkeypatch):
    system, database = create_database(_DB_NAME)
    bind_database(monkeypatch, database)
    yield database
    system.delete_database(_DB_NAME)


def _boot() -> None:
    for loader in _LOADERS:
        loader()


def _seed_names() -> list[str]:
    return sorted(seed_identities().nutrient_plans)


def _global_plans(db, name: str) -> list[dict]:
    return list(
        db.aql.execute(
            'FOR p IN nutrient_plans FILTER p.name == @name AND (p.tenant_key == "" OR p.tenant_key == null) RETURN p',
            bind_vars={"name": name},
        )
    )


def _snapshot(db, collection: str, keys: list[str]) -> list[dict]:
    return [db.collection(collection).get(key) for key in keys]


def test_a_tenants_plan_named_like_a_seed_is_left_untouched_by_a_boot(db) -> None:
    names = _seed_names()
    plan_keys: list[str] = []
    entry_keys: list[str] = []
    for name in names:
        plan = db.collection("nutrient_plans").insert(
            {"name": name, "tenant_key": _TENANT, "description": "mine", "species_keys": [], "tags": ["own"]}
        )
        plan_keys.append(plan["_key"])
        for seq in (1, 99):  # 99 is a phase the seed YAML does not carry
            entry = db.collection("nutrient_plan_phase_entries").insert(
                {
                    "plan_key": plan["_key"],
                    "phase_name": "vegetative",
                    "sequence_order": seq,
                    "week_start": 1,
                    "week_end": 2,
                    "npk_ratio": [1, 1, 1],
                    "delivery_channels": [],
                }
            )
            entry_keys.append(entry["_key"])
    plans_before = _snapshot(db, "nutrient_plans", plan_keys)
    entries_before = _snapshot(db, "nutrient_plan_phase_entries", entry_keys)

    _boot()
    _boot()

    assert _snapshot(db, "nutrient_plans", plan_keys) == plans_before
    assert _snapshot(db, "nutrient_plan_phase_entries", entry_keys) == entries_before
    for name in names:
        globals_ = _global_plans(db, name)
        assert len(globals_) == 1, f"{name!r}: expected exactly one global seed plan, got {len(globals_)}"
        assert globals_[0]["_key"] not in plan_keys


def test_a_seed_beyond_the_old_lookup_limit_is_found_and_not_created_again(db) -> None:
    for i in range(_FILLER):
        db.collection("nutrient_plans").insert({"name": f"000-filler-{i:04d}", "tenant_key": ""})

    _boot()
    after_first = db.collection("nutrient_plans").count()
    _boot()

    assert db.collection("nutrient_plans").count() == after_first
    for name in _seed_names():
        assert len(_global_plans(db, name)) == 1, name


def test_a_global_seed_plan_is_still_upserted_from_the_yaml(db) -> None:
    name = _seed_names()[0]
    _boot()
    (plan,) = _global_plans(db, name)
    db.collection("nutrient_plans").update({"_key": plan["_key"], "description": "drifted"})

    _boot()

    (after,) = _global_plans(db, name)
    assert after["_key"] == plan["_key"]
    assert after["description"] != "drifted"


def test_a_boot_moves_a_seeded_plan_to_adjacent_weeks_and_leaves_a_tenants_copy_alone(db) -> None:
    """#3399: an installation holds the seeds with shared boundary weeks; the loaders converge them in place."""
    _boot()
    name = "Plagron 100% Terra — Cannabis"
    plan_key = _global_plans(db, name)[0]["_key"]
    entries = db.collection("nutrient_plan_phase_entries")

    def weeks(key: str) -> list[tuple[int, int]]:
        rows = sorted(entries.find({"plan_key": key}), key=lambda e: e["sequence_order"])
        return [(e["week_start"], e["week_end"]) for e in rows]

    before = [(1, 2), (2, 4), (4, 6), (6, 9), (9, 12), (12, 13)]
    copy = db.collection("nutrient_plans").insert({"name": name, "tenant_key": _TENANT, "species_keys": []})["_key"]
    for entry in sorted(entries.find({"plan_key": plan_key}), key=lambda e: e["sequence_order"]):
        if entry["sequence_order"] > len(before):  # the seed split the flowering weeks later (#3450)
            entries.delete(entry["_key"])
            continue
        old = dict(zip(("week_start", "week_end"), before[entry["sequence_order"] - 1], strict=True))
        entries.update({"_key": entry["_key"], **old})
        entries.insert(
            {**{k: v for k, v in entry.items() if k not in ("_key", "_id", "_rev")}, **old, "plan_key": copy}
        )
    keys = {e["_key"] for e in entries.find({"plan_key": plan_key})}

    _boot()

    assert weeks(plan_key) == [(1, 1), (2, 3), (4, 5), (6, 8), (9, 9), (10, 10), (11, 13), (14, 14)]
    after = {e["_key"] for e in entries.find({"plan_key": plan_key})}
    assert keys < after  # moved in place; only the two phases the installation lacked are new
    assert len(after - keys) == 2
    assert weeks(copy) == before


def test_an_upgrade_adds_the_hydro_plans_once_and_marks_the_houseplants(db) -> None:
    """#3427: an installation seeded before holds neither the plans nor the marker, and a tenant's edits stay."""
    _boot()
    hydro = {p["name"] for p in load_yaml("nutrient_plans_hydro.yaml")["nutrient_plans"]}
    entries = db.collection("nutrient_plan_phase_entries")
    for name in hydro:
        (plan,) = _global_plans(db, name)
        entries.delete_match({"plan_key": plan["_key"]})
        db.collection("nutrient_plans").delete(plan["_key"])
    houseplant = _global_plans(db, "Monstera deliciosa — Gardol Grünpflanzendünger")[0]["_key"]
    db.aql.execute(
        "FOR e IN nutrient_plan_phase_entries REPLACE e WITH UNSET(e, 'time_base') IN nutrient_plan_phase_entries"
    )
    dosages = (
        "FOR e IN nutrient_plan_phase_entries FILTER e.plan_key == @p SORT e.sequence_order RETURN e.delivery_channels"
    )

    def channels() -> list[list[dict]]:
        """An update writes an unset field as ``null``, an insert leaves it out; both mean the same."""
        rows = db.aql.execute(dosages, bind_vars={"p": houseplant})
        return [[{k: v for k, v in channel.items() if v is not None} for channel in row] for row in rows]

    before = channels()
    mine = db.collection("nutrient_plans").insert({"name": sorted(hydro)[0], "tenant_key": _TENANT, "description": "x"})
    copied = entries.insert({"plan_key": mine["_key"], "phase_name": "dormancy", "sequence_order": 1, "week_start": 1})
    kept = _snapshot(db, "nutrient_plan_phase_entries", [copied["_key"]])

    _boot()
    _boot()

    for name in hydro:
        (plan,) = _global_plans(db, name)
        assert list(entries.find({"plan_key": plan["_key"]})), name
    marks = sorted(entries.find({"plan_key": houseplant}), key=lambda e: e["sequence_order"])
    assert [e["time_base"] for e in marks] == ["from_planting"] * 2 + ["calendar_year"] * 3
    assert channels() == before
    assert _snapshot(db, "nutrient_plan_phase_entries", [copied["_key"]]) == kept
    assert db.collection("nutrient_plans").get(mine["_key"])["description"] == "x"
