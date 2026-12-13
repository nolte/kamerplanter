---
artifact-type: issue-orchestration-analysis
repo: nolte/kamerplanter
issue: "3276"
classification: bug
secondary-classes: [spec-change]
route: direct
status: draft
created: "2026-12-13"
---

# Issue Orchestration — Pre-analysis #3276

Lane der Backlog-Partition 2026-12-13. Betreiberentscheidung am Partitions-Gate:
nur die Defekte §1–§3 umsetzen; §4–§6 (Stufe Staffelanbau, Legacy-Listen,
REQ-021/REQ-042-Tabellen) bleiben im Issue offen. Der PR trägt daher `Refs #3276`,
nicht `Closes`.

## Issue metadata

- **Repository**: nolte/kamerplanter
- **Issue**: #3276 — Navigation follow-ups: bottom navigation ignores module visibility, nested buttons in the linked mobile card, open level decisions
- **URL**: https://github.com/nolte/kamerplanter/issues/3276
- **Labels**: bug, frontend
- **Author**: `nolte` (Repo-Owner, trusted); 0 Kommentare
- **Linked items**: Vorgänger #3250 / PR #3270 (MERGED, `25d5129e0`); #3018 (Bottom-Navigation, PRs #3149/#3155)
- **Prior art checked**: `gh pr list --search 3276 --state all` → keine PRs; kein `project/requirements/`-Artefakt zum Thema (einzige Navigations-Datei `test-concept-navigation.md` betrifft MkDocs, nicht die App)
- **Working copy**: `/home/nolte/repos/.worktrees/kamerplanter/3276-bottom-nav-module-visibility`, Branch `fix/3276-bottom-nav-module-visibility` off `origin/develop` 865117f04, von der Partition angelegt; `git check-ignore -q .audits/issue-orchestrate/3276/analysis.md` → exit 1 (nicht ignoriert)
- **Requirements gate**: kein Artefakt; `requirements-elicit` nicht dispatcht. Begründung: Defekt-Issue mit im Code lokalisierbaren Akzeptanzkriterien; die Partitions-Freigabe des Betreibers (2026-12-13) gilt als Override. Für P1 reicht das nicht (siehe Open questions).

## Classification

- **Primary class**: bug
- **Secondary class(es)**: spec-change (nur P1, falls der Betreiber Variante B wählt)
- **Rationale**: §2 und §3 sind gemessene Defekte (A11y-Verschachtelung, Datenverlust im Formular); §1 ist laut Spec kein Defekt, sondern beabsichtigtes Verhalten.
- **Asserted cause verified**:
  - §1 **refuted (als Defekt)**: Der Befund selbst stimmt — `src/frontend/src/components/layout/MobileBottomNav.tsx:32-50,143` rendert `BOTTOM_NAV_DESTINATIONS` ungefiltert, kein `useModuleVisibility`; `calendar` ist `core: false` (`src/frontend/src/config/moduleCatalog.ts:105`), `tasks` ebenso (`:112`). Aber das ist **spezifiziert**: `spec/ui-nfr/UI-NFR-005_Navigation.md:87` (R-024, „für alle Erfahrungsstufen gleich: vier feste Ziele"), `:89` (R-026, „Erfahrungsstufe und Modul-Sichtbarkeit wirken dort [im Drawer], nicht in der Bottom-Navigation") und `:99-100`, Admonition **„Beabsichtigt — nicht ‚reparieren' (Review #3018)": „Ist das Modul eines Ziels ausgeblendet, führt der Tap trotzdem auf die Seite, und dort erscheint der Hinweis … das Ziel verschwindet nicht aus der Leiste."** Der Code-Kommentar `MobileBottomNav.tsx:27-31` zitiert genau das. Betreiberentscheidung 2026-11-22 (#3018). `src/frontend/src/test/layouts/Sidebar.test.tsx:171-177` pinnt die vier festen Ziele zusätzlich. (Der Pfad der Datei ist `components/layout/`, nicht `layouts/`, wie die Partition notierte.)
  - §2 **confirmed**: `src/frontend/src/components/common/DataTable.tsx:462-466` wickelt `mobileCardRenderer(row)` in `LinkedCard` (`DataTableRowLink.tsx:133-144`, `role="link"`, `tabIndex=0`); `SuccessionPlanListPage.tsx:308,315-389` liefert im Renderer drei `<Button>` (Generieren, Bearbeiten, Löschen). Klassen-Sweep: zweite Instanz `PlantInstanceDetailPage.tsx:2787-2797` (aktive Aufgaben: `getRowHref` + `MobileCard trailing={renderTaskActions(row)}`; `renderTaskActions` `:1260` rendert Start/Erledigt-`IconButton`s). Die übrigen 22 Dateien mit `getRowHref` + `mobileCardRenderer` und die übrigen Tabellen in `LocationDetailPage.tsx` (`:716,758,815,851`) und `PlantInstanceDetailPage.tsx` (`:2450,2890`) enthalten im Renderer keine Controls (awk/sed-Sweep, Renderer-Fenster einzeln geprüft). Der `onRowClick`-Zweig hat das Problem bereits gelöst (`assignActionCardRole`, `DataTable.tsx:179-182`: `group` statt `button` bei verschachteltem Fokus) — `LinkedCard` hat kein Gegenstück.
  - §3 **confirmed by reproduction** (vorher nur vermutet): temporärer Komponententest (nicht eingecheckt, wieder gelöscht; Kopie: `/tmp/claude-1000/s/619914132780/scratchpad/repro3276-s3.test.tsx`). Store mit Plänen vorbelegt, Route `/durchlaeufe/succession-plans/sp-2`, GET-Handler hält die Antwort zurück; Name-Feld geleert und „Typed meanwhile" getippt, dann Antwort freigegeben (neue Objektidentitäten, gleicher Inhalt). Ergebnis: `AssertionError: expected 'Radieschen Sukzession' to be 'Typed meanwhile'` (1 failed). Gegenprobe ohne Freigabe der Antwort: 1 passed. Ursache damit belegt: `SuccessionPlanListPage.tsx:86` sucht `routePlan` je Render neu aus `plans`; der Fetch auf Mount (`:101-103`) ersetzt die Objekte; `SuccessionPlanDialog.tsx:149-168` hängt `reset(defaultsFor(plan))` an die Identität von `plan`. Derselbe Pfad greift bei `reload()` nach „Läufe generieren"/Löschen, solange der per URL geöffnete Dialog offen ist (aus dem Code gelesen, nicht separat gemessen).

## Scope

- **In scope**: §2 (inkl. Sweep-Rest PlantInstanceDetailPage aktive Aufgaben), §3, jeweils mit Klassen-Guard; §1 nur nach Betreiberentscheidung (siehe Open questions).
- **Out of scope**: §4 Stufe Staffelanbau, §5 Legacy-Listen, §6 REQ-021/REQ-042-Tabellen-Drift (Betreiberentscheidung 2026-12-13, bleiben im Issue). Die übrigen ~14 Dialoge mit `reset`-Effekt auf Entitätsidentität (`[open, <entity>, reset]`, z. B. `PlanFormDialog.tsx:152`, `DiaryEntryDialog.tsx:179`, `TaskTemplateDialog.tsx:117`) bekommen ihre Entität als State-Schnappschuss (`setEditX(row)`) und sind damit nicht betroffen — kein Umbau.

## Route

- **Decision**: direct
- **Rationale**: ein kohärentes Ergebnis (Navigations-/Listen-Folgefehler aus #3250), ein PR-Strang, kein Roadmap-Item.

## Work packages

### P1 — Bottom-Navigation und Modul-Sichtbarkeit (BLOCKIERT bis Betreiberentscheidung)

- **Problem statement**: Ein ausgeblendetes Modul (`calendar`, `tasks` sind `core: false`) bleibt als festes Ziel in der Bottom-Navigation; der Tap landet auf dem `ModuleGuard`-Hinweis. Das ist laut UI-NFR-005 R-024/R-026 + Vermerk „Beabsichtigt — nicht reparieren" gewollt.
- **Variante A (Spec gilt)**: kein Code. Im Closeout-Kommentar §1 als „by design (UI-NFR-005 R-024/R-026, #3018)" begründen. Kein Guard nötig — `Sidebar.test.tsx:171-177` pinnt das spezifizierte Verhalten bereits.
- **Variante B (Spec ändern, dann umsetzen)**:
  - Spec: `spec/ui-nfr/UI-NFR-005_Navigation.md` R-024/R-026, Vermerk `:99-100`, Changelog 1.6; z. B. „Ein festes Ziel, dessen Modul ausgeblendet ist, entfällt; die Leiste zeigt dann die übrigen Ziele plus ‚Mehr'". Der Betreiber legt fest, ob die Lücke leer bleibt oder ein Ersatz nachrückt.
  - Code: `MobileBottomNav.tsx` filtert `BOTTOM_NAV_DESTINATIONS` über `useModuleVisibility().isPathVisible(path)`; Doc-Kommentar `:27-31` anpassen.
  - **Acceptance criteria**: (1) Override `calendar: 'disabled'` → kein `bottom-nav-calendar`-Link, „Mehr" bleibt; (2) `tasks: 'disabled'` analog; (3) ohne Override alle vier Ziele für jede Stufe; (4) Klassen-Guard grün und im Gegenversuch (Filter entfernt) rot.
  - **Touched files**: `spec/ui-nfr/UI-NFR-005_Navigation.md`, `src/frontend/src/components/layout/MobileBottomNav.tsx`, `src/frontend/src/test/layouts/Sidebar.test.tsx`, `src/frontend/src/test/layouts/MobileBottomNav.test.tsx`, `docs/{de,en}/changelog/unreleased.md`.
  - **Klassen-Guard (Variante B)**: Prädikat „jedes Ziel, das eine Navigationsfläche anbietet, lässt `ModuleGuard` durch". Ort: der bestehende Block `Sidebar never offers an entry the module guard refuses (#3250, REQ-042 §4.3)` in `src/frontend/src/test/layouts/Sidebar.test.tsx:129ff` wird auf eine Liste von Navigationsflächen `[Sidebar, MobileBottomNav]` verallgemeinert (`offeredPaths(surface, store)` liest die `href`s der gerenderten Links) — über alle Stufen sowie Override- und Smart-Home-Stores (`createStoreWithModuleOverrides(..., { calendar: 'disabled', tasks: 'disabled' })`). `:171-177` wird auf „jedes *angebotene* Ziel steht auch im Drawer" umgestellt.
  - **Specialist**: Spec → `nolte-shared:spec` (Skill); Code + Test → `fullstack-developer` (Projekt-Agent; Brief: MUI 9, nicht 7).
- **Depends on**: Betreiberentscheidung.

### P2 — Aktionen aus der verlinkten Mobile-Karte herausnehmen (§2 + Sweep-Rest)

- **Problem statement**: `LinkedCard` (`role="link"`) umschließt die Aktions-Buttons der Karte: verschachtelte interaktive Elemente (axe `nested-interactive`), der Link-Name enthält alle Button-Texte. Betroffen: Staffelanbau-Liste (3 Buttons), Pflanzen-Detail aktive Aufgaben (2 `IconButton`s über `trailing`).
- **Lösung (Rahmen)**: neue `DataTable`-Option `mobileCardActions?: (row: T) => ReactNode`. Im `LinkedCard`-Zweig (`DataTable.tsx:462-466`) rendert ein Wrapper Karte (Link) und Aktionsleiste als **Geschwister**. Die Seiten ziehen ihre Buttons aus `mobileCardRenderer` in `mobileCardActions` um. Touch-Targets ≥ 48 px (UI-NFR-001 R-011) bleiben; `data-testid`s (`generate-runs-mobile-*`, `succession-plan-card-delete-button`) bleiben stabil.
- **Acceptance criteria**:
  1. Staffelanbau-Liste (mobil): kein Element mit `role="link"` enthält `button`/`a[href]`/Form-Control; der zugängliche Name der Karte enthält „Läufe generieren"/„Bearbeiten"/„Löschen" nicht.
  2. Die drei Aktionen funktionieren weiter und navigieren nicht (bestehende Tests `SuccessionPlanListPage.test.tsx:264-305` grün).
  3. Dasselbe für die aktiven Aufgaben in `PlantInstanceDetailPage` (Start/Erledigt außerhalb des Links).
  4. `DataTableRowLinks.test.tsx`: `mobileCardActions` liegt außerhalb des Links; ohne die Option unverändertes DOM.
  5. Klassen-Guard grün; Gegenversuch (Buttons zurück in den Renderer) rot.
- **Touched files**: `src/frontend/src/components/common/DataTable.tsx`, `src/frontend/src/components/common/DataTableRowLink.tsx`, `src/frontend/src/pages/durchlaeufe/SuccessionPlanListPage.tsx`, `src/frontend/src/pages/pflanzen/PlantInstanceDetailPage.tsx`, `src/frontend/src/test/components/DataTableRowLinks.test.tsx`, `src/frontend/src/test/pages/SuccessionPlanListPage.test.tsx`, neuer Guard `src/frontend/src/test/guards/linkedCardsHoldNoControls.test.ts`.
- **Klassen-Guard**: zweistufig, weil eine statische Suche Indirektion (`trailing={renderTaskActions(row)}`) übersehen kann:
  - *Laufzeit*: `LinkedCard` prüft nach dem Mount per `ref` `querySelector(NESTED_FOCUSABLE)` und meldet einen Fund in DEV/Test laut (`console.error` mit Row-Key) — Spiegel zu `assignActionCardRole`; Komponententest in `DataTableRowLinks.test.tsx` löst den Pfad aus.
  - *Statisch (Sweep über alle Aufrufer)*: TS-AST-Guard im Stil von `src/frontend/src/test/guards/navigationIsALink.test.ts`. Prädikat: „ein `<DataTable>` mit `getRowHref` enthält in `mobileCardRenderer` kein interaktives JSX-Element (`Button`, `IconButton`, `Fab`, `Checkbox`, `Switch`, `TextField`, `Link`, `a`, `button`, jedes Element mit `onClick`) — auch nicht über eine Ebene lokal deklarierter Funktionen (`renderTaskActions`)". Mit Positiv-Fixture (heutiger Staffelanbau-Renderer) und Negativ-Fixture. Erwarteter Sweep vor dem Fix: genau 2 Treffer; danach 0.
- **Specialist**: `fullstack-developer` (Projekt-Agent; Brief: MUI 9). `frontend-usability-optimizer` optimiert bestehende Oberflächen und baut keine DataTable-API — deshalb nicht.
- **Depends on**: none

### P3 — Per URL geöffneter Staffelplan-Dialog verwirft Eingaben beim Re-Fetch (§3)

- **Problem statement**: siehe Classification — reproduziert.
- **Lösung (Rahmen)**: Der Dialog setzt sich nur zurück, wenn er geöffnet wird oder ein *anderer* Plan kommt: Reset-Effekt an `open` und `plan?.key` statt an die Objektidentität binden (`plan` über einen Ref lesen, damit `react-hooks/exhaustive-deps` ohne Disable sauber bleibt). Alternative an der Seite (`routePlan` je Key einfrieren) behebt nur diesen Aufrufer; der Dialog-Fix macht den Dialog gegen jeden Aufrufer robust. Implementierer entscheidet, Begründung in den PR.
- **Acceptance criteria**:
  1. Der Repro-Test wird als Regressionstest in `src/frontend/src/test/pages/SuccessionPlanListPage.test.tsx` (Block „the address of one plan") übernommen und ist grün; Gegenversuch mit altem Effekt rot.
  2. Wechsel auf einen anderen Plan (`sp-1` → `sp-2`) setzt das Formular weiterhin auf den neuen Plan zurück (Test).
  3. `SuccessionPlanDialog.test.tsx` und die #3250-Tests grün.
- **Touched files**: `src/frontend/src/pages/durchlaeufe/SuccessionPlanDialog.tsx`, ggf. `SuccessionPlanListPage.tsx`, `src/frontend/src/test/pages/SuccessionPlanListPage.test.tsx`, ggf. `src/frontend/src/test/pages/SuccessionPlanDialog.test.tsx`.
- **Klassen-Guard**: Prädikat „eine je Render aus einer Store-Liste per `.find(...)` gesuchte Entität wird als Prop an einen Dialog übergeben, dessen `reset(`-Effekt diese Prop als Abhängigkeit führt". Heute gemessen: 1 Treffer (`SuccessionPlanListPage.tsx:86` → `SuccessionPlanDialog.tsx:168`; Regex-Sweep über `src/pages`, zweiter `.find`-Treffer `PlantInstanceDetailPage.tsx:969` speist keinen Reset-Dialog). Ort: eigener TS-AST-Guard neben `effectDepsAreStablePerRender.test.ts` (dort nur Per-Render-Allokation, nicht Per-Fetch-Identität). Ist der Guard für eine Instanz unverhältnismäßig, ist die Alternative nach `defect-class-guards` eine begründete Notiz im Issue — Entscheidung im `## Class sweep` des PR.
- **Specialist**: `fullstack-developer` (Projekt-Agent).
- **Depends on**: none

### P4 — Verifikation und UI-Review

- **Acceptance criteria**: in `src/frontend`: `npx tsc --noEmit`, `npx eslint`, `npx vitest run` (betroffene Suites + `src/test/guards/`) grün; `frontend-usability-optimizer` hat die mobilen Karten (P2) geprüft; unabhängiger Read-only-Diff-Review mit Head-SHA in `## Findings`.
- **Touched files**: keine (nur Findings).
- **Specialist**: `unit-test-runner` (Projekt-Agent) bzw. `nolte-engineering:quality-gate` (Skill, Scope `fast`); `frontend-usability-optimizer` (Projekt-Agent, Projektregel „Auto UI-Review nach FE-Änderungen"); Diff-Review `nolte-engineering:frontend-code-reviewer`.
- **Depends on**: P2, P3 (und P1 bei Variante B)

## Existing installations / upgrade / rollback

| Package | Upgraded state | Update health gate | What a rollback restores and what it can't | Proving check |
|---|---|---|---|---|
| P1–P4 | not applicable — touches no persisted state, consumer configuration key, invocation name or artifact path (reine Frontend-Darstellung; `module_visibility` wird nur gelesen) | — | — | — |

## Dependency ordering

P2 ; P3 (voneinander unabhängig, sequenziell dispatchen — gemeinsamer Tree) → P4. P1 nur nach Entscheidung, dann vor P4.

## Risks

- **P1 gegen eine Spec mit „nicht reparieren"-Vermerk umsetzen** würde eine dokumentierte Betreiberentscheidung (#3018) still überschreiben — deshalb blockiert.
- **P2 ändert eine Basis-Komponente** (`DataTable`, 24 Aufrufer mit `getRowHref`). Mitigation: Option additiv; ohne `mobileCardActions` unverändertes DOM; volle `DataTable*`-Suites laufen.
- **E2E-Selektoren** auf mobile Aktions-Buttons: `data-testid`s bleiben; vor dem Commit `grep -rn "generate-runs-mobile\|succession-plan-card-delete" tests/ src/`.
- **Node-Version**: `src/frontend/.tool-versions` verlangt nodejs 26.14.0 (lokal nicht installiert); Installation und Messung liefen mit 22.22.3. CI ist maßgeblich.
- Kein sicherheitsrelevanter Pfad.

## Open questions

1. **§1 (blockiert P1):** UI-NFR-005 R-024/R-026 und der Vermerk „Beabsichtigt — nicht reparieren (Review #3018)" verlangen ausdrücklich, dass die vier festen Ziele die Modul-Sichtbarkeit ignorieren; die Diagnose in #3276 widerspricht dieser Spec. **A** — Spec gilt, §1 als by-design begründen (kein Code); **B** — Spec ändern (R-024/R-026 + Vermerk), dann filtern. Bei B: bleibt die Lücke leer (3 Ziele + „Mehr") oder rückt ein Ersatz nach?

## Gate decision (operator, 2026-12-13)

§1 variant A (spec holds, by design, no code); §2 and §3 approved; §4–§6 stay open in the issue (PR uses `Refs #3276`); requirements-elicit override; class `bug`.

## Findings

| Finding | Source | Outcome | Reproduction | Issue |
|---|---|---|---|---|
| §1 contradicts UI-NFR-005 R-024/R-026 | acquire | by design (gate 2026-12-13, variant A) | `spec/ui-nfr/UI-NFR-005_Navigation.md:87,89,99-100` | #3276 |
| CultivarListSection: delete IconButton inside the linked card | class sweep (P2) | fixed directly | guard hit `CultivarListSection.tsx:131`; falsification red | none |
| Task actions 40px on mobile | P2 specialist | fixed directly | `PlantInstanceDetailPage.tsx` ~:1278 `minHeight: 40` | none |
| WateringLogListPage:57 / BotanicalFamilyListPage:82 content links inside the linked card | class sweep (P2) | accepted (marker `data-card-content-link`), named in the closeout | guard hits before marker | none |
| E2E `delete_cultivar_at_index` addresses the mobile button wrongly | P2 specialist | fixed directly (eef8d7339, 8e9dd0cfe) | `tests/e2e/pages/species_detail_page.py:414` | none |
| F-1, F-3, F-6, F-7/8, F-9, F-10, F-13, F-14 + UI review (spacing, task icons, JSDoc) | diff review @ eef8d7339 / UI review | fixed directly (a6daca4d0) | tests red before fix | none |
| F-2 runtime check does not enforce | diff review @ eef8d7339 | dismissed (comment corrected; the static guard enforces) | — | none |
| F-4 stale location backfill / F-11 test wait condition | diff review @ eef8d7339 | fixed directly (d4acd09a7) | 2 failed before fix | none |
| F-5 skipLocationReset sticks | diff review @ eef8d7339 | dismissed (first later change is null→site, the clear branch does not apply) | code reading SuccessionPlanDialog.tsx | none |
| R-1..R-7 (low/nit) | diff review @ d4acd09a7 | open, not reproduced (finding-triage (c)) | asserted | — |
| MobileCard label/value without a space in the link name | P2 specialist | out of scope (a), low; named in the #3276 closeout comment | Testing Library name "…PrioritätMittel" | — |

## Dispatch log

2026-12-13 P1 dropped — gate: variant A (by design, UI-NFR-005 R-024/R-026)
2026-12-13 P2 dispatched to fullstack-developer — efeb28b03; 5 hits, 3 repaired, guard static + runtime, falsified
2026-12-13 P3 dispatched to fullstack-developer — fix + tests verified by the lane (red/green), committed as d759c1c06
2026-12-13 P2 review fixes dispatched to fullstack-developer — a6daca4d0
2026-12-13 P3 review fixes dispatched to fullstack-developer — d4acd09a7
2026-12-13 E2E helper + changelog inline — eef8d7339, 8e9dd0cfe, c4f3cd0c8, 358b3e149
2026-12-13 P4: tsc/eslint/vitest (59 files, 908 tests)/pre-commit green; diff review @ eef8d7339 and @ d4acd09a7 (nolte-engineering:frontend-code-reviewer); UI review (frontend-usability-optimizer)
