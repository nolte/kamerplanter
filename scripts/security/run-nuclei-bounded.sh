#!/usr/bin/env bash
# Run one Nuclei scan under a wall-clock budget, and end with a verdict either
# way (#3269).
#
# THE PROBLEM THIS EXISTS FOR, measured rather than assumed.
#
# The post-merge lane's OpenAPI scan had no bound of its own; the only clock on
# it was the job's `timeout-minutes`. From the day the lane became post-merge
# (2026-08-07) to 2026-12-11 not one of its 981 push runs succeeded: 960 ended
# `cancelled`, 21 failed. In each run whose step timings were still retrievable
# (48876585817, 48751961921, 48148999850, 47536726869) everything before the
# OpenAPI scan was done after about six and a half minutes, the scan then ran
# until the job limit, and NOTHING after it executed — no coverage verdict, no artefact
# upload, no teardown — although all of those steps carry `if: always()`. The
# job's log was not retrievable either. So the HTTP-surface results that had
# been produced by the seventh minute of the run were lost with it, and the report job
# saw "no results file" for a scan that had half happened.
#
# A job-level timeout is therefore not a verdict: it reads as `cancelled`, which
# is what a superseded run looks like, and it takes the artefacts with it. The
# bound has to sit INSIDE the step, around the one process that can overrun, so
# that the step fails, the `always()` steps after it still run, and the run ends
# red with a sentence saying what happened.
#
# WHAT IT DOES
#
#   - runs the command after `--` under coreutils `timeout`: SIGINT at the
#     budget, SIGKILL 30 seconds later if it has not exited. Measured on the
#     pinned v3.11.1, three stops: nuclei exits within a second of the SIGINT
#     and its `-o` JSONL is on disk (it is written as findings occur). The
#     `-sarif-export` file is NOT dependable after a stop — present in one of
#     the three — so a consumer must treat it as optional, as the report job's
#     `hashFiles()` guard already does;
#   - tees the combined output to --log, so the artefact carries what nuclei
#     said about itself;
#   - reads nuclei's own progress from the last `-stats -stats-json` line in that
#     log and says it in the verdict. Pass those two flags in the command; the
#     verdict degrades to "no progress line" without them, it does not fail.
#
# NUCLEI'S `total` IS AN ESTIMATE, AND A LOW ONE. Measured against the pinned
# v3.11.1 with the `dast` templates and this repository's OpenAPI document: the
# stats line announced `"total":"69186"`, and the last line of a complete scan
# read `"requests":"121830"`, `"percent":"176"`. The verdict therefore reports the
# requests SENT and quotes nuclei's figure as nuclei's, never as a remainder.
#
# A SCAN THAT FINISHES TOO EARLY IS NOT A RESULT EITHER. Nuclei skips a host
# after 30 errors by default (`-max-host-error`), and a scan with nothing left
# to scan exits 0 — `assert-nuclei-coverage.sh` records that measurement for
# dead targets. Where the caller knows roughly how many requests a real scan
# sends, `--min-requests` turns "finished, exit 0, having sent almost nothing"
# into a failure. It needs the stats flags: without a progress line the floor
# cannot be confirmed, and unconfirmed is a failure, not a pass.
#
# A CLEAN SCAN LEAVES NO SARIF, AND THAT KEEPS OLD ALERTS OPEN. Nuclei writes
# no `-sarif-export` file for a scan without a match (measured again
# 2026-12-12: 8015 requests, 0 matches, no file). With nothing to upload, the
# Code Scanning category is never refreshed and the alerts of an earlier run
# stay open, looking current — which is what would have happened to the 100
# and 235 false `time-based-sqli` alerts of runs 48965314175 and 48970578162
# once the fast pass stopped running that template. `--empty-sarif FILE`
# writes a zero-result SARIF there, and ONLY on the full success verdict: the
# scan exited 0 inside its budget AND met --min-requests. It therefore refuses
# to be used without --min-requests — a scan whose coverage nothing confirmed
# must not be able to tell Code Scanning that nothing is wrong. An existing,
# non-empty FILE is nuclei's own and is left alone.
#
# EXIT CODES
#   0    the scan finished inside the budget, exited 0, and met --min-requests
#   124  the budget ran out — a FAILED scan, not a clean one
#   125  the scan finished but sent fewer requests than --min-requests, or
#        printed no progress line to hold the floor against
#   2    usage error
#   else nuclei's own non-zero exit code, passed through

set -euo pipefail

usage() {
  cat >&2 <<'USAGE'
Usage: run-nuclei-bounded.sh --budget-seconds N --log FILE [--label TEXT]
                             [--summary FILE] [--min-requests N]
                             [--empty-sarif FILE] [--kill-after-seconds N]
                             -- COMMAND [ARG ...]

  --budget-seconds      wall-clock budget for COMMAND, a positive integer.
  --log                 where COMMAND's combined stdout+stderr is written (it is
                        also passed through to this script's stdout).
  --label               free text naming the scan, used in every message.
  --summary             append a one-paragraph Markdown verdict here
                        ($GITHUB_STEP_SUMMARY).
  --min-requests        fail a scan that finished having sent fewer requests
                        than this, per nuclei's last stats line. Needs
                        `-stats -stats-json` in COMMAND.
  --empty-sarif         write a zero-result SARIF at FILE when the scan
                        succeeded (exit 0, in budget, floor met) and nuclei
                        wrote none there. Requires --min-requests.
  --kill-after-seconds  grace between SIGINT and SIGKILL (default 30).
USAGE
}

budget=""
log=""
label="Nuclei scan"
summary=""
kill_after=30
min_requests=""
empty_sarif=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --budget-seconds|--log|--label|--summary|--kill-after-seconds|--min-requests|--empty-sarif)
      if [[ $# -lt 2 ]]; then
        echo "::error::run-nuclei-bounded.sh: $1 needs a value" >&2
        exit 2
      fi
      ;;&
    --budget-seconds) budget="${2:-}"; shift 2 ;;
    --log) log="${2:-}"; shift 2 ;;
    --label) label="${2:-}"; shift 2 ;;
    --summary) summary="${2:-}"; shift 2 ;;
    --kill-after-seconds) kill_after="${2:-}"; shift 2 ;;
    --min-requests) min_requests="${2:-}"; shift 2 ;;
    --empty-sarif) empty_sarif="${2:-}"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    --) shift; break ;;
    *) echo "::error::run-nuclei-bounded.sh: unknown argument '$1'" >&2; usage; exit 2 ;;
  esac
done

if [[ ! "$budget" =~ ^[1-9][0-9]*$ ]]; then
  echo "::error::run-nuclei-bounded.sh: --budget-seconds must be a positive integer, got '${budget}'" >&2
  exit 2
fi
if [[ ! "$kill_after" =~ ^[1-9][0-9]*$ ]]; then
  echo "::error::run-nuclei-bounded.sh: --kill-after-seconds must be a positive integer, got '${kill_after}'" >&2
  exit 2
fi
if [[ -n "$min_requests" && ! "$min_requests" =~ ^[1-9][0-9]*$ ]]; then
  echo "::error::run-nuclei-bounded.sh: --min-requests must be a positive integer, got '${min_requests}'" >&2
  exit 2
fi
if [[ -n "$empty_sarif" && -z "$min_requests" ]]; then
  echo "::error::run-nuclei-bounded.sh: --empty-sarif needs --min-requests — a clean result must rest on confirmed coverage" >&2
  exit 2
fi
if [[ -z "$log" ]]; then
  echo "::error::run-nuclei-bounded.sh: --log is required" >&2
  exit 2
fi
if [[ $# -eq 0 ]]; then
  echo "::error::run-nuclei-bounded.sh: no command after '--'" >&2
  usage
  exit 2
fi

started=$SECONDS
# `set +e` around the pipeline: its status IS the measurement, and `pipefail`
# would otherwise end the script before the verdict is written.
set +e
timeout --signal=INT --kill-after="${kill_after}s" "${budget}s" "$@" 2>&1 | tee "$log"
statuses=("${PIPESTATUS[@]}")
set -e
rc=${statuses[0]}
elapsed=$((SECONDS - started))

# The last stats line nuclei printed. With `-j`, findings are JSON lines on the
# same stream, so a line counts only when it carries the three stats keys.
progress="nuclei printed no progress line (run it with -stats -stats-json)"
stats="$(
  jq -R -c 'fromjson? | select(type == "object" and has("requests") and has("total") and has("percent"))' "$log" 2>/dev/null \
    | tail -n 1
)" || stats=""
requests_sent=""
if [[ -n "$stats" ]]; then
  requests_sent="$(jq -r '.requests | tostring' <<<"$stats")"
  progress="$(jq -r '"\(.requests) requests sent (nuclei estimated \(.total)), \(.matched // "0") matched, \(.errors // "0") errors, at \(.duration) of scan time"' <<<"$stats")"
fi

emit_summary() {
  [[ -n "$summary" ]] || return 0
  printf '%s\n\n' "$1" >> "$summary"
}

# 124: the budget ran out and nuclei honoured SIGINT. 137 AFTER the budget: it
# had to be killed at the end of the grace period (128 + SIGKILL). Both are the
# same verdict. A 137 BEFORE the budget is somebody else's SIGKILL — the
# kernel's OOM killer, typically — and falls through to "exited 137" below, so
# that the next adjustment is not aimed at a budget that was never reached.
if [[ "$rc" -eq 124 || ( "$rc" -eq 137 && "$elapsed" -ge "$budget" ) ]]; then
  message="${label} did not finish inside its ${budget}-second budget: ${progress}. This is a FAILED scan, not a clean one. Whatever it had written by then is archived with this run."
  echo "::error title=${label} exceeded its time budget::${message}"
  emit_summary "**${label}: FAILED — time budget exceeded.** ${message}"
  exit 124
fi

if [[ "$rc" -ne 0 ]]; then
  message="${label} exited ${rc} after ${elapsed} seconds: ${progress}."
  echo "::error title=${label} failed::${message}"
  emit_summary "**${label}: FAILED — exit ${rc}.** ${message}"
  exit "$rc"
fi

if [[ -n "$min_requests" ]]; then
  if [[ ! "$requests_sent" =~ ^[0-9]+$ ]]; then
    message="${label} exited 0 after ${elapsed} seconds, but ${progress} — the floor of ${min_requests} requests cannot be confirmed. Unconfirmed coverage is a FAILED scan, not a clean one."
    echo "::error title=${label} finished without a progress line::${message}"
    emit_summary "**${label}: FAILED — coverage unconfirmed.** ${message}"
    exit 125
  fi
  if [[ "$requests_sent" -lt "$min_requests" ]]; then
    message="${label} exited 0 after ${elapsed} seconds having sent only ${requests_sent} requests, below the floor of ${min_requests}: ${progress}. A scan that stops this early did not cover the surface it was given; this is a FAILED scan, not a clean one."
    echo "::error title=${label} finished below its request floor::${message}"
    emit_summary "**${label}: FAILED — below the request floor.** ${message}"
    exit 125
  fi
fi

message="${label} finished in ${elapsed} of ${budget} seconds: ${progress}."
echo "::notice title=${label} finished inside its budget::${message}"
emit_summary "**${label}: finished.** ${message}"

if [[ -n "$empty_sarif" ]]; then
  if [[ -s "$empty_sarif" ]]; then
    echo "Nuclei wrote its own SARIF at '${empty_sarif}'; not synthesising one."
  else
    jq -n --arg requests "$requests_sent" '{
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json",
        version: "2.1.0",
        runs: [{
          tool: {driver: {name: "nuclei", informationUri: "https://github.com/projectdiscovery/nuclei", rules: []}},
          invocations: [{
            executionSuccessful: true,
            workingDirectory: {uri: "file:///"},
            properties: {requestsSent: $requests}
          }],
          results: []
        }]
      }' > "$empty_sarif"
    echo "Wrote a zero-result SARIF to '${empty_sarif}' (finished scan, ${requests_sent} requests sent, no match)."
  fi
fi
