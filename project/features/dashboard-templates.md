---
id: F-53
title: Dashboard aus Vorlage anlegen
status: in_progress
roadmap_item: R-22
sprint: 19
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-2
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@083ee9665
  findings:
    - kind: overlap
      target: "F-23"
      resolution: proceed
      evidence: "dashboard-and-view-management.md:59 acceptance-4 (ready, unbuilt): a new dashboard starts empty or as a copy of the level default; F-53 acceptance-1 adds a third start to the same dialog; acceptance-5 reuses F-23 acceptance-3 (:58), acceptance-6 repeats F-23 acceptance-7 (:62) for the new control"
      rationale: "Extension of an unbuilt ready criterion without touching its wording. Paragraph in Consistency notes."
    - kind: overlap
      target: "F-22"
      resolution: proceed
      evidence: "dashboard-model-v3.md:62 acceptance-3 (shared catalogue with sizes, module binding, config schema) and :65 acceptance-6 (REQ-045 v2); F-53 puts the template definitions into that catalogue and edits REQ-045 again; the catalogue has no attribute for a data source"
      rationale: "Shared artefacts, non-redundant work; the attribute is F-53 work. Paragraph in Consistency notes."
    - kind: drift
      target: "spec/req/REQ-042_Modulare-Feature-Sichtbarkeit.md:62"
      resolution: proceed
      evidence: "REQ-042:62-69, :298 make the experience level part of widget visibility; the frontend follows (useModuleVisibility.ts:41, useDashboardLayout.ts:74), the backend only evaluates DISABLED (dashboard_widget_catalog.py:121); overwintering and ai from intermediate, tanks from expert (moduleCatalog.ts:165, :197, :142)"
      rationale: "Operator decision 2026-12-26: widgets of a chosen template appear regardless of the level; REQ-042 is changed by this feature."
    - kind: drift
      target: "F-54"
      resolution: proceed
      evidence: "tank_status is the only smart-home-gated widget (dashboardWidgetCatalog.ts:130) and the only one in a template"
      rationale: "Operator decision 2026-12-26 removes the smart-home condition (F-54 acceptance-6); the clause is dropped from acceptance-4."
    - kind: drift
      target: "F-24"
      resolution: revisit-after closure of sprint 9
      evidence: "actionable-care-widgets.md:61-63 name the setting dimensions but no keys, defaults or enum values; no preset can be validated before F-22/F-24 exist; presets without a site filter need 'no location' to be a valid config"
    - kind: drift
      target: "spec/req/REQ-045_Individualisierbares-Dashboard.md:54"
      resolution: proceed
      evidence: "REQ-045 §1.1 :54 one dashboard per user, :58 several dashboards = phase 2; no templates"
      rationale: "Rewritten by F-22 acceptance-6 first; F-53 acceptance-7 follows."
    - kind: prior-art
      target: "src/frontend/src/config/dashboardWidgetCatalog.ts:187"
      resolution: proceed
      evidence: "resolveDefaultLayout packs keys into lg placements only, md/sm are derived client-side (:180-183, :211); unavailable keys are filtered through availableKeys (:189)"
      rationale: "The hook of acceptance-3 checks lg only; availableKeys is the pattern for leaving a widget out."
    - kind: prior-art
      target: "src/backend/app/domain/services/dashboard_widget_catalog.py:103"
      resolution: proceed
      evidence: "resolve_widget_catalog returns available + unavailable_reason per widget (:103-128; route dashboard/tenant_router.py:60-86); daily_tip is unavailable in light mode (:125)"
      rationale: "Source for which widgets are missing and why."
---

## Description

Wer ein neues Dashboard anlegt, beginnt nach R-21 entweder leer oder mit dem
Standard der eigenen Erfahrungsstufe. Für einen bestimmten Zweck – die
Zimmerpflanzen, den Balkon, die Hydrokultur – muss man sich die passenden
Widgets selbst zusammensuchen und einstellen.

Nach dieser Änderung bietet der Dialog zum Anlegen fünf Vorlagen an:
Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus und Hydrokultur. Wer eine
wählt, bekommt sofort ein Dashboard mit einer Ansicht und den passenden,
voreingestellten Widgets. Es ist ein eigenes Dashboard wie jedes andere: Man
kann es umbenennen, umbauen und löschen. Eine Vorlage enthält nur Widgets, die
echte Daten zeigen. Kann jemand ein Widget der Vorlage nicht sehen, weil das
zugehörige Modul ausdrücklich ausgeblendet ist oder kein KI-Anbieter
eingerichtet ist, wird es weggelassen, und der Dialog sagt vorher, welche Widgets
fehlen und warum.

**Zusammensetzung der Vorlagen.** Reihenfolge wie aufgeführt, ohne
Standortfilter (Betreiberentscheidung 2026-12-26). Die Voreinstellungen in
Klammern sind Einstellungen aus F-24. Die Zusammensetzung ist ein Vorschlag der
Planung, widerruflich.

| Vorlage | Widgets |
|---|---|
| Zimmerpflanzen | `care_reminders` (7 Tage), `plant_grid`, `active_plants_summary` (nach Standort), `tasks_today`, `daily_tip` |
| Balkon | `weather_forecast`, `care_reminders` (3 Tage, Gießen), `winter_protection`, `plant_grid`, `tasks_today` |
| Gemüsegarten | `tasks_today` (mit Überfälligem), `weather_forecast`, `active_plants_summary` (nach Phase), `plant_grid`, `care_reminders` (7 Tage), `winter_protection` |
| Gewächshaus | `active_plants_summary` (nach Phase), `plant_grid`, `care_reminders` (3 Tage), `tasks_today`, `weather_forecast`, `winter_protection` |
| Hydrokultur | `tank_status` (ausgebaut, F-54), `tasks_today`, `care_reminders` (7 Tage, Düngen), `active_plants_summary` (nach Phase), `plant_grid` |

**Schwäche.** Gemüsegarten und Gewächshaus bestehen aus denselben sechs
Widgets und unterscheiden sich nur in Reihenfolge und Voreinstellungen. Das
bleibt so, bis die Widgets für Ernte, Pflanzenschutz und Phasen Daten zeigen;
heute zeigen sie „In Vorbereitung“ und dürfen deshalb in keiner Vorlage stehen.

**Festlegungen der Planung, widerruflich.** Die Vorlage wird kopiert; es gibt
keine bleibende Verbindung, und das Dashboard trägt keinen Verweis auf sie.
Eine Vorlage legt ein Dashboard mit einer Ansicht an. Vorlagen sind im Code
definiert und im gemeinsamen Katalog aus F-22 versioniert – keine Collection,
keine Migration, keine garteneigenen Vorlagen. Es gibt je Vorlage eine Fassung
für alle Erfahrungsstufen. Vorlagen stehen auch im anonymen light-Modus zur
Verfügung. Der Startname ist der Name der Vorlage in der Sprache der
Oberfläche. Eine Vorlage lässt sich nicht auf ein bestehendes Dashboard
anwenden.

**Abhängigkeiten und Reihenfolge.** Nach F-22 (Modell, gemeinsamer Katalog,
Einstellungsschema), F-23 (Anlegen-Dialog, Grenze von 10 Dashboards) und F-24
(Einstellungen der Pflege-Widgets) aus Sprint 9 und nach F-54 (Tank-Übersicht)
aus demselben Sprint. Der Plan beruht auf F-22 bis F-24, wie sie beschrieben
sind; sie sind nicht gebaut (Betreiberentscheidung 2026-12-26: Anpassung nach
der Lieferung von R-21 ist vorgesehen).

## Acceptance criteria

- [x] **acceptance-1** Der Dialog zum Anlegen eines Dashboards bietet neben „leer“ und „Standard der Erfahrungsstufe“ die fünf Vorlagen Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus und Hydrokultur an, jede mit Name und kurzer Beschreibung, auf Deutsch und Englisch.
- [x] **acceptance-2** Wer eine Vorlage wählt, erhält ein eigenes Dashboard mit einer Ansicht und den Widgets der Vorlage; es lässt sich wie jedes andere umbenennen, bearbeiten und löschen, und eine spätere Änderung der Vorlage verändert es nicht.
- [x] **acceptance-3** Jede Vorlage enthält nur Widgets, die der Katalog als „zeigt Daten“ führt; kein Widget eines aus einer Vorlage angelegten Dashboards zeigt „In Vorbereitung“.
- [x] **acceptance-4** Die Widgets einer Vorlage erscheinen unabhängig von der Erfahrungsstufe. Ein Widget, das für den Nutzer nicht verfügbar ist (Modul ausdrücklich ausgeblendet, kein KI-Anbieter), wird beim Anlegen weggelassen, und der Dialog nennt vor dem Anlegen, welche Widgets fehlen und warum; ein verfügbares Widget ohne Daten (kein Standort für das Wetter, kein Tank) bleibt Teil des Dashboards, und sein Leerzustand führt zur Einrichtung (Betreiberentscheidungen 2026-12-26).
- [x] **acceptance-5** Hat der Nutzer im Garten schon 10 Dashboards, lässt sich auch aus einer Vorlage keines anlegen; es erscheint dieselbe Meldung wie beim Anlegen eines leeren Dashboards.
- [x] **acceptance-6** Die Auswahl der Vorlage ist per Tastatur bedienbar, hat Touch-Ziele von mindestens 48 px, und unter 600 px Breite lässt sich eine Vorlage ohne horizontales Scrollen auswählen und das Dashboard anlegen.
- [x] **acceptance-7** Die Nutzerdoku (DE + EN) beschreibt die Vorlagen, REQ-045 nennt Vorlagen als Fähigkeit des Dashboards, und REQ-042 hält fest, dass Widgets einer gewählten Vorlage unabhängig von der Erfahrungsstufe erscheinen.

## Test hooks

- **acceptance-1** — vitest on the create dialog of F-23: three kinds of start, five templates with name and description; i18n key parity DE/EN for the template names and descriptions — `src/frontend/src/test/contracts/dashboardTemplates.contract.test.tsx`, `src/frontend/src/test/pages/DashboardPageTemplates.test.tsx`
- **acceptance-2** — vitest: choosing a template creates one dashboard with one view and the template's widgets, which can be renamed, edited and deleted; unit test: a changed template definition leaves a stored dashboard unchanged, and the stored dashboard carries no template reference — `src/frontend/src/test/pages/DashboardPageTemplates.test.tsx`; Umbenennen und Löschen `src/frontend/src/test/pages/DashboardPageManage.test.tsx`; `tests/e2e/test_req009_dashboard.py::TestDashboardFromTemplate` (nicht lokal gelaufen)
- **acceptance-3** — contract test on the shared catalogue of F-22: every template widget key is a catalogue key carrying the new attribute "shows data" (added to the catalogue by this feature), every preset is valid against the widget's config schema (incl. "no location"), and the `lg` placements do not overlap and stay within each widget's min/max size and the column count (`md`/`sm` are derived client-side, `dashboardWidgetCatalog.ts:180-183`); vitest: none of the five rendered templates shows the `comingSoon` chip — `src/backend/tests/contracts/test_dashboard_templates_contract.py`, `src/frontend/src/test/contracts/dashboardTemplates.contract.test.tsx`
- **acceptance-4** — vitest: at experience level beginner every template yields all its widgets (incl. `winter_protection`, `daily_tip` with a provider, `tank_status`); with an explicitly hidden module and in light mode (no AI provider) the widget is left out and the dialog lists it with its reason before creation; catalogue contract test that FE and BE apply the same rule to template widgets; with no site the weather widget stays and shows its setup hint; with no tank `tank_status` stays and shows its empty state (F-54 `acceptance-5`) — dieselben Contract-Tests über `src/frontend/src/contracts/dashboard-template-availability.json`, `src/backend/tests/api/test_dashboard_widget_catalog.py`, `src/backend/tests/unit/domain/services/test_user_dashboard_service.py`, `src/frontend/src/test/pages/DashboardPageTemplates.test.tsx`
- **acceptance-5** — backend limit test of F-23 extended to the template path (11th dashboard → 422) + vitest: same message as for a blank dashboard — `src/backend/tests/api/test_dashboards_api.py::test_the_limits_have_codes_of_their_own`, `src/frontend/src/test/pages/DashboardPageTemplates.test.tsx`
- **acceptance-6** — axe/a11y checks + keyboard-only path through the dialog; vitest at 599 px via `resizeViewport`; E2E `tests/e2e/test_req009_dashboard.py` extended by "create from template" — `src/frontend/src/test/pages/DashboardPageTemplates.test.tsx` (Tastatur, 599 px, axe); `tests/e2e/test_req009_dashboard.py::TestDashboardFromTemplate` (48 px, kein waagerechtes Scrollen bei 390 px; nicht lokal gelaufen)
- **acceptance-7** — `mkdocs build --strict`; spec diff review of REQ-045 and REQ-042 (`:62-69`, `:298`) — REQ-045 v2.4 (§3.11), REQ-042 v1.7 (§ 1.1), `docs/{de,en}/user-guide/dashboard-personalization.md`; `mkdocs build --strict` läuft in der CI

## Consistency notes

**Konsistenzlauf 2026-12-26** (`feature-consistency-reviewer`, nur lesend, kein Test). **Verdikt: nichts blockiert `ready`.** Zwei Überschneidungen, beide `proceed`. Der Lauf ist nach dem Abschluss von Sprint 9 zu wiederholen, weil F-22 bis F-24 nicht gebaut sind und keine Voreinstellung der Tabelle sich vorher gegen ein Schema prüfen lässt (F-24 nennt Dimensionen, aber keine Schlüssel, Standards oder Werte).

**Betreiberentscheidungen 2026-12-26 (zweite Runde, Issue #3141).** (1) Widgets einer bewusst gewählten Vorlage erscheinen unabhängig von der Erfahrungsstufe; weggelassen wird nur, was ausdrücklich ausgeblendet ist oder wofür der KI-Anbieter fehlt. Das ändert REQ-042 (`:62-69`, `:298`), wo die Stufe heute Teil der Widget-Sichtbarkeit ist; die Änderung trägt dieses Feature bei der Umsetzung (`acceptance-7`). (2) Die Tank-Übersicht braucht kein Smart Home (F-54 `acceptance-6`); damit hängt kein Vorlagen-Widget mehr an Smart Home, und der Grund ist aus `acceptance-4` gestrichen.

**Umsetzung 2026-12-31, eigene Lesart gegen den Stand nach R-21 (kein Agenten-Review).** Was vom Plan abweicht oder offen war:

- Die Vorlagen stehen in `contracts/dashboard-templates.json`, einer eigenen Datei des gemeinsamen Katalogs. Das Startpaket ist fast am Budget, und diese Datei lädt erst der Dialog. Aufgelöst wird die Vorlage im Browser, auch im full-Modus; der Server bekommt ein gewöhnliches Layout. Eine Kopie im Backend gibt es nicht, sein Contract-Test liest die Datei.
- „Unabhängig von der Stufe“ steht als `shown_at_every_level` an der Widget-Instanz. Die Stufe für alle gespeicherten Dashboards fallen zu lassen, hätte vorhandene Kopien des Standards verändert. Ein von Hand hinzugefügtes Widget folgt weiter der Stufe.
- Im full-Modus galt `daily_tip` als verfügbar, auch wenn die Installation oder der Garten KI ausgeschaltet hat; sein Platz blieb leer. Der Katalog-Endpunkt nennt dafür jetzt `dashboard.gate.aiOff`. Das gilt für jedes Dashboard, nicht nur für Vorlagen.
- `winter_protection` hat in vier Spalten (Balkon) und über die ganze Breite (Gemüsegarten, Gewächshaus) eine eigene Größe, damit keine Lücken entstehen. Fehlt ein Widget, rücken die übrigen auf.
- `next_calendar_events` zeigt Daten, wiederholt aber die Aufgaben; es steht in keiner Vorlage. Seit #3481 gehört `plant_grid` auch zum Standard, die Vorlagen bleiben wie geplant.
- F-23 bietet dieselbe Startauswahl für Ansichten. Vorlagen gibt es nur beim Anlegen eines Dashboards.

**Überlappung mit F-22 `acceptance-3` und `acceptance-6` (proceed).** F-22 baut den gemeinsamen Katalog (Größen, Modul-Bindung, Einstellungsschema) und schreibt REQ-045 auf v2 um. F-53 legt die Vorlagen als weitere Einträge in denselben Katalog, prüft ihre Voreinstellungen gegen dessen Schema und ergänzt REQ-045 danach um die Fähigkeit „Vorlagen“. Keines der Features baut, was das andere beschreibt: F-22 kennt keine Vorlagen, F-53 kein Modell. Neu gegenüber F-22 ist ein Merkmal „zeigt Daten“, das der Katalog heute nicht trägt; es gehört zu F-53. Die Features bleiben getrennt, weil F-22 das Fundament von R-21 ist. F-53 ändert REQ-045 auf dem Stand, den F-22 hinterlässt, und darf dessen Text nicht zurücksetzen.

**Überlappung mit F-23 `acceptance-4` (proceed).** F-23 ist
`ready` und nicht gebaut; sein Kriterium lautet „Ein neues Dashboard beginnt
leer oder als Kopie des Standards der eigenen Erfahrungsstufe.“ F-53 fügt dem
Dialog eine dritte Möglichkeit hinzu. Das ist eine Erweiterung, keine Änderung
an F-23: F-23 bleibt mit zwei Möglichkeiten vollständig und abnehmbar, und sein
Wortlaut wird nicht angefasst. Die Features bleiben getrennt, weil R-21 ohne
Vorlagen ausgeliefert wird (Betreiberentscheidungen 2026-11-17 und 2026-11-27)
und R-22 außerhalb des MVP liegt. F-53 verwendet die Grenze von 10 Dashboards samt
Meldung (F-23 `acceptance-3`) und die Bedienregeln (F-23 `acceptance-7`)
wieder, ohne sie neu zu bauen. Das Risiko liegt im Vollzug: Baut F-23 den
Dialog als feste Zweier-Auswahl, muss F-53 ihn umbauen.

**Gelesen bei der Planung (2026-12-26, kein Testlauf).** Welche Widgets Daten
haben und welche „In Vorbereitung“ zeigen: `widgetRegistry.ts:42-60`,
`dashboard/tenant_router.py:92-112`, `GenericWidget.tsx:316-342`. Der
Wetter-Leerzustand führt zu den Standorten (`WeatherForecastWidget.tsx:116-120`).
Die Verfügbarkeit je Nutzer rechnen Frontend und Backend heute verschieden
(`useDashboardLayout.ts:68-76`, `dashboard_widget_catalog.py:121-126`); die
Gründe, die der Dialog nennt, gibt es als Schlüssel schon im Backend
(`dashboard.gate.moduleHidden`, `.lightMode`, `.aiDisabled`, `:26-28`); die
Quelle dafür ist `resolve_widget_catalog` (`:103-128`).

**Vom Lauf nicht geprüft.** `spec/style-guides/FRONTEND.md`; der light-Modus (ob der
Katalog-Endpunkt dort erreichbar ist und wie die lokale Ablage Vorlagen
auflöst); REQ-045 §3.8.

**Nicht festgestellt.** Ob F-23 den Anlegen-Dialog unter 600 px anbietet (F-23
schließt dort nur das Hinzufügen von Widgets aus); ob Dashboard-Namen eindeutig
sein müssen (zwei Dashboards aus derselben Vorlage hießen gleich); wie die
Anlege-Schnittstelle aus F-22 aussieht und ob die Vorlage in der Oberfläche
oder auf dem Server aufgelöst wird. Für den anonymen light-Modus muss die
Oberfläche die Vorlage ohne Server auflösen können.

## Risks

- **Fundament nicht gebaut.** Dialog, Modell, Katalog und die Einstellungen der Pflege-Widgets existieren nur als Beschreibung (F-22 bis F-24). Der Konsistenzlauf ist nach dem Abschluss von Sprint 9 zu wiederholen.
- **Die Stufe gilt heute im Frontend, nicht im Backend.** Nach heutigem Frontend bekäme ein Einsteiger aus „Balkon“, „Gemüsegarten“ und „Gewächshaus“ kein `winter_protection`, aus „Zimmerpflanzen“ kein `daily_tip` und aus „Hydrokultur“ keine Tank-Übersicht (`useModuleVisibility.ts:38-41`, `moduleCatalog.ts:142`, `:165`, `:197`); das Backend rechnet die Stufe nicht ein (`dashboard_widget_catalog.py:121`). Die Betreiberentscheidung vom 2026-12-26 hebt das für Vorlagen auf. F-22 `acceptance-3` verlangt nur Gleichheit von Frontend und Backend und legt die Regel nicht fest; dieses Feature muss sie für Vorlagen-Widgets in beiden Katalogen setzen. Außerdem binden beide Seiten `winter_protection` und `care_reminders` an verschiedene Module (Frontend `overwintering`/`tasks`, Backend `care`, das es im Frontend nicht gibt).
- **Änderung an REQ-042.** Die Regel „Vorlagen-Widgets unabhängig von der Stufe“ ist eine Spec-Änderung an einer Stelle, die auch den Einsteiger-Standard betrifft; dort bleibt die Stufe wirksam.
- **Zwei Vorlagen, ein Inhalt.** Gemüsegarten und Gewächshaus unterscheiden sich nur in Reihenfolge und Voreinstellungen.
- **Zweite Änderung an REQ-045.** F-22 `acceptance-6` schreibt REQ-045 auf v2 um; `acceptance-7` ändert die Spec danach ein weiteres Mal und darf erst auf dem Stand von F-22 aufsetzen.
- **Zusammensetzung und Festlegungen nicht bestätigt.** Der Betreiber hat Ort, Weglassen-und-Nennen, Standortfilter und den Tank-Ausbau entschieden; die Tabelle der Widgets und die Festlegungen der Planung hat er nicht im Einzelnen gesehen.
- **Kein MVP.** R-22 ist `mvp: false`; das Feature kann nicht nach `in_progress` gehen, solange `project/mission.md` nicht `mvp_status: stabilised` führt.

## Open questions

1. **Hinweis mit Weg zum Einschalten?** Die Entscheidung vom 2026-12-26 verlangt, dass der Dialog fehlende Widgets und den Grund nennt. Soll er zusätzlich dorthin verlinken, wo sich das ändern lässt (Module, KI-Anbieter)? Empfehlung der Planung: ja, als Link im Hinweis, ohne etwas selbst einzuschalten. In keinem Kriterium enthalten.
   **Stand 2026-12-31:** nicht gebaut; der Dialog nennt Widget und Grund, die Nutzerdoku den Weg. Ein Link verließe den Dialog und verwürfe die Eingabe.
2. **Gleicher Name bei zweitem Anlegen.** Wer zweimal „Balkon“ wählt, hätte zwei Dashboards mit demselben Namen. Empfehlung: wie F-23 es beim Duplizieren hält; dort nicht festgelegt.
   **Gelöst 2026-12-31:** Der vorgeschlagene Name bekommt die nächste freie Zahl („Balkon 2“); doppelte Namen bleiben erlaubt.

## References

- Issue #3141, Roadmap-Eintrag R-22; Epic #2502 Workstream 6
- `project/requirements/dashboard-templates.md` (R1–R11, R13–R19)
- Betreiberentscheidungen 2026-12-26 an Issue #3141 (erste und zweite Runde)
- Nach F-22, F-23, F-24 (Sprint 9) und F-54
