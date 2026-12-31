---
id: F-23
title: Dashboards und Ansichten verwalten
status: done
roadmap_item: R-21
sprint: 9
created: 2026-11-17
ended: 2026-12-31
verifies_sprint_value: acceptance-2
consistency_check:
  performed_at: 2026-12-30
  agent_version: feature-consistency-reviewer@unrecorded
  findings:
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md
      resolution: proceed
      evidence: "REQ-045 v2.1 lists managing dashboards and views as phase 2, discards the local dashboard when the account has its own, and leads the gear and the empty state to the settings."
      rationale: "Resolved by the operator decisions of 2026-12-30 (issue #2502): REQ-045 v2.2 is the first step of the feature."
    - kind: drift
      target: src/backend/app/domain/services/user_dashboard_service.py
      resolution: proceed
      evidence: "The first dashboard is only derived while none is stored; storing a second one before it would make the user's former layout disappear."
      rationale: "Every management write stores the derived dashboard first; pinned by a test of its own."
    - kind: overlap
      target: F-53
      resolution: proceed
      evidence: "F-53 (dashboard-templates.md) adds templates to the same create dialog and relies on the same limit of 10 dashboards."
      rationale: "Paragraph 'Overlap with F-53' in '### Re-run 2026-12-30'."
---

## Description

Wer heute verschiedene Bereiche im Blick haben will — Wohnzimmer, Gewächshaus,
Balkon —, muss sich mit einem einzigen Dashboard behelfen, und neue Widgets
kommen nur über einen Umweg in den Einstellungen dazu, jedes Widget nur
einmal.

Nach dieser Änderung wählt man oben auf der Dashboard-Seite das Dashboard und
darunter die Ansicht per Tab; jede Ansicht hat eine eigene Adresse, die man
als Lesezeichen speichern kann. Dashboards und Ansichten lassen sich anlegen,
umbenennen, duplizieren, sortieren und löschen; das letzte Dashboard und die
letzte Ansicht lassen sich nur zurücksetzen. Ein neues Dashboard beginnt leer
oder als Kopie des Standards der eigenen Erfahrungsstufe. Widgets fügt man
direkt auf dem Dashboard aus einem durchsuchbaren Katalog hinzu, dasselbe
Widget auch mehrfach. Der bisherige Einstellungs-Tab verweist ab 600 px Breite nur noch hierher; auf dem Smartphone bleibt er der Ort zum Hinzufügen, Entfernen und Anordnen der Widgets.

## Acceptance criteria

- [x] **acceptance-1** Die Dashboard-Seite zeigt eine Dashboard-Auswahl und Tabs für die Ansichten (mobil scrollbar oder als Auswahl); jede Ansicht ist unter `/dashboard/<dashboard>/<ansicht>` erreichbar, und ohne Pfad öffnet sich die erste Ansicht des Standard-Dashboards.
- [x] **acceptance-2** Dashboards und Ansichten lassen sich anlegen, umbenennen, duplizieren, sortieren und nach Rückfrage löschen; das letzte Dashboard und die letzte Ansicht lassen sich nur zurücksetzen; wird das Standard-Dashboard gelöscht, wird das erste verbleibende zum Standard; ein anderes Dashboard lässt sich per Menü als Standard festlegen; das Zurücksetzen des letzten Dashboards löscht nach Rückfrage auch seine übrigen Ansichten.
- [x] **acceptance-3** Pro Mandant sind höchstens 10 Dashboards und pro Dashboard höchstens 10 Ansichten möglich; an der Grenze erklärt eine Meldung, warum nichts mehr angelegt werden kann.
- [x] **acceptance-4** Ein neues Dashboard beginnt leer oder als Kopie des Standards der eigenen Erfahrungsstufe.
- [x] **acceptance-5** Ab 600 px Breite lassen sich Widgets direkt auf dem Dashboard aus einem durchsuchbaren, nach Kategorien gegliederten Katalog hinzufügen, dasselbe Widget auch mehrfach; unter 600 px bietet das Dashboard kein Hinzufügen an.
- [x] **acceptance-6** Eine unbekannte oder gelöschte Dashboard- oder Ansichtsadresse zeigt die 404-Seite mit einem Link zum Standard-Dashboard.
- [x] **acceptance-7** Alle neuen Bedienelemente sind per Tastatur bzw. Menü ohne Ziehen bedienbar und haben Touch-Ziele von mindestens 48 px.
- [x] **acceptance-8** Die Nutzerdoku (DE + EN) beschreibt Dashboards, Ansichten und das Hinzufügen von Widgets.
- [x] **acceptance-9** Ab 600 px Breite enthält die Einstellungssektion des Dashboards nur noch den Link „Dashboards bearbeiten“. Unter 600 px bearbeitet sie die Ansicht, aus der sie geöffnet wurde – bei direktem Aufruf ohne Herkunft die zuletzt geöffnete Ansicht, die sich die App lokal merkt, und nur wenn es keine gibt, die erste Ansicht des Standard-Dashboards (wie acceptance-1) – und nennt Dashboard und Ansicht beim Namen: Dort lassen sich Widgets hinzufügen (je Widget eine Instanz, statt des bisherigen Schalters) und je Instanz entfernen (auch nicht verfügbare, F-22 acceptance-4), konfigurieren und zurücksetzen sowie Reihenfolge und Größe ändern; zwei Instanzen desselben Widgets tragen unterschiedliche Bezeichnungen, sichtbar und als zugänglicher Name.

## Test hooks

- **acceptance-1** — `src/frontend/src/test/pages/DashboardPageRouting.test.tsx` green; E2E TC-045-007 in `tests/e2e/test_req045_dashboard_views.py` (direct open of a view's address) — green (e2e-nightly, profile full, run 52914290015)
- **acceptance-2** — `src/frontend/src/test/pages/DashboardPageManage.test.tsx`; `src/backend/tests/unit/domain/services/test_user_dashboard_service.py` (default reassignment, reset) — green
- **acceptance-3** — `test_user_dashboard_service.py`, `src/backend/tests/api/test_dashboards_api.py` (11th dashboard/view → 422); `src/frontend/src/test/pages/DashboardPageManage.test.tsx` (the menu says why) — green
- **acceptance-4** — `src/frontend/src/test/pages/DashboardPageManage.test.tsx`: empty and a copy of the level's default — green
- **acceptance-5** — `src/frontend/src/test/pages/DashboardPageCatalog.test.tsx`: search, categories, second instance, no adding at 599 px — green; E2E TC-045-009 in CI
- **acceptance-6** — `src/frontend/src/test/pages/DashboardPageRouting.test.tsx`: unknown, deleted and foreign addresses → 404 page with link — green; E2E TC-045-008 in CI
- **acceptance-7** — `src/frontend/src/test/a11y/dashboardViews.a11y.test.tsx` green; keyboard-only path and measured 48 px targets: E2E TC-045-007 — green (e2e-nightly, profile full, run 52914290015)
- **acceptance-8** — `mkdocs build --strict` — green
- **acceptance-9** — `src/frontend/src/test/pages/DashboardSettingsTab.test.tsx`: link only at 600 px; at 599 px the view it was opened from, the one opened last, the fallbacks, and two instances of a kind — green

## Consistency notes

**Overlap with F-11 (proceed).** Established: F-11 moves `DashboardSettingsTab`
and the `/settings#dashboard` links (`DashboardPage.tsx:258,344`) and edits
`dashboard-personalization.md`; the settings toggle adds one instance per key
(`dashboardLayoutOps.ts:117-122`) and knows no dashboards or views. Rationale
for `proceed`: operator decision 2026-11-17 — F-11 ships first; F-23 then
reduces the settings tab to a link "edit dashboards" and owns
`dashboard-personalization.md` afterwards. The features stay separate because
F-11 regroups the settings page, F-23 builds dashboard management.

**REQ-045 surfaces (drift, proceed).** Established: REQ-045 names the settings
the primary surface (`:31`) and fixes one dashboard per user (`§1.1 :54,58`);
amended through F-22 acceptance-6.

**Invalid URLs (drift, proceed).** Established: UI-NFR-005 R-018 (`:108`)
requires a 404 page. Operator decision 2026-11-17: unknown or deleted ids show
the 404 page with a link to the default dashboard (acceptance-6), consistent
with F-11.

**Multi-instance prior art (proceed).** Established: `addWidget`/`removeWidget`
(`dashboardLayoutOps.ts:81-115`) already support several instances; the kebab
keyboard alternative and 48 px targets are specified (REQ-045 §3.8
`:435-442`); `resolveDefaultLayout(level)` (`dashboardWidgetCatalog.ts:187`)
yields the default copy.

**Limits server-side (drift, proceed).** Established: the model has no bounds
(`user_preference.py:51`); the 10/10 limits are enforced in the F-22 model and
surfaced here (acceptance-3).

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Agent verdict: ready-able by the gate rule, with the phone question to be decided first.

**Fate of the findings of 2026-11-17.** (1) overlap F-11: moved / partly obsolete — F-11 is `done` (2026-11-23); the `/settings#dashboard` links no longer sit at `DashboardPage.tsx:258,344` but at `:313` and `:420` as `settingsSectionPath('dashboard')`; `DashboardSettingsTab` hangs in `pages/auth/settings/DisplaySettingsGroup.tsx:187`. (2) REQ-045 `:31`: still holds. (3) UI-NFR-005 `:108`: moved to `:117`. (4) `dashboardLayoutOps.ts:81`: still holds. (5) `user_preference.py:51`: still holds.

**Overlap with F-11 (proceed).** Established: F-11 is delivered and owns the regrouped settings page; F-23 builds dashboard management on the dashboard and changes the one settings section F-11 moved. The rationale of 2026-11-17 still carries and its precondition (F-11 ships first) is met. Merging is impossible (F-11 is `done`); the features stay separate because F-11 regrouped the page and F-23 changes what one section does.

**Phone below 600 px (drift, resolved).** Established: two operator decisions stood against each other — R24 of 2026-11-17 (the settings tab becomes a link, management happens on the dashboard only) and #3360 of 2026-12-24 (no edit mode below 600 px, the hint points to the settings). After F-23 as written a phone user would have landed on a link back to the dashboard; the kebab alternative of acceptance-7 lives in the edit grid, which is not mounted below 600 px (`DashboardPage.tsx:137,:463`). Operator decision 2026-12-25, variant A: below 600 px the settings section stays the surface for order and size of the widgets, consistent with REQ-045 §3.8; from 600 px on it contains only the link „Dashboards bearbeiten“. acceptance-5 was amended; acceptance-7 needed no change (it concerns new controls). Unestablished: whether adding a widget below 600 px is offered in the settings section too — acceptance-5 names order and size only, as decided.

**Follow-up check and operator decisions 2026-12-25 (third round, issue #2502).** The follow-up check found acceptance-5 not checkable as amended: the settings section knows exactly one layout (`DashboardSettingsTab.tsx:62`), the jump from the dashboard carries no context (`DashboardPage.tsx:313,:420`), adding and removing below 600 px were undefined, and `toggleWidget` removes only the first instance of a key (`dashboardLayoutOps.ts:117-122`) while the active list labels rows per `widget_key`. Decided: adding on the dashboard is offered from 600 px up only; below 600 px adding, removing, order and size stay in the settings section, which edits the view it was opened from. acceptance-5 is cut to the catalog on the dashboard; the settings part is the new acceptance-9. The "Unestablished" remark on adding below 600 px above is thereby settled. Nine criteria is above the guideline of three to seven and below the split threshold of ten. These edits were made after the follow-up check; a further consistency run covered them the same day and asked for four clarifications, all applied: the description names the phone surface; acceptance-5 states that the dashboard offers no adding below 600 px; acceptance-9 names the fallback for a direct open (first view of the default dashboard, as acceptance-1), keeps adding below 600 px at one instance per widget as today, and gives "distinguishable" an observable form. The fallback and the one-instance rule are planning readings, revocable by the operator. Of acceptance-9 the order and size buttons and the category catalog exist already (`DashboardSettingsTab.tsx:198-367`); new are the view context, removal per instance and the labels. R24 in `project/requirements/multi-dashboard.md:94` ("management happens only on the dashboard") is superseded for widths below 600 px by these decisions.

**Design notes, no criterion affected.** Whether switching dashboard or view with an unsaved working copy is caught by `UnsavedChangesGuard` (`DashboardPage.tsx:253`, armed only while `editPaused`; see #3363). The `plant_grid` filters are per widget type, not per instance (also relevant for F-24 acceptance-4).

**Nothing of acceptance-1 to -8 is built** apart from the building blocks of finding 4.

**Not checked by the agent.** `DisplaySettingsGroup` beyond the hit line; whether F-11 changed `dashboard-personalization.md`; UI-NFR-005 beyond the hit line; git history.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@a38d18746
  findings:
    - kind: overlap
      target: F-11
      resolution: proceed
      evidence: "F-11 acceptance-2/5 move DashboardSettingsTab and the /settings#dashboard links (DashboardPage.tsx:258,344) and edit dashboard-personalization.md; F-23 moves adding/managing to the dashboard; the settings toggle is one instance per key (dashboardLayoutOps.ts:117-122)."
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md:31
      resolution: proceed
      evidence: "REQ-045 calls settings the primary surface (:31) and fixes 'one dashboard per user' with multiple dashboards as phase 2 (§1.1 :54/:58); amended via F-22 acceptance-6."
    - kind: drift
      target: spec/ui-nfr/UI-NFR-005_Navigation.md:108
      resolution: proceed
      evidence: "R-018 demands 404 for invalid URLs; operator decision: unknown or deleted /dashboard/<d>/<v> shows 404 with a link to the default dashboard."
    - kind: prior-art
      target: src/frontend/src/lib/dashboardLayoutOps.ts:81
      resolution: proceed
      evidence: "addWidget/removeWidget (:81-115) already support several instances; kebab keyboard alternative and 48 px targets are specified (REQ-045 §3.8:435-442); resolveDefaultLayout(level) (dashboardWidgetCatalog.ts:187) yields the default copy."
    - kind: drift
      target: src/backend/app/domain/models/user_preference.py:51
      resolution: proceed
      evidence: "The model has no upper bounds today; the 10/10 limits are enforced server-side in the F-22 model."
```

**Operator decision 2026-12-25 (fourth round, issue #2502).** Opened directly, the settings section edits the view opened last, remembered locally; only without one does it fall back to the first view of the default dashboard. This replaces the planning reading "first view of the default dashboard" above. Planning reading added with it: a remembered view that has been deleted since falls back the same way.


### Re-run 2026-12-30

Result as handed over by the main session: nothing blocks the start. The commit the reviewer ran on was not handed
over, hence `@unrecorded` in the frontmatter. Its requirements for the implementation: change REQ-045 first; from
600 px up the gear and the empty state open the widget catalog on the dashboard; store the derived first dashboard
before creating a second one; keep the start selection extensible for F-53.

**Overlap with F-53 (proceed).** F-53 adds five templates as a third kind of start to the create dialog. The two stay
separate because F-23 builds the dialog, the limit and the create endpoint, and F-53 only adds content. The endpoint
takes the views of the new dashboard as sent, so a template needs no new route.

**Operator decisions 2026-12-30 (issue #2502).** (1) All local dashboards are taken over from light mode, appended up to
the limit of 10; the rest stays local and is reported. (2) Managing works at every width. (3) A bookmark of another
garden shows the 404 page with a hint. (4) Resetting the last dashboard resets it as a whole; a view can be reset on its
own. (5) A menu item sets the default dashboard. (6) In the settings section "add" replaces the switch, removal is per
instance. (7) "Configure" and "reset" stay there below 600 px. acceptance-2 carries (4) and (5), acceptance-9 (6) and (7).

The frontmatter block until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: overlap
      target: F-11
      resolution: proceed
      evidence: "F-11 is done; the section lives in DisplaySettingsGroup.tsx:187, the references at DashboardPage.tsx:313,:420. F-23 acceptance-9 (acceptance-5 before the split of 2026-12-25) reduces exactly this section to a link from 600 px on."
      rationale: "The paragraph of 2026-11-17 still carries; the order it demanded (F-11 first) has happened."
    - kind: drift
      target: spec/req/REQ-045_Individualisierbares-Dashboard.md:445
      resolution: proceed
      evidence: "REQ-045 :445-451 (#3360, 2026-12-24) puts arranging below 600 px into the settings and offers no edit mode there; DashboardPage.tsx:340,:355-363 and dashboard.edit.phoneHint (locales/de/pages.json:9000) send phone users to 'Widgets verwalten'. acceptance-5 left only a link in the settings."
      rationale: "Resolved by operator decision 2026-12-25 (variant A): below 600 px the settings section keeps adding, removing, order and size; since the split of 2026-12-25 this is acceptance-9."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/DashboardEditGrid.tsx:220
      resolution: proceed
      evidence: "Resize handle 48 px and always visible (:220-232), kebab and menu rows 48 px (WidgetFrame.tsx:193-216,:244-304), toggle 48 px (DashboardPage.tsx:276-290). acceptance-7 concerns new controls only."
    - kind: prior-art
      target: src/frontend/src/routes/AppRoutes.tsx:328
      resolution: proceed
      evidence: "Only the route 'dashboard' exists (:328-335), no sub-path. F-11 acceptance-4 (unknown settings group) is the pattern for the 404."
    - kind: drift
      target: src/frontend/src/components/dashboard/widgets/PlantGridWidget.tsx:56
      resolution: proceed
      evidence: "The plant_grid filters hang on URL parameters per widget type (pg_phase, pg_location, pg_task; :56-61), not per instance. Two instances after acceptance-5 share the filters."
```

## Risks

- Bookmarks of deleted dashboards land on a 404 page (intended).

## References

- Epic #2502, roadmap item R-21; after F-22 and F-11
- `project/requirements/multi-dashboard.md` (R3–R7, R15, R24, R25)
