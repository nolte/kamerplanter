---
number: 13
status: closed
started: 2026-12-31
ended: 2026-12-31
value_statement: Jeder wiederkehrende Termin – Aufgabe, Pflege, Aussaatfolge, Inspektion, Tank-Wartung – wird nach derselben Regel fortgeschrieben; niemand sieht andere Termine als vorher.
artifact_ref: "develop@56b46baa (PR #3492)"
last_commit: 56b46baa8992ad776946a497ce4a5e3ecff50896
roadmap_items: [R-15]
features: [F-7]
---

## Goal

Wann etwas das nächste Mal fällig ist, rechnen heute elf Stellen selbst aus,
neben der `RecurrenceEngine`. Zwei Kopien derselben Regel laufen auseinander,
sobald eine angefasst wird (#508–#511). Nach diesem Sprint berechnet die Engine
jeden Folgetermin; die Pflege-Engine sagt nur noch, wie groß das Intervall ist.
Für Nutzer ändert sich kein Termin (R-15, ADR-008 Grenze 1, Issue #1061).

Der Sprint enthält ein Feature:
[F-7](../features/unify-recurrence-engine.md). Es schaltet zugleich das Gate
für Termin-Berechnungen im Pflicht-Check scharf und entfernt das Register der
offenen Stellen (aus dem stornierten F-38 übernommen).

**Der Wertsatz ist vom Betreiber vorgegeben (2026-12-25, sechste Runde, Issue
#1061), im Wortlaut.** Die Planung vom 2026-12-26 hatte ihn durch einen eigenen
Vorschlag ersetzt und vermerkt, der Wortlaut sei nicht bestätigt; das war
falsch und ist am 2026-12-27 auf Betreiberentscheidung zurückgenommen. Dass ein
neuer abweichender Rechenweg im Pflicht-Check scheitert, steht nicht im
Wertsatz, bleibt aber Kriterium (F-7 `acceptance-6`). Nach dem Start des
Sprints ist der Satz nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-7 `acceptance-1`**: Die Zählung der
Termin-Berechnungen außerhalb der Engine steht auf null, und jeder Kadenz-Pfad
bezieht seine Termine aus der Engine.

**Reihenfolge der Sprints.** Sprint 13 kann erst starten, wenn die Sprints 7
bis 12 weder `planned` noch `active` sind. F-7 setzt auf F-10 und F-37
(Sprint 11) und auf F-9 (Sprint 12) auf und hält deren Tests grün.

## Features

- [F-7](../features/unify-recurrence-engine.md) — status: ready

## Out of scope

- Den Anker vereinheitlichen: Aufgaben bleiben am Zeitpunkt, Pflege-Erinnerungen am Datum des Abschlusses verankert (Betreiberentscheidung 2026-12-26).
- Poll-und-Vergleich-Kadenzen ohne Datumsarithmetik (`watering_schedule_engine.is_watering_due`, `actuator_control_engine._evaluate_schedule`) (Betreiberentscheidung 2026-12-25).
- Der Takt des Wetterabrufs (`weather_fetch_service._due_at`) und das einmalige Umdatieren nach Regen (`watering_deferral_engine`).
- Der Kalender-Export: Er schreibt keine RRULE (acceptance-4 gestrichen).
- Jede sichtbare Terminänderung; das Schlummer-Datum legt F-37 fest.

## Risks

- **Verhaltensparität ist die einzige Wache.** Für Sukzession, Inspektion, Tank-Wartung und Gießplan-Vorschau hat der Konsistenzlauf nicht geprüft, ob Bestandstests die Termine pinnen; fehlen sie, sind sie vor dem Umbau zu schreiben.
- **Die Engine muss erweitert werden.** Sie liefert heute keinen ersten Termin auf dem Ziel selbst (`recurrence_engine.py:90-99`); drei Pfade brauchen das.
- **Null ist auch über Marker erreichbar.** Die Zählung allein belegt nicht, dass ein Pfad die Engine nutzt; F-7 `acceptance-1` verlangt deshalb je Pfad einen Test.
- **Spät im Plan.** Zwischen Konsistenzlauf (2026-12-26) und Start liegen sechs Sprints; die Feature-Spec empfiehlt nach mehr als zwei Sprints einen neuen Lauf vor dem Start.
- **`BACKEND.md`.** F-7 `acceptance-7` ergänzt einen Abschnitt, den F-10 erst anlegt.

## Review notes

_Populated by `sprint-review` at closure._
