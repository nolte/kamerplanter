---
id: F-55
title: Katalogeinträge mit eindeutigem Namen
status: draft
roadmap_item: R-29
sprint: null
created: 2026-12-31
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: null
  agent_version: null
  findings: []
---

## Description

Im gemeinsamen Katalog kann es heute zwei Sorten, Substrate oder Nährstoffpläne
mit demselben Namen geben. Beim Umzug eines Gartens ist dann nicht klar, welcher
Eintrag gemeint ist.

Nach dieser Änderung lehnt Kamerplanter einen zweiten gemeinsamen Eintrag mit
gleichem Namen ab und nennt den vorhandenen. Gibt es schon Duplikate, bleiben sie
unverändert; der Plattform-Admin sieht sie in einer Liste und benennt sie um oder
löscht sie. Eigene Einträge eines Gartens sind nicht betroffen: Zwei eigene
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
- [ ] **acceptance-5** Zwei gleichzeitige Anlagen desselben Namens ergeben genau einen Eintrag, sofern der Katalog keine alten Duplikate hat.

## Test hooks

- **acceptance-1** — unit test per catalogue, parametrised over the declared identities: create, rename, clone; 409 naming the existing row — pending
- **acceptance-2** — integration test: two tenant rows and one global row with the same name — pending
- **acceptance-3** — integration test of the migration on a database with duplicates: row count and contents unchanged, second run a no-op, `down` removes only what `up` added — pending
- **acceptance-4** — API test (platform admin 200, tenant lead 403) + vitest for the list and its empty state — pending
- **acceptance-5** — integration test with two parallel inserts per catalogue — pending

## Consistency notes

**Kein Konsistenzlauf.** Der `feature-consistency-reviewer` ist für dieses Feature nicht gelaufen; das Feld `consistency_check` ist deshalb leer, und das Feature bleibt `draft`. Die folgenden Punkte hat die Planung am 2026-12-31 selbst im Code gelesen (develop `8a790b8a4`), ohne Testlauf.

- **Prior art, wiederverwenden:** `ensure_unique_index_when_clean` (`collections.py:2384`) legt einen eindeutigen Index nur an, wenn keine Duplikate da sind, und lässt den Start sonst zu. `_identity` in `seed_substrates.py` und `global_cultivars` in `cultivar_seed.py` gleichen Seeds schon über Namen ab. Vorbild für einen Indexwechsel: `v0076`.
- **Schon vorhanden:** Eindeutigkeit für Arten, Familien, Dünger, Schädlinge, Krankheiten, Behandlungen, Nützlinge, Phasen, Aktivitäten, Arbeitsablauf-Vorlagen und Erntezeichen. Dieses Feature ändert daran nichts.
- **Abweichung:** `_identity` nutzt Typ + (deutscher Name **oder** Marke), das Artefakt Typ + Marke + deutscher Name. Der Lader muss auf die neue Identität umgestellt werden, sonst gelten zwei Regeln.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden (Titel und Roadmap-Zuordnung durchgesehen, nicht jede Datei gelesen).

## Risks

- **Umbenannte Seed-Einträge** könnten beim nächsten Start unter dem alten Namen neu entstehen, weil der Lader über den Namen abgleicht. Nicht geprüft; vor `ready` klären.
- **Produktionsdaten nicht geprüft:** Ob und wie viele Duplikate es gibt, ist unbekannt. Die Seed-Dateien enthalten keine, die der Lader nicht schon abfängt.
- **Löschen statt Umbenennen** kann Verweise von Gärten treffen. Die Liste empfiehlt deshalb das Umbenennen.

## Implementation notes

- **Zu ändern:** eine Deklaration „Katalog → natürlicher Schlüssel“ an einer Stelle (Vorschlag: neben `HYBRID_CATALOGUES` in `tenant_export_engine.py` oder in einem eigenen Modul in `domain/engines/`), die auch F-56 liest. Schreibwege: `PhaseSequenceService` (`create_sequence`, `update_sequence`, `clone_sequence`, `create_entry`, `update_entry`), `PhaseService` (`create_lifecycle`, `create_phase`, `update_phase`), `SpeciesService` (`create_cultivar`, `update_cultivar`), `SubstrateService` (`create_substrate`, `update_substrate`, `create_mix`), `NutrientPlanService` (`create_plan`, `update_plan`, `clone_plan`), `TaskService` (Vorlagen und Workflow-Phasen), die Seed-Lader und der CSV-Import. Neue Leseroute für die Duplikatliste, nur Plattform-Admin, samt Karte in der Plattform-Verwaltung.
- **Index nur über gemeinsame Einträge:** ArangoDB kennt keinen Teilindex. Vorschlag: ein berechnetes Feld, das nur gemeinsame Einträge tragen, mit einem dünn besetzten (`sparse`) eindeutigen Index.
- **Migration:** ja, eine. Sie füllt das Feld und legt die Indizes an, wo keine Duplikate sind. **Rücknahme:** ja, `down` entfernt Feld und Indizes; fachliche Daten ändert sie nicht.
- **Für Nutzer:** Plattform-Admins können keinen doppelten gemeinsamen Eintrag mehr anlegen, auch nicht über die API (neue Antwort 409). Gartenmitglieder merken nichts.

## References

- Issue #3393, Roadmap R-29, `project/requirements/tenant-import-natural-keys.md` (R2–R4, D2)
