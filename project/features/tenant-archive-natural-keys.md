---
id: F-56
title: Archiv nennt Katalogeinträge beim Namen
status: draft
roadmap_item: R-29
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

Ein Garten-Archiv verweist heute mit internen Nummern auf Arten, Phasen oder
Schädlinge. In einer anderen Installation steht hinter derselben Nummer oft etwas
anderes; der Import kann dann durchlaufen und Pflanzen falsch zuordnen.

Nach dieser Änderung nennt das Archiv jeden Katalogeintrag beim Namen, und der
Import sucht ihn im Ziel über diesen Namen. Findet er ihn nicht oder mehrfach,
lehnt er ab, bevor ein Garten entsteht. Der gemeinsame Katalog des Ziels wird nie
verändert. Damit lässt sich ein Garten von einer Installation in eine andere
umziehen.

Archive, die vor dieser Änderung entstanden sind, werden abgelehnt, auch in der
Installation, die sie geschrieben hat. Der Garten muss neu exportiert werden.

## Acceptance criteria

- [ ] **acceptance-1** Ein Garten lässt sich aus einer Installation in eine zweite, getrennt eingerichtete einspielen; Pflanzen, Phasen, Verläufe, Befunde, Substrate und Aufgaben zeigen dort dieselben Namen wie in der Quelle.
- [ ] **acceptance-2** Bezeichnet eine Nummer im Ziel einen anderen Eintrag als in der Quelle, wird nie dieser andere Eintrag übernommen, weder in Feldern noch in Verknüpfungen.
- [ ] **acceptance-3** Fehlt ein Eintrag im Ziel oder gibt es ihn dort mehrfach, endet die Vorprüfung mit einer Ablehnung, die ihn nennt; es entsteht kein Garten, und der Katalog des Ziels ist unverändert.
- [ ] **acceptance-4** Ist ein Name in der Quelle nicht eindeutig, gelingt der Export mit einem Hinweis auf den Eintrag; der Import dieses Archivs wird abgelehnt, bis der Admin den Eintrag in der Quelle geklärt hat und neu exportiert wurde.
- [ ] **acceptance-5** Ein Archiv ohne Namen wird abgelehnt, auch in der Installation, die es geschrieben hat, mit der Aufforderung, den Garten neu zu exportieren.
- [ ] **acceptance-6** Wurde ein Eintrag seit dem Export in derselben Installation umbenannt, findet der Import ihn trotzdem; ein anderer Eintrag, der inzwischen die alte Nummer trägt, wird nicht genommen.
- [ ] **acceptance-7** Ein Herkunftsverweis ohne eindeutigen Treffer, etwa das Substrat eines Standorts, wird geleert und im Bericht gezählt statt abgelehnt; mit Treffer zeigt er auf den gleichnamigen Eintrag.

## Test hooks

- **acceptance-1** — `tests/integration/test_tenant_import_foreign_installation.py:264` (strict xfail today) without the marker, extended by one reference per catalogue of the identity table — pending
- **acceptance-2** — same file `:276` (strict xfail today) without the marker; case for an edge and for `soil_profile.substrate_key` — pending
- **acceptance-3** — integration test: missing row, two rows; catalogue compared before and after — pending
- **acceptance-4** — integration test: duplicate name in the source, export `completed`, import refused although the target has exactly one row — pending
- **acceptance-5** — unit test with a stored archive of format `/1` — pending
- **acceptance-6** — integration test: rename in the same installation; delete and re-create under the same key with another `created_at` — pending
- **acceptance-7** — `tests/integration/test_tenant_export_roundtrip.py` (REQ-056 AK-50) extended by a target row under another key — pending

## Consistency notes

**Kein Konsistenzlauf.** Der `feature-consistency-reviewer` ist für dieses Feature nicht gelaufen; das Feld `consistency_check` ist deshalb leer, und das Feature bleibt `draft`. Die folgenden Punkte hat die Planung am 2026-12-31 selbst im Code gelesen (develop `8a790b8a4`), ohne Testlauf.

- **Schon vorhanden:** jeder Verweis ist deklariert (`FIELD_REFERENCES`, `COLLECTION_REFERENCES`, `IMPORTABLE_EDGES` in `tenant_export_engine.py`) und durch einen Guard abgesichert (`test_tenant_export_covers_the_inventory.py`); `catalogue_needs()` (`tenant_import_engine.py:267`) sammelt die benutzten Einträge; Vorprüfung, Ablehnung und Import-Datensatz stehen (F-17, F-32, F-33). Es fehlen Namen im Archiv und die Auflösung danach.
- **Abweichung, muss geändert werden:** Der Export liest sein Archiv mit der Prüfung des Imports zurück (`_require_importable`, `tenant_export_service.py:728`). Ohne Ausnahme ließe ein mehrdeutiger Name den Export scheitern; das widerspricht der Entscheidung vom 2026-12-31.
- **Abweichung in der Spec:** REQ-056 §8.4 Schritt 1, AK-34 und AK-50 beschreiben die Prüfung nach Schlüssel. Die Spec wird zuerst geändert.
- **Neu seit dem Entwurf:** `EDGE_KEY_ATTRIBUTES` (#3468) verweist nur auf Datensätze des Archivs und ist nicht betroffen.
- **Überschneidung:** F-17 (Vorprüfung), F-32 (Dokumentprüfung, nutzt `existing_global` beim Umschreiben) und F-33 sind `done`; ihre Kriterien bleiben gültig. F-55 muss vorher fertig sein. F-58 bringt eine neue Collection mit Artverweis; sie wird über die Deklaration ohne Zusatzarbeit erfasst.

## Risks

- **Alte Sicherungen verlieren ihren Wert.** Wer ein altes Archiv hat und dessen Garten nicht mehr, kann ihn nicht mehr einspielen. Versionshinweise und Runbook müssen das **vor** der Auslieferung sagen.
- **Gleicher Name, andere Werte.** Heißt ein Nährstoffplan im Ziel gleich, hat aber andere Mengen, gelten nach dem Umzug die des Ziels. Der Import vergleicht Inhalte nicht.
- **Fehlendes `created_at`** bei einzelnen Seed-Einträgen (z. B. `seed_location_types.py`, `seed_fish_species.py` schreiben direkt): Dort greift acceptance-6 nicht, der Import lehnt ab. Diese beiden Kataloge haben feste Schlüssel.
- **Neues Format nur in eine Richtung:** Eine ältere Kamerplanter-Version liest neue Archive nicht.

## Open questions

1. **Eigene Art mit eigenem Lebenszyklus.** Lebenszyklus und Wachstumsphasen einer garteneigenen Art stehen nicht im Archiv (`tenant_erasure_engine.py:322-323`), und das Ziel kann sie nicht vorher anlegen, weil es die Art dort noch nicht gibt. Zeigt ein Verlauf darauf, ließe sich der Garten nie umziehen. Anlegen kann sie heute nur ein Plattform-Admin; eigene Arten bekommen sonst eine gemeinsame Phasenfolge. Empfehlung: vor `ready` in der Produktion zählen. Gibt es keine, ablehnen und im Runbook nennen; gibt es welche, sie mit der eigenen Art ins Archiv aufnehmen. Alternative: gleich aufnehmen, das vergrößert Exportumfang und Löschinventar.

## Implementation notes

- **Zu ändern:** `TenantExportEngine` (`ARCHIVE_FORMAT` auf `/2`, neuer signierter Teil mit Katalog, altem Schlüssel, Namen, `created_at`, Kennzeichen „mehrdeutig“; Leser lehnt `/1` mit eigener Meldung ab), `TenantExportService` (Schreiben des Teils, `_catalogue_rows`, `_require_readable_records`, `_require_importable`), `TenantImportEngine` (`_rewrite_value` für `global`, `_internal`, `_resolve_id`: umschreiben statt behalten), `tenant_export_store.py` (Suche nach Namen neben `existing_global_keys`). Die drei Phasen-Collections hinter `current_phase_key` und `phase_histories.phase_key` müssen beim Export unterschieden werden. REQ-056, Runbook DE/EN.
- **Migration:** keine; gespeicherte Daten ändern sich nicht. **Rücknahme:** Die vorige Version läuft weiter, liest aber die neuen Archive nicht.
- **Für Nutzer:** Umzug in eine andere Installation wird möglich. Alte Archive müssen durch neue ersetzt werden.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R1, R5–R11, R14, D1–D3)
- Nach F-55; Grundlage F-17, F-32, F-33 (R-19)
