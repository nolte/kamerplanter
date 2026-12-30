"""#3468: a recorded event links its result plants to its source plants, in the event's own transaction.

The transaction is a small in-memory double that answers the repository's four statements; the statements themselves
run on a real server in ``tests/integration/test_propagation_event_lineage.py``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from arango.exceptions import TransactionInitError

from app.common.exceptions import KamerplanterError, NotFoundError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.repositories import propagation_repository
from app.data_access.repositories.propagation_repository import PropagationRepository
from app.domain.models.propagation import PropagationEvent

P = col.PLANT_INSTANCES


class _World:
    """Committed rows; ``open`` works on copies and keeps them only when the body succeeds."""

    def __init__(self, *, plants: dict[str, str], edges: list[dict[str, Any]] | None = None) -> None:
        self.plants = plants
        self.edges = edges or []
        self.events: list[dict[str, Any]] = []
        self.opened: list[dict[str, Any]] = []

    @contextmanager
    def open(self, _db: Any, **declared: Any) -> Iterator[_Txn]:
        self.opened.append(declared)
        txn = _Txn(self)
        yield txn
        self.edges, self.events = txn.rows[col.DESCENDED_FROM], txn.rows[col.PROPAGATION_EVENTS]

    # The plain insert of an event without links.
    def collection(self, name: str) -> _Collection:
        return _Collection({name: self.events}, name)

    def pairs(self) -> list[tuple[str, str]]:
        return [(e["_from"].removeprefix(f"{P}/"), e["_to"].removeprefix(f"{P}/")) for e in self.edges]


class _Collection:
    def __init__(self, rows: dict[str, list[dict[str, Any]]], name: str) -> None:
        self._rows, self._name = rows, name

    def insert(self, document: dict[str, Any], return_new: bool = False) -> dict[str, Any]:
        stored = {**document, "_key": f"evt-{len(self._rows[self._name]) + 1}"}
        self._rows[self._name].append(stored)
        return {"new": stored}

    def insert_many(self, documents: list[dict[str, Any]]) -> None:
        self._rows[self._name].extend(documents)


class _Txn:
    def __init__(self, world: _World) -> None:
        self._world = world
        self.rows = {col.DESCENDED_FROM: list(world.edges), col.PROPAGATION_EVENTS: list(world.events)}
        self.aql = self

    def collection(self, name: str) -> _Collection:
        return _Collection(self.rows, name)

    def execute(self, query: str, bind_vars: dict[str, Any]) -> Iterator[Any]:
        edges = self.rows[col.DESCENDED_FROM]
        if "@@plants" in query:
            tenant = bind_vars["tenant_key"]
            return iter([k for k in bind_vars["keys"] if self._world.plants.get(k) == tenant])
        if "@ids" in query:
            return iter({e["_to"] for e in edges if e["_from"] in bind_vars["ids"]})
        return iter(
            [
                [e["_from"], e["_to"]]
                for e in edges
                if e["_from"] in bind_vars["children"] and e["_to"] in bind_vars["parents"]
            ]
        )


def _edge(child: str, parent: str, **fields: Any) -> dict[str, Any]:
    return {"_from": f"{P}/{child}", "_to": f"{P}/{parent}", **fields}


def _event(method: str = "cutting", parents: list[str] | None = None, children: list[str] | None = None) -> Any:
    return PropagationEvent(
        tenant_key="t",
        method=method,  # type: ignore[arg-type]
        parent_plant_keys=parents or [],
        child_plant_keys=children or [],
    )


@pytest.fixture
def record(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    def _record(world: _World, event: PropagationEvent) -> PropagationEvent:
        monkeypatch.setattr(propagation_repository, "stream_transaction", world.open, raising=False)
        return PropagationRepository(world).create_event(event)  # type: ignore[arg-type]

    return _record


def test_a_cutting_links_every_result_to_its_mother_and_names_the_event(record) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants={"m": "t", "a": "t", "b": "t"})

    created = record(world, _event(parents=["m"], children=["a", "b", "a"]))

    assert world.pairs() == [("a", "m"), ("b", "m")]
    assert {e["propagation_event_key"] for e in world.edges} == {created.key}
    assert {e["relationship"] for e in world.edges} == {"clone"}
    assert all(e["created_at"] for e in world.edges)


@pytest.mark.parametrize(
    ("method", "parents", "expected"),
    [
        ("seed", ["m", "f"], ["seed_mother", "seed_father"]),
        ("seed", ["m"], ["seed_mother"]),
        ("graft", ["m"], ["rootstock"]),
        ("division", ["m"], ["division"]),
        ("offset", ["m"], ["clone"]),
        ("other", ["m"], [None]),
    ],
)
def test_the_edge_says_what_the_parent_is(record, method: str, parents: list[str], expected: list[Any]) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants={"m": "t", "f": "t", "a": "t"})

    record(world, _event(method, parents, ["a"]))

    assert world.pairs() == [("a", parent) for parent in parents]
    assert [e.get("relationship") for e in world.edges] == expected


def test_a_linked_pair_keeps_its_edge_and_gets_no_second_one(record) -> None:  # type: ignore[no-untyped-def]
    spawned = _edge("pup", "m")  # the clonal-pup spawn wrote it: no event key
    world = _World(plants={"m": "t", "pup": "t", "a": "t"}, edges=[spawned])

    record(world, _event("clone", ["m"], ["pup", "a"]))
    record(world, _event("clone", ["m"], ["pup", "a"]))

    assert world.pairs() == [("pup", "m"), ("a", "m")]
    assert world.edges[0] == spawned
    assert len(world.events) == 2


@pytest.mark.parametrize(
    ("parents", "children"),
    [(["m"], ["m"]), (["leaf"], ["root"]), (["x", "leaf"], ["y", "mid"])],
    ids=["itself", "through-ancestors", "one-of-several"],
)
def test_no_plant_becomes_its_own_ancestor(record, parents: list[str], children: list[str]) -> None:  # type: ignore[no-untyped-def]
    known = [_edge("leaf", "mid"), _edge("mid", "root")]
    world = _World(plants=dict.fromkeys(("m", "leaf", "mid", "root", "x", "y"), "t"), edges=known)

    with pytest.raises(KamerplanterError) as refused:
        record(world, _event(parents=parents, children=children))

    assert (refused.value.error_code, refused.value.status_code) == ("LINEAGE_CYCLE", 422)
    assert world.edges == known and world.events == []


def test_a_repeated_grandparent_is_no_cycle(record) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants=dict.fromkeys(("root", "a", "b", "x"), "t"), edges=[_edge("a", "root"), _edge("b", "root")])

    record(world, _event("seed", ["a", "b"], ["x"]))

    assert world.pairs()[2:] == [("x", "a"), ("x", "b")]


@pytest.mark.parametrize("plants", [{"m": "t"}, {"m": "t", "a": "other"}], ids=["unknown", "foreign"])
def test_a_plant_that_is_not_the_tenants_refuses_the_whole_event(record, plants: dict[str, str]) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants=plants)

    with pytest.raises(NotFoundError):
        record(world, _event(parents=["m"], children=["a"]))

    assert world.edges == [] and world.events == []


def test_the_edges_are_locked_exclusively_so_two_events_cannot_close_a_cycle_together(record) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants={"m": "t", "a": "t"})

    record(world, _event(parents=["m"], children=["a"]))

    assert world.opened[0]["exclusive"] == [col.DESCENDED_FROM]
    assert set(world.opened[0]["write"]) == {col.DESCENDED_FROM, col.PROPAGATION_EVENTS}


def test_an_event_without_results_is_stored_and_links_nothing(record) -> None:  # type: ignore[no-untyped-def]
    world = _World(plants={"m": "t"})

    record(world, _event(parents=["m"]))

    assert len(world.events) == 1 and world.edges == []


def test_the_pup_guard_does_not_count_cuttings_recorded_by_hand() -> None:
    """A mother with a recorded cutting still gets her clonal pup (REQ-003 D10)."""
    seen: list[str] = []

    class _Db:
        aql: Any

        def execute(self, query: str, bind_vars: dict[str, Any]) -> Iterator[Any]:
            seen.append(query)
            return iter([])

    db = _Db()
    db.aql = db

    assert ArangoPlantInstanceRepository(db).has_clonal_pup("m") is False  # type: ignore[arg-type]
    assert "e.propagation_event_key == null OR v.mother_key == @mother_key" in seen[0]


@pytest.mark.parametrize(("code", "raised"), [(18, WriteConflictError), (1203, TransactionInitError)])
@pytest.mark.parametrize("write", ["record", "delete"])
def test_a_lock_that_is_not_granted_in_time_is_a_conflict(write: str, code: int, raised: type[Exception]) -> None:
    """The exclusive lock makes a plant's delete and a second event wait; a wait that runs out is a 409, no 500."""

    class _Db:
        def begin_transaction(self, **_: Any) -> Any:
            response = SimpleNamespace(
                error_code=code,
                error_message="refused",
                status_text="",
                status_code=500,
                method="post",
                url="",
                headers={},
            )
            raise TransactionInitError(response, SimpleNamespace())  # type: ignore[arg-type]

    with pytest.raises(raised):
        if write == "record":
            PropagationRepository(_Db()).create_event(_event(parents=["m"], children=["a"]))  # type: ignore[arg-type]
        else:
            ArangoPlantInstanceRepository(_Db()).delete("m")  # type: ignore[arg-type]
