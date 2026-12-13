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


def _rules(root: Path) -> list[str]:
    return sorted(finding.rule for finding in checker.collect(root))


def _messages(root: Path) -> str:
    return "\n".join(finding.message for finding in checker.collect(root))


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
        findings = checker.collect(root)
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
        findings = checker.collect(root)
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


class TestTheSurveyIsNotVacuous:
    """A green run has to be distinguishable from a run that looked at nothing."""

    def test_the_real_tree_has_sites(self) -> None:
        scan_root = checker.REPO_ROOT / checker.DEFAULT_SCAN_ROOT
        if not scan_root.is_dir():  # pragma: no cover - outside a full checkout
            pytest.skip("no .github/workflows in this checkout")
        sites = checker.survey(scan_root)
        assert len(sites) > 10
        assert any(c.explicit_ref for site in sites for c in site.checkouts)
