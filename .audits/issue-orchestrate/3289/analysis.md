---
artifact-type: issue-orchestration-analysis
repo: "nolte/kamerplanter"
issue: "3289"
classification: "security"
secondary-classes: ["infra"]
route: "direct"
status: draft
created: "2026-12-13"
---

# Issue Orchestration — Pre-analysis

## Issue metadata

- **Repository**: nolte/kamerplanter
- **Issue**: #3289 — ci(security): check whether a dispatched post-merge scan can poison the develop Actions cache
- **URL**: https://github.com/nolte/kamerplanter/issues/3289
- **Labels**: cicd
- **Author**: `nolte` (repo owner, trusted). 0 comments.
- **Linked items**: #3282 (closed by #3288, merged 865117f04), #3288
- **Prior art checked**: `gh pr list --search 3289 --state all` → none. #3288 removed Docker Hub login + SARIF upload from the dispatch-with-PR path; no cache handling (`grep -n "type=gha\|enable-cache\|actions/cache"` over both post-merge workflows and `.github/actions/*/action.yml` → no hits).
- **Working copy**: /home/nolte/repos/.worktrees/kamerplanter/3289-dispatch-cache-scope (branch `fix/3289-dispatch-cache-scope`, off origin/develop 865117f04, created by the partition run); `git check-ignore -q` on this path: not ignored.
- **Lane**: backlog partition 2026-12-13, `--lane`; analysis up to the single gate only.

## Classification

- **Primary class**: security
- **Secondary class(es)**: infra
- **Rationale**: integrity of develop-scoped build caches that feed published images, reachable by untrusted PR code (supply chain), not a red-run triage.
- **Asserted cause verified**: issue left it unestablished; confirmed here from documented platform behaviour + workflow code, not measured (no dispatch run, by design).

## Established answer

Yes — PR code in a `workflow_dispatch -f pull_request=<n>` run started on `develop` can write entries into `develop`'s cache scope. Strength: high for "can write" (docs + code; primary path needs no platform trick); medium for "a given consumer restores a poisoned entry".

1. Run attributed to dispatch ref: `GITHUB_REF` = "Branch or tag that received dispatch" — https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows. Documented invocation uses `--ref develop`: NFR-014:297, NFR-015:358, `.github/settings.yml:386`.
2. "Only these workflow triggers can create or overwrite caches in the default branch's scope" includes `workflow_dispatch`; "Workflow runs can restore caches created in either the current branch or the default branch" — https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching. Default branch = develop (`gh api repos/nolte/kamerplanter --jq .default_branch`).
3. After checkout of `refs/pull/<n>/merge` (nuclei:393-399, zap:288-294) the job runs `uses: ./.github/actions/ephemeral-stack` from the PR tree (nuclei:488, zap:318); a PR can add `actions/cache/save` or any JS action there, which receives the runtime token + cache URL. `permissions:` has no cache scope (derived, not measured).
4. Secondary: `run:` steps can dump `ACTIONS_RUNTIME_TOKEN` from runner memory on hosted Linux (passwordless sudo); since 2025-01 writes only during the job — https://adnanthekhan.com/2024/05/06/the-monsters-in-your-build-cache-github-actions-cache-poisoning/
5. Limits: entries immutable ("You cannot change the contents of an existing cache"), 10 GB LRU, 7-day idle eviction → key pre-emption or forced eviction. setup-uv key derives from `uv.lock` hash → predictable for a PR that changes the lockfile. BuildKit `type=gha` key scheme: unestablished (settle by reading the BuildKit gha backend source).

Consumers of develop scope (`grep -n "type=gha\|enable-cache" .github/workflows/*.yml`):

| Consumer | Restoring refs | Impact |
|---|---|---|
| `docker-publish.yml` 247-248, 332-333, 417-418, 502-503, 587-588, 672-673, 758-759, 843-844 | push develop, tags `v*`, dispatch | published images |
| `release-publish.yml:99` (setup-uv enable-cache) | dispatch on develop | release path (not named in issue) |
| `backend.yml:350,549`, `api-docs.yml:54`, `side-services.yml:111,162,213` | push develop + all PRs | CI verdicts |
| `backend-guards.yml:250,684`, `lane-inputs.yml:190,388` | push/schedule/dispatch | guard verdicts |
| `docker-lint-build.yml` (same gha scopes) | PRs | PR build verdicts |

Precondition: `actions: write` to dispatch — but the path exists to scan untrusted PR code. Consequence: AC branch "if it can" applies.

## Scope

- **In scope**: dispatch-with-PR path cannot write a scope restored by publish/release/develop/PR caches; guard rule; NFR-014/015 + documented invocation; corpus grep `pull_request=<`.
- **Out of scope**: accepted `DOCKERHUB_TOKEN` residual path (#3282); workflows without PR checkout; upstream BuildKit/setup-uv; cache purge (operator action).

## Route

- **Decision**: direct
- **Rationale**: one outcome, one PR strand, no roadmap item.

## Options

| Option | Change | Closes AC? | Trade-off |
|---|---|---|---|
| A (core) | job-level `if:` conjunct `(github.event.inputs.pull_request == '' \|\| (startsWith(github.ref, 'refs/heads/') && github.ref != format('refs/heads/{0}', github.event.repository.default_branch)))`; invocation `--ref <non-default branch>` | yes | dispatch uses that ref's workflow file; same-repo PR `--ref <head-branch>`; fork PR via a single-use `scan/pr-<n>` branch (dispatch once, then delete branch and its caches; changed after diff review F1) (never push fork code to a repo branch: `backend-guards.yml` `push:` all branches has secrets) |
| B (defence in depth) | no `type=gha` in docker-publish, no `enable-cache` in release-publish | partially (artefacts only) | cold builds, time not measured; matches "no caching in release builds"/SLSA L3 |
| E | drop `pull_request` input | yes | reverses #1607/#3282 decision |
| F | separate job without cache reach | not possible | runtime token per job, no permission key |

Recommendation: A + B (A alone meets the AC).

## Work packages

### P1 — Restrict dispatch-with-PR to a non-default branch ref
- **Problem statement**: dispatched PR scan runs on develop and can write develop cache via the PR tree's composite action.
- **Acceptance criteria**: Option A `if:` on every PR-ref-resolving job in both workflows; push path unchanged; validate step `::error` on PR number with default branch or tag; actionlint green; P2 reports 0 findings.
- **Touched files / artifacts**: `.github/workflows/security-nuclei-postmerge.yml`, `.github/workflows/security-zap-postmerge.yml`, `.github/settings.yml:386`, comments nuclei:74,1070, zap:60.
- **Specialist**: `nolte-shared:cicd-pipeline-design`
- **Depends on**: none

### P2 — Guard rule 5 `untrusted-checkout-default-branch-cache`
- **Problem statement**: property must hold mechanically.
- **Acceptance criteria**: rule 5 requires, for a job resolving an explicit PR ref from dispatch input P, a job-level top-level conjunct `P == '' || <ref is refs/heads/* and not default>` (allow-listed shapes); other ref sources always findings unless in a no-growth exception set; red test per rejected shape, green per accepted shape; falsification on pre-P1 workflows flags both scan jobs; docstring documents #3289 with sources; hook green.
- **Touched files / artifacts**: `scripts/check_untrusted_checkout_permissions.py`, `src/backend/tests/unit/test_untrusted_checkout_permissions_check.py`
- **Specialist**: project `.claude/agents/fullstack-developer` (alt. `nolte-engineering:fullstack-developer`)
- **Depends on**: P1

### P3 — (Option B only) no gha cache in publish/release
- **Problem statement**: published images and release run restore develop-scope caches.
- **Acceptance criteria**: no `type=gha` in docker-publish; no `enable-cache: true` in release-publish; comment cites #3289 + docs; optional guard decided at gate.
- **Touched files / artifacts**: `.github/workflows/docker-publish.yml`, `.github/workflows/release-publish.yml`
- **Specialist**: `nolte-shared:cicd-pipeline-design`
- **Depends on**: none

### P4 — Spec and documented invocation
- **Problem statement**: NFRs document `--ref develop`; cache path undocumented.
- **Acceptance criteria**: NFR-014 §4.1/§4.3 (v1.11) and NFR-015 §4.1 (v1.5) record finding + sources, new invocation (same-repo/fork), gate + rule 5, P3 if approved; `docs/security/nuclei-triage.md:9` updated; corpus grep `pull_request=<` clean; `test_workflow_documented_invocation_check.py` green.
- **Touched files / artifacts**: `spec/nfr/NFR-014_Nuclei-Security-Scanning.md`, `spec/nfr/NFR-015_OWASP-ZAP-Security-Scanning.md`, `docs/security/nuclei-triage.md`
- **Specialist**: `nolte-shared:spec`; docs: project `mkdocs-documentation`
- **Depends on**: P1, P2 (P3)

## Existing installations / upgrade / rollback

P1–P4: not applicable — touches no persisted state, consumer configuration key, invocation name or artifact path (CI, guard, spec only).

## Dependency ordering

P1 → P2 → P4 ; P3 independent (option B).

## Risks

- Develop scope may already be poisoned by past dispatch scans → one-off purge (operator).
- Fork procedure could tempt pushing fork code to a repo branch → NFR forbids it, single-use `scan/pr-<n>` procedure (F1).
- Guard parser handles conjuncts only → allow-list of exact disjunction shapes.
- Security-sensitive path: `nolte-engineering:code-security-reviewer` scoping + security-briefed independent diff review before committed-locally.

## Open questions

1. Option A / A+B / E (recommendation A+B).
2. `if:` only or also `::error` (recommendation both).
3. Exclude tags (recommendation yes).
4. One-off develop cache purge.
5. Requirements-gate override (issue AC as source) and confirmation of `security` class.

## Gate decision (operator, 2026-12-13)

Option A + B approved; visible `::error` and tag exclusion as recommended; requirements-elicit override (issue AC as source); class `security` confirmed; one-off develop cache purge after merge is an operator action run by the main session.

## Findings

| Finding | Source | Outcome | Reproduction | Issue |
|---|---|---|---|---|
| Documented invocation targets `--ref develop` | acquire | fixed directly (P1/P4) | `grep -rn "pull_request=<"` | #3289 |
| `release-publish.yml:99` restored develop uv cache; setup-uv default `enable-cache: auto` | acquire | fixed directly (P3, explicit `false`) | `grep -n enable-cache .github/workflows/*.yml` | #3289 |
| Cache write without memdump via PR composite action | analysis | fixed directly (P1 gate, P2 rule 5) | nuclei:488, zap:318 | #3289 |
| e2e-nightly `e2e` (`checks: write`) restores gha via compose overlay | P2 specialist | rule 6 limited to publishing scopes; integrity scopes left out (defence in depth) | `--list` | #3289 |
| Stale lane-inputs `job_spec_sha256` (nuclei-scan, zap-scan, docker-publish build jobs) | verify | dismissed for this PR — pre-existing on develop for nuclei-scan, weekly drift lane re-records | `job_spec_hash` vs manifest | — |
| diff review @ a51f550fa F1 long-lived `scan/dispatch` branch | diff review | fixed directly (f2651b86e: single-use `scan/pr-<n>`) | review | #3289 |
| diff review @ a51f550fa F2 deny-list vs allow-list gate | diff review | deferred (contradicts approved option A) — Risk notes | review | — |
| diff review @ a51f550fa F3 existing develop-scope entries / re-run of old docker-publish runs | diff review | operator action after merge (purge; no re-run of pre-#3289 runs) — Risk notes | review | — |
| diff review @ a51f550fa F4 integrity scopes excluded from rule 6 | diff review | rationale corrected (f2651b86e); follow-up issue (medium) | review | (filed at closeout) |
| diff review @ a51f550fa F5 old branch/tag workflow file has no gate | diff review | fixed directly (documented residual path) | review | #3289 |
| diff review @ a51f550fa F6 rule-6 blind spots (reusable workflow, buildx cache-binary, setup-node v5) | diff review | docs note fixed; buildx dismissed (no `version:` set, docker-publish.yml:188ff); reusable unestablished | review | — |
| diff review @ a51f550fa F7/F8 imprecise cache claim, stale SARIF sentence | diff review | fixed directly (f2651b86e) | review | #3289 |
| diff review @ a51f550fa F9 `<branch>` not bound to the PR | diff review | deferred — Risk notes | review | — |
| diff review @ f2651b86e (delta a51f550fa..f2651b86e) L1 push runs started by creating the fork branch, order rule missing | diff review | fixed directly (main, doc) | review; `git diff a51f550fa f2651b86e -- .github/workflows scripts` has only comment lines | #3289 |
| diff review @ f2651b86e L2 reuse of `scan/pr-<n>` | diff review | fixed directly (unique suffix, empty `gh cache list` before dispatch) | review | #3289 |
| diff review @ f2651b86e L3 nuclei-triage.md lacks fork procedure | diff review | fixed directly | review | #3289 |
| diff review @ f2651b86e I1 tag wording, I2 stale "no reusable workflows" docstring, I3 release claim covers reusable job | diff review | fixed directly; `gh cache delete --all --ref` syntax corrected (`gh cache delete --help`) | review | #3289 |

## Dispatch log

2026-12-13 P1 applied inline per `nolte-shared:cicd-pipeline-design` scope — d2914728a, actionlint + guards green
2026-12-13 P2 dispatched to fullstack-developer (project agent) — rules 5/6 + tests, falsified 2 + 9 findings on origin/develop; lane narrowed rule 6 to publishing scopes — 2ef44340c
2026-12-13 P3 applied inline per `nolte-shared:cicd-pipeline-design` scope — 898cae355
2026-12-13 P4 applied inline per `nolte-shared:spec` / docs scope — a51f550fa
2026-12-13 diff review @ a51f550fa by nolte-engineering:code-security-reviewer — 12 findings, fixes in f2651b86e
2026-12-13 delta review @ f2651b86e by nolte-engineering:code-security-reviewer — 0 blocking/medium, 3 low + 4 info, doc fixes by main
