---
number: 22
status: closed
started: 2026-12-31
ended: 2026-12-31
value_statement: Wer es besser weiß als der Katalog, setzt auf der Pflanzenseite eigene Klima- und Lichtziele für eine Phase und kann jederzeit zum Katalogwert zurück.
artifact_ref: "develop@86643a3d (PR #3490)"
last_commit: 86643a3ddba9d388067051d60a5650078c28accf
roadmap_items: [R-30]
features: [F-58, F-59]
---

## Goal

Die Pflanzenseite zeigt Klima- und Lichtziele aus dem Katalog; ändern kann ein
Garten sie nicht. Nach diesem Sprint setzt er für Art und Phase eigene Werte.
Alles andere folgt weiter dem Katalog (R-30, Issue #3460).

Zuerst kommt [F-58](../features/garden-phase-targets.md) (Speichern, Regeln, eine Quelle für alle
Leser), danach [F-59](../features/garden-phase-targets-ui.md) (Anzeige und Dialog).

**Der Wertsatz ist vom Betreiber am 2026-12-31 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-59 `acceptance-1`**: Wert ändern, als
eigener Wert neben dem Katalogwert sichtbar. Das Zurücksetzen belegt F-59
`acceptance-2`.

**Betreiberentscheidungen (Issue #3460).** Eine Quelle je Garten, Geltung Art und
Phase, nur geänderte Felder (2026-12-30). Ein eigenes VPD-Ziel gilt trotz
Widerspruch; Ziele sind auf jeder Erfahrungsstufe sichtbar, PPFD, VPD und CO2 im
Dialog ab `expert` oder über „Alle Felder anzeigen“ (2026-12-31).

**Reihenfolge der Sprints.** Der Sprint folgt auf Sprint 21, braucht fachlich aber nichts
aus Sprint 20 und 21. Der Betreiber kann ihn vorziehen, solange er nicht begonnen
ist.

**Kein MVP.** R-30 trägt `mvp: false`. Ein Feature eines solchen Eintrags kann
erst nach `in_progress` gehen, wenn `project/mission.md` `mvp_status:
stabilised` führt (Feature-Spec §Lifecycle and gates). Heute steht dort
`in_progress`; ohne Ausnahme des Betreibers startet der Sprint vorher nicht.

## Features

- [F-58](../features/garden-phase-targets.md) — status: ready
- [F-59](../features/garden-phase-targets-ui.md) — status: ready

## Out of scope

- Steuerprofile — Sprint 23 (F-60).
- Werte je Standort, Durchgang oder einzelner Pflanze; Lichtspektrum und Gießmenge.
- Geräte nach diesen Zielen regeln; Ausgabe in MCP oder Home Assistant.

## Risks

- **Geltung überrascht womöglich:** Ein Wert gilt für alle Pflanzen derselben Art und Phase im Garten. Der Dialog sagt es vor dem Speichern (F-59 `acceptance-3`).
- **Hinweisschwellen** sind Setzungen ohne Quelle (F-58).
- **Umbenannte Phasen:** Ein eigener Wert hängt am Phasennamen und wirkt nach einer Umbenennung nicht mehr.

## Review notes

_Populated by `sprint-review` at closure._
