---
artifact-type: issue-orchestration-analysis
repo: "nolte/kamerplanter"
issue: "3282"
classification: "security"
secondary-classes: ["infra"]
route: "direct"
status: approved
created: "2026-12-13"
---

# Issue Orchestration — Pre-analysis

## Issue metadata

- **Repository**: nolte/kamerplanter
- **Issue**: #3282 — ci(nuclei): dispatched scans upload SARIF against the dispatch ref and hold DOCKERHUB_TOKEN while running PR code
- **URL**: https://github.com/nolte/kamerplanter/issues/3282
- **Labels**: cicd
- **Linked items**: found while delivering #3269 (PR #3280, merged); no linked PR (`closedByPullRequestsReferences` empty, `gh pr list --search 3282` empty)
- **Prior art checked**: #1614 (moved the write scopes out of the scan job), #3280 (stopped *empty* SARIFs on dispatch); no open PR addresses #3282
- **Working copy**: `/home/nolte/repos/.worktrees/kamerplanter/issue-3282`; detect=0; created via `task worktree:add`; ignore check `git check-ignore -q` on this path: ignored=1
- **Author trust**: issue author `nolte` (repository owner) — trusted; no comments
- **Requirements gate**: no artefact under `project/requirements/`; the issue states two testable acceptance criteria and both causes are verified below. `requirements-elicit` is skipped on an explicit operator override, requested at the single gate.

All line numbers below are read at `origin/develop` = `b07803cbdd8795bb2ca26e2613a1195fa9267e73`.

## Classification

- **Primary class**: security
- **Secondary class(es)**: infra
- **Rationale**: a registry credential shares a runner with unmerged pull-request code, and a dispatched scan can rewrite the Code Scanning state of `develop`; the repair is a workflow change, but what it protects is a secret and an alert record.
- **Asserted cause verified**:
  - Finding 1 — **confirmed** (established): `.github/workflows/security-nuclei-postmerge.yml:1031-1056`, the three `upload-sarif` steps are gated only on `always() && hashFiles(...) != ''`; no `ref`/`sha` input is passed, so the action uploads under the run's own ref, which for `gh workflow run … --ref develop -f pull_request=<n>` (the documented invocation, line 73) is `refs/heads/develop`. The issue-opening step directly after them *is* gated on `github.event_name == 'push'` (line 1065). NFR-014 line 664 already states the upload goes "gegen die Ref, von der er gestartet wurde".
  - Finding 2 — **confirmed** (established): `security-nuclei-postmerge.yml:310-315` logs in to Docker Hub as the job's first step; line 323 then checks out `refs/pull/<n>/merge`; line 411 runs `./.github/actions/ephemeral-stack` **from that tree**, and lines 403, 497, 526, 572, 677, 685, 788, 886 execute scripts from it. `docker/login-action` leaves the credential in the runner's Docker config for the rest of the job. The step's condition `github.event.pull_request.head.repo.fork != true` is always true here: the workflow has no `pull_request` trigger (lines 206-241), so the context is empty.
  - **Wider than the issue says** (established): `.github/workflows/security-zap-postmerge.yml:210-215` + `:223` + `:246` has the identical shape for finding 2. It has no `upload-sarif` step and its `report-findings` job is gated on `push` (line 418), so finding 1 does not apply there.
  - **Not reproduced by a run** (unestablished): neither finding was exercised with a real dispatch. A run would need a pull request with a nuclei match; the code reading above is the evidence.

## Scope

- **In scope**:
  - no Code Scanning upload from a run that is not a `push` (nuclei post-merge);
  - no Docker Hub credential in a job that has checked out pull-request code (nuclei **and** ZAP post-merge);
  - a guard test that refuses both shapes in every workflow;
  - NFR-014 / NFR-015 text that describes the dispatch path.
- **Out of scope**:
  - publishing dispatch results to Code Scanning under the pull request's own ref (a feature; today's artefact upload stays the channel);
  - the other 20+ `DOCKERHUB_TOKEN` uses in workflows that never check out a foreign ref;
  - #3273 (fixtures not read) and the rate/floor measurements.

## Route

- **Decision**: direct
- **Rationale**: one outcome (the dispatch path is safe), one PR strand, no roadmap item.

## Design decision (finding 2)

**Recommended — A: no login when a pull request is named.** The login step's condition becomes `github.event.inputs.pull_request == ''` in both workflows. A push run and a dispatch without the input keep the authenticated pulls; a dispatched pull-request scan pulls anonymously. This meets the first half of the acceptance criterion with one line per workflow and no new API call.

- Risk of A: anonymous Docker Hub pulls can be rate-limited. **Unestablished** whether that bites on GitHub-hosted runners; the first dispatched pull-request scan after the merge shows it. Not run here (a scan costs about 40 runner minutes).

**Alternative — B: restrict the dispatch to trusted refs.** A pre-step asks the API whether the pull request's head is in this repository and refuses otherwise; the login stays. More code, an extra token use before checkout, and an in-repo branch from a bot (Renovate) would still run with the credential.

## Work packages

### P1 — Audit the dispatch path of both post-merge scan workflows

- **Problem statement**: confirm the two findings and look for further secrets, write scopes or uploads reachable after the pull-request checkout (including what the composite action and the called scripts can read).
- **Acceptance criteria**: a findings list with `file:line`; every `secrets.*`, every `permissions:` block and every upload in both workflows is named as either unreachable from the pull-request tree or a finding.
- **Touched files / artifacts**: none (read-only): `.github/workflows/security-nuclei-postmerge.yml`, `.github/workflows/security-zap-postmerge.yml`, `.github/actions/ephemeral-stack/action.yml`
- **Specialist**: `nolte-shared:cicd-pipeline-reviewer`
- **Depends on**: none

### P2 — Class guard

- **Problem statement**: nothing refuses the two shapes today; #1614 and #3280 each repaired one instance by hand.
- **Acceptance criteria**: a new test under `src/backend/tests/unit/guards/` that, over every `.github/workflows/*.y*ml`, fails when (a) a job that checks out a ref built from an event input or a pull-request head contains a step reading `secrets.*` whose `if:` does not exclude that input, or (b) a workflow containing such a job has an `upload-sarif` step whose `if:` does not require `github.event_name == 'push'`. It is **red against `origin/develop`** for exactly: nuclei login, ZAP login, three nuclei uploads — and green after P3. It states in its docstring what it does not see.
- **Touched files / artifacts**: `src/backend/tests/unit/guards/test_dispatched_pr_scan_is_unprivileged.py` (new)
- **Specialist**: `nolte-engineering:unit-test-generator`
- **Depends on**: P1

### P3 — Repair both workflows and the specification text

- **Problem statement**: findings 1 and 2, plus the ZAP sibling.
- **Acceptance criteria**:
  - the three `upload-sarif` steps in `security-nuclei-postmerge.yml` carry `github.event_name == 'push'`;
  - the Docker Hub login in both post-merge workflows runs only when `github.event.inputs.pull_request == ''` (decision A), replacing the condition that could never be false;
  - the comments beside the changed steps and the header say what a dispatch does now; NFR-014 (line 664 area) and NFR-015 are corrected, and a grep for the old wording across `spec/`, `docs/` and `.github/` finds no surviving copy;
  - P2's guard is green; `test_nuclei_scans_are_bounded.py`, `test_workflow_gate_integrity_check.py`, `test_workflow_documented_invocation_check.py` and `test_workflow_path_filter_coverage_check.py` stay green; `actionlint` passes on both files if available.
- **Touched files / artifacts**: `.github/workflows/security-nuclei-postmerge.yml`, `.github/workflows/security-zap-postmerge.yml`, `spec/nfr/NFR-014_Nuclei-Security-Scanning.md`, `spec/nfr/NFR-015_OWASP-ZAP-Security-Scanning.md`, possibly `docs/security/nuclei-triage.md`
- **Specialist**: `nolte-engineering:fullstack-developer`
- **Depends on**: P1, P2

## Existing installations / upgrade / rollback

not applicable — the change touches CI workflows, a guard test and specification text only; no shipped artefact (images, chart) changes.

## Dependency ordering

P1 → P2 → P3, then the security-briefed diff review.

## Risks

- **Anonymous pull rate limit on dispatched pull-request scans** (decision A): unestablished; named in the PR's risk notes with the observation that settles it.
- **The post-merge lane itself triggers on this change** (`paths:` contains the workflow file): the merge starts one push scan of about 40 minutes; it is advisory, not a required check.
- **A guard that matches one spelling only**: P2 must define "checks out foreign code" negatively enough to see both today's expression and a `github.event.pull_request.head.*` spelling, and say what it misses.
- **Security-sensitive path**: `.github/workflows/**`. Surface scoping by P1; before the PR, a read-only security-briefed review of `git -C <worktree> diff origin/develop...HEAD` by an agent that did not write the change.

## Open questions

- none. Operator chose decision A and approved the plan, the `security` classification and the `requirements-elicit` override on 2026-12-13.

## Findings

| Finding | Source | Outcome | Reproduction | Issue |
|---|---|---|---|---|
| ZAP post-merge has the same login-before-pull-request-checkout shape | acquire (class sweep, `git grep refs/pull/`) | in plan (P3) | `security-zap-postmerge.yml:210-223` | #3282 |
| H1 wider: PR-tree scripts write the SARIF files, so a dispatch can close or fabricate develop alerts without a real match | P1 (`cicd-pipeline-reviewer`) | in plan (P3, same repair) | `security-nuclei-postmerge.yml:497,685,788,886` run from the PR tree; uploads `:1031-1055` | none |
| `report-findings` should be job-gated on `push` (as ZAP `:418`), not three step gates | P1 | fixed directly (P3) | `security-nuclei-postmerge.yml:1003` `if: always()`; ZAP `:418` | none |
| existing required guard `scripts/check_untrusted_checkout_permissions.py` has no secret rule; P2 extends it instead of a new test file | P1 | fixed directly (P2, touched file changed) | `scripts/check_untrusted_checkout_permissions.py:15-30`, rules 1-2 only | none |
| comments claim "only on a push" for gates that run inside the PR-controlled scan job | P1 | fixed directly (P3) | `security-nuclei-postmerge.yml:637-640, 862-865` | none |
| `pull_request` dispatch input unvalidated (newline into `GITHUB_OUTPUT`) | P1 | fixed directly (P3, `^[0-9]+$` check) | `security-nuclei-postmerge.yml:323,343`; `security-zap-postmerge.yml:223,242` | none |
| skipped login step still references the secret, so the runner receives it; criterion 2 literally needs the PR scan in a job without the reference | P1 (derived, not measured) | operator decision 2026-12-13: accept and document the residual path; the guard requires the login to be skipped when the input is set | `security-nuclei-postmerge.yml:315`, `security-zap-postmerge.yml:215` | none |
| constant-true fork gate in nightly/lane workflows without a `pull_request` trigger | P1 | dismissed (suggestion; no PR code runs there) | `security-nuclei-nightly.yml:49` etc. | none |
| `pull_request` trigger + Docker token in `docker-lint-build.yml`, `e2e-smoke.yml` | P1 | dismissed (platform withholds secrets from forks; fork gate effective) | `docker-lint-build.yml:206`, `e2e-smoke.yml:183` | none |
| P2 test asserts on raw fixture text without the `prose-permeable` marker; `gate-text-assertions` hook red | P3 (specialist result) | fixed directly (main, two marker lines) | `test_untrusted_checkout_permissions_check.py:501,780`; `pre-commit run gate-text-assertions --all-files` Passed after | none |
| `docs/security/nuclei-triage.md` claims PR-diff Code Scanning annotations from a PR gate | P3 corpus grep | fixed directly (main) | `docs/security/nuclei-triage.md:9,13` | none |
| `zap-scan` lane-inputs manifest stale after the edit | P3 | dismissed (by design: weekly bot PR re-records, #1794) | `lane-inputs.yml:64-76` | none |
| NFR-015 DoD "SARIF wird in Code Scanning hochgeladen" not met by the ZAP post-merge lane | P3 | dismissed for this run (pre-existing, needs operator decision; named in NFR-015 §4.1) | NFR-015 ~775 | none |
| W-1 guard false-green on bracket/bare-context refs beside an input | diff review @ 5808f07a2 | fixed directly (P2 specialist; fail-closed ref reader) | `check_untrusted_checkout_permissions.py:357-367`; test `test_a_bracket_fallback_beside_the_input_is_not_hidden` | none |
| W-2 rule 4 push gate accepted for literal / run-fetch refs | diff review @ 5808f07a2 | fixed directly (P2 specialist) | `:762`; tests `test_the_push_gate_does_not_separate_*` | none |
| W-3 partial `${{ }}` wrapper in `if:` accepted as gate | diff review @ 5808f07a2 | fixed directly (P2 specialist) | `_conjuncts` `:410-484`; `test_a_partial_expression_wrapper_is_opaque` | none |
| W-4 no-growth ratchets stated, not held | diff review @ 5808f07a2 | fixed directly (P2 specialist) | `test_the_ratchets_are_empty` | none |
| D-1 triage page "only push runs upload SARIF" ignores the nightly | diff review @ 5808f07a2 | fixed directly | `docs/security/nuclei-triage.md:13`; `security-nuclei-nightly.yml:315` | none |
| D-2 NFR-014 overstates what rule 4 holds | diff review @ 5808f07a2 | fixed directly | `NFR-014:336-337` | none |
| W-5 dispatch on ref develop runs PR code in develop's Actions-cache scope; develop restores gha caches | diff review @ 5808f07a2 (suspected) | filed after green gate | `docker-publish.yml:247-248` `cache-from/to: type=gha`; `setup-uv enable-cache` in 3 workflows | pending |
| N-1 constant fallback in ref makes rules 3/4 false-green | diff review @ bcdce84ab | fixed directly (P2 specialist; allow-list of three ref shapes) | `test_a_constant_fallback_is_not_separated_by_the_input_gate` | none |
| N-2 `with.repository:` not evaluated | diff review @ bcdce84ab | fixed directly (docstring Known limits) | docstring | none |

## Dispatch log

- 2026-12-13 P1 dispatched to nolte-shared:cicd-pipeline-reviewer — H1 and H2 confirmed in both workflows; only N:323 and Z:223 check out an input-derived ref (13-file sweep); 2 critical, 3 warning, 4 suggestion; one finding needs an operator decision.
- 2026-12-13 P2 dispatched to fullstack-developer (project agent; plan named unit-test-generator for a new test file, P1 moved the guard into the existing script, so a code-writing specialist) — rules 3 `untrusted-checkout-secret` and 4 `untrusted-checkout-sarif-upload` added to `scripts/check_untrusted_checkout_permissions.py`; red on exactly 5 sites at the unchanged workflows (N:315, N:1033/1040/1052, Z:215), green on a simulated repair; 81 tests pass; mutation probe 30/14/27 failures. Deviation accepted: rule 4 also accepts the input-empty gate when every explicit ref is input-built.
- 2026-12-13 P3 dispatched to fullstack-developer — input validation as first step, login gated on empty input, `report-findings` job-gated on push, comments + NFR-014 v1.10 / NFR-015 v1.4; guard rc=0 over 29 jobs; 982 tests passed; actionlint-docker passed.
- 2026-12-13 review follow-up W-1..W-4, D-1, D-2 to fullstack-developer (P2 agent resumed) — fixed; guard rc=0 over 29 jobs; 112 tests; mutation probe M1-M4 kill 2/2/7/3.
- 2026-12-13 review follow-up N-1/N-2 to fullstack-developer — allow-list `_REF_SHAPES`; guard rc=0; 139 tests; mutation probe 5/2/26/1.
