---
id: F-26
title: Nachtragen und Abgleich des Ereignisindex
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
      target: F-27
      resolution: proceed
      evidence: "F-26 acceptance-2 (backfill route, gardener-only) and F-27 acceptance-4 named the same role boundary, and F-26's hook for acceptance-1 needs GET …/timeline, which no criterion assigned to either feature."
      rationale: "Operator decision 2026-12-25: F-26 owns the backfill route and its role boundary (incl. the test 'viewer backfill 403'); F-27 owns GET …/timeline and only shows the button; order F-25 → F-27 → F-26. Paragraph in '## Consistency notes'."
    - kind: prior-art
      target: src/backend/app/migrations/versions/v0104_care_events_backfill.py:23
      resolution: proceed
      evidence: "v0104 backfills from four source collections: idempotent via a unique index on source_ref (:23-25), dry run with a count report (:27-30), writes in batches (:37-38); care_events.consistency closes gaps daily (tasks/__init__.py:694, care_events_consistency.py:22-55). Ready pattern for acceptance-1 and -3."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:1990
      resolution: proceed
      evidence: "O-19 (:1990) and the F-25 note fix 'no backfill' for moved; acceptance-4 promised the history of every plant rebuilt from its sources. placed_in is importable (tenant_export_engine.py:393) and carries created_at (v0112_placed_in_backfill.py:11)."
      rationale: "Resolved 2026-12-25: acceptance-4 states that move events are not rebuilt and that rebuilt events carry the origin 'nachgetragen'."
    - kind: prior-art
      target: src/backend/app/domain/services/tenant_export_service.py:1900
      resolution: proceed
      evidence: "import_archive (:1900) and run_tenant_import (tenant_export_tasks.py:44) trigger no follow-up job (no .delay/apply_async in either file). F-33 acceptance-3 (done) shows the phases; F-15 acceptance-1 (open) works on the same path with up to 1,000,000 rows."
    - kind: prior-art
      target: F-35
      resolution: proceed
      evidence: "F-35 acceptance-7/-10: the migration closes open history entries and creates new ones that begin at migration time; backfill and reconcile turn them into phase-change events at migration time that nobody triggered."
---

**Follow-up check 2026-12-25 (after the criteria edits).** No gate blocker; both routes have an owner and the 403 is tested once. The button, the count preview and "no button for a viewer" had no hook on either side after the split; they are now in the hook of acceptance-2, because F-26 lands last. "Anstoßen" in acceptance-2 means starting by hand: the automatic run that the first opening of the history enqueues (acceptance-1) is not a viewer action in that sense.

## Description

Ein Ereignisindex, der erst ab heute zählt, zeigt bei bestehenden Pflanzen
einen leeren Verlauf, obwohl Tagebuch, Gießprotokolle und Phasenhistorie
längst Daten enthalten. Zudem kann ein Ereignis verloren gehen, wenn das
Schreiben nach dem fachlichen Speichern scheitert.

Nach dieser Änderung wird der Bestand nachgetragen: für alle Pflanzen per
Migration und für eine einzelne Pflanze beim ersten Öffnen ihres Verlaufs.
Nachgetragene Ereignisse tragen ihren fachlichen Zeitpunkt, sind als
„nachgetragen“ gekennzeichnet und bleiben intern. Ein Gärtner kann das
Nachtragen für eine Pflanze auch selbst anstoßen und vorher sehen, wie viele
Ereignisse entstehen würden. Ein regelmäßiger Abgleich holt verpasste
Ereignisse nach, ohne Doppelte zu erzeugen. Nach einem Mandanten-Import baut
das Nachtragen den Verlauf neu auf. Nachgetragene, abgeglichene und
importierte Ereignisse führen nie zu einem Post.

## Acceptance criteria

- [x] **acceptance-1** Der Bestand wird idempotent nachgetragen — per Migration für alle Pflanzen und beim ersten Öffnen des Verlaufs einer Pflanze über einen eingestellten Hintergrundauftrag —, mit fachlichem Zeitpunkt, Herkunft „nachgetragen“ und Sichtbarkeit „intern“.
- [x] **acceptance-2** Ein Gärtner stößt das Nachtragen für eine Pflanze an und kann vorher die Anzahl sehen; wer nur Leserechte hat, kann es nicht anstoßen; je Pflanze läuft höchstens ein Lauf, je Mandant höchstens 20 pro Stunde.
- [x] **acceptance-3** Ein regelmäßiger Abgleich erzeugt verpasste Ereignisse nach, ohne Doppelte.
- [x] **acceptance-4** Nach einem Mandanten-Import ist der Verlauf jeder Pflanze aus ihren Quellen wieder aufgebaut; die Ereignisse tragen die Herkunft „nachgetragen“, und Umsetz-Ereignisse zwischen Slots werden nicht wieder aufgebaut.
- [x] **acceptance-5** Nachgetragene, abgeglichene und importierte Ereignisse sind dauerhaft so gekennzeichnet, dass sie nie einen Post auslösen; REQ-055 (PS-EVT-015, AB-26, Anhang F) stimmt mit PS-SOC-023 überein.

## Test hooks

- **acceptance-1** — `src/backend/tests/integration/test_v0122_plant_event_backfill.py` (dry run, apply, broker down, way back), `src/backend/tests/integration/test_plant_event_backfill.py` (`test_a_backfilled_event_is_the_recorded_one_but_for_origin_and_recording_time` over every source collection, `test_what_was_recorded_live_is_left_as_it_is`, `test_the_recorder_arriving_second_adds_nothing`, `TestMeanwhile`), `src/backend/tests/api/test_plant_timeline_router.py` (`TestOpeningATimeline`: the `GET` enqueues and writes nothing)
- **acceptance-2** — `src/backend/tests/api/test_plant_timeline_router.py` (`TestBackfillRoute`: count, viewer 403, foreign plant 404, 409, 429 on the 21st run, 503), `src/frontend/src/test/pages/TimelineBackfill.test.tsx` (count before the start, absent for a viewer)
- **acceptance-3** — `test_plant_event_backfill.py` (`TestReconciliation`, `TestSlices`), `src/backend/tests/unit/tasks/test_plant_event_tasks.py`, MT-051 guard `test_every_task_is_scheduled_or_dispatched.py`
- **acceptance-4** — `src/backend/tests/integration/test_tenant_export_roundtrip.py::test_the_timelines_are_told_again_after_an_import`; no move: `test_plant_event_backfill.py::test_a_plant_that_was_removed_has_both_ends_and_no_move`
- **acceptance-5** — `src/backend/tests/unit/domain/models/test_plant_event_model.py::test_an_event_told_after_the_fact_never_posts`, `test_plant_event_backfill.py::test_a_later_edit_leaves_the_mark_of_a_backfilled_event`; REQ-055 v1.10 (PS-EVT-015, PS-SOC-023, AB-26, Anhang F)

## Consistency notes

**Reconcile posting rule (drift, proceed).** Established: PS-SOC-023
(`REQ-055:617`) says backfill, import and reconciliation events never create
posts; PS-EVT-015 (`:492`), Anhang F (`:2107`) and AB-26 (`:1103`) only forbid
`auto`. Operator decision 2026-11-17: never posts; the spec is cleaned up
(acceptance-5).

**Backfill visibility and trigger (drift, proceed).** Established: PS-EVT-006
(`:392`) sets `visibility = internal` and uses a task. Operator decision
2026-11-17: the first timeline call enqueues the task instead of writing in a
GET (acceptance-1).

**Queue (prior-art, proceed).** Established: `routing.py:57` has `critical`,
`default`, `bulk`; PS-NFR-001 (`:1455`) asks for a `social` queue; the MT-051
guard (`test_every_task_is_scheduled_or_dispatched.py:45`) requires a beat
entry. Operator decision 2026-11-17: `bulk` now, `social` with wave 3.

**Rate limits (prior-art, proceed).** Established: `tenant_rate_limit_key`
(`auth/router.py:124`) serves tenant limits elsewhere
(`garden_plan/tenant_router.py:626`); the per-plant run needs a Redis lock
(`REQ-055:1442`).

**Tenant import (prior-art, proceed).** Established: imported tenants get new
keys (F-15..F-17). Operator decision 2026-11-17: `plant_events` is excluded
from the archive and rebuilt by this backfill after import (acceptance-4).

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Agent verdict: formally blocked by the unrecorded overlap with F-27; resolved below.

**Fate of the findings of 2026-11-17.** (1) REQ-055 `:617`: still holds (spec not cleaned up yet, acceptance-5). (2) REQ-055 `:392`: still holds. (3) `routing.py:57`: still holds with two corrections — the queues are `critical`, `celery`, `bulk` (`:52-57`), not "default"; in addition `test_every_task_has_a_queue.py` requires the task in exactly one task set. (4) `auth/router.py:124`: still holds; REQ-055 `:1442` is the lease of `publish_post` (analogy), the limit itself is §23.3 `:1356`. (5) `tenant-archive-size-limits.md`: moved — the statement holds, but the key re-assignment comes from #2138 (`tenant_import_engine.py:3-9`), not from F-15..F-17; F-15 is `in_progress` (sprint 7), F-16/F-17/F-32/F-33/F-34 are `done`.

**Overlap F-26 / F-27 (proceed).** Established: F-26 acceptance-2 and F-27 acceptance-4 checked the same role boundary ("Nachtragen ab Gärtner", hook "viewer backfill 403"), and F-26's hook for acceptance-1 ("GET timeline enqueues without writing") needs the read route, which no criterion assigned to either feature. Operator decision 2026-12-25: F-26 owns the backfill route and its role boundary including the 403 test; F-27 owns `GET …/timeline` and only shows the button that calls F-26's route; the order is F-25 → F-27 → F-26, so F-26 acceptance-1 ("beim ersten Öffnen") is checkable against F-27's route. Merging F-26 into F-27 would be worse: F-26 has its own centre of gravity (migration, beat task, import rebuild). Until F-26 lands the button in F-27 is absent, not dead.

**Import rebuild (drift, resolved).** For `moved` there is no backfill (O-19), although `placed_in` travels in the archive; and PS-EVT-006 gives backfilled events the origin "nachgetragen". acceptance-4 now says both. The delivered tenant import does not contradict "excluded from the archive, rebuilt by backfill"; the account mapping of the import applies to the sources and therefore to the rebuilt events.

**Import trigger (prior-art, proceed).** The import path triggers no follow-up job today; acceptance-4 needs a new trigger point in the import, sensibly after F-15, and a rebuild after a large import runs on the shared `bulk` queue.

**Reuse (prior-art, proceed).** `v0104_care_events_backfill.py` and `care_events_consistency.py` are the pattern for acceptance-1 and -3.

**Outlook, no finding for wave 1.** Once R-24 makes per-event visibility changeable (PS-EVT-005), `plant_events` carries user state a backfill cannot reconstruct; the exclusion from the archive has to be re-checked then.

**Not checked by the agent.** `test_every_task_has_a_queue.py`; git history; any database.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@4a3321288
  findings:
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:617
      resolution: proceed
      evidence: "PS-SOC-023 (:617) says backfill/import/reconcile events never create posts while PS-EVT-015 (:492), Anhang F (:2107) and AB-26 (:1103) only say never auto; operator decision: never posts, spec cleaned up."
    - kind: drift
      target: spec/req/REQ-055_Plant-Identity-Plant-Social.md:392
      resolution: proceed
      evidence: "PS-EVT-006: backfill events get visibility = internal and come from a backfill task; added to acceptance-1 (first call enqueues, no write inside GET)."
    - kind: prior-art
      target: src/backend/app/tasks/routing.py:57
      resolution: proceed
      evidence: "QUEUES = (critical, default, bulk); PS-NFR-001 (:1455) asks for a social queue; MT-051 guard (test_every_task_is_scheduled_or_dispatched.py:45) requires a beat entry for the reconcile task; operator decision: bulk queue now."
    - kind: prior-art
      target: src/backend/app/api/v1/auth/router.py:124
      resolution: proceed
      evidence: "tenant_rate_limit_key is used for tenant limits (garden_plan/tenant_router.py:626, bed_templates/tenant_router.py:101); one run per plant needs a Redis SETNX lock (REQ-055:1442)."
    - kind: prior-art
      target: project/features/tenant-archive-size-limits.md
      resolution: proceed
      evidence: "Imported tenants get new keys (F-15..F-17); operator decision: plant_events EXCLUDED from the archive and rebuilt by backfill after import."
```

## Risks

- Backfill of large tenants runs long on the shared `bulk` queue; the per-tenant limit bounds manual runs only.

## References

- REQ-055 v1.5 §10.2, §24; roadmap item R-23; after F-25 and F-27 (order F-25 → F-27 → F-26, operator decision 2026-12-25)
- Requirement gate: operator override 2026-11-17 (REQ-055 v1.5 as basis)
