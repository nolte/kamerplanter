# Pre-analysis — issue #3273

| Field | Value |
|---|---|
| Issue | #3273 — Nuclei OpenAPI scan ignores its fixtures and runs unauthenticated (fixture file is not in the form nuclei reads) |
| Author | nolte (repository owner — trusted) |
| Labels | bug, cicd, security-scan |
| Comments | 0 |
| Linked PRs | none open; context PRs #3272, #3280, #3283, #3285-#3287, #3288, #3291 (merged) |
| Run mode | lane (backlog partition 2026-12-13), analysis phase only |
| Worktree | /home/nolte/repos/.worktrees/kamerplanter/3273-nuclei-openapi-fixtures, branch `fix/3273-nuclei-openapi-fixtures`, off origin/develop 7af4aef45 (`task worktree:add`, created by the partition) |
| Date | 2026-12-13 |

## Classification

- **Primary:** `bug` — the post-merge OpenAPI scan does not do what NFR-014 §4.3 and the seed script state: the fixture file is written in a form nuclei v3.11.1 ignores, and no request is authenticated. The lane is green, so this is not a red-run triage for `workflow-health-triage`.
- **Secondary:** `security` (DAST coverage of the tenant-scoped surface), `infra` (CI workflow).
- **Route:** implement directly — one outcome (the OpenAPI scan reaches the handlers it is meant to reach, and proves it), one PR strand, no roadmap item.

## Requirements gate

No `project/requirements/` artefact. The issue states three testable expectations; one of them is an either/or decision (authenticate, or declare unauthenticated by design). Recorded as an **operator override** pending the single gate, with Q1 as the only open requirement.

## Scope

**In:** fixture-file form (seed script + test pinned to the nuclei pin); authentication of both OpenAPI passes (conditional on Q1); a positive control in the lane; re-measurement of rate/budget/floors under authentication and the NFR-014 §4.3 update; the low finding deferred from PR #3291 (cache-list wording, four places).
**Out:** the HTTP-surface scan; the nightly lane (does not use `-input-mode openapi`); ZAP authentication; the stale `-input`/`-tags` example block at the top of NFR-014 §4.3 (noted, not changed); upstream nuclei behaviour (security-scheme parameters without schema).

## Established claims

| # | Claim | Provenance |
|---|---|---|
| E1 | The seed script writes a flat `key: "value"` map | `scripts/security/seed-nuclei-openapi-fixtures.py:196-201` |
| E2 | nuclei v3.11.1 reads only `var: [ "k=v", … ]` from `required_openapi_params.yaml` in the CWD; unknown top-level keys are ignored silently | nuclei tag v3.11.1 (a8c88fe) `pkg/input/formats/formats.go:62,72-99`; `pkg/input/provider/interface.go:92-105` (split on `=`), `:161` (merged into `Variables`) |
| E3 | Flat map → placeholder `string` in path; `var:` list → fixture values | local run, nuclei v3.11.1, minimal OpenAPI doc + stub + one query-fuzz template: flat → `/api/v1/t/string/sites/string?q=PAYLOAD1`; var → `/api/v1/t/nuclei-fixture/sites/S1?q=PAYLOAD1` |
| E4 | nuclei's built-in security-scheme route does not emit an Authorization header in v3.11.1 | `generator.go:179-186` adds the param from `BearerAuth`; `generator.go:428-456` builds it with `openapi3.NewHeaderParameter` (kin-openapi v0.144.0, no `Schema`); `generator.go:190-193` skips params with `Schema == nil`. Local run: `-var "Authorization=Bearer VIAVAR"` → `auth: null` on every request |
| E5 | `-H "Authorization: Bearer …"` reaches every DAST fuzz request; `-H` also accepts a file | local run: `auth: "Bearer TESTTOKEN"` on both payloads; `request.go:692` (`setCustomHeaders` in `executeRequest`, used by `request_fuzz.go:199`); `cmd/nuclei/main.go:359` (`FileStringSliceOptions`) |
| E6 | The scan stack runs `KAMERPLANTER_MODE: full` → requests without a token get 401 | `docker-compose.security.override.yml` (backend env); NFR-014 §4.3 note on run 49033205002 |
| E7 | Protected operations carry a per-operation `security` requirement on `BearerAuth` (HTTPBearer) | `src/backend/app/common/auth.py:25-35` |
| E8 | Access tokens live 15 minutes, no cap on the setting; the fast pass budget is 1200 s, measured 15:17 | `src/backend/app/config/settings.py:436`; workflow `:381`, `:845`; NFR-014 §4.3 (run 49033205002) |
| E9 | The backend exposes `http_requests_total{method,handler,status}` with `handler` = route pattern, on 127.0.0.1:9090 in the scan stack | `src/backend/app/observability/metrics.py:5-17`; workflow `:822-826` (sampler) |
| E10 | The only consumer of `required_openapi_params.yaml` is `security-nuclei-postmerge.yml` (two OpenAPI passes, both `cd "$GITHUB_WORKSPACE"`) | `grep -rn required_openapi_params spec docs scripts .github tests` → workflow `:661,664-665,744,796,902` + the script; lane-input records reference the script |
| E11 | Creating a service-account key needs step-up auth | `src/backend/app/api/v1/service_accounts/tenant_router.py:50` (`responses=STEP_UP_RESPONSES`) |
| E12 | The cache-list precondition wording sits in four places | `security-nuclei-postmerge.yml:83`, `security-zap-postmerge.yml:69`, `NFR-014 §4.1` (line 348), `NFR-015 §4.1` (line 405); not in `docs/` |

## Unestablished claims

| # | Claim | What would settle it |
|---|---|---|
| U1 | The authenticated fast pass still fits rate 120 / 1200 s / 60000 answered | dispatch run(s) on the PR branch with the sampler; not made (lane phase forbids dispatch) |
| U2 | The request count stays near today's (~109k), since nuclei already substituted `string` for unresolved params | issue's stub figures 8574 vs 8077 suggest ±6%; settle on the dispatch run |
| U3 | No fuzzed operation revokes the scan's own token mid-pass (`logout-all`, account/tenant deletion, erasure) | post-pass token-validity probe in the first dispatch run |
| U4 | The backend access log carries request paths (only relevant if Q1 = unauthenticated) | inspect `backend.log.gz` from a run artefact |
| U5 | `.github/lane-inputs/*` must be re-recorded when the seed step's commands change | run `test_lane_inputs_recorder.py` after WP-1/WP-2 |

## Work packages

| ID | Problem | Acceptance criterion | Files | Specialist | Depends on |
|---|---|---|---|---|---|
| WP-1 | Fixture file is a flat map nuclei ignores | A pure renderer emits `var:` as a list of `k=v` strings (values quoted safely); unit test parses the YAML and asserts the list, every non-null fixture and no other top-level key; a tripwire test fails when `nuclei_version` in `.github/renovate-pins.yaml` is not `v3.11.1`, naming the source lines of E2 to re-verify; docstring ("seeded demo user") and the "YAML map" comment corrected | `scripts/security/seed-nuclei-openapi-fixtures.py`, new `src/backend/tests/unit/test_seed_nuclei_openapi_fixtures.py`, lane-inputs if U5 | `fullstack-developer` (project agent) | — |
| WP-2 | Scan runs unauthenticated (if Q1 = authenticate) | Seed script writes `Authorization: Bearer <token>` to a file under `$RUNNER_TEMP` (masked, not in the artefact list); both OpenAPI passes pass `-H <file>`; scan stack sets `ACCESS_TOKEN_EXPIRE_MINUTES` (Q2) or each pass re-mints; no token in argv, log or artefact | script, `.github/workflows/security-nuclei-postmerge.yml`, `docker-compose.security.override.yml` | `nolte-shared:cicd-pipeline-design` (workflow), `fullstack-developer` (script) | WP-1 |
| WP-3 | No control proves the scan reaches fixture paths | New assertion script diffs `http_requests_total` before/after each OpenAPI pass: 2xx on `/api/v1/t/{tenant_slug}/…` handlers ≥ floor, and the token still answers 200 afterwards; fails the step in words. Unit tests: all-401 snapshot → fail; zero tenant 2xx → fail; positive → pass. Guard test: every `-input-mode openapi` scan carries `-H` from the seed output and is followed by the assertion | new `scripts/security/assert-nuclei-openapi-reach.py`, workflow, new unit test + `src/backend/tests/unit/guards/test_nuclei_openapi_scan_reaches_fixtures.py` | `fullstack-developer` (project); review `nolte-shared:cicd-pipeline-reviewer` | WP-2 |
| WP-4 | Rate/budget/floors unmeasured under authentication | ≥1 (preferably 2) dispatch runs on the PR head branch; rate, budget, `--min-answered`, reach floor and job `timeout-minutes` set from the measurement; `test_nuclei_scans_are_bounded.py` green; NFR-014 §4.3 records the measurement and authentication, drops the "#3273" caveat; §2.3 delimitation sharpened if needed; changelog 1.12 | workflow, `spec/nfr/NFR-014_Nuclei-Security-Scanning.md` | main session (dispatch) + `nolte-shared:spec` | WP-3 |
| WP-5 | Deferred low from PR #3291: "`gh cache list --ref <ref>` is empty before the dispatch" is too strict | Wording reads "empty apart from entries of the push runs of develop code" (DE equivalent), with the reason (the branch-creation push run of `backend-guards.yml` may save a setup-uv entry when develop's was evicted); corpus grep finds no old wording; changelog rows in NFR-014 and NFR-015 | `security-nuclei-postmerge.yml:83`, `security-zap-postmerge.yml:69`, NFR-014 §4.1, NFR-015 §4.1 | main session inline + `nolte-shared:spec` (changelogs) | — |

Order: WP-1 → WP-2 → WP-3 → WP-4; WP-5 independent.

## Class guard

Class: *input handed to a scanner is silently ignored, and the scan stays green.*
- Runtime: the reach assertion (WP-3), measured on the backend side, independent of why nuclei drops an input.
- Static: format test + nuclei-pin tripwire (WP-1); guard that every OpenAPI scan carries `-H` and the assertion (WP-3).
- Sweep predicate run: implicit CWD inputs of nuclei (`grep -rn required_openapi_params`) → one consumer; `-var`/`-V` uses in workflows → none; the nightly has no `-input-mode openapi`.

## Proof plan

1. Unit/guard tests: `/home/nolte/repos/github/kamerplanter/src/backend/.venv/bin/python -m pytest` from `<worktree>/src/backend` (new tests + `test_nuclei_scans_are_bounded.py`, `test_run_nuclei_bounded.py`, `test_lane_inputs_recorder.py`, `test_workflow_gate_integrity_check.py`).
2. Pre-merge (mandatory): `gh workflow run security-nuclei-postmerge.yml --ref fix/3273-nuclei-openapi-fixtures -f pull_request=<n>` — same-repository head branch per #3289; runs the branch's workflow against `refs/pull/<n>/merge`; no SARIF upload (#3282); verdict = run colour + artefact (sampler, error logs, reach assertion output). Two runs for the budget basis.
3. Post-merge: the push run on `develop` confirms and refreshes the SARIF categories `nuclei-pr-openapi` / `-time`.

## Risks

- Authenticated handlers do database work; the backend served ~260-277 req/s on one core when answering 401 (NFR-014 §4.3, run 49022853524). A lower service rate re-creates the #3284 queue → budget overrun or floor miss (U1).
- Fuzzing state-changing operations with a valid token can revoke the token or delete fixtures (U3); the post-pass probe detects it, the filter is a follow-up decision (Q3).
- The token on a dispatch is minted in a stack that runs PR code; it is stack-local with a test JWT secret — low value, still masked and kept out of artefacts.
- The time-based pass: authenticated responses may be slower; its oracle needs normal responses well below 4-7 s — re-measure alongside U1.

## Open questions

| # | Question | Recommendation |
|---|---|---|
| Q1 | Authenticate the OpenAPI scan, or declare it unauthenticated by design in NFR-014? | Authenticate (WP-2); an unauthenticated DAST fuzz only exercises the 401 gate and makes the fixtures pointless |
| Q2 | How to outlive the 15-min token? | `ACCESS_TOKEN_EXPIRE_MINUTES: "60"` in `docker-compose.security.override.yml` (scan stack only); a service-account key needs step-up auth |
| Q3 | Filter self-destructive operations from `openapi.json`? | Not up front; let the post-pass token probe decide, filter (jq or `-fuzz-out-scope`) only on evidence |
| Q4 | Authorise the WP-4 dispatch runs | Yes, by the main session after the draft PR opens |
| Q5 | May the fast-pass rate drop and the job budget grow if the measurement demands it? | Yes, within `test_nuclei_scans_are_bounded.py`, measurement recorded in NFR-014 |

## Gate decision (operator, 2026-12-13)

Q1 authenticate; Q2 `ACCESS_TOKEN_EXPIRE_MINUTES: "60"` on the scan stack; Q3 no up-front filter, the post-pass token probe decides; Q4 dispatch runs by the main session after the draft PR opens; Q5 rate may drop and the job budget may grow within `test_nuclei_scans_are_bounded.py`. Requirements override; class `bug`.

## Findings

Review 1 — head cf8fcf306 (nolte-shared:cicd-pipeline-reviewer, security-briefed, read-only): mergeable after M-1; no critical/high.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| M-1 | medium | With a valid token the fuzzer can found tenant `string` (POST /api/v1/tenants), so nuclei's placeholder paths `/t/string/…` answer 2xx and the reach floor passes for a pass that ignored the fixture file | Fixed in 545312e3e: the seed reserves slug `string` for a second user before the scan and stops if it does not hold it |
| L-1 | low | nuclei JSONL/SARIF carry the Bearer token of matches into the 90-day artefact | Fixed in 545312e3e: redaction step (`assert-nuclei-openapi-reach.py redact`) over every OpenAPI output before upload; job limit 58 → 59 |
| L-2 | low | `fetch()` raised on URLError/timeout → traceback | Fixed in 545312e3e |
| L-3 | low | Floor 1 on the time-based pass may be falsely red | Open — decided by the dispatch measurement |
| L-4 | low | Structural guard matched substrings only | Fixed in 545312e3e |
| L-5 | low | Alias fixtures `key`/`tenant_key` misfire on many routes | Documented as known gap in NFR-014 §4.3; measured in the dispatch runs |
| N-1..N-4 | nit | comment math, time-pass baseline, O_NOFOLLOW, jq order | N-1/N-3/N-4 fixed; N-2 documented |

Review 2 — delta cf8fcf306..545312e3e (nolte-shared:cicd-pipeline-reviewer, security-briefed, read-only): 0 blocking, 0 medium; M-1, L-1, L-2, L-4 closed.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| L-A | low | The archive uploaded on `always()` even when the redaction failed, timed out or was cancelled | Fixed in 807c7a5e5 (main session): `id: redact`, archive on `always() && steps.redact.outcome == 'success'` |
| L-B | low | The guard did not pin `always()` on the redaction nor the upload's dependency on it | Fixed in 807c7a5e5: `test_nothing_is_uploaded_unless_the_redaction_succeeded`; red on each mutation (gate removed; `always()` removed), 10 passed restored |
| I-1 | info | `backend.log.gz`, `openapi.json`, sampler/prom/coverage files not redacted | Accepted: none carries the token by code reading; checked on the dispatch artefact (`grep -c "Bearer ey"`) |
| I-2 | info | Time-reserve comment says under 50 s, worst case 54 s | Accepted (step limit holds ~33 s slack) |
| I-3 | info | `IncompleteRead`/`HTTPException` → traceback; 429/5xx probe not retried | Accepted: only false-red, never false-green |
| I-4 | info | `… \|\| true \|\| reach_rc=$?` would pass; rc init not pinned | Accepted (correct today) |
| I-5 | info | On a PR dispatch the PR's code brings its own redaction | Accepted: token signed with the checked-in test secret, dies with the stack |

Proof: pytest proof set 550 passed / 6 deselected (lane, 545312e3e); guard + bounded + gate-integrity 85 passed (main, after 807c7a5e5); `pre-commit run --from-ref origin/develop --to-ref HEAD` rc=0 incl. actionlint (lane); the commit hooks of 807c7a5e5 passed.

Class sweep: `git grep -n -e "-input-mode openapi" -- .github scripts` → 2 scans (postmerge fast + time-based), both repaired; nightly 0; nuclei `-var` 0. Guard: runtime reach check + `src/backend/tests/unit/guards/test_nuclei_openapi_scan_reaches_fixtures.py` + format/pin tripwire. Remainder: lane-inputs manifest (re-recorded by the lane-inputs bot), stale NFR-014 §4.3 example block (out of scope).

### Measurement and later reviews (main session)

Dispatch runs of `security-nuclei-postmerge.yml` on the branch (`pull_request=3295`):

| Run | Head | Result | Fast pass | Time-based pass |
|---|---|---|---|---|
| 49154676008 | b9cf20273 | green | rate 120: 942/1200 s, 108971 req, 5719 err; 2632 tenant 2xx, probe 200 | 323 s, 0 err; 271 tenant 2xx |
| 49158461390 | b9cf20273 | red | rate 120: budget overrun (107404 req, 12899 err); 2610 tenant 2xx | 329 s; 296 tenant 2xx |
| 49163006923 | 85387215d | red | rate 75: 1462/1800 s, 0 err; 9 tenant 2xx, probe 403 — fuzzer `PATCH /tenants/{slug}` 200 renamed the fixture tenant (slug re-derived, tenant_service.py:641) | 0 tenant 2xx, probe 403 |
| 49171961340 | 0e5974e4c | green | grower model: 1478/1800 s, 2 err; 2597 tenant 2xx, probe 200; DELETE /tenants 3×403 | 344 s, 0 err; 260 tenant 2xx, probe 200 |
| 49176339708 | 52e2f5f91 | green | grower model after review fixes: 1463/1800 s, 0 err; 2581 tenant 2xx, probe 200; no token in artefact | 322 s, 0 err; 264 tenant 2xx, probe 200 |

Operator decision 2026-12-13 after run 3: scan as `grower` in a tenant owned by a separate user (accepted loss: management/lead routes probed as refusals; residual `POST /tenants/{slug}/leave`, observed not secured).

| Reviewed head | Reviewer | Findings | Resolution |
|---|---|---|---|
| 85387215d | nolte-shared:cicd-pipeline-reviewer | 0 blocking; M NFR "43 min" stale; L workflow header 120, not-yet-measured block; L step-timeout rule gap (pre-existing) | text fixed in 0e5974e4c; rule gap left (step limits hold with 18–35 s margin) |
| 0e5974e4c | nolte-shared:cicd-pipeline-reviewer | 0 blocking; M1 probe_cause misdiagnosed leave as rename; M2 leave residual confirmed; L1 fail-open scopes; L3 trailing slash; L4 HTTPException; L5–L7 wording | all fixed in b5d95d89e (M1 falsified: 1–3 red); M2 recorded in NFR-014 |
| 52e2f5f91 (delta b5d95d89e, 52e2f5f91) | nolte-shared:cicd-pipeline-reviewer | 0 blocking, 0 medium; L L4 untested; L founded-naming unasserted; L NFR run count; L/I wording; I `/api/v1/species/` slash in seed | fixed in 79f9b9759 (L4 falsified: 2 red); species slash left (works via 307 on GET, unchanged since the lane's seed) |
