---
id: F-58
title: Eigene Phasenziele speichern und überall anwenden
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

Die Klima- und Lichtziele einer Phase stehen heute nur im gemeinsamen Katalog.
Ändern kann sie allein ein Plattform-Admin, und zwar für alle Gärten zugleich.

Nach dieser Änderung kann ein Garten für eine Phase einer Art eigene Ziele setzen:
PPFD, Beleuchtungsdauer, Temperatur und Luftfeuchte für Tag und Nacht, VPD und
CO2. Gespeichert wird nur, was der Garten setzt; alles andere folgt weiter dem
Katalog. Jede Stelle, die ein Ziel liest, bekommt denselben geltenden Wert. Dieses
Feature liefert Speicherung, Schnittstelle und Anwendung; die Bedienung auf der
Pflanzenseite folgt mit F-59.

**Grenzen.** Abgelehnt wird außerhalb von PPFD 0–2000, Beleuchtung 0–24 h,
Temperatur −10–45 °C, Luftfeuchte 0–100 %, VPD 0–5 kPa, CO2 0–2000 ppm. Werte weit
vom Katalog werden gespeichert, mit Hinweis in der Antwort (Schwellen im
Anforderungs-Artefakt, R10).

## Acceptance criteria

- [ ] **acceptance-1** Setzt ein Mitglied mit `grower` oder `lead` einen Wert für Art und Phase, liefert die Schnittstelle ihn für alle Pflanzen dieser Art in dieser Phase im Garten, mit und ohne Phasenfolge, je Feld mit Katalogwert und Herkunft; eine andere Art mit derselben Phasenfolge bleibt unverändert.
- [ ] **acceptance-2** Eine spätere Katalogkorrektur erreicht jedes nicht gesetzte Feld; nach dem Zurücksetzen gilt der aktuelle Katalogwert. Beides darf auch ein `grower`.
- [ ] **acceptance-3** Ein Mitglied mit `viewer` kann lesen, aber nicht schreiben; ein anderer Garten sieht weiter den Katalogwert; eine nicht sichtbare Art wird mit 404 beantwortet; der Katalog ändert sich nie.
- [ ] **acceptance-4** Werte außerhalb der Grenzen und eine Nacht, die im geltenden Paar aus eigenem und Katalogwert nicht kühler ist als der Tag, werden mit beiden Zahlen abgelehnt. Macht erst eine Katalogänderung das Paar ungültig, bleibt das Lesen möglich, und die Antwort weist darauf hin.
- [ ] **acceptance-5** Ein eigenes VPD-Ziel gilt auch dann, wenn es Temperatur und Luftfeuchte widerspricht; die Antwort nennt den daraus berechneten Wert, sobald er um mehr als 0,2 kPa abweicht. Hat der Garten nur Temperatur oder Feuchte gesetzt, gilt der niedrigere aus Katalogziel und berechnetem Wert.
- [ ] **acceptance-6** Der Beetplaner prüft die Beleuchtung mit der eigenen Beleuchtungsdauer; liest künftig eine Stelle Zielwerte am gemeinsamen Weg vorbei, scheitert ein Test.
- [ ] **acceptance-7** Eigene Werte stehen im Garten-Export, sind nach dem Import wieder da und werden mit dem Garten oder mit einer eigenen Art gelöscht.

## Test hooks

- **acceptance-1** — integration test beside `tests/integration/test_plant_phase_targets_reach.py`: two species on one sequence, one plant on a legacy growth phase — pending
- **acceptance-2** — unit test of the resolver + API test as grower — pending
- **acceptance-3** — API tests: viewer 403 on write, second tenant, private species of another tenant 404 — pending
- **acceptance-4** — unit tests at each limit; catalogue changed after the own value was set — pending
- **acceptance-5** — unit tests: own VPD 1.4 at 24 °C / 65 % stays 1.4 with a note of about 1.0; catalogue VPD with own humidity takes the lower one; "no VPD target" computes nothing; no own value leaves the catalogue untouched — pending
- **acceptance-6** — test of `load_location_photoperiods` with an own value; new guard in `tests/unit/guards/` over readers of `requirement_profiles` and `requires_profile`, with a counter-check — pending
- **acceptance-7** — `test_tenant_export_covers_the_inventory.py`, `test_tenant_erasure_inventory_is_complete.py`, round-trip test, delete of an own species — pending

## Consistency notes

**Kein Konsistenzlauf.** Der `feature-consistency-reviewer` ist für dieses Feature nicht gelaufen; das Feld `consistency_check` ist deshalb leer, und das Feature bleibt `draft`. Die folgenden Punkte hat die Planung am 2026-12-31 selbst im Code gelesen (develop `8a790b8a4`), ohne Testlauf.

- **Schon vorhanden (#3477, PR #3479):** `PhaseService.get_plant_phase_targets` (`phase_service.py:339`), `GET …/current/targets` (`api/v1/phases/router.py:63`) und die Phasenregel `growth_phase_of` (`species_phases.py`), die auch der Beetplaner nutzt. Dieses Feature legt die Gartenwerte darüber und führt keine zweite Phasenregel ein.
- **Abweichung vom Issue:** VPD- und Lichtrechner, MCP und Home Assistant lesen heute keine Zielwerte; dort ist nichts umzustellen. Der Gießvorschlag liest nur die Gießmenge und nur ohne Phasenfolge (`watering_service.py:470`); er geht über den gemeinsamen Weg, sein Ergebnis bleibt gleich.
- **Rechte:** `require_permission(…, DELETE)` verlangt `lead`. Zurücksetzen muss deshalb als Änderung laufen, nicht als Löschen.
- **Abweichung in der Spec:** REQ-003 nennt engere Grenzen (VPD 0,2–2,5 kPa, Temperatur ab 5 bzw. 10 °C); der Seed-Katalog liegt teils außerhalb. Die Spec wird zuerst geändert, ebenso REQ-005, REQ-018, REQ-024.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden (Titel und Roadmap-Zuordnung durchgesehen). F-56 löst die Art beim Umzug über den Namen auf; F-58 braucht F-56 nicht.

## Risks

- **Der Katalogfall in acceptance-5** ist eine Festlegung der Planung nach der Regel „im Zweifel der niedrigere Wert“. Niedriger VPD heißt feuchtere Luft; in der Blüte steigt damit das Schimmelrisiko.
- **Hinweisschwellen** sind Setzungen ohne Quelle.
- **Umbenannte Phasen:** Der eigene Wert hängt am Phasennamen. Wird die Phase umbenannt, bleibt er gespeichert, wirkt aber nicht.
- **Leselast:** Der Beetplaner liest viele Pflanzen in einer Abfrage; die eigenen Werte müssen gesammelt geladen werden, nicht je Pflanze.

## Implementation notes

- **Zu ändern:** neues Modell mit `tenant_key`, `species_key`, `phase_name` und nur gesetzten Feldern, eigenes Repository, eindeutiger Index über die drei Schlüssel; ein Resolver als reine Engine, den `PhaseService.get_plant_phase_targets`, `GardenPlanRepository.load_location_photoperiods` (bzw. `GardenResourceService`) und `WateringService` nutzen; Routen unter `/api/v1/t/{slug}/` zum Lesen und Setzen je Art und Phase; `PhaseTargetsResponse` um Herkunft, Katalogwert und Hinweise ergänzt. Eigene Beleuchtungsdauer gilt als `sourced`. „Kein VPD-Ziel“ braucht einen eigenen Zustand neben „nicht gesetzt“. Eintrag in `tenant_erasure_engine.py`, `tenant_document_check.py` und den Verweis-Deklarationen; Löschen in `SpeciesService.delete_species`.
- **Kein Konto am Datensatz,** nur der Zeitpunkt der Änderung.
- **Migration:** keine; die Collection entsteht beim Start leer. **Rücknahme:** ja, die vorige Version ignoriert sie und zeigt wieder Katalogwerte; die eigenen Werte bleiben liegen.
- **Für Nutzer:** allein noch keine sichtbare Änderung in der Oberfläche; die Schnittstelle kann eigene Werte setzen.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R1, R2, R4–R7, R9–R15, R17–R19)
