---
number: 20
status: closed
started: 2026-12-31
ended: 2027-01-01
value_statement: Wer seinen Garten exportiert, kann ihn in eine andere Kamerplanter-Installation einspielen, und jede Pflanze trägt dort denselben Namen wie zuvor.
artifact_ref: "develop@ce7c9cbb (PR #3497)"
last_commit: ce7c9cbb3f245eff886830445626438bc223ddb7
roadmap_items: [R-29]
features: [F-55, F-56]
---

## Goal

Ein Garten-Archiv nennt Arten, Phasen und andere Katalogeinträge heute mit
internen Nummern. In einer anderen Installation kann dieselbe Nummer etwas
anderes bedeuten. Nach diesem Sprint nennt das Archiv die Einträge beim Namen,
und der Import findet sie darüber oder lehnt ab, bevor etwas geschrieben ist
(R-29, Issue #3393).

Zuerst kommt [F-55](../features/catalogue-natural-keys.md) (eindeutige Namen im Katalog, Liste
der Duplikate für den Admin), danach [F-56](../features/tenant-archive-natural-keys.md) (Namen im
Archiv und im Import).

**Der Wertsatz ist vom Betreiber am 2026-12-31 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-56 `acceptance-1`**: Umzug zwischen
zwei getrennt eingerichteten Installationen mit denselben Namen wie in der Quelle.

**Betreiberentscheidungen (Issue #3393).** Namen statt fester Nummern
(2026-12-28). Archive ohne Namen werden abgelehnt, Duplikate klärt der Admin, ein
fehlender Eintrag lehnt den Import ab (2026-12-31).

**Reihenfolge der Sprints.** Der Sprint folgt auf Sprint 19. Er setzt außerdem F-61 voraus:
Das Archiv muss jeden Verweis kennen. F-61 wird außerhalb der Sprints gebaut und
muss vor F-56 `done` sein.

**Kein MVP.** R-29 trägt `mvp: false`. Ein Feature eines solchen Eintrags kann
erst nach `in_progress` gehen, wenn `project/mission.md` `mvp_status:
stabilised` führt (Feature-Spec §Lifecycle and gates). Heute steht dort
`in_progress`; ohne Ausnahme des Betreibers startet der Sprint vorher nicht.
Die Ausnahme hat der Betreiber am 2026-12-31 erteilt.

## Features

- [F-55](../features/catalogue-natural-keys.md) — status: ready
- [F-56](../features/tenant-archive-natural-keys.md) — status: ready

## Out of scope

- Eigene Lebenszyklen eigener Arten und die ausführliche Ablehnung auf der Import-Seite — Sprint 21 (F-62, F-57).
- Fehlende Einträge im Import von Hand zuordnen, Inhalte gleichnamiger Einträge vergleichen, in einen bestehenden Garten zusammenführen — nicht geplant.

## Risks

- **Alte Sicherungen werden wertlos.** Ein Archiv ohne Namen lässt sich nicht mehr einspielen, auch nicht in derselben Installation. Versionshinweise und Runbook müssen das vor der Auslieferung sagen.
- **Der Wertsatz verschweigt eine Bedingung:** Fehlt ein Eintrag im Ziel oder ist er doppelt, lehnt der Import ab, bis der Admin ihn geklärt hat (F-56 `acceptance-3`, `acceptance-4`).
- **Duplikate in der Produktion** sind nicht geprüft; davon hängt ab, wie viel der Admin aufräumen muss.
- **Migration in F-55:** Vor einer Rücknahme muss `down` laufen, bevor das alte Image startet.

## Review notes

_Populated by `sprint-review` at closure._
