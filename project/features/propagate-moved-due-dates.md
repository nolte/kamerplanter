---
id: F-37
title: Verschobene und neu angelegte Termine ziehen ihre Benachrichtigung nach
status: in_progress
roadmap_item: R-15
sprint: 11
created: 2026-12-25
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: drift
      target: src/backend/app/data_access/arango/task_repository.py:1258
      resolution: proceed
      evidence: "Nothing under src/ writes a task_blocks edge (collections.py:540,:785,:1288 define it, task_repository.py:779-782 deletes, :1261 reads); get_blocking_tasks returns nothing and _reschedule_dependents (task_service.py:2059-2091) never moves a date."
      rationale: "Resolved by operator decision 2026-12-25: acceptance-1 is struck, task dependencies stay unbuilt."
    - kind: overlap
      target: F-9
      resolution: proceed
      evidence: "_create_next_recurring_task creates the follow-up via self._repo.create_task (task_service.py:2137), past _propagate_created (:1300-1304); F-9 acceptance-4/-5/-7 pull the same spawn into the transaction."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 acceptance-5 (rain-deferred-watering-reminder.md:91): a recalculation for another reason does not lift a deferral. A snooze through _retime_care_task recalculates (care_reminder_service.py:875, :1051-1057)."
      rationale: "Operator decision 2026-12-25: a snooze by the user replaces the rain deferral; stated in acceptance-3."
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "Both run through _retime_care_task (care_reminder_service.py:845-890) and check the same two rules on different edges."
    - kind: overlap
      target: F-7
      resolution: proceed
      evidence: "F-7 acceptance-2 replaces the snooze arithmetic (care_reminder_engine.py:600-601); F-37 acceptance-3 propagates after the new date."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 acceptance-2 uses 'verschieben'; route care_reminders/router.py:174-187. Consumer only, the HTTP contract stays."
    - kind: prior-art
      target: spec/req/REQ-022_Pflegeerinnerungen.md:1385
      resolution: proceed
      evidence: "The spec already demands for snooze_reminder 'Aktualisiere due_date des zugehörigen Tasks (+snooze_days)' and in :1008 propagation only via the propagation service; the code writes only the confirmation (care_reminder_service.py:1728-1753)."
    - kind: drift
      target: src/backend/app/domain/services/care_reminder_service.py:1554
      resolution: proceed
      evidence: "Further sites of the same kind: completing a care task via the task list creates the next watering task without _propagate_care_reschedule (:1554-1565); creation without _propagate_created at task_service.py:1082, :2269, :2879; date without propagation at :2856-2861, :2479."
      rationale: "Named in Risks; :1554 falls to F-9 (both confirmation paths announce the follow-up task), the others are excluded from this feature."
---

## Description

Wenn sich das Fälligkeitsdatum einer Aufgabe ändert oder ein neuer Termin
entsteht, soll die Benachrichtigung dazu dasselbe Datum kennen. An zwei Stellen
ist das heute nicht so: Schließt jemand eine wiederkehrende Aufgabe ab, entsteht
der Folgetermin ohne Benachrichtigung. Und verschiebt jemand eine
Pflegeerinnerung um ein paar Tage, wird nur die Verschiebung vermerkt; die
offene Aufgabe und ihre Benachrichtigung behalten den alten Stand. Die Folge ist
dieselbe wie bei #548, #619 und #622: Die App mahnt etwas an, das nicht mehr
fällig ist, oder schweigt zu etwas, das fällig wird.

Das Feature führt diese zwei Stellen über den einen
`NotificationPropagationService`, mit dessen Regel, dass ein wiederholter Lauf
keine zweite Benachrichtigung erzeugt. Es ist am 2026-12-25 aus F-8 abgeteilt
worden, weil F-8s Zählung (b) diese Stellen nicht sieht: Sie schreiben keine
Benachrichtigung am Besitzer vorbei, sie rufen ihn gar nicht auf. Eine dritte
Stelle, das Nachrücken abhängiger Aufgaben, ist am selben Tag gestrichen worden,
weil die App keine Aufgaben-Abhängigkeiten anlegt.

## Acceptance criteria

- ~~**acceptance-1**~~ Gestrichen am 2026-12-25 (Betreiberentscheidung): Nichts in der App legt eine Abhängigkeit zwischen Aufgaben an, der Fall tritt nicht ein. Die Nummer wird nicht neu vergeben.
- [x] **acceptance-2** Nach dem Abschluss einer wiederkehrenden Aufgabe bekommt der Folgetermin an seinem Fälligkeitstag eine In-App-Benachrichtigung mit seinem Datum, vorher keine. Empfänger ist die Person, die an der Serie handelt, sonst die zugewiesene, sonst jedes Mitglied, das Aufgaben bearbeiten darf. (Wortlaut am 2026-12-31 an die neuere Betreiberentscheidung zu #3473 angepasst; bis dahin: Benachrichtigung sofort beim Anlegen, ohne Vorgänger-Empfänger und Zuweisung keine.)
- [x] **acceptance-3** Verschiebt jemand eine Pflegeerinnerung um N Tage, stehen die offene Aufgabe und eine vorhandene Benachrichtigung danach auf dem späteren von heute und der bisherigen Fälligkeit, plus N (überfällig oder heute fällig: heute + N; noch nicht fällig: Fälligkeit + N — ein Verschieben zieht nie vor); bis dahin erscheint die Erinnerung weder in der Tagesübersicht noch wird sie eskaliert. Gab es keine Benachrichtigung, wird keine angelegt. Das gilt auch für eine von F-30 mangels Bedarf verschobene Gießaufgabe: Das Verschieben durch den Nutzer ersetzt die Verschiebung von F-30 — Vermerk und gemerkter Ursprungstermin entfallen, und bis zum neuen Datum verschiebt F-30 die Aufgabe weder erneut noch zieht es sie vor.
- [x] **acceptance-4** Derselbe Vorgang, zweimal ausgeführt, erzeugt auf beiden Kanten keine zweite Benachrichtigung: Dieselbe Verschiebung (gleicher Tag, gleiches N) ein zweites Mal lässt Aufgabe und Benachrichtigung unverändert; die Wiederholung eines Abschlusses mit derselben Kennung legt keinen zweiten Folgetermin und keine zweite Benachrichtigung an.

## Test hooks

- **acceptance-1** — entfällt, Kriterium am 2026-12-25 gestrichen (kein Schreiber für `task_blocks`) — skipped
- **acceptance-2** — `src/backend/tests/unit/domain/services/test_every_task_path_announces_the_due_day.py::test_the_next_occurrence_is_told_on_its_day_to_the_decided_recipient` (drei Empfängerfälle; das Verhalten kam mit #3473, der Test war deshalb gegen den Ausgangsstand nicht rot) (belegt am 2026-12-31) — passing
- **acceptance-3** — `src/backend/tests/unit/domain/services/test_moved_dates_reach_task_and_notification.py` (Zeile „snooze“ der Tabelle, `::test_the_users_day_replaces_the_rain_deferral`, `::test_without_a_notification_none_is_created`, `::test_a_reminder_moved_ahead_is_not_overdue_any_more`) und `test_postponed_care_is_done_once.py::test_a_postponed_reminder_is_silent_until_its_day` (Tagesübersicht, Eskalation, Bodenwasser-Bilanz); rot gegen den Ausgangsstand für „noch nicht fällig“; Spec REQ-022 v3.6 (belegt am 2026-12-31) — passing
- **acceptance-4** — Schlummer-Kante: `src/backend/tests/unit/domain/services/test_moved_dates_reach_task_and_notification.py::test_the_same_change_twice_counts_once` (rot gegen den Ausgangsstand); Folgetermin-Kante: `test_every_task_path_announces_the_due_day.py::test_a_replayed_completion_leaves_one_follow_up_and_one_notice` (Wache, per Mutation rot); Mandant: `src/backend/tests/unit/domain/services/test_moved_dates_reach_task_and_notification.py::test_no_tenant_or_a_foreign_one_moves_nothing` (belegt am 2026-12-31) — passing

## Consistency notes

**Lauf 2026-12-25** (`feature-consistency-reviewer`, gegen `a4e1dca56` und den Arbeitsstand des Planungs-Branches; nur gelesen, kein Test gelaufen). Verdikt des Agenten: blockiert, bis vier Punkte geklärt sind. Alle vier sind am selben Tag entschieden und eingearbeitet (Issue #1061, fünfte Runde); der Schlusslauf über den neuen Wortlaut steht am Ende dieser Notizen.

**Existiert eine Benachrichtigungszeile?** Abhängige Aufgabe: Der Fall tritt nicht ein, acceptance-1 ist gestrichen. Folgetermin: Es existiert keine Zeile, `_create_next_recurring_task` umgeht `_propagate_created`; acceptance-2 verlangt damit eine neue Benachrichtigung und nennt jetzt den Empfänger. Pflegeaufgaben tragen keine `recurrence_rule`, die Kante betrifft nur generische Aufgaben. Verschobene Pflegeerinnerung: Eine Zeile `care.<typ>:{pflanze}` existiert nur, wenn ein Nutzer sie ausgelöst hat (`notification_propagation_service.py:378-384`); acceptance-3 sagt deshalb, was ohne Zeile gilt.

**Überschneidung mit F-9 (proceed).** Belegt: Beide fassen `_create_next_recurring_task` an. F-37 besitzt das sichtbare Verhalten — der Folgetermin bekommt eine Benachrichtigung, nach dem Commit, best-effort. F-9 besitzt Ort und Atomarität (Spawn und derselbe Propagationsaufruf in der Transaktion) und die Wiederholung mit derselben Kennung (F-9 acceptance-7). Wer als Zweiter landet, hält den Test des Ersten grün. Zusammenlegen wäre schlechter: F-9 läge dann bei acht Kriterien, und F-37 behielte zwei. Die frühere Festlegung „F-9 besitzt den Folgetermin, F-37 prüft nur“ trug nicht, weil kein Kriterium von F-9 verlangt, dass der Folgetermin eine Benachrichtigung bekommt.

**Überschneidung mit F-30 (proceed).** Belegt: F-30 acceptance-5 lässt eine Regenverschiebung bei einer Neuberechnung aus anderem Anlass stehen; ein Schlummern liefe durch denselben Umterminierer. Betreiberentscheidung 2026-12-25 (Issues #1061, #3266): Das Schlummern durch den Nutzer ersetzt die Regenverschiebung; es ist eine Handlung des Nutzers, keine Neuberechnung, und F-30 acceptance-5 bleibt unverändert. Der Satz steht in acceptance-3. Reihenfolge: F-30 (Sprint 6) vor F-37.

**Überschneidung mit F-8 (proceed).** Belegt: Beide laufen durch `_retime_care_task` und prüfen dieselbe Idempotenz-Regel an verschiedenen Kanten. Getrennt nach Auslöser: Was die Engine ändert (Phase, gelerntes Intervall), gehört F-8; was ein Nutzer verschiebt oder was neu angelegt wird, gehört F-37. Zusammenlegen wäre schlechter, weil F-8 zu drei Vierteln geliefert ist.

**Überschneidung mit F-7 (proceed).** Belegt: F-7 acceptance-2 ersetzt die Datumsarithmetik des Schlummerns (`care_reminder_engine.py:600-601`), F-37 zieht nach dem neuen Datum nach. Verschiedene Arbeit an derselben Stelle, Reihenfolge frei; F-7 trägt F-37s Test in seiner Paritätswache (F-7 acceptance-5).

**Überschneidung mit F-24 (proceed).** Belegt: F-24 acceptance-2 bietet „Verschieben“ im Pflege-Widget an und ruft dieselbe Route (`care_reminders/router.py:174-187`). F-37 ändert, was der Aufruf bewirkt (Aufgabe und Benachrichtigung ziehen nach), nicht den Vertrag. Eine regenverschobene Aufgabe zeigt das Widget nicht; nach einem Schlummern ist sie nicht mehr regenverschoben und erscheint dort zu ihrem neuen Datum. Zusammenlegen scheidet aus: F-24 ist Oberfläche (R-21), F-37 Dienstverhalten.

**Das neue Datum (Lesart der Planung, widerrufbar).** REQ-022 `:1385` sagt „Fälligkeit + N“, die Engine rechnet „Tag des Verschiebens + N“ (`care_reminder_engine.py:598-601`, `care_reminder_service.py:1828-1836`). acceptance-3 folgt dem, was die Pflege-Übersicht heute zeigt; REQ-022 ist beim Umsetzen anzugleichen.

**Vom Agenten nicht geprüft.** Testkörper der genannten Suiten; `CareReminderEngine._get_interval_days`; ob `task_blocks`-Kanten außerhalb von `src/` entstehen (Seeds, Import eines Archivs); Frontend.

**Schlusslauf 2026-12-25 (dritter Lauf, über den Endstand der Kriterien).** Verdikt needs-edit, eingearbeitet. Kein Widerspruch zu F-8 acceptance-5 und F-30 acceptance-5: Nach dem Ersetzen ist die Aufgabe nicht mehr verschoben, und `_compute_care_reschedule` liefert bei `SNOOZED` wieder das Schlummer-Datum (`care_reminder_service.py:1051-1062, :2333-2360`). Die Lücke lag bei F-30 selbst: Der nächste Bedarfslauf hätte die geschlummerte Aufgabe neu verschoben oder vorgezogen; acceptance-3 regelt das jetzt (Lesart der Planung, aus der Betreiberentscheidung „Schlummern gewinnt“ abgeleitet, widerrufbar). acceptance-4 sagt, was „wiederholter Lauf“ je Kante heißt. Ob eine regenverschobene Aufgabe in der Oberfläche überhaupt einen Schlummer-Knopf erreicht, ist nicht geprüft.


**Betreiberentscheidung 2026-12-25 (sechste Runde, Issue #1061): Schlummer-Datum.** Das neue Datum ist der spätere von heute und der bisherigen Fälligkeit, plus N. Das ersetzt die Lesart der Planung „Tag des Verschiebens + N“ im Absatz „Das neue Datum“ oben: Für überfällige und heute fällige Erinnerungen ändert sich nichts gegenüber dem heutigen Code, für noch nicht fällige rechnet er künftig ab der Fälligkeit. REQ-022 `:1385` („Fälligkeit + N“) wird beim Umsetzen angeglichen. Der doppelte Folgetermin nach dem Wiederöffnen ist Issue #3367 und soll vor diesem Sprint behoben sein, weil acceptance-2 ihm sonst eine zweite Benachrichtigung gäbe.


## Risks

- Weitere Stellen derselben Art sind bekannt und nicht Teil dieses Features: Das Abhaken einer Pflegeaufgabe über die Aufgabenliste legt die nächste Gießaufgabe ohne Ankündigung an (`care_reminder_service.py:1554-1565`) — das fällt F-9 zu (beide Bestätigungswege kündigen an, Betreiberentscheidung 2026-12-25). Anlegen ohne Propagation bei Workflow-Aufgaben (`task_service.py:1082`), Klonen (`:2269`) und `:2879`, Termin ohne Propagation bei ruhenden Aufgaben (`:2856-2861`) und beim Wiederöffnen (`:2479`) sind ausgeschlossen und nicht einzeln geprüft.
- Die Stellen sind per Suche gefunden worden, nicht durch einen Scanner; das Phase-0-Inventar (§4.2) sagt selbst, dass die Zählung (b) sie nicht sieht.
- acceptance-2 bringt eine Benachrichtigung, die heute niemand bekommt; der Empfänger „wer die Benachrichtigung der abgeschlossenen Aufgabe hatte“ muss beim Abschluss noch auflösbar sein (heute nur `CompletionActor | None`, `task_service.py:1857-1881`).
- Die Mandanten-Hälfte der alten acceptance-4 gilt schon; ihr Test ist eine Wache und braucht die Gegenprobe.
- Ein Abschluss nach dem Wiederöffnen legt nach Lesart des Konsistenzlaufs einen zweiten Folgetermin an (F-9, Risks) und bekäme mit acceptance-2 auch eine zweite Benachrichtigung.

## References

- Roadmap-Item R-15; abgeteilt aus F-8 (`unify-notification-propagation.md`)
- `spec/decisions/ADR-008-task-care-notification-consolidation.md` (Grenze 3, `:22-25`)
- `.audits/adr-008-phase-0-inventory/2026-09-01-inventory.md` §4.2
- Issue #1061
