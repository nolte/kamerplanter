"""#3402 on a real ArangoDB: the seed run writes the species' phase deviations, and what reads them shows them.

One full seed run is the fresh installation. An existing one (bindings since v0116, no overrides) is made from it by
taking the overrides away again; the next start runs the same seeds.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.data_access.arango import collections as col
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.plant_state_repository import ArangoPlantStateRepository
from app.domain.calculators.plant_state_calculator import PlantVisualState
from app.domain.calculators.plant_state_inputs import visual_state_of
from app.domain.models.phase_sequence import PhaseEntryOverride
from app.migrations.seed_phase_entry_overrides import _load_overrides, run_seed_phase_entry_overrides
from app.migrations.seeds.registry import run_seeds
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the overrides are written and joined in AQL on a real server"),
]

TENANT = "ten_a"
NOW = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def _database(request: pytest.FixtureRequest) -> Iterator[Any]:
    name = run_database_name("phase_entry_overrides")
    system, database = create_database(name)
    patch = pytest.MonkeyPatch()
    try:
        bind_database(patch, database)
        run_seeds(database)
        yield database
    finally:
        patch.undo()
        system.delete_database(name)


@pytest.fixture
def db(_database: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    bind_database(monkeypatch, _database)
    _database.collection(col.PLANT_INSTANCES).truncate()
    run_seed_phase_entry_overrides()
    return _database


def _species_key(db: Any, name: str) -> str:
    query = "FOR s IN species FILTER s.scientific_name == @n RETURN s._key"
    return next(iter(db.aql.execute(query, bind_vars={"n": name})))


def _edges(db: Any) -> dict[str, dict[str, Any]]:
    rows = db.aql.execute(
        "FOR e IN has_phase_sequence LET s = DOCUMENT(e._from) "
        "RETURN {n: s.scientific_name, o: e.entry_overrides, by: e.bound_by, to: e._to}"
    )
    return {row["n"]: row for row in rows}


def _forget_overrides(db: Any) -> None:
    db.aql.execute(
        "FOR e IN has_phase_sequence FILTER e.entry_overrides != null "
        "UPDATE e WITH {entry_overrides: null} IN has_phase_sequence OPTIONS {keepNull: false}"
    )


def _stand(db: Any, name: str, phase: str, days: int, *, tenant: str = TENANT) -> str:
    """A plant of the species that has stood in ``phase`` for ``days``; returns its entry key."""
    species = _species_key(db, name)
    repo = ArangoPhaseSequenceRepository(db)
    sequence = repo.get_sequence_by_species(species)
    assert sequence is not None
    definition = repo.get_definition_by_name(phase)
    assert definition is not None
    entries = repo.get_entries_for_sequence(sequence.key or "")
    entry = next(e for e in entries if e.phase_definition_key == definition.key)
    db.collection(col.PLANT_INSTANCES).insert(
        {
            "_key": "p1",
            "tenant_key": tenant,
            "instance_id": "P1",
            "species_key": species,
            "location_key": "bed",
            "planted_on": "2026-01-01",
            "removed_on": None,
            "current_phase_key": entry.key,
            "current_phase_started_at": (NOW - timedelta(days=days)).isoformat(),
        }
    )
    return entry.key or ""


def _state(db: Any) -> PlantVisualState:
    rows = ArangoPlantStateRepository(db).list_bed_plants("bed", tenant_key=TENANT, now=NOW, offset=0, limit=5)
    return visual_state_of(rows[0], frost_risk=False, now=NOW)


def test_a_fresh_installation_carries_exactly_the_stated_overrides(db: Any) -> None:
    stored = {name: row["o"] for name, row in _edges(db).items() if row["o"]}
    assert stored == {
        name: {phase: override.model_dump(exclude_none=True) for phase, override in overrides.items()}
        for name, (_, overrides) in _load_overrides().items()
    }


def test_an_existing_installation_gets_them_on_the_next_start(db: Any) -> None:
    before = _edges(db)
    _forget_overrides(db)
    entry = _stand(db, "Raphanus sativus", "vegetative", 20)
    assert not any(row["o"] for row in _edges(db).values())
    old = _state(db).phase_progress
    assert old is not None and old.typical_d == 30

    assert run_seed_phase_entry_overrides() == {"updated": 11, "unchanged": 0, "skipped": 0, "cleared": 0}

    assert _edges(db) == before
    # The plant did not move; its progress and next phase date follow the new duration.
    assert db.collection(col.PLANT_INSTANCES).get("p1")["current_phase_key"] == entry
    new = _state(db).phase_progress
    assert new is not None
    assert (new.typical_d, new.fraction) == (15, 1.0)
    assert run_seed_phase_entry_overrides() == {"updated": 0, "unchanged": 11, "skipped": 0, "cleared": 0}


def test_an_administrators_binding_is_not_touched(db: Any) -> None:
    repo = ArangoPhaseSequenceRepository(db)
    radish, rocket = _species_key(db, "Raphanus sativus"), _species_key(db, "Eruca vesicaria")
    stated = _edges(db)
    vegetables = stated["Raphanus sativus"]["to"].split("/")[1]
    other = next(iter(db.aql.execute("FOR s IN phase_sequences FILTER s.name == 'indoor_default' RETURN s._key")))
    try:
        repo.set_species_sequence(radish, other)  # what the API writes
        db.aql.execute(
            "FOR e IN has_phase_sequence FILTER e._from == @s "
            "UPDATE e WITH {bound_by: 'manual', entry_overrides: null} IN has_phase_sequence OPTIONS {keepNull: false}",
            bind_vars={"s": f"species/{rocket}"},
        )
        counts = run_seed_phase_entry_overrides()
        after = _edges(db)
        assert counts == {"updated": 0, "unchanged": 10, "skipped": 1, "cleared": 0}
        assert not after["Raphanus sativus"]["o"]  # bound elsewhere: the old overrides are gone, none are written
        assert not after["Eruca vesicaria"]["o"]
    finally:
        for key in (radish, rocket):
            repo.set_species_sequence(key, vegetables, bound_by="seed")


def test_binding_to_the_same_sequence_again_keeps_the_overrides(db: Any) -> None:
    repo = ArangoPhaseSequenceRepository(db)
    radish = _species_key(db, "Raphanus sativus")
    before = _edges(db)["Raphanus sativus"]
    repo.set_species_sequence(radish, before["to"].split("/")[1])
    assert _edges(db)["Raphanus sativus"]["o"] == before["o"]


def test_a_species_no_longer_listed_gets_the_shared_values_again(db: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = ArangoPhaseSequenceRepository(db)
    stated = _load_overrides()
    dropped = ("Raphanus sativus", "Eruca vesicaria", "Daucus carota")
    radish, rocket, carrot = (_species_key(db, name) for name in dropped)
    before = _edges(db)
    monkeypatch.setattr(
        "app.migrations.seed_phase_entry_overrides._load_overrides",
        lambda: {name: value for name, value in stated.items() if name not in dropped},
    )
    try:
        # Rocket is bound by hand, carrot belongs to a tenant: neither is the seed's to clear.
        db.aql.execute(
            "FOR e IN has_phase_sequence FILTER e._from == @s UPDATE e WITH {bound_by: 'manual'} IN has_phase_sequence",
            bind_vars={"s": f"species/{rocket}"},
        )
        db.collection(col.SPECIES).update({"_key": carrot, "tenant_key": TENANT})
        assert run_seed_phase_entry_overrides() == {"updated": 0, "unchanged": 8, "skipped": 0, "cleared": 1}
        after = _edges(db)
        assert after["Raphanus sativus"]["o"] is None
        assert after["Raphanus sativus"]["to"] == before["Raphanus sativus"]["to"]
        assert {n: r for n, r in after.items() if n not in dropped} == {
            n: r for n, r in before.items() if n not in dropped
        }
        assert after["Eruca vesicaria"]["o"] == before["Eruca vesicaria"]["o"]
        assert after["Daucus carota"]["o"] == before["Daucus carota"]["o"]
        assert run_seed_phase_entry_overrides() == {"updated": 0, "unchanged": 8, "skipped": 0, "cleared": 0}
        _stand(db, "Raphanus sativus", "vegetative", 5)
        progress = _state(db).phase_progress
        assert progress is not None and progress.typical_d == 30
    finally:
        db.collection(col.SPECIES).update({"_key": carrot, "tenant_key": ""})
        repo.set_species_sequence(rocket, before["Eruca vesicaria"]["to"].split("/")[1], bound_by="seed")
    assert repo.get_sequence_by_species(radish) is not None


def test_an_override_no_longer_stated_is_taken_back(db: Any) -> None:
    repo = ArangoPhaseSequenceRepository(db)
    radish = _species_key(db, "Raphanus sativus")
    sequence = _edges(db)["Raphanus sativus"]["to"].split("/")[1]
    assert repo.set_entry_overrides(radish, sequence, {"ripening": PhaseEntryOverride(duration_days=9)})
    assert _edges(db)["Raphanus sativus"]["o"] == {"ripening": {"duration_days": 9}}


@pytest.mark.parametrize(
    ("name", "phase", "days", "typical", "ready"),
    [
        ("Raphanus sativus", "vegetative", 14, 15, False),
        ("Raphanus sativus", "ripening", 0, 7, True),
        ("Eruca vesicaria", "vegetative", 13, 14, False),
        ("Eruca vesicaria", "ripening", 0, 30, True),
        ("Allium cepa", "vegetative", 77, 96, False),
        ("Allium cepa", "vegetative", 78, 96, True),
        ("Allium cepa", "dormancy", 0, 90, False),
        ("Apium graveolens var. rapaceum", "seedling", 15, 56, False),
        ("Apium graveolens var. rapaceum", "vegetative", 112, 125, False),
        ("Apium graveolens var. rapaceum", "vegetative", 113, 125, True),
        ("Brassica oleracea var. gongylodes", "vegetative", 13, 49, False),
        ("Brassica oleracea var. gongylodes", "vegetative", 14, 49, True),
        ("Daucus carota", "vegetative", 34, 90, False),
        ("Daucus carota", "vegetative", 35, 90, True),
        ("Lactuca sativa", "ripening", 0, 30, True),  # no harvest_from_day: from the first day, as before
        ("Lactuca sativa", "vegetative", 5, 30, False),
        ("Pastinaca sativa", "vegetative", 40, 45, False),  # the onion's sequence, without the onion's override
    ],
)
def test_the_plan_shows_the_species_own_values(
    db: Any, name: str, phase: str, days: int, typical: int, ready: bool
) -> None:
    _stand(db, name, phase, days)
    state = _state(db)
    assert state.phase_progress is not None
    assert state.phase_progress.typical_d == typical
    assert state.harvest_ready is ready
    assert ("harvest" in [a.reason for a in state.attention]) is ready
