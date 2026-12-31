"""#3468 - which edges v0120 plans; its statements run in the integration test of the same name."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
import structlog

from app.migrations.versions.v0120_propagation_lineage_edges import PropagationLineageEdgesMigration as Migration

NOW = datetime(2026, 12, 30, tzinfo=UTC)


def _event(key: str, parents: list[str], children: list[str], **fields: Any) -> dict[str, Any]:
    return {
        "key": key,
        "method": "cutting",
        "created_at": "2026-05-01T00:00:00+00:00",
        "parents": parents,
        "children": children,
        "plants": [*parents, *children],
        **fields,
    }


def _id(key: str) -> str:
    return f"plant_instances/{key}"


def _plan(events: list[dict[str, Any]], edges: list[tuple[str, str]] = []) -> tuple[list[tuple[str, str]], dict]:  # noqa: B006
    rows, counts = Migration.plan(events, [[_id(c), _id(p)] for c, p in edges], NOW)
    return [(r["_from"].split("/")[1], r["_to"].split("/")[1]) for r in rows], counts["details"]


def test_an_edge_names_its_event_its_role_and_the_marker() -> None:
    rows, counts = Migration.plan([_event("e1", ["m"], ["a"])], [], NOW)

    assert rows == [
        {
            "_from": _id("a"),
            "_to": _id("m"),
            "propagation_event_key": "e1",
            "created_at": "2026-05-01T00:00:00+00:00",
            "backfilled_by": "v0120",
            "relationship": "clone",
        }
    ]
    assert counts["scanned"] == 1


def test_a_linked_pair_is_left_alone_also_between_two_events() -> None:
    pairs, details = _plan([_event("e1", ["m"], ["pup", "a"]), _event("e2", ["m"], ["a"])], [("pup", "m")])

    assert pairs == [("a", "m")]
    assert details["pairs_already_linked"] == 2


def test_a_plant_that_is_gone_or_foreign_costs_only_its_own_pairs() -> None:
    pairs, details = _plan([_event("e1", ["m", "gone"], ["a", "b"], plants=["m", "a", "b"])])

    assert pairs == [("a", "m"), ("b", "m")]
    assert details["pairs_without_plant"] == 2


@pytest.mark.parametrize(
    ("events", "edges", "kept"),
    [
        ([_event("bad", ["m"], ["m"])], [], []),
        ([_event("bad", ["leaf"], ["root"])], [("leaf", "mid"), ("mid", "root")], []),
        ([_event("first", ["a"], ["b"]), _event("bad", ["b"], ["a"])], [], [("b", "a")]),
    ],
    ids=["itself", "existing-ancestors", "two-events"],
)
def test_an_event_that_closes_a_cycle_is_skipped_and_listed(events: list, edges: list, kept: list) -> None:
    pairs, details = _plan(events, edges)

    assert pairs == kept
    assert details["cycles"] == {"count": 1, "listed": ["bad"]}


@pytest.mark.parametrize(
    ("method", "parents", "expected"),
    [
        ("seed", 1, "seed_mother"),
        ("seed", 2, None),
        ("graft", 1, "rootstock"),
        ("division", 1, "division"),
        ("other", 1, None),
    ],
)
def test_the_role_is_only_stated_where_the_event_tells(method: str, parents: int, expected: str | None) -> None:
    assert Migration.relationship(method, parents) == expected


def test_the_log_says_how_many_skipped_events_it_does_not_name() -> None:
    _, counts = Migration.plan([_event(f"e{n:02}", ["m"], ["m"]) for n in range(30)], [], NOW)

    with structlog.testing.capture_logs() as logs:
        Migration()._log("applied", 30, {**counts["details"], "inserted": 0})

    skipped = logs[1]
    assert (skipped["total"], len(skipped["first_event_keys"]), skipped["not_listed"]) == (30, 25, 5)
