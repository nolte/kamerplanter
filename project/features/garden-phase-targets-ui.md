---
id: F-59
title: Eigene Phasenziele auf der Pflanzenseite
status: draft
roadmap_item: R-30
sprint: null
created: 2026-12-31
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: null
  agent_version: null
  findings: []
---

## Description

Auf der Pflanzenseite stehen die Klima- und Lichtziele der aktuellen Phase, aber
nur zum Lesen. Wer andere Erfahrungen gemacht hat, kann sie dort nicht festhalten.

Nach dieser Änderung lassen sich die Ziele direkt auf der Pflanzenseite ändern.
Jeder Wert zeigt, ob er vom Garten oder aus dem Katalog stammt, und den
Katalogwert daneben. Einzelne oder alle eigenen Werte lassen sich zurücksetzen.
Der Dialog sagt deutlich, dass eine Änderung für alle Pflanzen dieser Art in
dieser Phase im Garten gilt, nicht nur für diese eine.

Passt ein eigenes VPD-Ziel nicht zu Temperatur und Luftfeuchte, gilt es trotzdem.
Die Seite zeigt daneben, welcher VPD sich aus dem Klima ergibt und welche
Luftfeuchte zum Ziel passen würde.

## Acceptance criteria

- [ ] **acceptance-1** Ein Mitglied mit `grower` oder `lead` ändert auf der Pflanzenseite ein Ziel; die Seite zeigt es als eigenen Wert mit dem Katalogwert daneben, auch auf einer anderen Pflanze derselben Art und Phase.
- [ ] **acceptance-2** Einzelne Werte und alle zusammen lassen sich auf den Katalog zurücksetzen; danach steht dort der aktuelle Katalogwert.
- [ ] **acceptance-3** Der Dialog nennt vor dem Speichern Art, Phase und dass die Änderung für alle diese Pflanzen im Garten gilt; Felder tragen Einheit und erklärenden Hilfetext.
- [ ] **acceptance-4** Widerspricht das eigene VPD-Ziel Temperatur und Luftfeuchte, bleibt es stehen, und ein Hinweis nennt den berechneten Wert und die passende Luftfeuchte. Werte weit vom Katalog lassen sich nach einem Hinweis speichern; unmögliche werden am Feld erklärt.
- [ ] **acceptance-5** Mit `viewer` sind Werte und Herkunft sichtbar, aber keine Bedienelemente zum Ändern. Im Light-Modus ändert die Pflanzenseite den Garten, nie den Katalog.
- [ ] **acceptance-6** Gibt es keinen Katalogwert, steht das dort, und ein eigener Wert lässt sich trotzdem setzen. Eigene Werte ohne passende Phase werden an der Art angezeigt und lassen sich löschen.
- [ ] **acceptance-7** Dialog und Anzeige sind per Tastatur bedienbar, haben Touch-Ziele ab 48 px und funktionieren unter 600 px; alle Texte und die Nutzerdoku gibt es auf Deutsch und Englisch.

## Test hooks

- **acceptance-1** — vitest beside `PlantInstanceDetailPagePhaseTargets.test.tsx`; E2E in `tests/e2e/test_req003_phasensteuerung.py` with two plants of one species — pending
- **acceptance-2** — vitest: reset one, reset all, catalogue changed in between — pending
- **acceptance-3** — vitest on the dialog text — pending
- **acceptance-4** — vitest: contradiction, far value, refused value — pending
- **acceptance-5** — vitest per role; light mode case; `deleteControlsRoleGated.test.ts` stays green — pending
- **acceptance-6** — vitest: no catalogue value; orphaned own value — pending
- **acceptance-7** — axe check, `resizeViewport` at 599 px, i18n key parity, `mkdocs build --strict` — pending

## Consistency notes

**Kein Konsistenzlauf.** Der `feature-consistency-reviewer` ist für dieses Feature nicht gelaufen; das Feld `consistency_check` ist deshalb leer, und das Feature bleibt `draft`. Die folgenden Punkte hat die Planung am 2026-12-31 selbst im Code gelesen (develop `8a790b8a4`), ohne Testlauf.

- **Schon vorhanden:** `PlantPhaseTargets.tsx` lädt die Ziele je Pflanze und zeigt sie mit `ProfileCards` nur zum Lesen (#3477). `ProfileEditDialog.tsx` bearbeitet den **Katalog** und bleibt der Plattform-Verwaltung vorbehalten; dieses Feature braucht einen eigenen Dialog, darf Felder und Hilfetexte aber teilen.
- **Verwechslungsgefahr:** Katalogdialog und Gartendialog zeigen dieselben Größen. Titel und Satz aus acceptance-3 trennen sie.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden. Die Pflanzenseite ändert auch der Zweig `feat/plant-timeline-tab` (PR #3483, neuer Reiter); möglich sind Konflikte in `PlantInstanceDetailPage.tsx`.
- **Umrechnung vorhanden:** `target_humidity_for_vpd` (`vpd_calculator.py`) liefert die passende Luftfeuchte; sie gehört in die Antwort aus F-58, nicht ein zweites Mal ins Frontend.

## Risks

- **Geltung über die eine Pflanze hinaus** überrascht womöglich. Werte je Pflanze sind ausdrücklich nicht enthalten.
- **Erfahrungsstufen:** VPD und PPFD überfordern Einsteiger. Ob die Bearbeitung ihnen angeboten wird, ist nicht festgelegt; Vorschlag: dieselbe Sichtbarkeit wie die Anzeige heute.

## Implementation notes

- **Zu ändern:** `PlantPhaseTargets.tsx`, `ProfileCards.tsx` (Herkunft, Katalogwert), neuer Dialog, `api/endpoints/phases.ts`, `api/types.ts`, `pages.json` DE/EN, Anzeige verwaister Werte auf der Artseite; Nutzerdoku `docs/{de,en}/user-guide/growth-phases.md`, REQ-003.
- **Migration:** keine. **Rücknahme:** ohne Folgen; gespeicherte Werte aus F-58 wirken weiter.
- **Für Nutzer:** eigene Ziele werden auf der Pflanzenseite sichtbar und änderbar.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R3–R6, R8, R10, R13)
- Nach F-58
