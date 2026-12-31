---
id: F-55
title: Katalogeinträge mit eindeutigem Namen
status: ready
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
deutscher Name), Phasenfolgen (Name), Einträge einer Phasenfolge (Folge + Phase),
Lebenszyklen (Art), Wachstumsphasen (Art + Phasenname), Nährstoffpläne (Name),
Workflow-Phasen (Vorlage + Name), Aufgabenvorlagen (Vorlage + Workflow-Phase +
Name).

## Acceptance criteria

- [ ] **acceptance-1** Legt ein Plattform-Admin in einem der neun Kataloge einen gemeinsamen Eintrag an oder benennt ihn um und der Name ist vergeben, wird das abgelehnt, und die Meldung nennt den vorhandenen Eintrag. Groß- und Kleinschreibung sowie Leerzeichen am Rand zählen nicht.
- [ ] **acceptance-2** Ein Garten kann weiter eigene Einträge anlegen, die untereinander oder wie ein gemeinsamer Eintrag heißen.
- [ ] **acceptance-3** Eine Installation mit vorhandenen Duplikaten startet nach dem Update; kein Eintrag wird dabei geändert, zusammengelegt oder gelöscht.
- [ ] **acceptance-4** Ein Plattform-Admin sieht die vorhandenen Duplikate je Katalog mit Namen und den abweichenden Angaben; wer kein Plattform-Admin ist, bekommt die Liste nicht. Nach dem Umbenennen verschwindet der Eintrag aus der Liste.
- [ ] **acceptance-5** Zwei gleichzeitige Anlagen desselben Namens ergeben genau einen Eintrag, sofern der Katalog beim letzten Start keine Duplikate hatte.
- [ ] **acceptance-6** Der Plattform-Admin kann jeden gelisteten Eintrag klären: umbenennen, auch gemeinsame Nährstoffpläne, Workflow-Phasen und Aufgabenvorlagen; entfernen bei doppelten Lebenszyklen, Wachstumsphasen und Phasenfolge-Einträgen, sofern kein Garten mehr darauf verweist; die Verknüpfungen im Katalog gehen mit. Ein Garten kann gemeinsame Einträge weiterhin nicht ändern.
- [ ] **acceptance-7** Ein umbenannter mitgelieferter Eintrag behält seinen neuen Namen; der nächste Start legt ihn nicht unter dem alten Namen neu an.

## Test hooks

- **acceptance-1** — unit test per catalogue, parametrised over the declared identities: create, rename, clone; 409 naming the existing row — pending
- **acceptance-2** — integration test: two tenant rows and one global row with the same name — pending
- **acceptance-3** — integration test of the migration on a database with duplicates: row count and contents unchanged, second run a no-op, `down` removes only what `up` added — pending
- **acceptance-4** — API test (platform admin 200, tenant lead 403) + vitest for the list and its empty state — pending
- **acceptance-5** — integration test with two parallel inserts per catalogue — pending
- **acceptance-6** — API test per catalogue: platform admin resolves a listed duplicate, tenant lead is refused, a row a garden refers to is not removed, a removed row leaves no catalogue edge behind — pending
- **acceptance-7** — integration test: rename one shipped row per seeded catalogue, run the seeds again, compare row count and name — pending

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
- **Schon früher umbenannte Seed-Einträge** erkennt die Migration nicht; der Lader hat sie womöglich bereits neu angelegt. Sie stehen dann unter zwei Namen im Katalog und sind keine Duplikate nach dieser Regel.
- **Produktionsdaten nicht geprüft:** Ob und wie viele Duplikate es gibt, ist unbekannt. Die Seed-Dateien enthalten keine, die der Lader nicht schon abfängt.
- **Löschen statt Umbenennen** kann Verweise von Gärten treffen. Deshalb gibt es Entfernen nur, wenn kein Garten darauf verweist. Verweisen Gärten auf beide Duplikate, lässt sich keines entfernen; diese Gärten sind exportierbar, aber nicht importierbar.

## Implementation notes

- **Zu ändern:** eine Deklaration „Katalog → natürlicher Schlüssel“ an einer Stelle (Vorschlag: neben `HYBRID_CATALOGUES` in `tenant_export_engine.py` oder in einem eigenen Modul in `domain/engines/`), die auch F-56 liest. Schreibwege: `PhaseSequenceService` (`create_sequence`, `update_sequence`, `clone_sequence`, `create_entry`, `update_entry`), `PhaseService` (`create_lifecycle`, `update_lifecycle`, `create_phase`, `update_phase`), `SpeciesService` (`create_cultivar`, `update_cultivar`), `SubstrateService` (`create_substrate`, `update_substrate`, `create_mix`), `NutrientPlanService` (`create_plan`, `update_plan`, `clone_plan`), `TaskService` (Vorlagen und Workflow-Phasen), `ActivityPlanService.generate_plan` (gemeinsame Pflegepläne), die Seed-Lader und der CSV-Import. Neue Leseroute für die Duplikatliste, nur Plattform-Admin, samt Karte in der Plattform-Verwaltung. Schreibrecht für Plattform-Admins auf gemeinsame Nährstoffpläne, Workflow-Phasen und Aufgabenvorlagen, nur für den Namen; für doppelte Lebenszyklen fehlt heute jedes Löschen.
- **Seed-Abgleich:** Vorschlag: Mitgelieferte Einträge tragen ihren ursprünglichen Seed-Namen in einem eigenen Feld; die Lader gleichen darüber ab und überschreiben einen geänderten Namen nicht.
- **Index nur über gemeinsame Einträge:** ArangoDB kennt keinen Teilindex. Vorschlag: ein berechnetes Feld, das nur gemeinsame Einträge tragen, mit einem dünn besetzten (`sparse`) eindeutigen Index.
- **Migration:** ja, eine. Sie füllt das berechnete Feld und den Seed-Namen und legt die Indizes an, wo keine Duplikate sind. **Rücknahme:** ja, `down` entfernt Feld und Indizes; fachliche Daten ändert sie nicht. `down` muss laufen, **bevor** das alte Image startet; sonst kennt die alte Version die Migration nicht, und der Index bleibt. Nach der Rücknahme legt der alte Lader umbenannte Seed-Einträge wieder an.
- **Für Nutzer:** Plattform-Admins können keinen doppelten gemeinsamen Eintrag mehr anlegen, auch nicht über die API (neue Antwort 409). Gartenmitglieder merken nichts.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R2–R4, D2)
