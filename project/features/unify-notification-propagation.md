---
id: F-8
title: Jeder Propagations-Write durch den einen NotificationPropagationService
status: in_progress
roadmap_item: R-15
sprint: 11
created: 2026-08-10
ended: null
verifies_sprint_value: acceptance-4
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: prior-art
      target: src/backend/app/domain/services/care_reminder_service.py:892
      resolution: proceed
      evidence: "acceptance-1 bis -3 sind abgehakt und im Code vorhanden, die Saisonkante von acceptance-4 ebenfalls (season_state_service.py:286 ist der einzige Aufrufer von redetermine_open_care_task). Rest: Phasenübergang (phase_service.py ohne Care-Bezug) und adaptive Anpassung (:1256-1274)."
      rationale: "Aufgelöst durch Betreiberentscheidung 2026-12-25: acceptance-4 auf die zwei offenen Kanten zugeschnitten."
    - kind: drift
      target: src/backend/app/domain/services/task_service.py:2087
      resolution: split-out F-37
      evidence: "_reschedule_dependents verschiebt due_date abhängiger Aufgaben per update_task ohne Propagation (:2087-2091); _create_next_recurring_task legt den Nachfolger ohne Propagation an (:2093-2137); snooze_reminder schreibt nur die Bestätigung (care_reminder_service.py:1728-1753). Kein Kriterium von F-8 deckt diese Kanten."
      rationale: "Betreiberentscheidung 2026-12-25: eigenes Feature F-37 (propagate-moved-due-dates)."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 acceptance-5 (rain-deferred-watering-reminder.md:91) verlangt, dass redetermine_open_care_task und update_profile eine Verschiebung stehen lassen; F-8 acceptance-4 verlangt sofortiges Umterminieren."
      rationale: "F-30 nimmt eine Klasse aus, es hebt F-8 nicht auf; als acceptance-5 gespiegelt. Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-9
      resolution: proceed
      evidence: "Unverändert offen: kein Transaktions-Kontext im Propagationsdienst; der Docstring hält 'logged and swallowed' (notification_propagation_service.py:30-31)."
      rationale: "Die Entscheidung vom 2026-08-10 trägt weiter und gehört zu F-9 acceptance-5."
    - kind: prior-art
      target: spec/req/REQ-030_Benachrichtigungssystem.md:1088
      resolution: proceed
      evidence: "§3.8a (v1.13) normiert Grenze 3; :1098 nennt 'den einen offenen Notification-Write' noch als offen, der mit F-8 geschlossen ist. Spec-Nachzug, kein Kriterium trägt ihn."
    - kind: overlap
      target: F-37
      resolution: proceed
      evidence: "Both run through _retime_care_task (care_reminder_service.py:845-890) and check the same rules on different edges; added in the closing run 2026-12-25."
      rationale: "Split by trigger; paragraph in '## Consistency notes'."
    - kind: overlap
      target: F-7
      resolution: proceed
      evidence: "acceptance-4 terminiert über _compute_care_reschedule (care_reminder_service.py:1035-1078) um, das in _next_watering_due_date (:2310-2360) rechnet; F-7 acceptance-2 baut dessen Schlummer- und Erstfall-Zweig um. Spiegel des Befunds aus F-7s Schlusslauf vom 2026-12-25."
      rationale: "F-8 fügt Auslöser hinzu, F-7 ersetzt die Rechnung; F-8 (Sprint 11) vor F-7 (Sprint 13). Absatz in '## Consistency notes'."
---

## Description

Jede **Propagation** — eine Quelländerung (Aufgabe verschoben, zugewiesen,
gelöscht; Erinnerung umgeplant; Intervall neu bestimmt), die abgeleitete
Benachrichtigungen nachziehen muss — läuft über den einen
`NotificationPropagationService` mit seinen beiden Invarianten: idempotent über
`group_key` (kein Doppel-Push) und fail-closed je Mandant. Was legitim
**außerhalb** bleibt, definiert die F-6-Schreibklassen-Definition: die
Event-Erzeugung der Notification-Engine, Kanal-Dispatch/Eskalation und
Nutzer-Aktionen (`mark_read`/`mark_acted`) sind keine Propagation.

Der fachlich wichtigste Neuzugang: **engine-getriebene**
Intervall-Neubestimmungen (Saisonwechsel, Phasenübergang, adaptive Anpassung)
werden Quelländerungen erster Klasse — die offene Aufgabe wird sofort
umterminiert und ihre Benachrichtigung im selben Zug nachgezogen (R4). Der
bereits gepaarte Profil-Edit-Pfad (#622/#742/#769) bleibt die Vorlage; der Test
zielt bewusst auf die noch unverdrahteten Engine-Kanten, damit er nicht
Bestandsverhalten zertifiziert.

## Acceptance criteria

- [x] **acceptance-1** Die F-6-Zählung (b) — Propagations-Writes außerhalb des `NotificationPropagationService` gemäß Schreibklassen-Definition — steht auf null.
- [x] **acceptance-2** Auf jeder neu gerouteten Kante gilt die `group_key`-Idempotenz: ein doppelter Propagationslauf erzeugt keine zweite Benachrichtigung (Test je Kante).
- [x] **acceptance-3** Auf jeder neu gerouteten Kante gilt fail-closed je Mandant: ohne auflösbaren Tenant wird nichts geschrieben (Test je Kante).
- [x] **acceptance-4** Ein Wachstumsphasenübergang außerhalb der Saisonkopplung, der das Gießintervall ändert, terminiert die offene Gießaufgabe sofort um UND zieht die Benachrichtigung im selben Zug nach; ändert er das Intervall nicht, bleibt ein von Hand gesetzter Termin stehen. Lernt eine Bestätigung ein neues Gießintervall (nur, wenn weder ein eigener Wert des Nutzers noch eine Ruhephase gilt), trägt die dabei angelegte Folgeaufgabe das neue Intervall, und eine noch offene, nicht fällige Aufgabe wird samt Benachrichtigung umterminiert. Je Kante schlägt ein Test fehl, wenn eine der beiden Hälften fehlt (R4, #622+#742-Regressionspaar). Die Saisonkante ist seit PR #3131 und #3134 belegt und kein offener Umfang mehr (Zuschnitt 2026-12-25). (Die Bedingung der adaptiven Kante ist am 2026-12-31 an den Vorrang aus #3465 angepasst: Das gelernte Intervall geht seitdem dem der Phase vor.)
- [x] **acceptance-5** Eine von F-30 mangels Bedarf verschobene Gießaufgabe (etwa nach gemessenem Regen) bleibt beim Phasenübergang aus acceptance-4 stehen: Er terminiert sie nicht um und ändert ihre Benachrichtigung nicht. Auf der adaptiven Kante gilt dasselbe als Wache, weil die Bestätigung einer verschobenen Aufgabe nach F-30 acceptance-4 kein Intervall lernt.

## Test hooks

- **acceptance-1** — F-6-Scanner im Gate-Modus grün (`python3 scripts/check_notification_write_boundary.py`: 0 offen, 6 deklariert); Decke 0 in `src/backend/tests/unit/test_notification_write_boundary_check.py::TestTheRatchet` (`_CEILING = 0`, Register `_KNOWN_OPEN` aufgelöst) (belegt am 2026-11-25) — passing
- **acceptance-2** — Eskalationskante: `src/backend/tests/unit/domain/services/test_notification_escalation_propagation.py::TestEscalationRunIsIdempotent`, Beat-Ebene `src/backend/tests/unit/tasks/test_escalation_beat_escalates_each_row_in_its_own_tenant.py::test_a_second_beat_escalates_nothing_more`, überlappende Läufe gegen ArangoDB `src/backend/tests/integration/test_notification_escalation_claim.py::test_two_overlapping_escalation_runs_claim_the_level_exactly_once`; Saison-/Ruhephasenkante: `src/backend/tests/unit/domain/services/test_season_dormancy_redetermines_open_care_task.py::test_a_repeated_transition_leaves_one_note_and_writes_the_task_once` (belegt am 2026-11-26) — passing
- **acceptance-3** — Eskalationskante: `test_notification_escalation_propagation.py::TestEscalationRunFailsClosedPerTenant` + `TestOnNotificationEscalated`, Beat-Ebene `test_escalation_beat_escalates_each_row_in_its_own_tenant.py` (Zeile von Tenant B nur in Bs Lauf, suspendierter Tenant nie), Repository `test_notification_escalation_claim.py::TestTheRepositoryClaim::test_another_tenant_claims_nothing`; Saison-/Ruhephasenkante: `test_season_dormancy_redetermines_open_care_task.py::test_no_resolvable_tenant_writes_nothing`, `::test_a_plant_of_another_tenant_writes_nothing` (belegt am 2026-11-26) — passing
- **acceptance-4** — **Belegt (Saisonkante):** REQ-047-Saisonübergang mit echtem Wechsel des Ruhephasen-Pflegeregimes → `CareReminderService.redetermine_open_care_task` verschiebt die offene Gießaufgabe und zieht ihre Benachrichtigung im selben Zug nach, nach der ADR-006-Phasenkopplung; `test_season_dormancy_redetermines_open_care_task.py::test_entering_dormancy_retimes_the_open_task_and_its_note_in_the_same_pass`, `::test_leaving_dormancy_retimes_the_open_task_and_its_note_back`, `::test_the_new_growth_phase_feeds_the_retimed_interval`; ohne echten Regimewechsel wird nichts geschrieben (`::test_a_hand_moved_task_of_a_never_dormant_plant_survives_spring_and_growing`). Falsifiziert: Vor-Änderungs-Code, fehlende Task-Hälfte, fehlende Notification-Hälfte → jeweils rot. **Belegt (Regime `dormancy_watering="none"`, Betreiberentscheidung 2026-11-27):** ohne Intervall wird die offene `PENDING`-Gießaufgabe als `SKIPPED` geschlossen (keine `CareConfirmation`, kein Gießprotokoll, kein adaptives Lernen) und ihre Benachrichtigung über `NotificationPropagationService.on_task_completed` erledigt, sodass `find_overdue_watering` nichts mehr findet; beim Verlassen des Regimes legt `_materialise_next_watering_task` die nächste Aufgabe sofort an; `test_season_dormancy_redetermines_open_care_task.py::test_entering_dormancy_without_watering_closes_the_open_task_and_its_note`, `::test_closing_the_task_records_nothing_as_a_watering`, `::test_after_the_close_the_escalation_finds_nothing_to_escalate`, `::test_a_repeated_evaluation_writes_the_close_once`, `::test_a_task_the_user_already_closed_or_started_is_not_touched`, `::test_no_tenant_or_a_foreign_tenant_closes_nothing`, `::test_leaving_dormancy_without_watering_creates_the_next_task_and_its_note`. Falsifiziert: Vor-Änderungs-Code (5 rot), Schließen ohne Propagation (2 rot), Verlassen ohne Neuanlage (1 rot). **Offen (seit dem Zuschnitt vom 2026-12-25 der ganze Umfang):** (1) Phasenkante (`PhaseService.transition_phase` kennt den Care-Service nicht): „Intervall geändert → Aufgabe und Benachrichtigung im selben Zug“ rot-zuerst; „Intervall unverändert → von Hand gesetzter Termin bleibt“ ist heute schon grün (Wache, Gegenprobe per Mutation). (2) Adaptive Kante (`care_reminder_service.py:1256-1309`), an einer Pflanze ohne Phasenintervall: „Folgeaufgabe trägt das gelernte Intervall“ rot-zuerst; „vorzeitige Bestätigung: die offene, nicht fällige Aufgabe wird samt Benachrichtigung umterminiert“ rot-zuerst; je offener Kante zusätzlich „zweiter Lauf schreibt einmal“ und „kein oder fremder Mandant schreibt nichts“, weil acceptance-2 und -3 nur die bis 2026-11-25 gerouteten Kanten belegen — pending **Belegt am 2026-12-31 (Phasen- und adaptive Kante):** `src/backend/tests/unit/domain/services/test_moved_dates_reach_task_and_notification.py` (Tabelle Änderung × Zustand der offenen Aufgabe × Termin und Benachrichtigung, rot gegen den Ausgangsstand; fehlende Aufgaben- und fehlende Benachrichtigungs-Hälfte per Mutation je rot) und über die echten Routen mit Datenbank `src/backend/tests/integration/test_run_phase_undo_reach.py::test_the_watering_task_follows_the_run_and_its_undo`, `::test_the_watering_task_follows_a_single_plant_and_the_deleted_entry`, `::test_the_watering_task_follows_the_phase_a_plant_takes_from_its_run` — passing
- **acceptance-5** — Zustand „rain-deferred“ der Tabelle und `::test_a_rain_deferral_stays_although_its_day_looks_generated` in `src/backend/tests/unit/domain/services/test_moved_dates_reach_task_and_notification.py` (Wache, per Mutation rot); adaptive Kante: „learned interval / rain-deferred“ (belegt am 2026-12-31) — passing

## Consistency notes

**prior-art Profil-Edit-Pfad (`proceed`, AC rescoped):** Das ursprünglich
gedraftete Paar-AC wäre für den Profil-Edit-Pfad heute schon grün gewesen — ein
Positivtest, der nichts zertifiziert (die teuerste Fehlerklasse dieses
Projekts). Der Operator hat das AC am 2026-08-10 auf die engine-getriebenen
Neubestimmungen rescoped; der Edit-Pfad dient als Vorlage, nicht als Testziel.

**overlap F-8 ↔ F-9 (`proceed`, Rationale):** Der atomare Abschluss-Übergang
(F-9) schreibt Benachrichtigungen innerhalb seiner Stream-Transaktion. Damit er
kein neuer Schreiber außerhalb des Pfads wird, hat der Operator am 2026-08-10
entschieden: der `NotificationPropagationService` erhält einen optionalen
Transaktions-Kontext-Parameter und läuft **innerhalb** der Transaktion. „Ein
Propagationspfad" bleibt damit wörtlich wahr, und das (b)-Gate (F-10) startet
ohne eine einzige Ausnahme. Die Entscheidung ist hier und in F-9 identisch
referenziert — einmal getroffen, nicht zweimal.

**drift Schreibklassen (`proceed`):** „Alle Notification-Writes durch den Pfad"
wäre gegen die dokumentierte Doppel-Push-Vermeidung und die bewusst asynchrone
Kanalzustellung (ADR-Alternative C) falsch. Exit-Vokabular ist die
F-6-Definition (acceptance-1 dort); dieses Feature konsumiert sie unverändert.

### Re-run 2026-12-25

Lauf von `feature-consistency-reviewer@a4e1dca56` gegen `develop` (`a4e1dca56`), nur lesend; kein Test, kein Scanner, kein Build gelaufen. Auslöser: Der Betreiber hat R-15 am 2026-12-25 wieder aufgenommen (Issue #1061, Label `on-hold` entfernt) und zum MVP erklärt. „Geprüft“ heißt hier: an der genannten Stelle gelesen; Zählungen sind Hand-Nachzählungen per Suche, nicht die Ausgabe der `check_*.py`-Scripts.

**Verdikt des Agenten: neu zuschneiden.** acceptance-1 bis -3 sind erfüllt (geliefert mit PR #3131, `685c18360`; Regime `dormancy_watering="none"` mit PR #3134), acceptance-4 nur für die Saisonkante.

**Stand der Kriterien.** acceptance-1: 0 undeklarierte Writes außerhalb des Besitzers (Suche über `app/**/*notification*.py`); Decke `test_notification_write_boundary_check.py:344, 357-375`; die frühere Schuldstelle liegt im Besitzer (`notification_propagation_service.py:459, 507`). acceptance-2 und -3: Die Testdateien existieren; die Testkörper hat der Agent nicht gelesen. acceptance-4: `season_state_service.py:286` ist der einzige Aufrufer von `redetermine_open_care_task` (`care_reminder_service.py:892-955`); offen sind der Wachstumsphasenübergang (`phase_service.py` kennt weder den Care-Service noch `redetermine`) und die adaptive Anpassung (`confirm_reminder` lernt in `:1256-1274` und terminiert keine offene Aufgabe um).

**Schicksal der Befunde von 2026-08-10.** `notification_propagation_service.py:22`: gilt weiter, Anker `:23-31`. `care_reminder_service.py:238` → `update_profile :708-776`, Paarung in `_retime_care_task :845-890`. `notification_engine.py:107` → `:140-143, :158-161, :191-194, :276-278`, durch Marker gelöst. overlap F-9: gilt weiter.

**Betreiberentscheidungen 2026-12-25.** (1) acceptance-4 ist auf die zwei offenen Kanten zugeschnitten; die Saisonkante bleibt als belegter Bestand im Hook stehen. (2) Die drei Stellen, an denen ein Termin ohne Propagation verschoben oder angelegt wird (`task_service.py:2087-2091`, `:2093-2137`, `care_reminder_service.py:1728-1753`), gehen in das eigene Feature F-37; das Inventar (§4.2, `:184-216`) und ADR-008 `:22-25` sagen, dass „(b) auf null“ Phase 2 allein nicht trägt.

**Überschneidung mit F-30 (proceed).** Belegt: F-30 (`ready`, Sprint 6) verlangt in seinem acceptance-5, dass `redetermine_open_care_task` und `update_profile` eine wegen gemessenen Regens verschobene Gießaufgabe stehen lassen; F-8 acceptance-4 verlangt sofortiges Umterminieren. F-30 nimmt damit eine Klasse aus, es hebt F-8 nicht auf; beide laufen durch `_retime_care_task` und denselben Besitzer. Die zwei offenen Kanten rufen denselben Umterminierer auf und müssen die Ausnahme erben — deshalb steht sie hier als acceptance-5. Wer zuerst landet, trägt den Test des anderen Falls. Zusammenlegen wäre falsch: anderes Roadmap-Item, F-30 ist in Sprint 6.

**Überschneidung mit F-9 (proceed).** Unverändert: Der Propagationsdienst hat keinen Transaktions-Kontext. Die Betreiberentscheidung vom 2026-08-10 (der Dienst läuft mit Kontext innerhalb der Transaktion) trägt weiter und ist F-9 acceptance-5. F-9 wurde am 2026-12-25 auf „vorhandenen Übergang erweitern“ umgeschrieben; an dieser Naht ändert das nichts.

**Vom Agenten nicht geprüft.** Die Testkörper der Hooks zu acceptance-2/-3; `phase_service.py` und `notification_engine.py` nur per Suche; ob für die Aufgaben der drei F-37-Stellen überhaupt eine Benachrichtigungszeile existiert.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-08-10
  agent_version: feature-consistency-reviewer@66bd4c0fe
  findings:
    - kind: prior-art
      target: src/backend/app/domain/services/notification_propagation_service.py:22
      resolution: proceed
      evidence: "group_key-Idempotenz und Fail-closed-Tenant sind implementiert (#742); Task- und Care-Service sind best-effort verdrahtet. Der Rest sind die unverdrahteten Kanten (#769-Klasse) und das Nullstellen von Counter (b)."
    - kind: prior-art
      target: src/backend/app/domain/services/care_reminder_service.py:238
      resolution: proceed
      evidence: "Der Profil-Edit-Pfad paart Task-Retiming und Notification-Nachzug bereits (#622+#742+#769); das wörtlich gedraftete Paar-AC wäre dort vakuös. Operator entschied 2026-08-10: AC rescoped auf ENGINE-getriebene Intervall-Neubestimmung (Saison/Phase/adaptiv)."
    - kind: drift
      target: src/backend/app/domain/engines/notification_engine.py:107
      resolution: proceed
      evidence: "Drei legitime Nicht-Propagations-Schreibklassen existieren (Engine-Dispatch/Eskalation, Nutzer-Aktionen mark_read/mark_acted, Event-Erzeugung); 'alle Writes durch den Pfad' wäre gegen die dokumentierte Doppel-Push-Vermeidung unterdefiniert. Auflösung: F-6-Schreibklassen-Definition ist das Exit-Vokabular."
    - kind: overlap
      target: project/features/atomic-completion-transition.md
      resolution: proceed
      evidence: "F-9 schreibt Notifications innerhalb der Stream-Transaktion. Operator entschied 2026-08-10: der Propagationsdienst erhält einen optionalen Transaktions-Kontext und läuft INNERHALB der Transaktion — 'ein Pfad' bleibt wörtlich wahr, keine Gate-Ausnahme."
```

**Nachprüfung 2026-12-25 (nach den Kriterien-Edits, zweiter Lauf).** Kein Gate-Blocker. acceptance-4 ist genauer gefasst: Nach einer Bestätigung, die ein Intervall lernt, gibt es nur die frisch angelegte Folgeaufgabe oder eine noch nicht fällige offene (`care_reminder_service.py:1262-1295`, `:1684`); die Phasenkante schreibt wie die Saisonkante nur bei geändertem Intervall (`season_state_service.py:270-286`), sonst setzte sie einen von Hand gesetzten Termin bei jedem Übergang zurück. acceptance-5 nennt F-30s eigenen Grund („mangels Bedarf“) und ist erst nach F-30 prüfbar. Die Hooks zu acceptance-1 bis -3 tragen jetzt den Status `passing`.

**Überschneidung mit F-37 (proceed).** Belegt: Beide Features laufen durch `_retime_care_task` (`care_reminder_service.py:845-890`) und prüfen dieselben zwei Regeln (ein Lauf schreibt einmal, ohne Mandant nichts) an verschiedenen Kanten. Getrennt nach Auslöser: Was die Engine ändert (Phase, gelerntes Intervall), gehört F-8; was ein Nutzer verschiebt oder was neu angelegt wird, gehört F-37. Zusammenlegen wäre schlechter, weil F-8 zu drei Vierteln geliefert ist und F-37 neues sichtbares Verhalten bringt.

**Schlusslauf 2026-12-25 (dritter Lauf, über den Endstand der Kriterien).** Verdikt needs-edit, eingearbeitet. Mit Phasenintervall wirkt das gelernte Intervall nie (`care_reminder_engine.py:1006`: `phase_watering_interval or profile.watering_interval_learned`), acceptance-4 nennt die Bedingung jetzt. Die adaptive Hälfte ist rot-zuerst: `confirm_reminder` schreibt das gelernte Intervall, reicht aber das alte Profil weiter (`care_reminder_service.py:1262-1267, :1290-1291`). acceptance-5 gilt auf der adaptiven Kante nur als Wache. Berichtigung: Von den drei an F-37 abgegebenen Stellen bleiben zwei; `_reschedule_dependents` verschiebt nie ein Datum, F-37 acceptance-1 ist gestrichen. Nebenbefund: F-10 entfernt mit seinem Hook den Deckentest, den der Hook zu acceptance-1 hier als Beleg nennt; unkritisch, sobald F-8 `done` ist.


**Überschneidung mit F-7 (proceed).** Belegt: acceptance-4 terminiert die offene Gießaufgabe über `_retime_care_task` und `_compute_care_reschedule` um, die in `_next_watering_due_date` (`care_reminder_service.py:2310-2360`) rechnen; F-7 acceptance-2 baut den Schlummer- und Erstfall-Zweig dieser Funktion um. F-8 fügt Auslöser hinzu, F-7 ersetzt die Rechnung dahinter; kein Kriterium ist doppelt. Reihenfolge: F-8 (Sprint 11) vor F-7 (Sprint 13); F-7 hält die Tests der Phasen- und der adaptiven Kante in seiner Paritätswache grün. Zusammenlegen wäre schlechter: F-8 ist zu drei Vierteln geliefert.


## Risks

- Das Rescoping von acceptance-4 hängt daran, dass die Engine-Kanten wirklich
  unverdrahtet sind — stellt die Implementierung fest, dass eine Kante bereits
  gepaart ist, gilt die F-8-Regel: rot-zuerst nachweisen, sonst ist der Test
  vakuös.
- Neue Kanten, die während der Umsetzung entstehen (Parallel-PRs), fängt die
  F-6-Ratchet; acceptance-1 misst am Ende, nicht am Anfang.
