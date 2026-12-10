---
id: F-35
title: Vorzeitiges Schossen im Phasensequenz-Modell
status: draft
roadmap_item: R-28
sprint: null
created: 2026-12-10
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: overlap
      target: F-19
      resolution: proceed
      evidence: "F-19 acceptance-3 (failure-cause-class.md:57, done): 'vorbelegt, wenn die Pflanze vorzeitig in die Schoss-Phase ging' - F-35 acceptance-6 weist dasselbe Verhalten erneut nach, über den Weg der Produktion. Begründung in den Consistency notes."
    - kind: drift
      target: project/features/premature-bolting-phase-sequence.md:86
      resolution: proceed
      evidence: "Die Referenzen nannten 'F-18 (failure-cause-class.md)'; die Datei ist F-19 (failure-cause-class.md:2), F-18 ist soil-hazard-knowledge.md. Im selben Change berichtigt."
    - kind: drift
      target: spec/req/REQ-003_Phasensteuerung.md:1459
      resolution: proceed
      evidence: "Das Biennial-Template plant bolting (Reihenfolge 5) mit Folgephase flowering (:1460); 'Systemphase Schossen … hat keine Folgephase' als Eigenschaft der geteilten Phasendefinition widerspräche dem. Die Terminalität gehört an den Eintrag (phase_sequence.py:58). Im selben Change umformuliert."
    - kind: prior-art
      target: src/backend/app/domain/services/phase_service.py:483
      resolution: proceed
      evidence: "resolve_sequence_auto_target nimmt den nächsten Eintrag nach sequence_order (:483-486); indoor_default endet auf einem nicht-terminalen ripening (phase_sequences.yaml:786-790), ein angehängter bolting-Eintrag würde zum automatischen Ziel. _is_last_phase nutzt max(order) (plant_instance_service.py:923). Das Eintragsmodell kennt kein Off-Path (phase_sequence.py:52-62)."
    - kind: prior-art
      target: src/backend/app/migrations/seed_data/species.yaml:2874
      resolution: proceed
      evidence: "lifecycle_overrides ist der bestehende Mechanismus je Art (cultivation_cycle_type, flowering_strategy, growth_determinacy), gelesen von seed_data.py:768-771 in die LifecycleConfig - Kandidat für die Angabe je Art, ohne Option C."
    - kind: drift
      target: src/backend/app/domain/engines/phase_transition_engine.py:132
      resolution: revisit-after Betreiberantwort "Ablehnen oder nur nicht markieren?"
      evidence: "validate_transition (:132-169) prüft nur Auflösbarkeit und Reihenfolge; eine Ablehnung nach Sequenz-Zugehörigkeit gibt es dort nicht. 'Abgelehnt wie jeder Wechsel in eine Phase außerhalb der Sequenz' (acceptance-5) wäre neues Verhalten, keine Wiederverwendung."
    - kind: prior-art
      target: project/requirements/req003-lifecycle-engine.md:75
      resolution: proceed
      evidence: "R6: 'WHEN a vegetative -> bolting transition occurs under stress conditions, the engine SHALL mark it is_premature=true (E6)' - ein Anforderungs-Artefakt zu E6 existiert; F-35 ändert es (Markierung von Hand, auch aus ripening)."
---

## Description

Schosst ein Salat, ein Spinat oder ein Kohlrabi vorzeitig, ist die Ernte
vorbei. Kamerplanter kennt dafür seit REQ-003 E6 eine Markierung
(`is_premature`) und schlägt seit F-19 beim Erfassen eines Ausfalls die
Ursache „Schossen“ vor. Beides erreicht heute keinen Nutzer: Der
Phasenwechsel-Dialog bietet die Phase „Schossen“ für keine Art an, und selbst
ein Wechsel über die API wird nicht als vorzeitig markiert, weil die Markierung
an den alten Wachstumsphasen hängt, die Pflanze aber in einer Phase ihrer
Phasensequenz steht.

Nach dieser Änderung gehört das vorzeitige Schossen zum Phasensequenz-Modell:
Es gibt eine Phase „Schossen“ außerhalb des linearen Pfads, und je Art ist
festgehalten, aus welchen Phasen ein vorzeitiges Schossen beginnen kann. Für
diese Arten — und nur für sie — bietet der Phasenwechsel-Dialog in einer
dieser Phasen zusätzlich „Schossen (vorzeitig)“ an. Setzt der Nutzer die
Pflanze dorthin, trägt der Phasenverlauf die Markierung, und der Ausfall-Dialog
schlägt „Schossen“ als Ursache vor. Kamerplanter löst das Schossen nie selbst
aus: Es bleibt eine Markierung des Handwechsels, ohne Schwellenwerte. Dreizehn
Arten sind aufgenommen: Spinat, Salat, Radieschen, Koriander, Rucola,
Knollenfenchel, Rote Bete, Sellerie, Knollensellerie, Zwiebel, Möhre, Kohlrabi
und Kopfkohl.

## Acceptance criteria

- [ ] **acceptance-1** REQ-003 E6 beschreibt das vorzeitige Schossen im Phasensequenz-Modell, bevor Seed-Daten geändert werden: die Phase `bolting` außerhalb des linearen Pfads, je Art die Phasen, aus denen ein vorzeitiges Schossen beginnen kann, die Markierung allein durch den Handwechsel (kein automatischer Auslöser, keine Schwellenwerte), die Abgrenzung zum planmäßigen Schossen zweijähriger Arten und die dreizehn Arten. Der Text spricht nicht mehr von einer Übergangsregel `vegetative → bolting`; der Verweis in E5 (Vorbelegung der Ausfallursache `bolting`) stimmt mit dem neuen Text überein.
- [ ] **acceptance-2** Je Art ist lesbar festgehalten, aus welchen Phasen ein vorzeitiges Schossen beginnen kann; eine Art ohne Angabe kennt kein vorzeitiges Schossen. Eine Angabe, die eine Phase nennt, die nicht zur Phasensequenz der Art gehört, oder die die Ruhephase (`dormancy`) nennt, wird beim Speichern abgelehnt. Die Phase „Schossen“ ist eine Systemphase mit deutscher und englischer Bezeichnung. Als vorzeitiges Schossen liegt sie außerhalb des linearen Pfads: Sie erlaubt keine Ernte, und aus ihr führt kein Wechsel in eine andere Phase. Das planmäßige Schossen zweijähriger Arten (REQ-003 D1, mit der Folgephase Blüte) bleibt davon unberührt.
- [ ] **acceptance-3** Genau die dreizehn Arten tragen die Angabe in den Seed-Daten (Gleichheit mit der ausgeschriebenen Liste, keine Teilmenge), jede mit einem Steckbrief-Abschnitt „Vorzeitiges Schossen“ als Quelle (Auslöser, Belegklasse). Blatt- und Krautkulturen nennen die vegetative Phase und jede Phase, in der geerntet wird (Spinat: `vegetative` und `ripening`); zweijährige Arten nennen nur Phasen des ersten Jahres. Kein Schwellenwert wird gesetzt; die kritische Tageslänge des Spinats (13 h) bleibt an seinem Lebenszyklus. Das Seed-Schema lehnt eine Angabe außerhalb dieser Regeln ab.
- [ ] **acceptance-4** Steht eine Pflanze einer dieser Arten in einer der genannten Phasen, bietet der Phasenwechsel-Dialog zusätzlich „Schossen (vorzeitig)“ an, sichtbar abgesetzt von den Phasen des linearen Pfads und mit einem Satz, was die Wahl bedeutet (Ende des Erntefensters). Für jede andere Art und in jeder anderen Phase erscheint der Eintrag nicht. Beschriftungen DE + EN.
- [ ] **acceptance-5** Setzt der Nutzer eine solche Pflanze aus einer der genannten Phasen nach „Schossen“, trägt der neue Eintrag des Phasenverlaufs `is_premature: true`. Ein Wechsel nach „Schossen“ für eine Art ohne Angabe oder aus einer nicht genannten Phase wird abgelehnt wie jeder Wechsel in eine Phase außerhalb der Sequenz. Aus „Schossen“ führt kein Wechsel in eine andere Phase; die Pflanze kann geerntet, entfernt oder als Ausfall erfasst werden.
- [ ] **acceptance-6** Nach dem Handwechsel aus der Erntephase nach „Schossen“ schlägt der Ausfall-Dialog für eine Salat-Pflanze und für eine Spinat-Pflanze die Ursache „Schossen“ vor; für eine Zwiebel auf ihrem planmäßigen Weg (`dormancy → flowering`) schlägt er nichts vor. Nachgewiesen ist das über den Weg der Produktion: echte Datenzugriffsschicht, Pflanze mit einem Phasenschlüssel ihrer Phasensequenz, Wechsel und Abfrage über die API — ohne nachgestelltes Repository und ohne Schlüssel der alten Wachstumsphasen.
- [ ] **acceptance-7** Eine bestehende Installation hat nach der Migration die Phase „Schossen“ und die Angaben der dreizehn Arten; ein zweiter Lauf ändert nichts. Die bisherige Spinat-Regel (`vegetative → bolting`, `photoperiod_based`) und die alte Wachstumsphase `bolting` des Spinats bestehen danach nicht mehr als zweiter Weg. Bestehende Einträge des Phasenverlaufs bleiben unverändert. Eine Pflanze, die auf der alten Spinat-Phase `bolting` steht, steht danach auf der neuen Phase „Schossen“; die aktuelle Phase jeder anderen Pflanze bleibt, wie sie ist.
- [ ] **acceptance-8** Kein automatischer Lauf setzt eine Pflanze nach „Schossen“: Weder die Seed-Daten noch die Phasensequenzen enthalten einen Auslöser dorthin, „Schossen“ ist nie die nächste Phase des automatischen Weiterlaufs und zählt nicht als letzte Phase einer Sequenz; ein Test hält das fest, solange keine Betreiberentscheidung etwas anderes sagt. Die bisherigen E6-Tests, die mit einem nachgestellten Repository und Schlüsseln der alten Wachstumsphasen grün waren, sind durch Tests ersetzt, die rot werden, wenn die Markierung im Weg der Produktion nicht ankommt.
- [ ] **acceptance-9** Die Nutzerdoku (DE + EN) beschreibt, für welche Arten und in welchen Phasen „Schossen (vorzeitig)“ angeboten wird, dass Kamerplanter es nicht selbst erkennt, und was danach im Ausfall-Dialog vorgeschlagen wird.

## Test hooks

- **acceptance-1** — spec diff review of `spec/req/REQ-003_Phasensteuerung.md` (E6 `:1920-1929`, E5 `:1883-1886`, `:1910-1911`, version line) — pending
- **acceptance-2** — unit tests of the model validation (phase outside the species' sequence, `dormancy`, empty list); API test reading the field; unit test of the phase definition (`allows_harvest` false, terminal) — pending
- **acceptance-3** — unit test over the seed files: the set of species with the entry equals the written-out list of thirteen; per species the start phases follow the rule (harvest phases of leaf crops, first-year phases of biennials, never `dormancy`); schema validation red for a violating entry; Steckbrief sections present (`spec/knowledge/plants/`) — pending
- **acceptance-4** — vitest on `PhaseTransitionDialog` (listed species in a listed phase: entry shown and set apart; other species / other phase: absent); i18n completeness check; E2E on the dialog for one species — pending
- **acceptance-5** — unit tests of `PhaseTransitionEngine` driven by sequence-entry keys (premature flag set; refusal for a species without the entry and from an unlisted phase — new behaviour, `validate_transition` `:132-169` checks resolvability and order only; no transition out of bolting) — pending
- **acceptance-6** — integration test against a real ArangoDB (CI tier): seeded lettuce and spinach, plant on a `PhaseSequenceEntry` key, `POST` transition to bolting, `GET termination-options` → `suggested_cause = bolting`; onion `dormancy → flowering` → no suggestion. No `MagicMock` repository, no `GrowthPhase` key — pending
- **acceptance-7** — migration test: run twice (idempotent), spinach's legacy rule and legacy phase gone, a plant on the legacy `bolting` key moved to the new phase, phase history and every other `current_phase_key` unchanged — pending
- **acceptance-8** — guard test: no trigger leads to bolting (seed files and phase sequences); `check_auto_transitions` and `resolve_sequence_auto_target` (`phase_service.py:483-486`) never yield bolting, `_is_last_phase` (`plant_instance_service.py:923`) ignores it; the replaced E6 tests fail when `_is_premature` reads the legacy key-space (falsification recorded in the PR) — pending
- **acceptance-9** — `mkdocs build --strict` + doc review (DE + EN) — pending

## Consistency notes

Erster Lauf von `feature-consistency-reviewer@8ed73f4c1` am 2026-12-10 gegen den Arbeitsstand auf `8ed73f4c1` (origin/develop) mit dem Entwurf dieser Datei; ausgelöst von der Planungssitzung, nur lesend, kein Test gelaufen. Der Agent meldet, dass `spec/project/feature/` im Repository fehlt; er folgte dem Auftrag und seinem festen Vokabular. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen.

**Die Fakten aus Issue #3152, gegen `8ed73f4c1` geprüft (alle belegt).** Der Kommentar vom 2026-11-28 maß auf `17e1034d2`; einige Zeilen haben sich verschoben.

- Die aktuelle Phase einer Pflanze ist ein Schlüssel eines Eintrags ihrer Phasensequenz, kein Schlüssel der alten Wachstumsphasen (`plant_instance_service.py:1455-1459`, `:588-590`; im Kommentar `:1371-1394`). Die Prüfung auf Zugehörigkeit zur Sequenz sitzt nur auf dem Anlegen, nicht auf dem Phasenwechsel.
- Der Phasenwechsel-Dialog bietet nur die Einträge der Sequenz an (`PhaseTransitionDialog.tsx:67-72`; alte Wachstumsphasen nur ohne oder bei leerer Sequenz, `:80`).
- Keine Phasensequenz kennt `bolting` (`phase_sequences.yaml`, Definitionen `:7-332`, Suche ohne Treffer). Die Phase des Spinats ist eine alte Wachstumsphase mit der Regel `vegetative → bolting`, `photoperiod_based`, `is_premature` (`lifecycles_outdoor.yaml:1723-1729`, `:1733-1736`); der Spinat ist an `annual_harvest` gebunden (`:1683`). Die Entscheidung vom 2026-11-27 (Regel auf `manual`, zweite Regel aus `ripening`) ist im Seed nicht umgesetzt.
- `_is_premature` liest die Regeln unter `growth_phases/{Schlüssel}` (`phase_transition_engine.py:115-123`, `lifecycle_repository.py:290-293`) und findet mit einem Sequenz-Schlüssel keine.
- Der Vorschlag der Ursache braucht `is_premature` an einer Phase namens `bolting` (`failure_cause_engine.py:123-129`, `failure_cause.py:50`; im Kommentar `:122-128`).
- Die bestehenden E6-Tests arbeiten mit einem nachgestellten Repository und den Schlüsseln `ph-veg` / `ph-bolt` (`test_phase_transition_engine.py:223-253`) oder lesen nur die YAML-Datei (`test_seed_lifecycle_activation.py:83-109`).

**Überschneidung mit F-19 (proceed).** Belegt: F-19 acceptance-3 (`failure-cause-class.md:57`, `done`) sagt die Vorbelegung der Ursache `bolting` zu, wenn die Pflanze vorzeitig in die Schoss-Phase ging. Begründung: F-19 hat den Vorschlag geliefert, aber seine Voraussetzung — ein als vorzeitig markierter Wechsel nach „Schossen“ — ist im Weg der Produktion nicht erreichbar. F-35 baut diese Voraussetzung und weist in acceptance-6 dasselbe Verhalten über die echte Kette nach. Es baut den Vorschlag nicht ein zweites Mal; `failure_cause_engine.py` bleibt, wie es ist.

**Planmäßiges Schossen.** Belegt: Im Seed hat keine Sequenz einen Eintrag `bolting` (`biennial_vernalization` hat Keimung, Sämling, vegetativ, Ruhe, Blüte, Reife; `phase_sequences.yaml:687-712`). In der Spec plant das Biennial-Template `bolting` mit der Folgephase Blüte (REQ-003 `:1459-1460`); `phase_role_map.py:67,113` kennt `bolting` als Kernphase. acceptance-2 ist deshalb so gefasst, dass „keine Folgephase“ nur für das vorzeitige Schossen gilt, und acceptance-1 lässt D1 unberührt.

**Wiederverwendbar.** Belegt: `lifecycle_overrides` in `species.yaml` (`:2874`, gelesen von `seed_data.py:768-771`) ist der bestehende Weg für Angaben je Art. Ein Anforderungs-Artefakt zu E6 gibt es (`req003-lifecycle-engine.md:75`, R6); es beschreibt die bisherige Regel.

**Die dreizehn Arten.** Belegt für drei: Rucola, Kohlrabi und Kopfkohl sind Arten im Seed (`species.yaml:1007`, `:924`, `:1049`), ohne Eintrag in `lifecycles_outdoor.yaml`; aus dem Seed-Code abgeleitet landen sie auf `indoor_default` (`phase_sequence_resolver.py:254-255`, `seed_data.py:239`). Spinat: `annual_harvest`; Zwiebel: `biennial_vernalization` (`lifecycles_outdoor.yaml:2524`). **Nicht belegt:** Bindung und Sequenz der übrigen acht Arten.

**Gegen die Betreiberentscheidungen.** Kein direkter Widerspruch. acceptance-5 (Ablehnen) geht über das Entschiedene hinaus und steht unter „Open questions“.

**Vom Agenten nicht geprüft (nicht belegt).** ADR-006 und REQ-001 nur per Suche; `seed_phase_sequences.py`, der Binder, der Guard `test_every_task_is_scheduled_or_dispatched.py` und `check_auto_transitions` ab `:354` nicht gelesen; die übrigen Features nur über Frontmatter und Stichwortsuche; ob Router oder Service einen Wechsel außerhalb der Sequenz ablehnen.

## Risks

- Der Ort der Angabe je Art (Feld an der Art, am Lebenszyklus oder an der Bindung Art ↔ Phasensequenz) ist nicht entschieden; die Kriterien beschreiben nur das Verhalten. Die Phasensequenzen sind geteilte Vorlagen: Eine Lösung, die je Art eine eigene Sequenz verlangt, wäre die abgelehnte Option C.
- Rucola, Kohlrabi und Kopfkohl haben keinen Eintrag in `lifecycles_outdoor.yaml` und landen nach dem Seed-Code auf der Sequenz `indoor_default` (vom Agenten aus dem Code abgeleitet, nicht gegen eine Datenbank geprüft). Diese Sequenz hat `vegetative` und ein erntefähiges `ripening`, dazwischen aber Blüte und Spülen und keine Ruhephase: Für die zweijährigen Kohlrabi und Kopfkohl ist „nur Phasen des ersten Jahres“ (acceptance-3) dort nicht bestimmbar.
- Das Modell der Sequenz-Einträge kennt kein „außerhalb des linearen Pfads“ (`phase_sequence.py:52-62`): Ein angehängter Eintrag „Schossen“ würde zur nächsten Phase des automatischen Weiterlaufs (`phase_service.py:483-486`) und zur letzten Phase (`plant_instance_service.py:923`). Der Entwurf muss das Konzept neu einführen (acceptance-8).
- Der Nachweis über den Weg der Produktion (acceptance-6) braucht die Integrationsstufe mit echter ArangoDB; lokal kann ein Unit-Test, der die Datenbank versehentlich erreicht, grün sein und in der CI rot.
- Neun Kriterien über Spec, Modell, Seed, Engine, Dialog und Migration: Das Feature ist groß. Eine Teilung in „Modell, Engine, Seed, Migration“ und „Dialog und Doku“ ist möglich, wenn der Betreiber es so will.

## Open questions

_Stand 2026-12-10 (zweite Runde): Roadmap-Eintrag, Anforderungs-Gate und Sprint sind entschieden, siehe „Betreiberentscheidungen“. F-35 bleibt `draft`, bis die drei mit „blockiert `ready`“ gekennzeichneten Fragen beantwortet sind._

- **Ablehnen oder nur nicht markieren? — blockiert `ready`.** acceptance-5 lehnt den Wechsel nach „Schossen“ für nicht aufgenommene Arten und aus nicht genannten Phasen ab. Entschieden ist nur, dass der Dialog ihn dort nicht anbietet.
- **Steckbrief als Quelle.** acceptance-3 verlangt je Art einen Steckbrief-Abschnitt (Folgeschritt 1 des Reviews). Die Entscheidung vom 2026-11-27 sagt „die übrigen Fragen folgen dem Vorschlag des Reviews“; ob das die dreizehn Steckbrief-Änderungen einschließt, ist nicht ausdrücklich gesagt.
- **Sequenz für Kohlrabi, Kopfkohl und Rucola — blockiert `ready`.** Sollen sie vor F-35 an eine passende Sequenz gebunden werden, oder nennt ihre Angabe nur `vegetative` und die Erntephase der heutigen Sequenz?
- **Pflanzen auf der alten Spinat-Phase — blockiert `ready`.** acceptance-7 setzt sie auf die neue Phase um; nach den gemessenen Fakten bietet kein Dialog die alte Phase an, über die API ist sie aber erreichbar.
- **Umfang.** Neun Kriterien über Spec, Modell, Seed, Engine, Dialog und Migration; ob das Feature geteilt wird, ist nicht entschieden (siehe „Risks“).

## References

- Issue #3152 (Kommentare vom 2026-11-27 und 2026-11-28, Entscheidung Option B)
- `spec/analysis/agrobiology-premature-bolting-review-3152.md` (§1 Weg vom Seed zum Vorschlag, §4 Aufnahme-Tabelle, §8 Folgeschritte)
- REQ-003 E5 / E6 und das Biennial-Template (D1, `:1457-1466`); F-19 (`failure-cause-class.md`, Vorschlag der Ursache `bolting`, #3151)
- `project/requirements/req003-lifecycle-engine.md` (R6: die bisherige Regel `vegetative → bolting`)
- **Anforderungs-Gate (`spec/project/requirements-elicitation/` § Consumer contract): Override des Betreibers vom 2026-12-10.** Für #3152 gibt es kein Artefakt unter `project/requirements/` und kein `U_gate`; der Betreiber hat das Gate ausdrücklich übersteuert: kein `requirements-elicit`, die Entscheidungen in Issue #3152 genügen (2026-11-27, 2026-11-28, 2026-12-10).

## Betreiberentscheidungen

- **2026-11-27 (abends):** alle dreizehn Arten aus §4 des Reviews; nur Markierung, kein automatischer Auslöser; die Spinat-Regel wird zur Markierung und gilt auch aus `ripening`, die kritische Tageslänge 13 h bleibt am Lebenszyklus; kein Dill; Werte unter 3/3 bleiben `null`; kein Hitze- oder Trockenheits-Auslöser; fehlende Arten sind nicht Teil; der Text von REQ-003 E6 kommt vor dem Seed.
- **2026-11-28:** Option B. Das vorzeitige Schossen zieht in das Phasensequenz-Modell: eine Phase `bolting` außerhalb des linearen Pfads, je Art die Ausgangsphasen, im Dialog nur für diese Arten, die Engine setzt `is_premature` aus dieser Liste. Die dreizehn Arten und „nur Markierung“ bleiben.
- **2026-12-10:** #3152 wird jetzt als eigenes Feature geplant.
- **2026-12-10 (zweite Runde):**
  - **R-28 ist bestätigt**, mit `mvp: true`. Begründung: Der Schoss-Vorschlag aus F-19 ist seit seiner Auslieferung wirkungslos; das ist ein Defekt innerhalb des MVP-Umfangs.
  - **Eigener Sprint nach Sprint 6.** F-35 gehört nicht in Sprint 6 und nicht in Sprint 7 (F-15). Die Sprint-Datei wird erst angelegt, wenn F-35 geplant wird; bis dahin bleibt `sprint: null`.
  - **Anforderungs-Gate übersteuert.** Kein `requirements-elicit`; die Entscheidungen in Issue #3152 genügen (siehe „References“).
  - **F-35 bleibt `draft`**, bis drei Fragen beantwortet sind: Ablehnen oder nur nicht markieren; Kohlrabi, Kopfkohl und Rucola auf `indoor_default`; Pflanzen auf der alten Spinat-Phase.
