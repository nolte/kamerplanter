---
id: F-30
title: Gießerinnerung nach gemessenem Regen verschieben
status: done
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: 2026-12-26
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-8
    resolution: proceed
    evidence: F-8 draft, sprint null, acceptance-4 offen (unify-notification-propagation.md:4-6, :56); F-30 acceptance-5 nimmt verschobene Aufgaben von der Engine-Neubestimmung aus; acceptance-4 führt das Zieldatum nur über die Bedarfsberechnung nach.
    rationale: 'F-30 hebt F-8 acceptance-4 nicht auf, sondern nimmt eine Klasse aus: Aufgaben, die mangels Bedarf verschoben sind. Das Nachführen ist kein zweiter Engine-Pfad, weil es über denselben NotificationPropagationService läuft. Zusammenlegen wäre schlechter: F-8 ist ohne Sprint und gehört zu R-15.'
  - kind: overlap
    target: F-24
    resolution: proceed
    evidence: F-24 draft, R-21, sprint null (actionable-care-widgets.md:4-6), acceptance-2 (:67); F-30 acceptance-1/-2 nennen nur die Aufgabenliste.
    rationale: Geteilt wird nur der Pflege-Dashboard-Endpunkt. F-30 baut keine Widget-Oberfläche; Vermerk und Zurückholen im Widget sind als Auftrag an F-24 vermerkt.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: 'Zwei gemeinsame Zeilen in REQ-037 v1.4: :503 (Autorisierung) und :549 (DoD); F-30 ändert in :549 ''06:40 UTC'', F-31 die Standorttypen.'
    rationale: Verschiedene Klauseln derselben Zeilen, kein doppelter Inhalt. Die serielle Reihenfolge F-31 vor F-30 fängt den Textkonflikt auf; F-30 liest seine Anker nach dem F-31-Merge neu ab.
  - kind: prior-art
    target: project/features/soil-water-balance.md (acceptance-12)
    resolution: proceed
    evidence: F-29 acceptance-12 sagt den aufrufbaren Rechenschritt zu und nennt F-30 acceptance-3/-4; F-28 acceptance-8 überlässt die Kette samt Zeitgrenze F-30 acceptance-9.
  - kind: drift
    target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md
    resolution: proceed
    evidence: 'Erledigt: fünfte Runde, ''Out of scope'' (Gießpause nach Prognose, drei Grenzen) und Risiko stehen in der Sprint-Datei; kein Widerspruch mehr zu acceptance-3.'
  - kind: drift
    target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:423
    resolution: proceed
    evidence: Alle Anker des Hooks zu acceptance-6 treffen in v1.4 zu; der Aufruf apply_irrigation_demand() steht in :423, der Hook nennt die Kommentarzeile :422.
  - kind: drift
    target: src/backend/app/domain/engines/care_reminder_engine.py:764
    resolution: revisit-after Edit acceptance-4 und Hook (wie die Bestätigung einer verschobenen Aufgabe aus der Lern-Historie fällt, nicht nur aus dem Schreibvorgang)
    evidence: apply_adaptive_learning bildet die Intervalle aus den Abständen aufeinanderfolgender CONFIRMED-Bestätigungen (:764-778); der Hook prüft nur 'no ADAPTIVE_* write'. Das vom Regen gestreckte Intervall bleibt in der Historie und geht in die nächsten Bestätigungen ein.
  - kind: drift
    target: project/features/soil-water-balance.md (acceptance-4, -12)
    resolution: revisit-after Edit F-30 acceptance-3 oder F-29 acceptance-4/-12 (wer die Tagesbilanz des Rückfalls ohne Prognoseregen rechnet)
    evidence: '''Ohne Speicher (Rückfall) gelten dieselben zwei Tage''; der aufrufbare Schritt aus F-29 acceptance-12 gilt nur für Orte mit Speicher.'
  - kind: drift
    target: project/features/rain-deferred-watering-reminder.md (acceptance-3)
    resolution: revisit-after Edit acceptance-3 (Anfangsstand, wenn die Bilanz für den Tag vor dem Vortag keinen Speicherstand führt)
    evidence: '''Speicherstand zu Beginn des Vortags'' setzt den Endstand des Tages davor voraus; eine Regel für den ersten Tag, einen neuen Ort oder eine Lücke fand der Lauf in F-29 nicht.'
  - kind: drift
    target: project/features/rain-deferred-watering-reminder.md (acceptance-4)
    resolution: revisit-after Edit acceptance-4 (Vorziehen am selben Tag, wenn der Messwert des laufenden Tages älter als 6 Stunden wird)
    evidence: Fällt ein späterer Lauf desselben Tages ohne frischen Messwert an, zählte der Morgenregen mit 0 mm und die verschobene Aufgabe stünde wieder als fällig in der Liste; acceptance-1 sagt 'nicht mehr fällig' ohne Zeitbezug. Nach dem Lauf als Festlegung der Planung in acceptance-4 nachgetragen (nicht geprüft).
---

## Description

Hat es nachweislich geregnet, obwohl die Prognose trocken war, erinnert
Kamerplanter heute trotzdem ans Gießen. Eine Unterdrückung bei gedecktem Bedarf
ist zwar angelegt, bekommt aber nie Daten und wirkt deshalb nicht.

Nach dieser Änderung verschiebt Kamerplanter eine offene Gießaufgabe auf den
ersten Tag, an dem die Bodenwasser-Bilanz (F-29) wieder Bedarf zeigt, sobald
die Bilanz keinen Bedarf zeigt – etwa weil der Regenmesser (F-28) Regen
gemessen hat, der ihn deckt. Bloß vorhergesagter Regen verschiebt nie: Für
die Verschiebung zählt die Prognose nicht mit. Führt der Ort
keinen Speicher oder liegt in der Vorausrechnung kein Tag mit Bedarf, wandert
die Aufgabe auf morgen und wird täglich mit der neuen Tagesbilanz neu
bewertet. Verschoben wird
dieselbe Aufgabe: Sie bekommt das neue Datum, behält ihre Eskalationsstufe, und
bereits gesendete Überfällig-Hinweise werden erledigt. Das gilt für
Pflege-Erinnerungen und für die reinen Gießaufgaben aus dem Gießplan der Runs;
eine Aufgabe mit Düngegabe verschiebt der Regen nicht. Die Aufgabe trägt
einen Vermerk – Regenmenge und Messtag, wenn gemessener Regen beigetragen hat,
sonst „Boden noch ausreichend feucht“ –, und der Nutzer kann sie in der
Aufgabenliste zurückholen. Die Verschiebung läuft im Anschluss an Wetterabruf
und Bedarfsberechnung; am Morgen ist der Versand der fälligen Aufgaben hinter
sie gekettet.
Regen, der erst nach diesem Versand fällt, ändert die Erinnerung des Tages
nicht mehr; das ist eine bekannte Grenze.

## Acceptance criteria

- [x] **acceptance-1** Meldet der gebundene Regenmesser bis zum morgendlichen Versand der fälligen Pflegeaufgaben Regen, der den Bedarf deckt, obwohl die Prognose für den Tag keinen Regen nannte, ist die offene Gießaufgabe der betroffenen Pflanzen verschoben (Zieldatum nach acceptance-4): Sie ist in der Aufgabenliste und im Pflege-Dashboard nicht mehr fällig, für diesen Tag wird keine Erinnerung versendet, ihre Benachrichtigung trägt das neue Datum, und ihr Vermerk in der Aufgabenliste nennt Regenmenge und Messtag (z. B. „verschoben: 12 mm Regen am 14.06., Regenmesser“). Das gilt für Orte mit Speicher und für Orte im Rückfall auf die Tagesbilanz; im Rückfall zählen dabei die Summe des Vortags („Regen gestern“) und der bis zum Versand gemessene Regen des laufenden Tages zusammen (F-29 acceptance-4), sodass auch Regen vom Vorabend verschiebt. Nachgewiesen ist das über die ganze Kette: vom Messwert aus Home Assistant über den `observed`-Datensatz (F-28) und die Bilanz (F-29) bis zur Aufgabe.
- [x] **acceptance-2** Der Nutzer kann eine verschobene Aufgabe in der Aufgabenliste zurückholen; sie ist danach wieder zum ursprünglichen Termin fällig und wird am Tag des Zurückholens nicht erneut verschoben, auch wenn die Bilanz weiter keinen Bedarf zeigt. Der ursprüngliche Termin bleibt auch über mehrere Verschiebungen in Folge derselbe.
- [x] **acceptance-3** Verschoben wird nur, wenn die Bilanz für die Aufgabe auch ohne vorhergesagten Regen keinen Bedarf zeigt: Die Entscheidung setzt auf dem Speicherstand zu Beginn des Vortags auf, wie die Bilanz ihn führt, und rechnet Vortag, laufenden Tag und Folgetage neu (Rechenschritt aus F-29 acceptance-12); dabei zählt jeder Regen, der nicht gemessen ist, mit 0 mm, gemessener, angerechneter Regen (des Vortags oder des laufenden Tages) und bestätigtes Gießen zählen, wie die Bilanz sie führt. Ein Tag vor dem Vortag, den die Bilanz ohne Messwert mit der Prognose gefüllt hat, bleibt im Speicherstand enthalten (benannte Grenze). Ohne Speicher (Rückfall) gelten dieselben zwei Tage. Bloß vorhergesagter Regen löst damit nie eine Verschiebung aus und verlängert keine: Zeigt die Bilanz nur deshalb keinen Bedarf, weil sie für einen Tag ohne Messwert die Prognose einrechnet, bleibt die Aufgabe fällig. Die Bilanz selbst (F-29) und ihre Anzeige (F-31) rechnen die Prognose weiter ein, wo kein Messwert vorliegt. Der Vermerk nennt Regenmenge und Messtag nur, wenn gemessener, angerechneter Regen zur Deckung beigetragen hat; sonst lautet er „Boden noch ausreichend feucht“. Eine eigene Prognoseregel baut F-30 nicht: Die Regel aus REQ-005 (Gieß-Erinnerung bei mehr als 5 mm vorhergesagtem Regen unterdrücken oder verschieben; mit dem Review-Befund G-010 eingeführt) ist dort gestrichen, ebenso der Hinweis „Es regnet — Gießen wahrscheinlich nicht nötig“ aus Szenario 9; an seine Stelle tritt der Vermerk der Verschiebung.
- [x] **acceptance-4** Die Verschiebung terminiert dieselbe Aufgabe um und legt kein neues Vorkommen an: Die Eskalationsstufe bleibt, bereits gesendete Überfällig-Hinweise werden erledigt, ohne die Stufe zurückzusetzen. Das Zieldatum ist der erste Tag der Vorausrechnung, an dem die Bilanz ohne vorhergesagten Regen (acceptance-3) wieder Bedarf zeigt (Rechenkern aus F-29 acceptance-12). Führt der Ort keinen Speicher (Rückfall auf die Tagesbilanz) oder liegt im Dreitage-Horizont kein Tag mit Bedarf, ist das Zieldatum morgen; die Aufgabe wird dann täglich mit der neuen Tagesbilanz neu bewertet und nur erneut um einen Tag verschoben, wenn die neue Tagesbilanz weiter keinen Bedarf zeigt, sonst ist sie fällig. Jede Bedarfsberechnung bestimmt das Zieldatum einer verschobenen Aufgabe neu: Zeigt ein späterer Lauf früher Bedarf, wird sie vorgezogen, nie vor ihr ursprüngliches Fälligkeitsdatum. Ein Messwert, der am laufenden Tag angerechnet wurde, bleibt für die Verschiebung dieses Tages gültig, auch wenn er bei einem späteren Lauf älter als 6 Stunden ist. Benachrichtigt wird nur über `NotificationPropagationService`; die Verschiebung ist nicht auf 7 Tage begrenzt und fließt nicht ins adaptive Lernen ein, ebenso wenig die spätere Bestätigung einer verschobenen Aufgabe (ADR-008, REQ-022 §0).
- [x] **acceptance-5** Kein zweiter Pfad entscheidet über dieselbe Aufgabe: Die bisher wirkungslose Unterdrückung im Pflege-Dashboard ist durch die Verschiebung ersetzt; eine Neuberechnung des Termins aus anderem Anlass (geändertes Pflegeprofil, Neubestimmung der offenen Aufgabe) hebt eine Verschiebung nicht auf, und das Pflege-Dashboard zeigt eine verschobene Aufgabe nicht als fällig.
- [x] **acceptance-6** REQ-037 beschreibt Verschieben statt Unterdrücken und die Regel für das Zieldatum (§3.4, die Zeile zum Pflege-Dashboard in §4, die Zeile zu REQ-022 in §6, der Abschnitt „Autorisierung“, das Szenario in §7 und die Definition of Done) sowie die morgendliche Kette aus Lesen, Bedarfsberechnung, Verschiebung und Versand mit ihrer Zeitgrenze (Zeitplan in §3.3 und Definition of Done, bisher „täglich um 06:40“), und der Verweis in §3.3 auf eine nicht vorhandene Funktion ist berichtigt; Beschriftungen (DE + EN) und Nutzerdoku beschreiben Verschieben und Zurückholen.
- [x] **acceptance-7** Eine wegen Regen übersprungene Zonen-Runde (GP-FR-117) und eine verschobene Beet-Erinnerung widersprechen sich nicht: Die verschobene Erinnerung bleibt verschoben, die Runde bleibt dokumentiert.
- [x] **acceptance-8** Auch die reine Gießaufgabe aus dem Gießplan eines Runs wird verschoben und kann zurückgeholt werden: Zeigt die Bilanz keinen Bedarf (acceptance-3), hat der Run bis zum Zieldatum (acceptance-4) keine fällige reine Gießaufgabe, und am Zieltag steht die verschobene Aufgabe allein, ohne eine zweite daneben. Rein ist eine Gießplan-Aufgabe nur, wenn der Nährstoffplan des Runs für sie keine Düngegabe vorsieht, abgeleitet aus bestehenden Angaben des Plans: Eine Kanal-Aufgabe (`watering:{run}:{channel}:{date}`) ist rein, wenn der Kanal mit dieser `channel_id` in jedem Phaseneintrag des Plans, der ihn führt, keine `fertilizer_dosages` trägt, kein `target_ec_ms` über 0 und nicht die Ausbringart `top_dress` oder `foliar`, und wenn kein solcher Eintrag zugleich ein wirksames EC-Ziel über 0 und ein `target_calcium_ppm` oder `target_magnesium_ppm` über 0 trägt, weil die Dosierung dem Kanal dann automatisch CalMag zusetzt (Betreiberentscheidung 2026-12-26: Ein Kanal mit CalMag oder einem anderen Zusatz ist keine reine Wassergabe und läuft wie geplant); eine Aufgabe des Ein-Aufgaben-Pfads (`watering:{run}:{date}`) ist rein, wenn kein Phaseneintrag des Plans ein `npk_ratio` ungleich (0, 0, 0), ein `target_ec_ms` oder ein `reference_ec_ms` über 0 trägt. Im Zweifel gilt eine Aufgabe als Düngegabe. Die Kategorie der Aufgabe entscheidet nicht: Der Erzeuger kennzeichnet heute jede Gießplan-Aufgabe als `FEEDING`. Eine Aufgabe mit Düngegabe wird nicht verschoben und bleibt fällig; sie trägt höchstens einen Hinweis (nicht verlangt). Bei Runs mit mehreren Abgabekanälen fällt die Entscheidung je Aufgabe, also je Kanal: Der Kanal mit reiner Wassergabe wird verschoben, der mit Düngegabe nicht. Diese Aufgaben kennen keine Eskalationsstufe; der Teil von acceptance-4 dazu gilt für sie nicht.
- [x] **acceptance-9** Die Verschiebung läuft im Anschluss an jede Bedarfsberechnung, auch an die des täglichen Sicherheitsnetzes, und nicht erst im täglichen Pflege-Lauf; nach einem von Hand gestarteten Wetterabruf (F-13) ist sie sichtbar, ohne dass der Nutzer auf den nächsten Tag wartet. Am Morgen startet ein eigener Lauf die Kette Lesen der Messwerte (F-28 acceptance-8) → Bedarfsberechnung → Verschiebung → Versand der fälligen Pflegeaufgaben → Tagesübersicht; ihr Start hängt nicht davon ab, ob ein Wetterabruf fällig ist. Der Versand beginnt, wenn die Verschiebung abgeschlossen ist, und verlässt sich nicht auf einen Abstand zwischen Uhrzeiten; die Tagesübersicht läuft nach dem Versand und nennt eine am selben Morgen verschobene Aufgabe nicht als fällig. Endet die Kette nicht innerhalb einer festen Zeitgrenze oder schlägt ein Glied fehl, wird trotzdem versendet (Sicherheitsnetz); die Erinnerungen gehen dann unverschoben hinaus. Je Morgen gibt es genau einen Versand und genau eine Tagesübersicht, auch wenn die Kette nach der Zeitgrenze noch endet. In einer Installation ohne Wetterabruf oder ohne Bedarfsberechnung (eines von beiden abgeschaltet) gibt es keine Kette: Versand und Tagesübersicht laufen dort zu den bisherigen Zeiten. Regen nach dem Versand ändert die bereits versendete Erinnerung des Tages nicht.

## Test hooks

- **acceptance-1** — integration test across F-28 to F-30: stubbed HA client reading → `observed` record → balance → retimed task whose `care.watering` notification carries the new date and which is no longer due in the care dashboard although the forecast said 0 mm; run once for a location with a store (target = first demand day), once for a location in the fallback with rain in today's sum and once in the fallback with rain only in "rain yesterday" (target = tomorrow); the annotation names amount and measurement day; no `care.watering` dispatch for the deferred task on that morning; E2E on the task list (annotation visible) — pending
- **acceptance-2** — service + vitest on the task list (`TaskQueuePage`): restore to the stored original date, no re-deferral on the day of the restore although the balance still shows no demand; the original date survives two deferrals in a row — pending
- **acceptance-3** — service tests: deferral for measured rain today, for measured rain of a completed day with 0 mm today, and for confirmed watering; no deferral when only forecast rain (today, a following day, or yesterday without a measurement) removes the demand; the computation starts from the store level at the start of yesterday and an earlier forecast-filled day stays in that level (pinned limit); measured 2 mm plus a forecast that would cover the rest → not deferred; annotation with amount and measurement day only when credited measured rain contributed, otherwise "Boden noch ausreichend feucht"; no separate >5 mm forecast rule in code; spec diff of REQ-005 (the forecast rule struck at `:101`, `:130`, `:1946` and scenario 9 `:2053-2063` including its hint `:2060-2062`, with what serves only that rule: the task `adjust_watering_reminders` `:126` and the dependency sentence `:1898`; "G-010" is a review tag for the whole weather integration and stays); the e2e case `spec/e2e-testcases/TC-REQ-005.md` TC-REQ-005-043 (`:1162-1183`, the struck hint) is retired or rewritten; REQ-041 `:277`, `:317` (the task name) follow — pending
- **acceptance-4** — service tests: same task key before and after, escalation level unchanged, sent overdue rows settled without a level reset, target date = first demand day of the look-ahead computed without forecast rain (a wet forecast for tomorrow does not push the target out); tomorrow for a location without a store and when no day within the horizon shows demand; next-day re-evaluation (balance still without demand → one more day, otherwise due); a task deferred to day+3 is pulled forward when a later run shows demand on day+1, never before its original due date; no ADAPTIVE_* write on deferral nor on confirming a deferred task (`care_reminder_service.py:1255-1257`) (the proof is the service test; `scripts/check_recurrence_boundary.py` counts literal timedelta shifts on due/next names — the "tomorrow" target either goes through the `RecurrenceEngine` or carries the justification the scanner requires at the site) — pending
- **acceptance-5** — service tests: `redetermine_open_care_task` and `update_profile` keep a deferral; `_dashboard_entries` does not list a deferred task as due; guard/test that the engine's suppression input is removed or fed by the deferral only — pending
- **acceptance-6** — spec diff (REQ-037 v1.4: §3.3 `:378`, `:422`, `:427`; §3.4 `:429-437` including the REQ-005 reference at `:437`; `:442`; `:481`; `:503`; scenario 3 at `:518-521`; `:549`, `:550`) + i18n completeness + `mkdocs build --strict` — pending
- **acceptance-7** — service test combining a skipped zone round and a deferred bed reminder — pending
- **acceptance-8** — service tests on a run with an active watering plan (`watering_tasks.py`, task names `watering:{run}:{date}` and `watering:{run}:{channel}:{date}`): a water-only task is deferred, restored, not regenerated for the deferred period, and no second task stands on the target day; the mark is derived from the plan, not from the task category (every generated task is `TaskCategory.FEEDING`, `watering_tasks.py:100`, `:136`): channel without `fertilizer_dosages` (`nutrient_plan.py:85`), without `target_ec_ms` (`:83`) and not `top_dress`/`foliar` (`:79`, `:37-40`) in every phase entry that carries the channel id, and no such entry with both an effective EC target above 0 and a calcium or magnesium target (automatic CalMag, `dosage_calculation_engine.py`) → water-only; a channel the engine gives CalMag → not deferred; the same channel id with a dose in one other phase entry → not deferred; single-task path: no phase entry with a non-zero `npk_ratio` (`:100`), `target_ec_ms` (`:128`) or `reference_ec_ms` (`:129`) → water-only, otherwise not deferred; a multi-channel run with one water-only and one fertiliser channel defers only the water-only task — `tests/integration/test_rain_deferral_chain.py::TestWateringPlanTasks`, `tests/unit/domain/services/test_watering_deferral_plan_tasks.py`, `tests/unit/domain/engines/test_watering_task_purity.py`, `TestDeferredTask` in `tests/unit/tasks/test_watering_tasks.py`, `TaskQueueDeferral.test.tsx`
- **acceptance-9** — task-chain test: fetch → `compute_irrigation_demand` → deferral dispatched; manual fetch triggers the same chain; the daily safety-net run of `compute_irrigation_demand` dispatches it too; morning-chain test: read (F-28 acceptance-8) → demand → deferral → `notifications.dispatch_due_care` → `notifications.send_daily_summary`, started by its own beat also when the weather fetch answers `not_due` (`weather_tasks.py:68-76`); the dispatch starts only after the deferral has finished (no reliance on beat slots; today 06:05 UTC for the dispatch and 06:30 UTC for the summary, `tasks/__init__.py:616-618`, `:624-627`, and 06:40 UTC for the safety net, `:773-777`); the summary does not list a task deferred that morning; a hanging or failing link → dispatch and summary still run once the time limit has passed, reminders undeferred; a chain that ends after the time limit does not dispatch a second time (exactly one dispatch and one summary per morning); with `weather_enabled` or `irrigation_demand_enabled` off the two beats run at today's times; the guards for chained tenant-writing tasks follow (`tenant_gate.py:98-103`, `test_beats_skip_inactive_tenants.py:176-180`) — pending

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

### Re-run 2026-12-10, dritter Lauf

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag.

Auslöser: Beschreibung, acceptance-1, -2, -3, -4, -6, -9 und die Hooks sind nach der dritten Betreiberrunde geändert.

**Verdikt des Agenten: kein Gate-Blocker. Der Zieldatum-Blocker ist erledigt.** acceptance-4 hat für jeden Fall ein Ergebnis (Speicher und Bedarfstag im Horizont → dieser Tag; kein Speicher oder kein Bedarfstag → morgen); F-29 acceptance-12 sagt dasselbe. F-8 und F-24 tragen `proceed` mit Begründung; neu ist eine schwache Überschneidung mit F-31 (REQ-037 `:463`), Begründung unten.

**Vor dem Sprintstart (kein Regelverstoß, aber der Wertsatz friert ein).** Die offene F-29-Frage zum 24-h-Regen entscheidet, ob Regen vom Vorabend an Orten im Rückfall verschiebt; der Wertsatz sagt das dem Wortlaut nach zu. Die Sprint-Datei trug beim Lauf noch den alten Wertsatz; sie ist im selben Change nachgezogen.

**Kriterien-Vertrag, vor dem Start von F-30 zu beheben (belegt):**

- **K1 — Auslöser und Zurechnung fehlen.** „Gemessener Regen, der den Bedarf deckt“ ist für mehrtägige Fälle nicht definiert. acceptance-3 verlangt einen frischen Messwert, die 6-h-Regel gilt aber nur für den laufenden Tag: Hat es gestern 12 mm geregnet und heute 0 mm, deckt ein abgeschlossener Tag den Bedarf. Ein Speicher kann auch durch bestätigtes Gießen (F-29 acceptance-6) oder Prognoseregen voll sein; wann „kein Bedarf“ dem gemessenen Regen zugerechnet wird, welche Menge der Vermerk nennt und was der „Messtag“ aus acceptance-2 ist, steht nirgends.
- **K2 — acceptance-1 im Rückfall** ist nur für Regen in der Tagessumme des laufenden Tages beweisbar; Regen vom Vorabend (nur in „Regen gestern“) hängt an der offenen F-29-Frage. Weiter nicht gedeckt: Pflanzen ohne Run (Bedarf nur je Run, `irrigation_tasks.py:95-101`).
- **K3 — acceptance-9 „gelaufen, bevor versendet“** ist mit einem Schedule-Test nicht beweisbar. Versand 06:05 UTC (`tasks/__init__.py:616-619`), Sicherheitsnetz 06:40 UTC (`:774-777`), Abruf stündlich mit 6-h-Intervall (`:732-741`); `_dispatch_followups` sendet zwei unabhängige `send_task` (`weather_tasks.py:164-166`). Beat-Zeiten ordnen Starts, keine Abschlüsse: beweisbar nur, wenn der Versand hinter die Verschiebung gekettet wird, die Verschiebung synchron im Versandpfad läuft oder das Kriterium Slots mit Abstand nennt. Ein verlegter 06:40-Slot berührt REQ-037 `:387` und `:509`, die acceptance-6 nicht nennt. Der Guard `test_beats_skip_inactive_tenants.py:176-182` sieht eine vom Ende der Bedarfsberechnung gesendete Verschiebe-Task nicht.
- **K4 — „G-010“ ist nicht der Name der Regel**, sondern das Kürzel eines Review-Befunds für die ganze Wetter-Integration in REQ-005. Die Regel steht an `:101`, `:130`, `:1946` und in Szenario 9 (`:2053-2063`, dessen THEN dem Titel widerspricht); dazu gehören der Task `adjust_watering_reminders` (`:126`) und `:1898`, außerhalb von REQ-005 REQ-041 `:277`, `:317` und REQ-046 `:549`. In diesem Change berichtigt: acceptance-3 benennt die Regel über ihren Inhalt, der Hook über die Fundstellen (Benennung, keine Änderung der Aussage).
- **K5 — acceptance-8** nennt Mehrkanal-Runs und FEEDING nicht (Betreiber) und verweist noch auf den „ersten Tag mit Bedarf“ statt auf acceptance-4. Der Erzeuger der Gießplan-Aufgaben läuft alle 86400 s ab Worker-Start (`tasks/__init__.py:593-596`), und der Versand liest laut Docstring nur Pflege-Erinnerungen (`task_repository.py:1085-1111`); „bis zum Versand“ hat für acceptance-8 keine Bedeutung.

**acceptance-6 stimmt (belegt).** §3.3 `:383`, §3.4 `:389-397`, §4 `:402`, §6 `:441`, Autorisierung `:463`, Szenario 3 `:478-481`, Definition of Done `:510`.

**Scanner (belegt).** Mit „Zieldatum morgen“ entsteht voraussichtlich ein literales `heute + timedelta(days=1)` an einem due-/next-Namen; das zählt `scripts/check_recurrence_boundary.py` (`:25-38`, Begründungspflicht `:67-75`). Die Hook-Aussage „stays green either way“ galt nicht mehr und ist in diesem Change berichtigt.

**Überschneidung mit F-8 (overlap, proceed) — Begründung.** F-8 acceptance-4 verlangt, dass eine Neubestimmung des Intervalls die offene Aufgabe sofort umterminiert und die Benachrichtigung nachzieht. F-30 acceptance-5 hebt das nicht auf, sondern nimmt genau eine Klasse aus: Eine wegen gemessenem Regen verschobene Aufgabe bleibt verschoben, bis der Zieltag erreicht ist oder der Nutzer sie zurückholt. Beide Wege laufen durch denselben Umterminierer und denselben Besitzer der Benachrichtigung. F-8 ist `draft` und ohne Sprint; wer zuerst landet, führt den Test des anderen Falls mit. Zusammenlegen wäre falsch, weil F-8 die Propagation vereinheitlicht und F-30 einen fachlichen Auslöser hinzufügt.

**Überschneidung mit F-24 (overlap, proceed) — Begründung.** F-24 erweitert den Pflege-Dashboard-Endpunkt um ein Widget mit Bestätigen und Verschieben. F-30 ändert, was derselbe Endpunkt für eine regenverschobene Aufgabe liefert (nicht fällig, Vermerk), baut aber keine Widget-Oberfläche: Vermerk und Zurückholen liegen in der Aufgabenliste. F-24 ist `draft`, R-21, ohne Sprint, und übernimmt beides im Widget, sobald es geplant wird. Geteilt wird nur der Endpunkt.

**Überschneidung mit F-31 (overlap, proceed, neu) — Begründung.** Beide Features schreiben in ihrem acceptance-6 an REQ-037 und treffen dieselbe Tabellenzeile `:463`. F-31 ersetzt dort „kein eigener Endpunkt“ und „Widget hat keine eigene Route“, F-30 ersetzt „gelesen vom `CareReminderEngine`“. In der Definition of Done sind es verschiedene Zeilen (`:509`, `:511` gegen `:510`). Es sind zwei Aussagen in einer Zeile, kein doppelter Inhalt. Die Reihenfolge F-29 → F-31 → F-30 legt fest, dass F-30 die Zeile so ändert, wie F-31 sie hinterlässt. Das Risiko ist ein Textkonflikt, den die serielle Reihenfolge auffängt; ein gemeinsames Spec-Kriterium würde F-30 an F-31 binden, ohne etwas zu sparen.

**Überholt.** Der Absatz „REQ-005 G-010 (proceed, D3) … stays as specified“ (erster Lauf) und der Satz „bauen oder streichen bleibt offen“ (Re-run 2026-12-10) sind durch die Streichung der Regel überholt. Die Beschreibung sagte „fällige“, acceptance-1 „offene“ Gießaufgabe; die Beschreibung ist angeglichen.

**Vom Agenten nicht geprüft (nicht belegt).** `care_reminder_service.py`, `notification_propagation_service.py`, `task.py`, `care_reminder_engine.py`, `TaskQueuePage.tsx` (Fundstellen aus dem zweiten Lauf, nicht neu gelesen); die AQL-Filter von `list_open_care_reminders_due` (nur der Docstring); `check_recurrence_boundary.py` ab `:110`; ADR-008 im Volltext; REQ-046, REQ-053, das Review, Issue #3002; F-28 ab `:130`, F-31 ab `:150`, F-36 inhaltlich, 26 weitere Feature-Dateien; kein Test, Scanner oder Build ausgeführt.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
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
```

### Re-run 2026-12-10, vierter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen. Auslöser: Beschreibung, acceptance-1 bis -4, -6, -8, -9 und ihre Hooks sind nach der vierten Betreiberrunde geändert. Baseline: der dritte Lauf (K1 bis K5). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`.

**Verdikt des Agenten: kein Gate-Blocker (alle drei Überschneidungen tragen `proceed` mit Begründung); Start nach F-28 und F-29 möglich, bedingt.** Vorher sind acceptance-8 (Merkmal „reine Gießaufgabe“) und acceptance-9 (Fälle ohne Kettenstart, Tagesübersicht 06:30 UTC) zu schärfen, und die Lesart „auch Prognoseregen verschiebt“ braucht die Bestätigung des Betreibers vor dem Beginn von acceptance-3.

**K1 bis K5 des dritten Laufs.** K1 erledigt (ursachenunabhängig, Vermerk-Regel). K2 erledigt für den Vorabend-Regen (belegt, F-29 acceptance-4); weiter ungedeckt: Pflanzen ohne Run (`irrigation_tasks.py:95-98`). K3 im Kriterium erledigt (Kette und Zeitgrenze; acceptance-6 nennt REQ-037 `:387` und `:509`), im Code nicht vorhanden. K4 erledigt. K5 im Wortlaut erledigt, ersetzt durch das Merkmal-Problem (Punkt 2).

**Kriterien-Vertrag:**

1. **acceptance-1 trägt den Wertsatz des Sprints Wort für Wort (belegt):** gebundener Regenmesser, bis zum Versand, deckender Regen, trockene Prognose, keine Erinnerung, Vermerk. acceptance-1 ist ein Spezialfall von acceptance-3, kein Widerspruch.
2. **acceptance-8 ist so nicht beweisbar (belegt).** Es gibt kein Kennzeichen „reine Gießaufgabe“ an Aufgabe oder Kanal (`nutrient_plan.py:85`, `:37-40`; `watering_tasks.py:65-70`, `:82`, `:124-136`). Der Hook sagt, der Test lege das Merkmal fest: Damit legt der Test fest, was das Kriterium verlangen müsste. Je nach Merkmal wird derselbe Run verschoben oder nicht. Kandidat: der vorhandene Begriff `water_only` (`phase_resource_resolver.py:107`, `:144-156`).
3. **acceptance-8, Zeitbezug (belegt).** Der Erzeuger läuft alle 86400 s ab Worker-Start; ob eine am bedarfsfreien Tag neu entstehende Aufgabe gar nicht angelegt oder angelegt und verschoben wird, sagt das Kriterium nicht. Gießplan-Aufgaben liegen außerhalb des Versands (Kategorie `CARE_REMINDER`, `task_repository.py:1117`, `:1699`).
4. **acceptance-9 als Kette beweisbar, aber unvollständig (belegt).** Der Versand ist eine mandantenübergreifende Task (`notification_tasks.py:193`): Eine Kette verzögert alle Mandanten, auch reine Indoor-Mandanten. Installationen ohne Wetter, mit abgeschaltetem Bedarf oder mit „not_due“ am Morgen starten keine Kette; dann versendet nur die Zeitgrenze, täglich verspätet. Kein Kriterium sagt, dass diese Mandanten ihre Erinnerung bekommen, und keins, dass genau einmal versendet wird, wenn die Kette nach der Zeitgrenze endet.
5. **Tagesübersicht 06:30 UTC (belegt,** `tasks/__init__.py:624-627`**).** Läuft sie vor dem Kettenende, nennt sie die Gießaufgabe als fällig; „für diesen Tag wird keine Erinnerung versendet“ deckt das nicht ab.
6. **acceptance-2 „am Tag des Zurückholens“:** Kalender (UTC oder Zeitzone des Standorts) nicht genannt; am Folgetag wird nach acceptance-3 erneut verschoben — bestimmt, aber nirgends ausgesprochen.
7. **acceptance-3, Ursache „bestätigtes Gießen“** gilt nur für Orte mit Speicher (F-29 acceptance-6).
8. **acceptance-5:** Der tote Pfad besteht weiter (belegt, `care_reminder_engine.py:661-662`, `care_reminder_service.py:1822`).
9. **ADR-008 / REQ-022 §0: keine Kollision (belegt);** REQ-037 §3.4 sieht die Übersteuerung des Intervalls durch die Bilanz vor. Die Lernwirkung später Bestätigungen: nicht belegt.

**Überschneidung mit F-8 (overlap, proceed) — Begründung.** Beide Wege laufen durch denselben Umterminierer; F-30 fügt einen fachlichen Auslöser hinzu, F-8 vereinheitlicht die Propagation. Zusammenlegen wäre falsch. Die Ausnahme ist jetzt breiter (jede bedarfsfreie Gießaufgabe im Freiland, nicht nur nach gemessenem Regen); der Test zu acceptance-5 hält beide Fälle.

**Überschneidung mit F-24 (overlap, proceed) — Begründung.** Nur der gemeinsame Endpunkt; F-24 ist ungeplant.

**Überschneidung mit F-31 (overlap, proceed) — Begründung.** Zwei gemeinsame Zeilen in REQ-037 (`:463`, `:509`), je verschiedene Klauseln; die Reihenfolge F-31 vor F-30 regelt es.

**Lesart „Prognoseregen verschiebt“.** Sie blockiert weder `ready` noch den Sprintstart (der Wertsatz hängt nicht daran). Sie widerspricht aber dem Wortlaut von „Out of scope“ der Sprint-Datei („Gießpause nach Prognose … wird nicht gebaut“) und der Entscheidung der dritten Runde, und sie ist der Kern von acceptance-3: Ein Widerruf ändert das Kriterium und verlangt einen weiteren Lauf. Vor acceptance-3 zu bestätigen.

**Fragen des Agenten an den Betreiber.** (1) Blockiert den Beginn von acceptance-3, nicht Gate und nicht Sprintstart: Soll vorhergesagter Regen ohne Messwert verschieben, obwohl „Gießpause nach Prognose“ in Sprint 6 als nicht gebaut geführt wird? (2) Nicht blockierend, vor acceptance-9 sinnvoll: Dürfen Installationen und Mandanten ohne Wetterquelle ihre Morgen-Erinnerung um die Zeitgrenze verspätet bekommen, oder bleibt für sie 06:05 UTC?

**Vom Agenten nicht geprüft (nicht belegt).** `care_reminder_service.py`, `notification_propagation_service.py`, `task.py`, `TaskQueuePage.tsx`, `NotificationService.send_care_notifications` (Idempotenz), der Rumpf von `send_daily_summary`, `get_active_runs_with_schedule`, das adaptive Lernen, `check_recurrence_boundary.py`, ADR-008 im Volltext, REQ-053, REQ-041, F-36 inhaltlich, F-24, F-31 und F-28 außerhalb der Kriterienzeilen, 27 weitere Feature-Dateien nur im Frontmatter; kein Test, Scanner oder Build.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "Unverändert: F-8 draft, sprint null (unify-notification-propagation.md:4-6), acceptance-4 offen (:56); F-30 acceptance-5 (:99) schränkt die Regel nur für regenverschobene Aufgaben ein. care_reminder_service.py in diesem Lauf nicht neu gelesen."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "Unverändert: F-24 draft, R-21, sprint null (actionable-care-widgets.md:4-6), acceptance-2 (:67); F-30 baut nichts am Pflege-Widget, Oberfläche ist die Aufgabenliste (acceptance-1/-2, :95-96)."
    - kind: overlap
      target: F-31
      resolution: proceed
      evidence: "F-31 acceptance-6 (water-balance-widget.md:69, Hook :78) und F-30 acceptance-6 (:100, Hook :112) ändern beide die Tabellenzeile REQ-037:463 und die DoD (:509/:511 gegen :510), mit verschiedenen Klauseln. Begründung in den Consistency notes."
    - kind: drift
      target: project/features/soil-water-balance.md:100
      resolution: proceed
      evidence: "Früherer Blocker erledigt: acceptance-4 (:98) setzt das Zieldatum ohne Speicher oder ohne Bedarfstag im Horizont auf morgen; F-29 acceptance-12 (:100) und die Entscheidung (:441) sagen für den Rückfall keine Folgetage zu. Kein Widerspruch mehr."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:97
      resolution: revisit-after Edit acceptance-2/-3/-4 (Auslöser und Zurechnung, was 'Messtag' ist, ob der frische Wert selbst decken muss)
      evidence: "acceptance-3 (:97) verlangt einen frischen Messwert, die 6-h-Regel gilt aber nur für den laufenden Tag (site-rain-sensor.md:86, soil-water-balance.md:91); deckt der Regen eines abgeschlossenen Tages oder ist der Speicher durch Gießen voll (F-29 acceptance-6), ist offen, ob verschoben wird, welche Menge der Vermerk nennt und welcher 'Messtag' (:96) gesperrt ist."
    - kind: drift
      target: project/features/soil-water-balance.md:448
      resolution: revisit-after Betreiberentscheidung 'gemessener 24-h-Regen im Rückfall' (F-29) und Edit Hook acceptance-1
      evidence: "acceptance-1 (:95) sagt 'gilt für Orte im Rückfall'; beweisbar ist das nur für Regen in der Tagessumme des laufenden Tages. Ob Regen vom Vorabend (nur in 'Regen gestern', site-rain-sensor.md:91) im Rückfall deckt, ist offen (soil-water-balance.md:448)."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:6
      resolution: revisit-after Edit der Sprintdatei über sprint-plan (Wertsatz, Risks :129, Out of scope :122, F-36 in :10)
      evidence: "value_statement (:6) trägt noch den alten Satz ohne 'bis zum morgendlichen Versand'; :129 führt den Zieldatum-Blocker als offen, :122 nennt G-010 'nicht gebaut' statt gestrichen; F-36 (draft, sprint null) fehlt in features (:10) trotz soil-water-balance.md:439."
    - kind: drift
      target: src/backend/app/tasks/__init__.py:776
      resolution: revisit-after Edit acceptance-9 und Hook (Reihenfolge als Kette oder Slots mit Abstand; REQ-037 :387/:509)
      evidence: "Versand 06:05 UTC (:616-619), Sicherheitsnetz 06:40 UTC (:774-777), Abruf stündlich mit 6-h-Intervall (:732-741); _dispatch_followups sendet zwei unabhängige send_task (weather_tasks.py:164-166). 'Complete before' (Hook :115) beweist kein Schedule-Test; REQ-037:387 und :509 nennen 06:40 und stehen in keinem Kriterium von F-30."
    - kind: prior-art
      target: src/backend/tests/unit/guards/test_beats_skip_inactive_tenants.py:176
      resolution: proceed
      evidence: "Der Guard pinnt genau zwei gekettete Namen (:176-182) und liest nur send_task in _dispatch_followups (:143-162); eine vom Ende der Bedarfsberechnung gesendete Verschiebe-Task sieht er nicht und hält sie nicht zu ActiveTenants an. test_every_task_is_scheduled_or_dispatched.py:125 erkennt sie nur als dispatched."
    - kind: drift
      target: src/backend/app/tasks/watering_tasks.py:82
      resolution: revisit-after Betreiberentscheidung (Mehrkanal, FEEDING) und Edit acceptance-8 (Zieldatum nach acceptance-4, Zeitbezug)
      evidence: "Unverändert: je Kanal watering:{run}:{channel}:{datum} (:74-108), Ein-Aufgaben-Pfad übersprungen (:112-113), category FEEDING (:100, :136). Neu: Der Erzeuger läuft alle 86400 s ab Worker-Start (tasks/__init__.py:593-596) und der Versand liest laut Docstring nur Pflege-Erinnerungen (task_repository.py:1085-1111); acceptance-8 (:102) nennt weiter 'ersten Tag mit Bedarf'."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:101
      resolution: revisit-after Edit acceptance-3 und Hook (Regel über Fundstellen benennen, :126 und :1898 aufnehmen)
      evidence: "Die Regel steht an :101, :130, :1946 und in Szenario 9 (:2053-2063, dessen THEN :2060-2062 dem Titel widerspricht); dazu der Task adjust_watering_reminders (:126, :2058) und :1898. 'G-010' ist das Kürzel eines Review-Befunds in HTML-Kommentaren für die ganze Wetter-Integration (:79, :1942-1948), nicht der Name der Regel."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:402
      resolution: proceed
      evidence: "Erledigt: acceptance-6 (:100) und Hook (:112) nennen §3.3 :383, §3.4 :389-397, §4 :402, §6 :441, Autorisierung :463, Szenario 3 :478-481, DoD :510; alle Angaben gegen die Datei geprüft und zutreffend."
    - kind: drift
      target: scripts/check_recurrence_boundary.py:25
      resolution: revisit-after Edit Hook acceptance-4 (Scanner-Aussage; Begründung am Ort oder RecurrenceEngine)
      evidence: "Mit 'Zieldatum morgen' (:98) entsteht voraussichtlich ein literales heute + timedelta(days=1) an einem due-/next-Namen; das zählt der Scanner (:25-38, Begründungspflicht :67-75). Der Hook sagt 'stays green either way' (:110); ADR-008 Grenze 1 (REQ-022:1000-1009), F-7 acceptance-2 (unify-recurrence-engine.md:56)."
    - kind: prior-art
      target: src/backend/app/domain/services/notification_propagation_service.py:359
      resolution: proceed
      evidence: "Aus dem zweiten Lauf übernommen, in diesem Lauf nicht neu gelesen: Eskalationszeilen werden nur bei new_occurrence erledigt; acceptance-4 braucht einen dritten Modus. Ebenso care_reminder_service.py:873 (_retime_care_task ohne Zieldatum-Parameter) und task.py:132-219 (kein Feld für Vermerk, Ursprungstermin, Messtag)."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:127
      resolution: proceed
      evidence: "Überholt durch die dritte Runde: ':127-129 forecast deferral stays as specified' und ':258 bauen oder streichen bleibt offen'; Beschreibung 'fällige' (:78) gegen acceptance-1 'offene' Gießaufgabe (:95). In den Notizen als überholt kennzeichnen."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker; acceptance-8 und -9 erledigt; offen blieben die Sprint-Datei (fünfte Runde), der Speicherstand gegen „0 mm an jedem Tag“ (acceptance-3), Nachführen und Lernen (acceptance-4) und die Zeilenanker zu REQ-037. Alle vier sind in `955e146e9` eingearbeitet. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, keine blockierende Betreiberfrage; acceptance-1 trägt den Wertsatz weiter dem Wortlaut nach.

Nach dem zweiten Lauf nachgetragen und nicht mehr geprüft: In acceptance-4 bleibt ein am Tag angerechneter Messwert für die Verschiebung dieses Tages gültig (Festlegung der Planung; die Gegenlesart wäre eine vierte Grenze des Wertsatzes und eine Betreiberfrage).

Nacharbeit beim Feature-Start: Lern-Historie nach einer Verschiebung (das gestreckte Intervall darf spätere Bestätigungen nicht prägen; vor acceptance-4); Rechnung des Rückfalls ohne Prognoseregen (mit F-29 acceptance-12); Anfangsstand ohne Datensatz des Tages vor dem Vortag.

Nicht geprüft: die historischen Blöcke dieser Datei, der Code außer `care_reminder_service.py:1225-1274` und `care_reminder_engine.py:741-800`, REQ-022, ADR-008, REQ-053, REQ-046, REQ-041, Nutzerdoku und i18n.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "F-8 draft, sprint null, acceptance-4 offen (unify-notification-propagation.md:56); F-30 acceptance-5 (rain-deferred-watering-reminder.md:107) nimmt verschobene Aufgaben von der Engine-Neubestimmung aus. Seit acceptance-3 (:105) ist die Ausnahme ursachenunabhängig und damit breiter."
      rationale: "F-30 hebt F-8 acceptance-4 nicht auf, sondern nimmt eine Klasse aus: jede Verschiebung mangels Bedarf, nicht mehr nur die wegen gemessenem Regen. Absatz in den Consistency notes."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "Unverändert: F-24 draft, R-21, sprint null (actionable-care-widgets.md:4-6), acceptance-2 (:67); F-30 baut keine Widget-Oberfläche (acceptance-1/-2, :103-104)."
      rationale: "Geteilt wird nur der Pflege-Dashboard-Endpunkt; Vermerk und Zurückholen liegen in der Aufgabenliste."
    - kind: overlap
      target: F-31
      resolution: proceed
      evidence: "Jetzt zwei gemeinsame Zeilen in REQ-037: :463 (wie bisher) und neu :509 — F-30 acceptance-6 (:108, Hook :120) ändert dort '06:40 UTC', F-31 acceptance-6 (water-balance-widget.md:73) die Standorttypen derselben DoD-Zeile ('nur für outdoor/greenhouse')."
      rationale: "Verschiedene Klauseln in derselben Zeile, kein doppelter Inhalt; die serielle Reihenfolge F-31 vor F-30 fängt den Textkonflikt auf."
    - kind: drift
      target: src/backend/app/domain/models/nutrient_plan.py:85
      resolution: revisit-after Edit acceptance-8 (Merkmal 'reine Gießaufgabe' im Kriterium benennen, auch für den Ein-Aufgaben-Pfad)
      evidence: "Kein Kennzeichen an Aufgabe oder Kanal. Ableitbar wäre fertilizer_dosages leer (:85), aber: TopDressParams trägt eine Dosis ohne fertilizer_dosages (:37-40); der Erzeuger läuft über alle Phaseneinträge, nicht die aktuelle Phase (watering_tasks.py:65-70); channel_id ist nur je Eintrag eindeutig (nutrient_plan.py:163-170), der Aufgabenname trägt nur channel_id (watering_tasks.py:82); im Ein-Aufgaben-Pfad (:124-136) gibt es keine Dosierung, nur npk_ratio/target_ec_ms am Eintrag (:100, :128)."
    - kind: prior-art
      target: src/backend/app/domain/engines/phase_resource_resolver.py:107
      resolution: proceed
      evidence: "IrrigationRegime.water_only (Flush/Ruhe, :144-156) und water_only im Gießereignis-Schema (api/v1/watering_events/schemas.py:117) sind ein vorhandener Begriff 'Wasser ohne Nährstoffe'; Kandidat für das Merkmal aus acceptance-8, vom Feature nicht genannt."
    - kind: drift
      target: src/backend/app/tasks/__init__.py:616
      resolution: revisit-after Edit acceptance-9 (Fälle ohne Kettenstart, Tagesübersicht, genau ein Versand)
      evidence: "Versand-Beat unbedingt 06:05 (:616-619), Wetter-Beats nur bei weather_enabled (:737), Bedarf nur bei irrigation_demand_enabled (:773); Abruf endet ohne Folgetask bei 'weather_disabled'/'not_due' (weather_tasks.py:68-76), Folgetasks nur bei Erfolg (:124-125); Bedarf 'skipped' (irrigation_tasks.py:38-39). 'Übersprungen' ist weder 'hängt' noch 'schlägt fehl'. notifications.send_daily_summary 06:30 (:624-627) liest fällige Pflege-Erinnerungen unabhängig (task_repository.py:1094-1103)."
    - kind: prior-art
      target: src/backend/tests/unit/guards/test_beats_skip_inactive_tenants.py:176
      resolution: proceed
      evidence: "Unverändert: der Guard pinnt genau zwei gekettete Namen (:176-180) und verbietet .delay/.s/.si/signature in _dispatch_followups (:156); TENANT_WRITING_CHAINED_TASKS (tenant_gate.py:98-103). Eine Kette bis notifications.dispatch_due_care muss Guard und Konstante mitziehen."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:162
      resolution: proceed
      evidence: "Beim Lauf: Out of scope :162 'Gießpause nach Prognose … wird nicht gebaut' gegen acceptance-3 (:105, Lesart: vorhergesagter Regen verschiebt ohne Messwert); :146 'je Run verschoben' gegen acceptance-8 'je Aufgabe, also je Kanal' (:110); Risks :170-173 führten Vorabend-Regen, Reihenfolge und Zurechnung als offen, obwohl entschieden. Im selben Change in der Sprint-Datei nachgezogen; der Widerspruch zu 'Out of scope' bleibt als Betreiberfrage benannt."
    - kind: drift
      target: spec/e2e-testcases/TC-REQ-005.md:1178
      resolution: revisit-after Edit Hook acceptance-3 (TC-REQ-005-043 aufnehmen, REQ-046-Angabe berichtigen)
      evidence: "TC-REQ-005-043 (:1162-1183) prüft den gestrichenen Hinweis 'Es regnet — Gießen wahrscheinlich nicht nötig' und steht in keinem Hook. REQ-046:549 nennt den Task adjust_watering_reminders nicht (nur 'Regenvorhersage/Ist-Regen für adaptive Gieß-Erinnerungen'); die Angabe trifft nur für REQ-041:277, :317 zu."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:105
      resolution: revisit-after Edit acceptance-3/-4 (welcher Bilanzdatensatz gilt; Nachführen; Lernen nach Verschiebung)
      evidence: "K1, K2, K4 erledigt (acceptance-3 :105, F-29 acceptance-4 soil-water-balance.md:84, Hook :117). Offen bleiben Klauseln ohne festes Ergebnis: 'die Bilanz zeigt' ohne Tagesbezug des Datensatzes (demand_date=today nur bei gelungenem Lauf, irrigation_tasks.py:155); Nachführen einer auf Tag+2/+3 verschobenen Aufgabe; 'fließt nicht ins adaptive Lernen ein' (:106) für die spätere Bestätigung."
```

## Risks

- Nutzt die vorhandene Terminierung der Pflege-Erinnerungen (REQ-022) innerhalb der Grenzen von ADR-008; der Verschiebe-Zustand (Vermerk, ursprünglicher Termin, Messtag) braucht einen Platz an der Aufgabe, den es heute nicht gibt.
- Mit den Gießplan-Aufgaben der Runs verschiebt F-30 einen zweiten Aufgaben-Erzeuger; der Umfang reicht über die Pflege-Erinnerungen hinaus.
- **Bekannte Grenze (Betreiberentscheidung 2026-12-10, dritte Runde): Regen nach dem morgendlichen Versand.** Der Versand fälliger Pflegeaufgaben läuft um 06:05 UTC (`tasks/__init__.py:616-618`). Regnet es danach, ist der Nutzer für den Tag schon erinnert; die Aufgabe wird beim nächsten Lauf verschoben, die versendete Erinnerung bleibt. Der Wertsatz von Sprint 6 sagt deshalb nur Regen bis zum Versand zu.
- Der tägliche Sicherheitsnetz-Lauf der Bedarfsberechnung liegt heute nach dem Versand (06:40 UTC gegen 06:05 UTC). acceptance-9 kettet den Versand hinter Lesen, Bedarf und Verschiebung (Betreiberentscheidung 2026-12-10, vierte Runde); die Länge der Zeitgrenze und die Lage der Kette am Morgen sind Entwurfsarbeit und stehen danach in REQ-037 (acceptance-6). Greift die Zeitgrenze, gehen die Erinnerungen des Tages unverschoben hinaus.
- **Verschoben wird auch ohne Regenmesser, aber nie durch die Prognose.** Zeigt die Bilanz ohne vorhergesagten Regen keinen Bedarf, wird verschoben, etwa nach bestätigtem Gießen an einem Ort mit Speicher (Betreiberentscheidungen der vierten und fünften Runde). Die Entscheidung braucht dafür eine zweite Rechnung derselben Bilanz ohne Prognoseregen; Anzeige (F-31) und Verschiebung können deshalb auseinanderliegen: Das Widget zeigt „kein Bedarf“ wegen der Prognose, die Erinnerung kommt trotzdem.
- **Reine Gießaufgabe gegen Düngegabe (acceptance-8).** Der Gießplan-Erzeuger kennzeichnet heute jede Aufgabe als `FEEDING` (`watering_tasks.py:100`, `:136`); acceptance-8 leitet das Merkmal deshalb aus dem Nährstoffplan ab, über alle Phaseneinträge, weil der Erzeuger die aktuelle Phase nicht kennt. Das ist eng: Trägt ein Kanal in irgendeiner Phase eine Düngegabe, verschiebt F-30 seine Aufgaben nie; tragen alle Gießplan-Aufgaben eines Runs eine Düngegabe, verschiebt F-30 für diesen Run nichts (Grenze des Wertsatzes, in der Sprint-Datei unter „Out of scope“).
- **Die Kette verzögert den Versand für alle Mandanten der Installation** bis zu ihrem Ende, spätestens bis zur Zeitgrenze, auch für Mandanten ohne Wetterquelle (offener, nicht blockierender Punkt).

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

## Betreiberentscheidungen 2026-12-10 (dritte Runde)

- **Zieldatum.** Führt der Ort keinen Speicher (Rückfall auf die Tagesbilanz) oder liegt im Dreitage-Horizont kein Tag mit Bedarf, wandert die Erinnerung auf **morgen** und wird täglich mit der neuen Tagesbilanz neu bewertet (acceptance-4, acceptance-1). Der Blocker des Konsistenzlaufs vom 2026-12-10 ist damit im Kriterium geregelt.
- **Die Prognoseregel aus REQ-005 („G-010“) wird gestrichen**, nicht gebaut; die Streichung ist Spec-Nacharbeit aus acceptance-3.
- **Die Verschiebung gilt auch nach dem täglichen Sicherheitsnetz der Bedarfsberechnung** (acceptance-9).
- **Bekannte Grenze: Regen nach dem morgendlichen Versand** gehört nicht zum Sprint; der Wertsatz von Sprint 6 ist auf Regen bis zum Versand eingegrenzt (siehe „Risks“).

Im selben Change ohne Betreiber nachgezogen (Nacharbeit des zweiten Konsistenzlaufs): acceptance-6 nennt REQ-037 `:402`, `:441`, `:463` und `:510`; acceptance-1 und -2 nennen die Aufgabenliste als Oberfläche für Vermerk und Zurückholen (sie ist der einzige Leser des Pflege-Dashboard-Endpunkts, `TaskQueuePage.tsx:686-723`).

## Betreiberentscheidungen 2026-12-10 (vierte Runde)

- **Zurechnung (acceptance-3, acceptance-2, acceptance-4).** Verschoben wird immer, wenn die Bilanz keinen Bedarf zeigt, gleich aus welchem Grund. Der Vermerk nennt Regenmenge und Messtag nur, wenn gemessener Regen beigetragen hat, sonst „Boden noch ausreichend feucht“.
- **Morgendliche Reihenfolge (acceptance-9).** Der Versand am Morgen wird hinter Regenabruf und Bedarfsberechnung gekettet, mit einer Zeitgrenze als Sicherheitsnetz; kein Verlass auf Uhrzeit-Abstände.
- **Düngegaben (acceptance-8).** Regen verschiebt keine Düngegabe, nur reine Gießaufgaben; bei Mehrkanal-Runs fällt die Entscheidung je Aufgabe. Eine Düngegabe darf höchstens einen Hinweis tragen.
- **REQ-005 Szenario 9 (acceptance-3).** Auch der Hinweis „Es regnet — Gießen wahrscheinlich nicht nötig“ entfällt; der Vermerk der Verschiebung ersetzt ihn.
- **Regen vom Vorabend im Rückfall (acceptance-1, aus F-29).** Am Morgen zählen „Regen gestern“ und der bis zum Versand gemessene Regen des laufenden Tages zusammen; ein frischer Messwert entscheidet allein, die Prognose nur ohne Messwert.

Lesarten der Planung zu diesen Antworten, vor dem Start des jeweiligen Kriteriums widerrufbar: (1) „Gleich aus welchem Grund“ schließt vorhergesagten Regen ein, wo kein Messwert vorliegt; der frühere erste Satz von acceptance-3 („ohne frischen Messwert keine Verschiebung“) ist deshalb entfallen, und die Verschiebung wirkt auch an Standorten ohne Regenmesser. (2) Nach dem Zurückholen wird am selben Tag nicht erneut verschoben; der „Messtag“ aus acceptance-2 hatte mit der ursachenunabhängigen Verschiebung keinen Bezug mehr. (3) Der Hinweis an einer Düngegabe ist zulässig, aber nicht verlangt; F-30 prüft nur, dass sie nicht verschoben wird.

## Betreiberentscheidungen 2026-12-10 (fünfte Runde)

- **Nur gemessener Regen verschiebt.** Bloß vorhergesagter Regen löst nie eine Verschiebung aus; die Prognose geht nur in die Bilanz ein, wo kein Messwert vorliegt (acceptance-3). Die Lesart (1) der vierten Runde („auch Prognoseregen verschiebt“) ist damit widerrufen; die Zeile „Gießpause nach Prognose“ unter „Out of scope“ der Sprint-Datei gilt wieder ohne Einschränkung.
- **Der Wertsatz von Sprint 6 ist in seiner jetzigen Reichweite angenommen.** Drei Grenzen stehen unter „Out of scope“ der Sprint-Datei: Düngegaben in Runs mit Gießplan, Pflanzen ohne Run und der Fall, dass die Zeitgrenze der Kette greift.

Festlegungen der Planung vom selben Tag, vom Betreiber an die Planung übertragen, jeweils die engere Lesart und vor dem Start des jeweiligen Kriteriums widerrufbar:

- **Wie „nie durch die Prognose“ geprüft wird (acceptance-3, acceptance-4).** Für Entscheidung und Zieldatum zählt jeder nicht gemessene Regen mit 0 mm, an jedem Tag, auch an abgeschlossenen Tagen ohne Messwert. Bestätigtes Gießen verschiebt weiter (vierte Runde); die Antwort der fünften Runde liest die Planung als Aussage über Regen.
- **Merkmal „reine Gießaufgabe“ (acceptance-8).** Abgeleitet aus dem Nährstoffplan über alle Phaseneinträge; im Zweifel Düngegabe. Wo das Merkmal an der Aufgabe festgehalten wird, ist Entwurfsarbeit (die vorhandene Kategorie `WATERING` ist ein Kandidat).
- **Kette am Morgen (acceptance-9).** Eigener Start unabhängig vom Wetterabruf; die Tagesübersicht gehört ans Ende der Kette; genau ein Versand je Morgen; ohne Wetterabruf oder Bedarfsberechnung keine Kette und die bisherigen Zeiten.

## Offene Punkte (Stand 2026-12-10, nach der fünften Runde)

F-30 setzt F-28 und F-29 voraus. Keine offene Betreiberentscheidung blockiert `ready` oder den Start.

- **Mandanten ohne Wetterquelle — offen, nicht blockierend.** In einer Installation mit Kette bekommen auch sie ihre Morgen-Erinnerung erst am Kettenende, spätestens an der Zeitgrenze, statt um 06:05 UTC. Ob das hingenommen wird, ist nicht entschieden; acceptance-9 baut es so.
- **Menge und Messtag bei mehreren Regentagen (acceptance-3) — Entwurfsarbeit, ohne Betreiber.** Ob der Vermerk den jüngsten Messtag oder die Summe seit dem letzten Bedarfstag nennt, legt der REQ-037-Text fest (acceptance-6).
- **Länge der Zeitgrenze und Startzeit der Kette (acceptance-9) — Entwurfsarbeit, ohne Betreiber.**
- **Nachführen einer bestehenden Verschiebung.** Festgelegt in acceptance-4 (Planung, widerruflich): Jede Bedarfsberechnung bestimmt das Zieldatum neu; vorgezogen wird nie vor das ursprüngliche Fälligkeitsdatum.
- **„Am Tag des Zurückholens“ (acceptance-2):** Der Kalender (UTC oder Zeitzone des Standorts) ist nicht genannt; hängt an F-28 acceptance-4.
- **Pflanzen ohne Run** bekommen keinen Bedarfsdatensatz (`irrigation_tasks.py:95-98`) und damit keine Verschiebung; Grenze des Wertsatzes, in der Sprint-Datei unter „Out of scope“.
- **Pflege-Widget (F-24).** Vermerk und Zurückholen im Pflege-Widget gehören in F-24, sobald es geplant wird.
  **Nachtrag 2026-12-25:** Entschieden (Betreiber, Issue #2502) — das Pflege-Widget (F-24 `acceptance-2`) blendet regenverschobene Gießaufgaben nur aus; Vermerk und Zurückholen bleiben in der Aufgabenliste. Die Zeile oben und die gleichlautenden Sätze weiter oben in dieser Datei und im Frontmatter sind damit überholt; Description und Kriterien von F-30 sind nicht berührt.
- **Nachtrag 2026-12-25 (R-15, Issues #1061 und #3266).** Zwei später geplante Features berühren F-30, ohne seine Kriterien zu ändern: (1) F-37 `acceptance-3` — schlummert ein Nutzer eine von F-30 verschobene Gießaufgabe, ersetzt das die Verschiebung (Betreiberentscheidung); Vermerk und Ursprungstermin entfallen, und F-30 lässt die Aufgabe bis zum Schlummer-Datum in Ruhe. (2) F-9 `acceptance-1` — auch das Abhaken in der Aufgabenliste lernt künftig das Gießintervall; die Lernsperre aus `acceptance-4` gilt dann auf jedem Weg, den Test trägt F-9. Beide landen nach F-30.
- **Umfang.** Neun Kriterien über zwei Aufgaben-Erzeuger; eine Teilung in „Pflege-Erinnerungen“ und „Gießplan-Aufgaben“ ist möglich.

**Nachtrag 2026-12-10, aus dem Abschluss von F-28 (PR #3259, `5c54324d9`); beim Start von F-30 zu klären, kein Kriterium geändert:**

- **Gleichzeitiger Wetterabruf und morgendliches Lesen.** Beide lesen den Bestand und schreiben danach, und es gibt keinen eindeutigen Index: Eine Aktualisierung kann verloren gehen, oder es entstehen zwei `observed`-Dokumente für denselben Tag. Mit der Kette zu lösen, die `read_measured_rain` erstmals aufruft.
- **Mit der Kette zu entfernen:** der Hinweis „Noch nicht implementiert“ in `docs/{de,en}/user-guide/weather-sources.md` und der Eintrag für `read_measured_rain` in `_NOT_STARTED_BY_THE_APP` (`tests/unit/guards/test_every_task_is_scheduled_or_dispatched.py`).


## Festlegungen der Planung nach dem fünften Prüflauf (2026-12-10, widerruflich)

- **Rückblick der Rechnung ohne Prognose (acceptance-3).** Sie beginnt am Speicherstand zu Beginn des Vortags. Ein früherer, mit der Prognose gefüllter Tag bleibt darin enthalten; das ist die einzige Stelle, an der vorhergesagter Regen mittelbar eine Verschiebung stützen kann. Engere Alternativen (weiter zurückrechnen, zweiter Speicherstand) sind beim Feature-Start zu prüfen.
- **Nachführen (acceptance-4).** Vorziehen ja, nie vor das ursprüngliche Fälligkeitsdatum.
- **Messwert des Tages (acceptance-4).** Ein am Tag angerechneter Messwert bleibt für die Verschiebung dieses Tages gültig; nach dem zweiten Prüflauf nachgetragen, nicht geprüft.
- **Lernen (acceptance-4).** Auch die Bestätigung einer verschobenen Aufgabe fließt nicht ins adaptive Lernen ein.
- **Kanal-Aufgaben (acceptance-8).** Das Merkmal prüft nur Kanalfelder, der Ein-Aufgaben-Pfad die Felder des Phaseneintrags; die Dosierung liest zuerst den Phaseneintrag (`dosage_calculation_engine.py:391-412`). Ob ein Kanal ohne eigene Dosis in einem Eintrag mit EC-Ziel als rein gilt, ist beim Feature-Start gegen die Dosierung zu prüfen; im Zweifel Düngegabe.

## Umsetzungsstand (2026-12-26)

- **Geliefert (erster Teil, PR #3378):** acceptance-1 bis -7 und -9 für Pflege-Erinnerungen (REQ-037 v1.8). Nachweise: `tests/integration/test_rain_deferral_chain.py`, `tests/unit/tasks/test_morning_care_chain.py`, `tests/unit/domain/services/test_watering_deferral_service.py`, `tests/unit/domain/engines/test_watering_deferral_engine.py`, `TestTheBalanceWithoutAForecast` in `tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py`, `TaskQueueDeferral.test.tsx`.
- **Geliefert (zweiter Teil):** acceptance-8 (REQ-037 v1.9). Damit sind alle Kriterien erfüllt. Nachweise stehen am Test-Hook.
- **Entschieden (Betreiber, 2026-12-26, #3266):** Ein Kanal, den die Dosierung automatisch mit CalMag versorgt, ist keine reine Wassergabe. Das Merkmal steht in `watering_task_purity.py` und fragt die Dosierung (`DosageCalculationEngine.may_dose`). Die geänderte Klausel in acceptance-8 ist ohne neuen Konsistenzlauf eingetragen.
- **Strenger als der Text von acceptance-8 (Review, „im Zweifel Düngegabe“):** Auch ein Phaseneintrag mit einem Nährstoffziel (NPK, EC oder eine Angabe in ppm), aber ohne aktiven Kanal mit Düngerdosis macht seine Kanäle zur Düngegabe; im Ein-Aufgaben-Pfad zählen die Angaben in ppm wie NPK und EC. Maßgeblich ist REQ-037 §3.4.
- **Mehrere offene Aufgaben eines Kanals (Entwurf):** Die älteste trägt die Verschiebung, die übrigen werden als übersprungen geschlossen, auch von einem späteren Lauf. Nur so steht die Aufgabe am Zieltag allein; eine wieder geöffnete bleibt unberührt.
- **Ausbringart des Plans (Entwurf):** Ein Run ohne Kanäle, dessen Gießplan `foliar` oder `top_dress` ausbringt, gilt im Zweifel als Düngegabe.
- **Offen:** der E2E-Teil des Test-Hooks zu acceptance-1 (Vermerk in der Aufgabenliste, TC-REQ-005-043). Der E2E-Stack kann keine Regenmessung einspielen; der Vermerk ist über Vitest nachgewiesen.
- **Startzeit und Zeitgrenze der Kette (Entwurf):** Start 06:05 UTC, Zeitgrenze 06:25 UTC (Versand) und 06:30 UTC (Tagesübersicht). Ein früherer Start läge vor dem Erzeugen der Pflegeaufgaben (06:00 UTC) und im Winter in der voreingestellten Ruhezeit.
- **Vermerk bei mehreren Regentagen (Entwurf):** Summe aus Vortag und laufendem Tag, jüngster Messtag; steht in REQ-037 §3.4.
- **„Tag des Zurückholens“:** UTC-Tag.
- **Mandanten ohne Wetterquelle:** wie im Sprint festgehalten, Erinnerung am Kettenende, spätestens an der Zeitgrenze.
