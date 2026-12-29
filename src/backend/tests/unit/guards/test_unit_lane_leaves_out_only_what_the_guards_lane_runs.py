"""What the advisory unit lane leaves out must run in the required guards lane.

``backend.yml`` runs the unit tier without ``tests/unit/guards`` and
``tests/unit/api``: ``backend-guards.yml``'s ``guards`` job runs both directories
in full on every push to every branch, and running them twice was more than half
of the unit step. That is safe only while the second half of the sentence holds.
An ``--ignore`` added to the unit step for a path the guards lane does not name,
or a directory dropped from the guards lane, would leave tests that run in no
lane at all, with both lanes green (NFR-018 §1).

That the guards job itself reports on every pull request is held elsewhere:
``test_required_contexts_are_unfiltered.py`` (no ``paths:`` on a required
context).

WHAT THIS GUARD DOES NOT SEE: a narrowing spelled as ``-k``, ``-m`` or
``--deselect``. Those are refused outright below instead of being interpreted.

No TC-ID: CI configuration is not a user-facing case.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — unreachable inside a checkout
    raise RuntimeError("checkout root not found; this guard reads .github/ and cannot run without it")

_WORKFLOWS = _REPO_ROOT / ".github" / "workflows"
_NARROWING = ("-k", "-m", "--deselect", "--ignore-glob")


def _commands(workflow: str, job: str) -> list[list[str]]:
    document: dict[str, Any] = yaml.safe_load((_WORKFLOWS / workflow).read_text())
    steps = document["jobs"][job]["steps"]
    return [shlex.split(step["run"], comments=True) for step in steps if isinstance(step.get("run"), str)]


def unit_command() -> list[str]:
    """The one step of ``backend.yml`` that runs the unit tier."""
    found = [tokens for tokens in _commands("backend.yml", "lint-test") if tokens[:2] == ["task", "test:backend:unit"]]
    assert len(found) == 1, f"expected exactly one unit-tier step in backend.yml, found {len(found)}"
    return found[0]


def guards_command() -> list[str]:
    """The one pytest step of the required guards job."""
    found = [tokens for tokens in _commands("backend-guards.yml", "guards") if tokens[:1] == ["pytest"]]
    assert len(found) == 1, f"expected exactly one pytest step in backend-guards.yml/guards, found {len(found)}"
    return found[0]


def task_command() -> list[str]:
    """What ``task test:backend:unit`` itself runs: the other half of the lane's selection."""
    document: dict[str, Any] = yaml.safe_load((_REPO_ROOT / ".taskfiles" / "backend.yaml").read_text())
    commands = document["tasks"]["test:backend:unit"]["cmds"]
    assert len(commands) == 1, f"expected one command in test:backend:unit, found {len(commands)}"
    tokens = shlex.split(commands[0].replace("{{.CLI_ARGS}}", ""))
    return tokens[tokens.index("pytest") :]  # drop `uv run … python -m`, whose `-m` is not pytest's


def ignored_paths(tokens: list[str]) -> list[str]:
    """Every ``--ignore`` operand, in both spellings pytest accepts."""
    ignored = [token.partition("=")[2] for token in tokens if token.startswith("--ignore=")]
    ignored += [tokens[index + 1] for index, token in enumerate(tokens[:-1]) if token == "--ignore"]
    return [path.rstrip("/") for path in ignored]


def narrowing_options(tokens: list[str]) -> list[str]:
    return [token for token in tokens if token.partition("=")[0] in _NARROWING]


def unrun_paths(unit: list[str], guards: list[str]) -> list[str]:
    """Paths the unit lane ignores and the guards lane does not name (or ignores itself)."""
    run = {token.rstrip("/") for token in guards[1:] if token.startswith("tests/")} - set(ignored_paths(guards))
    return [path for path in ignored_paths(unit) if path not in run]


class TestTheRealLanes:
    def test_everything_the_unit_lane_ignores_runs_in_the_guards_lane(self) -> None:
        orphans = unrun_paths(unit_command(), guards_command())
        assert orphans == [], (
            f"backend.yml leaves {orphans} out of the unit tier, and backend-guards.yml/guards does not run "
            "them: these tests run in no lane. Drop the --ignore, or name the path in the guards invocation."
        )

    @pytest.mark.parametrize("command", [unit_command, guards_command], ids=["unit", "guards"])
    def test_neither_lane_narrows_its_selection_another_way(self, command: Any) -> None:
        assert narrowing_options(command()) == []

    def test_the_task_target_runs_the_whole_unit_tree(self) -> None:
        """The workflow step is only half the selection; the target must not narrow it behind the sweep."""
        tokens = task_command()
        assert "tests/unit/" in tokens, tokens
        assert ignored_paths(tokens) == [], "an --ignore in the Taskfile target is invisible to the workflow sweep"
        assert narrowing_options(tokens) == []

    def test_the_ignored_directories_exist_and_hold_tests(self) -> None:
        """An ``--ignore`` of a renamed directory ignores nothing and says nothing."""
        ignored = ignored_paths(unit_command())
        assert ignored, "the unit lane ignores nothing any more; retire this guard with a reason"
        for path in ignored:
            assert list((_REPO_ROOT / "src" / "backend" / path).glob("test_*.py")), path


class TestTheSweepCanGoRed:
    _GUARDS = ["pytest", "tests/unit/api", "tests/unit/guards", "-q"]

    def test_an_ignored_path_no_lane_runs_is_a_finding(self) -> None:
        unit = shlex.split("task test:backend:unit -- --ignore=tests/unit/guards --ignore tests/unit/domain")
        assert unrun_paths(unit, self._GUARDS) == ["tests/unit/domain"]

    def test_a_directory_dropped_from_the_guards_lane_is_a_finding(self) -> None:
        unit = shlex.split("task test:backend:unit -- --ignore=tests/unit/guards/")
        assert unrun_paths(unit, ["pytest", "tests/unit/api", "-q"]) == ["tests/unit/guards"]

    def test_an_ignore_inside_the_task_target_is_seen(self) -> None:
        tokens = shlex.split("pytest tests/unit/ -n auto --ignore=tests/unit/domain --deselect x")
        assert ignored_paths(tokens) == ["tests/unit/domain"]
        assert narrowing_options(tokens) == ["--deselect"]

    def test_a_path_the_guards_lane_ignores_itself_is_a_finding(self) -> None:
        unit = shlex.split("task test:backend:unit -- --ignore=tests/unit/api")
        assert unrun_paths(unit, [*self._GUARDS, "--ignore=tests/unit/api"]) == ["tests/unit/api"]

    def test_a_deselection_is_seen(self) -> None:
        assert narrowing_options(["task", "x", "--", "-k", "not slow", "--deselect=tests/a.py"]) == [
            "-k",
            "--deselect=tests/a.py",
        ]
