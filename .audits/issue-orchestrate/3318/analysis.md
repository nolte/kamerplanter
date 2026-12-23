---
artifact-type: issue-orchestration-analysis
repo: "nolte/kamerplanter"
issue: "3318"
classification: "spec-change"
secondary-classes: []
route: "direct"
status: approved
created: "2026-12-23"
---

# Issue Orchestration — Pre-analysis

## Issue metadata

- **Repository**: nolte/kamerplanter
- **Issue**: #3318 — spec(REQ-042): align the module catalog with moduleCatalog.ts and guard it
- **URL**: https://github.com/nolte/kamerplanter/issues/3318
- **Labels**: spec, frontend
- **Linked items**: #3276, #3314, #3315, #3316; PR #3319 (merged, changed `inventory` to expert)
- **Prior art checked**: `gh pr list --search 3318 --state all` — no PR for this issue (only #3319, merged predecessor)
- **Working copy**: `/home/nolte/repos/.worktrees/kamerplanter/3318-req042-module-catalog`; created by the coordinator via `task worktree:add`; `git check-ignore` on this path: not ignored
- **Run mode**: lane (`lane: true`), authorised by the approved partition `.audits/issue-backlog-partition/2026-12-22.md`; ends at `committed-locally`
- **Requirements gate**: operator override — the issue comment by `nolte` (repository owner, trusted) of 2026-12-15 fixes every difference as decisions D1–D6; no elicitation needed

## Classification

- **Primary class**: spec-change
- **Secondary class(es)**: none
- **Rationale**: the spec table is brought in line with the code; the only code added is a guard test
- **Asserted cause verified**: confirmed — `src/frontend/src/config/moduleCatalog.ts` (`ModuleKey` union and `moduleCatalog` record @ 465b9b8dd) has no key `care`, `sensors`, `smart_home`, `social`; REQ-042 v1.5 §1.3 (lines 90–118) has no row for `aquaponics`, `overwintering`, `phases`, `inventory`, `ai_assistant`, `glossary`. Code levels match D4/D5 (`automation` beginner + `requiresSmartHome`, `inventory` expert, `overwintering` intermediate, `phases`/`aquaponics` expert, `ai_assistant`/`glossary` beginner) — no decision is contradicted by the code.

## Scope

- **In scope**: REQ-042 §1.3 table (D1–D6), the smart-home gate description, the stale §4.1 snippet and §4.3 "first match" wording in the same file, version 1.6 + changelog; a guard test comparing §1.3 with `moduleCatalog.ts` in both directions.
- **Out of scope**: any behaviour change in `moduleCatalog.ts`; `docs/{de,en}/user-guide/module-visibility.md` (measured: already list the 24 non-core code modules with the code levels and the smart-home note).

## Route

- **Decision**: direct
- **Rationale**: one outcome, one PR strand, no roadmap item.

## Work packages

### P1 — REQ-042 §1.3 follows `moduleCatalog.ts`

- **Problem statement**: the reference table names modules and paths the code does not have and omits six it has.
- **Acceptance criteria**: every non-planned row equals the catalog entry in key, default level, core flag, path set and smart-home gate; `social` is marked "geplant (REQ-055), noch nicht im Code"; version 1.6 with a changelog row.
- **Touched files / artifacts**: `spec/req/REQ-042_Modulare-Feature-Sichtbarkeit.md`
- **Specialist**: no matching specialised agent — generalist remediation (German REQ document under `spec/req/`; the `spec` skill governs the multilingual `spec/<topic>/` corpus, `mkdocs-documentation` the `docs/` site)
- **Depends on**: none

### P2 — guard: §1.3 ↔ `moduleCatalog.ts`

- **Problem statement**: nothing fails when the table and the catalog drift.
- **Acceptance criteria**: `src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts` parses the real spec file, is red against REQ-042 v1.5 and green against v1.6, reports drift in both directions, skips planned rows and fails when a planned key exists in code.
- **Touched files / artifacts**: `src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts`
- **Specialist**: `fullstack-developer` (project agent; operator rule "source code via the fullstack-developer")
- **Depends on**: P1 (table format)

## Existing installations / upgrade / rollback

P1, P2: not applicable — touches no persisted state, consumer configuration key, invocation name or artifact path (a spec document and a test file; nothing in the built frontend changes).

## Dependency ordering

P1 → P2

## Risks

- The guard could pass vacuously on an empty parse — mitigated by a minimum-row assertion and a red run against v1.5.
- Local Node is 26.13.0, the pin is 26.15.1 (not installed) — fast tiers run locally on 26.13.0, CI runs the pin.

## Open questions

- none blocking. Reported to the coordinator: D5 names the `ai` label "KI-Erkennung"; the UI label (`modules.ai.label`) is "KI-Bilderkennung".

## Findings

| Finding | Source | Outcome | Reproduction | Issue |
|---|---|---|---|---|

## Dispatch log
