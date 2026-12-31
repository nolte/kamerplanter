"""REQ-055 PS-EVT-015, F-25 — the after-commit notice never costs the action that made the write."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from app.common.source_changes import (
    SourceAction,
    SourceChange,
    bind_source_listener,
    is_reported,
    publish,
    source_change_batch,
    source_changes_suspended,
)


class _Handle:
    """Stands for a database handle."""


@pytest.fixture
def db() -> _Handle:
    return _Handle()


@pytest.fixture
def heard(db) -> list[list[str]]:
    calls: list[list[str]] = []
    bind_source_listener(db, lambda changes: calls.append([change.key for change in changes]))
    return calls


def _change(key: str, collection: str = "care_events") -> SourceChange:
    return SourceChange(collection, key, SourceAction.CREATED)


def _refuse(changes: Sequence[SourceChange]) -> None:
    raise RuntimeError("the index is down")


def test_a_write_is_reported_at_once_and_a_batch_when_it_ends(db, heard) -> None:
    publish(db, [_change("1")])
    with source_change_batch():
        publish(db, [_change("2")])
        with source_change_batch():
            publish(db, [_change("3")])
        assert heard == [["1"]], "the inner batch belongs to the outer one"
    assert heard == [["1"], ["2", "3"]]


def test_only_a_source_on_a_bound_handle_is_reported(db, heard) -> None:
    publish(db, [_change("1", "species")])
    publish(_Handle(), [_change("2")])
    publish(object(), [_change("3")])
    assert heard == []
    assert not is_reported(object(), "care_events")


def test_a_batch_without_a_write_reports_nothing(heard) -> None:
    with source_change_batch():
        pass
    assert heard == []


def test_suspended_writes_are_not_reported_later_either(db, heard) -> None:
    with source_change_batch(), source_changes_suspended():
        publish(db, [_change("1")])
    assert heard == []


def test_a_failing_listener_reaches_nobody(db) -> None:
    bind_source_listener(db, _refuse)
    publish(db, [_change("1")])
    with source_change_batch():
        publish(db, [_change("2")])


def test_a_failing_listener_does_not_hide_the_error_of_the_action(db) -> None:
    bind_source_listener(db, _refuse)
    with pytest.raises(ValueError, match="of the action"), source_change_batch():
        publish(db, [_change("1")])
        raise ValueError("of the action")


def test_what_was_written_before_a_failure_is_reported(db, heard) -> None:
    with pytest.raises(ValueError), source_change_batch():
        publish(db, [_change("1")])
        raise ValueError
    assert heard == [["1"]]
    publish(db, [_change("2")])
    assert heard == [["1"], ["2"]], "the batch ended with the action"
