---
id: F-55
title: Katalogeinträge mit eindeutigem Namen
status: in_progress
roadmap_item: R-29
sprint: 20
created: 2026-12-31
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: drift
      target: "domain/services/nutrient_plan_service.py:112"
      resolution: proceed
      evidence: "a write needs the owner; shared plans have none. Workflow phases and task templates: task_service.py:245-257, 696-705; a lifecycle has no delete (phase_service.py)"
      rationale: "Nobody can resolve these duplicates today; acceptance-6 adds it."
    - kind: drift
      target: "migrations/seed_substrates.py:43-52"
      resolution: proceed
      evidence: "seeds match by name; also seed_phase_sequences.py:75-101, seed_upsert_helpers.py:168, seed_data.py:986-1001"
      rationale: "A renamed shipped row would come back; acceptance-7 rules it out."
    - kind: drift
      target: "domain/services/phase_service.py:251"
      resolution: proceed
      evidence: "update_lifecycle and ActivityPlanService.generate_plan (activity_plan_service.py:183-193) were missing in the list of writers"
      rationale: "Added to the implementation notes."
    - kind: prior-art
      target: "data_access/arango/collections.py:2384"
      resolution: proceed
      evidence: "ensure_unique_index_when_clean runs at startup, so the index appears only at the next start after the cleanup"
      rationale: "Reused; the gap until then is stated in acceptance-5."
    - kind: drift
      target: "acceptance-6"
      resolution: proceed
      evidence: "a lifecycle always has its has_lifecycle edge, a growth phase its consists_of edge, so 'nothing points at it' can never be met"
      rationale: "Condition limited to references of gardens; catalogue edges go with the row."
---

## Description

Im gemeinsamen Katalog kann es heute zwei Sorten, Substrate oder Nährstoffpläne
mit demselben Namen geben. Beim Umzug eines Gartens ist dann nicht klar, welcher
Eintrag gemeint ist.

Nach dieser Änderung lehnt Kamerplanter einen zweiten gemeinsamen Eintrag mit
gleichem Namen ab und nennt den vorhandenen. Gibt es schon Duplikate, bleiben sie
unverändert; der Plattform-Admin sieht sie in einer Liste und klärt sie dort,
indem er sie umbenennt oder, wo es keinen eigenen Namen gibt, entfernt. Eigene Einträge eines Gartens sind nicht betroffen: Zwei eigene
Aufgabenvorlagen „Gießen“ bleiben erlaubt.

Betroffen sind neun Kataloge: Sorten (Art + Name), Substrate (Typ + Marke +
deutscher Name), Phasenabläufe (Name), Einträge eines Phasenablaufs (Ablauf + Phase),
Lebenszyklen (Art), Wachstumsphasen (Art + Phasenname), Nährstoffpläne (Name),
Workflow-Phasen (Vorlage + Name), Aufgabenvorlagen (Vorlage + Workflow-Phase +
Name).

## Acceptance criteria

- [x] **acceptance-1** Legt ein Plattform-Admin in einem der neun Kataloge einen gemeinsamen Eintrag an oder benennt ihn um und der Name ist vergeben, wird das abgelehnt, und die Meldung nennt den vorhandenen Eintrag. Groß- und Kleinschreibung sowie Leerzeichen am Rand zählen nicht.
- [x] **acceptance-2** Ein Garten kann weiter eigene Einträge anlegen, die untereinander oder wie ein gemeinsamer Eintrag heißen.
- [x] **acceptance-3** Eine Installation mit vorhandenen Duplikaten startet nach dem Update; kein Eintrag wird dabei geändert, zusammengelegt oder gelöscht.
- [x] **acceptance-4** Ein Plattform-Admin sieht die vorhandenen Duplikate je Katalog mit Namen und den abweichenden Angaben; wer kein Plattform-Admin ist, bekommt die Liste nicht. Nach dem Umbenennen verschwindet der Eintrag aus der Liste.
- [x] **acceptance-5** Zwei gleichzeitige Anlagen desselben Namens ergeben genau einen Eintrag, sofern der Katalog beim letzten Start keine Duplikate hatte.
- [x] **acceptance-6** Der Plattform-Admin kann jeden gelisteten Eintrag klären: umbenennen, auch gemeinsame Nährstoffpläne, Workflow-Phasen und Aufgabenvorlagen; entfernen bei doppelten Lebenszyklen, Wachstumsphasen und Phasenfolge-Einträgen, sofern kein Garten mehr darauf verweist; die Verknüpfungen im Katalog gehen mit. Ein Garten kann gemeinsame Einträge weiterhin nicht ändern.
- [x] **acceptance-7** Ein umbenannter mitgelieferter Eintrag behält seinen neuen Namen; der nächste Start legt ihn nicht unter dem alten Namen neu an.

## Test hooks

Pfade unter `src/backend/tests/`, soweit nicht anders angegeben.

- **acceptance-1** — `integration/test_catalogue_identity.py`: `test_a_second_shared_row_of_a_name_is_refused` und `test_a_shared_row_cannot_be_renamed_onto_a_taken_name` je Katalog, `test_a_clone_cannot_take_a_shared_name`; Vergleichsregel: `unit/domain/engines/test_catalogue_identity.py`; alle Schreibwege: `unit/guards/test_catalogue_writes_keep_the_identity.py`
- **acceptance-2** — `integration/test_catalogue_identity.py::test_a_garden_names_its_rows_as_it_likes`
- **acceptance-3** — `integration/test_v0124_catalogue_identity.py::test_duplicates_survive_the_update_and_the_way_back`, `integration/test_workflow_template_tenant_writes.py::test_a_duplicate_of_a_seed_task_template_stays_for_the_platform_admin`; jeder Seed-Lader mal jede Ausgangslage, vorher/nachher verglichen, auch nach abgebrochenem Start und nach `down` und `up`: `integration/test_catalogue_seed_matrix.py`
- **acceptance-4** — `integration/test_catalogue_duplicates_admin.py`: `test_the_list_shows_each_duplicate_with_its_differences_and_no_garden_row`, `test_only_a_platform_admin_gets_in`, `test_a_renamed_row_leaves_the_list`; Beschriftung jedes Felds: `unit/guards/test_catalogue_entry_labels.py`; vitest `src/frontend/src/test/components/admin/CatalogueDuplicatesCard.test.tsx`; E2E `tests/e2e/test_req001_catalogue_duplicates.py` (leere Liste, TC-023-086)
- **acceptance-5** — `integration/test_catalogue_identity.py::test_two_simultaneous_creations_leave_one_row` je Katalog
- **acceptance-6** — `integration/test_catalogue_duplicates_admin.py`: `test_a_renamed_row_leaves_the_list`, `test_a_removed_row_takes_its_links_with_it`, `test_a_row_a_garden_refers_to_is_not_removed`, `test_a_garden_still_cannot_change_a_shared_plan`
- **acceptance-7** — `integration/test_catalogue_seed_renames.py::test_a_renamed_shipped_row_keeps_its_name_and_does_not_come_back`, `integration/test_catalogue_seed_matrix.py`

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Alle fünf Befunde sind im Code bestätigt und eingearbeitet (`acceptance-5` bis `acceptance-7`, Schreibwege, Rücknahme).

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Ein Befund, eingearbeitet: Die Bedingung in `acceptance-6` war so nie erfüllbar.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3393).

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

- **Prior art, wiederverwenden:** `ensure_unique_index_when_clean` (`collections.py:2384`) legt einen eindeutigen Index nur an, wenn keine Duplikate da sind, und lässt den Start sonst zu. `_identity` in `seed_substrates.py` und `global_cultivars` in `cultivar_seed.py` gleichen Seeds schon über Namen ab. Vorbild für einen Indexwechsel: `v0076`.
- **Schon vorhanden:** Eindeutigkeit für Arten, Familien, Dünger, Schädlinge, Krankheiten, Behandlungen, Nützlinge, Phasen, Aktivitäten, Arbeitsablauf-Vorlagen und Erntezeichen. Dieses Feature ändert daran nichts.
- **Abweichung:** `_identity` nutzt Typ + (deutscher Name **oder** Marke), das Artefakt Typ + Marke + deutscher Name. Der Lader muss auf die neue Identität umgestellt werden, sonst gelten zwei Regeln.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden (Titel und Roadmap-Zuordnung durchgesehen, nicht jede Datei gelesen).

## Risks

- **Bis zum nächsten Start** nach dem Aufräumen schützt nur die Prüfung im Dienst; der eindeutige Index entsteht erst dann.
- **Schon früher umbenannte Seed-Einträge** erkennt die Migration nicht; der Lader hat sie womöglich bereits neu angelegt. Sie stehen dann unter zwei Namen im Katalog und sind keine Duplikate nach dieser Regel. Wer kurz vor dem Update umbenennt, ohne dass die alte Version noch einmal startet, bekommt den mitgelieferten Eintrag einmal neu dazu.
- **Umbenannter mitgelieferter Eintrag** (Entscheidung 2026-12-31): Er gehört ab dann dem Plattform-Admin; Verbesserungen der Seed-Datei erreichen ihn und alles, was an ihm hängt, nicht mehr.
- **Eigener Eintrag mit einem mitgelieferten Namen** (nur andere Schreibweise): Er bleibt unberührt, der mitgelieferte entsteht nicht daneben. Seeds verknüpfen dann den eigenen Eintrag, auch wenn er inhaltlich anders ist; das Protokoll nennt ihn je Start.
- **Produktionsdaten nicht geprüft:** Ob und wie viele Duplikate es gibt, ist unbekannt. Die Seed-Dateien enthalten keine, die der Lader nicht schon abfängt.
- **Löschen statt Umbenennen** kann Verweise von Gärten treffen. Deshalb gibt es Entfernen nur, wenn kein Garten darauf verweist. Verweisen Gärten auf beide Duplikate, lässt sich keines entfernen; diese Gärten sind exportierbar, aber nicht importierbar.

## Implementation notes

- **Zu ändern:** eine Deklaration „Katalog → natürlicher Schlüssel“ an einer Stelle (Vorschlag: neben `HYBRID_CATALOGUES` in `tenant_export_engine.py` oder in einem eigenen Modul in `domain/engines/`), die auch F-56 liest. Schreibwege: `PhaseSequenceService` (`create_sequence`, `update_sequence`, `clone_sequence`, `create_entry`, `update_entry`), `PhaseService` (`create_lifecycle`, `update_lifecycle`, `create_phase`, `update_phase`), `SpeciesService` (`create_cultivar`, `update_cultivar`), `SubstrateService` (`create_substrate`, `update_substrate`, `create_mix`), `NutrientPlanService` (`create_plan`, `update_plan`, `clone_plan`), `TaskService` (Vorlagen und Workflow-Phasen), `ActivityPlanService.generate_plan` (gemeinsame Pflegepläne), die Seed-Lader und der CSV-Import. Neue Leseroute für die Duplikatliste, nur Plattform-Admin, samt Karte in der Plattform-Verwaltung. Schreibrecht für Plattform-Admins auf gemeinsame Nährstoffpläne, Workflow-Phasen und Aufgabenvorlagen, nur für den Namen; für doppelte Lebenszyklen fehlt heute jedes Löschen.
- **Seed-Abgleich:** Vorschlag: Mitgelieferte Einträge tragen ihren ursprünglichen Seed-Namen in einem eigenen Feld; die Lader gleichen darüber ab und überschreiben einen geänderten Namen nicht.
- **Index nur über gemeinsame Einträge:** ArangoDB kennt keinen Teilindex. Vorschlag: ein berechnetes Feld, das nur gemeinsame Einträge tragen, mit einem dünn besetzten (`sparse`) eindeutigen Index.
- **Migration:** ja, eine. Sie füllt das berechnete Feld und den Seed-Namen und legt die Indizes an, wo keine Duplikate sind. **Rücknahme:** ja, `down` entfernt Feld und Indizes; fachliche Daten ändert sie nicht. `down` muss laufen, **bevor** das alte Image startet; sonst kennt die alte Version die Migration nicht, und der Index bleibt. Nach der Rücknahme legt der alte Lader umbenannte Seed-Einträge wieder an. `down` und erneutes `up` verlieren die Kennzeichen; umbenannte Einträge gelten danach als eigene, die mitgelieferten kommen einmal dazu.
- **Für Nutzer:** Plattform-Admins können keinen doppelten gemeinsamen Eintrag mehr anlegen, auch nicht über die API (neue Antwort 409). Gartenmitglieder merken nichts.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R2–R4, D2)
