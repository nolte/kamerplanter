"""Tests for ``scripts/check_untrusted_checkout_permissions.py``.

**What is under test.** The detection logic, driven against *constructed*
workflow files in ``tmp_path`` — never against the real ``.github/workflows``.
An assertion about the live tree ("29 sites") would go red on the next
legitimate workflow edit and would prove nothing about the rule.

**Why the red cases come first, and why there is one per spelling.** The check
exists because of #1614, where two security workflows checked out
``refs/pull/<n>/merge`` in a job holding ``issues: write``. The dangerous part
of that finding was never the two files — it was that the same construction
can be written four other ways, and a sweep that matches only the literal
spelling reports a clean tree while three of them stand. Each spelling
therefore gets a constructed workflow that MUST make the check go red:

* the permission inherited from the workflow level rather than declared on the job;
* the ``ref:`` built from an expression rather than written as a literal;
* the composite action that checks out on the job's behalf;
* the ``pull_request_target`` trigger, where the checkout needs no ``ref:`` at all;
* the ``run:`` block that fetches the pull request itself;
* no ``permissions:`` block anywhere, so the repository default decides.

And the near-misses that must stay green, including the one that matters most
for #1456: a *comment* may neither raise a finding nor satisfy one.

Traces to #1614 (no TC-ID: a source-tree gate is not a user-facing case).
"""

from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.repo_scripts import load_repo_script

checker = load_repo_script("check_untrusted_checkout_permissions")

WRITE_RULE = "untrusted-checkout-write-permission"
CREDENTIAL_RULE = "untrusted-checkout-persists-credentials"
SECRET_RULE = "untrusted-checkout-secret"
SARIF_RULE = "untrusted-checkout-sarif-upload"
CACHE_SCOPE_RULE = "untrusted-checkout-default-branch-cache"
PUBLISH_CACHE_RULE = "publishing-job-restores-actions-cache"

#: The ref expression both post-merge scan workflows use (#3282).
DISPATCH_REF = (
    "${{ github.event.inputs.pull_request && format('refs/pull/{0}/merge', github.event.inputs.pull_request) || '' }}"  # noqa: E501
)


@pytest.fixture
def build_workflows(tmp_path: Path) -> Callable[..., Path]:
    """Write workflow files into a ``workflows/`` directory and return it."""

    def _build(**files: str) -> Path:
        root = tmp_path / "workflows"
        root.mkdir(exist_ok=True)
        for name, content in files.items():
            (root / f"{name}.yml").write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
        return root

    return _build


#: Rules 5 and 6 (#3289) are asserted by their own test classes. The fixtures of
#: rules 1-4 are dispatch workflows without the job-level cache gate, so rule 5
#: would fire on nearly all of them; `_rules` leaves it out so those assertions
#: keep stating exactly what they were written to state.
_LATER_RULES = frozenset({CACHE_SCOPE_RULE, PUBLISH_CACHE_RULE})


def _rules(root: Path) -> list[str]:
    return sorted(finding.rule for finding in checker.collect(root) if finding.rule not in _LATER_RULES)


def _all_rules(root: Path) -> list[str]:
    return sorted(finding.rule for finding in checker.collect(root))


def _messages(root: Path) -> str:
    return "\n".join(finding.message for finding in checker.collect(root) if finding.rule not in _LATER_RULES)


class TestItCanFail:
    """Each spelling of the class, constructed, and the check going red on it."""

    def test_the_literal_shape_from_the_issue(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            scan="""
            name: Scan
            on:
              push:
                branches: [develop]
              workflow_dispatch:
                inputs:
                  pull_request:
                    type: string
            permissions:
              contents: read
            jobs:
              scan:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - uses: actions/checkout@v7
                    with:
                      ref: refs/pull/7/merge
            """
        )
        assert _rules(root) == [CREDENTIAL_RULE, WRITE_RULE]

    def test_a_permission_inherited_from_the_workflow_level(self, build_workflows: Callable[..., Path]) -> None:
        """The job declares no `permissions:` — the write comes from above it."""
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            permissions:
              contents: read
              checks: write
            jobs:
              build:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == [WRITE_RULE]
        assert "`checks: write`" in _messages(root)

    def test_a_ref_built_from_an_expression(self, build_workflows: Callable[..., Path]) -> None:
        """`format(...)` renders the marker; a literal-only matcher misses it."""
        root = build_workflows(
            scan="""
            name: Scan
            on:
              workflow_dispatch:
                inputs:
                  pull_request:
                    type: string
            jobs:
              scan:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - uses: actions/checkout@v7
                    with:
                      ref: ${{ github.event.inputs.pull_request && format('refs/pull/{0}/merge', github.event.inputs.pull_request) || '' }}
                      persist-credentials: false
            """  # noqa: E501
        )
        assert _rules(root) == [WRITE_RULE]

    def test_a_composite_action_that_checks_out_on_the_jobs_behalf(
        self, build_workflows: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        action_dir = tmp_path / ".github" / "actions" / "prepare"
        action_dir.mkdir(parents=True)
        (action_dir / "action.yml").write_text(
            textwrap.dedent(
                """
                name: Prepare
                runs:
                  using: composite
                  steps:
                    - uses: actions/checkout@v7
                """
            ).lstrip(),
            encoding="utf-8",
        )
        monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  packages: write
                steps:
                  - uses: ./.github/actions/prepare
            """
        )
        assert _rules(root) == [WRITE_RULE]

    def test_pull_request_target_needs_no_ref_at_all(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request_target:
                types: [opened]
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  pull-requests: write
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == [WRITE_RULE]

    def test_a_run_block_that_fetches_the_pull_request(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            lane="""
            name: Lane
            on:
              workflow_dispatch:
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - run: gh pr checkout "$PR"
            """
        )
        assert _rules(root) == [WRITE_RULE]

    def test_no_permissions_block_anywhere(self, build_workflows: Callable[..., Path]) -> None:
        """The repository default decides, and this tree cannot see what it is."""
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            jobs:
              build:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == [WRITE_RULE]
        assert "repository's default token scope" in _messages(root)

    def test_write_all_is_a_write_scope(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions: write-all
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == [WRITE_RULE]


class TestItStaysGreenOnTheNearMisses:
    """Constructions that resemble the class without being it."""

    def test_a_trusted_checkout_may_hold_a_write_scope(self, build_workflows: Callable[..., Path]) -> None:
        """A push-only lane checks out the code that was already merged."""
        root = build_workflows(
            publish="""
            name: Publish
            on:
              push:
                branches: [develop]
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  packages: write
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == []

    def test_the_repaired_shape(self, build_workflows: Callable[..., Path]) -> None:
        """Explicit pull-request ref, credential dropped, write moved out."""
        root = build_workflows(
            scan="""
            name: Scan
            on:
              push:
                branches: [develop]
              workflow_dispatch:
                inputs:
                  pull_request:
                    type: string
            permissions:
              contents: read
            jobs:
              scan:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                outputs:
                  label: ${{ steps.target.outputs.label }}
                steps:
                  - uses: actions/checkout@v7
                    with:
                      ref: ${{ github.event.inputs.pull_request && format('refs/pull/{0}/merge', github.event.inputs.pull_request) || '' }}
                      persist-credentials: false
              report:
                needs: scan
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - uses: actions/download-artifact@v8
            """  # noqa: E501
        )
        assert _rules(root) == []

    def test_a_shell_comment_does_not_raise_a_finding(self, build_workflows: Callable[..., Path]) -> None:
        """#1456, the false-positive direction.

        This job has no checkout at all. Its only mention of ``gh pr checkout``
        is a shell COMMENT — and the job holds ``issues: write``, so reading
        the ``run:`` block as raw text would make it a site and raise a
        finding about a tree that never exists.
        """
        root = build_workflows(
            lane="""
            name: Lane
            on:
              workflow_dispatch:
            jobs:
              note:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - run: |
                      # gh pr checkout "$PR" would be wrong here; this lane has no tree.
                      echo "reporting only"
            """
        )
        assert checker.survey(root) == []
        assert _rules(root) == []

    def test_a_yaml_comment_does_not_satisfy_the_credential_rule(self, build_workflows: Callable[..., Path]) -> None:
        """#1456, the false-negative direction.

        The checkout really does resolve a pull-request ref and really does
        persist its credential. A comment spelled exactly as the key the check
        looks for may not make that finding go away.
        """
        root = build_workflows(
            lane="""
            name: Lane
            on:
              workflow_dispatch:
                inputs:
                  pull_request:
                    type: string
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                steps:
                  - uses: actions/checkout@v7
                    with:
                      # persist-credentials: false
                      ref: refs/pull/9/merge
            """
        )
        assert _rules(root) == [CREDENTIAL_RULE]

    def test_a_job_without_any_checkout_is_not_a_site(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            jobs:
              label:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  issues: write
                steps:
                  - run: echo "no tree here"
            """
        )
        assert _rules(root) == []
        assert checker.survey(root) == []


class TestTheRatchet:
    """The exception list is data, and it is enumerated rather than assumed."""

    def test_an_entry_silences_exactly_its_own_scope(
        self, build_workflows: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(checker.KNOWN_EXCEPTIONS, ("lane.yml", "build", "checks"), "measured elsewhere")
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                  checks: write
                  issues: write
                steps:
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == [WRITE_RULE]
        assert "`issues: write`" in _messages(root)
        assert "`checks: write`" not in _messages(root)

    def test_the_ratchets_are_empty(self) -> None:
        """No-growth enforced, not stated: an entry needs this assertion changed in review."""
        assert checker.KNOWN_EXCEPTIONS == {}
        assert checker.KNOWN_SECRET_EXCEPTIONS == {}
        assert checker.KNOWN_CACHE_EXCEPTIONS == {}
        assert checker.KNOWN_PUBLISH_CACHE_EXCEPTIONS == {}

    def test_every_recorded_exception_names_a_site_that_still_exists(self) -> None:
        """A stale entry is a silenced rule nobody can see any more."""
        scan_root = checker.REPO_ROOT / checker.DEFAULT_SCAN_ROOT
        if not scan_root.is_dir():  # pragma: no cover - outside a full checkout
            pytest.skip("no .github/workflows in this checkout")
        live = {(site.workflow, site.job, scope) for site in checker.survey(scan_root) for scope in site.write_scopes}
        stale = sorted(key for key in checker.KNOWN_EXCEPTIONS if key not in live)
        assert stale == [], f"KNOWN_EXCEPTIONS entries with no matching site: {stale}"

    def test_every_recorded_secret_exception_names_a_reference_that_still_exists(self) -> None:
        scan_root = checker.REPO_ROOT / checker.DEFAULT_SCAN_ROOT
        if not scan_root.is_dir():  # pragma: no cover - outside a full checkout
            pytest.skip("no .github/workflows in this checkout")
        live = {(site.workflow, site.job, name) for site in checker.survey(scan_root) for name in site.ungated_secrets}
        stale = sorted(key for key in checker.KNOWN_SECRET_EXCEPTIONS if key not in live)
        assert stale == [], f"KNOWN_SECRET_EXCEPTIONS entries with no matching reference: {stale}"


#: #3282's shape: a secret step, then a checkout of a pull-request ref. `__IF__` is
#: replaced by the login step's `if:` line (or nothing), `__REF__` by the ref.
SECRET_WORKFLOW = """\
name: Scan
on:
  push:
    branches: [develop]
  workflow_dispatch:
    inputs:
      pull_request:
        type: string
permissions:
  contents: read
jobs:
  scan:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - name: Log in to Docker Hub
__IF__        uses: docker/login-action@v4
        with:
          username: ${{ vars.DOCKERHUB_USERNAME }}
          password: ${{ secrets.DOCKERHUB_TOKEN }}
      - uses: actions/checkout@v7
        with:
          ref: __REF__
          persist-credentials: false
      - run: ./scripts/scan.sh
"""


def _secret_workflow(login_if: str | None, *, ref: str = DISPATCH_REF) -> str:
    gate = f"        if: {login_if}\n" if login_if is not None else ""
    return SECRET_WORKFLOW.replace("__IF__", gate).replace("__REF__", ref)


#: The ref spellings no `if:` can separate from the pull-request case.
#: Built from the pull-request event payload: empty on a push, so a push run
#: checks out its own commit and a push gate separates the two (rule 4).
EVENT_REFS = [
    pytest.param("${{ github.head_ref }}", id="head_ref"),
    pytest.param("${{ github.event.pull_request.head.sha }}", id="pull_request.head.sha"),
    pytest.param(
        "${{ format('refs/pull/{0}/merge', github.event.pull_request.number) }}",
        id="refs-pull-from-event-number",
    ),
    pytest.param("${{ format('refs/pull/{0}/head', github.head_ref) }}", id="head-shape"),
]

#: #3282 review N-1: a constant fallback, or text outside the single `${{ }}`,
#: makes "empty input / push => no pull request" false. Reading the paths alone
#: called all four separable and empty on a push.
CONSTANT_FALLBACK_REFS = [
    pytest.param("${{ inputs.pr || 'refs/pull/7/merge' }}", id="input-or-literal-ref"),
    pytest.param("${{ format('refs/pull/{0}/merge', inputs.pr || 7) }}", id="input-or-constant-number"),
    pytest.param(
        "${{ format('refs/pull/{0}/merge', github.event.pull_request.number || 7) }}",
        id="event-number-or-constant",
    ),
    pytest.param("refs/pull/7/merge${{ inputs.pr }}", id="text-outside-the-expression"),
]

#: A literal, or a ref outside the allow-list of `_ref_source` (#3282 review
#: W-1, N-1): it may name the pull request on a push as well, so not even a
#: push gate separates it.
UNREADABLE_REFS = CONSTANT_FALLBACK_REFS + [
    pytest.param("refs/pull/7/merge", id="literal-refs-pull"),
    pytest.param(
        "${{ github.event.inputs.pull_request && format('refs/pull/{0}/merge', "
        "github.event.inputs.pull_request) || github.head_ref }}",
        id="input-with-head_ref-fallback",
    ),
    pytest.param(
        "${{ inputs.pr && format('refs/pull/{0}/merge', inputs.other) || '' }}",
        id="two-different-inputs",
    ),
    pytest.param("${{ format('refs/pull/{0}/merge', inputs.pr) }}-x", id="suffix-after-the-expression"),
    pytest.param(
        "${{ inputs.pr && format('refs/pull/{0}/merge', inputs.pr) || "
        "format('refs/pull/{0}/merge', github['event']['number']) }}",
        id="input-with-bracket-fallback",
    ),
    pytest.param(
        "${{ inputs.pr && format('refs/pull/{0}/merge', inputs.pr) || fromJSON(toJSON(github)).head_ref }}",
        id="input-with-bare-context-root",
    ),
    pytest.param(
        "${{ format('refs/pull/{0}/merge', fromJSON(toJSON(inputs)).pr) }}",
        id="bare-inputs-root",
    ),
    pytest.param("${{ format('refs/pull/{0}/merge', inputs.pr || env.PR) }}", id="input-or-env"),
    pytest.param("${{ format('refs/pull/{0}/merge', vars.PR) }}", id="from-vars"),
    # An index into an input's value is separable in fact; outside the
    # allow-list it is refused anyway — a false red, never a false green.
    pytest.param("${{ format('refs/pull/{0}/merge', fromJSON(inputs.cfg)['pr']) }}", id="index-into-an-input"),
]

INSEPARABLE_REFS = EVENT_REFS + UNREADABLE_REFS


class TestTheSecretRule:
    """Rule 3: a secret in a job that checks out an explicit pull-request ref (#3282)."""

    def test_the_literal_shape_from_3282(self, build_workflows: Callable[..., Path]) -> None:
        """The fork gate is constant-true on a workflow with no `pull_request` trigger."""
        root = build_workflows(scan=_secret_workflow("github.event.pull_request.head.repo.fork != true"))
        findings = [f for f in checker.collect(root) if f.rule not in _LATER_RULES]
        assert [f.rule for f in findings] == [SECRET_RULE]
        text = (root / "scan.yml").read_text(encoding="utf-8").splitlines()
        # prose-permeable: asserts the reported line number points at the intended step of this test's own fixture
        assert "secrets.DOCKERHUB_TOKEN" in text[findings[0].line - 1]
        assert "github.event.inputs.pull_request == ''" in findings[0].message

    def test_an_ungated_secret_step(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(scan=_secret_workflow(None))
        assert _rules(root) == [SECRET_RULE]

    @pytest.mark.parametrize(
        "gate",
        [
            "github.event.inputs.pull_request == ''",
            "${{ github.event.inputs.pull_request == '' }}",
            # A bare `!` or `'` would open a YAML tag or string, so GitHub (and
            # this test) need the `${{ }}` wrapper for these spellings.
            "${{ '' == github.event.inputs.pull_request }}",
            "${{ !github.event.inputs.pull_request }}",
            "${{ ! github.event.inputs.pull_request }}",
            "inputs.pull_request == ''",
            "${{ !inputs.pull_request }}",
            "${{ !(github.event.inputs.pull_request) }}",
            "always() && github.event.inputs.pull_request == ''",
            "(github.event.inputs.pull_request == '' && success())",
            "GitHub.Event.Inputs.Pull_Request == ''",
        ],
    )
    def test_a_step_gated_on_the_input_being_empty(self, build_workflows: Callable[..., Path], gate: str) -> None:
        """The repaired shape: the login runs only when no pull-request ref is checked out."""
        root = build_workflows(scan=_secret_workflow(gate))
        assert _rules(root) == []

    @pytest.mark.parametrize(
        "gate",
        [
            pytest.param("github.event.inputs.pull_request != ''", id="selects-the-dangerous-case"),
            pytest.param("github.event.inputs.pull_request", id="truthy-input"),
            pytest.param("github.event.inputs.pull_request == '' || always()", id="disjunction"),
            pytest.param("always() || github.event.inputs.pull_request == ''", id="disjunction-reversed"),
            pytest.param("github.event.inputs.other == ''", id="a-different-input"),
            pytest.param("github.event.inputs.pull_request_number == ''", id="a-longer-name"),
            pytest.param("contains(github.event.inputs.pull_request, '')", id="mentions-it-in-a-call"),
            pytest.param("github.event_name == 'push'", id="event-gate-is-not-rule-3s-gate"),
            pytest.param(
                "${{ github.event.inputs.pull_request == '' }} && always()", id="partial-wrapper-is-always-true"
            ),
            pytest.param("${{ always() }} && ${{ github.event.inputs.pull_request == '' }}", id="two-partial-wrappers"),
        ],
    )
    def test_a_gate_that_mentions_the_input_but_does_not_require_it_empty(
        self, build_workflows: Callable[..., Path], gate: str
    ) -> None:
        root = build_workflows(scan=_secret_workflow(gate))
        assert _rules(root) == [SECRET_RULE]

    @pytest.mark.parametrize("ref", INSEPARABLE_REFS)
    def test_a_ref_no_if_can_separate_is_always_red(self, build_workflows: Callable[..., Path], ref: str) -> None:
        """The input gate is in place, but the ref is not (only) built from the input."""
        root = build_workflows(scan=_secret_workflow("github.event.inputs.pull_request == ''", ref=ref))
        assert _rules(root) == [SECRET_RULE]
        assert "no `if:` can separate" in _messages(root)

    def test_a_bracket_fallback_beside_the_input_is_not_hidden(self, build_workflows: Callable[..., Path]) -> None:
        """#3282 review W-1: on `pull_request_target` the input is empty and the
        bracket branch names the pull request — the input gate passes there."""
        ref = (
            "${{ inputs.pr && format('refs/pull/{0}/merge', inputs.pr) || "
            "format('refs/pull/{0}/merge', github['event']['number']) }}"
        )
        workflow = _secret_workflow("inputs.pr == ''", ref=ref).replace(
            "on:\n  push:\n", "on:\n  pull_request_target:\n  push:\n"
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == [SECRET_RULE]
        assert "no `if:` can separate" in _messages(root)

    @pytest.mark.parametrize("ref", CONSTANT_FALLBACK_REFS)
    def test_a_constant_fallback_is_not_separated_by_the_input_gate(
        self, build_workflows: Callable[..., Path], ref: str
    ) -> None:
        """#3282 review N-1: `inputs.pr == ''` holds and the ref is still a pull request."""
        root = build_workflows(scan=_secret_workflow("inputs.pr == ''", ref=ref))
        assert _rules(root) == [SECRET_RULE]
        assert "no `if:` can separate" in _messages(root)

    @pytest.mark.parametrize(
        "ref",
        [
            pytest.param("${{ format('refs/pull/{0}/head', inputs.pull_request) }}", id="format-head"),
            pytest.param(
                "${{ Inputs.Pull_Request && FORMAT( 'refs/pull/{0}/merge' , inputs.pull_request ) || '' }}",
                id="case-and-whitespace",
            ),
        ],
    )
    def test_the_allowed_input_shapes_are_separable(self, build_workflows: Callable[..., Path], ref: str) -> None:
        root = build_workflows(scan=_secret_workflow("github.event.inputs.pull_request == ''", ref=ref))
        assert _rules(root) == []

    def test_a_run_block_that_fetches_the_pull_request_is_inseparable(
        self, build_workflows: Callable[..., Path]
    ) -> None:
        root = build_workflows(
            lane="""
            name: Lane
            on:
              workflow_dispatch:
                inputs:
                  pull_request:
                    type: string
            jobs:
              build:
                runs-on: ubuntu-latest
                permissions:
                  contents: read
                steps:
                  - run: gh pr checkout "$PR"
                    env:
                      PR: ${{ github.event.inputs.pull_request }}
                  - if: github.event.inputs.pull_request == ''
                    run: ./publish.sh
                    env:
                      TOKEN: ${{ secrets.PUBLISH_TOKEN }}
            """
        )
        assert _rules(root) == [SECRET_RULE]

    def test_a_secret_step_after_the_checkout_is_no_better(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            scan=SECRET_WORKFLOW.replace("__IF__", "        if: github.event.inputs.pull_request == ''\n")
            .replace("__REF__", DISPATCH_REF)
            .replace(
                "      - run: ./scripts/scan.sh\n",
                "      - run: ./scripts/scan.sh\n        env:\n          API_KEY: ${{ secrets.SCAN_KEY }}\n",
            )
        )
        assert _rules(root) == [SECRET_RULE]
        assert "`secrets.SCAN_KEY`" in _messages(root)
        assert "DOCKERHUB_TOKEN" not in _messages(root)

    @pytest.mark.parametrize(
        "reference",
        [
            pytest.param('echo "${{ secrets.TOKEN }}" | docker login --password-stdin', id="in-run-text"),
            pytest.param("# ${{ secrets.TOKEN }} is substituted even in a comment", id="in-a-shell-comment"),
            pytest.param("echo '${{ secrets['TOKEN'] }}'", id="index-spelling"),
            pytest.param("echo '${{ toJSON(secrets) }}'", id="whole-context"),
        ],
    )
    def test_every_spelling_of_the_secret_context(self, build_workflows: Callable[..., Path], reference: str) -> None:
        root = build_workflows(
            scan=_secret_workflow("github.event.inputs.pull_request == ''").replace(
                "      - run: ./scripts/scan.sh\n", f"      - run: |\n          {reference}\n"
            )
        )
        assert _rules(root) == [SECRET_RULE]

    @pytest.mark.parametrize(
        "block",
        [
            pytest.param("    env:\n      TOKEN: ${{ secrets.TOKEN }}\n", id="job-env"),
            pytest.param(
                "    services:\n      db:\n        image: private/db\n        credentials:\n"
                "          username: me\n          password: ${{ secrets.REGISTRY }}\n",
                id="service-credentials",
            ),
            pytest.param("    secrets: inherit\n", id="secrets-inherit"),
        ],
    )
    def test_a_job_level_secret_cannot_be_gated_per_step(
        self, build_workflows: Callable[..., Path], block: str
    ) -> None:
        workflow = _secret_workflow("github.event.inputs.pull_request == ''").replace(
            "    runs-on: ubuntu-latest\n", "    runs-on: ubuntu-latest\n" + block
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == [SECRET_RULE]
        assert "job-level" in _messages(root)

    def test_a_workflow_level_env_secret(self, build_workflows: Callable[..., Path]) -> None:
        workflow = _secret_workflow("github.event.inputs.pull_request == ''").replace(
            "permissions:\n  contents: read\njobs:",
            "env:\n  TOKEN: ${{ secrets.TOKEN }}\npermissions:\n  contents: read\njobs:",
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == [SECRET_RULE]
        assert "workflow-level" in _messages(root)

    def test_a_job_gated_as_a_whole_may_read_secrets(self, build_workflows: Callable[..., Path]) -> None:
        """A job whose `if:` requires the input empty never checks out the pull request."""
        workflow = _secret_workflow(None).replace(
            "    runs-on: ubuntu-latest\n",
            "    if: github.event.inputs.pull_request == ''\n    runs-on: ubuntu-latest\n"
            "    env:\n      TOKEN: ${{ secrets.TOKEN }}\n",
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == []

    def test_a_secret_in_a_job_without_the_checkout(self, build_workflows: Callable[..., Path]) -> None:
        """The report job reads the secret; the scan job, which holds the tree, does not."""
        workflow = _secret_workflow("github.event.inputs.pull_request == ''") + (
            "  report:\n    needs: scan\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - run: ./notify.sh\n        env:\n          HOOK: ${{ secrets.HOOK }}\n"
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == []

    @pytest.mark.parametrize(
        "run",
        [
            pytest.param('echo "decrypt secrets.yaml"', id="prose-outside-an-expression"),
            pytest.param("echo '${{ format('secrets.{0}', 'x') }}'", id="inside-a-string-literal"),
            pytest.param("echo '${{ github.secrets_dir }}'", id="a-longer-identifier"),
        ],
    )
    def test_text_that_only_looks_like_a_secret(self, build_workflows: Callable[..., Path], run: str) -> None:
        root = build_workflows(
            scan=_secret_workflow("github.event.inputs.pull_request == ''").replace(
                "      - run: ./scripts/scan.sh\n", f"      - run: |\n          {run}\n"
            )
        )
        assert _rules(root) == []

    def test_a_pull_request_trigger_checkout_is_not_rule_3s_shape(self, build_workflows: Callable[..., Path]) -> None:
        """Without an explicit ref the platform withholds secrets from forks itself."""
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            permissions:
              contents: read
            jobs:
              build:
                runs-on: ubuntu-latest
                steps:
                  - if: github.event.pull_request.head.repo.fork != true
                    uses: docker/login-action@v4
                    with:
                      password: ${{ secrets.DOCKERHUB_TOKEN }}
                  - uses: actions/checkout@v7
            """
        )
        assert _rules(root) == []

    def test_an_exception_silences_exactly_its_own_secret(
        self, build_workflows: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(checker.KNOWN_SECRET_EXCEPTIONS, ("scan.yml", "scan", "DOCKERHUB_TOKEN"), "measured")
        root = build_workflows(scan=_secret_workflow(None))
        assert _rules(root) == []
        root = build_workflows(
            scan=_secret_workflow(None).replace(
                "      - run: ./scripts/scan.sh\n",
                "      - run: ./scripts/scan.sh\n        env:\n          KEY: ${{ secrets.OTHER }}\n",
            )
        )
        assert _rules(root) == [SECRET_RULE]
        assert "`secrets.OTHER`" in _messages(root)

    def test_list_names_the_ungated_secret(
        self, build_workflows: Callable[..., Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = build_workflows(scan=_secret_workflow(None))
        assert checker.main(["--scan-root", str(root), "--list"]) == checker.EXIT_FINDINGS
        assert "scan.yml: job `scan` [explicit-ref] — no write scope; ungated secret(s): DOCKERHUB_TOKEN" in (
            capsys.readouterr().out
        )


#: A scan job that checks out the pull request, and a report job that uploads
#: SARIF. `__JOB_IF__` / `__STEP_IF__` are the report job's and the upload's gates.
SARIF_WORKFLOW = """\
name: Scan
on:
  push:
    branches: [develop]
  workflow_dispatch:
    inputs:
      pull_request:
        type: string
permissions:
  contents: read
jobs:
  scan:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7
        with:
          ref: __REF__
          persist-credentials: false
      - run: ./scripts/scan.sh > results.sarif
  report-findings:
    needs: scan
    if: __JOB_IF__
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - name: Upload SARIF to Code Scanning
        if: __STEP_IF__
        uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: results.sarif
"""


def _sarif_workflow(*, job_if: str = "always()", step_if: str = "always()", ref: str = DISPATCH_REF) -> str:
    return SARIF_WORKFLOW.replace("__JOB_IF__", job_if).replace("__STEP_IF__", step_if).replace("__REF__", ref)


class TestTheSarifRule:
    """Rule 4: a Code Scanning upload in a workflow that checks out pull-request code (#3282)."""

    def test_the_literal_shape_from_3282(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(scan=_sarif_workflow(step_if="always() && hashFiles('results.sarif') != ''"))
        findings = [f for f in checker.collect(root) if f.rule not in _LATER_RULES]
        assert [f.rule for f in findings] == [SARIF_RULE]
        text = (root / "scan.yml").read_text(encoding="utf-8").splitlines()
        # prose-permeable: asserts the reported line number points at the intended step of this test's own fixture
        assert "upload-sarif" in text[findings[0].line - 1]

    @pytest.mark.parametrize(
        ("job_if", "step_if"),
        [
            pytest.param("always() && github.event_name == 'push'", "always()", id="job-gate"),
            pytest.param("always()", "github.event_name == 'push' && hashFiles('results.sarif') != ''", id="step-gate"),
            pytest.param("always()", "${{ 'push' == github.event_name }}", id="reversed-spelling"),
            pytest.param("${{ always() && github.event_name == 'push' }}", "always()", id="wrapped"),
        ],
    )
    def test_an_upload_gated_on_push(self, build_workflows: Callable[..., Path], job_if: str, step_if: str) -> None:
        root = build_workflows(scan=_sarif_workflow(job_if=job_if, step_if=step_if))
        assert _rules(root) == []

    def test_an_upload_gated_on_the_input_being_empty(self, build_workflows: Callable[..., Path]) -> None:
        """No pull request named: the run scanned the dispatch ref's own code."""
        root = build_workflows(scan=_sarif_workflow(step_if="always() && github.event.inputs.pull_request == ''"))
        assert _rules(root) == []

    @pytest.mark.parametrize("ref", INSEPARABLE_REFS)
    def test_the_input_gate_does_not_help_an_inseparable_ref(
        self, build_workflows: Callable[..., Path], ref: str
    ) -> None:
        root = build_workflows(scan=_sarif_workflow(step_if="github.event.inputs.pull_request == ''", ref=ref))
        assert _rules(root) == [SARIF_RULE]

    @pytest.mark.parametrize("ref", EVENT_REFS)
    def test_the_push_gate_separates_a_ref_that_is_empty_on_push(
        self, build_workflows: Callable[..., Path], ref: str
    ) -> None:
        root = build_workflows(scan=_sarif_workflow(step_if="github.event_name == 'push'", ref=ref))
        assert _rules(root) == []

    @pytest.mark.parametrize("ref", UNREADABLE_REFS)
    def test_the_push_gate_does_not_separate_a_ref_present_on_push(
        self, build_workflows: Callable[..., Path], ref: str
    ) -> None:
        """#3282 review W-2: a literal ref checks out the pull request on the push itself."""
        root = build_workflows(scan=_sarif_workflow(job_if="github.event_name == 'push'", ref=ref))
        assert _rules(root) == [SARIF_RULE]
        assert "no `if:` separates the upload" in _messages(root)

    def test_the_push_gate_does_not_separate_a_run_fetch(self, build_workflows: Callable[..., Path]) -> None:
        workflow = _sarif_workflow(job_if="github.event_name == 'push'").replace(
            "      - uses: actions/checkout@v7\n        with:\n          ref: " + DISPATCH_REF + "\n"
            "          persist-credentials: false\n",
            "      - run: gh pr checkout 7\n",
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == [SARIF_RULE]

    @pytest.mark.parametrize(
        "job_if",
        [
            pytest.param("${{ github.event_name == 'push' }} && always()", id="wrapper-then-and"),
            pytest.param("always() && ${{ github.event_name == 'push' }}", id="and-then-wrapper"),
            pytest.param("${{ always() }} && ${{ github.event_name == 'push' }}", id="two-wrappers"),
        ],
    )
    def test_a_partial_expression_wrapper_is_opaque(self, build_workflows: Callable[..., Path], job_if: str) -> None:
        """#3282 review W-3: GitHub reads such an `if:` as a non-empty string — always true."""
        root = build_workflows(scan=_sarif_workflow(job_if=job_if))
        assert _rules(root) == [SARIF_RULE]

    @pytest.mark.parametrize(
        "step_if",
        [
            pytest.param("github.event_name != 'pull_request'", id="excludes-another-event"),
            pytest.param("always() || github.event_name == 'push'", id="disjunction"),
            pytest.param(
                "github.event_name == 'push' || github.event_name == 'workflow_dispatch'", id="push-or-dispatch"
            ),
            pytest.param("contains(github.event_name, 'push')", id="contains"),
            pytest.param("github.event.inputs.pull_request != ''", id="input-not-empty"),
            pytest.param("github.ref == 'refs/heads/develop'", id="ref-gate-a-dispatch-passes"),
        ],
    )
    def test_a_gate_that_does_not_require_push(self, build_workflows: Callable[..., Path], step_if: str) -> None:
        root = build_workflows(scan=_sarif_workflow(step_if=step_if))
        assert _rules(root) == [SARIF_RULE]

    def test_a_workflow_without_a_pull_request_checkout_may_upload(self, build_workflows: Callable[..., Path]) -> None:
        """The nightly scans what it was dispatched on; its upload is its own ref's analysis."""
        root = build_workflows(scan=_sarif_workflow(ref="${{ github.sha }}"))
        assert _rules(root) == []

    def test_analyze_uploads_unless_told_not_to(self, build_workflows: Callable[..., Path]) -> None:
        analyze = _sarif_workflow().replace("github/codeql-action/upload-sarif@v4", "github/codeql-action/analyze@v4")
        assert _rules(build_workflows(scan=analyze)) == [SARIF_RULE]
        quiet = analyze.replace("          sarif_file: results.sarif\n", "          upload: never\n")
        assert _rules(build_workflows(scan=quiet)) == []

    def test_a_composite_action_that_uploads_on_the_jobs_behalf(
        self, build_workflows: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        action_dir = tmp_path / ".github" / "actions" / "publish"
        action_dir.mkdir(parents=True)
        (action_dir / "action.yml").write_text(
            "name: Publish\nruns:\n  using: composite\n  steps:\n"
            "    - uses: github/codeql-action/upload-sarif@v4\n      with:\n        sarif_file: results.sarif\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
        workflow = _sarif_workflow().replace(
            "        uses: github/codeql-action/upload-sarif@v4\n        with:\n          sarif_file: results.sarif\n",
            "        uses: ./.github/actions/publish\n",
        )
        root = build_workflows(scan=workflow)
        assert _rules(root) == [SARIF_RULE]


#: The job-level gate commit d2914728a added to both post-merge scan jobs (#3289).
CACHE_GATE = (
    "github.event.inputs.pull_request == '' || "
    "(startsWith(github.ref, 'refs/heads/') && "
    "github.ref != format('refs/heads/{0}', github.event.repository.default_branch))"
)

#: A dispatchable scan job that checks out the pull request. `__JOB_IF__` and
#: `__STEP_IF__` become `if:` lines (or nothing); `>-` folds the expression so
#: any quoting in it stays YAML-safe.
CACHE_WORKFLOW = """\
name: Scan
on:
  push:
    branches: [develop]
  workflow_dispatch:
    inputs:
      pull_request:
        type: string
permissions:
  contents: read
jobs:
  scan:
__JOB_IF__    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - name: Check out
__STEP_IF__        uses: actions/checkout@v7
        with:
          ref: __REF__
          persist-credentials: false
"""


def _cache_workflow(job_if: str | None, *, step_if: str | None = None, ref: str = DISPATCH_REF) -> str:
    job_gate = f"    if: >-\n      {job_if}\n" if job_if is not None else ""
    step_gate = f"        if: >-\n          {step_if}\n" if step_if is not None else ""
    return CACHE_WORKFLOW.replace("__JOB_IF__", job_gate).replace("__STEP_IF__", step_gate).replace("__REF__", ref)


def _cache_rules(root: Path) -> list[str]:
    return sorted(f.rule for f in checker.collect(root) if f.rule == CACHE_SCOPE_RULE)


class TestTheDefaultBranchCacheRule:
    """Rule 5: a pull-request checkout in a run that may write the default branch's cache (#3289)."""

    def test_the_pre_3289_shape(self, build_workflows: Callable[..., Path]) -> None:
        """No job-level `if:` at all — what both scan jobs looked like before d2914728a."""
        root = build_workflows(scan=_cache_workflow(None))
        findings = [f for f in checker.collect(root) if f.rule == CACHE_SCOPE_RULE]
        assert len(findings) == 1
        text = (root / "scan.yml").read_text(encoding="utf-8").splitlines()
        assert text[findings[0].line - 1].strip() == "scan:"
        message = findings[0].message
        assert "job `scan`" in message
        assert f"line {findings[0].line}" in message
        assert "job-level `if:`" in message
        assert "develop" in message

    def test_the_gate_only_on_the_step(self, build_workflows: Callable[..., Path]) -> None:
        """The cache token is the job's: a skipped step leaves the job's other steps running."""
        root = build_workflows(scan=_cache_workflow(None, step_if=CACHE_GATE))
        assert _cache_rules(root) == [CACHE_SCOPE_RULE]

    @pytest.mark.parametrize(
        "job_if",
        [
            pytest.param("github.event.inputs.pull_request != ''", id="input-not-empty"),
            pytest.param(
                "github.event.inputs.pull_request == '' || "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch)",
                id="no-startswith-tags-pass",
            ),
            pytest.param(
                "github.event.inputs.pull_request == '' || "
                "(startsWith(github.ref, 'refs/heads/') && github.ref != 'refs/heads/main')",
                id="excludes-the-wrong-branch",
            ),
            pytest.param(CACHE_GATE + " || always()", id="a-third-disjunct"),
            pytest.param("github.event.inputs.pull_request == '' || always()", id="input-or-always"),
            pytest.param(
                "always() || (startsWith(github.ref, 'refs/heads/') && "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch))",
                id="always-or-branch-guard",
            ),
            pytest.param(
                "github.event.inputs.other == '' || (startsWith(github.ref, 'refs/heads/') && "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch))",
                id="empty-side-names-another-input",
            ),
            pytest.param(
                "github.event.inputs.pull_request == '' || (startsWith(github.ref, 'refs/heads/') || "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch))",
                id="branch-guard-is-a-disjunction",
            ),
            pytest.param(
                "github.event.inputs.pull_request == '' || "
                "(startsWith(github.ref, 'refs/heads/') && github.ref_name != 'develop')",
                id="ref_name-spelling",
            ),
            pytest.param(
                "(startsWith(github.ref, 'refs/heads/') && "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch))",
                id="branch-guard-alone",
            ),
            pytest.param(
                "github.event.inputs.pull_request == '' || (startsWith(github.ref, 'refs/heads/') && "
                "github.ref != format('refs/heads/{0}', github.event.repository.default_branch) && always())",
                id="branch-guard-with-a-third-conjunct",
            ),
            pytest.param("${{ " + CACHE_GATE + " }} && always()", id="partial-wrapper-is-always-true"),
        ],
    )
    def test_a_job_gate_that_does_not_exclude_the_default_branch(
        self, build_workflows: Callable[..., Path], job_if: str
    ) -> None:
        root = build_workflows(scan=_cache_workflow(job_if))
        assert _cache_rules(root) == [CACHE_SCOPE_RULE]

    @pytest.mark.parametrize("ref", INSEPARABLE_REFS)
    def test_a_ref_no_job_gate_can_tie_to_the_input(self, build_workflows: Callable[..., Path], ref: str) -> None:
        """A literal ref, an event path or a fallback: the d2914728a gate does not separate it."""
        root = build_workflows(scan=_cache_workflow(CACHE_GATE, ref=ref))
        assert _cache_rules(root) == [CACHE_SCOPE_RULE]
        assert "KNOWN_CACHE_EXCEPTIONS" in "\n".join(f.message for f in checker.collect(root))

    def test_a_run_fetch_in_a_dispatch_workflow(self, build_workflows: Callable[..., Path]) -> None:
        workflow = _cache_workflow(CACHE_GATE).replace(
            "        uses: actions/checkout@v7\n        with:\n          ref: " + DISPATCH_REF + "\n"
            "          persist-credentials: false\n",
            "        run: gh pr checkout 7\n",
        )
        root = build_workflows(scan=workflow)
        assert _cache_rules(root) == [CACHE_SCOPE_RULE]

    @pytest.mark.parametrize(
        "trigger",
        [
            pytest.param("  schedule:\n    - cron: '0 3 * * *'\n", id="schedule"),
            pytest.param("  workflow_call:\n", id="workflow_call"),
            pytest.param("  pull_request_target:\n", id="pull_request_target"),
        ],
    )
    def test_every_trigger_but_pull_request_is_in_scope(
        self, build_workflows: Callable[..., Path], trigger: str
    ) -> None:
        workflow = _cache_workflow(None, ref="refs/pull/7/merge").replace(
            "on:\n  push:\n    branches: [develop]\n  workflow_dispatch:\n    inputs:\n"
            "      pull_request:\n        type: string\n",
            "on:\n" + trigger,
        )
        root = build_workflows(scan=workflow)
        assert _cache_rules(root) == [CACHE_SCOPE_RULE]

    @pytest.mark.parametrize(
        "job_if",
        [
            pytest.param(CACHE_GATE, id="the-d2914728a-expression"),
            pytest.param(
                "github.event.inputs.pull_request == '' || "
                "(startsWith(github.ref, 'refs/heads/') && github.ref != 'refs/heads/develop')",
                id="literal-default-branch",
            ),
            pytest.param(
                "(startsWith(github.ref, 'refs/heads/') && 'refs/heads/develop' != github.ref) || "
                "'' == github.event.inputs.pull_request",
                id="reversed-operands-and-terms",
            ),
            pytest.param(
                "${{ !inputs.pull_request || (format('refs/heads/{0}', github.event.repository.default_branch) "
                "!= github.ref && startsWith(github.ref, 'refs/heads/')) }}",
                id="wrapped-negation-format-reversed",
            ),
            pytest.param("(" + CACHE_GATE + ")", id="outer-parentheses"),
            pytest.param("always() && (" + CACHE_GATE + ")", id="a-conjunct-of-the-job-if"),
            pytest.param(
                "github.event.inputs.pull_request == '' || ((startsWith(github.ref, 'refs/heads/')) && "
                "(github.ref != 'refs/heads/develop'))",
                id="parenthesised-guard-terms",
            ),
            pytest.param(
                "GitHub.Event.Inputs.Pull_Request == '' || (StartsWith(GitHub.Ref, 'refs/heads/') && "
                "GitHub.Ref != 'refs/heads/DEVELOP')",
                id="case-insensitive",
            ),
            pytest.param("github.event.inputs.pull_request == ''", id="never-runs-the-pull-request"),
            pytest.param("always() && github.event.inputs.pull_request == ''", id="input-empty-as-a-conjunct"),
        ],
    )
    def test_an_accepted_job_gate(self, build_workflows: Callable[..., Path], job_if: str) -> None:
        root = build_workflows(scan=_cache_workflow(job_if))
        assert _all_rules(root) == []

    def test_a_pull_request_only_workflow_is_not_in_scope(self, build_workflows: Callable[..., Path]) -> None:
        """A `pull_request` run writes only its own merge-ref scope, which nothing else restores."""
        root = build_workflows(
            lane="""
            name: Lane
            on:
              pull_request:
            permissions:
              contents: read
            jobs:
              build:
                runs-on: ubuntu-latest
                steps:
                  - uses: actions/checkout@v7
                    with:
                      ref: ${{ github.event.pull_request.head.sha }}
                      persist-credentials: false
            """
        )
        assert _all_rules(root) == []

    def test_a_job_without_a_pull_request_checkout_needs_no_gate(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(scan=_cache_workflow(None, ref="${{ github.sha }}"))
        assert _all_rules(root) == []

    def test_the_default_branch_comes_from_settings_yml_when_it_declares_one(
        self, build_workflows: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / ".github").mkdir()
        (tmp_path / ".github" / "settings.yml").write_text(
            "repository:\n  name: x\n  default_branch: main\n", encoding="utf-8"
        )
        monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
        assert checker.default_branch() == "main"
        guard = "(startsWith(github.ref, 'refs/heads/') && github.ref != 'refs/heads/{0}')"
        main_gate = "github.event.inputs.pull_request == '' || " + guard.format("main")
        develop_gate = "github.event.inputs.pull_request == '' || " + guard.format("develop")
        assert _cache_rules(build_workflows(scan=_cache_workflow(main_gate))) == []
        assert _cache_rules(build_workflows(scan=_cache_workflow(develop_gate))) == [CACHE_SCOPE_RULE]

    def test_the_constant_is_used_when_settings_yml_is_silent(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / ".github").mkdir()
        (tmp_path / ".github" / "settings.yml").write_text("repository:\n  name: x\n", encoding="utf-8")
        monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
        assert checker.default_branch() == checker.DEFAULT_BRANCH == "develop"

    def test_the_real_settings_yml_does_not_contradict_the_constant(self) -> None:
        """The constant is a fallback, not a second source that may drift from the first."""
        assert checker.default_branch() == checker.DEFAULT_BRANCH

    def test_an_exception_silences_exactly_its_own_job(
        self, build_workflows: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(checker.KNOWN_CACHE_EXCEPTIONS, ("scan.yml", "scan"), "measured")
        assert _cache_rules(build_workflows(scan=_cache_workflow(None))) == []
        assert _cache_rules(build_workflows(other=_cache_workflow(None))) == [CACHE_SCOPE_RULE]

    def test_list_names_the_missing_cache_gate(
        self, build_workflows: Callable[..., Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = build_workflows(scan=_cache_workflow(None))
        assert checker.main(["--scan-root", str(root), "--list"]) == checker.EXIT_FINDINGS
        assert "scan.yml: job `scan` [explicit-ref] — no write scope; default-branch cache gate missing" in (
            capsys.readouterr().out
        )

    def test_json_carries_the_rule(
        self, build_workflows: Callable[..., Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = build_workflows(scan=_cache_workflow(None))
        assert checker.main(["--scan-root", str(root), "--json"]) == checker.EXIT_FINDINGS
        assert f'"rule": "{CACHE_SCOPE_RULE}"' in capsys.readouterr().out


#: A publishing job; `__PERMISSIONS__` is its permission block, `__STEP__` one more step.
PUBLISH_WORKFLOW = """\
name: Publish
on:
  push:
    branches: [develop]
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-latest
__PERMISSIONS__    steps:
      - uses: actions/checkout@v7
__STEP__"""

_WRITE_PERMISSIONS = "    permissions:\n      contents: read\n      packages: write\n"


def _publish_workflow(step: str, *, permissions: str = _WRITE_PERMISSIONS) -> str:
    return PUBLISH_WORKFLOW.replace("__PERMISSIONS__", permissions).replace(
        "__STEP__", textwrap.indent(textwrap.dedent(step).strip("\n"), "      ") + "\n"
    )


_BUILD_PUSH_GHA_FROM = """\
- uses: docker/build-push-action@v7
  with:
    push: true
    cache-from: type=gha,scope=backend
"""

_SETUP_UV_PLAIN = """\
- uses: astral-sh/setup-uv@v7
"""


class TestThePublishingCacheRule:
    """Rule 6: a job that can publish or report a verdict must not restore the shared Actions cache (#3289, #3290)."""

    @pytest.mark.parametrize(
        "step",
        [
            pytest.param(_BUILD_PUSH_GHA_FROM, id="build-push-cache-from-gha"),
            pytest.param(
                "- uses: docker/build-push-action@v7\n  with:\n    cache-to: type=gha,mode=max\n",
                id="build-push-cache-to-gha",
            ),
            pytest.param(
                "- uses: docker/bake-action@v7\n  with:\n    set: |\n      *.cache-from=type=gha\n",
                id="bake-set-cache-from-gha",
            ),
            pytest.param("- uses: astral-sh/setup-uv@v7\n  with:\n    enable-cache: true\n", id="setup-uv-enabled"),
            pytest.param(_SETUP_UV_PLAIN, id="setup-uv-default-is-auto"),
            pytest.param("- uses: astral-sh/setup-uv@v7\n  with:\n    enable-cache: auto\n", id="setup-uv-auto"),
            pytest.param(
                "- uses: actions/cache/restore@v5\n  with:\n    path: ~/.cache\n    key: k\n", id="cache-restore"
            ),
            pytest.param("- uses: actions/cache@v5\n  with:\n    path: ~/.cache\n    key: k\n", id="cache"),
            pytest.param("- uses: actions/setup-go@v6\n  with:\n    go-version: '1.25'\n", id="setup-go-default"),
            pytest.param("- uses: actions/setup-go@v6\n  with:\n    cache: true\n", id="setup-go-cache-true"),
            pytest.param("- uses: actions/setup-python@v6\n  with:\n    cache: pip\n", id="setup-python-cache"),
            pytest.param("- uses: actions/setup-node@v6\n  with:\n    cache: npm\n", id="setup-node-cache"),
            pytest.param("- uses: actions/setup-java@v5\n  with:\n    cache: maven\n", id="setup-java-cache"),
            pytest.param("- uses: actions/setup-dotnet@v5\n  with:\n    cache: true\n", id="setup-dotnet-cache"),
            pytest.param("- uses: crazy-max/ghaction-github-runtime@v3\n", id="runtime-token-exported"),
        ],
    )
    def test_a_write_job_that_restores_the_cache(self, build_workflows: Callable[..., Path], step: str) -> None:
        root = build_workflows(publish=_publish_workflow(step))
        findings = checker.collect(root)
        assert [f.rule for f in findings] == [PUBLISH_CACHE_RULE]
        text = (root / "publish.yml").read_text(encoding="utf-8").splitlines()
        reported = text[findings[0].line - 1]
        # prose-permeable: asserts the reported line number points at the cache step of this test's own fixture
        assert "uses:" in reported and "checkout" not in reported
        assert "job `build`" in findings[0].message
        assert "`packages: write`" in findings[0].message

    def test_a_write_scope_inherited_from_the_workflow_level(self, build_workflows: Callable[..., Path]) -> None:
        workflow = _publish_workflow(_BUILD_PUSH_GHA_FROM, permissions="").replace(
            "permissions:\n  contents: read\n", "permissions:\n  contents: read\n  packages: write\n"
        )
        root = build_workflows(publish=workflow)
        assert _all_rules(root) == [PUBLISH_CACHE_RULE]

    def test_write_all_is_a_write_scope(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(publish=_publish_workflow(_SETUP_UV_PLAIN, permissions="    permissions: write-all\n"))
        assert _all_rules(root) == [PUBLISH_CACHE_RULE]

    def test_the_repository_default_counts_as_write(self, build_workflows: Callable[..., Path]) -> None:
        """No `permissions:` anywhere: the tree cannot see the default, so it fails closed."""
        workflow = _publish_workflow(_SETUP_UV_PLAIN, permissions="").replace("permissions:\n  contents: read\n", "")
        root = build_workflows(publish=workflow)
        assert _all_rules(root) == [PUBLISH_CACHE_RULE]
        assert "repository default" in "\n".join(f.message for f in checker.collect(root))

    def test_a_composite_action_that_restores_on_the_jobs_behalf(
        self, build_workflows: Callable[..., Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        action_dir = tmp_path / ".github" / "actions" / "warm"
        action_dir.mkdir(parents=True)
        (action_dir / "action.yml").write_text(
            "name: Warm\nruns:\n  using: composite\n  steps:\n"
            "    - uses: actions/cache@v5\n      with:\n        path: ~/.cache\n        key: k\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
        root = build_workflows(publish=_publish_workflow("- uses: ./.github/actions/warm\n"))
        findings = checker.collect(root)
        assert [f.rule for f in findings] == [PUBLISH_CACHE_RULE]
        assert ".github/actions/warm" in findings[0].message

    @pytest.mark.parametrize(
        "step",
        [
            pytest.param("- uses: astral-sh/setup-uv@v7\n  with:\n    enable-cache: false\n", id="setup-uv-off"),
            pytest.param(
                "- uses: astral-sh/setup-uv@v7\n  with:\n    enable-cache: 'false'\n", id="setup-uv-off-quoted"
            ),
            pytest.param(
                "- uses: astral-sh/setup-uv@v7\n  with:\n    restore-cache: false\n", id="setup-uv-no-restore"
            ),
            pytest.param("- uses: actions/setup-go@v6\n  with:\n    cache: false\n", id="setup-go-off"),
            pytest.param("- uses: actions/setup-python@v6\n  with:\n    python-version: '3.14'\n", id="setup-python"),
            pytest.param("- uses: actions/setup-node@v6\n  with:\n    cache: ''\n", id="setup-node-empty-cache"),
            pytest.param(
                "- uses: docker/build-push-action@v7\n  with:\n    push: true\n"
                "    cache-from: type=registry,ref=example/cache\n",
                id="build-push-registry-cache",
            ),
            pytest.param("- run: echo 'type=gha is prose in a run block'\n", id="type-gha-in-run-text"),
        ],
    )
    def test_a_write_job_without_the_actions_cache(self, build_workflows: Callable[..., Path], step: str) -> None:
        root = build_workflows(publish=_publish_workflow(step))
        assert _all_rules(root) == []

    @pytest.mark.parametrize("step", [_BUILD_PUSH_GHA_FROM, _SETUP_UV_PLAIN])
    def test_a_read_only_job_may_restore_the_cache(self, build_workflows: Callable[..., Path], step: str) -> None:
        root = build_workflows(publish=_publish_workflow(step, permissions="    permissions:\n      contents: read\n"))
        assert _all_rules(root) == []

    @pytest.mark.parametrize("scope", ["checks", "statuses", "security-events", "actions"])
    @pytest.mark.parametrize("step", [_BUILD_PUSH_GHA_FROM, "- uses: crazy-max/ghaction-github-runtime@v3\n"])
    def test_every_integrity_scope_counts(self, build_workflows: Callable[..., Path], scope: str, step: str) -> None:
        """A job that restores the cache must not hold a token that reports a verdict (#3290)."""
        permissions = f"    permissions:\n      contents: read\n      {scope}: write\n"
        root = build_workflows(publish=_publish_workflow(step, permissions=permissions))
        findings = checker.collect(root)
        assert [f.rule for f in findings] == [PUBLISH_CACHE_RULE]
        assert f"`{scope}: write`" in findings[0].message

    @pytest.mark.parametrize("scope", ["checks", "statuses", "security-events", "actions"])
    def test_an_integrity_scope_inherited_from_the_workflow_level(
        self, build_workflows: Callable[..., Path], scope: str
    ) -> None:
        """The shape `e2e-nightly.yml`'s `e2e` job had before #3290: workflow-level `checks: write`."""
        workflow = _publish_workflow("- uses: crazy-max/ghaction-github-runtime@v3\n", permissions="").replace(
            "permissions:\n  contents: read\n", f"permissions:\n  contents: read\n  {scope}: write\n"
        )
        root = build_workflows(publish=workflow)
        findings = checker.collect(root)
        assert [f.rule for f in findings] == [PUBLISH_CACHE_RULE]
        assert f"`{scope}: write`" in findings[0].message

    def test_a_job_block_replaces_a_workflow_level_integrity_scope(self, build_workflows: Callable[..., Path]) -> None:
        workflow = _publish_workflow(
            "- uses: crazy-max/ghaction-github-runtime@v3\n", permissions="    permissions:\n      contents: read\n"
        ).replace("permissions:\n  contents: read\n", "permissions:\n  contents: read\n  checks: write\n", 1)
        root = build_workflows(publish=workflow)
        assert _all_rules(root) == []
        assert checker.publishers(root) == []

    @pytest.mark.parametrize("scope", ["issues", "pull-requests", "discussions"])
    @pytest.mark.parametrize("step", [_BUILD_PUSH_GHA_FROM, "- uses: crazy-max/ghaction-github-runtime@v3\n"])
    def test_a_conversation_scope_does_not_count(
        self, build_workflows: Callable[..., Path], scope: str, step: str
    ) -> None:
        """`issues`, `pull-requests`, `discussions` stay outside rule 6's population (#3290)."""
        permissions = f"    permissions:\n      contents: read\n      {scope}: write\n"
        root = build_workflows(publish=_publish_workflow(step, permissions=permissions))
        assert _all_rules(root) == []
        assert checker.publishers(root) == []

    @pytest.mark.parametrize("scope", ["contents", "packages", "attestations", "id-token", "deployments", "pages"])
    def test_every_publishing_scope_counts(self, build_workflows: Callable[..., Path], scope: str) -> None:
        permissions = f"    permissions:\n      {scope}: write\n"
        root = build_workflows(publish=_publish_workflow(_SETUP_UV_PLAIN, permissions=permissions))
        assert [f.rule for f in checker.collect(root)] == [PUBLISH_CACHE_RULE]

    def test_a_reusable_workflow_job_is_not_inspected(self, build_workflows: Callable[..., Path]) -> None:
        root = build_workflows(
            publish="""
            name: Publish
            on:
              push:
            permissions:
              contents: read
            jobs:
              release:
                permissions:
                  contents: write
                uses: ./.github/workflows/reusable-release.yml
            """
        )
        assert _all_rules(root) == []

    def test_an_exception_silences_exactly_its_own_job(
        self, build_workflows: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(checker.KNOWN_PUBLISH_CACHE_EXCEPTIONS, ("publish.yml", "build"), "measured")
        assert _all_rules(build_workflows(publish=_publish_workflow(_SETUP_UV_PLAIN))) == []
        assert _all_rules(build_workflows(other=_publish_workflow(_SETUP_UV_PLAIN))) == [PUBLISH_CACHE_RULE]

    def test_list_counts_the_publishing_jobs(
        self, build_workflows: Callable[..., Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = build_workflows(publish=_publish_workflow("- run: echo build\n"))
        assert checker.main(["--scan-root", str(root), "--list"]) == checker.EXIT_OK
        out = capsys.readouterr().out
        assert "publish.yml: job `build` holds packages — restores no Actions cache" in out
        assert "1 job(s) hold a publishing or integrity write scope" in out


class TestTheSurveyIsNotVacuous:
    """A green run has to be distinguishable from a run that looked at nothing."""

    def test_the_real_tree_has_sites(self) -> None:
        scan_root = checker.REPO_ROOT / checker.DEFAULT_SCAN_ROOT
        if not scan_root.is_dir():  # pragma: no cover - outside a full checkout
            pytest.skip("no .github/workflows in this checkout")
        sites = checker.survey(scan_root)
        assert len(sites) > 10
        assert any(c.explicit_ref for site in sites for c in site.checkouts)
