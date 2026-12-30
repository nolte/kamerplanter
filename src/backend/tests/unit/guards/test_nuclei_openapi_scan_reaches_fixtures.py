"""#3273 — a Nuclei OpenAPI scan is authenticated, and proves it reached the handlers.

**The class this file refuses.** An input handed to the scanner that the scanner
silently drops, while the lane stays green. The post-merge OpenAPI scan ran like
that from its introduction to #3273: ``required_openapi_params.yaml`` was a flat
map nuclei v3.11.1 does not read, and no request carried a token (nuclei derives
no header from the document's ``BearerAuth`` scheme). Every probe hit
``/api/v1/t/string/…`` and was answered 401 before a handler ran.

**What is held, for every workflow step that runs ``nuclei … -input-mode openapi``.**

1. It sends the fixture user's token with ``-H "$NUCLEI_AUTH_HEADER_FILE"``, and
   that variable names a file under ``${{ runner.temp }}`` — outside the
   workspace the artefact upload reads.
2. A step of the same job writes that very file: its ``KP_FIXTURES_AUTH_HEADER_OUT``
   is the same path, and it runs the seed script before the scan.
3. The step takes a metrics baseline with ``assert-nuclei-openapi-reach.py
   snapshot`` BEFORE the scan and runs ``… check`` AFTER it, with a
   ``--min-tenant-2xx`` of at least 1 and the same header file. That check is the
   runtime control: it fails a pass whose answers on tenant-scoped routes were
   not 2xx — whatever made nuclei drop the token or the fixtures.
4. The token outlives the scans: ``ACCESS_TOKEN_EXPIRE_MINUTES`` of the scan
   stack (``docker-compose.security.override.yml``) is at least the sum of the
   step limits from the seeding step to the last OpenAPI scan step. A step limit
   raised past it would let the second half of the last pass run anonymously —
   the check would catch that on the runner; this catches it at the edit.
5. One step after the last OpenAPI scan and before any upload replaces the token
   in every file those scans write (``assert-nuclei-openapi-reach.py redact``):
   nuclei copies the ``-H`` header into the raw request of each match.
6. The document the scans read does not carry ``POST …/{tenant_slug}/leave``. A
   grower may leave its tenant without a body or a role check, so one well-formed
   request ends the scan's reach: run 52628708251 lost the membership 17 seconds
   in and counted 17 tenant 2xx instead of 1300. Whether nuclei sends that request
   varies from run to run (the run before sent none), so the test runs the
   workflow's own jq program instead of waiting for it.

Commands are compared with their continuation lines joined, so a flag counts only
on the command it belongs to, and an exit code counts only if it is kept.

**Not held here:** that the fixture file is in nuclei's form
(``test_seed_nuclei_openapi_fixtures.py``), what the reach check computes
(``test_assert_nuclei_openapi_reach.py``), and whether the floor is HIGH enough —
a measurement on a runner, recorded in NFR-014 §4.3.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[5]
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
SCAN_STACK_OVERRIDE = REPO_ROOT / "docker-compose.security.override.yml"

SEED_SCRIPT = "scripts/security/seed-nuclei-openapi-fixtures.py"
REACH_SCRIPT = "scripts/security/assert-nuclei-openapi-reach.py"
HEADER_ENV = "NUCLEI_AUTH_HEADER_FILE"
SEED_HEADER_ENV = "KP_FIXTURES_AUTH_HEADER_OUT"
LEAVE_PATH = "/api/v1/tenants/{tenant_slug}/leave"
RUNNER_TEMP = re.compile(r"^\$\{\{\s*runner\.temp\s*\}\}/\S+$")


@dataclass(frozen=True)
class Step:
    workflow: str
    job: str
    index: int
    name: str
    run: str
    env: dict[str, str]
    timeout_minutes: int | None
    uses: str = ""
    step_id: str = ""
    condition: str = ""

    @property
    def lines(self) -> list[str]:
        """The ``run:`` text with continuation lines joined: one shell command per line."""
        return [line.strip() for line in re.sub(r"\\\n\s*", " ", self.run).splitlines() if line.strip()]


def _steps() -> list[Step]:
    steps: list[Step] = []
    for path in sorted(WORKFLOW_DIR.glob("*.y*ml")):
        document: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
        for job_id, job in (document.get("jobs") or {}).items():
            for index, step in enumerate(job.get("steps") or []):
                steps.append(
                    Step(
                        workflow=path.name,
                        job=str(job_id),
                        index=index,
                        name=str(step.get("name", f"#{index}")),
                        run=str(step.get("run") or ""),
                        env={str(k): str(v) for k, v in (step.get("env") or {}).items()},
                        timeout_minutes=step.get("timeout-minutes"),
                        uses=str(step.get("uses") or ""),
                        step_id=str(step.get("id") or ""),
                        condition=str(step.get("if") or ""),
                    )
                )
    return steps


STEPS = _steps()
OPENAPI_SCANS = [s for s in STEPS if re.search(r"(?m)^\s*nuclei\b", s.run) and "-input-mode openapi" in s.run]


def _id(step: Step) -> str:
    return f"{step.workflow}:{step.job}:{step.name}"


def _command(step: Step, marker: str) -> tuple[int, str]:
    """The index and text of the one joined command line in *step* that contains *marker*."""
    hits = [(i, line) for i, line in enumerate(step.lines) if marker in line and not line.startswith("echo ")]
    assert len(hits) == 1, f"{_id(step)}: expected one command containing {marker!r}, found {len(hits)}"
    return hits[0]


def _outputs(scan: Step) -> set[str]:
    """The files a scan step's nuclei command and its bounded runner write."""
    _, command = _command(scan, "-input-mode openapi")
    names = re.findall(r"(?:-o|-sarif-export|-error-log)\s+(\S+)", command)
    names += re.findall(r'--log\s+"\$GITHUB_WORKSPACE/([^"]+)"', command)
    return {Path(name.strip('"')).name for name in names}


def _seed_step(scan: Step) -> Step | None:
    seeds = [s for s in STEPS if (s.workflow, s.job) == (scan.workflow, scan.job) and SEED_SCRIPT in s.run]
    return seeds[0] if seeds else None


def test_the_inventory_finds_the_openapi_scans() -> None:
    """Two passes on the post-merge lane today; an empty list would make every test below vacuous."""
    assert len(OPENAPI_SCANS) >= 2, [_id(s) for s in OPENAPI_SCANS]


@pytest.mark.parametrize("scan", OPENAPI_SCANS, ids=_id)
def test_the_scan_sends_the_header_file_from_runner_temp(scan: Step) -> None:
    _, command = _command(scan, "-input-mode openapi")
    assert f'-H "${HEADER_ENV}"' in command, f'{_id(scan)}: no -H "${HEADER_ENV}" on the nuclei command itself'
    assert RUNNER_TEMP.match(scan.env.get(HEADER_ENV, "")), (
        f"{_id(scan)}: {HEADER_ENV} must name a file under ${{{{ runner.temp }}}} — outside the workspace the "
        f"artefact upload reads; got {scan.env.get(HEADER_ENV)!r}"
    )
    assert f'-s "${HEADER_ENV}"' in scan.run, (
        f"{_id(scan)}: the step must refuse to scan when the header file is missing or empty — nuclei takes a "
        "missing path for a header value and scans anonymously"
    )


@pytest.mark.parametrize("scan", OPENAPI_SCANS, ids=_id)
def test_the_same_job_writes_that_header_file_first(scan: Step) -> None:
    seed = _seed_step(scan)

    assert seed is not None, f"{_id(scan)}: no step of the job runs {SEED_SCRIPT}"
    assert seed.index < scan.index, f"{_id(scan)}: the seeding step runs after the scan"
    assert seed.env.get(SEED_HEADER_ENV) == scan.env.get(HEADER_ENV), (
        f"{_id(scan)}: the seeding step writes {seed.env.get(SEED_HEADER_ENV)!r}, the scan reads "
        f"{scan.env.get(HEADER_ENV)!r}"
    )


@pytest.mark.parametrize("scan", OPENAPI_SCANS, ids=_id)
def test_the_scan_is_held_to_its_reach(scan: Step) -> None:
    """Baseline, scan, check — and neither exit code is swallowed.

    The scan's and the check's commands each end in ``|| <name>_rc=$?``; the step
    then exits with the scan's code if it failed and with the check's otherwise,
    as its last two commands. ``… check … || true`` followed by ``reach_rc=0``
    would pass a test that only looked for the names.
    """
    snapshot_at, _ = _command(scan, f"{REACH_SCRIPT} snapshot")
    scan_at, scan_command = _command(scan, "-input-mode openapi")
    check_at, check_command = _command(scan, f"{REACH_SCRIPT} check")

    assert snapshot_at < scan_at < check_at, f"{_id(scan)}: baseline, scan and check are out of order"
    assert re.search(r"\|\|\s*scan_rc=\$\?$", scan_command), f"{_id(scan)}: the scan's exit code is not kept"
    assert re.search(r"\|\|\s*reach_rc=\$\?$", check_command), f"{_id(scan)}: the check's exit code is not kept"
    floor = re.search(r"--min-tenant-2xx\s+(\d+)", check_command)
    assert floor is not None, f"{_id(scan)}: the reach check has no --min-tenant-2xx"
    assert int(floor.group(1)) >= 1, f"{_id(scan)}: a floor below 1 cannot fail"
    assert f'--auth-header-file "${HEADER_ENV}"' in check_command, (
        f"{_id(scan)}: the reach check must probe with the header file the scan sent"
    )
    assert scan.lines[-2:] == ['if (( scan_rc != 0 )); then exit "$scan_rc"; fi', 'exit "$reach_rc"'], (
        f"{_id(scan)}: the step must end by exiting with the scan's code if it failed, else the check's; "
        f"it ends with {scan.lines[-2:]}"
    )
    between = scan.lines[check_at + 1 : -2]
    assert not any("reach_rc=" in line or "scan_rc=" in line for line in between), (
        f"{_id(scan)}: an exit code is overwritten between the check and the exit: {between}"
    )


@pytest.mark.parametrize("job", sorted({(s.workflow, s.job) for s in OPENAPI_SCANS}), ids=lambda j: f"{j[0]}:{j[1]}")
def test_the_token_is_redacted_before_anything_is_archived(job: tuple[str, str]) -> None:
    """nuclei copies the ``-H`` header into the raw request of every match it writes."""
    scans = [s for s in OPENAPI_SCANS if (s.workflow, s.job) == job]
    job_steps = [s for s in STEPS if (s.workflow, s.job) == job]
    last_scan = max(s.index for s in scans)
    uploads = [s.index for s in job_steps if s.uses.startswith(("actions/upload-artifact", "github/codeql-action"))]
    redactions = [s for s in job_steps if f"{REACH_SCRIPT} redact" in s.run]

    assert len(redactions) == 1, f"{job}: expected one redaction step, found {[s.name for s in redactions]}"
    redaction = redactions[0]
    assert redaction.index > last_scan, f"{job}: the redaction runs before the last OpenAPI scan"
    assert all(redaction.index < u for u in uploads), f"{job}: something is uploaded before the redaction"
    assert redaction.env.get(HEADER_ENV) == scans[0].env.get(HEADER_ENV), f"{job}: it redacts another token file"
    _, command = _command(redaction, f"{REACH_SCRIPT} redact")
    missing = set().union(*(_outputs(s) for s in scans)) - set(command.split())
    assert not missing, f"{job}: the redaction skips files an OpenAPI scan writes: {sorted(missing)}"


@pytest.mark.parametrize("job", sorted({(s.workflow, s.job) for s in OPENAPI_SCANS}), ids=lambda j: f"{j[0]}:{j[1]}")
def test_nothing_is_uploaded_unless_the_redaction_succeeded(job: tuple[str, str]) -> None:
    """A red scan must still be redacted, and a failed redaction must upload nothing (fail closed)."""
    job_steps = [s for s in STEPS if (s.workflow, s.job) == job]
    redaction = next(s for s in job_steps if f"{REACH_SCRIPT} redact" in s.run)
    assert re.search(r"\balways\(\)", redaction.condition), (
        f"{job}: the redaction does not run with `if: always()` — a red scan would skip it while the archive uploads"
    )
    assert redaction.step_id, f"{job}: the redaction has no `id:`, so no upload can depend on its outcome"
    gate = re.compile(rf"steps\.{re.escape(redaction.step_id)}\.outcome\s*==\s*'success'")
    ungated = [
        s.name
        for s in job_steps
        if s.index > redaction.index and s.uses.startswith("actions/upload-artifact") and not gate.search(s.condition)
    ]
    assert not ungated, f"{job}: uploads that do not wait for a successful redaction: {ungated}"


def _token_minutes() -> int:
    document = yaml.safe_load(SCAN_STACK_OVERRIDE.read_text())
    environment = document["services"]["backend"].get("environment") or {}
    value = environment.get("ACCESS_TOKEN_EXPIRE_MINUTES")
    assert value is not None, (
        f"{SCAN_STACK_OVERRIDE.name}: no ACCESS_TOKEN_EXPIRE_MINUTES — the production 15 minutes is shorter "
        "than the fast OpenAPI pass alone"
    )
    return int(value)


@pytest.mark.parametrize("job", sorted({(s.workflow, s.job) for s in OPENAPI_SCANS}), ids=lambda j: f"{j[0]}:{j[1]}")
def test_the_token_outlives_the_last_scan(job: tuple[str, str]) -> None:
    scans = [s for s in OPENAPI_SCANS if (s.workflow, s.job) == job]
    seed = _seed_step(scans[0])
    assert seed is not None
    last = max(s.index for s in scans)
    window = [s for s in STEPS if (s.workflow, s.job) == job and seed.index <= s.index <= last]
    unbounded = [s.name for s in window if s.timeout_minutes is None]
    assert not unbounded, f"{job}: steps without a timeout-minutes between seeding and the last scan: {unbounded}"
    minutes = sum(int(s.timeout_minutes or 0) for s in window)

    assert minutes <= _token_minutes(), (
        f"{job}: the steps from seeding to the last OpenAPI scan may take {minutes} minutes, the token lives "
        f"{_token_minutes()} (ACCESS_TOKEN_EXPIRE_MINUTES in {SCAN_STACK_OVERRIDE.name}) — raise the lifetime "
        "with the step limits"
    )


def _convert(job: tuple[str, str], document: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    """Run the jq program with which *job* writes ``openapi.json`` on *document*."""
    writers = [
        s for s in STEPS if (s.workflow, s.job) == job and re.search(r"(?m)openapi-raw\.json > openapi\.json$", s.run)
    ]
    assert len(writers) == 1, f"{job}: expected one step writing openapi.json, found {[s.name for s in writers]}"
    program = re.search(r"jq '\n(.*?)\n\s*' openapi-raw\.json > openapi\.json", writers[0].run, re.S)
    assert program is not None, f"{job}: no jq program found in {writers[0].name!r}"
    return subprocess.run(  # noqa: S603
        ["jq", program.group(1)],  # noqa: S607
        input=json.dumps(document),
        capture_output=True,
        text=True,
        check=False,
    )


JOBS = sorted({(s.workflow, s.job) for s in OPENAPI_SCANS})


@pytest.mark.parametrize("job", JOBS, ids=lambda j: f"{j[0]}:{j[1]}")
def test_the_scanner_cannot_leave_its_own_tenant(job: tuple[str, str]) -> None:
    other = "/api/v1/t/{tenant_slug}/sites"
    result = _convert(job, {"openapi": "3.1.0", "paths": {LEAVE_PATH: {"post": {}, "get": {}}, other: {"get": {}}}})

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["paths"] == {LEAVE_PATH: {"get": {}}, other: {"get": {}}}


@pytest.mark.parametrize("job", JOBS, ids=lambda j: f"{j[0]}:{j[1]}")
def test_a_moved_leave_route_stops_the_conversion(job: tuple[str, str]) -> None:
    """An exclusion that matches nothing would hand the renamed route back to the scanner."""
    result = _convert(job, {"openapi": "3.1.0", "paths": {"/api/v1/tenants/{tenant_slug}/quit": {"post": {}}}})

    assert result.returncode != 0
    assert LEAVE_PATH in result.stderr
