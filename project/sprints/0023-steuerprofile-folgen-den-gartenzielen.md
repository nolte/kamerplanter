---
number: 23
status: planned
started: null
ended: null
value_statement: Wer Steuerprofile nutzt, pflegt Klima- und Lichtziele nur noch an einer Stelle, und das Profil liefert immer die Ziele, die im Garten gelten.
artifact_ref: null
last_commit: null
roadmap_items: [R-30]
features: [F-60]
---

## Goal

Steuerprofile haben heute einen eigenen Satz Zielwerte. Mit den eigenen
Gartenzielen aus Sprint 22 gäbe es zwei Wahrheiten. Nach diesem Sprint nennt ein
Steuerprofil Art und Phase und nimmt seine Ziele aus dem Garten (R-30, Issue
#3460).

Der Sprint enthält nur [F-60](../features/phase-control-profile-targets.md). Er steht allein, weil
er vorhandene Skripte bricht und sich für zugeordnete Profile nicht zurücknehmen
lässt.

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-31** und vom Betreiber
noch nicht im Wortlaut bestätigt. Bis zum Start des Sprints ist er änderbar,
danach nicht mehr.

Der value-verifizierende Nachweis ist **F-60 `acceptance-1`**: Ändert der Garten
ein Ziel, liefert das Profil beim nächsten Abruf den neuen Wert.

**Betreiberentscheidungen 2026-12-31 (Issue #3460).** Vorhandene Profile bleiben,
bis Art und Phase ergänzt sind; danach lehnt die Schnittstelle direkte Zielwerte
ab. Neue Profile müssen Art und Phase nennen.

**Reihenfolge der Sprints.** Der Sprint folgt auf Sprint 22 und braucht F-58.

**Kein MVP.** R-30 trägt `mvp: false`. Ein Feature eines solchen Eintrags kann
erst nach `in_progress` gehen, wenn `project/mission.md` `mvp_status:
stabilised` führt (Feature-Spec §Lifecycle and gates). Heute steht dort
`in_progress`; ohne Ausnahme des Betreibers startet der Sprint vorher nicht.

## Features

- [F-60](../features/phase-control-profile-targets.md) — status: ready

## Out of scope

- Eine Oberfläche für Steuerprofile; es gibt sie nur über die Schnittstelle.
- Geräte nach den Zielen regeln.

## Risks

- **Skripte brechen mit Ansage:** Wer Profile anlegt, muss Art und Phase schon mit dem Update senden. Versionshinweise und API-Referenz nennen es (F-60 `acceptance-6`).
- **Der Wertsatz gilt für zugeordnete Profile.** Alte Profile ohne Art und Phase behalten ihre eigenen Werte.
- **`acceptance-7` ist ungeprüft:** Das Kriterium kam nach dem Schlusslauf der Konsistenzprüfung hinzu. Vor dem Start ist der Lauf zu wiederholen.

## Review notes

_Populated by `sprint-review` at closure._
