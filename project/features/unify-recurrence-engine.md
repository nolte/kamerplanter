---
id: F-7
title: Jede Wiederholung durch die eine RecurrenceEngine — abschluss-verankert
status: draft
roadmap_item: R-15
sprint: null
created: 2026-08-10
ended: null
verifies_sprint_value: null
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

- [ ] **acceptance-1** Die F-6-Zählung (a) — Next-Occurrence-Berechnungen außerhalb der `RecurrenceEngine` — steht auf null; jeder Kadenz-Pfad (inkl. Sukzession, Inspektion, Tank-Wartung) bezieht Termine aus der Engine.
- [ ] **acceptance-2** Die Care-Engine bestimmt Intervalle (Saison/Phase/adaptiv) und drückt sie als `RRULE` aus; sie enthält keine eigene Datumsarithmetik mehr — Snooze ist eine neu geseedete Regel mit `DTSTART` = Snooze-Ziel, die dokumentierte Alt-Ausnahme ist abgelöst.
- [ ] **acceptance-3** Die Fortschreibung von Regeln ohne BY-Teil ist einheitlich abschluss-verankert (R5 rev. 2026-08-10): ein verspäteter Abschluss verschiebt die nächste Fälligkeit (fällig Mo, erledigt Mi, Intervall 6 → Di), für Care-Reminders und generische Tasks gleichermaßen, per Test gepinnt; Regeln mit BY-Teil (Wochentag, Monatstag, jährlich) bleiben am Kalenderraster (eine spät erledigte Jahresaufgabe ist im nächsten Jahr am selben Tag fällig).
- ~~**acceptance-4**~~ Gestrichen am 2026-12-25 (Betreiberentscheidung): Der Kalender-Export schreibt keine RRULE, das Kriterium hätte nichts belegt. Die Nummer wird nicht neu vergeben.
- [ ] **acceptance-5** Verhaltensparität: die bestehenden Task- und Care-Recurrence-Suiten bleiben grün; kein Nutzer sieht andere Termine als vor der Konsolidierung.
- [ ] **acceptance-6** Der Scanner für Termin-Berechnungen (Grenze a) läuft im Zero-Threshold-Modus als Hook im bestehenden required Job `static / Static CI Tests`; ein synthetischer Verstoß (neue Datumsberechnung einer nächsten Fälligkeit außerhalb der `RecurrenceEngine`) macht den Hook rot; das Register der offenen Stellen ist entfernt (aus F-38 übernommen, 2026-12-25).
- [ ] **acceptance-7** `BACKEND.md` nennt bei der Regel zur Terminautorität, dass sie mechanisch durchgesetzt ist und wie eine begründete Ausnahme am Ort markiert wird (aus F-38 übernommen; den Abschnitt legt F-10 an).

## Test hooks

- **acceptance-1** — F-6-Scanner im Count-Modus: (a) == 0; Ratchet-Test-Obsoleszenz greift — pending
- **acceptance-2** — Unit-Tests Care-Engine (RRULE-Ausgabe; Snooze als Neuaufsetzung; kein timedelta-Vorschub) — pending
- **acceptance-3** — Unit-Test Anker-Semantik (Mo/Mi/6→Di) für beide Pfade; Test, dass eine Jahresregel (`yearly_rule_on`) nach spätem Abschluss am Kalendertag bleibt; Test, dass eine Regel mit `BYDAY` am Wochentag bleibt; Gegenprobe per Mutation, weil beide Hälften vorhandenes Verhalten beschreiben — pending
- **acceptance-4** — entfällt, Kriterium am 2026-12-25 gestrichen (der Export schreibt keine RRULE) — skipped
- **acceptance-5** — Bestehende Recurrence-Suiten (`test_task_service`-Recurrence, Care-Suiten) einschließlich der Tests zu F-30s Umterminieren mit Zieldatum — pending
- **acceptance-6** — pre-commit-Hook-Lauf für `scripts/check_recurrence_boundary.py` im required Job + Selbsttest Zero-Threshold (synthetische Drift → rot); `_KNOWN_OPEN` in `src/backend/tests/unit/test_recurrence_boundary_check.py` entfernt, im selben Change wie der letzte Registereintrag — pending
- **acceptance-7** — Review-Check des BACKEND.md-Abschnitts — pending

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

## Risks

- Die Snooze-Ablösung berührt dokumentiertes Verhalten — der bestehende
  Docstring-Kontrakt in `care_reminder_service.py` muss mitgezogen werden,
  sonst widersprechen Code-Kommentar und Implementierung.
- Verhaltensparität (acceptance-5) ist die Wache gegen stille Semantikwechsel;
  schlägt eine Bestandssuite an, ist das ein Befund, keine anzupassende Suite.

## Open questions

- **Beantwortet (Betreiberentscheidung 2026-12-25, vierte Runde, Issue #1061):** Poll-und-Vergleich-Kadenzen ohne Datumsarithmetik fallen nicht unter Grenze 1. `watering_schedule_engine.is_watering_due` und `actuator_control_engine._evaluate_schedule` (Phase-0-Inventar `.audits/adr-008-phase-0-inventory/2026-09-01-inventory.md:218`, §4.3) bleiben außerhalb der `RecurrenceEngine`, weil sie gegen einen Zeitplan vergleichen und keinen Folgetermin berechnen. Die Frage blockiert `ready` nicht mehr.
- Soll „einheitlich“ in acceptance-3 auch den Anker vereinheitlichen (Zeitpunkt im Task-Pfad, Datum um Mitternacht im Care-Pfad)?
