---
id: F-62
title: Eigene Arten vollständig umziehen
status: in_progress
roadmap_item: R-29
sprint: 21
created: 2026-12-31
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: overlap
      target: "F-56"
      resolution: proceed
      evidence: "both change export and import; F-56 finds a referenced row by name, F-62 adds the rows an own species brings along"
      rationale: "F-62 is split out of F-56 and builds on it; paragraph in Consistency notes."
---

## Description

Ein Garten kann eigene Pflanzenarten haben. Ihr Lebenszyklus mit
Wachstumsphasen, Klima- und Nährstoffzielen steht heute nicht im Archiv. In einer
anderen Installation fehlt er dann, und der Import wird abgelehnt.

Nach dieser Änderung reisen eigene Arten mit allem mit, was zu ihnen gehört. Gibt
es im Ziel schon eine Art mit demselben wissenschaftlichen Namen, lehnt der Import
vor dem Schreiben ab und nennt sie.

## Acceptance criteria

- [x] **acceptance-1** Ein Garten mit einer eigenen Art samt eigenem Lebenszyklus lässt sich in eine andere Installation einspielen; Wachstumsphasen, Klima- und Nährstoffziele sowie Übergangsregeln sind dort gleich, und Pflanzen und Verläufe zeigen auf die mitgereisten Phasen.
- [x] **acceptance-2** Ein Archiv kann nie einen Lebenszyklus, eine Phase oder ein Ziel für eine Art anlegen, die nicht selbst als eigene Art im Archiv steht; ein solches Archiv wird abgelehnt, und der gemeinsame Katalog bleibt unverändert.
- [x] **acceptance-3** Gibt es den wissenschaftlichen Namen einer eigenen Art im Ziel schon, im Katalog oder in einem anderen Garten, lehnt die Vorprüfung ab und nennt die Art, aber nicht den anderen Garten; es entsteht kein Garten.
- [x] **acceptance-4** Wird ein Garten endgültig gelöscht, verschwinden die Lebenszyklen, Phasen und Ziele seiner eigenen Arten mit; ist eine Art für einen anderen Garten freigegeben, bleiben sie mit der Art erhalten.

## Test hooks

- **acceptance-1** — `src/backend/tests/integration/test_tenant_archive_own_species.py`: `test_an_own_species_arrives_with_everything_it_grows_by` (zwei getrennt eingerichtete Installationen), `test_what_cannot_travel_is_counted`, `test_an_edge_that_leads_nowhere_is_counted`, `test_a_legacy_stamp_decides_nothing`; `test_tenant_archive_catalogue_names.py::test_a_species_with_its_own_life_cycle_travels_with_it`, `::test_a_harvest_indicator_of_an_own_species_travels_with_it`; `tests/unit/guards/test_what_hangs_on_a_species_is_decided.py` (leitet jede Sammlung her, die an einer Art oder Phase hängt) — grün; `test_tenant_archive_shared_rows_stay.py::test_a_phase_another_species_reads_does_not_travel_as_the_gardens` — grün
- **acceptance-2** — dieselbe Datei: `test_a_row_that_hangs_on_something_else_is_refused` (jedes Feld × gemeinsame, fremde, unbekannte, leere, fehlende Zeile × mit und ohne Gartenschlüssel), `test_an_edge_that_leads_out_of_the_archive_is_refused` (jede Kantenart × jedes Ende × gemeinsam, fremd, unbekannt), `test_an_edge_to_an_own_row_of_another_kind_is_refused`, `test_every_field_and_edge_is_in_the_matrix`; `test_tenant_import_edge_ends.py` (jede importierbare Kantenart × beide Enden × eigen, gemeinsam, fremd, unbekannt) und `test_tenant_archive_shared_rows_stay.py::test_an_edge_that_would_change_a_shared_row_is_refused` — grün
- **acceptance-3** — dieselbe Datei: `test_a_name_the_target_has_refuses_the_same_way_whoever_has_it`, `test_a_copy_beside_the_garden_it_came_from_is_refused`, `test_a_name_taken_during_the_import_leaves_no_garden`; `test_tenant_archive_shared_rows_stay.py` (Abbruch nach jedem Schreibschritt lässt nichts zurück, auch wenn das Zurücknehmen selbst scheitert) — grün
- **acceptance-4** — dieselbe Datei: `test_a_deletion_takes_what_the_own_species_grows_by_and_nothing_shared`, `test_a_species_another_garden_was_granted_keeps_what_it_grows_by`, `test_a_second_attempt_takes_what_the_first_did_not_reach`, `test_what_another_species_uses_too_stays`; `test_lifecycle_delete_phase_profiles.py` (eine einzeln gelöschte Phase nimmt ihre Regeln mit); `test_own_species_deletion.py` (eine einzeln gelöschte eigene Art nimmt alles mit, was niemand mehr nutzt, und wird abgelehnt, solange etwas sie nennt, #3505); `test_tenant_archive_shared_rows_stay.py::test_what_something_outside_points_at_stays_and_is_reported` (jede Kantenart, die auf so eine Zeile zeigen kann), `::test_what_another_gardens_row_names_by_a_field_stays_and_is_reported` (jedes Feld, das so eine Zeile nennt), `::test_the_phases_a_kept_phase_leads_to_stay_as_well`; `tests/unit/guards/test_tenant_erasure_inventory_is_complete.py` — grün

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `23873e6bf`. Wortlaut ohne Beanstandung.

**Überlappung mit F-56 (proceed).** Beide ändern Export und Import. F-56 legt fest, wie ein Verweis auf einen gemeinsamen Eintrag im Ziel gefunden wird; F-62 legt fest, welche Datensätze einer eigenen Art zusätzlich mitreisen. Kein Kriterium steht doppelt, und F-62 setzt F-56 voraus.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3393).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

- **Vom Betreiber bestätigt, 2026-12-31** (Rückspiegelung, Issue #3393): Lebenszyklen, Wachstumsphasen und Profile eigener Arten reisen im Archiv mit. Damit ist die offene Frage aus F-56 erledigt.
- **Heute:** Die fünf Collections gelten als gemeinsamer Katalog (`tenant_erasure_engine.py:322-326`), ihre Kanten sind vom Import ausgeschlossen (`tenant_export_engine.py`, `EXCLUDED_EDGES`). Die Kante `has_lifecycle` wird aber exportiert und verlangt den Lebenszyklus im Ziel (`:360`, `tenant_import_engine.py:293-302`).
- **Eindeutiger Name:** `species.scientific_name` ist über Katalog und alle Gärten eindeutig (`collections.py:2460`, bekannter Fehler #2063). Heute bricht der Import erst beim Schreiben ab. Wird #2063 behoben, bleibt in `acceptance-3` nur der Fall, den die neue Regel noch verbietet.
- **Abgrenzung zu F-56:** Freigegebene Arten anderer Gärten reisen nicht mit, sondern werden im Ziel über den Namen gesucht (F-56 `acceptance-3`).

## Risks

- **Kopie neben dem Original geht nicht.** Solange der Quellgarten in derselben Installation besteht, ist der Name seiner eigenen Art vergeben. Das ist heute ebenso, endet aber mitten im Schreiben.
- **Löschumfang wächst.** Bisher bleiben die Lebenszyklen eigener Arten nach einer Gartenlöschung liegen. Vorhandene Reste räumt dieses Feature nicht auf.
- **Entzogene Freigabe:** Wird die Freigabe einer Art vor der Löschung des Gartens entzogen, verliert der andere Garten mit der Art auch ihre Phasen und Zielwerte.
- **Produktionsdaten nicht geprüft:** Wie viele eigene Arten einen eigenen Lebenszyklus haben, ist unbekannt. Anlegen kann ihn nur ein Plattform-Admin.

## Implementation notes

- **Zu ändern:** Inventar in `TenantErasureEngine` (`lifecycle_configs` über die Art, `growth_phases` über den Lebenszyklus, `requirement_profiles`, `nutrient_profiles` und `phase_transition_rules` über die Phase; `keep_if_granted_via` muss sich auf die Kinder vererben), `TenantExportEngine` (Verweise auf diese Collections: Zeile des Archivs oder gemeinsamer Eintrag; Kanten `consists_of`, `next_phase`, `governed_by`, `requires_profile`, `uses_nutrients` nur, wenn **beide** Enden aus dem Archiv stammen), `TenantImportEngine.remap_edge`, `tenant_document_check.py`, Vorprüfung auf vergebene Artnamen in `tenant_export_store.py`, REQ-056 §8.3/§8.4.
- **Erntezeichen (nachgezogen 2027-01-01):** `harvest_indicators` hängen wie der Lebenszyklus an der Art und reisen, gehören und verschwinden genauso. Phasenfolgen bleiben gemeinsame Katalogeinträge und werden am Namen gefunden.
- **Was andere noch benutzen, bleibt (nachgezogen 2027-01-01, unabhängige Prüfung):** Die App liest über Kanten, die Löschung ging nach Feldern. Zeigt eine Kante von außerhalb des Gartens auf eine Zeile, bleibt sie mit allem darunter und steht im Löschnachweis. Dasselbe Prinzip gilt beim Export (die Zeile reist nicht) und beim Import (keine Kante an einer gemeinsamen Zeile, außer sechs begründeten Arten).
- **Migration:** keine. **Rücknahme:** Die vorige Version läuft weiter; Archive mit eigenen Lebenszyklen kann sie nicht lesen.
- **Für Nutzer:** Gärten mit eigenen Arten lassen sich umziehen.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R17–R19)
- Nach F-56
