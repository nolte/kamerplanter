"""#3468 - recording a propagation links the plants, measured on a real ArangoDB through the lineage readers.

What the unit double cannot show: the statements parse, the exclusive lock lets two contradicting events recorded at
the same time end in one lineage and one refusal, and a refused event leaves neither a document nor an edge.

Run with: pytest tests/integration/test_propagation_event_lineage.py -v   (requires a test ArangoDB)
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from arango import ArangoClient

from app.common.exceptions import LineageCycleError, NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.repositories.propagation_repository import PropagationRepository
from app.domain.models.propagation import PropagationEvent
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the event transaction and the lineage traversals run on a real server"),
]

_DB_NAME = run_database_name("propagation_event_lineage")
_TENANTS = {"mother": "t", "father": "t", "a": "t", "b": "t", "foreign": "other"}


@pytest.fixture
def db() -> Iterator:  # type: ignore[type-arg]
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(database)
    for key, tenant in _TENANTS.items():
        database.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": key,
                "tenant_key": tenant,
                "instance_id": f"P-{key}",
                "species_key": "tomato",
                "planted_on": "2026-01-01",
            }
        )
    yield database
    system.delete_database(_DB_NAME)


def _event(parents: list[str], children: list[str], method: str = "cutting") -> PropagationEvent:
    return PropagationEvent(
        tenant_key="t",
        method=method,  # type: ignore[arg-type]
        parent_plant_keys=parents,
        child_plant_keys=children,
    )


def _keys(plants: list) -> set[str]:  # type: ignore[type-arg]
    return {plant.key for plant in plants}


def test_a_recorded_cutting_shows_in_both_directions_and_only_once(db) -> None:  # type: ignore[no-untyped-def]
    repo = PropagationRepository(db)

    created = repo.create_event(_event(["mother"], ["a", "b"]))
    repo.create_event(_event(["mother"], ["a"]))

    assert _keys(repo.list_ancestors("a", "t", 10)) == {"mother"}
    assert _keys(repo.list_descendants("mother", "t", 10)) == {"a", "b"}
    edges = list(db.collection(col.DESCENDED_FROM).all())
    assert len(edges) == 2
    assert {edge["propagation_event_key"] for edge in edges} == {created.key}


def test_a_cross_links_both_parents(db) -> None:  # type: ignore[no-untyped-def]
    repo = PropagationRepository(db)

    repo.create_event(_event(["mother", "father"], ["a"], "seed"))

    assert _keys(repo.list_ancestors("a", "t", 10)) == {"mother", "father"}


def test_a_refused_event_leaves_nothing_behind(db) -> None:  # type: ignore[no-untyped-def]
    repo = PropagationRepository(db)
    repo.create_event(_event(["mother"], ["a"]))
    repo.create_event(_event(["a"], ["b"]))

    with pytest.raises(LineageCycleError):
        repo.create_event(_event(["b"], ["mother"]))
    with pytest.raises(NotFoundError):
        repo.create_event(_event(["mother"], ["foreign"]))

    assert db.collection(col.PROPAGATION_EVENTS).count() == 2
    assert db.collection(col.DESCENDED_FROM).count() == 2


def test_two_contradicting_events_at_the_same_time_end_in_one_lineage(db) -> None:  # type: ignore[no-untyped-def]
    repo = PropagationRepository(db)

    def attempt(event: PropagationEvent) -> str:
        try:
            repo.create_event(event)
        except LineageCycleError:
            return "refused"
        return "stored"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, [_event(["a"], ["b"]), _event(["b"], ["a"])]))

    assert sorted(outcomes) == ["refused", "stored"]
    assert db.collection(col.DESCENDED_FROM).count() == 1


def test_a_recorded_cutting_is_no_clonal_pup_and_a_spawned_one_is(db) -> None:  # type: ignore[no-untyped-def]
    plants = ArangoPlantInstanceRepository(db)
    PropagationRepository(db).create_event(_event(["mother"], ["a"]))
    assert plants.has_clonal_pup("mother") is False

    plants.create_descended_from_edge("b", "mother")

    assert plants.has_clonal_pup("mother") is True


def test_deleting_a_plant_takes_its_lineage_edges(db) -> None:  # type: ignore[no-untyped-def]
    PropagationRepository(db).create_event(_event(["mother"], ["a", "b"]))

    ArangoPlantInstanceRepository(db).delete("a")

    assert [edge["_from"] for edge in db.collection(col.DESCENDED_FROM).all()] == [f"{col.PLANT_INSTANCES}/b"]
