# Requirements — Thematische Dashboard-Vorlagen (#3141, R-22)

<!--
Aufbau nach spec/project/requirements-elicitation/ und nach dem Muster von
project/requirements/multi-dashboard.md.

Kein Interview: Dieses Artefakt entstand am 2026-12-26 NICHT aus einem
Trichter-Interview mit Rückspiegelung. Der Betreiber hat am 2026-12-26 die
Detailplanung angeordnet und vier Fragen durch Auswahl einer vorgeschlagenen
Option beantwortet (Kommentare an Issue #3141). Alles Übrige sind Festlegungen
der Planung, widerruflich, und als `assumed` geführt. Eine Rückspiegelung des
Gesamtbilds (teach-back) hat nicht stattgefunden.

`c_d` ist ein Unsicherheits-Proxy, keine kalibrierte Wahrscheinlichkeit. Die
Werte sind hier aus der Beleglage geschätzt (Betreiberantwort, Epic-Text, Code),
nicht aus einem Selbstkonsistenz-Lauf mit k unabhängigen Lesarten.

Code-Stand der Anker: Arbeitskopie des Zweigs chore/planning-pipeline-completion
am 2026-12-26 (gelesen, kein Test gelaufen). Das Fundament F-22 bis F-24 ist
`ready`, Sprint 9, und nicht gebaut.
-->

## Bounded context

- **Was:** Fünf thematische Startvorlagen für ein neues Dashboard —
  Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus, Hydrokultur. Eine Vorlage
  ist eine dritte Möglichkeit im Anlegen-Dialog aus F-23, neben „leer“ und
  „Standard der Erfahrungsstufe“. Dazu gehört der Ausbau des Widgets
  `tank_status`, weil die Hydrokultur-Vorlage sonst nur eine einzelne Zahl
  zeigen könnte.
- **Für wen:** jeder angemeldete Nutzer in einem Garten (Mandant), auch mit
  Leserechten (Dashboards sind persönliche Ansichten, `multi-dashboard.md` R22);
  anonyme Nutzer im light-Modus mit lokaler Ablage (Festlegung der Planung).
- **Worauf es aufsetzt:** R-21 mit F-22 (Modell v3, gemeinsamer Katalog mit
  Einstellungsschema), F-23 (Anlegen-Dialog, Grenze von 10 Dashboards) und F-24
  (Pflege-Widgets mit Einstellungen für Pflegeart, Zeitraum, Gruppierung). Der
  Plan beruht auf diesen Features, wie sie beschrieben sind, und darf nach der
  Lieferung von R-21 angepasst werden (Betreiberentscheidung 2026-12-26).
- **Nicht enthalten:** ein Vorschlag im Onboarding oder an anderer Stelle;
  Standortfilter in Vorlagen; eigene Vorlagen eines Gartens oder Nutzers;
  „Vorlage auf ein bestehendes Dashboard anwenden“; eine bleibende Verbindung
  zwischen Dashboard und Vorlage; neue Widgets für Ernte, Pflanzenschutz oder
  Phasen; Sensor- und Home-Assistant-Widgets; das Teilen von Dashboards.
- _source_: Issue #3141 (Text und drei Kommentare), Epic #2502 Workstream 6,
  `multi-dashboard.md`, `project/roadmap.md` R-22.

### Was die Quellen zu Vorlagen festhalten

- Epic #2502, Workstream 2: „Support blank dashboards and dashboards created
  from templates.“
- Epic #2502, Workstream 6: „Provide editable starting templates for:
  Houseplants, Balcony garden, Vegetable garden, Greenhouse, Hydroponics“ und
  „Templates must use supported widgets and real available data; do not display
  fake data or non-functional controls. Template definitions should be versioned
  and maintainable.“
- Epic #2502, Akzeptanzkriterium (durchgestrichen und nach #3141 verschoben):
  „All five templates are editable and contain only supported, functional
  widgets.“ Issue #3141 trägt es als einziges Kriterium.
- `multi-dashboard.md` Zeile 21 schließt die Vorlagen aus dem ersten Release aus
  („Out of scope (later): the five themed templates …“), Zeile 110 hält fest:
  „Templates later: the five themed templates (epic workstream 6) need their own
  roadmap item after this release.“
- `project/roadmap.md` R-22 (Stand vor dieser Planung): „Editierbare
  Startvorlagen für Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus und
  Hydrokultur auf Basis von R-21, nur mit funktionierenden Widgets und echten
  Daten.“
- `spec/req/REQ-045_Individualisierbares-Dashboard.md` kennt keine Vorlagen
  (das Wort kommt nur in §5 in anderem Sinn vor).

### Code-Befund (gelesen 2026-12-26)

- **Neun Widgets zeigen heute echte Daten.** Eigene Komponenten haben
  `quick_actions`, `winter_protection`, `weather_forecast`, `daily_tip` und
  `plant_grid` (`widgetRegistry.ts:42-60`). Über die Sammelabfrage bekommen
  `tasks_today`, `active_plants_summary`, `tank_status`, `care_reminders` und
  `plant_grid` einen Ausschnitt (`dashboard/tenant_router.py:92-112`).
  `tank_status` zeigt genau eine Zahl, `tanks_low` (`:103-104`). `daily_tip`
  ist im light-Modus nicht verfügbar (`dashboard_widget_catalog.py:60`, `:125`).
- **Fünf Widgets haben keine Datenquelle.** `onboarding_progress`,
  `ipm_alerts`, `harvest_forecast`, `community_activity` und `phase_timeline`
  laufen auf `GenericWidget` (`widgetRegistry.ts:52-58`), bekommen keinen
  Ausschnitt (`tenant_router.py:111-112`) und zeigen deshalb Beschreibung und
  den Chip „In Vorbereitung“ (`GenericWidget.tsx:316-342`,
  `dashboard.widgets.comingSoon`).
- **`next_calendar_events` doppelt `tasks_today`:** beide bekommen dieselbe
  Liste `upcoming_tasks` (`tenant_router.py:99`, `:108`).
- **Katalog-Abweichungen, die bestimmen, wer ein Widget sieht.**
  `care_reminders` hängt im Frontend am Modul `tasks`
  (`dashboardWidgetCatalog.ts:111`), im Backend an `care`
  (`dashboard_widget_catalog.py:54`); `winter_protection` im Frontend an
  `overwintering` (`:122`), im Backend an `care` (`:63`). Ein Modul `care`
  gibt es im Frontend nicht (`moduleCatalog.ts:14-43`). Nur das Frontend bindet
  `tank_status` zusätzlich an `smart_home_enabled`
  (`dashboardWidgetCatalog.ts:130`; kein Gegenstück in `:86` des
  Backend-Katalogs). Das Backend wertet nur ein ausdrücklich abgeschaltetes
  Modul (`dashboard_widget_catalog.py:121`); das Frontend blendet ein Widget
  auch dann aus, wenn sein Modul für die Erfahrungsstufe noch nicht sichtbar
  ist (`useDashboardLayout.ts:68-76`, `useModuleVisibility.ts:32-41`). Die
  Module `overwintering` und `ai` beginnen bei „Fortgeschritten“, `tanks` bei
  „Experte“ (`moduleCatalog.ts:165`, `:197`, `:142`). F-22 `acceptance-3`
  vereinheitlicht den Katalog; wie, ist dort nicht im Einzelnen festgelegt.
- **Tank-Daten.** Die Liste der Tanks (`tanks/tenant_router.py:76-96`) liefert
  Name, Typ und Volumen, aber nicht die Schwelle `low_threshold_percent`
  (`tanks/schemas.py:42-59`; das Feld steht nur am Modell, `tank.py:35`,
  Standard 20 %, und ist über `TankCreate`/`TankUpdate` nicht setzbar). Den
  letzten Messwert gibt es je Tank einzeln (`:185-196`), fällige Wartung für
  alle Tanks in einem Aufruf (`:66-73`). Messwerte lassen sich von Hand
  erfassen (`POST /{key}/states`, `:159-169`, `source` Standard `manual`,
  `schemas.py:74`).

## Understanding KPI

- Schwellen: `τ_low = 0.4`, `τ_high = 0.8`. Selbstkonsistenz: nicht gelaufen
  (siehe Kopfkommentar). Fragenbudget `8`, davon 4 Auswahlfragen am 2026-12-26
  plus die Anordnung „jetzt im Detail planen“.
- `U_gate = min_d c_d` über die Pflichtdimensionen = **0.55**
  (`acceptance_criteria`).
- Abbruch: **kein Sättigungs-Abbruch.** Die Erhebung endete mit den vier
  Antworten des Betreibers; `U_gate` liegt unter `τ_high`. Die Zerlegung in
  Features stützt sich auf die Anordnung des Betreibers vom 2026-12-26 („R-22
  is planned in detail now … may be adjusted after R-21 lands“). Eine
  ausdrückliche Übersteuerung des Anforderungs-Gates im Wortlaut liegt nicht
  vor; die Zellen unter `τ_high` stehen unten als offene Risiken.

### Gap matrix

| Dimension | Applicable | `c_d` | Uncertainty source | Evidence event |
|---|---|---|---|---|
| `functional` | yes | 0.7 | specification | Ort (D3), Weglassen-und-Nennen (D4), kein Standortfilter (D5) entschieden; Kopie, eine Ansicht, Startname sind Festlegungen der Planung |
| `non_functional` | yes | 0.6 | specification | nicht gefragt; aus F-23 `acceptance-7` und `multi-dashboard.md` R15 übernommen |
| `constraints` | yes | 0.7 | specification | „supported widgets and real data“ (Epic, #3141) belegt; „code-definiert, keine Collection“ ist Festlegung der Planung |
| `domain_objects` | yes | 0.6 | interpretation | Vorlage = Eintrag im gemeinsamen Katalog (Planung); Zusammensetzung je Vorlage vom Betreiber nicht gesehen |
| `actors` | yes | 0.75 | specification | aus `multi-dashboard.md` R22 (jedes Mitglied) abgeleitet; light-Modus ist Festlegung der Planung |
| `acceptance_criteria` | yes | 0.55 | specification | nur das eine Kriterium aus #3141 ist vom Betreiber; die Kriterien von F-53 und F-54 sind Vorschläge |
| `edge_cases` | yes | 0.6 | specification | nicht verfügbares Widget entschieden (D4); Grenze 10, leere Datenlage, gleichnamige Dashboards sind Planung |
| `scope_boundaries` | yes | 0.8 | specification (resolved) | Ort und „kein Onboarding“ (D3), Tank-Ausbau als zweites Feature (D2), „jetzt planen“ (D1) |

Lesarten, die auseinanderliefen und durch eine Betreiberantwort entschieden
sind: Ort der Vorlagen (Dialog / Onboarding / beides → D3), Umgang mit nicht
sichtbaren Widgets (weglassen / mit Platzhalter anlegen / Vorlage sperren → D4),
Hydrokultur (Vorlage streichen / mit einer Zahl ausliefern / Widget ausbauen →
D2), Standortfilter (mitbringen / beim Anlegen abfragen / keiner → D5).

## Requirements

Betreiberentscheidungen vom 2026-12-26 an Issue #3141 sind als D1–D5 zitiert:
D1 jetzt im Detail planen, auf F-22–F-24 wie beschrieben; D2 `tank_status`
ausbauen, Hydrokultur-Vorlage kommt damit; D3 nur im Anlegen-Dialog, kein
Onboarding-Vorschlag; D4 nicht sichtbare Widgets weglassen und nennen; D5 kein
Standortfilter.

- **R1** — WHEN ein Nutzer ein neues Dashboard anlegt, SHALL der Dialog neben
  „leer“ und „Standard der Erfahrungsstufe“ die fünf Vorlagen Zimmerpflanzen,
  Balkon, Gemüsegarten, Gewächshaus und Hydrokultur anbieten.
  - _dimension_: `functional`, `scope_boundaries` · _status_: `confirmed` · _source_: D3; Epic WS 2 und 6
- **R2** — Vorlagen SHALL an keiner anderen Stelle angeboten werden, insbesondere nicht als Vorschlag im Onboarding.
  - _dimension_: `scope_boundaries` · _status_: `confirmed` · _source_: D3
- **R3** — Jede Vorlage SHALL nur Widgets des Katalogs enthalten, die eine Datenquelle haben; `onboarding_progress`, `ipm_alerts`, `harvest_forecast`, `community_activity`, `phase_timeline` und `next_calendar_events` SHALL in keiner Vorlage vorkommen, solange sie keine eigenen Daten zeigen.
  - _dimension_: `constraints` · _status_: `confirmed` · _source_: Epic WS 6, #3141; Auswahl der sechs aus dem Code-Befund
- **R4** — Ein aus einer Vorlage angelegtes Dashboard SHALL dem Nutzer gehören und sich wie jedes andere umbenennen, bearbeiten und löschen lassen.
  - _dimension_: `functional` · _status_: `confirmed` · _source_: #3141 („editable“), Epic WS 6
- **R5** — Die Vorlage SHALL beim Anlegen kopiert werden; spätere Änderungen an der Vorlage SHALL bestehende Dashboards nicht verändern, und das Dashboard SHALL keinen Verweis auf die Vorlage tragen.
  - _dimension_: `domain_objects` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R6** — Eine Vorlage SHALL genau ein Dashboard mit genau einer Ansicht anlegen.
  - _dimension_: `domain_objects` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R7** — Vorlagen SHALL im Code definiert und im gemeinsamen Katalog aus F-22 versioniert sein; es SHALL keine Collection, keine Migration und keine garteneigenen Vorlagen geben.
  - _dimension_: `constraints`, `domain_objects` · _status_: `assumed` · _source_: Epic WS 6 („versioned and maintainable“) belegt das Ziel; die Form ist Festlegung der Planung, widerruflich
- **R8** — Es SHALL je Vorlage eine Fassung für alle Erfahrungsstufen geben.
  - _dimension_: `functional` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R9** — WHEN ein Widget einer Vorlage für den Nutzer nicht verfügbar ist (Modul ausgeblendet, kein KI-Anbieter, Smart Home aus), SHALL es beim Anlegen weggelassen werden, und der Dialog SHALL vor dem Anlegen nennen, welche Widgets fehlen und warum.
  - _dimension_: `edge_cases` · _status_: `confirmed` · _source_: D4
- **R10** — WHEN ein Widget verfügbar ist, aber noch keine Daten hat (kein Standort für das Wetter, kein Tank), SHALL es Teil des Dashboards bleiben und sein Leerzustand zur Einrichtung führen.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Festlegung der Planung; für das Wetter belegt (`WeatherForecastWidget.tsx:116-120`)
- **R11** — Vorlagen SHALL keinen Standortfilter mitbringen; ihre Widgets zeigen den ganzen Garten.
  - _dimension_: `functional` · _status_: `confirmed` · _source_: D5
- **R12** — `tank_status` SHALL je Tank den Füllstand und den nächsten fälligen Wartungsschritt zeigen; die Hydrokultur-Vorlage SHALL mit diesem Ausbau ausgeliefert werden.
  - _dimension_: `functional`, `scope_boundaries` · _status_: `confirmed` · _source_: D2
- **R13** — Die Zusammensetzung der Vorlagen SHALL der Tabelle in `project/features/dashboard-templates.md` folgen.
  - _dimension_: `domain_objects`, `acceptance_criteria` · _status_: `assumed` · _source_: Vorschlag der Planung; vom Betreiber nicht im Einzelnen gesehen
- **R14** — Vorlagen SHALL im anonymen light-Modus verfügbar sein; das Dashboard entsteht dort in der lokalen Ablage (F-22 `acceptance-5`).
  - _dimension_: `actors` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R15** — Der Startname des Dashboards SHALL der Name der Vorlage in der Sprache der Oberfläche sein.
  - _dimension_: `functional` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R16** — Eine Vorlage SHALL nicht auf ein bestehendes Dashboard anwendbar sein.
  - _dimension_: `scope_boundaries` · _status_: `assumed` · _source_: Festlegung der Planung, widerruflich
- **R17** — WHEN der Nutzer schon 10 Dashboards im Garten hat, SHALL das Anlegen aus einer Vorlage mit derselben Meldung verhindert werden wie das Anlegen eines leeren Dashboards (F-23 `acceptance-3`).
  - _dimension_: `edge_cases`, `constraints` · _status_: `assumed` · _source_: abgeleitet aus `multi-dashboard.md` R5
- **R18** — Die Auswahl SHALL per Tastatur bedienbar sein, Touch-Ziele von mindestens 48 px haben und unter 600 px Breite funktionieren.
  - _dimension_: `non_functional` · _status_: `assumed` · _source_: abgeleitet aus `multi-dashboard.md` R15, F-23 `acceptance-7`
- **R19** — Die Nutzerdoku (DE und EN) SHALL Vorlagen und die Tank-Übersicht beschreiben; REQ-045 SHALL Vorlagen als Fähigkeit nennen, REQ-009 das ausgebaute `tank_status`.
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: abgeleitet aus `multi-dashboard.md` R17
- **R20** — R-22 SHALL außerhalb des MVP bleiben (`mvp: false`).
  - _dimension_: `scope_boundaries` · _status_: `assumed` · _source_: nicht gefragt; Stand der Roadmap seit 2026-11-17, bestätigt im Kommentar vom 2026-12-25 an #3141 („outside the MVP“)

## Surviving assumptions / open risks

- **Anforderungs-Gate unter der Schwelle.** `U_gate` 0.55 < `τ_high` 0.8. Die
  schwächsten Zellen sind `acceptance_criteria`, `domain_objects`,
  `non_functional` und `edge_cases`. Sie schließen sich, wenn der Betreiber die
  Festlegungen R5–R8, R10, R13–R19 und die Kriterien von F-53 und F-54 gesehen
  und bestätigt oder geändert hat.
- **Zusammensetzung nicht bestätigt (R13).** Welche Widgets in welcher Vorlage
  stehen und mit welcher Voreinstellung, ist ein Vorschlag der Planung.
- **Gemüsegarten und Gewächshaus unterscheiden sich kaum.** Solange Ernte-,
  Pflanzenschutz- und Phasen-Widgets keine Daten haben, bestehen beide aus
  denselben sechs Widgets in anderer Reihenfolge und mit anderen
  Voreinstellungen.
- **Geplant auf einem Fundament, das nicht gebaut ist.** Die Voreinstellungen
  der Vorlagen (Pflegeart, Zeitraum, Gruppierung, „mit Überfälligem“) sind
  Einstellungen aus F-24, das Einstellungsschema und der gemeinsame Katalog
  kommen aus F-22, der Dialog aus F-23. Ändert die Umsetzung von R-21 eines
  davon, sind R-22 und seine Features neu zu prüfen.
- **Der Katalog entscheidet, für wen eine Vorlage vollständig ist.** Nach dem
  heutigen Frontend sieht ein Einsteiger `winter_protection` und `daily_tip`
  nicht und `tank_status` erst als Experte mit eingeschaltetem Smart Home; nach
  dem heutigen Backend sähe er alle drei (außer `daily_tip` im light-Modus).
  Welche Regel gilt, legt F-22 `acceptance-3` fest. Davon hängt ab, ob ein
  Einsteiger aus der Hydrokultur-Vorlage überhaupt eine Tank-Übersicht bekommt.
- **Sichtbarkeit der Tank-Übersicht offen.** Ob das Widget weiter an Smart Home
  hängt, ist nicht entschieden; F-54 führt es als offene Frage mit Empfehlung
  (nur Modul `tanks`).
- **Schwelle je Tank.** „Niedrig“ richtet sich nach `low_threshold_percent`
  (Standard 20 %); das Feld ist über die Tank-API weder lesbar noch setzbar.
  Ob es einstellbar werden soll, ist nicht gefragt worden.
- **Zweite Änderung an REQ-045.** F-22 schreibt REQ-045 auf v2 um; die Vorlagen
  kommen danach als weitere Änderung dazu.
- **`mvp: false`.** Solange `project/mission.md` `mvp_status: in_progress`
  führt, kann kein Feature von R-22 nach `in_progress` gehen (Feature-Spec,
  §Lifecycle and gates; Mission-Spec, Stabilisierungs-Gate).
