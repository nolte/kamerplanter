---
id: F-7
title: Jede Wiederholung durch die eine RecurrenceEngine — abschluss-verankert
status: in_progress
roadmap_item: R-15
sprint: 13
created: 2026-08-10
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-26
  agent_version: feature-consistency-reviewer@5db593b53
  findings:
    - kind: overlap
      target: F-9
      resolution: proceed
      evidence: "atomic-completion-transition.md:88 (acceptance-4) schreibt die nächste Fälligkeit beim Abschluss abschluss-verankert über die RecurrenceEngine fort; F-7 acceptance-2/-3 treffen dieselbe Fortschreibung."
      rationale: "Verschiedene Arbeit an derselben Stelle: F-9 Ort und Atomarität, F-7 die Rechnung. Reihenfolge F-9 vor F-7. Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 ist done und hat eine Wache (care_reminder_service.py:881) und einen eigenen Pfad (watering_deferral_engine.py:71-106, watering_deferral_service.py) gebaut, kein Umterminieren in _retime_care_task/_compute_care_reschedule."
      rationale: "Die Überschneidung schrumpft auf die Paritätswache (acceptance-5). Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-37
      resolution: proceed
      evidence: "propagate-moved-due-dates.md:74 (acceptance-3) legt das Schlummer-Datum fest; F-7 acceptance-2 ersetzt die Rechnung dahinter (care_reminder_engine.py:601)."
      rationale: "F-37 besitzt das sichtbare Verhalten, F-7 den Rechenweg; F-37 landet zuerst. Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-10
      resolution: proceed
      evidence: "freeze-recurrence-propagation-boundaries.md:83, :85, :169: F-10 schaltet Grenze (b) und legt den BACKEND.md-Abschnitt an; F-7 acceptance-6/-7 schalten Grenze (a) und ergänzen einen Satz."
      rationale: "Verschiedene Grenzen, Reihenfolge F-10 vor F-7. Absatz in '## Consistency notes'."
    - kind: drift
      target: src/backend/app/domain/engines/recurrence_engine.py:77
      resolution: proceed
      evidence: "next_occurrence(rule, after) setzt dtstart=after und liefert strikt danach (:90-99); eine Regel, deren erster Termin das Ziel selbst ist (Schlummern, Gießplan-Vorschau, erster Sukzessionssatz), kann die heutige Signatur nicht ausdrücken."
      rationale: "Umsetzungsfrage: F-7 erweitert die Engine, die als Besitzer vom Scan ausgenommen ist. acceptance-2 ist auf die beobachtbare Form umgestellt; Eintrag in '## Risks'."
    - kind: drift
      target: src/backend/app/domain/services/weather_fetch_service.py:121
      resolution: proceed
      evidence: "_due_at rechnet 'last_success.started_at + interval - DUE_TOLERANCE'; der Scanner sieht es nicht, weil die Dauer hinter einem Namen steht."
      rationale: "Takt eines Systemjobs, keine der in ADR-008:123-124 genannten Kadenzen; bleibt außerhalb. Absatz in '## Consistency notes'."
    - kind: prior-art
      target: src/backend/app/domain/engines/watering_deferral_engine.py:91
      resolution: proceed
      evidence: "'following_day = today + timedelta(days=1)' als Ausweichziel einer Verschiebung; REQ-022:1013: 'kein Schlummern', 'Das Intervall bleibt unberührt'."
      rationale: "Einmaliges Umdatieren, keine Kadenz; bleibt außerhalb."
    - kind: prior-art
      target: spec/req/REQ-022_Pflegeerinnerungen.md:1008
      resolution: proceed
      evidence: "'ein eigenes timedelta(days=interval) im Service ist ein Defekt'; ebenso REQ-006:116 und ADR-008:216-219."
      rationale: "F-7 setzt eine normierte Grenze durch."
---

## Description

Jeder Pfad mit einer Kadenz — generische Aufgabe, Pflegeerinnerung, Saison- und
Winteraufgabe, Sukzessionssatz, Inspektions- und Tank-Wartungsintervall — drückt
sie als `RRULE` aus und lässt die `RecurrenceEngine` das Datum berechnen. Die
Care-Engine bleibt die fachliche Intervall-Autorität (sie sagt „alle 6 Tage",
die Engine sagt „also am 14."), verliert aber ihre eigene Datumsarithmetik:
auch Snooze wird zur neu geseedeten Regel statt zur Sonderrechnung. Für die
Gärtnerin ändert sich das sichtbare Verhalten nicht — die Fortschreibung ist
und bleibt abschluss-verankert (fällig Montag, gegossen Mittwoch, Intervall 6
Tage → nächste Fälligkeit Dienstag); neu ist, dass diese Semantik nur noch an
**einer** Stelle implementiert ist und nicht mehr driften kann (#508–#511).

Exit-Kriterium der Phase ist die F-6-Baseline (a) auf null — gebunden an die
Zählung, nicht an eine Aufzählung von Pfaden, damit auch die vom Review
gefundenen Nebenpfade (Inspektion, Tank) erfasst sind.

## Acceptance criteria

- [x] **acceptance-1** Die F-6-Zählung (a) — Next-Occurrence-Berechnungen außerhalb der `RecurrenceEngine` — steht auf null; jeder Kadenz-Pfad (inkl. Sukzession, Inspektion, Tank-Wartung) bezieht Termine aus der Engine.
- [x] **acceptance-2** Die Care-Engine bestimmt Intervalle (Saison/Phase/adaptiv) und enthält keine eigene Datumsarithmetik mehr: Jedes Fälligkeitsdatum einer Pflegeerinnerung, auch nach dem Schlummern, berechnet die `RecurrenceEngine`; die dokumentierte Alt-Ausnahme ist abgelöst. Das Schlummer-Datum bleibt das nach F-37 geltende (`max(heute, Fälligkeit) + N`).
- [x] **acceptance-3** Die Fortschreibung von Regeln ohne BY-Teil ist einheitlich abschluss-verankert (R5 rev. 2026-08-10): ein verspäteter Abschluss verschiebt die nächste Fälligkeit (fällig Mo, erledigt Mi, Intervall 6 → Di), für Care-Reminders und generische Tasks gleichermaßen, per Test gepinnt; Regeln mit BY-Teil (Wochentag, Monatstag, jährlich) bleiben am Kalenderraster (eine spät erledigte Jahresaufgabe ist im nächsten Jahr am selben Tag fällig). Der Anker bleibt je Pfad, wie er ist: Aufgaben am Zeitpunkt des Abschlusses, Pflegeerinnerungen am Datum des Abschlusses (Betreiberentscheidung 2026-12-26).
- ~~**acceptance-4**~~ Gestrichen am 2026-12-25 (Betreiberentscheidung): Der Kalender-Export schreibt keine RRULE, das Kriterium hätte nichts belegt. Die Nummer wird nicht neu vergeben.
- [x] **acceptance-5** Verhaltensparität: die bestehenden Task- und Care-Recurrence-Suiten bleiben grün; kein Nutzer sieht andere Termine als vor der Konsolidierung.
- [x] **acceptance-6** Der Scanner für Termin-Berechnungen (Grenze a) läuft im Zero-Threshold-Modus als Hook im bestehenden required Job `static / Static CI Tests`; ein synthetischer Verstoß (neue Datumsberechnung einer nächsten Fälligkeit außerhalb der `RecurrenceEngine`) macht den Hook rot; das Register der offenen Stellen ist entfernt (aus F-38 übernommen, 2026-12-25).
- [x] **acceptance-7** `BACKEND.md` nennt bei der Regel zur Terminautorität, dass sie mechanisch durchgesetzt ist und wie eine begründete Ausnahme am Ort markiert wird (aus F-38 übernommen; den Abschnitt legt F-10 an).

## Test hooks

- **acceptance-1** — Zählung null im Backend: `src/backend/tests/unit/test_recurrence_boundary_check.py::TestTheGate::test_no_cadence_is_advanced_outside_the_engine`; je Pfad ein Test, dass der Termin aus der Engine kommt: `src/backend/tests/unit/domain/engines/test_every_cadence_asks_the_engine.py` (13 von 14 rot gegen die alten Pfade, die Aufgabe nutzte die Engine schon) (belegt am 2026-12-31). Frontend: `src/frontend/src/test/guards/recurringDatesComeFromTheServer.test.ts` (rot gegen die alte Pflanzenseite) und `src/frontend/src/test/pages/PlantInstanceDetailPageNextWatering.test.tsx`; der Termin des Servers: `src/backend/tests/unit/domain/services/test_watering_interval_precedence.py::test_after_a_postponement_the_next_date_is_the_postponed_one`, `src/backend/tests/api/test_care_profile_update_null_semantics.py::test_the_answer_states_the_next_watering_date_and_null_without_one` (belegt am 2026-12-31) — passing
- **acceptance-2** — `src/backend/tests/unit/domain/engines/test_every_cadence_asks_the_engine.py::test_a_care_reminder`, `::test_the_task_of_a_snoozed_reminder`; Datum nach dem Verschieben (`max(heute, Fälligkeit) + N`): `src/backend/tests/unit/domain/services/test_next_date_counts_from_the_answer.py::test_later_reaches_the_reminder_and_its_task_on_the_same_day`; die Bestandstests zu `calculate_due_date` sind unverändert grün (belegt am 2026-12-31) — passing
- **acceptance-3** — `src/backend/tests/unit/domain/services/test_next_date_counts_from_the_answer.py` (Mo/Mi/6 → Di für Gießen, eine andere Erinnerung und eine Aufgabe; Jahresregel am Kalendertag; `BYDAY` am Wochentag). Wache für vorhandenes Verhalten, per Mutation der Engine rot (belegt am 2026-12-31) — passing
- **acceptance-4** — entfällt, Kriterium am 2026-12-25 gestrichen (der Export schreibt keine RRULE) — skipped
- **acceptance-5** — `src/backend/tests/unit/domain/engines/test_recurring_dates_stay_the_same.py`: jeder Pfad gegen eine Kopie seiner alten Rechnung (Monatsenden, Schalttage, beide Zeitumstellungen, Jahreswechsel, BY-Regeln, Intervall null); grün gegen den Ausgangsstand, danach unverändert grün, per Mutation rot. Die Bestandssuiten einschließlich F-30, F-37 und F-9 sind unverändert (belegt am 2026-12-31) — passing
- **acceptance-6** — Hook `recurrence-boundary` in `.pre-commit-config.yaml`; `src/backend/tests/unit/test_recurrence_boundary_check.py::TestEverySpelling` (je Schreibweise ein Verstoß) und `::TestTheGate`; `_KNOWN_OPEN` ist entfernt (belegt am 2026-12-31) — passing
- **acceptance-7** — `spec/style-guides/BACKEND.md` §8a a) (belegt am 2026-12-31) — passing

## Consistency notes

**drift Task-Anker (`proceed` nach Operator-Entscheidung):** Der Agent stellte
fest, dass „raster-verankerte" generische Tasks eine Verhaltens- und
Datenmodell-Änderung wären (kein DTSTART persistiert; Engine seedet bei
„jetzt"), und eskalierte als `revisit-after`. Der Operator entschied am
2026-08-10: **Draft ans Ist-Verhalten angleichen** — beide Pfade
abschluss-verankert, keine Migration, kein Terminsprung für Bestandsserien; R5
des Requirements-Artefakts wurde entsprechend revidiert (Revisionsvermerk dort).
Der ursprüngliche Agenten-Vorschlag bleibt als Audit-Trail im Finding erhalten.

**drift Snooze-Grenze (`proceed` nach Operator-Entscheidung):** Die
dokumentierte Care-Engine-Ausnahme („cases a static RRULE cannot express") wird
nicht als Exemption weitergetragen, sondern abgelöst: Snooze wird als neu
geseedete Regel ausgedrückt — Counter (a) erreicht echte Null ohne benannte
Ausnahme.

Prior-art: der WATERING-Pfad trägt die Zielform bereits (#510); REQ-006 benennt
die Engine als einzige Autorität; die Pfad-Unterzählung der Draft-Aufzählung ist
durch die Bindung an die F-6-Baseline (acceptance-1) neutralisiert.

### Re-run 2026-12-25

Lauf von `feature-consistency-reviewer@a4e1dca56` gegen `develop` (`a4e1dca56`), nur lesend; kein Test, kein Scanner, kein Build gelaufen. Auslöser: Der Betreiber hat R-15 am 2026-12-25 wieder aufgenommen (Issue #1061, Label `on-hold` entfernt) und zum MVP erklärt. „Geprüft“ heißt hier: an der genannten Stelle gelesen; Zählungen sind Hand-Nachzählungen per Suche, nicht die Ausgabe der `check_*.py`-Scripts.

**Verdikt des Agenten: neu zuschneiden.** Geliefert ist nichts: 11 offene Stellen, das Register ist gegenüber dem 2026-09-01 unverändert (`test_recurrence_boundary_check.py:390-443`; `care_reminder_engine.py:601,602`, `inspection_scheduler.py:54`, `succession_plan_engine.py:72`, `tank_engine.py:492`, `watering_forecast_engine.py:58`, `watering_schedule_engine.py:40,56,64`, `tasks/tank_maintenance_tasks.py:55,104`).

**Stand der Kriterien.** acceptance-1 offen. acceptance-2 offen (`care_reminder_engine.py:598-602` rechnet Snooze und Intervall selbst; `care_reminder_service.py:2326-2331, 2350-2360` führt Snooze/Bootstrap als „documented boundary“). acceptance-3 teilweise: Das Verhalten ist vorhanden (`task_service.py:2103`, `care_reminder_service.py:2343-2348`); einen Test „Mo/Mi/6 → Di“ für beide Pfade hat der Agent nicht gefunden (Suche nur über Testnamen). acceptance-4 war gegenstandslos. acceptance-5 ist erst nach dem Umbau prüfbar.

**Schicksal der Befunde von 2026-08-10.** `care_reminder_service.py:1381` → `:2310-2348` (`_next_watering_due_date`). `task_service.py:1132` → `:2093-2103` (Aussage trägt). `care_reminder_engine.py:365` → `:601-602`, Docstring-Kontrakt jetzt `care_reminder_service.py:2326-2331`. `succession_plan_engine.py:54` → `:72`. `REQ-006:178` → `:115-116` und `:190`.

**Betreiberentscheidungen 2026-12-25.** (1) „Abschluss-verankert“ gilt nur für Intervall-Regeln; jährliche Regeln bleiben bewusst am Kalendertag (`yearly_rule_on`, `recurrence_engine.py:42-47`, REQ-053 GP-FR-087) — acceptance-3 geändert. (2) acceptance-4 (Kalender-Export) ist gestrichen, weil der Export keine RRULE schreibt (`ical_generator.py:62` ist ein Kommentar); der Agent hat dazu nur `app/**/*{ical,calendar}*.py` durchsucht, Frontend und REQ-015 nicht gelesen.

**Überschneidung mit F-30 (proceed).** Belegt: F-30 (`ready`, Sprint 6) fügt in `_retime_care_task` / `_compute_care_reschedule` einen fachlichen Auslöser hinzu (Umterminieren mit Zieldatum nach gemessenem Regen); F-7 ersetzt in denselben Funktionen die Datumsarithmetik. Es ist verschiedene Arbeit an derselben Stelle. Reihenfolge: F-30 vor F-7; F-7 übernimmt dann F-30s Zieldatum-Pfad in acceptance-2 und in die Paritätswache (acceptance-5). Zusammenlegen wäre schlechter: anderes Roadmap-Item, und F-30 ist geplant.

**Offene Frage, die `ready` blockiert.** Ob Poll-und-Vergleich-Kadenzen ohne Datumsarithmetik unter Grenze 1 fallen (siehe „Open questions“).

**Hinweis ohne Befund.** Der Task-Pfad verankert auf dem Zeitpunkt (`datetime.now(UTC)`), der Care-Pfad auf dem Datum um Mitternacht (`care_reminder_service.py:2346-2347`); „einheitlich“ lässt das offen.

**Vom Agenten nicht geprüft.** Die zwei Codestellen aus Inventar §4.3; REQ-015; ob der Scanner weitere Stellen meldet, die die Suche nicht als Kadenz erkennt (etwa `weather_fetch_service.py:90`, `aquaponics_engine.py:441`, `succession_plan_engine.py:99`).

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-08-10
  agent_version: feature-consistency-reviewer@66bd4c0fe
  findings:
    - kind: prior-art
      target: src/backend/app/domain/services/care_reminder_service.py:1381
      resolution: proceed
      evidence: "Die abschluss-verankerte RRULE-Neuaufsetzung existiert für den WATERING-Pfad bereits (#510); der genuine Rest sind die übrigen Reminder-Typen, Saison/Winter, Sukzession, Inspektion, Tank."
    - kind: drift
      target: src/backend/app/domain/services/task_service.py:1132
      resolution: proceed
      evidence: "Generische Tasks sind heute faktisch abschluss-/jetzt-verankert (Engine seedet dtstart=now, kein DTSTART persistiert). Agent schlug revisit-after vor (Raster-Anker + Migration ODER Draft-Angleichung); Operator entschied 2026-08-10: Draft ans Ist-Verhalten angleichen, R5 des Requirements-Artefakts revidiert — beide Pfade abschluss-verankert, keine Migration."
    - kind: drift
      target: src/backend/app/domain/engines/care_reminder_engine.py:365
      resolution: proceed
      evidence: "Snooze-/Bootstrap-Arithmetik liegt dokumentiert in der Care-Engine ('cases a static RRULE cannot express'). Operator entschied 2026-08-10: Snooze wird als neu geseedete Regel (DTSTART=Snooze-Ziel) ausgedrückt; die dokumentierte Ausnahme wird abgelöst, Counter (a) erreicht echte Null."
    - kind: prior-art
      target: src/backend/app/domain/engines/succession_plan_engine.py:54
      resolution: proceed
      evidence: "Weitere Kadenz-Vorschübe jenseits der Draft-Aufzählung (succession, watering_schedule, watering_forecast, inspection_scheduler:54, tank_engine:492) — AC an die F-6-Baseline binden, nicht an eine Aufzählung."
    - kind: prior-art
      target: spec/req/REQ-006_Aufgabenplanung.md:178
      resolution: proceed
      evidence: "REQ-006 benennt die RecurrenceEngine bereits als einzige Recurrence-Autorität — F-7 setzt eine benannte Autorität durch, erfindet keine neue."
```

**Nachprüfung 2026-12-25 (nach den Kriterien-Edits, zweiter Lauf).** acceptance-3 ist genauer gefasst: `next_occurrence` setzt `dtstart=after` (`recurrence_engine.py:77-99`), abschluss-verankert sind damit nur Regeln ohne BY-Teil; jede Regel mit `BYDAY` oder `BYMONTHDAY` bleibt am Kalenderraster, nicht nur die jährliche.

**F-38 aufgegangen (Betreiberentscheidung 2026-12-25, fünfte Runde).** Der Obsoleszenz-Test des Registers (`test_recurrence_boundary_check.py:492-507`) erzwingt, dass Löschen des Registers und der Hook im selben Change landen wie die letzte Umstellung dieses Features; F-38 ist deshalb storniert, sein Gate und sein Satz für `BACKEND.md` sind acceptance-6 und -7 hier. acceptance-7 setzt den Abschnitt voraus, den F-10 (Sprint 11) anlegt. Sieben Kriterien, davon sechs offen.

**Überschneidung mit F-37 (proceed).** Belegt: acceptance-2 (Schlummern als neu gesetzte Regel) und F-37 acceptance-3 treffen `snooze_reminder`. F-7 ersetzt die Datumsarithmetik, F-37 zieht Aufgabe und Benachrichtigung nach dem neuen Datum nach; verschiedene Arbeit an derselben Stelle, Reihenfolge frei. F-37 ist für Sprint 11 geplant und landet voraussichtlich zuerst; F-7 trägt dann F-37s Test in der Paritätswache (acceptance-5). Zusammenlegen wäre schlechter: F-37 ist sichtbares Verhalten, F-7 ein Umbau ohne sichtbare Änderung.

**Stand.** F-7 bleibt `draft`: Die Kriterien haben sich am 2026-12-25 dreimal geändert (acceptance-3, -6, -7), ein Lauf über den Endstand und ein Wertsatz für den eigenen Sprint stehen aus.

### Re-run 2026-12-26

Lauf von `feature-consistency-reviewer` gegen `develop` (`5db593b53`), nur lesend; kein Test, kein Scanner und kein Build ist gelaufen, Zählungen sind Hand-Nachzählungen per Suche. Auslöser: die Kriterien-Edits vom 2026-12-25, die Entscheidung vom 2026-12-26 und F-30 auf `develop`.

**Verdikt: nichts blockiert `ready`**, sobald die Überschneidung mit F-9 begründet ist (dieser Abschnitt).

**Register.** `_KNOWN_OPEN` (`test_recurrence_boundary_check.py:390-443`) trägt weiter 9 Einträge mit 11 Stellen, an denselben Zeilen wie am 2026-12-25. F-30 hat keine Stelle hinzugefügt und keine bewegt. Nicht belegt ist, ob der Scanner darüber hinaus eine Stelle meldet, die nur über den Funktionsnamen zählt.

**Überschneidung mit F-9 (proceed).** F-9 `acceptance-4` schreibt die nächste Fälligkeit beim Abschluss über die `RecurrenceEngine` fort (`atomic-completion-transition.md:88`). Es ist verschiedene Arbeit an derselben Stelle: F-9 (Sprint 12) zieht den Folgetermin in die Transaktion und nutzt die Rechnung, die dann gilt; F-7 tauscht danach nur die Rechnung und trägt F-9s Tests in der Paritätswache. F-9 stellt die zwei Stellen in `care_reminder_engine.py:601-602` nicht um; sonst erzwänge der Obsoleszenz-Test den Registereintrag schon in Sprint 12. Zusammenlegen wäre schlechter, weil F-9 den Wertsatz seines Sprints trägt.

**Überschneidung mit F-30 (proceed), berichtigt.** Der Absatz vom 2026-12-25 beschreibt den geplanten Bau. Geliefert hat F-30 kein Umterminieren in `_retime_care_task`, sondern eine Wache (`care_reminder_service.py:881`: eine verschobene Aufgabe bleibt stehen), die Übersichts-Regel (`:1801-1809`, `:1863-1864`) und einen eigenen Pfad (`watering_deferral_engine.py`, `watering_deferral_service.py`). F-7 übernimmt deshalb nichts in acceptance-2; es muss Wache und Übersichts-Regel beim Umbau erhalten (acceptance-5, Suiten dort benannt).

**Überschneidung mit F-37 (proceed).** Unverändert gegenüber dem 2026-12-25; F-37 besitzt das Schlummer-Datum, F-7 den Rechenweg.

**Überschneidung mit F-10 (proceed).** F-10 (Sprint 11) schaltet das Gate für Benachrichtigungs-Writes und legt den Abschnitt in `BACKEND.md` an; F-7 schaltet das Gate für Termin-Berechnungen (acceptance-6) und ergänzt einen Satz (acceptance-7). Reihenfolge F-10 vor F-7. Drei Stellen nennen noch F-10 als das Feature, das den Hook für Grenze (a) verdrahtet, und sind bei der Umsetzung zu berichtigen: `test_recurrence_boundary_check.py:497, :505`, `scripts/check_recurrence_boundary.py:118`, `.taskfiles/checks.yaml:150-151`.

**Engine-Erweiterung (drift, proceed).** `next_occurrence` liefert strikt nach `after` (`recurrence_engine.py:90-99`). Drei Fälle brauchen einen ersten Termin auf dem Ziel selbst: Schlummern, die Gießplan-Vorschau (`get_next_watering_dates` liefert `from_date` mit) und der erste Sukzessionssatz (Versatz 0; `fixed_interval_rule(0)` liefert `None`). F-7 erweitert dafür die Engine. acceptance-2 nennt deshalb nicht mehr die Form „`DTSTART` = Snooze-Ziel“, sondern das beobachtbare Ergebnis.

**Außerhalb der Grenze, benannt.** `weather_fetch_service.py:121` (`_due_at`) rechnet den Takt eines Systemjobs; `watering_deferral_engine.py:91` datiert einmalig um. Beide sind keine Kadenzen im Sinn von ADR-008 und bleiben außerhalb der `RecurrenceEngine`. Wer `following_day` dort umbenennt, kann den Hook aus acceptance-6 auslösen und braucht dann einen Marker wie in `ical_generator.py:60`.

**Verschobene Zeilenanker.** `task_service.py:2103` → `:2135`; `:2093-2103` → `:2114-2137`; `:1175` → `:1192`. `care_reminder_service.py:2310-2348` → `:2338-2388`; `:2326-2331` → `:2354-2359`; `:2350-2360` → `:2378-2388`; `:2343-2348` → `:2371-2376`; `:845-890` → `:850-898`; `:1035-1078` → `:1044-1087`. `REQ-022:1006` → `:1008`; `:1011` → `:1015`. `REQ-006:190` → `:191`. Die älteren Absätze nennen den Stand ihres Laufs.

**Testbarkeit.** acceptance-1: die Zählung ist mechanisch, „jeder Pfad bezieht Termine aus der Engine“ braucht je Pfad einen Test, weil null auch über Marker erreichbar ist. acceptance-3: einen Test „Mo/Mi/6 → Di“ für beide Pfade hat der Lauf per Namenssuche nicht gefunden. acceptance-6: Der Scanner ist heute kein Hook (`.taskfiles/checks.yaml:148`). acceptance-7 ist nur per Review prüfbar und hängt an F-10.

**Vom Lauf nicht geprüft.** Scanner- und Testlauf; `watering_task_purity.py` und die F-30-Testdateien (nur Existenz); ob Saison- und Winteraufgaben vollständig über `calculate_due_date` laufen; Bestandstests für Sukzession, Inspektion, Tank und Gießplan-Vorschau.

**Stand.** F-7 ist `ready` und für Sprint 13 geplant (`verifies_sprint_value: acceptance-1`). Die offene Frage zum Anker ist am 2026-12-26 entschieden.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: drift
      target: src/backend/app/domain/engines/recurrence_engine.py:42
      resolution: proceed
      evidence: "yearly_rule_on pinnt Monat und Tag, 'so a task completed late still falls due on the same day next year instead of drifting with its completion' (:45-47), genutzt in task_service.py:1175 (REQ-053 GP-FR-087). acceptance-3 und R5 verlangten 'einheitlich abschluss-verankert'."
      rationale: "Aufgelöst durch Betreiberentscheidung 2026-12-25: acceptance-3 gilt nur für Intervall-Regeln; jährliche Regeln bleiben am Kalendertag."
    - kind: drift
      target: src/backend/app/domain/services/ical_generator.py:62
      resolution: proceed
      evidence: "Unter src/backend/app trägt keine *ical*/*calendar*-Datei eine RRULE-Ausgabe (einziger Treffer ist ein Kommentar); 'exportierte RRULE-Serien behalten ihre Form' zertifiziert nichts."
      rationale: "Aufgelöst durch Betreiberentscheidung 2026-12-25: acceptance-4 gestrichen."
    - kind: drift
      target: .audits/adr-008-phase-0-inventory/2026-09-01-inventory.md:218
      resolution: revisit-after Betreiberentscheidung, ob Poll-und-Vergleich-Kadenzen unter Grenze 1 fallen
      evidence: "§4.3 nennt zwei Kadenzen ohne Datumsarithmetik (watering_schedule_engine.is_watering_due, actuator_control_engine._evaluate_schedule) und sagt: 'eine Entscheidung, die Phase 1 treffen muss'. Kein Kriterium von F-7 trifft sie; acceptance-1 bindet nur an die Zählung, die beide nicht sieht."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 (ready, Sprint 6) baut ein Umterminieren mit Zieldatum in _retime_care_task/_compute_care_reschedule (care_reminder_service.py:845-890, :1035-1078), denselben Funktionen, die F-7 acceptance-2 umbaut; der F-7-Reseed als Vertrag ist in F-30 als überholt gekennzeichnet (rain-deferred-watering-reminder.md:244)."
      rationale: "Verschiedene Arbeit an derselben Stelle; Reihenfolge F-30 vor F-7. Absatz in '## Consistency notes'."
    - kind: prior-art
      target: spec/req/REQ-022_Pflegeerinnerungen.md:1006
      resolution: proceed
      evidence: "REQ-022 v3.0 nennt 'ein eigenes timedelta(days=interval) im Service ist ein Defekt' und verweist die Care-Vorschübe an den ADR-008-Strang (:1011). F-7 setzt eine inzwischen normierte Grenze durch."
```

### Umsetzung 2026-12-31

**Zwölf Stellen im Backend, nicht elf.** `CareReminderService.snooze_reminder` rechnete den neuen Termin der Aufgabe ein zweites Mal (`today_utc() + timedelta(days=days)`); der Prüfer kannte die Namen nicht. Er folgt jetzt Dauern und Zahlen hinter einem Namen und kennt Multiplikation, `relativedelta`, gerechnete Kalenderteile und AQL. Neu gemeldet wurden so vier Stellen ohne Kadenz (zweimal Karenz, Suchfenster, Wetterabruf); sie tragen eine Begründung.

**Eine Stelle im Frontend.** Die Annahme „the frontend computes no due dates today“ im Prüfer war falsch: Die Pflanzenseite rechnete „Nächstes Gießen“ ohne offene Gießaufgabe selbst.

**Betreiberentscheidung 2026-12-31 (Issue #1061).** Die Pflanzenseite übernimmt den nächsten Gießtermin vom Server. Die API bekommt dafür ein zusätzliches Feld (`next_watering_on` in der Profil-Antwort), Bestehendes ändert sich nicht. Wo die Seite ab einem Verschieben gerechnet hat, wechselt das Datum auf das der Erinnerung; das ist die gewollte Ausnahme von „niemand sieht ein anderes Datum als vorher“. Eine Pflanze, deren Gieß-Erinnerung noch nie beantwortet wurde und die keine offene Gießaufgabe hat, zeigt wie bisher kein Datum.

**Bruchteile von Tagen.** Das Inspektionsintervall ist skaliert (5,6 oder 1,848 Tage). `INTERVAL` ist ganzzahlig, die Regel lautet dann `FREQ=SECONDLY`; Ein einzelner Schritt (`after_interval`) schreibt und liest keine Regel mehr: Die Jahresvorschau für 200 Pflanzen brauchte dafür gut eine Sekunde, jetzt unter 0,1. Ein Test hält beide Rechnungen gleich.

## Risks

- Die Snooze-Ablösung berührt dokumentiertes Verhalten — der bestehende
  Docstring-Kontrakt in `care_reminder_service.py` muss mitgezogen werden,
  sonst widersprechen Code-Kommentar und Implementierung.
- Verhaltensparität (acceptance-5) ist die Wache gegen stille Semantikwechsel;
  schlägt eine Bestandssuite an, ist das ein Befund, keine anzupassende Suite.
- Die `RecurrenceEngine` kann heute keinen ersten Termin auf dem Ziel selbst
  liefern (`recurrence_engine.py:90-99`); F-7 erweitert sie dafür. Ein Umweg
  über `from_date - timedelta(days=1)` am Aufrufort wäre wieder eine Stelle,
  die der Scanner zählt.

## Open questions

- **Beantwortet (Betreiberentscheidung 2026-12-25, vierte Runde, Issue #1061):** Poll-und-Vergleich-Kadenzen ohne Datumsarithmetik fallen nicht unter Grenze 1. `watering_schedule_engine.is_watering_due` und `actuator_control_engine._evaluate_schedule` (Phase-0-Inventar `.audits/adr-008-phase-0-inventory/2026-09-01-inventory.md:218`, §4.3) bleiben außerhalb der `RecurrenceEngine`, weil sie gegen einen Zeitplan vergleichen und keinen Folgetermin berechnen. Die Frage blockiert `ready` nicht mehr.
- **Beantwortet (Betreiberentscheidung 2026-12-26, Issue #1061):** Der Anker wird nicht vereinheitlicht. Der Task-Pfad verankert weiter am Zeitpunkt des Abschlusses, der Care-Pfad am Datum um Mitternacht; keine Verhaltensänderung, keine Migration.
