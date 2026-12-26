#!/usr/bin/env bash
# Sample what the scan-stack backend does while a scan runs (#3284).
#
# WHY: the fast OpenAPI pass of the post-merge Nuclei lane loses about one
# probe in six to a 10 s client timeout (run 49010431742: 109460 requests,
# 19211 errors, every logged error a timeout, none after 7:30 of 10:26).
# The scanner's log says THAT a probe was not answered, never why. Whether a
# few routes are slow, or every route is, or the process stalls, is only
# visible from the backend's side. This script records that side:
#
#   * live.tsv          one line per interval: seconds since start, the
#                       liveness probe's time and status, and the requests
#                       the backend reports as in progress
#                       (read the time only where the status is 200: the
#                       probe shares the scanner's address, and a rate
#                       limiter's fast 429 is not a liveness latency)
#   * metrics-NNNN.prom.gz  the backend's Prometheus exposition at that
#                       moment (http_request_duration_seconds by method,
#                       route pattern and status), NNNN = seconds since start
#
# The difference of two snapshots is the latency per route in between.
#
# IT NEVER FAILS: a sample that cannot be taken is a line that says so. The
# scan's verdict belongs to the scan; a sampler that could turn the step red
# would make the lane less reliable in order to explain it.
#
# IT RUNS UNTIL IT IS KILLED. The caller starts it in the background and
# kills it when the scan is done.
#
# usage: sample-backend-latency.sh --metrics-url URL --live-url URL --out DIR [--interval SECONDS]
set -u

metrics_url="" live_url="" out="" interval=30
while [[ $# -gt 0 ]]; do
  case "$1" in
    --metrics-url) metrics_url="$2"; shift 2 ;;
    --live-url) live_url="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --interval) interval="$2"; shift 2 ;;
    *) echo "sample-backend-latency: unknown argument '$1'" >&2; exit 2 ;;
  esac
done
if [[ -z "$metrics_url" || -z "$live_url" || -z "$out" ]]; then
  echo "sample-backend-latency: --metrics-url, --live-url and --out are required" >&2
  exit 2
fi
if ! [[ "$interval" =~ ^[1-9][0-9]*$ ]]; then
  echo "sample-backend-latency: --interval must be a positive integer, got '$interval'" >&2
  exit 2
fi

mkdir -p "$out"
printf 'elapsed_s\tlive_seconds\tlive_status\tin_progress\n' > "$out/live.tsv"
start=$SECONDS

while true; do
  elapsed=$((SECONDS - start))
  # %{http_code} is 000 when no answer came within the limit.
  live="$(curl -s -o /dev/null -m 10 -w '%{time_total}\t%{http_code}' "$live_url" 2>/dev/null)" || true
  [[ -n "$live" ]] || live=$'-\t000'
  snapshot="$out/$(printf 'metrics-%04d.prom' "$elapsed")"
  in_progress="-"
  # Downloaded under a `.part` name: killing this script does not kill a curl
  # in flight, so a file that is still `.part` in the artefact is a cut-off
  # snapshot and not one to read.
  if curl -s -f -m 10 -o "$snapshot.part" "$metrics_url" 2>/dev/null; then
    in_progress="$(awk '/^http_requests_in_progress\{/ { sum += $NF; seen = 1 } END { if (seen) print sum; else print "-" }' "$snapshot.part")"
    mv "$snapshot.part" "$snapshot"
    gzip -f "$snapshot"
  else
    rm -f "$snapshot.part"
  fi
  printf '%s\t%s\t%s\n' "$elapsed" "$live" "$in_progress" >> "$out/live.tsv"
  sleep "$interval"
done
