---
id: F-60
title: Steuerprofile nehmen ihre Ziele aus dem Garten
status: in_progress
roadmap_item: R-30
sprint: 23
created: 2026-12-31
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-31
  agent_version: feature-consistency-reviewer@23873e6bf
  findings:
    - kind: drift
      target: "docs/de/user-guide/actuator-control.md:234"
      resolution: proceed
      evidence: "DE and EN (same line) say apply takes effect on a location and transition_days drives a gradual change; apply writes only an edge (actuator_repository.py:390-394)"
      rationale: "Both languages are corrected here."
    - kind: drift
      target: "domain/services/actuator_service.py:1157"
      resolution: proceed
      evidence: "model_copy skips validation; the repository re-validates the stored row (base_repository.py:1215-1235), but resolved targets are not stored and would be checked by nobody"
      rationale: "acceptance-4: assigning and applying check the resolved targets."
    - kind: prior-art
      target: "domain/models/actuator.py:290"
      resolution: proceed
      evidence: "limits 5-45 C, PPFD and CO2 up to 2000, day/night difference -4 to 12 C"
      rationale: "All limits are named in acceptance-4."
    - kind: clean
      target: "spec/req/REQ-018_Umgebungssteuerung.md:1348"
      resolution: proceed
      evidence: "co2_enrichment_ppm is sent as target value of co2_ppm (:1348-1352); null means no dosing (:288)"
      rationale: "Same quantity; the open CO2 risk is closed."
    - kind: drift
      target: "data_access/arango/base_repository.py:863"
      resolution: proceed
      evidence: "run on aee6dedbf: update drops None and merges, so the old targets would stay in the row after linking and an either-or check would make it unreadable"
      rationale: "The profile repository replaces the whole row; tested by linking, reading and listing."
    - kind: drift
      target: "domain/services/phase_target_service.py:83"
      resolution: proceed
      evidence: "run on aee6dedbf: get_targets applies own values of a phase that is gone and answers 404 for a species no longer readable"
      rationale: "Profiles use find_targets, which reports both; acceptance-4 names both cases."
    - kind: drift
      target: "domain/services/tenant_export_service.py:834"
      resolution: proceed
      evidence: "run on aee6dedbf: rows of an unreadable species are left out for garden_phase_targets only, and the profiles stood before the species (tenant_erasure_engine.py:148)"
      rationale: "acceptance-6: such a profile is left out and counted."
    - kind: drift
      target: "data_access/arango/catalogue_duplicate_repository.py:77"
      resolution: proceed
      evidence: "run on aee6dedbf: removing a duplicated phase looks for its name in garden_phase_targets only; a cultivar's phase_watering_overrides is not seen either"
      rationale: "acceptance-6: both hold the phase; a guard test finds the next field."
    - kind: drift
      target: "api/v1/actuators/tenant_router.py:461"
      resolution: proceed
      evidence: "run on aee6dedbf: exclude_none skips an explicit null, unknown fields are dropped silently, and the update schema lacks device fields"
      rationale: "acceptance-3: null is refused as well; the device fields are added."
---

## Description

Steuerprofile (`PhaseControlProfile`) halten heute einen eigenen Satz Ziele für
Licht, Temperatur, Luftfeuchte, VPD und CO2. Es gibt sie nur über die
Schnittstelle, und sie sagen nicht, zu welcher Art und Phase sie gehören. Mit
eigenen Gartenzielen gäbe es zwei Wahrheiten.

Nach dieser Änderung nennt ein Steuerprofil Art und Phase und bekommt seine Ziele
von dort. Direkt gesendete Zielwerte lehnt die Schnittstelle dann mit einer
Erklärung ab. Vorhandene Profile bleiben wie bisher lesbar, änderbar und löschbar,
bis jemand Art und Phase ergänzt. Neue Profile müssen beides gleich beim Anlegen
nennen. Einstellungen, die nur das Gerät betreffen, etwa
Dimmer, Übergangstage oder Bewässerungstakt, bleiben am Profil.

## Acceptance criteria

- [x] **acceptance-1** Ein Steuerprofil mit Art und Phase liefert die geltenden Ziele des Gartens; ändert der Garten ein Ziel, liefert das Profil beim nächsten Abruf den neuen Wert.
- [x] **acceptance-2** Ein Profil von vor der Umstellung bleibt wie bisher lesbar, änderbar, anwendbar und löschbar, bis Art und Phase ergänzt sind; es ist als „nicht zugeordnet“ erkennbar und nach dem Update inhaltlich gleich. Wird nur Art oder nur Phase ergänzt, wird das mit 422 abgelehnt.
- [x] **acceptance-3** Nennt ein Aufruf Art und Phase oder ist das Profil schon zugeordnet, werden direkte Zielwerte mit 422 abgelehnt, beim Anlegen wie beim Ändern und auch als `null`; die Meldung nennt, wo die Ziele gesetzt werden. Eine Zuordnung lässt sich ändern, aber nicht entfernen; der Versuch wird mit 422 abgelehnt. Zielwerte werden nie still übergangen, mit einer Ausnahme: `null` an einem nicht zugeordneten Profil bleibt ohne Wirkung wie bisher.
- [x] **acceptance-4** Liegt ein geltendes Ziel außerhalb dessen, was ein Steuerprofil zulässt (Temperatur unter 5 °C, Tag mehr als 12 °C wärmer als die Nacht, Nacht mehr als 4 °C wärmer als der Tag, PPFD oder CO2 über 2000) oder fehlt ein Pflichtziel, werden Anlegen und Zuordnen mit 422 und Angabe des Werts abgelehnt; „kein VPD-Ziel“ ist zulässig. Wird ein Ziel erst später unzulässig, gibt es die Phase nicht mehr oder darf der Garten die Art nicht mehr sehen, bleibt das Profil in Liste und Einzelabruf lesbar, nennt das Problem und lässt fehlende Ziele leer; Anwenden wird mit 422 abgelehnt, neu Zuordnen und Löschen bleiben möglich.
- [x] **acceptance-5** Beim Anlegen und Zuordnen werden eine Art, die der Garten nicht sehen darf, und eine Phase, die die Art nicht hat, mit 404 beantwortet, ebenso jeder Zugriff auf das Profil eines anderen Gartens.
- [x] **acceptance-6** Export und Import erhalten beide Arten von Profilen. Ein Profil, dessen Art der Garten nicht mehr sehen darf oder die gelöscht ist, verhindert den Export nicht; es bleibt weg und wird im Bericht gezählt. Lässt das Entfernen eines doppelten Katalogeintrags ein zugeordnetes Profil ohne Phase, wird es mit 409 abgelehnt. API-Referenz, Nutzerdoku (DE und EN) und Versionshinweise nennen die Änderung für Skripte: beim Anlegen Art und Phase senden, bei zugeordneten Profilen keine Zielwerte.
- [x] **acceptance-7** Ein neues Steuerprofil ohne Art oder ohne Phase wird mit 422 abgelehnt, auch wenn es Zielwerte mitschickt; die Meldung nennt jedes fehlende Feld und dass Ziele am Garten gesetzt werden. Es wird nichts gespeichert.

## Test hooks

- **acceptance-1** — `src/backend/tests/integration/test_control_profiles_follow_targets.py::test_a_linked_profile_states_what_the_garden_wants_now`
- **acceptance-2** — `test_control_profiles_follow_targets.py` (`test_a_profile_from_before_stays_as_it_is` compares the stored row, `test_linking_takes_the_stored_targets_out_of_the_row`, `test_two_changes_at_once_end_like_one_after_the_other`, `test_half_a_link_is_refused_for_a_profile_from_before`)
- **acceptance-3** — `test_control_profiles_follow_targets.py` (`test_a_linked_profile_refuses_every_target` with each field, value and `null`, `test_the_link_is_not_removed`, `test_the_gardens_names_of_the_targets_are_refused`, `test_a_new_profile_names_species_and_phase`), `src/backend/tests/unit/domain/services/test_actuator_service.py::TestProfileCrud::test_targets_are_refused_with_a_link`
- **acceptance-4** — `src/backend/tests/unit/domain/engines/test_control_profile_targets.py` (every limit, missing values, no VPD target), `test_control_profiles_follow_targets.py` (`test_a_target_the_profile_does_not_accept`, `test_a_profile_that_broke_later_breaks_no_list` for target, phase, grant and species; `test_an_unreadable_record_is_a_problem_of_its_profile_only`, `test_a_doubled_phase_is_named_as_the_reason`)
- **acceptance-5** — `test_control_profiles_follow_targets.py::test_foreign_species_phases_and_profiles_are_not_found`
- **acceptance-6** — `src/backend/tests/integration/test_tenant_export_roundtrip.py` (`test_both_kinds_of_control_profile_travel`, `test_a_control_profile_travels_exactly_with_the_own_targets_of_its_species`), `src/backend/tests/integration/test_tenant_archive_catalogue_names.py` (`test_control_profiles_point_at_the_species_of_the_target`), `src/backend/tests/integration/test_catalogue_duplicates_admin.py` (`test_other_rows_hold_the_phase_their_name_would_lose`, `test_a_shared_cultivar_holds_the_phase_of_its_watering_days`, `test_a_dormant_task_holds_the_phase_that_wakes_it`), `src/backend/tests/unit/guards/test_phase_name_references_are_decided.py`; docs: `mkdocs build --strict`
- **acceptance-7** — `test_control_profiles_follow_targets.py::test_a_new_profile_names_species_and_phase` (today's script payload included; nothing stored)

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Die Befunde sind eingearbeitet. Eine Genauigkeit: Der gespeicherte Datensatz wird beim Schreiben trotz `model_copy` erneut geprüft (`base_repository.py:1215-1235`); die Lücke betrifft nur die aufgelösten Gartenziele.

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Die Lesung zu `model_copy` ist bestätigt, das CO2-Risiko geklärt.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3460). Dort steht auch: Neue Steuerprofile müssen Art und Phase nennen. `acceptance-7` setzt das um; es kam nach dem Schlusslauf hinzu und wurde von keinem Prüfer gelesen. Eigene Lesung: kein anderes Feature regelt das Anlegen von Steuerprofilen, und im Anwendungscode legt nur die Schnittstelle sie an.

**Konsistenzlauf 2026-12-31 vor der Umsetzung**, Stand `aee6dedbf` (nach F-58, F-59 und F-55). **Verdikt: needs-edit.** Der Wortlaut von `acceptance-2` bis `acceptance-7` ist entsprechend geändert, die Befunde stehen oben (`run on aee6dedbf`):

- Beim Zuordnen blieben die alten Zielwerte in der Zeile stehen, weil das Repository leere Felder weglässt.
- Eigene Werte einer weggefallenen Phase würden weiter gelten; eine entzogene Freigabe würde das Lesen mit 404 beenden.
- Ein einziges zugeordnetes Profil mit nicht lesbarer Art hätte den Export des Gartens verhindert.
- Das Entfernen doppelter Katalogeinträge (F-55) sah weder Steuerprofile noch die Gießabstände eigener Sorten.
- Ein ausdrückliches `null` wurde still übergangen; beim Ändern fehlten Geräteeinstellungen.

Festlegungen der Hauptsession dazu: CO2 bleibt, wie der Katalog es nennt (400 ppm wird als Ziel gezeigt), siehe Risiken; ein Profil mit nicht lesbarer Art wird beim Export ausgelassen und gezählt.

**Umsetzung 2026-12-31.** Feldnamen wie in F-58: `species_key`, `phase_name`. Der Bericht des Exports ist `counts["skipped:phase_control_profiles"]` am Export-Auftrag. An einem **nicht zugeordneten** Profil bleibt `null` in einem `PUT` ohne Wirkung wie bisher; ein Skript, das die gelesene Antwort zurückschickt, läuft damit weiter. **Nach dem Review vom selben Tag:** Zwei gleichzeitige Änderungen enden wie nacheinander ausgeführt; ein fehlerhafter Datensatz hinter den Zielen ist nur ein Problem seines Profils; eine doppelte Phase wird als Grund genannt; schlafende Aufgaben und gemeinsame Sorten halten ihre Phase beim Entfernen eines Duplikats. **Auf dem Stand von F-56:** Ein Profil zur freigegebenen Art eines anderen Gartens reist mit, wenn sonst etwas im Garten auf sie verweist, und zeigt im Ziel auf die gleichnamige Art. Ein ungültiger Wert in den eigenen Zielen lässt sich durch jede Änderung der Phase beheben. **Nicht abgedeckt:** Vorlagen und Pflegepläne nennen eine Phase ohne Art (`trigger_phase`) und halten sie nicht.

Eigene Lesung der Planung (develop `8a790b8a4`), ohne Testlauf:

- **Schon vorhanden:** Modell (`actuator.py:290`), Routen unter `/phase-control-profiles` (`tenant_router.py:420-483`), Service (`actuator_service.py:1143-1168`), Export und Löschung (`tenant_erasure_engine.py:148`, `tenant_document_check.py:186`).
- **Steuert heute nichts:** `apply` schreibt nur die Verknüpfung `location_profile` (`actuator_repository.py:390`); ein Leser, der danach regelt, wurde nicht gefunden. `PhaseTransitionHandler` hat im Anwendungscode keinen Aufrufer.
- **Abweichung in der Doku:** `docs/{de,en}/user-guide/actuator-control.md:234` sagt, ein Profil werde „angewendet“ und `transition_days` steuere einen Übergang. Das stimmt nach dem Code nicht und ist mit zu berichtigen.
- **Technische Falle:** Die Schemas verwerfen unbekannte Felder still. Entfernt man die Zielfelder nur, würden Skripte scheinbar weiter funktionieren; acceptance-3 verlangt deshalb eine ausdrückliche Ablehnung.
- **Überschneidung:** keine mit F-1 bis F-54 gefunden. Die Verknüpfung `phase_profile` (Wachstumsphase → Steuerprofil, `collections.py`) ist ein ungenutzter Vorläufer und wird nicht wiederbelebt.

## Risks

- **Bricht vorhandene Skripte** mit Ansage (Betreiberentscheidungen 2026-12-31). Skripte, die Profile anlegen, scheitern schon mit dem Update; Skripte, die Ziele ändern, erst nach dem Zuordnen. Ob jemand die Schnittstelle nutzt, ist nicht bekannt.
- **Zuordnen ist nicht umkehrbar:** Mit Art und Phase entfallen die bisher gespeicherten Zielwerte des Profils. Die Doku empfiehlt, sie vorher als Gartenziele zu übernehmen.
- **DLI und Tag-Nacht-Differenz** (`target_dli_mol`, `dif_target_c`) bleiben am Profil, obwohl sie von Licht und Temperatur abhängen; ein Widerspruch ist möglich.
- **CO2 (offen):** Leer heißt am Steuerprofil „keine Dosierung“. Der Katalog nennt oft 400 ppm, also Außenluft, und das Profil zeigt das als Ziel. „Kein Ziel“ kann ein Garten nur beim VPD setzen. Heute regelt nichts danach; vor einer Regelung muss das geklärt sein.

## Implementation notes

- **Zu ändern:** `PhaseControlProfile` (optionale Felder Art und Phasenname; die Zielfelder sind heute Pflicht und müssen bei zugeordneten Profilen fehlen dürfen; Prüfung „entweder zugeordnet oder mit eigenen Zielen“; die Pflicht zu Art und Phase gehört in das Anlegen über die Schnittstelle, nicht in das Modell, sonst sind alte Zeilen und Importe nicht lesbar), `PhaseControlProfileCreate/Update/Response`, `ActuatorService` (`create_profile`, `get_profile`, `list_profiles`, `update_profile`, `apply_profile`) mit dem Resolver aus F-58; Zuordnen und Anwenden prüfen die aufgelösten Ziele gegen die Grenzen des Modells (`model_copy` in `:1157` prüft nichts), Verweis-Deklaration für `species_key`, REQ-018 und REQ-005.
- **Migration:** keine; alte Zeilen bleiben, wie sie sind. **Rücknahme:** nur solange kein Profil zugeordnet ist. Danach kann die vorige Version zugeordnete Profile nicht lesen, weil dort Zielwerte Pflicht sind.
- **Für Nutzer:** In der Oberfläche ändert sich nichts. Wer die Schnittstelle nutzt, muss Skripte anpassen: beim Anlegen Art und Phase senden und die Ziele am Garten setzen.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R16, D6)
- Nach F-58
