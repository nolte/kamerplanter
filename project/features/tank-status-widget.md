---
id: F-54
title: Tank-Übersicht auf dem Dashboard
status: in_progress
roadmap_item: R-22
sprint: 19
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@083ee9665
  findings:
    - kind: overlap
      target: "F-22"
      resolution: proceed
      evidence: "dashboard-model-v3.md:62 acceptance-3: one catalogue fixes module binding and config schema, server 422 for invalid config, FE == BE; F-54 acceptance-4 (422) and acceptance-6 (one availability rule) fix the same two things for tank_status"
      rationale: "F-22 builds the mechanism, F-54 supplies one widget's content (rule, schema). Paragraph in Consistency notes."
    - kind: drift
      target: "spec/req/REQ-042_Modulare-Feature-Sichtbarkeit.md:62"
      resolution: proceed
      evidence: "REQ-045:598 binds tank_status to requiredModule=tanks only; REQ-009 and REQ-045 contain no smart-home rule; the widget-level requiresSmartHome exists only in code (dashboardWidgetCatalog.ts:53-57, :130; useDashboardLayout.ts:73), the backend has no counterpart (dashboard_widget_catalog.py:86, :121)"
      rationale: "Operator decision 2026-12-26: the module Tanks alone decides; acceptance-6 is worded accordingly."
    - kind: drift
      target: "spec/req/REQ-009_Dashboard.md:156"
      resolution: proceed
      evidence: "REQ-009 §1.5 :156 files tank_status under Sensor-Live with 30 s polling, §1.6 :185 puts it into the expert set; REQ-014:1992 expects the widget to show alerts and due maintenance"
      rationale: "acceptance-7 names both sections; alerts are out of scope by operator decision 2026-12-26."
    - kind: drift
      target: "project/features/tank-status-widget.md acceptance-1/-2"
      resolution: proceed
      evidence: "tank_repository.py:386-392 uses the latest state carrying fill_level_percent; both fill fields are optional (tank.py:49-50); a newer litres-only state beside an older percent state would show values of different age"
      rationale: "Criteria now take fill level and the low marking from the latest state carrying percent and show litres with their own time."
    - kind: drift
      target: "src/backend/app/domain/engines/tank_engine.py:493"
      resolution: proceed
      evidence: "Without a log next_due = now (:493-495), days_until = 0, status DUE_SOON (:499-502): a never-performed step is never overdue and its due time moves with every request"
      rationale: "Operator decision 2026-12-26: shown as never performed and counted as conspicuous; the engine changes."
    - kind: prior-art
      target: "F-7"
      resolution: proceed
      evidence: "unify-recurrence-engine.md (ready, sprint 13) moves the next-occurrence computation of tank maintenance (tank_engine.py:492) into the RecurrenceEngine; the hook of acceptance-3 pins next_due/status of that computation"
      rationale: "No shared criterion; F-54 builds on the state F-7 leaves."
    - kind: prior-art
      target: "src/backend/app/data_access/arango/tank_repository.py:368"
      resolution: proceed
      evidence: "count_below_threshold (:368-407) implements the low rule in one tenant-filtered query with the 20 % default (tank.py:35); get_all_due_maintenances (tank_service.py:236-246) yields every active schedule as N+1"
      rationale: "The new read endpoint reuses the rule and should not copy the N+1 shape."
    - kind: prior-art
      target: "src/backend/tests/unit/guards/test_list_routes_are_bounded.py:11"
      resolution: proceed
      evidence: "A new route answering a list must reach get_pagination or be classified in _CLASSIFIED (:11-19); a new repository read over tanks/tank_states must take tenant_key keyword-only without default (test_tenant_scoped_reads_are_derived.py:26-31); the keyed-service-write guard concerns writes only"
      rationale: "Two guards bind the new endpoint; hooks name them."
---

## Description

Das Widget „Tank-Status“ zeigt heute eine einzige Zahl: wie viele Tanks unter
ihrer Füllstand-Schwelle liegen. Welcher Tank das ist, wie voll die anderen
sind und wann der nächste Wasserwechsel ansteht, erfährt man erst auf der
Tank-Seite. Für ein Hydrokultur-Dashboard ist das zu wenig.

Nach dieser Änderung zeigt das Widget jeden Tank des Gartens mit Namen, dem
zuletzt gemessenen Füllstand und dem nächsten fälligen Wartungsschritt. Ein
Tank unter seiner Schwelle und eine überfällige Wartung sind hervorgehoben, ein
Tipp auf die Zeile öffnet den Tank. Wer viele Tanks hat, stellt das Widget auf
„nur auffällige Tanks“. Gibt es noch keinen Tank, führt das Widget zum Anlegen.
Das Widget zeigt nur an; Messwerte erfassen und Wartung abhaken bleiben auf der
Tank-Seite.

Die Hydrokultur-Vorlage (F-53) wird mit diesem Ausbau ausgeliefert
(Betreiberentscheidung 2026-12-26 an Issue #3141).

**Woher die Daten kommen.** Das Widget lädt seine Daten selbst, so wie es
`weather_forecast` tut (`WeatherForecastWidget.tsx:41`, `:45`), und nicht über
die Sammelabfrage des Dashboards: Diese liefert je Widget-Typ einen Ausschnitt
(`dashboard/tenant_router.py:92-112`) und für `tank_status` nur die Zahl
`tanks_low` (`:103-104`); F-24 hat festgelegt, dass jede Widget-Instanz ihre
Daten mit ihren eigenen Einstellungen lädt. Die Tank-API reicht dafür heute
nicht in einem Zug: Die Liste nennt die Schwelle nicht
(`tanks/schemas.py:42-59`), den letzten Messwert gibt es nur je Tank einzeln
(`tanks/tenant_router.py:185-196`), und nur die fällige Wartung kommt für alle
Tanks zusammen (`:66-73`). Festlegung der Planung, widerruflich: Die Tank-API
bekommt einen lesenden Endpunkt, der je Tank des Gartens Name, letzten
Füllstand, „unter Schwelle“ und den nächsten Wartungsschritt in einer Antwort
liefert; die Sammelabfrage des Dashboards bleibt unverändert und behält
`tanks_low` für bestehende Layouts.

**Abhängigkeiten und Reihenfolge.** Nach F-22 (gemeinsamer Katalog mit
Einstellungsschema, eine Regel für die Verfügbarkeit). Vor F-53, das das Widget
in die Hydrokultur-Vorlage setzt.

## Acceptance criteria

- [x] **acceptance-1** Das Widget zeigt die Tanks des aktuellen Gartens – bis zu einer festen Höchstzahl, darüber mit Hinweis und Link zur Tank-Seite – mit Namen und dem zuletzt gemessenen Füllstand in Prozent samt Zeitpunkt der Messung; eine Angabe in Litern steht mit ihrem eigenen Zeitpunkt daneben. Ein Tank ohne Füllstand-Messung zeigt „kein Messwert“; ein Tipp auf den Tank öffnet dessen Seite, und Tanks anderer Gärten erscheinen nie.
- [x] **acceptance-2** Ein Tank, dessen jüngster Messwert mit Prozent-Angabe unter seiner Schwelle liegt, ist als „niedrig“ gekennzeichnet – erkennbar auch ohne Farbe; ein Tank ohne Prozent-Messwert wird nie als niedrig gekennzeichnet.
- [x] **acceptance-3** Je Tank zeigt das Widget den nächsten fälligen Wartungsschritt mit Art und Fälligkeit; Überfälliges ist hervorgehoben, ein noch nie ausgeführter Schritt zeigt „noch nie ausgeführt“ statt eines Termins, und ein Tank ohne Wartungsplan zeigt das statt eines Termins (Betreiberentscheidung 2026-12-26).
- [x] **acceptance-4** Die Einstellung „nur auffällige Tanks“ beschränkt die Anzeige auf Tanks mit niedrigem Füllstand, überfälliger oder noch nie ausgeführter Wartung; sind keine auffällig, sagt das Widget das; zwei Instanzen mit unterschiedlicher Einstellung zeigen jeweils ihre eigene Auswahl, und eine ungültige Einstellung lehnt der Server mit 422 ab.
- [x] **acceptance-5** Das Widget hat einen Lade-, einen Leer- und einen Fehlerzustand: Ohne Tanks führt es zum Anlegen eines Tanks, und ein Ladefehler lässt sich erneut versuchen, ohne dass der Rest des Dashboards betroffen ist.
- [x] **acceptance-6** Mit sichtbarem Modul „Tanks“ wird das Widget angeboten und angezeigt, auch wenn Smart Home ausgeschaltet ist; mit ausgeblendetem Modul nicht (Betreiberentscheidung 2026-12-26).
- [x] **acceptance-7** Die Nutzerdoku (DE + EN) beschreibt die Tank-Übersicht, und REQ-009 beschreibt in §1.5 und §1.6, was `tank_status` zeigt.

## Test hooks

- **acceptance-1** — backend test of the new read endpoint (per tank: name, latest fill reading with `recorded_at`, tenant A never sees tenant B's tanks, a tank without a fill reading yields nulls, litres with their own `recorded_at`, the list is bounded: route reaches `get_pagination` or is classified in `test_list_routes_are_bounded.py`, the repository read takes `*, tenant_key` per `test_tenant_scoped_reads_are_derived.py`) + vitest on the new `TankStatusWidget` (percent, litres, both, "kein Messwert", row link, links inert in edit mode) — `src/backend/tests/integration/test_tank_overview_reads.py`, `src/backend/tests/api/test_tank_overview_api.py`, `src/frontend/src/test/components/dashboard/TankStatusWidget.test.tsx`; `tests/e2e/test_req009_dashboard.py::TestDashboardFromTemplate` (nicht lokal gelaufen)
- **acceptance-2** — backend test: "low" uses the latest state carrying `fill_level_percent` and the tank's `low_threshold_percent`, and agrees with `count_below_threshold` for the same data; vitest: the low marking has a text or icon with an accessible name — `src/backend/tests/integration/test_tank_overview_reads.py::test_low_agrees_with_the_number_of_the_summary`, `src/backend/tests/unit/domain/services/test_tank_overview.py`, `src/frontend/src/test/components/dashboard/TankStatusWidget.test.tsx`
- **acceptance-3** — backend test: next step = the earliest `next_due` over the tank's active schedules, status `overdue` / `due_soon` / `ok`, a schedule without any log → "never performed" with no moving due time (change in `tank_engine.py:493-502`), no schedule → none; to be re-checked against F-7; vitest rendering incl. "kein Wartungsplan" — `src/backend/tests/unit/domain/engines/test_tank_engine.py` (`test_never_performed_has_no_date`, `TestNextStep`), `src/backend/tests/api/test_tank_overview_api.py`, `src/backend/tests/unit/tasks/test_tank_maintenance_idempotency_scope.py`, `src/frontend/src/test/components/dashboard/TankStatusWidget.test.tsx`, `src/frontend/src/test/pages/TankDetailPage.test.tsx`
- **acceptance-4** — vitest: two instances with different settings fetch and show different lists, "nichts auffällig" state, never-performed maintenance counts as conspicuous; contract test on the shared catalogue (config schema of `tank_status` FE == BE); backend 422 for an invalid config — `src/backend/tests/unit/domain/services/test_tank_overview.py`, `src/backend/tests/unit/domain/services/test_user_dashboard_service.py::test_the_tank_widget_takes_its_setting_and_refuses_others`, `src/backend/tests/contracts/test_dashboard_widgets_contract.py`, `src/frontend/src/test/components/dashboard/TankStatusWidget.test.tsx`
- **acceptance-5** — vitest: loading (registered via `usePendingWidget`), empty with link to `/standorte/tanks`, error with retry — `src/frontend/src/test/components/dashboard/TankStatusWidget.test.tsx`
- **acceptance-6** — catalogue contract test (availability rule of `tank_status` FE == BE, no smart-home condition on either side) + vitest: module `tanks` visible and smart home off → widget offered and rendered; module hidden → not available — `src/backend/tests/contracts/test_dashboard_widgets_contract.py`, `src/frontend/src/test/hooks/useDashboardLayout.test.tsx`, `src/frontend/src/test/pages/DashboardSettingsTab.test.tsx`
- **acceptance-7** — `mkdocs build --strict`; spec diff review of REQ-009 §1.5 (`:156`, class "Sensor-Live", 30 s) and §1.6 (`:185`) — REQ-009 v2.6 (§1.5, §1.6, §1.9), REQ-014 v1.10, `docs/{de,en}/user-guide/dashboard.md`; `mkdocs build --strict` läuft in der CI

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test). **Verdikt: nichts blockiert `ready`.** Eine Überschneidung:

**Umsetzung 2026-12-31, eigene Lesart gegen den Stand nach R-21 (kein Agenten-Review).** Was vom Plan abweicht oder offen war:

- F-22 bis F-24 sind gebaut. Das Widget nutzt deren Bausteine (`DataWidgetShell`, `useWidgetData`) und braucht keine eigenen Zustände.
- Der Lesezugriff heißt `GET …/tanks/overview` und liest alles in **einer** Abfrage; „auffällig“, Reihenfolge und Grenze (10) rechnet der Service. Die Antwort nennt auch die Zahl aller Tanks, damit „kein Tank“ und „nichts auffällig“ unterscheidbar sind. Auffällige Tanks stehen vorn.
- Dringendster Schritt: überfällig, dann „noch nie ausgeführt“, dann der früheste Termin. Der Testhaken nannte nur den frühesten Termin; ein Schritt ohne Termin hat darin keinen Platz.
- `next_due` und `days_until` in `…/maintenance/due` können jetzt `null` sein. Leser des Werts sind die zwei Tank-Routen und die Tank-Seite. Die Aufgabenautomatik rechnet selbst und legt weiterhin **eine** Aufgabe an, fällig am Tag der Anlage; Kalender, Benachrichtigungen, Home Assistant und MCP lesen den Wert nicht.
- Kein Widget hängt mehr an Smart Home. Die Regel (#587) bleibt im Katalog für kommende Sensor-Widgets; ihre Tests setzen das Merkmal selbst.
- REQ-009 §1.5 nannte für `tank_status` einen Takt von 30 s. Den gibt es im Code für keines der selbst ladenden Widgets; die Spec sagt das jetzt.
- Tank-Links führen auch dann zur Tank-Seite, wenn die Stufe das Modul verbirgt; `ModuleGuard` zeigt dort den Weg zum Einblenden.

**Überlappung mit F-22 `acceptance-3` (proceed).** F-22 baut den gemeinsamen Katalog, der je Widget Modul-Bindung und Einstellungsschema trägt, und die Prüfung, die ungültige Einstellungen mit 422 ablehnt. F-54 legt für genau ein Widget fest, was in diesem Katalog steht: die Regel für die Verfügbarkeit von `tank_status` und das Schema der Einstellung „nur auffällige Tanks“. Die 422 in `acceptance-4` ist die Prüfung aus F-22, angewandt auf dieses Schema; F-54 baut sie nicht ein zweites Mal. Die Features bleiben getrennt, weil F-22 zu R-21 (Sprint 9, MVP) gehört und ohne Tank-Ausbau vollständig ist. Ein Zusammenlegen wäre schlechter: F-22 ist `ready` und eingeplant, sein Umfang wüchse um ein Widget außerhalb des MVP. F-54 setzt auf dem Stand auf, den F-22 hinterlässt, und darf dessen Regel nicht für andere Widgets ändern.

**Betreiberentscheidungen 2026-12-26 (zweite Runde, Issue #3141).** (1) Die Tank-Übersicht ist mit dem Modul „Tanks“ allein verfügbar, ohne Smart Home; die Sperre am Widget gab es nur im Code (#587), nicht in REQ-045 (`:598`). (2) Eine noch nie ausgeführte Wartung zeigt „noch nie ausgeführt“ und gilt als auffällig; heute rechnet `tank_engine.py:493-502` sie als „bald fällig“ mit einem Termin, der bei jedem Abruf mitwandert. Das ändert die Engine. (3) Tank-Alarme, die REQ-014 (`:1992`) fürs Dashboard nennt, sind nicht Teil dieses Features; Folgepunkt.

**Welcher Messwert gilt.** Füllstand und „niedrig“ kommen aus demselben Messwert: dem jüngsten, der eine Prozent-Angabe trägt. So stimmt das Widget mit `count_below_threshold` überein. Litern stehen mit eigenem Zeitpunkt daneben, weil beide Felder optional sind und ein neuerer Messwert nur Liter tragen kann.

**Prüftests für den neuen Endpunkt.** `test_list_routes_are_bounded.py:11-19` (Listen-Route braucht Paginierung oder eine Einstufung; `/tanks/maintenance/due` steht dort als „computed“) und `test_tenant_scoped_reads_are_derived.py:26-31` (`tenant_key` nur als Schlüsselwort, ohne Standard). Der Prüftest für Schreibpfade greift nicht. Nicht zu kopieren ist das Muster der vorhandenen Lesewege, die den Mandanten im Router prüfen und im Service ohne `tenant_key` laden (`tank_service.py:188-190`, `:220-221`), und die N+1-Form von `get_all_due_maintenances` (`:236-246`).

**Bezug zu F-7.** F-7 (Sprint 13) verlegt die Berechnung des nächsten Wartungstermins in die `RecurrenceEngine`. Der Test zu `acceptance-3` pinnt Termin und Status dieser Berechnung und ist gegen den Stand nach F-7 zu schreiben.

**Vom Lauf nicht geprüft.** `spec/style-guides/FRONTEND.md`; REQ-014 und REQ-042 außerhalb der Trefferzeilen; der light-Modus; ob ein Sweep über Router-Gates neue GET-Routen registriert sehen will; die Tank-Seiten im Frontend.

**Gelesen bei der Planung (2026-12-26, kein Testlauf).**

- `tank_status` läuft auf `GenericWidget` (`widgetRegistry.ts:57`) und bekommt nur `{"tanks_low": …}` (`dashboard/tenant_router.py:103-104`), gezählt in `TankRepository.count_below_threshold` (`tank_repository.py:368`) über `DashboardService._tank_low_count` (`dashboard_service.py:178-186`).
- „Niedrig“ ist dort: der jüngste Messwert, der `fill_level_percent` trägt, liegt unter `low_threshold_percent` des Tanks, Standard 20 %; ein Tank ohne solchen Messwert zählt nie (`tank_repository.py:368-407`). `acceptance-2` übernimmt genau diese Regel.
- `GET /{key}/states/latest` liefert dagegen den jüngsten Messwert überhaupt (`tank_repository.py:173-185`), der keinen Füllstand tragen muss (`tank.py:49-50`, beide Felder optional). Das Widget braucht den jüngsten Messwert mit Füllstand, sonst widerspricht es der Zählung.
- Die Schwelle `low_threshold_percent` steht am Modell (`tank.py:35`), aber weder in `TankResponse` noch in `TankCreate`/`TankUpdate` (`tanks/schemas.py:8-59`). Über die API angelegte Tanks haben also 20 %.
- `GET /maintenance/due` liefert trotz des Namens jeden aktiven Wartungsplan aller Tanks mit `next_due`, `days_until` und `status` (`ok`, `due_soon`, `overdue`); ein nie ausgeführter Schritt gilt als jetzt fällig (`tank_service.py:220-246`, `tank_engine.py:479-513`, `schemas.py:169-177`).
- Alle lesenden Tank-Routen hängen an `get_current_tenant` (`tanks/tenant_router.py:66-96`, `:185-196`); jedes Mitglied darf lesen. Schreiben braucht eine Berechtigung (`:102`, `:163`); das Widget schreibt nicht.
- Messwerte lassen sich von Hand erfassen: `POST /{key}/states` (`:159-169`), `source` Standard `manual` (`schemas.py:74`). Ein Tank hat also auch ohne Smart Home einen Füllstand.
- Im Frontend hängt `tank_status` an Modul `tanks` und an `smart_home_enabled` (`dashboardWidgetCatalog.ts:130`, `useDashboardLayout.ts:68-76`), im Backend nur am Modul (`dashboard_widget_catalog.py:86`). Das Modul `tanks` selbst hängt nicht an Smart Home (`moduleCatalog.ts:142`); es ist ab der Stufe „Experte“ sichtbar.
- Tank-Seiten: `/standorte/tanks` und `/standorte/tanks/:key` (`AppRoutes.tsx:738`, `:746`).

**Beim Lauf zu erwarten.** Überlappung mit F-22 `acceptance-3` (ein Katalog, eine Regel für die Verfügbarkeit): F-54 legt für ein Widget die Regel und das Einstellungsschema fest, F-22 baut den Katalog, der beides trägt. Zeilen-Links im Widget brauchen einen Eintrag in `SELF_NAVIGATING_KEYS` (`WidgetFrame.tsx:41`), weil `tank_status` heute als Ganzes verlinkt ist (`dashboardWidgetCatalog.ts:130`); dieselbe Entwurfsarbeit nennt F-24 für seine Widgets.

**Nicht festgestellt.** Ob REQ-014 oder REQ-009 den Inhalt von `tank_status` genauer vorgeben als die Nennung in REQ-009 (`:156`, `:185`, `:1367`); ob die Tank-Seite ein Anlegen für Nutzer ohne Schreibrecht verbirgt; wie viele Tanks ein Garten üblicherweise hat (Länge der Liste im Widget).

## Risks

- **Fundament nicht gebaut.** Der gemeinsame Katalog und das Einstellungsschema kommen aus F-22 (`ready`, Sprint 9, nicht gebaut). Der Konsistenzlauf ist nach dem Abschluss von Sprint 9 zu wiederholen.
- **„Experte“ als Hürde.** Das Modul „Tanks“ ist nach dem heutigen Frontend erst ab der Stufe „Experte“ sichtbar. Außerhalb einer Vorlage bleibt das so. Aus der Hydrokultur-Vorlage bekommt auch ein Einsteiger das Widget (Betreiberentscheidung 2026-12-26, F-53 `acceptance-4`). Bei unbekannter Stufe ist alles sichtbar (`useExpertiseLevel.ts:33-34`).
- **Schwelle nicht einstellbar.** Alle über die API angelegten Tanks gelten unter 20 % als niedrig. Das Widget macht die Schwelle sichtbar wirksam, ohne dass man sie ändern kann.
- **Engine-Änderung.** „Noch nie ausgeführt“ ändert `tank_engine.py` und damit, was `GET /maintenance/due` und die Tank-Seite für solche Schritte zeigen.
- **Neuer Endpunkt.** Der lesende Endpunkt ist eine Festlegung der Planung. Die Alternative – eine Liste plus je Tank ein Aufruf – braucht keinen neuen Endpunkt, kennt aber die Schwelle nicht und wächst mit der Zahl der Tanks.
- **Kein MVP.** R-22 ist `mvp: false`; das Feature kann nicht nach `in_progress` gehen, solange `project/mission.md` nicht `mvp_status: stabilised` führt.

## Open questions

1. **Beantwortet (Betreiberentscheidung 2026-12-26):** Die Tank-Übersicht ist mit dem Modul „Tanks“ allein verfügbar; Smart Home ist keine Bedingung.
2. **Soll die Schwelle je Tank einstellbar werden?** Nicht Teil dieses Features. Empfehlung: eigenes Issue, wenn gewünscht. Nicht blockierend.
3. **Beantwortet (Betreiberentscheidung 2026-12-26):** „Auffällig“ heißt Füllstand niedrig, Wartung überfällig oder noch nie ausgeführt. Eine bald fällige Wartung (`due_soon`) zählt nicht dazu.
4. **Folgepunkt:** Tank-Alarme im Widget (REQ-014 `:1992`) sind nicht Teil dieses Features.

## References

- Issue #3141, Roadmap-Eintrag R-22
- `project/requirements/dashboard-templates.md` (R12, R19)
- Betreiberentscheidungen 2026-12-26 an Issue #3141 (Tank-Widget ausbauen; zweite Runde: ohne Smart Home, nie ausgeführte Wartung, keine Alarme)
- Nach F-22 (Sprint 9); vor F-53
