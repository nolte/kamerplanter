#!/usr/bin/env python3
"""Refuse a workflow job that holds a write permission, a secret, a SARIF upload or a cache beside pull-request code.

Runs as a repo-local pre-commit hook in the required ``static`` lane, and can be
invoked directly::

    python3 scripts/check_untrusted_checkout_permissions.py
    python3 scripts/check_untrusted_checkout_permissions.py --list
    python3 scripts/check_untrusted_checkout_permissions.py --json
    python3 scripts/check_untrusted_checkout_permissions.py --scan-root <dir>

**What it enforces.** Five properties of one construction — a runner on which
code from a pull request and something worth stealing or forging exist at the
same time: a writable ``GITHUB_TOKEN`` (rules 1 and 2), a repository secret
(rule 3), the right to replace a ref's Code Scanning analysis (rule 4), or the
right to write Actions cache entries the default branch restores (rule 5) —
and one property of the other end of that last channel: a job that can
publish does not read the shared Actions cache at all (rule 6):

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

5. ``untrusted-checkout-default-branch-cache`` — in a workflow whose triggers
   include anything other than ``pull_request`` (``workflow_dispatch``,
   ``push``, ``schedule``, ``workflow_call``, ``pull_request_target``, …),
   every job that resolves an EXPLICIT pull-request ref (rule 2's predicate)
   must carry, as a top-level conjunct of its JOB-level ``if:``, a gate that
   excludes the default branch and tags whenever that ref is non-empty. A
   step-level ``if:`` does not count: the cache token is the job's, and any
   other step of the job — or the pull request's own composite action — can
   use it. The source, docs.github.com/en/actions/reference/workflows-and-actions/
   dependency-caching, sections "Restrictions for accessing a cache" and
   "Cache access for low-trust workflow triggers": a run writes cache entries
   into the scope of the ref it runs on, a ``workflow_dispatch`` may run on
   (and therefore write) the DEFAULT branch, and every ref restores the
   default branch's entries. Only a ``pull_request`` run is confined to its own
   ``refs/pull/<n>/merge`` scope, which nothing else restores.

   What counts as the gate depends on what the ref is built from (rule 3's
   allow-list of shapes):

   * from dispatch input(s) P: a conjunct ``P == ''`` (or any other empty form
     rule 3 accepts) — the job never runs the pull request — or a conjunct that
     is a disjunction of exactly two terms, one P-empty form and one branch
     guard. The branch guard is, after stripping parentheses, a ``&&`` of
     exactly ``startsWith(github.ref, 'refs/heads/')`` and a default-branch
     exclusion: ``github.ref != format('refs/heads/{0}',
     github.event.repository.default_branch)`` or ``github.ref !=
     'refs/heads/<default>'``, either operand order. ``<default>`` is
     ``.github/settings.yml``'s ``repository.default_branch`` when that file
     declares one, else ``DEFAULT_BRANCH`` (see there). ``github.ref_name``
     spellings, a third disjunct, a third conjunct in the guard and every
     other shape are refused: an allow-list, not boolean evaluation;
   * from anything else — a literal ref, ``github.head_ref``, the event
     payload, a constant fallback, a ``run:`` fetch, a composite action that
     checks out: always a finding, since no job ``if:`` ties such a ref to a
     non-default branch. Only ``KNOWN_CACHE_EXCEPTIONS`` admits one.

   #3289 is the worked example: ``security-nuclei-postmerge.yml`` and
   ``security-zap-postmerge.yml`` check out ``refs/pull/<n>/merge`` from the
   dispatch input ``pull_request`` and then run the PR tree's
   ``./.github/actions/ephemeral-stack``, which can add any cache-capable
   action. ``gh workflow run … --ref develop -f pull_request=<n>`` would have
   let that pull request plant ``develop``-scope cache entries for publishing
   jobs to restore. Commit d2914728a added the gate::

       github.event.inputs.pull_request == '' ||
       (startsWith(github.ref, 'refs/heads/') &&
       github.ref != format('refs/heads/{0}', github.event.repository.default_branch))

6. ``publishing-job-restores-actions-cache`` — repo-wide, independent of any
   pull-request checkout: a job that holds a PUBLISHING or an INTEGRITY
   ``write`` scope (``CACHE_FREE_SCOPES``: ``PUBLISHING_SCOPES`` contents,
   packages, attestations, id-token, deployments, pages, plus
   ``INTEGRITY_SCOPES`` checks, statuses, security-events, actions; ``issues``,
   ``pull-requests`` and ``discussions`` do not count — declared on the job,
   inherited from the workflow, ``write-all``, or — failing closed — the
   undeclared repository default) must not RESTORE an Actions cache (operator
   decision 2026-12-13, #3289: published artefacts are not built from the
   shared cache; widened by #3290: nor does a job that restores it hold the
   token to report a verdict — a check run, a commit status, a SARIF upload, a
   cache deletion or a dispatch). Rule 5 keeps pull-request code out of the default branch's
   scope; rule 6 makes the remaining writers of that scope — every branch push
   and dispatch — irrelevant to what gets published or reported. A step
   restores when:

   * it uses ``actions/cache`` or ``actions/cache/restore`` (any ref);
   * any of its ``with:`` values names the ``type=gha`` cache backend —
     ``cache-from`` of ``docker/build-push-action``, a ``set:`` line of
     ``docker/bake-action``; ``cache-to: type=gha`` is reported too, since
     writing the default branch's scope from a rule-6 job keeps the
     pattern alive for nothing;
   * it uses ``astral-sh/setup-uv`` and neither ``enable-cache`` nor
     ``restore-cache`` is literally ``false``. The default of
     ``enable-cache`` at the pinned v10.4.2 is ``"auto"``, which enables the
     cache on GitHub-hosted runners (verified from its ``action.yml`` at
     36300bab3f61b84e19f32b6bd26b7897f3c7e951) — an ABSENT ``enable-cache``
     restores;
   * it uses ``actions/setup-python``/``setup-node``/``setup-java``/
     ``setup-dotnet`` with a non-empty ``cache:``, or ``actions/setup-go``
     unless ``cache:`` is literally ``false`` (its default is ``true``);
   * it uses ``crazy-max/ghaction-github-runtime``, which exports the cache
     runtime token to every later ``run:`` step of the job;
   * it is a local composite action (``uses: ./…``) one of whose steps does.

   Only ``KNOWN_PUBLISH_CACHE_EXCEPTIONS`` admits one.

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
  carries its own permissions and is not followed. The tree has several
  such caller jobs (release, docs delivery, automerge, static tests);
  ``--list`` shows each with no checkout.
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
* Rule 5 binds the explicit-ref shape only, like rules 2-4. Whether a job
  that never touches pull-request code but runs on a branch somebody else can
  push writes the default branch's scope is not its concern — such a run is
  attributed to that branch, and rule 6 makes it irrelevant to publishing
  and to reported verdicts.
* Rule 6 cannot inspect a REUSABLE-workflow job (job-level ``uses:``): it has
  no steps here, and the called workflow declares its own caches. Such jobs
  are skipped, not reported. Nor does it see a cache a third-party action
  restores by itself without one of the inputs listed above, or a ``run:``
  step that reaches the cache API with a runtime token exported by anything
  other than ``crazy-max/ghaction-github-runtime``.
* Rule 6 is local to one job: it follows no artifact, ``needs`` output or
  downloaded file. A cache-free reporting job that renders what a
  cache-restoring job produced (``e2e-nightly.yml``/``e2e-smoke.yml``
  ``report``) keeps the token away from cache-built code, but its verdict's
  CONTENT is only as trustworthy as that producing job's inputs.
* Rule 6 does not establish HOW BuildKit's ``type=gha`` backend keys its
  entries (scope, key scheme, what a restore matches) — that is unestablished
  here, so any ``type=gha`` in a rule-6 job is a finding regardless of its
  ``scope=``. Nor does it flag ``actions/cache/save`` on its own: saving
  restores nothing.

**Exceptions are data, not prose.** ``KNOWN_EXCEPTIONS`` (rule 1),
``KNOWN_SECRET_EXCEPTIONS`` (rule 3), ``KNOWN_CACHE_EXCEPTIONS`` (rule 5) and
``KNOWN_PUBLISH_CACHE_EXCEPTIONS`` (rule 6) below are no-growth ratchets: each
entry names the workflow, the job, the scope or secret where it applies, the
measurement that makes it tolerable and the issue that closes it. A comment in
a workflow cannot silence this check.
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

#: Measured exceptions to `untrusted-checkout-default-branch-cache`. NO-GROWTH
#: RATCHET, same terms as above. `(workflow file, job id)`. Empty since #3289.
KNOWN_CACHE_EXCEPTIONS: dict[tuple[str, str], str] = {}

#: Measured exceptions to `publishing-job-restores-actions-cache`. NO-GROWTH
#: RATCHET, same terms as above. `(workflow file, job id)`. Empty since #3289.
KNOWN_PUBLISH_CACHE_EXCEPTIONS: dict[tuple[str, str], str] = {}

#: The repository's default branch, for rule 5's literal spelling
#: `github.ref != 'refs/heads/<branch>'`. A constant because the guard runs
#: offline — in pre-commit, without an API token to ask GitHub. `default_branch()`
#: reads `.github/settings.yml` first and lets its `repository.default_branch`
#: win; that file does not declare it today (the value would come from its
#: `_extends:` base in another repository, which this tree cannot read), so the
#: constant decides. A test pins that the two never disagree.
DEFAULT_BRANCH = "develop"
SETTINGS_FILE = ".github/settings.yml"

RULE_WRITE = "untrusted-checkout-write-permission"
RULE_CREDENTIAL = "untrusted-checkout-persists-credentials"
RULE_SECRET = "untrusted-checkout-secret"
RULE_SARIF = "untrusted-checkout-sarif-upload"
RULE_CACHE_SCOPE = "untrusted-checkout-default-branch-cache"
RULE_PUBLISH_CACHE = "publishing-job-restores-actions-cache"

#: The write scopes that let a job PUBLISH an artefact other refs or users
#: consume (rule 6): what the operator decision of 2026-12-13 (#3289) covers.
#: ``write-all`` includes them and counts.
PUBLISHING_SCOPES = frozenset({"contents", "packages", "attestations", "id-token", "deployments", "pages", "write-all"})

#: The write scopes that let a job REPORT a verdict other refs or people rely
#: on (rule 6, #3290): ``checks``/``statuses`` can turn a required context
#: green, ``security-events`` can upload a SARIF that closes alerts (#3282),
#: ``actions`` can delete caches and dispatch runs. Code built or run from a
#: restored — possibly planted — cache entry must not hold such a token, so
#: these count beside the publishing scopes. (A verdict another job renders
#: from that code's output is not covered: rule 6 follows no artifact.) They could be
#: added only after `e2e-nightly.yml` moved its ``checks: write`` JUnit report
#: out of the `e2e` job (which restores the compose overlay's gha layer cache)
#: into a cache-free `report` job.
INTEGRITY_SCOPES = frozenset({"checks", "statuses", "security-events", "actions"})

#: Rule 6's population: a job holding any of these must not restore the Actions
#: cache. ``issues``, ``pull-requests`` and ``discussions`` stay outside: they
#: post conversation, not an artefact or a verdict a gate or a ref consumes, and
#: the operator decision of #3290 does not cover them.
CACHE_FREE_SCOPES = PUBLISHING_SCOPES | INTEGRITY_SCOPES

#: The one trigger whose run writes only a cache scope nothing else restores.
_PRIVATE_CACHE_SCOPE_TRIGGER = "pull_request"

#: Rule 5's branch guard: `startsWith(github.ref, 'refs/heads/')` keeps tags out.
_STARTS_WITH_HEADS = re.compile(r"startsWith\s*\(\s*github\.ref\s*,\s*'refs/heads/'\s*\)", re.IGNORECASE)
_DEFAULT_BRANCH_FORMAT = r"format\s*\(\s*'refs/heads/\{0\}'\s*,\s*github\.event\.repository\.default_branch\s*\)"
_NOT_DEFAULT_BRANCH_FORMAT = (
    re.compile(r"github\.ref\s*!=\s*" + _DEFAULT_BRANCH_FORMAT, re.IGNORECASE),
    re.compile(_DEFAULT_BRANCH_FORMAT + r"\s*!=\s*github\.ref", re.IGNORECASE),
)
#: `github.ref != 'refs/heads/<branch>'`; `<branch>` must be the default branch.
_NOT_LITERAL_BRANCH = (
    re.compile(r"github\.ref\s*!=\s*'refs/heads/((?:[^']|'')+)'", re.IGNORECASE),
    re.compile(r"'refs/heads/((?:[^']|'')+)'\s*!=\s*github\.ref", re.IGNORECASE),
)

#: BuildKit's GitHub Actions cache backend, in any `with:` value (rule 6).
_GHA_CACHE_BACKEND = re.compile(r"\btype\s*=\s*gha\b", re.IGNORECASE)
_CACHE_ACTIONS = ("actions/cache", "actions/cache/restore")
#: Setup actions whose cache is off unless `cache:` names a package manager.
_SETUP_ACTIONS_CACHE_OPT_IN = (
    "actions/setup-python",
    "actions/setup-node",
    "actions/setup-java",
    "actions/setup-dotnet",
)
#: Exports ACTIONS_RUNTIME_TOKEN / the cache URL to every later `run:` step.
_RUNTIME_TOKEN_EXPORTERS = ("crazy-max/ghaction-github-runtime",)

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
    #: Rule 5's verdict on the job-level `if:`: `None` when the rule does not
    #: apply (no explicit ref, or a `pull_request`-only workflow), else one of
    #: `CACHE_GATE_HELD`, `CACHE_GATE_MISSING`, `CACHE_GATE_INSEPARABLE`.
    cache_gate: str | None = None


CACHE_GATE_HELD = "held"
CACHE_GATE_MISSING = "missing"
CACHE_GATE_INSEPARABLE = "inseparable"


def default_branch() -> str:
    """The default branch rule 5 compares a literal `refs/heads/<x>` against.

    `.github/settings.yml`'s `repository.default_branch` when that file declares
    one, else `DEFAULT_BRANCH`. An unreadable file falls back to the constant
    rather than stopping the hook: the constant is what the file says today.
    """
    path = REPO_ROOT / SETTINGS_FILE
    if path.is_file():
        try:
            parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:  # pragma: no cover - the settings lane reports it
            return DEFAULT_BRANCH
        repository = parsed.get("repository") if isinstance(parsed, dict) else None
        value = repository.get("default_branch") if isinstance(repository, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return DEFAULT_BRANCH


def _bare(term: str) -> str:
    """*term* with wrapping parentheses removed and whitespace normalised."""
    text = term.strip()
    while _wrapped_in_parentheses(text):
        text = text[1:-1].strip()
    return " ".join(text.split())


def _excludes_default_branch(term: str, branch: str) -> bool:
    text = _bare(term)
    if any(pattern.fullmatch(text) for pattern in _NOT_DEFAULT_BRANCH_FORMAT):
        return True
    for pattern in _NOT_LITERAL_BRANCH:
        match = pattern.fullmatch(text)
        if match:
            # Expression string comparison is case-insensitive on GitHub.
            return match.group(1).replace("''", "'").lower() == branch.lower()
    return False


def _is_branch_guard(term: str, branch: str) -> bool:
    """`startsWith(github.ref, 'refs/heads/') && <default-branch exclusion>`, either order, nothing else."""
    text = _bare(term)
    if len(_split_top_level(text, "||")) > 1:
        return False
    parts = [_bare(part) for part in _split_top_level(text, "&&")]
    if len(parts) != 2:
        return False
    first, second = parts
    return any(
        _STARTS_WITH_HEADS.fullmatch(a) is not None and _excludes_default_branch(b, branch)
        for a, b in ((first, second), (second, first))
    )


def _cache_gate_holds(job_if: object, gate_inputs: frozenset[str], branch: str) -> bool:
    """Rule 5: does the job's `if:` keep the pull-request run off the default branch and tags?"""
    if _excludes_untrusted(gate_inputs, job_if):
        return True  # The job never runs with the ref non-empty.
    for term in _conjuncts(job_if):
        if "${{" in term or "}}" in term:
            continue  # A partial wrapper: GitHub reads the whole value as a truthy string.
        sides = _split_top_level(_bare(term), "||")
        if len(sides) != 2:
            continue
        for empty_side, guard in (sides, sides[::-1]):
            if gate_inputs <= _inputs_required_empty(empty_side) and _is_branch_guard(guard, branch):
                return True
    return False


def _cache_scope_triggers(parsed: dict) -> list[str]:
    """Triggers whose run can write a cache scope that other runs restore."""
    return [str(t) for t in _triggers(parsed) if str(t) != _PRIVATE_CACHE_SCOPE_TRIGGER]


def _cache_gate(parsed: dict, job: dict, checkouts: tuple[Checkout, ...]) -> str | None:
    if not any(c.explicit_ref for c in checkouts) or not _cache_scope_triggers(parsed):
        return None
    gate_inputs = _job_gate_inputs(checkouts)
    if gate_inputs is None:
        return CACHE_GATE_INSEPARABLE
    return CACHE_GATE_HELD if _cache_gate_holds(job.get("if"), gate_inputs, default_branch()) else CACHE_GATE_MISSING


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
                cache_gate=_cache_gate(parsed, job, checkouts),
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


def _cache_scope_findings(workflow: _Workflow, sites: list[Site]) -> list[Finding]:
    """Rule 5 for one workflow."""
    rel = f"{DEFAULT_SCAN_ROOT}/{workflow.name}"
    triggers = ", ".join(f"`{t}`" for t in _cache_scope_triggers(workflow.parsed))
    branch = default_branch()
    findings: list[Finding] = []
    for site in sites:
        if site.cache_gate in (None, CACHE_GATE_HELD):
            continue
        if (site.workflow, site.job) in KNOWN_CACHE_EXCEPTIONS:
            continue
        line = _job_line(workflow.text, site.job)
        lead = (
            f"job `{site.job}` (line {line}) checks out pull-request code in a workflow that also "
            f"runs on {triggers}; such a run writes Actions cache entries into the scope of its "
            f"ref, `workflow_dispatch` may run on the default branch `{branch}`, and every ref "
            f"restores `{branch}`'s entries."
        )
        if site.cache_gate == CACHE_GATE_INSEPARABLE:
            why = (
                " Its pull-request ref is not built from dispatch inputs alone (a literal ref, an "
                "event path, a fallback, a `run:` fetch or a composite action), so no job-level "
                "`if:` can tie the checkout to a non-default branch. Move the checkout into a "
                "workflow triggered by `pull_request` only, or record the measurement in "
                "KNOWN_CACHE_EXCEPTIONS (#3289)."
            )
        else:
            inputs = sorted(_job_gate_inputs(site.checkouts) or ())
            empty = " && ".join(f"github.event.inputs.{name} == ''" for name in inputs)
            if len(inputs) > 1:
                empty = f"({empty})"
            wanted = (
                f"{empty} || (startsWith(github.ref, 'refs/heads/') && github.ref != "
                f"format('refs/heads/{{0}}', github.event.repository.default_branch))"
            )
            why = (
                f" Its job-level `if:` is missing a conjunct that excludes `{branch}` and tags while "
                f"the ref is non-empty — add `{wanted}` to the JOB (a step-level `if:` does not "
                f"count: the cache token is the job's) (#3289)."
            )
        findings.append(Finding(rel, line, RULE_CACHE_SCOPE, lead + why))
    return findings


def _literal(value: object) -> str:
    """A `with:` value as the action reads it: booleans as `true`/`false`, absent as ``."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip().lower()


def _cache_restores(step: dict, scan_root: Path, seen: set[Path]) -> list[str]:
    """Why *step* restores (or, for `cache-to`, writes) an Actions cache; empty if it does not."""
    uses = str(step.get("uses", "")).strip()
    name = uses.split("@", 1)[0].strip().lower()
    with_block = step.get("with") if isinstance(step.get("with"), dict) else {}
    reasons: list[str] = []
    if name in _CACHE_ACTIONS:
        reasons.append(f"`{uses}` restores an Actions cache")
    gha = sorted(str(key) for key, value in with_block.items() if _GHA_CACHE_BACKEND.search(str(value)))
    if gha:
        reasons.append(f"`{uses}` uses the `type=gha` Actions cache backend in `{'`, `'.join(gha)}`")
    if name == "astral-sh/setup-uv":
        enable = _literal(with_block.get("enable-cache", "auto"))
        restore = _literal(with_block.get("restore-cache", "true"))
        if "false" not in (enable, restore):
            reasons.append(
                f"`{uses}` restores its cache (`enable-cache: {enable}`; the default `auto` is on "
                f"for GitHub-hosted runners) — set `enable-cache: false`"
            )
    if name in _SETUP_ACTIONS_CACHE_OPT_IN and _literal(with_block.get("cache")) not in ("", "false"):
        reasons.append(f"`{uses}` restores its package cache (`cache: {with_block.get('cache')}`)")
    if name == "actions/setup-go" and _literal(with_block.get("cache", True)) != "false":
        reasons.append(f"`{uses}` restores its module cache (`cache:` defaults to true) — set `cache: false`")
    if name in _RUNTIME_TOKEN_EXPORTERS:
        reasons.append(f"`{uses}` exports the Actions cache token to every later step")
    action_path = _local_action(step, scan_root)
    if action_path is not None and action_path not in seen:
        seen.add(action_path)
        action = yaml.safe_load(action_path.read_text(encoding="utf-8")) or {}
        for inner in _steps_of(action.get("runs") if isinstance(action, dict) else None):
            reasons.extend(f"`{uses}` → {reason}" for reason in _cache_restores(inner, scan_root, seen))
    return reasons


@dataclass(frozen=True)
class Publisher:
    """A job that holds a write scope, for rule 6."""

    workflow: str
    job: str
    #: Write scopes; `("repository default",)` when nothing is declared.
    write_scopes: tuple[str, ...]
    #: `(line, reasons)` per step that restores an Actions cache.
    restoring_steps: tuple[tuple[int, tuple[str, ...]], ...]


def _publishers_in(workflow: _Workflow, scan_root: Path) -> list[Publisher]:
    """Every job of *workflow* that holds a rule-6 write scope. Reusable-workflow jobs are skipped."""
    workflow_permissions = workflow.parsed.get("permissions")
    found: list[Publisher] = []
    for job_id, job in _jobs_of(workflow.parsed).items():
        if not isinstance(job, dict) or "uses" in job:
            continue  # A reusable workflow declares its own steps and caches; not read.
        scopes = _write_scopes(job.get("permissions", workflow_permissions))
        if scopes is not None:
            scopes = {scope for scope in scopes if scope in CACHE_FREE_SCOPES}
            if not scopes:
                continue
        labels = tuple(sorted(scopes)) if scopes is not None else ("repository default",)
        cursor = _job_line(workflow.text, str(job_id))
        restoring: list[tuple[int, tuple[str, ...]]] = []
        for step in _steps_of(job):
            uses = str(step.get("uses", ""))
            line = _line_of(workflow.text, uses, after=cursor) if uses else 0
            cursor = line + 1 if line else cursor
            reasons = _cache_restores(step, scan_root, set())
            if reasons:
                restoring.append((line, tuple(reasons)))
        found.append(Publisher(workflow.name, str(job_id), labels, tuple(restoring)))
    return found


def publishers(scan_root: Path) -> list[Publisher]:
    """Every job in the tree that holds a `CACHE_FREE_SCOPES` write scope (rule 6's population)."""
    return [p for workflow in _workflows(scan_root) for p in _publishers_in(workflow, scan_root)]


def _publish_cache_findings(workflow: _Workflow, scan_root: Path) -> list[Finding]:
    """Rule 6 for one workflow."""
    rel = f"{DEFAULT_SCAN_ROOT}/{workflow.name}"
    findings: list[Finding] = []
    for publisher in _publishers_in(workflow, scan_root):
        if (publisher.workflow, publisher.job) in KNOWN_PUBLISH_CACHE_EXCEPTIONS:
            continue
        if publisher.write_scopes == ("repository default",):
            held = "the repository default token scope (no `permissions:` declared; it may be write)"
        else:
            held = ", ".join("`write-all`" if s == "write-all" else f"`{s}: write`" for s in publisher.write_scopes)
        for line, reasons in publisher.restoring_steps:
            findings.append(
                Finding(
                    rel,
                    line,
                    RULE_PUBLISH_CACHE,
                    f"job `{publisher.job}` holds {held} and {'; '.join(reasons)}. Neither a "
                    f"published artefact nor a reported verdict (check run, commit status, SARIF, "
                    f"cache deletion or dispatch) may be computed from the shared Actions cache: "
                    f"any branch run — including a dispatch that checks out pull-request code — "
                    f"can write the default branch's scope, which every ref restores (operator "
                    f"decisions 2026-12-13, #3289, and #3290). Drop the cache from this job, move "
                    f"the write into a cache-free job of its own, or record the measurement in "
                    f"KNOWN_PUBLISH_CACHE_EXCEPTIONS.",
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
        findings.extend(_cache_scope_findings(workflow, sites))
        findings.extend(_publish_cache_findings(workflow, scan_root))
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


def report(
    findings: list[Finding],
    *,
    list_all: bool,
    as_json: bool,
    sites: list[Site],
    publishing_jobs: list[Publisher] | None = None,
) -> int:
    if as_json:
        print(json.dumps([f.as_dict() for f in findings], indent=2))
        return EXIT_FINDINGS if findings else EXIT_OK

    jobs = publishing_jobs or []
    if not findings:
        gated = sum(1 for site in sites if site.cache_gate is not None)
        print(
            f"check_untrusted_checkout_permissions: {len(sites)} job(s) put "
            f"pull-request code on a runner; none of them holds an unexcepted write "
            f"scope or an ungated secret, every explicit pull-request checkout drops its "
            f"credential, no SARIF upload can run in a run that holds pull-request code, "
            f"the {gated} pull-request checkout job(s) in a run that can write the default "
            f"branch's cache are gated off it on the job, and none of the {len(jobs)} job(s) "
            f"holding a publishing or integrity write scope restores the Actions cache."
        )
        if list_all:
            _print_sites(sites)
            _print_publishers(jobs)
        return EXIT_OK

    print(
        "check_untrusted_checkout_permissions: pull-request code shares a runner or a "
        "workflow with a writable token, a secret, a Code Scanning upload or the default "
        "branch's Actions cache, or a publishing or reporting job restores that cache "
        "(#1614, #3282, #3289, #3290).\n",
        file=sys.stderr,
    )
    for finding in findings:
        where = f"{finding.path}:{finding.line}" if finding.line else finding.path
        print(f"  [{finding.rule}] {where}\n      {finding.message}", file=sys.stderr)
    print(
        f"\n{len(findings)} finding(s). Move the write or the secret into a job of its "
        f"own, gate the step or the job as the finding says, drop the cache from the "
        f"publishing or reporting job, or record the measurement in KNOWN_EXCEPTIONS / "
        f"KNOWN_SECRET_EXCEPTIONS / KNOWN_CACHE_EXCEPTIONS / KNOWN_PUBLISH_CACHE_EXCEPTIONS "
        f"with the issue that closes it.",
        file=sys.stderr,
    )
    if list_all:
        _print_sites(sites)
        _print_publishers(jobs)
    return EXIT_FINDINGS


_CACHE_GATE_LABELS = {
    CACHE_GATE_HELD: "default-branch cache gate held",
    CACHE_GATE_MISSING: "default-branch cache gate missing",
    CACHE_GATE_INSEPARABLE: "default-branch cache gate impossible (ref not from dispatch inputs)",
}


def _print_sites(sites: list[Site]) -> None:
    for site in sites:
        shapes = ",".join("explicit-ref" if c.explicit_ref else "pull_request-trigger" for c in site.checkouts)
        scopes = ", ".join(site.write_scopes) if site.write_scopes else "no write scope"
        if site.inherits_default:
            scopes = "repository default (undeclared)"
        if site.ungated_secrets:
            scopes += f"; ungated secret(s): {', '.join(site.ungated_secrets)}"
        if site.cache_gate is not None:
            scopes += f"; {_CACHE_GATE_LABELS[site.cache_gate]}"
        print(f"  {site.workflow}: job `{site.job}` [{shapes}] — {scopes}")
    print(f"  {len(sites)} checked site(s).")


def _print_publishers(jobs: list[Publisher]) -> None:
    for job in jobs:
        cache = (
            f"restores the Actions cache in {len(job.restoring_steps)} step(s)"
            if job.restoring_steps
            else "restores no Actions cache"
        )
        print(f"  {job.workflow}: job `{job.job}` holds {', '.join(job.write_scopes)} — {cache}")
    restoring = sum(1 for job in jobs if job.restoring_steps)
    print(
        f"  {len(jobs)} job(s) hold a publishing or integrity write scope; "
        f"{restoring} of them restore the Actions cache."
    )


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
        publishing_jobs = publishers(scan_root)
        findings = collect(scan_root)
    except UntrustedCheckoutCheckError as exc:
        print(f"check_untrusted_checkout_permissions: {exc}", file=sys.stderr)
        return EXIT_USAGE

    return report(findings, list_all=args.list_all, as_json=args.json, sites=sites, publishing_jobs=publishing_jobs)


if __name__ == "__main__":
    raise SystemExit(main())
