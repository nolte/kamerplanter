"""#3507: one rule names the phase of a run, whatever order the counts arrive in."""

from __future__ import annotations

from itertools import permutations
from unittest.mock import MagicMock

import pytest

from app.domain.engines.leading_phase import leading_phase
from app.domain.models.planting_run import RunPhaseCounts
from app.domain.services.planting_run_service import PlantingRunService


@pytest.mark.parametrize(
    ("counts", "own", "expected"),
    [
        ({"vegetative": 2, "flowering": 2, "harvest": 1}, "vegetative", "vegetative"),
        ({"vegetative": 2, "flowering": 2, "harvest": 1}, "harvest", "flowering"),
        ({"vegetative": 2, "flowering": 2, "harvest": 1}, None, "flowering"),
        ({"vegetative": 3, "flowering": 2}, "flowering", "vegetative"),
        ({}, "vegetative", None),
    ],
)
def test_the_rule_does_not_depend_on_the_order(counts: dict[str, int], own: str | None, expected: str | None) -> None:
    answers = {leading_phase(dict(order), lambda: own) for order in permutations(counts.items())}

    assert answers == {expected}


def test_the_own_phase_is_looked_up_on_a_tie_only() -> None:
    lookup = MagicMock(return_value="flowering")

    leading_phase({"vegetative": 2, "flowering": 1}, lookup)
    lookup.assert_not_called()

    assert leading_phase({"vegetative": 1, "flowering": 1}, lookup) == "flowering"
    lookup.assert_called_once_with()


def test_the_list_reads_no_phase_per_run() -> None:
    """Every run of the list is tied; its own phase comes with the one batch read."""
    runs, phases = MagicMock(), MagicMock()
    runs.get_batch_phase_summaries.return_value = {
        key: RunPhaseCounts(own_phase="vegetative", plants_per_phase={"flowering": 1, "vegetative": 1})
        for key in ("r1", "r2", "r3")
    }
    service = PlantingRunService(runs, MagicMock(), MagicMock(), phase_repo=phases, phase_seq_repo=phases)

    summaries = service.get_batch_phase_summaries(["r1", "r2", "r3"])

    assert {summary["dominant_phase"] for summary in summaries.values()} == {"vegetative"}
    runs.get_batch_phase_summaries.assert_called_once_with(["r1", "r2", "r3"])
    assert phases.mock_calls == []
