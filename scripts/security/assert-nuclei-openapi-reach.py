"""Prove that a Nuclei OpenAPI pass reached the tenant-scoped handlers (#3273).

Until #3273 the post-merge OpenAPI scan read none of its fixtures (the file was
not in the form nuclei reads) and sent no credentials (nuclei v3.11.1 puts no
header on the wire from the document's security scheme). It probed
``/api/v1/t/string/…`` without a token, the backend answered 401 before any
handler ran, and the lane stayed green — nothing in it could tell a scan of the
handlers from a scan of the 401 gate.

This script is that missing control. It reads the backend's own counter,
``http_requests_total{method,handler,status}`` (NFR-007; ``handler`` is the
route PATTERN, ``app/observability/metrics.py``), from the scan stack's metrics
listener — before a pass (``snapshot``) and after it (``check``):

* **reach** — the 2xx answers on routes under ``/api/v1/t/{tenant_slug}/``
  between the two snapshots must reach ``--min-tenant-2xx``. Such an answer
  needs a token the backend accepts AND a tenant slug the caller belongs to, so
  an unauthenticated pass and a pass on a placeholder slug both count zero.
  Measured on the backend side, it does not depend on WHY nuclei dropped an
  input — a later nuclei that ignores the file or the header in a new way fails
  here as well.
* **still authenticated** — after the pass, one GET of ``--probe-path`` with the
  same header file must answer 200. A fuzzer holding a valid token can revoke it
  (``logout-all``), delete the fixture tenant or the account, or simply outlive
  it; the reach count alone would not show that the second half of a pass ran
  anonymously.

It writes the reason in words (``::error title=…``) and returns 1 when either
fails, 2 on a usage or input error. The header file's content never reaches the
output.

Spec: spec/nfr/NFR-014_Nuclei-Security-Scanning.md §4.3
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from urllib import error, request

TENANT_PREFIX = "/api/v1/t/{tenant_slug}/"
METRIC = "http_requests_total"
_SAMPLE = re.compile(
    r"^(?P<name>[A-Za-z_:][A-Za-z0-9_:]*)(?:\{(?P<labels>.*)\})?\s+(?P<value>\S+)(?:\s+\S+)?$"
)
_LABEL = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)="((?:[^"\\]|\\.)*)"')

Key = tuple[str, str, str]


def parse_counter(text: str, metric: str = METRIC) -> dict[Key, float]:
    """``(method, handler, status) -> value`` of one counter in a Prometheus text exposition."""
    samples: dict[Key, float] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _SAMPLE.match(line)
        if not match or match.group("name") != metric:
            continue
        labels = {
            name: value.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
            for name, value in _LABEL.findall(match.group("labels") or "")
        }
        key = (
            labels.get("method", ""),
            labels.get("handler", ""),
            labels.get("status", ""),
        )
        samples[key] = samples.get(key, 0.0) + float(match.group("value"))
    return samples


def delta(before: dict[Key, float], after: dict[Key, float]) -> dict[Key, float]:
    """Per-series increase. A series that shrank (a restarted backend) counts from zero."""
    out: dict[Key, float] = {}
    for key, value in after.items():
        previous = before.get(key, 0.0)
        out[key] = value - previous if value >= previous else value
    return out


def tenant_counts(increase: dict[Key, float]) -> tuple[int, int, int]:
    """``(2xx, 401, all)`` on tenant-scoped routes."""
    ok = unauthorised = total = 0.0
    for (_method, handler, status), value in increase.items():
        if not handler.startswith(TENANT_PREFIX):
            continue
        total += value
        if status.startswith("2"):
            ok += value
        elif status == "401":
            unauthorised += value
    return int(ok), int(unauthorised), int(total)


def read_header_file(path: Path) -> dict[str, str]:
    """The ``Name: value`` lines nuclei's ``-H <file>`` sends; refuses a file without one."""
    headers: dict[str, str] = {}
    for line in path.read_text().splitlines():
        name, sep, value = line.partition(":")
        if sep and name.strip():
            headers[name.strip()] = value.strip()
    if not headers:
        raise ValueError(f"{path} holds no 'Name: value' header line")
    return headers


def fetch(
    url: str, headers: dict[str, str] | None = None, timeout: float = 10.0
) -> tuple[int, str]:
    req = request.Request(url, headers=headers or {}, method="GET")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode(errors="replace")
    except error.HTTPError as exc:
        return exc.code, ""


def _say(lines: Iterable[str], summary: Path | None) -> None:
    for line in lines:
        print(line, flush=True)
    if summary is not None:
        with summary.open("a") as handle:
            for line in lines:
                if not line.startswith("::"):
                    handle.write(f"{line}\n\n")


def cmd_snapshot(args: argparse.Namespace) -> int:
    status, body = fetch(args.metrics_url)
    if status != 200:
        print(
            f"::error title={args.label}: no metrics baseline::{args.metrics_url} answered {status}."
        )
        return 2
    Path(args.out).write_text(body)
    print(f"{args.label}: metrics baseline written to {args.out}.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    summary = Path(args.summary) if args.summary else None
    before_path = Path(args.before)
    if not before_path.is_file():
        print(
            f"::error title={args.label}: no metrics baseline::{before_path} does not exist — the pass did not start."
        )
        return 2
    status, body = fetch(args.metrics_url)
    if status != 200:
        print(
            f"::error title={args.label}: no metrics after the pass::{args.metrics_url} answered {status}."
        )
        return 2
    ok, unauthorised, total = tenant_counts(
        delta(parse_counter(before_path.read_text()), parse_counter(body))
    )

    try:
        headers = read_header_file(Path(args.auth_header_file))
    except (OSError, ValueError) as exc:
        print(f"::error title={args.label}: no auth header::{exc}")
        return 2
    probe_status, _ = fetch(args.base_url.rstrip("/") + args.probe_path, headers)

    failed = False
    lines = [
        (
            f"**{args.label} — reach:** {ok} answers 2xx on tenant-scoped routes "
            f"(floor {args.min_tenant_2xx}), {unauthorised} answered 401, {total} in all; "
            f"the fixture user's token answered {probe_status} on `{args.probe_path}` after the pass."
        )
    ]
    if ok < args.min_tenant_2xx:
        failed = True
        lines.append(
            f"::error title={args.label} did not reach the tenant-scoped handlers::"
            f"{ok} answers 2xx on /api/v1/t/{{tenant_slug}}/… routes during the pass, floor {args.min_tenant_2xx} "
            f"({unauthorised} of {total} answered 401). The scan probed the 401 gate or a placeholder tenant, "
            "not the handlers — check that required_openapi_params.yaml is in nuclei's var: form and that the "
            "pass carries -H with the fixture user's header file."
        )
    if probe_status != 200:
        failed = True
        lines.append(
            f"::error title={args.label} ended without a working token::"
            f"The fixture user's token answered {probe_status} on {args.probe_path} after the pass "
            "(expected 200). The token expired, or the scan revoked it or removed the fixture tenant, so part "
            "of the pass ran without credentials."
        )
    if not failed:
        lines.append(
            f"::notice title={args.label} reached the tenant-scoped handlers::{ok} answers 2xx."
        )
    _say(lines, summary)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    snap = sub.add_parser("snapshot", help="save the metrics exposition before a pass")
    snap.add_argument("--metrics-url", required=True)
    snap.add_argument("--out", required=True)
    snap.add_argument("--label", required=True)
    snap.set_defaults(func=cmd_snapshot)

    check = sub.add_parser("check", help="hold the pass against its baseline")
    check.add_argument("--metrics-url", required=True)
    check.add_argument("--before", required=True)
    check.add_argument("--min-tenant-2xx", type=int, required=True)
    check.add_argument("--auth-header-file", required=True)
    check.add_argument("--base-url", required=True)
    check.add_argument("--probe-path", required=True)
    check.add_argument("--label", required=True)
    check.add_argument("--summary")
    check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    if getattr(args, "min_tenant_2xx", 1) < 1:
        parser.error("--min-tenant-2xx must be at least 1 — a floor of 0 cannot fail")
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
