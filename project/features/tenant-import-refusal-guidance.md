---
id: F-57
title: Verständliche Ablehnung beim Garten-Import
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

Lehnt Kamerplanter ein Garten-Archiv ab, sieht der Admin heute eine Liste wie
`cultivars/48213`. Damit lässt sich nichts anfangen.

Nach dieser Änderung sagt die Import-Seite in Klartext, was fehlt oder doppelt
ist, wie viele Datensätze davon abhängen und was als Nächstes zu tun ist.
Beispiel: „Sorten: ‚Harzfeuer‘ (Tomate) fehlt hier, 3 Pflanzen betroffen. Lege die
Sorte an, dann lade das Archiv erneut hoch.“ Auch wer exportiert, erfährt, dass
ein Name in der eigenen Installation mehrfach vorkommt und das Archiv deshalb
abgelehnt würde.

## Acceptance criteria

- [ ] **acceptance-1** Nach einer Ablehnung nennt die Import-Seite je Katalog die betroffenen Einträge beim Namen, mit Grund („fehlt hier“, „gibt es hier mehrfach“, „in der Quelle mehrfach“), Zahl der abhängigen Datensätze und dem nächsten Schritt; interne Nummern erscheinen nicht. Es steht ausdrücklich da, dass nichts übernommen wurde.
- [ ] **acceptance-2** Fehlt ein erzeugter Pflegeplan, lautet der nächste Schritt, den Plan dieser Art einmal zu öffnen; danach gelingt derselbe Import.
- [ ] **acceptance-3** Bei einem Archiv ohne Namen erklärt die Seite, dass es aus einer älteren Version stammt und der Garten neu exportiert werden muss.
- [ ] **acceptance-4** Nach einem Export mit mehrdeutigem Eintrag zeigt die Export-Karte den Hinweis mit dem Namen des Eintrags; der Download bleibt möglich.
- [ ] **acceptance-5** Alle Texte gibt es auf Deutsch und Englisch; bei mehr Einträgen, als gespeichert werden, steht die Gesamtzahl dabei; die Liste ist unter 600 px ohne horizontales Scrollen lesbar.
- [ ] **acceptance-6** Das Runbook (DE und EN) beschreibt den Umzug, die drei Ablehnungen und dass alte Archive nicht mehr gelten; die Warnung „Noch nicht implementiert“ ist entfernt.

## Test hooks

- **acceptance-1** — vitest `src/frontend/src/test/components/TenantImportStatusCard.test.tsx`: one case per reason; backend unit test for the entries — pending
- **acceptance-2** — integration test: refuse, open the activity plan of the species in the target, import completes — pending
- **acceptance-3** — vitest + backend unit test for the reason of an archive of format `/1` — pending
- **acceptance-4** — vitest for `TenantExportCard` — pending
- **acceptance-5** — i18n key parity; vitest with 250 entries; `resizeViewport` at 599 px; `adminTenantImports.a11y.test.tsx` — pending
- **acceptance-6** — `mkdocs build --strict` and a reading against the refusal codes — pending

## Consistency notes

**Kein Konsistenzlauf.** Der `feature-consistency-reviewer` ist für dieses Feature nicht gelaufen; das Feld `consistency_check` ist deshalb leer, und das Feature bleibt `draft`. Die folgenden Punkte hat die Planung am 2026-12-31 selbst im Code gelesen (develop `8a790b8a4`), ohne Testlauf.

- **Schon vorhanden:** Ablehnung und Liste auf der Import-Seite (`TenantImportStatusCard.tsx`), in der Importliste (`TenantImportList.tsx:360-383`) und in der Export-Karte (`TenantExportCard.tsx`), Texte in `pages.json` unter `IMPORT_MISSING_CATALOG_ENTRIES`. Heute rohe Zeichenketten `<Collection>/<Schlüssel>`.
- **Abweichung:** `failure_entries` ist eine Liste von Zeichenketten mit höchstens 200 Einträgen und 16 KiB. Name, Grund und Anzahl brauchen eine strukturierte Form. Vorschlag: ein neues Feld daneben; die alten bleiben für bestehende Datensätze.
- **REQ-056 §8.4** sagt, die Einträge tragen „nie den Inhalt eines Datensatzes“. Namen gemeinsamer Katalogeinträge sind keine Gartendaten, die Spec muss das aber ausdrücklich erlauben.
- **Überschneidung:** F-33 (Importliste, `done`) zeigt dieselben Einträge; beide Ansichten bekommen dieselbe Darstellung.

## Risks

- **Namen aus einem fremden Archiv** sind ungeprüfte Eingaben: Länge begrenzen, nur als Text anzeigen, nicht ins Log.
- **Ein geöffneter Pflegeplan** entsteht aus den Aktivitäten des Ziels. Weicht deren Bestand ab, fehlen einzelne Aufgabenvorlagen, und der Import lehnt erneut ab. Nicht gemessen.

## Implementation notes

- **Zu ändern:** Modell und Antwort des Imports und des Exports (`domain/models/tenant_export.py`, `api/v1/admin`-Importrouten, `api/v1/tenant_exports`), `_catalogue_rows` liefert Grund und Anzahl; Frontend `TenantImportStatusCard`, `TenantImportList`, `TenantExportCard`, `utils/tenantImport.ts`, `api/types.ts`, `pages.json` DE/EN; `docs/{de,en}/deployment/tenant-export-import.md`.
- **Migration:** keine; das neue Feld ist bei alten Datensätzen leer, und die alte Liste erscheint weiter. **Rücknahme:** ohne Folgen.
- **Für Nutzer:** nur bessere Meldungen. Die API bekommt ein zusätzliches Feld.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R12, R13, R15)
- Nach F-56
