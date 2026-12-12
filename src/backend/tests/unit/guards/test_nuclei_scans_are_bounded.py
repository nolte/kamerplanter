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

5. A ``-dast`` scan does not run timing oracles at the surface rate (#3269,
   second half). The first two runs that finished ended red on 100 and 235
   ``time-based-sqli`` matches that were latency under 255 requests per second.
   So every ``-dast`` scan either excludes the time-based templates
   (``-exclude-id "$VAR"``) or runs exactly them (``-template-id "$VAR"``); an
   excluding pass is followed, in the same job, by the pass that runs the same
   set; ``$VAR`` is the output of a step that derives the set with
   ``scripts/security/list-nuclei-time-based-templates.py`` — never a literal
   list, which a template-pin bump would silently outdate; and the time-based
   pass stays at or below :data:`TIME_BASED_RATE_CEILING` requests per second
   and :data:`TIME_BASED_IN_FLIGHT_CEILING` requests in flight.
6. Every result file a bounded scan writes is known to everything that reads
   result files: the artefact upload lists it; each step that reads one scan's
   JSONL reads them all; each SARIF is removed when its scan did not finish
   and has a ``hashFiles()``-guarded upload. A third scan whose findings never
   reach the verdict step is a scan that cannot fail.
7. A ``-dast`` scan carries ``-no-mhe`` (#3281). Without it nuclei flags the
   host after 30 errors in a row and drops payloads until an in-flight answer
   clears the flag, counting each dropped payload as a request. Run 48985806950
   logged that skip in the fast pass and was green. The stack is the lane's
   own; a payload it was never sent is coverage the run only claims.

WHAT THIS GUARD DOES NOT SEE. Named here because a sweep is only as complete as
the spelling it matches:

* a scan started from inside a called script or a composite action — only
  ``run:`` blocks of ``.github/workflows/*.yml`` are read;
* a scan that is not the command word of its line — ``sudo nuclei …``,
  ``cd x && nuclei …``, ``time nuclei …``. None exists today; matching the
  word anywhere reports the ``echo`` texts that mention it;
* the short spelling ``-nmhe`` of rule 7's flag — it is reported as missing,
  which is the safe side;
* a scanner other than nuclei. ZAP has its own budget guard,
  ``test_zap_hooks_scan_budget.py``;
* that the fast pass refuses an EMPTY id set, and that a zero-result SARIF is
  written on a push only — both are shell inside the steps, held by reading;
* whether the two passes really ADD UP to the single one. That needs the
  template checkout; the workflow step "Split the dast templates by oracle"
  proves it on every run with ``nuclei -tl``;
* whether the derivation script recognises every spelling of a timing oracle —
  its own docstring names what it matches, ``test_list_nuclei_time_based_templates.py``
  holds those spellings;
* whether a budget is ENOUGH. That is a measurement on a runner, and the
  bounded runner prints it into every run's summary.
"""

from __future__ import annotations

import math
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

SPLITTER = "scripts/security/list-nuclei-time-based-templates.py"

#: Requests per second a time-based pass may start. The only rate this stack is
#: known to carry without latency is the HTTP-surface scan's 50 per second (10
#: errors in 9105 requests, run 48965314175, other templates); the false
#: positives appeared at 255. Nothing in between is measured, so the ceiling is
#: the known-good figure and not a tuned one.
TIME_BASED_RATE_CEILING = 50

#: ``-c`` x ``-bulk-size`` x ``-payload-concurrency``: the requests a stalling
#: backend has to hold at once. nuclei's defaults are 25 x 25 x 25.
TIME_BASED_IN_FLIGHT_CEILING = 50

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
_NOT_A_SCAN = frozenset({"-validate", "-version", "-ut", "-update-templates", "-h", "-help", "-tl", "-template-list"})


@dataclass(frozen=True)
class Scan:
    workflow: str
    job: str
    step: str
    step_index: int
    budget_seconds: int | None  # None: not under the bounded runner
    step_timeout_minutes: int | None
    command: tuple[str, ...] = ()  # the nuclei command itself, `nuclei` first
    env: tuple[tuple[str, str], ...] = ()  # the step's `env:`
    log: str | None = None  # the bounded runner's `--log`, basename

    def flag(self, name: str) -> str | None:
        """The token after ``name``, or None. ``-o`` and ``-sarif-export`` values keep their quotes."""
        if name not in self.command[:-1]:
            return None
        return self.command[self.command.index(name) + 1]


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


def _scan_budget(tokens: list[str]) -> tuple[bool, int | None, list[str]]:
    """``(is a nuclei scan, its budget in seconds or None, the nuclei command)`` for one command.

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
        return False, None, []
    if len(command) == 1 or _NOT_A_SCAN.intersection(command[1:]):
        return False, None, []  # a bare word, or `nuclei -validate` / `nuclei -version`
    if "--budget-seconds" not in head[:-1]:
        return True, None, command
    value = head[head.index("--budget-seconds") + 1]
    return True, int(value) if value.isdigit() and int(value) > 0 else None, command


def scans_of(workflow: str, document: dict[str, Any]) -> list[Scan]:
    found: list[Scan] = []
    for job_id, job in (document.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        for index, step in enumerate(job.get("steps") or []):
            if not isinstance(step, dict) or not isinstance(step.get("run"), str):
                continue
            for tokens in _logical_lines(step["run"]):
                is_scan, budget, command = _scan_budget(tokens)
                if is_scan:
                    timeout = step.get("timeout-minutes")
                    env = step.get("env") if isinstance(step.get("env"), dict) else {}
                    found.append(
                        Scan(
                            workflow=workflow,
                            job=str(job_id),
                            step=str(step.get("name", f"steps[{index}]")),
                            step_index=index,
                            budget_seconds=budget,
                            step_timeout_minutes=timeout if isinstance(timeout, int) else None,
                            command=tuple(command),
                            env=tuple((str(k), str(v)) for k, v in env.items()),
                            log=_basename(tokens[tokens.index("--log") + 1]) if "--log" in tokens[:-1] else None,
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
    findings.extend(_timing_oracle_findings(workflow, document, scans))
    findings.extend(_result_file_findings(workflow, document, scans))
    return findings


_VARIABLE = re.compile(r'^"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?"$')
_STEP_OUTPUT = re.compile(r"^\$\{\{\s*steps\.([A-Za-z0-9_-]+)\.outputs\.[A-Za-z0-9_-]+\s*\}\}$")


def _derived_by_the_splitter(scan: Scan, token: str, job: dict[str, Any]) -> bool:
    """``token`` is ``"$VAR"`` and ``VAR`` is an output of an EARLIER step that runs the splitter.

    Which output it is, and that the step writes the splitter's line into it, is not checked.
    """
    variable = _VARIABLE.match(token)
    if not variable:
        return False
    source = _STEP_OUTPUT.match(dict(scan.env).get(variable.group(1), ""))
    if not source:
        return False
    return any(
        isinstance(step, dict)
        and index < scan.step_index
        and step.get("id") == source.group(1)
        and any(SPLITTER in " ".join(tokens) for tokens in _logical_lines(str(step.get("run", ""))))
        for index, step in enumerate(job.get("steps") or [])
    )


def _int_flag(scan: Scan, name: str) -> int | None:
    value = scan.flag(name)
    return int(value) if value is not None and value.isdigit() else None


def _timing_oracle_findings(workflow: str, document: dict[str, Any], scans: list[Scan]) -> list[str]:
    findings: list[str] = []
    jobs = document.get("jobs") or {}
    for scan in scans:
        if "-dast" not in scan.command:
            continue
        where = f"{scan.workflow}: job {scan.job!r}, step {scan.step!r}"
        if "-no-mhe" not in scan.command:
            findings.append(
                f"{where} is a -dast scan without -no-mhe — nuclei would skip the lane's own stack after 30 "
                f"errors in a row and count the payloads it dropped as requests (#3281)"
            )
        excluded, selected = scan.flag("-exclude-id"), scan.flag("-template-id")
        if (excluded is None) == (selected is None):
            findings.append(
                f"{where} is a -dast scan that neither excludes the time-based templates (-exclude-id) nor runs "
                f"exactly them (-template-id) — at the surface rate a timing oracle matches on latency (#3269: 100 "
                f"and 235 false `time-based-sqli` criticals)"
            )
            continue
        token = excluded if excluded is not None else selected
        assert token is not None
        if not _derived_by_the_splitter(scan, token, jobs[scan.job]):
            findings.append(
                f"{where} takes its time-based template set from {token}, which is not the output of a step that "
                f"runs {SPLITTER} before it — a hand-kept list goes stale with the next template-pin bump"
            )
        siblings = [other for other in scans if other.job == scan.job and "-dast" in other.command]
        if excluded is not None:
            if not any(o.step_index > scan.step_index and o.flag("-template-id") == excluded for o in siblings):
                findings.append(
                    f"{where} excludes {excluded} and no later step of the job runs that set (-template-id "
                    f"{excluded}) — the excluded templates would run nowhere"
                )
            continue
        if not any(o.step_index < scan.step_index and o.flag("-exclude-id") == selected for o in siblings):
            findings.append(
                f"{where} runs {selected} and no earlier step of the job excludes that set — the templates would "
                f"run twice, once at the surface rate"
            )
        rate = _int_flag(scan, "-rate-limit")
        if rate is None or rate > TIME_BASED_RATE_CEILING:
            findings.append(
                f"{where} is the time-based pass and has -rate-limit {scan.flag('-rate-limit')} — it needs an "
                f"explicit rate of at most {TIME_BASED_RATE_CEILING} per second (nuclei's default is 150)"
            )
        in_flight = [_int_flag(scan, name) for name in ("-c", "-bulk-size", "-payload-concurrency")]
        if None in in_flight or math.prod(n for n in in_flight if n is not None) > TIME_BASED_IN_FLIGHT_CEILING:
            findings.append(
                f"{where} is the time-based pass and has -c {scan.flag('-c')} x -bulk-size "
                f"{scan.flag('-bulk-size')} x -payload-concurrency {scan.flag('-payload-concurrency')} — all three "
                f"must be set and their product at most {TIME_BASED_IN_FLIGHT_CEILING}, or a stalling backend holds "
                f"nuclei's default 25 x 25 x 25 requests"
            )
    return findings


def _basename(token: str | None) -> str | None:
    return token.strip("\"'").rsplit("/", 1)[-1] if token else None


def _bodies(document: dict[str, Any]) -> list[tuple[str, str, int, dict[str, Any], str]]:
    """``(job id, step name, step index, step, executable text)`` for every step with a ``run`` or a ``script``."""
    out = []
    for job_id, job in (document.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        for index, step in enumerate(job.get("steps") or []):
            if not isinstance(step, dict):
                continue
            run = "\n".join(" ".join(tokens) for tokens in _logical_lines(str(step.get("run", ""))))
            script = str((step.get("with") or {}).get("script", "")) if isinstance(step.get("with"), dict) else ""
            out.append((str(job_id), str(step.get("name", f"steps[{index}]")), index, step, run + "\n" + script))
    return out


def _result_file_findings(workflow: str, document: dict[str, Any], scans: list[Scan]) -> list[str]:
    findings: list[str] = []
    bounded = [scan for scan in scans if scan.budget_seconds is not None]
    bodies = _bodies(document)
    for job_id in sorted({scan.job for scan in bounded}):
        mine = [scan for scan in bounded if scan.job == job_id]
        jsonl = [name for name in (_basename(scan.flag("-o")) for scan in mine) if name]
        uploads = "\n".join(
            str((step.get("with") or {}).get("path", ""))
            for job, _name, _index, step, _text in bodies
            if job == job_id and str(step.get("uses", "")).startswith("actions/upload-artifact@")
        ).split()
        for scan in mine:
            where = f"{workflow}: job {job_id!r}, step {scan.step!r}"
            for name in (_basename(scan.flag("-o")), _basename(scan.flag("-sarif-export"))):
                if name and name not in uploads:
                    findings.append(f"{where} writes {name}, which the job's upload-artifact step does not list")
            sarif = _basename(scan.flag("-sarif-export"))
            if not sarif:
                continue
            dropped = any(
                job == job_id
                and index > scan.step_index
                and re.search(rf"\brm\b[^\n]*(?<![A-Za-z0-9._-]){re.escape(sarif)}", text)
                for job, _name, index, _step, text in bodies
            )
            if not dropped:
                findings.append(
                    f"{where} exports {sarif} and no later step removes it when the scan did not finish — a "
                    f"partial SARIF would close the alerts the stopped scan never reached"
                )
            guard = f"hashFiles('{sarif}')"
            if not any(guard in str(step.get("if", "")) for _job, _name, _index, step, _text in bodies):
                findings.append(f"{where} exports {sarif} and no step uploads it under `{guard} != ''`")
        for job, name, _index, _step, text in bodies:
            mentioned = [f for f in jsonl if re.search(rf"(?<![\w-]){re.escape(f)}", text)]
            writers = {scan.step for scan in mine}
            # A step that reads one scan's JSONL TOGETHER WITH that scan's run log is
            # about that scan alone (the coverage assertion). Everything else that
            # reads a result file is a consumer of findings and must read them all.
            about_one_scan = len(mentioned) == 1 and any(
                _basename(scan.flag("-o")) == mentioned[0] and scan.log and scan.log in text for scan in mine
            )
            if mentioned and name not in writers and not about_one_scan and len(mentioned) != len(jsonl):
                missing = sorted(set(jsonl) - set(mentioned))
                findings.append(
                    f"{workflow}: job {job!r}, step {name!r} reads {sorted(mentioned)} but not {missing} — the "
                    f"findings of that scan would never reach it"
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
        assert [scan.step for scan in postmerge] == [
            "Run Nuclei (HTTP surface)",
            "Run Nuclei (OpenAPI surface)",
            "Run Nuclei (OpenAPI surface, time-based templates)",
        ]
        assert all(scan.budget_seconds for scan in postmerge), postmerge
        # Rule 5 has something to hold: one excluding pass, one selecting pass, same set.
        fast, slow = postmerge[1], postmerge[2]
        assert fast.flag("-exclude-id") == slow.flag("-template-id") == '"$TIME_BASED_IDS"'
        # Rule 6 has something to hold: three result pairs.
        assert [scan.flag("-o") for scan in postmerge] == [
            '"$GITHUB_WORKSPACE/results.jsonl"',
            "openapi-results.jsonl",
            "openapi-time-results.jsonl",
        ]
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
    "  nuclei -u http://127.0.0.1:8000 -tags exposure\n"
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

    def test_listing_templates_is_not_a_scan(self) -> None:
        """`nuclei -tl` prints what the filters select and sends nothing — the split step's proof."""
        assert scans_of("w.yml", _job(limit=30, scan="nuclei -t ./t/dast -dast -duc -tl </dev/null\n")) == []

    def test_a_commented_out_scan_is_not_a_scan(self) -> None:
        assert scans_of("w.yml", _job(limit=30, scan="# nuclei -u http://127.0.0.1:8000\necho done\n")) == []


_RUNNER = "./scripts/security/run-nuclei-bounded.sh --label x --budget-seconds 600 --log run.log -- "
_FAST = (
    _RUNNER + 'nuclei -l openapi.json -dast -exclude-id "$IDS" -rate-limit 300 -no-mhe -j -o fast.jsonl '
    "-sarif-export fast.sarif"
)
_SLOW = _RUNNER + (
    'nuclei -l openapi.json -dast -template-id "$IDS" -rate-limit 25 -c 1 -bulk-size 5 -payload-concurrency 5 '
    "-no-mhe -j -o slow.jsonl -sarif-export slow.sarif"
)
_IDS_ENV = {"IDS": "${{ steps.split.outputs.ids }}"}


def _two_pass(
    *,
    fast: str | None = _FAST,
    slow: str | None = _SLOW,
    split_run: str = 'ids="$(python3 scripts/security/list-nuclei-time-based-templates.py ./t/dast)"',
    env: dict[str, str] | None = None,
    drop: str = 'rm -f "$GITHUB_WORKSPACE/fast.sarif"\nrm -f "$GITHUB_WORKSPACE/slow.sarif"',
    paths: str = "fast.jsonl\nfast.sarif\nslow.jsonl\nslow.sarif",
    verdict: str = "for f in fast.jsonl slow.jsonl; do jq . $f; done",
    report_sarif: tuple[str, ...] = ("fast.sarif", "slow.sarif"),
    script: str = "const files = ['fast.jsonl', 'slow.jsonl'];",
) -> dict[str, Any]:
    env = _IDS_ENV if env is None else env
    steps: list[dict[str, Any]] = [{"id": "split", "run": split_run}]
    if fast is not None:
        steps.append({"name": "Fast", "env": env, "run": fast})
    if slow is not None:
        steps.append({"name": "Slow", "env": env, "run": slow})
    steps += [
        {"name": "Drop", "if": "always()", "run": drop},
        {"name": "Archive", "if": "always()", "uses": "actions/upload-artifact@0123", "with": {"path": paths}},
        {"name": "Verdict", "if": "always()", "run": verdict},
    ]
    report = [{"name": f"Upload {n}", "if": f"always() && hashFiles('{n}') != ''"} for n in report_sarif]
    report.append({"name": "Issue", "uses": "actions/github-script@0123", "with": {"script": script}})
    return {"jobs": {"scan": {"timeout-minutes": 60, "steps": steps}, "report": {"steps": report}}}


class TestTimingOraclesGetTheirOwnPass:
    """Rule 5. The planted shapes are the ones the post-merge lane had, or nearly had."""

    def test_the_two_pass_shape_is_clean(self) -> None:
        assert findings_of("w.yml", _two_pass(), {}) == []

    @pytest.mark.parametrize("which", ["fast", "slow"])
    def test_a_dast_scan_that_may_drop_its_own_host_is_a_finding(self, which: str) -> None:
        """Rule 7, #3281: both passes of develop before this change."""
        passes = {"fast": _FAST, "slow": _SLOW}
        passes[which] = passes[which].replace(" -no-mhe", "")
        findings = findings_of("w.yml", _two_pass(**passes), {})
        assert len(findings) == 1, findings
        assert "is a -dast scan without -no-mhe" in findings[0]
        assert f"step {which.capitalize()!r}" in findings[0]

    def test_the_single_pass_that_produced_the_false_positives_is_a_finding(self) -> None:
        """develop before this change: one -dast scan at 300, no exclusion."""
        single = (
            _RUNNER + "nuclei -l openapi.json -dast -rate-limit 300 -no-mhe -j -o fast.jsonl -sarif-export fast.sarif"
        )
        document = _two_pass(
            fast=single,
            slow=None,
            drop='rm -f "$GITHUB_WORKSPACE/fast.sarif"',
            paths="fast.jsonl fast.sarif",
            verdict="jq . fast.jsonl",
            report_sarif=("fast.sarif",),
            script="['fast.jsonl']",
        )
        findings = findings_of("w.yml", document, {})
        assert len(findings) == 1, findings
        assert "neither excludes the time-based templates" in findings[0]

    def test_excluding_without_a_pass_that_runs_the_set_is_a_finding(self) -> None:
        document = _two_pass(
            slow=None,
            drop='rm -f "$GITHUB_WORKSPACE/fast.sarif"',
            paths="fast.jsonl fast.sarif",
            verdict="jq . fast.jsonl",
            report_sarif=("fast.sarif",),
            script="['fast.jsonl']",
        )
        findings = findings_of("w.yml", document, {})
        assert len(findings) == 1, findings
        assert "the excluded templates would run nowhere" in findings[0]

    def test_the_two_passes_must_name_the_same_set(self) -> None:
        findings = findings_of("w.yml", _two_pass(slow=_SLOW.replace('"$IDS"', '"$OTHER"')), {})
        assert any("would run nowhere" in f for f in findings), findings
        assert any("no earlier step of the job excludes that set" in f for f in findings), findings

    def test_the_time_based_pass_must_come_after_the_fast_one(self) -> None:
        document = _two_pass()
        steps = document["jobs"]["scan"]["steps"]
        steps[1], steps[2] = steps[2], steps[1]
        findings = findings_of("w.yml", document, {})
        assert any("no later step of the job runs that set" in f for f in findings), findings

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param({"IDS": "time-based-sqli"}, id="a literal in env"),
            pytest.param({}, id="no env at all"),
            pytest.param({"IDS": "${{ steps.other.outputs.ids }}"}, id="another step's output"),
        ],
    )
    def test_the_set_must_be_derived_by_the_splitter(self, source: dict[str, str]) -> None:
        findings = findings_of("w.yml", _two_pass(env=source), {})
        assert len(findings) == 2, findings  # once per pass
        assert all("a hand-kept list goes stale" in f for f in findings)

    def test_a_splitter_step_behind_the_scans_derives_nothing_for_them(self) -> None:
        document = _two_pass()
        steps = document["jobs"]["scan"]["steps"]
        steps.append(steps.pop(0))
        assert sum("a hand-kept list goes stale" in f for f in findings_of("w.yml", document, {})) == 2

    def test_a_literal_id_list_on_the_command_line_is_a_finding(self) -> None:
        document = _two_pass(
            fast=_FAST.replace('"$IDS"', "time-based-sqli"), slow=_SLOW.replace('"$IDS"', "time-based-sqli")
        )
        assert sum("a hand-kept list goes stale" in f for f in findings_of("w.yml", document, {})) == 2

    def test_a_step_that_only_mentions_the_splitter_in_a_comment_does_not_derive_anything(self) -> None:
        document = _two_pass(split_run="# python3 scripts/security/list-nuclei-time-based-templates.py\nids=x")
        assert sum("a hand-kept list goes stale" in f for f in findings_of("w.yml", document, {})) == 2

    @pytest.mark.parametrize(("rate", "red"), [("50", False), ("51", True), ('"$RATE"', True)])
    def test_the_time_based_pass_has_a_low_explicit_rate(self, rate: str, red: bool) -> None:
        findings = findings_of("w.yml", _two_pass(slow=_SLOW.replace("-rate-limit 25", f"-rate-limit {rate}")), {})
        assert bool(findings) is red, findings

    def test_a_time_based_pass_without_a_rate_runs_at_nuclei_s_default(self) -> None:
        findings = findings_of("w.yml", _two_pass(slow=_SLOW.replace("-rate-limit 25 ", "")), {})
        assert len(findings) == 1
        assert "explicit rate of at most 50" in findings[0]

    @pytest.mark.parametrize(
        ("flags", "red"),
        [
            ("-c 1 -bulk-size 5 -payload-concurrency 10", False),
            ("-c 1 -bulk-size 5 -payload-concurrency 11", True),
            ("-c 2 -bulk-size 5 -payload-concurrency 5", False),
            ("-c 3 -bulk-size 5 -payload-concurrency 5", True),
            ("-bulk-size 5 -payload-concurrency 5", True),
            ("-c 1 -bulk-size 5", True),
            ("", True),
        ],
    )
    def test_the_time_based_pass_bounds_what_is_in_flight(self, flags: str, red: bool) -> None:
        slow = _SLOW.replace("-c 1 -bulk-size 5 -payload-concurrency 5", flags)
        findings = findings_of("w.yml", _two_pass(slow=slow), {})
        assert bool(findings) is red, findings


class TestEveryResultFileIsKnownDownstream:
    """Rule 6. Each test removes the new file from ONE consumer."""

    def test_the_upload_must_list_both_files_of_every_scan(self) -> None:
        findings = findings_of("w.yml", _two_pass(paths="fast.jsonl\nfast.sarif\nslow.jsonl"), {})
        assert findings == [
            "w.yml: job 'scan', step 'Slow' writes slow.sarif, which the job's upload-artifact step does not list"
        ]

    def test_the_sarif_of_an_unfinished_scan_must_be_dropped(self) -> None:
        findings = findings_of("w.yml", _two_pass(drop='rm -f "$GITHUB_WORKSPACE/fast.sarif"'), {})
        assert len(findings) == 1
        assert "exports slow.sarif and no later step removes it" in findings[0]

    def test_a_name_that_merely_ends_like_the_file_is_not_its_removal(self) -> None:
        """`results.sarif` is the tail of `openapi-results.sarif`: removing the longer one is not removing it."""
        document = _two_pass(drop='rm -f "$GITHUB_WORKSPACE/fast.sarif" very-slow.sarif')
        findings = findings_of("w.yml", document, {})
        assert len(findings) == 1
        assert "exports slow.sarif and no later step removes it" in findings[0]

    def test_a_mention_outside_the_rm_line_is_not_its_removal(self) -> None:
        document = _two_pass(drop='rm -f "$GITHUB_WORKSPACE/fast.sarif"\necho slow.sarif stays')
        assert any("no later step removes it" in f for f in findings_of("w.yml", document, {}))

    def test_every_sarif_needs_a_guarded_upload(self) -> None:
        findings = findings_of("w.yml", _two_pass(report_sarif=("fast.sarif",)), {})
        assert findings == [
            "w.yml: job 'scan', step 'Slow' exports slow.sarif and no step uploads it under "
            "`hashFiles('slow.sarif') != ''`"
        ]

    def test_the_verdict_step_must_read_every_jsonl(self) -> None:
        findings = findings_of("w.yml", _two_pass(verdict="for f in fast.jsonl; do jq . $f; done"), {})
        assert len(findings) == 1
        assert "step 'Verdict' reads ['fast.jsonl'] but not ['slow.jsonl']" in findings[0]

    def test_a_step_about_one_scan_and_its_own_log_is_not_a_consumer_of_findings(self) -> None:
        """The coverage assertion reads results.jsonl and nuclei-run.log of ONE scan, by design."""
        document = _two_pass(fast=_FAST.replace("--log run.log", "--log fast-run.log"))
        document["jobs"]["scan"]["steps"].append(
            {"name": "Assert", "run": "assert.sh --log fast-run.log --results fast.jsonl"}
        )
        assert findings_of("w.yml", document, {}) == []
        document["jobs"]["scan"]["steps"][-1]["run"] = "assert.sh --results fast.jsonl"
        assert len(findings_of("w.yml", document, {})) == 1

    def test_the_issue_script_in_another_job_must_read_every_jsonl(self) -> None:
        findings = findings_of("w.yml", _two_pass(script="const files = ['fast.jsonl'];"), {})
        assert len(findings) == 1
        assert "job 'report', step 'Issue' reads ['fast.jsonl'] but not ['slow.jsonl']" in findings[0]
