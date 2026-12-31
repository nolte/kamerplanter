"""F-55 acceptance-7 on a real ArangoDB: a renamed shipped row keeps its name and does not come back."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.common.enums import CycleType
from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD
from app.domain.models.species import Species
from app.domain.services.phase_sequence_binder import PhaseSequenceBinder
from app.migrations.framework import tracking
from app.migrations.seeds.registry import run_seeds
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two full seed runs over the stored catalogue"),
]

#: Every seeded catalogue whose rows have a name; the growth phase can be renamed through its own route.
RENAMED = {name: key.name_field or "name" for name, key in NATURAL_KEYS.items() if key.named_by}
#: The sequence the resolver names for a species without further details; the code looks it up by this name.
DEFAULT_SEQUENCE = "evergreen_foliage_perennial"


@pytest.fixture(scope="module")
def database() -> Iterator[Any]:
    name = run_database_name("catalogue_seed_renames")
    system, db = create_database(name)
    patch = pytest.MonkeyPatch()
    try:
        bind_database(patch, db)
        run_seeds(db)
        assert (tracking.seed_run_marker(db) or {}).get("failed_jobs") == []
        yield db
    finally:
        patch.undo()
        system.delete_database(name)


def _rows(db: Any, collection: str) -> dict[str, dict[str, Any]]:
    return {doc["_key"]: doc for doc in db.collection(collection).all()}


def test_the_shipped_catalogues_hold_no_duplicates_and_every_row_has_its_identity(database: Any) -> None:
    for collection in NATURAL_KEYS:
        rows = _rows(database, collection)
        assert rows, collection
        assert not [row for row in rows.values() if not row.get(IDENTITY_FIELD)], collection
        assert col.has_unique_index(database.collection(collection), [IDENTITY_FIELD], sparse=True), collection


def test_a_renamed_shipped_row_keeps_its_name_and_does_not_come_back(database: Any) -> None:
    renamed: dict[str, str] = {}
    before = {collection: _rows(database, collection) for collection in NATURAL_KEYS}
    for collection, field in RENAMED.items():
        shipped = {key: row for key, row in before[collection].items() if row.get(SHIPPED_FIELD)}
        assert shipped, collection
        key = next(
            k for k, row in shipped.items() if collection != col.PHASE_SEQUENCES or row["name"] == DEFAULT_SEQUENCE
        )
        _rename(database, collection, key, field)
        renamed[collection] = key

    run_seeds(database)

    assert (tracking.seed_run_marker(database) or {}).get("failed_jobs") == []
    for collection in NATURAL_KEYS:
        after = _rows(database, collection)
        assert after.keys() == before[collection].keys(), collection
        if collection in renamed:
            row = after[renamed[collection]]
            assert row[RENAMED[collection]] == "Umbenannt", collection
            assert row[IDENTITY_FIELD] != before[collection][renamed[collection]][IDENTITY_FIELD], collection

    # What the code looks up by name still finds the row: a new species is bound to the renamed default sequence.
    species = ArangoSpeciesRepository(database).create(Species(scientific_name="Testus novus"))
    sequences = ArangoPhaseSequenceRepository(database)
    bound = PhaseSequenceBinder(sequences, ArangoLifecycleRepository(database)).bind_default(species)
    assert bound == DEFAULT_SEQUENCE
    sequence = sequences.get_sequence_by_species(species.key or "")
    assert sequence is not None
    assert (sequence.key, sequence.name) == (renamed[col.PHASE_SEQUENCES], "Umbenannt")
    assert sequence.cycle_type in set(CycleType)


def _rename(db: Any, collection: str, key: str, field: str) -> None:
    from app.data_access.arango.catalogue_identity import write_catalogue_row

    write_catalogue_row(
        db,
        collection,
        {field: "Umbenannt"},
        lambda row: db.collection(collection).update({"_key": key, **row}),
        key=key,
    )
