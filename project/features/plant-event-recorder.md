---
id: F-25
title: Ereignis-Recorder und Anbindungs-Inventar
status: in_progress
roadmap_item: R-23
sprint: 10
created: 2026-11-17
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: overlap
      target: F-9
      resolution: proceed
      evidence: "F-9 (draft, rescoped 2026-12-25 to extend the existing completion transition) moves care confirm/complete into one transaction; the care_done source (REQ-055 §11.2:443) is written there, and PS-EVT-015 (:492) forbids the recorder from blocking the business write."
      rationale: "The paragraph of 2026-11-17 still carries: the recorder runs after the commit, best-effort; the order of F-9 and F-25 does not matter."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:437
      resolution: proceed
      evidence: "§11.2 lists planted (:437) and removed (:463) as MVP = yes; acceptance-1 did not name them, and the note 'Wave-1 sources' excluded only identity_created, digest and the two aliases."
      rationale: "Resolved by operator decision 2026-12-25: planted and removed are wave-1 sources; acceptance-1 amended."
    - kind: prior-art
      target: src/backend/app/data_access/arango/care_event_repository.py:887
      resolution: proceed
      evidence: "care_events (REQ-053) itself carries source_ref to watering_events/feeding_events/treatment_applications/harvest_batches (v0104_care_events_backfill.py:3-6, :23-25); insert_with_feeding_event writes care row and feeding event in one transaction (:887-909); a correction is a new document (supersede, :995-1037), a cancellation is void (:1039), not a delete."
    - kind: drift
      target: src/backend/app/domain/engines/phase_role_map.py:117
      resolution: proceed
      evidence: "F-35 (ready) adds the phase bolting to the sequence model; phase_role_map maps bolting to the core role flowering (:117) and rooting/hardening_off/repotting_recovery to seedling (:106-110). REQ-055 defines the aliases as 'to = flowering' / 'to = seedling' (:439-440)."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:492
      resolution: proceed
      evidence: "PS-EVT-015: where the business service already uses an ArangoDB transaction, the recorder runs inside it. Such transactions exist today independent of F-9: transactions.py:1-13, care_event_repository.py:879/:896/:919, task_completion_repository.py:171."
    - kind: prior-art
      target: src/backend/app/domain/models/phase.py:147
      resolution: proceed
      evidence: "PhaseHistory (:147-165) has no actor or trigger field, only transition_reason as free text and is_premature (:157). F-35 acceptance-7/-10 lets a migration close and re-create history entries."
    - kind: prior-art
      target: F-26
      resolution: proceed
      evidence: "acceptance-2 ('der Abgleich (F-26) holt das Ereignis nach') and acceptance-6 ('Neuaufbau nach Import über F-26') name a result that F-26 acceptance-3/-4 delivers; the hooks of F-25 check only its own half."
---

## Description

Was mit einer Pflanze passiert, steht heute verstreut: im Tagebuch, in
Gieß- und Düngeprotokollen, in der Phasenhistorie, bei den Fotos und der
Ernte. Eine gemeinsame, chronologische Spur gibt es nicht.

Dieses Feature legt einen Ereignisindex an. Jede Quelle meldet nach ihrem
eigenen Speichern ein Ereignis je betroffener Pflanze — mit dem fachlichen
Zeitpunkt, wer oder was es ausgelöst hat (Mensch, Kamerplanter, Sensor,
Automation …) und einer Einstufung jedes Feldes danach, ob es je öffentlich
werden darf. Ein Ereignis entsteht nie auf einem zweiten Weg; bearbeitete
Quellen erhöhen eine Version, gelöschte Quellen verschwinden aus der Spur. Ein
Prüftest stellt sicher, dass keine Quelle vergessen wird. Die Ereignisse sind
von Anfang an in Löschung und Datenauskunft eingebunden. Das Tagebuch erhält
die Art des Meilensteins (neues Blatt, Blüte, Frucht …).

## Acceptance criteria

- [x] **acceptance-1** Jede bestehende Quelle (Anlegen der Pflanze, Tagebuch inkl. Meilensteine, Gießen, Düngen, Phasenwechsel, Foto, Ernte, Pflege-Bestätigung, Behandlung, Diagnose, Vermehrung, Umsetzen zwischen Slots, Entfernen der Pflanze) erzeugt nach ihrem eigenen erfolgreichen Speichern genau ein Ereignis je betroffener Pflanze, mit Herkunft und Akteur; Keimung und Blühbeginn sind Bezeichnungen des Phasenwechsels, keine eigenen Ereignisse.
- [x] **acceptance-2** Schlägt das Schreiben eines Ereignisses fehl, bleibt die fachliche Aktion gespeichert; der Abgleich (F-26) holt das Ereignis nach.
- [x] **acceptance-3** Wird eine Quelle bearbeitet, steigt die Version ihres Ereignisses; wird sie gelöscht, verschwindet das Ereignis aus dem Verlauf; wird die Pflanze gelöscht, werden ihre Ereignisse mitgelöscht.
- [x] **acceptance-4** Ein Prüftest schlägt fehl, sobald eine Quellcollection ohne Ereignis-Aufruf bleibt; der Recorder ist der einzige Schreiber, unbekannte Ereignistypen werden abgewiesen, und jedes Feld jedes Ereignistyps ist als öffentlich zulässig, optional oder nie öffentlich eingestuft.
- [x] **acceptance-5** Ein Tagebucheintrag vom Typ Meilenstein kann die Art des Meilensteins tragen (REQ-051 v1.3).
- [x] **acceptance-6** Ereignisse werden mit dem Mandanten gelöscht, der Akteur (Nutzerbezug und Namensangabe) wird bei Kontolöschung feldgenau entfernt, sie erscheinen in der Datenauskunft des Nutzers und sind vom Mandanten-Archiv ausgeschlossen (Neuaufbau nach Import über F-26); REQ-055 §37 ist entsprechend angepasst.

## Test hooks

- **acceptance-1** — `tests/integration/test_plant_event_sources.py` (`test_created_edited_deleted`: every source written by its own repository, `TestPlants`, `TestCareLog`, `TestOtherSources`, `TestUnresolvedPlants`), `tests/unit/domain/engines/test_plant_event_engine.py`
- **acceptance-2** — `tests/integration/test_plant_event_recording.py` (`TestAFailingRecorder`, `TestRolledBack`), `tests/unit/common/test_source_changes.py`; the catching up: `tests/integration/test_plant_event_backfill.py::TestReconciliation::test_what_the_recorder_missed_is_there_after_the_night_once` (F-26)
- **acceptance-3** — `tests/integration/test_plant_event_sources.py` (`test_created_edited_deleted`, `TestCareLog` for correction and cancellation, `test_deleting_the_plant_deletes_its_events_only`), `tests/unit/data_access/arango/test_plant_instance_delete_edges_repo.py`
- **acceptance-4** — `tests/unit/guards/test_plant_event_sources_are_recorded.py`, `tests/unit/domain/models/test_plant_event_model.py`
- **acceptance-5** — `tests/api/test_plant_diary_router.py` (`TestMilestoneKind`), `src/frontend/src/test/pages/DiaryEntryDialogMilestone.test.tsx`
- **acceptance-6** — `tests/integration/test_plant_event_sources.py` (`TestPersonalData`), `tests/integration/test_account_erasure_reach.py`, `tests/unit/domain/engines/test_privacy_engines.py`, `tests/unit/guards/test_tenant_export_covers_the_inventory.py`

## Consistency notes

**Overlap with F-9 (proceed).** Established: F-9 moves care confirmation and
task completion into one stream transaction
(`atomic-completion-transition.md:55-59`), which writes the `care_done`
source (REQ-055 §11.2 `:443`); PS-EVT-015 (`:492`) forbids the recorder from
blocking the business write. Rationale for `proceed`: operator decision
2026-11-17 — the recorder runs after the commit, best-effort, and the F-26
reconciliation catches misses. F-25 therefore does not depend on F-9's
transaction and the order of F-9 and F-25 does not matter; the guard
(acceptance-4) anchors on the source collection, not on a service file, so it
survives F-9 moving the write. Unestablished: whether a failed insert inside
an ArangoDB stream transaction would abort F-9's transition — moot with the
after-commit call.

**Fan-out (drift, proceed).** Established: watering and feeding documents
cover several plants (`watering_event.py:33-37`, `feeding_event.py:39`) while
REQ-055's unique index (`:418`) assumes one event per source. Operator decision
2026-11-17: one event per plant, `plant_instance_key` joins the unique index,
slots are resolved to plants on write.

**Wave-1 sources (drift, proceed).** Established: §11.2 (`:436-464`) also
lists `identity_created` (wave 2), `digest` (wave 3) and the aliases
`germinated`/`flowering_started` of one phase document. Operator decision
2026-11-17: only existing sources; the aliases are labels of the phase change
(acceptance-1).

**moved (prior-art, proceed).** Established: there is no location history or
move time (`plant_instance_service.py:411` `_resolve_placement`, edge written at `plant_instance_repository.py:128-137`; anchors corrected 2026-12-25,
`v0112_placed_in_backfill.py:14`); since #2948 only slot moves write a
`placed_in` edge. Operator decision 2026-11-17: wave 1 records slot moves via
`placed_in` from introduction on (O-19, no backfill); location-only moves
follow with a location history.

**Inventory guards (prior-art, proceed).** Established: the erasure inventory
guard (`test_tenant_erasure_inventory_is_complete.py:68-69`) and the export
guard (`test_tenant_export_covers_the_inventory.py:6-25`) fail on any new
collection until classified. (Corrected 2026-12-25: the former half sentence on
manual `references_of` entries was wrong for an excluded collection and is removed; see the re-run below.)

**GDPR pulled into wave 1 (drift, proceed).** Established: §37 (`:2001`) puts
the field-level GDPR integration in wave 2, but the guards force it now;
PS-PRI-051 (`:963`) needs the Art. 15 manifest
(`data_export_engine.py:113`), and `performed_by_label` carries person names
(`watering_event.py:58-60`). Operator decision 2026-11-17: pulled forward,
excluded from the tenant archive and rebuilt after import, §37 amended
(acceptance-6).

**Plant delete cascade (prior-art, proceed).** Established: F-1
acceptance-6 hard-deletes a plant with its photos
(`plant-photo-upload.md:73`) and REQ-055 (`:982`) lets events follow the
plant; a cascade test is added (acceptance-3; the test file named in 2026-11 no longer exists, see the re-run below).

**milestone_kind (prior-art, proceed).** Established: specified in REQ-051
v1.3 (`:876`), not implemented; `DiaryEntryType.MILESTONE` exists
(`enums.py:763`); the feature takes the next free migration number at implementation time (corrected 2026-12-25).

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Agent verdict: ready-able; the only overlap (F-9) carries `proceed` with a paragraph.

**Fate of the findings of 2026-11-17.** (1) overlap F-9: still holds (see below). (2) REQ-055 `:418`: still holds. (3) REQ-055 `:436`: still holds but was incomplete (`planted`/`removed`, see below). (4) `plant_instance_service.py:374`: moved — `:374` is now a docstring; the anchor is `_resolve_placement` from `plant_instance_service.py:411`, the edge is written at `plant_instance_repository.py:128-137`; `v0112_placed_in_backfill.py:14` still holds. (5) erasure guard `:68`: still holds, but the half sentence on manual `references_of` entries is obsolete — the reference check runs over exported collections only (`test_tenant_export_covers_the_inventory.py:105`, `:150-155`), and an excluded collection needs the inventory entry plus an `EXCLUDED` entry with a reason (`tenant_export_engine.py:198`); the half sentence contradicted acceptance-6. (6) REQ-055 `:2001`: still holds. (7) `plant-photo-upload.md:73`: still holds, but the test anchor is obsolete — `test_plant_instance_delete_cascade.py` no longer exists as a source file; candidates are `tests/unit/data_access/arango/test_plant_instance_delete_edges_repo.py` and `tests/unit/domain/services/test_plant_instance_photo_cascade.py` (neither read by the agent). The delete is `plant_instance_repository.py:152-171`, a stream transaction over a derived edge set; `plant_events` hangs on a foreign key and is not covered by it. (8) REQ-051 `:876`: spec still holds; `DiaryEntryType.MILESTONE` is at `enums.py:763` (class `:760`), not `:619`; "next free migration v0115" is wrong (`v0115_species_kc_plant_type.py` exists) — the feature takes the next free number at implementation time, F-35 will take further numbers before.

**Overlap with F-9 (proceed).** Established: F-9 puts care confirmation and task completion into one transaction that writes the `care_done` source; PS-EVT-015 forbids the recorder from blocking the business write. The operator decision of 2026-11-17 (after-commit, best-effort, F-26 reconciles) still carries, so F-25 does not depend on F-9's transaction and the order is free. F-9 was rescoped on 2026-12-25 (extend the existing transition, no new service); that changes nothing here because the guard (acceptance-4) anchors on the source collection. Merging is wrong: different roadmap items, and PS-EVT-015 keeps the recorder out of the business write.

**`planted` / `removed` (drift, resolved).** REQ-055 §11.2 lists both as MVP sources. Operator decision 2026-12-25: both are wave-1 sources; acceptance-1 names them. A loss with a cause (F-19, `done`) is a `removed` source. `repotted`/`pruned` (`:444-445`) remain covered by "Pflege-Bestätigung".

**`care_events` rule (prior-art, proceed).** One action can sit in two source collections of §11.2 (a `care_events` row with `source_ref` to a `watering_events`/`feeding_events` document, written in one transaction). Rule for the implementation: a `care_events` row that carries a `source_ref` to another §11.2 source does not produce a second event — the referenced source document is the event source; "exactly one event per affected plant" is checked on that case. A `supersede` raises the version of the existing event (it is the edit of acceptance-3), a `void` counts as the deletion of the source. Unestablished: whether every wave-1 care action has such a `source_ref`; the service tests of acceptance-1 settle it.

**Alias resolution (drift, proceed).** The labels „Keimung“ and „Blühbeginn“ are resolved on the phase name of the target phase, not on its core role; otherwise a change into F-35's bolting phase (core role `flowering`, `phase_role_map.py:117`) would read „Blühbeginn“. No new event type is needed: `phase_changed` with `to_phase_label` covers bolting.

**Transaction clause (drift, proceed).** PS-EVT-015 says the recorder runs inside an existing business transaction; such transactions exist today (REQ-053). The decision "after commit" therefore deviates from the spec at real code; acceptance-6 amends §37, and the same spec edit should name PS-EVT-015. Unestablished whether the operator wants PS-EVT-015 reworded or the deviation recorded only.

**Actor of phase changes (prior-art, proceed).** `PhaseHistory` has no actor field; origin "system/user" cannot be derived from the document. Entries created by F-35's migration reach the index only through backfill/reconcile and carry the migration time.

**Tenant import.** No contradiction with "excluded from the archive, rebuilt after import": every imported document gets a new key (`tenant_import_engine.py:3-9`, `:81-83`), so a travelling `source_ref.key` would have to be rewritten; `EXCLUDED` already has a derived-data precedent (`ai_tip_cache`, `tenant_export_engine.py:218`).

**Not checked by the agent.** Git history; `TenantErasureEngine`, `ErasureEngine`, the two candidate cascade tests; the REQ-018 path for origin `automation`; F-28..F-31/F-36 beyond frontmatter and keyword search.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@4a3321288
  findings:
    - kind: overlap
      target: F-9
      resolution: proceed
      evidence: "F-9 moves care confirm/complete into one stream transaction (atomic-completion-transition.md:55-59); the care_done source (REQ-055 §11.2:443) is written there, and PS-EVT-015 (REQ-055:492) forbids the recorder from blocking the business write; operator decision: recorder after commit, best-effort, reconciliation catches misses."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:418
      resolution: proceed
      evidence: "Unique index (source_collection, source_key, event_type) vs. WateringEvent.slot_keys/plant_keys lists (watering_event.py:33-37) and FeedingEvent.plant_keys (feeding_event.py:39); operator decision: one event per plant, plant_instance_key in the index, slots resolved to plants on write."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:436
      resolution: proceed
      evidence: "'every MVP source' includes identity_created (wave 2), digest (wave 3) and aliases germinated/flowering_started of one phase_histories document (§11.2:436-464); operator decision: wave-1 sources only, aliases are labels of the phase change."
    - kind: prior-art
      target: src/backend/app/domain/services/plant_instance_service.py:374
      resolution: proceed
      evidence: "No location history or move time (v0112_placed_in_backfill.py:14); only slot moves write a placed_in edge since #2948; operator decision: wave 1 records slot moves via placed_in from introduction on (O-19), location-only moves later."
    - kind: prior-art
      target: src/backend/tests/unit/guards/test_tenant_erasure_inventory_is_complete.py:68
      resolution: proceed
      evidence: "Every new collection fails until classified; test_tenant_export_covers_the_inventory.py:6-25 adds AK-29/AK-31; source_ref.key, attachment_ids, aggregated_into need manual references_of entries."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:2001
      resolution: proceed
      evidence: "§37 puts field-level GDPR integration in wave 2; the inventory guard forces it into wave 1; PS-PRI-051 (:963) needs USER_DATA_MANIFEST (data_export_engine.py:113) for actor.user_key; performed_by_label carries names (watering_event.py:58-60); operator decision: pull forward, amend §37."
    - kind: prior-art
      target: project/features/plant-photo-upload.md:73
      resolution: proceed
      evidence: "F-1 acceptance-6 hard-deletes a plant incl. photos; REQ-055:982 says plant_events follow the plant — extend test_plant_instance_delete_cascade.py; tombstones only for deleted sources."
    - kind: prior-art
      target: spec/req/REQ-051_Pflanzen-Tagebuch.md:876
      resolution: proceed
      evidence: "milestone_kind is specified in REQ-051 v1.3 (422 diary.milestone_kind_requires_milestone), no code yet; DiaryEntryType.MILESTONE exists (enums.py:619); next free migration v0115."
```

**Follow-up check 2026-12-25 (after the criteria edits).** Clean: acceptance-1 covers REQ-055 §11.2 `planted` and `removed`. "Entfernen der Pflanze" in acceptance-1 is the plant leaving the stock (soft remove, `plant_instance_service.py:1099-1138`) and produces an event; "gelöscht" in acceptance-3 is the deletion that removes all its events.

## Risks

- After-commit recording can miss events on a crash; the reconciliation interval bounds the gap.
- Origin `automation` for HA/actuator-triggered watering needs a source field that `watering_event.py` does not carry yet (unestablished, REQ-018 path not traced).

## References

- REQ-055 v1.5 §10, §11, §22, §24, §37; #2140/#2141 (later waves)
- Roadmap item R-23; requirement gate: operator override 2026-11-17 (REQ-055 v1.5 as basis)

## Betreiberentscheidungen 2026-11-27

- Wer ein Ereignis ausgeführt hat, wird nur nach der bestehenden Sichtbarkeitsmatrix gezeigt (`spec/privacy/05-access-and-visibility.md`), nicht jedem Mitglied. Das Ereignis speichert die ausführende Person weiterhin; die Projektion für den Verlauf (F-27) entscheidet über die Anzeige.
