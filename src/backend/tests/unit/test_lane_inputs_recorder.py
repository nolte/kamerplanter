"""The recorder behind ``.github/lane-inputs/`` parses what strace writes, and hashes what the guard hashes (#1596).

``scripts/ci/lane_inputs.py`` is the measuring instrument for
``tests/unit/guards/test_lane_filters_cover_measured_inputs.py``. Two things
about it have to be pinned rather than trusted:

* **The trace parser.** A recorder that silently stopped recognising strace's
  ``openat`` spelling would record an EMPTY read set, and the guard would then
  reject the manifest (a job that reads nothing measured nothing) — but a
  recorder that recognised *some* spellings and not others would record a
  SHORT read set, which the guard cannot tell from a complete one. So the
  parser is fed a trace with every line shape the recorder must understand,
  and asserted line by line.
* **The job hash.** The recorder writes ``job_spec_sha256`` and the guard
  recomputes it; the two functions live in different files and must be the
  same function. Asserted over every job of every real workflow, so a drift
  between them cannot hide behind a planted example.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — unreachable inside a checkout
    raise RuntimeError("checkout root not found")


def _load_recorder() -> ModuleType:
    path = _REPO_ROOT / "scripts" / "ci" / "lane_inputs.py"
    spec = importlib.util.spec_from_file_location("_lane_inputs_recorder", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


recorder = _load_recorder()


_TRACE = """\
execve("/usr/bin/git", ["git", "rev-parse", "HEAD"], 0x7ffe1685ca28 /* 85 vars */) = 0
openat(AT_FDCWD</repo>, "Taskfile.yaml", O_RDONLY|O_CLOEXEC) = 3</repo/Taskfile.yaml>
openat(AT_FDCWD</repo>, "src/backend", O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_DIRECTORY) = 4</repo/src/backend>
getdents64(4</repo/src/backend>, 0x5d7e05248b60 /* 15 entries */, 32768) = 640
openat(4</repo/src/backend>, "pyproject.toml", O_RDONLY|O_CLOEXEC) = 5</repo/src/backend/pyproject.toml>
open("/repo/docs/index.md", O_RDONLY) = 6</repo/docs/index.md>
readlink("/repo/link", "target", 4095) = 6
openat(AT_FDCWD</repo>, "gone.txt", O_RDONLY) = 7</repo/gone.txt (deleted)>
execveat(3</usr/bin>, "python3", ["python3", "-c", "print(1)"], 0x0, 0) = 0
"""


class TestTheTraceParser:
    def test_every_line_shape_is_understood(self, tmp_path: Path) -> None:
        trace_file = tmp_path / "trace.1"
        trace_file.write_text(_TRACE)
        trace = recorder.Trace()
        recorder._parse_trace_file(trace_file, trace)
        assert trace.files == {
            "/repo/Taskfile.yaml",
            "/repo/src/backend/pyproject.toml",
            "/repo/docs/index.md",
            "/repo/link",
            "/repo/gone.txt",
        }, "a file open in any of open/openat spellings, relative to a dirfd or absolute, is a read"
        assert trace.listings == {"/repo/src/backend"}, "getdents64 on a decorated fd is a listing"
        assert "/repo/src/backend" not in trace.files, "an O_DIRECTORY open is a lookup, not a read"
        assert trace.execs == [["git", "rev-parse", "HEAD"], ["python3", "-c", "print(1)"]]

    def test_a_failed_call_never_reaches_the_parser_by_construction(self, tmp_path: Path) -> None:
        """``-z`` keeps only successful calls; the regex ALSO demands a decorated result."""
        trace = recorder.Trace()
        trace_file = tmp_path / "trace.2"
        trace_file.write_text(
            'openat(AT_FDCWD</repo>, "missing.txt", O_RDONLY) = -1 ENOENT (No such file or directory)\n'
        )
        recorder._parse_trace_file(trace_file, trace)
        assert trace.files == set()


class TestSubprocessLabels:
    def test_a_program_is_named_without_the_machine_it_ran_on(self, tmp_path: Path) -> None:
        root = tmp_path / "repo"
        (root / "scripts").mkdir(parents=True)

        def label(argv: list[str], cwd: Path = root) -> str:
            return recorder.program_label(argv, cwd=cwd, repo_root=root)

        assert label(["/usr/bin/git", "diff"]) == "git"
        assert label(["/home/someone/.asdf/installs/task/3.52.0/bin/task", "lint"]) == "task"
        assert label([str(root / "scripts" / "x.sh")]) == "scripts/x.sh"
        assert label(["./scripts/x.sh"]) == "scripts/x.sh"
        assert label(["../../scripts/x.sh"], cwd=root / "src" / "backend") == "scripts/x.sh"
        assert label(["uv", "run"]) == "uv"
        assert label([]) == "?"

    def test_merging_records_program_names_once(self) -> None:
        manifest = {"invocations": [], "reads": ["a"], "subprocesses": ["git"]}
        recorder._merge_into(
            manifest,
            invocation={"command": "x"},
            reads={"b"},
            execs=[["/usr/bin/git", "log"], ["/usr/bin/git", "diff"], ["/opt/node/bin/node", "x.js"]],
            cwd=_REPO_ROOT,
        )
        assert manifest["subprocesses"] == ["git", "node"]
        assert manifest["reads"] == ["a", "b"]


class TestRepoRelativeReads:
    def test_paths_outside_the_checkout_and_untracked_paths_are_dropped(self, tmp_path: Path) -> None:
        root = tmp_path / "repo"
        (root / "src").mkdir(parents=True)
        (root / "src" / "a.py").write_text("")
        relative = recorder.to_repo_relative(
            {str(root / "src" / "a.py"), "/etc/hosts", "src/b.py"}, repo_root=root, cwd=root
        )
        assert relative == {"src/a.py", "src/b.py"}, "cwd-relative and absolute both resolve; /etc is outside"

    def test_implied_directories_include_the_root(self) -> None:
        assert recorder.implied_directories(frozenset({"src/backend/app/main.py"})) == frozenset(
            {"", "src", "src/backend", "src/backend/app"}
        )


class TestDockerfileCopySources:
    def test_copy_sources_skip_stage_copies_and_keep_context_ones(self, tmp_path: Path) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text(
            "FROM base AS build\n"
            "COPY pyproject.toml uv.lock ./\n"
            "COPY --chown=1000:1000 app/ ./app/\n"
            "COPY --from=build /out /out\n"
            'COPY ["public", "./public"]\n'
            "ADD scripts/x.sh \\\n    /x.sh\n"
            "COPY . .\n"
        )
        assert recorder.dockerfile_copy_sources(dockerfile) == [
            "pyproject.toml",
            "uv.lock",
            "app/",
            "public",
            "scripts/x.sh",
            ".",
        ]

    def test_a_source_selects_its_subtree_and_dot_selects_everything(self) -> None:
        context = {"app/main.py", "app/sub/x.py", "tests/t.py", "pyproject.toml"}
        assert recorder._match_copy_source("app/", context) == {"app/main.py", "app/sub/x.py"}
        assert recorder._match_copy_source("pyproject.toml", context) == {"pyproject.toml"}
        assert recorder._match_copy_source(".", context) == context
        assert recorder._match_copy_source("*.toml", context) == {"pyproject.toml"}


@pytest.fixture(scope="module")
def guard() -> ModuleType:
    from tests.unit.guards import test_lane_filters_cover_measured_inputs as module

    return module


class TestTheContractIsTheSameInBothFiles:
    """Schema number and reason floor: the recorder writes under them, the guard reads under them."""

    def test_schema_and_reason_floor(self, guard: ModuleType) -> None:
        assert recorder.SCHEMA == guard._SCHEMA, "a manifest written by this recorder must be one the guard accepts"
        assert recorder.MIN_REASON_CHARS == guard._MIN_REASON_CHARS
        assert recorder.REPLAY_SECONDS_MAX == guard._REPLAY_SECONDS_MAX

    def test_a_reason_shorter_than_the_floor_is_refused_at_the_command_line(self) -> None:
        import argparse

        with pytest.raises(argparse.ArgumentTypeError):
            recorder._reason("skips")
        assert recorder._reason("x" * recorder.MIN_REASON_CHARS) == "x" * recorder.MIN_REASON_CHARS


class TestTheJobHashIsTheSameFunctionInBothFiles:
    """The recorder writes it, the guard recomputes it; a drift would stale every manifest or none."""

    def test_over_every_job_of_every_workflow(self, guard: ModuleType) -> None:
        compared = 0
        for path in sorted((_REPO_ROOT / ".github" / "workflows").glob("*.y*ml")):
            document = yaml.safe_load(path.read_text())
            for job_id, job in (document.get("jobs") or {}).items():
                assert recorder.hash_job_spec(job) == guard.job_spec_hash(job), f"{path.name}:{job_id}"
                compared += 1
        assert compared >= 40, f"only {compared} jobs compared — the workflow sweep lost sight of something"

    def test_the_filter_patterns_are_outside_the_hash(self, guard: ModuleType) -> None:
        job = {
            "steps": [
                {"uses": "dorny/paths-filter@" + "0" * 40, "with": {"filters": "a:\n  - 'x/**'\n", "base": "develop"}},
                {"run": "pytest"},
            ]
        }
        widened = {
            "steps": [
                {
                    "uses": "dorny/paths-filter@" + "0" * 40,
                    "with": {"filters": "a:\n  - 'x/**'\n  - 'y'\n", "base": "develop"},
                },
                {"run": "pytest"},
            ]
        }
        changed_base = {
            "steps": [
                {"uses": "dorny/paths-filter@" + "0" * 40, "with": {"filters": "a:\n  - 'x/**'\n", "base": "main"}},
                {"run": "pytest"},
            ]
        }
        assert recorder.hash_job_spec(job) == recorder.hash_job_spec(widened) == guard.job_spec_hash(widened)
        assert recorder.hash_job_spec(job) != recorder.hash_job_spec(changed_base), (
            "every other input stays in the hash"
        )


# ------------------------------------------------------------ the CI lane (#1683)


def _committed(**overrides: object) -> dict:
    manifest: dict = {
        "schema": recorder.SCHEMA,
        "workflow": "w.yml",
        "job": "j",
        "gate": {"kind": "on-paths"},
        "status": "measured",
        "job_spec_sha256": "a" * 64,
        "invocations": [
            {
                "command": "python -m x --out /tmp/claude-1000/some/scratchpad/out.json",
                "cwd": "src/backend",
                "recorder": "strace -ff -y -z",
                "exit_code": 0,
                "env": ["UV_PROJECT_ENVIRONMENT=/tmp/claude-1000/some/scratchpad/venv"],
                "untracked_reads_dropped": 3,
            }
        ],
        "subprocesses": ["python"],
        "accepted_gaps": [],
        "reads": ["src/backend/a.py", "src/backend/tests/"],
        "replay_seconds": 120,
    }
    manifest.update(overrides)
    return manifest


def _unmeasured(**overrides: object) -> dict:
    """A manifest as a workstation `record` (or the recorder before #1683's per-leg timeout) wrote it."""
    manifest = _committed(**overrides)
    del manifest["replay_seconds"]
    return manifest


#: A real job of this tree, so `plan` can hold a planted measurement against its live hash.
_LIVE_JOB = {"workflow": "backend-guards.yml", "job": "integration"}


def _measured_live(**overrides: object) -> dict:
    """``_committed`` against a real job, carrying that job's live ``job_spec_sha256``."""
    _path, document = recorder.load_workflow(_LIVE_JOB["workflow"])
    live = recorder.job_spec_hash(document, _LIVE_JOB["job"])
    return _committed(**{**_LIVE_JOB, "job_spec_sha256": live, **overrides})


#: A job that reads nothing from the tree: checkout and paths-filter, no `run:` step.
_EMPTY_JOB_STEPS: list[dict] = [
    {"uses": "actions/checkout@v7"},
    {"uses": "dorny/paths-filter@v4", "id": "filter", "with": {"filters": "backend:\n  - 'src/backend/**'\n"}},
]
_EMPTY_REASON = "its steps run checkout and dorny/paths-filter only; nothing tracked in the tree is opened"


def _empty_job_workflow(directory: Path, steps: list[dict] | None = None) -> Path:
    """A workflow directory holding ``w.yml`` whose job ``changes`` runs *steps* (default: reads nothing)."""
    directory.mkdir(parents=True, exist_ok=True)
    document = {"name": "w", "on": {"push": None}, "jobs": {"changes": {"runs-on": "ubuntu-latest"}}}
    document["jobs"]["changes"]["steps"] = steps if steps is not None else _EMPTY_JOB_STEPS
    (directory / "w.yml").write_text(yaml.safe_dump(document, sort_keys=False))
    return directory


def _empty_reads(workflow_dir: Path, **overrides: object) -> dict:
    """A committed invocation-less manifest of ``w.yml``/``changes`` carrying the LIVE job hash unless overridden."""
    _path, document = recorder.load_workflow("w.yml", workflow_dir)
    manifest: dict = {
        "schema": recorder.SCHEMA,
        "workflow": "w.yml",
        "job": "changes",
        "gate": {"kind": "on-paths"},
        "status": "measured",
        "measured_on": "2026-01-01",
        "measured_at_commit": "0" * 40,
        "job_spec_sha256": recorder.job_spec_hash(document, "changes"),
        "invocations": [],
        "subprocesses": [],
        "accepted_gaps": [],
        "reads": [],
        "test_modules": [],
        "readers": {},
        "empty_reads_reason": _EMPTY_REASON,
    }
    manifest.update(overrides)
    return manifest


def _write(directory: Path, name: str, manifest: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(yaml.safe_dump(manifest, sort_keys=False))


def _planted_replay_manifest(directory: Path, job: str, commands: list[str]) -> Path:
    """A manifest of a live ``lane-inputs.yml`` job whose invocations only run the recorder itself.

    The lane's own jobs carried committed manifests until #1794 took the lane off
    pull requests; without a path filter they need none, so the replay tests plant
    the shape instead of reading it from `.github/lane-inputs/`.
    """
    manifest = _committed(
        workflow="lane-inputs.yml",
        job=job,
        invocations=[
            {"command": command, "cwd": ".", "recorder": "strace -ff -y -z", "exit_code": 0, "env": []}
            for command in commands
        ],
        subprocesses=["python3"],
        reads=["scripts/ci/lane_inputs.py"],
    )
    _write(directory, f"lane-inputs--{job}.yaml", manifest)
    return directory / f"lane-inputs--{job}.yaml"


class TestScratchPathsAreOneToken:
    def test_a_workstation_scratchpad_and_the_ci_scratch_dir_normalise_to_the_same_path(self) -> None:
        workstation = "uv export -o /tmp/claude-1000/-home-x/abc/scratchpad/requirements.txt"
        ci = "uv export -o /tmp/lane-inputs-scratch/requirements.txt"
        assert recorder.normalise_scratch(workstation) == recorder.normalise_scratch(ci) == ci

    def test_a_path_inside_a_shell_string_is_rewritten_up_to_the_shell_punctuation(self) -> None:
        text = "sed x a.yml > /tmp/s/pad/out.yml; cp .env.example /tmp/s/pad/.env-x"
        assert recorder.normalise_scratch(text) == (
            "sed x a.yml > /tmp/lane-inputs-scratch/out.yml; cp .env.example /tmp/lane-inputs-scratch/.env-x"
        )

    def test_a_repo_relative_path_is_left_alone(self) -> None:
        assert recorder.normalise_scratch("pytest tests/unit --rootdir .") == "pytest tests/unit --rootdir ."


class TestCompare:
    """The verdict of lane-inputs.yml: committed manifests against a CI recording of them."""

    def test_an_identical_recording_is_no_finding(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed())
        ci = _committed(
            measured_on="2030-01-01",
            subprocesses=["python", "git"],
            invocations=[
                {
                    **_committed()["invocations"][0],
                    "command": "python -m x --out /tmp/lane-inputs-scratch/out.json",
                    "env": ["UV_PROJECT_ENVIRONMENT=/tmp/lane-inputs-scratch/venv"],
                    "untracked_reads_dropped": 900,
                }
            ],
        )
        _write(tmp_path / "recorded", "w--j.yaml", ci)
        findings, notes = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == [] and notes == [], "when and where it was recorded is not a difference"

    def test_a_hash_that_is_not_the_live_jobs_is_a_finding(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed())
        _write(tmp_path / "recorded", "w--j.yaml", _committed(job_spec_sha256="b" * 64))
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert len(findings) == 1 and "job_spec_sha256" in findings[0]

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("command", "python -m y"),
            ("cwd", "."),
            ("exit_code", 1),
            ("env", []),
            ("scratch_inputs", {"out.json": "{}"}),
        ],
    )
    def test_an_invocation_that_differs_is_a_finding(self, tmp_path: Path, field: str, value: object) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed())
        changed = {**_committed()["invocations"][0], field: value}
        _write(tmp_path / "recorded", "w--j.yaml", _committed(invocations=[changed]))
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert len(findings) == 1 and "invocations[0]" in findings[0], findings

    def test_a_partial_manifest_recorded_in_full_is_a_finding_until_committed(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed(status="partial", partial_reason="r" * 50))
        _write(tmp_path / "recorded", "w--j.yaml", _committed())
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == ["w--j.yaml: status 'partial' committed, 'measured' recorded"]

    def test_a_lane_the_ci_run_did_not_record_is_a_finding_not_silence(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed())
        (tmp_path / "recorded").mkdir()
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert len(findings) == 1 and "recorded no manifest" in findings[0]

    def test_a_manifest_without_invocations_is_a_note_and_a_new_recording_is_a_finding(self, tmp_path: Path) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        _write(
            tmp_path / "committed",
            "w--changes.yaml",
            _empty_reads(workflows, empty_reads_reason="checkout and paths-filter only, nothing read"),
        )
        _write(tmp_path / "recorded", "b--guards.yaml", _committed(workflow="b.yml", job="guards"))
        findings, notes = recorder.compare_manifests(
            tmp_path / "committed", tmp_path / "recorded", workflow_dir=workflows
        )
        assert notes == ["w--changes.yaml: no invocation to replay — checkout and paths-filter only, nothing read"]
        assert findings == [
            "b--guards.yaml: recorded in CI and not committed — commit it (a delegation target's first manifest)"
        ]

    def test_the_cli_exits_red_and_says_how_to_commit_the_recording(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        _write(tmp_path / "committed", "w--j.yaml", _committed(reads=[]))
        _write(tmp_path / "recorded", "w--j.yaml", _committed())
        code = recorder.main(
            ["compare", str(tmp_path / "recorded"), "--committed-dir", str(tmp_path / "committed"), "--run-id", "42"]
        )
        out = capsys.readouterr().out
        assert code == recorder.EXIT_FINDINGS
        assert "gh run download 42 -n lane-inputs -D /tmp/lane-inputs-42" in out

    @pytest.mark.lane_inputs_drift
    def test_the_committed_tree_compared_with_itself_is_green(self) -> None:
        """`compare` of the committed tree against itself finds nothing.

        Since #1749 that holds only while the committed ``readers`` agree with the
        LIVE relevance filters (`stray_readers` reads the workflow), so a pull
        request that moves a filter could turn it red without a recording. It runs
        where the recording is made: lane-inputs.yml's `guard` job (#1794).
        """
        findings, _ = recorder.compare_manifests(recorder.MANIFEST_DIR, recorder.MANIFEST_DIR)
        assert findings == []


class TestReplay:
    def test_the_base_keeps_hand_written_fields_and_drops_measured_ones(self) -> None:
        committed = _committed(
            status="partial",
            partial_reason="r" * 50,
            accepted_gaps=[{"pattern": "x", "reason": "y" * 50}],
            unrecorded_invocations=[{"command": "z", "reason": "w" * 50}],
        )
        base = recorder._replay_base(committed)
        assert base["invocations"] == [] and base["reads"] == [] and base["subprocesses"] == []
        assert base["status"] == "measured" and "partial_reason" not in base
        assert base["accepted_gaps"] == committed["accepted_gaps"]
        assert base["unrecorded_invocations"] == committed["unrecorded_invocations"]
        assert base["gate"] == committed["gate"]

    def test_a_strace_invocation_replays_as_record_with_its_env_and_allow_failure(self, tmp_path: Path) -> None:
        invocation = {
            **_committed()["invocations"][0],
            "exit_code": 1,
            "allow_failure_reason": "exit 1 is the verdict, reached after every read of the gate",
        }
        argv = recorder.replay_argv(invocation, workflow="w.yml", job="j", out_dir=tmp_path)
        assert argv == [
            "record",
            "--workflow",
            "w.yml",
            "--job",
            "j",
            "--append",
            "--manifest-dir",
            str(tmp_path),
            "--cwd",
            "src/backend",
            "--env",
            "UV_PROJECT_ENVIRONMENT=/tmp/lane-inputs-scratch/venv",
            "--allow-failure",
            "exit 1 is the verdict, reached after every read of the gate",
            "--",
            "python",
            "-m",
            "x",
            "--out",
            "/tmp/lane-inputs-scratch/out.json",
        ]

    def test_a_derived_invocation_replays_as_derive_docker(self, tmp_path: Path) -> None:
        invocation = {
            "command": "derive-docker --context src/backend --dockerfile src/backend/Dockerfile",
            "cwd": ".",
            "recorder": "docker build context probe (FROM scratch, COPY . — …)",
            "copy_sources": ["."],
        }
        argv = recorder.replay_argv(invocation, workflow="w.yml", job="j", out_dir=tmp_path)
        assert argv[0] == "derive-docker"
        assert argv[-4:] == ["--context", "src/backend", "--dockerfile", "src/backend/Dockerfile"]

    def test_every_committed_manifest_can_be_turned_into_replay_commands(self, tmp_path: Path) -> None:
        """No invocation in the tree is in a shape the CI lane cannot replay."""
        replayed = 0
        for path in sorted(recorder.MANIFEST_DIR.glob("*.yaml")):
            manifest = recorder.load_manifest(path)
            for invocation in manifest.get("invocations") or []:
                recorder.replay_argv(invocation, workflow=manifest["workflow"], job=manifest["job"], out_dir=tmp_path)
                replayed += 1
        assert replayed >= 60, f"only {replayed} invocations — the sweep lost sight of something"

    def test_a_dry_run_writes_nothing(self, tmp_path: Path) -> None:
        code = recorder.main(
            ["replay", "--dry-run", "--out-dir", str(tmp_path / "out"), ".github/lane-inputs/side-services--libs.yaml"]
        )
        assert code == recorder.EXIT_OK
        assert not (tmp_path / "out").exists()

    def test_a_missing_program_refuses_the_lane_instead_of_narrowing_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(recorder.shutil, "which", lambda _program: None)
        code = recorder.main(
            ["replay", "--out-dir", str(tmp_path / "out"), ".github/lane-inputs/docker-lint-build--changes.yaml"]
        )
        assert code == recorder.EXIT_USAGE
        assert not (tmp_path / "out" / "docker-lint-build--changes.yaml").exists()


class TestBootstrap:
    def test_the_unrecorded_delegation_target_is_derived_from_its_own_run_line(self) -> None:
        invocations = recorder.bootstrap_invocations("backend-guards.yml", "guards")
        assert invocations == [
            {
                "command": (
                    "pytest tests/unit/api tests/unit/guards"
                    # The frontend and e2e-helper readers the lane names since #1741.
                    " tests/unit/test_seed_catalogue_page_size_check.py tests/unit/entrypoints"
                    " tests/unit/test_route_role_guards_check.py"
                    " tests/unit/domain/services/test_oauth_auto_link_claim.py"
                    " tests/unit/test_e2e_a11y_helpers.py tests/unit/test_e2e_seed_log_redaction.py"
                    " tests/unit/test_e2e_tc_id_scope.py tests/unit/test_gherkin_line_classification.py"
                    # The reach-probe reader backend.yml delegates to this lane (#2448).
                    " tests/unit/test_reach_garden_plan_helpers.py"
                    # The whole-checkout image inventory (#3060) and the frontend termination fixture.
                    " tests/unit/test_stale_image_upstreams_check.py"
                    # The `.github/` readers of #3295 and #3291 (lane-inputs run 49916369933).
                    " tests/unit/test_seed_nuclei_openapi_fixtures.py"
                    " tests/unit/test_untrusted_checkout_permissions_check.py"
                    " tests/contracts/test_plant_property_enum_sync.py"
                    " tests/contracts/test_dashboard_widgets_contract.py"
                    " tests/contracts/test_notification_channels_contract.py"
                    " tests/contracts/test_termination_options_fixture.py"
                    " tests/api/test_notification_act_role_gate.py"
                    " -q --max-skipped 0 -n auto --dist loadfile"
                ),
                "cwd": "src/backend",
                "env": ["KAMERPLANTER_MODE=full"],
            }
        ]

    def test_a_filtered_job_is_refused(self) -> None:
        with pytest.raises(recorder.LaneInputsError, match="decides its relevance with a filter"):
            recorder.bootstrap_invocations("backend-guards.yml", "integration")

    def test_the_plan_names_every_manifest_with_invocations_and_the_unrecorded_target(self) -> None:
        legs = recorder.plan_matrix()
        lanes = {leg["lane"] for leg in legs}
        expected = {
            f".github/lane-inputs/{path.name}"
            for path in recorder.MANIFEST_DIR.glob("*.yaml")
            if recorder.load_manifest(path).get("invocations")
        }
        assert expected <= lanes
        assert {leg["name"] for leg in legs} == {lane.rpartition("/")[2].removesuffix(".yaml") for lane in expected} | {
            leg["name"] for leg in legs if not leg["lane"].endswith(".yaml")
        }
        integration = next(leg for leg in legs if leg["name"] == "backend-guards--integration")
        assert integration["backend"]
        assert "arangodb" not in integration, "a database is the measured job's service, not a flag of the leg (#1683)"

    def test_held_commands_select_what_the_guards_rule_5_holds(self, guard: ModuleType) -> None:
        """The bootstrap derives invocations from the same commands rule 5 holds a manifest against."""
        compared = 0
        for workflow in guard.load_workflows(_REPO_ROOT / ".github"):
            if workflow.path.parent.name != "workflows":
                continue
            for job_id, job in workflow.jobs.items():
                if not isinstance(job, dict):
                    continue
                ours = [(tokens, cwd) for tokens, cwd, _env in recorder.held_commands(workflow.document, job_id)]
                theirs = [(tokens, cwd) for _spelling, tokens, cwd in guard.job_commands(workflow, job)]
                assert ours == theirs, f"{workflow.name}:{job_id}"
                compared += len(ours)
        assert compared >= 30, f"only {compared} held commands compared"


class TestALossySpellingIsRefused:
    def test_a_command_whose_quoting_was_lost_is_not_replayed(self, tmp_path: Path) -> None:
        """The `bash -c find … | wc -l` spelling replayed as a bare `find` over the checkout (462 reads, not 9)."""
        invocation = {**_committed()["invocations"][0], "command": "bash -c find tests -name '*.yaml' | wc -l"}
        with pytest.raises(recorder.LaneInputsError, match="quoting was lost"):
            recorder.replay_argv(invocation, workflow="w.yml", job="j", out_dir=tmp_path)

    def test_the_same_command_spelled_by_shlex_join_is(self, tmp_path: Path) -> None:
        invocation = {
            **_committed()["invocations"][0],
            "command": "bash -c 'find tests -name '\"'\"'*.yaml'\"'\"' | wc -l'",
        }
        argv = recorder.replay_argv(invocation, workflow="w.yml", job="j", out_dir=tmp_path)
        assert argv[argv.index("--") + 1 :] == ["bash", "-c", "find tests -name '*.yaml' | wc -l"]


class TestTheReplayReproducesTheJobsPath:
    """A job that puts its venv on PATH via $GITHUB_PATH is replayed with that PATH (#1683, first CI run)."""

    def test_the_side_services_venvs_are_read_from_the_workflow(self) -> None:
        _path, document = recorder.load_workflow("side-services.yml")
        assert recorder.job_path_additions(document, "libs") == ["src/libs/kp_vectordb/.venv/bin"]
        assert recorder.job_path_additions(document, "inference-service") == ["src/inference-service/.venv/bin"]

    def test_a_runner_temp_tool_dir_is_the_lanes_to_provide_not_the_replays(self) -> None:
        document = {"jobs": {"j": {"steps": [{"run": 'echo "$RUNNER_TEMP/bin" >> "$GITHUB_PATH"'}]}}}
        assert recorder.job_path_additions(document, "j") == []

    def test_another_spelling_is_refused_rather_than_silently_not_reproduced(self) -> None:
        document = {"jobs": {"j": {"steps": [{"run": "echo /opt/x/bin >> $GITHUB_PATH"}]}}}
        with pytest.raises(recorder.LaneInputsError, match="GITHUB_PATH"):
            recorder.job_path_additions(document, "j")

    def test_every_live_job_that_writes_github_path_is_understood(self) -> None:
        """No workflow writes $GITHUB_PATH in a spelling the replay would refuse."""
        for path in sorted(recorder.WORKFLOW_DIR.glob("*.yml")):
            _p, document = recorder.load_workflow(path.name)
            for job in document.get("jobs") or {}:
                recorder.job_path_additions(document, job)

    def test_the_replay_leaves_path_as_it_found_it(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(recorder.shutil, "which", lambda _program: None)
        before = recorder.os.environ.get("PATH")
        code = recorder.main(
            ["replay", "--out-dir", str(tmp_path / "out"), ".github/lane-inputs/side-services--libs.yaml"]
        )
        assert code == recorder.EXIT_USAGE
        assert recorder.os.environ.get("PATH") == before


class TestScratchInputs:
    """A stand-in for a file an earlier step produced is declared in the manifest, not assumed."""

    def test_a_scratch_input_replays_as_an_argument(self, tmp_path: Path) -> None:
        invocation = {
            **_committed()["invocations"][0],
            "scratch_inputs": {"out.json": '{"site": []}'},
        }
        argv = recorder.replay_argv(invocation, workflow="w.yml", job="j", out_dir=tmp_path)
        assert argv[argv.index("--scratch-input") + 1] == 'out.json={"site": []}'

    def test_a_stand_in_the_command_does_not_name_is_refused(self) -> None:
        with pytest.raises(recorder.LaneInputsError, match="not a path the invocation names"):
            recorder._scratch_inputs(["other.json={}"], ["python", "x.py", "/tmp/lane-inputs-scratch/in.json"])

    def test_a_path_is_not_a_basename(self) -> None:
        with pytest.raises(recorder.LaneInputsError, match="BASENAME=CONTENT"):
            recorder._scratch_inputs(["a/b.json={}"], ["python", "/tmp/lane-inputs-scratch/a/b.json"])

    def test_a_workstation_scratch_path_names_the_same_input(self) -> None:
        command = ["python3", "gate.py", "/tmp/claude-1000/x/scratchpad/zap-empty.json"]
        assert recorder._scratch_inputs(["zap-empty.json={}"], command) == {"zap-empty.json": "{}"}

    def test_the_committed_zap_manifest_declares_its_report_stand_in(self) -> None:
        manifest = recorder.load_manifest(recorder.MANIFEST_DIR / "security-zap-postmerge--zap-scan.yaml")
        gates = [i for i in manifest["invocations"] if "zap_gate.py" in i["command"]]
        assert gates and all(i.get("scratch_inputs", {}).get("zap-empty.json") for i in gates)


# ------------------------------------------------ per-leg replay timeout (#1683)


class TestThePlanSizesEachLegsTimeoutFromItsMeasuredReplay:
    """`plan` turns a manifest's measured `replay_seconds` into the leg's step timeout.

    Asserted through ``plan_matrix`` — the function ``plan --github-output``
    serialises into the matrix the ``record`` job reads — over a planted
    manifest directory, so the arithmetic is reached the way production reaches it.
    The planted manifests name a REAL job with its live hash: a measurement of a
    job that changed since (or does not exist) is no measurement (#1683).
    """

    @pytest.mark.parametrize(
        ("seconds", "minutes"),
        [
            (1, 10),  # a docker-derived leg: the floor, not 1 minute
            (200, 10),  # 3 × 200 s = 10 min exactly
            (201, 11),  # rounded UP: a bound rounded down is tighter than the rule
            (394, 20),  # backend-guards--integration, slowest of five runs on 2026-09-24
            (1756, 88),  # backend--coverage, slowest successful leg measured on 2026-09-24
            (1800, 90),
            (1801, 90),  # capped at the job-level bound
            (5400, 90),
        ],
    )
    def test_three_times_the_recorded_duration_between_floor_and_cap(
        self, tmp_path: Path, seconds: int, minutes: int
    ) -> None:
        _write(tmp_path, "w--j.yaml", _measured_live(replay_seconds=seconds))
        (leg,) = recorder.plan_matrix(tmp_path)
        assert leg["timeout_minutes"] == minutes

    @pytest.mark.parametrize("value", [None, 0, -5, "600", True, 12.5, 5401])
    def test_a_leg_without_a_usable_measurement_gets_the_job_level_bound(self, tmp_path: Path, value: object) -> None:
        manifest = _unmeasured(**_LIVE_JOB) if value is None else _measured_live(replay_seconds=value)
        _write(tmp_path, "w--j.yaml", manifest)
        (leg,) = recorder.plan_matrix(tmp_path)
        assert leg["timeout_minutes"] == recorder.TIMEOUT_CAP_MINUTES == 90

    def test_a_bootstrap_leg_has_never_been_measured_and_gets_the_job_level_bound(self, tmp_path: Path) -> None:
        _write(
            tmp_path,
            "w--j.yaml",
            _measured_live(
                replay_seconds=60,
                accepted_gaps=[{"pattern": "x", "reason": "r" * 50, "covered_by": "backend-guards.yml/guards"}],
            ),
        )
        legs = {leg["name"]: leg for leg in recorder.plan_matrix(tmp_path)}
        assert legs["w--j"]["timeout_minutes"] == 10
        assert legs["backend-guards--guards"]["timeout_minutes"] == recorder.TIMEOUT_CAP_MINUTES

    def test_a_leg_whose_job_changed_since_its_measurement_gets_the_job_level_bound(self, tmp_path: Path) -> None:
        """Runs 37298982533 / 38241685935: 474 s measured, then the job gained a service; replays cut off at 24 min."""
        _write(tmp_path, "w--j.yaml", _measured_live(replay_seconds=474, job_spec_sha256="b" * 64))
        (leg,) = recorder.plan_matrix(tmp_path)
        assert leg["timeout_minutes"] == recorder.TIMEOUT_CAP_MINUTES

    def test_the_same_measurement_of_the_unchanged_job_keeps_its_bound(self, tmp_path: Path) -> None:
        """The counterpart: only the hash differs between this test and the one above."""
        _write(tmp_path, "w--j.yaml", _measured_live(replay_seconds=474))
        (leg,) = recorder.plan_matrix(tmp_path)
        assert leg["timeout_minutes"] == 24

    def test_a_leg_whose_job_does_not_resolve_gets_the_job_level_bound(self, tmp_path: Path) -> None:
        _write(tmp_path, "w--j.yaml", _committed(replay_seconds=474))
        (leg,) = recorder.plan_matrix(tmp_path)
        assert leg["timeout_minutes"] == recorder.TIMEOUT_CAP_MINUTES

    def test_the_cap_is_the_record_jobs_own_bound_and_the_replay_step_reads_the_leg(self) -> None:
        """The cap equals the job-level `timeout-minutes`, and the replay step is bounded by the matrix value."""
        _path, document = recorder.load_workflow("lane-inputs.yml")
        record = document["jobs"]["record"]
        assert record["timeout-minutes"] == recorder.TIMEOUT_CAP_MINUTES
        (replay,) = [step for step in record["steps"] if "lane_inputs.py replay" in str(step.get("run", ""))]
        assert replay.get("timeout-minutes") == "${{ matrix.timeout_minutes }}"


class TestTheReplayMeasuresItsOwnDuration:
    """`replay` writes `replay_seconds` — the wall clock of the step the timeout bounds — into its manifest."""

    def test_the_replayed_manifest_carries_the_measured_seconds_rounded_up(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Only the tracer is doubled: `replay` → `main(record …)` → `command_record` run as in CI.
        monkeypatch.setattr(
            recorder,
            "run_traced",
            lambda command, *, cwd, env: recorder.Trace(files={str(recorder.REPO_ROOT / "scripts/ci/lane_inputs.py")}),
        )
        clock = iter([1000.0, 1242.2])
        monkeypatch.setattr(recorder.time, "monotonic", lambda: next(clock))
        out = tmp_path / "out"
        planted = _planted_replay_manifest(
            tmp_path / "committed",
            "plan",
            ["python3 scripts/ci/lane_inputs.py plan --github-output /tmp/lane-inputs-scratch/github_output"],
        )
        code = recorder.main(["replay", "--out-dir", str(out), str(planted)])
        assert code == recorder.EXIT_OK
        manifest = recorder.load_manifest(out / "lane-inputs--plan.yaml")
        assert manifest["replay_seconds"] == 243
        assert manifest["reads"] == ["scripts/ci/lane_inputs.py"]
        assert manifest["schema"] == recorder.SCHEMA

    def test_a_replay_does_not_carry_the_committed_duration_over(self) -> None:
        assert "replay_seconds" not in recorder._replay_base(_committed(replay_seconds=600))

    def test_a_workstation_record_drops_a_duration_that_no_longer_describes_the_invocations(self) -> None:
        manifest = _committed(replay_seconds=600)
        recorder._merge_into(manifest, invocation={"command": "pytest"}, reads=set(), execs=[])
        assert "replay_seconds" not in manifest


class TestCompareDoesNotTreatTheDurationAsDrift:
    def test_a_different_duration_is_no_finding(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed(replay_seconds=100))
        _write(tmp_path / "recorded", "w--j.yaml", _committed(replay_seconds=900))
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == [], "wall-clock time varies run to run; it sizes a bound, it is not a read"


class TestCompareHoldsTheDurationsPresence:
    """The value is not compared; its absence where a replay happened is a finding (#1683 per-leg timeout)."""

    def test_a_committed_manifest_with_invocations_and_no_duration_is_a_finding(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _unmeasured())
        _write(tmp_path / "recorded", "w--j.yaml", _committed())
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == [
            "w--j.yaml: the committed manifest has no `replay_seconds`, so `plan` gives its leg the job-level "
            "90-minute bound — commit the CI recording"
        ]

    def test_a_recording_without_a_duration_is_a_finding_against_the_recorder(self, tmp_path: Path) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed())
        _write(tmp_path / "recorded", "w--j.yaml", _unmeasured())
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == ["w--j.yaml: the CI recording has no `replay_seconds` — the replay did not measure itself"]

    @pytest.mark.parametrize("value", [0, 5401, "600", True, 12.5])
    def test_a_hand_edited_duration_is_a_finding(self, tmp_path: Path, value: object) -> None:
        _write(tmp_path / "committed", "w--j.yaml", _committed(replay_seconds=value))
        _write(tmp_path / "recorded", "w--j.yaml", _committed())
        (finding,) = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")[0]
        assert "is not a whole number of seconds between 1 and 5400" in finding

    def test_a_manifest_without_invocations_needs_none(self, tmp_path: Path) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        _write(tmp_path / "committed", "w--changes.yaml", _empty_reads(workflows))
        (tmp_path / "recorded").mkdir()
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded", workflow_dir=workflows)
        assert findings == []


# ------------------------------------ #1683: the job hash ignores action pins


#: `github/codeql-action/upload-sarif` before #1734 (v4.38.1). The pin the job carries *now* is
#: read from the job (`_live_codeql_pin`): every Renovate bump moves it, and a copy of it in this
#: file went stale with the next one (the test then failed on `develop` itself).
_CODEQL_BEFORE_1734 = "github/codeql-action/upload-sarif@1c5b675653bb5c22dbe9b12b556ec555138e09fd"
_CODEQL_PIN = re.compile(r"github/codeql-action/upload-sarif@[0-9a-f]{40}")


def _report_findings_job() -> dict:
    """The live `report-findings` job of security-nuclei-postmerge.yml, the job #1734's bump staled."""
    _path, document = recorder.load_workflow("security-nuclei-postmerge.yml")
    return document["jobs"]["report-findings"]


def _live_codeql_pin(job: dict) -> str:
    """The `upload-sarif` reference the job carries today, whatever Renovate bumped it to."""
    found = sorted({m.group(0) for m in _CODEQL_PIN.finditer(str(job))})
    assert len(found) == 1, f"expected exactly one upload-sarif pin in report-findings, found {found}"
    return found[0]


def _with_uses(job: dict, old: str, new: str) -> dict:
    job = dict(job)
    job["steps"] = [
        {**step, "uses": step["uses"].replace(old, new)} if isinstance(step.get("uses"), str) else step
        for step in job["steps"]
    ]
    return job


class TestAnActionPinIsNotPartOfTheJobSpec:
    """A Renovate action bump changes no command the job runs and no file the recorder measures (#1683).

    #1734 moved `github/codeql-action/upload-sarif` from v4.38.1 to v4.38.2 in
    `report-findings`; the old hash went from 5e1a2241d031 to 2795890740be and
    the next unrelated backend PR inherited a red freshness guard. The recorder
    never replays an action (it replays `run:` commands), so an action's ref
    cannot be an input of the recorded read set. Asserted over the real job, for
    the recorder's hash and the guard's, which must stay the same function.
    """

    def test_the_1734_bump_leaves_the_hash_unchanged(self, guard: ModuleType) -> None:
        live = _report_findings_job()
        pin = _live_codeql_pin(live)
        assert pin != _CODEQL_BEFORE_1734, "the live job carries the pre-#1734 pin, so the bump pinned here is gone"
        before = _with_uses(live, pin, _CODEQL_BEFORE_1734)
        assert recorder.hash_job_spec(before) == recorder.hash_job_spec(live)
        assert guard.job_spec_hash(before) == guard.job_spec_hash(live)

    def test_a_branch_or_tag_ref_is_a_pin_too(self) -> None:
        live = _report_findings_job()
        by_ref = _with_uses(live, _live_codeql_pin(live), "github/codeql-action/upload-sarif@v4")
        assert recorder.hash_job_spec(by_ref) == recorder.hash_job_spec(live)

    @pytest.mark.parametrize(
        "change",
        [
            "run",  # a command the job runs
            "with",  # an input the action is given
            "name",  # a different action altogether
            "env",
            "working-directory",
        ],
    )
    def test_everything_else_about_a_step_is_still_in_the_hash(self, guard: ModuleType, change: str) -> None:
        live = _report_findings_job()
        steps = list(live["steps"])
        index = next(i for i, step in enumerate(steps) if "codeql-action" in str(step.get("uses", "")))
        step = dict(steps[index])
        if change == "run":
            # report-findings runs no `run:` step; the plan job of lane-inputs.yml does.
            _path, document = recorder.load_workflow("lane-inputs.yml")
            live = document["jobs"]["plan"]
            steps = list(live["steps"])
            index = next(i for i, s in enumerate(steps) if isinstance(s.get("run"), str))
            step = {**steps[index], "run": steps[index]["run"] + "\necho changed"}
        elif change == "with":
            step["with"] = {**(step.get("with") or {}), "category": "changed"}
        elif change == "name":
            step["uses"] = step["uses"].replace("github/codeql-action/upload-sarif", "github/codeql-action/analyze")
        elif change == "env":
            step["env"] = {**(step.get("env") or {}), "CHANGED": "1"}
        else:
            step["working-directory"] = "src/changed"
        steps[index] = step
        changed = {**live, "steps": steps}
        assert recorder.hash_job_spec(changed) != recorder.hash_job_spec(live)
        assert guard.job_spec_hash(changed) == recorder.hash_job_spec(changed)

    def test_a_reusable_workflow_call_is_normalised_the_same_way(self, guard: ModuleType) -> None:
        call = {"uses": "nolte/gh-plumbing/.github/workflows/x.yml@" + "a" * 40, "with": {"k": "v"}}
        bumped = {**call, "uses": "nolte/gh-plumbing/.github/workflows/x.yml@" + "b" * 40}
        local = {"uses": "./.github/workflows/x.yml", "with": {"k": "v"}}
        assert recorder.hash_job_spec(call) == recorder.hash_job_spec(bumped) == guard.job_spec_hash(bumped)
        assert recorder.hash_job_spec(local) != recorder.hash_job_spec(call), "the called workflow's name counts"


# ------------------------------- #1683: the job hash ignores env image pins


#: Two digests no real image carries, for a planted bump.
_OTHER_DIGEST = "sha256:" + "1" * 64
_THIRD_DIGEST = "sha256:" + "2" * 64

#: The real jobs whose `env:` carries a digest-pinned image Renovate bumps (operator decision 2026-10-12).
_PINNED_ENV = [
    ("security-zap-postmerge.yml", "zap-scan", "ZAP_IMAGE"),
    ("security-zap-postmerge.yml", "zap-scan", "CURL_IMAGE"),
    ("docker-lint-build.yml", "changes", "HADOLINT_IMAGE"),
]


def _live_job(workflow: str, job: str) -> dict:
    _path, document = recorder.load_workflow(workflow)
    return document["jobs"][job]


def _live_pin(job: dict, key: str) -> tuple[str, str, str]:
    """``(name, tag, digest)`` of the job's live pin — read, never copied, so the next Renovate bump keeps it true."""
    value = job["env"][key]
    reference, _, digest = value.partition("@")
    name, _, tag = reference.rpartition(":")
    assert digest.startswith("sha256:") and name and tag, f"{key}={value!r} is no longer <name>:<tag>@sha256:<digest>"
    return name, tag, digest


def _with_env(job: dict, key: str, value: str) -> dict:
    return {**job, "env": {**job["env"], key: value}}


class TestAnEnvImagePinIsNotPartOfTheJobSpec:
    """A Renovate bump of an image pinned in a job's `env:` stales no manifest (#1683, operator decision 2026-10-12).

    The `uses:` precedent (#1747) drops an action's whole ref — a tag (`@v4`) as
    well as a SHA — and keeps its name. An env image pin is reduced the same
    way: tag and digest go, the repository name stays. The tag is not kept,
    because Renovate moves `ZAP_IMAGE`'s tag (`20261008-stable`) with its
    digest; keeping it would leave every such bump a weekly bot PR.
    """

    @pytest.mark.parametrize(("workflow", "job_id", "key"), _PINNED_ENV)
    def test_a_digest_only_bump_keeps_the_hash(self, guard: ModuleType, workflow: str, job_id: str, key: str) -> None:
        live = _live_job(workflow, job_id)
        name, tag, digest = _live_pin(live, key)
        bumped = _with_env(live, key, f"{name}:{tag}@{_OTHER_DIGEST}")
        assert digest != _OTHER_DIGEST
        assert recorder.hash_job_spec(bumped) == recorder.hash_job_spec(live)
        assert guard.job_spec_hash(bumped) == guard.job_spec_hash(live) == recorder.hash_job_spec(live)

    @pytest.mark.parametrize(("workflow", "job_id", "key"), _PINNED_ENV)
    def test_a_tag_and_digest_bump_keeps_the_hash(
        self, guard: ModuleType, workflow: str, job_id: str, key: str
    ) -> None:
        live = _live_job(workflow, job_id)
        name, _tag, _digest = _live_pin(live, key)
        bumped = _with_env(live, key, f"{name}:99.0.0-renovate@{_OTHER_DIGEST}")
        assert recorder.hash_job_spec(bumped) == recorder.hash_job_spec(live)
        assert guard.job_spec_hash(bumped) == recorder.hash_job_spec(live)

    def test_a_pin_in_a_step_env_is_normalised_too(self, guard: ModuleType) -> None:
        job = {"steps": [{"run": 'docker run "$IMG"', "env": {"IMG": f"ghcr.io/o/r:1@{_OTHER_DIGEST}"}}]}
        bumped = {"steps": [{"run": 'docker run "$IMG"', "env": {"IMG": f"ghcr.io/o/r:2@{_THIRD_DIGEST}"}}]}
        assert recorder.hash_job_spec(job) == recorder.hash_job_spec(bumped) == guard.job_spec_hash(bumped)

    @pytest.mark.parametrize(
        "change",
        [
            "image-name",  # another image is another job
            "unpinned",  # dropping the digest pin is a real change
            "other-env",  # any other env value
            "new-env",
            "run",
            "runs-on",
        ],
    )
    def test_every_other_job_byte_still_changes_the_hash(self, guard: ModuleType, change: str) -> None:
        live = _live_job("security-zap-postmerge.yml", "zap-scan")
        name, tag, digest = _live_pin(live, "ZAP_IMAGE")
        if change == "image-name":
            changed = _with_env(live, "ZAP_IMAGE", f"{name}-fork:{tag}@{digest}")
        elif change == "unpinned":
            changed = _with_env(live, "ZAP_IMAGE", f"{name}:{tag}")
        elif change == "other-env":
            # a step's env value that is not an image pin (`COMPOSE_PROJECT_NAME` of the tear-down step)
            steps = list(live["steps"])
            index, key = next(
                (i, k)
                for i, step in enumerate(steps)
                for k, v in (step.get("env") or {}).items()
                if recorder.image_pin_name(str(v)) is None and "${{" not in str(v)
            )
            steps[index] = {**steps[index], "env": {**steps[index]["env"], key: steps[index]["env"][key] + "-x"}}
            changed = {**live, "steps": steps}
        elif change == "new-env":
            changed = _with_env(live, "LANE_INPUTS_PROBE", "1")
        elif change == "run":
            steps = list(live["steps"])
            index = next(i for i, step in enumerate(steps) if isinstance(step.get("run"), str))
            steps[index] = {**steps[index], "run": steps[index]["run"] + "\necho changed"}
            changed = {**live, "steps": steps}
        else:
            changed = {**live, "runs-on": "ubuntu-changed"}
        assert recorder.hash_job_spec(changed) != recorder.hash_job_spec(live)
        assert guard.job_spec_hash(changed) == recorder.hash_job_spec(changed)

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("ghcr.io/zaproxy/zaproxy:20261008-stable@" + "sha256:" + "a" * 64, "ghcr.io/zaproxy/zaproxy@<pinned>"),
            ("arangodb@" + "sha256:" + "a" * 64, "arangodb@<pinned>"),
            ("localhost:5000/team/img:1.2@" + "sha256:" + "a" * 64, "localhost:5000/team/img@<pinned>"),
            ("localhost:5000/team/img@" + "sha256:" + "a" * 64, "localhost:5000/team/img@<pinned>"),
            ("curlimages/curl:8.22.0", None),  # a tag alone is not a digest pin: it stays as written
            ("img@sha256:" + "a" * 63, None),  # not a digest
            ("docker run img@sha256:" + "a" * 64, None),  # a command line, not one reference
            ("a:b:c@sha256:" + "a" * 64, None),
            ("${{ env.X }}@sha256:" + "a" * 64, None),
            ("localhost", None),
        ],
    )
    def test_what_counts_as_a_pin_is_the_same_in_both_files(
        self, guard: ModuleType, value: str, expected: str | None
    ) -> None:
        assert recorder.image_pin_name(value) == expected
        assert guard._image_pin_name(value) == (value if expected is None else expected)


class TestCompareDoesNotTreatAnEnvImagePinBumpAsDrift:
    """The replay hands the leg the LIVE pin and the recording writes it down; `compare` normalises it (#1683)."""

    @staticmethod
    def _with_invocation_env(entries: list[str]) -> dict:
        manifest = _committed()
        manifest["invocations"] = [{**manifest["invocations"][0], "env": entries}]
        return manifest

    def test_a_digest_bump_in_the_recorded_env_is_no_finding(self, tmp_path: Path) -> None:
        committed = self._with_invocation_env([f"ZAP_IMAGE=ghcr.io/zaproxy/zaproxy:1@{_OTHER_DIGEST}", "A=1"])
        recorded = self._with_invocation_env([f"ZAP_IMAGE=ghcr.io/zaproxy/zaproxy:2@{_THIRD_DIGEST}", "A=1"])
        _write(tmp_path / "committed", "w--j.yaml", committed)
        _write(tmp_path / "recorded", "w--j.yaml", recorded)
        findings, _ = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")
        assert findings == []

    @pytest.mark.parametrize(
        "recorded_env",
        [
            [f"ZAP_IMAGE=ghcr.io/zaproxy/other:2@{_THIRD_DIGEST}", "A=1"],  # another image
            ["ZAP_IMAGE=ghcr.io/zaproxy/zaproxy:2", "A=1"],  # no longer pinned
            [f"ZAP_IMAGE=ghcr.io/zaproxy/zaproxy:1@{_OTHER_DIGEST}", "A=2"],  # another value elsewhere
        ],
    )
    def test_any_other_env_change_is_still_a_finding(self, tmp_path: Path, recorded_env: list[str]) -> None:
        committed = self._with_invocation_env([f"ZAP_IMAGE=ghcr.io/zaproxy/zaproxy:1@{_OTHER_DIGEST}", "A=1"])
        _write(tmp_path / "committed", "w--j.yaml", committed)
        _write(tmp_path / "recorded", "w--j.yaml", self._with_invocation_env(recorded_env))
        (finding,) = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded")[0]
        assert finding.startswith("w--j.yaml: invocations[0] committed ")

    def test_the_replay_still_hands_the_leg_the_live_pin(self) -> None:
        live = f"ghcr.io/o/r:2@{_THIRD_DIGEST}"
        document = {"jobs": {"j": {"env": {"IMG": live}, "steps": [{"run": "task test"}]}}}
        invocation = {"command": "task test", "cwd": ".", "env": [f"IMG=ghcr.io/o/r:1@{_OTHER_DIGEST}"]}
        env, _unresolved = recorder.replay_env(document, "j", invocation)
        assert env == [f"IMG={live}"], "the normalisation is for the hash and compare only, never for what runs"


# ------------------------ #1683: a replay does not run the guard against itself


class TestTheReplayDoesNotRunTheManifestGuardAgainstTheManifestsItReplaces:
    """The unit-suite legs replay `pytest tests/unit/`, which contains the manifest guard.

    That guard holds the COMMITTED manifests against the live tree — the very
    manifests the replay is producing successors for. A change to a recorded
    job staled one of them, the guard failed inside backend--lint-test and
    backend--coverage, their legs recorded nothing, and every such change cost
    two recordings (#1683, 2026-09-24). The replay deselects that one file;
    the real CI lanes still run it.
    """

    def test_every_replayed_invocation_runs_with_the_guard_deselected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[str] = []

        def fake_trace(command: list[str], *, cwd: Path, env: dict[str, str]) -> object:
            seen.append(env.get("PYTEST_ADDOPTS", ""))
            return recorder.Trace(files={str(recorder.REPO_ROOT / "scripts/ci/lane_inputs.py")})

        monkeypatch.setattr(recorder, "run_traced", fake_trace)
        monkeypatch.setenv("PYTEST_ADDOPTS", "-p no:randomly")
        planted = _planted_replay_manifest(
            tmp_path / "committed",
            "record",
            [
                "python3 scripts/ci/lane_inputs.py replay --dry-run --out-dir /tmp/lane-inputs-scratch/recorded "
                ".github/lane-inputs/side-services--libs.yaml",
                "python3 scripts/ci/lane_inputs.py replay --dry-run --out-dir /tmp/lane-inputs-scratch/recorded "
                "backend-guards.yml/guards",
            ],
        )
        code = recorder.main(["replay", "--out-dir", str(tmp_path / "out"), str(planted)])
        assert code == recorder.EXIT_OK
        assert len(seen) == 2
        assert all(
            value == "-p no:randomly --deselect tests/unit/guards/test_lane_filters_cover_measured_inputs.py"
            for value in seen
        ), seen
        assert recorder.os.environ["PYTEST_ADDOPTS"] == "-p no:randomly", "the replay restores the environment"

    def test_the_deselected_node_id_is_the_guards_own_file(self) -> None:
        backend = recorder.REPO_ROOT / "src" / "backend"
        assert (backend / recorder.REPLAY_DESELECTED_GUARD).is_file()
        assert (backend / "pyproject.toml").is_file(), "node ids are relative to src/backend, pytest's rootdir"

    def test_the_real_lanes_do_not_deselect_it(self) -> None:
        """No workflow step and no Taskfile command leaves the guard out; only the replay's environment does."""
        guard_file = recorder.REPLAY_DESELECTED_GUARD.rpartition("/")[2]
        sources = [*sorted(recorder.WORKFLOW_DIR.glob("*.yml")), recorder.REPO_ROOT / ".taskfiles" / "backend.yaml"]
        for path in sources:
            for line in path.read_text().splitlines():
                if guard_file in line:
                    assert not any(flag in line for flag in ("--deselect", "--ignore", "PYTEST_ADDOPTS")), (
                        f"{path.name}: {line.strip()}"
                    )


# ------------------------- #1683: only a read outside the filter is drift


_ON_PATHS_WORKFLOW = """\
on:
  pull_request:
    paths:
      - 'src/backend/**'
      - '!src/backend/docs/**'
jobs:
  j:
    runs-on: ubuntu-latest
    steps:
      - run: pytest
"""

_STEP_FILTER_WORKFLOW = """\
on:
  pull_request:
jobs:
  changes:
    runs-on: ubuntu-latest
    steps:
      - uses: dorny/paths-filter@0000000000000000000000000000000000000000
        with:
          filters: |
            backend:
              - 'src/backend/**'
            frontend:
              - 'src/frontend/**'
  j:
    runs-on: ubuntu-latest
    steps:
      - run: pytest
"""


class TestCompareCountsOnlyReadsOutsideTheFilterAsDrift:
    """`compare` over a planted workflow: a new read the filter selects is no finding, one it does not select is.

    The filter is the live one of the manifest's workflow — ``on:`` paths or the
    paths-filter names in ``gate.filter`` — decided by the matcher the guard
    uses (pinned by ``test_the_matcher_agrees_with_the_guards_over_the_committed_reads``).
    """

    def _compare(self, tmp_path: Path, committed: dict, recorded: dict, workflow: str = _ON_PATHS_WORKFLOW) -> tuple:
        (tmp_path / "workflows").mkdir(exist_ok=True)
        (tmp_path / "workflows" / "w.yml").write_text(workflow)
        _write(tmp_path / "committed", "w--j.yaml", committed)
        _write(tmp_path / "recorded", "w--j.yaml", recorded)
        return recorder.compare_manifests(
            tmp_path / "committed", tmp_path / "recorded", workflow_dir=tmp_path / "workflows"
        )

    def test_a_new_read_inside_the_filter_is_not_drift(self, tmp_path: Path) -> None:
        """The #1683 churn: a pull request adding a file the job reads, under a path that already runs it."""
        findings, notes = self._compare(
            tmp_path,
            _committed(reads=["src/backend/a.py"]),
            _committed(reads=["src/backend/a.py", "src/backend/new.py", "src/backend/tests/"]),
        )
        assert findings == []
        assert notes == ["w--j.yaml: 2 new read(s) inside the relevance filter (not drift)"]

    def test_a_new_read_outside_the_filter_is_drift_naming_the_path(self, tmp_path: Path) -> None:
        findings, _ = self._compare(
            tmp_path,
            _committed(reads=["src/backend/a.py"]),
            _committed(reads=["src/backend/a.py", "renovate.json5", "src/backend/docs/x.md"]),
        )
        assert len(findings) == 1
        assert "2 path(s) the job's relevance filter does not select" in findings[0]
        assert "renovate.json5 (the on:-level paths filter)" in findings[0]
        assert "src/backend/docs/x.md" in findings[0], "a negated pattern takes a path back out"

    def test_a_listing_is_held_as_a_file_added_inside_it(self, tmp_path: Path) -> None:
        findings, _ = self._compare(
            tmp_path, _committed(reads=["src/backend/a.py"]), _committed(reads=["src/backend/a.py", "./"])
        )
        assert len(findings) == 1 and "./ (the on:-level paths filter)" in findings[0]

    def test_the_paths_filter_named_in_gate_filter_is_the_one_held(self, tmp_path: Path) -> None:
        gate = {"kind": "paths-filter", "filter": "backend"}
        findings, _ = self._compare(
            tmp_path,
            _committed(gate=gate, reads=["src/backend/a.py"]),
            _committed(gate=gate, reads=["src/backend/a.py", "src/backend/b.py", "src/frontend/c.ts"]),
            workflow=_STEP_FILTER_WORKFLOW,
        )
        assert len(findings) == 1 and "src/frontend/c.ts (the paths-filter)" in findings[0], findings

    def test_a_new_read_an_accepted_gap_already_accepts_is_not_drift(self, tmp_path: Path) -> None:
        gaps = [{"pattern": "renovate.json5", "reason": "r" * 50}]
        findings, _ = self._compare(
            tmp_path,
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "renovate.json5"]),
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "renovate.json5", "renovate.json5"]),
        )
        assert findings == []
        gaps = [{"pattern": "docs/**", "reason": "r" * 50}]
        findings, _ = self._compare(
            tmp_path,
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py"]),
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/new.md"]),
        )
        assert findings == []

    def test_a_gap_delegated_to_a_lane_that_did_not_read_the_new_path_is_drift(self, tmp_path: Path) -> None:
        gaps = [{"pattern": "docs/**", "reason": "r" * 50, "covered_by": "g.yml/guards"}]
        (tmp_path / "workflows").mkdir()
        (tmp_path / "workflows" / "g.yml").write_text("on: [pull_request]\njobs:\n  guards:\n    steps: []\n")
        _write(tmp_path / "committed", "g--guards.yaml", _committed(workflow="g.yml", job="guards", reads=["x"]))
        _write(tmp_path / "recorded", "g--guards.yaml", _committed(workflow="g.yml", job="guards", reads=["x"]))
        findings, _ = self._compare(
            tmp_path,
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py"]),
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/new.md"]),
        )
        assert findings == [
            "w--j.yaml: 1 new read(s) fall under an accepted gap whose covered_by lane did not read them in this "
            "run: docs/new.md (covered_by g.yml/guards)"
        ]
        _write(
            tmp_path / "recorded", "g--guards.yaml", _committed(workflow="g.yml", job="guards", reads=["docs/new.md"])
        )
        findings, _ = self._compare(
            tmp_path,
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py"]),
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/new.md"]),
        )
        assert findings == []

    def test_a_committed_read_the_run_did_not_make_is_a_note(self, tmp_path: Path) -> None:
        findings, notes = self._compare(
            tmp_path, _committed(reads=["src/backend/a.py", "renovate.json5"]), _committed(reads=["src/backend/a.py"])
        )
        assert findings == []
        assert notes == ["w--j.yaml: 1 committed read(s) not made in this run (not drift)"]

    def test_a_recording_that_read_nothing_is_a_finding(self, tmp_path: Path) -> None:
        findings, _ = self._compare(tmp_path, _committed(), _committed(reads=[]))
        assert findings == ["w--j.yaml: the CI recording read nothing at all — the instrument measured nothing"]

    def test_the_matcher_agrees_with_the_guards_over_the_committed_reads(self, guard: ModuleType) -> None:
        """A deterministic seventh of all committed reads, against every filtered manifest's filter, both matchers."""
        import dataclasses

        real = guard.sweep(guard._DOT_GITHUB, guard._MANIFEST_DIR)
        # Every 7th distinct read (deterministic; ~2k of ~15k) keeps this under a few seconds while
        # still reaching every top-level area, plus the root listing and a path no filter selects.
        every_read = sorted({read for m in real.manifests for read in m.reads})
        candidates = sorted(set(every_read[::7]) | {"./", "renovate.json5"})
        compared = disagreements = 0
        for m in real.manifests:
            wf = real.workflow(m.workflow)
            if wf is None or m.gate_kind == "unfiltered":
                continue
            theirs = set(guard.uncovered_reads(real, dataclasses.replace(m, reads=tuple(candidates))))
            ours_filter = recorder.relevance_filter(wf.document, recorder.load_manifest(m.path))
            ours = {read for read in candidates if ours_filter.rejects(read)}
            disagreements += len(ours ^ theirs)
            compared += len(candidates)
            assert ours == theirs, f"{m.path.name}: {sorted(ours ^ theirs)[:5]}"
        assert compared >= 10000 and disagreements == 0, compared


class TestACoveringLaneThatStopsReadingADelegatedPathIsDrift:
    """Review of #1747: a `covered_by` lane dropping a delegated read must not pass as a note.

    The guard's delegation rule holds the delegating manifest's gap hits against
    the covering lane's COMMITTED reads. A covering lane that stops reading one
    of them would keep the stale committed read and the guard green — the
    delegation assumed, not measured (B1 of the #1682 review).
    """

    def _tree(self, tmp_path: Path, covering_recorded: list[str]) -> tuple:
        (tmp_path / "workflows").mkdir()
        (tmp_path / "workflows" / "w.yml").write_text(_ON_PATHS_WORKFLOW)
        (tmp_path / "workflows" / "g.yml").write_text("on: [pull_request]\njobs:\n  guards:\n    steps: []\n")
        gaps = [{"pattern": "docs/**", "reason": "r" * 50, "covered_by": "g.yml/guards"}]
        delegating = _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/a.md"])
        covering = _committed(workflow="g.yml", job="guards", gate={"kind": "unfiltered"}, reads=["docs/a.md", "x"])
        for side in ("committed", "recorded"):
            _write(tmp_path / side, "w--j.yaml", delegating)
        _write(tmp_path / "committed", "g--guards.yaml", covering)
        _write(tmp_path / "recorded", "g--guards.yaml", {**covering, "reads": covering_recorded})
        return recorder.compare_manifests(
            tmp_path / "committed", tmp_path / "recorded", workflow_dir=tmp_path / "workflows"
        )

    def test_a_dropped_delegated_read_is_a_finding(self, tmp_path: Path) -> None:
        findings, _ = self._tree(tmp_path, ["x"])
        assert findings == [
            "g--guards.yaml: the CI run no longer reads 1 path(s) other lanes delegate to it through covered_by: "
            "docs/a.md (w--j.yaml)"
        ]

    def test_a_dropped_read_nobody_delegates_is_a_note(self, tmp_path: Path) -> None:
        findings, notes = self._tree(tmp_path, ["docs/a.md"])
        assert findings == []
        assert "g--guards.yaml: 1 committed read(s) not made in this run (not drift)" in notes


# ------------------------------------------------------ per-test attribution (#1749)

#: The marker directory a recording uses, and two trace files of one recording:
#: the pytest process (pid 10) setting markers, and a subprocess (pid 11) one of
#: its tests started. ``-ttt`` stamps put both on one timeline.
_MARKERS = "/tmp/lane-inputs-x/markers"


def _marker(stamp: str, name: str) -> str:
    path = f"{_MARKERS}/{name}"
    return f'{stamp} openat(AT_FDCWD, "{path}", O_WRONLY|O_CREAT|O_CLOEXEC, 0600) = 4<{path}>\n'


_A, _B = "src%2Fbackend%2Ftests%2Ftest_a.py", "src%2Fbackend%2Ftests%2Ftest_b.py"
#: A module whose only test was skipped: it was active, but no call phase executed.
_C = "src%2Fbackend%2Ftests%2Ftest_c.py"
_PYTEST_TRACE = (
    '100.000001 openat(AT_FDCWD</repo>, "src/backend/conftest.py", O_RDONLY) = 3</repo/src/backend/conftest.py>\n'
    + _marker("100.000002", f"collect~{_A}")
    + '100.000003 openat(AT_FDCWD</repo>, "docs/at-import.md", O_RDONLY) = 5</repo/docs/at-import.md>\n'
    + _marker("100.000004", "none~")
    + _marker("100.000010", f"run~{_A}")
    + '100.000011 openat(AT_FDCWD</repo>, "docs/a.md", O_RDONLY) = 5</repo/docs/a.md>\n'
    + _marker("100.000012", f"ran~{_A}")
    + '100.000013 openat(AT_FDCWD</repo>, "docs/a-teardown.md", O_RDONLY) = 5</repo/docs/a-teardown.md>\n'
    + _marker("100.000020", f"run~{_B}")
    + _marker("100.000025", f"ran~{_B}")
    + _marker("100.000026", f"run~{_C}")
    + _marker("100.000030", "none~")
    + '100.000031 openat(AT_FDCWD</repo>, "src/backend/after.py", O_RDONLY) = 5</repo/src/backend/after.py>\n'
)
_SUBPROCESS_TRACE = """\
100.000021 execve("/usr/bin/cat", ["cat", "/repo/docs/b.md"], 0x7ffe /* 85 vars */) = 0
100.000022 openat(AT_FDCWD</repo>, "/repo/docs/b.md", O_RDONLY) = 3</repo/docs/b.md>
100.000023 getdents64(3</repo/docs>, 0x5d7e /* 4 entries */, 32768) = 96
"""


class TestReadsAreAttributedToTheTestModuleThatMadeThem:
    def _trace(self, tmp_path: Path):
        pytest_file, subprocess_file = tmp_path / "trace.10", tmp_path / "trace.11"
        pytest_file.write_text(_PYTEST_TRACE)
        subprocess_file.write_text(_SUBPROCESS_TRACE)
        marker_dir = Path(_MARKERS)
        timeline = recorder.marker_timeline([pytest_file, subprocess_file], marker_dir)
        trace = recorder.Trace()
        for path in (pytest_file, subprocess_file):
            recorder._parse_trace_file(path, trace, timeline=timeline, marker_dir=marker_dir)
        return trace

    def test_a_read_belongs_to_the_module_active_when_it_happened_in_any_process(self, tmp_path: Path) -> None:
        trace = self._trace(tmp_path)
        assert trace.reader_files == {
            "src/backend/tests/test_a.py": {"/repo/docs/at-import.md", "/repo/docs/a.md", "/repo/docs/a-teardown.md"},
            "src/backend/tests/test_b.py": {"/repo/docs/b.md"},
        }, "the collection read is its module's; the subprocess's read is the test's that started it"
        assert trace.reader_listings == {"src/backend/tests/test_b.py": {"/repo/docs"}}

    def test_reads_outside_any_test_have_no_reader_and_markers_are_not_reads(self, tmp_path: Path) -> None:
        trace = self._trace(tmp_path)
        assert "/repo/src/backend/conftest.py" in trace.files
        assert "/repo/src/backend/after.py" in trace.files
        assert not any(path.startswith(_MARKERS) for path in trace.files)
        attributed = set().union(*trace.reader_files.values())
        assert "/repo/src/backend/conftest.py" not in attributed and "/repo/src/backend/after.py" not in attributed

    def test_only_modules_whose_tests_ran_are_test_modules(self, tmp_path: Path) -> None:
        trace = self._trace(tmp_path)
        assert trace.test_modules == {"src/backend/tests/test_a.py", "src/backend/tests/test_b.py"}, (
            "test_c.py was active but its test skipped — it judged nothing in this lane"
        )

    def test_a_trace_without_stamps_parses_as_before_and_attributes_nothing(self, tmp_path: Path) -> None:
        trace_file = tmp_path / "trace.1"
        trace_file.write_text(_TRACE)
        trace = recorder.Trace()
        recorder._parse_trace_file(trace_file, trace, timeline=recorder.MarkerTimeline(), marker_dir=Path(_MARKERS))
        assert "/repo/Taskfile.yaml" in trace.files and trace.reader_files == {}


class TestTheMarkerPlugin:
    """The plugin the recorder loads, run in a real pytest process with the environment the recorder gives it."""

    def test_it_marks_collection_each_test_and_the_gaps_between(self, tmp_path: Path) -> None:
        import subprocess

        root = tmp_path / "repo"
        (root / "tests").mkdir(parents=True)
        (root / "tests" / "test_one.py").write_text("def test_x():\n    pass\n")
        (root / "tests" / "test_skipped.py").write_text(
            "import pytest\n\n@pytest.mark.skip(reason='x')\ndef test_y():\n    pass\n\n"
            "def test_z():\n    pytest.skip('inside the body: still a call phase, not an executed test')\n"
        )
        markers = tmp_path / "markers"
        markers.mkdir()
        env = recorder.marker_env({"PATH": "/usr/bin:/bin"}, markers)
        env[recorder._MARKER_ROOT_ENV] = str(root)
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(root / "tests")],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert {p.name for p in markers.iterdir()} == {
            "collect~tests%2Ftest_one.py",
            "run~tests%2Ftest_one.py",
            "ran~tests%2Ftest_one.py",
            "collect~tests%2Ftest_skipped.py",
            "run~tests%2Ftest_skipped.py",
            "none~",
        }, "a skipped test is active but never `ran`"

    def test_the_recorder_loads_it_into_every_pytest_and_keeps_existing_options(self) -> None:
        env = recorder.marker_env({"PYTEST_ADDOPTS": "--deselect x.py", "PYTHONPATH": "/a"}, Path("/m"))
        assert env["PYTEST_ADDOPTS"] == f"--deselect x.py -p {recorder.MARKER_PLUGIN}"
        assert env["PYTHONPATH"].split(":") == [str(recorder.MARKER_PLUGIN_DIR), "/a"]
        assert (recorder.MARKER_PLUGIN_DIR / f"{recorder.MARKER_PLUGIN}.py").is_file()

    def test_a_recording_runs_a_parallel_job_in_one_process(self) -> None:
        """An xdist worker is not the marking process, so its tests would leave no `ran~` marker."""
        env = recorder.marker_env({"PATH": "/usr/bin:/bin"}, Path("/m"))
        assert env["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "0"

    def test_the_plugins_own_reads_are_not_the_jobs(self) -> None:
        prefix = recorder._MARKER_PLUGIN_PREFIX
        tracked = frozenset({f"{prefix}{recorder.MARKER_PLUGIN}.py", "src/backend/a.py"})
        reads = recorder.tracked_reads(
            {f"{prefix}{recorder.MARKER_PLUGIN}.py", "src/backend/a.py"},
            {prefix.rstrip("/")},
            tracked=tracked,
            directories=recorder.implied_directories(tracked),
        )
        assert reads == {"src/backend/a.py"}


class TestCompareHoldsADelegatedReadByItsReader:
    """#1749 in `compare`: a module of THIS run that makes a delegated read must run in the covering lane."""

    def _compare(self, tmp_path: Path, covering_modules: list[str]) -> list[str]:
        (tmp_path / "workflows").mkdir(exist_ok=True)
        (tmp_path / "workflows" / "w.yml").write_text(_ON_PATHS_WORKFLOW)
        (tmp_path / "workflows" / "g.yml").write_text("on: [pull_request]\njobs:\n  guards:\n    steps: []\n")
        gaps = [{"pattern": "docs/**", "reason": "r" * 50, "covered_by": "g.yml/guards"}]
        old, new = "src/backend/tests/guards/test_old.py", "src/backend/tests/test_new.py"
        delegating = _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/a.md"])
        recorded = {**delegating, "test_modules": [old, new], "readers": {old: ["docs/a.md"], new: ["docs/a.md"]}}
        covering = _committed(
            workflow="g.yml", job="guards", gate={"kind": "unfiltered"}, reads=["docs/a.md"], test_modules=[old]
        )
        _write(tmp_path / "committed", "w--j.yaml", delegating)
        _write(tmp_path / "recorded", "w--j.yaml", recorded)
        _write(tmp_path / "committed", "g--guards.yaml", covering)
        _write(tmp_path / "recorded", "g--guards.yaml", {**covering, "test_modules": covering_modules})
        findings, _ = recorder.compare_manifests(
            tmp_path / "committed", tmp_path / "recorded", workflow_dir=tmp_path / "workflows"
        )
        return findings

    def test_a_new_reader_outside_the_covering_lane_is_a_finding_though_the_path_is_read_there(
        self, tmp_path: Path
    ) -> None:
        (finding,) = self._compare(tmp_path, ["src/backend/tests/guards/test_old.py"])
        assert finding.startswith(
            "w--j.yaml: test module src/backend/tests/test_new.py makes 1 delegated read(s) but the covering lane "
            "does not run it"
        )
        assert finding.endswith("docs/a.md (covered_by g.yml/guards)")

    def test_the_reader_running_in_the_covering_lane_clears_it(self, tmp_path: Path) -> None:
        both = ["src/backend/tests/guards/test_old.py", "src/backend/tests/test_new.py"]
        assert self._compare(tmp_path, both) == []


class TestEveryMatchingGapIsHeldNotTheFirst:
    """#1683 review of #1747: `read_drift`/`delegated_reads` took the first matching gap; the guard takes each."""

    def _tree(self, tmp_path: Path, *, a_reads: list[str], b_reads: list[str]) -> tuple:
        (tmp_path / "workflows").mkdir()
        (tmp_path / "workflows" / "w.yml").write_text(_ON_PATHS_WORKFLOW)
        for lane in ("a", "b"):
            (tmp_path / "workflows" / f"{lane}.yml").write_text("on: [pull_request]\njobs:\n  guards:\n    steps: []\n")
        gaps = [
            {"pattern": "docs/**", "reason": "r" * 50, "covered_by": "a.yml/guards"},
            {"pattern": "docs/x/**", "reason": "r" * 50, "covered_by": "b.yml/guards"},
        ]
        _write(tmp_path / "committed", "w--j.yaml", _committed(accepted_gaps=gaps, reads=["src/backend/a.py"]))
        _write(
            tmp_path / "recorded",
            "w--j.yaml",
            _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/x/new.md"]),
        )
        for lane, reads in (("a", a_reads), ("b", b_reads)):
            covering = _committed(workflow=f"{lane}.yml", job="guards", gate={"kind": "unfiltered"}, reads=reads)
            _write(tmp_path / "committed", f"{lane}--guards.yaml", covering)
            _write(tmp_path / "recorded", f"{lane}--guards.yaml", covering)
        return recorder.compare_manifests(
            tmp_path / "committed", tmp_path / "recorded", workflow_dir=tmp_path / "workflows"
        )

    def test_the_second_gaps_lane_must_read_it_too(self, tmp_path: Path) -> None:
        findings, _ = self._tree(tmp_path, a_reads=["docs/x/new.md"], b_reads=["y"])
        assert findings == [
            "w--j.yaml: 1 new read(s) fall under an accepted gap whose covered_by lane did not read them in this "
            "run: docs/x/new.md (covered_by b.yml/guards)"
        ]

    def test_both_lanes_reading_it_is_green(self, tmp_path: Path) -> None:
        findings, _ = self._tree(tmp_path, a_reads=["docs/x/new.md"], b_reads=["docs/x/new.md"])
        assert findings == []

    def test_each_lane_owes_the_committed_read(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as scratch:
            workflows = Path(scratch)
            (workflows / "w.yml").write_text(_ON_PATHS_WORKFLOW)
            gaps = [
                {"pattern": "docs/**", "reason": "r" * 50, "covered_by": "a.yml/guards"},
                {"pattern": "docs/x/**", "reason": "r" * 50, "covered_by": "b.yml/guards"},
            ]
            owed = recorder.delegated_reads(
                {"w--j.yaml": _committed(accepted_gaps=gaps, reads=["docs/x/new.md"])}, workflow_dir=workflows
            )
        assert owed == {
            ("a.yml", "guards"): {"docs/x/new.md": "w--j.yaml"},
            ("b.yml", "guards"): {"docs/x/new.md": "w--j.yaml"},
        }


class TestTheMergeWritesTheAttribution:
    def test_test_modules_and_readers_are_written_even_when_empty_and_merged_on_append(self) -> None:
        manifest = {"invocations": [], "reads": [], "subprocesses": []}
        recorder._merge_into(manifest, invocation={"command": "task lint"}, reads={"a"}, execs=[])
        assert manifest["test_modules"] == [] and manifest["readers"] == {}
        recorder._merge_into(
            manifest,
            invocation={"command": "pytest"},
            reads={"b"},
            execs=[],
            test_modules={"t/test_b.py"},
            readers={"t/test_b.py": {"docs/b.md"}},
        )
        recorder._merge_into(
            manifest,
            invocation={"command": "pytest"},
            reads={"c"},
            execs=[],
            test_modules={"t/test_c.py"},
            readers={"t/test_b.py": {"docs/a.md"}},
        )
        assert manifest["test_modules"] == ["t/test_b.py", "t/test_c.py"]
        assert manifest["readers"] == {"t/test_b.py": ["docs/a.md", "docs/b.md"]}

    def test_a_replay_starts_from_no_attribution(self) -> None:
        base = recorder._replay_base(_committed(test_modules=["x"], readers={"x": ["y"]}))
        assert base["test_modules"] == [] and base["readers"] == {}


def test_a_read_two_overlapping_gaps_delegate_is_named_once(tmp_path: Path) -> None:
    """Measured on the first CI recording (run 36094119498): `src/**` and `src/frontend/**` listed each read twice."""
    (tmp_path / "w.yml").write_text(_ON_PATHS_WORKFLOW)
    gaps = [
        {"pattern": "docs/**", "reason": "r" * 50, "covered_by": "g.yml/guards"},
        {"pattern": "docs/x/**", "reason": "r" * 50, "covered_by": "g.yml/guards"},
    ]
    (finding,) = recorder.stray_readers(
        "w--j.yaml",
        _committed(accepted_gaps=gaps),
        {"readers": {"t/test_new.py": ["docs/x/a.md"]}},
        modules_of={("g.yml", "guards"): set()},
        workflow_dir=tmp_path,
    )
    assert "makes 1 delegated read(s)" in finding and finding.endswith("docs/x/a.md (covered_by g.yml/guards)")


class TestTheReadersScopeIsTheSameFunctionInBothFiles:
    """Review of #1749: the guard recomputes the recorder's scope fingerprint; both must hash the same set."""

    def test_the_fingerprint_over_the_same_outside_set_agrees(self, guard: ModuleType) -> None:
        reads = ["src/backend/a.py", "docs/b.md", "renovate.json5", "docs/"]
        rejects = lambda read: not read.startswith("src/backend/")  # noqa: E731
        assert recorder.readers_scope_sha256(reads, rejects) == guard._readers_scope_sha256(
            ["docs/b.md", "renovate.json5", "docs/"]
        )

    # Not held here against the COMMITTED manifest: this file runs inside the
    # recorded unit-suite leg, which would then assert the output it is about to
    # replace (#1747). The guard, deselected in replays, holds it on the real tree.


def test_a_read_two_overlapping_gaps_leave_undelegated_is_counted_once(tmp_path: Path) -> None:
    """Review of #1749: `src/**` and `src/frontend/**` both delegate to the guards lane; one read, one entry."""
    (tmp_path / "w.yml").write_text(_ON_PATHS_WORKFLOW)
    gaps = [
        {"pattern": "docs/**", "reason": "r" * 50, "covered_by": "g.yml/guards"},
        {"pattern": "docs/x/**", "reason": "r" * 50, "covered_by": "g.yml/guards"},
    ]
    findings, _ = recorder.read_drift(
        "w--j.yaml",
        _committed(accepted_gaps=gaps, reads=["src/backend/a.py"]),
        _committed(accepted_gaps=gaps, reads=["src/backend/a.py", "docs/x/new.md"]),
        reads_of={("g.yml", "guards"): set()},
        workflow_dir=tmp_path,
    )
    assert findings == [
        "w--j.yaml: 1 new read(s) fall under an accepted gap whose covered_by lane did not read them in this "
        "run: docs/x/new.md (covered_by g.yml/guards)"
    ]


# ------------------------------------- the measured job's services and env (#1683)


def _planted_workflow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, document: dict) -> str:
    """Point the recorder's workflow directory at *tmp_path* holding *document* as ``w.yml``."""
    (tmp_path / "w.yml").write_text(yaml.safe_dump(document, sort_keys=False))
    monkeypatch.setattr(recorder, "WORKFLOW_DIR", tmp_path)
    return "w.yml"


class TestTheLegStartsTheMeasuredJobsServices:
    """`services` reads the measured job's `services:`; no copy of an image lives in the lane (#1683)."""

    def test_the_integration_jobs_services_are_read_from_its_own_workflow(self) -> None:
        _path, document = recorder.load_workflow("backend-guards.yml")
        declared = document["jobs"]["integration"]["services"]
        started = {s.name: s for s in recorder.service_containers("backend-guards.yml", "integration")}
        assert set(started) == set(declared) >= {"arangodb", "timescaledb"}
        for name, service in started.items():
            argv = service.run_argv()
            assert argv[-1] == declared[name]["image"], "the image and digest come from the job, not from a copy"
            assert argv[:5] == ["docker", "run", "--detach", "--name", f"lane-inputs-service-{name}"]

    def test_the_options_are_passed_verbatim_before_the_image(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        workflow = _planted_workflow(
            monkeypatch,
            tmp_path,
            {
                "jobs": {
                    "j": {
                        "services": {
                            "db": {
                                "image": "postgres:16@sha256:" + "c" * 64,
                                "credentials": {"username": "${{ vars.U }}", "password": "${{ secrets.P }}"},
                                "env": {"POSTGRES_PASSWORD": "pw"},
                                "ports": ["127.0.0.1:5432:5432"],
                                "options": '--health-cmd "pg_isready -U postgres" --health-retries 3',
                            }
                        },
                        "steps": [],
                    }
                }
            },
        )
        (service,) = recorder.service_containers(workflow, "j")
        assert service.run_argv() == [
            "docker", "run", "--detach", "--name", "lane-inputs-service-db",
            "--publish", "127.0.0.1:5432:5432", "--env", "POSTGRES_PASSWORD=pw",
            "--health-cmd", "pg_isready -U postgres", "--health-retries", "3",
            "postgres:16@sha256:" + "c" * 64,
        ]  # fmt: skip

    @pytest.mark.parametrize(
        ("spec", "message"),
        [
            ({"image": "x", "volumes": ["/a:/a"]}, "does not reproduce"),
            ({"image": "x", "env": {"P": "${{ secrets.P }}"}}, "run-time values"),
            ({"image": "${{ matrix.image }}"}, "run-time values"),
            ({"env": {"A": "b"}}, "no `image:`"),
        ],
    )
    def test_what_the_lane_cannot_reproduce_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, spec: dict, message: str
    ) -> None:
        workflow = _planted_workflow(monkeypatch, tmp_path, {"jobs": {"j": {"services": {"s": spec}, "steps": []}}})
        with pytest.raises(recorder.LaneInputsError, match=message):
            recorder.service_containers(workflow, "j")

    def test_a_job_without_services_starts_nothing(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert recorder.main(["services", ".github/lane-inputs/frontend--lint-test-build.yaml"]) == recorder.EXIT_OK
        assert "declares no services" in capsys.readouterr().err


class TestTheServicesAreWaitedOn:
    """`start_services` returns only when every container is healthy, and names the one that is not."""

    def _service(self, *options: str) -> object:
        return recorder.ServiceContainer(name="db", image="img", env=(), ports=(), options=options)

    def _docker(self, monkeypatch: pytest.MonkeyPatch, states: list[str], calls: list[list[str]]) -> None:
        pending = iter(states)

        def run(argv: list[str], **_kwargs: object) -> object:
            calls.append(argv)
            stdout = next(pending) if argv[1] == "inspect" else ""
            return recorder.subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

        monkeypatch.setattr(recorder.subprocess, "run", run)
        monkeypatch.setattr(recorder.time, "sleep", lambda _seconds: None)

    def test_a_starting_container_is_polled_until_healthy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[list[str]] = []
        self._docker(monkeypatch, ["starting", "starting", "healthy"], calls)
        recorder.start_services([self._service("--health-cmd", "true")])
        assert [argv[1] for argv in calls] == ["run", "inspect", "inspect", "inspect"]

    def test_an_unhealthy_container_fails_the_leg_with_its_logs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._docker(monkeypatch, ["unhealthy"], [])
        with pytest.raises(recorder.LaneInputsError, match="'db' is unhealthy"):
            recorder.start_services([self._service("--health-cmd", "true")])

    def test_running_is_enough_only_without_a_health_check(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._docker(monkeypatch, ["running"], [])
        recorder.start_services([self._service()])
        self._docker(monkeypatch, ["running", "running"], [])
        clock = iter([0.0, 0.0, 999.0])
        monkeypatch.setattr(recorder.time, "monotonic", lambda: next(clock))
        with pytest.raises(recorder.LaneInputsError, match="not healthy within 5 s"):
            recorder.start_services([self._service("--health-cmd", "true")], healthy_seconds=5)


class TestTheReplayHandsOverTheJobsEnv:
    """The job's literal env wins over the recorded one; a run-time value keeps the manifest's stand-in (#1683)."""

    _DOCUMENT = {
        "env": {"WF": "w", "PREFIX": "ghcr.io/${{ github.repository_owner }}"},
        "jobs": {
            "j": {
                "env": {"DB_HOST": "localhost", "DB_PORT": "5432", "REF": "${{ github.ref }}"},
                "steps": [
                    {"run": "task test", "working-directory": "src/backend", "env": {"STEP": "s", "DB_PORT": "6543"}},
                    {"run": "task other", "env": {"OTHER": "o"}},
                ],
            }
        },
    }

    def test_the_integration_leg_gets_the_timescale_env_its_manifest_never_recorded(self, tmp_path: Path) -> None:
        plan = recorder.replay_plan(".github/lane-inputs/backend-guards--integration.yaml", tmp_path)
        _path, document = recorder.load_workflow("backend-guards.yml")
        job_env = {f"{k}={v}" for k, v in document["jobs"]["integration"]["env"].items()}
        for argv in plan.argvs:
            passed = {argv[i + 1] for i, token in enumerate(argv[: argv.index("--")]) if token == "--env"}
            assert job_env <= passed
        assert any(entry.startswith("TIMESCALEDB_HOST=") for entry in job_env)

    def test_workflow_job_and_matching_step_env_are_layered(self) -> None:
        invocation = {"command": "task test", "cwd": "src/backend", "env": ["DB_PORT=1", "REF=refs/heads/develop"]}
        env, unresolved = recorder.replay_env(self._DOCUMENT, "j", invocation)
        assert env == [
            "DB_HOST=localhost",
            "DB_PORT=6543",  # the step's value over the job's over the recorded one
            "REF=refs/heads/develop",  # a run-time value: the manifest's stand-in survives
            "STEP=s",
            "WF=w",
        ]
        assert unresolved == ["PREFIX"], "a run-time value without a stand-in is reported, never invented"

    def test_an_invocation_no_step_runs_gets_the_workflow_and_job_env_only(self) -> None:
        invocation = {"command": "task appended", "cwd": "src/backend", "env": []}
        env, _unresolved = recorder.replay_env(self._DOCUMENT, "j", invocation)
        assert env == ["DB_HOST=localhost", "DB_PORT=5432", "WF=w"]

    def test_the_step_is_matched_in_its_own_working_directory(self) -> None:
        invocation = {"command": "task test", "cwd": ".", "env": []}
        env, _unresolved = recorder.replay_env(self._DOCUMENT, "j", invocation)
        assert "STEP=s" not in env


class TestInvocationLessManifestsAreReRecorded:
    """#3194: a manifest with ``empty_reads_reason`` instead of invocations no longer goes stale silently.

    Measured: #3061 changed ``security-zap-postmerge.yml`` job ``report-findings``;
    its invocation-less manifest kept hash 20baa07e3c39 against the live
    a00cb189f456, ``plan`` gave it no leg, ``compare`` only noted it, and the
    weekly run stayed red until a hand-run ``record --empty-reads-reason`` (#3187).
    """

    def test_a_changed_job_that_still_runs_nothing_is_re_recorded_as_record_would(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        committed = tmp_path / "committed"
        stale = _empty_reads(workflows, job_spec_sha256="b" * 64, gate={"kind": "paths-filter", "filter": "backend"})
        _write(committed, "w--changes.yaml", stale)
        monkeypatch.setattr(recorder, "MANIFEST_DIR", committed)
        monkeypatch.setattr(recorder, "WORKFLOW_DIR", workflows)

        out = tmp_path / "recorded"
        assert recorder.main(["refresh-empty", "--out-dir", str(out)]) == recorder.EXIT_OK
        refreshed = recorder.load_manifest(out / "w--changes.yaml")
        live = recorder.job_spec_hash(recorder.load_workflow("w.yml")[1], "changes")
        assert refreshed["job_spec_sha256"] == live != stale["job_spec_sha256"]
        assert refreshed["empty_reads_reason"] == _EMPTY_REASON
        assert refreshed["gate"] == {"kind": "paths-filter", "filter": "backend"}
        assert refreshed["invocations"] == [] and refreshed["reads"] == []

        # Byte for byte what the hand-run command writes for the same lane.
        by_hand = tmp_path / "by-hand"
        argv = ["record", "--workflow", "w.yml", "--job", "changes", "--filter", "backend"]
        argv += ["--manifest-dir", str(by_hand), "--empty-reads-reason", _EMPTY_REASON]
        assert recorder.main(argv) == recorder.EXIT_OK
        assert (by_hand / "w--changes.yaml").read_text() == (out / "w--changes.yaml").read_text()

        # compare: the new hash is drift for the bot pull request to commit — and nothing else.
        findings, notes = recorder.compare_manifests(committed, out, workflow_dir=workflows)
        assert findings == recorder.manifest_differences("w--changes.yaml", stale, refreshed), (
            "the refreshed counterpart is compared like any recorded manifest, not judged without it"
        )
        (finding,) = findings
        assert "job_spec_sha256 bbbbbbbbbbbb is not the live job's" in finding
        assert "describes another job definition" in finding, "no replay_seconds finding for a manifest never replayed"
        assert notes == []
        # With the recording copied in (what the bot pull request contains), the hash is the live one again.
        assert recorder.empty_manifest_finding("w--changes.yaml", refreshed, workflow_dir=workflows) is None

    def test_a_job_that_gained_a_run_step_is_not_re_recorded_and_compare_names_the_record_command(
        self, tmp_path: Path
    ) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        committed = tmp_path / "committed"
        _write(
            committed,
            "w--changes.yaml",
            _empty_reads(workflows, gate={"kind": "paths-filter", "filter": "backend"}),
        )
        # The job changes AFTER the manifest was recorded: it now runs a held command.
        _empty_job_workflow(
            workflows, [*_EMPTY_JOB_STEPS, {"run": "task lint:backend", "working-directory": "src/backend"}]
        )

        assert recorder.refreshed_empty_manifests(committed, workflow_dir=workflows) == {}
        (tmp_path / "recorded").mkdir()
        findings, notes = recorder.compare_manifests(committed, tmp_path / "recorded", workflow_dir=workflows)
        assert notes == []
        (finding,) = findings
        assert "empty_reads_reason may no longer be true" in finding
        assert (
            "python3 scripts/ci/lane_inputs.py record --workflow w.yml --job changes --filter backend "
            "--cwd src/backend -- task lint:backend"
        ) in finding

    def test_a_stale_manifest_the_recording_did_not_refresh_names_the_empty_reads_command(self, tmp_path: Path) -> None:
        """The same stale hash without a held command: compare over a recording `refresh-empty` did not run on."""
        workflows = _empty_job_workflow(tmp_path / "workflows")
        _write(tmp_path / "committed", "w--changes.yaml", _empty_reads(workflows, job_spec_sha256="b" * 64))
        (tmp_path / "recorded").mkdir()
        (finding,) = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded", workflow_dir=workflows)[
            0
        ]
        assert "record --workflow w.yml --job changes --empty-reads-reason" in finding
        assert _EMPTY_REASON in finding

    def test_a_fresh_manifest_is_left_alone_and_only_noted(self, tmp_path: Path) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        committed = tmp_path / "committed"
        _write(committed, "w--changes.yaml", _empty_reads(workflows))

        assert recorder.refreshed_empty_manifests(committed, workflow_dir=workflows) == {}
        (tmp_path / "recorded").mkdir()
        findings, notes = recorder.compare_manifests(committed, tmp_path / "recorded", workflow_dir=workflows)
        assert findings == []
        assert notes == [f"w--changes.yaml: no invocation to replay — {_EMPTY_REASON}"]

    def test_a_manifest_naming_a_job_that_does_not_resolve_is_a_finding(self, tmp_path: Path) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        _write(tmp_path / "committed", "w--gone.yaml", _empty_reads(workflows, job="gone"))
        (tmp_path / "recorded").mkdir()
        assert recorder.refreshed_empty_manifests(tmp_path / "committed", workflow_dir=workflows) == {}
        (finding,) = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded", workflow_dir=workflows)[
            0
        ]
        assert "does not resolve" in finding

    def test_the_lane_refreshes_into_the_recording_both_jobs_read(self) -> None:
        """Wired, not inert: compare publishes, and guard copies in, a recording that holds the refresh."""
        _path, document = recorder.load_workflow("lane-inputs.yml")

        def refresh_step(steps: list[dict]) -> int:
            (index,) = [i for i, step in enumerate(steps) if "lane_inputs.py refresh-empty" in str(step.get("run", ""))]
            return index

        compare = document["jobs"]["compare"]["steps"]
        index = refresh_step(compare)
        names = [str(step.get("name", "")) for step in compare]
        assert index < names.index("Publish the recording as one artifact"), names
        (download,) = [i for i, step in enumerate(compare) if "download-artifact@" in str(step.get("uses", ""))]
        assert download < index, "the refresh runs over the downloaded recording, not before it exists"
        assert f"--out-dir {compare[download]['with']['path']}" in compare[index]["run"]

        guard = document["jobs"]["guard"]["steps"]
        index = refresh_step(guard)
        (download,) = [i for i, step in enumerate(guard) if "download-artifact@" in str(step.get("uses", ""))]
        copy_in = next(i for i, step in enumerate(guard) if step.get("id") == "recorded")
        assert download < index < copy_in
        assert guard[index]["env"]["RECORDED"] == guard[copy_in]["env"]["RECORDED"]
        assert '--out-dir "$RECORDED"' in guard[index]["run"]
        # A broken refresh must not take the guard over the COMMITTED manifests with it.
        committed = next(step for step in guard if step.get("id") == "committed")
        assert committed.get("if") == "${{ !cancelled() }}", committed.get("if")

    def test_a_carried_over_accepted_gap_is_not_refreshed_and_compare_names_the_field(self, tmp_path: Path) -> None:
        """Review of #3194 (N-2): a refresh writes no `accepted_gaps`, so it must not replace one that has some."""
        workflows = _empty_job_workflow(tmp_path / "workflows")
        gap = {"pattern": "docs/**", "reason": "r" * 50}
        _write(
            tmp_path / "committed",
            "w--changes.yaml",
            _empty_reads(workflows, job_spec_sha256="b" * 64, accepted_gaps=[gap]),
        )
        assert recorder.refreshed_empty_manifests(tmp_path / "committed", workflow_dir=workflows) == {}
        (tmp_path / "recorded").mkdir()
        (finding,) = recorder.compare_manifests(tmp_path / "committed", tmp_path / "recorded", workflow_dir=workflows)[
            0
        ]
        assert "hand-written field(s)" in finding and "accepted_gaps" in finding
        assert "record --workflow w.yml --job changes --empty-reads-reason" in finding

    def test_the_fields_a_refresh_writes_itself_are_not_hand_written(self, tmp_path: Path) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        assert recorder.fields_a_refresh_would_drop(_empty_reads(workflows)) == []
        partial = _empty_reads(workflows, status="partial", partial_reason="p" * 50)
        assert recorder.fields_a_refresh_would_drop(partial) == ["status", "partial_reason"]

    @pytest.mark.parametrize(
        ("gate", "flags"),
        [
            ({"kind": "on-paths"}, ""),
            ({"kind": "unfiltered"}, " --unfiltered"),
            ({"kind": "paths-filter", "filter": "backend"}, " --filter backend"),
            ({"kind": "paths-filter", "filter": ["a", "b c"]}, " --filter 'a,b c'"),
            ({"kind": "paths-filter"}, " --filter <filter-name>"),
        ],
    )
    def test_the_printed_record_command_writes_the_gate_again(self, gate: dict, flags: str) -> None:
        assert recorder._gate_flags(gate) == flags

    def test_the_cli_hands_propose_the_count_and_the_list(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        workflows = _empty_job_workflow(tmp_path / "workflows")
        committed = tmp_path / "committed"
        _write(committed, "w--changes.yaml", _empty_reads(workflows, job_spec_sha256="b" * 64))
        monkeypatch.setattr(recorder, "MANIFEST_DIR", committed)
        monkeypatch.setattr(recorder, "WORKFLOW_DIR", workflows)
        output, report = tmp_path / "github_output", tmp_path / "report" / "refreshed-empty.md"
        argv = ["refresh-empty", "--out-dir", str(tmp_path / "recorded")]
        argv += ["--github-output", str(output), "--report", str(report)]
        assert recorder.main(argv) == recorder.EXIT_OK
        assert output.read_text() == "refreshed_empty=1\n"
        assert report.read_text() == f"- `w--changes.yaml` (w.yml / changes): {_EMPTY_REASON}\n"

        _write(committed, "w--changes.yaml", _empty_reads(workflows))  # fresh: nothing to re-record
        output.unlink()
        assert recorder.main(argv) == recorder.EXIT_OK
        assert output.read_text() == "refreshed_empty=0\n"
        assert report.read_text() == ""


class TestAReRecordedEmptyManifestIsNeverAutomerged:
    """Operator decision on the review of #3194 (S-1).

    A refreshed manifest carries its ``empty_reads_reason`` over without a
    measurement; "no held command" cannot see a job that gained a checkout or a
    read through an action. So the bot pull request is merged by a person who
    confirmed the reason, never by the automerge label.
    """

    _DOCUMENT = recorder.load_workflow("lane-inputs.yml")[1]

    def _decisions(self) -> list[str]:
        """Every automerge decision in ``propose``: from ``automerge=no`` through the line that can set ``yes``."""
        out = []
        for step in self._DOCUMENT["jobs"]["propose"]["steps"]:
            lines = str(step.get("run", "")).splitlines()
            starts = [i for i, line in enumerate(lines) if line.strip() == "automerge=no"]
            for start in starts:
                end = next(i for i in range(start, len(lines)) if "automerge=yes" in lines[i])
                out.append("\n".join(lines[start : end + 1]))
        return out

    def test_the_count_reaches_propose_through_compare_s_outputs(self) -> None:
        jobs = self._DOCUMENT["jobs"]
        (refresh,) = [step for step in jobs["compare"]["steps"] if step.get("id") == "refresh"]
        assert '--github-output "$GITHUB_OUTPUT"' in refresh["run"]
        assert jobs["compare"]["outputs"]["refreshed_empty"] == "${{ steps.refresh.outputs.refreshed_empty }}"
        assert "compare" in jobs["propose"]["needs"]
        assert jobs["propose"]["env"]["REFRESHED_EMPTY"] == "${{ needs.compare.outputs.refreshed_empty }}"

    def test_the_list_reaches_propose_through_the_compare_report_artifact(self) -> None:
        jobs = self._DOCUMENT["jobs"]
        (refresh,) = [step for step in jobs["compare"]["steps"] if step.get("id") == "refresh"]
        assert '--report "$REFRESH_REPORT"' in refresh["run"]
        written = refresh["env"]["REFRESH_REPORT"]
        (upload,) = [
            step
            for step in jobs["compare"]["steps"]
            if step.get("with", {}).get("name") == "report-lane-inputs-compare"
        ]
        assert written in upload["with"]["path"].splitlines()
        basename = written.rsplit("/", 1)[1]
        body = next(str(s.get("run")) for s in jobs["propose"]["steps"] if "gh pr create" in str(s.get("run")))
        assert f"$DOWNLOADED/report-lane-inputs-compare/{basename}" in body
        (download,) = [
            s for s in jobs["propose"]["steps"] if s.get("with", {}).get("pattern") == "report-lane-inputs-*"
        ]
        assert download["with"]["path"] == "${{ runner.temp }}/downloaded"

    @pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash to run the workflow's own decision")
    @pytest.mark.parametrize(
        ("guard", "refreshed", "expected"),
        [
            ("success", "0", "yes"),
            ("success", "1", "no"),
            ("success", "", "no"),  # the count never arrived: withhold, never assume none
            ("failure", "0", "no"),
            ("failure", "2", "no"),
        ],
    )
    def test_automerge_only_when_the_guard_is_green_and_nothing_was_re_recorded(
        self, guard: str, refreshed: str, expected: str
    ) -> None:
        decisions = self._decisions()
        assert len(decisions) == 2, "the report-only summary and the real pull request decide the same way"
        for decision in decisions:
            result = subprocess.run(
                ["bash", "-c", decision + '\necho "$automerge"'],
                env={"GUARD_RECORDED": guard, "REFRESHED_EMPTY": refreshed, "PATH": "/usr/bin:/bin"},
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            assert result.stdout.strip() == expected, decision

    def test_the_label_follows_the_decision_and_nothing_else(self) -> None:
        body = next(
            str(s.get("run")) for s in self._DOCUMENT["jobs"]["propose"]["steps"] if "gh pr create" in str(s.get("run"))
        )
        lines = body.splitlines()
        (add,) = [i for i, line in enumerate(lines) if "--add-label automerge" in line]
        assert lines[add - 1].strip() == 'if [ "$automerge" = "yes" ]; then', lines[add - 1]
        assert "Confirm that each reason still holds before merging" in body


class TestTheRecordingSideDurationIsHeldWheneverTheLaneWasReplayed:
    def test_a_recording_that_dropped_every_invocation_still_owes_its_duration(self) -> None:
        """Review of #3194 (N-1): not let off by what the recording itself claims."""
        recorded = _committed(invocations=[])
        del recorded["replay_seconds"]
        findings = recorder.manifest_differences("w--j.yaml", _committed(), recorded)
        assert any("the CI recording has no `replay_seconds`" in finding for finding in findings), findings
