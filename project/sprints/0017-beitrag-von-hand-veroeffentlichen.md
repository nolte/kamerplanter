---
number: 17
status: planned
started: null
ended: null
value_statement: Wer ein Konto verknüpft hat, veröffentlicht von Hand einen Beitrag mit Foto und Bildbeschreibung und sieht, ob er angekommen ist.
artifact_ref: null
last_commit: null
roadmap_items: [R-25]
features: [F-49, F-50]
---

## Goal

Nach Sprint 16 ist das Mastodon-Konto einer Pflanze verknüpft, aber es geht
nichts hinaus. Nach diesem Sprint schreibt ein Gärtner im Namen seiner
Pflanze einen Beitrag mit Foto und Bildbeschreibung, veröffentlicht ihn und
sieht im Tab „Veröffentlicht“, ob er angekommen ist. Bevor der erste Beitrag
einen echten Server erreicht, stehen Obergrenzen, das Anhalten durch den
Betreiber und ein Prüftest, der jeden Weg an diesen Grenzen vorbei
ausschließt (R-25, REQ-055 Welle 3, Issue #2141 Teil Budget und Guard).

Der Sprint enthält zwei Features in dieser Reihenfolge:
[F-49](../features/outbound-budget-and-kill-switch.md) und
[F-50](../features/manual-post-publishing.md). Alle Features stehen auf `draft`; ihre Konsistenzläufe stehen aus. Der Sprint kann erst starten, wenn sie `ready` sind.

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-26** und vom Betreiber noch nicht im Wortlaut bestätigt. Bis zum Start des Sprints ist er änderbar, danach nicht mehr.

Der value-verifizierende Nachweis ist **F-50 `acceptance-1`**: Beitrag mit
Fotos und Bildbeschreibung schreiben, veröffentlichen, auf dem Konto und
unter „Veröffentlicht“ mit Link sehen.

**Reihenfolge der Sprints.** Sprint 17 kann erst starten, wenn Sprint 16
abgeschlossen ist. Innerhalb des Sprints kommt F-49 zwingend vor F-50.

## Features

- [F-49](../features/outbound-budget-and-kill-switch.md) — status: draft
- [F-50](../features/manual-post-publishing.md) — status: draft

## Out of scope

- Automatische Beiträge aus Ereignissen, Wochenrückblick, Ruhezeiten — Sprint 18 (F-51).
- Die Garten-Einstellung „wer darf Beiträge freigeben“ — Sprint 18 (F-51), Betreiberentscheidung 2026-12-26.
- Die Liste „Wartet auf dein OK“ — Sprint 18 (F-52).
- Das Sperren eines einzelnen Profils — liegt seit der Betreiberentscheidung vom 2026-12-26 in Sprint 14 (F-42).
- Obergrenzen je Tarif eines Gartens — die Obergrenzen gelten je Installation (Festlegung der Planung, widerruflich).
- Der nur lesende Plattform-Betrachter im Betreiber-Bereich — spezifiziert, nicht umgesetzt (#2179).

## Risks

- **Stoppbedingungen vor der Umsetzung (Go des Betreibers nötig).** Dieser Sprint führt neue schreibende Betreiberaktionen ein (Veröffentlichen anhalten, Server sperren) und erweitert die Rechte der RBAC-Ressource um das Veröffentlichen und Löschen von Beiträgen, abhängig davon, wem ein Konto gehört (`src/backend/app/core/permissions.py`). Neue Step-up-Aktionen (`src/backend/app/domain/services/step_up_service.py`) kommen hier nicht hinzu; die Routen ohne Anmeldung und die einmalige Adresse aus Sprint 14 gelten fort. Diese Punkte ändern Auth- und RBAC-Semantik; ohne ausdrückliches Go des Betreibers beginnt die Umsetzung nicht.
- **Freigabe-Lücke bis Sprint 18.** Die Freigabe-Regel des Gartens kommt erst mit F-51. Bis dahin kann in einem Gemeinschaftsgarten jeder Gärtner von Hand veröffentlichen, auch über ein Konto des ganzen Gartens. Die Funktion ist je Installation abgeschaltet, bis der Betreiber sie einschaltet (`SOCIAL_ENABLED`); sie sollte es bis zum Abschluss von Sprint 18 bleiben. Offene Frage an den Betreiber in F-50.
- **Lücke gegenüber der Spec.** Der nur lesende Plattform-Betrachter fehlt (#2179); den Betreiber-Bereich sieht nur, wer ihn auch ändern darf (F-49).
- **Der Prüftest gegen direkte Aufrufe** erkennt nur Schreibweisen, die er kennt; er braucht eine Gegenprobe.
- **Nicht rückholbar.** Was bei Mastodon steht, lässt sich nicht sicher löschen; andere Server können Kopien behalten.
- **Zustandsfolge eines Beitrags.** Senden, Wiederholen, unklares Ergebnis und Löschen sind der fehleranfälligste Teil der Welle; F-50 liegt mit sieben Kriterien an der oberen Grenze.

## Review notes

_Populated by `sprint-review` at closure._
