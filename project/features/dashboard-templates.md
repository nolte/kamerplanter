---
id: F-53
title: Dashboard aus Vorlage anlegen
status: draft
roadmap_item: R-22
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: acceptance-2
consistency_check: null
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
zugehörige Modul ausgeblendet ist, kein KI-Anbieter eingerichtet ist oder Smart
Home aus ist, wird es weggelassen, und der Dialog sagt vorher, welche Widgets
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
| Hydrokultur | `tank_status` (ausgebaut, F-54), `tasks_today`, `care_reminders` (Düngen), `active_plants_summary` (nach Phase), `plant_grid` |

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

- [ ] **acceptance-1** Der Dialog zum Anlegen eines Dashboards bietet neben „leer“ und „Standard der Erfahrungsstufe“ die fünf Vorlagen Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus und Hydrokultur an, jede mit Name und kurzer Beschreibung, auf Deutsch und Englisch.
- [ ] **acceptance-2** Wer eine Vorlage wählt, erhält ein eigenes Dashboard mit einer Ansicht und den Widgets der Vorlage; es lässt sich wie jedes andere umbenennen, bearbeiten und löschen, und eine spätere Änderung der Vorlage verändert es nicht.
- [ ] **acceptance-3** Jede Vorlage enthält nur Widgets des Katalogs, die eine Datenquelle haben; kein Widget eines aus einer Vorlage angelegten Dashboards zeigt „In Vorbereitung“.
- [ ] **acceptance-4** Ein Widget der Vorlage, das für den Nutzer nicht verfügbar ist (Modul ausgeblendet, kein KI-Anbieter, Smart Home aus), wird beim Anlegen weggelassen, und der Dialog nennt vor dem Anlegen, welche Widgets fehlen und warum; ein verfügbares Widget ohne Daten (kein Standort für das Wetter, kein Tank) bleibt Teil des Dashboards, und sein Leerzustand führt zur Einrichtung.
- [ ] **acceptance-5** Hat der Nutzer im Garten schon 10 Dashboards, lässt sich auch aus einer Vorlage keines anlegen; es erscheint dieselbe Meldung wie beim Anlegen eines leeren Dashboards.
- [ ] **acceptance-6** Die Auswahl der Vorlage ist per Tastatur bedienbar, hat Touch-Ziele von mindestens 48 px und funktioniert unter 600 px Breite.
- [ ] **acceptance-7** Die Nutzerdoku (DE + EN) beschreibt die Vorlagen, und REQ-045 nennt Vorlagen als Fähigkeit des Dashboards.

## Test hooks

- **acceptance-1** — vitest on the create dialog of F-23: three kinds of start, five templates with name and description; i18n key parity DE/EN for the template names and descriptions — pending
- **acceptance-2** — vitest: choosing a template creates one dashboard with one view and the template's widgets, which can be renamed, edited and deleted; unit test: a changed template definition leaves a stored dashboard unchanged, and the stored dashboard carries no template reference — pending
- **acceptance-3** — contract test on the shared catalogue of F-22: every template widget key is a catalogue key from the list of widgets with a data source, every preset is valid against the widget's config schema, and the placements for `lg`, `md` and `sm` do not overlap and stay within each widget's min/max size and the column count; vitest: none of the five rendered templates shows the `comingSoon` chip — pending
- **acceptance-4** — vitest: with a hidden module, in light mode (no AI provider) and with smart home off the widget is left out and the dialog lists it with its reason before creation; with no site the weather widget stays and shows its setup hint; with no tank `tank_status` stays and shows its empty state (F-54 `acceptance-5`) — pending
- **acceptance-5** — backend limit test of F-23 extended to the template path (11th dashboard → 422) + vitest: same message as for a blank dashboard — pending
- **acceptance-6** — axe/a11y checks + keyboard-only path through the dialog; vitest at 599 px via `resizeViewport`; E2E `tests/e2e/test_req009_dashboard.py` extended by "create from template" — pending
- **acceptance-7** — `mkdocs build --strict`; spec diff review of REQ-045 — pending

## Consistency notes

Konsistenzlauf steht aus.

Beim Lauf zu erwarten und hier vorab begründet:

**Überlappung mit F-23 `acceptance-4` (erwartet, zu begründen).** F-23 ist
`ready` und nicht gebaut; sein Kriterium lautet „Ein neues Dashboard beginnt
leer oder als Kopie des Standards der eigenen Erfahrungsstufe.“ F-53 fügt dem
Dialog eine dritte Möglichkeit hinzu. Das ist eine Erweiterung, keine Änderung
an F-23: F-23 bleibt mit zwei Möglichkeiten vollständig und abnehmbar, und sein
Wortlaut wird nicht angefasst. Die Features bleiben getrennt, weil R-21 ohne
Vorlagen ausgeliefert wird (Betreiberentscheidungen 2026-11-17 und 2026-11-27)
und R-22 außerhalb des MVP liegt.

**Gelesen bei der Planung (2026-12-26, kein Testlauf).** Welche Widgets Daten
haben und welche „In Vorbereitung“ zeigen: `widgetRegistry.ts:42-60`,
`dashboard/tenant_router.py:92-112`, `GenericWidget.tsx:316-342`. Der
Wetter-Leerzustand führt zu den Standorten (`WeatherForecastWidget.tsx:116-120`).
Die Verfügbarkeit je Nutzer rechnen Frontend und Backend heute verschieden
(`useDashboardLayout.ts:68-76`, `dashboard_widget_catalog.py:121-126`); die
Gründe, die der Dialog nennt, gibt es als Schlüssel schon im Backend
(`dashboard.gate.moduleHidden`, `.lightMode`, `.aiDisabled`, `:26-28`), für
„Smart Home aus“ fehlt einer.

**Nicht festgestellt.** Ob F-23 den Anlegen-Dialog unter 600 px anbietet (F-23
schließt dort nur das Hinzufügen von Widgets aus); ob Dashboard-Namen eindeutig
sein müssen (zwei Dashboards aus derselben Vorlage hießen gleich); wie die
Anlege-Schnittstelle aus F-22 aussieht und ob die Vorlage in der Oberfläche
oder auf dem Server aufgelöst wird. Für den anonymen light-Modus muss die
Oberfläche die Vorlage ohne Server auflösen können.

## Risks

- **Fundament nicht gebaut.** Dialog, Modell, Katalog und die Einstellungen der Pflege-Widgets existieren nur als Beschreibung (F-22 bis F-24). Der Konsistenzlauf ist nach dem Abschluss von Sprint 9 zu wiederholen.
- **Der Katalog entscheidet, für wen eine Vorlage vollständig ist.** Frontend und Backend binden `winter_protection` und `care_reminders` an verschiedene Module, und nur das Frontend bindet `tank_status` an Smart Home und rechnet die Erfahrungsstufe ein. Nach heutigem Frontend bekäme ein Einsteiger aus „Balkon“ und „Gewächshaus“ kein `winter_protection`, aus „Zimmerpflanzen“ kein `daily_tip` und aus „Hydrokultur“ keine Tank-Übersicht. Was gilt, legt F-22 `acceptance-3` fest.
- **Zwei Vorlagen, ein Inhalt.** Gemüsegarten und Gewächshaus unterscheiden sich nur in Reihenfolge und Voreinstellungen.
- **Zweite Änderung an REQ-045.** F-22 `acceptance-6` schreibt REQ-045 auf v2 um; `acceptance-7` ändert die Spec danach ein weiteres Mal und darf erst auf dem Stand von F-22 aufsetzen.
- **Zusammensetzung und Festlegungen nicht bestätigt.** Der Betreiber hat Ort, Weglassen-und-Nennen, Standortfilter und den Tank-Ausbau entschieden; die Tabelle der Widgets und die Festlegungen der Planung hat er nicht im Einzelnen gesehen.
- **Kein MVP.** R-22 ist `mvp: false`; das Feature kann nicht nach `in_progress` gehen, solange `project/mission.md` nicht `mvp_status: stabilised` führt.

## Open questions

1. **Hinweis mit Weg zum Einschalten?** Die Entscheidung vom 2026-12-26 verlangt, dass der Dialog fehlende Widgets und den Grund nennt. Soll er zusätzlich dorthin verlinken, wo sich das ändern lässt (Module, KI-Anbieter, Smart Home)? Empfehlung der Planung: ja, als Link im Hinweis, ohne etwas selbst einzuschalten. In keinem Kriterium enthalten.
2. **Gleicher Name bei zweitem Anlegen.** Wer zweimal „Balkon“ wählt, hätte zwei Dashboards mit demselben Namen. Empfehlung: wie F-23 es beim Duplizieren hält; dort nicht festgelegt.

## References

- Issue #3141, Roadmap-Eintrag R-22; Epic #2502 Workstream 6
- `project/requirements/dashboard-templates.md` (R1–R11, R13–R19)
- Betreiberentscheidungen 2026-12-26 an Issue #3141
- Nach F-22, F-23, F-24 (Sprint 9) und F-54
