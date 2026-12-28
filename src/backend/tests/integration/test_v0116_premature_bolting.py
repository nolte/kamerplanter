"""F-35 acceptance-7 and the migration half of acceptance-10: v0116 on a real ArangoDB.

The world is an installation before F-35: the thirteen species in the bindings such an installation can have, the two
older vegetable sequences without a bolting entry, no ``biennial_first_year_harvest``, spinach with its legacy growth
phases and the rule ``vegetative -> bolting``, and one plant per start state of the acceptance criteria.

Locally it needs a database::

    docker run -d --rm -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_v0116_premature_bolting.py -v
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from structlog.testing import capture_logs

from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.domain.engines.phase_reachability import find_unreachable_phases
from app.domain.models.phase import PhaseHistory
from app.domain.models.phase_sequence import PhaseSequenceEntry
from app.migrations.seed_data import report_binding_divergence
from app.migrations.seeds.registry import run_seeds
from app.migrations.versions.v0116_premature_bolting import PrematureBoltingMigration, migration
from tests.integration.test_tenant_export_roundtrip import LEAD, _export, _parts, _service
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration moves bindings, plants and histories in AQL on a real server"),
]

_NOW = datetime.now(UTC)
_SPINACH, _LETTUCE, _ONION, _CARROT = "sp_spinach", "sp_lettuce", "sp_onion", "sp_carrot"
_NAMES = {
    _SPINACH: "Spinacia oleracea",
    _LETTUCE: "Lactuca sativa",
    _ONION: "Allium cepa",
    _CARROT: "Daucus carota",
    "sp_radish": "Raphanus sativus",
    "sp_coriander": "Coriandrum sativum",
    "sp_rocket": "Eruca vesicaria",
    "sp_fennel": "Foeniculum vulgare",
    "sp_beet": "Beta vulgaris subsp. vulgaris",
    "sp_celery": "Apium graveolens",
    "sp_celeriac": "Apium graveolens var. rapaceum",
    "sp_kohlrabi": "Brassica oleracea var. gongylodes",
    "sp_cabbage": "Brassica oleracea var. capitata",
}
#: The sequences as an installation before F-35 has them; the entry key is ``<sequence>.<phase>``.
_SEQUENCES = {
    "indoor_default": ("seedling", "vegetative", "flowering", "flushing", "ripening"),
    "annual_harvest": ("germination", "seedling", "vegetative", "ripening", "senescence"),
    "biennial_vernalization": ("germination", "seedling", "vegetative", "dormancy", "flowering", "ripening"),
}
_DAYS = {
    "germination": 7, "seedling": 14, "vegetative": 30, "flowering": 30, "flushing": 14, "ripening": 30,
    "senescence": 14, "dormancy": 90,
}  # fmt: skip
_CLOSING = {"exited_at", "actual_duration_days", "transition_reason"}


def _days_ago(days: int) -> str:
    return (_NOW - timedelta(days=days)).isoformat()


def _insert(db: Any, collection: str, docs: list[dict[str, Any]]) -> None:
    refused = [r for r in db.collection(collection).insert_many(docs) if isinstance(r, Exception)]
    assert not refused, refused


def _plant(
    db: Any,
    key: str,
    species: str,
    phase: str,
    *,
    planted: int = 20,
    history: list[dict[str, Any]] | None = None,
    ended: bool = False,
) -> None:
    """A plant with its history; ``history`` rows are ``{name, entered, exited?, cycle?}`` in days ago."""
    _insert(
        db,
        "plant_instances",
        [
            {
                "_key": key,
                "tenant_key": "t_a",
                "instance_id": key,
                "species_key": species,
                "planted_on": (_NOW - timedelta(days=planted)).date().isoformat(),
                "current_phase_key": phase,
                "current_phase_started_at": _days_ago(5),
                "removed_on": date.today().isoformat() if ended else None,
            }
        ],
    )
    for number, row in enumerate(history or []):
        doc = {
            "_key": f"{key}-h{number}",
            "plant_instance_key": key,
            "phase_key": phase,
            "phase_name": row["name"],
            "entered_at": _days_ago(row["entered"]),
            "exited_at": _days_ago(row["exited"]) if "exited" in row else None,
            "cycle_number": row.get("cycle", 1),
            "transition_reason": "initial",
            "is_premature": False,
        }
        _insert(db, "phase_histories", [doc])
        _insert(
            db,
            "phase_history_edge",
            [{"_from": f"plant_instances/{key}", "_to": f"phase_histories/{key}-h{number}"}],
        )


def _catalogue(db: Any) -> None:
    _insert(
        db, "phase_definitions", [{"_key": f"d_{n}", "name": n, "typical_duration_days": d} for n, d in _DAYS.items()]
    )
    for name, phases in _SEQUENCES.items():
        _insert(db, "phase_sequences", [{"_key": name, "name": name, "is_system": True}])
        for order, phase in enumerate(phases):
            entry = f"{name}.{phase}"
            _insert(
                db,
                "phase_sequence_entries",
                [
                    {
                        "_key": entry,
                        "phase_sequence_key": name,
                        "phase_definition_key": f"d_{phase}",
                        "sequence_order": order,
                    }
                ],
            )
    _insert(
        db,
        "species",
        [
            {"_key": k, "scientific_name": n, "scientific_name_normalized": n.lower(), "tenant_key": ""}
            for k, n in _NAMES.items()
        ],
    )
    bindings = [(key, "indoor_default") for key in _NAMES]  # spinach and onion too: v0040 could rebind them there
    bindings.append((_SPINACH, "annual_harvest"))  # ... and the outdoor seed then added its own edge
    _insert(
        db,
        "has_phase_sequence",
        [{"_from": f"species/{s}", "_to": f"phase_sequences/{q}", "bound_by": "seed"} for s, q in bindings],
    )
    _insert(
        db,
        "lifecycle_configs",
        [
            {
                "_key": "lc_spinach",
                "species_key": _SPINACH,
                "cycle_type": "annual",
                "phase_sequence_key": "indoor_default",
            },
            {"_key": "lc_lettuce", "species_key": _LETTUCE, "cycle_type": "annual"},
        ],
    )
    legacy = ("germination", "seedling", "vegetative", "ripening", "senescence", "bolting")
    _insert(
        db,
        "growth_phases",
        [
            {
                "_key": f"gp.{n}",
                "name": n,
                "lifecycle_key": "lc_spinach",
                "sequence_order": i,
                "typical_duration_days": 14,
            }
            for i, n in enumerate(legacy, 1)
        ],
    )
    rule = {"from_phase_key": "gp.vegetative", "to_phase_key": "gp.bolting", "trigger_type": "photoperiod_based"}
    _insert(db, "phase_transition_rules", [{"_key": "rule", "is_premature": True, **rule}])
    _insert(db, "governed_by", [{"_from": "growth_phases/gp.vegetative", "_to": "phase_transition_rules/rule"}])
    _insert(
        db,
        "next_phase",
        [{"_from": "growth_phases/gp.vegetative", "_to": "growth_phases/gp.bolting", "transition_rule_key": "rule"}],
    )


def _plants(db: Any) -> None:
    opened = [{"name": "seedling", "entered": 20, "exited": 10}, {"name": "vegetative", "entered": 10}]
    _plant(db, "same_name", _LETTUCE, "indoor_default.vegetative", history=opened)
    flowering = [{"name": "flowering", "entered": 10}]
    _plant(db, "by_days", _LETTUCE, "indoor_default.flowering", planted=60, history=flowering)
    _plant(db, "too_old", _LETTUCE, "indoor_default.flowering", planted=900, history=flowering)
    _plant(db, "biennial", _CARROT, "indoor_default.vegetative", history=[{"name": "vegetative", "entered": 10}])
    _plant(db, "legacy_vegetative", _SPINACH, "gp.vegetative", history=[{"name": "vegetative", "entered": 10}])
    _plant(db, "in_place", _SPINACH, "annual_harvest.ripening", history=[{"name": "ripening", "entered": 10}])
    closed = [{"name": "seedling", "entered": 20, "exited": 10, "cycle": 3}]
    _plant(db, "no_open_entry", _LETTUCE, "indoor_default.vegetative", history=closed)
    ended = [{"name": "vegetative", "entered": 10, "exited": 1}]
    _plant(db, "ended", _LETTUCE, "indoor_default.vegetative", history=ended, ended=True)
    _plant(db, "ended_unnamed", _LETTUCE, "indoor_default.flowering", planted=30, history=ended, ended=True)
    bolted = [{"name": "bolting", "entered": 8, "cycle": 2}]
    _plant(db, "bolted", _SPINACH, "gp.bolting", history=bolted)
    _plant(db, "bolted_ended", _SPINACH, "gp.bolting", history=[{**bolted[0], "exited": 1}], ended=True)
    _plant(db, "bolted_no_entry", _SPINACH, "gp.bolting", history=[{**bolted[0], "exited": 1}])
    _plant(db, "lettuce_on_spinach_bolting", _LETTUCE, "gp.bolting", history=bolted)


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    name = run_database_name("v0116_premature_bolting")
    system, database = create_database(name)
    bind_database(monkeypatch, database)
    _catalogue(database)
    _plants(database)
    yield database
    system.delete_database(name)


def _dump(db: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """Every collection the migration may write, keyed by document key."""
    names = (
        "species", "phase_definitions", "phase_sequences", "phase_sequence_entries", "has_phase_sequence",
        "lifecycle_configs", "growth_phases", "phase_transition_rules", "governed_by", "next_phase",
        "plant_instances", "phase_histories", "phase_history_edge", "planting_runs",
    )  # fmt: skip
    return {name: {doc["_key"]: doc for doc in db.collection(name).all()} for name in names}


def _entry_name(db: Any, key: str) -> tuple[str, str]:
    """``(sequence name, phase name)`` of a sequence entry."""
    entry = db.collection("phase_sequence_entries").get(key)
    sequence = db.collection("phase_sequences").get(entry["phase_sequence_key"])
    return sequence["name"], db.collection("phase_definitions").get(entry["phase_definition_key"])["name"]


def _history(db: Any, plant: str) -> list[dict[str, Any]]:
    rows = db.aql.execute(
        "FOR h IN 1..1 OUTBOUND CONCAT('plant_instances/', @p) phase_history_edge SORT h.entered_at RETURN h",
        bind_vars={"p": plant},
    )
    return list(rows)


def _bindings(db: Any) -> dict[str, list[str]]:
    bound: dict[str, list[str]] = {}
    for edge in db.collection("has_phase_sequence").all():
        sequence = db.collection("phase_sequences").get(edge["_to"].split("/")[1])["name"]
        bound.setdefault(edge["_from"].split("/")[1], []).append(sequence)
    return bound


def _current(db: Any, plant: str) -> dict[str, Any]:
    doc: dict[str, Any] = db.collection("plant_instances").get(plant)
    return doc


def test_every_species_ends_with_one_binding_and_its_declaration(db: Any) -> None:
    migration.up(db)
    expected = {key: [PrematureBoltingMigration.SPECIES[name.lower()][0]] for key, name in _NAMES.items()}
    assert _bindings(db) == expected
    declared = {s["_key"]: s.get("premature_bolting_from_phases") for s in db.collection("species").all()}
    assert declared == {key: list(PrematureBoltingMigration.SPECIES[name.lower()][1]) for key, name in _NAMES.items()}
    assert db.collection("lifecycle_configs").get("lc_spinach")["phase_sequence_key"] == "annual_harvest"
    assert not {d["scientific_name"] for d in report_binding_divergence()} & set(_NAMES.values())


def test_the_three_sequences_get_one_off_path_entry_and_lose_none(db: Any) -> None:
    before = _dump(db)["phase_sequence_entries"]
    migration.up(db)
    after = _dump(db)["phase_sequence_entries"]
    assert {key: after[key] for key in before} == before
    off_path = [PhaseSequenceEntry(**doc) for doc in after.values() if doc.get("is_off_path")]
    assert {_entry_name(db, e.key or "") for e in off_path} == {
        (name, "bolting") for name in ("annual_harvest", "biennial_vernalization", "biennial_first_year_harvest")
    }
    assert all(e.is_terminal and not e.allows_harvest for e in off_path)


@pytest.mark.parametrize(
    ("plant", "sequence", "phase"),
    [
        ("same_name", "annual_harvest", "vegetative"),
        # 60 days: 7 + 14 + 30 = 51 lie before ripening, which lasts 30.
        ("by_days", "annual_harvest", "ripening"),
        ("biennial", "biennial_first_year_harvest", "vegetative"),
        # The binding of spinach was right already; the plant stood in the old key-space.
        ("legacy_vegetative", "annual_harvest", "vegetative"),
        ("no_open_entry", "annual_harvest", "vegetative"),
    ],
)
def test_a_live_plant_moves_and_keeps_its_past(db: Any, plant: str, sequence: str, phase: str) -> None:
    before = {h["_key"]: h for h in _history(db, plant)}
    migration.up(db)
    current = _current(db, plant)
    assert _entry_name(db, current["current_phase_key"]) == (sequence, phase)

    after = {h["_key"]: h for h in _history(db, plant)}
    (new,) = [PhaseHistory(**h) for key, h in after.items() if key not in before]
    assert (new.phase_key, new.phase_name) == (current["current_phase_key"], phase)
    assert (new.exited_at, new.is_premature, new.transition_reason) == (None, False, "migration:v0116")
    assert new.cycle_number == max(h["cycle_number"] for h in before.values())
    assert current["current_phase_started_at"] == after[new.key or ""]["entered_at"]
    for key, old in before.items():
        if old["exited_at"] is not None:
            assert after[key] == old
            continue
        changed = {name for name in after[key] if after[key][name] != old.get(name)} - {"_rev"}
        assert changed == _CLOSING
        assert after[key]["exited_at"] == after[new.key or ""]["entered_at"]
        # The basis every transition uses: how long the plant has been in its phase.
        assert (after[key]["actual_duration_days"], after[key]["transition_reason"]) == (5, "migration:v0116")


def test_an_ended_plant_only_gets_its_phase_rewritten(db: Any) -> None:
    before = _dump(db)
    migration.up(db)
    after = _dump(db)
    for plant, phase in (("ended", "vegetative"), ("bolted_ended", "bolting")):
        assert _entry_name(db, _current(db, plant)["current_phase_key"]) == ("annual_harvest", phase)
        old, new = before["plant_instances"][plant], after["plant_instances"][plant]
        assert {name for name in new if new[name] != old[name]} - {"_rev"} == {"current_phase_key"}
        assert _history(db, plant) == [before["phase_histories"][f"{plant}-h0"]]


def test_a_plant_the_rule_cannot_place_stays_and_is_counted(db: Any) -> None:
    left = ["ended_unnamed", "lettuce_on_spinach_bolting", "too_old"]
    before = _dump(db)
    report = migration.up(db)
    after = _dump(db)
    assert report.details["left"] == {"count": 3, "ended": 1, "listed": left}
    for plant in left:
        assert after["plant_instances"][plant] == before["plant_instances"][plant]
        assert after["phase_histories"][f"{plant}-h0"] == before["phase_histories"][f"{plant}-h0"]
    findings = find_unreachable_phases(
        plants=list(after["plant_instances"].values()),
        entries=list(after["phase_sequence_entries"].values()),
        sequences=list(after["phase_sequences"].values()),
        growth_phases=list(after["growth_phases"].values()),
        species_sequence_edges=list(after["has_phase_sequence"].values()),
        species_collection="species",
        sequence_collection="phase_sequences",
    )
    assert sorted(f.plant_key for f in findings) == left


def test_a_plant_on_its_sequence_is_not_touched(db: Any) -> None:
    before = _dump(db)
    migration.up(db)
    after = _dump(db)
    assert after["plant_instances"]["in_place"] == before["plant_instances"]["in_place"]
    assert after["phase_histories"]["in_place-h0"] == before["phase_histories"]["in_place-h0"]


@pytest.mark.parametrize("plant", ["bolted", "bolted_no_entry"])
def test_spinach_on_the_legacy_bolting_stands_on_the_new_one_marked_premature(db: Any, plant: str) -> None:
    old = _history(db, plant)[0]
    migration.up(db)
    assert _entry_name(db, _current(db, plant)["current_phase_key"]) == ("annual_harvest", "bolting")
    first, new = _history(db, plant)
    assert (new["phase_name"], new["is_premature"], new["cycle_number"], new["exited_at"]) == ("bolting", True, 2, None)
    assert (first["phase_key"], first["is_premature"], first["entered_at"]) == ("gp.bolting", False, old["entered_at"])
    assert first["exited_at"] is not None


def test_the_open_legacy_bolting_entry_is_closed_like_every_transition_closes_it(db: Any) -> None:
    old = _history(db, "bolted")[0]
    migration.up(db)
    first, new = _history(db, "bolted")
    assert {name for name in first if first[name] != old.get(name)} - {"_rev"} == _CLOSING
    assert (first["exited_at"], first["transition_reason"]) == (new["entered_at"], "migration:v0116")
    # The basis every transition uses: how long the plant has been in its phase (the fixture starts it five days ago).
    assert first["actual_duration_days"] == 5


def test_the_legacy_rule_is_gone_and_the_legacy_phase_is_not(db: Any) -> None:
    phases = _dump(db)["growth_phases"]
    assert migration.up(db).details["legacy_rules_removed"] == 1
    after = _dump(db)
    assert after["growth_phases"] == phases
    assert (after["phase_transition_rules"], after["governed_by"], after["next_phase"]) == ({}, {}, {})


def test_a_second_run_changes_nothing(db: Any) -> None:
    assert migration.up(db).changed > 0
    first = _dump(db)
    report = migration.up(db)
    assert report.changed == 0
    assert _dump(db) == first


def test_the_dry_run_plans_the_same_and_writes_nothing(db: Any) -> None:
    before = _dump(db)
    dry = migration.up(db, dry_run=True)
    assert dry.changed == 0
    assert _dump(db) == before
    assert migration.up(db).details == dry.details


def test_a_binding_set_by_hand_is_rebound_and_reported(db: Any) -> None:
    """Operator decision of 2026-12-27: all thirteen are rebound; the report names what a person had chosen."""
    db.aql.execute(
        "FOR e IN has_phase_sequence FILTER e._from == 'species/sp_lettuce' "
        "UPDATE e WITH {bound_by: 'manual'} IN has_phase_sequence"
    )
    before = _current(db, "same_name")
    report = migration.up(db)
    assert _bindings(db)[_LETTUCE] == ["annual_harvest"]
    previous = [change["previous"] for change in report.details["rebound"] if change["species_key"] == _LETTUCE]
    assert [[(edge["name"], edge["bound_by"]) for edge in edges] for edges in previous] == [
        [("indoor_default", "manual")]
    ]
    assert _current(db, "same_name") != before


def test_a_tenants_own_species_is_bound_but_not_declared(db: Any) -> None:
    # ``scientific_name`` is unique across catalogue and tenants, so the tenant's row takes the catalogue's place.
    db.collection("species").update({"_key": "sp_fennel", "tenant_key": "t_a"})
    migration.up(db)
    assert _bindings(db)["sp_fennel"] == ["annual_harvest"]
    assert "premature_bolting_from_phases" not in db.collection("species").get("sp_fennel")


def _run(db: Any, key: str, species: str, phase: str, *, status: str = "active", history: str | None = None) -> None:
    """A planting run on ``phase``; ``history`` names the phase of its open entry (keyed by the run)."""
    run = {"_key": key, "tenant_key": "t_a", "name": key, "run_type": "monoculture", "status": status}
    _insert(
        db,
        "planting_runs",
        [
            {
                **run,
                "current_phase_key": phase,
                "current_phase_started_at": _days_ago(5),
                "started_at": _days_ago(30),
            }
        ],
    )
    entry = {"_key": f"{key}-e", "tenant_key": "t_a", "run_key": key, "species_key": species, "quantity": 1}
    _insert(db, "planting_run_entries", [entry])
    if history:
        opened = {"plant_instance_key": key, "phase_key": phase, "phase_name": history, "entered_at": _days_ago(5)}
        _insert(db, "phase_histories", [{"_key": f"{key}-h0", "exited_at": None, "cycle_number": 1, **opened}])
        edge = {"_from": f"plant_instances/{key}", "_to": f"phase_histories/{key}-h0"}
        _insert(db, "phase_history_edge", [edge])


def test_a_planting_run_moves_with_its_open_history(db: Any) -> None:
    _run(db, "r_live", _LETTUCE, "indoor_default.vegetative", history="vegetative")
    _run(db, "r_adopted", _LETTUCE, "indoor_default.vegetative")
    _run(db, "r_done", _LETTUCE, "indoor_default.vegetative", status="completed", history="vegetative")
    _run(db, "r_in_place", _SPINACH, "annual_harvest.ripening", history="ripening")
    _run(db, "r_bolting", _SPINACH, "gp.bolting", history="bolting")
    before = _dump(db)
    details = migration.up(db).details
    after = _dump(db)

    runs = after["planting_runs"]
    for run in ("r_live", "r_adopted", "r_done"):
        assert _entry_name(db, runs[run]["current_phase_key"]) == ("annual_harvest", "vegetative")
    old, new = _history(db, "r_live")
    assert old["exited_at"] == new["entered_at"] == runs["r_live"]["current_phase_started_at"]
    assert (new["phase_key"], new["exited_at"]) == (runs["r_live"]["current_phase_key"], None)
    assert _history(db, "r_adopted") == []
    assert _history(db, "r_done") == [before["phase_histories"]["r_done-h0"]]
    for run in ("r_in_place", "r_bolting"):
        assert runs[run] == before["planting_runs"][run]
    assert (details["runs_moved"], details["ended_runs_rewritten"]) == (2, 1)
    assert details["runs_left"] == {"count": 1, "listed": ["r_bolting"]}
    assert migration.up(db).changed == 0


def test_elapsed_days_never_place_a_plant_on_the_off_path_entry(db: Any) -> None:
    # The linear path ends after 95 days; the off-path entry behind it would be the next one by order.
    flowering = [{"name": "flowering", "entered": 10}]
    _plant(db, "day_100", _LETTUCE, "indoor_default.flowering", planted=100, history=flowering)
    before = _current(db, "day_100")
    report = migration.up(db)
    assert _current(db, "day_100") == before
    assert "day_100" in report.details["left"]["listed"]


@pytest.mark.parametrize("change", ["ended", "moved"])
def test_a_plant_that_changed_between_plan_and_move_is_not_written(
    db: Any, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    bind = PrematureBoltingMigration._bind
    written: dict[str, Any] = {}

    def _bind_after_the_user(self: Any, *args: Any, **kwargs: Any) -> Any:
        if change == "ended":
            db.collection("plant_instances").update({"_key": "same_name", "removed_on": date.today().isoformat()})
            closed = {"exited_at": _days_ago(0), "transition_reason": "terminated"}
            db.collection("phase_histories").update({"_key": "same_name-h1", **closed})
        else:
            changed = {"_key": "same_name", "current_phase_key": "indoor_default.flowering"}
            db.collection("plant_instances").update(changed)
        written.update(plant=_current(db, "same_name"), history=_history(db, "same_name"))
        return bind(self, *args, **kwargs)

    monkeypatch.setattr(PrematureBoltingMigration, "_bind", _bind_after_the_user)
    report = migration.up(db)
    assert report.details["plants_changed_since_scan"] == 1
    assert _current(db, "same_name") == written["plant"]
    assert _history(db, "same_name") == written["history"]


def test_a_run_that_changed_between_plan_and_move_is_counted_and_not_written(
    db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(db, "r_live", _LETTUCE, "indoor_default.vegetative", history="vegetative")
    bind = PrematureBoltingMigration._bind
    written: dict[str, Any] = {}

    def _bind_after_the_user(self: Any, *args: Any, **kwargs: Any) -> Any:
        db.collection("planting_runs").update({"_key": "r_live", "current_phase_key": "indoor_default.flowering"})
        written.update(run=db.collection("planting_runs").get("r_live"), history=_history(db, "r_live"))
        return bind(self, *args, **kwargs)

    monkeypatch.setattr(PrematureBoltingMigration, "_bind", _bind_after_the_user)
    details = migration.up(db).details
    assert (details["runs_changed_since_scan"], details["runs_moved"]) == (1, 0)
    assert db.collection("planting_runs").get("r_live") == written["run"]
    assert _history(db, "r_live") == written["history"]


def test_a_rebound_species_is_logged_before_its_binding_is_written(db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """After an abort the repeated run finds the new binding and cannot name the previous one any more."""
    before = _bindings(db)

    def _abort(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("abort")

    monkeypatch.setattr(ArangoPhaseSequenceRepository, "set_species_sequence", _abort)
    with capture_logs() as logs, pytest.raises(RuntimeError, match="abort"):
        migration.up(db)
    (row,) = [entry for entry in logs if entry["event"] == "premature_bolting_species_rebound"]
    assert _bindings(db) == before
    assert sorted(edge["name"] for edge in row["previous"]) == sorted(before[row["species_key"]])
    assert row["sequence"] in {name for name, _ in PrematureBoltingMigration.SPECIES.values()}


def test_an_entry_opened_between_plan_and_move_is_the_one_that_is_closed(
    db: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bind = PrematureBoltingMigration._bind

    def _bind_after_the_user(self: Any, *args: Any, **kwargs: Any) -> Any:
        db.collection("phase_histories").update({"_key": "same_name-h1", "exited_at": _days_ago(1)})
        doc = {**db.collection("phase_histories").get("same_name-h1"), "_key": "late", "exited_at": None}
        doc["entered_at"] = _days_ago(1)
        _insert(db, "phase_histories", [{k: v for k, v in doc.items() if k not in ("_id", "_rev")}])
        edge = {"_from": "plant_instances/same_name", "_to": "phase_histories/late"}
        _insert(db, "phase_history_edge", [edge])
        return bind(self, *args, **kwargs)

    monkeypatch.setattr(PrematureBoltingMigration, "_bind", _bind_after_the_user)
    migration.up(db)
    history = {h["_key"]: h for h in _history(db, "same_name")}
    assert history["same_name-h1"]["exited_at"] == _days_ago(1)
    assert len([h for h in history.values() if h["exited_at"] is None]) == 1


def test_the_report_names_each_rebound_species_with_its_previous_binding(db: Any) -> None:
    db.aql.execute(
        "FOR e IN has_phase_sequence FILTER e._from == 'species/sp_lettuce' "
        "UPDATE e WITH {bound_by: 'resolver'} IN has_phase_sequence"
    )
    rebound = {row["species_key"]: row for row in migration.up(db).details["rebound"]}
    assert set(rebound) == set(_NAMES)
    assert rebound[_LETTUCE] == {
        "species_key": _LETTUCE,
        "species": "lactuca sativa",
        "previous": [{"key": "indoor_default", "name": "indoor_default", "bound_by": "resolver"}],
        "sequence": "annual_harvest",
    }
    assert [row["name"] for row in rebound[_SPINACH]["previous"]] == ["annual_harvest", "indoor_default"]


def test_a_stale_lifecycle_field_is_repaired_although_the_binding_is_right(db: Any) -> None:
    migration.up(db)
    db.collection("lifecycle_configs").update({"_key": "lc_spinach", "phase_sequence_key": "indoor_default"})
    report = migration.up(db)
    assert (report.details["species_rebound"], report.details["lifecycle_configs_aligned"]) == (0, 1)
    assert db.collection("lifecycle_configs").get("lc_spinach")["phase_sequence_key"] == "annual_harvest"


def test_without_an_off_path_entry_a_bolted_plant_stays_where_it_is(db: Any) -> None:
    # An installation that gave the sequence a bolting step of its own: it is present, but on the linear path.
    _insert(db, "phase_definitions", [{"_key": "d_bolting", "name": "bolting", "typical_duration_days": 14}])
    own = {"phase_sequence_key": "annual_harvest", "phase_definition_key": "d_bolting", "sequence_order": 9}
    _insert(db, "phase_sequence_entries", [{"_key": "own_bolting", **own}])
    before = _current(db, "bolted")
    report = migration.up(db)
    assert _current(db, "bolted") == before
    assert "bolted" in report.details["left"]["listed"]


def test_a_plant_without_a_phase_is_counted_and_not_touched(db: Any) -> None:
    _plant(db, "no_phase", _LETTUCE, "")
    before = _current(db, "no_phase")
    assert migration.up(db).details["plants_without_phase"] == 1
    assert _current(db, "no_phase") == before


def test_an_empty_installation_gets_nothing(db: Any) -> None:
    db.collection("species").truncate()
    before = _dump(db)
    assert migration.up(db).changed == 0
    assert _dump(db) == before


def test_the_seed_run_of_the_same_boot_keeps_what_the_migration_wrote(db: Any) -> None:
    """The upgrade as it happens: migrations first, then every seed job. The seeds fill in texts and undo nothing."""
    migration.up(db)
    migrated = _dump(db)
    run_seeds(db)

    seeded = _dump(db)
    assert set(migrated["phase_sequence_entries"]) <= set(seeded["phase_sequence_entries"])
    bindings = _bindings(db)
    assert {k: bindings[k] for k in _NAMES} == {
        k: [PrematureBoltingMigration.SPECIES[n.lower()][0]] for k, n in _NAMES.items()
    }
    declared = {k: seeded["species"][k]["premature_bolting_from_phases"] for k in _NAMES}
    assert declared == {k: migrated["species"][k]["premature_bolting_from_phases"] for k in _NAMES}
    assert not {d["scientific_name"] for d in report_binding_divergence()} & set(_NAMES.values())
    assert not [r for r in seeded["phase_transition_rules"].values() if r["to_phase_key"] == "gp.bolting"]
    names = [d["name"] for d in seeded["phase_definitions"].values()]
    assert len(names) == len(set(names))
    assert seeded["plant_instances"] == migrated["plant_instances"]
    assert migration.up(db).changed == 0


def test_a_tenant_with_a_closed_entry_on_the_legacy_phase_still_exports(db: Any, tmp_path: Path) -> None:
    """The archive refuses a dangling key (#3387), so it is the read-back that the legacy phase was not removed."""
    lead = f"t_a-{LEAD}"
    _insert(db, "users", [{"_key": lead, "email": "lead@example.com", "display_name": "Lead", "account_type": "human"}])
    tenant = {"_key": "t_a", "name": "Garden", "slug": "garden", "tenant_type": "organization", "status": "active"}
    settings = {"record_keeping": "legacy", "organization_kind": "unknown_legacy"}
    _insert(db, "tenants", [{**tenant, "owner_user_key": lead, "max_members": 10, "settings": settings}])
    member = {"user_key": lead, "tenant_key": "t_a", "role": "lead", "admin_scopes": ["management"], "is_active": True}
    _insert(db, "memberships", [member])
    migration.up(db)

    archive = _parts(_export(_service(db, tmp_path), db, "t_a"))
    histories = next(rows for name, rows in archive.items() if name.endswith("phase_histories.jsonl"))
    bolted = [h for h in histories if h["plant_instance_key"] == "bolted"]
    assert {h["phase_key"] for h in bolted} == {"gp.bolting", _current(db, "bolted")["current_phase_key"]}
