---
id: F-35
title: Vorzeitiges Schossen im Phasensequenz-Modell
status: done
roadmap_item: R-28
sprint: 8
created: 2026-12-10
ended: 2026-12-28
verifies_sprint_value: acceptance-4
consistency_check:
  performed_at: '2026-12-27'
  agent_version: feature-consistency-reviewer@e72dff0e5
  findings:
  - kind: overlap
    target: F-19
    resolution: proceed
    evidence: failure-cause-class.md:57 (done) sagt die Vorbelegung zu, 'wenn die Pflanze vorzeitig in die Schoss-Phase ging'; failure_cause_engine.py:123-129 und phase_transition_engine.py:115-123 sind seit dem Vorlauf unverändert.
    rationale: 'Unverändert: F-35 baut die fehlende Voraussetzung (markierter Wechsel im Sequenz-Modell) und fasst den Vorschlag nicht an; Zusammenlegen und Ersetzen scheiden aus, weil F-19 done ist. Absatz in ''## Consistency notes''.'
  - kind: drift
    target: src/backend/app/migrations/versions/v0040_repair_phase_bindings_and_placements.py:190
    resolution: proceed
    evidence: v0040 nimmt den Namensanker aus dem offenen Verlaufseintrag (:190-192); terminate() schließt ihn (phase_transition_engine.py:276-294). Ohne Namen bleibt nur der Lauf nach Tagen (phase_placement.py:109-127), 'older than the whole sequence' ergibt None (:129-132).
    rationale: 'Festlegung (8) ist stimmig, ließ aber die Zielwahl für beendete Pflanzen und für Pflanzen ohne offenen Eintrag offen. Aufgelöst durch Festlegung (9), Betreiberentscheidung 2026-12-27 (Issue #3152).'
  - kind: prior-art
    target: src/backend/app/domain/engines/tenant_export_engine.py:550
    resolution: proceed
    evidence: current_phase_key und phase_histories.phase_key sind _global('phase_sequence_entries', 'growth_phases', 'phase_definitions') (:550, :608); Export-Rücklesen und Import lehnen einen fehlenden Schlüssel ab (tenant_export_service.py:1371-1396).
    rationale: 'Seit #3387 muss jedes Phasendokument bestehen bleiben, auf das ein Verlaufseintrag zeigt: die alte Spinat-Phase und jeder Eintrag bestehender Sequenzen. Hook acceptance-7 und Risks ergänzt.'
  - kind: prior-art
    target: src/backend/tests/unit/guards/test_tenant_export_covers_the_inventory.py:149
    resolution: proceed
    evidence: Der Guard verlangt eine Deklaration für jedes Feld exportierter Modelle, dessen Name auf _key/_keys endet (:149-155, :80-93); Namen ohne diese Endung und Kantenattribute sieht er nicht (:22-25, :242-257).
    rationale: Die Angabe je Art (acceptance-2) wird über Phasennamen geführt, nicht über Schlüssel; Tabelle der Entwurfsoptionen in '### Re-run 2026-12-27'.
  - kind: drift
    target: src/backend/app/data_access/arango/phase_sequence_repository.py:362
    resolution: proceed
    evidence: create_entry, create_definition und create_sequence fügen ohne festen _key ein (:362-369, :85-92, :212-219); der Import übernimmt globale Schlüssel unverändert (tenant_import_engine.py:456-457).
    rationale: 'Eintragsschlüssel sind je Installation verschieden. Das gilt heute für jede Pflanze auf einem Sequenz-Eintrag und ist nicht Sache von F-35 (Issue #3393); F-35 vergibt keine eigenen festen Schlüssel.'
  - kind: prior-art
    target: F-36
    resolution: proceed
    evidence: 'F-36 ist done: _CORE_TO_KC_STAGE (phase_role_map.py:156-181) führt bolting als mid (:169); ein unbekannter Phasenname ergibt still (mid, angenommen) (:202-204). Kein Guard verlangt eine Kernrolle für jeden Phasennamen der Seed-Sequenzen.'
    rationale: Kein gemeinsames Kriterium. Der Hook zu acceptance-10 trägt die Prüfung selbst.
  - kind: prior-art
    target: F-25
    resolution: proceed
    evidence: plant-event-recorder.md:28-39, plant-event-backfill.md:32-35 und plant-timeline-tab.md:113 (F-25 bis F-27, ready, Sprint 10) lesen die Verlaufseinträge, die die Migration von F-35 schließt und neu anlegt.
    rationale: Kein gemeinsames Kriterium; F-25 bis F-27 landen danach. Die Migration setzt einen festen, erkennbaren transition_reason, damit F-26 ihre Einträge von Nutzerwechseln unterscheiden kann.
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
schlägt „Schossen“ als Ursache vor. Ein Wechsel nach „Schossen“ für eine
andere Art oder aus einer anderen Phase bleibt über die API möglich wie
heute; er wird nur nicht als vorzeitig markiert und löst keinen Vorschlag aus.
Die Arten der Liste, die heute an der Sequenz `indoor_default` hängen, werden
zuerst an passende Gemüse-Sequenzen gebunden. Kamerplanter löst das Schossen nie selbst
aus: Es bleibt eine Markierung des Handwechsels, ohne Schwellenwerte. Dreizehn
Arten sind aufgenommen: Spinat, Salat, Radieschen, Koriander, Rucola,
Knollenfenchel, Rote Bete, Sellerie, Knollensellerie, Zwiebel, Möhre, Kohlrabi
und Kopfkohl.

## Acceptance criteria

- [x] **acceptance-1** REQ-003 E6 beschreibt das vorzeitige Schossen im Phasensequenz-Modell, bevor Seed-Daten geändert werden: die Phase `bolting` außerhalb des linearen Pfads, je Art die Phasen, aus denen ein vorzeitiges Schossen beginnen kann, die Markierung allein durch den Handwechsel (kein automatischer Auslöser, keine Schwellenwerte), die Abgrenzung zum planmäßigen Schossen zweijähriger Arten und die dreizehn Arten; er sagt auch, dass ein Wechsel nach „Schossen“ außerhalb dieser Angaben nicht abgelehnt, sondern nur nicht markiert wird. Der Text spricht nicht mehr von einer Übergangsregel `vegetative → bolting`; der Verweis in E5 (Vorbelegung der Ausfallursache `bolting`) stimmt mit dem neuen Text überein, und R6 im Anforderungs-Artefakt (`project/requirements/req003-lifecycle-engine.md`) ist nachgezogen.
- [x] **acceptance-2** Je Art ist lesbar festgehalten, aus welchen Phasen ein vorzeitiges Schossen beginnen kann; eine Art ohne Angabe kennt kein vorzeitiges Schossen. Eine Angabe, die eine Phase nennt, die nicht zur Phasensequenz der Art gehört, oder die die Ruhephase (`dormancy`) nennt, wird beim Speichern abgelehnt. Die Phase „Schossen“ ist eine Systemphase mit deutscher und englischer Bezeichnung. Als vorzeitiges Schossen liegt sie außerhalb des linearen Pfads: Sie ist keine Erntephase, der Dialog bietet aus ihr keinen weiteren Phasenwechsel an, und der automatische Weiterlauf setzt sie nicht fort. Das planmäßige Schossen zweijähriger Arten (REQ-003 D1, mit der Folgephase Blüte) bleibt davon unberührt.
- [x] **acceptance-3** Genau die dreizehn Arten tragen die Angabe in den Seed-Daten (Gleichheit mit der ausgeschriebenen Liste, keine Teilmenge): *Spinacia oleracea* (Spinat), *Lactuca sativa* (Salat), *Raphanus sativus* (Radieschen), *Coriandrum sativum* (Koriander), *Eruca vesicaria* (Rucola), *Foeniculum vulgare* (Knollenfenchel), *Beta vulgaris* subsp. *vulgaris* (Rote Bete), *Apium graveolens* (Sellerie), *Apium graveolens* var. *rapaceum* (Knollensellerie), *Allium cepa* (Zwiebel), *Daucus carota* (Möhre), *Brassica oleracea* var. *gongylodes* (Kohlrabi) und *Brassica oleracea* var. *capitata* (Kopfkohl), jede mit einem Steckbrief-Abschnitt „Vorzeitiges Schossen“ als Quelle (Auslöser, Belegklasse). Die sechs einjährig angebauten Arten (Spinat, Salat, Radieschen, Koriander, Rucola, Knollenfenchel) nennen die vegetative Phase und jede Phase ihrer Sequenz, in der geerntet wird (Spinat: `vegetative` und `ripening`); die sieben zweijährigen Arten (Rote Bete, Sellerie, Knollensellerie, Zwiebel, Möhre, Kohlrabi, Kopfkohl) nennen nur Phasen des ersten Jahres, also Phasen vor der Ruhephase ihrer Sequenz. Kein Schwellenwert wird gesetzt; die kritische Tageslänge des Spinats (13 h) bleibt an seinem Lebenszyklus. Das Seed-Schema lehnt eine Angabe außerhalb dieser Regeln ab.
- [x] **acceptance-4** Steht eine Pflanze einer dieser Arten in einer der genannten Phasen, bietet der Phasenwechsel-Dialog zusätzlich „Schossen (vorzeitig)“ an, sichtbar abgesetzt von den Phasen des linearen Pfads und mit einem Satz, was die Wahl bedeutet (Ende des Erntefensters). Für jede andere Art und in jeder anderen Phase erscheint der Eintrag nicht. Beschriftungen DE + EN.
- [x] **acceptance-5** Setzt der Nutzer eine solche Pflanze aus einer der genannten Phasen nach „Schossen“, trägt der neue Eintrag des Phasenverlaufs `is_premature: true`. Ein Wechsel nach „Schossen“ für eine Art ohne Angabe oder aus einer nicht genannten Phase wird angenommen wie heute (kein 422), trägt aber `is_premature: false` und löst keinen Vorschlag aus. F-35 führt keine neue Ablehnung eines Phasenwechsels ein; was die API heute annimmt, nimmt sie weiter an, auch die erzwungene Korrektur (`force`) aus „Schossen“ heraus. Eine Pflanze in „Schossen“ kann wie jede andere beendet werden (Grund „geerntet“, entfernt oder als Ausfall erfasst).
- [x] **acceptance-6** Nach dem Handwechsel aus der Erntephase nach „Schossen“ schlägt der Ausfall-Dialog für eine Salat-Pflanze und für eine Spinat-Pflanze die Ursache „Schossen“ vor; für eine Pflanze einer nicht aufgenommenen Art, die über die API nach „Schossen“ gesetzt wurde, und für eine Spinat-Pflanze, die aus einer nicht genannten Phase dorthin gesetzt wurde, schlägt er nichts vor. Nachgewiesen ist das über den Weg der Produktion: echte Datenzugriffsschicht, Pflanze mit einem Phasenschlüssel ihrer Phasensequenz, Wechsel und Abfrage über die API — ohne nachgestelltes Repository und ohne Schlüssel der alten Wachstumsphasen.
- [x] **acceptance-7** Eine bestehende Installation hat nach der Migration die Phase „Schossen“ und die Angaben der dreizehn Arten; ein zweiter Lauf ändert nichts. Die bisherige Spinat-Regel (`vegetative → bolting`, `photoperiod_based`) besteht danach nicht mehr, und weder Dialog noch automatischer Lauf führen in die alte Wachstumsphase `bolting` des Spinats; sie bleibt als Bezeichnung für abgeschlossene Verlaufseinträge lesbar, und die API nimmt ihren Schlüssel als Ziel eines Wechsels weiter an wie heute (acceptance-5). Eine Spinat-Pflanze, die auf der alten Spinat-Phase `bolting` steht, steht danach auf der neuen Phase „Schossen“ mit der Markierung: Die Migration schließt ihren offenen Verlaufseintrag ab, wie es jeder Phasenwechsel tut (Ende, daraus berechnete Dauer, Grund des Wechsels), und legt einen neuen Eintrag der Phase „Schossen“ mit `is_premature: true` an. Bestehende Verlaufseinträge bleiben erhalten und werden nicht umgeschrieben (Phase, Beginn und Markierung bleiben, wie sie sind); am offenen Eintrag setzt die Migration allein die Abschlussangaben, die jeder Phasenwechsel setzt (Ende, Dauer, Grund). Hat eine nicht beendete Pflanze keinen offenen Verlaufseintrag, entsteht der neue Eintrag trotzdem; er führt die Zyklusnummer der Pflanze fort. Eine beendete Pflanze (`removed_on` gesetzt) bekommt keinen neuen Eintrag; ihr wird wie in v0040 nur die aktuelle Phase umgeschrieben. Die aktuelle Phase jeder anderen Pflanze bleibt, wie sie ist, ausgenommen die Pflanzen der dreizehn Arten, die acceptance-10 in ihre Sequenz umsetzt. „Genannte Phase“ in acceptance-4 und -5 meint den Eintrag der gebundenen Sequenz, nicht den Namen einer Phase.
- [x] **acceptance-8** Kein automatischer Lauf setzt eine Pflanze vorzeitig nach „Schossen“: Weder die Seed-Daten noch die Phasensequenzen enthalten einen Auslöser für das vorzeitige Schossen, und als Phase außerhalb des linearen Pfads ist es nie die nächste Phase des automatischen Weiterlaufs und zählt nicht als letzte Phase einer Sequenz; ein Test hält das fest, solange keine Betreiberentscheidung etwas anderes sagt. Das planmäßige Schossen zweijähriger Arten als Eintrag des linearen Pfads (REQ-003 D1, E2) ist davon nicht erfasst. Die bisherigen E6-Tests, die mit einem nachgestellten Repository und Schlüsseln der alten Wachstumsphasen grün waren, sind durch Tests ersetzt, die rot werden, wenn die Markierung im Weg der Produktion nicht ankommt.
- [x] **acceptance-9** Die Nutzerdoku (DE + EN) beschreibt, für welche Arten und in welchen Phasen „Schossen (vorzeitig)“ angeboten wird, dass Kamerplanter es nicht selbst erkennt, und was danach im Ausfall-Dialog vorgeschlagen wird.
- [x] **acceptance-10** Bevor die Angaben aus acceptance-3 gesetzt werden, hängt keine der dreizehn Arten mehr an der Sequenz `indoor_default`: Jede Art der Liste, die heute dort landet (nach dem Seed-Code alle außer Spinat und Zwiebel, darunter Kohlrabi, Kopfkohl, Rucola und Salat), ist an eine passende Gemüse-Sequenz gebunden. Die Bindung steht im Steckbrief der Art in einer eigenen Zeile „Phasensequenz“ neben der Zeile „Lebenszyklus“ und ist von dort in die Seed-Daten übernommen; zweijährige Arten bekommen eine Sequenz, in der das erste Jahr von Ruhe und Blüte getrennt ist. Eine bestehende Installation hat die neue Bindung nach der Migration, mit genau einer Bindung je Art, auch wenn Spinat oder Zwiebel dort auf `indoor_default` zeigten oder zwei Bindungen trugen; der Bindungsbericht beim Start meldet für die dreizehn Arten danach keine Abweichung. Vorhandene Pflanzen der dreizehn Arten, deren aktuelle Phase kein Eintrag der gebundenen Sequenz ist, sind nach der Migration in diese Sequenz umgesetzt, gleich ob sie auf einem Eintrag von `indoor_default` oder auf einer alten Wachstumsphase der Art standen (etwa eine Spinat-Pflanze auf dem alten `vegetative`) und gleich ob sich die Bindung der Art auf dieser Installation geändert hat. Die Zielphase bestimmt die Regel der Migration v0040 (Phase gleichen Namens, sonst nach den seit der Pflanzung verstrichenen Tagen); der Schoss-Eintrag außerhalb des linearen Pfads ist dabei nie Ziel, weder über den Namen noch über die Tage. Anders als v0040 überschreibt die Migration den offenen Verlaufseintrag nicht: Sie schließt ihn zum Zeitpunkt der Migration ab und legt einen neuen Eintrag der Zielphase an, der zum selben Zeitpunkt beginnt (kein rückdatierter Beginn), auch wenn die Zielphase denselben Namen trägt. Die Phase, in der die Pflanze stand, bleibt so im Verlauf sichtbar; kein bestehender Eintrag wird umgeschrieben, am offenen werden allein die Abschlussangaben gesetzt, die jeder Phasenwechsel setzt (Ende, Dauer, Grund). Hat eine nicht beendete Pflanze keinen offenen Verlaufseintrag, entsteht der neue Eintrag trotzdem; er führt die Zyklusnummer der Pflanze fort. Eine beendete Pflanze (`removed_on` gesetzt) bekommt keinen neuen Eintrag; ihr wird wie in v0040 nur die aktuelle Phase umgeschrieben. Eine Pflanze auf der alten Spinat-Phase `bolting` setzt allein acceptance-7 um. Eine Pflanze, die die Regel nicht einordnen kann, bleibt stehen und erscheint im Erreichbarkeitsbericht beim Start (wie heute jede Pflanze auf einer fremden Sequenz) sowie mit ihrer Anzahl im Protokoll der Migration.

## Test hooks

- **acceptance-1** — spec diff review of `spec/req/REQ-003_Phasensteuerung.md` (E6 `:1920-1929`, E5 `:1883-1886`, `:1910-1911`, version line) — passing: spec diff reviewed against `develop` on 2026-12-28 (REQ-003 v2.27 E6/E5, R6 in the requirements artefact)
- **acceptance-2** — unit tests of the model validation (phase outside the species' sequence, `dormancy`, empty list); API test reading the field; unit test of the sequence entry that carries premature bolting (`allows_harvest` false at `PhaseSequenceEntry`, `phase_sequence.py:58-59`; not offered as a source in the dialog, not continued by the auto-advance) — passing: `tests/unit/domain/services/test_premature_bolting_phase.py`, `tests/api/test_species_premature_bolting_api.py`, vitest `PhaseTransitionDialog.test.tsx`
- **acceptance-3** — unit test over the seed files: the set of species with the entry equals the written-out list of thirteen; per species the start phases follow the rule of its group (the six annually grown species: vegetative phase and every harvest phase of their sequence; the seven biennials: only phases before the rest phase of their sequence; never `dormancy`); schema validation red for a violating entry; Steckbrief sections present (`spec/knowledge/plants/`) — passing: `tests/unit/migrations/test_seed_premature_bolting.py`; no test pins that spinach's 13 h stay at its lifecycle (seed checked by reading)
- **acceptance-4** — vitest on `PhaseTransitionDialog` (listed species in a listed phase: entry shown and set apart; other species / other phase: absent); i18n completeness check; E2E on the dialog for one species — passing: vitest `PhaseTransitionDialog.test.tsx`, `keyCatalog.test.ts`; E2E TC-003-049 green in e2e-nightly `light` on `develop` (runs 52189073928 and 52206574350); the separator line itself has no assertion
- **acceptance-5** — unit tests of `PhaseTransitionEngine` driven by sequence-entry keys (premature flag set for a listed species from a listed phase; a species without the entry and an unlisted phase: accepted as today, `is_premature` false; `validate_transition` `:132-169` unchanged in what it accepts, `force` out of bolting as today) — passing: `tests/unit/domain/engines/test_premature_bolting_transition.py`, `tests/integration/test_premature_bolting_reach.py` (incl. `test_a_bolted_plant_ends_like_any_other`); exception by operator decision 2026-12-28: a planting run refuses a foreign or unknown target phase (422)
- **acceptance-6** — integration test against a real ArangoDB (CI tier): seeded lettuce and spinach, plant on a `PhaseSequenceEntry` key, `POST` transition to bolting, `GET termination-options` → `suggested_cause = bolting`; a plant of an unlisted species moved to bolting through the API and a spinach plant moved there from an unlisted phase → no suggestion (red when the marker is set outside the list). No `MagicMock` repository, no `GrowthPhase` key — passing: `tests/integration/test_premature_bolting_reach.py::test_bolting_out_of_the_harvest_phase_suggests_the_cause` and the two negative cases, CI tier with a real ArangoDB
- **acceptance-7** — migration test: run twice (idempotent), spinach's legacy rule gone, the legacy phase no target of dialog or auto-advance but still resolvable for closed history entries and still accepted as a target by the API, a plant on the legacy `bolting` key has its open entry closed and a new entry on the new phase with `is_premature` true, the closing fields of the open entry are the ones every transition sets (`exited_at`, `actual_duration_days`, `transition_reason`; `phase_transition_engine.py:218-224`) and every other field of every pre-existing history entry is unchanged, a live plant without an open entry still gets the new entry with the plant's cycle number, a terminated plant (`removed_on` set, `phase_transition_engine.py:277-303`) gets no new entry and only its `current_phase_key` rewritten, every other `current_phase_key` unchanged except the plants acceptance-10 moves export read-back (added 2026-12-27, #3387): a tenant with a closed history entry on the legacy spinach `bolting` phase still exports `completed`, because the legacy phase document and every entry of the existing sequences stay in place — passing: `tests/integration/test_v0116_premature_bolting.py`; the legacy key as API target is covered at engine level only, and no fixture plant of an unlisted species pins "every other `current_phase_key` unchanged"
- **acceptance-8** — guard test: no trigger leads to premature bolting (seed files and phase sequences); `check_auto_transitions` and `resolve_sequence_auto_target` (`phase_service.py:483-486`) never yield the off-path bolting entry, `_is_last_phase` (`plant_instance_service.py:934`) ignores it; a planned bolting entry on the linear path of a biennial sequence is not covered by the guard; the replaced E6 tests fail when `_is_premature` reads the legacy key-space (falsification recorded in the PR) — passing: `tests/unit/guards/test_no_trigger_leads_to_premature_bolting.py`; the falsification against the legacy key-space is not recorded in the PR
- **acceptance-9** — `mkdocs build --strict` + doc review (DE + EN) — passing: `mkdocs build --strict` green locally on `develop` (2026-12-28), doc review DE + EN
- **acceptance-10** — unit test over the seed files: none of the thirteen species resolves to `indoor_default` (`phase_sequence_resolver.py:254-255`), each binding equals the Steckbrief line "Phasensequenz" (`spec/knowledge/plants/`); migration test: rebinding is idempotent; start states "spinach or onion on `indoor_default`" and "two `has_phase_sequence` edges" end with exactly one binding; `report_binding_divergence` (`seed_data.py:313-420`) reports none of the thirteen afterwards; an existing plant of one of the thirteen species whose current phase is no entry of the bound sequence (start states: an `indoor_default` entry; a legacy growth phase of the species such as spinach's old `vegetative`; binding unchanged on this installation) sits on an entry of the bound sequence (same phase name, otherwise elapsed days; target chosen by `phase_placement` as in v0040 `:158-210`), never on the off-path bolting entry; unlike v0040 (`:276-289`, which overwrites `phase_key`, `phase_name` and `entered_at` of the open entry) its open history entry is closed at migration time and a new entry of the target phase starts at the same instant, also for a same-name target; a live plant without an open history entry (v0040 `:233-237`, `:276`) still gets the new entry, carrying the plant's cycle number; a terminated plant gets no new entry; every history entry that existed before is unchanged except the closing fields (`exited_at`, `actual_duration_days`, `transition_reason`) of the one that was open; `phase_reachability` reports no `KIND_FOREIGN_SEQUENCE` for the moved plant; a plant the placement rule declines is left, listed by the reachability report at startup (`seed_data.py:423-474`) and counted in the migration log added 2026-12-27: every phase of a new shared sequence resolves through `core_phase` to a key of `_CORE_TO_KC_STAGE` (`phase_role_map.py:156-181`), no entry of an existing sequence is removed (`seed_phase_sequences.py:147-150` deletes entries missing from the YAML), an ended plant and a living plant without an open history entry take their name anchor from the phase they stand on, and an ended plant is never placed by elapsed days (planning rule 9) — passing: `tests/unit/migrations/test_steckbrief_seed_phase_sequence.py`, `tests/integration/test_v0116_premature_bolting.py`; a hand-set binding is rebound since #3409; the migration log event and the startup report are checked through the report details and the engine function, not as log lines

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

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen. Auslöser: acceptance-2 war nach dem ersten Lauf umformuliert, der Verweis F-18 → F-19 berichtigt und acceptance-8 ergänzt; nichts davon war geprüft. Die Feature-Spec hat der Agent diesmal gelesen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen; „abgeleitet“: aus dem Code gefolgert, nicht gegen eine Datenbank geprüft. Fundstellen in dieser Datei sind die des Commits `3f4d5935f`.

**Verdikt des Agenten.** Formal sperrt nichts das Gate: Die einzige Überschneidung (F-19) trägt `proceed` mit Begründung. Inhaltlich stehen neben den drei offenen Betreiberfragen fünf Punkte vor `ready`. Kein Kriterium ist in diesem Change geändert; F-35 bleibt `draft`.

1. **acceptance-8 widerspricht acceptance-2 und REQ-003 D1/E2 (belegt).** „Nie die nächste Phase des automatischen Weiterlaufs“ und „kein Auslöser dorthin“ stehen ohne die Einschränkung „vorzeitig“; das Biennial-Template plant `bolting` als Folgephase (REQ-003 `:1452-1462`, `:1841`). Heute hielte der Test nur, weil keine Sequenz im Seed einen Eintrag `bolting` hat. Reine Textkorrektur.
2. **acceptance-7 ist in sich nicht erfüllbar (belegt).** „Phasenverlauf unverändert“, „die alte Phase besteht nicht mehr“ und „die Pflanze steht auf der neuen Phase“ schließen sich aus, weil der offene Verlaufseintrag die Phase bestimmt (`phase_service.py:396`, `:426`). Das Kriterium braucht eine Ausnahme für den offenen Eintrag oder einen neuen Eintrag; mitzuklären ist, ob die Migration dort `is_premature` setzt.
3. **acceptance-5 beruft sich auf ein Verhalten, das es nicht gibt (belegt).** Weder Router (`phases/router.py:65-74`) noch Service (`phase_service.py:543-560`) noch Engine (`phase_transition_engine.py:125-169`) lehnen einen Wechsel außerhalb der Sequenz ab; jeder auflösbare Schlüssel mit höherer Reihenfolge wird angenommen, auch das alte Spinat-`bolting`. Ob „kein Wechsel aus Schossen“ auch die erzwungene Korrektur (`force`) sperrt, sagt kein Kriterium.
4. **Der Hook zu acceptance-2 ist veraltet (belegt).** Er prüft die Phasendefinition; `allows_harvest` und `is_terminal` gibt es nur am Sequenz-Eintrag (`phase_sequence.py:58-59`).
5. **Die Sequenz-Frage betrifft vermutlich elf Arten, nicht drei (abgeleitet).** Nur Spinat und Zwiebel haben im Seed eine ausdrückliche Sequenz; die übrigen elf, darunter der Salat aus acceptance-6, landen nach dem Seed-Code auf `indoor_default`. Vor der Antwort des Betreibers gegen eine Datenbank zu prüfen.

**Weitere Beobachtungen (belegt).** acceptance-2 („erlaubt keine Ernte“) und acceptance-5 („kann geerntet … werden“) meinen Verschiedenes mit „Ernte“ (Erntephase gegen Beenden mit dem Grund „geerntet“); „außerhalb der Sequenz“ (acceptance-5, abgelehnt) und „außerhalb des linearen Pfads“ (acceptance-2, angeboten) sind fast gleiche Wendungen mit entgegengesetzter Folge. Der Negativfall der Zwiebel in acceptance-6 (`dormancy → flowering`) wird ohne eine Zeile Code von F-35 grün (`failure_cause_engine.py:127`) und kann nicht rot werden. Für Pflanzen auf einem alten Schlüssel gibt es heute einen automatischen Weg nach `bolting` (`tasks/phase_transitions.py:256-263`); acceptance-7 und -8 entfernen ihn. Weitere Leser der Sequenz-Einträge, die „Risks“ nicht nennt: `phase_service.py:112`, `:355`, `activity_plan_service.py:148`, `calendar_service.py:311`, `find_phase_key_by_role` (`phase_service.py:508-524`).

**Welche Frage blockiert welches Kriterium.** „Ablehnen oder nur nicht markieren“: acceptance-5 (zweiter Satz), mittelbar acceptance-7. „Sequenz der Arten auf `indoor_default`“: acceptance-3, daraus acceptance-4, -7 und -9, bei zutreffender Ableitung auch acceptance-6. „Pflanzen auf der alten Spinat-Phase“: acceptance-7.

**Schicksal der sieben Befunde des ersten Laufs.** (1) Überschneidung F-19: bleibt. (2) Verweis F-18: erledigt. (3) REQ-003 `:1459`: für acceptance-2 erledigt, offen in acceptance-8 und im Hook zu acceptance-2. (4) `phase_service.py:483`: bleibt, ergänzt um `phase_role_map.py:113`. (5) `species.yaml:2874`: bleibt, mit Einschränkung zu anderen Seed-Dateien. (6) `phase_transition_engine.py:132`: bestätigt und verschärft. (7) R6: bleibt; kein Kriterium zieht R6 nach.

**Vom Agenten nicht geprüft (nicht belegt).** Die übrigen Feature-Dateien im Volltext (außer F-19); ADR-006, REQ-001; die E6-Tests; `seed_phase_sequences.py`, der Binder, die Lader von `plant_info*.yaml`; `check_auto_transitions` ab `:354`; Seed-Schemas, Steckbriefe, `docs/`, i18n; Issue #3152; jede Datenbank.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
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
      evidence: "resolve_sequence_auto_target nimmt den nächsten Eintrag nach sequence_order (:483-486); indoor_default endet auf einem nicht-terminalen ripening (phase_sequences.yaml:786-790), ein angehängter bolting-Eintrag würde zum automatischen Ziel. _is_last_phase nutzt max(order) (plant_instance_service.py:934). Das Eintragsmodell kennt kein Off-Path (phase_sequence.py:52-62)."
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
```

### Re-run 2026-12-10, dritter Lauf

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag.

Auslöser: Betreiberantworten 9 bis 11, Änderung der Kriterien 1, 2, 5, 6, 7, 8 und neues Kriterium 10.

**Verdikt des Agenten: kein Gate-Blocker, aber F-35 noch nicht auf `ready` setzen.** Die einzige Überschneidung (F-19) trägt `proceed`, die Begründung trifft weiter zu (unten). Ein Punkt des Kriterien-Vertrags ist neu, entsteht durch acceptance-10 und braucht den Betreiber.

**Der offene Punkt (belegt, aus dem Code abgeleitet, nicht gegen eine Datenbank geprüft).** acceptance-10 („Phase bleibt auflösbar“) und acceptance-7 („die aktuelle Phase jeder anderen Pflanze bleibt, wie sie ist“) schreiben zusammen einen Zustand fest, den der Code als Defekt führt: Nach dem Umbinden steht jede vorhandene Pflanze der elf Arten auf einem Eintrag von `indoor_default`, während ihre Art an eine andere Sequenz gebunden ist. Das ist `KIND_FOREIGN_SEQUENCE` (`phase_reachability.py:174-178`), bei jedem Start auf Fehler-Niveau gemeldet (`seed_data.py:423-474`); die Pflanze läuft nicht mehr automatisch weiter (`phase_service.py:467-469`). Für diese Pflanzen sind acceptance-4 und -5 nicht eindeutig prüfbar. Der Code hat eine fertige Umsetz-Regel (v0040: gleicher Phasenname, sonst verstrichene Tage, rückdatiertes `entered_at`; `:21-24`, `:158-210`); sie widerspräche dem letzten Satz von acceptance-7.

**Die fünf Punkte des zweiten Laufs sind erledigt.** (1) acceptance-8 gegen acceptance-2 und REQ-003 D1/E2: acceptance-8 ist auf das vorzeitige Schossen eingeschränkt. (2) acceptance-7 erfüllbar: offenen Eintrag abschließen und neuen mit `is_premature: true` anlegen ist mit `_phase_position` verträglich (`phase_service.py:396`, `:426`). (3) acceptance-5: „angenommen wie heute“ entspricht `validate_transition` (`phase_transition_engine.py:125-169`). (4) Der Hook zu acceptance-2 nennt `PhaseSequenceEntry`. (5) Die Sequenz-Frage ist als Kriterium erledigt (acceptance-10 gilt für alle dreizehn); die Zahl elf bleibt abgeleitet.

**Kein Widerspruch mehr zwischen acceptance-2, -5 und -8 (belegt).** „Keine Erntephase“ und „beenden mit Grund geerntet“ sind getrennt; „Dialog bietet nichts an“ und „`force` über die API“ betreffen verschiedene Oberflächen. Der Dialog kennt heute die aktuelle Phase nicht, zeigt alle Einträge und trägt selbst den Korrektur-Schalter (`PhaseTransitionDialog.tsx:27-34`, `:66-72`, `:145-159`); acceptance-2 nimmt dem Nutzer damit die Korrektur eines Fehlklicks in der Oberfläche. Der Negativfall aus acceptance-6 kann rot werden (Bohnenkraut teilt `annual_harvest` mit dem Spinat und ist der natürliche Testfall).

**Nacharbeit ohne Betreiber (kein Blocker):**

1. **Bindung gegen den Resolver.** `report_binding_divergence` (`seed_data.py:313-420`, Ausnahme nur `bound_by: manual`) und v0040 (`:139-156`, `:214-230`) leiten das Ziel aus dem Resolver ab, der für ein- und zweijährige Arten `indoor_default` liefert (`phase_sequence_resolver.py:254-255`). Eine Bindung aus Steckbrief und Seed gilt dem Bericht als Abweichung. Abgeleitet: Auf einer Installation, auf der v0040 lief, können auch Spinat und Zwiebel auf `indoor_default` zeigen, mit zweiter Kante aus dem Seed (`seed_lifecycles_outdoor.py:49-63`); `get_sequence_by_species` nimmt die erste (`phase_sequence_repository.py:132-138`). acceptance-10 sollte sagen, dass Resolver oder Bericht nach der Migration dieselbe Sequenz nennen; der Migrationstest deckt „Spinat oder Zwiebel auf `indoor_default`“ und „zwei Kanten“ ab.
2. **Steckbrief-Format.** Die Zeile „Lebenszyklus“ ist der `cycle_type` (`spinacia_oleracea.md:22`); eine Phasensequenz steht nur als Prosa in zwei anderen Steckbriefen, einen Abschnitt „Vorzeitiges Schossen“ hat keiner. acceptance-10 sollte das neue Feld benennen.
3. **Arten ohne wissenschaftlichen Namen.** Drei Zuordnungen der Liste sind nicht eindeutig: Knollenfenchel (`Foeniculum vulgare`, `species.yaml:646`), Radieschen (`Raphanus sativus`, `:962`, auch „Rettich“), Sellerie (`:762`) gegen Knollensellerie (`plant_info.yaml:158`). Der Review nennt die Namen (`:82-95`).
4. **acceptance-7, „nur als Bezeichnung lesbar“** ist zu stark: Bleibt das alte Phasendokument bestehen, nimmt die API den alten Schlüssel weiter als Ziel an (`phase_key_resolver.py:88-97`). Das passt zu Antwort 9; ein Halbsatz genügt.
5. **Risks.** Ein Schoss-Eintrag in einer geteilten Vorlage trifft nicht aufgenommene Arten (Bohnenkraut auf `annual_harvest`, Pastinake auf `biennial_vernalization`); in diesem Change unter „Risks“ ergänzt.
6. **Vorhandene Sequenzen.** Den Tag `vegetable` tragen `annual_harvest` und `perennial_harvest_veg`; `biennial_vernalization` hat im ersten Jahr keine Erntephase. Für die zweijährigen Arten ist eine neue geteilte Vorlage wahrscheinlich.
7. **Atomarität.** Die Kriterien 2, 5, 7, 8 und 10 bündeln je drei bis fünf Prüfungen; nicht als Sperre gewertet.

**Überschneidung mit F-19 (overlap, proceed) — Begründung.** F-19 (`done`) hat die Ursache „Schossen“ und ihren Vorschlag geliefert (`failure-cause-class.md:57`). Der Vorschlag hängt an einem offenen Verlaufseintrag mit Phasenname `bolting` und `is_premature` (`failure_cause_engine.py:125-128`). Diese Voraussetzung ist im Produktionsweg nicht erreichbar: Die Engine liest die Markierung aus den Regeln der alten Wachstumsphasen (`phase_transition_engine.py:115-123`), die Pflanze steht aber auf einem Sequenz-Eintrag. F-35 baut genau diese Voraussetzung (Phase, Angabe je Art, Markierung beim Handwechsel) und lässt `failure_cause_engine.py` unberührt. acceptance-6 weist dasselbe Verhalten erstmals über die echte Kette nach und fügt zwei Negativfälle hinzu. Zusammenlegen geht nicht, weil F-19 abgeschlossen ist; Ersetzen wäre falsch, weil F-19s übrige Kriterien nicht berührt werden. Aus der Kopplung bleibt eine Pflicht: acceptance-1 ändert REQ-003 E5, und F-19s Guard `test_req003_e5_failure_cause_matches_spec.py` muss dabei grün bleiben (Guard vom Agenten nicht gelesen).

**F-36 (prior-art, proceed).** Keine Überschneidung im Sinn der Spec, weil kein Kriterium übereinstimmt. Kopplung: F-36 acceptance-4 verlangt für jeden Phasenschlüssel der Seed-Sequenzen genau eine Saisonstufe; wer später landet, zieht die Phase `bolting` und jede neue Vorlage nach (unter „Risks“ ergänzt).

**Vom Agenten nicht geprüft (nicht belegt).** Jede Datenbank; die Reihenfolge von Seed und Migrationen im Framework; ob `report_binding_divergence` die 53 Bindungen aus `lifecycles_outdoor.yaml` heute schon meldet; `check_auto_transitions` außerhalb von `:200-298`; der Lebenszyklus-Block für Knollensellerie; REQ-003 im Volltext; Steckbriefe im Volltext; der F-19-Guard; Issue #3152; das Frontend außer dem Dialog; 33 Feature-Dateien im Volltext.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: overlap
      target: F-19
      resolution: proceed
      evidence: "failure-cause-class.md:57 (done): 'vorbelegt, wenn die Pflanze vorzeitig in die Schoss-Phase ging'; failure_cause_engine.py:123-129 unverändert; F-35 acceptance-6 weist dieselbe Vorbelegung über den Produktionsweg nach. Begründung in den Consistency notes."
    - kind: drift
      target: spec/req/REQ-003_Phasensteuerung.md:1459
      resolution: revisit-after Edit acceptance-8 (Einschränkung auf das vorzeitige Schossen)
      evidence: "D1 plant bolting (Reihenfolge 5) nach bud_break (:1458-1460), E2 nennt den Vernalisations-Trigger als 'Gate für: Biennial-bolting' (:1841); acceptance-8 sagt unqualifiziert 'nie die nächste Phase des automatischen Weiterlaufs' und 'kein Auslöser dorthin'. Der Agent schlug proceed mit Textkorrektur vor; die Planung führt es als Nacharbeit."
    - kind: drift
      target: src/backend/app/domain/models/phase_sequence.py:58
      resolution: revisit-after Edit Hook acceptance-2 (Eintrag statt Phasendefinition)
      evidence: "is_terminal und allows_harvest stehen am PhaseSequenceEntry (:58-59), PhaseDefinition (:8-24) hat keines von beiden; der Hook zu acceptance-2 prüft 'phase definition (allows_harvest false, terminal)'."
    - kind: drift
      target: src/backend/app/domain/services/phase_service.py:396
      resolution: revisit-after Betreiberantwort "Pflanzen auf der alten Spinat-Phase"
      evidence: "_phase_position nimmt 'active.phase_key if active else plant.current_phase_key' (:396, ebenso :426); acceptance-7 lässt Verlaufseinträge unverändert, entfernt die alte Phase und setzt die Pflanze auf die neue - der offene Eintrag hielte den alten Schlüssel, der nicht mehr auflöst (phase_key_resolver.py:99)."
    - kind: drift
      target: src/backend/app/domain/engines/phase_transition_engine.py:132
      resolution: revisit-after Betreiberantwort "Ablehnen oder nur nicht markieren?"
      evidence: "Weg phases/router.py:65-74 -> phase_service.py:543-560 -> validate_transition :125-169 prüft nur Auflösbarkeit und Reihenfolge, keine Art, keine Sequenz; PHASE_NOT_IN_SEQUENCE gibt es nur beim Anlegen (plant_instance_service.py:588-601); force erlaubt rückwärts (:152-153)."
    - kind: drift
      target: src/backend/app/migrations/seed_data.py:239
      resolution: revisit-after Betreiberantwort "Sequenz für Kohlrabi, Kopfkohl und Rucola" (nach Prüfung der übrigen acht Arten gegen eine Datenbank)
      evidence: "'phase_sequence:' kommt nur in lifecycles_outdoor.yaml (53x) und als default in species.yaml:3100 vor; von den dreizehn stehen dort nur Spinat (:1683) und Zwiebel (:2524); alle anderen bindet seed_data.py:204-239 über phase_sequence_resolver.py:91,:254-255 an indoor_default. Abgeleitet, nicht gegen eine Datenbank geprüft."
    - kind: prior-art
      target: src/backend/app/domain/services/phase_service.py:483
      resolution: proceed
      evidence: "resolve_sequence_auto_target :483-486 nimmt den nächsten Eintrag nach sequence_order; _is_last_phase nutzt max(order) (plant_instance_service.py:934); indoor_default endet auf nicht-terminalem ripening (phase_sequences.yaml:786-790); phase_role_map.py:113 bildet bolting auf die Rolle flowering ab."
    - kind: prior-art
      target: src/backend/app/migrations/seed_data/species.yaml:2874
      resolution: proceed
      evidence: "lifecycle_overrides (:2874), gelesen in seed_data.py:768-771 in der Schleife über die Arten aus species.yaml; Rote Bete steht in adventskalender.yaml:152, Knollensellerie in plant_info.yaml:158 - ob der Mechanismus Arten aus anderen Seed-Dateien erreicht, ist nicht geprüft."
    - kind: prior-art
      target: project/requirements/req003-lifecycle-engine.md:75
      resolution: proceed
      evidence: "R6 (:75-77): 'WHEN a vegetative -> bolting transition occurs under stress conditions, the engine SHALL mark it is_premature=true (E6)'; :151 nennt die Spinat-Photoperioden-Regel. acceptance-1 ändert nur REQ-003, R6 bliebe danach veraltet."
```

### Re-run 2026-12-10, vierter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen, keine Datenbank. Auslöser: acceptance-3, -7 und -10 und ihre Hooks sind nach der vierten Betreiberrunde geändert (Bestandspflanzen werden umgesetzt). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`.

**Verdikt des Agenten: kein Gate-Blocker (die einzige Überschneidung, F-19, trägt `proceed` mit Begründung), aber nicht `ready`.** acceptance-7 und acceptance-10 sagen für den *offenen* Verlaufseintrag einer umgesetzten Pflanze Verschiedenes, und die Regel von v0040 überschreibt genau diesen Eintrag. Das ist eine Betreiberfrage. **F-35 bleibt deshalb `draft`, `sprint: null`.** Alles Übrige ist Textnacharbeit oder Entwurfsarbeit.

**Sperrende Betreiberfrage: Was geschieht mit dem offenen Verlaufseintrag einer umgesetzten Pflanze?**

- (A) Wie v0040: Der offene Eintrag wird überschrieben (Phase, Beginn rückdatiert; `v0040_…py:276-289`). Die Phase, in der die Pflanze stand (etwa „Blüte seit …“), steht danach nicht mehr im Verlauf. Dann ist acceptance-7 auf „abgeschlossene Verlaufseinträge“ einzuschränken und die Risk-Zeile „der Verlauf zeigt die alte weiter“ zu berichtigen.
- (B) Der offene Eintrag wird abgeschlossen und ein neuer angelegt, die alte Phase bleibt sichtbar. Dann ist „rückdatierter Beginn“ in acceptance-10 zu streichen oder zu begrenzen (der neue Eintrag könnte sonst vor dem alten beginnen), und es ist nicht mehr die Regel von v0040.

Die Entscheidung der vierten Runde („Regel von v0040, Verlauf bleibt erhalten“) lässt beides zu. Die Hooks zu acceptance-7 und -10 passen zu (A).

**Kriterien-Vertrag:**

1. **acceptance-7 gegen -10, offener Eintrag (belegt)** — siehe die Frage oben. acceptance-10 und beide Hooks schützen nur abgeschlossene Einträge; acceptance-7 schützt „bestehende“, also auch den offenen.
2. **`KIND_FOREIGN_SEQUENCE` — aufgelöst (belegt).** acceptance-4 und -5 sind für umgesetzte Pflanzen eindeutig. Abgelehnte Pflanzen stehen in einer Phase, deren Name in der neuen Sequenz fehlt.
3. **Schoss-Eintrag als Ziel der Umsetz-Regel (abgeleitet,** `phase_placement.py:99-127`**).** Ein Halbsatz in acceptance-10 genügt: Der Eintrag außerhalb des linearen Pfads ist kein Ziel.
4. **Bindungsbericht — erreichbar, Entwurfsarbeit (belegt,** `seed_data.py:384-400`**).** Resolver oder Bericht muss geändert werden; `bound_by: manual` als Ausweg wäre Zweckentfremdung.
5. **acceptance-3 ohne Regel für Radieschen und Knollenfenchel (belegt).** Beide fallen weder unter „Blatt- und Krautkulturen“ noch unter „zweijährige Arten“.
6. **Klauseln ohne bestimmtes Ergebnis (belegt am Kriterientext):** „passende Gemüse-Sequenz“, „das erste Jahr von Ruhe und Blüte getrennt“, „wird gemeldet“ (wo?), „sichtbar abgesetzt“ (acceptance-4), „solange keine Betreiberentscheidung etwas anderes sagt“ (acceptance-8, nicht prüfbar, unschädlich).
7. **Nicht belegt:** „nach dem Seed-Code alle außer Spinat und Zwiebel“ (keine Datenbank). Für die Zwiebel ist `growth_habit` nicht geprüft; bei `bulb_geophyte` zeigte v0040 sie auf `geophyte_fine`, ein dritter Ausgangszustand.
8. **Koriander „nur Blattnutzung“** steht in keinem Kriterium; durch die Betreiberentscheidung gedeckt.

**Open questions, je Frage (Einschätzung des Agenten).** Fehlklick, Steckbrief als Quelle, Umfang, Sequenz je Art, Lesart zu Antwort 9: blockieren nicht. Die Reihenfolge der Schritte 10 und 7 blockiert nicht, hängt aber an den Punkten 1 und 3. Die Aussage „keine offene Frage blockiert“ stimmte für die gelisteten Fragen; Punkt 1 fehlte in der Liste und ist dort in diesem Change nachgetragen.

**Überschneidung mit F-19 (overlap, proceed) — Begründung.** F-19 hat Ursache und Vorschlag geliefert und ist abgeschlossen. Der Vorschlag setzt einen als vorzeitig markierten Eintrag der Phase `bolting` voraus (REQ-003 `:1910-1911`), den der Produktionsweg nicht erzeugt. F-35 baut diese Voraussetzung und prüft die Kette mit zwei Negativfällen; den Vorschlag selbst fasst es nicht an. Zusammenlegen scheidet aus (F-19 ist `done`), Ersetzen auch.

**Vom Agenten nicht geprüft (nicht belegt).** Jede Datenbank; `failure_cause_engine.py`, `phase_transition_engine.py`, `PhaseTransitionDialog.tsx`, `phase_sequences.yaml`, `phase_role_map.py` (Fundstellen der Vorläufe übernommen); die Steckbriefe im Inhalt; `growth_habit` und Lebenszyklus von Zwiebel und Spinat; die Reihenfolge von Seed und Migrationen; REQ-003 außer `:1464-1467` und `:1918-1929`; 32 Feature-Dateien im Volltext; die Roadmap außer dem Treffer für R-28.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: overlap
      target: F-19
      resolution: proceed
      evidence: "failure-cause-class.md:57 (done) sagt die Vorbelegung zu; failure_cause_engine.py:123-129 bleibt unverändert. F-35 acceptance-6 weist sie über den Produktionsweg nach und ergänzt zwei Negativfälle."
      rationale: "F-35 baut die fehlende Voraussetzung (markierter Wechsel), nicht den Vorschlag ein zweites Mal; Absatz in den Consistency notes."
    - kind: drift
      target: src/backend/app/domain/engines/phase_reachability.py:174
      resolution: revisit-after Betreiberantwort "Bestandspflanzen der umgebundenen Arten umsetzen oder stehen lassen"
      evidence: "acceptance-10 ('bleibt auflösbar') und acceptance-7 ('jede andere aktuelle Phase bleibt') erzeugen KIND_FOREIGN_SEQUENCE (:174-178), bei jedem Start gemeldet (seed_data.py:423-474). Die Pflanze läuft nicht weiter (phase_service.py:467-469); die Umsetz-Regel steht in v0040 (:21-24, :158-210)."
      rationale: "Für Bestandspflanzen der elf Arten sind acceptance-4 und -5 nicht eindeutig prüfbar."
    - kind: drift
      target: src/backend/app/migrations/versions/v0040_repair_phase_bindings_and_placements.py:139
      resolution: revisit-after Prüfung der Kanten has_phase_sequence gegen eine Datenbank und Edit acceptance-10
      evidence: "v0040 (:139-156, :214-230) und report_binding_divergence (seed_data.py:313-420, Ausnahme nur manual :384) leiten das Ziel aus dem Resolver ab, der für einjährige und zweijährige Arten indoor_default liefert (phase_sequence_resolver.py:254-255). Abgeleitet: Spinat und Zwiebel können auf Bestandsinstallationen umgebunden sein, mit zweiter Kante aus seed_lifecycles_outdoor.py:49-63."
      rationale: "Eine Bindung aus Steckbrief und Seed gilt dem Bericht als Abweichung, solange der Resolver nicht dasselbe sagt."
    - kind: drift
      target: spec/knowledge/plants/spinacia_oleracea.md:22
      resolution: proceed
      evidence: "Die Zeile 'Lebenszyklus' ist lifecycle_configs.cycle_type (auch allium_cepa.md:22). Eine Phasensequenz steht nur als Prosa in helianthus_annuus.md:170 und viola_x_wittrockiana.md:176; einen Abschnitt 'Vorzeitiges Schossen' hat kein Steckbrief."
      rationale: "acceptance-10 und -3 verlangen neue Steckbrief-Angaben; das Feld ist im Kriterium zu benennen."
    - kind: drift
      target: src/backend/app/domain/engines/phase_key_resolver.py:88
      resolution: proceed
      evidence: "Bleibt die alte Wachstumsphase als Dokument, löst der Schlüssel auf (:88-97) und validate_transition nimmt ihn als Ziel an (phase_transition_engine.py:132-134). 'Nur als Bezeichnung lesbar' in acceptance-7 ist zu stark, passt aber zu Antwort 9."
      rationale: "Halbsatz ergänzen; kein Widerspruch."
    - kind: prior-art
      target: src/frontend/src/pages/pflanzen/PhaseTransitionDialog.tsx:145
      resolution: proceed
      evidence: "Der Dialog kennt die aktuelle Phase nicht (Props :27-34), zeigt alle Einträge der Sequenz (:66-72, :130-134) und trägt den Schalter für die erzwungene Korrektur (:145-159)."
      rationale: "acceptance-2 und -4 brauchen die aktuelle Phase als neue Eingabe; acceptance-2 nimmt die Korrektur aus 'Schossen' aus der Oberfläche."
    - kind: prior-art
      target: src/backend/app/domain/services/phase_service.py:483
      resolution: proceed
      evidence: "resolve_sequence_auto_target nimmt den nächsten Eintrag nach sequence_order (:483-486), _is_last_phase nutzt max(order) (plant_instance_service.py:934); PhaseSequenceEntry (phase_sequence.py:52-62) kennt kein 'außerhalb des Pfads'."
      rationale: "Unverändert aus dem zweiten Lauf; acceptance-8 macht das neue Konzept beobachtbar."
    - kind: prior-art
      target: src/backend/app/migrations/seed_data/phase_sequences.yaml:595
      resolution: proceed
      evidence: "Tag vegetable tragen annual_harvest (:595-627) und perennial_harvest_veg (:511-519). biennial_vernalization (:678-712) hat im ersten Jahr keine Erntephase und wird mit Pastinake geteilt (lifecycles_outdoor.yaml:1578), annual_harvest mit Bohnenkraut (:1528)."
      rationale: "Für die zweijährigen Arten ist eine neue geteilte Vorlage wahrscheinlich."
    - kind: prior-art
      target: F-36
      resolution: proceed
      evidence: "species-kc-plant-type-stage.md:47 und :57 (draft, R-27): die Tabelle Phase → Saisonstufe muss jeden Phasenschlüssel aus phase_sequences.yaml abdecken; :46 führt ebenfalls Steckbrief → Seed → Migration für jede Art."
      rationale: "Kopplung und gleiche Dateien, kein gemeinsames Kriterium; wer später landet, zieht die Phase bolting nach."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker, keine Betreiberfrage sperrt; die drei `revisit-after` des vierten Laufs erledigt; drei neue Punkte ohne bestimmtes Soll (A Abschlussangaben am offenen Eintrag, B Spinat-Pflanzen im alten Schlüsselraum, C Pflanze ohne offenen Eintrag), in `955e146e9` als Festlegungen (5) bis (7) eingearbeitet. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, `ready` haltbar; A, B und C sind widerspruchsfrei eingearbeitet.

Nach dem zweiten Lauf nachgetragen und nicht mehr geprüft: Festlegung (8) – beendete Pflanzen (`removed_on` gesetzt) bekommen keinen neuen Verlaufseintrag (acceptance-7, -10 und Hooks).

Nacharbeit beim Feature-Start: Festlegung (7) gegen eine Datenbank bestätigen oder widerrufen; Basis der Dauer, Zyklusnummer und Wert des Wechselgrundes; der Randfall einer Nicht-Spinat-Pflanze auf dem alten Spinat-Schlüssel. Offen und nicht blockierend (Betreiber): Fehlklick im Dialog.

Nicht geprüft: jede Datenbank, `phase_reachability.py`, ob der automatische Weiterlauf `entered_at` oder `current_phase_started_at` liest, acceptance-1, -2, -8, -9, REQ-003, Steckbriefe, Seed-YAML, Frontend.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-19
      resolution: proceed
      evidence: "failure-cause-class.md:57 (done) sagt die Vorbelegung zu, 'wenn die Pflanze vorzeitig in die Schoss-Phase ging'; F-35 acceptance-6 weist sie über den Produktionsweg nach."
      rationale: "F-35 baut die fehlende Voraussetzung (markierter Wechsel im Sequenz-Modell), nicht den Vorschlag ein zweites Mal. Absatz in den Consistency notes."
    - kind: drift
      target: src/backend/app/migrations/versions/v0040_repair_phase_bindings_and_placements.py:276
      resolution: revisit-after Betreiberantwort 'offener Verlaufseintrag beim Umsetzen überschreiben oder abschließen und neu anlegen'
      evidence: "v0040 überschreibt am offenen Eintrag phase_key, phase_name und entered_at (:276-289), legt keinen neuen an. acceptance-7: 'Bestehende Verlaufseinträge ... werden nicht umgeschrieben (Phase, Beginn und Markierung bleiben)'; acceptance-10: 'rückdatierter Beginn', nur 'abgeschlossene Einträge' geschützt; Risks: 'der Verlauf zeigt die alte weiter'. Nach der v0040-Mechanik verschwindet die Phase, in der die Pflanze stand, aus dem Verlauf."
    - kind: drift
      target: src/backend/app/domain/engines/phase_placement.py:118
      resolution: revisit-after Edit acceptance-10 (Eintrag außerhalb des linearen Pfads ist kein Ziel der Umsetz-Regel)
      evidence: "Abgeleitet: Der Lauf nach verstrichenen Tagen geht über alle Kandidaten der Zielsequenz (:118-127), v0040 übergibt alle Einträge (:179-189). Ein Schoss-Eintrag in der neuen Sequenz wäre Ziel; der Namensanker (:99-107) setzt eine Pflanze mit offener Phase 'bolting' dorthin, ohne Markierung. Kollidiert mit acceptance-8 (kein automatischer Lauf nach 'Schossen') und acceptance-7 (neuer Eintrag mit is_premature true)."
    - kind: drift
      target: src/backend/app/migrations/seed_data.py:399
      resolution: proceed
      evidence: "Bericht: expected = target or INDOOR_DEFAULT_SEQUENCE, Abweichung bei bound_to != expected (:399-400), Ausnahme nur manual (:384). Der Resolver liefert für annual/biennial None (phase_sequence_resolver.py:254-255). Vorbild für eine Kohorte nach Namen: _RUNNER_SPECIES (:67, :209-210). Kein Widerspruch im Kriterium, sondern Entwurfsarbeit: Resolver oder Bericht muss geändert werden."
    - kind: prior-art
      target: src/backend/app/domain/engines/phase_reachability.py:174
      resolution: proceed
      evidence: "KIND_FOREIGN_SEQUENCE (:174-178) entfällt für umgesetzte Pflanzen. Es bleibt für Pflanzen, die die Regel ablehnt: kein planted_on ohne Namenstreffer, älter als die ganze Sequenz, Pflanzdatum in der Zukunft (phase_placement.py:109-116, :129-132). Sie laufen nicht automatisch weiter (phase_service.py:467-469). Befund des dritten Laufs durch die Formulierung aufgelöst."
    - kind: drift
      target: spec/analysis/agrobiology-premature-bolting-review-3152.md:278
      resolution: revisit-after Edit acceptance-3 (Regel für Radieschen und Knollenfenchel)
      evidence: "acceptance-3 kennt zwei Regeln: 'Blatt- und Krautkulturen' und 'zweijährige Arten'. Radieschen (:278, einjährig, Erntegut Wurzel, species.yaml:962) und Knollenfenchel (:281, 'im Anbau einjährig', harvested_part bulb, species.yaml:656) fallen unter keine. 'Das Seed-Schema lehnt eine Angabe außerhalb dieser Regeln ab' hat für zwei der dreizehn Arten kein bestimmtes Ergebnis."
    - kind: prior-art
      target: spec/analysis/agrobiology-premature-bolting-review-3152.md:276
      resolution: proceed
      evidence: "Die dreizehn Namen in acceptance-3 entsprechen §2.2 :82-91, :93-95 und den dreizehn 'ja' in §4 :276-288 (:299). Lauch (:92, :290 'offen') fehlt zu Recht. Seed: species.yaml:607, :646, :724, :762, :924, :962, :1007, :1049, :1611; adventskalender.yaml:152; plant_info.yaml:158; lifecycles_outdoor.yaml:1676, :2516. Der Radieschen-Steckbrief heißt raphanus_sativus_var_sativus.md, die Seed-Art 'Raphanus sativus'."
    - kind: prior-art
      target: F-36
      resolution: proceed
      evidence: "species-kc-plant-type-stage.md:106 (acceptance-5): Tabelle nach Kernrolle, 'bolting' → mid; :102 führt bolting als Festlegung ohne Quelle. Kein gemeinsames Kriterium, gleiche Dateien (Steckbrief → Seed → Migration). F-36 führt F-35 als overlap/proceed, F-35 führt F-36 als prior-art: uneinheitlich, ohne Folge."
    - kind: drift
      target: spec/req/REQ-003_Phasensteuerung.md:1922
      resolution: proceed
      evidence: "E6 nennt vier Blattgemüse und eine 'conditional/photoperiod_based-Transition vegetative → bolting' (:1922-1925); E5 :1910-1911 passt zu acceptance-6; D1 plant bolting als Phase 5 (:1459), :1466 nennt sie 'optional'. Gewollte Abweichung; acceptance-1 zieht E6 vor dem Seed nach, D1 bleibt unberührt."
    - kind: prior-art
      target: src/backend/app/migrations/seed_lifecycles_outdoor.py:49
      resolution: proceed
      evidence: "_ensure_has_phase_sequence_edge prüft nur dieselbe Kante (:49-60) und legt sie ohne bound_by an (:62-63); v0040 behält je Art nur die letzte Kante (:130-133). Der Ausgangszustand 'zwei Bindungen' ist real; 'genau eine Bindung' hält nur, wenn Seed-Wert und Migrationsziel gleich sind."
```

### Re-run 2026-12-27

Lauf gegen `e72dff0e5` vor dem Start von Sprint 8. Auslöser: Festlegung (8) war nach dem letzten Lauf nachgetragen und ungeprüft, und `develop` hat sich seit dem 2026-12-10 bewegt (#3387, F-36, v0113 bis v0115). Ergebnis: F-35 bleibt `ready`; kein Kriterium ist im Kern falsch geworden. Der Befundblock steht im Frontmatter; der Block des Laufs gegen `955e146e9` steht unten.

**Überschneidung mit F-19 (proceed), unverändert.** `failure-cause-class.md:57`, `failure_cause_engine.py:123-129` und `phase_transition_engine.py:115-123` sind seit dem Vorlauf nicht geändert; der Absatz oben gilt weiter.

**Festlegung (8) und die Zielwahl für beendete Pflanzen.** Die Festlegung ist stimmig: `terminate()` schließt den offenen Eintrag, setzt `removed_on` und lässt `current_phase_key` stehen (`phase_transition_engine.py:276-303`); der Erreichbarkeitsbericht filtert nicht nach `removed_on` (`phase_reachability.py:109-137`), deshalb schreibt die Migration auch die aktuelle Phase beendeter Pflanzen um. Offen war, woher die Zielphase kommt: v0040 nimmt den Namen aus dem offenen Eintrag (`:190-192`), den eine beendete Pflanze nicht hat; nach verstrichenen Tagen landete ein früh eingegangener Salat in einer späten Phase oder bliebe als „älter als die Sequenz“ stehen. Aufgelöst durch Festlegung (9).

**Export seit #3387.** Jeder `phase_key` eines Verlaufseintrags und jedes `current_phase_key` muss als Dokument bestehen, sonst scheitert schon der Export des Mandanten am Rücklesen (`tenant_export_engine.py:546-550`, `:608`; `tenant_export_service.py:1371-1396`). Die alte Spinat-Wachstumsphase `bolting` bleibt deshalb als Dokument, und F-35 entfernt aus keiner bestehenden Sequenz einen Eintrag, auch nicht aus `indoor_default`: `seed_phase_sequences.py:147-150` löscht Einträge, die nicht mehr im YAML stehen, und geschlossene Verlaufseinträge umgesetzter Pflanzen zeigen weiter dorthin.

**Ort der Angabe je Art (acceptance-2) und der Export-Guard.** `test_tenant_export_covers_the_inventory` verlangt eine Deklaration für jedes Feld exportierter Modelle, dessen Name auf `_key`/`_keys` endet.

- Feld an `Species` mit Phasen**namen**: Guard grün, übertragbar; die Prüfung „Phase gehört zur Sequenz der Art“ läuft über den Namen. Das ist die Wahl.
- Feld an `Species` mit Eintragsschlüsseln (`…_keys`): Guard rot bis zur Deklaration; als globaler Verweis deklariert, macht es jede mandanteneigene Art auf einer anderen Installation unimportierbar.
- Schlüssel unter einem Namen ohne `_key`: Guard grün, die Schlüssel zeigen nach einem Import ins Leere. Schlechteste Variante.
- Feld an `LifecycleConfig`: globaler Katalog, wird nicht exportiert; eine mandanteneigene Art verliert die Angabe beim Import.
- Attribut an der Kante `has_phase_sequence`: `set_species_sequence` entfernt vor jedem Umbinden alle Kanten (`phase_sequence_repository.py:140-146`); die Angabe ginge bei acceptance-10 verloren.
- Kennzeichen „außerhalb des Pfads“ an `PhaseSequenceEntry`: trägt die Angabe je Art nicht (geteilte Vorlagen), wohl aber das Kennzeichen des Eintrags.

**Eintragsschlüssel je Installation.** Kein Seed-Pfad vergibt einen festen `_key` (`phase_sequence_repository.py:362-369`); der Kommentar in `seed_phase_sequences.py:105-111` sichert nur Re-Seeds derselben Datenbank. Ein Archiv mit einer Pflanze auf einem Sequenz-Eintrag wird auf einer anderen Installation voraussichtlich abgelehnt. Das betrifft heute jede Art mit Sequenz, nicht erst den Schoss-Eintrag, und ist Issue #3393. F-35 legt Phase und Einträge über das Repository an, ohne eigene feste Schlüssel.

**F-36 gelandet.** `bolting` ist Kernphase mit der Saisonstufe `mid` (`phase_role_map.py:169`); `test_kc_stage_table.py:22-24` hält `len(CORE_PHASES) == 17` fest. F-35 führt keine neue Kernphase ein. Kein Guard verlangt eine Kernrolle für jeden Phasennamen der Seed-Sequenzen; ein unbekannter Name fiele still auf eine Annahme (`:202-204`). Der Hook zu acceptance-10 trägt die Prüfung deshalb selbst.

**`photoperiod_type` neuer Sequenzen.** Der Default ist `UNSPECIFIED` (`phase_sequence.py:42`); die bestehenden Gemüse-Sequenzen nennen keinen Typ, und keine Regel liest das Feld der Sequenz (`v0113`, `:25-27`). Eine geteilte Vorlage für Langtag- und tagneutrale Arten bleibt ohne Angabe.

**F-25 bis F-27 (Sprint 10)** lesen die Verlaufseinträge, die diese Migration schließt und neu anlegt. Die Migration setzt einen festen, erkennbaren `transition_reason`.

**Kriterien.** acceptance-1 bis -6, -8 und -9 halten unverändert. acceptance-7 hält; die Pflicht „das Dokument der alten Phase bleibt“ steht jetzt im Hook. acceptance-10 hält im Kern; die Zielwahl regelt Festlegung (9), der Wortlaut ist nicht geändert. Nicht geprüft: Steckbriefe und Nutzerdoku (acceptance-3, -9), jede Datenbank.

**Berichtigte Fundstellen (Stand `e72dff0e5`).** `_is_last_phase`: `plant_instance_service.py:915-946`, `max(...)` `:934` (im Hook und unter „Risks“ berichtigt); `PHASE_NOT_IN_SEQUENCE` `:609`; `_resolve_initial_phase_key` ab `:1382`; `phase_role_map.py:71` (Kernphase), `:117` (EC-Rolle), `:169` (Kc-Stufe); `species.yaml` `:619` Möhre, `:659` Knollenfenchel, `:739` Koriander, `:778` Sellerie, `:944` Kohlrabi, `:983` Radieschen, `:1029` Rucola, `:1072` Kopfkohl, `:1647` Salat, `lifecycle_overrides` `:2916`, Default-Sequenz `:3142`; `adventskalender.yaml:154`; `seed_data.py:776` (Overrides), `:237` (Rückfall auf `indoor_default`); `phase_transition_engine.py:276-303`; `phase_sequences.yaml`: `phase_definitions` ab `:6`, `phase_sequences` ab `:343`. Die älteren Blöcke oben nennen die Fundstellen ihres Standes und sind nicht umgeschrieben. Höchste Migration: `v0115`.

Frontmatter-Block des Laufs gegen `955e146e9` (2026-12-10), unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-19
    resolution: proceed
    evidence: failure-cause-class.md:57 (done) sagt die Vorbelegung zu, 'wenn die Pflanze vorzeitig in die Schoss-Phase ging'; failure_cause_engine.py:123-129 verlangt einen offenen Eintrag mit is_premature. acceptance-6 weist das über den Produktionsweg nach.
    rationale: F-35 baut die fehlende Voraussetzung (markierter Wechsel im Sequenz-Modell) und fasst den Vorschlag nicht an. Zusammenlegen scheidet aus, weil F-19 done ist; Ersetzen auch, weil F-19s übrige Kriterien unberührt bleiben.
  - kind: drift
    target: src/backend/app/domain/engines/phase_transition_engine.py:277
    resolution: revisit-after Festlegung der Planung (8) 'beendete Pflanzen bekommen keinen neuen offenen Verlaufseintrag' und Edit acceptance-7/-10 samt Hooks
    evidence: terminate() schließt den offenen Eintrag und setzt removed_on, current_phase_key bleibt (:277-303). 'Hat die Pflanze keinen offenen Verlaufseintrag, entsteht der neue Eintrag trotzdem' öffnete einen Eintrag an einer beendeten Pflanze. Nach dem Lauf als Festlegung (8) nachgetragen (nicht geprüft).
  - kind: drift
    target: src/backend/app/migrations/versions/v0040_repair_phase_bindings_and_placements.py:40
    resolution: revisit-after Bestätigung oder Widerruf der Festlegung (7) beim Feature-Start (Datenbankprüfung, ob Pflanzen im alten Schlüsselraum existieren)
    evidence: v0040-Docstring :40-42 nennt das Umsetzen des alten Schlüsselraums 'a separate decision about a different model'; der Code setzt solche Schlüssel bereits um (:172-177).
  - kind: drift
    target: src/backend/app/domain/engines/phase_transition_engine.py:207
    resolution: proceed
    evidence: Die Engine rechnet die Dauer aus plant.current_phase_started_at (:207-210); PlantInstance hat kein Feld cycle_number (nur PhaseHistory, phase.py:155), transition_reason ist freier Text. Basis der Dauer, Zyklusnummer und Wert des Grundes sind Entwurfsarbeit.
  - kind: drift
    target: project/features/premature-bolting-phase-sequence.md (acceptance-7, -10)
    resolution: proceed
    evidence: Eine Pflanze einer anderen der dreizehn Arten auf dem alten Spinat-Schlüssel bolting fällt unter keine der beiden Regeln (Randfall, ein Halbsatz beim Feature-Start).
  - kind: prior-art
    target: F-36
    resolution: proceed
    evidence: species-kc-plant-type-stage.md führt F-35 als overlap/proceed; bolting hat dort den Eintrag mid. Kein gemeinsames Kriterium.
  - kind: prior-art
    target: src/backend/app/domain/engines/phase_placement.py:99
    resolution: proceed
    evidence: Namensanker (:99-107) und Lauf nach Tagen (:118-127) gehen über alle Kandidaten; acceptance-10 und der Hook schließen den Schoss-Eintrag als Ziel aus. Die Umsetzung muss ihn aus den Kandidaten filtern.
```

## Risks

- Der Ort der Angabe je Art (Feld an der Art, am Lebenszyklus oder an der Bindung Art ↔ Phasensequenz) ist nicht entschieden; die Kriterien beschreiben nur das Verhalten. Die Phasensequenzen sind geteilte Vorlagen: Eine Lösung, die je Art eine eigene Sequenz verlangt, wäre die abgelehnte Option C.
- Von den dreizehn Arten haben in `lifecycles_outdoor.yaml` nur Spinat (`:1676`) und Zwiebel (`:2516`) eine ausdrückliche Sequenz; die übrigen elf landen nach dem Seed-Code auf `indoor_default` (aus dem Code abgeleitet, nicht gegen eine Datenbank geprüft). acceptance-10 bindet sie zuerst um. Welche Sequenz zu welcher Art passt, legt der Steckbrief fest; reicht keine vorhandene Sequenz, entsteht eine neue geteilte Vorlage, keine Sequenz je Art (Option C bleibt abgelehnt).
- Das Umbinden trifft Pflanzen, die heute in einer Phase von `indoor_default` stehen (etwa Blüte oder Spülen), die es in der neuen Sequenz nicht gibt; acceptance-10 setzt sie nach der Regel von v0040 um (Betreiberentscheidung 2026-12-10, vierte Runde). Eine Pflanze in „Blüte“ landet dann nach verstrichenen Tagen in einer Phase der Gemüse-Sequenz; der Nutzer sieht eine andere Phase als zuvor. Der Verlauf zeigt die alte Phase weiter (Betreiberentscheidung 2026-12-10, fünfte Runde): Der offene Eintrag wird abgeschlossen und ein neuer angelegt; das weicht bewusst von v0040 ab, das den offenen Eintrag überschreibt (`v0040_repair_phase_bindings_and_placements.py:276-289`).
- Der neue Verlaufseintrag einer umgesetzten Pflanze beginnt zum Zeitpunkt der Migration (Festlegung der Planung, widerrufbar). Ein zeitgesteuerter Weiterlauf zählt für diese Pflanzen deshalb ab der Migration; v0040 datierte den Beginn zurück, damit die Pflanze eine Phase nicht neu beginnt. Die Abweichung ist die Folge davon, dass der alte Eintrag sichtbar bleibt und der neue nicht vor ihm beginnen darf.
- Bindungsbericht und v0040 leiten ihr Ziel aus dem Resolver ab, der für ein- und zweijährige Arten `indoor_default` liefert (`phase_sequence_resolver.py:254-255`). Damit die Bindung aus Steckbrief und Seed nicht als Abweichung gilt, muss der Resolver für die dreizehn Arten dieselbe Sequenz nennen oder die Bindung als gewollt gelten; das ist Entwurfsarbeit hinter acceptance-10.
- Die Kanten Art → Sequenz der dreizehn Arten sind nur aus dem Code abgeleitet, nicht gegen eine Datenbank geprüft; der Migrationstest deckt deshalb beide Ausgangslagen ab (elf und dreizehn Arten auf `indoor_default`).
- Das Modell der Sequenz-Einträge kennt kein „außerhalb des linearen Pfads“ (`phase_sequence.py:52-62`): Ein angehängter Eintrag „Schossen“ würde zur nächsten Phase des automatischen Weiterlaufs (`phase_service.py:483-486`) und zur letzten Phase (`plant_instance_service.py:934`). Der Entwurf muss das Konzept neu einführen (acceptance-8).
- Der Nachweis über den Weg der Produktion (acceptance-6) braucht die Integrationsstufe mit echter ArangoDB; lokal kann ein Unit-Test, der die Datenbank versehentlich erreicht, grün sein und in der CI rot.
- Ein Schoss-Eintrag in einer geteilten Vorlage trifft auch Arten, die nicht auf der Liste stehen (Bohnenkraut auf `annual_harvest`, Pastinake auf `biennial_vernalization`); der Negativfall aus acceptance-6 prüft genau das. Weitere Leser der Sequenz-Einträge (Kalender, Aktivitätsplan) sind vor der Umsetzung zu sichten.
- Kopplung an F-36 (Kc nach Pflanzentyp und Saisonstufe, R-27): Dessen Tabelle Phase → Saisonstufe muss jeden Phasenschlüssel der Seed-Sequenzen abdecken. Seit der vierten Runde ist sie nach der Kernrolle geschlüsselt, und `bolting` hat dort einen Eintrag (`mid`); F-35 muss nur dafür sorgen, dass jede Phase einer neuen Vorlage auf eine Kernrolle auflöst. Bis F-35 umgebunden hat, rechnet F-36 für die elf Arten mit den Phasen von `indoor_default`.
- Zehn Kriterien über Spec, Modell, Seed, Engine, Dialog und Migration: Das Feature ist groß. Eine Teilung in „Modell, Engine, Seed, Migration“ und „Dialog und Doku“ ist möglich, wenn der Betreiber es so will.
- Die Angabe je Art wird über Phasennamen geführt, nicht über Eintragsschlüssel (Re-run 2026-12-27): Schlüssel an der Art machten eine mandanteneigene Art auf einer anderen Installation unimportierbar oder zeigten nach einem Import ins Leere.
- Seit #3387 verlangt der Export, dass jedes Phasendokument besteht, auf das ein Verlaufseintrag oder eine Pflanze zeigt. F-35 löscht weder das Dokument der alten Spinat-Phase noch einen Eintrag einer bestehenden Sequenz; ein Eintrag, der aus `phase_sequences.yaml` verschwindet, wird vom Seed gelöscht (`seed_phase_sequences.py:147-150`).
- Eintragsschlüssel sind je Installation verschieden (Issue #3393); F-35 vergibt keine eigenen festen Schlüssel, damit sich bestehende und frische Installationen nicht unterscheiden.
- Die Migration schließt Verlaufseinträge und legt neue an, ohne Akteur; F-26 (Sprint 10) macht daraus später Ereignisse. Der `transition_reason` der Migration ist ein fester, erkennbarer Wert.
- Aus den Reviews der Umsetzung (2026-12-27), nicht Teil von F-35: Der Run-Membership-Guard aus REQ-003 (409 `phase.run_owned`) ist nicht verdrahtet; `assert_plant_not_run_owned` hat keinen Aufrufer. Das vorzeitige Schossen einer einzelnen Pflanze eines Durchlaufs braucht den Einzelwechsel; wer den Guard verdrahtet, muss diese Ausnahme festlegen. Ein Wechsel des Durchlaufs ändert außerdem die Phase seiner Pflanzen nicht, beide können auseinanderlaufen.
- Rollback: Ein älterer Build kennt den Eintrag „Schossen“ der Vorlagen nicht; sein Seed löscht Einträge, die in seiner `phase_sequences.yaml` fehlen (`seed_phase_sequences.py`). Nach v0116 ist ein Zurückrollen ohne Datenbank-Sicherung nicht vorgesehen.

## Open questions

_Stand 2026-12-10, nach der fünften Betreiberrunde: Die Frage zum offenen Verlaufseintrag ist entschieden (abschließen und neu anlegen, siehe „Betreiberentscheidungen“); die Nacharbeit der Planung aus dem vierten Konsistenzlauf ist in acceptance-3, -7 und -10 eingearbeitet. Keine offene Frage sperrt `ready`._

- **Fehlklick im Dialog (acceptance-2) — braucht den Betreiber, blockiert nichts.** Der Dialog trägt heute selbst den Schalter für die erzwungene Korrektur. Soll er aus „Schossen“ wirklich nichts anbieten, auch diese Korrektur nicht? Der Nutzer käme dann nur über die API zurück. Die Lesart der Planung ist prüfbar.
- **Steckbrief als Quelle.** acceptance-3 verlangt je Art einen Steckbrief-Abschnitt „Vorzeitiges Schossen“ (Folgeschritt 1 des Reviews). Die Antwort der dritten Runde nennt den Steckbrief als Weg für die Sequenz-Bindung (acceptance-10); für den Abschnitt zum Schossen liest die Planung dasselbe. Nicht ausdrücklich gesagt.
- **Umfang.** Zehn Kriterien über Spec, Modell, Seed, Engine, Dialog und Migration; ob das Feature geteilt wird, ist nicht entschieden (siehe „Risks“). Eine Teilung läge nahe zwischen „Sequenz-Bindung der elf Arten“ (acceptance-10) und dem Rest.
- **Welche Sequenz zu welcher Art passt (acceptance-10).** Fachfrage für den Steckbrief (`plant-lifecycle`, `growing-phase-auditor`), keine Betreiberfrage; die Zahl elf ist vor der Umsetzung gegen den Seed und eine Datenbank zu prüfen.
- **Reihenfolge in der Migration.** Erst die Sequenz-Bindung und das Umsetzen (acceptance-10), dann die Pflanzen auf der alten Spinat-Phase (acceptance-7); Entwurfsarbeit.
- **Lesart der Planung zu Antwort 9, vor dem Start von acceptance-5 widerrufbar:** „Keine Ablehnung“ gilt auch für den Weg aus „Schossen“ heraus: F-35 sperrt weder einen Wechsel dorthin noch die erzwungene Korrektur zurück; der Dialog bietet aus „Schossen“ nur keinen Wechsel an.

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
- **2026-12-10 (dritte Runde):**
  - **Nicht ablehnen, nur nicht markieren.** Ein Wechsel nach „Schossen“ für eine Art oder Phase, die nicht auf der Liste steht, bleibt erlaubt wie heute; er wird nicht als vorzeitig markiert und bekommt keinen Vorschlag. Keine Ablehnung, kein 422 (acceptance-5, acceptance-6).
  - **Sequenz-Bindung zuerst.** Die Arten, die an `indoor_default` hängen (Kohlrabi, Kopfkohl, Rucola und die übrigen, die der Konsistenzlauf abgeleitet hat), werden zuerst an passende Gemüse-Sequenzen gebunden, als Kriterium von F-35 über Steckbrief und Seed (acceptance-10).
  - **Alte Spinat-Phase.** Pflanzen auf der alten Spinat-Phase werden auf die neue Phase mit der Markierung umgestellt; bestehende Verlaufseinträge bleiben erhalten und werden nicht umgeschrieben (acceptance-7).
  - **F-35 geht auf `ready`, wenn ein neuer Konsistenzlauf keinen Blocker lässt.**
  - **Ergebnis des Laufs vom 2026-12-10 (dritter Lauf): F-35 bleibt `draft`.** Formal sperrt nichts das Gate, die fünf Widersprüche des zweiten Laufs sind aufgelöst. Der Lauf wirft aber eine neue Frage auf, die nur der Betreiber beantworten kann: was mit Bestandspflanzen der umgebundenen Arten geschieht (siehe „Open questions“). Sie entsteht aus der Antwort zur Sequenz-Bindung zusammen mit acceptance-7.
- **2026-12-10 (vierte Runde):**
  - **Bestandspflanzen werden umgesetzt.** Vorhandene Pflanzen der Arten, die von `indoor_default` umgebunden werden, wandern in die neue Sequenz, nach der Regel der Migration v0040 (gleicher Phasenname, sonst verstrichene Tage, rückdatierter Beginn); der Phasenverlauf bleibt erhalten (acceptance-10, letzter Satz von acceptance-7).

- **2026-12-10 (fünfte Runde):**
  - **Offener Verlaufseintrag beim Umsetzen: abschließen und neu anlegen.** Wird eine Bestandspflanze in die neue Sequenz umgesetzt, wird ihr offener Verlaufseintrag abgeschlossen und ein neuer angelegt; die alte Phase bleibt im Verlauf sichtbar. Das weicht bewusst von der Migration v0040 ab, die den offenen Eintrag überschreibt. Von v0040 bleibt nur die Wahl der Zielphase (acceptance-10, acceptance-7).
- **2026-12-27 (vor dem Start von Sprint 8):**
  - **Zielphase für beendete Pflanzen und Pflanzen ohne offenen Verlaufseintrag:** wie Festlegung (9) unten.
  - **Sprint 8 startet mit unverändertem Wertnachweis** (`acceptance-4`); die Teildeckung des Wertsatzes, am 2026-12-10 vermerkt, bleibt.
- **2026-12-27 (zweite Runde, nach den Reviews der Umsetzung):**
  - **Bindungen: umbinden und protokollieren.** v0116 bindet alle dreizehn Arten an ihre Gemüse-Sequenz, auch wenn eine Installation eine Art von Hand an eine andere Sequenz gebunden hat; der Bericht der Migration nennt je Art die bisherigen Sequenzen und die neue (`rebound`).
  - **Erntefenster und Dauern der Gemüse-Vorlagen: Folge-Issue #3402.** F-35 ändert keine Phasendauer und kein Erntefenster; die Befunde des agrarbiologischen Reviews stehen im Issue.
- **2026-12-28 (nach dem Abgleich der Kriterien gegen `develop`):**
  - **Durchlauf-Wechsel: Ablehnung bleibt.** Der Phasenwechsel eines Pflanzdurchlaufs lehnt mit 422 `PHASE_NOT_IN_SEQUENCE` ab, wenn die Zielphase unbekannt ist, zu keiner Art des Durchlaufs gehört oder der Schoss-Eintrag außerhalb des linearen Pfads ist; bei Arten mit Sequenz trifft das auch alte Wachstumsphasen-Schlüssel. Das ist eine Ausnahme zu acceptance-5 („F-35 führt keine neue Ablehnung eines Phasenwechsels ein“), die für den Einzelwechsel einer Pflanze unverändert gilt. Grund: Ein Durchlauf stünde sonst auf einer Phase, die keine seiner Pflanzen kennt.
  - **Hand-Bindungen:** Die mit #3405 gemergte v0116 ließ eine Bindung mit `bound_by: manual` stehen, entgegen der Entscheidung vom 2026-12-27; #3409 hat das korrigiert.

Festlegungen der Planung vom 2026-12-10 (fünfte Runde), vom Betreiber an die Planung übertragen und vor dem Start des jeweiligen Kriteriums widerrufbar: (1) Der neue Eintrag beginnt zum Zeitpunkt der Migration, nicht rückdatiert, damit er nicht vor dem abgeschlossenen beginnt (acceptance-10). (2) Der Schoss-Eintrag ist kein Ziel der Umsetz-Regel (acceptance-10). (3) Radieschen und Knollenfenchel folgen der Regel der einjährig angebauten Arten; acceptance-3 nennt die Zuordnung aller dreizehn Arten zu einer der beiden Regeln. (4) „Wird gemeldet“ heißt: Erreichbarkeitsbericht beim Start und Zählung im Protokoll der Migration (acceptance-10).

### Festlegungen der Planung nach dem fünften Prüflauf (2026-12-10, widerruflich)

(5) **Abschlussangaben am offenen Eintrag.** Die Migration setzt am offenen Verlaufseintrag dieselben Angaben wie jeder Phasenwechsel (Ende, daraus berechnete Dauer, Grund), nicht allein das Ende. Engere Lesart: kein abgeschlossener Eintrag ohne Dauer.

(6) **Pflanze ohne offenen Verlaufseintrag.** Der neue Eintrag entsteht immer; er führt die Zyklusnummer der Pflanze fort.

(7) **Pflanzen im alten Schlüsselraum.** Die Umsetz-Regel aus acceptance-10 gilt für jede Pflanze der dreizehn Arten, deren aktuelle Phase kein Eintrag der gebundenen Sequenz ist, auch für Spinat-Pflanzen auf einer alten Wachstumsphase außer `bolting` und auch, wenn die Bindung der Art sich auf der Installation nicht ändert. „Genannte Phase“ in acceptance-4/-5 gilt nach Sequenz-Eintrag, nicht nach Namen. Die dritte Betreiberrunde deckt nur `bolting`; diese Festlegung ist widerruflich und beim Feature-Start gegen eine Datenbank zu prüfen (ob solche Pflanzen real existieren).

(8) **Beendete Pflanzen.** Eine Pflanze mit gesetztem `removed_on` bekommt keinen neuen Verlaufseintrag; die Phase beim Ausfall bleibt eingefroren (REQ-003 E5), und der Vorschlag aus F-19 hängt am offenen Eintrag. Nach dem zweiten Prüflauf nachgetragen, nicht geprüft.

(9) **Zielphase ohne offenen Verlaufseintrag (Betreiberentscheidung 2026-12-27, Issue #3152).** Hat eine Pflanze keinen offenen Verlaufseintrag, kommt der Namensanker der Umsetz-Regel aus der Phase, auf der sie steht (aufgelöster `current_phase_key`). Für eine beendete Pflanze (`removed_on` gesetzt) gilt nur dieser Namensanker, kein Lauf nach verstrichenen Tagen; ohne Namenstreffer bleibt sie stehen und wird im Bericht der Migration gezählt. Der Wortlaut von acceptance-10 ist nicht geändert; die Festlegung ergänzt (6) und (8).
