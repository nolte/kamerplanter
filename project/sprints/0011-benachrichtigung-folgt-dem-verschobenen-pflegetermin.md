---
number: 11
status: closed
started: 2026-12-31
ended: 2026-12-31
value_statement: Verschiebt sich ein Pflegetermin – durch Phasenwechsel, gelerntes Gießintervall oder Schlummern –, zeigt die Benachrichtigung den neuen Termin statt des alten.
artifact_ref: "develop@dc1699c1 (PR #3485)"
last_commit: dc1699c13465577f01d3850f47f8adf871135f2d
roadmap_items: [R-15]
features: [F-8, F-37, F-10]
---

## Goal

Aufgabe, Pflege-Erinnerung und Benachrichtigung sind drei Sichten auf denselben
Termin. Ändert sich der Termin an einer Stelle, ohne dass die anderen
mitziehen, mahnt die App etwas an, das nicht mehr fällig ist, oder schweigt zu
etwas, das fällig wird (#548, #619, #622). Nach diesem Sprint zieht die
Benachrichtigung in den noch offenen Fällen mit: beim Wachstumsphasenwechsel,
bei einem gelernten Gießintervall, beim Schlummern einer Erinnerung und beim
Folgetermin einer wiederkehrenden Aufgabe (R-15, ADR-008 Grenze 3, Issue #1061).

Der Sprint enthält drei Features:
[F-8](../features/unify-notification-propagation.md) (Rest: Phasenübergang und
gelerntes Intervall; drei seiner Kriterien sind seit PR #3131 und #3134 belegt),
[F-37](../features/propagate-moved-due-dates.md) (Schlummern und Folgetermin)
und [F-10](../features/freeze-recurrence-propagation-boundaries.md) (der
Scanner für Benachrichtigungs-Writes als Pflicht-Check, der Abschnitt im
Backend-Styleguide, ADR-008 in der Doku).

**Der Wertsatz ist vom Betreiber am 2026-12-25 freigegeben** (Issue #1061,
vierte Runde) und am selben Tag, vor dem Anlegen dieser Datei, um den Fall
„abhängige Aufgabe“ gekürzt worden (fünfte Runde): Die App legt keine
Abhängigkeiten zwischen Aufgaben an, der Fall tritt nicht ein. Nach dem Start
des Sprints ist der Wertsatz nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-8 `acceptance-4`**: Phasenübergang
und gelerntes Intervall terminieren die offene Aufgabe um und ziehen die
Benachrichtigung im selben Zug nach. Das Schlummern aus dem Wertsatz ist nur
über F-37 `acceptance-3` gedeckt (siehe „Risks“).

**Betreiberentscheidungen 2026-12-25, die diesen Sprint tragen** (Issues
#1061, #3266): R-15 ist von „zurückgestellt“ genommen und MVP; F-37 ist aus F-8
abgeteilt; ein Schlummern durch den Nutzer ersetzt eine Regenverschiebung aus
F-30; F-10 behält nur die heute schaltbare Grenze.

**Reihenfolge der Sprints.** Sprint 11 kann erst starten, wenn die Sprints 6
bis 10 weder `planned` noch `active` sind. F-8 `acceptance-5` und F-37
`acceptance-3` setzen F-30 (Sprint 6) voraus.

**Start am 2026-12-31.** F-8, F-37 und F-10 sind auf `in_progress` gesetzt und
kommen in einem PR; R-15 ist seitdem `active` und der Wertsatz eingefroren.
`last_commit` nennt den Stand von `develop` beim Start.

## Features

- [F-8](../features/unify-notification-propagation.md) — status: done
- [F-37](../features/propagate-moved-due-dates.md) — status: done
- [F-10](../features/freeze-recurrence-propagation-boundaries.md) — status: done

## Out of scope

- Der atomare Abschluss-Übergang (F-9, Sprint 12): Hier bleibt die Benachrichtigung best-effort nach dem Commit.
- Die eine Wiederholungs-Engine und ihr Pflicht-Check (F-7, in das F-38 aufgegangen ist) — noch `draft`, eigener späterer Sprint.
- Abhängigkeiten zwischen Aufgaben — werden nicht gebaut (Betreiberentscheidung 2026-12-25).
- Gießplan- und Aktor-Zeitpläne — fallen nicht unter die Wiederholungs-Grenze (Betreiberentscheidung 2026-12-25, vierte Runde).
- Weitere Stellen, die einen Termin ohne Benachrichtigung anlegen oder verschieben (Workflow-Aufgaben, Klonen, ruhende Aufgaben, Wiederöffnen) — in F-37 unter „Risks“ benannt, nicht Teil dieses Sprints.

## Risks

- **Der Verifizierer deckt den Wertsatz nicht allein.** F-8 `acceptance-4` weist Phasenwechsel und gelerntes Intervall nach, das Schlummern steht in F-37 `acceptance-3`. Beim Schließen ist es erfüllt, solange F-37 im Sprint bleibt.
- **Der Wertsatz nennt den Folgetermin nicht.** F-37 `acceptance-2` (der Folgetermin einer wiederkehrenden Aufgabe bekommt eine Benachrichtigung) ist neues sichtbares Verhalten: eine Benachrichtigung, die heute niemand bekommt.
- **F-10 ist für Nutzer unsichtbar** (Pflicht-Check, Styleguide, Doku); es sichert das Ergebnis des Sprints gegen Rückfall und trägt nichts zum Wertsatz.
- **Benachrichtigungszeilen existieren nicht immer.** Für Pflege-Erinnerungen entsteht eine Zeile nur, wenn ein Nutzer sie ausgelöst hat; ohne Zeile wird keine angelegt (F-37 `acceptance-3`). „Zeigt den neuen Termin“ gilt für vorhandene Benachrichtigungen.
- **Schlummer-Datum (Betreiberentscheidung 2026-12-25, sechste Runde).** F-37 `acceptance-3` rechnet „der spätere von heute und bisheriger Fälligkeit, plus N“; für noch nicht fällige Erinnerungen ändert sich damit die heutige Rechnung, REQ-022 wird beim Umsetzen angeglichen.
- **Issue #3367 vorher beheben.** Ein erneutes Abhaken nach dem Wiederöffnen legt vermutlich einen zweiten Folgetermin an; mit F-37 `acceptance-2` bekäme er eine zweite Benachrichtigung.
- **Kopplung an F-9 (Sprint 12).** F-37 und F-9 fassen dieselbe Stelle an (Folgetermin); die Abgrenzung steht in beiden Dateien, F-9 muss F-37s Test grün halten.
- **Deckentest.** Mit dem Hook aus F-10 entfällt der Deckentest des Scanners, der Pin auf `escalate_overdue` bleibt (Festlegung der Planung, widerrufbar).
- **Die Konsistenzläufe vom 2026-12-25 haben Code gelesen, keinen Test ausgeführt.** Ob Phasen- und gelerntes Intervall in `CareReminderEngine._get_interval_days` wirklich greifen, ist nicht geprüft.

## Review notes

**Abschluss (2026-12-31): `closed`.** Der Übergang lief über `review` nach
`closed`, im autonomen Lauf mit Betreiberfreigabe vom selben Tag.

**Stand der Features.** F-8, F-37 und F-10 sind `done`, alle Kriterien sind
abgehakt. Die Umsetzung liegt mit PR #3485 auf `develop`. Kein Feature wurde
aus der Liste genommen; es gibt keinen Übertrag. R-15 bleibt `active`: F-9
(Sprint 12) und F-7 (Sprint 13) stehen aus.

**Wertnachweis.** `features/unify-notification-propagation.md`, `acceptance-4`
(abgehakt), belegt durch `test_moved_dates_reach_task_and_notification.py`. Das
Schlummern deckt F-37 `acceptance-3`.

**Browser-Tests.** Kein eigener voller Lauf für #3485; auf dem PR lief
`e2e-smoke`.

**Artefakt.** `develop@dc1699c1 (PR #3485)`, in der Form der Sprints 3 bis 10.
Geprüft: `git rev-parse dc1699c1` →
`dc1699c13465577f01d3850f47f8adf871135f2d`;
`git merge-base --is-ancestor dc1699c1 HEAD` → Exit 0.

**Release-Kette.** Skipped: release-notes-curate / release-publish-trigger;
reason: der Betreiber hat festgelegt, kein Release auszulösen; er stößt die
Veröffentlichung selbst an.

**Blog-Trigger.** Keine unverbrauchten Zurückstellungen
(`project/blog-triggers/` gibt es nicht).
