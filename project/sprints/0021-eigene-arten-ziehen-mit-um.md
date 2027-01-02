---
number: 21
status: closed
started: 2027-01-01
ended: 2027-01-01
value_statement: Beim Umzug kommen eigene Arten mit ihren Phasen und Zielen mit, und klappt ein Umzug nicht, sagt die Seite, woran es liegt und was zu tun ist.
artifact_ref: "develop@b34a821e (PR #3509)"
last_commit: b34a821e2e0b0e8ada744b0a1230d6158663eb19
roadmap_items: [R-29]
features: [F-62, F-57]
---

## Goal

Nach Sprint 20 zieht ein Garten um, aber ein eigener Lebenszyklus einer eigenen
Art bleibt zurück, und die Import-Seite erklärt eine Ablehnung nur knapp. Dieser
Sprint schließt beides (R-29, Issue #3393).

Zuerst kommt [F-62](../features/tenant-archive-own-species.md) (eigene Arten vollständig), danach
[F-57](../features/tenant-import-refusal-guidance.md) (verständliche Ablehnung und Runbook). F-57
steht am Schluss, weil es alle Ablehnungsgründe zeigt und einer davon („eigene
Art gibt es hier schon“) erst mit F-62 entsteht.

**Der Wertsatz ist vom Betreiber am 2026-12-31 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-62 `acceptance-1`**: Eine eigene Art
mit eigenem Lebenszyklus ist nach dem Umzug vollständig da. Den zweiten Satzteil
belegt F-57 `acceptance-1`.

**Betreiberentscheidung 2026-12-31 (Issue #3393).** Eigene Arten und ihre
Lebenszyklen reisen mit; ist der Name im Ziel vergeben, wird abgelehnt. Die
Meldung nennt den Eintrag und den nächsten Schritt.

**Reihenfolge der Sprints.** Der Sprint folgt auf Sprint 20 und braucht F-56.

**Kein MVP.** R-29 trägt `mvp: false`. Ein Feature eines solchen Eintrags kann
erst nach `in_progress` gehen, wenn `project/mission.md` `mvp_status:
stabilised` führt (Feature-Spec §Lifecycle and gates). Heute steht dort
`in_progress`; ohne Ausnahme des Betreibers startet der Sprint vorher nicht.

## Features

- [F-62](../features/tenant-archive-own-species.md) — status: done (PR #3504, develop@3d0346ac; parallel zu Sprint 14 umgesetzt; der Sprint ging deshalb direkt von `planned` auf `closed`, weil nur ein Sprint `active` ist)
- [F-57](../features/tenant-import-refusal-guidance.md) — status: done (PR #3509, develop@b34a821e)

## Out of scope

- Reste eigener Lebenszyklen aus schon gelöschten Gärten aufräumen.
- Eine Kopie neben dem Original in derselben Installation, wenn der Garten eigene Arten hat.

## Risks

- **Ein Umzug kann weiter scheitern,** wenn ein anderer Garten im Ziel dieselbe eigene Art hat; der Wertsatz verspricht nur die Erklärung.
- **Namen aus fremden Archiven** sind ungeprüfte Eingaben (F-57).
- **Löschumfang wächst:** Mit einem Garten verschwinden auch die Lebenszyklen seiner eigenen Arten (F-62 `acceptance-4`).

## Review notes

_Populated by `sprint-review` at closure._
