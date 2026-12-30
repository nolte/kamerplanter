---
id: F-22
title: Dashboard-Modell v3 pro Nutzer und Mandant
status: in_progress
roadmap_item: R-21
sprint: 9
created: 2026-11-17
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "Unchanged: plant_grid is EXPERT (dashboard_widget_catalog.py:88, dashboardWidgetCatalog.ts:157-162); F-24 acceptance-6 changes the beginner default."
      rationale: "The paragraph of 2026-11-17 in '## Consistency notes' still carries."
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md:447
      resolution: proceed
      evidence: "REQ-045 :447-451 and DashboardPage.tsx:137,:340 offer no edit mode below 600 px; the paused session shows the read-only grid (:473). acceptance-4 put placeholder and 'Entfernen' into the edit mode only."
      rationale: "Resolved by operator decision 2026-12-25: below 600 px the cleanup path is the settings section; acceptance-4 amended."
    - kind: drift
      target: src/frontend/package.json:44
      resolution: proceed
      evidence: "'react-grid-layout': '^3.0.0'; DashboardEditGrid.tsx:5-6,:43-44 names v3. The section 'Betreiberentscheidungen 2026-11-27' said 'React Grid Layout v2 ist im Einsatz'; corrected in place 2026-12-25."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/WidgetFrame.tsx:85
      resolution: proceed
      evidence: "An unknown widget_key yields Component null (:85,:93-102) and thus an empty tile with the kebab entry 'Entfernen' in the edit grid (:295). DashboardSettingsTab.tsx:212-216 already marks module-hidden widgets inactive, but their switch is disabled (:353-356)."
    - kind: prior-art
      target: src/backend/app/migrations/backfill_tenant_key.py:46
      resolution: proceed
      evidence: "USER_PREFERENCES is in the backfill list; tenant_erasure_engine.py:303 calls the stamp 'legacy'. A tenant_key on an old document is not a tenant binding of the layout."
---

**Follow-up check 2026-12-25 (after the criteria edits).** Clean: the edit of acceptance-4 resolves the finding. Removing unavailable widgets in the settings section is new work (`DashboardSettingsTab.tsx:198-299` has no remove control in the active list today).

## Description

Heute hat jeder Nutzer genau ein Dashboard-Layout, das in allen Gärten
(Mandanten) gleich ist, obwohl Spec und Nutzerdoku „pro Mandant“ versprechen.
Widget-Einstellungen prüft nur die Oberfläche, und Frontend und Backend
führen den Widget-Katalog leicht unterschiedlich.

Dieses Feature legt das Fundament für mehrere Dashboards: Jedes Dashboard
gehört einem Nutzer in einem Mandanten, besteht aus Ansichten mit eigenen
Widgets und Layouts und wird serverseitig in einer eigenen Ablage gespeichert.
Beim ersten Aufruf erscheint das bisherige Layout unverändert als erstes
Dashboard. Ein gemeinsamer Katalog beschreibt jedes Widget samt
Einstellungsschema; Server und Oberfläche prüfen dagegen. Ein Widget, das es
nicht mehr gibt oder dessen Modul ausgeblendet ist, geht nicht verloren,
sondern lässt sich im Bearbeitungsmodus sehen und entfernen. Dashboards sind
privat: Sie verlassen den Mandanten nicht im Archiv, verschwinden mit dem
Ende der Mitgliedschaft und gehören zur eigenen Datenauskunft.

## Acceptance criteria

- [ ] **acceptance-1** Dashboards gehören einem Nutzer in einem Mandanten; jedes Mitglied (auch mit Leserechten) verwaltet seine eigenen, und niemand sonst kann sie lesen oder ändern.
- [ ] **acceptance-2** Beim ersten Aufruf in einem Mandanten erscheint das bisherige Layout unverändert als erstes Dashboard mit einer Ansicht; ein nie angepasstes Layout folgt weiter der Erfahrungsstufe.
- [x] **acceptance-3** Ein gemeinsamer Katalog legt für jedes Widget Größen, Modul-Bindung und Einstellungsschema fest; ungültige Einstellungen eines bekannten Widgets lehnt der Server mit 422 ab, und Frontend und Backend weichen nicht mehr voneinander ab.
- [x] **acceptance-4** Ein unbekanntes oder modul-ausgeblendetes Widget bleibt beim Speichern erhalten, ist in der normalen Ansicht unsichtbar und erscheint im Bearbeitungsmodus als Platzhalter „nicht verfügbar“ mit „Entfernen“; unter 600 px Breite, wo es keinen Bearbeitungsmodus gibt, lässt es sich in der Einstellungssektion des Dashboards entfernen.
- [x] **acceptance-5** Im light-Modus ohne Anmeldung gilt dasselbe Modell lokal und wird nach der Registrierung übernommen.
- [x] **acceptance-6** REQ-045 (v2: mehrere Dashboards, Mandantenbezug, Einstellungsschema, Szenarien 3/5, Rollen) und REQ-009 beschreiben das neue Verhalten.
- [ ] **acceptance-7** Dashboards sind nicht Teil des Mandanten-Archivs, werden mit dem Mandanten und mit dem Ende der Mitgliedschaft gelöscht und erscheinen in der Datenauskunft des Nutzers.

## Test hooks

- **acceptance-1** — router tests: owner 200; other user same/other tenant 404; viewer can write own; API key refused — local 2026-12-30: `src/backend/tests/api/test_dashboards_api.py`, `src/backend/tests/unit/domain/services/test_user_dashboard_service.py` pass against a fake repository; the statements behind them (`src/backend/tests/integration/test_user_dashboard_repository.py`) passed in CI 2026-12-30 on `e8522b7d7` (run 52752475518, job "Integration shard 1"); the repository was edited after that commit — pending CI on the new head
- **acceptance-2** — service tests: GET derives without write; first PATCH materialises; `null` layout follows level change — local 2026-12-30: `src/backend/tests/unit/domain/services/test_user_dashboard_service.py` passes against a fake repository; storing the first dashboard (`src/backend/tests/integration/test_user_dashboard_repository.py`) passed in CI 2026-12-30 on `e8522b7d7` (run 52752475518, job "Integration shard 1"); the repository was edited after that commit — pending CI on the new head
- **acceptance-3** — contract test on the shared catalog (sizes, modules, schema) FE == BE; 422 for invalid config — passing (2026-12-30, local: `src/backend/tests/contracts/test_dashboard_widgets_contract.py`, `src/frontend/src/test/contracts/dashboardWidgets.contract.test.ts`; 422: `src/backend/tests/unit/domain/services/test_user_dashboard_service.py`, `src/backend/tests/api/test_dashboards_api.py`)
- **acceptance-4** — service + vitest: unknown key kept, hidden in read mode, placeholder in edit mode; below 600 px removable in the settings section — passing (2026-12-30, local: `src/frontend/src/test/pages/DashboardPageEditSave.test.tsx`, `src/frontend/src/test/components/dashboard/WidgetFrame.test.tsx`, `src/frontend/src/test/pages/DashboardSettingsTab.test.tsx`, `src/backend/tests/unit/domain/services/test_user_dashboard_service.py`)
- **acceptance-5** — `userPreferencesSlice` migration test extended to v3 — passing (2026-12-30, local: `src/frontend/src/test/lib/dashboardLayoutStorage.test.ts`, `src/frontend/src/test/store/userPreferencesSliceThunks.test.ts`, wiring `src/frontend/src/test/auth/AuthProvider.test.tsx`)
- **acceptance-6** — spec diff review — passing (2026-12-30, read, not run: REQ-045 v2.0 §2–§4.1 and scenarios 3/5, REQ-009 v2.4, commit `2f7805b43`)
- **acceptance-7** — `test_tenant_erasure_inventory_is_complete.py` classification, membership-end cascade test, GDPR export test — local 2026-12-30: `src/backend/tests/unit/guards/test_tenant_erasure_inventory_is_complete.py`, `src/backend/tests/unit/guards/test_tenant_export_covers_the_inventory.py`, `src/backend/tests/unit/domain/services/test_membership_end_deletes_dashboards.py`, `src/backend/tests/unit/domain/engines/test_privacy_engines.py` pass; `src/backend/tests/integration/test_privacy_export_walk.py` and the delete statement passed in CI 2026-12-30 on `e8522b7d7` (run 52752475518, job "Integration shard 1"); the export now also covers gardens the user has left, with a new integration test — pending CI on the new head

## Consistency notes

**Per-tenant scope (drift, proceed).** Established: the router docstring
(`user_preferences/tenant_router.py:4-5`) states user-global preferences,
against REQ-045 §2 (`:65-69`) and DoD (`:554`). Acceptance-1 aligns the code
with the spec.

**Write-free reads (drift, proceed).** Established:
`user_preference_service.py:91` is write-free since #1461. Operator decision
2026-11-17: lazy migration — derive on read, materialise on first write
(acceptance-2).

**Storage (drift, proceed).** Established: `user_preferences` has a unique
`user_key` index (`v0031`, `collections.py:2648`) and REQ-045 §2 (`:65`) says
"no new collections". Operator decision 2026-11-17: new collection
`dashboards` with `tenant_key` + `user_key`; REQ-045 amended (acceptance-6).

**Unknown widgets (drift, proceed).** Established: REQ-045 scenario 5 / DoD
(`:610`, `:560`) and scenario 3 (`:596`) drop or hide unknown keys, and
`_sanitize_layout` (`user_preference_service.py:18-40`) deletes them on save.
Operator decision 2026-11-17: kept, hidden in read mode, placeholder in edit
mode; 422 only for invalid config of known widgets (acceptance-3/4).

**Null layout (drift, proceed).** Established: `dashboard_layout = null`
means the level default and follows level changes (`user_preference.py:98`,
REQ-045 §3.5 `:366`). Operator decision 2026-11-17: `null` stays `null`.

**Overlap with F-24 (proceed).** Established: F-24 adds `plant_grid` to the
beginner default (today expert: `dashboard_widget_catalog.py:88`,
`dashboardWidgetCatalog.ts:157-162`), so users without a stored layout see a
changed dashboard. Rationale for `proceed`: this is an intended change of the
level default owned by F-24; acceptance-2's "unchanged" applies to stored
layouts only (operator decision 2026-11-17). The two features stay separate
because the default content is widget scope, the model is storage scope.

**Catalog drift (prior-art, proceed).** Established: sizes and module gates
differ (`dashboardWidgetCatalog.ts:109,130` vs. `dashboard_widget_catalog.py:52,54,63`),
the config schema exists only in the frontend
(`WidgetConfigDialog.tsx:20-23`) and the contract test checks only the key
set (`test_dashboard_widgets_contract.py:39-50`).
`src/frontend/src/contracts/dashboard-widgets.json` can carry the shared
catalog.

**Light-mode storage (prior-art, proceed).** Established:
`migrateLocalDashboardLayout` (`userPreferencesSlice.ts:120`) and
`dashboardLayoutStorage.ts` exist and are extended (acceptance-5).

**Erasure and export (drift, proceed).** Established: `user_preferences` is
account-scoped (`tenant_erasure_engine.py:303`); a tenant-bound collection
must pass `test_tenant_erasure_inventory_is_complete.py` and is derived into
the tenant export (`tenant_export_engine.py:660`) unless excluded; the GDPR
export lists `dashboard_layout` (`data_export_engine.py:1128`). Operator
decision 2026-11-17: excluded from the archive, deleted with the tenant and on
membership end, included in the GDPR export (acceptance-7). The membership-end
cascade is unestablished and verified in the implementation.

**Roles (drift, proceed).** Established: REQ-045 §4 (`:486`) allows writing
from grower while the PATCH only requires an account principal
(`tenant_router.py:33`). Operator decision 2026-11-17: every member including
viewers manages own dashboards; API keys stay excluded.

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Trigger: F-11 is `done`, the edit grid was reworked (#3358, #3361), REQ-045 §3.8 was amended, F-31 and F-30 are `ready`. Agent verdict: ready-able.

**Fate of the findings of 2026-11-17.** (1) `tenant_router.py:4`: still holds; the REQ-045 DoD anchor moved `:554` → `:558`. (2) `user_preference_service.py:91`: still holds (`get_preferences` `:91-107`, `_materialise` `:109-135`). (3) `v0031` / `collections.py:2648`: still holds (by search only). (4) REQ-045 `:610`: moved — scenario 5 is `:614-621`, the DoD line `:564`. (5) `user_preference.py:98`: still holds. (6) overlap F-24: still holds. (7) `dashboardWidgetCatalog.ts:109`: still holds, all part anchors match. (8) `userPreferencesSlice.ts:120`: moved to `:121`. (9) `tenant_erasure_engine.py:303`: still holds; `tenant_export_engine.py:660` moved to `exported_entries()` `:665-668`, `data_export_engine.py:1128` moved to `:1140`. (10) REQ-045 `:486`: moved to `:490`. All REQ-045 anchors from line 447 on shifted by four lines because §3.8 grew by four lines.

**Overlap with F-24 (proceed).** Unchanged. The rationale of 2026-11-17 above still carries: F-24 changes the beginner default (`plant_grid`), F-22 owns the model and the migration of stored layouts; the features stay separate.

**No edit mode below 600 px (drift, resolved).** Established: REQ-045 §3.8 (`:447-451`, #3360) and `DashboardPage.tsx:137,:340` offer no edit mode below 600 px. Operator decision 2026-12-25: below 600 px the settings section stays the surface for order and size of the widgets (see F-23 acceptance-9), and it is also the cleanup path for unavailable widgets there. acceptance-4 was amended accordingly; its core wording changed, which is why this run's block is appended.

**Engine version (drift, corrected).** `package.json:44` pins `react-grid-layout` `^3.0.0`. The decision text of 2026-11-27 said v2; corrected in place and marked as a correction.

**Nothing of acceptance-1 to -7 is built** (no `dashboards` collection, no config schema in the backend, the key-set check unchanged). F-31 does not touch F-22.

**Not checked by the agent.** `GenericWidget.tsx`, `dashboardLayoutStorage.ts`, `useDashboardLayout`, the content of `v0031`, `test_tenant_erasure_inventory_is_complete.py`, the frontend contract test; git history.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@a38d18746
  findings:
    - kind: drift
      target: src/backend/app/api/v1/user_preferences/tenant_router.py:4
      resolution: proceed
      evidence: "Docstring 'Preferences are user-global (not per-tenant)' contradicts REQ-045 §2:65-69 and DoD :554; acceptance-1 aligns the code with the spec."
    - kind: drift
      target: src/backend/app/domain/services/user_preference_service.py:91
      resolution: proceed
      evidence: "get_preferences is write-free since #1461; operator decision: lazy migration derives on read and materialises on first write."
    - kind: drift
      target: src/backend/app/migrations/versions/v0031_dedup_user_singletons_unique_index.py:1
      resolution: proceed
      evidence: "user_preferences has a unique user_key index (collections.py:2648) and REQ-045 §2:65 says 'no new collections'; operator decision: new collection dashboards (tenant_key + user_key)."
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md:610
      resolution: proceed
      evidence: "Scenario 5 / DoD :560 fix HTTP 200 with unknown keys dropped and scenario 3 :596 'not rendered'; _sanitize_layout (user_preference_service.py:18-40) drops them on save; operator decision: keep, hide in read mode, placeholder in edit mode, 422 for invalid config of known widgets."
    - kind: drift
      target: src/backend/app/domain/models/user_preference.py:98
      resolution: proceed
      evidence: "dashboard_layout=null means 'level default, not materialised' and follows level changes (REQ-045 §3.5:366); operator decision: null stays null."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 acceptance-6 adds plant_grid to the beginner default (today EXPERT: dashboard_widget_catalog.py:88, dashboardWidgetCatalog.ts:157-162), changing the visible dashboard of users without a stored layout."
    - kind: prior-art
      target: src/frontend/src/config/dashboardWidgetCatalog.ts:109
      resolution: proceed
      evidence: "Drift: quick_actions h 4 vs 2 (py:52), care_reminders module tasks vs care (py:54), winter_protection overwintering vs care (py:63), requiresSmartHome FE only (ts:130), CONFIG_SCHEMA FE only (WidgetConfigDialog.tsx:20-23); contract test checks only the key set (test_dashboard_widgets_contract.py:39-50); src/frontend/src/contracts/dashboard-widgets.json can carry the shared catalog."
    - kind: prior-art
      target: src/frontend/src/store/slices/userPreferencesSlice.ts:120
      resolution: proceed
      evidence: "migrateLocalDashboardLayout and dashboardLayoutStorage.ts exist (light → full); acceptance-5 extends them to v3."
    - kind: drift
      target: src/backend/app/domain/engines/tenant_erasure_engine.py:303
      resolution: proceed
      evidence: "user_preferences is account-scoped; a tenant-bound collection must pass test_tenant_erasure_inventory_is_complete.py and is derived into the tenant export (tenant_export_engine.py:660) unless EXCLUDED; GDPR export lists dashboard_layout (data_export_engine.py:1128); operator decision: acceptance-7."
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md:486
      resolution: proceed
      evidence: "REQ-045 §4 allows writing from grower while PATCH only requires require_account_principal (tenant_router.py:33); operator decision: every member incl. viewers manages own dashboards, API keys stay excluded."
```

## Risks

- A user in several tenants gets the old layout copied into each; later edits diverge per tenant (intended).
- Keeping unknown widget instances lets stale entries accumulate; the edit-mode placeholder is the cleanup path (below 600 px: the settings section, operator decision 2026-12-25).

## References

- Epic #2502, roadmap item R-21
- `project/requirements/multi-dashboard.md` (R1, R2, R8, R9, R16–R23)

## Betreiberentscheidungen 2026-11-27

- Der Vergleichs-PoC „React Grid Layout v2 gegen GridStack" aus dem Epic #2502 entfällt. React Grid Layout ist im Einsatz und die gewählte Engine (Berichtigung 2026-12-25: im Einsatz ist v3, `src/frontend/package.json:44`; hier stand „v2“). Die Layout-Mechanik bleibt hinter einem schmalen Adapter; die Wahl und ihre Abwägung werden mit diesem Feature dokumentiert.
- Das Epic #2502 schließt mit R-21 (F-22, F-23, F-24). Die Vorlagen (R-22) laufen als eigenes Issue #3141.
