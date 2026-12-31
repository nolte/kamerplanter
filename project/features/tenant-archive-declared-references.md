---
id: F-61
title: Archiv kennt jeden Verweis im Garten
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

Ein paar Verweise kennt das Garten-Archiv heute nicht oder falsch. Ein
Pflegebuch-Eintrag merkt sich zum Beispiel den verwendeten Dünger und den
Gießvorgang, aus dem er entstand. Beim Import bekommen die Datensätze neue
Nummern, diese Verweise aber nicht, und sie zeigen ins Leere. Und wer einen
Pflegeplan für seinen Garten angepasst hat, kann den Garten womöglich gar nicht
exportieren.

Nach dieser Änderung reisen diese Verweise richtig mit. Reine Herkunftsangaben,
etwa „kopiert von Plan X“, verhindern einen Umzug nicht mehr.

## Acceptance criteria

- [ ] **acceptance-1** Nach Export und Import zeigt ein Pflegebuch-Eintrag auf denselben Dünger und denselben zugrunde liegenden Vorgang wie vorher; bei eigenem Dünger auf den mitgereisten.
- [ ] **acceptance-2** Ist der zugrunde liegende Vorgang eines Pflegebuch-Eintrags nicht im Archiv, bleibt der Eintrag erhalten, der Verweis wird geleert und im Bericht gezählt.
- [ ] **acceptance-3** Ein Garten mit eigenem Pflegeplan für eine Art mit Phasenfolge lässt sich exportieren und importieren; der Plan gehört danach zur selben Phasenfolge.
- [ ] **acceptance-4** Fehlt im Ziel, wovon ein Nährstoffplan, ein Arbeitsablauf oder eine Aufgabenvorlage kopiert wurde, wird nur diese Herkunft geleert und gezählt; der Import läuft weiter.
- [ ] **acceptance-5** Kommt ein neues Feld dazu, das auf einen anderen Datensatz verweist, scheitert ein Test, solange es nicht erklärt ist, auch wenn es aus Art und Schlüssel besteht.

## Test hooks

- **acceptance-1** — round-trip test: care event with an own and a shared fertilizer, one per mirrored source collection — pending
- **acceptance-2** — round-trip test with a `source_ref` naming a row the archive does not carry — pending
- **acceptance-3** — integration test: fork a generated plan of a species on a phase sequence, export ends `completed`, import, compare the sequence — pending
- **acceptance-4** — unit test of the import engine: the three origin fields without a target row — pending
- **acceptance-5** — `test_tenant_export_covers_the_inventory.py` extended to `{kind|collection, key}` objects, with a counter-check — pending

## Consistency notes

**Kein eigener Konsistenzlauf.** Dieses Feature ist aus F-56 herausgelöst, nachdem der `feature-consistency-reviewer` am 2026-12-31 F-56 geprüft hatte. Seine Befunde sind die Grundlage, der neue Zuschnitt ist aber nicht geprüft; `consistency_check` bleibt leer, und das Feature bleibt `draft`. Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

- **Pflegebuch:** `product_ref` (`{kind, key}`) und `source_ref` (`{collection, key}`) in `care_event.py:158,171,218-224` sind nur als „kein Geheimnis“ geführt (`tenant_export_engine.py:463-464`), nicht als Verweis. Der Guard sieht nur Namen auf `*_key(s)` (`:786`).
- **Pflegeplan:** `lifecycle_key` ist als Lebenszyklus erklärt (`:559`), trägt aber zuerst den Schlüssel der Phasenfolge (`activity_plan_service.py:90-100,186`); die eigene Kopie übernimmt ihn (`task_service.py:518`). Nach dem Code scheitert der Export dann an „fehlt im Katalog“. Nicht nachgestellt.
- **Herkunft:** `source_workflow_key`, `cloned_from_key`, `source_template_key` (`:535,587,601`) lehnen heute ab, wenn die Vorlage fehlt. Die Regel „leeren und zählen“ gibt es schon (`_provenance`, #2528).
- **Abgrenzung:** F-56 ändert, wie ein Verweis im Ziel gefunden wird, F-61 nur, welche Felder Verweise sind. F-61 nützt schon ohne F-56, auch beim Import in dieselbe Installation.

## Risks

- **Geleerte Herkunft hat Nebenwirkungen.** `source_workflow_key` blendet den gemeinsamen Plan neben der eigenen Kopie aus (`task_repository.py:248-265`), `source_template_key` leitet alte Schlüssel um (`task.py:120`). Ohne sie erscheint ein später im Ziel erzeugter gemeinsamer Plan zusätzlich in der Liste.
- **Schon importierte Gärten** behalten ihre ins Leere zeigenden Verweise; dieses Feature repariert sie nicht.

## Implementation notes

- **Zu ändern:** `TenantExportEngine` (`COLLECTION_REFERENCES` für `care_events` und `workflow_templates`, `_provenance` für die drei Herkunftsfelder, Guard-Regel für Objekte aus Art und Schlüssel), `TenantImportEngine` (Verweis, dessen Ziel-Collection im Nachbarfeld steht, auch verschachtelt; fehlt die Zeile, leert er das ganze Objekt, weil `source_ref` je Garten eindeutig indiziert ist), REQ-056 §8.4.
- **Migration:** keine. **Rücknahme:** ohne Folgen; das Archivformat ändert sich nicht.
- **Für Nutzer:** Export und Import gelingen in mehr Fällen, und das Pflegebuch bleibt verknüpft.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R9, R16)
- Vor F-56; Grundlage F-17, F-32
