---
id: F-57
title: Verständliche Ablehnung beim Garten-Import
status: in_progress
roadmap_item: R-29
sprint: 21
created: 2026-12-31
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: drift
      target: "domain/services/activity_plan_service.py:215-235"
      resolution: proceed
      evidence: "the lookup answers the caller's own copy first, so opening the plan creates no shared one"
      rationale: "acceptance-2 no longer relies on opening the plan."
    - kind: overlap
      target: "F-62"
      resolution: proceed
      evidence: "F-62 adds the reason 'own species exists here already'"
      rationale: "F-62 refuses, F-57 shows the reason; paragraph in Consistency notes."
    - kind: overlap
      target: "F-33"
      resolution: proceed
      evidence: "the import list shows the same entries (TenantImportList.tsx:360-383)"
      rationale: "F-33 is done; both views get the same rendering."
    - kind: clean
      target: "closing run at 23873e6bf"
      resolution: proceed
      evidence: "edited wording read again; no new finding"
      rationale: "Ready in wording."
---

## Description

Lehnt Kamerplanter ein Garten-Archiv ab, sieht der Admin heute eine Liste wie
`cultivars/48213`. Damit lässt sich nichts anfangen.

Nach dieser Änderung sagt die Import-Seite in Klartext, was fehlt oder doppelt
ist, wie viele Datensätze davon abhängen und was als Nächstes zu tun ist.
Beispiel: „Sorten: ‚Harzfeuer‘ (Tomate) fehlt hier, 3 Pflanzen betroffen. Lege die
Sorte an, dann lade das Archiv erneut hoch.“ Auch wer exportiert, erfährt, dass
ein Name in der eigenen Installation mehrfach vorkommt und das Archiv deshalb
abgelehnt würde.

## Acceptance criteria

- [ ] **acceptance-1** Nach einer Ablehnung nennt die Import-Seite je Katalog die betroffenen Einträge beim Namen, mit Grund („fehlt hier“, „gibt es hier mehrfach“, „in der Quelle mehrfach“, „eigene Art gibt es hier schon“), Zahl der abhängigen Datensätze und dem nächsten Schritt; interne Nummern erscheinen nicht. Es steht ausdrücklich da, dass nichts übernommen wurde.
- [ ] **acceptance-2** Fehlt ein gemeinsamer Pflegeplan, kann der Plattform-Admin ihn von der Meldung aus erzeugen lassen; danach gelingt derselbe Import, auch wenn sein eigener Garten schon eine eigene Kopie dieses Plans hat.
- [ ] **acceptance-3** Bei einem Archiv ohne Namen erklärt die Seite, dass es aus einer älteren Version stammt und der Garten neu exportiert werden muss.
- [ ] **acceptance-4** Nach einem Export mit mehrdeutigem Eintrag zeigt die Export-Karte den Hinweis mit dem Namen des Eintrags; der Download bleibt möglich.
- [ ] **acceptance-5** Alle Texte gibt es auf Deutsch und Englisch; bei mehr Einträgen, als gespeichert werden, steht die Gesamtzahl dabei; die Liste ist unter 600 px ohne horizontales Scrollen lesbar.
- [ ] **acceptance-6** Das Runbook (DE und EN) beschreibt den Umzug, jeden Ablehnungsgrund mit dem nächsten Schritt und dass alte Archive nicht mehr gelten; die Warnung „Noch nicht implementiert“ ist entfernt.

## Test hooks

- **acceptance-1** — vitest `src/frontend/src/test/components/TenantImportStatusCard.test.tsx` (`says for "<reason>" what is wrong, for how many records and what helps`, `shows no internal number, whatever the age of the record`, `asks to create a missing entry only where that helps`, `adds up the records of entries without a name`), `AdminTenantImportsPage.test.tsx` (`shows the entries of a refusal in the list as on the card`); unit `test_tenant_import_refusal_guidance.py` (`TestHowManyRecordsDependOnAnEntry`, `TestTheNames`); E2E `test_req056_tenant_import_refusal.py` (TC-023-087)
- **acceptance-2** — integration `test_tenant_import_care_plans.py::test_refused_generated_and_imported` (`no-copy`, `the-admins-garden-has-its-own-copy`), `test_a_plan_of_a_species_the_target_lacks_is_not_offered`, `test_an_activity_added_before_the_plan_is_generated_gives_it_its_step`; unit `test_activity_plan_service.py::TestMissingSharedPlans`; API `test_tenant_export_routes.py` (`test_the_offered_plans_are_generated_whatever_the_body_says`, `test_the_plans_are_generated_by_nobody_else`)
- **acceptance-3** — vitest `TenantImportStatusCard.test.tsx` (`asks to export again when the archive is of an older format`); unit `test_tenant_import_refusal_guidance.py::TestMoreEntriesThanAreKept::test_an_archive_without_names_lists_nothing`
- **acceptance-4** — vitest `TenantExportCard.test.tsx` (`warns that no import takes the archive until the entries are settled`, `counts the entries the record could not keep and shows no key`); unit `test_the_export_counts_what_depends_on_a_noted_entry`
- **acceptance-5** — vitest `src/test/i18n` (key parity), `TenantImportStatusCard.test.tsx` (`states how many entries there are beside the 200 kept: 250`, `counts the entries it lists, not those of the other list`, `renders a name from the archive as text and lets a long one wrap` at 599 px), `adminTenantImports.a11y.test.tsx`; unit `test_the_total_is_kept_beside_the_first_200`
- **acceptance-6** — `mkdocs build --strict` and a reading of `docs/{de,en}/deployment/tenant-export-import.md` against the refusal codes; the advice for templates and nutrient plans: integration `test_tenant_import_care_plans.py` (`test_a_missing_template_is_settled_by_the_gardens_own_copy_while_only_open_tasks_name_it`, `test_a_missing_nutrient_plan_is_settled_by_the_gardens_own_copy_while_no_record_names_it`)

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Alle drei Befunde sind im Code bestätigt und eingearbeitet.

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Wortlaut ohne Beanstandung.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3393).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

**Überlappung mit F-62 und F-33 (proceed).** F-62 entscheidet, wann eine eigene Art abgelehnt wird; F-57 macht aus dem Grund einen verständlichen Satz mit nächstem Schritt. F-33 ist fertig und bekommt nur die neue Darstellung. Nichts wird doppelt gebaut.

- **Schon vorhanden:** Ablehnung und Liste auf der Import-Seite (`TenantImportStatusCard.tsx`), in der Importliste (`TenantImportList.tsx:360-383`) und in der Export-Karte (`TenantExportCard.tsx`), Texte in `pages.json` unter `IMPORT_MISSING_CATALOG_ENTRIES`. Heute rohe Zeichenketten `<Collection>/<Schlüssel>`.
- **Abweichung:** `failure_entries` ist eine Liste von Zeichenketten mit höchstens 200 Einträgen und 16 KiB. Name, Grund und Anzahl brauchen eine strukturierte Form. Vorschlag: ein neues Feld daneben; die alten bleiben für bestehende Datensätze.
- **REQ-056 §8.4** sagt, die Einträge tragen „nie den Inhalt eines Datensatzes“. Namen gemeinsamer Katalogeinträge sind keine Gartendaten, die Spec muss das aber ausdrücklich erlauben.
- **Überschneidung:** F-33 (Importliste, `done`) zeigt dieselben Einträge; beide Ansichten bekommen dieselbe Darstellung.

## Risks

- **Namen aus einem fremden Archiv** sind ungeprüfte Eingaben: Länge begrenzen, nur als Text anzeigen, nicht ins Log.
- **Ein erzeugter Pflegeplan** entsteht aus den Aktivitäten des Ziels. Weicht deren Bestand ab, fehlen einzelne Aufgabenvorlagen, und der Import lehnt erneut ab. Nicht gemessen.

## Implementation notes

- **Zu ändern:** Modell und Antwort des Imports und des Exports (`domain/models/tenant_export.py`, `api/v1/admin`-Importrouten, `api/v1/tenant_exports`), `_catalogue_rows` liefert Grund und Anzahl; eine Aktion nur für Plattform-Admins, die `ActivityPlanService.generate_plan` für eine gemeinsame Art ohne Garten aufruft (`tenant_key=""`), denn `get_or_generate_for_species` gibt zuerst die eigene Kopie zurück; Frontend `TenantImportStatusCard`, `TenantImportList`, `TenantExportCard`, `utils/tenantImport.ts`, `api/types.ts`, `pages.json` DE/EN; `docs/{de,en}/deployment/tenant-export-import.md`.
- **Migration:** keine; das neue Feld ist bei alten Datensätzen leer, und die alte Liste erscheint weiter. **Rücknahme:** ohne Folgen.
- **Für Nutzer:** nur bessere Meldungen. Die API bekommt ein zusätzliches Feld.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R12, R13, R15)
- Nach F-56 und F-62
