---
id: F-58
title: Eigene Phasenziele speichern und überall anwenden
status: in_progress
roadmap_item: R-30
sprint: 22
created: 2026-12-31
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: drift
      target: "domain/services/watering_service.py:471"
      resolution: proceed
      evidence: "a caller of get_requirement_profile reads catalogue targets without naming the collection"
      rationale: "The guard of acceptance-6 covers callers of this method, too."
    - kind: drift
      target: "docs/de/guides/vpd-optimization.md:157"
      resolution: proceed
      evidence: "docs (also :167 and the EN mirror) promise warnings against the VPD target; no code compares a measured VPD with vpd_target_kpa"
      rationale: "This feature corrects the text; warnings are not part of it."
    - kind: drift
      target: "spec/req/REQ-005_Hybrid-Sensorik.md:1405"
      resolution: proceed
      evidence: "REQ-005 (also :1928, open item) takes phase thresholds from PhaseControlProfile, which no code does"
      rationale: "Changed with the spec: the source is the resolver, the alerts stay unbuilt."
    - kind: prior-art
      target: "domain/services/phase_service.py:339"
      resolution: proceed
      evidence: "get_plant_phase_targets and growth_phase_of (#3477)"
      rationale: "The garden values are laid on top; no second phase rule."
    - kind: clean
      target: "closing run at 23873e6bf"
      resolution: proceed
      evidence: "edited wording read again; no new finding"
      rationale: "Ready in wording."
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

- [x] **acceptance-1** Setzt ein Mitglied mit `grower` oder `lead` einen Wert für Art und Phase, liefert die Schnittstelle ihn für alle Pflanzen dieser Art in dieser Phase im Garten, mit und ohne Phasenfolge, je Feld mit Katalogwert und Herkunft; eine andere Art mit derselben Phasenfolge bleibt unverändert.
- [x] **acceptance-2** Eine spätere Katalogkorrektur erreicht jedes nicht gesetzte Feld; nach dem Zurücksetzen gilt der aktuelle Katalogwert. Setzen und Zurücksetzen darf auch ein `grower`. Hat der Katalog für ein Feld keinen Wert, gilt der eigene allein, und die Antwort nennt „kein Katalogwert“.
- [x] **acceptance-3** Ein Mitglied mit `viewer` kann lesen, aber nicht schreiben; ein anderer Garten sieht weiter den Katalogwert; eine nicht sichtbare Art wird mit 404 beantwortet; der Katalog ändert sich nie.
- [x] **acceptance-4** Werte außerhalb der Grenzen und eine Nacht, die im geltenden Paar aus eigenem und Katalogwert nicht kühler ist als der Tag, werden mit den betroffenen Zahlen abgelehnt. Werte weit vom Katalog werden gespeichert, mit Hinweis in der Antwort. Macht erst eine Katalogänderung das Paar ungültig, bleibt das Lesen möglich, und die Antwort weist darauf hin.
- [x] **acceptance-5** Ein eigenes VPD-Ziel gilt auch dann, wenn es Temperatur und Luftfeuchte widerspricht; die Antwort nennt den aus den Tageswerten berechneten VPD, sobald er um mehr als 0,2 kPa abweicht. Hat der Garten nur Temperatur oder Feuchte am Tag gesetzt, gilt der niedrigere aus Katalogziel und berechnetem Wert. „Kein VPD-Ziel“ lässt sich als eigener Wert setzen, ist von „nicht gesetzt“ unterscheidbar und schaltet die Berechnung ab.
- [x] **acceptance-6** Der Beetplaner prüft die Beleuchtung mit der eigenen Beleuchtungsdauer; liest künftig eine Stelle Zielwerte am gemeinsamen Weg vorbei, ob direkt oder über `get_requirement_profile`, scheitert ein Test.
- [x] **acceptance-7** Gibt es die Phase nicht mehr, wirken ihre eigenen Werte nicht, bleiben aber abrufbar und löschbar. Eigene Werte stehen im Garten-Export, sind nach dem Import wieder da und werden mit dem Garten oder mit einer eigenen Art gelöscht.

## Test hooks

- **acceptance-1** — `src/backend/tests/integration/test_garden_phase_targets_reach.py::test_an_own_value_reaches_every_plant_of_the_species_in_the_phase_and_no_other`, `src/backend/tests/api/test_garden_phase_targets_api.py::test_a_grower_and_a_lead_set_and_reset`
- **acceptance-2** — `src/backend/tests/unit/domain/engines/test_phase_target_resolver.py` (`test_a_catalogue_correction_reaches_every_field_left_open`, `test_an_own_value_applies_without_a_catalogue_value`), `test_garden_phase_targets_reach.py::test_a_reset_returns_to_the_current_catalogue_value_and_removes_the_record`, `test_garden_phase_targets_api.py::test_a_grower_and_a_lead_set_and_reset`
- **acceptance-3** — `test_garden_phase_targets_api.py` (`test_a_viewer_reads_and_does_not_write`, `test_another_garden_keeps_the_catalogue`, `test_a_species_the_garden_cannot_see_is_not_found`), `test_garden_phase_targets_reach.py::test_a_species_that_is_no_longer_granted_loses_the_own_value_too`
- **acceptance-4** — `test_phase_target_resolver.py` (`test_each_limit`, `test_a_value_far_from_the_catalogue_gets_a_note`, `test_a_pair_the_catalogue_made_invalid_stays_readable_with_a_note`), `test_garden_phase_targets_api.py` (`test_impossible_values_are_refused`, `test_a_night_not_cooler_than_the_effective_day_is_refused_with_both_values`, `test_a_refused_night_states_both_temperatures_as_numbers`)
- **acceptance-5** — `test_phase_target_resolver.py` (`test_an_own_target_applies_against_the_climate_and_the_note_names_both`, `test_own_humidity_takes_the_lower_of_catalogue_and_computed`, `test_no_target_is_an_own_value_and_stops_the_computation`, `test_without_an_own_value_the_catalogue_is_left_alone`), `test_garden_phase_targets_api.py::test_resetting_the_vpd_target_also_ends_no_vpd_target`
- **acceptance-6** — `test_garden_phase_targets_reach.py::test_an_own_value_reaches_every_plant_of_the_species_in_the_phase_and_no_other` (reads `load_location_photoperiods` too), `src/backend/tests/unit/guards/test_phase_targets_are_read_through_the_resolver.py` with its counter-check `test_the_scan_sees_every_spelling`
- **acceptance-7** — `test_garden_phase_targets_reach.py` (`test_a_renamed_phase_leaves_the_value_listed_without_effect_and_removable`, `test_a_species_bound_to_another_sequence_leaves_the_value_of_the_old_phase_without_effect`, `test_values_of_a_species_that_is_no_longer_granted_can_be_reset_but_not_set`, `test_the_own_targets_of_a_deleted_species_go_with_it`), `src/backend/tests/integration/test_tenant_export_roundtrip.py` (`test_own_targets_of_a_species_the_garden_only_borrowed_do_not_block_its_export`), `src/backend/tests/unit/guards/test_tenant_erasure_inventory_is_complete.py`, `src/backend/tests/unit/guards/test_tenant_export_covers_the_inventory.py`

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Die Befunde sind im Code bestätigt und eingearbeitet, der Übersicht halber in vorhandene Kriterien: „kein VPD-Ziel“ in `acceptance-5`, eigener Wert ohne Katalogwert in `acceptance-2`, Hinweis bei fernen Werten in `acceptance-4`, Werte ohne Phase in `acceptance-7`.

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Wortlaut ohne Beanstandung.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3460).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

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

- **Zu ändern:** neues Modell mit `tenant_key`, `species_key`, `phase_name` und nur gesetzten Feldern, eigenes Repository, eindeutiger Index über die drei Schlüssel; ein Resolver als reine Engine, den `PhaseService.get_plant_phase_targets`, `GardenPlanRepository.load_location_photoperiods` (bzw. `GardenResourceService`) und `WateringService` nutzen; Routen unter `/api/v1/t/{slug}/` zum Lesen und Setzen je Art und Phase; `PhaseTargetsResponse` um Herkunft, Katalogwert und Hinweise ergänzt. Eigene Beleuchtungsdauer gilt als `sourced`. „Kein VPD-Ziel“ braucht einen eigenen Zustand neben „nicht gesetzt“. Eintrag in `tenant_erasure_engine.py`, `tenant_document_check.py` und den Verweis-Deklarationen; Löschen in `SpeciesService.delete_species`. Doku: `docs/{de,en}/guides/vpd-optimization.md:157` und `:167` versprechen Warnungen gegen das VPD-Ziel, die es nicht gibt; Text berichtigen. REQ-005 `:1405` und `:1928` nennen `PhaseControlProfile` als Quelle für Alarmschwellen; auf den gemeinsamen Weg umstellen und als nicht gebaut kennzeichnen.
- **Kein Konto am Datensatz,** nur der Zeitpunkt der Änderung.
- **Migration:** keine; die Collection entsteht beim Start leer. **Rücknahme:** ja, die vorige Version ignoriert sie und zeigt wieder Katalogwerte; die eigenen Werte bleiben liegen.
- **Für Nutzer:** allein noch keine sichtbare Änderung in der Oberfläche; die Schnittstelle kann eigene Werte setzen.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R1, R2, R4–R7, R9–R15, R17–R19)
