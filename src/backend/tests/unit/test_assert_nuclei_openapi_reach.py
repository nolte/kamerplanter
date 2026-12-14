"""Selftests for ``scripts/security/assert-nuclei-openapi-reach.py`` (#3273).

The script is the lane's positive control: an OpenAPI pass counts as having
scanned the handlers only if the backend answered 2xx on tenant-scoped routes
during it, and only if the fixture user's token still works afterwards. Before
#3273 every request of the pass was answered 401 (no token, placeholder tenant
``string``) and the lane was green.

The stand-in backend below serves a Prometheus exposition and one probe route,
so neither a stack nor nuclei is needed. ``test_a_pass_answered_only_401_fails``
is the regression — the shape of every run before #3273;
``test_a_pass_that_reached_the_handlers_passes`` is its counter-proof — the same
script, only the counter values differ.
"""

from __future__ import annotations

import http.client
import importlib.util
import subprocess
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "security" / "assert-nuclei-openapi-reach.py"
TOKEN = "eyJhbGciOiJIUzI1NiJ9.fixture.sig"
PROBE = "/api/v1/t/nuclei-fixture/sites"


def exposition(series: dict[tuple[str, str, str], float]) -> str:
    lines = [
        "# HELP http_requests_total HTTP requests by method, route pattern and status code (NFR-007).",
        "# TYPE http_requests_total counter",
    ]
    for (method, handler, status), value in series.items():
        lines.append(f'http_requests_total{{handler="{handler}",method="{method}",status="{status}"}} {value}')
    # A histogram series of the same labels must not be read as the counter.
    lines.append(
        'http_request_duration_seconds_count{handler="/api/v1/t/{tenant_slug}/plants",method="GET",status="200"} 999.0'
    )
    return "\n".join(lines) + "\n"


BEFORE = {
    ("GET", "/api/v1/t/{tenant_slug}/sites", "200"): 3.0,  # the seeding step's own requests
    ("GET", "/api/v1/species/", "200"): 2.0,
}


@dataclass
class Backend:
    metrics: str = ""
    probe_status: int = 200
    tenants: str = "[]"
    seen_auth: list[str | None] = field(default_factory=list)
    url: str = ""


@pytest.fixture
def backend() -> Iterator[Backend]:
    state = Backend()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 — http.server's naming
            if self.path == "/metrics":
                body, status = state.metrics.encode(), 200
            elif self.path == PROBE:
                state.seen_auth.append(self.headers.get("Authorization"))
                body, status = b"[]", state.probe_status
            elif self.path == "/api/v1/tenants":
                body, status = state.tenants.encode(), 200
            else:
                body, status = b"", 404
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield state
    finally:
        server.shutdown()


def run(
    tmp_path: Path, backend: Backend, after: dict, *, min_2xx: int = 10, header: str | None = None
) -> subprocess.CompletedProcess[str]:
    before_file = tmp_path / "before.prom"
    header_file = tmp_path / "auth-header.txt"
    header_file.write_text(f"Authorization: Bearer {TOKEN}\n" if header is None else header)
    summary = tmp_path / "summary.md"

    backend.metrics = exposition(BEFORE)
    snap = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "snapshot",
            "--metrics-url",
            f"{backend.url}/metrics",
            "--out",
            str(before_file),
            "--label",
            "pass",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert snap.returncode == 0, snap.stdout + snap.stderr

    backend.metrics = exposition(after)
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "check",
            "--metrics-url",
            f"{backend.url}/metrics",
            "--before",
            str(before_file),
            "--min-tenant-2xx",
            str(min_2xx),
            "--auth-header-file",
            str(header_file),
            "--base-url",
            backend.url,
            "--probe-path",
            PROBE,
            "--label",
            "Nuclei OpenAPI-surface scan",
            "--summary",
            str(summary),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    result.summary = summary.read_text() if summary.exists() else ""  # type: ignore[attr-defined]
    return result


REACHED = {
    **BEFORE,
    ("GET", "/api/v1/t/{tenant_slug}/sites", "200"): 3.0 + 40,
    ("POST", "/api/v1/t/{tenant_slug}/plants", "422"): 25.0,
    ("GET", "/api/v1/t/{tenant_slug}/plants", "200"): 12.0,
}
ONLY_401 = {
    **BEFORE,
    ("GET", "/api/v1/t/{tenant_slug}/sites", "401"): 5000.0,
    ("DELETE", "/api/v1/t/{tenant_slug}/plants/{plant_key}", "401"): 4000.0,
}


def test_a_pass_that_reached_the_handlers_passes(tmp_path: Path, backend: Backend) -> None:
    result = run(tmp_path, backend, REACHED, min_2xx=50)

    assert result.returncode == 0, result.stdout
    assert "52 answers 2xx on tenant-scoped routes" in result.stdout
    assert backend.seen_auth == [f"Bearer {TOKEN}"]


def test_a_pass_answered_only_401_fails(tmp_path: Path, backend: Backend) -> None:
    result = run(tmp_path, backend, ONLY_401, min_2xx=1)

    assert result.returncode == 1
    assert "did not reach the tenant-scoped handlers" in result.stdout
    assert "9000 of 9000 answered 401" in result.stdout


def test_the_seeding_requests_before_the_pass_do_not_count(tmp_path: Path, backend: Backend) -> None:
    """The 3 tenant 2xx of the baseline are the seeding step's, not the scan's."""
    result = run(tmp_path, backend, BEFORE, min_2xx=1)

    assert result.returncode == 1
    assert "0 answers 2xx" in result.stdout


def test_2xx_outside_the_tenant_routes_do_not_count(tmp_path: Path, backend: Backend) -> None:
    after = {**BEFORE, ("GET", "/api/v1/species/", "200"): 50_000.0, ("GET", "/api/v1/tenants/", "200"): 10.0}

    result = run(tmp_path, backend, after, min_2xx=1)

    assert result.returncode == 1


def test_a_token_that_stopped_working_fails_even_with_reach(tmp_path: Path, backend: Backend) -> None:
    backend.probe_status = 401

    result = run(tmp_path, backend, REACHED, min_2xx=1)

    assert result.returncode == 1
    assert "ended without a working token" in result.stdout
    assert "answered 401" in result.stdout


def test_the_token_is_never_printed(tmp_path: Path, backend: Backend) -> None:
    backend.probe_status = 401
    result = run(tmp_path, backend, ONLY_401, min_2xx=1)

    assert TOKEN not in result.stdout + result.stderr + result.summary  # type: ignore[attr-defined]


def test_the_verdict_reaches_the_step_summary_without_workflow_commands(tmp_path: Path, backend: Backend) -> None:
    result = run(tmp_path, backend, REACHED, min_2xx=1)

    assert "reach:" in result.summary  # type: ignore[attr-defined]
    assert "::" not in result.summary  # type: ignore[attr-defined]


def test_a_header_file_without_a_header_is_an_input_error(tmp_path: Path, backend: Backend) -> None:
    result = run(tmp_path, backend, REACHED, min_2xx=1, header="")

    assert result.returncode == 2
    assert "no auth header" in result.stdout


def test_a_missing_baseline_is_an_input_error(tmp_path: Path, backend: Backend) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "check",
            "--metrics-url",
            f"{backend.url}/metrics",
            "--before",
            str(tmp_path / "absent.prom"),
            "--min-tenant-2xx",
            "1",
            "--auth-header-file",
            str(tmp_path / "h.txt"),
            "--base-url",
            backend.url,
            "--probe-path",
            PROBE,
            "--label",
            "pass",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "the pass did not start" in result.stdout


def test_a_floor_of_zero_is_refused(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "check",
            "--metrics-url",
            "http://x/metrics",
            "--before",
            "b",
            "--min-tenant-2xx",
            "0",
            "--auth-header-file",
            "h",
            "--base-url",
            "http://x",
            "--probe-path",
            PROBE,
            "--label",
            "pass",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "cannot fail" in result.stderr


# --- the parser, directly -------------------------------------------------------


@pytest.fixture(scope="module")
def reach() -> ModuleType:
    spec = importlib.util.spec_from_file_location("assert_nuclei_openapi_reach", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_a_route_pattern_with_braces_is_one_label_value(reach: ModuleType) -> None:
    text = 'http_requests_total{handler="/api/v1/t/{tenant_slug}/x/{key}",method="GET",status="200"} 7.0\n'

    assert reach.parse_counter(text) == {("GET", "/api/v1/t/{tenant_slug}/x/{key}", "200"): 7.0}


def test_a_counter_that_restarted_counts_from_zero(reach: ModuleType) -> None:
    key = ("GET", "/api/v1/t/{tenant_slug}/x", "200")

    assert reach.delta({key: 100.0}, {key: 4.0}) == {key: 4.0}


def test_a_backend_that_does_not_answer_is_said_in_words(tmp_path: Path) -> None:
    """A refused connection is an input error with a sentence, not a traceback."""
    header = tmp_path / "h.txt"
    header.write_text(f"Authorization: Bearer {TOKEN}\n")
    before = tmp_path / "before.prom"
    before.write_text(exposition(BEFORE))
    closed = "http://127.0.0.1:9"  # discard port: nothing listens on loopback

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "check",
            "--metrics-url",
            f"{closed}/metrics",
            "--before",
            str(before),
            "--min-tenant-2xx",
            "1",
            "--auth-header-file",
            str(header),
            "--base-url",
            closed,
            "--probe-path",
            PROBE,
            "--label",
            "pass",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert "no metrics after the pass" in result.stdout
    assert "Traceback" not in result.stderr


def test_a_probe_that_gets_no_answer_is_retried(reach: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter([(0, "TimeoutError: timed out"), (0, "TimeoutError: timed out"), (200, "[]")])
    monkeypatch.setattr(reach, "fetch", lambda url, headers=None, timeout=10.0: next(answers))
    monkeypatch.setattr(reach.time, "sleep", lambda seconds: None)

    assert reach.probe("http://x/p", {}) == 200


def test_a_401_from_the_probe_is_not_retried(reach: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fetch(url: str, headers: object = None, timeout: float = 10.0) -> tuple[int, str]:
        calls.append(url)
        return 401, ""

    monkeypatch.setattr(reach, "fetch", fetch)

    assert reach.probe("http://x/p", {}) == 401
    assert len(calls) == 1


# --- the token leaves no trace in what the artefact archives --------------------


def test_redact_replaces_the_token_in_every_output_file(tmp_path: Path) -> None:
    header = tmp_path / "h.txt"
    header.write_text(f"Authorization: Bearer {TOKEN}\n")
    jsonl = tmp_path / "openapi-results.jsonl"
    jsonl.write_text(
        '{"template-id":"x","request":"GET /api/v1/t/nuclei-fixture/sites HTTP/1.1\\r\\n'
        f'Authorization: Bearer {TOKEN}\\r\\n"}}\n'
    )
    sarif = tmp_path / "openapi-results.sarif"
    sarif.write_text(f'{{"help":"Authorization: Bearer {TOKEN} and again {TOKEN}"}}')
    untouched = tmp_path / "openapi-errors.jsonl"
    untouched.write_text('{"error":"timeout"}\n')

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "redact",
            "--auth-header-file",
            str(header),
            str(jsonl),
            str(sarif),
            str(untouched),
            str(tmp_path / "absent.jsonl"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    for path in (jsonl, sarif, untouched):
        assert TOKEN not in path.read_text()
    assert "Authorization: Bearer <redacted>" in jsonl.read_text()
    assert sarif.read_text().count("<redacted>") == 2
    assert untouched.read_text() == '{"error":"timeout"}\n'
    assert TOKEN not in result.stdout + result.stderr


def test_redact_without_a_token_is_an_input_error(tmp_path: Path) -> None:
    header = tmp_path / "h.txt"
    header.write_text("X-Other: 1\n")
    target = tmp_path / "f.jsonl"
    target.write_text("x")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "redact", "--auth-header-file", str(header), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2


# --- a 403 after the pass names what took the tenant away (#3273) ---------------


def test_a_renamed_fixture_tenant_is_named_as_the_cause(tmp_path: Path, backend: Backend) -> None:
    """Run 49163006923: the fuzzer's PATCH /tenants/{slug} renamed the tenant, the slug moved, the probe got 403."""
    backend.probe_status = 403
    backend.tenants = '[{"slug": "nuclei-fixture-x", "tenant_type": "organization", "role": "grower"}]'

    result = run(tmp_path, backend, REACHED, min_2xx=1)

    assert result.returncode == 1
    assert "answered 403" in result.stdout
    assert "renamed" in result.stdout and "nuclei-fixture-x" in result.stdout


def test_the_403_diagnosis_never_prints_the_token(tmp_path: Path, backend: Backend) -> None:
    backend.probe_status = 403
    backend.tenants = f'[{{"slug": "{TOKEN}-is-not-a-slug", "tenant_type": "personal", "role": "lead"}}]'

    result = run(tmp_path, backend, REACHED, min_2xx=1)

    assert "left or was removed" in result.stdout
    assert TOKEN not in result.stdout + result.stderr + result.summary  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("status", "tenants", "says"),
    [
        (403, [{"slug": "nuclei-scanner", "tenant_type": "personal"}], "left or was removed"),
        (403, [{"slug": "other", "tenant_type": "organization", "role": "grower"}], "renamed"),
        (
            403,
            [
                {"slug": "string-2", "tenant_type": "organization", "role": "lead"},
                {"slug": "nuclei-scanner", "tenant_type": "personal", "role": "lead"},
            ],
            "left or was removed",
        ),
        (403, [{"slug": "nuclei-fixture", "tenant_type": "organization"}], "still a member"),
        (403, None, "could not be read"),
        (401, None, "expired"),
        (0, None, "no longer answers"),
    ],
    ids=["membership-gone", "renamed", "fuzzer-org-only", "still-member", "no-list", "token", "backend-down"],
)
def test_the_cause_of_a_failed_probe(reach: ModuleType, status: int, tenants: object, says: str) -> None:
    assert says in reach.probe_cause(status, tenants, "nuclei-fixture")


def test_a_fuzzer_founded_organisation_is_named_as_such(reach: ModuleType) -> None:
    tenants = [{"slug": "string-2", "tenant_type": "organization", "role": "lead"}]
    cause = reach.probe_cause(403, tenants, "nuclei-fixture")
    assert "string-2" in cause
    assert "founded" in cause


@pytest.mark.parametrize(
    "exc",
    [http.client.IncompleteRead(b""), http.client.BadStatusLine("garbage")],
    ids=["incomplete-read", "bad-status-line"],
)
def test_a_broken_http_answer_is_no_answer(reach: ModuleType, monkeypatch: pytest.MonkeyPatch, exc: Exception) -> None:
    def broken(*_args: object, **_kwargs: object) -> object:
        raise exc

    monkeypatch.setattr(reach.request, "urlopen", broken)
    status, reason = reach.fetch("http://127.0.0.1:1/x")
    assert status == 0
    assert type(exc).__name__ in reason
