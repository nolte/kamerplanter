---
id: F-24
title: Handlungsfähige Pflege-Widgets
status: ready
roadmap_item: R-21
sprint: 9
created: 2026-11-17
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 (ready, R-27, sprint 6) acceptance-5 and -1 change what GET /care-reminders/dashboard returns for a rain-deferred watering task (rain-deferred-watering-reminder.md:87,:91; care_reminder_service.py:1788). F-24 acceptance-2 extends the same endpoint. F-30 notes at :711 that note and restore in the care widget belong to F-24."
      rationale: "Shared is the endpoint only; rationale paragraph in '## Consistency notes'. Operator decision 2026-12-25: the widget only hides rain-deferred tasks."
    - kind: drift
      target: src/backend/app/api/v1/tasks/tenant_router.py:777
      resolution: proceed
      evidence: "POST /tasks/{key}/complete is since REQ-053 WP 9.3 a transaction with care-log row, 409 task.already_closed, client_event_id and rate limit (:777-798; schemas.py:366-380). The role is established: require_permission(TASK, UPDATE) at :783."
    - kind: drift
      target: src/frontend/src/components/dashboard/WidgetFrame.tsx:41
      resolution: proceed
      evidence: "Only tasks_today is in SELF_NAVIGATING_KEYS (:41-46). care_reminders and active_plants_summary have navigateTo (dashboardWidgetCatalog.ts:111-112) and sit inside a panel link in read mode (:120-166). In edit mode row links must be inactive (widgetRegistry.ts:15-20)."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/widgets/PlantGridWidget.tsx:33
      resolution: proceed
      evidence: "plant_grid already shows phase, location and next due date per plant, marks plants with an open task (has_open_task, :94) and filters by phase, location and open task (:56-67). acceptance-3 asks for similar content in active_plants_summary, acceptance-6 puts both into the beginner default."
    - kind: prior-art
      target: src/frontend/src/pages/aufgaben/TaskQueuePage.tsx:686
      resolution: proceed
      evidence: "The task list is the only reader of /care-reminders/dashboard and filters client-side (:686-723, comment :698-705: 'takes no parameters'). The extension of acceptance-2 must serve this reader unchanged."
    - kind: drift
      target: src/frontend/src/config/dashboardWidgetCatalog.ts:111
      resolution: proceed
      evidence: "care_reminders hangs on module 'tasks' in the frontend (:111) and on 'care' in the backend (dashboard_widget_catalog.py:54). Which module hides the widget is decided by F-22 acceptance-3."
---

**Follow-up check 2026-12-25 (after the criteria edits).** No gate blocker. The hook of acceptance-2 now checks the clause at the widget, not only at the endpoint. Reading recorded: with a range of 3 or 7 days a watering task deferred to the day after tomorrow stays invisible in the widget until its target day, while other watering tasks of that day appear as upcoming; this follows from acceptance-2 as decided. F-30's notes (`rain-deferred-watering-reminder.md` "Offene Punkte", sprint 6 "Out of scope") carried the opposite assignment and got a dated addendum.

## Description

Die Widgets „Aufgaben heute“, „Pflege-Erinnerungen“ und „Pflanzen-Übersicht“
zeigen heute vor allem Zahlen und Titel. Um eine Pflanze zu gießen oder eine
Aufgabe abzuhaken, muss man erst in eine andere Ansicht wechseln, und wer nur
einen Bereich sehen will, kann nicht filtern.

Nach dieser Änderung zeigen die drei Widgets, um welche Pflanze es geht, wann
etwas fällig ist und wie dringend; Überfälliges ist hervorgehoben. Aufgaben
lassen sich direkt abhaken, Pflege-Erinnerungen bestätigen oder auf später
verschieben. Jedes Widget lässt sich auf einen Standort, eine Pflegeart oder
einen Zeitraum einstellen, sodass man es mehrfach nutzen kann — etwa
„Gewächshaus“ und „Balkon“ nebeneinander. Wer nur Leserechte hat, sieht die
Angaben ohne Aktionsknöpfe. Die Pflanzen-Kacheln gehören schon für Einsteiger
zum Standard.

## Acceptance criteria

- [x] **acceptance-1** „Aufgaben heute“ zeigt fällige und überfällige Aufgaben mit Pflanze bzw. Standort, Fälligkeit und Dringlichkeit (Überfälliges hervorgehoben), ohne Pflegeaufgaben doppelt zu zeigen; eine Aufgabe lässt sich abhaken oder per Tipp öffnen; einstellbar sind Standort, Anzahl und ob Überfälliges erscheint.
- [x] **acceptance-2** „Pflege-Erinnerungen“ zeigt Gießen, Düngen und Umtopfen der kommenden Tage mit Foto bzw. Name und Fälligkeit; eine Erinnerung lässt sich bestätigen oder verschieben; eine wegen Regen verschobene Gießaufgabe erscheint im Widget nicht (Vermerk und Zurückholen bleiben in der Aufgabenliste); einstellbar sind Standort, Pflegeart und Zeitraum (heute, 3 oder 7 Tage).
- [x] **acceptance-3** „Pflanzen-Übersicht“ zeigt die Anzahl je Phase oder je Standort und die Pflanzen mit Handlungsbedarf (überfällige Aufgabe oder Pflege) mit Link zur Pflanze bzw. zur gefilterten Liste; einstellbar ist die Gruppierung.
- [x] **acceptance-4** Mehrere Instanzen desselben Widgets zeigen jeweils die Daten ihres eigenen Filters; alle Aktionen laufen über die bestehenden Aufgaben- und Pflege-Schnittstellen, ohne Pflegelogik in der Oberfläche.
- [x] **acceptance-5** Wer nur Leserechte hat, sieht die Widgets ohne Aktionsknöpfe; jedes Widget hat einen hilfreichen Leer-, Lade- und Fehlerzustand.
- [x] **acceptance-6** Die Pflanzen-Kacheln sind ab der Stufe „Einsteiger“ Teil des Standard-Dashboards.

## Test hooks

- **acceptance-1** — `src/backend/tests/integration/test_dashboard_widget_reads.py` (#508 exclusion, limit, location), `src/backend/tests/api/test_dashboard_widget_reads_api.py`; vitest `src/frontend/src/test/components/dashboard/careWidgets.test.tsx` (done action, link, settings) — passing
- **acceptance-2** — `src/backend/tests/unit/domain/services/test_care_dashboard_for_widgets.py` (location, photo, range, rain-deferred not due, default answer for `TaskQueuePage` unchanged, answered once); vitest `src/frontend/src/test/components/dashboard/careWidgets.test.tsx` (confirm, snooze, rain-deferred not rendered, also not as upcoming); E2E `tests/e2e/test_req009_care_widgets.py` TC-009-044 — passing
- **acceptance-3** — `src/backend/tests/unit/domain/services/test_dashboard_widget_service.py` ("needs action") and the integration test above; vitest `src/frontend/src/test/components/dashboard/careWidgets.test.tsx` (links, grouping) — passing
- **acceptance-4** — vitest `src/frontend/src/test/components/dashboard/careWidgets.test.tsx` (two instances with different location filters, shared request for the same filter) — passing
- **acceptance-5** — vitest `src/frontend/src/test/components/dashboard/careWidgets.test.tsx` (viewer role, empty/loading/error); `src/backend/tests/api/test_dashboard_widget_reads_api.py` (403 for viewers); E2E TC-009-045 — passing
- **acceptance-6** — `src/backend/tests/contracts/test_dashboard_widgets_contract.py` and `src/frontend/src/test/contracts/dashboardWidgets.contract.test.ts` — passing

## Consistency notes'. Operator decision 2026-12-25: the widget only hides rain-deferred tasks."
    - kind: drift
      target: src/backend/app/api/v1/tasks/tenant_router.py:777
      resolution: proceed
      evidence: "POST /tasks/{key}/complete is since REQ-053 WP 9.3 a transaction with care-log row, 409 task.already_closed, client_event_id and rate limit (:777-798; schemas.py:366-380). The role is established: require_permission(TASK, UPDATE) at :783."
    - kind: drift
      target: src/frontend/src/components/dashboard/WidgetFrame.tsx:41
      resolution: proceed
      evidence: "Only tasks_today is in SELF_NAVIGATING_KEYS (:41-46). care_reminders and active_plants_summary have navigateTo (dashboardWidgetCatalog.ts:111-112) and sit inside a panel link in read mode (:120-166). In edit mode row links must be inactive (widgetRegistry.ts:15-20)."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/widgets/PlantGridWidget.tsx:33
      resolution: proceed
      evidence: "plant_grid already shows phase, location and next due date per plant, marks plants with an open task (has_open_task, :94) and filters by phase, location and open task (:56-67). acceptance-3 asks for similar content in active_plants_summary, acceptance-6 puts both into the beginner default."
    - kind: prior-art
      target: src/frontend/src/pages/aufgaben/TaskQueuePage.tsx:686
      resolution: proceed
      evidence: "The task list is the only reader of /care-reminders/dashboard and filters client-side (:686-723, comment :698-705: 'takes no parameters'). The extension of acceptance-2 must serve this reader unchanged."
    - kind: drift
      target: src/frontend/src/config/dashboardWidgetCatalog.ts:111
      resolution: proceed
      evidence: "care_reminders hangs on module 'tasks' in the frontend (:111) and on 'care' in the backend (dashboard_widget_catalog.py:54). Which module hides the widget is decided by F-22 acceptance-3."
---

**Follow-up check 2026-12-25 (after the criteria edits).** No gate blocker. The hook of acceptance-2 now checks the clause at the widget, not only at the endpoint. Reading recorded: with a range of 3 or 7 days a watering task deferred to the day after tomorrow stays invisible in the widget until its target day, while other watering tasks of that day appear as upcoming; this follows from acceptance-2 as decided. F-30's notes (`rain-deferred-watering-reminder.md` "Offene Punkte", sprint 6 "Out of scope") carried the opposite assignment and got a dated addendum.

## Description

Die Widgets „Aufgaben heute“, „Pflege-Erinnerungen“ und „Pflanzen-Übersicht“
zeigen heute vor allem Zahlen und Titel. Um eine Pflanze zu gießen oder eine
Aufgabe abzuhaken, muss man erst in eine andere Ansicht wechseln, und wer nur
einen Bereich sehen will, kann nicht filtern.

Nach dieser Änderung zeigen die drei Widgets, um welche Pflanze es geht, wann
etwas fällig ist und wie dringend; Überfälliges ist hervorgehoben. Aufgaben
lassen sich direkt abhaken, Pflege-Erinnerungen bestätigen oder auf später
verschieben. Jedes Widget lässt sich auf einen Standort, eine Pflegeart oder
einen Zeitraum einstellen, sodass man es mehrfach nutzen kann — etwa
„Gewächshaus“ und „Balkon“ nebeneinander. Wer nur Leserechte hat, sieht die
Angaben ohne Aktionsknöpfe. Die Pflanzen-Kacheln gehören schon für Einsteiger
zum Standard.

## Acceptance criteria

- [x] **acceptance-1** „Aufgaben heute“ zeigt fällige und überfällige Aufgaben mit Pflanze bzw. Standort, Fälligkeit und Dringlichkeit (Überfälliges hervorgehoben), ohne Pflegeaufgaben doppelt zu zeigen; eine Aufgabe lässt sich abhaken oder per Tipp öffnen; einstellbar sind Standort, Anzahl und ob Überfälliges erscheint.
- [x] **acceptance-2** „Pflege-Erinnerungen“ zeigt Gießen, Düngen und Umtopfen der kommenden Tage mit Foto bzw. Name und Fälligkeit; eine Erinnerung lässt sich bestätigen oder verschieben; eine wegen Regen verschobene Gießaufgabe erscheint im Widget nicht (Vermerk und Zurückholen bleiben in der Aufgabenliste); einstellbar sind Standort, Pflegeart und Zeitraum (heute, 3 oder 7 Tage).
- [x] **acceptance-3** „Pflanzen-Übersicht“ zeigt die Anzahl je Phase oder je Standort und die Pflanzen mit Handlungsbedarf (überfällige Aufgabe oder Pflege) mit Link zur Pflanze bzw. zur gefilterten Liste; einstellbar ist die Gruppierung.
- [x] **acceptance-4** Mehrere Instanzen desselben Widgets zeigen jeweils die Daten ihres eigenen Filters; alle Aktionen laufen über die bestehenden Aufgaben- und Pflege-Schnittstellen, ohne Pflegelogik in der Oberfläche.
- [x] **acceptance-5** Wer nur Leserechte hat, sieht die Widgets ohne Aktionsknöpfe; jedes Widget hat einen hilfreichen Leer-, Lade- und Fehlerzustand.
- [x] **acceptance-6** Die Pflanzen-Kacheln sind ab der Stufe „Einsteiger“ Teil des Standard-Dashboards.

## Test hooks

- **acceptance-1** — vitest on the new `TasksTodayWidget` (#508 exclusion, done action, settings) — pending
- **acceptance-2** — backend test of the extended care-dashboard endpoint (location, photo, range; a rain-deferred watering task is not returned as due, `TaskQueuePage` reader unchanged) + vitest confirm/snooze; vitest: a rain-deferred entry is not rendered in the widget, also not as upcoming on its new date — pending
- **acceptance-3** — backend test of "needs action" derivation + vitest links/grouping — pending
- **acceptance-4** — vitest: two instances with different location filters fetch different data — pending
- **acceptance-5** — vitest with viewer role (no buttons) and empty/loading/error states — pending
- **acceptance-6** — catalog contract test (`plant_grid` level = beginner in FE and BE) — pending

## Consistency notes

**Endpoints exist (prior-art, proceed).** Established: confirm and snooze
(`care_reminders/router.py:143,173`, `snooze_days` 1..7 at `schemas.py:130-132`),
the care dashboard (`care_reminders/tenant_router.py:13`), task complete
(`tasks/tenant_router.py:749`), the queue with `location_key` (`:529-539`) and
overdue (`:604`) exist; the FE thunks (`careRemindersSlice.ts:45,60`) are
unused so far.

**Care dashboard data (drift, proceed).** Established:
`CareDashboardEntryResponse` (`schemas.py:148`) has no location or photo and
no time range. Operator decision 2026-11-17: extend the endpoint (acceptance-2);
computing the range in the frontend would violate acceptance-4.

**Per-instance data (drift, proceed).** Established: the aggregate and
`useWidgetPayload(widgetKey)` (`dashboard/tenant_router.py:92`,
`DashboardDataContext.tsx:101`) are keyed by widget type. Operator decision
2026-11-17: each instance loads its own data with its filters (acceptance-4).

**Care tasks not twice (drift, proceed).** Established: REQ-009 (`:150`, #508)
excludes `care_reminder` tasks from task tiles; acceptance-1 keeps it. Whether
`/tasks/queue` already excludes them is unestablished and checked in the
implementation.

**F-9 boundary (prior-art, proceed).** Established: F-9 acceptance-1 routes
done/skip/reschedule through the `CompletionTransitionService`. Operator
decision 2026-11-17: F-24 only consumes the endpoints and is re-checked if F-9
changes their contracts.

**Viewer actions (drift, proceed).** Established: confirm and snooze require
GROWER (`care_reminders/router.py:147,177`). Operator decision 2026-11-17:
viewers see no action buttons (acceptance-5). The role for task complete is
unestablished and checked in the implementation.

**plant_grid default (drift, proceed).** Established: `plant_grid` is expert
in BE and FE (`dashboard_widget_catalog.py:88`) and missing from REQ-009 §1.6
(`:171-187`). Acceptance-6 changes BE, FE and REQ-009; the visible change for
users without a stored layout is accepted (see F-22).

**GenericWidget replacement (prior-art, proceed).** Established: the three
widgets run on `GenericWidget` (`widgetRegistry.ts:47`), `care_reminders`
only as a count (`dashboard/tenant_router.py:105-106`).

### Re-run 2026-12-25

Run of `feature-consistency-reviewer@a4e1dca56` against `develop` (`a4e1dca56`), read-only, no test run. Agent verdict: blocked until the overlap with F-30 is recorded with a rationale and the question from `rain-deferred-watering-reminder.md:711` is decided. Both are done below.

**Fate of the findings of 2026-11-17.** (1) endpoints: confirm `:143` and snooze `:173` still hold; moved: task complete `tasks/tenant_router.py:749` → `:777`, queue `:529-539` → `:530-540`, overdue `:604` → `:605`, thunks `careRemindersSlice.ts:45,60` → `:65,:80` (still used by slice and slice test only). (2) `schemas.py:148`: still holds; the former `hemisphere` parameter is gone (#3201). (3) `dashboard/tenant_router.py:92`: still holds. (4) REQ-009 `:150`: still holds. (5) prior-art F-9: still holds as a boundary, but the completion contract was changed by REQ-053, not by F-9 (see below). (6) `router.py:147`: still holds. (7) `dashboard_widget_catalog.py:88`: still holds. (8) `widgetRegistry.ts:47`: moved to `:49-51`.

**Overlap with F-30 (proceed).** Established: F-30 (`ready`, sprint 6) changes what the care-dashboard endpoint returns for a watering task deferred because of rain (not due, with a note) and builds no widget surface; note and restore live in the task list there. F-24 extends the same endpoint by location, photo and time range and builds the widget with confirm and snooze. Only the endpoint is shared; neither feature builds what the other describes. The features stay separate because F-30 sits in sprint 6 on the chain F-28 → F-29 and F-24 belongs to R-21. F-24 builds on the state F-30 leaves and must not reset its rule "deferred is not due". Merging into F-30 would be worse (F-30 is `ready` and scheduled, its scope would grow); splitting out is worse because the shared part is no work of its own.

**Rain-deferred tasks in the widget (operator decision 2026-12-25).** F-30 `:711` assigned "note and restore in the care widget" to F-24. Decided: the care widget only hides rain-deferred watering tasks; the note and the restore action stay in the task list (F-30). Recorded as a half sentence in acceptance-2.

**Two meanings of „Verschieben“.** In acceptance-2 „verschieben“ is the snooze of a reminder (1..7 days, `schemas.py:130-132`). F-30's rain deferral is a different thing (set by the system, no fixed length, no learning effect). The widget offers the snooze only; a rain-deferred task does not appear in it, so the two never stand side by side there. Visible texts should keep the snooze wording and not reuse F-30's label.

**Completion contract (drift, proceed).** `POST /tasks/{key}/complete` is a transaction with idempotency (`client_event_id`), 409 `task.already_closed` and a rate limit since REQ-053 WP 9.3. Ticking off by a tap still works because every body field is optional, but the widget has to handle 409 and 404. Design work, no criterion changes.

**Panel link (drift, proceed).** Action buttons in `care_reminders` and plant links in `active_plants_summary` would otherwise sit inside an `<a>` (`WidgetFrame.tsx:120-166`); both keys have to join `SELF_NAVIGATING_KEYS`. Design work.

**Further notes.** `plant_grid` and `active_plants_summary` would show a beginner the same plants needing action in two widgets (acceptance-3 and -6; no contradiction). In the paused session below 600 px the read-only grid runs with the working copy; widget actions there would be real writes, and no hook checks it. No overlap with F-31 (location detail page).

**Nothing of acceptance-1 to -6 is built**; only the endpoints, the unused thunks and `PlantGridWidget` exist.

**Not checked by the agent.** Whether `/tasks/queue` excludes care tasks; whether a viewer has `TASK UPDATE`; `GenericWidget.tsx`; REQ-009 beyond the hit lines; REQ-022, REQ-053.

The block that stood in the frontmatter until this run, unchanged:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@a38d18746
  findings:
    - kind: prior-art
      target: src/backend/app/api/v1/care_reminders/router.py:143
      resolution: proceed
      evidence: "Confirm (:143) and snooze (:173, snooze_days 1..7, schemas.py:130-132), GET care-reminders/dashboard (tenant_router.py:13), task complete (tasks/tenant_router.py:749), /queue with location_key (:529-539), /overdue (:604); FE thunks confirmCareReminder/snoozeCareReminder (careRemindersSlice.ts:45,60) are unused outside the slice."
    - kind: drift
      target: src/backend/app/api/v1/care_reminders/schemas.py:148
      resolution: proceed
      evidence: "CareDashboardEntryResponse has no location or photo and the endpoint has no time range; operator decision: extend the endpoint."
    - kind: drift
      target: src/backend/app/api/v1/dashboard/tenant_router.py:92
      resolution: proceed
      evidence: "aggregated slicing and useWidgetPayload(widgetKey) (DashboardDataContext.tsx:101) are keyed by widget type; operator decision: each instance loads its own data with its filters."
    - kind: drift
      target: spec/req/REQ-009_Dashboard.md:150
      resolution: proceed
      evidence: "#508: task tiles exclude care_reminder tasks; tasks_today keeps that exclusion."
    - kind: prior-art
      target: F-9
      resolution: proceed
      evidence: "F-9 acceptance-1 routes done/skip/reschedule through the CompletionTransitionService; F-24 only consumes the endpoints — re-check if F-9 changes their contracts."
    - kind: drift
      target: src/backend/app/api/v1/care_reminders/router.py:147
      resolution: proceed
      evidence: "Confirm/snooze require GROWER (:147, :177); operator decision: viewers see no action buttons."
    - kind: drift
      target: src/backend/app/domain/services/dashboard_widget_catalog.py:88
      resolution: proceed
      evidence: "plant_grid is EXPERT in BE and FE and missing from REQ-009 §1.6:171-187; acceptance-6 changes BE, FE and REQ-009."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/widgetRegistry.ts:47
      resolution: proceed
      evidence: "tasks_today, care_reminders, active_plants_summary run on GenericWidget (rows from upcoming_tasks; care_reminders only a count, tenant_router.py:105-106) — scope of 'replace' established."
```

## Risks

- Per-instance fetching raises the number of requests on dashboards with many widgets; caching per filter mitigates it.

## References

- Epic #2502, roadmap item R-21; after F-22 (config schema)
- `project/requirements/multi-dashboard.md` (R10–R14, R20, R26, R27)
