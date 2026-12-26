---
number: 18
status: planned
started: null
ended: null
value_statement: Ein festgehaltenes neues Blatt wartet als fertiger Entwurf auf das OK und steht nach der Freigabe auf Mastodon.
artifact_ref: null
last_commit: null
roadmap_items: [R-25]
features: [F-51, F-52]
---

## Goal

Nach Sprint 17 veröffentlicht ein Gärtner von Hand. Nach diesem Sprint
erzählt die Pflanze von selbst: Ein festgehaltenes neues Blatt wird zu einem
fertigen Entwurf, der unter „Wartet auf dein OK“ liegt und nach einem Tipp
auf „Freigeben“ auf Mastodon steht. Der Gärtner legt je Art von Ereignis
fest, ob die Pflanze nichts erzählt, erst fragt, gleich erzählt oder einmal
pro Woche zusammenfasst; die Leitung legt fest, wer freigeben darf (R-25,
REQ-055 Welle 3). Mit diesem Sprint ist R-25 vollständig.

Der Sprint enthält zwei Features in dieser Reihenfolge:
[F-51](../features/event-publishing-policy.md) und
[F-52](../features/post-review-queue.md). Alle Features sind nach den Konsistenzläufen vom 2026-12-26 `ready`.

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-26** und vom Betreiber noch nicht im Wortlaut bestätigt. Bis zum Start des Sprints ist er änderbar, danach nicht mehr.

Der value-verifizierende Nachweis ist **F-52 `acceptance-1`**: Ein als
Meilenstein festgehaltenes Ereignis erscheint als Karte unter „Wartet auf
dein OK“ und steht nach „Freigeben“ auf dem verknüpften Konto und unter
„Veröffentlicht“.

**Betreiberentscheidung 2026-12-26.** Die Garten-Einstellung „wer darf
Beiträge freigeben“ liegt vollständig in diesem Sprint — Einstellung und
Durchsetzung zusammen (F-51 `acceptance-5`); REQ-055 §37 ist in v1.6
angeglichen. „Problem melden“ liegt in Sprint 14 (F-42), nicht hier.

**Reihenfolge der Sprints.** Sprint 18 kann erst starten, wenn Sprint 17
abgeschlossen ist; F-51 braucht außerdem die Kennzeichnung nachgetragener
Ereignisse aus Sprint 10 (F-26).

**Abschlussprüfung des Sprints (aus F-52 herausgelöst, Konsistenzlauf 2026-12-26).** Vor dem Schließen laufen alle Browser-Fälle `req055` aus `spec/e2e-testcases/TC-REQ-055.md` gegen den nachgebauten Mastodon-Server grün, und das Security-Review der Welle schließt ohne offenen kritischen Befund (REQ-055 §37, PS-SEC-015). Beides ist kein Akzeptanzkriterium eines Features, sondern Bedingung für den Abschluss dieses Sprints.

**Einschalten erst danach (Betreiberentscheidung 2026-12-26, zweite Runde).** Plant Social bleibt abgeschaltet (`SOCIAL_ENABLED`), bis dieser Sprint geschlossen ist.

## Features

- [F-51](../features/event-publishing-policy.md) — status: ready
- [F-52](../features/post-review-queue.md) — status: ready

## Out of scope

- Beiträge mit KI-Text, Sensor-Meilensteine, weitere Dienste, Profil nach Mastodon übertragen — R-26.
- Das Meldeformular — Sprint 14 (F-42), Betreiberentscheidung 2026-12-26.
- Obergrenzen je Tarif eines Gartens — je Installation (Festlegung der Planung, widerruflich).
- Statistiken von Mastodon (Favoriten, Weiterleitungen) — R-26.

## Risks

- **Stoppbedingungen vor der Umsetzung (Go des Betreibers nötig).** Dieser Sprint macht Rechte von einer Einstellung des Gartens abhängig — wer freigeben, „gleich erzählen“ einstellen und sofort senden darf (`src/backend/app/core/permissions.py`) — und führt eine weitere Step-up-Aktion für das Ändern dieser Einstellung ein (`src/backend/app/domain/services/step_up_service.py`, geschlossenes `Literal`). Die Routen ohne Anmeldung und die einmalige Adresse aus Sprint 14 gelten fort. Diese Punkte ändern Auth- und RBAC-Semantik; ohne ausdrückliches Go des Betreibers beginnt die Umsetzung nicht.
- **Kette im Nachweis.** Der Nachweis hängt an Ereignis → Regel → Entwurf → Karte → Senden → Tab; fällt ein Glied, zeigt der Browser-Test nicht, welches.
- **Zwei Wege zur Freigabe.** Einzelne Freigabe und „Alle freigeben“ müssen dieselbe Regel des Gartens durchsetzen; jeder später ergänzte Weg braucht denselben Negativtest.
- **Nachträglicher Standard.** Die Funktion bleibt bis zum Abschluss dieses Sprints abgeschaltet; nur eine Installation, die sie vorher von sich aus einschaltet, bekommt die Freigabe-Regel nachträglich.
- **Security-Review.** Befunde können den Abschluss des Sprints und damit von R-25 verschieben.
- **Wochenrückblick auf dem Profil** erscheint erst ab diesem Sprint, obwohl REQ-055 §27 ihn ohne Mastodon beschreibt (Festlegung der Planung, widerruflich).

## Review notes

_Populated by `sprint-review` at closure._
