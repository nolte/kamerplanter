"""Selftests for ``scripts/security/run-nuclei-bounded.sh`` (#3269).

The script exists because a scan that overran used to take the whole job with
it: the job limit cancelled the run, the ``always()`` steps after the scan never
executed, and the lane read ``cancelled`` — what a superseded run looks like —
on every push from 2026-08-07 to 2026-12-11.

What is held here is the contract the workflow relies on, with a stand-in for
``nuclei`` so no scanner and no stack is needed:

* inside the budget: exit 0 and a notice;
* past the budget: exit 124, an ``::error`` that says so in words, and the
  partial log still on disk — including when the process ignores ``SIGINT`` and
  has to be killed;
* nuclei's own failure: its exit code, unchanged;
* finished, exit 0, but having sent next to nothing: exit 125 when the caller
  named a floor — and equally when there is no progress line to hold it against;
* the progress it quotes is nuclei's last STATS line, never a finding.

``test_an_overrun_is_a_failure_with_the_partial_log_kept`` is the regression;
``test_the_same_command_inside_its_budget_passes`` is its counter-proof — the
same command, the same script, only the budget differs.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "security" / "run-nuclei-bounded.sh"

# Verbatim key set of a `-stats -stats-json` line of nuclei v3.11.1, measured
# 2026-12-12 against this repository's OpenAPI document; only the numbers vary.
_STATS = (
    '{{"duration":"{duration}","errors":"{errors}","hosts":"887","matched":"{matched}",'
    '"percent":"{percent}","requests":"{requests}","rps":"45","startedAt":"2026-12-12T08:15:06+01:00",'
    '"templates":"45","total":"69186"}}'
)
EARLY = _STATS.format(duration="0:02:00", errors="358", matched="1", percent="7", requests="5452")
LATE = _STATS.format(duration="0:06:20", errors="2564", matched="8", percent="159", requests="110155")

# A finding as `-j` prints it on the same stream: a JSON object, but not a stats
# line. It carries none of `requests` / `total` / `percent`.
FINDING = '{"template-id":"time-based-sqli","info":{"severity":"critical"},"matched-at":"http://127.0.0.1:8000/x"}'

# Prints progress, then keeps scanning for eight seconds — the overrun.
SLOW_SCAN = (
    f"echo '[INF] Templates loaded for current scan: 45'; echo '{EARLY}'; echo '{LATE}'; echo '{FINDING}'; sleep 8"
)


def run(
    tmp_path: Path,
    command: str,
    *,
    budget: int = 10,
    kill_after: int = 1,
    summary: bool = True,
    min_answered: int | None = None,
    empty_sarif: Path | None = None,
) -> tuple[int, str, str, str]:
    """Invoke the script the way the workflow does; return (rc, stdout, log, summary)."""
    log = tmp_path / "run.log"
    summary_file = tmp_path / "summary.md"
    argv = [
        str(SCRIPT),
        "--label",
        "selftest scan",
        "--budget-seconds",
        str(budget),
        "--kill-after-seconds",
        str(kill_after),
        "--log",
        str(log),
    ]
    if summary:
        argv += ["--summary", str(summary_file)]
    if min_answered is not None:
        argv += ["--min-answered", str(min_answered)]
    if empty_sarif is not None:
        argv += ["--empty-sarif", str(empty_sarif)]
    argv += ["--", "bash", "-c", command]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
    return (
        proc.returncode,
        proc.stdout + proc.stderr,
        log.read_text() if log.exists() else "",
        summary_file.read_text() if summary_file.exists() else "",
    )


def test_an_overrun_is_a_failure_with_the_partial_log_kept(tmp_path: Path) -> None:
    """The regression: a scan past its budget ends RED, in words, with what it had written."""
    rc, out, log, summary = run(tmp_path, SLOW_SCAN, budget=3)

    assert rc == 124, out
    assert "::error title=selftest scan exceeded its time budget::" in out
    assert "did not finish inside its 3-second budget" in out
    assert "FAILED scan, not a clean one" in out
    # The partial output survived the stop — that is what the job limit lost.
    assert "Templates loaded for current scan: 45" in log
    assert "FAILED — time budget exceeded" in summary


def test_the_same_command_inside_its_budget_passes(tmp_path: Path) -> None:
    """The counter-proof: the script does not fail a scan that finished."""
    rc, out, log, summary = run(tmp_path, SLOW_SCAN, budget=20)

    assert rc == 0, out
    assert "::error" not in out
    assert "::notice title=selftest scan finished inside its budget::" in out
    assert "of 20 seconds" in out
    assert LATE in log
    assert "selftest scan: finished." in summary


def test_the_progress_quoted_is_the_last_stats_line_not_a_finding(tmp_path: Path) -> None:
    """`-j` prints findings as JSON on the same stream; the last JSON line is one here."""
    rc, out, _log, _summary = run(tmp_path, SLOW_SCAN, budget=3)

    assert rc == 124
    # LATE, not EARLY, and nuclei's estimate quoted as an estimate: 110155 sent
    # against an announced 69186 is the measured shape, not a typo.
    assert (
        "110155 requests counted by nuclei (it estimated 69186), 2564 errors, so at least 107591 answered; "
        "8 matched, at 0:06:20 of scan time"
    ) in out
    assert "5452 requests" not in out


def test_a_scan_that_ignores_sigint_is_killed_and_still_reported(tmp_path: Path) -> None:
    """A process that does not honour SIGINT must not be able to outlive the budget."""
    stubborn = f"trap '' INT; echo '{EARLY}'; sleep 30"
    started = time.monotonic()
    rc, out, _log, _summary = run(tmp_path, stubborn, budget=3, kill_after=1)
    elapsed = time.monotonic() - started

    assert rc == 124, out
    assert "did not finish inside its 3-second budget" in out
    assert "5452 requests counted by nuclei" in out
    assert elapsed < 15, f"the stubborn scan took {elapsed:.0f}s against a 3s budget + 1s grace"


def test_a_kill_before_the_budget_is_not_reported_as_an_overrun(tmp_path: Path) -> None:
    """SIGKILL three seconds into a 60-second budget is the OOM killer's shape, not a slow scan."""
    rc, out, _log, _summary = run(tmp_path, f"echo '{EARLY}'; kill -KILL $$", budget=60)

    assert rc == 137, out
    assert "selftest scan exited 137" in out
    assert "exceeded its time budget" not in out


def test_nuclei_s_own_failure_keeps_its_exit_code(tmp_path: Path) -> None:
    rc, out, _log, summary = run(tmp_path, "echo '[FTL] could not parse input file'; exit 3")

    assert rc == 3, out
    assert "::error title=selftest scan failed::selftest scan exited 3" in out
    assert "exceeded its time budget" not in out
    assert "FAILED — exit 3" in summary


def test_a_scan_without_stats_lines_still_gets_a_verdict(tmp_path: Path) -> None:
    """The stats flags are a courtesy to the reader, not a precondition of the bound."""
    rc, out, _log, _summary = run(tmp_path, f"echo '{FINDING}'; sleep 8", budget=3, summary=False)

    assert rc == 124, out
    assert "nuclei printed no progress line" in out


def test_a_scan_that_finishes_with_almost_nothing_answered_is_a_failure(tmp_path: Path) -> None:
    """Exit 0 after a handful of requests is what a dropped host looks like, not a clean surface."""
    blind = f"echo '{EARLY}'"  # 5452 requests, 358 errors, then a normal exit

    rc, out, _log, summary = run(tmp_path, blind, min_answered=10000)
    assert rc == 125, out
    assert "::error title=selftest scan finished below its answered-request floor::" in out
    assert "with only 5094 requests confirmed as answered, below the floor of 10000" in out
    assert "FAILED — below the answered-request floor" in summary

    # The counter-proof, same floor: a scan whose requests were answered passes.
    rc, out, _log, _summary = run(tmp_path, f"echo '{EARLY}'; echo '{LATE}'", min_answered=10000)
    assert rc == 0, out
    assert "::error" not in out

    # And without a floor the early exit is nuclei's business, as before.
    rc, out, _log, _summary = run(tmp_path, blind)
    assert rc == 0, out


def test_the_floor_is_held_against_answers_not_against_nuclei_s_request_counter(tmp_path: Path) -> None:
    """#3281: nuclei counts a failed request, and a payload it dropped, as a request AND as an error.

    Run 48985806950 was green on 109002 `requests` and 8307 `errors`, while nuclei
    had dropped the host for part of the scan. A floor held against `requests` cannot
    see that; one held against `requests - errors` can.
    """
    # The same request count as LATE, well above the floor — but most of it never answered.
    dropped = _STATS.format(duration="0:06:20", errors="60000", matched="0", percent="159", requests="110155")

    rc, out, _log, summary = run(tmp_path, f"echo '{dropped}'", min_answered=60000)
    assert rc == 125, out
    assert "with only 50155 requests confirmed as answered, below the floor of 60000" in out
    assert "FAILED — below the answered-request floor" in summary

    # The counter-proof: same floor, same request count, 2564 errors.
    rc, out, _log, _summary = run(tmp_path, f"echo '{LATE}'", min_answered=60000)
    assert rc == 0, out

    # More errors than requests (a failed request is counted twice) is zero answered, not a crash.
    dead = _STATS.format(duration="0:00:20", errors="220310", matched="0", percent="159", requests="110155")
    rc, out, _log, _summary = run(tmp_path, f"echo '{dead}'", min_answered=1)
    assert rc == 125, out
    assert "with only 0 requests confirmed as answered" in out

    # An error count that is not a number leaves the floor unconfirmed.
    odd = _STATS.format(duration="0:06:20", errors="n/a", matched="0", percent="159", requests="110155")
    rc, out, _log, _summary = run(tmp_path, f"echo '{odd}'", min_answered=1)
    assert rc == 125, out
    assert "cannot be confirmed" in out


def test_a_finished_scan_says_when_more_than_one_probe_in_a_hundred_went_unanswered(tmp_path: Path) -> None:
    """#3284: run 49010431742 was green and said nothing about 19211 probes that timed out.

    A failed probe was sent and never judged. The floor does not see it as long as
    enough others were answered; the scan stays green and says so in a warning.
    """
    lossy = _STATS.format(duration="0:10:26", errors="19211", matched="0", percent="159", requests="109460")
    rc, out, _log, summary = run(tmp_path, f"echo '{lossy}'", min_answered=60000)
    assert rc == 0, out
    assert "::warning title=selftest scan left probes unanswered::" in out
    assert "19211 of 109460 requests counted by nuclei ended in an error" in out
    assert "probes unanswered" in summary

    # The counter-proof: the HTTP-surface scan's ten refused connections on 9105 requests are not worth a line.
    quiet = _STATS.format(duration="0:02:53", errors="10", matched="0", percent="99", requests="9105")
    # Its own directory: the summary file is appended to, and the run above wrote the warning into it.
    (tmp_path / "quiet").mkdir()
    rc, out, _log, summary = run(tmp_path / "quiet", f"echo '{quiet}'", min_answered=1)
    assert rc == 0, out
    assert "::warning" not in out
    assert "probes unanswered" not in summary

    # Exactly one in a hundred is not "more than".
    edge = _STATS.format(duration="0:02:53", errors="100", matched="0", percent="99", requests="10000")
    rc, out, _log, _summary = run(tmp_path, f"echo '{edge}'")
    assert rc == 0, out
    assert "::warning" not in out

    # A failed scan keeps its one verdict: no warning on top of the error.
    rc, out, _log, _summary = run(tmp_path, f"echo '{lossy}'", min_answered=100000)
    assert rc == 125, out
    assert "::warning" not in out


def test_a_floor_without_a_progress_line_is_unconfirmed_not_passed(tmp_path: Path) -> None:
    rc, out, _log, _summary = run(tmp_path, "echo '[INF] Scan completed in 2ms. No results found.'", min_answered=1)

    assert rc == 125, out
    assert "the floor of 1 answered requests cannot be confirmed" in out


def test_a_clean_finished_scan_gets_a_zero_result_sarif(tmp_path: Path) -> None:
    """Nuclei writes no SARIF without a match; without one the category's old alerts never close."""
    sarif = tmp_path / "out.sarif"

    rc, out, _log, _summary = run(tmp_path, f"echo '{LATE}'", min_answered=10000, empty_sarif=sarif)

    assert rc == 0, out
    document = json.loads(sarif.read_text())
    assert document["version"] == "2.1.0"
    assert document["runs"][0]["results"] == []
    assert document["runs"][0]["tool"]["driver"]["name"] == "nuclei"
    assert document["runs"][0]["invocations"][0]["properties"] == {"requestsAnsweredAtLeast": "107591"}


@pytest.mark.parametrize(
    ("command", "budget", "expected_rc"),
    [
        pytest.param(f"echo '{LATE}'; sleep 8", 3, 124, id="stopped at its budget"),
        pytest.param(f"echo '{EARLY}'", 10, 125, id="finished below the floor"),
        pytest.param("echo no stats", 10, 125, id="finished without a progress line"),
        pytest.param(f"echo '{LATE}'; exit 3", 10, 3, id="nuclei failed"),
    ],
)
def test_no_other_verdict_may_tell_code_scanning_that_nothing_is_wrong(
    tmp_path: Path, command: str, budget: int, expected_rc: int
) -> None:
    """The safety property: the empty SARIF exists only behind the full success verdict."""
    sarif = tmp_path / "out.sarif"

    rc, out, _log, _summary = run(tmp_path, command, budget=budget, min_answered=10000, empty_sarif=sarif)

    assert rc == expected_rc, out
    assert not sarif.exists()


def test_nuclei_s_own_sarif_is_left_alone(tmp_path: Path) -> None:
    sarif = tmp_path / "out.sarif"
    sarif.write_text('{"runs":[{"results":[{"ruleId":"time-based-sqli"}]}]}')

    rc, out, _log, _summary = run(tmp_path, f"echo '{LATE}'", min_answered=10000, empty_sarif=sarif)

    assert rc == 0, out
    assert "time-based-sqli" in sarif.read_text()
    assert "not synthesising one" in out


def test_an_empty_sarif_without_a_floor_is_a_usage_error(tmp_path: Path) -> None:
    """Without --min-answered nothing confirmed the coverage the clean result would rest on."""
    sarif = tmp_path / "out.sarif"

    rc, out, _log, _summary = run(tmp_path, f"echo '{LATE}'", empty_sarif=sarif)

    assert rc == 2, out
    assert "--empty-sarif needs --min-answered" in out
    assert not sarif.exists()


def test_usage_errors_are_refused_before_anything_runs(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    base = [str(SCRIPT), "--log", str(tmp_path / "run.log")]
    command = ["--", "touch", str(marker)]

    for argv in (
        [*base, *command],  # no budget
        [*base, "--budget-seconds", "0", *command],
        [*base, "--budget-seconds", "15m", *command],
        [str(SCRIPT), "--budget-seconds", "5", *command],  # no log
        [*base, "--budget-seconds", "5"],  # no command
        [*base, "--budget-seconds", "5", "--bogus", *command],
        [*base, "--budget-seconds", "5", "--min-answered", "many", *command],
        [str(SCRIPT), "--budget-seconds", "5", "--log"],  # an option without its value
    ):
        proc = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=30)
        assert proc.returncode == 2, (argv, proc.stdout, proc.stderr)
        assert "::error::run-nuclei-bounded.sh:" in proc.stderr

    assert not marker.exists(), "a refused invocation still ran its command"
