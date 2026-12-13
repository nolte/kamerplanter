#!/usr/bin/env python3
"""Refuse a workflow job that holds a write permission, a secret or a SARIF upload beside pull-request code.

Runs as a repo-local pre-commit hook in the required ``static`` lane, and can be
invoked directly::

    python3 scripts/check_untrusted_checkout_permissions.py
    python3 scripts/check_untrusted_checkout_permissions.py --list
    python3 scripts/check_untrusted_checkout_permissions.py --json

**What it enforces.** Four properties of one construction — a runner on which
code from a pull request and something worth stealing or forging exist at the
same time: a writable ``GITHUB_TOKEN`` (rules 1 and 2), a repository secret
(rule 3), or the right to replace a ref's Code Scanning analysis (rule 4):

1. ``untrusted-checkout-write-permission`` — a job that checks out
   pull-request code may not hold a ``write`` scope, whether the scope is
   declared on the job or inherited from the workflow level. #1614 is the
   worked example: ``security-zap-postmerge.yml`` resolved
   ``refs/pull/<n>/merge`` in a job that held ``issues: write``, and its
   Nuclei twin added ``security-events: write``. No escalation was reachable
   — the only issue-writing step was gated ``if: always() &&
   github.event_name == 'push'`` — but a single ``if:`` on a single step was
   the entire distance between the untrusted tree and the token. The
   defence-in-depth measure is to put the write in a job of its own.

2. ``untrusted-checkout-persists-credentials`` — a checkout that resolves an
   EXPLICIT pull-request ref must set ``persist-credentials: false``.
   ``actions/checkout`` defaults to ``true``, which writes the job token into
   ``.git/config`` as an ``http.extraheader`` — inside the very tree the job
   then executes.

3. ``untrusted-checkout-secret`` — in a job that resolves an EXPLICIT
   pull-request ref (the predicate of rule 2), every step that references the
   ``secrets`` context — anywhere in the step: ``with:``, ``env:``, ``run:`` —
   must be gated so that it cannot run in the case in which the untrusted ref
   is checked out. Order does not matter: a secret step after the checkout is
   no better than one before it, because a credential a step leaves behind
   (``docker/login-action`` writes ``~/.docker/config.json``) outlives the
   step, and a step after the checkout runs beside the tree already.

   What counts as the gate depends on what the ref is built from:

   * from one dispatch input, in one of the allowed shapes (``${{ P }}``,
     ``${{ format('refs/pull/{0}/merge', P) }}``, ``${{ P &&
     format('refs/pull/{0}/merge', P) || '' }}``, also ``/head``; P is
     ``github.event.inputs.<name>`` or ``inputs.<name>``): the step's ``if:`` — or the job's —
     must REQUIRE that input to be empty, as a top-level conjunct:
     ``github.event.inputs.<name> == ''``, ``'' ==
     github.event.inputs.<name>``, ``!github.event.inputs.<name>``, and the
     same with ``inputs.<name>``. Mentioning the input is not enough —
     ``github.event.inputs.pull_request != ''`` selects exactly the dangerous
     case, and ``a == '' || b`` requires nothing;
   * from anything else — ``github.head_ref``, ``github.event.pull_request.*``,
     a literal ``refs/pull/7/merge``, a constant fallback (``inputs.pr ||
     'refs/pull/7/merge'``, ``format(…, inputs.pr || 7)``), text outside the
     single ``${{ }}``, any shape not on the list, a ``run:`` block that fetches the pull
     request, a local composite action that checks out on the job's behalf:
     no ``if:`` can separate the trusted case from the untrusted one, so every
     secret reference in the job is a finding. Only ``KNOWN_SECRET_EXCEPTIONS``
     admits one.

   Job-level and workflow-level references cannot be gated per step and are
   findings unless the JOB's ``if:`` carries the gate: an ``env:`` value that
   reads a secret, ``container:``/``services:`` credentials, and ``secrets:
   inherit``.

   #3282 is the worked example: ``security-nuclei-postmerge.yml`` and
   ``security-zap-postmerge.yml`` logged in to Docker Hub with
   ``secrets.DOCKERHUB_TOKEN`` as the scan job's first step, gated on
   ``github.event.pull_request.head.repo.fork != true`` — constantly true in a
   workflow without a ``pull_request`` trigger — and then checked out
   ``refs/pull/<n>/merge`` whenever the dispatch named a pull request, and ran
   that tree's composite action and scripts with the credential in the
   runner's Docker config.

   **Residual path, accepted rather than engineered away (operator decision
   2026-12-13, #3282).** A gate that SKIPS the step removes what the step
   would have left behind — the Docker config entry — but the job still
   references the secret, and GitHub may hand the value of every secret a job
   references to its runner before any step is evaluated. Code from the pull
   request runs on that runner. Rule 3 enforces the skip; it does not and
   cannot prove the value is absent from the runner's memory. Closing that
   would mean moving the pull-request scan into a job that references no
   secret at all, which the operator declined.

4. ``untrusted-checkout-sarif-upload`` — in a workflow in which some job
   resolves an explicit pull-request ref, every step that uploads SARIF to
   Code Scanning (``github/codeql-action/upload-sarif``, and
   ``github/codeql-action/analyze`` unless ``upload:`` is ``never``/``false``)
   must be gated so it cannot run on the event that triggers the untrusted
   checkout: its job's ``if:`` or its own requires ``github.event_name ==
   'push'`` (or ``'push' == github.event_name``) as a top-level conjunct. The
   push gate counts only when every explicit ref in the workflow is empty on a
   push — one of the allowed shapes above, with P a dispatch input,
   ``github.head_ref`` or ``github.event.pull_request.*``; a literal
   ``refs/pull/7/merge``, a constant fallback, any other shape, a ``run:``
   fetch or a composite action may check out the pull request on a push too,
   and then no ``if:`` separates the upload from it. When every explicit ref
   in the workflow is built from dispatch inputs only, a gate that requires all
   of those inputs to be empty is accepted too — the run then scanned the
   dispatch ref's own code. The reason is not the token:
   the SARIF content was produced by scripts from the pull-request tree, and an
   upload REPLACES the Code Scanning analysis of the ref the run was started
   from. ``gh workflow run … --ref develop -f pull_request=<n>`` would let a
   pull request close or fabricate ``develop``'s alerts (#3282, three uploads
   in ``security-nuclei-postmerge.yml``'s ``report-findings`` job gated only
   on ``always() && hashFiles(...)``).

**Why rule 2 is narrower than rule 1, measured rather than assumed.** Under a
plain ``pull_request`` trigger the persisted token carries exactly the
permissions the workflow declares, so on a read-only floor there is nothing to
persist. The dangerous shape is a job running on a TRUSTED trigger (``push``,
``workflow_dispatch``, ``pull_request_target``) that goes out of its way to
fetch pull-request code: there the token is the trusted lane's token. Rule 2
therefore binds the explicit-ref shape; extending it to every
``pull_request``-triggered checkout in the tree would touch ten workflows to
remove a credential that is already read-only.

**Three ways the same thing can be spelled, all of them matched.**

* a ``ref:`` built from an expression — ``format('refs/pull/{0}/merge', …)``
  is matched on the rendered marker, not on a literal;
* a ``run:`` block that fetches it itself — ``gh pr checkout``, or a ``git
  fetch`` of ``refs/pull/…``. The block is read through
  :mod:`scripts.source_text` first, so a shell COMMENT mentioning ``gh pr
  checkout`` neither raises a finding nor satisfies one;
* a local composite action that checks out on the job's behalf — ``uses:
  ./.github/actions/<name>`` is followed and its steps are scanned too.

And the permission side is read as GitHub resolves it: job block, else
workflow block, else the repository default — which is reported as a finding
in its own right, because a tree cannot know what that default is.

**Known limits, stated rather than hidden.**

* A REUSABLE workflow (``uses: owner/repo/.github/workflows/x.yml@ref``)
  carries its own permissions and is not followed. There are none in this
  tree; ``--list`` would show the caller job with no checkout.
* A third-party action that fetches pull-request code inside its own
  implementation is invisible here — only local composite actions are read.
* A job whose ``if:`` happens to exclude the pull-request event in a workflow
  that declares one is still treated as a class member. That is deliberate:
  an ``if:`` is what #1614 is about.
* Rules 3 and 4 bind only the EXPLICIT-ref shape, like rule 2. A
  ``pull_request``-triggered checkout of the head is not their concern: there
  the platform withholds secrets from forks and the upload lands on the pull
  request's own ref.
* Rule 3 sees the ``secrets`` context inside ``${{ }}`` — ``secrets.X``,
  ``secrets['X']``, ``toJSON(secrets)``. It does not see a secret a
  third-party action reads by itself (an action cannot read the ``secrets``
  context, but it can read ``GITHUB_TOKEN`` and anything a previous step left
  on disk), a secret passed to a REUSABLE workflow under ``secrets:`` with
  explicit names (such a job has no steps and therefore no checkout; only
  ``secrets: inherit`` on a site job is reported), nor the job's own
  ``github.token``, which is rule 1's and rule 2's concern.
* Both parsers fail closed. The gate parser accepts only the spellings
  listed under rule 3 and 4 as top-level ``&&`` terms; an equivalent but
  different spelling — ``github.event.inputs['pull_request'] == ''``,
  ``format('{0}', inputs.x) == ''``, ``contains(...)`` — is reported as
  ungated, and an ``if:`` with a ``${{ }}`` that does not wrap the whole
  condition (GitHub reads it as an always-true string) is opaque. The ref
  reader is an allow-list of three whole-value shapes over one path (rule 3);
  every other ref — a fallback, an index, ``toJSON(github)``, a second path —
  is one no ``if:`` can separate and that is not empty on a push. A spelling
  either parser does not know therefore turns the check red on a correct
  workflow, not green on a wrong one. That claim covers the gate and the ref
  only; what rules 3 and 4 do not see at all is listed in this section.
* An empty P counts as "no pull request" although
  ``format('refs/pull/{0}/merge', P)`` then renders ``refs/pull//merge``: that
  ref does not resolve, so the checkout is expected to fail rather than fetch
  a pull request. Read from the ref grammar, not measured with a run.
* ``with.repository:`` of ``actions/checkout`` is not evaluated. A checkout of
  a FOREIGN repository — a fork, say — whose ``ref:`` carries none of the
  pull-request markers is invisible to all four rules.
* A ``ref:`` that is ``${{ inputs.x }}`` alone carries no pull-request marker
  either, so a dispatch that passes ``refs/pull/7/merge`` as the input value
  is not a site; only refs whose text names the pull request are.
* Rule 4 does not see a SARIF uploaded by a ``run:`` block through ``gh api
  …/code-scanning/sarifs``, nor by a third-party action; only the two
  ``codeql-action`` entry points and local composite actions that use them.

**Exceptions are data, not prose.** ``KNOWN_EXCEPTIONS`` (rule 1) and
``KNOWN_SECRET_EXCEPTIONS`` (rule 3) below are no-growth ratchets: each entry
names the workflow, the job, the scope or secret, the measurement that makes it
tolerable and the issue that closes it. A comment in a workflow cannot silence
this check.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from source_text import executable_source  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCAN_ROOT = ".github/workflows"

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2

#: Text that, appearing in a checkout `ref:`, means "the pull request's own code".
_REF_MARKERS = (
    "refs/pull",
    "github.head_ref",
    "pull_request.head",
    "pull_request.merge_commit_sha",
)

#: Text that, appearing in an executable `run:` line, fetches pull-request code.
_RUN_MARKERS = ("gh pr checkout", "refs/pull/")

#: Triggers on which a checkout with no explicit `ref:` already IS pull-request code.
_UNTRUSTED_TRIGGERS = ("pull_request", "pull_request_target")

#: Measured exceptions to `untrusted-checkout-write-permission`. NO-GROWTH RATCHET:
#: an entry is removed when the site is repaired, and a new one needs its own
#: measurement in review. `(workflow file, job id, scope)`. Empty since #1644 moved
#: the last member (`e2e-smoke.yml` / `smoke` / `checks`) into a job of its own.
KNOWN_EXCEPTIONS: dict[tuple[str, str, str], str] = {}

#: Measured exceptions to `untrusted-checkout-secret`. NO-GROWTH RATCHET, same
#: terms as above. `(workflow file, job id, secret name)`; `*` stands for the whole
#: `secrets` context (`toJSON(secrets)`, `secrets: inherit`). Empty since #3282.
KNOWN_SECRET_EXCEPTIONS: dict[tuple[str, str, str], str] = {}

RULE_WRITE = "untrusted-checkout-write-permission"
RULE_CREDENTIAL = "untrusted-checkout-persists-credentials"
RULE_SECRET = "untrusted-checkout-secret"
RULE_SARIF = "untrusted-checkout-sarif-upload"

#: One `${{ … }}` expression; non-greedy so two on a line stay two.
_EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)

#: A single-quoted expression string literal (`''` is the escaped quote).
_STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")

#: `secrets['NAME']` — rewritten to `secrets.NAME` before literals are blanked.
_SECRET_INDEX = re.compile(r"(?<![\w.])secrets\s*\[\s*'([^']*)'\s*\]", re.IGNORECASE)

#: The `secrets` context, with or without a member. Not preceded by `.` or a word
#: character, so `github.secrets_x` or `my_secrets` are not it.
_SECRET_REF = re.compile(r"(?<![\w.-])secrets\b(?:\s*\.\s*([A-Za-z_][\w-]*))?", re.IGNORECASE)

#: A context path that names a dispatch input.
_INPUT_PATH = re.compile(r"(?:github\.event\.)?inputs\.([A-Za-z_][\w-]*)", re.IGNORECASE)

#: The one path an allowed ref shape may read: a dispatch input, or a part of
#: the pull-request event payload — both absent on a `push`.
_REF_PATH = (
    r"((?:github\.event\.)?inputs\.[A-Za-z_][\w-]*"
    r"|github\.head_ref"
    r"|github\.event\.pull_request(?:\.[A-Za-z_][\w-]*)+)"
)
_PULL_REF_FORMAT = r"format\s*\(\s*'refs/pull/\{0\}/(?:merge|head)'\s*,\s*" + _REF_PATH + r"\s*\)"

#: The allow-list of explicit-ref shapes `_ref_source` reads; whole `ref:` value.
_REF_SHAPES = tuple(
    re.compile(r"\$\{\{\s*" + body + r"\s*\}\}", re.IGNORECASE)
    for body in (
        _REF_PATH,
        _PULL_REF_FORMAT,
        _REF_PATH + r"\s*&&\s*" + _PULL_REF_FORMAT + r"\s*\|\|\s*''",
    )
)

_INPUT_EMPTY = (
    re.compile(r"(?:github\.event\.)?inputs\.([A-Za-z_][\w-]*)\s*==\s*''", re.IGNORECASE),
    re.compile(r"''\s*==\s*(?:github\.event\.)?inputs\.([A-Za-z_][\w-]*)", re.IGNORECASE),
    re.compile(r"!\s*(?:github\.event\.)?inputs\.([A-Za-z_][\w-]*)", re.IGNORECASE),
    re.compile(r"!\s*\(\s*(?:github\.event\.)?inputs\.([A-Za-z_][\w-]*)\s*\)", re.IGNORECASE),
)

_EVENT_IS_PUSH = (
    re.compile(r"github\.event_name\s*==\s*'push'", re.IGNORECASE),
    re.compile(r"'push'\s*==\s*github\.event_name", re.IGNORECASE),
)


class UntrustedCheckoutCheckError(Exception):
    """The check could not run — a usage error, never a finding."""


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str

    def as_dict(self) -> dict[str, object]:
        return {"path": self.path, "line": self.line, "rule": self.rule, "message": self.message}


@dataclass(frozen=True)
class Checkout:
    """A step that puts pull-request code on the runner."""

    where: str
    line: int
    explicit_ref: bool
    persists_credentials: bool
    #: Dispatch inputs the ref is built from, when it is built from nothing else —
    #: an `if:` that requires all of them empty excludes the untrusted case. None
    #: when no `if:` can separate the two (rule 3).
    gate_inputs: frozenset[str] | None = None
    #: Whether a `push` run checks out its own commit here rather than the pull
    #: request — the condition for a push gate to separate the two (rule 4).
    #: False for a literal ref, a `run:` fetch and a composite action.
    empty_on_push: bool = False


def _triggers(parsed: dict) -> list[str]:
    # YAML 1.1 reads a bare `on:` key as the boolean True.
    on = parsed.get("on", parsed.get(True))
    if isinstance(on, dict):
        return list(on)
    if isinstance(on, list):
        return list(on)
    return [on] if isinstance(on, str) else []


def _write_scopes(permissions: object) -> set[str] | None:
    """Write scopes a `permissions:` value grants, or None when it is absent."""
    if permissions is None:
        return None
    if permissions == "write-all":
        return {"write-all"}
    if isinstance(permissions, str):  # `read-all`, or anything else read-only
        return set()
    if isinstance(permissions, dict):
        return {str(k) for k, v in permissions.items() if str(v) == "write"}
    return set()


def _line_of(text: str, needle: str, *, after: int = 0) -> int:
    """First line at or after *after* that contains *needle*, 1-based, else 0."""
    for number, line in enumerate(text.splitlines(), start=1):
        if number >= after and needle in line:
            return number
    return 0


def _job_line(text: str, job_id: str) -> int:
    """Line the job's key is written on, so a finding points at its own job.

    Without this every checkout in a multi-job workflow reports the line of the
    FIRST one, which sends the reader to the wrong job — the report being
    plausible is exactly what makes that kind of wrongness survive.
    """
    pattern = re.compile(rf"^\s{{2}}{re.escape(job_id)}\s*:")
    for number, line in enumerate(text.splitlines(), start=1):
        if pattern.match(line):
            return number
    return 0


def _is_checkout(step: dict) -> bool:
    uses = str(step.get("uses", ""))
    return uses.startswith("actions/checkout@") or uses.startswith("actions/checkout ")


def _local_action(step: dict, scan_root: Path) -> Path | None:
    uses = str(step.get("uses", ""))
    if not uses.startswith("./"):
        return None
    base = REPO_ROOT / uses[2:]
    for candidate in (base / "action.yml", base / "action.yaml"):
        if candidate.is_file():
            return candidate
    return None


def _steps_of(node: object) -> list[dict]:
    steps = node.get("steps") if isinstance(node, dict) else None
    return [s for s in steps if isinstance(s, dict)] if isinstance(steps, list) else []


def _blank_literals(expression: str) -> str:
    """The expression with every string literal emptied, so its text cannot match."""
    return _STRING_LITERAL.sub("''", expression)


def _ref_source(ref: str) -> str | None:
    """The one path an explicit *ref* is built from, if the ref has an allowed shape.

    An ALLOW-LIST, failing closed (#3282 review N-1). Reading arbitrary
    expressions for "which paths does it use" misses what a constant adds: in
    `inputs.pr || 'refs/pull/7/merge'` or `format(…, inputs.pr || 7)` the input
    being empty does NOT mean no pull request is checked out. So only these
    shapes are read, as the WHOLE `ref:` value — nothing before or after the
    single `${{ }}`:

    * ``${{ P }}``
    * ``${{ format('refs/pull/{0}/merge', P) }}`` (or ``/head``)
    * ``${{ P && format('refs/pull/{0}/merge', P) || '' }}`` (or ``/head``),
      the same P twice

    where P is a dispatch input or a pull-request event payload path. Every
    other ref — a literal, a fallback, a second path, an index, a function of a
    context root — returns None: no `if:` separates it and it is not empty on a
    push.
    """
    for shape in _REF_SHAPES:
        match = shape.fullmatch(ref.strip())
        if match is None:
            continue
        paths = {p.lower() for p in match.groups() if p is not None}
        if len(paths) == 1:
            return paths.pop()
    return None


def _ref_gate_inputs(ref: str) -> frozenset[str] | None:
    """The dispatch input an explicit *ref* is built from, or None if it is anything else.

    `github.head_ref` or `github.event.pull_request.*` is a value no `if:` can
    test for "this run is not the pull-request case".
    """
    source = _ref_source(ref)
    match = _INPUT_PATH.fullmatch(source) if source is not None else None
    return frozenset({match.group(1)}) if match else None


def _ref_empty_on_push(ref: str) -> bool:
    """Whether *ref* can only name pull-request code on an event other than `push`.

    True for the allowed shapes of `_ref_source`: a dispatch input and the
    pull-request event payload are absent on a push, so a push run checks out
    its own commit (or a `refs/pull//merge` that does not resolve). A literal
    `refs/pull/7/merge`, or anything outside the allow-list, may check out the
    pull request on a push too.
    """
    return _ref_source(ref) is not None


def _strings_in(node: object, *, skip: tuple[str, ...] = ()) -> list[str]:
    """Every string value under *node*, in document order; top-level *skip* keys dropped."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        out: list[str] = []
        for key, value in node.items():
            if key in skip:
                continue
            out.extend(_strings_in(value))
        return out
    if isinstance(node, list):
        return [s for item in node for s in _strings_in(item)]
    return []


@dataclass(frozen=True)
class SecretRef:
    name: str  # `*` for the whole context
    needle: str  # text to find the reference's line by


def _secret_refs(strings: list[str]) -> list[SecretRef]:
    """References to the `secrets` context inside `${{ }}` expressions.

    Outside an expression `secrets.` is prose or a file name (`secrets.yaml`),
    so it is not read. Inside one it is substituted before the shell ever sees
    the line — a shell comment does not protect it — so `run:` text is read raw,
    unlike the checkout markers above.
    """
    found: list[SecretRef] = []
    for value in strings:
        for match in _EXPRESSION.finditer(value):
            expression = _SECRET_INDEX.sub(lambda m: f"secrets.{m.group(1)}", match.group(1))
            needle = match.group(0).splitlines()[0]
            for ref in _SECRET_REF.finditer(_blank_literals(expression)):
                found.append(SecretRef(name=ref.group(1) or "*", needle=needle))
    return found


def _strip_wrapper(condition: str) -> str:
    text = condition.strip()
    match = re.fullmatch(r"\$\{\{(.*)\}\}", text, re.DOTALL)
    # `${{ a }} && ${{ b }}` matches the pattern too; its inner text still holds
    # a `}}`/`${{`, which the caller reads as opaque.
    return match.group(1).strip() if match else text


def _split_top_level(expression: str, operator: str) -> list[str]:
    """Split on *operator* outside parentheses and string literals."""
    parts: list[str] = []
    depth = 0
    start = 0
    index = 0
    in_string = False
    while index < len(expression):
        char = expression[index]
        if in_string:
            if char == "'":
                if expression[index + 1 : index + 2] == "'":
                    index += 2
                    continue
                in_string = False
        elif char == "'":
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and expression.startswith(operator, index):
            parts.append(expression[start:index])
            index += len(operator)
            start = index
            continue
        index += 1
    parts.append(expression[start:])
    return [part.strip() for part in parts]


def _wrapped_in_parentheses(expression: str) -> bool:
    if not (expression.startswith("(") and expression.endswith(")")):
        return False
    depth = 0
    in_string = False
    for index, char in enumerate(expression):
        if in_string:
            in_string = char != "'"
            continue
        if char == "'":
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0 and index != len(expression) - 1:
                return False
    return True


def _conjuncts(condition: object) -> list[str]:
    """The top-level `&&` terms an `if:` REQUIRES, whitespace-normalised.

    A top-level `||` makes the whole condition a single opaque term: a
    disjunction requires none of its branches, so none of them may count as a
    gate. `if:` values that are not strings (`if: true`) require nothing.
    """
    if not isinstance(condition, str):
        return []
    expression = _strip_wrapper(condition)
    if "${{" in expression or "}}" in expression:
        # A `${{ }}` that does not wrap the whole condition makes GitHub read the
        # value as a string after substitution — always truthy. Opaque, so no
        # part of it counts as a gate.
        return [" ".join(expression.split())]
    while _wrapped_in_parentheses(expression):
        expression = expression[1:-1].strip()
    if len(_split_top_level(expression, "||")) > 1:
        return [" ".join(expression.split())]
    parts = _split_top_level(expression, "&&")
    if len(parts) == 1:
        return [" ".join(expression.split())]
    return [term for part in parts for term in _conjuncts(part)]


def _inputs_required_empty(*conditions: object) -> set[str]:
    names: set[str] = set()
    for condition in conditions:
        for term in _conjuncts(condition):
            for pattern in _INPUT_EMPTY:
                match = pattern.fullmatch(term)
                if match:
                    names.add(match.group(1).lower())
    return names


def _requires_push(*conditions: object) -> bool:
    return any(
        pattern.fullmatch(term)
        for condition in conditions
        for term in _conjuncts(condition)
        for pattern in _EVENT_IS_PUSH
    )


def _excludes_untrusted(gate_inputs: frozenset[str] | None, *conditions: object) -> bool:
    """True when *conditions* require every input the untrusted ref is built from to be empty."""
    if gate_inputs is None:
        return False
    return gate_inputs <= _inputs_required_empty(*conditions)


def _job_gate_inputs(checkouts: tuple[Checkout, ...]) -> frozenset[str] | None:
    """Union of the gate inputs of a job's explicit checkouts; None if any is inseparable."""
    names: set[str] = set()
    for checkout in checkouts:
        if not checkout.explicit_ref:
            continue
        if checkout.gate_inputs is None:
            return None
        names |= checkout.gate_inputs
    return frozenset(names)


def _uploads_sarif(step: dict, scan_root: Path, seen: set[Path]) -> bool:
    """Whether *step* uploads to Code Scanning, following local composite actions."""
    uses = str(step.get("uses", ""))
    if uses.startswith("github/codeql-action/upload-sarif"):
        return True
    if uses.startswith("github/codeql-action/analyze"):
        with_block = step.get("with") if isinstance(step.get("with"), dict) else {}
        return str(with_block.get("upload", "always")).lower() not in ("never", "false")
    action_path = _local_action(step, scan_root)
    if action_path is None or action_path in seen:
        return False
    seen.add(action_path)
    action = yaml.safe_load(action_path.read_text(encoding="utf-8")) or {}
    return any(_uploads_sarif(inner, scan_root, seen) for inner in _steps_of(action.get("runs")))


def _scan_steps(
    steps: list[dict],
    *,
    text: str,
    origin: str,
    untrusted_trigger: bool,
    scan_root: Path,
    seen: set[Path],
    after: int = 0,
    top_level: bool = True,
) -> list[Checkout]:
    found: list[Checkout] = []
    for step in steps:
        if _is_checkout(step):
            with_block = step.get("with") if isinstance(step.get("with"), dict) else {}
            ref = str(with_block.get("ref", ""))
            persists = str(with_block.get("persist-credentials", "true")).lower() != "false"
            explicit = any(marker in ref for marker in _REF_MARKERS)
            if explicit or untrusted_trigger:
                found.append(
                    Checkout(
                        where=origin,
                        line=_line_of(text, "actions/checkout@", after=after),
                        explicit_ref=explicit,
                        persists_credentials=persists,
                        # Inside a composite action `inputs.<name>` is the
                        # ACTION's input, which no workflow `if:` names; the
                        # mapping is not followed, so the ref is inseparable.
                        gate_inputs=_ref_gate_inputs(ref) if explicit and top_level else None,
                        empty_on_push=explicit and top_level and _ref_empty_on_push(ref),
                    )
                )

        run = step.get("run")
        if isinstance(run, str):
            executable = executable_source(run, language="shell")
            for marker in _RUN_MARKERS:
                if marker in executable:
                    found.append(
                        Checkout(
                            where=origin,
                            line=_line_of(text, marker, after=after),
                            explicit_ref=True,
                            # A `run:` block does not write `.git/config` on the
                            # job's behalf; rule 2 has nothing to bind to here.
                            persists_credentials=False,
                        )
                    )
                    break

        action_path = _local_action(step, scan_root)
        if action_path is not None and action_path not in seen:
            seen.add(action_path)
            action_text = action_path.read_text(encoding="utf-8")
            action = yaml.safe_load(action_text) or {}
            found.extend(
                _scan_steps(
                    _steps_of(action.get("runs")),
                    text=action_text,
                    origin=str(action_path.relative_to(REPO_ROOT)),
                    untrusted_trigger=untrusted_trigger,
                    scan_root=scan_root,
                    seen=seen,
                    top_level=False,
                )
            )
    return found


@dataclass(frozen=True)
class Site:
    workflow: str
    job: str
    checkouts: tuple[Checkout, ...]
    write_scopes: tuple[str, ...]
    inherits_default: bool
    #: Secret names referenced in this job without the gate rule 3 demands,
    #: before `KNOWN_SECRET_EXCEPTIONS` is applied. Empty for a site without an
    #: explicit pull-request ref.
    ungated_secrets: tuple[str, ...] = ()


@dataclass(frozen=True)
class UngatedSecret:
    """A place in a site job where the secret context is read without rule 3's gate."""

    line: int
    label: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class _Workflow:
    name: str
    text: str
    parsed: dict


def _workflows(scan_root: Path) -> list[_Workflow]:
    if not scan_root.is_dir():
        raise UntrustedCheckoutCheckError(f"not a directory: {scan_root}")
    found: list[_Workflow] = []
    for path in sorted(scan_root.glob("*.y*ml")):
        text = path.read_text(encoding="utf-8")
        try:
            parsed = yaml.safe_load(text) or {}
        except yaml.YAMLError as exc:  # pragma: no cover - actionlint reports it too
            raise UntrustedCheckoutCheckError(f"{path}: not valid YAML: {exc}") from exc
        if isinstance(parsed, dict):
            found.append(_Workflow(path.name, text, parsed))
    return found


def _jobs_of(parsed: dict) -> dict:
    return parsed.get("jobs") if isinstance(parsed.get("jobs"), dict) else {}


def _ungated_secrets(
    workflow: _Workflow, job_id: str, job: dict, checkouts: tuple[Checkout, ...]
) -> list[UngatedSecret]:
    """Rule 3 for one job: every secret reference its gate does not exclude."""
    if not any(c.explicit_ref for c in checkouts):
        return []
    gate_inputs = _job_gate_inputs(checkouts)
    job_if = job.get("if")
    job_line = _job_line(workflow.text, job_id)
    found: list[UngatedSecret] = []

    def _record(refs: list[SecretRef], label: str, *, after: int) -> int:
        names = tuple(sorted({ref.name for ref in refs}))
        line = _line_of(workflow.text, refs[0].needle, after=after) or _line_of(workflow.text, "secrets", after=after)
        found.append(UngatedSecret(line=line, label=label, names=names))
        return line

    # The job can only be gated as a whole by its own `if:`.
    if not _excludes_untrusted(gate_inputs, job_if):
        workflow_env = _secret_refs(_strings_in(workflow.parsed.get("env")))
        if workflow_env:
            _record(workflow_env, "the workflow-level `env:`", after=0)
        job_level = _secret_refs(_strings_in(job, skip=("steps", "if")))
        if job.get("secrets") == "inherit":
            job_level.append(SecretRef(name="*", needle="secrets: inherit"))
        if job_level:
            _record(job_level, "the job-level `env:`/`container:`/`services:`/`secrets:`", after=job_line)

    cursor = job_line
    for index, step in enumerate(_steps_of(job), start=1):
        refs = _secret_refs(_strings_in(step, skip=("if",)))
        if not refs:
            continue
        label = f"step {index} `{step.get('name') or step.get('uses') or step.get('id') or 'run'}`"
        if _excludes_untrusted(gate_inputs, job_if, step.get("if")):
            seen_at = _line_of(workflow.text, refs[0].needle, after=cursor)
            cursor = seen_at + 1 if seen_at else cursor
            continue
        line = _record(refs, label, after=cursor)
        cursor = line + 1 if line else cursor
    return found


def _sites_in(workflow: _Workflow, scan_root: Path) -> list[Site]:
    parsed = workflow.parsed
    untrusted_trigger = any(t in _triggers(parsed) for t in _UNTRUSTED_TRIGGERS)
    workflow_permissions = parsed.get("permissions")
    sites: list[Site] = []
    for job_id, job in _jobs_of(parsed).items():
        if not isinstance(job, dict):
            continue
        checkouts = tuple(
            _scan_steps(
                _steps_of(job),
                text=workflow.text,
                origin=workflow.name,
                untrusted_trigger=untrusted_trigger,
                scan_root=scan_root,
                seen=set(),
                after=_job_line(workflow.text, str(job_id)),
            )
        )
        if not checkouts:
            continue
        declared = job.get("permissions", workflow_permissions)
        scopes = _write_scopes(declared)
        ungated = _ungated_secrets(workflow, str(job_id), job, checkouts)
        sites.append(
            Site(
                workflow=workflow.name,
                job=str(job_id),
                checkouts=checkouts,
                write_scopes=tuple(sorted(scopes or ())),
                inherits_default=scopes is None,
                ungated_secrets=tuple(sorted({name for u in ungated for name in u.names})),
            )
        )
    return sites


def survey(scan_root: Path) -> list[Site]:
    """Every job in the tree that puts pull-request code on a runner."""
    return [site for workflow in _workflows(scan_root) for site in _sites_in(workflow, scan_root)]


def _sarif_findings(workflow: _Workflow, sites: list[Site], scan_root: Path) -> list[Finding]:
    """Rule 4 for one workflow."""
    explicit = tuple(c for site in sites for c in site.checkouts if c.explicit_ref)
    if not explicit:
        return []
    gate_inputs = _job_gate_inputs(explicit)
    # A push gate separates only when no explicit ref names pull-request code
    # on a push itself; a literal `refs/pull/7/merge` or a `run:` fetch does.
    push_separates = all(c.empty_on_push for c in explicit)
    rel = f"{DEFAULT_SCAN_ROOT}/{workflow.name}"
    findings: list[Finding] = []
    for job_id, job in _jobs_of(workflow.parsed).items():
        if not isinstance(job, dict):
            continue
        cursor = _job_line(workflow.text, str(job_id))
        for step in _steps_of(job):
            if not _uploads_sarif(step, scan_root, set()):
                continue
            uses = str(step.get("uses", ""))
            line = _line_of(workflow.text, uses, after=cursor) if uses else 0
            cursor = line + 1 if line else cursor
            conditions = (job.get("if"), step.get("if"))
            if (push_separates and _requires_push(*conditions)) or _excludes_untrusted(gate_inputs, *conditions):
                continue
            if push_separates:
                why = "neither the job's `if:` nor the step's requires `github.event_name == 'push'`"
            else:
                why = (
                    "a pull-request ref in this workflow is checked out on a push as well "
                    "(a literal ref, a `run:` fetch or a composite action), so no `if:` "
                    "separates the upload from it — move the checkout or the upload out"
                )
            findings.append(
                Finding(
                    rel,
                    line,
                    RULE_SARIF,
                    f"job `{job_id}` uploads SARIF to Code Scanning in a workflow that checks "
                    f"out pull-request code, and {why}. The SARIF was written by "
                    f"pull-request code, and the upload replaces the analysis of the ref the "
                    f"run was started from (#3282).",
                )
            )
    return findings


def collect(scan_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for workflow in _workflows(scan_root):
        sites = _sites_in(workflow, scan_root)
        for site in sites:
            findings.extend(_site_findings(workflow, site))
        findings.extend(_sarif_findings(workflow, sites, scan_root))
    return findings


def _site_findings(workflow: _Workflow, site: Site) -> list[Finding]:
    findings: list[Finding] = []
    rel = f"{DEFAULT_SCAN_ROOT}/{site.workflow}"
    line = site.checkouts[0].line

    if site.inherits_default:
        findings.append(
            Finding(
                rel,
                line,
                RULE_WRITE,
                f"job `{site.job}` checks out pull-request code and declares no "
                f"`permissions:` — neither on the job nor on the workflow — so it "
                f"runs with the repository's default token scope, which this tree "
                f"cannot see and may be write.",
            )
        )

    for scope in site.write_scopes:
        if (site.workflow, site.job, scope) in KNOWN_EXCEPTIONS:
            continue
        findings.append(
            Finding(
                rel,
                line,
                RULE_WRITE,
                f"job `{site.job}` holds `{scope}: write` while pull-request code "
                f"is on the runner. Move the step that needs the write into a job "
                f"that does not check out pull-request code (#1614).",
            )
        )

    for checkout in site.checkouts:
        if checkout.explicit_ref and checkout.persists_credentials:
            findings.append(
                Finding(
                    rel if checkout.where == site.workflow else checkout.where,
                    checkout.line,
                    RULE_CREDENTIAL,
                    f"job `{site.job}` resolves an explicit pull-request ref without "
                    f"`persist-credentials: false`, so the job token is written into "
                    f"`.git/config` inside the tree it then executes.",
                )
            )

    if not site.ungated_secrets:
        return findings
    gate_inputs = _job_gate_inputs(site.checkouts)
    if gate_inputs is None:
        remedy = (
            "The ref is built from a value no `if:` can separate from the pull-request "
            "case, so move the secret into a job that does not check out pull-request code"
        )
    else:
        wanted = " && ".join(f"github.event.inputs.{name} == ''" for name in sorted(gate_inputs))
        remedy = f"Gate the step on `{wanted}` so it runs only when no pull-request ref is checked out"
    job = _jobs_of(workflow.parsed)[site.job]
    for ungated in _ungated_secrets(workflow, site.job, job, site.checkouts):
        names = [n for n in ungated.names if (site.workflow, site.job, n) not in KNOWN_SECRET_EXCEPTIONS]
        if not names:
            continue
        spelled = ", ".join("the whole `secrets` context" if n == "*" else f"`secrets.{n}`" for n in names)
        findings.append(
            Finding(
                rel,
                ungated.line,
                RULE_SECRET,
                f"job `{site.job}` checks out pull-request code and {ungated.label} reads "
                f"{spelled} without a gate that excludes that case. {remedy} (#3282).",
            )
        )
    return findings


def report(findings: list[Finding], *, list_all: bool, as_json: bool, sites: list[Site]) -> int:
    if as_json:
        print(json.dumps([f.as_dict() for f in findings], indent=2))
        return EXIT_FINDINGS if findings else EXIT_OK

    if not findings:
        print(
            f"check_untrusted_checkout_permissions: {len(sites)} job(s) put "
            f"pull-request code on a runner; none of them holds an unexcepted write "
            f"scope or an ungated secret, every explicit pull-request checkout drops its "
            f"credential, and no SARIF upload can run in a run that holds pull-request code."
        )
        if list_all:
            _print_sites(sites)
        return EXIT_OK

    print(
        "check_untrusted_checkout_permissions: pull-request code shares a runner or a "
        "workflow with a writable token, a secret or a Code Scanning upload "
        "(#1614, #3282).\n",
        file=sys.stderr,
    )
    for finding in findings:
        where = f"{finding.path}:{finding.line}" if finding.line else finding.path
        print(f"  [{finding.rule}] {where}\n      {finding.message}", file=sys.stderr)
    print(
        f"\n{len(findings)} finding(s). Move the write or the secret into a job of its "
        f"own, gate the step as the finding says, or record the measurement in "
        f"KNOWN_EXCEPTIONS / KNOWN_SECRET_EXCEPTIONS with the issue that closes it.",
        file=sys.stderr,
    )
    if list_all:
        _print_sites(sites)
    return EXIT_FINDINGS


def _print_sites(sites: list[Site]) -> None:
    for site in sites:
        shapes = ",".join("explicit-ref" if c.explicit_ref else "pull_request-trigger" for c in site.checkouts)
        scopes = ", ".join(site.write_scopes) if site.write_scopes else "no write scope"
        if site.inherits_default:
            scopes = "repository default (undeclared)"
        if site.ungated_secrets:
            scopes += f"; ungated secret(s): {', '.join(site.ungated_secrets)}"
        print(f"  {site.workflow}: job `{site.job}` [{shapes}] — {scopes}")
    print(f"  {len(sites)} checked site(s).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scan-root", metavar="PATH", default=None)
    parser.add_argument("--list", action="store_true", dest="list_all")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    raw = args.scan_root or DEFAULT_SCAN_ROOT
    scan_root = Path(raw) if Path(raw).is_absolute() else REPO_ROOT / raw

    try:
        sites = survey(scan_root)
        findings = collect(scan_root)
    except UntrustedCheckoutCheckError as exc:
        print(f"check_untrusted_checkout_permissions: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return report(findings, list_all=args.list_all, as_json=args.json, sites=sites)


if __name__ == "__main__":
    raise SystemExit(main())
