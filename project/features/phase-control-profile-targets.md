---
id: F-60
title: Steuerprofile nehmen ihre Ziele aus dem Garten
status: ready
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

- [ ] **acceptance-1** Ein Steuerprofil mit Art und Phase liefert die geltenden Ziele des Gartens; ändert der Garten ein Ziel, liefert das Profil beim nächsten Abruf den neuen Wert.
- [ ] **acceptance-2** Ein Profil von vor der Umstellung bleibt wie bisher lesbar, änderbar und löschbar, bis Art und Phase ergänzt sind; es ist als „nicht zugeordnet“ erkennbar und nach dem Update inhaltlich gleich.
- [ ] **acceptance-3** Nach dem Ergänzen von Art und Phase wird ein Aufruf mit direkten Zielwerten mit 422 abgelehnt; die Meldung nennt, wo die Ziele jetzt gesetzt werden. Werte werden nie still übergangen.
- [ ] **acceptance-4** Liegt ein Gartenziel außerhalb dessen, was ein Steuerprofil zulässt (unter 5 °C, Tag mehr als 12 °C wärmer als die Nacht, Nacht mehr als 4 °C wärmer als der Tag, PPFD oder CO2 über 2000) oder fehlt ein Pflichtziel, wird das Zuordnen mit Angabe des Werts abgelehnt. Wird ein Ziel erst später unzulässig oder fällt weg, bleibt das Profil lesbar und nennt das Problem; Anwenden wird abgelehnt.
- [ ] **acceptance-5** Eine Art, die der Garten nicht sehen darf, und das Profil eines anderen Gartens werden mit 404 beantwortet.
- [ ] **acceptance-6** Export und Import erhalten beide Arten von Profilen; API-Referenz, Nutzerdoku (DE und EN) und Versionshinweise nennen die Änderung für Skripte: beim Anlegen Art und Phase senden, bei zugeordneten Profilen keine Zielwerte.
- [ ] **acceptance-7** Ein neues Steuerprofil ohne Art oder ohne Phase wird mit 422 abgelehnt; die Meldung nennt das fehlende Feld und dass Ziele am Garten gesetzt werden. Es wird nichts gespeichert.

## Test hooks

- **acceptance-1** — integration test: own target changed between two reads — pending
- **acceptance-2** — integration test with a stored row of today's shape, compared byte for byte except the added marker; direct targets still editable while unassigned — pending
- **acceptance-3** — API tests: update of a linked profile with each target field → 422 — pending
- **acceptance-4** — unit tests: 5/0 °C (chives, dormancy), difference above 12 °C, night 5 °C warmer (catalogue changed later), PPFD and CO2 2001, no VPD target, no catalogue value — pending
- **acceptance-5** — API tests with a second tenant — pending
- **acceptance-6** — round-trip test with both kinds; `mkdocs build --strict` — pending
- **acceptance-7** — API tests: create without species, without phase and with direct targets only (today's script payload) → 422, no row stored; import of an unassigned profile still works — pending

## Consistency notes

**Konsistenzlauf 2026-12-31** (`feature-consistency-reviewer`, nur lesend, kein Test), Stand `7d07de255`. **Verdikt: needs-edit**, Schnitt und Reihenfolge in Ordnung. Die Befunde sind eingearbeitet. Eine Genauigkeit: Der gespeicherte Datensatz wird beim Schreiben trotz `model_copy` erneut geprüft (`base_repository.py:1215-1235`); die Lücke betrifft nur die aufgelösten Gartenziele.

**Schlusslauf 2026-12-31** (derselbe Agent, nur lesend), Stand `23873e6bf`. Die Lesung zu `model_copy` ist bestätigt, das CO2-Risiko geklärt.

**`ready` seit 2026-12-31:** Der Betreiber hat die Zusammenfassung des Plans bestätigt („passt“) und die Lücken bei `U_gate` unter 0,8 angenommen (Kommentar an Issue #3460). Dort steht auch: Neue Steuerprofile müssen Art und Phase nennen. `acceptance-7` setzt das um; es kam nach dem Schlusslauf hinzu und wurde von keinem Prüfer gelesen. Eigene Lesung: kein anderes Feature regelt das Anlegen von Steuerprofilen, und im Anwendungscode legt nur die Schnittstelle sie an.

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
- **CO2:** Leer heißt am Steuerprofil „keine Dosierung“.

## Implementation notes

- **Zu ändern:** `PhaseControlProfile` (optionale Felder Art und Phasenname; die Zielfelder sind heute Pflicht und müssen bei zugeordneten Profilen fehlen dürfen; Prüfung „entweder zugeordnet oder mit eigenen Zielen“; die Pflicht zu Art und Phase gehört in das Anlegen über die Schnittstelle, nicht in das Modell, sonst sind alte Zeilen und Importe nicht lesbar), `PhaseControlProfileCreate/Update/Response`, `ActuatorService` (`create_profile`, `get_profile`, `list_profiles`, `update_profile`, `apply_profile`) mit dem Resolver aus F-58; Zuordnen und Anwenden prüfen die aufgelösten Ziele gegen die Grenzen des Modells (`model_copy` in `:1157` prüft nichts), Verweis-Deklaration für `species_key`, REQ-018 und REQ-005.
- **Migration:** keine; alte Zeilen bleiben, wie sie sind. **Rücknahme:** nur solange kein Profil zugeordnet ist. Danach kann die vorige Version zugeordnete Profile nicht lesen, weil dort Zielwerte Pflicht sind.
- **Für Nutzer:** In der Oberfläche ändert sich nichts. Wer die Schnittstelle nutzt, muss Skripte anpassen: beim Anlegen Art und Phase senden und die Ziele am Garten setzen.

## References

- Issue #3460, Roadmap R-30, `project/requirements/garden-phase-targets.md` (R16, D6)
- Nach F-58
