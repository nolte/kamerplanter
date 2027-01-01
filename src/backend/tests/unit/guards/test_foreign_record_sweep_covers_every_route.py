"""The files that run :mod:`tests.support.foreign_record_sweep` measure every route, each in one file (#3496)."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

from tests.support.foreign_record_sweep import ALL_ROUTES, LISTS, PARTS, ROUTES, part_of
from tests.support.integration_shards import shard_index

_FILES = "test_foreign_record_answers_part_*.py"
_INTEGRATION = Path(__file__).resolve().parents[2] / "integration"


def _parts_with_a_file() -> list[int]:
    """The ``part`` of every subclass of the sweep below ``tests/integration``."""
    found = []
    for path in sorted(_INTEGRATION.glob(_FILES)):
        for klass in [n for n in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)]:
            assert [ast.unparse(base) for base in klass.bases] == ["ForeignRecordAnswers"], path.name
            assign = next(n for n in klass.body if isinstance(n, ast.Assign))
            names, values = assign.targets[0], assign.value
            assert isinstance(names, ast.Tuple) and isinstance(values, ast.Tuple)
            given = {ast.unparse(n): ast.literal_eval(v) for n, v in zip(names.elts, values.elts, strict=True)}
            found.append(given["part"])
    return found


def test_the_files_run_every_part_once() -> None:
    assert _parts_with_a_file() == list(PARTS)


def test_each_part_runs_in_a_ci_job_of_its_own() -> None:
    """A file goes to one of four jobs by its name alone, and these names were chosen for it."""
    assert sorted(shard_index(path.name, 4) for path in _INTEGRATION.glob(_FILES)) == [1, 2, 3, 4]


def test_every_route_is_in_a_part() -> None:
    per_part = Counter(part_of(route) for route in ALL_ROUTES)
    assert set(per_part) == set(PARTS)
    assert sum(per_part.values()) == len(ALL_ROUTES)


def test_no_part_is_most_of_the_sweep() -> None:
    """A part that grew to half of it is what the files were split for: move a bound."""
    per_part = Counter(part_of(route) for route in (*ROUTES, *LISTS))
    assert max(per_part.values()) < 0.4 * per_part.total(), per_part
