#!/usr/bin/env python3
"""Print the ids of the nuclei templates under a directory that decide on RESPONSE TIME.

Why this exists (#3269, 2026-12-12). The post-merge OpenAPI scan runs at
``-rate-limit 300`` so that ~120,000 requests fit into its budget. At that load
the ephemeral backend answers some requests seconds late (run 48965314175: 255
requests per second, 3961 errors), and a template whose oracle is "the response
took at least seven seconds" then matches on latency alone: 100 ``time-based-sqli``
criticals in that run, 235 in the next (48970578162), every matched response an
``HTTP/1.1 401``, the payloads MySQL ``SLEEP(7)`` against an ArangoDB backend.
A timing oracle is only valid while the baseline latency is far below its
threshold, so those templates run in their own low-rate pass and the rest stays
fast. This script decides which templates "those" are — from the pinned
checkout itself, at run time, so that a template-pin bump that adds a
time-based template moves it into the slow pass without anyone editing a list.

WHAT COUNTS AS TIME-BASED. A template with, anywhere in its document,

* a ``dsl`` entry of a ``matchers`` item that uses, outside a string literal,
  an identifier containing ``duration`` (``duration>=7``, ``duration_2 > 5``,
  ``http_duration``, ``<request-id>_duration``) — ``contains(body,
  'duration')`` reads a word. Deliberately wide: a template wrongly taken for
  time-based merely runs slowly, one wrongly taken for fast reports latency as
  a critical finding;
* or an ``analyzer`` whose ``name`` is ``time_delay`` (nuclei's fuzzing
  analyzer, which measures the delay itself and needs no matcher).

WHAT THIS DOES NOT SEE, named because a sweep is only as complete as the
spelling it matches:

* a template that measures time in its own code (``javascript:`` / ``code:``
  protocols) or through an out-of-band interaction;
* a ``duration`` comparison hidden behind a template variable or a helper
  whose name does not contain the word;
* delay payloads (``SLEEP(7)``, ``ping -c``) in a template whose matcher is not
  time-based — those are OAST or output templates and stay in the fast pass on
  purpose. In the pinned set of 2026-12-12 that is ``cmdi-blind-oast-polyglot``,
  ``python-code-injection`` and ``velocityjs-oob``.

Measured on the pinned checkout (e7a2f7f026, 251 templates under ``dast/``):
``time-based-sqli``, ``unix-command-injection``, ``windows-command-injection``.
The two command-injection templates carry the tag ``fuzz``, which nuclei's
default ignore list drops, so of the 45 templates the lane loads exactly one —
``time-based-sqli`` — is time-based today.

Every ``*.yaml``, ``*.yml`` and ``*.json`` file is read, whatever the case of
its suffix (``.yaml`` and ``.json`` are what nuclei loads; ``.yml`` is read in
case it does). JSON is read with the YAML parser, which rejects tab-indented
JSON — such a file is then "not parseable" below. A file PyYAML cannot read is
skipped with a warning — unless its raw text mentions ``duration`` or ``time_delay``. Nuclei's own parser may still load
such a file, and it would then run in the fast pass unseen; that is an error
here (exit 1), not a warning. So is a time-based template whose ``id`` YAML
does not read as a string (``id: 1234``).

Output: the ids, sorted, comma-separated, on one line — the form
``nuclei -exclude-id`` and ``nuclei -template-id`` take. An empty set is an
ERROR (exit 1), not an empty line: with nothing to exclude the fast pass would
silently be the single pass that produced the false positives.

Exit codes: 0 ok, 1 no time-based template found, an unreadable file that may
be one, or an id nuclei's flags could not carry, 2 usage.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

# Any identifier containing `duration`: the bare variable, `duration_<n>` of a multi-request
# template, and prefixed spellings such as `http_duration` or `<request-id>_duration`.
_DURATION = re.compile(r"duration", re.IGNORECASE)
_MAY_BE_TIME_BASED = re.compile(r"duration|time_delay", re.IGNORECASE)
_STRING_LITERAL = re.compile(r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*\"""")
_TIME_ANALYZERS = frozenset({"time_delay"})
_TEMPLATE_SUFFIXES = frozenset({".yaml", ".yml", ".json"})
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _matcher_reads_duration(matcher: Any) -> bool:
    if not isinstance(matcher, dict):
        return False
    expressions = matcher.get("dsl")
    if isinstance(expressions, str):
        expressions = [expressions]
    # String literals are dropped first: `contains(body, 'duration')` reads a word, not the clock.
    return any(isinstance(e, str) and _DURATION.search(_STRING_LITERAL.sub("", e)) for e in expressions or [])


def is_time_based(node: Any) -> bool:
    """True if any ``matchers`` list or ``analyzer`` under ``node`` decides on response time."""
    if isinstance(node, dict):
        matchers = node.get("matchers")
        if isinstance(matchers, list) and any(_matcher_reads_duration(m) for m in matchers):
            return True
        analyzer = node.get("analyzer")
        if isinstance(analyzer, dict) and str(analyzer.get("name", "")).lower() in _TIME_ANALYZERS:
            return True
        return any(is_time_based(value) for value in node.values())
    if isinstance(node, list):
        return any(is_time_based(item) for item in node)
    return False


class UnreadableTemplateError(Exception):
    """A file this script cannot parse and whose text suggests a timing oracle."""


def time_based_ids(root: Path) -> list[str]:
    ids: set[str] = set()
    paths = sorted(p for p in root.rglob("*") if p.suffix.lower() in _TEMPLATE_SUFFIXES and p.is_file())
    for path in paths:
        # repr(): a file name is third-party content and must not start a workflow command of its own.
        name = repr(path.name)
        raw = path.read_bytes().decode("utf-8", errors="replace")
        try:
            document = yaml.safe_load(raw)
            timed = isinstance(document, dict) and is_time_based(document)
        except (yaml.YAMLError, ValueError, RecursionError) as exc:
            if _MAY_BE_TIME_BASED.search(raw):
                raise UnreadableTemplateError(
                    f"{name} is not parseable ({type(exc).__name__}) and mentions a response duration"
                ) from exc
            print(f"::warning::{name}: not parseable, skipped ({type(exc).__name__})", file=sys.stderr)
            continue
        if timed:
            template_id = document.get("id")
            if not isinstance(template_id, str):
                # `id: 1234` or `id: yes` — nuclei reads a string there, YAML a number or a bool, and the
                # two spellings need not agree. Dropping it would leave the template in the fast pass.
                raise UnreadableTemplateError(
                    f"{name} is time-based and its id {template_id!r} is not a plain string this script can pass on"
                )
            ids.add(template_id)
    return sorted(ids)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] in {"-h", "--help"}:
        print(f"usage: {Path(argv[0]).name} TEMPLATE_DIR", file=sys.stderr)
        return 2
    root = Path(argv[1])
    if not root.is_dir():
        print(f"::error::{root} is not a directory", file=sys.stderr)
        return 2
    try:
        ids = time_based_ids(root)
    except UnreadableTemplateError as exc:
        print(
            f"::error::{exc}. Nuclei may still load it, and it would run in the fast pass unseen — "
            "refusing to split the templates around a file that cannot be classified or named.",
            file=sys.stderr,
        )
        return 1
    if not ids:
        print(
            f"::error::no time-based template found under {root}. Either upstream changed how such a template "
            "spells its oracle (see the docstring of this script for what is recognised), or the checkout is "
            "empty. Refusing to hand the fast pass an empty exclusion.",
            file=sys.stderr,
        )
        return 1
    unsafe = [i for i in ids if not _SAFE_ID.fullmatch(i)]
    if unsafe:
        print(f"::error::template ids that cannot be passed as a comma-separated flag: {unsafe}", file=sys.stderr)
        return 1
    print(",".join(ids))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
