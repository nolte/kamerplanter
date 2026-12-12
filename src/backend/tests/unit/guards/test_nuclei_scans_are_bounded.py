"""#3269 — a nuclei scan in a workflow carries its own clock, and the job's limit sits above it.

**The class this file refuses.** A scan step whose only bound is the job's
``timeout-minutes``. When such a scan overruns, the job is cancelled, the
``if: always()`` steps after it do not run, nothing is uploaded, and the run
reads ``cancelled`` — indistinguishable from a superseded one. The post-merge
lane did exactly that on every push from 2026-08-07 to 2026-12-11: 981 runs,
960 cancelled, 21 failed, none succeeded. Its OpenAPI scan needed at least 40
minutes at the configured rate limit and had less than 25.

**What is held, per workflow job.**

1. Every step that starts a nuclei SCAN runs it under
   ``scripts/security/run-nuclei-bounded.sh --budget-seconds N``, or is listed
   in :data:`_EXEMPT` with the measurement that argues for it. A scan is ANY
   ``nuclei`` command that is not one of the known non-scanning calls
   (:data:`_NOT_A_SCAN`: ``-validate``, ``-version``, a template update). The
   definition is negative on purpose: the first draft of this file recognised a
   scan by its target flag (``-u``, ``-l``) and did not see the nightly, which
   passes its targets as ``"${target_args[@]}"`` — an unknown spelling must
   count as a scan, not as nothing.
2. A step-level ``timeout-minutes`` on such a step, if present, lies at least a
   minute BEHIND the budget. A step timeout fails the step too, but without the
   sentence the bounded runner writes — it must be the backstop, not the bound.
3. The job's ``timeout-minutes`` exists and covers the sum of its scan budgets
   plus :data:`HEADROOM_MINUTES` for everything that is not a scan. Raising a
   budget without raising the job limit recreates the defect one level up, and
   this is where that edit goes red.
4. After the last scan step the job still uploads its artefacts under
   ``if: always()`` — the bound is only worth having if what the scan wrote
   survives it.

WHAT THIS GUARD DOES NOT SEE. Named here because a sweep is only as complete as
the spelling it matches:

* a scan started from inside a called script or a composite action — only
  ``run:`` blocks of ``.github/workflows/*.yml`` are read;
* a scan that is not the command word of its line — ``sudo nuclei …``,
  ``cd x && nuclei …``, ``time nuclei …``. None exists today; matching the
  word anywhere reports the ``echo`` texts that mention it;
* a scanner other than nuclei. ZAP has its own budget guard,
  ``test_zap_hooks_scan_budget.py``;
* whether a budget is ENOUGH. That is a measurement on a runner, and the
  bounded runner prints it into every run's summary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[5]
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

BOUNDED_RUNNER = "scripts/security/run-nuclei-bounded.sh"

#: Minutes a job needs besides its scans: stack bring-up, template clone,
#: verdict, upload, teardown. Measured on the post-merge lane 2026-12-05 ..
#: 2026-12-11 at 2:59-3:39 before the first scan and under a minute after the
#: last; ten leaves room for a cold image build.
HEADROOM_MINUTES = 10

#: ``(workflow file, job id, step name) -> why this scan may run unbounded``.
#: An entry is an argued exception with a measurement in it, not a parser
#: work-around; one that matches no unbounded scan any more is stale and fails.
_EXEMPT: dict[tuple[str, str, str], str] = {
    ("security-nuclei-nightly.yml", "nuclei-full-scan", "Run Nuclei (full profile)"): (
        "Measured 2026-12-04 .. 2026-12-11: eight consecutive scheduled runs, all green, each about 8.5 minutes "
        "end to end (the scan step itself 4:22 in run 48784283006) under a 60-minute job limit — a factor of "
        "seven. It has no OpenAPI scan, which is the one whose volume grows with the API. Left unbounded in "
        "#3269 so that a fix for the post-merge lane does not edit a lane that works; bound it when it is next "
        "touched."
    ),
}

#: Flags that make a ``nuclei`` command something other than a scan.
_NOT_A_SCAN = frozenset({"-validate", "-version", "-ut", "-update-templates", "-h", "-help"})


@dataclass(frozen=True)
class Scan:
    workflow: str
    job: str
    step: str
    step_index: int
    budget_seconds: int | None  # None: not under the bounded runner
    step_timeout_minutes: int | None


def _logical_lines(script: str) -> list[list[str]]:
    """The script's commands as token lists: comments dropped, ``\\``-continuations joined."""
    joined = re.sub(r"\\\n", " ", script)
    lines = []
    for raw in joined.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped.split())
    return lines


def _scan_budget(tokens: list[str]) -> tuple[bool, int | None]:
    """``(is a nuclei scan, its budget in seconds or None)`` for one command.

    ``nuclei`` must be the COMMAND WORD — the first token, or the first token
    after the bounded runner's ``--``. The word also occurs in ``echo`` texts
    and error messages of these workflows, and a mention is not a scan.
    """
    head: list[str] = []
    command = tokens
    if tokens and tokens[0].endswith(BOUNDED_RUNNER) and "--" in tokens:
        split = tokens.index("--")
        head, command = tokens[:split], tokens[split + 1 :]
    if not command or command[0] != "nuclei":
        return False, None
    if len(command) == 1 or _NOT_A_SCAN.intersection(command[1:]):
        return False, None  # a bare word, or `nuclei -validate` / `nuclei -version`
    if "--budget-seconds" not in head[:-1]:
        return True, None
    value = head[head.index("--budget-seconds") + 1]
    return True, int(value) if value.isdigit() and int(value) > 0 else None


def scans_of(workflow: str, document: dict[str, Any]) -> list[Scan]:
    found: list[Scan] = []
    for job_id, job in (document.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        for index, step in enumerate(job.get("steps") or []):
            if not isinstance(step, dict) or not isinstance(step.get("run"), str):
                continue
            for tokens in _logical_lines(step["run"]):
                is_scan, budget = _scan_budget(tokens)
                if is_scan:
                    timeout = step.get("timeout-minutes")
                    found.append(
                        Scan(
                            workflow=workflow,
                            job=str(job_id),
                            step=str(step.get("name", f"steps[{index}]")),
                            step_index=index,
                            budget_seconds=budget,
                            step_timeout_minutes=timeout if isinstance(timeout, int) else None,
                        )
                    )
    return found


def findings_of(workflow: str, document: dict[str, Any], exempt: dict[tuple[str, str, str], str]) -> list[str]:
    findings: list[str] = []
    scans = scans_of(workflow, document)
    jobs = document.get("jobs") or {}
    for scan in scans:
        where = f"{scan.workflow}: job {scan.job!r}, step {scan.step!r}"
        if scan.budget_seconds is None:
            if (scan.workflow, scan.job, scan.step) not in exempt:
                findings.append(
                    f"{where} starts a nuclei scan whose only clock is the job limit — an overrun cancels the job "
                    f"and takes the artefacts with it (#3269). Run it under {BOUNDED_RUNNER} --budget-seconds N, "
                    f"or argue the exception in _EXEMPT"
                )
            continue
        if scan.step_timeout_minutes is not None and scan.step_timeout_minutes * 60 < scan.budget_seconds + 60:
            findings.append(
                f"{where} has timeout-minutes: {scan.step_timeout_minutes} against a {scan.budget_seconds}-second "
                f"budget — the step timeout would fire first and the run would lose the bounded runner's verdict; "
                f"keep it at least a minute behind the budget"
            )

    for job_id in sorted({scan.job for scan in scans if scan.budget_seconds is not None}):
        job = jobs[job_id]
        bounded = [scan for scan in scans if scan.job == job_id and scan.budget_seconds is not None]
        budget_minutes = -(-sum(scan.budget_seconds or 0 for scan in bounded) // 60)
        limit = job.get("timeout-minutes")
        if not isinstance(limit, int):
            findings.append(f"{workflow}: job {job_id!r} runs bounded nuclei scans but has no timeout-minutes")
        elif limit < budget_minutes + HEADROOM_MINUTES:
            findings.append(
                f"{workflow}: job {job_id!r} has timeout-minutes: {limit}, but its nuclei scan budgets add up to "
                f"{budget_minutes} minutes and bring-up, verdict and upload need {HEADROOM_MINUTES} more — the job "
                f"limit would cancel the run before a scan can report its own overrun (#3269)"
            )
        last = max(scan.step_index for scan in scans if scan.job == job_id)
        uploads_after = [
            step
            for step in (job.get("steps") or [])[last + 1 :]
            if isinstance(step, dict)
            and str(step.get("uses", "")).startswith("actions/upload-artifact@")
            and "always()" in str(step.get("if", ""))
        ]
        if not uploads_after:
            findings.append(
                f"{workflow}: job {job_id!r} has no `if: always()` upload-artifact step after its last nuclei "
                f"scan — a scan that fails at its budget would leave nothing behind"
            )
    return findings


def stale_exemptions(all_scans: list[Scan], exempt: dict[tuple[str, str, str], str]) -> list[str]:
    unbounded = {(scan.workflow, scan.job, scan.step) for scan in all_scans if scan.budget_seconds is None}
    return [
        f"_EXEMPT[{key!r}] matches no unbounded nuclei scan any more — delete it"
        for key in sorted(exempt)
        if key not in unbounded
    ]


def _real() -> dict[str, dict[str, Any]]:
    """Every workflow, parsed. No pre-filter on the file text: prose mentions nuclei too."""
    return {path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(WORKFLOW_DIR.glob("*.y*ml"))}


class TestTheRepository:
    def test_every_nuclei_scan_is_bounded_and_fits_under_its_job_limit(self) -> None:
        findings = [f for name, document in _real().items() for f in findings_of(name, document, _EXEMPT)]
        assert findings == [], "\n".join(findings)

    def test_no_exemption_outlives_the_scan_it_argues_for(self) -> None:
        scans = [scan for name, document in _real().items() for scan in scans_of(name, document)]
        assert stale_exemptions(scans, _EXEMPT) == []
        assert all(len(reason) >= 80 for reason in _EXEMPT.values()), "an exemption is an argument, not a flag"

    def test_the_sweep_sees_the_scans_it_is_about(self) -> None:
        """Non-vacuity: a parser that matched nothing would pass every rule above."""
        scans = [scan for name, document in _real().items() for scan in scans_of(name, document)]
        by_workflow = {
            name: [scan for scan in scans if scan.workflow == name]
            for name in ("security-nuclei-postmerge.yml", "security-nuclei-nightly.yml")
        }
        postmerge = by_workflow["security-nuclei-postmerge.yml"]
        assert [scan.step for scan in postmerge] == ["Run Nuclei (HTTP surface)", "Run Nuclei (OpenAPI surface)"]
        assert all(scan.budget_seconds for scan in postmerge), postmerge
        assert [scan.step for scan in by_workflow["security-nuclei-nightly.yml"]] == ["Run Nuclei (full profile)"]
        # `nuclei -validate` in security-nuclei-templates.yml is not a scan.
        assert not [scan for scan in scans if scan.workflow == "security-nuclei-templates.yml"]


def _job(*, limit: int | None, scan: str, step_timeout: int | None = None, upload_if: str | None = "always()") -> dict:
    step: dict[str, Any] = {"name": "Scan", "run": scan}
    if step_timeout is not None:
        step["timeout-minutes"] = step_timeout
    upload: dict[str, Any] = {"uses": "actions/upload-artifact@0123456789abcdef"}
    if upload_if is not None:
        upload["if"] = upload_if
    job: dict[str, Any] = {"steps": [{"run": "nuclei -validate -t templates/"}, step, upload]}
    if limit is not None:
        job["timeout-minutes"] = limit
    return {"jobs": {"scan": job}}


_BOUNDED = (
    "./scripts/security/run-nuclei-bounded.sh \\\n"
    "  --label x --budget-seconds {budget} --log run.log \\\n"
    "  -- \\\n"
    "  nuclei -l openapi.json -input-mode openapi -dast\n"
)
# The pre-#3269 shape of the step, verbatim in structure.
_UNBOUNDED = (
    'cd "$GITHUB_WORKSPACE"\nnuclei \\\n  -t ./nuclei-templates/dast \\\n  -l openapi.json \\\n  -rate-limit 50\n'
)


class TestTheRules:
    def test_the_pre_3269_step_is_a_finding(self) -> None:
        findings = findings_of("w.yml", _job(limit=30, scan=_UNBOUNDED), {})
        assert len(findings) == 1
        assert "whose only clock is the job limit" in findings[0]

    def test_the_same_scan_under_the_bounded_runner_is_not(self) -> None:
        assert findings_of("w.yml", _job(limit=30, scan=_BOUNDED.format(budget=1200)), {}) == []

    def test_an_exemption_silences_exactly_its_step_and_goes_stale_with_it(self) -> None:
        exempt = {("w.yml", "scan", "Scan"): "measured"}
        document = _job(limit=30, scan=_UNBOUNDED)
        assert findings_of("w.yml", document, exempt) == []
        assert stale_exemptions(scans_of("w.yml", document), exempt) == []
        bounded = _job(limit=30, scan=_BOUNDED.format(budget=1200))
        assert stale_exemptions(scans_of("w.yml", bounded), exempt) == [
            "_EXEMPT[('w.yml', 'scan', 'Scan')] matches no unbounded nuclei scan any more — delete it"
        ]

    @pytest.mark.parametrize(("limit", "red"), [(29, True), (30, False)])
    def test_the_job_limit_must_cover_the_budgets_plus_headroom(self, limit: int, red: bool) -> None:
        """1200 s is 20 minutes; with ten of headroom the floor is 30."""
        findings = findings_of("w.yml", _job(limit=limit, scan=_BOUNDED.format(budget=1200)), {})
        assert bool(findings) is red, findings
        if red:
            assert "would cancel the run before a scan can report its own overrun" in findings[0]

    def test_a_job_without_a_limit_is_a_finding(self) -> None:
        findings = findings_of("w.yml", _job(limit=None, scan=_BOUNDED.format(budget=60)), {})
        assert findings == ["w.yml: job 'scan' runs bounded nuclei scans but has no timeout-minutes"]

    @pytest.mark.parametrize(("step_timeout", "red"), [(20, True), (21, False)])
    def test_a_step_timeout_must_stay_behind_the_budget(self, step_timeout: int, red: bool) -> None:
        document = _job(limit=40, scan=_BOUNDED.format(budget=1200), step_timeout=step_timeout)
        findings = findings_of("w.yml", document, {})
        assert bool(findings) is red, findings

    @pytest.mark.parametrize("upload_if", [None, "success()"])
    def test_the_artefacts_must_survive_a_failed_scan(self, upload_if: str | None) -> None:
        document = _job(limit=40, scan=_BOUNDED.format(budget=1200), upload_if=upload_if)
        findings = findings_of("w.yml", document, {})
        assert len(findings) == 1
        assert "would leave nothing behind" in findings[0]

    def test_a_budget_that_is_not_a_number_does_not_count_as_a_bound(self) -> None:
        findings = findings_of("w.yml", _job(limit=30, scan=_BOUNDED.format(budget='"$BUDGET"')), {})
        assert len(findings) == 1
        assert "whose only clock is the job limit" in findings[0]

    def test_a_scan_whose_targets_come_from_an_array_is_still_a_scan(self) -> None:
        """The nightly's spelling — the one a target-flag match did not see."""
        script = (
            'nuclei \\\n  -t ./nuclei-templates \\\n  "${target_args[@]}" \\\n  -rate-limit 100 2>&1 | tee run.log\n'
        )
        findings = findings_of("w.yml", _job(limit=60, scan=script), {})
        assert len(findings) == 1
        assert "whose only clock is the job limit" in findings[0]

    def test_a_commented_out_scan_is_not_a_scan(self) -> None:
        assert scans_of("w.yml", _job(limit=30, scan="# nuclei -u http://127.0.0.1:8000\necho done\n")) == []
