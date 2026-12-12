"""#3269 — which nuclei templates decide on response time, derived from the checkout.

``scripts/security/list-nuclei-time-based-templates.py`` hands the post-merge
lane the ids its fast pass excludes and its low-rate pass runs. If it misses a
spelling, a timing oracle runs at 300 requests per second again and matches on
latency — the 100 and 235 false ``time-based-sqli`` criticals of runs
48965314175 and 48970578162. So the spellings are held here, one template per
spelling. The first four are reduced from upstream templates of the pinned
checkout; the multi-request, analyzer and prefixed spellings are not in that
checkout and are held because nuclei accepts them.

The script runs as a subprocess, the way the workflow runs it: what the lane
consumes is its stdout line and its exit code.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT = REPO_ROOT / "scripts" / "security" / "list-nuclei-time-based-templates.py"

# dast/vulnerabilities/sqli/time-based-sqli.yaml, reduced: a baseline request
# gated on `duration<=7`, then the fuzzing request matched on a duration window.
TIME_BASED_SQLI = """\
id: time-based-sqli
info:
  severity: critical
  tags: time-based-sqli,sqli,dast,blind,vuln
flow: http(1) && http(2)
http:
  - method: GET
    path: ["{{BaseURL}}"]
    matchers:
      - type: dsl
        dsl:
          - "duration<=7"
        internal: true
  - raw:
      - |
        @timeout: 20s
        GET / HTTP/1.1
    payloads:
      injection:
        - "(SELECT(0)FROM(SELECT(SLEEP(7)))a)"
    matchers:
      - type: dsl
        dsl:
          - "duration>=7 && duration <=16"
"""

# dast/vulnerabilities/injection/unix-command-injection.yaml, reduced: output
# matchers OR a time-based one, spelled with spaces.
MIXED_MATCHERS = """\
id: unix-command-injection
info: {severity: high}
http:
  - payloads:
      injection: [";id", ";sleep 4"]
    matchers-condition: or
    matchers:
      - type: regex
        part: body
        regex: ['uid=\\d+']
      - type: dsl
        name: time-based
        dsl:
          - 'duration >= 4'
"""

MULTI_REQUEST = """\
id: second-request-duration
info: {severity: high}
http:
  - raw: ["GET / HTTP/1.1", "GET /?q=1 HTTP/1.1"]
    matchers:
      - type: dsl
        dsl: ["status_code_1 == 200", "duration_2>=6"]
"""

ANALYZER = """\
id: analyzer-time-delay
info: {severity: high}
http:
  - method: GET
    path: ["{{BaseURL}}"]
    analyzer:
      name: time_delay
      parameters:
        sleep_duration: 10
    fuzzing:
      - part: query
        fuzz: ["[SLEEPTIME]"]
"""

# dast/vulnerabilities/cmdi/python-code-injection.yaml in spirit: a delay
# PAYLOAD, an OUTPUT matcher. Not a timing oracle; it stays in the fast pass.
DELAY_PAYLOAD_OUTPUT_MATCHER = """\
id: delay-payload-output-matcher
info: {severity: high}
http:
  - payloads:
      injection: ["__import__('time').sleep(7)", "sleep(7)#"]
    matchers:
      - type: word
        part: body
        words: ["uid="]
"""

# The csp-bypass templates: `max-duration` is a headless wait, not an oracle,
# and `duration` appears in prose and inside a string literal.
DURATION_AS_A_WORD_ELSEWHERE = """\
id: duration-elsewhere
info:
  severity: medium
  description: Measures nothing; the word duration is prose here.
headless:
  - steps:
      - action: waitdialog
        args:
          max-duration: 5s
    matchers:
      - type: dsl
        dsl: ["contains(body, 'duration')"]
"""

# nuclei also exposes the clock under a prefix (`http_duration`, `<request-id>_duration`).
# Any identifier containing the word counts: wrongly slow is cheap, wrongly fast is a false critical.
PREFIXED_DURATION = """\
id: prefixed-duration
info:
  severity: high
http:
  - id: probe
    matchers:
      - type: dsl
        dsl: ["probe_duration >= 6"]
"""


def run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), str(root)], capture_output=True, text=True, check=False)


def checkout(tmp_path: Path, **templates: str) -> Path:
    root = tmp_path / "dast"
    for name, body in templates.items():
        target = root / "vulnerabilities" / f"{name}.yaml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root


def test_every_recognised_spelling_is_listed_and_nothing_else(tmp_path: Path) -> None:
    root = checkout(
        tmp_path,
        a=TIME_BASED_SQLI,
        b=MIXED_MATCHERS,
        c=MULTI_REQUEST,
        d=ANALYZER,
        e=DELAY_PAYLOAD_OUTPUT_MATCHER,
        f=DURATION_AS_A_WORD_ELSEWHERE,
        g=PREFIXED_DURATION,
    )

    result = run(root)

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "analyzer-time-delay,prefixed-duration,second-request-duration,time-based-sqli,unix-command-injection\n"
    )


def test_each_spelling_alone_is_enough(tmp_path: Path) -> None:
    """One template per directory: a spelling that only passed in company would hide here."""
    for index, (body, expected) in enumerate(
        [
            (TIME_BASED_SQLI, "time-based-sqli"),
            (MIXED_MATCHERS, "unix-command-injection"),
            (MULTI_REQUEST, "second-request-duration"),
            (ANALYZER, "analyzer-time-delay"),
            (PREFIXED_DURATION, "prefixed-duration"),
        ]
    ):
        result = run(checkout(tmp_path / str(index), only=body))
        assert (result.returncode, result.stdout) == (0, expected + "\n"), result.stderr


def test_a_checkout_without_a_time_based_template_is_an_error_not_an_empty_list(tmp_path: Path) -> None:
    """An empty exclusion would make the fast pass the single pass again, silently."""
    result = run(checkout(tmp_path, e=DELAY_PAYLOAD_OUTPUT_MATCHER, f=DURATION_AS_A_WORD_ELSEWHERE))

    assert result.returncode == 1
    assert result.stdout == ""
    assert "no time-based template found" in result.stderr


def test_an_unparseable_file_is_skipped_with_a_warning(tmp_path: Path) -> None:
    root = checkout(tmp_path, a=TIME_BASED_SQLI, broken="id: [unclosed\n  matchers: {")

    result = run(root)

    assert (result.returncode, result.stdout) == (0, "time-based-sqli\n")
    assert "'broken.yaml': not parseable, skipped" in result.stderr


def test_an_unparseable_file_that_may_hold_a_timing_oracle_stops_the_split(tmp_path: Path) -> None:
    """Nuclei's parser may still load it, and it would then run in the fast pass unseen."""
    root = checkout(tmp_path, a=TIME_BASED_SQLI, broken="id: [unclosed\n  dsl: ['duration>=7'")

    result = run(root)

    assert (result.returncode, result.stdout) == (1, "")
    assert "'broken.yaml' is not parseable" in result.stderr


def test_a_file_the_parser_chokes_on_outside_its_own_error_type_is_handled_the_same(tmp_path: Path) -> None:
    """An impossible timestamp raises ValueError, not YAMLError: a sentence, not a traceback."""
    harmless = run(checkout(tmp_path / "a", a=TIME_BASED_SQLI, odd="id: odd\nwhen: 2026-99-99\n"))
    timed = run(checkout(tmp_path / "b", a=TIME_BASED_SQLI, odd="id: odd\nwhen: 2026-99-99\ndsl: ['duration>=7']\n"))

    assert (harmless.returncode, harmless.stdout) == (0, "time-based-sqli\n"), harmless.stderr
    assert "'odd.yaml': not parseable, skipped (ValueError)" in harmless.stderr
    assert (timed.returncode, timed.stdout) == (1, "")
    assert "'odd.yaml' is not parseable (ValueError)" in timed.stderr
    assert "Traceback" not in timed.stderr


def test_a_time_based_template_whose_id_is_not_a_string_stops_the_split(tmp_path: Path) -> None:
    """YAML reads `id: 1234` as a number; dropped, the template would run in the fast pass unseen."""
    for index, spelling in enumerate(["1234", "yes", "[a, b]"]):
        root = checkout(tmp_path / str(index), a=TIME_BASED_SQLI.replace("id: time-based-sqli", f"id: {spelling}"))
        (root / "other.yaml").write_text(MIXED_MATCHERS, encoding="utf-8")

        result = run(root)

        assert (result.returncode, result.stdout) == (1, ""), spelling
        assert "is not a plain string" in result.stderr


def test_json_and_yml_templates_are_read_too(tmp_path: Path) -> None:
    root = checkout(tmp_path, a=TIME_BASED_SQLI)
    (root / "x.json").write_text(
        '{"id": "json-timed", "http": [{"matchers": [{"type": "dsl", "dsl": ["duration>=6"]}]}]}', encoding="utf-8"
    )
    (root / "y.YML").write_text(TIME_BASED_SQLI.replace("id: time-based-sqli", "id: yml-timed"), encoding="utf-8")

    result = run(root)

    assert (result.returncode, result.stdout) == (0, "json-timed,time-based-sqli,yml-timed\n"), result.stderr


def test_an_id_that_would_break_the_flag_is_refused(tmp_path: Path) -> None:
    """The ids travel as one comma-separated flag value; a comma or a space in one would split it."""
    result = run(checkout(tmp_path, a=TIME_BASED_SQLI.replace("id: time-based-sqli", 'id: "a,b -t /etc"')))

    assert result.returncode == 1
    assert result.stdout == ""
    assert "cannot be passed as a comma-separated flag" in result.stderr


def test_usage_errors_exit_two(tmp_path: Path) -> None:
    assert subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, check=False).returncode == 2
    assert run(tmp_path / "missing").returncode == 2
