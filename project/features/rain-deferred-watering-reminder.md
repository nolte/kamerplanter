---
id: F-30
title: Gießerinnerung nach gemessenem Regen verschieben
status: ready
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "F-8 acceptance-4 (unify-notification-propagation.md:56) ist offen und F-8 steht auf draft (:4), nicht done, wie die Notiz des ersten Laufs sagte; redetermine_open_care_task care_reminder_service.py:890-953; beide Umterminierer (:805, :950) laufen durch _retime_care_task (:843). Begründung in den Consistency notes (Re-run 2026-12-10), Statusangabe dort berichtigt."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 draft, R-21, sprint null (actionable-care-widgets.md:4-6); sein acceptance-2 (:67) und Hook (:76) erweitern denselben Pflege-Dashboard-Endpunkt, dessen _dashboard_entries (care_reminder_service.py:1786-1853) F-30 acceptance-5 ändert; die Widget-Klausel steht nicht mehr in acceptance-6. Begründung in den Consistency notes."
    - kind: drift
      target: project/features/soil-water-balance.md:85
      resolution: revisit-after Edit F-29 acceptance-12 oder F-30 acceptance-1/-4 (Zieldatum ohne Speicher und ohne Bedarfstag im Horizont)
      evidence: "BLOCKER des Laufs. F-29 acceptance-12 sagt Folgetage mit Speicherstand für 'die Bilanz' zu; der Rückfall (F-29 acceptance-4, -11) ist die Tagesbilanz 'wie heute', und heute entsteht nur demand_date=today (irrigation_tasks.py:155). 'Erster Tag mit Bedarf' hat dort und ohne Bedarfstag im Dreitage-Horizont kein definiertes Ergebnis."
    - kind: drift
      target: src/backend/app/tasks/watering_tasks.py:124
      resolution: proceed
      evidence: "Name watering:{run}:{datum} (:124), Dedup über den Namen (:125), Fälligkeit nur aus COMPLETED-Aufgaben (:116-121, :165-171; watering_schedule_engine.py:17-26): eine verschobene PENDING-Aufgabe hindert den Erzeuger heute an nichts. acceptance-8 und sein Hook verlangen jetzt beides (keine Aufgabe im Zeitraum, keine zweite am Zieltag)."
    - kind: drift
      target: src/backend/app/tasks/watering_tasks.py:82
      resolution: revisit-after Edit acceptance-8 (Mehrkanal-Aufgaben nennen oder ausnehmen)
      evidence: "Runs mit delivery_channels bekommen je Kanal watering:{run}:{channel}:{datum} (:74-108) und überspringen den Ein-Aufgaben-Pfad (:112-113); acceptance-8 und sein Hook nennen nur watering:{run}:{date}. Alle sind category FEEDING (:100, :136)."
    - kind: prior-art
      target: src/backend/app/domain/services/notification_propagation_service.py:359
      resolution: proceed
      evidence: "Eskalationszeilen werden nur bei new_occurrence erledigt (:359-363), gekoppelt an _reset_escalation (:374-375); ohne user_key wird keine Zeile angelegt (:383-384); data hat feste Schlüssel ohne Vermerk (:340-346). acceptance-4 braucht einen dritten Modus in diesem einen Besitzer."
    - kind: prior-art
      target: src/backend/app/domain/services/care_reminder_service.py:873
      resolution: proceed
      evidence: "_retime_care_task (:843-888) rechnet das Datum selbst über _compute_care_reschedule (:873, :1033-1076), ohne Zieldatum-Parameter; Task (task.py:132-219) hat kein Feld für Vermerk, Ursprungstermin oder Messtag."
    - kind: prior-art
      target: scripts/check_recurrence_boundary.py:25
      resolution: proceed
      evidence: "Gezählt werden nur literale timedelta-Verschiebungen mit Kadenz-Signal (:25-42); der Hook zu acceptance-4 sagt das bereits. Der Beleg ist der Service-Test, nicht der Scanner."
    - kind: prior-art
      target: src/backend/app/tasks/weather_tasks.py:150
      resolution: proceed
      evidence: "_dispatch_followups sendet zwei unabhängige send_task (:164-166), keine Kette; test_beats_skip_inactive_tenants.py:176-182 pinnt genau diese zwei Namen und verlangt für jede gekettete Task einen täglichen Beat. acceptance-9 ist nur erfüllbar, wenn die Verschiebung vom Ende der Bedarfsberechnung ausgelöst wird."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:481
      resolution: proceed
      evidence: "acceptance-6 nennt jetzt §3.4 (:393, :397), das Szenario (:481) und §3.3 (:383, care_reminder_service.apply_irrigation_demand() existiert nicht)."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:402
      resolution: revisit-after Edit acceptance-6 (§4 :402, §5 :441, §6 :463, DoD :510 aufnehmen)
      evidence: ":402 Badge 'regenbedingt verschoben' auf einer PflegeDashboardPage, die es im Frontend nicht gibt; :441 und :510 'Unterdrückung'; :463 'gelesen vom CareReminderEngine'. Weder F-30 acceptance-6 noch F-31 acceptance-6 decken diese Zeilen."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:2060
      resolution: proceed
      evidence: "G-010 steht an :101, :130, :1946 und im Szenario 9 (:2053-2063); :130 sagt 'unterdrückt oder mit Hinweis', :2060-2062 'NICHT unterdrückt … Nutzer entscheidet selbst'. Der Spec-Diff zu acceptance-3 muss alle vier Stellen treffen."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:115
      resolution: proceed
      evidence: "Überholt sind neben den zwei genannten Notizen auch 'Overlap with F-24 … same payload (acceptance-6)' und 'acceptance-6 refers to F-24' in den älteren Abschnitten. Im selben Change als überholt gekennzeichnet."
    - kind: drift
      target: src/frontend/src/pages/aufgaben/TaskQueuePage.tsx:686
      resolution: revisit-after Edit acceptance-1/-2 (Oberfläche für Vermerk und Zurückholen nennen)
      evidence: "Einziger Leser von /care-reminders/dashboard ist die Aufgabenliste (:686-723); eine eigene Pflege-Dashboard-Seite gibt es nicht. Seit dem Wegfall der F-24-Klausel nennt kein Kriterium, wo der Nutzer den Vermerk sieht und wo er zurückholt."
---

## Description

Hat es nachweislich geregnet, obwohl die Prognose trocken war, erinnert
Kamerplanter heute trotzdem ans Gießen. Eine Unterdrückung bei gedecktem Bedarf
ist zwar angelegt, bekommt aber nie Daten und wirkt deshalb nicht.

Nach dieser Änderung verschiebt Kamerplanter eine fällige Gießaufgabe auf den
ersten Tag, an dem die Bodenwasser-Bilanz (F-29) wieder Bedarf zeigt, sobald
ein frischer Messwert des Regenmessers (F-28) den Bedarf deckt. Verschoben wird
dieselbe Aufgabe: Sie bekommt das neue Datum, behält ihre Eskalationsstufe, und
bereits gesendete Überfällig-Hinweise werden erledigt. Das gilt für
Pflege-Erinnerungen und für die Gießplan-Aufgaben der Runs. Die Aufgabe trägt
einen Vermerk mit Menge und Quelle, und der Nutzer kann sie zurückholen. Die
Verschiebung läuft im Anschluss an Wetterabruf und Bedarfsberechnung.

## Acceptance criteria

- [ ] **acceptance-1** Meldet der gebundene Regenmesser Regen, der den Bedarf deckt, obwohl die Prognose für den Tag keinen Regen nannte, ist die offene Gießaufgabe der betroffenen Pflanzen auf den ersten Tag mit Bedarf verschoben: Sie ist in der Aufgabenliste und im Pflege-Dashboard nicht mehr fällig, ihre Benachrichtigung trägt das neue Datum, und ihr Vermerk nennt Menge und Quelle (z. B. „verschoben: 12 mm Regen, Regenmesser“). Nachgewiesen ist das über die ganze Kette: vom Messwert aus Home Assistant über den `observed`-Datensatz (F-28) und die Bilanz (F-29) bis zur Aufgabe.
- [ ] **acceptance-2** Der Nutzer kann eine verschobene Aufgabe zurückholen; sie ist danach wieder zum ursprünglichen Termin fällig und wird für den Regen desselben Messtags nicht erneut verschoben.
- [ ] **acceptance-3** Ohne frischen Messwert (höchstens 6 Stunden alt, F-28 acceptance-3) wird keine Aufgabe wegen gemessenem Regen verschoben. Eine Verschiebung nach Prognose führt F-30 nicht ein; REQ-005 G-010 ist als nicht umgesetzt gekennzeichnet.
- [ ] **acceptance-4** Die Verschiebung terminiert dieselbe Aufgabe um und legt kein neues Vorkommen an: Die Eskalationsstufe bleibt, bereits gesendete Überfällig-Hinweise werden erledigt, ohne die Stufe zurückzusetzen. Das Zieldatum kommt aus der Bilanz; benachrichtigt wird nur über `NotificationPropagationService`; die Verschiebung ist nicht auf 7 Tage begrenzt und fließt nicht ins adaptive Lernen ein (ADR-008, REQ-022 §0).
- [ ] **acceptance-5** Kein zweiter Pfad entscheidet über dieselbe Aufgabe: Die bisher wirkungslose Unterdrückung im Pflege-Dashboard ist durch die Verschiebung ersetzt; eine Neuberechnung des Termins aus anderem Anlass (geändertes Pflegeprofil, Neubestimmung der offenen Aufgabe) hebt eine Verschiebung nicht auf, und das Pflege-Dashboard zeigt eine verschobene Aufgabe nicht als fällig.
- [ ] **acceptance-6** REQ-037 beschreibt Verschieben statt Unterdrücken (§3.4 und das Szenario in §7), und der Verweis in §3.3 auf eine nicht vorhandene Funktion ist berichtigt; Beschriftungen (DE + EN) und Nutzerdoku beschreiben Verschieben und Zurückholen.
- [ ] **acceptance-7** Eine wegen Regen übersprungene Zonen-Runde (GP-FR-117) und eine verschobene Beet-Erinnerung widersprechen sich nicht: Die verschobene Erinnerung bleibt verschoben, die Runde bleibt dokumentiert.
- [ ] **acceptance-8** Auch die Gießplan-Aufgabe eines Runs wird verschoben und kann zurückgeholt werden: Nach deckendem, gemessenem Regen hat der Run bis zum ersten Tag mit Bedarf keine fällige Gießaufgabe, und am Zieltag steht die verschobene Aufgabe allein, ohne eine zweite daneben. Diese Aufgaben kennen keine Eskalationsstufe; der Teil von acceptance-4 dazu gilt für sie nicht.
- [ ] **acceptance-9** Die Verschiebung läuft im Anschluss an Wetterabruf und Bedarfsberechnung und nicht erst im täglichen Pflege-Lauf; nach einem von Hand gestarteten Wetterabruf (F-13) ist sie sichtbar, ohne dass der Nutzer auf den nächsten Tag wartet.

## Test hooks

- **acceptance-1** — integration test across F-28 to F-30: stubbed HA client reading → `observed` record → balance → retimed task whose `care.watering` notification carries the new date and which is no longer due in the care dashboard although the forecast said 0 mm; E2E on the task list — pending
- **acceptance-2** — service + vitest: restore to the stored original date, no re-deferral for the same measurement day — pending
- **acceptance-3** — service tests: stale / missing measurement → no deferral; spec diff of REQ-005 (G-010 marked as not built) — pending
- **acceptance-4** — service tests: same task key before and after, escalation level unchanged, sent overdue rows settled without a level reset, target date taken from the balance, no ADAPTIVE_* write (the proof is the service test; `scripts/check_recurrence_boundary.py` counts literal timedelta shifts only and stays green either way) — pending
- **acceptance-5** — service tests: `redetermine_open_care_task` and `update_profile` keep a deferral; `_dashboard_entries` does not list a deferred task as due; guard/test that the engine's suppression input is removed or fed by the deferral only — pending
- **acceptance-6** — spec diff (REQ-037 §3.3, §3.4, scenario at `:481`) + i18n completeness + `mkdocs build --strict` — pending
- **acceptance-7** — service test combining a skipped zone round and a deferred bed reminder — pending
- **acceptance-8** — service tests on a run with an active watering plan (`watering_tasks.py`, task name `watering:{run}:{date}`): deferred, restored, not regenerated for the deferred period, and no second task on the target day — pending
- **acceptance-9** — task-chain test: fetch → `compute_irrigation_demand` → deferral dispatched; manual fetch triggers the same chain — pending

## Consistency notes

**Inert suppression (proceed, D5).** Established: `should_generate_reminder`
suppresses watering when `irrigation_demand_capped_mm <= 0`
(`care_reminder_engine.py:656-663`), but the only caller reads a key nothing
populates (`care_reminder_service.py:1626`), and the nightly path skips watering
(`care_tasks.py:199-202`). The docstrings (`irrigation_demand.py:13-14`,
REQ-037:462) claim a wiring that does not exist. F-30 replaces the dead path
rather than building a second one beside it.

**REQ-005 G-010 (proceed, D3).** The forecast deferral (> 5 mm) stays as
specified; the interview requirement R7 is narrowed to deferrals because of
measured rain.

**ADR-008 boundaries (proceed, D5).** Binding regardless of #1061 being on hold:
no own date arithmetic, follow-ups only through `NotificationPropagationService`;
the deferral is not a snooze (`snooze_days` 1..7, `:995`) and stays out of
adaptive learning (`:1386`).

**Overlap with F-7 (proceed).** F-7 expresses snooze as a reseeded RRULE; the
deferral takes the same shape so F-10's gate (a) does not flag it. F-7 does not
need to land first: the reseed shape is the contract, whichever lands first
provides it.

**Overlap with F-24 (proceed).** F-24's care widget shows watering reminders
with confirm/snooze; the annotation and the restore action belong in the same
payload (acceptance-6).

**Widget split out (split-out F-31, D4).** The water-balance widget and its read
endpoint do not exist; they become F-31, ordered before F-30.

### Re-run 2026-11-27

Re-run by `feature-consistency-reviewer@unknown` against develop `cc8531492`; same run, triggers and caveats as recorded in `site-rain-sensor.md` (no test run; resolutions are proposals; line references into this file are those of `cc8531492`). The frontmatter holds the eight findings of this run; the nine findings of 2026-11-17 (`feature-consistency-reviewer@5d01b6c4`) are listed with their fate. The report's verdict: **blocked** on two operator decisions, see the German section below. "ADR-008 is not a precondition" agrees with the notes above and with A2; REQ-022 v3.0 lists ADR-008 as Accepted (`:1000-1009`).

**Findings of 2026-11-17 — fate.**

1. `care_reminder_engine.py:656`, `care_reminder_service.py:1626`, `care_tasks.py:199-202` (prior-art, proceed) — engine unchanged (`:656-663`). Service moved to `:1784`; `_build_plant_data_for_tenant` (`:1842` ff.) does not fill the key — still inert. `care_tasks.py` moved to `:200-203`.
2. `REQ-005:127`, G-010 (drift, proceed) — moved to `:128` (table `:99`). New: not implemented in the code, see the G-010 finding below.
3. `REQ-022:1006` (drift, proceed) — still true (boundary 1 `:1006`, boundary 3 `:1008`).
4. `REQ-022:995`, `:1386` (drift, proceed) — `:995` still true; `:1386` moved to about `:1385`.
5. `REQ-037:390` / `:401` (prior-art, proceed) — moved to `:393` and `:402`.
6. `REQ-037:400` / `:462` (drift, split-out F-31) — moved to `:401` and `:463`. Still true.
7. Overlap F-7 (proceed) — F-7 is still `draft`. Snooze is not a reseeded RRULE (`_next_watering_due_date` `:2297-2307` stays in the care engine), and `snooze_reminder` (`:1700-1725`) only writes a confirmation and does not retime the task. The shape exists nowhere; F-30 would have to build it itself. The note "Overlap with F-7" above no longer carries as written.
8. Overlap F-24 (proceed) — F-24 still `draft`; `CareDashboardEntryResponse` is at `schemas.py:148`. Still true.
9. `irrigation_zone.py:267` (prior-art, proceed) — still true (`:267-273`).

The block of 2026-11-17 as it stood in the frontmatter until this re-run:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@5d01b6c4
  findings:
    - kind: prior-art
      target: src/backend/app/domain/engines/care_reminder_engine.py:656
      resolution: proceed
      evidence: "should_generate_reminder suppresses WATERING when irrigation_demand_capped_mm <= 0, but its only input (care_reminder_service.py:1626) is never populated — implemented but inert; operator decision D5: the deferral replaces this dead path (acceptance-5)."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:127
      resolution: proceed
      evidence: "REQ-005 G-010 defers on > 5 mm forecast rain; operator decision D3: that rule stays, F-30's freshness condition covers only deferrals because of measured rain (acceptance-3); agent proposed revisit-after operator decision."
    - kind: drift
      target: spec/req/REQ-022_Pflegeerinnerungen.md:1006
      resolution: proceed
      evidence: "ADR-008 boundaries 1 and 3 (no own date arithmetic, follow-ups only via NotificationPropagationService) bind the deferral (acceptance-4, D5)."
    - kind: drift
      target: spec/req/REQ-022_Pflegeerinnerungen.md:995
      resolution: proceed
      evidence: "snooze_days is 1..7 and snooze excludes adaptive learning (:1386); the deferral is not a snooze and does not feed ADAPTIVE_* (acceptance-4)."
    - kind: prior-art
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:390
      resolution: proceed
      evidence: "§3.4 specifies 'net_demand_mm_capped == 0 → suppress' and a 'regenbedingt verschoben' badge (:401); F-30 turns suppression into deferral with annotation and restore — REQ-037 §3.4 amended (acceptance-6)."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:400
      resolution: split-out F-31
      evidence: "No water-balance widget and no irrigation_demands read endpoint exist (REQ-037:462); split out as F-31 before F-30 (operator decision D4)."
    - kind: overlap
      target: F-7
      resolution: proceed
      evidence: "F-7 acceptance-2 expresses snooze as a reseeded RRULE (DTSTART = target); the deferral uses the same shape so F-10's gate (a) accepts it."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 shows watering reminders with confirm/snooze on the care-dashboard endpoint (schemas.py:148); the annotation and restore action appear in the same widget and payload."
    - kind: prior-art
      target: src/backend/app/domain/models/irrigation_zone.py:267
      resolution: proceed
      evidence: "A rain-skipped zone round (GP-FR-117) leaves open watering tasks open; acceptance-7 states how a deferred bed reminder and a skipped round interact."
```

**What "defer" maps onto today.** The description ("uses the recurrence mechanism", "like snoozing in F-7") does not fit the existing paths. There are two mechanisms:

- **A — retiming the same task.** `CareReminderService._retime_care_task` (`:822`) → `_propagate_care_reschedule(..., announces_new_task=False)` (`:974`) → `NotificationPropagationService.sync_care_notification(reset_read=False)` (`notification_propagation_service.py:294`). Effect on escalation: the level stays, levels already sent are not repeated (`:324-329`). Existing "overdue" rows of the group are **not** settled; that happens only on `new_occurrence` (`:360-363`). A parallel escalation run writes nothing because `on_notification_escalated` requires the announced `due_date` (`:501-512`).
- **B — closing and a new occurrence.** `_close_care_task_without_care` (`:943`; SKIPPED, `on_task_completed` settles the group including escalations) → `_materialise_next_watering_task` (`:793`) or `ensure_and_announce_next_watering_task` (`:2196`), with `reset_read=True` and `_reset_escalation` (`:375`).

A fits acceptance-2 (the same task, the original date restorable). B fails without a new anchor: the next date is computed from the last real confirmation (`:2168-2180`) and would be due again at once; a rain "confirmation" as anchor would flow into adaptive learning (warning in the docstring `:953-957`). Open in substance for A: if level 1 was sent before the rain, the "overdue" rows stay visible although the rain covered the demand, and after the next dry spell the HIGH level is not sent again.

**New findings.**

- **No way to pass a target date (drift, `care_reminder_service.py:852`).** `_retime_care_task` computes the date itself through `_compute_care_reschedule` (`:1028-1038`, anchor: last confirmation); a target date from the balance cannot be handed in. `RecurrenceEngine.next_occurrence(rule, after)` (`recurrence_engine.py:77`) knows no DTSTART reseed. Blocked on the decision "defer = retime (level stays) or new occurrence (level reset)", then an edit of acceptance-4.
- **Other retimers would undo a deferral (drift, `care_reminder_service.py:929`).** `redetermine_open_care_task` (`only_if_changed`) and `update_profile` (`:751`) recompute the date from the confirmation; the deferral state is stored nowhere (task model `task.py:132-207` has no field for the annotation or the original date). acceptance-5 should name every retimer.
- **The care dashboard ignores the task (drift, `care_reminder_service.py:1789`).** `_dashboard_entries` derives `due_date` and `urgency` from the last confirmation, independent of the task; a retimed task stays due in the care dashboard. The inert suppression sits here too (`:1784`). Edits of acceptance-1/-5.
- **G-010 is not built (drift, `REQ-005:128`).** "Bei >5mm Regen in den nächsten 24h wird die Erinnerung unterdrückt" — the care code has no forecast reader (grep for rain|precip|forecast in `care_reminder_engine.py` and `care_reminder_service.py` finds only the ET parameter). "Stays unchanged" is empty, and the test "forecast rule unchanged" proves nothing. acceptance-3 has to be detached from it.
- **Scope: watering-plan tasks (drift, `care_tasks.py:170`).** Plants with an active watering plan get no care watering task (`plants_with_schedule` `:73`); their tasks come from `watering-generate-tasks-daily` (`tasks/__init__.py:501`). The demand arises per run (`irrigation_tasks.py:100`) — F-30 does not reach exactly the run plants with a watering plan, and plants without a run have no demand. Operator decision.
- **Template for reminder ↔ demand (prior-art, proceed, `watering_service.py:496`).** `_latest_irrigation_demand_ml` resolves plant → run → latest demand (`get_runs_for_plant`, `get_latest_for_run`).
- **One owner of the notification payload (prior-art, proceed, `notification_propagation_service.py:340`).** `sync_care_notification` builds `data` with fixed keys (`plant_key`, `reminder_type`, `task_key`, `due_date`, `action_url`); an annotation in the notification needs an extension of this one owner (boundary 3).
- **The scanner for gate (a) exists (prior-art, proceed, `scripts/check_recurrence_boundary.py:1`).** Beside it `check_notification_write_boundary.py` (per F-8 "0 open"); the test hook can name the scanner instead of "guard of F-10", which is still draft.

**Further discussion.**

- **Functions F-30 would call or extend on path A.** A new service entry after the pattern of `redetermine_open_care_task` (`tenant_key` keyword-only, #2107), with `find_open_care_task(..., include_completed_today=False)` and only for `PENDING`; a variant of `_retime_care_task` with a given target date; `_propagate_care_reschedule` → `sync_care_notification`, extended by the annotation and possibly by "settle escalation rows without resetting the level"; for the restore the same chain with the stored original date; for the dashboard feeding `_dashboard_entries` instead of the dead parameter. `dispatch_due_care` (06:05 UTC, `notification_tasks.py:165`) reads tasks due today; a retimed task triggers nothing there.
- **Trigger time.** The file names none. The care beat runs every 86400 s from worker start (`tasks/__init__.py:496-499`), not coupled to the weather fetch. Sensible would be the chain fetch → `compute_irrigation_demand` → deferral (after `_dispatch_followups`, `weather_tasks.py:150`); otherwise the 6-hour freshness decides by chance.
- **Sprint-value verifier.** acceptance-1 is the right choice but does not prove the whole chain: the hook ("service test: measured rain covers demand") can stub the demand, and the criterion names neither the dry forecast nor the notification. For R-27 it would have to read: from an HA reading (stubbed client) a deferred task arises through sum, `observed` record and balance, whose `care.watering` row carries the new date and which is no longer due in the care dashboard although the forecast said 0 mm — an integration test across F-28 to F-30.
- **acceptance-2.** "Not again for the same rain" needs an identity of the rain event (for example the day or period of the measurement).

**Already implemented:** the propagation owner, retiming with notification, SKIPPED closing, announcing new occurrences, the escalation claim. **New:** target date from the balance, stored deferral state, annotation, restore, feeding the dashboard.

**Cross-feature.** F-30 presupposes F-28 (measured rain) and F-29 (demand threshold, look-ahead); both are now recorded under References. F-31 is no technical precondition (acceptance-6 refers to F-24), the roadmap order F-28, F-29, F-31, F-30 (D4) stays defensible. The common gaps, the spec follow-up outside any criterion (among them `REQ-037:383` calling the non-existent `care_reminder_service.apply_irrigation_demand()` and G-010) and the comparison with issue #3002 are in `site-rain-sensor.md`. The issue's "the postponement uses the existing care scheduling" decides neither of the two open points below. Deferred in this run: acceptance-7 (zone round) was read only against the model, not the service; the documentation content of acceptance-6 was not read.

**Edits required before `ready`** (the report's verdict for F-30, translated): blocked on the two decisions; presupposes F-28 and F-29. After them:

1. Rewrite the description and acceptance-4 onto the real paths.
2. Extend acceptance-5 by all retimers and the care dashboard.
3. Detach acceptance-3 from the unbuilt G-010 rule.
4. Word acceptance-1 as a proof of the chain.
5. Name the trigger time.

### Re-run 2026-12-10

Lauf von `feature-consistency-reviewer@8ed73f4c1` gegen den Arbeitsstand auf `8ed73f4c1` (origin/develop) mit den ungespeicherten Planungsänderungen dieses Tages; ausgelöst von der Planungssitzung, nur lesend, kein Test gelaufen. Der Agent meldet, dass `spec/project/feature/` im Repository fehlt; er folgte dem Auftrag und seinem festen Vokabular. Fundstellen sind die des Agenten; „belegt“ heißt: vom Agenten an der genannten Stelle gelesen, „nicht belegt“: von ihm ausdrücklich nicht geprüft.

Auslöser: Beschreibung, Kriterien (jetzt acceptance-1 bis -9) und Hooks sind am 2026-12-10 nach den Entscheidungen vom 2026-11-27 abends neu gefasst. **Verdikt des Agenten: zwei Blocker für `ready`, keine offene Betreiberentscheidung.** Beide sind in diesem Change behoben: die Begründung der Überschneidung mit F-8 (unten) und die Widget-Klausel, die an F-24 hing (aus acceptance-6 genommen).

**Überholt.** Zwei ältere Absätze dieser Notizen gelten nicht mehr: „die Prognoseregel bleibt wie spezifiziert“ (G-010 ist nicht gebaut, acceptance-3) und der RRULE-Reseed aus F-7 als Vertrag der Verschiebung (entschieden ist das Umterminieren derselben Aufgabe, acceptance-4).

**Überschneidung mit F-8 (proceed).** Belegt: F-8 acceptance-4 (`unify-notification-propagation.md:56`, `done`) verlangt, dass eine Neubestimmung durch die Engine die offene Aufgabe sofort umterminiert; `redetermine_open_care_task` steht in `care_reminder_service.py:890-953`. Begründung: F-30 hebt diese Regel nicht auf, sondern schränkt sie für eine Aufgabe ein, die wegen gemessenem Regen verschoben ist — sie bleibt verschoben, bis der Nutzer sie zurückholt oder der Zieltag erreicht ist (acceptance-5). Für jede andere Aufgabe gilt F-8 unverändert; der Test zu acceptance-5 hält beide Fälle fest.

**Überschneidung mit F-24 (proceed).** Belegt: F-24 ist `draft`, R-21, ohne Sprint (`actionable-care-widgets.md:4-6`). Begründung: Der Agent empfahl, die Klausel „Vermerk und Zurückholen im Pflege-Widget“ aus acceptance-6 zu nehmen (seine Auflösung lautete `revisit-after Edit acceptance-6`); das ist im selben Change geschehen. F-30 baut damit nichts mehr am Pflege-Widget, F-24 bleibt allein dafür zuständig, und die Klausel steht unter „Offene Punkte“ als Auftrag an F-24. Die Auflösung ist deshalb von der Planung auf `proceed` gesetzt, wie es das Gate für einen Überschneidungs-Befund verlangt (Hinweis der Readiness-Prüfung vom 2026-12-10); ein erneuter Lauf des Agenten nach dem Edit hat nicht stattgefunden.

**Schicksal der acht Befunde vom 2026-11-27.** Kein Zieldatum (`:852`, jetzt `:843-888`): durch Entscheidung und acceptance-4 gelöst. Andere Umterminierer (`:929`): durch acceptance-5 gelöst; der dritte Aufrufer `:805` ist nicht eigens genannt. Pflege-Dashboard (`:1789`, jetzt `:1786-1853`, toter Parameter `:1822`): durch acceptance-1/-5 gelöst. G-010 (`REQ-005:128`, jetzt `:130`): durch acceptance-3 gelöst; bauen oder streichen bleibt offen. Gießplan-Aufgaben (`care_tasks.py:170`): entschieden (acceptance-8), ersetzt durch den Befund zu `watering_tasks.py:124`. `watering_service.py:496`: vom Agenten nicht erneut gelesen (nicht belegt). Ein Besitzer der Benachrichtigung (`:340-346`): gilt weiter. Scanner (`check_recurrence_boundary.py`): Hook berichtigt.

**acceptance-1 und der Sprintwert.** Nach dem Agenten trägt acceptance-1 den Sprintwert für Pflege-Erinnerungen: Kette HA → `observed` → Bilanz → Aufgabe, trockene Prognose, Dashboard und Benachrichtigung sind genannt. Einschränkungen: prüfbar nur, wenn F-28 und F-29 im selben Sprint landen; Run-Pflanzen mit Gießplan deckt erst acceptance-8.

**Vom Agenten nicht geprüft (nicht belegt).** `watering_service.py:496`, der Zonen-Service, `REQ-053:133/142`, der Volltext von ADR-008, die Doku-Inhalte, und ob im Frontend schon ein Pflege-Widget existiert.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-11-27
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: drift
      target: src/backend/app/domain/services/care_reminder_service.py:852
      resolution: revisit-after Betreiberentscheidung "Verschieben = Umterminieren (Stufe bleibt) oder neues Vorkommen (Stufe zurück)" + Edit acceptance-4
      evidence: "_retime_care_task rechnet das Datum selbst über _compute_care_reschedule (:1028-1038, Anker letzte Bestätigung); es gibt keinen Weg, ein Zieldatum aus der Bilanz zu übergeben. RecurrenceEngine.next_occurrence(rule, after) (recurrence_engine.py:77) kennt kein DTSTART-Reseed."
    - kind: drift
      target: src/backend/app/domain/services/care_reminder_service.py:929
      resolution: revisit-after Edit acceptance-5 (alle Umterminierer nennen)
      evidence: "redetermine_open_care_task (only_if_changed) und update_profile (:751) rechnen den Termin aus der Bestätigung neu und würden eine Verschiebung zurücksetzen; der Verschiebe-Zustand ist nirgends gespeichert (Task-Modell task.py:132-207 ohne Feld für Vermerk oder Ursprungstermin)."
    - kind: drift
      target: src/backend/app/domain/services/care_reminder_service.py:1789
      resolution: revisit-after Edit acceptance-1/-5
      evidence: "_dashboard_entries leitet due_date und urgency aus der letzten Bestätigung ab, unabhängig von der Aufgabe; eine umterminierte Aufgabe bleibt im Pflege-Dashboard fällig. Hier sitzt auch die wirkungslose Unterdrückung (:1784)."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:128
      resolution: revisit-after Edit acceptance-3
      evidence: "'Bei >5mm Regen in den nächsten 24h wird die Erinnerung unterdrückt' - im Care-Code gibt es keinen Prognose-Leser (Grep rain|precip|forecast in care_reminder_engine.py und care_reminder_service.py: nur der ET-Parameter). 'Bleibt unverändert' ist leer, der Test 'forecast rule unchanged' beweist nichts."
    - kind: drift
      target: src/backend/app/tasks/care_tasks.py:170
      resolution: "revisit-after Betreiberentscheidung \"Geltungsbereich: auch Gießplan-Aufgaben?\""
      evidence: "Pflanzen mit aktivem Gießplan bekommen keine Pflege-Gießaufgabe (plants_with_schedule :73); ihre Aufgaben erzeugt watering-generate-tasks-daily (tasks/__init__.py:501). Der Bedarf entsteht je Run (irrigation_tasks.py:100) - gerade Run-Pflanzen mit Gießplan erfasst F-30 nicht, Pflanzen ohne Run haben keinen Bedarf."
    - kind: prior-art
      target: src/backend/app/domain/services/watering_service.py:496
      resolution: proceed
      evidence: "_latest_irrigation_demand_ml löst Pflanze -> Run -> neuester Bedarf auf (get_runs_for_plant, get_latest_for_run) - die Vorlage für die Zuordnung Erinnerung <-> Bedarf."
    - kind: prior-art
      target: src/backend/app/domain/services/notification_propagation_service.py:340
      resolution: proceed
      evidence: "sync_care_notification baut data mit festen Schlüsseln (plant_key, reminder_type, task_key, due_date, action_url); ein Vermerk in der Benachrichtigung braucht eine Erweiterung dieses einen Besitzers (Grenze 3)."
    - kind: prior-art
      target: scripts/check_recurrence_boundary.py:1
      resolution: proceed
      evidence: "Der Scanner zu Gate (a) existiert (daneben check_notification_write_boundary.py, laut F-8 '0 offen'); der Test-Hook kann ihn nennen statt 'guard of F-10', das noch draft ist."
```

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen. Auslöser: acceptance-6 und -8 waren nach dem ersten Lauf geändert, die Auflösung des F-24-Befunds auf `proceed` gesetzt, der Wertsatz von Sprint 6 ist bestätigt, und F-29 ist geändert; nichts davon war geprüft. Die Feature-Spec hat der Agent diesmal gelesen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `3f4d5935f`.

**Verdikt des Agenten: ein Blocker.** Er folgt aus dem Kriterien-Vertrag („testable … without ambiguity“, `feature/en.md:64`), nicht aus dem Überschneidungs-Gate; das Gate (`feature/en.md:80`) ist erfüllt, beide Überschneidungen (F-8, F-24) tragen `proceed` mit Begründung. F-30 bleibt `ready` (die Feature-Spec kennt keinen Weg zurück nach `draft`), darf aber nicht starten, bevor der Blocker behoben ist. Kein Kriterium ist in diesem Change geändert.

**Blocker — das Zieldatum ist für den Normalfall nicht definiert (belegt).** „Erster Tag mit Bedarf“ (acceptance-1, -4, -8) leitet F-29 acceptance-12 aus Folgetagen mit Speicherstand ab. Für Orte im Rückfall (Kübel, Töpfe, Zelte, erdlose Orte, Orte ohne Kapazität) gilt die Tagesbilanz „wie heute“, und heute entsteht nur der Datensatz des laufenden Tages (`irrigation_tasks.py:155`); ob der Rückfall Folgetage bekommt, sagt F-29 nicht. Der Rückfall ist der Normalfall: Ohne Hochbeet mit Substrat × Volumen oder einen von der Leitung gesetzten Standardwert landet jeder Ort dort. Auch mit Speicher fehlt die Regel für den Fall, dass kein Tag im Dreitage-Horizont Bedarf zeigt. acceptance-1 ist damit nur beweisbar, wenn der Nachweis einen Ort mit Speicher und einen Bedarfstag im Horizont wählt. Nötig ist eine Regel in F-29 acceptance-12 (Folgetage auch im Rückfall) oder hier (Zieldatum im Rückfall und außerhalb des Horizonts).

**acceptance-1 trägt den bestätigten Wertsatz dem Wortlaut nach (belegt).** Alle fünf Satzteile stehen im Kriterium: gebundener Regenmesser; Regen, der den Bedarf deckt; nicht fällig in Aufgabenliste und Pflege-Dashboard; trotz trockener Prognose; Vermerk mit Menge und Quelle. Der gestrichene Halbsatz zum Zurückholen fehlt zu Recht (acceptance-2).

**Weitere Einschränkungen von acceptance-1, nicht blockierend (belegt).** Bedarf entsteht nur je Run (`irrigation_tasks.py:95-101`): Pflanzen ohne Run werden nie verschoben, und unter Glas und auf dem Balkon zählt Regen nicht. Die Benachrichtigung braucht eine vorhandene Zeile; ein Hintergrundlauf ohne Nutzer legt keine an (`notification_propagation_service.py:383-384`). Ob eine bestehende Verschiebung nachgeführt wird, wenn ein späterer Lauf die Bilanz ändert, steht in keinem Kriterium. Der Versand fälliger Pflegeaufgaben läuft um 06:05 UTC (`tasks/__init__.py:613-616`); regnet es danach, ist der Nutzer für den Tag schon erinnert worden. Runs mit Gießplan deckt nur acceptance-8, nicht der Verifizierer.

**Nacharbeit an Kriterien, in diesem Change nicht eingearbeitet.**

1. **acceptance-8, Mehrkanal-Runs.** Belegt: Runs mit Abgabekanälen bekommen je Kanal eine Aufgabe (`watering_tasks.py:74-108`); das Kriterium nennt nur die Ein-Aufgaben-Form. Die Aufgaben sind Düngegaben (`FEEDING`); ob Regen eine Düngegabe verschieben soll, entscheidet das Kriterium nicht.
2. **acceptance-6, REQ-037.** Belegt: `:402` (Badge auf einer Pflege-Dashboard-Seite, die es nicht gibt), `:441`, `:463` und `:510` beschreiben weiter das Unterdrücken; weder dieses Kriterium noch F-31 acceptance-6 decken sie.
3. **acceptance-1/-2, Oberfläche.** Belegt: Einziger Leser des Pflege-Dashboard-Endpunkts ist die Aufgabenliste (`TaskQueuePage.tsx:686-723`); seit dem Wegfall der F-24-Klausel nennt kein Kriterium, wo der Nutzer den Vermerk sieht und wo er zurückholt.

**Berichtigungen der Notizen des ersten Laufs.** F-8 ist `draft` mit offenem acceptance-4, nicht `done`; die Begründung der Überschneidung bleibt: F-30 schränkt die Regel aus F-8 nur für regenverschobene Aufgaben ein. Überholt sind neben den zwei dort genannten Absätzen auch „Overlap with F-24 … same payload (acceptance-6)“ und „acceptance-6 refers to F-24“ in den älteren Abschnitten. Die Zeilenangaben im Absatz „Inert suppression“ sind alt (jetzt `care_reminder_service.py:1822`, `care_tasks.py:200-203`, Engine `:657-664`).

**Weitere Belege.** acceptance-9 ist nur erfüllbar, wenn die Verschiebung vom Ende der Bedarfsberechnung ausgelöst wird; sie läuft dann auch nach dem täglichen Lauf, und der offene Punkt „Sicherheitsnetz“ beantwortet sich damit. acceptance-7: Die übersprungene Zonen-Runde fasst keine Aufgabe an (`irrigation_zone_service.py:691-695`), kein Widerspruch. acceptance-5: „Geändertes Pflegeprofil hebt eine Verschiebung nicht auf“ schränkt #622 ein und ist eine Festlegung der Planung, keine Betreiberentscheidung; ob das Schließen der Aufgabe in der Ruhezeit (`care_reminder_service.py:940-943`) eine Verschiebung aufheben darf, sagt das Kriterium nicht.

**Schicksal der neun Befunde des ersten Laufs.** (1) F-8: gilt weiter, Status berichtigt. (2) F-24: gilt weiter, abgeschwächt; `proceed` ist jetzt durch einen Lauf gedeckt. (3) `watering_tasks.py:124`: erledigt, jetzt `proceed`; neu daneben die Mehrkanal-Runs. (4) bis (7) Vorlagen im Code: unverändert, (7) ergänzt um den Guard-Test. (8) REQ-037 `:481`: erledigt für die genannten Stellen; Rest siehe Nacharbeit 2. (9) Eigene Notizen: gilt, ergänzt.

**Vom Agenten nicht geprüft (nicht belegt).** `care_reminder_service.py` außerhalb der genannten Bereiche (auch `confirm_reminder`); `NotificationService.send_care_notifications`; REQ-053, REQ-030; REQ-022, ADR-008 und REQ-037 nur in Ausschnitten; das agrarbiologische Review, Issue #3002; Nutzerdoku und i18n; F-28 ab `:110`, F-31 ab `:150`.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "F-8 acceptance-4 (unify-notification-propagation.md:56) verlangt, dass eine Engine-Neubestimmung die offene Aufgabe sofort umterminiert; F-30 acceptance-5 verlangt, dass redetermine_open_care_task (care_reminder_service.py:890-953) eine Verschiebung stehen lässt. Begründung in den Consistency notes."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 ist draft, R-21, sprint null (actionable-care-widgets.md:4-6); sein acceptance-2 (:67) kennt nur Bestätigen/Verschieben. Die Klausel 'Vermerk und Zurückholen im Pflege-Widget (F-24)' war in Sprint 6 nicht erfüllbar. Im selben Change aus acceptance-6 genommen."
    - kind: drift
      target: src/backend/app/tasks/watering_tasks.py:124
      resolution: revisit-after Edit acceptance-8 (je Run, Zieltag, Benachrichtigungsweg)
      evidence: "Gießplan-Aufgaben entstehen je Run und Tag (Name watering:{run}:{datum}, Dedup über den Namen :82-83/:124-125); eine umterminierte Aufgabe behält den alten Namen, am Zieltag legte der Erzeuger eine zweite an. escalate_overdue liest nur überfällige Gieß-Erinnerungen (notification_engine.py:327). Im selben Change nachgezogen."
    - kind: prior-art
      target: src/backend/app/domain/services/notification_propagation_service.py:359
      resolution: proceed
      evidence: "Eskalationszeilen werden nur bei new_occurrence erledigt (:360-363), gekoppelt an _reset_escalation (:374-375). acceptance-4 braucht einen dritten Modus in diesem einen Besitzer."
    - kind: prior-art
      target: src/backend/app/domain/services/care_reminder_service.py:873
      resolution: proceed
      evidence: "_retime_care_task rechnet das Datum selbst, ohne Zieldatum-Parameter; Task (task.py:132-217) hat kein Feld für Vermerk, Ursprungstermin, Messtag. Von acceptance-4 und den Risiken gedeckt."
    - kind: prior-art
      target: scripts/check_recurrence_boundary.py:25
      resolution: proceed
      evidence: "Der Scanner zählt nur literale timedelta-Verschiebungen (:25-42); ein Zieldatum aus der Bilanz zählt er nie. 'Scanner green' beweist nichts, der Beleg ist der Service-Test. Hook im selben Change berichtigt."
    - kind: prior-art
      target: src/backend/app/tasks/weather_tasks.py:150
      resolution: proceed
      evidence: "_dispatch_followups (:150-166) kettet compute_irrigation_demand an; der Guard TENANT_WRITING_CHAINED_TASKS (:155-157) muss die neue Task kennen. Offen in acceptance-9: Verschiebung auch nach dem täglichen Sicherheitsnetz (tasks/__init__.py:770-772)."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:481
      resolution: proceed
      evidence: "acceptance-6 nannte nur §3.3 (:383) und §3.4 (:393, :397); das Szenario :481 ('wird unterdrückt') bliebe stehen. Im selben Change aufgenommen. G-010 steht in REQ-005 an :101, :130, :1946, :2053-2060."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:97
      resolution: proceed
      evidence: "Ältere Notizen (Prognoseregel 'stays as specified'; F-7-Reseed als Vertrag) widersprechen acceptance-3/-4; in diesem Abschnitt als überholt gekennzeichnet."
```

## Risks

- Nutzt die vorhandene Terminierung der Pflege-Erinnerungen (REQ-022) innerhalb der Grenzen von ADR-008; der Verschiebe-Zustand (Vermerk, ursprünglicher Termin, Messtag) braucht einen Platz an der Aufgabe, den es heute nicht gibt.
- Mit den Gießplan-Aufgaben der Runs verschiebt F-30 einen zweiten Aufgaben-Erzeuger; der Umfang reicht über die Pflege-Erinnerungen hinaus.

## References

- Issue #3002, roadmap item R-27, REQ-037 §3.4, REQ-022 §0, REQ-005 G-010
- `project/requirements/measured-rain-soil-water-balance.md` (R6, R7)
- Depends on F-28 (measured rain) and F-29 (demand threshold, look-ahead) — recorded by the consistency re-run 2026-11-27

## Betreiberentscheidungen 2026-11-27

- ADR-008 ist keine Vorbedingung.
- Die Datenfrische von 6 Stunden ist fest.

## Offene Betreiberentscheidungen (Re-run 2026-11-27)

_Entschieden am 2026-11-27 abends; siehe „Betreiberentscheidungen 2026-11-27 (abends)“ am Ende dieser Datei. Der Text unten bleibt als Stand vor der Entscheidung stehen._

F-30 ist auf beide Entscheidungen blockiert.

- **(1) Verschieben = dieselbe Aufgabe umterminieren oder ein neues Vorkommen?** Heute gibt es beide Wege, aber keinen, der ein Zieldatum aus der Bilanz annimmt (`care_reminder_service.py:852`, `:1028-1038`); ein Verschiebe-Zustand wird nirgends gespeichert (`task.py:132-207`).
  - **Umterminieren (Stufe bleibt; `_retime_care_task :822`, `sync_care_notification(reset_read=False)` `notification_propagation_service.py:294`):** Passt zu acceptance-2 (dieselbe Aufgabe, Ursprungstermin wiederherstellbar); bereits gesendete Eskalationsstufen werden nicht wiederholt (`:324-329`), nach der nächsten Trockenphase kommt die HIGH-Stufe also nicht erneut.
  - **Neues Vorkommen (Stufe zurück; `_close_care_task_without_care :943`, `_reset_escalation :375`):** Die Eskalation beginnt neu; ohne neuen Anker wäre das Vorkommen sofort wieder fällig (`:2168-2180`), und eine Regen-„Bestätigung“ als Anker flösse ins adaptive Lernen (`:953-957`).
  - **Dazu: Was geschieht mit bereits gesendeten „Überfällig“-Zeilen?** Beim Umterminieren bleiben sie heute sichtbar, obwohl der Regen den Bedarf gedeckt hat (erledigt werden sie nur bei `new_occurrence`, `:360-363`). Entweder so lassen oder sie erledigen, ohne die Stufe zurückzusetzen (Erweiterung von `sync_care_notification`).
- **(2) Geltungsbereich: nur Pflege-Erinnerungen oder auch Gießplan-Aufgaben der Runs?** Heute bekommen Pflanzen mit aktivem Gießplan keine Pflege-Gießaufgabe (`care_tasks.py:73`, `:170`); ihre Aufgaben erzeugt `watering-generate-tasks-daily` (`tasks/__init__.py:501`). Der Bedarf entsteht je Run (`irrigation_tasks.py:100`).
  - **Nur Pflege-Erinnerungen:** Gerade Run-Pflanzen mit Gießplan erfasst F-30 nicht, und Pflanzen ohne Run haben keinen Bedarf — die Verschiebung träfe kaum eine Aufgabe.
  - **Auch Gießplan-Aufgaben:** F-30 muss einen zweiten Aufgaben-Erzeuger verschieben; der Umfang wächst über die Pflege-Erinnerungen (REQ-022) hinaus.

## Betreiberentscheidungen 2026-11-27 (abends)

Aus dem Kommentar des Betreibers in Issue #3002:

- **Dieselbe Aufgabe wird umterminiert** (kein neues Vorkommen); die Eskalationsstufe bleibt (acceptance-4).
- **Bereits gesendete Überfällig-Hinweise werden erledigt, ohne die Stufe zurückzusetzen** (acceptance-4).
- **Gießplan-Aufgaben der Runs gehören dazu** (acceptance-8).

## Offene Punkte (Stand 2026-12-10)

Stand nach dem zweiten Konsistenzlauf vom 2026-12-10: **F-30 darf nicht starten, bevor der Blocker „Zieldatum“ behoben ist.** Es setzt F-28 und F-29 voraus.

- **Zieldatum ohne Speicher und ohne Bedarfstag im Horizont — blockiert den Start.** Wohin wird verschoben, wenn der Ort im Rückfall steht (kein Speicher, heute keine Folgetage) oder wenn in den drei Tagen der Vorausrechnung kein Tag Bedarf zeigt? Zu regeln in F-29 acceptance-12 oder hier in acceptance-1/-4; danach erneuter Konsistenzlauf. Ob das eine Frage an den Betreiber ist (etwa „Ende des Horizonts“ gegen „ursprünglicher Rhythmus“) oder Entwurfsarbeit, ist nicht entschieden.
- **Nacharbeit an Kriterien aus demselben Lauf, vor dem Start nachzuziehen.** acceptance-8: Mehrkanal-Runs nennen oder ausnehmen, und ob Regen eine Düngegabe verschiebt. acceptance-6: REQ-037 `:402`, `:441`, `:463`, `:510` aufnehmen. acceptance-1/-2: die Oberfläche nennen, an der der Nutzer den Vermerk sieht und zurückholt (heute liest nur die Aufgabenliste den Endpunkt).
- **Nachführen einer bestehenden Verschiebung.** Was geschieht, wenn ein späterer Lauf die Bilanz ändert (Messwert veraltet, weiterer Regen), sagt kein Kriterium.

- **G-010 (acceptance-3).** REQ-005 G-010 beschreibt eine Unterdrückung nach Prognose, die im Code nicht existiert. Diese Datei kennzeichnet sie als nicht umgesetzt und baut sie nicht. Ob sie gebaut oder gestrichen werden soll, ist nicht entschieden.
- **Pflege-Widget (F-24).** Vermerk und Zurückholen im Pflege-Widget standen bis zum 2026-12-10 in acceptance-6. F-24 ist `draft` und keinem Sprint zugeordnet; die Klausel ist deshalb aus F-30 genommen und gehört in F-24, sobald es geplant wird.
- **Tägliches Sicherheitsnetz (acceptance-9).** Ob die Verschiebung auch nach dem täglichen Lauf der Bedarfsberechnung (`tasks/__init__.py:770-772`) läuft, sagt das Kriterium nicht.
- **Umfang.** Neun Kriterien über zwei Aufgaben-Erzeuger; eine Teilung in „Pflege-Erinnerungen“ und „Gießplan-Aufgaben“ ist möglich.
