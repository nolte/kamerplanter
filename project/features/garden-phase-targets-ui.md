---
id: F-59
title: Eigene Phasenziele auf der Pflanzenseite
status: in_progress
roadmap_item: R-30
sprint: 22
created: 2026-12-31
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: drift
      target: "docs/de/guides/vpd-optimization.md:155"
      resolution: proceed
      evidence: "the guide sends users to the catalogue profile, which only a platform admin can change (api/v1/profiles/router.py:77)"
      rationale: "The guide joins the docs list of this feature."
    - kind: prior-art
      target: "src/frontend/src/components/common/ExpertiseFieldWrapper.tsx"
      resolution: proceed
      evidence: "expert fields are hidden by level and shown again by ShowAllFieldsToggle (SpeciesCreateDialog.tsx)"
      rationale: "The dialog follows this pattern."
    - kind: overlap
      target: "F-58"
      resolution: proceed
      evidence: "F-58 stores and applies 'no VPD target'; F-59 lets the user choose it"
      rationale: "Storage and operation, no work twice; paragraph in Consistency notes."
    - kind: clean
      target: "closing run at 23873e6bf"
      resolution: proceed
      evidence: "edited wording read again; no new finding"
      rationale: "Ready in wording."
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

- [x] **acceptance-1** Ein Mitglied mit `grower` oder `lead` ändert auf der Pflanzenseite ein Ziel; die Seite zeigt es als eigenen Wert mit dem Katalogwert daneben, auch auf einer anderen Pflanze derselben Art und Phase.
- [x] **acceptance-2** Einzelne Werte und alle zusammen lassen sich auf den Katalog zurücksetzen; danach steht dort der aktuelle Katalogwert.
- [x] **acceptance-3** Der Dialog nennt vor dem Speichern Art, Phase und dass die Änderung für alle diese Pflanzen im Garten gilt; Felder tragen Einheit und erklärenden Hilfetext.
- [x] **acceptance-4** Widerspricht das eigene VPD-Ziel Temperatur und Luftfeuchte, bleibt es stehen, und ein Hinweis nennt den berechneten Wert und die passende Luftfeuchte. Werte weit vom Katalog lassen sich nach einem Hinweis speichern; unmögliche werden am Feld erklärt.
- [x] **acceptance-5** Mit `viewer` sind Werte und Herkunft sichtbar, aber keine Bedienelemente zum Ändern. Die Anzeige bleibt für jede Erfahrungsstufe gleich; im Dialog stehen PPFD, VPD und CO2 ab der Stufe `expert`, darunter hinter „Alle Felder anzeigen“, ein schon gesetzter Wert immer. Im Light-Modus ändert die Pflanzenseite den Garten, nie den Katalog.
- [x] **acceptance-6** Gibt es keinen Katalogwert, steht das dort, und ein eigener Wert lässt sich trotzdem setzen. „Kein VPD-Ziel“ ist wählbar und wird anders angezeigt als „nicht gesetzt“. Eigene Werte ohne passende Phase werden an der Art angezeigt und lassen sich löschen.
- [x] **acceptance-7** Dialog und Anzeige sind per Tastatur bedienbar, haben Touch-Ziele ab 48 px und funktionieren unter 600 px; alle Texte und die Nutzerdoku gibt es auf Deutsch und Englisch.

## Test hooks

- **acceptance-1** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("sends only the changed target", "shows an own value with the catalogue value beside it"), the other plant: `test_garden_phase_targets_reach.py::test_an_own_value_reaches_every_plant_of_the_species_in_the_phase_and_no_other`; E2E `tests/e2e/test_req003_phasensteuerung.py::TestGardenPhaseTargets` (TC-003-050, written, not run yet)
- **acceptance-2** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("resets one target to the catalogue value of today", "resets all own targets at once", "names the origin of the catalogue value again")
- **acceptance-3** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("says before saving which plants the change reaches")
- **acceptance-4** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("keeps a contradicting VPD target", "stores a value far from the catalogue", "explains a refused night at the field", "states the two temperatures the server compared", "refuses an impossible value")
- **acceptance-5** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` (one case per role and per level, "shows a beginner an expert target the garden already set"); the dialog only calls the garden route, in both modes
- **acceptance-6** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("says that the catalogue has no value", "tells no VPD target from not set", "Own targets of a phase that is gone")
- **acceptance-7** — `src/frontend/src/test/pages/GardenPhaseTargets.test.tsx` ("is accessible, card and dialog, and fills the screen at 599 px", focus after a reset and after the last removal), `src/frontend/src/test/i18n/keyCatalog.test.ts`, `mkdocs build --strict`; the 48 px targets were read in the code, not measured

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Alle Befunde sind eingearbeitet (`acceptance-5`, `acceptance-6`, Doku-Liste).

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Wortlaut ohne Beanstandung.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3460).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

**Überlappung mit F-58 (proceed).** F-58 liefert Speicherung, Regeln und Hinweise über die Schnittstelle, F-59 nur Anzeige und Bedienung. Die Oberfläche rechnet nichts nach.

- **Schon vorhanden:** `PlantPhaseTargets.tsx` lädt die Ziele je Pflanze und zeigt sie mit `ProfileCards` nur zum Lesen (#3477). `ProfileEditDialog.tsx` bearbeitet den **Katalog** und bleibt der Plattform-Verwaltung vorbehalten; dieses Feature braucht einen eigenen Dialog, darf Felder und Hilfetexte aber teilen.
- **Verwechslungsgefahr:** Katalogdialog und Gartendialog zeigen dieselben Größen. Titel und Satz aus acceptance-3 trennen sie.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden. Die Pflanzenseite ändert auch der Zweig `feat/plant-timeline-tab` (PR #3483, neuer Reiter); möglich sind Konflikte in `PlantInstanceDetailPage.tsx`.
- **Umrechnung vorhanden:** `target_humidity_for_vpd` (`vpd_calculator.py`) liefert die passende Luftfeuchte; sie gehört in die Antwort aus F-58, nicht ein zweites Mal ins Frontend.

## Risks

- **Geltung über die eine Pflanze hinaus** überrascht womöglich. Werte je Pflanze sind ausdrücklich nicht enthalten.
- **Erfahrungsstufen** folgen dem Muster der Artdialoge und sind vom Betreiber bestätigt (2026-12-31). Sie betreffen nur die Oberfläche und lassen sich ohne Datenänderung umstellen.

## Implementation notes

- **Zu ändern:** `PlantPhaseTargets.tsx`, `ProfileCards.tsx` (Herkunft, Katalogwert), neuer Dialog, `api/endpoints/phases.ts`, `api/types.ts`, `pages.json` DE/EN, Anzeige verwaister Werte auf der Artseite; Nutzerdoku `docs/{de,en}/user-guide/growth-phases.md` und `docs/{de,en}/guides/vpd-optimization.md` (der Weg dort führt heute in den Katalog, den nur ein Plattform-Admin ändern kann), REQ-003.
- **Migration:** keine. **Rücknahme:** ohne Folgen; gespeicherte Werte aus F-58 wirken weiter.
- **Für Nutzer:** eigene Ziele werden auf der Pflanzenseite sichtbar und änderbar.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R3–R6, R8, R10, R13)
- Nach F-58
