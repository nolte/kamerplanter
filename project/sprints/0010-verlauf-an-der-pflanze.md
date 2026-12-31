---
number: 10
status: active
started: 2026-12-31
ended: null
value_statement: Wer eine Pflanze öffnet, sieht im Tab „Verlauf“ chronologisch, was mit ihr passiert ist – Gießen, Düngen, Phasenwechsel, Fotos, Tagebuch – samt Herkunft; auch für Pflanzen, die es schon vorher gab.
artifact_ref: null
last_commit: d79293b2073c8bd79fb9f8bbc8fb37a7f49fb147
roadmap_items: [R-23]
features: [F-25, F-27, F-26]
---

## Goal

Was mit einer Pflanze passiert ist, steht heute verteilt in Tagebuch,
Gießprotokoll, Phasenverlauf und Fotos. Nach diesem Sprint sammelt ein
Ereignisindex die Ereignisse aus ihren Quellen, ohne einen zweiten
Erfassungsweg, und der Tab „Verlauf“ zeigt sie je Pflanze chronologisch mit
Herkunftskennzeichen; der Bestand wird nachgetragen (R-23, REQ-055 §10, §11,
§37 Welle 1). Der Verlauf ist ohne jede Social-Funktion nützlich und die
Grundlage für das öffentliche Pflanzenprofil (R-24) und Mastodon (R-25), an
denen die Issues #2140 und #2141 hängen.

Der Sprint enthält drei Features in dieser Reihenfolge (Betreiberentscheidung
2026-12-25, Issue #2140):
[F-25](../features/plant-event-recorder.md) (Recorder und Anbindungs-Inventar),
dann [F-27](../features/plant-timeline-tab.md) (Tab und Lese-Route
`GET …/timeline`), zuletzt [F-26](../features/plant-event-backfill.md)
(Nachtragen, Abgleich, Knopf samt Rollengrenze).

**Der Wertsatz ist vom Betreiber am 2026-12-25 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-27 `acceptance-1`**: Der Tab
„Verlauf“ zeigt die Ereignisse einer Pflanze, das Neueste zuerst, je Zeile mit
Symbol, Kurztext, Datum, Herkunftskennzeichen und Link zur Quelle. Der Satzteil
„auch für Pflanzen, die es schon vorher gab“ ist nur über F-26 `acceptance-1`
gedeckt (siehe „Risks“).

**Reihenfolge der Sprints.** Sprint 10 kann erst starten, wenn die Sprints 6
bis 9 weder `planned` noch `active` sind.

## Features

- [F-25](../features/plant-event-recorder.md) — status: in_progress
- [F-27](../features/plant-timeline-tab.md) — status: in_progress
- [F-26](../features/plant-event-backfill.md) — status: ready

## Out of scope

- Öffentliches Pflanzenprofil, teilbarer Link, Allowlist-Projektion und die Sichtbarkeit je Ereignis (R-24, Issue #2141) — R-24, geplant als Sprints 14 und 15, MVP (Betreiberentscheidung 2026-12-26, löst die vom 2026-12-25 ab).
- Mastodon-Anbindung, Credential-Store und Outbound-Budget (R-25, Issues #2140, #2141) — geplant als Sprints 16 bis 18, MVP (Betreiberentscheidung 2026-12-26).
- Sensor-Ereignisse, KI-Texte und weitere Wellen (R-26).
- Ein neuer Ereignistyp für das vorzeitige Schossen — nicht nötig; ein Wechsel nach „Schossen“ (F-35, Sprint 8) ist ein gewöhnlicher Phasenwechsel.
- Der Ereignisindex im Mandanten-Archiv — ausgeschlossen, Neuaufbau nach Import über F-26 (Betreiberentscheidung 2026-11-17).
- Nachtragen von Umsetz-Ereignissen zwischen Slots (REQ-055 O-19).

## Risks

- **Der Verifizierer deckt den Wertsatz nicht allein.** F-27 `acceptance-1` zeigt den Verlauf; „auch für Pflanzen, die es schon vorher gab“ steht in F-26 `acceptance-1`. Beim Schließen ist es erfüllt, solange F-26 im Sprint bleibt.
- **Zwischen F-27 und F-26 ist der Verlauf bestehender Pflanzen leer**, und der Knopf zum Nachtragen fehlt bis F-26 (Folge der entschiedenen Reihenfolge). Ein Zwischenstand innerhalb des Sprints, kein Endzustand.
- **Abweichung von REQ-055 PS-EVT-015.** Der Recorder läuft nach dem Commit, best-effort; die Spec verlangt ihn in der Transaktion, wo eine besteht, und solche Transaktionen gibt es seit REQ-053. Ob der Spec-Wortlaut geändert oder die Abweichung nur vermerkt wird, ist offen (F-25, Consistency notes).
- **Zwei Quellcollections für eine Handlung.** `care_events` (REQ-053) verweist selbst auf Gieß-, Dünge-, Behandlungs- und Ernte-Ereignisse und kennt Korrektur (supersede) und Storno (void); „genau ein Ereignis je betroffener Pflanze“ braucht dafür eine Regel beim Entwurf (F-25).
- **Phasenwechsel aus der Migration von F-35.** Schließt und legt die Migration Verlaufseinträge neu an, werden daraus Phasenwechsel-Ereignisse zum Migrationszeitpunkt, die niemand ausgelöst hat (F-26).
- **Neuaufbau nach Import** braucht einen neuen Anstoßpunkt im Import und läuft auf der geteilten `bulk`-Queue; sinnvoll nach F-15 (Sprint 7).
- **E2E TC-055-006** erwartet für Bestandsdaten das Symbol „Mensch“; nachgetragene Ereignisse tragen „nachgetragen“. Der Fall wird nur grün, wenn der Seed die Daten nach Einführung des Recorders über die API anlegt (F-27).
- **Nicht geprüfte Stellen:** der Ort des neuen Tests für die Lösch-Kaskade (F-25) und der Pfad für die Herkunft `automation` (REQ-018). Die Konsistenzläufe vom 2026-12-25 haben Code gelesen, keinen Test ausgeführt.

## Review notes

_Populated by `sprint-review` at closure._
