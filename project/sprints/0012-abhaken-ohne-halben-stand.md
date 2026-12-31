---
number: 12
status: closed
started: 2026-12-31
ended: 2026-12-31
value_statement: Wer eine Aufgabe abhakt, überspringt oder eine Pflege bestätigt, bekommt den Folgetermin und die passende Benachrichtigung zuverlässig mit – oder bei einem Fehler gar keine Änderung, nie einen halben Stand.
artifact_ref: "develop@29a90dd5 (PR #3491)"
last_commit: 29a90dd56670910da11a03390dd1d96a0368c5ae
roadmap_items: [R-15]
features: [F-9]
---

## Goal

Beim Abhaken einer Aufgabe schreibt die App heute in mehreren Schritten:
Abschluss, Folgetermin, Benachrichtigung, Spiegel der Pflege-Bestätigung.
Scheitert einer davon, bleibt ein halber Stand – eine erledigte Aufgabe ohne
Folgetermin oder eine Benachrichtigung zu einer Aufgabe, die nicht mehr offen
ist. Nach diesem Sprint laufen Abhaken, Überspringen und Bestätigen über den
einen vorhandenen Abschluss-Übergang und schreiben in einer Transaktion: alles
oder nichts (R-15, ADR-008 Grenze 4, Issue #1061).

Der Sprint enthält ein Feature:
[F-9](../features/atomic-completion-transition.md). Es erweitert
`TaskService.complete_task` und seinen Repository-Vertrag; ein neuer Dienst
entsteht nicht (Betreiberentscheidung 2026-12-25).

**Der Wertsatz ist vom Betreiber am 2026-12-25 freigegeben** (Issue #1061,
vierte Runde), im Wortlaut des Vorschlags der Planung. Nach dem Start des
Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-9 `acceptance-2`**: Ein erzwungener
Fehlschlag eines beliebigen Einzel-Writes hinterlässt keinen Teilzustand.

**Sichtbare Änderung (Betreiberentscheidung 2026-12-25, fünfte Runde).** Wer
eine Pflegeaufgabe über die Aufgabenliste abhakt oder ein Gießen ins
Gießprotokoll einträgt, löst danach dasselbe aus wie die Bestätigung über die
Pflege-Erinnerung: Die App lernt das Gießintervall und kündigt die Folgeaufgabe
an; ein nachgetragener Protokoll-Eintrag lernt aus seinem Gießdatum (sechste
Runde; F-9 `acceptance-1`).

**Reihenfolge der Sprints.** Sprint 12 kann erst starten, wenn die Sprints 6
bis 11 weder `planned` noch `active` sind. F-9 setzt auf F-37 (Sprint 11) auf
und hält dessen Test zum Folgetermin grün.

## Features

- [F-9](../features/atomic-completion-transition.md) — status: ready

## Out of scope

- Wiederöffnen einer Aufgabe: ADR-008 zählt es zum einen Übergang, F-9 schließt es aus (siehe „Risks“).
- Die Kanalzustellung (Home Assistant, E-Mail, Web Push) — nie Teil der Transaktion (F-9 `acceptance-6`).
- Abhängigkeiten zwischen Aufgaben — werden nicht gebaut.
- Die eine Wiederholungs-Engine (F-7) — eigener späterer Sprint; F-9 nutzt die vorhandene `RecurrenceEngine`.
- Änderungen an den HTTP-Verträgen — F-9 `acceptance-8` hält sie fest.

## Risks

- **Ein Feature, ein großer Umbau.** F-9 berührt drei große Services; die Umsetzung sollte kantenweise erfolgen (erst der Folgetermin, dann Überspringen, dann die Pflege-Bestätigung), jede Kante rot-zuerst.
- **Doppelter Folgetermin nach Wiederöffnen.** `_create_next_recurring_task` hat keine Dublettenprüfung; ein erneuter Abschluss nach dem Wiederöffnen legt nach Lesart des Konsistenzlaufs einen zweiten Folgetermin an (gelesen, nicht nachgestellt). F-9 `acceptance-7` deckt nur die Wiederholung mit derselben Kennung. Ausgelagert als Issue #3367 (Betreiberentscheidung 2026-12-25): Der Folgetermin bleibt beim Wiederöffnen, ein erneutes Abhaken legt keinen zweiten an; Behebung unabhängig von diesem Sprint.
- **Gelerntes Intervall auf zwei weiteren Wegen.** Lernen auch das Abhaken über die Aufgabenliste und der Eintrag im Gießprotokoll, ändern sich Gießtermine für Nutzer, die bisher nur dort bestätigen.
- **Kopplung an Sprint 9.** Die Pflege-Widgets (F-24) rufen Bestätigen, Verschieben und Abhaken auf; F-9 `acceptance-8` hält die Verträge fest.
- **Kopplung an Sprint 10.** Der Ereignis-Recorder (F-25) läuft nach dem Speichern, best-effort; er wandert nicht in die Transaktion.
- **Sperr- und Timeout-Verhalten** von Stream-Transaktionen über die neu einbezogenen Collections ist nicht erprobt.
- **Das Anforderungs-Artefakt** `project/requirements/adr008-recurrence-consolidation.md` sagt in R1 noch „rescheduled“; Umterminieren ist kein Abschluss und läuft über den Propagationspfad.

## Review notes

_Populated by `sprint-review` at closure._
