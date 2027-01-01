---
id: F-56
title: Archiv nennt Katalogeinträge beim Namen
status: in_progress
roadmap_item: R-29
sprint: 20
created: 2026-12-31
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: overlap
      target: "F-61"
      resolution: proceed
      evidence: "undeclared and wrongly declared references (care_event.py:158,171; tenant_export_engine.py:535,559,587,601,786)"
      rationale: "Split out: F-61 declares every reference first, F-56 resolves what is declared."
    - kind: overlap
      target: "F-62"
      resolution: proceed
      evidence: "own lifecycles travel nowhere (tenant_erasure_engine.py:322-326) and has_lifecycle already requires them (tenant_import_engine.py:293-302); scientific_name is unique over all gardens (collections.py:2460)"
      rationale: "Split out: F-62 carries own species completely; F-56 stays within seven criteria."
    - kind: drift
      target: "data_access/arango/tenant_export_store.py:50"
      resolution: proceed
      evidence: "the lookup admits global rows only, so a species shared by another garden counts as missing and already fails the export read-back"
      rationale: "acceptance-3: it travels by name like a catalogue row and is looked up in the shared catalogue of the target."
    - kind: drift
      target: "domain/services/tenant_export_service.py:728"
      resolution: proceed
      evidence: "the export reads its archive back with the import check"
      rationale: "The operator decided that the export continues; the read-back gets an exception."
    - kind: drift
      target: "data_access/arango/species_repository.py:210"
      resolution: proceed
      evidence: "cultivars can be shared with another garden like species"
      rationale: "acceptance-3 names both."
---

## Description

Ein Garten-Archiv verweist heute mit internen Nummern auf Arten, Phasen oder
Schädlinge. In einer anderen Installation steht hinter derselben Nummer oft etwas
anderes; der Import kann dann durchlaufen und Pflanzen falsch zuordnen.

Nach dieser Änderung nennt das Archiv jeden Katalogeintrag beim Namen, und der
Import sucht ihn im Ziel über diesen Namen. Findet er ihn nicht oder mehrfach,
lehnt er ab, bevor ein Garten entsteht. Der gemeinsame Katalog des Ziels wird nie
verändert. Damit lässt sich ein Garten von einer Installation in eine andere
umziehen.

Eigene Arten mit eigenem Lebenszyklus reisen erst mit F-62 vollständig mit; bis
dahin lehnt der Import einen solchen Garten ab.

Archive, die vor dieser Änderung entstanden sind, werden abgelehnt, auch in der
Installation, die sie geschrieben hat. Der Garten muss neu exportiert werden.

## Acceptance criteria

- [x] **acceptance-1** Ein Garten lässt sich aus einer Installation in eine zweite, getrennt eingerichtete einspielen; Pflanzen, Phasen, Verläufe, Befunde, Substrate und Aufgaben zeigen dort dieselben Namen wie in der Quelle.
- [x] **acceptance-2** Bezeichnet eine Nummer im Ziel einen anderen Eintrag als in der Quelle, wird nie dieser andere Eintrag übernommen, weder in Feldern noch in Verknüpfungen.
- [x] **acceptance-3** Fehlt ein Eintrag im Ziel oder gibt es ihn dort mehrfach, endet die Vorprüfung mit einer Ablehnung, die ihn nennt; es entsteht kein Garten, und der Katalog des Ziels ist unverändert. Das gilt auch für eine Art oder Sorte, die ein anderer Garten freigegeben hat: Sie wird im gemeinsamen Katalog des Ziels gesucht; eine Freigabe entsteht nie.
- [x] **acceptance-4** Ist ein Name in der Quelle nicht eindeutig, gelingt der Export mit einem Hinweis auf den Eintrag; der Import dieses Archivs wird abgelehnt, bis der Admin den Eintrag in der Quelle geklärt hat und neu exportiert wurde.
- [x] **acceptance-5** Ein Archiv ohne Namen wird abgelehnt, auch in der Installation, die es geschrieben hat, mit der Aufforderung, den Garten neu zu exportieren.
- [x] **acceptance-6** Wurde ein Eintrag seit dem Export in derselben Installation umbenannt, findet der Import ihn trotzdem; ein anderer Eintrag, der inzwischen die alte Nummer trägt, wird nicht genommen.
- [x] **acceptance-7** Ein Herkunftsverweis ohne eindeutigen Treffer, etwa das Substrat eines Standorts, wird geleert und im Bericht gezählt statt abgelehnt; mit Treffer zeigt er auf den gleichnamigen Eintrag.

## Test hooks

- **acceptance-1** — `tests/integration/test_tenant_import_foreign_installation.py`: `test_the_archive_imports_into_another_installation` (strict xfail before), `test_every_catalogue_is_reached_and_keeps_its_meaning` (one field and one edge per catalogue of the identity table) — passing locally 2026-12-31
- **acceptance-2** — same file: `test_an_import_never_resolves_a_reference_to_another_row` (strict xfail before), `test_no_reference_follows_its_old_key_to_another_row` (fields, edges, `soil_profile.substrate_key`); `tests/unit/domain/engines/test_tenant_catalogue_names.py`: every declared reference shape — passing locally 2026-12-31
- **acceptance-3** — `tests/integration/test_tenant_archive_catalogue_names.py`: missing, doubled, shared species and cultivar with and without a namesake, everything compared before and after — passing locally 2026-12-31
- **acceptance-4** — `tests/integration/test_tenant_archive_catalogue_names.py`: `test_a_name_the_source_has_twice_exports_with_a_note_and_is_refused_everywhere` — passing locally 2026-12-31
- **acceptance-5** — `tests/unit/domain/engines/test_tenant_catalogue_names.py`: `test_format_1_is_refused_with_the_request_to_export_again`; `tests/integration/test_tenant_archive_catalogue_names.py`: `test_an_uploaded_format_1_archive_is_refused`, `test_a_format_1_archive_checked_before_the_update_ends_at_its_start`; `src/frontend/src/test/components/TenantImportStatusCard.test.tsx` — passing locally 2026-12-31
- **acceptance-6** — `tests/integration/test_tenant_archive_catalogue_names.py`: `test_a_renamed_entry_is_found_in_the_installation_that_wrote_the_archive`, `test_a_renamed_entry_whose_old_name_another_one_has_is_refused`, `test_another_entry_under_the_old_key_is_not_taken` — passing locally 2026-12-31
- **acceptance-7** — `tests/integration/test_tenant_export_roundtrip.py`: `test_a_bed_whose_template_and_substrate_are_gone_imports_with_the_references_cleared` (REQ-056 AK-50, with a substrate under another key and a doubled one) — passing locally 2026-12-31

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Alle sechs Befunde sind im Code bestätigt. Der Umfang ist geteilt: F-61 (Verweise erklären) kommt vorher, F-62 (eigene Arten) danach.

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Ein Befund und ein Risiko, eingearbeitet: Auch Sorten können freigegeben sein (`acceptance-3`).

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3393).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

**Überlappung mit F-61 und F-62 (proceed).** Alle drei ändern Export und Import, aber je einen anderen Teil: F-61 ergänzt, welche Felder Verweise sind, F-56, wie ein Verweis im Ziel gefunden wird, F-62, welche Datensätze einer eigenen Art mitreisen. Kein Kriterium steht doppelt; F-56 setzt F-61 voraus und F-62 setzt F-56 voraus.

- **Schon vorhanden:** Verweise auf `*_key(s)` sind deklariert (`FIELD_REFERENCES`, `COLLECTION_REFERENCES`, `IMPORTABLE_EDGES` in `tenant_export_engine.py`) und durch einen Guard abgesichert (`test_tenant_export_covers_the_inventory.py`); `catalogue_needs()` (`tenant_import_engine.py:267`) sammelt die benutzten Einträge; Vorprüfung, Ablehnung und Import-Datensatz stehen (F-17, F-32, F-33). Es fehlen Namen im Archiv und die Auflösung danach. Verweise anderer Form ergänzt F-61.
- **Abweichung, muss geändert werden:** Der Export liest sein Archiv mit der Prüfung des Imports zurück (`_require_importable`, `tenant_export_service.py:728`). Ohne Ausnahme ließe ein mehrdeutiger Name den Export scheitern; das widerspricht der Entscheidung vom 2026-12-31.
- **Abweichung in der Spec:** REQ-056 §8.4 Schritt 1, AK-34 und AK-50 beschreiben die Prüfung nach Schlüssel. Die Spec wird zuerst geändert.
- **Neu seit dem Entwurf:** `EDGE_KEY_ATTRIBUTES` (#3468) verweist nur auf Datensätze des Archivs und ist nicht betroffen.
- **Überschneidung:** F-17 (Vorprüfung), F-32 (Dokumentprüfung, nutzt `existing_global` beim Umschreiben) und F-33 sind `done`; ihre Kriterien bleiben gültig. F-55 und F-61 müssen vorher fertig sein. F-58 bringt eine neue Collection mit Artverweis; sie braucht nur ihre Deklaration.

**Entscheidung der Hauptsession 2026-12-31 (Review, zu R7):** Der Name geht vor. Führen Name und Eintrag (gleiche Nummer, gleicher Anlagezeitpunkt) zu verschiedenen Zeilen, lehnt der Import ab und wählt keine. So kann es kommen, wenn zwei Installationen aus einer Sicherung stammen und eine den Eintrag umbenennt und seinen alten Namen neu vergibt.

## Risks

- **Alte Sicherungen verlieren ihren Wert.** Wer ein altes Archiv hat und dessen Garten nicht mehr, kann ihn nicht mehr einspielen. Versionshinweise und Runbook müssen das **vor** der Auslieferung sagen.
- **Gleicher Name, andere Werte.** Heißt ein Nährstoffplan im Ziel gleich, hat aber andere Mengen, gelten nach dem Umzug die des Ziels. Der Import vergleicht Inhalte nicht.
- **Fehlendes `created_at`** bei einzelnen Seed-Einträgen (z. B. `seed_location_types.py`, `seed_fish_species.py` schreiben direkt): Dort greift acceptance-6 nicht, der Import lehnt ab. Diese beiden Kataloge haben feste Schlüssel.
- **Freigegebene Art, Name vergeben.** Gehört der Artname im Ziel einem anderen Garten, kann der Admin die Art nicht anlegen (`collections.py:2460`); auch eine Wiederherstellung in derselben Installation wird dann abgelehnt.
- **Neues Format nur in eine Richtung:** Eine ältere Kamerplanter-Version liest neue Archive nicht.

## Implementation notes

- **Zu ändern:** `TenantExportEngine` (`ARCHIVE_FORMAT` auf `/2`, neuer signierter Teil mit Katalog, altem Schlüssel, Namen, `created_at`, Kennzeichen „mehrdeutig“; Leser lehnt `/1` mit eigener Meldung ab), `TenantExportService` (Schreiben des Teils, `_catalogue_rows`, `_require_readable_records`, `_require_importable`), `TenantImportEngine` (`_rewrite_value` für `global`, `_internal`, `_resolve_id`: umschreiben statt behalten), `tenant_export_store.py` (Suche nach Namen neben `existing_global_keys`). Die drei Phasen-Collections hinter `current_phase_key` und `phase_histories.phase_key` müssen beim Export unterschieden werden. REQ-056, Runbook DE/EN.
Freigegebene Arten und Sorten: Beim Schreiben des Katalogteils den Namen auch für freigegebene, nicht nur für gemeinsame Zeilen lesen.
- **Migration:** keine; gespeicherte Daten ändern sich nicht. **Rücknahme:** Die vorige Version läuft weiter, liest aber die neuen Archive nicht.
- **Für Nutzer:** Umzug in eine andere Installation wird möglich. Alte Archive müssen durch neue ersetzt werden.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R1, R5–R11, R14, D1–D3)
- Nach F-55 und F-61; Grundlage F-17, F-32, F-33 (R-19)
