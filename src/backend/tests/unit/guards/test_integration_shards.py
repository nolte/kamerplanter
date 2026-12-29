"""The integration tier's shards add up to the tier, and the required check says so.

``backend-guards.yml`` runs ``tests/integration/`` in several jobs and reports
one required context, ``Integration tests (ArangoDB)``, from a verdict job. Two
ways this could go green without having tested anything are held here:

* a test file that no shard runs. The split is a pure function of the file name
  (``tests/support/integration_shards.py``); the partition is checked over the
  real directory, for the shard values the workflow really passes, and once
  through a real pytest collection so that the hook in the tier's ``conftest.py``
  is measured and not only the function;
* a verdict that accepts shards which did not run. Its script and the detection's
  script are executed here for every combination of results GitHub can hand them.

It also holds what the relevance filter assumes: no module the tier imports lives
in one of the trees the filter excludes.

WHAT THIS GUARD DOES NOT SEE: whether GitHub evaluates the job-level ``if:`` the
way its documentation says (only a run proves that), and a file outside the
import graph that a test opens by path. The weekly lane-inputs recording measures
the latter.

No TC-ID: CI configuration is not a user-facing case.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml

from tests.integration.conftest import pytest_collection_modifyitems
from tests.support.integration_shards import SHARD_VARIABLE, Shard, shard_from_environment, shard_index
from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — unreachable inside a checkout
    raise RuntimeError("checkout root not found; this guard reads .github/ and cannot run without it")

_BACKEND = _REPO_ROOT / "src" / "backend"
_TIER = _BACKEND / "tests" / "integration"
_CONTEXT = "Integration tests (ArangoDB)"


def _jobs() -> dict[str, Any]:
    return yaml.safe_load((_REPO_ROOT / ".github" / "workflows" / "backend-guards.yml").read_text())["jobs"]


def _matrix() -> list[int]:
    return _jobs()["integration"]["strategy"]["matrix"]["shard"]


def _script(job: str, step_id: str | None = None) -> str:
    """The ``run:`` script of *job*: the step called *step_id*, or its only one."""
    steps = [step for step in _jobs()[job]["steps"] if "run" in step and step.get("id") == step_id]
    assert len(steps) == 1, f"{job}: expected one run step with id {step_id!r}, found {len(steps)}"
    return steps[0]["run"]


def _bash(script: str, **env: str) -> subprocess.CompletedProcess[str]:
    """Run *script* the way a runner does (``bash -e``), with only *env* set."""
    return subprocess.run(
        ["bash", "-e", "-c", script],
        env={"PATH": os.environ["PATH"], **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


class TestThePartition:
    def test_every_file_of_the_tier_is_in_exactly_one_shard(self) -> None:
        files = [path.name for path in _TIER.rglob("test_*.py")]
        assert len(files) > 200, f"only {len(files)} test files found under {_TIER}"
        assert not [name for name, count in Counter(files).items() if count > 1], (
            "two files of the tier share a name; the shard is chosen by name, so they always land together"
        )
        total = len(_matrix())
        shards = [Shard(index, total) for index in _matrix()]
        homes = {name: [shard.index for shard in shards if shard.selects(name)] for name in files}
        assert {name: home for name, home in homes.items() if len(home) != 1} == {}
        assert {home[0] for home in homes.values()} == set(_matrix()), "a shard without any file reports nothing"

    def test_the_matrix_counts_from_one_to_its_own_length(self) -> None:
        """The denominator is ``strategy.job-total``, so a gap in the list would leave a part unrun."""
        assert _matrix() == list(range(1, len(_matrix()) + 1))
        steps = [step for step in _jobs()["integration"]["steps"] if SHARD_VARIABLE in (step.get("env") or {})]
        assert len(steps) == 1
        assert steps[0]["env"][SHARD_VARIABLE] == "${{ matrix.shard }}/${{ strategy.job-total }}"
        assert steps[0]["run"] == "task test:backend:integration"

    def test_a_new_file_does_not_move_an_existing_one(self) -> None:
        """Pinned values: a changed hash would reshuffle the tier and void the measured balance."""
        assert [shard_index(name, 4) for name in ("test_a.py", "test_b.py", "test_c.py")] == [1, 4, 2]

    def test_the_hook_keeps_every_module_once_and_reports_the_rest(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The tier's own hook over one item per real file: the shards' union is the tier, without overlap."""
        files = sorted(_TIER.rglob("test_*.py"))
        kept: list[Path] = []
        for index in _matrix():
            monkeypatch.setenv(SHARD_VARIABLE, f"{index}/{len(_matrix())}")
            items = [SimpleNamespace(path=path) for path in files]
            config = MagicMock()
            pytest_collection_modifyitems(config, items)
            deselected = config.hook.pytest_deselected.call_args.kwargs["items"]
            assert len(items) + len(deselected) == len(files)
            kept += [item.path for item in items]
        assert sorted(kept) == files

    def test_the_hook_leaves_other_tiers_and_an_unsharded_run_alone(self, monkeypatch: pytest.MonkeyPatch) -> None:
        paths = [_BACKEND / "tests" / "unit" / "test_a.py", *sorted(_TIER.glob("test_*.py"))]
        items = [SimpleNamespace(path=path) for path in paths]
        monkeypatch.delenv(SHARD_VARIABLE, raising=False)
        pytest_collection_modifyitems(MagicMock(), items)
        assert [item.path for item in items] == paths
        for index in _matrix():
            monkeypatch.setenv(SHARD_VARIABLE, f"{index}/{len(_matrix())}")
            sharded = [SimpleNamespace(path=path) for path in paths]
            pytest_collection_modifyitems(MagicMock(), sharded)
            assert sharded[0].path == paths[0]

    def test_a_real_session_collects_the_shard_it_was_given(self) -> None:
        """The hook is attached: a session with the variable set collects those files and no other."""
        shard = Shard(1, len(_matrix()))
        modules = sorted(_TIER.glob("test_v00[45]*.py"))
        expected = {path.name for path in modules if shard.selects(path.name)}
        assert 0 < len(expected) < len(modules)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
            + [str(path.relative_to(_BACKEND)) for path in modules],
            cwd=_BACKEND,
            env={**os.environ, SHARD_VARIABLE: f"{shard.index}/{shard.total}"},
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        nodes = [line for line in result.stdout.splitlines() if line.startswith("tests/integration/") and "::" in line]
        assert {node.partition("::")[0].rpartition("/")[2] for node in nodes} == expected
        assert "deselected" in result.stdout


class TestTheShardVariable:
    def test_unset_runs_the_whole_tier(self) -> None:
        assert shard_from_environment({}) is None

    def test_a_shard_is_read(self) -> None:
        assert shard_from_environment({SHARD_VARIABLE: "2/4"}) == Shard(2, 4)

    @pytest.mark.parametrize("value", ["", " ", "0/4", "5/4", "1/0", "2", "/4", "2/", "a/4", "2/4 ", "2/4\n", "-1/4"])
    def test_an_unusable_value_is_an_error_not_a_selection(self, value: str) -> None:
        with pytest.raises(ValueError, match=SHARD_VARIABLE):
            shard_from_environment({SHARD_VARIABLE: value})

    def test_an_unusable_value_ends_the_session_red(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/integration/test_perennial_cycle_loop.py", "-q", "-p"]
            + ["no:cacheprovider"],
            cwd=_BACKEND,
            env={**os.environ, SHARD_VARIABLE: "5/4"},
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        assert result.returncode != 0
        assert "is not `<index>/<total>`" in result.stdout + result.stderr


def imported_files(path: Path) -> set[Path]:
    """The files of this package that *path* imports, however deep in a function the import stands."""
    names: set[str] = set()
    package = path.relative_to(_BACKEND).with_suffix("").parts[:-1]
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[: len(package) - node.level + 1]) if node.level else ""
            module = ".".join(part for part in (base, node.module or "") if part)
            names |= {module, *(f"{module}.{alias.name}" for alias in node.names)}
    stems = [_BACKEND.joinpath(*name.split(".")) for name in names if name]
    candidates = [path for stem in stems for path in (stem.with_suffix(".py"), stem / "__init__.py")]
    return {candidate for candidate in candidates if candidate.is_file()}


def test_nothing_the_tier_imports_lives_in_the_excluded_unit_tests() -> None:
    """The relevance filter skips the tier for a change under ``tests/unit``."""
    seen: set[Path] = set()
    pending = {*_TIER.rglob("*.py"), _BACKEND / "tests" / "conftest.py"}
    while pending:
        path = pending.pop()
        seen.add(path)
        if path.is_relative_to(_BACKEND / "tests"):
            pending |= imported_files(path) - seen
    assert _BACKEND / "tests" / "support" / "integration_shards.py" in seen, "the sweep follows no import"
    offenders = sorted(str(p.relative_to(_BACKEND)) for p in seen if p.is_relative_to(_BACKEND / "tests" / "unit"))
    assert offenders == [], (
        "the integration tier imports modules under tests/unit, and backend-guards.yml skips the tier when only "
        f"those change. Move the shared code to tests/support: {offenders}"
    )


_RESULTS = ("success", "failure", "cancelled", "skipped")


class TestTheVerdict:
    @pytest.mark.parametrize("run", ["true", "false", ""])
    @pytest.mark.parametrize("shards", _RESULTS)
    @pytest.mark.parametrize("detection", _RESULTS)
    def test_only_passed_or_provably_unneeded_shards_are_green(self, detection: str, shards: str, run: str) -> None:
        green = shards == "success" or (shards == "skipped" and detection == "success" and run == "false")
        result = _bash(_script("integration-verdict"), DETECTION=detection, SHARDS=shards, RUN=run)
        assert (result.returncode == 0) is green, result.stdout + result.stderr

    def test_the_required_context_is_the_verdict_and_always_reports(self) -> None:
        jobs = _jobs()
        named = [job_id for job_id, job in jobs.items() if job.get("name") == _CONTEXT]
        assert named == ["integration-verdict"]
        verdict = jobs["integration-verdict"]
        assert verdict["if"] == "always()", "a skipped verdict would satisfy branch protection having judged nothing"
        assert set(verdict["needs"]) == {"integration-changes", "integration"}
        assert "continue-on-error" not in verdict
        assert verdict["steps"][0]["env"] == {
            "DETECTION": "${{ needs.integration-changes.result }}",
            "RUN": "${{ needs.integration-changes.outputs.run }}",
            "SHARDS": "${{ needs.integration.result }}",
        }

    def test_the_shards_cannot_hide_a_failure(self) -> None:
        """``continue-on-error`` would turn a red shard into ``needs.integration.result == 'success'``."""
        shards = _jobs()["integration"]
        assert "continue-on-error" not in shards
        assert not [step for step in shards["steps"] if "continue-on-error" in step or "if" in step]

    def test_the_shards_run_when_the_detection_failed(self) -> None:
        condition = re.sub(r"\s+", " ", _jobs()["integration"]["if"])
        assert condition == (
            "${{ !cancelled() && (needs.integration-changes.result != 'success' || "
            "needs.integration-changes.outputs.run != 'false') }}"
        )


class TestTheDetection:
    @pytest.mark.parametrize(
        ("event", "outcome", "relevant", "run"),
        [
            ("push", "success", "true", "true"),
            ("push", "success", "false", "false"),
            ("push", "success", "", "true"),
            ("push", "failure", "false", "true"),
            ("push", "failure", "", "true"),
            ("workflow_dispatch", "success", "false", "true"),
        ],
    )
    def test_only_a_successful_negative_detection_skips(
        self, tmp_path: Path, event: str, outcome: str, relevant: str, run: str
    ) -> None:
        output = tmp_path / "output"
        result = _bash(
            _script("integration-changes", "decide"),
            GITHUB_EVENT_NAME=event,
            GITHUB_OUTPUT=str(output),
            DETECTION=outcome,
            RELEVANT=relevant,
        )
        assert result.returncode == 0, result.stderr
        assert output.read_text() == f"run={run}\n"

    def test_a_failed_detection_step_is_not_swallowed(self) -> None:
        job = _jobs()["integration-changes"]
        assert "if" not in job
        assert not [step for step in job["steps"] if "continue-on-error" in step]
        assert job["outputs"] == {"run": "${{ steps.decide.outputs.run }}"}
