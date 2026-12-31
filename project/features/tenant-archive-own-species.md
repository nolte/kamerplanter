---
id: F-62
title: Eigene Arten vollständig umziehen
status: ready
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

- [ ] **acceptance-1** Ein Garten mit einer eigenen Art samt eigenem Lebenszyklus lässt sich in eine andere Installation einspielen; Wachstumsphasen, Klima- und Nährstoffziele sowie Übergangsregeln sind dort gleich, und Pflanzen und Verläufe zeigen auf die mitgereisten Phasen.
- [ ] **acceptance-2** Ein Archiv kann nie einen Lebenszyklus, eine Phase oder ein Ziel für eine Art anlegen, die nicht selbst als eigene Art im Archiv steht; ein solches Archiv wird abgelehnt, und der gemeinsame Katalog bleibt unverändert.
- [ ] **acceptance-3** Gibt es den wissenschaftlichen Namen einer eigenen Art im Ziel schon, im Katalog oder in einem anderen Garten, lehnt die Vorprüfung ab und nennt die Art, aber nicht den anderen Garten; es entsteht kein Garten.
- [ ] **acceptance-4** Wird ein Garten endgültig gelöscht, verschwinden die Lebenszyklen, Phasen und Ziele seiner eigenen Arten mit; ist eine Art für einen anderen Garten freigegeben, bleiben sie mit der Art erhalten.

## Test hooks

- **acceptance-1** — integration test with two separately seeded installations: own species, lifecycle, two phases, both profiles, one transition rule, a plant and a phase history — pending
- **acceptance-2** — integration test with a tampered archive: a lifecycle for a shared species, an edge from a shared phase to an archived profile — pending
- **acceptance-3** — integration test: namesake in the catalogue, in another garden, and import beside the still existing source garden — pending
- **acceptance-4** — `test_tenant_erasure_inventory_is_complete.py` + integration test with and without a grant — pending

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
- **Produktionsdaten nicht geprüft:** Wie viele eigene Arten einen eigenen Lebenszyklus haben, ist unbekannt. Anlegen kann ihn nur ein Plattform-Admin.

## Implementation notes

- **Zu ändern:** Inventar in `TenantErasureEngine` (`lifecycle_configs` über die Art, `growth_phases` über den Lebenszyklus, `requirement_profiles`, `nutrient_profiles` und `phase_transition_rules` über die Phase; `keep_if_granted_via` muss sich auf die Kinder vererben), `TenantExportEngine` (Verweise auf diese Collections: Zeile des Archivs oder gemeinsamer Eintrag; Kanten `consists_of`, `next_phase`, `governed_by`, `requires_profile`, `uses_nutrients` nur, wenn **beide** Enden aus dem Archiv stammen), `TenantImportEngine.remap_edge`, `tenant_document_check.py`, Vorprüfung auf vergebene Artnamen in `tenant_export_store.py`, REQ-056 §8.3/§8.4.
- **Migration:** keine. **Rücknahme:** Die vorige Version läuft weiter; Archive mit eigenen Lebenszyklen kann sie nicht lesen.
- **Für Nutzer:** Gärten mit eigenen Arten lassen sich umziehen.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R17–R19)
- Nach F-56
