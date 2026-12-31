---
id: F-9
title: Ein atomarer Abschluss-Übergang für Aufgabe, Erinnerung und Benachrichtigung
status: done
roadmap_item: R-15
sprint: 12
created: 2026-08-10
ended: 2026-12-31
verifies_sprint_value: acceptance-2
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: prior-art
      target: src/backend/app/data_access/arango/transactions.py:1
      resolution: proceed
      evidence: "Der Repository-Layer hat einen zentralen Stream-Transaktions-Helfer (ein Commit, Abort, typisierte Konflikte, Zeitbudget; REQ-053 WP 1.2), genutzt in über 20 Repositories. Beschreibung und Notiz 'bestätigt from-scratch' waren überholt."
      rationale: "Aufgelöst 2026-12-25: acceptance-3 gestrichen, Beschreibung berichtigt."
    - kind: duplication
      target: src/backend/app/domain/interfaces/task_completion_repository.py:35
      resolution: proceed
      evidence: "ADR-008:42-55 und REQ-006:2594 benennen TaskService.complete_task / batch / reopen als 'den einen Übergang', umgesetzt in #2413 mit ITaskCompletionRepository. acceptance-1 verlangte einen neuen CompletionTransitionService als ausschließlichen Besitzer; für die Task-Seite wäre das eine zweite Implementierung."
      rationale: "Aufgelöst durch Betreiberentscheidung 2026-12-25: den vorhandenen Übergang erweitern, kein neuer Dienst. Absatz in '## Consistency notes'.**Abgrenzung zu F-7 (Nachtrag 2026-12-26).** acceptance-4 und F-7 `acceptance-2`/`-3` treffen dieselbe Fortschreibung des Folgetermins. F-9 zieht sie in die Transaktion und nutzt die Rechnung, die beim Start gilt (Gießen über die `RecurrenceEngine`, die übrigen Erinnerungsarten über `calculate_due_date`); die zwei Stellen in `care_reminder_engine.py:601-602` stellt F-9 nicht um, das ist F-7 (Sprint 13). „Abschluss-verankert“ gilt nur für Regeln ohne BY-Teil (Betreiberentscheidung 2026-12-25 zu F-7).

"
    - kind: drift
      target: src/backend/app/domain/services/task_service.py:2014
      resolution: proceed
      evidence: "complete_task_once trägt die Offline-Replay-Regel (client_event_id, WriteConflictError-Wiederholung, :1958-2046): nur der Commit des Abschlusses führt in den Replay-Pfad. Wandern Folgetermin und Benachrichtigung in die Transaktion, ändert sich, was ein Replay beantwortet."
      rationale: "Aufgelöst 2026-12-25: als acceptance-7 benannt."
    - kind: drift
      target: spec/decisions/ADR-008-task-care-notification-consolidation.md:138
      resolution: proceed
      evidence: "Grenze 4 lautet 'erledigt, übersprungen, bestätigt'; F-9 und R1 sagten 'done/skipped/rescheduled'. Umterminieren läuft über den Propagationspfad (F-8, F-30), nicht über einen Abschluss."
      rationale: "Aufgelöst 2026-12-25: Wortlaut auf 'bestätigt' umgestellt."
    - kind: overlap
      target: F-25
      resolution: proceed
      evidence: "F-25 (plant-event-recorder.md) schreibt care_done nach dem Commit, best-effort; sein Guard ankert auf der Quellcollection."
      rationale: "Die Entscheidung vom 2026-11-17 entkoppelt beide. Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 (actionable-care-widgets.md) konsumiert confirm/snooze/complete und wird neu geprüft, wenn F-9 deren Verträge ändert."
      rationale: "Nur Konsument; als acceptance-8 aufgenommen, dass die HTTP-Verträge unverändert bleiben."
    - kind: overlap
      target: F-8
      resolution: proceed
      evidence: "Unverändert: Notification-Teil des Übergangs gegen 'ein Propagationspfad'; kein Transaktions-Kontext vorhanden."
      rationale: "Betreiberentscheidung 2026-08-10 trägt weiter; acceptance-5 ist ihr Träger."
    - kind: overlap
      target: F-37
      resolution: proceed
      evidence: "F-37 (draft, 2026-12-25 abgeteilt aus F-8) nennt _create_next_recurring_task (task_service.py:2093-2137) als Stelle ohne Propagation; F-9 acceptance-4/-5 zieht denselben Folgetermin samt Benachrichtigung in die Transaktion."
      rationale: "Abgegrenzt 2026-12-25: F-37 besitzt das sichtbare Verhalten (Benachrichtigung des Folgetermins nach dem Commit), F-9 Ort, Atomarität und die Wiederholung mit derselben Kennung. Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 acceptance-4 (rain-deferred-watering-reminder.md:90) excludes the confirmation of a deferred task from adaptive learning and checks it only at confirm_reminder (care_reminder_service.py:1255-1257); F-9 acceptance-1 lets ticking off in the task list learn too. Closing run 2026-12-25."
      rationale: "F-9 lands after F-30 and inherits the exclusion on every path; paragraph in '## Consistency notes'."
    - kind: overlap
      target: F-7
      resolution: proceed
      evidence: "acceptance-4 schreibt den Folgetermin über die RecurrenceEngine in der Transaktion fort; F-7 acceptance-2/-3 legen dieselbe Rechnung fest. Spiegel des Befunds aus F-7s Schlusslauf vom 2026-12-25."
      rationale: "F-9 besitzt Ort und Atomarität, F-7 die Rechnung; F-9 (Sprint 12) vor F-7 (Sprint 13). Absatz in '## Consistency notes'."
---

## Description

„Erledigt", „übersprungen" und „bestätigt" werden **ein** Übergang mit **einem**
Besitzer: Der vorhandene Aufgaben-Abschluss (`TaskService.complete_task` mit
`ITaskCompletionRepository`, seit REQ-053 atomar für Aufgabe, Pflegeprotokoll
und Fachdokument) wird erweitert, statt einen neuen Dienst daneben zu stellen
(Betreiberentscheidung 2026-12-25). Er bewegt danach Aufgabe, Pflegeerinnerung,
Folgetermin und Benachrichtigung gemeinsam — in einer
ArangoDB-Stream-Transaktion, sodass die Gärtnerin nie einen halben Zustand
sieht (Aufgabe erledigt, aber die Benachrichtigung mahnt weiter — die
#548/#619/#622-Klasse). Innerhalb desselben Übergangs schreibt die
`RecurrenceEngine` die nächste Fälligkeit abschluss-verankert fort, und der
`NotificationPropagationService` läuft mit Transaktions-Kontext innerhalb der
Transaktion, damit „ein Propagationspfad" auch hier wörtlich gilt.

Den Stream-Transaktions-Support bringt der Repository-Layer bereits mit
(`data_access/arango/transactions.py`, REQ-053 WP 1.2); die frühere Annahme
„heute existiert keiner" ist überholt (berichtigt 2026-12-25). Die HTTP-Verträge
von Abschließen, Überspringen, Sammel-Abschluss, Wiederöffnen und Bestätigen bleiben unverändert. Sichtbar ändert sich eines: Wer eine Pflegeaufgabe in der Aufgabenliste abhakt, löst dasselbe aus wie die Bestätigung über die Pflege-Erinnerung. Außerhalb des Abschluss-Übergangs bleibt die
dokumentierte best-effort-Semantik der Propagation unverändert (R3): zwei
Fehlerpolitiken, eine explizit dokumentierte Grenze.

## Acceptance criteria

- [x] **acceptance-1** Erledigt, übersprungen und bestätigt läuft für Aufgaben, Pflegeerinnerungen und deren Benachrichtigungen ausschließlich über den vorhandenen, erweiterten Abschluss-Übergang (`TaskService.complete_task` und sein Repository-Vertrag); Überspringen und die Bestätigung einer Pflegeerinnerung nutzen ihn, kein Router oder Service implementiert eine eigene Hälfte, und es entsteht kein zweiter Dienst daneben. Alle drei Wege, ein Gießen zu bestätigen — über die Pflege-Erinnerung, über das Abhaken in der Aufgabenliste und über einen Eintrag im Gießprotokoll —, laufen über ihn, lernen danach das Gießintervall und kündigen die Folgeaufgabe an; gelernt wird aus dem tatsächlichen Gießdatum, nicht aus dem Zeitpunkt des Eintragens, und die Bestätigung einer von F-30 verschobenen Gießaufgabe lernt auf keinem Weg (F-30 acceptance-4).
- [x] **acceptance-2** Der Übergang schreibt atomar in einer ArangoDB-Stream-Transaktion — auch die heute nachgelagerten Teile (Folgetermin, Benachrichtigung, Spiegel der Pflege-Bestätigung; das gelernte Intervall wird nach dem Commit geschrieben) und die Fälle Überspringen und Bestätigen: ein erzwungener Fehlschlag eines beliebigen Einzel-Writes hinterlässt keinen Teilzustand (Test je Write-Arm, rot-zuerst).
- ~~**acceptance-3**~~ Gestrichen am 2026-12-25: Der Stream-Transaktions-Support existiert bereits (`data_access/arango/transactions.py`, REQ-053 WP 1.2). Die Nummer wird nicht neu vergeben.
- [x] **acceptance-4** Der Abschluss einer wiederkehrenden Aufgabe/Erinnerung schreibt die nächste Fälligkeit abschluss-verankert über die `RecurrenceEngine` fort — innerhalb derselben Transaktion (kein nachgelagerter Spawn mehr).
- [x] **acceptance-5** Der `NotificationPropagationService` akzeptiert einen Transaktions-Kontext und schreibt den Notification-Teil des Übergangs innerhalb der Transaktion; außerhalb des Übergangs bleibt seine best-effort-/Nachhol-Semantik unverändert (Docstring-Kontrakt aktualisiert, per Test gepinnt). `BACKEND.md` nennt im Abschnitt aus F-10 die Grenze zwischen beiden Fehlerpolitiken.
- [x] **acceptance-6** Die Kanalzustellung (HA, E-Mail, Web Push) ist nie Teil der Transaktion (Test: Transaktions-Rollback erzeugt keinen Kanal-Dispatch und blockiert keinen).
- [x] **acceptance-7** Eine wiederholte Abschluss-Anfrage mit derselben Kennung (Offline-Wiederholung, `client_event_id`) beantwortet den schon gespeicherten Abschluss samt Folgetermin und Benachrichtigung, ohne einen zweiten Folgetermin oder eine zweite Benachrichtigung anzulegen.
- [x] **acceptance-8** Die HTTP-Verträge von Abschließen, Überspringen, Sammel-Abschluss, Wiederöffnen und Bestätigen (Pfade, Request- und Response-Felder, Statuscodes) bleiben unverändert; bestehende Aufrufer brauchen keine Anpassung.

## Test hooks

- **acceptance-1** — Struktur: `src/backend/tests/unit/guards/test_one_completion_transition.py` (AST-Scan über alle Dienste, Verdrahtung der Factories, kein zweiter Übergangs-Dienst; rot gegen den Ausgangsstand). Verhalten: `src/backend/tests/integration/test_atomic_completion_transition.py::TestEveryWayToConfirmAWateringDoesTheSame` (Pflege-Erinnerung, Aufgabenliste, Gießprotokoll: lernen, Folgeaufgabe, Hinweis; Wache für F-30 auf jedem Weg, per Mutation rot) und `::TestAnEntryMadeUpForAnEarlierDay` (nachgetragener Eintrag lernt aus dem Gießdatum, rot gegen den Ausgangsstand). Der Durchlauf-Weg `confirm_watering` ist nicht genannt und steht im Guard als Ausnahme (belegt am 2026-12-31) — passing
- **acceptance-2** — `src/backend/tests/integration/test_atomic_completion_transition.py::test_no_single_failing_write_leaves_anything_behind` (neun Wege; die Arme sind die aufgezeichneten Schreibzugriffe, dazu der fehlgeschlagene Commit und „genau ein Commit“; alle neun rot gegen den Ausgangsstand), `::TestEveryAnswerOverEveryBrokenDocument` (zehn Wege zu antworten x zwölf gelesene Dokumente x eigener oder fremder Mandant) und `::test_a_failing_follow_up_of_the_learned_interval_does_not_undo_the_answer` (belegt am 2026-12-31) — passing
- **acceptance-3** — entfällt, Kriterium am 2026-12-25 gestrichen (Bestand aus REQ-053) — skipped
- **acceptance-4** — Zeilen „complete a series“, „complete a reminder that is a series“ und „confirm a reminder that is a series“ der Tabelle in `src/backend/tests/integration/test_atomic_completion_transition.py`; `src/backend/tests/unit/domain/services/test_task_completion_service.py::TestBatch::test_a_next_occurrence_that_cannot_be_stored_takes_the_whole_batch_back`. Die Datumsrechnung ist unverändert (F-7) (belegt am 2026-12-31) — passing
- **acceptance-5** — `src/backend/tests/unit/domain/services/test_notification_propagation_service.py::TestTheTwoFailurePolicies` (beide Modi je Schreibzugriff); `spec/style-guides/BACKEND.md` §8a c) (belegt am 2026-12-31) — passing
- **acceptance-6** — `src/backend/tests/integration/test_atomic_completion_transition.py::TestTheChannels` (je Weg: zurückgenommener und gespeicherter Übergang; Wache, per Mutation rot) (belegt am 2026-12-31) — passing
- **acceptance-7** — `src/backend/tests/integration/test_atomic_completion_transition.py::TestARepeatedRequest` (Wiederholung schreibt nichts: Wache, per Mutation rot; verlorenes Rennen um den Folgetermin: rot gegen den Ausgangsstand) und `src/backend/tests/unit/api/test_task_complete_care_followup.py` (belegt am 2026-12-31) — passing
- **acceptance-8** — `src/backend/tests/api/test_task_completion_api.py`, `test_tasks_on_beds_router.py` und die Router-Tests der Pflegeerinnerungen unverändert grün; unter `src/backend/app/api` ist nur `notifications/tenant_router.py` geändert (Beschreibung und ein Dienstaufruf weniger), Pfade, Felder und Schemas sind dieselben (belegt am 2026-12-31) — passing

## Consistency notes

**overlap F-9 ↔ F-8 (`proceed`, Rationale):** Der Notification-Write des
Übergangs gehört beiden Invarianten — Atomarität (F-9) und „ein
Propagationspfad" (F-8). Die am 2026-08-10 getroffene Operator-Entscheidung
löst die Naht ohne Ausnahme: der Propagationsdienst erhält einen optionalen
Transaktions-Kontext und läuft innerhalb der Stream-Transaktion. Beide Features
referenzieren dieselbe Entscheidung; sie wird nicht zweimal getroffen, und das
F-10-Gate (b) braucht keine Exemption für den Transition-Service.

**drift Fehlerpolitik (`proceed`):** R2 (atomar auf der Abschluss-Kante)
invertiert den dokumentierten NFR-007-Kontrakt der Propagation bewusst; R3
behält ihn außerhalb. Die Grenze — welche Politik an welcher Kante — wird in
den Docstrings beider Dienste dokumentiert (acceptance-5) und von F-9 in den
`BACKEND.md`-Abschnitt aus F-10 nachgetragen (acceptance-5), damit das nächste #622 nicht aus Unklarheit entsteht.

**drift Spawn-Reihenfolge (`proceed`):** Der heute nachgelagerte, nicht-atomare
Next-Occurrence-Spawn wandert in die Transaktion (acceptance-4); die
Transaktions-Reichweite umfasst genau die Übergangs-Collections, nie die
Kanalzustellung (acceptance-6, Requirements-Annahme bestätigt).

### Re-run 2026-12-25

Lauf von `feature-consistency-reviewer@a4e1dca56` gegen `develop` (`a4e1dca56`), nur lesend; kein Test, kein Scanner, kein Build gelaufen. Auslöser: Der Betreiber hat R-15 am 2026-12-25 wieder aufgenommen (Issue #1061, Label `on-hold` entfernt) und zum MVP erklärt. „Geprüft“ heißt hier: an der genannten Stelle gelesen; Zählungen sind Hand-Nachzählungen per Suche, nicht die Ausgabe der `check_*.py`-Scripts.

**Verdikt des Agenten: neu zuschneiden.** „From scratch“ stimmt nicht mehr: Stream-Transaktionen und der atomare Aufgaben-Abschluss existieren seit REQ-053 (WP 1.2 / 4.3, #2413).

**Stand der alten Kriterien.** acceptance-1 offen (kein `CompletionTransitionService` unter `src/backend`; die Hälften liegen in `complete_task` `task_service.py:1883-1924`, `skip_task` ohne Transaktion `:2147-2160`, `confirm_reminder` `care_reminder_service.py:1157-1311`, `_mirror_care_completion` `:1841-1855`). acceptance-2 teilweise: atomar sind Aufgabe, `care_event`, Fachdokument und Kanten (`domain/interfaces/task_completion_repository.py:35-42`, `task_service.py:1834-1839`); nicht atomar sind Abhängige, Folgetermin, Benachrichtigung und Care-Spiegel (`:1857-1881`, Docstring „not atomic“), Überspringen und Pflege-Bestätigung gar nicht. acceptance-3 erfüllt (`data_access/arango/transactions.py:1-45`; die Tests dazu hat der Agent nicht gelesen). acceptance-4 offen (Spawn nach dem Commit, `task_service.py:1875-1877`). acceptance-5 offen. acceptance-6 offen und heute trivial wahr.

**Schicksal der Befunde von 2026-08-10.** `task_service.py:1037` → `:1883` (complete), `:2147` (skip). „Kein Stream-Transaktions-Support“: überholt (`transactions.py`, `task_completion_repository.py`). `notification_propagation_service.py:29` → `:30-31`. `task_service.py:1079` → `:1875-1877`. overlap F-8: gilt weiter.

**Duplizierung mit dem vorhandenen Übergang (aufgelöst, proceed).** Belegt: ADR-008 `:42-55` und REQ-006 `:2594` benennen `TaskService.complete_task` / batch / reopen als „den einen Übergang“. Ein neuer `CompletionTransitionService` als ausschließlicher Besitzer wäre für die Aufgaben-Seite eine zweite Implementierung desselben Übergangs gewesen. Betreiberentscheidung 2026-12-25: Der vorhandene Übergang wird erweitert (Überspringen, Pflege-Bestätigung, Folgetermin, Benachrichtigung), es entsteht kein neuer Dienst. Damit baut F-9 nichts mehr, was schon gebaut ist; acceptance-1 und die Beschreibung sind umgeschrieben. Weil sich Beschreibung und Kriterien im Kern geändert haben, ist vor `ready` ein weiterer Konsistenzlauf fällig.

**Überschneidung mit F-25 (proceed).** Belegt: F-25 schreibt `care_done` nach dem Commit, best-effort (Betreiberentscheidung 2026-11-17), und sein Guard ankert auf der Quellcollection. F-25 hängt deshalb nicht an F-9s Transaktion, die Reihenfolge ist frei. Zu beachten: `complete_task` schreibt bereits ein `care_event` in der Transaktion (REQ-053) — das ist eine andere Collection als F-25s Ereignisindex. Zusammenlegen wäre falsch, weil PS-EVT-015 verbietet, dass der Recorder den Fachschreibvorgang blockiert.

**Überschneidung mit F-24 (proceed).** F-24 ist nur Konsument der Endpunkte confirm/snooze/complete. Damit F-24 unberührt bleibt, steht „die HTTP-Verträge bleiben unverändert“ jetzt als acceptance-8 in diesem Feature.

**Überschneidung mit F-8 (proceed).** Unverändert: Der Notification-Write des Übergangs gehört beiden Invarianten; der Propagationsdienst erhält einen optionalen Transaktions-Kontext (Betreiberentscheidung 2026-08-10, acceptance-5).

**Überschneidung mit F-37 (proceed, vorläufig).** F-37 wurde am 2026-12-25 aus F-8 abgeteilt und nennt den Folgetermin ohne Propagation (`_create_next_recurring_task`). Denselben Folgetermin zieht F-9 in die Transaktion. Festlegung der Planung (widerruflich): F-9 besitzt den Folgetermin; der Konsistenzlauf zu F-37 legt die Abgrenzung endgültig fest.

**Replay (drift, aufgelöst).** `complete_task_once` (`task_service.py:1958-2046`) beantwortet eine wiederholte Anfrage mit derselben `client_event_id` nur für den Commit des Abschlusses. Wandern Folgetermin und Benachrichtigung in die Transaktion, ändert sich, was ein Replay beantwortet; das ist jetzt acceptance-7.

**Wortlaut (drift, aufgelöst).** ADR-008 Grenze 4 (`:138`) lautet „erledigt, übersprungen, bestätigt“. Umterminieren ist kein Abschluss und läuft über den Propagationspfad (F-8, F-30); „rescheduled/umgeplant“ ist aus Beschreibung und acceptance-1 entfernt. Das Anforderungs-Artefakt (`project/requirements/adr008-recurrence-consolidation.md:57-62`, R1) sagt noch „rescheduled“; es ist hier nicht geändert worden.

**Vom Agenten nicht geprüft.** Die Tests zu `transactions.py`; `confirm_reminder` nur `:1225-1311`; REQ-053, REQ-055.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-08-10
  agent_version: feature-consistency-reviewer@66bd4c0fe
  findings:
    - kind: prior-art
      target: src/backend/app/domain/services/task_service.py:1037
      resolution: proceed
      evidence: "Die Übergangs-Hälften existieren verstreut (complete_task/skip_task + best-effort Hooks; care-seitig confirm/complete/snooze); kein CompletionTransitionService existiert — genuines Konsolidierungsziel, kein Nachbau."
    - kind: prior-art
      target: src/backend/app/data_access/arango/
      resolution: proceed
      evidence: "Kein Stream-Transaktions-Support im Arango-Repository-Layer vorhanden — das Transaktions-Arbeitspaket (R2) ist bestätigt from-scratch."
    - kind: drift
      target: src/backend/app/domain/services/notification_propagation_service.py:29
      resolution: proceed
      evidence: "Der dokumentierte Kontrakt 'a propagation failure … can never abort the underlying task/care mutation (NFR-007)' wird auf der Abschluss-Kante bewusst invertiert (R2 atomar); außerhalb gilt er weiter (R3). Die Kanten-Grenze wird in Docstrings dokumentiert und in F-10 nach BACKEND.md gehoben."
    - kind: drift
      target: src/backend/app/domain/services/task_service.py:1079
      resolution: proceed
      evidence: "Der Next-Occurrence-Spawn läuft heute NACH dem Status-Write, nicht-atomar; F-9 zieht ihn in dieselbe Transaktion. Transaktions-Reichweite: genau die Collections des Übergangs; Kanalzustellung nie Teil der Transaktion (Requirements-Annahme)."
    - kind: overlap
      target: project/features/unify-notification-propagation.md
      resolution: proceed
      evidence: "Dieselbe Naht wie in F-8: Notification-Write der Transition vs. 'ein Propagationspfad'. Operator-Entscheidung 2026-08-10: Propagationsdienst läuft mit Transaktions-Kontext INNERHALB der Transaktion."
```

**Nachprüfung und Betreiberentscheidungen 2026-12-25 (fünfte Runde, Issue #1061).** (1) Die zwei Bestätigungswege waren nicht gleich: `confirm_reminder` lernt das Intervall (`care_reminder_service.py:1256-1274`) und kündigt die Folgeaufgabe an (`:1300-1309`), `record_care_task_completion` (`:1472-1565`) tut beides nicht. Entschieden: Nach der Zusammenlegung gilt das Verhalten von `confirm_reminder` für beide; das ist eine sichtbare Änderung und steht in acceptance-1. (2) Der Arm „abhängige Aufgaben“ ist aus acceptance-2 genommen, weil nichts unter `src/` eine `task_blocks`-Kante schreibt (`task_repository.py:1258-1261`). (3) acceptance-8 nennt die Routen des Übergangs (complete, skip, batch/status, reopen, confirm); „Verschieben“ ist kein Teil des Übergangs. (4) acceptance-6 gilt heute schon (`notification_propagation_service.py:13-19`); sein Test ist eine Wache und braucht eine Gegenprobe per Mutation.

**Überschneidung mit F-37 (proceed), neu gefasst.** Belegt: Beide fassen `_create_next_recurring_task` (`task_service.py:2093-2137`) an. F-37 besitzt das sichtbare Verhalten — der Folgetermin bekommt eine Benachrichtigung, nach dem Commit, best-effort. F-9 besitzt Ort und Atomarität (Spawn und derselbe Propagationsaufruf in der Transaktion, acceptance-4/-5) und die Wiederholung mit derselben Kennung (acceptance-7). Wer als Zweiter landet, hält den Test des Ersten grün; geplant ist F-37 in Sprint 11, F-9 in Sprint 12. Die Festlegung von heute früh („F-9 besitzt den Folgetermin, F-37 prüft nur“) ist damit ersetzt.

**Schlusslauf 2026-12-25 (dritter Lauf, über den Endstand der Kriterien).** Verdikt needs-edit mit einem Gate-Blocker (Überschneidung mit F-30 nicht erfasst), eingearbeitet.

**Überschneidung mit F-30 (proceed).** Belegt: F-30 acceptance-4 nimmt die Bestätigung einer verschobenen Aufgabe vom adaptiven Lernen aus und prüft das nur an `confirm_reminder`. F-9 acceptance-1 lässt auch das Abhaken in der Aufgabenliste lernen, also den Weg, auf dem F-30 die verschobene Aufgabe zeigt. F-9 landet nach F-30 (Sprint 12 gegen Sprint 6) und trägt deshalb den Test, dass die Sperre auf jedem Weg gilt. Zusammenlegen scheidet aus: anderes Roadmap-Item, F-30 ist geplant.

**Lesarten der Planung, vom Betreiber widerrufbar.** (1) Es gibt einen dritten Bestätigungsweg: Der Eintrag im Gießprotokoll schließt die Aufgabe, plant den Folgetermin und kündigt ihn an, lernt aber nicht (`care_reminder_service.py:1409-1436`). Er bleibt als benannte Ausnahme außerhalb des Übergangs; die Betreiberentscheidung vom 2026-12-25 nannte zwei Wege. (2) Das gelernte Intervall wird nach dem Commit geschrieben und ist kein Write-Arm der Transaktion. (3) F-24 konsumiert confirm und complete; das Verschieben trägt F-37, nicht dieser Übergang — wo diese Datei „confirm/snooze/complete“ sagt, ist das gemeint.


**Betreiberentscheidung 2026-12-25 (sechste Runde, Issue #1061): das Gießprotokoll lernt mit.** Die benannte Ausnahme aus der fünften Runde ist aufgehoben: Alle drei Bestätigungswege laufen über den einen Übergang, kündigen die Folgeaufgabe an und lernen das Gießintervall; ein nachgetragener Protokoll-Eintrag lernt aus seinem Gießdatum. acceptance-1 und sein Hook sind geändert; Lesart (1) im Absatz „Lesarten der Planung“ oben ist damit überholt. Der doppelte Folgetermin nach dem Wiederöffnen ist als Issue #3367 ausgelagert (Regel: der Folgetermin bleibt, ein erneutes Abhaken legt keinen zweiten an) und wird unabhängig von diesem Feature vor Sprint 11 behoben.

**Überschneidung mit F-7 (proceed).** Belegt: acceptance-4 schreibt den Folgetermin „abschluss-verankert über die `RecurrenceEngine`“ in der Transaktion fort; F-7 acceptance-2 und -3 legen fest, wie dieses Datum berechnet wird, und schränken „abschluss-verankert“ auf Regeln ohne BY-Teil ein. F-9 bestimmt Ort und Atomarität und ändert kein Datum; F-7 ersetzt später die Rechnung dahinter. Reihenfolge: F-9 (Sprint 12) vor F-7 (Sprint 13). Zusammenlegen wäre schlechter: zwei Sprints, zwei Risiken.


## Risks

- Stream-Transaktionen über mehrere Collections sind neu im Repository-Layer —
  Lock-Verhalten und Timeout-Semantik von ArangoDB sind vor der breiten
  Verdrahtung an einer Kante zu erproben. (Stand 2026-12-25: Stream-Transaktionen
  sind seit REQ-053 im Einsatz; das Risiko gilt noch für die neu einbezogenen
  Collections.)
- Der Übergang berührt drei große Services gleichzeitig; die Umsetzung sollte
  kantenweise erfolgen (erst der Folgetermin im Abschluss, dann Überspringen, dann die Pflege-Bestätigung), jede Kante
  rot-zuerst.

- Wiederöffnen ist ausgeschlossen, obwohl ADR-008 `:43-55` es zum einen Übergang zählt: `reopen_task` (`task_service.py:2405-2479`) fasst weder Folgetermin noch Benachrichtigung an, und `_create_next_recurring_task` hat keine Dublettenprüfung — ein erneuter Abschluss nach dem Wiederöffnen legt nach Lesart des Konsistenzlaufs vom 2026-12-25 einen zweiten Folgetermin an (gelesen, nicht nachgestellt). acceptance-7 deckt nur die Wiederholung mit derselben Kennung.
- **Nachtrag 2026-12-31 (#3493):** Die Bestätigung eines Gießplan-Termins für einen ganzen Durchlauf läuft jetzt über denselben Übergang. Sie war hier nicht genannt und bis dahin die einzige Bestätigung daneben.
