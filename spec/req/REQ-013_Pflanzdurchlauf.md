# Spezifikation: REQ-013 - Pflanzdurchlauf-Verwaltung & Batch-Operationen

```yaml
ID: REQ-013
Titel: Pflanzdurchlauf-Verwaltung & Batch-Operationen
Kategorie: Gruppenmanagement
Fokus: Beides
Technologie: Python, FastAPI, ArangoDB
Status: Entwurf
Version: 2.18 (Ein Run hat eine Phase: Uebersicht und Dosierung nennen dieselbe, #3507); 2.17 (Schreibzugriffe auf Pflanzen, Start des Runs in einem Schritt, #3444); 2.16 (Gleichzeitige Schreibzugriffe auf einen Run, #3440); 2.15 (Letzter Phasenwechsel laesst sich 24 Stunden rueckgaengig machen, #3420); 2.14 (Folgen je Pflanze sofort, Saison-Neustart im Dialog, #3404); 2.13 (Detach setzt keine Pflanze zurueck, #3404); 2.12 (Phasenwechsel des Runs bewegt Pflanzen nur vorwaerts, #3404); 2.11 (Phasenwechsel des Runs nimmt seine Pflanzen mit, #3404); 2.10 (Detach einer geschossenen Pflanze behaelt deren Phase, siehe Changelog; 2.9: §SuccessionPlan: Betriebs-Kontingente — höchstens 104 Staffeln je Plan, `interval_days` ≤ 365, Aussaatfenster `end_date - start_date` ≤ 1096 Tage, `plants_per_batch` ≤ 10 000; Überschreitung 422 `succession.quota_exceeded {quota, limit, current}`, für REST, MCP und Änderung gleich, #2776 SEC-001); 2.8 (REQ-053 v1.4 Welle 0: Layout-Felder am Entry, Planrolle/Reservierung am Run, Edge `run_planned_at`, `create-plants` über geplante Slots)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 2.18 | 2027-01-01 | **#3507:** §4.1: `phase_summary.dominant_phase` folgt derselben Regel wie die Auswahl der Dosierung (REQ-004 §1): die Phase der meisten Pflanzen, bei Gleichstand die des Runs, sonst die alphabetisch erste. Gezaehlt werden nur Pflanzen des eigenen Mandanten. Keine Migration. |
| 2.17 | 2026-12-30 | **#3444 (Review zu #3440):** §4.3c gilt jetzt auch fuer Pflanzen: Ein Schreibzugriff speichert nur, was er selbst aendert; Phasenfelder schreiben nur Phasenwechsel, Aenderungen am Verlauf und das Rueckgaengigmachen. `create-plants` legt Pflanzen und Start des Runs in einer Transaktion an und beruecksichtigt alle im Mandanten vergebenen Pflanzen-IDs. Eine abgetrennte Pflanze kann ein anderer Run uebernehmen, auch wenn ihr frueherer Run noch laeuft; kehrt sie in ihn zurueck, zaehlt sie nicht erneut zu `actual_quantity`. Kalender und Pflanzungen eines Beets nennen nur den Run, in dem die Pflanze jetzt ist. Keine Migration. |
| 2.16 | 2026-12-30 | **#3440 (Review zu #3420):** Neuer §4.3c: Ein Schreibzugriff auf einen Run speichert nur, was er selbst aendert, und nimmt weder eine Phase noch einen Status zurueck, den eine andere Anfrage inzwischen geschrieben hat. Ein Verlaufseintrag wird nur geaendert, wenn er noch so offen oder geschlossen ist wie gelesen. Der Start eines Runs und sein erster Verlaufseintrag entstehen gemeinsam. Keine Migration. |
| 2.15 | 2026-12-29 | **#3420 (Betreiberentscheidung 2026-12-29):** Die Leitung kann den letzten Phasenwechsel eines Runs innerhalb von 24 Stunden rueckgaengig machen, mit Eintrag im Verlauf (neuer §4.3b). Ein allgemeiner Rueckwaertswechsel entsteht dadurch nicht. Dafuer haelt der Run beim Wechsel fest, was er veraendert hat; Wechsel aus der Zeit davor lassen sich nicht rueckgaengig machen. Additiv, keine Migration. |
| 2.14 | 2026-12-28 | **Abgebrochener Phasenwechsel und Saison-Neustart (Review zu Issue #3404):** Die Folgen eines Phasenwechsels treten je Pflanze direkt nach deren Wechsel ein, damit ein spaeterer Fehler sie nicht verliert. Klargestellt: Der gemeinsame Zeitpunkt gilt nur fuer eine Anfrage, die beim ersten Mal gelingt (§4.3). Der Dialog fuer den Phasenwechsel bietet einem Run auf der letzten Phase den Saison-Neustart an. |
| 2.13 | 2026-12-28 | **Detach setzt keine Pflanze zurueck (dritte Betreiberentscheidung 2026-12-28, Issue #3404):** Eine Pflanze, die in der Sequenz ihrer eigenen Art schon weiter ist als ihr Run, behaelt beim Detach ihre Phase, deren Beginn und ihren offenen Verlaufseintrag, wie eine geschossene Pflanze. Eine Pflanze, die zurueckliegt oder gleichauf ist, uebernimmt wie bisher Phase und Phasenstart des Runs. „Weiter“ ist dieselbe Regel wie beim Phasenwechsel des Runs (§4.3). |
| 2.12 | 2026-12-28 | **Nur vorwaerts (zweite Betreiberentscheidung 2026-12-28, Issue #3404):** `/transition` bewegt eine Pflanze nur vorwaerts. Steht sie in der Sequenz ihrer eigenen Art schon weiter als die neue Run-Phase, bleibt sie stehen und erscheint in `skipped` mit `reason: "ahead_of_run"`. Ersetzt die Regel aus v2.11, nach der sie auf die Run-Phase zurueckkam. Unberuehrt bleibt der Saison-Neustart mehrjaehriger Arten (REQ-003). |
| 2.11 | 2026-12-28 | **Phasenwechsel nimmt die Pflanzen mit (Betreiberentscheidung 2026-12-28, Issue #3404):** `/transition` bewegt den Run **und** jede zugehoerige Pflanze auf die neue Phase; bisher blieb die Pflanze auf ihrer alten Phase stehen. Jede bewegte Pflanze bekommt einen eigenen Verlaufseintrag (`run_transition`) zum selben Zeitpunkt. Eine vorzeitig geschossene Pflanze (REQ-003 E6) bleibt stehen, ebenso eine Pflanze, deren Art keine Phase dieses Namens hat; die Antwort nennt beide in `skipped`. Der Dialog fuer den Phasenwechsel richtet sich nach der Phase des Runs, nicht nach der haeufigsten Phase der Pflanzen. Berichtigt: §1.1, §4.3, Akzeptanzkriterien und Szenario 2 beschrieben Pflanzen ohne eigene Phase; gespeichert ist die Phase seit jeher auch an der Pflanze. Ausnahme vom Run-Membership-Guard: REQ-003 v2.28. |
| 2.10 | 2026-12-27 | **Detach und vorzeitiges Schossen (REQ-003 v2.27, Issue #3152):** Eine Pflanze, die auf der Phase „Schossen“ ausserhalb des linearen Pfads steht, behaelt beim Detach diese Phase und ihren offenen Verlaufseintrag; die Run-Phase wird nicht kopiert (§1 Soft Binding). |
| 2.8 | 2026-10-15 | **Angleichung an REQ-053 v1.4 (Grafische Garten-/Beetplanung, Welle 0 — Anhang A Issue 4):** (a) `PlantingRunEntry` erhält additiv die Layout-Felder `row_spacing_cm`, `row_direction`, `edge_margin_along_cm`/`edge_margin_across_cm`, `depth_cm`/`depth_kind`, `sowing_spacing_cm`/`thinning_to_cm`, `layout_strategy ∈ {grid, rows, triangular, zone, free}`, `placement_hint`; die Obergrenze von `spacing_cm` steigt von 300 auf **1 500 cm** (Gehölze, Streuobst — REQ-053 GP-FR-060, W-004; Nachtrag 2026-10-16: Feldzeile §2 und beide Pydantic-Blöcke trugen noch die Obergrenze 1 000, korrigiert auf 1 500 für `spacing_cm` und `row_spacing_cm`; `sowing_spacing_cm`/`thinning_to_cm` bleiben bei 1 000). (b) `PlantingRun` erhält `plan_role` (`PlanRole`, Default `main_crop`, REQ-053 §16.3 GP-FR-138), `rotation_override_reason` (GP-FR-132), `reserved_area_m2`/`planned_from`/`planned_until` (flächige Reservierung vor der Slot-Berechnung, REQ-054 O-04) und `source` (Herkunft des Runs). (c) Neue Edge **`run_planned_at`** (`planting_runs → slots`) mit Zeitfenster (`planned_from`/`planned_until`), `entry_key`, `planned_species_key`, `sequence` — geplante Belegung, mehrere Runs je Slot bei disjunkten Fenstern, Konflikt 409 `slot.already_planned` (GP-FR-065). (d) `create-plants` mit `assign_to_slots = true` nutzt die `run_planned_at`-Slots in `sequence`-Reihenfolge statt „irgendeinen freien Slot"; überzählige Reservierungen bleiben bis `completed`/`cancelled` (GP-FR-066, GP-API-023). (e) Neue Endpunkte `plan-slots` (GP-API-021/022) in §4.3a; `POST /planting-runs` erzeugt bei Beet mit Geometrie Slots + `run_planned_at` (GP-API-020). Querverweise REQ-053 §11, §20.6; Abschnitt „Erweitert durch REQ-053" in §6. Keine Code-Änderung in dieser Version (Umsetzung REQ-053 Welle 3, Issue 27). |
| 2.7 | 2026-08-16 | **Rechte-Tabelle auf REQ-049 §3.3/§3.4 umgestellt.** §5 fuehrt jetzt das Sechs-Spalten-Schema (Lesen / Anlegen / Aendern / Loeschen / Sonderaktionen); die frueheren Werte `Mitglied` und `Admin` sind ersetzt. `Mitglied` erlaubte in der Spalte Schreiben jeder Zeile dem Beobachter das Schreiben — der Widerspruch, den REQ-049 §1 auffuehrt. Die Tagebuch-Zeile traegt die Autorschafts-Einschraenkung aus REQ-051 §3.2 jetzt explizit; die veraltete Notiz „bei der REQ-049-Migration nachzuziehen" ist entfernt, weil die Migration mit dieser Version erfolgt ist. |
| 2.6 | 2026-08-16 | **REQ-051 (Pflanzen-Tagebuch) uebernimmt die Tagebuch-Fachlogik.** Diese Anforderung bleibt Quelle fuer den Knoten `:PlantDiaryEntry`, seine Graph-Einbettung und die Endpunkt-Tabelle in §4.7 — die **Verwendung** des Tagebuchs (Erfassung, nachtraegliche Bearbeitung, Oberflaeche, Client-Neutralitaet) steht ab jetzt in REQ-051 und wird hier nicht wiederholt. Additiv am Knoten: `content_version` und `analysis_claimed_content_version` (REQ-051 §3.6/§4.4), beide mit Vorgabewert und ohne Migration. Neue Collection `plant_diary_analyses` (Analyse-Archiv, REQ-051 §5) — ein Dokumentknoten **ohne** Kante im Named Graph. Neuer Endpunkt `POST .../diary/{entry_key}/capture-environment` in §4.7: der Umgebungs-Schnappschuss ist nachtraeglich **neu erfassbar**, weiterhin nicht editierbar; §2.3a.8 ist entsprechend praezisiert (das Verbot galt dem *stillen* Neustempeln durch `update_entry`, nicht einer ausdruecklichen Nutzerhandlung). |
| 2.5 | 2026-08-07 | **Umgebungs-Schnappschuss am Tagebuch-Eintrag (Issue #961):** Neues §2.3a. `PlantDiaryEntry` traegt additiv `environment` / `environment_captured_at` / `environment_status`; beim Anlegen werden die Sensorwerte, die die Pflanze abdecken, **serverseitig** ueber die REQ-005-Kette (Standort → Gelaende → Wetterdienst → nichts) aufgeloest und mit Herkunft gespeichert. Bewusst **getrennt** von `measurements`: das offene Freitext-Dict traegt keine Provenienz, und REQ-005 §1 sowie NFR-011/REQ-025 verlangen, dass maschinell erhobene von handnotierten Werten unterscheidbar bleiben. Neuer Lesepunkt `GET /t/{slug}/plant-instances/{key}/environment` in §4.7 (Vorschau fuer den Anlege-Dialog). Die Klassifikation von Metriknamen (Lufttemperatur/Luftfeuchte) hat mit `app/domain/engines/sensor_metrics.py` genau **eine** Quelle; die beiden zuvor widerspruechlichen Heuristiken (Frostwarnung, Winterquartier) konsumieren sie. |
| 2.4 | 2026-08-04 | **REQ-050 (KI-Analyse von Tagebuch-Eintraegen):** `PlantDiaryEntry` um additive Analyse-Felder erweitert (`analysis_state`, Lease-Felder, `analysis`, `analysis_error`) — §3 Knotendefinition und `PlantDiaryEntryResponse`. In §4.7 ergaenzt: zwei Endpunkte zum Markieren/Entmarkieren sowie die **mandantenweite** Uebersicht `GET /t/{slug}/diary` (die bisherige Aggregation deckt nur einen Durchlauf ab). `photo_refs` als `attachment_id` praezisiert (war faelschlich als „S3-URLs" beschrieben, obwohl Migration `v0003` sie normalisiert hat). Die Fachlogik (Zustandsmaschine, MCP-Vertrag, Oberflaeche, Datenschutz) steht in REQ-050, nicht hier. Ausserdem festgehalten: die seit v2.0 in §4.7 spezifizierten **Standalone**-Tagebuch-Endpunkte sind bis heute nicht implementiert. |
| 2.3 | 2026-04-27 | **W-010 (CareProfile Run-Owned):** `detach_plant()` um Schritt 6 erweitert — beim Detach wird das aktuelle Run-CareProfile als Plant-CareProfile auf die nun-standalone Plant kopiert (analog Karenz-Snapshot ADR-001). |
| 2.2 | 2026-04-27 | **ADR-001 (W-009 Karenz-Detach):** `detach_plant()`-Operation um Karenz-Snapshot-Schritt erweitert. Aktive Run-Treatments werden als geerbte `to_plant`-Edges (mit `inherited_from_run` + `inherited_at`) auf die detachte Plant kopiert. Migrations-Strategie für REQ-013-v2.0-Rollout dokumentiert (Hard Cutover). |
| 2.1 | 2026-04-27 | **W-003 Fix (Run-Membership-Guard):** Querverweis auf REQ-003 §3 Run-Membership-Guard im Dual-Modell ergänzt. Direkter Phasenwechsel auf Run-gebundenen PlantInstances ist gesperrt (HTTP 409 `phase.run_owned`); Batch-Phasenwechsel ist All-or-Nothing. Klarstellung in §1.1 und in der `batch-transition`-Endpoint-Beschreibung. |
| 2.0 | (vorher) | Run als primäre Verwaltungseinheit, Pflanzen-Tagebuch, kein Mixed-Culture. |

## 1. Business Case

**User Story:** "Als Gaertner moechte ich zusammengehoerige Pflanzen als Gruppe anlegen und verwalten, um typische Praxis-Szenarien wie '20 Tomaten ins Hochbeet setzen' oder '10 Stecklinge fuer den naechsten Erntezyklus' effizient abzubilden, alle Operationen auf der Gruppe auszufuehren und bei Bedarf individuelle Beobachtungen pro Pflanze in einem Tagebuch festzuhalten."

**Beschreibung:**
Das System fuehrt den **Pflanzdurchlauf (Planting Run)** als **primaere Verwaltungseinheit** ein. Ein PlantingRun besitzt Phasen, Aufgaben, Naehrstoffplaene, Pflege, IPM-Inspektionen und Ernte. Innerhalb eines Runs gibt es **keine Einzelbearbeitung** — alle Operationen gelten fuer alle Pflanzen im Run gleichermassen. Die einzelne PlantInstance ist ein schlanker Inventar-Eintrag mit optionalem Tagebuch.

- **Run-Level-Management:** Phasenwechsel, Aufgaben, Duengung, Pflege, IPM und Ernte operieren auf dem Run — nicht auf einzelnen Pflanzen
- **Batch-Erstellung:** N Pflanzen in einer Operation mit auto-generierten IDs anlegen
- **Batch-Ernte:** HarvestBatch (REQ-007) direkt aus PlantingRun erstellen → Seed-to-Shelf-Traceability
- **Batch-Entfernung:** Run abschliessen und alle Pflanzen als entfernt markieren
- **Pflanzen-Tagebuch:** Individuelle Beobachtungen pro Pflanze dokumentierbar (einziges individuelles Feature)
- **Detach → Standalone:** Einzelne Pflanzen koennen jederzeit aus der Gruppe herausgeloest und als eigenstaendige PlantInstance weiterverwaltet werden

**Grundprinzipien:**

- **Primaere Verwaltungseinheit:** Ein PlantingRun besitzt Phasen, Tasks, Naehrstoffplaene, Pflege, IPM und Ernte. Alle Operationen gelten fuer den gesamten Run.
- **Schlanke Instanz:** PlantInstance innerhalb eines Runs ist ein Zaehler mit Slot-Zuweisung und optionalem Tagebuch — keine eigenen Phasen, Tasks oder Pflegeprofile.
- **Keine Doppelzugehoerigkeit:** Eine PlantInstance gehoert zu maximal einem aktiven PlantingRun (oder zu keinem).
- **Soft Binding:** Pflanzen koennen jederzeit vom Run abgetrennt (detached) werden. Die Pflanze erhaelt dabei die aktuelle Phase des Runs kopiert und wird zur eigenstaendigen PlantInstance. Zwei Ausnahmen, in denen die Pflanze ihre Phase, deren Beginn und ihren offenen Verlaufseintrag behaelt und die Run-Phase nicht kopiert wird: Sie steht auf der Phase „Schossen“ ausserhalb des linearen Pfads (REQ-003 v2.27, vorzeitiges Schossen), oder sie ist schon weiter als der Run (v2.13, Regel in §4.3).
- **Standalone-Modus:** Eine PlantInstance ohne aktiven Run (detached oder direkt erstellt) behaelt volle Management-Faehigkeiten (Phase, Tasks, Care etc.) — das Dual-Modell.
- **Seed-to-Shelf:** Direkte Verknuepfung zu HarvestBatch (REQ-007) fuer lueckenlose Rueckverfolgbarkeit

### 1.1 Dual-Modell: Run-Managed vs. Standalone

```
┌─────────────────────────────────────────────────┐
│  PlantInstance IN einem aktiven Run              │
│  ─────────────────────────────────────           │
│  • Phase: vom Run (run.current_phase_key)        │
│         direkter Phasenwechsel: HTTP 409         │
│         (W-003, REQ-003 §3 1a)                   │
│         Ausnahme: vorzeitiges Schossen           │
│         Pflanze folgt der Phase des Runs         │
│  • Tasks: vom Run (has_task: Run → Task)         │
│  • Care: vom Run (has_care_profile: Run → ...)   │
│  • Nutrient: vom Run (run_follows_plan)          │
│  • Eigene Features: nur Tagebuch + Slot          │
│  • Keine Einzelbearbeitung moeglich              │
└─────────────────────────────────────────────────┘

     │ detach
     ▼

┌─────────────────────────────────────────────────┐
│  PlantInstance STANDALONE (nicht in aktivem Run) │
│  ─────────────────────────────────────           │
│  • Phase: eigene (current_phase auf Plant)       │
│  • Tasks: eigene (has_task: Plant → Task)        │
│  • Care: eigene (has_care_profile: Plant → ...)  │
│  • Nutrient: eigene (follows_plan: Plant → ...)  │
│  • Tagebuch: ja                                  │
│  • Volle Einzelverwaltung                        │
└─────────────────────────────────────────────────┘
```

### 1.2 Drei Szenarien

**Szenario 1: Monokultur — 20 Tomaten San Marzano im Hochbeet A**
```
PlantingRun: "Tomaten Hochbeet A 2025"
  type: monoculture
  status: active
  current_phase: vegetative
  Entry: { species: Solanum lycopersicum, cultivar: San Marzano, quantity: 20 }
  Location: Hochbeet A
  Substrate: Bio-Erde Charge #2025-03
  Plants: HOCHBEETA_TOM_01 … HOCHBEETA_TOM_20 (auto-generiert, schlanke Inventar-Eintraege)
```

**Szenario 2: Klone — 10 Cannabis-Stecklinge im Growzelt**
```
PlantingRun: "White Widow Klone Runde 3"
  type: clone
  status: active
  current_phase: rooting
  Entry: { species: Cannabis sativa, cultivar: White Widow, quantity: 10 }
  Location: Grow Zelt 1
  Substrate: Coco-Perlite 70/30 Charge #2025-04
  source_plant_key: "GROWZELT1_MOTHER_WW01"  ← Mutterpflanze
  Plants: GROWZELT1_WW3_01 … GROWZELT1_WW3_10 (auto-generiert)
```

**Szenario 3: Detach → Standalone**
```
1. Pflanze HOCHBEETA_TOM_05 zeigt Krankheitssymptome
2. Gaertner loest sie vom Run ab (detach, category: disease)
3. Pflanze erhaelt current_phase_key = "vegetative" (kopiert vom Run)
4. Pflanze wird zur eigenstaendigen PlantInstance mit vollem Management
5. Gaertner kann IPM-Behandlung, separate Phasenwechsel etc. durchfuehren
6. Run zeigt active_plant_count: 19
```

<!-- Quelle: Outdoor-Garden-Planner Review G-008, G-009 -->
**Szenario 4: Sukzessions-Aussaat — "Alle 3 Wochen Salat nachsaeen"**
```
1. Gaertnerin Lisa erstellt einen Succession-Plan:
   name: "Salat-Staffel Beet C 2026"
   base_species: Lactuca sativa
   cultivar: "Lollo Rosso"
   interval_days: 21
   start_date: 2026-04-01
   end_date: 2026-08-31
   plants_per_batch: 12
   location: Beet C

2. System generiert automatisch 8 PlantingRuns:
   - "Salat-Staffel 1/8" (01.04.) → status: planned
   - "Salat-Staffel 2/8" (22.04.) → status: planned
   - "Salat-Staffel 3/8" (13.05.) → status: planned
   - ... bis "Salat-Staffel 8/8" (20.08.)

3. Jeder Run wird mit Erinnerung "Naechste Salat-Aussaat in 3 Tagen" angekuendigt
4. Lisa bestaetigt → Run-Status wechselt zu active, Phase wird gesetzt
5. Ernte-Ueberlappung: Waehrend Staffel 1 geerntet wird, waechst Staffel 3
```

**Hinweis Mischkultur:** Fuer Mischkultur-Szenarien (Tomate + Basilikum + Tagetes) werden **separate Runs pro Art** erstellt. Die Companion-Beziehungen werden ueber den Standort/Beet-Graphen modelliert (REQ-028 Mischkultur & Companion Planting). Grund: Verschiedene Arten haben unterschiedliche Phasen-Sequenzen, Naehrstoffplaene und Pflegezeitpunkte — ein gemeinsamer Run wuerde diese Unterschiede nicht abbilden koennen.

## 2. ArangoDB-Modellierung

### Nodes:

- **`:PlantingRun`** — Pflanzdurchlauf (primaere Verwaltungseinheit)
  - Collection: `planting_runs`
  - Properties:
    - `name: str` (Benutzerfreundlicher Name, z.B. "Tomaten Hochbeet A 2025")
    - `run_type: Literal['monoculture', 'clone']`
    - `status: Literal['planned', 'active', 'harvesting', 'completed', 'cancelled']`
    - `planned_quantity: int` (Geplante Gesamtanzahl Pflanzen)
    - `actual_quantity: int` (Tatsaechlich erzeugte Pflanzen, berechnet)
    - `current_phase_key: Optional[str]` (Aktuelle Wachstumsphase des gesamten Runs — alle Pflanzen im Run teilen diese Phase)
    - `current_phase_started_at: Optional[datetime]` (Wann der Run in die aktuelle Phase eingetreten ist)
    - `lifecycle_config_key: Optional[str]` (Referenz auf Lifecycle-Konfiguration fuer Phase-Sequenz)
    - `planned_start_date: Optional[date]` (Geplantes Startdatum)
    - `started_at: Optional[datetime]` (Tatsaechlicher Start)
    - `completed_at: Optional[datetime]` (Abschluss-Zeitpunkt)
    - `source_plant_key: Optional[str]` (Nur bei `clone`: Key der Mutterpflanze)
    - `clone_generation: Optional[int]` (Nur bei `clone`: 1 = direkt von Saat-Pflanze, 2+ = Klon vom Klon. Vigor kann ueber Generationen nachlassen.)
    - `propagation_method: Optional[Literal['seed', 'cutting', 'tissue_culture', 'air_layer', 'division']]` (Vermehrungsmethode — beeinflusst Wurzelsystem-Qualitaet und Erfolgsrate)
    - `clone_from_run_key: Optional[str]` (Key eines bestehenden Runs als Vorlage — fuer Staffelanbau/Succession Planting und **Jahreswiederholung**: nur Konfiguration wird kopiert, nicht die Pflanzen)
    <!-- Quelle: Zierpflanzen-Analyse Stiefmuetterchen-Use-Case 2026-03 -->
    - `annual_repeat: bool` (Default: `false`. Wenn `true`, wird der Run im Kalender als jaehrlich wiederkehrend markiert und im Aussaatkalender (REQ-015) als Vorschlag fuer das Folgejahr angezeigt.)
    - `repeat_month: Optional[int]` (Monat (1–12) in dem der Run jaehrlich wiederholt werden soll. Nur relevant wenn `annual_repeat == true`.)
    - `previous_run_key: Optional[str]` (Referenz auf den Run des Vorjahres — ermoeglicht Jahresvergleich: Keimrate, Ueberlebensrate, Bluehdauer)
    <!-- /Quelle: Zierpflanzen-Analyse Stiefmuetterchen-Use-Case 2026-03 -->
    - `germination_count: Optional[int]` (Bei Saat: Anzahl tatsaechlich gekeimter Samen — nachtraeglich erfasst)
    - `rooting_count: Optional[int]` (Bei Klonen: Anzahl erfolgreich bewurzelter Stecklinge)
    - `survival_rate: Optional[float]` (actual_quantity / planned_quantity — berechnet nach Run-Abschluss)
    - `primary_loss_reason: Optional[str]` (Haeufigste Ausfallursache — fuer Planung zukuenftiger Runs)
    - `nutrient_plan_key: Optional[str]` (Denormalisierte Referenz auf NutrientPlan aus REQ-004; Plan fuer den gesamten Run. Wird ueber `RUN_FOLLOWS_PLAN`-Edge normalisiert in der Graph-Schicht, hier denormalisiert fuer performante Abfrage)
    - `notes: Optional[str]`
    <!-- Quelle: Outdoor-Garden-Planner Review G-009 -->
    - `succession_plan_key: Optional[str]` (Referenz auf uebergeordneten Succession-Plan)
    - `succession_sequence: Optional[int]` (Laufende Nummer in der Staffel, z.B. 3 von 8)
    - `succession_total: Optional[int]` (Gesamtanzahl Staffeln)
    <!-- Quelle: REQ-053 v1.4 §16.3 / §20.6 / GP-FR-132, 2026-10-15 -->
    - `plan_role: PlanRole` = `main_crop | green_manure | fallow` (Default `main_crop`; Rolle des Durchlaufs in der Fruchtfolge, REQ-053 GP-FR-138. Validierung: `fallow` ist **nie** am Run erlaubt (Brache hat keinen Durchlauf — nur `CropRotationPlan.plan_role`, REQ-002); `green_manure` verlangt an jedem Entry `Species.green_manure_suitable = true` (REQ-001). Die Zehrerstufe kommt **nicht** vom Run, sondern aus `Species.nutrient_demand` der Entries.)
    - `rotation_override_reason: Optional[str]` (max 500; Pflichtgrund, wenn der Nutzer einen Fruchtfolge-Hinweis des Beet-Validators mit „Trotzdem pflanzen" uebersteuert — REQ-053 GP-FR-132, D-09. `null`, wenn kein Hinweis vorlag.)
    - `reserved_area_m2: Optional[float]` (**flaechige** Reservierung eines Beets, **bevor** Slots berechnet sind — vom Anbauplaner gesetzt (REQ-054 O-04), im Bepflanzen-Dialog durch `run_planned_at`-Slots ersetzt; Kapazitaetspruefung und REQ-053 V-08 behandeln sie wie belegte Slots derselben Flaeche.)
    - `planned_from: Optional[date]`, `planned_until: Optional[date]` (Zeitfenster der Reservierung am Run; `planned_from` entspricht `planned_start_date`, `planned_until` = geplantes Ende aus der Kulturdauer des Steckbriefs oder manuell, `null` = offen. Dieselben Werte werden auf die `run_planned_at`-Kanten gestempelt, REQ-053 GP-FR-065.)
    - `source: Optional[str]` (Herkunft des Runs, freier String mit Service-Allowlist (kein Enum — Enum-Retirement-Falle, analog `Task.entity_type` REQ-053 §20.9): `manual` (Default, bestehender Dialog), `plan_editor` (REQ-053 Bepflanzen-Dialog), `succession` (Staffelanbau), `allocation` (REQ-054 Anbauplaner `materialised_as`), `season_copy` (REQ-053 GP-FR-078). Festgezogen in REQ-053 Welle 3 (WP 3.2): zusaetzlich `field_mode` (Quick-Planting, REQ-053 GP-UX-027) und `crop_planner` (REQ-054 `accept`). Ein anderer Wert → 422.)
    <!-- /Quelle: REQ-053 -->
    - `created_at: datetime`
    - `updated_at: datetime`

- **`:PlantingRunEntry`** — Artenzusammensetzung eines Durchlaufs
  - Collection: `planting_run_entries`
  - Properties:
    - `species_key: str` (Referenz auf Species)
    - `cultivar_key: Optional[str]` (Referenz auf Cultivar, optional)
    - `quantity: int` (Geplante Anzahl fuer diese Art)
    - `id_prefix: Optional[str]` (Praefix fuer auto-generierte Pflanzen-IDs, z.B. "TOM", "WW3")
    - `spacing_cm: Optional[int]` (Pflanzabstand **in der Reihe**; 5–**1 500** cm — Obergrenze von 300 angehoben fuer Gehoelze/Streuobst, REQ-053 GP-FR-060 W-004; dieselbe Obergrenze wie `row_spacing_cm`. Vorbelegung aus `Species.spacing_cm` (unterer Wert des Range-Strings), REQ-053 GP-FR-061.)
    <!-- Quelle: REQ-053 v1.4 §11.2 GP-FR-060/061/070/071, §20.6, 2026-10-15 -->
    - `row_spacing_cm: Optional[int]` (Reihenabstand, 5–1 500 cm; Vorbelegung aus `Species.row_spacing_cm` (REQ-001, neu). Bei `layout_strategy = grid` gilt `row_spacing = spacing`; bei `triangular` wird `row_spacing = spacing × 0,866` abgeleitet.)
    - `row_direction: Optional[Literal['along_length', 'along_width']]` (Reihenrichtung relativ zur Beetgeometrie; Default `along_length`.)
    - `edge_margin_along_cm: Optional[int]`, `edge_margin_across_cm: Optional[int]` (Randabstand 0–200 cm entlang/quer zur Reihe; Standard `spacing/2` bzw. `row_spacing/2`. Im Zelt frei konfigurierbar, weil `spacing/2` dort keine Lichtbasis hat (REQ-053 W-016.2/3).)
    - `depth_cm: Optional[int]` (0–100) mit `depth_kind: Optional[Literal['sowing', 'planting']]` (Saat- bzw. Pflanztiefe; Vorbelegung `sowing` aus `Species.sowing_depth_cm`.)
    - `sowing_spacing_cm: Optional[int]`, `thinning_to_cm: Optional[int]` (nur Direktsaat: Saatabstand und Abstand nach dem Vereinzeln; `thinning_to_cm ≥ sowing_spacing_cm`.)
    - `layout_strategy: Optional[Literal['grid', 'rows', 'triangular', 'zone', 'free']]` (Default `rows` fuer Beete mit Geometrie, sonst `null` = kein Layout. `grid`/`rows`/`triangular` erzeugen Punkt-Slots (`slot_role = position`), `zone` einen Polygon-Slot mit `capacity_plants = n`, `free` nur vom Nutzer gesetzte Punkte. Die Berechnung ist die reine Funktion `compute_layout` (REQ-053 GP-FR-062, `domain/calculators/planting_layout_calculator.py`), Obergrenze 2 000 Positionen → 422 `layout.too_many_positions`.)
    - `placement_hint: Optional[Literal['interior', 'edge', 'corner']]` (Begleit-/Randbepflanzung, REQ-053 GP-FR-071 COULD; `edge` erzeugt Positionen entlang der Beetkante.)
    - `row_assignment: Optional[list[int]]` (Mischkultur im Beet: Reihenindizes, die dieser Entry bei alternierenden Reihen belegt — REQ-053 GP-FR-070; bleibt `null` bei Monokultur.)
    <!-- /Quelle: REQ-053 -->
    - `notes: Optional[str]`

  > **Layout gehoert zur Pflanzung, nicht zum Beet** (REQ-053 D-10, §20.8): Reihenanzahl und Reihenabstand werden **nicht** am Beet (REQ-002 `bed_rows`/`row_spacing_cm`) gefuehrt, sondern am Entry; das Ergebnis der Layout-Berechnung sind Slots mit Geometrie (REQ-002 `Slot.geometry`, `slot_role`), die ueber `run_planned_at` reserviert werden. Vorbelegung und `site_fit`-Hinweis im Bepflanzen-Dialog: REQ-053 §11.1/§11.2.

- **`:PlantInstance`** (innerhalb eines Runs) — Schlanker Inventar-Eintrag
  - Collection: `plant_instances` (bestehend)
  - Properties (Run-Kontext — nur diese Felder relevant):
    - `instance_id: str` (Eindeutige ID, z.B. "HOCHBEETA_TOM_01")
    - `species_key: str` (Denormalisiert vom Entry)
    - `cultivar_key: Optional[str]`
    - `slot_key: Optional[str]` (Individuelle Slot-Zuweisung)
    - `planted_on: date`
    - `removed_on: Optional[date]` (Soft-Deletion)
    - `plant_name: Optional[str]` (Optionaler Benutzername)
    - `created_at: datetime`
    - `updated_at: datetime`
  - **Hinweis:** Felder wie `current_phase_key`, `current_phase_started_at` existieren weiterhin auf dem Model fuer den Standalone-Modus, werden aber ignoriert solange die Pflanze Mitglied eines aktiven Runs ist.

- **`:PlantDiaryEntry`** — Individuelles Pflanzen-Tagebuch
  - Collection: `plant_diary_entries`
  - Properties:
    - `entry_type: Literal['observation', 'problem', 'milestone', 'measurement', 'photo', 'note']`
    - `title: Optional[str]` (Kurztitel, max 200 Zeichen)
    - `text: str` (Freitext, max 5000 Zeichen)
    - `photo_refs: list[str]` (max 5 Bilder; **`attachment_id`** gemaess NFR-013 §2.2 — nicht roh S3-URLs. Legacy-URIs wurden per Migration `v0003_normalize_photo_refs` normalisiert.)
    - `tags: list[str]` (Freitext-Tags fuer Filterung)
    - `measurements: Optional[dict]` (Strukturierte Messwerte: `height_cm`, `leaf_count`, `branch_count`, `stem_diameter_mm`, `canopy_width_cm` etc.)
    - `created_by: str` (user_key)
    - `created_at: datetime`
    - `updated_at: datetime`
  - Properties fuer die KI-Analyse (REQ-050, alle additiv und optional — Bestandsdokumente ohne diese Felder bleiben gueltig und brauchen **keine** Migration):
    - `analysis_state: Literal['none', 'requested', 'in_progress', 'completed', 'failed']` (Default `'none'`)
    - `analysis_requested_at: Optional[datetime]` / `analysis_requested_by: Optional[str]` (wer hat markiert)
    - `analysis_claimed_at: Optional[datetime]` / `analysis_claimed_by: Optional[str]` / `analysis_lease_expires_at: Optional[datetime]` (Lease des ausfuehrenden Agenten)
    - `analysis: Optional[DiaryAnalysis]` (juengstes Ergebnis; Sub-Modell in REQ-050 §5)
    - `analysis_error: Optional[str]` (Fehlertext bei `failed`)
  - **Hinweis:** REQ-013 definiert nur *dass* diese Felder existieren. Zustandsmaschine, Berechtigungen, MCP-Vertrag und Datenschutz stehen vollstaendig in **REQ-050**. Fuer die Abfrage des Arbeitsvorrats ist ein persistenter Index ueber `(tenant_key, analysis_state, analysis_requested_at)` noetig.
  - Properties fuer die Inhaltsversionierung (REQ-051 §3.6/§4.4, additiv und mit Vorgabewert — Bestandsdokumente bleiben ohne Migration gueltig):
    - `content_version: int` (Vorgabe `1`; wird bei jeder Aenderung an `entry_type`, `title`, `text`, `tags`, `measurements`, `photo_refs` oder `environment` um eins erhoeht. Ein Dokument ohne das Feld wird als `1` gelesen.)
    - `analysis_claimed_content_version: Optional[int]` (Inhaltsversion zum Zeitpunkt des Beanspruchens; aus ihr setzt der Server `DiaryAnalysis.analyzed_content_version` beim Zurueckschreiben)
  - **Hinweis:** Wozu die beiden Zaehler dienen — Kennzeichnung einer veralteten Analyse, Erkennung gleichzeitiger Bearbeitung — steht in **REQ-051 §3.6, §3.7 und §4**, nicht hier.

  - Properties fuer den Umgebungs-Schnappschuss (§2.3a, alle additiv und optional — Bestandsdokumente ohne diese Felder bleiben gueltig und brauchen **keine** Migration):
    - `environment: list[DiaryEnvironmentReading]` (Default `[]`)
    - `environment_captured_at: Optional[datetime]` (Zeitpunkt der Erfassung — **nicht** der Messung)
    - `environment_status: Literal['not_attempted', 'opted_out', 'captured', 'no_source', 'unavailable']` (Default `'not_attempted'`)

- **`:DiaryAnalysisRecord`** — Archivierter Analyselauf (REQ-051 §5)
  - Collection: `plant_diary_analyses`
  - Properties: `tenant_key`, `entry_key`, `plant_key`, `outcome: Literal['completed','failed']`, `analysis: Optional[DiaryAnalysis]`, `error: Optional[str]`, `analyzed_content_version: int`, `requested_at`/`requested_by`, `claimed_at`/`claimed_by`, `recorded_at: datetime`
  - **Keine Kante im Named Graph.** Die einzige Abfrage lautet „alle Laeufe zu Eintrag X, neueste zuerst" und wird von einem persistenten Index ueber `(tenant_key, entry_key, recorded_at)` beantwortet. Eine Kante waere eine zweite Zuordnung neben `entry_key`, die mit ihr auseinanderlaufen kann und von keiner Traversierung gebraucht wird. Begruendung und Lebenszyklus stehen in **REQ-051 §5**.

<!-- Quelle: Issue #961 -->
### 2.3a Umgebungs-Schnappschuss am Tagebuch-Eintrag

> „§2.3" ist der eingefuehrte Kurzverweis auf die Knotendefinition `:PlantDiaryEntry`
> oben (so zitiert REQ-050 §4.3 und Issue #961). Dieser Abschnitt ergaenzt sie additiv.

**Problem.** Ein Tagebuch-Eintrag haelt fest, *was* die Gaertnerin gesehen hat, aber
nichts darueber, *in welchen Bedingungen die Pflanze stand, als sie es sah*. Der
einzige Platz fuer Zahlen war `measurements` — ein offenes Dict, das komplett von
Hand getippt wird, obwohl das System die Antwort meist schon kennt: eine
`PlantInstance` traegt `site_key` / `location_key`, ein `Sensor` haengt an genau
einem von `tank_key` / `site_key` / `location_key`.

#### 2.3a.1 Warum ein eigenes Feld und nicht `measurements`

Das ist die **tragende** Entscheidung. `measurements` ist ein offenes Dict ohne Platz
fuer Provenienz. Wuerde ein automatisch gelesenes `22.4 °C` dort hineingemischt,
entstuende ein Datensatz, dem niemand spaeter ansieht, was ein Mensch gemessen und was
eine Maschine gemeldet hat. REQ-005 §1 verlangt, dass die Datenquelle mitgefuehrt wird,
und die Aufbewahrung nach NFR-011 / REQ-025 behandelt sensorbasierte Daten anders als
Freitext-Beobachtungen — diese Unterscheidung muss **im Dokument** ueberleben, nicht
nur im Kopf der Leserin. Deshalb zwei Felder, nie eines.

Aus demselben Grund ist ein automatischer Wert **nirgends editierbar**: ein korrigierter
Sensorwert ist eine manuelle Messung und gehoert nach `measurements`.

#### 2.3a.2 Datenmodell

```python
class DiaryEnvironmentReading(BaseModel):
    """Ein maschinell gelesener Umgebungswert eines Tagebuch-Eintrags."""

    metric_type: str            # Vokabular offen (REQ-005 §2), unveraendert uebernommen
    value: float
    unit: Optional[str]
    source: str                 # REQ-005 §2: 'ha_auto' | 'mqtt_auto' | 'manual' | ...
                                # bei origin='weather' stattdessen der Adaptername
                                # ('open-meteo', 'dwd', ...) — REQ-046
    measured_at: datetime       # wann GEMESSEN wurde, nicht wann der Eintrag entstand
    sensor_key: Optional[str]   # None bei einem Wetter-Wert
    origin: Literal['location', 'site', 'weather']
```

`source` und `origin` beantworten **verschiedene** Fragen und stehen deshalb beide im
Datensatz: `source` sagt, *wie* der Wert entstanden ist, `origin` sagt, *wie nah an der
Pflanze* gemessen wurde. Ein `manual`-Wert vom Sensor am eigenen Standort ist fuer diese
Pflanze besseres Belegmaterial als ein `ha_auto`-Wert vom anderen Ende des Gelaendes.

Der Adaptername bleibt bei Wetter-Werten **wortwoertlich** stehen, statt auf die
REQ-005-Klasse `weather_api` eingedampft zu werden: die Klasse sagt bereits `origin`,
und die Dienste widersprechen einander im Zweifel — „welcher Dienst hat das gesagt" ist
aus `weather_api` nicht mehr rekonstruierbar.

#### 2.3a.3 Aufloesungskette (REQ-005 §2, pro Metrik)

1. **Standort-Sensoren** der Pflanze (`location_key`) — live ueber Home Assistant, mit
   Rueckfall auf die juengste persistierte Beobachtung, wenn HA nicht konfiguriert ist
   oder die Entitaet `unavailable` / `unknown` meldet.
2. **Gelaende-Sensoren** (`site_key`) fuer die Metriken, die Stufe 1 nicht beantwortet
   hat. Der Rueckfall gilt **pro Metrik**, nicht pro Stufe: deckt der Standort nur die
   Temperatur ab, liefert das Gelaende weiterhin die Luftfeuchte.
3. **Aktuelle Aussenbedingungen** — der `WeatherForecast`-Datensatz mit
   `is_current_conditions=True` (REQ-046), nur fuer Lufttemperatur und Luftfeuchte, weil
   ein solcher Datensatz nichts weiter traegt, was eine Messung *dieser Umgebung* waere.
4. **Nichts.** Kein erfundener Wert, keine `0.0` — dasselbe Versprechen, das
   `get_location_frost_warning` mit `source: "no_temperature"` bereits haelt.

`slot_key` hat **keine** eigene Stufe: ein `Sensor` kann nicht an einem Slot haengen, die
Kette beginnt also am Standort. Das ist eine Eigenschaft des Datenmodells, kein Versehen.

**Es gibt keine kuratierte Metrik-Whitelist.** Ein Sensor haengt an diesem Standort, weil
die Gaertnerin ihn dorthin gehaengt hat — was er misst, beschreibt die Umgebung der
Pflanze. `metric_type` wird unveraendert uebernommen. Eine Auswahlliste haette eine
*dritte* private Namensheuristik gebraucht (siehe §2.3a.7) und haette genau die CO₂-Sonde
verschluckt, die jemand gekauft hat.

#### 2.3a.4 Fehlverhalten: die Erfassung darf den Eintrag nie verhindern

Sensoren sind optional und koennen ausfallen. Wer gerade ein Problem dokumentiert, ist im
denkbar schlechtesten Moment, um wegen eines fehlenden Sensors abgewiesen zu werden.
Jeder Fehlermodus — HA nicht erreichbar, TimescaleDB fehlt, ein Repository wirft, das
Zeitbudget laeuft ab — endet in einem Schnappschuss und **nie** in einer abgelehnten
Anlage.

Eine leere Liste allein ist mehrdeutig, deshalb traegt `environment_status` die Bedeutung:

| Status | Bedeutung | `environment` |
|--------|-----------|---------------|
| `not_attempted` | Es wurde nichts versucht: Dokument aus der Zeit vor diesem Feature, oder `DIARY_ENVIRONMENT_CAPTURE_ENABLED=false`. | `[]` |
| `opted_out` | Die Autorin hat den Schnappschuss im Dialog abgewaehlt. | `[]` |
| `captured` | Die Kette lief sauber durch und lieferte mindestens einen Wert. | gefuellt |
| `no_source` | Die Kette lief sauber durch; **nichts misst diese Pflanze**. Das ist die Wahrheit, kein Fehler. | `[]` |
| `unavailable` | Die Kette wurde abgeschnitten: Quelle fehlerhaft, Zeitbudget erschoepft, oder die Kette liess sich gar nicht erst aufbauen. Eine **nicht**-leere Liste heisst hier: Teilaufnahme. | leer oder teilgefuellt |

Ein nicht konfiguriertes Home Assistant ist **kein** Fehler, sondern ein normaler Betrieb —
die Kette faellt dann auf die persistierten Beobachtungen zurueck und meldet `captured`
bzw. `no_source`, nicht `unavailable`.

Die Abgrenzung zwischen `not_attempted` und `unavailable` traegt eine Unterscheidung, die
leicht verlorengeht: „diese Instanz erfasst nicht" ist eine *Konfigurationsentscheidung*,
„die Aufloesungs-Kette war nicht erreichbar" ist eine *Stoerung*. Auch ein Fehlschlag schon
beim **Aufbau** der Kette (etwa eine nicht erreichbare Datenbank) ist eine Stoerung und
faellt unter `unavailable` — sonst saehe der Eintrag ein Jahr spaeter so aus, als haette die
Autorin sich bewusst gegen Klimawerte entschieden.

**Aufbau erst bei Bedarf.** Die Kette wird aufgebaut, wenn tatsaechlich erfasst wird, nicht
wenn der Tagebuch-Dienst entsteht (`environment_service_factory`, dieselbe Form wie
`ha_client_factory` am `ActuatorService`). Sonst zoege jeder Tagebuch-*Lesezugriff* sechs
Repositories und einen Home-Assistant-Client nach sich, obwohl er nie erfasst — und ein
Dienst, der bei fehlenden Quellen bewusst degradiert, machte allein durch seine Entstehung
alle diese Quellen zur harten Voraussetzung.

#### 2.3a.5 Aktualitaetsgrenze

Ein Wert, dessen Messung aelter ist als `DIARY_ENVIRONMENT_MAX_AGE_MINUTES` (Default
**60 Minuten**), wird **gar nicht** erfasst. Ein Eintrag, der „22 °C" von einem Sensor
behauptet, der zuletzt gestern gesprochen hat, ist schlechteres Belegmaterial als ein
Eintrag ganz ohne Klima — die Grenze irrt bewusst in Richtung „weglassen".

Begruendung der 60 Minuten: Innenraum-Klimasensoren melden im Minutentakt, und selbst ein
batteriebetriebener Zigbee-/BLE-Hygrometer sendet seinen Heartbeat innerhalb der Stunde;
ein gesunder Sensor liegt also immer deutlich innerhalb des Fensters. Eine Stunde ist
zugleich die groebste Aufloesung, bei der „die Bedingungen, als die Gaertnerin hinsah"
noch dieselbe Wetterlage ist. Die Grenze ist global konfigurierbar und **nicht**
mandantenspezifisch: sie folgt aus der Melde-Taktung der Hardware, nicht aus der Politik
eines Gartens.

**Diese Einstellung steuert nur die Erfassung.** Wie weit ein *nachgetragener* Schnappschuss
von `created_at` abweichen darf, bevor die Oberfläche darauf hinweist, ist eine andere Frage
und hat seit #1216 eine eigene Stellschraube: `DIARY_SNAPSHOT_MAX_LAG_MINUTES`
(REQ-051 §3.5). Beide stehen auf 60 Minuten, messen aber Verschiedenes — wer diese hier
verschaerft, weil ein Sensor zu grob meldet, veraendert damit nicht, welcher nachgetragene
Schnappschuss als aktuell durchgeht.

**Frische wird an `last_reported` gemessen, nicht an `last_changed`.** Home Assistants
`last_changed` bewegt sich nur, wenn sich der Zustands*string* aendert — ein
kerngesunder Sensor, der konstant 22.0 °C meldet, traegt ein stundenaltes
`last_changed`. `last_updated` hat fast dasselbe Problem. Nur `last_reported`
(HA ≥ 2024.6) bewegt sich bei jeder Meldung. Die drei werden in dieser Reihenfolge
probiert; ein aelteres Home Assistant funktioniert also weiter, verwirft aber
konstante Werte eher als stale — die sichere Richtung. Ein Wert **ohne jeden**
Zeitstempel wird nicht erfasst: unfalsifizierbare Frische ist genau das, was die
Grenze verhindern soll.

`entry_type: 'measurement'` verhaelt sich **nicht** anders. Ein veralteter Wert ist
veraltet, egal wie die Autorin den Eintrag genannt hat; und `entry_type` ist frei
waehlbar, eine Sonderregel waere also ein Dropdown, mit dem man sich eine schwaechere
Provenienzregel aussuchen koennte.

#### 2.3a.6 Antwortzeit

Die Erfassung haengt an einem interaktiven POST, dessen Schreibvorgang Millisekunden
kostet. `DIARY_ENVIRONMENT_CAPTURE_TIMEOUT_SECONDS` (Default **3.0 s**) ist eine harte
Wanduhr-Obergrenze fuer die **gesamte** Erfassung: jeder ausgehende Aufruf bekommt
hoechstens die Restzeit dieses Budgets, und wenn es aufgebraucht ist, wird nichts weiter
gelesen. Ueberschreitung ist kein Fehlerzustand des Eintrags, sondern
`environment_status: 'unavailable'` mit dem, was rechtzeitig ankam.

#### 2.3a.7 Metrik-Klassifikation braucht eine einzige Quelle

`Sensor.metric_type` ist ein blanker `str`. Welche Werte *Lufttemperatur* bzw.
*Luftfeuchte* sind, wurde bis Issue #961 von zwei unabhaengigen Heuristiken entschieden,
die einander widersprachen (`pick_air_temperature` akzeptierte `water_temp_celsius`,
`QuarterClimateService` lehnte es ab und akzeptierte dafuer `substrate_temp_celsius`).
Diese Aufloesung liegt jetzt in **einer** Datei (`app/domain/engines/sensor_metrics.py`),
die beide bestehenden Aufrufer konsumieren:

- Kanonisch sind `temperature_celsius` und `air_temp_celsius`.
- `water_temp_celsius` ist ein ausdruecklich **toleriertes Alias**, das nur der
  Frostwarnungs-Pfad annimmt (`accept_aliases=True`), weil `SensorService.get_ha_entities`
  jede HA-Geraeteklasse `temperature` auf diesen Schluessel abbildet. Das ist ein
  Namensunfall des Vorschlags-Mappers, keine Aussage ueber die Sonde.
- Substrat-, Boden-, Wurzel-, Blatt- und Reservoir-Temperaturen sind **keine**
  Lufttemperatur. Die alte Winterquartier-Heuristik nahm sie an; ein Winterquartier, das
  „zu kalt" von einer Substratsonde ablieset, beantwortet eine andere Frage als die
  gestellte.
- Alles Uebrige mit `temp` im Namen gilt als Umgebungsluft, damit ein importiertes
  `room_temp_c` weiterhin funktioniert (das Vokabular ist offen).

#### 2.3a.8 Serverseitig, nie vom Client

Der Schnappschuss wird in `PlantDiaryService.create_entry()` aus dem Standort der Pflanze
aufgeloest und ueberschreibt bedingungslos, was am Modell stand. `DiaryEntryCreateRequest`
traegt die Messwerte nicht — nur `capture_environment: bool = True`, also die Erlaubnis
zu *schauen*, nie den Inhalt. Ein Wert, den der Client schreiben kann, ist ein Wert, den
der Client erfinden kann, und dieser hier soll Belegmaterial sein (dieselbe Begruendung,
aus der die REQ-050-Analysefelder in den Request-Schemata fehlen).

Der **generische Bearbeitungspfad** erfasst nie. Eine spaetere Textkorrektur darf den
Eintrag nicht still mit einem anderen Klima neu stempeln, deshalb schuetzt `update_entry`
die drei Felder wie die Analysefelder. Diese Regel gilt unveraendert.

Seit REQ-051 §3.5 gibt es daneben eine **ausdrueckliche Nutzerhandlung**, die den
Schnappschuss neu aufloest (`POST .../diary/{entry_key}/capture-environment`, §4.7). Sie
ist das Gegenteil eines stillen Neustempelns: Der Nutzer loest sie aus, sie hat keinen
Rumpf — also weiterhin keinen vom Client geschriebenen Messwert —, sie durchlaeuft
dieselbe Kette mit demselben Zeitbudget und derselben Aktualitaetsgrenze, und
`environment_captured_at` haelt fest, wann sie lief. Der Hauptfall ist der
Wiederholungsversuch nach `opted_out`, `no_source` oder einem durch eine Stoerung
abgeschnittenen `unavailable` — Zustaende, aus denen es bis dahin keinen Weg zurueck gab.

**Mandantentrennung.** Anker ist die Pflanze: sie wird geladen und ihr `tenant_key`
fail-closed gegen den Aufrufer geprueft, bevor irgendetwas passiert; jede weitere Suche
startet damit von einem Standort-/Gelaende-Schluessel, der nachweislich diesem Mandanten
gehoert. Beobachtungs- und Wetterlesungen sind zusaetzlich selbst mandantengebunden, und
das Gelaende wird vor dem Wetterzugriff erneut geprueft. Ein `Sensor` traegt keinen
eigenen `tenant_key` — genau deshalb ist die Pflanzenpruefung nicht optional.

<!-- Quelle: Outdoor-Garden-Planner Review G-009 -->
- **`:SuccessionPlan`** — Staffelanbau-Plan (generiert automatisch PlantingRuns)
  - Collection: `succession_plans`
  - Properties:
    - `name: str` (z.B. "Salat-Staffel Beet C 2026")
    - `species_key: str` (Referenz auf Species)
    - `cultivar_key: Optional[str]` (Referenz auf Cultivar)
    - `interval_days: int` (Tage zwischen Staffeln, z.B. 21 fuer Salat)
    - `start_date: date` (Erste Aussaat)
    - `end_date: date` (Letzte Aussaat)
    - `plants_per_batch: int` (Pflanzen pro Staffel)
    - `total_batches: int` (Berechnet: floor((end_date - start_date) / interval_days) + 1)
    - `completed_batches: int` (Abgeschlossene Staffeln)
    - `status: Literal['planned', 'active', 'completed', 'cancelled']`
    - `reminder_days_before: int` (Erinnerung N Tage vor naechster Aussaat, Default: 3)
    - `notes: Optional[str]`
    - `created_at: datetime`
    - `updated_at: datetime`
  - **Betriebs-Kontingente (v2.9, #2776):** keine agronomischen Werte, sondern Grenzen dafür, wie viel Arbeit ein Erzeugen-Aufruf macht — jede Staffel ist ein Durchlauf mit Eintrag, Slot-Wahl und Kante, alle in einer Anfrage (REST und MCP, Trockenlauf eingeschlossen). Höchstens **104 Staffeln** je Plan (`MAX_SUCCESSION_BATCHES`, zwei Jahre wöchentlich), `interval_days` höchstens **365**, Aussaatfenster `end_date - start_date` höchstens **1096 Tage** (drei Jahre), `plants_per_batch` höchstens **10 000**. Eine Überschreitung beim Anlegen oder Ändern ist 422; Fenster und Staffelzahl melden `succession.quota_exceeded` mit `quota` (`window_days` / `batches`), `limit` und `current`. Das Erzeugen baut nie mehr Durchläufe als das Kontingent, auch nicht für einen älteren gespeicherten Plan.

### Konfigurationsregeln:

| Run-Type | Entries | Constraint |
|----------|---------|------------|
| `monoculture` | Genau 1 | Genau ein Entry mit species_key |
| `clone` | Genau 1 | Genau ein Entry; `source_plant_key` auf PlantingRun erforderlich |

### Edges (ArangoDB Edge Collections):

**Run-Membership:**

- **`run_contains`**: `PlantingRun → PlantInstance`
  - Properties:
    - `added_at: datetime` (Wann wurde die Pflanze dem Run zugeordnet)
    - `detached_at: Optional[datetime]` (Wann wurde die Pflanze abgetrennt; `null` = aktiv)
    - `detach_category: Optional[Literal['disease', 'pest', 'stunted', 'male_plant', 'selection', 'transplant', 'death', 'other']]` (Strukturierte Kategorie fuer Auswertung)
    - `detach_reason: Optional[str]` (Freitext-Details, z.B. "Braunfaeule an Staengelbasis")

**Run-Infrastruktur:**

- **`run_at_location`**: `PlantingRun → Location` (Multi-Edge moeglich: Anzuchtort → Endstandort)
  - Properties:
    - `assigned_at: datetime`
    - `removed_at: Optional[datetime]`
    - `location_role: Literal['propagation', 'final', 'temporary']`
    - `notes: Optional[str]`

<!-- Quelle: REQ-053 v1.4 GP-FR-065/066, §20.6, 2026-10-15 -->
- **`run_planned_at`**: `PlantingRun → Slot` (**neu**, geplante Belegung **mit Zeitfenster** — REQ-053 GP-FR-065, D-20)
  - Properties:
    - `entry_key: str` (welcher Entry des Runs den Slot belegt)
    - `planned_species_key: str` (denormalisiert vom Entry, fuer Plan-Darstellung und Fruchtfolge-Hinweis ohne Join)
    - `sequence: int` (Reihenfolge, in der `create-plants` die Slots fuellt — aus `compute_layout`: Reihe, dann Position)
    - `planned_from: date` (= `run.planned_start_date`)
    - `planned_until: Optional[date]` (geplantes Ende aus Kulturdauer des Steckbriefs oder manuell; `null` = offen)
    - `planned_at: datetime` (Zeitpunkt der Reservierung)
  - Regeln:
    - Ein Slot darf fuer **mehrere** Runs reserviert sein, solange sich die Zeitfenster **nicht ueberlappen** (Nachkultur: Feldsalat nach Tomate im selben Slot). Ueberlappung → 409 `slot.already_planned {conflicting_run_key, overlap_from, overlap_until}`; ein offenes Fenster (`planned_until = null`) ueberlappt mit jedem spaeteren Beginn.
    - Eine **aktive** Pflanze im Slot (`placed_in`, `removed_on = null`) blockiert jede Reservierung, deren `planned_from` vor dem erwarteten Ende des laufenden Runs liegt (Hinweis); eine Reservierung mit spaeterem `planned_from` ist erlaubt.
    - `slot_keys` muessen Slots von `run.location_key` sein (Referenzaufloesung REQ-053 GP-NFR-058); die Kante wird vom `POST /planting-runs` (GP-API-020) bzw. `plan-slots` (GP-API-021) geschrieben, nie vom Client als Rohkante.
    - `create-plants` mit `assign_to_slots = true` konsumiert die Kanten in `sequence`-Reihenfolge (GP-FR-066, s. §4.3); nicht konsumierte Reservierungen bleiben bestehen, bis der Run `completed`/`cancelled` wird oder der Nutzer sie ueber GP-API-022 freigibt.
    - Die Kante ist **keine** Belegung: `Slot.currently_occupied` setzt erst `placed_in`. Der Plan zeigt reservierte, leere Positionen gestrichelt mit Datum (REQ-053 GP-FR-074, §11.3 Zustand `planned`).
<!-- /Quelle: REQ-053 -->

- **`run_uses_substrate`**: `PlantingRun → SubstrateBatch`
  - Properties:
    - `assigned_at: datetime`
    - `volume_liters: Optional[float]` (Verbrauchte Menge)

- **`has_entry`**: `PlantingRun → PlantingRunEntry`
  - Properties: (keine)

- **`entry_for_species`**: `PlantingRunEntry → Species`
  - Properties: (keine)

- **`entry_for_cultivar`**: `PlantingRunEntry → Cultivar` (optional)
  - Properties: (keine)

**Run-Level-Management (Dual-Support: Run ODER standalone PlantInstance):**

Die folgenden Edges werden primaer auf PlantingRun angelegt. Fuer standalone PlantInstances (nicht in einem aktiven Run) werden dieselben Edge-Collections verwendet, aber mit `plant_instances` als Quell-Vertex.

- **`current_phase`**: `PlantingRun|PlantInstance → GrowthPhase` (REQ-003)
- **`phase_history`**: `PlantingRun|PlantInstance → PhaseHistory` (REQ-003)
- **`has_season`**: `PlantingRun|PlantInstance → SeasonalCycle` (REQ-003)
- **`has_task`**: `PlantingRun|PlantInstance → Task` (REQ-006)
- **`follows`**: `PlantingRun|PlantInstance → WorkflowTemplate` (REQ-006)
- **`executing`**: `PlantingRun|PlantInstance → WorkflowExecution` (REQ-006)
- **`has_care_profile`**: `PlantingRun|PlantInstance → CareProfile` (REQ-022)
- **`has_overwintering_profile`**: `PlantingRun|PlantInstance → OverwinteringProfile` (REQ-022)
- **`inspected_by`**: `PlantingRun|PlantInstance → Inspection` (REQ-010)
- **`observed_for_harvest`**: `PlantingRun|PlantInstance → HarvestObservation` (REQ-007)
- **`underwent_protocol`**: `PlantingRun|PlantInstance → PreHarvestProtocol` (REQ-007)

**Run-Level-Management (nur Run):**

- **`run_follows_plan`**: `PlantingRun → NutrientPlan` (REQ-004)
  - Properties: `assigned_at: datetime`, `assigned_by: str`
- **`run_produced`**: `PlantingRun → Batch` (REQ-007)
  - Properties: `harvested_at: datetime`, `plant_count: int`, `notes: Optional[str]`
- **`training_on`**: `TrainingEvent → PlantingRun` (REQ-006)
- **`has_canopy_measurement`**: `PlantingRun → CanopyMeasurement` (REQ-006)
- **`to_run`**: `TreatmentApplication → PlantingRun` (REQ-010, ex `to_plant`)
- **`notification_for_run`**: `Notification → PlantingRun` (REQ-030)

**Standalone-Management (nur PlantInstance):**

- **`follows_plan`**: `PlantInstance → NutrientPlan` (REQ-004, nur standalone)
- **`fed_by`**: `PlantingRun|PlantInstance → FeedingEvent` (REQ-004)

**Edges die immer auf PlantInstance bleiben (unabhaengig von Run):**

- **`placed_in`**: `PlantInstance → Slot` (Individuelle Slot-Zuweisung)
- **`succeeds`**: `PlantInstance → PlantInstance` (Crop Rotation per Beet-Position)
- **`descended_from`**: `PlantInstance → PlantInstance` (Genetische Linie, REQ-017)
- **`grafted_onto`**: `PlantInstance → PlantInstance` (Veredelung, REQ-017)
- **`has_phenotype`**: `PlantInstance → PhenotypeNote` (Phaenotyp, REQ-017)
- **`propagated_from`**: `PropagationEvent → PlantInstance` (Vermehrung, REQ-017)
- **`resulted_in`**: `PropagationEvent → PlantInstance` (Vermehrung, REQ-017)
- **`grown_in`**: `PlantInstance → SubstrateBatch` (Substrat, REQ-019)
- **`hermie_on_plant`**: `HermaphroditismFinding → PlantInstance` (IPM individual, REQ-010)
- **`pollination_affected`**: `PollinationCheck → PlantInstance` (IPM individual, REQ-010)
- **`has_diary_entry`**: `PlantInstance → PlantDiaryEntry` (Tagebuch)

**Sukzession:**

<!-- Quelle: Outdoor-Garden-Planner Review G-009 -->
- **`has_succession_plan`**: `SuccessionPlan → PlantingRun` (1:N, Plan generiert Runs)
- **`succession_at`**: `SuccessionPlan → Location` (N:1, Staffelanbau an Standort)

### AQL-Beispielqueries (ArangoDB 3.11+):

**1. PlantingRun mit Phase, Entries und Pflanzen laden:**
```aql
LET run = DOCUMENT("planting_runs", @run_key)

LET current_phase = FIRST(
    FOR phase IN 1..1 OUTBOUND run current_phase
    RETURN phase
)

LET entries = (
    FOR v, e IN 1..1 OUTBOUND run has_entry
    LET species = FIRST(FOR s IN 1..1 OUTBOUND v entry_for_species RETURN s)
    LET cultivar = FIRST(FOR c IN 1..1 OUTBOUND v entry_for_cultivar RETURN c)
    RETURN MERGE(v, {
        species_name: species.scientific_name,
        species_common_names: species.common_names,
        cultivar_name: cultivar.name
    })
)

LET plants = (
    FOR v, e IN 1..1 OUTBOUND run run_contains
    FILTER e.detached_at == null
    RETURN {
        plant: v,
        added_at: e.added_at
    }
)

LET location = FIRST(
    FOR v, e IN 1..1 OUTBOUND run run_at_location
    FILTER e.removed_at == null
    RETURN v
)

LET substrate = FIRST(
    FOR v, e IN 1..1 OUTBOUND run run_uses_substrate
    RETURN MERGE(v, { volume_used: e.volume_liters })
)

RETURN MERGE(run, {
    current_phase: current_phase,
    entries: entries,
    plants: plants,
    active_plant_count: LENGTH(plants),
    location: location,
    substrate: substrate
})
```

**2. Run-Level Phasenwechsel — Phase auf dem Run aktualisieren:**
```aql
// Atomarer Phasenwechsel: alte current_phase-Edge entfernen, neue setzen, PhaseHistory schreiben
LET run = DOCUMENT("planting_runs", @run_key)

// Alte Phase-Edge entfernen
LET old_edge = FIRST(
    FOR v, e IN 1..1 OUTBOUND run current_phase
    RETURN e
)
LET removed = old_edge != null ? (REMOVE old_edge._key IN current_phase RETURN OLD) : null

// Neue Phase-Edge setzen
INSERT { _from: run._id, _to: CONCAT("growth_phases/", @target_phase_key) }
INTO current_phase

// PhaseHistory schreiben (alte Phase abschliessen)
FOR h IN phase_history
    FILTER h._from == run._id AND h.exited_at == null
    UPDATE h WITH { exited_at: DATE_NOW(), actual_duration_days: DATE_DIFF(h.entered_at, DATE_NOW(), "day") }
    IN phase_history

// Neue PhaseHistory anlegen
INSERT { _from: run._id, _to: CONCAT("growth_phases/", @target_phase_key), entered_at: DATE_NOW(), exited_at: null }
INTO phase_history

// Run-Dokument aktualisieren
UPDATE run._key WITH {
    current_phase_key: @target_phase_key,
    current_phase_started_at: DATE_NOW(),
    updated_at: DATE_NOW()
} IN planting_runs
```

**3. Alle aktiven Runs an einem Standort mit Statistiken:**
```aql
FOR run IN planting_runs
    FILTER run.status IN ["active", "harvesting"]

    LET location = FIRST(
        FOR v IN 1..1 OUTBOUND run run_at_location
        RETURN v
    )
    FILTER location._key == @location_key

    LET active_count = LENGTH(
        FOR plant, e IN 1..1 OUTBOUND run run_contains
        FILTER e.detached_at == null AND plant.removed_on == null
        RETURN 1
    )
    LET detached_count = LENGTH(
        FOR plant, e IN 1..1 OUTBOUND run run_contains
        FILTER e.detached_at != null
        RETURN 1
    )

    LET current_phase = FIRST(
        FOR phase IN 1..1 OUTBOUND run current_phase
        RETURN phase.name
    )

    RETURN {
        run_key: run._key,
        run_name: run.name,
        run_type: run.run_type,
        status: run.status,
        current_phase: current_phase,
        planned_quantity: run.planned_quantity,
        active_plants: active_count,
        detached_plants: detached_count,
        started_at: run.started_at
    }
```

**4. Seed-to-Shelf Traceability — Rueckverfolgung von Batch zu Run:**
```aql
LET batch = DOCUMENT("batches", @batch_key)

LET source_run = FIRST(
    FOR run, e IN 1..1 INBOUND batch run_produced
    RETURN { run, harvested_at: e.harvested_at, plant_count: e.plant_count }
)

LET run_detail = source_run != null ? (
    LET entries = (
        FOR entry IN 1..1 OUTBOUND source_run.run has_entry
        LET species = FIRST(FOR s IN 1..1 OUTBOUND entry entry_for_species RETURN s)
        LET cultivar = FIRST(FOR c IN 1..1 OUTBOUND entry entry_for_cultivar RETURN c)
        RETURN {
            species: species.scientific_name,
            cultivar: cultivar.name,
            quantity: entry.quantity
        }
    )
    LET location = FIRST(FOR v IN 1..1 OUTBOUND source_run.run run_at_location RETURN v)
    LET substrate = FIRST(FOR v IN 1..1 OUTBOUND source_run.run run_uses_substrate RETURN v)

    RETURN {
        run_key: source_run.run._key,
        run_name: source_run.run.name,
        run_type: source_run.run.run_type,
        entries: entries,
        location_name: location.name,
        substrate_batch_id: substrate.batch_id,
        source_plant_key: source_run.run.source_plant_key,
        started_at: source_run.run.started_at,
        harvested_at: source_run.harvested_at
    }
) : null

RETURN {
    batch_id: batch.batch_id,
    harvest_date: batch.harvest_date,
    quality_grade: batch.quality_grade,
    wet_weight_g: batch.wet_weight_g,
    traceability: run_detail
}
```

**5. Tagebuch-Eintraege einer Pflanze im Run laden:**
```aql
LET plant = DOCUMENT("plant_instances", @plant_key)

// Sicherstellen, dass Pflanze zum Run gehoert
LET in_run = LENGTH(
    FOR run, e IN 1..1 INBOUND plant run_contains
    FILTER run._key == @run_key AND e.detached_at == null
    RETURN 1
) > 0

FILTER in_run

FOR entry, e IN 1..1 OUTBOUND plant has_diary_entry
    SORT entry.created_at DESC
    LIMIT @offset, @limit
    RETURN entry
```

**6. Aggregiertes Tagebuch aller Pflanzen im Run:**
```aql
LET run = DOCUMENT("planting_runs", @run_key)

FOR plant, rc_edge IN 1..1 OUTBOUND run run_contains
    FILTER rc_edge.detached_at == null

    FOR diary, de IN 1..1 OUTBOUND plant has_diary_entry
        SORT diary.created_at DESC
        LIMIT @offset, @limit
        RETURN {
            plant_key: plant._key,
            plant_id: plant.instance_id,
            plant_name: plant.plant_name,
            diary_entry: diary
        }
```

### Seed-Daten:

**Szenario 1 — Monokultur (Tomate San Marzano):**
```json
// planting_runs collection
{
    "_key": "tomaten_hochbeet_a_2025",
    "name": "Tomaten Hochbeet A 2025",
    "run_type": "monoculture",
    "status": "active",
    "planned_quantity": 20,
    "actual_quantity": 20,
    "current_phase_key": "vegetative",
    "current_phase_started_at": "2025-06-01T09:00:00Z",
    "planned_start_date": "2025-05-01",
    "started_at": "2025-05-03T09:00:00Z",
    "completed_at": null,
    "source_plant_key": null,
    "notes": "Erste Runde San Marzano fuer Passata-Produktion",
    "created_at": "2025-04-15T10:00:00Z",
    "updated_at": "2025-06-01T09:00:00Z"
}

// planting_run_entries collection
{
    "_key": "tomaten_hba_entry_01",
    "species_key": "solanum_lycopersicum",
    "cultivar_key": "san_marzano",
    "quantity": 20,
    "id_prefix": "TOM",
    "spacing_cm": 50,
    "notes": null
}

// has_entry edge
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "planting_run_entries/tomaten_hba_entry_01" }

// entry_for_species edge
{ "_from": "planting_run_entries/tomaten_hba_entry_01", "_to": "species/solanum_lycopersicum" }

// entry_for_cultivar edge
{ "_from": "planting_run_entries/tomaten_hba_entry_01", "_to": "cultivars/san_marzano" }

// run_at_location edge
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "locations/hochbeet_a", "assigned_at": "2025-05-03T09:00:00Z" }

// run_uses_substrate edge
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "substrate_batches/bio_erde_2025_03", "assigned_at": "2025-05-03T09:00:00Z", "volume_liters": 200 }

// current_phase edge (Run-Level!)
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "growth_phases/vegetative" }

// run_contains edges (Auszug)
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "plant_instances/HOCHBEETA_TOM_01", "added_at": "2025-05-03T09:00:00Z", "detached_at": null }
{ "_from": "planting_runs/tomaten_hochbeet_a_2025", "_to": "plant_instances/HOCHBEETA_TOM_02", "added_at": "2025-05-03T09:00:00Z", "detached_at": null }
// … bis HOCHBEETA_TOM_20
```

**Szenario 2 — Klone (Cannabis White Widow):**
```json
// planting_runs collection
{
    "_key": "ww_klone_runde3",
    "name": "White Widow Klone Runde 3",
    "run_type": "clone",
    "status": "active",
    "planned_quantity": 10,
    "actual_quantity": 10,
    "current_phase_key": "rooting",
    "current_phase_started_at": "2025-06-01T08:00:00Z",
    "planned_start_date": "2025-06-01",
    "started_at": "2025-06-01T08:00:00Z",
    "completed_at": null,
    "source_plant_key": "GROWZELT1_MOTHER_WW01",
    "notes": "Stecklinge von Mutterpflanze WW01, Bewurzelungsgel Clonex",
    "created_at": "2025-05-28T14:00:00Z",
    "updated_at": "2025-06-01T08:00:00Z"
}

// planting_run_entries collection
{
    "_key": "ww_klone_r3_entry_01",
    "species_key": "cannabis_sativa",
    "cultivar_key": "white_widow",
    "quantity": 10,
    "id_prefix": "WW3",
    "spacing_cm": 30,
    "notes": "Bewurzelungsgel: Clonex, Stecklinge 10–15 cm"
}

// has_entry edge
{ "_from": "planting_runs/ww_klone_runde3", "_to": "planting_run_entries/ww_klone_r3_entry_01" }

// current_phase edge (Run-Level!)
{ "_from": "planting_runs/ww_klone_runde3", "_to": "growth_phases/rooting" }

// run_contains edges (Auszug)
{ "_from": "planting_runs/ww_klone_runde3", "_to": "plant_instances/GROWZELT1_WW3_01", "added_at": "2025-06-01T08:00:00Z", "detached_at": null }
// … bis GROWZELT1_WW3_10
```

**Szenario 3 — Tagebuch-Eintraege:**
```json
// plant_diary_entries collection
{
    "_key": "diary_tom05_01",
    "entry_type": "problem",
    "title": "Braune Flecken an unteren Blaettern",
    "text": "Die unteren 3 Blaetter zeigen braune Flecken, moeglicherweise Septoria. Betroffene Blaetter entfernt.",
    "photo_refs": ["01HQ8X9V3J7P5K2N4M6T8R0S2W"],
    "tags": ["septoria", "blaetter", "krankheit"],
    "measurements": null,
    "created_by": "user_max",
    "created_at": "2025-07-15T14:30:00Z",
    "updated_at": "2025-07-15T14:30:00Z"
}

{
    "_key": "diary_tom05_02",
    "entry_type": "measurement",
    "title": "Woechentliche Messung",
    "text": "Pflanze hat sich nach Blattentfernung gut erholt.",
    "photo_refs": [],
    "tags": ["messung", "wachstum"],
    "measurements": {"height_cm": 85, "branch_count": 6, "stem_diameter_mm": 12},
    "created_by": "user_max",
    "created_at": "2025-07-22T10:00:00Z",
    "updated_at": "2025-07-22T10:00:00Z"
}

// has_diary_entry edges
{ "_from": "plant_instances/HOCHBEETA_TOM_05", "_to": "plant_diary_entries/diary_tom05_01" }
{ "_from": "plant_instances/HOCHBEETA_TOM_05", "_to": "plant_diary_entries/diary_tom05_02" }
```

## 3. Technische Umsetzung (Python)

### Enumerationen:

```python
from enum import StrEnum

class PlantingRunType(StrEnum):
    """Typ des Pflanzdurchlaufs"""
    MONOCULTURE = "monoculture"      # Eine Art, eine Sorte
    CLONE = "clone"                  # Stecklinge von einer Mutterpflanze

class PlantingRunStatus(StrEnum):
    """Status-State-Machine fuer Pflanzdurchlaeufe"""
    PLANNED = "planned"        # Geplant, noch nicht gestartet
    ACTIVE = "active"          # Pflanzen angelegt, Durchlauf laeuft
    HARVESTING = "harvesting"  # Erntephase (teil- oder komplett)
    COMPLETED = "completed"    # Abgeschlossen (alle Pflanzen entfernt/geerntet)
    CANCELLED = "cancelled"    # Abgebrochen (vor oder waehrend Durchlauf)

class DiaryEntryType(StrEnum):
    """Typ eines Tagebuch-Eintrags"""
    OBSERVATION = "observation"    # Allgemeine Beobachtung
    PROBLEM = "problem"            # Problem/Krankheit/Schaedling
    MILESTONE = "milestone"        # Meilenstein (erste Bluete, erste Frucht etc.)
    MEASUREMENT = "measurement"    # Strukturierte Messung
    PHOTO = "photo"                # Foto-Dokumentation
    NOTE = "note"                  # Freitext-Notiz

class DiaryAnalysisState(StrEnum):
    """Zustand der KI-Analyse eines Tagebuch-Eintrags (REQ-050 §2.2)"""
    NONE = "none"                  # nicht zur Analyse markiert
    REQUESTED = "requested"        # vom Nutzer markiert, wartet auf einen Agenten
    IN_PROGRESS = "in_progress"    # von einem Agenten beansprucht (Lease laeuft)
    COMPLETED = "completed"        # Ergebnis liegt vor
    FAILED = "failed"              # Agent hat einen Fehler gemeldet
```

### Status-Transitions:

```python
ALLOWED_STATUS_TRANSITIONS: dict[PlantingRunStatus, list[PlantingRunStatus]] = {
    PlantingRunStatus.PLANNED: [
        PlantingRunStatus.ACTIVE,
        PlantingRunStatus.CANCELLED,
    ],
    PlantingRunStatus.ACTIVE: [
        PlantingRunStatus.HARVESTING,
        PlantingRunStatus.COMPLETED,
        PlantingRunStatus.CANCELLED,
    ],
    PlantingRunStatus.HARVESTING: [
        PlantingRunStatus.COMPLETED,
        PlantingRunStatus.CANCELLED,
    ],
    PlantingRunStatus.COMPLETED: [],   # Terminal
    PlantingRunStatus.CANCELLED: [],   # Terminal
}
```

### Pydantic-Modelle:

**1. PlantingRunEntry-Model:**
```python
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

PlanRole = Literal['main_crop', 'green_manure', 'fallow']  # REQ-001 / REQ-053 §16.3 GP-FR-138

class PlantingRunEntryCreate(BaseModel):
    """Erstellt einen Eintrag fuer die Artenzusammensetzung (Layout-Felder: REQ-053 v1.4 GP-FR-060)"""

    species_key: str = Field(description="Key der Species in ArangoDB")
    cultivar_key: Optional[str] = Field(None, description="Key der Cultivar (optional)")
    quantity: int = Field(ge=1, le=1000, description="Geplante Anzahl Pflanzen fuer diese Art")
    id_prefix: Optional[str] = Field(
        None,
        max_length=5,
        pattern=r'^[A-Z]{2,5}$',
        description="Praefix fuer auto-generierte Pflanzen-IDs (z.B. 'TOM', 'WW3')"
    )
    spacing_cm: Optional[int] = Field(None, ge=5, le=1500, description="Pflanzabstand in der Reihe in cm (Obergrenze 1500, REQ-053 GP-FR-060)")
    # Layout (REQ-053 v1.4 §11.2 GP-FR-060, §20.6)
    row_spacing_cm: Optional[int] = Field(None, ge=5, le=1500, description="Reihenabstand in cm (Obergrenze 1500, REQ-053 GP-FR-060)")
    row_direction: Optional[Literal['along_length', 'along_width']] = None
    edge_margin_along_cm: Optional[int] = Field(None, ge=0, le=200, description="Standard spacing/2")
    edge_margin_across_cm: Optional[int] = Field(None, ge=0, le=200, description="Standard row_spacing/2")
    depth_cm: Optional[int] = Field(None, ge=0, le=100)
    depth_kind: Optional[Literal['sowing', 'planting']] = None
    sowing_spacing_cm: Optional[int] = Field(None, ge=1, le=1000, description="Nur Direktsaat")
    thinning_to_cm: Optional[int] = Field(None, ge=1, le=1000, description="Nur Direktsaat; >= sowing_spacing_cm")
    layout_strategy: Optional[Literal['grid', 'rows', 'triangular', 'zone', 'free']] = None
    placement_hint: Optional[Literal['interior', 'edge', 'corner']] = None
    row_assignment: Optional[list[int]] = Field(None, description="Reihenindizes bei alternierenden Reihen (GP-FR-070)")
    notes: Optional[str] = Field(None, max_length=500)

    @model_validator(mode='after')
    def validate_layout(self):
        if self.depth_cm is not None and self.depth_kind is None:
            raise ValueError("depth_kind ist erforderlich, wenn depth_cm gesetzt ist")
        if self.thinning_to_cm is not None and self.sowing_spacing_cm is not None \
                and self.thinning_to_cm < self.sowing_spacing_cm:
            raise ValueError("thinning_to_cm muss >= sowing_spacing_cm sein")
        if self.layout_strategy in ('rows', 'triangular', 'grid') and self.spacing_cm is None:
            raise ValueError(f"layout_strategy='{self.layout_strategy}' erfordert spacing_cm")
        return self
```

**2. PlantingRun-Models:**
```python
from datetime import date, datetime
from typing import Optional

class PlantingRunCreate(BaseModel):
    """Erstellt einen neuen Pflanzdurchlauf"""

    name: str = Field(min_length=1, max_length=200, description="Benutzerfreundlicher Name")
    run_type: PlantingRunType
    planned_quantity: int = Field(ge=1, le=10000, description="Geplante Gesamtanzahl Pflanzen")
    planned_start_date: Optional[date] = Field(None, description="Geplantes Startdatum")
    source_plant_key: Optional[str] = Field(
        None, description="Mutterpflanze (nur bei clone-Typ)"
    )
    clone_generation: Optional[int] = Field(
        None, ge=1, le=50,
        description="Klon-Generation (1 = direkt von Saat-Pflanze, 2+ = Klon vom Klon)"
    )
    propagation_method: Optional[str] = Field(
        None,
        description="Vermehrungsmethode: 'seed', 'cutting', 'tissue_culture', 'air_layer', 'division'"
    )
    clone_from_run_key: Optional[str] = Field(
        None,
        description="Key eines bestehenden Runs als Vorlage (Staffelanbau/Succession Planting)"
    )
    location_key: Optional[str] = Field(None, description="Standort-Zuordnung")
    substrate_batch_key: Optional[str] = Field(None, description="Substrat-Charge")
    substrate_volume_liters: Optional[float] = Field(None, gt=0, description="Verbrauchte Substrat-Menge")
    entries: list[PlantingRunEntryCreate] = Field(min_length=1, max_length=1)
    notes: Optional[str] = Field(None, max_length=2000)
    # REQ-053 v1.4 §16.3 / §20.6 / GP-FR-132; REQ-054 O-04
    plan_role: PlanRole = Field('main_crop', description="main_crop | green_manure — 'fallow' nie am Run (REQ-053 GP-FR-138)")
    rotation_override_reason: Optional[str] = Field(None, max_length=500, description="Grund fuer 'Trotzdem pflanzen' (GP-FR-132)")
    reserved_area_m2: Optional[float] = Field(None, gt=0, description="Flaechige Reservierung vor der Slot-Berechnung (REQ-054 O-04)")
    planned_from: Optional[date] = None
    planned_until: Optional[date] = None
    source: Optional[str] = Field(None, max_length=50, description="manual | plan_editor | succession | allocation | season_copy (Service-Allowlist)")

    @model_validator(mode='after')
    def validate_run_type_constraints(self):
        """Validiert Typ-spezifische Constraints"""

        if self.plan_role == 'fallow':
            raise ValueError("plan_role='fallow' ist am Durchlauf nicht erlaubt (nur CropRotationPlan, REQ-002)")
        # plan_role='green_manure' verlangt Species.green_manure_suitable=True — Service-Pruefung (REQ-053 GP-FR-138)
        if self.planned_from and self.planned_until and self.planned_until < self.planned_from:
            raise ValueError("planned_until muss >= planned_from sein")

        if self.run_type == PlantingRunType.CLONE:
            if not self.source_plant_key:
                raise ValueError(
                    "source_plant_key ist erforderlich fuer Clone-Durchlaeufe"
                )

        if len(self.entries) != 1:
            raise ValueError(
                f"{self.run_type}-Durchlaeufe erlauben genau 1 Entry, "
                f"erhalten: {len(self.entries)}"
            )

        # Quantity-Konsistenz
        total_entry_quantity = sum(e.quantity for e in self.entries)
        if total_entry_quantity != self.planned_quantity:
            raise ValueError(
                f"Summe der Entry-Quantities ({total_entry_quantity}) "
                f"muss planned_quantity ({self.planned_quantity}) entsprechen"
            )

        return self

class PlantingRunUpdate(BaseModel):
    """Aktualisiert einen bestehenden Pflanzdurchlauf"""

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    planned_start_date: Optional[date] = None
    notes: Optional[str] = Field(None, max_length=2000)

class PlantingRunResponse(BaseModel):
    """Antwort-Schema fuer einen Pflanzdurchlauf"""

    key: str
    name: str
    run_type: PlantingRunType
    status: PlantingRunStatus
    planned_quantity: int
    actual_quantity: int
    current_phase_key: Optional[str]
    current_phase_started_at: Optional[datetime]
    planned_start_date: Optional[date]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    source_plant_key: Optional[str]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime
```

**3. Batch-Operation-Models:**
```python
class BatchCreatePlantsRequest(BaseModel):
    """Erstellt N Pflanzen fuer einen PlantingRun"""

    assign_to_slots: bool = Field(
        default=True,
        description=(
            "Slots zuweisen: zuerst die per run_planned_at reservierten Slots in sequence-Reihenfolge "
            "(REQ-053 GP-FR-066), erst danach freie Slots am Standort (Bestandsverhalten). "
            "Default True, weil create-plants schon immer freie Slots belegt hat; False erzeugt Pflanzen ohne Slot "
            "(REQ-053 WP 3.2)."
        )
    )
    planted_on: Optional[date] = Field(
        None,
        description="Pflanzdatum (Default: heute)"
    )

class BatchCreatePlantsResponse(BaseModel):
    """Ergebnis der Batch-Pflanzen-Erstellung"""

    run_key: str
    created_count: int
    plant_keys: list[str]
    assigned_slots: Optional[list[str]]
    warnings: list[str]

class AdoptPlantsRequest(BaseModel):
    """Nimmt bestehende standalone PlantInstances in den Run auf.

    Validierung:
    - Jede Pflanze darf nicht bereits in einem aktiven Run sein; ein Run, von dem sie abgetrennt wurde, zaehlt nicht
    - Kommt eine Pflanze in den Run zurueck, von dem sie abgetrennt wurde, zaehlt sie nicht erneut zu actual_quantity
    - Jede Pflanze darf nicht removed sein (removed_on == null)
    - Species der Pflanze muss zum Entry des Runs passen (Monokultur/Clone)
    - Run muss Status 'planned' oder 'active' haben
    """

    plant_keys: list[str] = Field(
        min_length=1,
        description="Keys der bestehenden PlantInstances die aufgenommen werden sollen"
    )

class AdoptPlantsResponse(BaseModel):
    """Ergebnis der Adopt-Operation"""

    run_key: str
    adopted_count: int
    adopted_keys: list[str]
    skipped: list[dict]  # [{ plant_key, reason }]
    run_status: str
    run_phase: Optional[str]

class RunTransitionRequest(BaseModel):
    """Run-Level Phasenwechsel — der Run und seine Pflanzen wechseln gemeinsam.

    Kein exclude, kein per-Plant-Filter: der Run ist die Verwaltungseinheit.
    """

    target_phase_key: str = Field(description="Ziel-Phase Key (z.B. 'flowering')")
    target_phase_name: Optional[str] = Field(None, description="Ziel-Phase Name (fuer Anzeige)")
    override_reason: Optional[str] = Field(
        None,
        description="Grund fuer manuellen Override (ueberspringt Regel-Pruefung)"
    )

class RunTransitionResponse(BaseModel):
    """Ergebnis des Run-Level Phasenwechsels"""

    run_key: str
    previous_phase: Optional[str]
    new_phase: str
    transitioned_at: datetime
    moved_plant_keys: list[str]  # Pflanzen, die die Phase gewechselt haben
    skipped: list[dict]  # [{ plant_key, reason: 'bolted' | 'phase_not_in_sequence' | 'ahead_of_run' }]

class BatchHarvestRequest(BaseModel):
    """Erstellt einen HarvestBatch aus einem PlantingRun"""

    harvest_type: str = Field(
        description="Ernte-Typ: 'partial' | 'final'"
    )
    wet_weight_g: float = Field(gt=0)
    per_plant_weights_g: Optional[dict[str, float]] = Field(
        None,
        description="Optionale Einzelgewichte pro Pflanze (plant_key → Gewicht in g). "
                    "Fuer Selektionsdaten und Ertragsverteilungs-Analyse."
    )
    quality_grade: Optional[str] = Field(
        None,
        pattern=r'^(A\+|A|B|C|D)$',
        description="Qualitaetsstufe"
    )
    harvester: str = Field(description="User-ID des Erntenden")
    weather_conditions: Optional[str] = None
    notes: Optional[str] = None

class BatchHarvestResponse(BaseModel):
    """Ergebnis der Batch-Ernte"""

    run_key: str
    batch_key: str
    batch_id: str
    harvested_plant_count: int
    wet_weight_g: float
    quality_grade: Optional[str]
    yield_statistics: Optional[dict] = Field(
        None,
        description="Ertragsverteilung wenn per_plant_weights angegeben: "
                    "{avg_g, min_g, max_g, median_g, stddev_g}"
    )
    run_status_after: PlantingRunStatus

class BatchRemoveRequest(BaseModel):
    """Entfernt alle Pflanzen aus dem Run und schliesst ihn ab"""

    reason: str = Field(
        min_length=1,
        description="Grund fuer die Entfernung (z.B. 'Saisonende', 'Krankheit')"
    )
    removed_on: Optional[date] = Field(
        None,
        description="Entfernungsdatum (Default: heute)"
    )

class BatchRemoveResponse(BaseModel):
    """Ergebnis der Batch-Entfernung"""

    run_key: str
    removed_count: int
    already_removed_count: int
    run_status_after: PlantingRunStatus

class DetachPlantRequest(BaseModel):
    """Trennt eine einzelne Pflanze vom Run ab.

    Die Pflanze erhaelt die aktuelle Phase des Runs kopiert und wird
    zur eigenstaendigen PlantInstance mit vollem Management.
    """

    category: str = Field(
        description="Strukturierte Detach-Kategorie: 'disease', 'pest', 'stunted', "
                    "'male_plant', 'selection', 'transplant', 'death', 'other'"
    )
    reason: str = Field(
        min_length=1,
        description="Freitext-Details zum Abtrennen (z.B. 'Braunfaeule am Staengel')"
    )
```

**4. Tagebuch-Models:**
```python
class PlantDiaryEntryCreate(BaseModel):
    """Erstellt einen Tagebuch-Eintrag fuer eine Pflanze"""

    entry_type: DiaryEntryType
    title: Optional[str] = Field(None, max_length=200)
    text: str = Field(min_length=1, max_length=5000)
    photo_refs: list[str] = Field(default_factory=list, max_length=5)
    tags: list[str] = Field(default_factory=list, max_length=20)
    measurements: Optional[dict] = Field(
        None,
        description="Strukturierte Messwerte: height_cm, leaf_count, branch_count, "
                    "stem_diameter_mm, canopy_width_cm etc."
    )
    # §2.3a — NUR die Erlaubnis zu schauen, nie der Inhalt. Die Messwerte selbst
    # tauchen in KEINEM Request-Schema auf: sie werden serverseitig aus dem
    # Standort der Pflanze aufgeloest, weil ein Wert, den der Client schreiben
    # kann, ein Wert ist, den der Client erfinden kann.
    capture_environment: bool = True

class PlantDiaryEntryUpdate(BaseModel):
    """Aktualisiert einen Tagebuch-Eintrag"""

    entry_type: Optional[DiaryEntryType] = None
    title: Optional[str] = Field(None, max_length=200)
    text: Optional[str] = Field(None, min_length=1, max_length=5000)
    photo_refs: Optional[list[str]] = Field(None, max_length=5)
    tags: Optional[list[str]] = Field(None, max_length=20)
    measurements: Optional[dict] = None

class PlantDiaryEntryResponse(BaseModel):
    """Antwort-Schema fuer einen Tagebuch-Eintrag"""

    key: str
    entry_type: DiaryEntryType
    title: Optional[str]
    text: str
    photo_refs: list[str]
    tags: list[str]
    measurements: Optional[dict]
    created_by: str
    created_at: datetime
    updated_at: datetime

    # Umgebungs-Schnappschuss (§2.3a). Bewusst NUR in der Response und bewusst
    # NEBEN `measurements` statt darin: dieses Dict ist das der Gaertnerin,
    # frei und ohne Provenienz. Zusammengelegt waere spaeter nicht mehr
    # erkennbar, was gemessen und was notiert wurde.
    environment: list[DiaryEnvironmentReading] = Field(default_factory=list)
    environment_captured_at: Optional[datetime] = None
    # Sagt, WAS eine leere Liste bedeutet — nie aus ihrer Laenge ableiten.
    environment_status: DiaryEnvironmentStatus = DiaryEnvironmentStatus.NOT_ATTEMPTED

    # KI-Analyse (REQ-050). Bewusst NUR in der Response — der Analyse-Zustand
    # wird nicht per PUT gesetzt, sondern ueber die dedizierten Uebergaenge
    # aus REQ-050 §2.2. Deshalb tauchen diese Felder in Create/Update nicht auf.
    analysis_state: DiaryAnalysisState = DiaryAnalysisState.NONE
    analysis_requested_at: Optional[datetime] = None
    analysis_requested_by: Optional[str] = None
    # Lease-Felder: die Oberflaeche zeigt im Zustand in_progress "wird analysiert
    # seit ..." und braucht dafuer den Beanspruchungs-Zeitpunkt; der Ablauf macht
    # sichtbar, wann ein haengengebliebener Lauf wieder freigegeben wird.
    analysis_claimed_at: Optional[datetime] = None
    analysis_claimed_by: Optional[str] = None
    analysis_lease_expires_at: Optional[datetime] = None
    analysis: Optional[DiaryAnalysis] = None
    analysis_error: Optional[str] = None
```

### Engine-Logik:

**1. PlantingRunEngine — Batch-Erstellung:**
```python
from datetime import date, datetime
from typing import Optional

class PlantingRunEngine:
    """Kernlogik fuer Pflanzdurchlauf-Operationen"""

    @staticmethod
    def generate_plant_ids(
        location_key: str,
        entries: list[dict],
        existing_ids: set[str]
    ) -> list[dict]:
        """
        Generiert eindeutige Pflanzen-IDs basierend auf Location und Entry-Praefix.

        Format: {LOCATION}_{PREFIX}_{SEQ:02d}, ohne Standort LOC_{PREFIX}_{SEQ:02d}
        Beispiel: HOCHBEETA_TOM_01, HOCHBEETA_TOM_02, ...
        """
        result = []
        location_prefix = location_key.upper()

        for entry in entries:
            prefix = entry.get('id_prefix') or entry['species_key'][:3].upper()
            seq = 1

            for _ in range(entry['quantity']):
                while True:
                    instance_id = f"{location_prefix}_{prefix}_{seq:02d}"
                    if instance_id not in existing_ids:
                        break
                    seq += 1

                result.append({
                    'entry_key': entry['_key'],
                    'instance_id': instance_id,
                    'species_key': entry['species_key'],
                    'cultivar_key': entry.get('cultivar_key'),
                })
                existing_ids.add(instance_id)
                seq += 1

        return result

    @staticmethod
    def validate_status_transition(
        current: PlantingRunStatus,
        target: PlantingRunStatus
    ) -> None:
        """Prueft ob ein Status-Uebergang erlaubt ist"""
        allowed = ALLOWED_STATUS_TRANSITIONS.get(current, [])
        if target not in allowed:
            raise ValueError(
                f"Ungueltiger Status-Uebergang: {current} → {target}. "
                f"Erlaubt: {', '.join(str(s) for s in allowed) or 'keine (Terminal-Status)'}"
            )

    @staticmethod
    def calculate_batch_id(run_key: str, harvest_date: date, seq: int = 1) -> str:
        """
        Generiert eine Batch-ID fuer die Ernte.
        Format: RUN_{RUN_KEY}_{YYYYMMDD}_{SEQ}
        """
        return f"RUN_{run_key.upper()}_{harvest_date.strftime('%Y%m%d')}_{seq:02d}"
```

### Detach-Logik:

```python
class PlantingRunService:
    """Auszug: Detach-Logik mit Phase-Kopie"""

    async def detach_plant(
        self,
        run_key: str,
        plant_key: str,
        category: str,
        reason: str,
    ) -> None:
        """
        Trennt eine Pflanze vom Run ab und macht sie standalone.

        1. Setzt detached_at/detach_category/detach_reason auf run_contains-Edge
        2. Kopiert die aktuelle Run-Phase auf die PlantInstance:
           - plant.current_phase_key = run.current_phase_key
           - plant.current_phase_started_at = run.current_phase_started_at
           Schritte 2 bis 4 entfallen, wenn die Pflanze vorzeitig geschossen
           oder schon weiter als der Run ist (v2.13): Sie behaelt ihre Phase.
        3. Erzeugt eine eigene current_phase-Edge fuer die PlantInstance
        4. Kopiert die offene PhaseHistory vom Run auf die PlantInstance
        5. Snapshottet aktive Run-Treatments als geerbte to_plant-Edges (ADR-001)
        6. Ab sofort ist die Pflanze eigenstaendig verwaltbar
        """
        run = await self.run_repo.get(run_key)
        plant = await self.plant_repo.get(plant_key)
        detached_at = datetime.utcnow()

        # 1. Edge aktualisieren
        await self.run_repo.update_run_contains_edge(
            run_key=run_key,
            plant_key=plant_key,
            detached_at=detached_at,
            detach_category=category,
            detach_reason=reason,
        )

        # 2. Phase auf Plant kopieren
        if run.current_phase_key and not self._keeps_own_phase(plant, run):
            plant.current_phase_key = run.current_phase_key
            plant.current_phase_started_at = run.current_phase_started_at
            await self.plant_repo.update(plant_key, plant)

            # 3. Eigene current_phase-Edge erzeugen
            await self.phase_repo.create_current_phase_edge(
                entity_id=f"plant_instances/{plant_key}",
                phase_key=run.current_phase_key,
            )

            # 4. Offene PhaseHistory kopieren
            await self.phase_repo.copy_open_phase_history(
                source_id=f"planting_runs/{run_key}",
                target_id=f"plant_instances/{plant_key}",
            )

        # <!-- Quelle: ADR-001 / W-009 -->
        # 5. Karenz-Snapshot: Aktive Run-Treatments als geerbte to_plant-Edges
        #    (Workshop-Entscheidung 2026-04-27, Frage 1: nur AKTIVE Treatments)
        active_treatments = await self.ipm_repo.find_active_run_treatments(
            run_key=run_key,
            as_of=detached_at,  # Treatments mit safe_date >= detached_at
        )
        for treatment in active_treatments:
            await self.ipm_repo.create_inherited_to_plant_edge(
                treatment_key=treatment.key,
                target_plant_key=plant_key,
                inherited_from_run=run_key,
                inherited_at=detached_at,
            )
        # <!-- /Quelle: ADR-001 / W-009 -->

        # <!-- Quelle: Widerspruchsanalyse W-010 -->
        # 6. CareProfile-Snapshot (W-010): Aktuelles Run-CareProfile als
        #    Plant-CareProfile auf die detachte Plant kopieren. Die Plant
        #    kann ab jetzt ihr Profil individuell anpassen.
        run_care_profile = await self.care_repo.find_for_run(run_key)
        if run_care_profile is not None:
            await self.care_repo.create_for_plant(
                plant_key=plant_key,
                base=run_care_profile,
                inherited_from_run=run_key,
                inherited_at=detached_at,
            )
        # <!-- /Quelle: Widerspruchsanalyse W-010 -->
```

<!-- Quelle: ADR-001 / W-009 -->
**Karenz-Snapshot beim Detach (ADR-001):**

| Aspekt | Verhalten |
|--------|-----------|
| **Cutoff** | Nur Treatments mit `applied_at + safety_interval_days >= detached_at` werden gesnapshottet |
| **Edit nach Detach** | Korrekturen am Run-Treatment werden NICHT auf die geerbten Edges propagiert. Anwender editiert Geerbte separat. |
| **Re-attach** | Geerbte Edges bleiben erhalten — `SafetyIntervalValidator` deduppliziert via `_key` |
| **Migration (REQ-013-v2.0-Rollout)** | Hard Cutover: Migrations-Task erzeugt rückwirkend Snapshots für alle bestehenden detachten Plants. Lazy Migration explizit ausgeschlossen. |
<!-- /Quelle: ADR-001 / W-009 -->

### Datenvalidierung:

```python
from typing import Optional, Literal
from pydantic import BaseModel, Field, model_validator
from datetime import date, datetime

class PlantingRunDocument(BaseModel):
    """ArangoDB-Dokument-Schema fuer PlantingRun"""

    key: Optional[str] = Field(None, alias='_key')
    name: str = Field(min_length=1, max_length=200)
    run_type: PlantingRunType
    status: PlantingRunStatus = PlantingRunStatus.PLANNED
    planned_quantity: int = Field(ge=1, le=10000)
    actual_quantity: int = Field(default=0, ge=0)
    current_phase_key: Optional[str] = None
    current_phase_started_at: Optional[datetime] = None
    lifecycle_config_key: Optional[str] = None
    planned_start_date: Optional[date] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    source_plant_key: Optional[str] = None
    clone_generation: Optional[int] = Field(None, ge=1, le=50)
    propagation_method: Optional[str] = None
    clone_from_run_key: Optional[str] = None
    germination_count: Optional[int] = Field(None, ge=0)
    rooting_count: Optional[int] = Field(None, ge=0)
    survival_rate: Optional[float] = Field(None, ge=0.0, le=1.0)
    primary_loss_reason: Optional[str] = Field(None, max_length=200)
    nutrient_plan_key: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=2000)
    # REQ-053 v1.4 (§16.3, §20.6, GP-FR-132), REQ-054 O-04
    plan_role: PlanRole = 'main_crop'
    rotation_override_reason: Optional[str] = Field(None, max_length=500)
    reserved_area_m2: Optional[float] = Field(None, gt=0)
    planned_from: Optional[date] = None
    planned_until: Optional[date] = None
    source: Optional[str] = Field(None, max_length=50)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    @model_validator(mode='after')
    def validate_clone_source(self):
        if self.run_type == PlantingRunType.CLONE and not self.source_plant_key:
            raise ValueError("Clone-Durchlaeufe erfordern source_plant_key")
        if self.run_type != PlantingRunType.CLONE and self.source_plant_key:
            raise ValueError("source_plant_key nur bei Clone-Durchlaeufen erlaubt")
        return self

    @model_validator(mode='after')
    def validate_status_dates(self):
        if self.status == PlantingRunStatus.ACTIVE and not self.started_at:
            raise ValueError("Aktive Durchlaeufe erfordern started_at")
        if self.status in (PlantingRunStatus.COMPLETED, PlantingRunStatus.CANCELLED):
            if not self.completed_at:
                raise ValueError(f"Status '{self.status}' erfordert completed_at")
        return self


class PlantingRunEntryDocument(BaseModel):
    """ArangoDB-Dokument-Schema fuer PlantingRunEntry"""

    key: Optional[str] = Field(None, alias='_key')
    species_key: str
    cultivar_key: Optional[str] = None
    quantity: int = Field(ge=1, le=1000)
    id_prefix: Optional[str] = Field(None, max_length=5, pattern=r'^[A-Z]{2,5}$')
    spacing_cm: Optional[int] = Field(None, ge=5, le=1500)  # Obergrenze 1500 (REQ-053 GP-FR-060)
    # Layout-Felder (REQ-053 §20.6) — identisch zu PlantingRunEntryCreate
    row_spacing_cm: Optional[int] = Field(None, ge=5, le=1500)
    row_direction: Optional[Literal['along_length', 'along_width']] = None
    edge_margin_along_cm: Optional[int] = Field(None, ge=0, le=200)
    edge_margin_across_cm: Optional[int] = Field(None, ge=0, le=200)
    depth_cm: Optional[int] = Field(None, ge=0, le=100)
    depth_kind: Optional[Literal['sowing', 'planting']] = None
    sowing_spacing_cm: Optional[int] = Field(None, ge=1, le=1000)
    thinning_to_cm: Optional[int] = Field(None, ge=1, le=1000)
    layout_strategy: Optional[Literal['grid', 'rows', 'triangular', 'zone', 'free']] = None
    placement_hint: Optional[Literal['interior', 'edge', 'corner']] = None
    row_assignment: Optional[list[int]] = None
    notes: Optional[str] = Field(None, max_length=500)


# REQ-053 §16.3 GP-FR-138 — gemeinsames Enum mit CropRotationPlan.plan_role (REQ-002); Quelle REQ-001
PlanRole = Literal['main_crop', 'green_manure', 'fallow']


class RunPlannedAtEdge(BaseModel):
    """ArangoDB-Edge-Schema fuer run_planned_at (REQ-053 GP-FR-065)"""

    from_id: str = Field(alias='_from')  # planting_runs/{key}
    to_id: str = Field(alias='_to')      # slots/{key}
    entry_key: str
    planned_species_key: str
    sequence: int = Field(ge=0)
    planned_from: date
    planned_until: Optional[date] = None
    planned_at: datetime = Field(default_factory=datetime.utcnow)

    @model_validator(mode='after')
    def validate_window(self):
        if self.planned_until is not None and self.planned_until < self.planned_from:
            raise ValueError("planned_until muss >= planned_from sein")
        return self


DetachCategory = Literal[
    'disease', 'pest', 'stunted', 'male_plant',
    'selection', 'transplant', 'death', 'other'
]

class RunContainsEdge(BaseModel):
    """ArangoDB-Edge-Schema fuer run_contains"""

    from_id: str = Field(alias='_from')
    to_id: str = Field(alias='_to')
    added_at: datetime = Field(default_factory=datetime.utcnow)
    detached_at: Optional[datetime] = None
    detach_category: Optional[DetachCategory] = None
    detach_reason: Optional[str] = Field(None, max_length=200)

    @model_validator(mode='after')
    def validate_detach(self):
        if self.detached_at and not self.detach_category:
            raise ValueError("detach_category erforderlich wenn detached_at gesetzt")
        if self.detached_at and not self.detach_reason:
            raise ValueError("detach_reason erforderlich wenn detached_at gesetzt")
        return self


class PlantDiaryEntryDocument(BaseModel):
    """ArangoDB-Dokument-Schema fuer PlantDiaryEntry"""

    key: Optional[str] = Field(None, alias='_key')
    entry_type: DiaryEntryType
    title: Optional[str] = Field(None, max_length=200)
    text: str = Field(min_length=1, max_length=5000)
    photo_refs: list[str] = Field(default_factory=list, max_length=5)
    tags: list[str] = Field(default_factory=list, max_length=20)
    measurements: Optional[dict] = None
    created_by: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
```

## 4. API-Endpunkte

### 4.1 CRUD — Pflanzdurchlaeufe (5 Endpunkte)

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/planting-runs` | Alle Durchlaeufe auflisten (Filter: status, run_type, location_key) | Alle Rollen |
| `POST` | `/api/v1/planting-runs` | Neuen Durchlauf anlegen (inkl. Entry). **REQ-053 GP-API-020:** Entries mit Layout-Feldern; liegt `location_key` auf einem Beet mit Geometrie (`LocationType.supports_layout`) und ist `layout_strategy != free`, erzeugt der Service Slots via `compute_layout` **und** `run_planned_at`-Kanten in einer Transaktion | Ab Gärtner |
| `GET` | `/api/v1/planting-runs/{key}` | Einzelnen Durchlauf mit Entry, Pflanzen, Phase, Standort laden | Alle Rollen |
| `PUT` | `/api/v1/planting-runs/{key}` | Durchlauf-Metadaten aktualisieren (Name, Notizen, Startdatum) | Ab Gärtner |
| `DELETE` | `/api/v1/planting-runs/{key}` | Durchlauf loeschen (nur Status `planned`, sonst 409 Conflict) | Nur Leitung |

**Phase eines Runs (#3507).** Liste und Einzelabruf nennen in `phase_summary.dominant_phase` die Phase, fuer die auch
`/current-dosages` und `/active-channels` den Planeintrag waehlen (REQ-004 §1): die Phase, in der die meisten Pflanzen
stehen, bei Gleichstand die Phase des Runs, sonst die alphabetisch erste. Die Reihenfolge, in der die Datenbank
antwortet, spielt keine Rolle. Gezaehlt werden angehaengte, nicht entfernte Pflanzen des eigenen Mandanten, die in
einer Phase stehen. Die Regel steht an einer Stelle (`leading_phase`); die Liste liest dafuer nicht je Run nach.

### 4.2 Entries — Artenzusammensetzung (4 Endpunkte)

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/planting-runs/{key}/entries` | Alle Entries eines Durchlaufs | Alle Rollen |
| `POST` | `/api/v1/planting-runs/{key}/entries` | Entry hinzufuegen (nur Status `planned`) | Ab Gärtner |
| `PUT` | `/api/v1/planting-runs/{key}/entries/{entry_key}` | Entry aktualisieren (nur Status `planned`) | Ab Gärtner |
| `DELETE` | `/api/v1/planting-runs/{key}/entries/{entry_key}` | Entry entfernen (nur Status `planned`, Constraint-Pruefung) | Nur Leitung |

### 4.3 Run-Operationen (6 Endpunkte)

| Methode | Pfad | Beschreibung | Request-Body | Auth |
|---------|------|-------------|-------------|------|
| `POST` | `/api/v1/planting-runs/{key}/create-plants` | N Pflanzen aus Entry erzeugen, Run → active. **REQ-053 GP-API-023/GP-FR-066:** `assign_to_slots = true` nutzt die `run_planned_at`-Slots in `sequence`-Reihenfolge; ueberzaehlige Reservierungen bleiben bis `completed`/`cancelled` | `BatchCreatePlantsRequest` | Ab Gärtner |
| `POST` | `/api/v1/planting-runs/{key}/adopt-plants` | Bestehende standalone PlantInstances dem Run zuordnen | `AdoptPlantsRequest` | Ab Gärtner |
| `POST` | `/api/v1/planting-runs/{key}/transition` | **Run-Level Phasenwechsel** (Run und seine Pflanzen; geschossene Pflanzen bleiben stehen) | `RunTransitionRequest` | Ab Gärtner |
| `POST` | `/api/v1/planting-runs/{key}/phase-transitions/undo` | Letzten Phasenwechsel des Runs rueckgaengig machen, 24 Stunden lang (§4.3b) | — | Nur Leitung |
| `POST` | `/api/v1/planting-runs/{key}/batch-harvest` | HarvestBatch erstellen | `BatchHarvestRequest` | Ab Gärtner |
| `POST` | `/api/v1/planting-runs/{key}/batch-remove` | Alle Pflanzen entfernen, Run abschliessen | `BatchRemoveRequest` | Ab Gärtner |

### 4.3a Geplante Belegung (REQ-053 §11, 2 Endpunkte — Umsetzung Welle 3, Issue 27)

| Methode | Pfad | Beschreibung | Request-Body | Auth |
|---------|------|-------------|-------------|------|
| `POST` | `/api/v1/planting-runs/{key}/plan-slots` | Geplante Belegung setzen/ersetzen (`run_planned_at`), fuer `free`-Layouts und Korrekturen; `slot_keys` ⊆ Slots von `run.location_key` (GP-NFR-058); Zeitfenster aus `planned_from`/`planned_until` des Runs; Konflikt 409 `slot.already_planned` (REQ-053 GP-API-021, GP-FR-065) | `{entry_key, slot_keys[]}` | Ab Gärtner |
| `DELETE` | `/api/v1/planting-runs/{key}/plan-slots/{slot_key}` | Reservierung freigeben (REQ-053 GP-API-022) | — | Ab Gärtner, solange der Run `planned` ist; sonst Nur Leitung (REQ-053 SR-010) |

Die Vorschau der Layout-Berechnung ohne Persistenz (`POST …/locations/{key}/planting-layout/preview`, GP-FR-063) und die Beet-Validierung (`POST …/locations/{key}/validate-planting`, GP-API-025 — Fruchtfolge + Nachbarn, nur Hinweise) liegen am **Standort** und sind in REQ-053 §21 spezifiziert.

### 4.3b Letzten Phasenwechsel rueckgaengig machen (v2.15, #3420)

**Entscheidung (Betreiber, 2026-12-29):** Der letzte Phasenwechsel eines Runs laesst sich innerhalb von **24 Stunden** rueckgaengig machen, nur durch die Rolle `lead`, mit Eintrag im Verlauf. Die Frist ist fest und keine Einstellung.

Das ist eine eigene Operation und **kein Rueckwaertswechsel**: Sie nimmt genau einen festgehaltenen Wechsel als Ganzes zurueck oder gar nichts davon. `/transition` und der Einzelwechsel bewegen Pflanzen weiterhin nur vorwaerts (REQ-003 §3 1a).

**Was der Phasenwechsel festhaelt:** Der neue Verlaufseintrag des Runs traegt `run_transition`: Zeitpunkt, bisherige Phase und deren Beginn, die geschlossenen Verlaufseintraege mit ihrem urspruenglichen `transition_reason` und je bewegter Pflanze dasselbe sowie die dadurch gestarteten Aufgaben mit altem und neuem Faelligkeitsdatum. Aus dem Verlauf allein liesse sich das nicht vollstaendig ableiten.

**Was das Rueckgaengigmachen tut**, in einer Transaktion:

| Folge des Phasenwechsels | Behandlung |
|--------------------------|------------|
| Phase und Phasenbeginn von Run und bewegten Pflanzen | Zurueckgesetzt. Die Phase laeuft mit ihrem **urspruenglichen** Beginn weiter; ein seither korrigiertes Startdatum der Pflanze bleibt korrigiert |
| Geschlossene Verlaufseintraege | Wieder offen, mit urspruenglichem `transition_reason` |
| Neue Verlaufseintraege | Bleiben erhalten, beendet und mit `undone_at` und `undone_by_user_key` gekennzeichnet. Sie zaehlen nicht mehr als durchlaufene Phase (Verlauf, Zeitleiste, Kalender) |
| Gestartete Aufgaben (REQ-006) | Warten wieder (`dormant`) mit altem Faelligkeitsdatum. Eine seither geloeschte Aufgabe bleibt geloescht |
| Pflanzen, die der Wechsel nicht bewegt hat | Bleiben unveraendert |
| Verschickte Benachrichtigungen, bereits erzeugte Pflegeerinnerungen | Bleiben bestehen; der Dialog weist darauf hin |
| Reine Giess- und Duengevorgaenge, Tagebuch, Inspektionen, Sensorwerte | Bleiben bestehen und verhindern nichts |

**Wann es abgelehnt wird:** 422 `run.undo_<Grund>`, ohne etwas zu aendern. Geprueft wird in dieser Reihenfolge:

| Grund | Bedeutung |
|-------|-----------|
| `run_ended` | Der Run ist nicht `active` oder `harvesting` |
| `already_undone` | Der letzte Wechsel wurde schon rueckgaengig gemacht. Weder das Rueckgaengigmachen selbst noch ein aelterer Wechsel laesst sich zuruecknehmen |
| `nothing_to_undo` | Der Run hat seine Phase noch nicht gewechselt |
| `not_recorded` | Der Wechsel stammt aus der Zeit vor v2.15, oder er hat eine abgebrochene Anfrage nachgeholt (§4.3, Abbruch und Wiederholung), oder der gespeicherte Verlauf ist nicht lesbar |
| `expired` | 24 Stunden sind vorbei |
| `plant_left` | Eine bewegte Pflanze wurde abgetrennt, entfernt oder geloescht |
| `phase_changed` | Der Run oder eine seiner Pflanzen hat die Phase seither gewechselt, auch durch die Saison-Kopplung mehrjaehriger Pflanzen (REQ-047), oder der Verlauf passt nicht mehr zu dem, was der Wechsel festgehalten hat |
| `data_recorded` | Fuer eine bewegte Pflanze wurde seit dem Wechsel etwas erfasst, das zur neuen Phase gehoert. `details[0].records` nennt die Arten: `harvest_batch`, `harvest_observation`, `treatment`, `measurement` |
| `task_changed` | Eine gestartete Aufgabe wurde bearbeitet oder verschoben |

Erfasste Daten werden **nie** geloescht; deshalb lehnt das System ab, statt sie einer Phase zuzuordnen, die es nicht mehr gibt. Als Messung zaehlen eine EC-Kontrolle, Messwerte eines Pflegeereignisses und Werte nach der Gabe oder im Drain, nicht die Werte der angesetzten Loesung. Auch Pflegeereignisse zaehlen nach ihrer Kategorie: `harvest` als Ernte, `ipm` und `pest_control` als Behandlung. Ein Pflegeereignis ohne genannte Pflanzen gilt fuer alle Pflanzen des Beets und seiner Unterbereiche. Stornierte und ersetzte Eintraege zaehlen nicht; aus aelteren Aufzeichnungen uebernommene (`backfill`) zaehlen nach dem Tag der Ausfuehrung.

Der festgehaltene Wechsel wird vor dem Schreiben gegen den gespeicherten Stand geprueft. Nennt er einen Verlaufseintrag oder eine Aufgabe, die fehlt, nicht zum Run bzw. zur Pflanze gehoert oder anders steht als erwartet, wird abgelehnt und nichts geschrieben. Ausnahme ist die geloeschte Aufgabe (siehe oben).

Andere Rollen erhalten 403, ein Run eines anderen Mandanten 404. Von zwei gleichzeitigen Anfragen gelingt eine; die andere erhaelt 409 oder 422 `run.undo_already_undone`.

**Anzeige:** `GET /planting-runs/{key}` liefert `phase_undo` mit `available`, `available_until`, `unavailable_reason`, den beiden Phasennamen, `moved_plant_count` und `last_undo` (wann, durch wen als Anzeigename, welche Phase). Die Oberflaeche bietet die Aktion nur an, solange sie moeglich ist, und nur der Leitung. Sie nennt der Leitung den Grund, wenn ein vorhandener Wechsel nicht rueckgaengig zu machen ist. `GET /plant-instances/{plant_key}/phases/history?include_undone=true` zeigt auch die gekennzeichneten Eintraege.

**Wiederholter und gleichzeitiger Wechsel:** Ein `/transition` auf die Phase, auf der der Run schon steht, aendert nichts, wenn keine Pflanze zu bewegen ist; `transitioned_at` nennt dann den Beginn der laufenden Phase. Der letzte Wechsel bleibt so rueckgaengig zu machen. Phase und Verlaufseintrag des Runs werden in einer Transaktion geschrieben, damit auch zwei gleichzeitige Anfragen nur einen Eintrag erzeugen. Wird der Run waehrend eines `/transition` von anderer Stelle geschrieben, endet dieses mit 409. Schon bewegte Pflanzen behalten ihre neue Phase; dieselbe Anfrage noch einmal holt den Run nach (§4.3).

**Grenze:** Zeitbasierte Phasenwechsel laufen im Betrieb nicht automatisch. Automatisch wechselt nur die Saison-Kopplung (REQ-047) mehrjaehrige Pflanzen in die Winterruhe und in die naechste Saison; sie kann eine Pflanze nach dem Rueckgaengigmachen erneut bewegen.

### 4.3c Gleichzeitige Schreibzugriffe (v2.16, #3440; v2.17, #3444)

- **Felder:** Umbenennen, Notizen, Standort, Startdatum und die Zahl geplanter Pflanzen speichern nur diese Felder. Sie brauchen keine Pruefung und nehmen nichts zurueck, was eine andere Anfrage inzwischen geschrieben hat.
- **Status und Phase:** Beide werden nur gespeichert, wenn der Run seit dem Lesen nicht geschrieben wurde. `adopt-plants` und `batch-remove` haben dann schon Pflanzen geschrieben; sie wenden ihre Aenderung deshalb erneut auf den aktuellen Stand an. Laesst dessen Status sie nicht mehr zu, endet die Anfrage mit 409 `INVALID_RUN_STATE`. Ein beendeter Run wird so weder erneut beendet noch wieder geoeffnet.
- **Start des Runs:** `create-plants` schreibt Status, Phase und Verlauf des Runs zusammen mit allen Pflanzen, ihren Verlaufseintraegen und der Belegung ihrer Slots in einer Transaktion. Schlaegt etwas fehl, ist nichts gespeichert, der Run bleibt `planned`, und die Anfrage kann wiederholt werden. Von zwei gleichzeitigen Anfragen legt nur eine Pflanzen an; die andere endet mit 409 `INVALID_RUN_STATE`. Pflegeprofile entstehen danach je Pflanze; ein Fehler dabei haelt den Start nicht auf.
- **Pflanzen:** Bearbeiten, Umsetzen, Entfernen und die Fotogalerie speichern nur ihre eigenen Felder. Phase, Phasenstart und Zahl der Rueckschritte schreiben nur ein Phasenwechsel (auch der beim Detach), das Rueckgaengigmachen und Aenderungen am Verlauf. Beim Aendern oder Loeschen des laufenden Verlaufseintrags werden Eintrag und Pflanze in einer Transaktion geschrieben.
- **Verlaufseintraege:** Schliessen, Wiederoeffnen und Datumskorrektur schreiben nur die geaenderten Felder, und nur wenn der Eintrag noch so offen oder geschlossen ist wie beim Lesen. Sonst endet die Anfrage mit 409. So bleibt die Kennzeichnung `undone_at` erhalten, und es entstehen keine zwei offenen Eintraege. Wird der laufende Eintrag geloescht, geschieht das zusammen mit dem Wiederoeffnen des vorherigen in einer Transaktion.
- **Geloescht:** Wurde der Run zwischen Lesen und Schreiben geloescht, antwortet das System mit 404.

### 4.4 Pflanzen im Run (2 Endpunkte)

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/planting-runs/{key}/plants` | Alle Pflanzen im Run (Filter: detached=true/false) | Alle Rollen |
| `POST` | `/api/v1/planting-runs/{key}/plants/{plant_key}/detach` | Pflanze abtrennen → wird standalone mit Phase-Kopie (nicht, wenn sie geschossen oder schon weiter ist) | Ab Gärtner |

### 4.5 Naehrstoffplan-Zuweisung (3 Endpunkte)

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `POST` | `/api/v1/planting-runs/{key}/nutrient-plan` | NutrientPlan dem Run zuweisen (erzeugt `RUN_FOLLOWS_PLAN`-Edge) | Ab Gärtner |
| `GET` | `/api/v1/planting-runs/{key}/nutrient-plan` | Zugewiesenen NutrientPlan abrufen (inkl. WateringSchedule) | Alle Rollen |
| `DELETE` | `/api/v1/planting-runs/{key}/nutrient-plan` | NutrientPlan-Zuweisung entfernen | Nur Leitung |

### 4.6 Giesskalender (1 Endpunkt)

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/planting-runs/{key}/watering-schedule` | Aufgeloester Giesskalender: naechste 14 Tage mit Dosierungen | Alle Rollen |

### 4.7 Pflanzen-Tagebuch (17 Endpunkte)

> **Umsetzungsstand (Stand 2026-08-04):** Implementiert sind ausschliesslich die **sechs
> Endpunkte im Run-Kontext**. Die fuenf **Standalone**-Endpunkte
> (`/api/v1/plant-instances/{key}/diary...`) stehen seit v2.0 in dieser Tabelle, existieren im
> Backend aber nicht — ein Tagebuch ist heute nur ueber einen Pflanzdurchlauf erreichbar.
> Das ist eine offene Luecke, keine Design-Entscheidung: REQ-050 braucht einen
> pflanzen-zentrierten Zugang, und eine standalone gefuehrte Pflanze hat laut §1 sehr wohl ein
> Tagebuch. Wer REQ-050 umsetzt, muss diese Endpunkte mitliefern oder die Luecke bewusst und
> begruendet stehen lassen.

**Im Run-Kontext:**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/planting-runs/{key}/plants/{plant_key}/diary` | Tagebuch einer Pflanze im Run | Alle Rollen |
| `POST` | `/api/v1/planting-runs/{key}/plants/{plant_key}/diary` | Tagebuch-Eintrag erstellen | Ab Gärtner |
| `GET` | `/api/v1/planting-runs/{key}/plants/{plant_key}/diary/{entry_key}` | Einzelner Eintrag | Alle Rollen |
| `PUT` | `/api/v1/planting-runs/{key}/plants/{plant_key}/diary/{entry_key}` | Eintrag aktualisieren | Ab Gärtner |
| `DELETE` | `/api/v1/planting-runs/{key}/plants/{plant_key}/diary/{entry_key}` | Eintrag loeschen | Nur Leitung |
| `GET` | `/api/v1/planting-runs/{key}/diary` | Aggregiertes Tagebuch aller Pflanzen im Run | Alle Rollen |

**Im Standalone-Kontext:**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/plant-instances/{key}/diary` | Tagebuch einer standalone Pflanze | Alle Rollen |
| `POST` | `/api/v1/plant-instances/{key}/diary` | Eintrag erstellen | Ab Gärtner |
| `GET` | `/api/v1/plant-instances/{key}/diary/{entry_key}` | Einzelner Eintrag | Alle Rollen |
| `PUT` | `/api/v1/plant-instances/{key}/diary/{entry_key}` | Eintrag aktualisieren | Ab Gärtner |
| `DELETE` | `/api/v1/plant-instances/{key}/diary/{entry_key}` | Eintrag loeschen | Nur Leitung |

**Umgebungs-Vorschau (§2.3a):**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/t/{tenant_slug}/plant-instances/{key}/environment` | Was eine Erfassung **jetzt** liefern wuerde — Vorschau fuer den Anlege-Dialog | Alle Rollen |

Nur lesend, und ausdruecklich **keine** Eingabe: der Dialog stellt die Werte unveraenderbar
dar und schickt nichts zurueck ausser `capture_environment`. Die Anlage loest alles erneut
serverseitig auf, die beiden duerfen also abweichen — der Eintrag haelt fest, was beim
Schreiben galt, nicht was der Dialog eine Minute vorher gemalt hatte. Eine fremde
Pflanze antwortet 404, nie mit einem leeren Schnappschuss (ein leerer Schnappschuss
bestaetigte immer noch, dass der Schluessel irgendwo existiert).

**Mandantenweite Uebersicht (REQ-051 §6.2):**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `GET` | `/api/v1/t/{tenant_slug}/diary` | Einträge **aller** Pflanzen des Mandanten, gefiltert und seitenweise | Alle Rollen |

Die bisherige Aggregation `GET /planting-runs/{key}/diary` bleibt bestehen, deckt aber nur **einen
Durchlauf** ab. Eine Pflanze ohne Durchlauf taucht dort nicht auf. Filterparameter und
Antwortschema (`DiaryOverviewItem` / `DiaryOverviewResponse`) stehen in REQ-051 §9.1.

**Nachtraegliche Bearbeitung (REQ-051 §3) — neu:**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `POST` | `.../diary/{entry_key}/capture-environment` | Umgebungs-Schnappschuss neu aufloesen; ohne Rumpf, Antwort ist der aktualisierte Eintrag | Ab Gaertner |
| `GET` | `.../diary/{entry_key}/analyses` | Archivierte Analyselaeufe, absteigend nach `recorded_at`, seitenweise | Alle Rollen |

Beide existieren im Run- **und** im Standalone-Praefix. `PUT .../diary/{entry_key}` nimmt
zusaetzlich optional `expected_content_version` entgegen und antwortet bei Abweichung
`409 conflict.stale_write`, ohne zu schreiben (REQ-051 §3.7). Die Fachlogik — was aenderbar ist,
was mit einer vorhandenen Analyse geschieht, wie das Archiv gefuellt wird — steht in REQ-051,
nicht hier.

**Der Endpunkt liefert bewusst NICHT `PlantDiaryEntryResponse`.** Die Uebersichtszeile traegt vom
Analyse-Ergebnis nur die Zusammenfassung; das vollstaendige Ergebnis liefert der Einzelabruf.
Sonst transportierte eine Seite mit 50 Zeilen 50 komplette Befundlisten fuer eine Ansicht, die
davon eine Zeile anzeigt.

**KI-Analyse markieren (REQ-050):**

| Methode | Pfad | Beschreibung | Auth |
|---------|------|-------------|------|
| `POST` | `.../diary/{entry_key}/request-analysis` | Eintrag zur KI-Analyse markieren (`analysis_state` → `requested`) | Ab Gaertner |
| `DELETE` | `.../diary/{entry_key}/request-analysis` | Markierung zuruecknehmen (nur solange `requested`) | Ab Gaertner |

Beide Endpunkte existieren im Run- **und** im Standalone-Praefix. Sie setzen ausschliesslich den
Zustand; das Ergebnis schreibt der ausfuehrende Agent ueber MCP zurueck (REQ-050 §4.5). Ein
Beobachter darf lesen, aber nicht markieren (REQ-050 §6). `PUT .../diary/{entry_key}` aendert den
Analyse-Zustand **nicht** — Zustandswechsel laufen nie ueber das generische Update.

### Request/Response-Beispiele:

**POST `/api/v1/planting-runs` — Monokultur anlegen:**
```json
// Request
{
    "name": "Tomaten Hochbeet A 2025",
    "run_type": "monoculture",
    "planned_quantity": 20,
    "planned_start_date": "2025-05-01",
    "location_key": "hochbeet_a",
    "substrate_batch_key": "bio_erde_2025_03",
    "substrate_volume_liters": 200,
    "entries": [
        {
            "species_key": "solanum_lycopersicum",
            "cultivar_key": "san_marzano",
            "quantity": 20,
            "id_prefix": "TOM",
            "spacing_cm": 50
        }
    ],
    "notes": "Erste Runde San Marzano fuer Passata-Produktion"
}

// Response (201 Created)
{
    "key": "tomaten_hochbeet_a_2025",
    "name": "Tomaten Hochbeet A 2025",
    "run_type": "monoculture",
    "status": "planned",
    "planned_quantity": 20,
    "actual_quantity": 0,
    "current_phase_key": null,
    "current_phase_started_at": null,
    "planned_start_date": "2025-05-01",
    "started_at": null,
    "completed_at": null,
    "source_plant_key": null,
    "notes": "Erste Runde San Marzano fuer Passata-Produktion",
    "created_at": "2025-04-15T10:00:00Z",
    "updated_at": "2025-04-15T10:00:00Z"
}
```

**POST `/api/v1/planting-runs/{key}/create-plants` — Batch-Erstellung:**
```json
// Request
{
    "assign_to_slots": true,
    "planted_on": "2025-05-03"
}

// Response (201 Created)
{
    "run_key": "tomaten_hochbeet_a_2025",
    "created_count": 20,
    "plant_keys": [
        "HOCHBEETA_TOM_01", "HOCHBEETA_TOM_02", "...",
        "HOCHBEETA_TOM_20"
    ],
    "assigned_slots": [
        "HOCHBEETA_1", "HOCHBEETA_2", "...",
        "HOCHBEETA_20"
    ],
    "warnings": []
}
```
**Hinweis:** `create-plants` setzt den Run-Status auf `active` und die initiale Phase auf dem Run (aus Lifecycle-Config der Species). Es werden KEINE per-Plant Phase-Edges erzeugt — die Phase lebt auf dem Run.

**Slot-Zuweisung mit geplanter Belegung (REQ-053 GP-FR-066, v2.8):** Bei `assign_to_slots = true` werden die Slots in dieser Reihenfolge vergeben: (1) alle `run_planned_at`-Slots des Runs aufsteigend nach `sequence`, je Entry; (2) erst wenn diese erschoepft sind, freie Slots am Standort wie bisher. `assigned_slots` in der Antwort folgt derselben Reihenfolge. Sind mehr Slots reserviert als Pflanzen erzeugt werden, bleiben die ueberzaehligen Kanten bestehen (Nachpflanzen), bis der Run `completed`/`cancelled` wird oder sie ueber `DELETE …/plan-slots/{slot_key}` freigegeben werden. Jede erzeugte Pflanze erhaelt `placed_in` auf ihren Slot; der Slot setzt `currently_occupied = true`.

**POST `/api/v1/planting-runs/{key}/transition` — Run-Level Phasenwechsel:**
```json
// Request
{
    "target_phase_key": "flowering",
    "target_phase_name": "Bluete"
}

// Response (200 OK)
{
    "run_key": "tomaten_hochbeet_a_2025",
    "previous_phase": "vegetative",
    "new_phase": "flowering",
    "transitioned_at": "2025-07-15T09:00:00Z",
    "moved_plant_keys": ["HOCHBEETA_TOM_01", "HOCHBEETA_TOM_02"],
    "skipped": [{"plant_key": "HOCHBEETA_TOM_05", "reason": "bolted"}]
}
```
**Hinweis:** Alle Pflanzen im Run teilen diese Phase. Kein exclude, kein per-Plant-Filter.

**Welche Pflanzen mitgehen (v2.11, #3404):**

- Der Run bewegt jede zugehoerige, nicht entfernte Pflanze auf seine neue Phase, aber **nur vorwaerts** (v2.12).
- Eine Pflanze, die schon weiter ist als die neue Run-Phase, bleibt stehen, und ihr Verlauf aendert sich nicht (`skipped`, `reason: "ahead_of_run"`). „Weiter“ meint die Position im linearen Pfad der Sequenz **ihrer eigenen Art**, nicht die der Run-Art. Gruende:
  - Phasen laufen nicht rueckwaerts (REQ-003). Das gilt auch fuer einen Run, der selbst zurueckgesetzt wird: Er nimmt keine Pflanze mit zurueck.
  - Ein automatischer Wechsel (REQ-003 §3 1a) darf eine Pflanze vor ihren Run bringen. Der Run macht diese Entwicklung nicht rueckgaengig, er holt sie ein.
  - In bestehenden Installationen sind Run und Pflanzen auseinandergelaufen, weil der Run seine Pflanzen bis v2.10 nicht bewegte. Der erste Wechsel holt zurueckliegende Pflanzen nach und setzt keine zurueck.
- **Ausnahme Saison-Neustart:** Beginnt der Run selbst die naechste Saison (er geht auf eine fruehere Phase zurueck), folgt ihm eine mehrjaehrige Pflanze, fuer die dieser Wechsel ein Saison-Neustart ist: letzte Phase der Sequenz auf deren Neustart-Phase. Das ist der einzige Rueckschritt, den REQ-003 erlaubt. Liegt der Run nur hinter der Pflanze zurueck, gilt die Ausnahme nicht.
- **Grenze:** Verglichen wird nur die Position, nicht die Saison. Hat eine mehrjaehrige Pflanze ihre naechste Saison automatisch begonnen, waehrend der Run noch in der alten steht, gilt sie als zurueckliegend und geht mit.
- Bei jeder bewegten Pflanze endet der offene Verlaufseintrag, und ein neuer beginnt zum Zeitpunkt des Run-Wechsels, beide mit `transition_reason = "run_transition"`. Eine Pflanze, die schon auf der Phase steht, bleibt unveraendert, bekommt keinen neuen Eintrag und steht nicht in `skipped`.
- Eine Pflanze auf „Schossen“ ausserhalb des linearen Pfads (REQ-003 E6) bleibt stehen (`skipped`, `reason: "bolted"`).
- Jeder Run hat genau eine Art (§2). Enthaelt ein Altbestand trotzdem Pflanzen mehrerer Arten, geht jede Pflanze auf die Phase **gleichen Namens** in der Sequenz ihrer eigenen Art. Hat ihre Art keine solche Phase, bleibt sie stehen (`skipped`, `reason: "phase_not_in_sequence"`).
- Folgen eines Phasenwechsels an der Pflanze, etwa wartende Aufgaben mit dieser Phase als Ausloeser (REQ-006), treten wie beim Einzelwechsel ein, je Pflanze direkt nach deren Wechsel (v2.14). Scheitert eine Folge, bricht das den Phasenwechsel nicht ab.
- **Abbruch und Wiederholung (v2.14):** Pflanzen und Run werden nicht in einer Transaktion geschrieben, die Pflanzen zuerst. Bricht die Anfrage dazwischen ab, steht der Run noch auf der alten Phase; dieselbe Anfrage noch einmal holt die uebrigen Pflanzen und den Run nach. Diese beginnen die Phase zum Zeitpunkt der **Wiederholung**, die schon bewegten Pflanzen behalten den Zeitpunkt der abgebrochenen Anfrage. Der Zeitpunkt ist dann also nicht mehr fuer alle gleich. `moved_plant_keys` nennt nur die Pflanzen, die diese Anfrage bewegt hat.
- **Saison-Neustart im Dialog (v2.14):** Steht der Run auf der letzten Phase einer mehrjaehrig gefuehrten Art, bietet der Dialog die Neustart-Phase der Sequenz (`cycle_restart_entry_order`) als Beginn der naechsten Saison an.

**POST `/api/v1/planting-runs/{key}/plants/{plant_key}/detach` — Pflanze abtrennen:**
```json
// Request
{
    "category": "disease",
    "reason": "Braunfaeule-Verdacht, zur separaten Behandlung"
}

// Response (200 OK)
{
    "plant_key": "HOCHBEETA_TOM_05",
    "detached_from_run": "tomaten_hochbeet_a_2025",
    "copied_phase": "vegetative",
    "standalone": true,
    "message": "Pflanze ist jetzt eigenstaendig verwaltbar"
}
```
**Hinweis (v2.13):** `copied_phase` ist `null`, wenn die Pflanze ihre eigene Phase behaelt, weil sie vorzeitig geschossen oder schon weiter als der Run ist (Regel siehe „Welche Pflanzen mitgehen“).

**POST `/api/v1/planting-runs/{key}/plants/{plant_key}/diary` — Tagebuch-Eintrag:**
```json
// Request
{
    "entry_type": "problem",
    "title": "Braune Flecken an unteren Blaettern",
    "text": "Die unteren 3 Blaetter zeigen braune Flecken, moeglicherweise Septoria. Betroffene Blaetter entfernt.",
    "photo_refs": ["01HQ8X9V3J7P5K2N4M6T8R0S2W"],
    "tags": ["septoria", "blaetter", "krankheit"]
}

// Response (201 Created)
{
    "key": "diary_tom05_01",
    "entry_type": "problem",
    "title": "Braune Flecken an unteren Blaettern",
    "text": "Die unteren 3 Blaetter zeigen braune Flecken...",
    "photo_refs": ["01HQ8X9V3J7P5K2N4M6T8R0S2W"],
    "tags": ["septoria", "blaetter", "krankheit"],
    "measurements": null,
    "created_by": "user_max",
    "created_at": "2025-07-15T14:30:00Z",
    "updated_at": "2025-07-15T14:30:00Z"
}
```

### Fehlerbehandlung (NFR-006):

| HTTP-Status | Fehlerfall | Beispiel |
|-------------|-----------|---------|
| `400` | Validierungsfehler | Entry-Quantity stimmt nicht mit planned_quantity ueberein |
| `404` | Run/Entry/Plant nicht gefunden | Unbekannter run_key |
| `409` | Konfliktzustand | DELETE auf aktiven Run; Pflanze gehoert bereits zu anderem Run |
| `422` | Geschaeftslogik-Fehler | Clone-Run ohne source_plant_key; Transition auf Terminal-Status |

## 5. Authentifizierung & Autorisierung

> **Hinweis (SEC-H-001):** Dieser Abschnitt dokumentiert die Auth-Anforderungen
> gemaess REQ-023 (Authentifizierung) und REQ-024 (Mandantenverwaltung).

**Standardregel:** Alle Endpunkte dieses Dokuments erfordern Anmeldung und Mitgliedschaft im
adressierten Mandanten, sofern nicht anders angegeben.

> **Vokabular:** Diese Tabelle folgt dem verbindlichen Schema aus **REQ-049 §3.3** und wurde nach
> den Migrationsregeln aus **REQ-049 §3.4** umgeschrieben. Die früheren Werte `Mitglied` und
> `Admin` sind dort ausdrücklich **verboten**: `Mitglied` umfasst den Beobachter und erlaubte in
> der Spalte „Schreiben" jeder Zeile dem Beobachter das Schreiben — im Widerspruch zu REQ-024.
> `Admin` stand überwiegend für „darf löschen" (jetzt **Nur Leitung**) und an den übrigen Stellen
> für Mandantenverwaltung (**Verwaltung**), technische Konfiguration (**Technik**) oder globale
> Stammdaten (**Plattform-Admin**). Die Spalte „Schreiben" ist nach §3.3 in **Anlegen** und
> **Ändern** aufgeteilt. Bei Widerspruch gilt REQ-049.

| Ressource | Lesen | Anlegen | Ändern | Löschen | Sonderaktionen |
|-----------|-------|---------|--------|---------|----------------|
| PlantingRuns | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| PlantingRun-Eintraege | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Run-Operationen | — | Ab Gärtner | Ab Gärtner | — | — |
| Pflanzen-Tagebuch | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | Bearbeiten nur an eigenen Eintraegen; Loeschen ist Leitung, auch beim Verfasser (REQ-051 §3.2) |
| Tagebuch KI-Analyse markieren (REQ-050) | Alle Rollen | Ab Gärtner | Ab Gärtner | — | Markieren nur an eigenen Einträgen (REQ-050 §7.2) |
## 6. Abhaengigkeiten

### Erforderliche Module:

| Modul | Abhaengigkeit | Prioritaet |
|-------|-------------|-----------|
| **REQ-001** (Stammdaten) | Species, Cultivar fuer Entry-Zuordnung | **HOCH** |
| **REQ-002** (Standort/Substrat) | Location fuer `run_at_location`; SubstrateBatch fuer `run_uses_substrate`; Slot fuer Pflanzen-Platzierung und `run_planned_at`; `Slot.geometry`/`slot_role` (REQ-053) als Ergebnis der Layout-Berechnung | **HOCH** |
| **REQ-053** (Garten-/Beetplanung) | `compute_layout` (GP-FR-062) erzeugt Slots aus den Entry-Layout-Feldern; `run_planned_at`-Reservierung mit Zeitfenster (GP-FR-065); Beet-Validator fuer Fruchtfolge-/Mischkultur-Hinweis (GP-FR-131/132, `rotation_override_reason`); `PlanRole` (§16.3) | **HOCH** |
| **REQ-003** (Phasensteuerung) | GrowthPhase, PhaseTransitionRule fuer Run-Level Phasenwechsel; `current_phase`-Edge (Dual-Support) | **HOCH** |
| **REQ-004** (Duenge-Logik) | NutrientPlan fuer `run_follows_plan`; WateringSchedule fuer Giesskalender | **HOCH** |

### Wird benoetigt von:

| Modul | Nutzung | Prioritaet |
|-------|---------|-----------|
| **REQ-006** (Aufgabenplanung) | Run-basierte Task-Generierung; `has_task`-Edge (Dual-Support) | **HOCH** |
| **REQ-007** (Erntemanagement) | `run_produced`-Edge fuer Batch-Ernte; Seed-to-Shelf-Traceability | **HOCH** |
| **REQ-009** (Dashboard) | Run-Uebersicht als Dashboard-Widget | **MITTEL** |
| **REQ-010** (IPM) | Run-weite IPM-Inspektionen; `inspected_by`-Edge (Dual-Support) | **NIEDRIG** |
| **REQ-014** (Tankmanagement) | Giessplan-Bestaetigungsflow nutzt Run + NutrientPlan | **HOCH** |
| **REQ-022** (Pflegeerinnerungen) | `has_care_profile`-Edge (Dual-Support) | **MITTEL** |
| **REQ-028** (Mischkultur) | Companion-Beziehungen ueber Standort-Graph (keine gemeinsamen Runs) | **NIEDRIG** |
| **REQ-054** (Anbauplanung) | `Allocation ──materialised_as──▶ PlantingRun (planned)` mit `reserved_area_m2`, `planned_from`/`planned_until`, `plan_role` | **MITTEL** |

### Erweitert durch REQ-053 (Grafische Garten-/Beetplanung)

REQ-013 **bleibt Quelle des Durchlaufs** (REQ-053 §2.4). REQ-053 v1.4 ergaenzt additiv und aendert keine bestehende Semantik; bei Widerspruch zu REQ-053 §11, §16.3, §20.6 gilt REQ-053.

| Bereich | REQ-013 (Bestand) | REQ-053 (Erweiterung) | Wo |
|---------|-------------------|-----------------------|----|
| Entry-Layout | `spacing_cm` 5–300 | `spacing_cm` 5–1 500; `row_spacing_cm`, `row_direction`, Randabstaende, `depth_cm`/`depth_kind`, Direktsaat-Abstaende, `layout_strategy`, `placement_hint`, `row_assignment` | GP-FR-060/070/071, §20.6 |
| Vorbelegung | — | aus `Species.spacing_cm` (unterer Wert), `row_spacing_cm`, `sowing_depth_cm`, `mature_width_cm` (REQ-001); Werte nur mit Quelle, sonst „zuletzt verwendet" | GP-FR-061, F-11 |
| Layout-Berechnung | — | reine Funktion `compute_layout(bed_geometry, entry_layout, max_count?) → LayoutResult`, Python + TS-Port, Obergrenze 2 000 Positionen; Vorschau-Endpunkt am Standort | GP-FR-062/063 |
| Ergebnis | `assign_to_slots` sucht freie Slots | Slots mit `geometry` + `slot_role ∈ {position, row, zone}` (REQ-002), reserviert ueber `run_planned_at` | GP-FR-064/065 |
| Geplante Belegung | keine geplante Position | Edge `run_planned_at` mit Zeitfenster; Nachkultur im selben Slot; 409 `slot.already_planned` | GP-FR-065, D-20 |
| `create-plants` | freie Slots am Standort | zuerst `run_planned_at` in `sequence`-Reihenfolge | GP-FR-066, GP-API-023 |
| Run-Felder | — | `plan_role`, `rotation_override_reason`, `reserved_area_m2`, `planned_from`/`planned_until`, `source` | §16.3, §20.6, GP-FR-132 |
| Fruchtfolge/Mischkultur | slot-basierter Validator (REQ-002) | Beet-Ebene als **Hinweis**, nicht Blocker; Uebersteuerung mit Grund am Run | GP-FR-131/132, D-09 |
| Zustaende | Run-Status | Pflanzungs-Zustaende `planned / sown / active / harvested / historical` je Slot | §11.3 |
| Beet raeumen | `batch-remove` je Run | „Beet raeumen" beendet alle aktiven Runs eines Beets in einem Schritt, Slots `archived_at` | GP-FR-055 |

### Grapherweiterungen am Named Graph `kamerplanter_graph`:

```json
{
    "new_document_collections": ["planting_runs", "planting_run_entries", "succession_plans", "plant_diary_entries"],
    "new_edge_collections": [
        {
            "name": "run_contains",
            "from": ["planting_runs"],
            "to": ["plant_instances"]
        },
        {
            "name": "run_at_location",
            "from": ["planting_runs"],
            "to": ["locations"]
        },
        {
            "name": "run_planned_at",
            "from": ["planting_runs"],
            "to": ["slots"],
            "note": "Geplante Belegung mit Zeitfenster (REQ-053 GP-FR-065, v2.8) — Welle 3"
        },
        {
            "name": "run_uses_substrate",
            "from": ["planting_runs"],
            "to": ["substrate_batches"]
        },
        {
            "name": "run_produced",
            "from": ["planting_runs"],
            "to": ["batches"]
        },
        {
            "name": "has_entry",
            "from": ["planting_runs"],
            "to": ["planting_run_entries"]
        },
        {
            "name": "entry_for_species",
            "from": ["planting_run_entries"],
            "to": ["species"]
        },
        {
            "name": "entry_for_cultivar",
            "from": ["planting_run_entries"],
            "to": ["cultivars"]
        },
        {
            "name": "run_follows_plan",
            "from": ["planting_runs"],
            "to": ["nutrient_plans"],
            "note": "NutrientPlan-Zuweisung auf Run-Ebene (REQ-004)"
        },
        {
            "name": "has_diary_entry",
            "from": ["plant_instances"],
            "to": ["plant_diary_entries"]
        },
        {
            "name": "has_succession_plan",
            "from": ["succession_plans"],
            "to": ["planting_runs"],
            "note": "Sukzessions-Plan generiert PlantingRuns"
        },
        {
            "name": "succession_at",
            "from": ["succession_plans"],
            "to": ["locations"],
            "note": "Staffelanbau an Standort"
        },
        {
            "name": "to_run",
            "from": ["treatment_applications"],
            "to": ["planting_runs"],
            "note": "IPM-Behandlungen auf Run-Ebene (REQ-010)"
        },
        {
            "name": "notification_for_run",
            "from": ["notifications"],
            "to": ["planting_runs"],
            "note": "Benachrichtigungen fuer Runs (REQ-030)"
        }
    ],
    "dual_support_edges": [
        {
            "name": "current_phase",
            "from": ["planting_runs", "plant_instances"],
            "to": ["growth_phases"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        },
        {
            "name": "phase_history",
            "from": ["planting_runs", "plant_instances"],
            "to": ["phase_histories"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        },
        {
            "name": "has_task",
            "from": ["planting_runs", "plant_instances"],
            "to": ["tasks"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        },
        {
            "name": "has_care_profile",
            "from": ["planting_runs", "plant_instances"],
            "to": ["care_profiles"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        },
        {
            "name": "inspected_by",
            "from": ["planting_runs", "plant_instances"],
            "to": ["inspections"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        },
        {
            "name": "fed_by",
            "from": ["planting_runs", "plant_instances"],
            "to": ["feeding_events"],
            "note": "Run-Level primaer, PlantInstance nur standalone"
        }
    ]
}
```

## 7. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **PlantingRun-CRUD:** Erstellen, Lesen, Aktualisieren, Loeschen von Pflanzdurchlaeufen funktioniert
- [ ] **Entry-Management:** Entry kann hinzugefuegt, bearbeitet und entfernt werden (nur im Status `planned`)
- [ ] **Typ-Validierung:** Genau 1 Entry pro Run; Clone erfordert source_plant_key
- [ ] **Quantity-Konsistenz:** Entry-Quantity muss `planned_quantity` entsprechen
- [ ] **Status-State-Machine:** Nur erlaubte Uebergaenge (planned→active→harvesting→completed; +cancelled) moeglich
- [ ] **Batch-Erstellung:** `create-plants` erzeugt N PlantInstances mit auto-generierten IDs und `run_contains`-Edges; setzt Run-Phase
<!-- Quelle: REQ-053 v1.4 GP-FR-060/065/066, v2.8 -->
- [ ] **Entry-Layout-Felder:** `spacing_cm` akzeptiert 5–1 500; `row_spacing_cm`, `row_direction`, Randabstaende, `depth_cm`/`depth_kind`, `sowing_spacing_cm`/`thinning_to_cm`, `layout_strategy`, `placement_hint` werden validiert (`depth_kind` Pflicht bei `depth_cm`; `thinning_to_cm ≥ sowing_spacing_cm`)
- [ ] **Run-Planrolle:** `plan_role` Default `main_crop`; `fallow` am Run → 422; `green_manure` ohne `Species.green_manure_suitable` → 422
- [ ] **run_planned_at mit Zeitfenster:** Zwei Runs koennen denselben Slot bei disjunkten Fenstern reservieren; Ueberlappung → 409 `slot.already_planned` mit `conflicting_run_key`, `overlap_from`, `overlap_until`
- [ ] **create-plants ueber geplante Slots:** `assign_to_slots = true` fuellt `run_planned_at`-Slots in `sequence`-Reihenfolge vor freien Slots; ueberzaehlige Reservierungen bleiben bis `completed`/`cancelled`
- [ ] **Keine Rohkante vom Client:** `run_planned_at` wird nur ueber `POST /planting-runs` und `plan-slots` geschrieben; `slot_keys` ausserhalb von `run.location_key` → 422 (GP-NFR-058)
<!-- /Quelle: REQ-053 -->
- [ ] **ID-Generierung:** Pflanzen-IDs folgen dem Schema `{LOCATION}_{PREFIX}_{SEQ:02d}` ohne Kollisionen; vergeben ist jede ID des Mandanten, auch die einer Pflanze ohne Slot oder ohne Standort (v2.17)
- [ ] **Run-Level Phasenwechsel:** `/transition` aktualisiert `current_phase_key` auf dem Run und auf jeder zugehoerigen Pflanze; eine geschossene Pflanze, eine Pflanze ohne Phase dieses Namens und eine Pflanze, die schon weiter ist, bleiben stehen und stehen in `skipped`
- [ ] **Nur vorwaerts (v2.12):** Der Phasenwechsel des Runs setzt keine Pflanze auf eine fruehere Phase zurueck; einzige Ausnahme ist der Saison-Neustart mehrjaehriger Arten
- [ ] **Letzten Phasenwechsel rueckgaengig machen (v2.15):** Nur `lead`, nur innerhalb von 24 Stunden, nur der letzte Wechsel; Run und bewegte Pflanzen laufen in der vorherigen Phase mit deren urspruenglichem Beginn weiter; der rueckgaengig gemachte Wechsel bleibt im Verlauf gekennzeichnet
- [ ] **Rueckgaengig ohne Datenverlust (v2.15):** Sind seit dem Wechsel Ernten, Behandlungen oder Messungen an einer bewegten Pflanze erfasst, wird mit 422 `run.undo_data_recorded` abgelehnt und nichts geaendert
- [ ] **Gleichzeitige Schreibzugriffe (v2.16):** Umbenennen, Eintraege aendern, Pflanzen uebernehmen und Beenden erhalten eine Phase, die ein Rueckgaengigmachen inzwischen gesetzt hat; weder Run noch Pflanze hat danach zwei offene Verlaufseintraege
- [ ] **Schreibzugriffe auf Pflanzen (v2.17):** Bearbeiten, Umsetzen, Entfernen und Datumskorrektur erhalten eine Phase, die ein Rueckgaengigmachen inzwischen gesetzt hat
- [ ] **Start in einem Schritt (v2.17):** Ein fehlgeschlagenes `create-plants` hinterlaesst weder Pflanzen noch einen gestarteten Run; zwei gleichzeitige Anfragen erzeugen die Pflanzen einmal
- [ ] **Phase-History:** PhaseHistory wird auf dem Run und auf jeder bewegten Pflanze geschrieben, mit demselben Zeitpunkt (Ausnahme: Wiederholung nach einem Abbruch, §4.3)
- [ ] **Batch-Ernte:** `batch-harvest` erstellt eine `Batch`-Node (REQ-007), verknuepft ueber `run_produced`-Edge
- [ ] **Batch-Entfernung:** `batch-remove` setzt `removed_on` auf allen aktiven Pflanzen und schliesst den Run ab
- [ ] **Detach → Standalone:** `detach` kopiert Run-Phase auf PlantInstance, erzeugt eigene `current_phase`-Edge, Pflanze wird standalone
- [ ] **Detach setzt nicht zurueck (v2.13):** Eine Pflanze, die in der Sequenz ihrer eigenen Art schon weiter ist als der Run, behaelt beim Detach Phase, Phasenbeginn und offenen Verlaufseintrag; `copied_phase` ist `null`
- [ ] **Keine Einzelbearbeitung im Run:** Tasks, Phasen, Care werden ausschliesslich auf Run-Ebene verwaltet
- [ ] **Standalone-Modus:** PlantInstance ohne aktiven Run behaelt volle Management-Faehigkeiten
- [ ] **Keine Doppelzugehoerigkeit:** Eine PlantInstance kann nur zu maximal einem aktiven PlantingRun gehoeren
- [ ] **Seed-to-Shelf:** Von Batch ueber `run_produced` → PlantingRun → Entry → Species/Cultivar lueckenlos navigierbar
- [ ] **Tagebuch-CRUD:** Erstellen, Lesen, Aktualisieren, Loeschen von Tagebuch-Eintraegen fuer einzelne Pflanzen
- [ ] **Tagebuch-Aggregation:** Aggregiertes Tagebuch aller Pflanzen im Run abrufbar
- [ ] **Tagebuch-Standalone:** Tagebuch funktioniert auch fuer standalone PlantInstances (heute **nicht** erfuellt, siehe Hinweis in §4.7)
- [ ] **Tagebuch-Analyse-Felder:** `analysis_state` und die Lease-/Ergebnisfelder sind am Eintrag vorhanden und werden in der Response ausgeliefert; Markieren/Entmarkieren funktioniert und ist gegen den Beobachter gesperrt (Fachlogik: REQ-050)
- [ ] **Graph-Integration:** Alle neuen Edge Collections korrekt im Named Graph `kamerplanter_graph` registriert
- [ ] **Dual-Support-Edges:** `current_phase`, `phase_history`, `has_task`, `has_care_profile`, `inspected_by`, `fed_by` akzeptieren sowohl `planting_runs` als auch `plant_instances` als Quell-Vertex
- [ ] **NFR-006-Fehlerbehandlung:** Aussagekraeftige Fehlermeldungen bei Validierungsfehlern und Konfliktzustaenden
- [ ] **Klon-Metadaten:** clone_generation, propagation_method und rooting_count werden bei Clone-Runs erfasst
- [ ] **Detach-Kategorien:** Strukturierte Kategorie neben Freitext-Begruendung
- [ ] **Multi-Location:** run_at_location unterstuetzt Standortwechsel mit Zeitstempeln
- [ ] **Per-Plant-Harvest:** Optional pro-Pflanze-Gewichte in Batch-Ernte fuer Ertragsverteilungs-Analyse
- [ ] **Run-Klonen:** clone_from_run_key ermoeglicht Staffelanbau durch Kopieren der Run-Konfiguration
- [ ] **NutrientPlan-Zuweisung:** NutrientPlan kann einem PlantingRun zugewiesen werden (`RUN_FOLLOWS_PLAN`-Edge)
<!-- Quelle: Tabellen-Analyse UI-NFR-010 §7.2, §2.7 -->
- [ ] **Listenansicht-Filter:** PlantingRun-Liste bietet Status-Filter und optionalen Standort-Filter
- [ ] **Tablet-Spaltenprioritaeten:** PlantingRun-ListPage blendet auf Tablet Start-/Enddatum aus
<!-- Quelle: Outdoor-Garden-Planner Review G-009 -->
- [ ] **Sukzessions-Plan CRUD:** Erstellen, Lesen, Aktualisieren, Loeschen von SuccessionPlans funktioniert
- [ ] **Sukzessions-Run-Generierung:** System generiert automatisch N PlantingRuns basierend auf interval_days
- [ ] **Sukzessions-Erinnerung:** Erinnerung wird reminder_days_before Tage vor naechster Aussaat erzeugt
<!-- Quelle: ADR-001 / W-009 -->
- [ ] **Karenz-Snapshot beim Detach (ADR-001):** `detach_plant()` erzeugt nach dem Setzen von `detached_at` für jedes aktive Run-Treatment eine geerbte `to_plant`-Edge mit `inherited_from_run` und `inherited_at`. Treatments ohne aktive Karenzwirkung werden übersprungen.
- [ ] **Detach-Idempotenz (ADR-001):** Mehrfacher Aufruf von `detach_plant()` für dieselbe Plant erzeugt keine doppelten geerbten Edges (Treatment-Key-basierte Eindeutigkeitsprüfung im Repository).
- [ ] **REQ-013-v2.0 Migrations-Task (ADR-001 Frage 4):** Beim Rollout läuft ein einmaliger Task, der für alle PlantInstances mit `run_contains.detached_at != null` rückwirkend Karenz-Snapshots erzeugt — Idempotent, durch Unique-Constraint auf `(treatment_key, plant_key)` abgesichert.
<!-- /Quelle: ADR-001 / W-009 -->

### Testszenarien:

**Szenario 1: Monokultur — Vollstaendiger Lebenszyklus**
```
GIVEN: Species "Solanum lycopersicum", Cultivar "San Marzano", Location "Hochbeet A"
WHEN: Nutzer erstellt PlantingRun (type: monoculture, planned_quantity: 20)
  UND ruft create-plants auf
THEN:
  - Run-Status wechselt von "planned" → "active"
  - Run erhaelt current_phase_key (initiale Phase aus Lifecycle-Config)
  - 20 PlantInstances mit IDs HOCHBEETA_TOM_01…20 werden erstellt
  - 20 run_contains-Edges verbinden Run mit Pflanzen
  - Pflanzen haben KEINE eigenen current_phase-Edges
  - actual_quantity des Runs = 20
```

**Szenario 2: Run-Level Phasenwechsel**
```
GIVEN: PlantingRun "Tomaten Hochbeet A" mit 20 Pflanzen, Run-Phase "vegetative"
WHEN: Nutzer ruft /transition (target_phase_key: "flowering") auf
THEN:
  - Run.current_phase_key wechselt zu "flowering"
  - PhaseHistory auf dem Run: "vegetative" wird abgeschlossen, "flowering" wird gestartet
  - Alle 20 Pflanzen wechseln mit: current_phase_key "flowering", eigener Verlaufseintrag zum selben Zeitpunkt
  - Eine vorzeitig geschossene oder schon weiter entwickelte Pflanze bliebe stehen und stuende in `skipped`
  - KEINE exclude-Moeglichkeit — der Run ist die Einheit
```

**Szenario 2b: Letzten Phasenwechsel rueckgaengig machen**
```
GIVEN: PlantingRun in "vegetative" seit dem 1. Mai, vor 3 Stunden versehentlich auf "flowering" gewechselt; 20 Pflanzen gingen mit
WHEN: Eine Person mit Rolle `lead` ruft /phase-transitions/undo auf
THEN:
  - Run und alle 20 Pflanzen stehen wieder auf "vegetative", Beginn 1. Mai
  - Die Verlaufseintraege "flowering" bleiben mit `undone_at` erhalten
  - Durch den Wechsel gestartete Aufgaben warten wieder
  - Ein zweiter Aufruf liefert 422 `run.undo_already_undone`
```

**Szenario 3: Detach → Standalone**
```
GIVEN: PlantingRun mit 20 Pflanzen, Run-Phase "flowering"
WHEN: Nutzer ruft detach (plant_key: "HOCHBEETA_TOM_05", category: "disease") auf
THEN:
  - run_contains-Edge wird mit detached_at gesetzt
  - Pflanze HOCHBEETA_TOM_05 erhaelt:
    - current_phase_key = "flowering" (kopiert vom Run)
    - eigene current_phase-Edge: plant_instances/HOCHBEETA_TOM_05 → growth_phases/flowering
    - eigene offene PhaseHistory
  - Pflanze kann ab sofort eigenstaendig verwaltet werden (Phase, Tasks, Care etc.)
  - Run zeigt active_plant_count: 19
```

**Szenario 4: Tagebuch innerhalb eines Runs**
```
GIVEN: PlantingRun mit 20 Pflanzen, Pflanze HOCHBEETA_TOM_05 noch im Run
WHEN: Nutzer erstellt Tagebuch-Eintrag fuer TOM_05 (type: problem, text: "Braune Flecken")
THEN:
  - PlantDiaryEntry wird erstellt
  - has_diary_entry-Edge: plant_instances/TOM_05 → plant_diary_entries/...
  - Eintrag erscheint im individuellen Tagebuch UND im aggregierten Run-Tagebuch
  - KEIN Einfluss auf Run-Management (Phase, Tasks etc. bleiben auf Run-Ebene)
```

**Szenario 5: Klon-Durchlauf**
```
GIVEN: Mutterpflanze "GROWZELT1_MOTHER_WW01" existiert
WHEN: Nutzer erstellt PlantingRun (type: clone, source_plant_key: "GROWZELT1_MOTHER_WW01")
THEN:
  - Run wird mit source_plant_key gespeichert
  - create-plants erzeugt 10 PlantInstances
  - Run erhaelt initiale Phase (z.B. "rooting" fuer Stecklinge)
WHEN: Nutzer versucht Clone-Run ohne source_plant_key
THEN:
  - Validierungsfehler 422: "Clone-Durchlaeufe erfordern source_plant_key"
```

**Szenario 6: Typ-Constraint-Verletzungen**
```
GIVEN: Kein bestehender PlantingRun
WHEN: Nutzer versucht Run mit 2 Entries zu erstellen
THEN:
  - Validierungsfehler 422: Runs erlauben genau 1 Entry

WHEN: Nutzer versucht PlantingRun mit Entry (quantity: 15) aber planned_quantity: 20
THEN:
  - Validierungsfehler 422: "Summe der Entry-Quantities (15) muss planned_quantity (20) entsprechen"
```

**Szenario 7: Batch-Ernte mit Seed-to-Shelf-Traceability**
```
GIVEN: Aktiver PlantingRun mit 20 Pflanzen, Run-Phase "ripening"
WHEN: Nutzer ruft batch-harvest (harvest_type: "final", wet_weight_g: 12500) auf
THEN:
  - Neuer Batch wird erstellt
  - run_produced-Edge verbindet Run mit Batch
  - Run-Status wechselt zu "completed"
  - Rueckverfolgung: Batch → PlantingRun → Entry → Species → Location
```

**Szenario 8: NutrientPlan zuweisen**
```
GIVEN: PlantingRun "Tomaten Hochbeet A" mit 20 aktiven Pflanzen
WHEN: POST nutrient-plan (nutrient_plan_key: "plan_tomato_coco")
THEN:
  - RUN_FOLLOWS_PLAN-Edge: PlantingRun → NutrientPlan erstellt
  - PlantingRun.nutrient_plan_key = "plan_tomato_coco"
  - KEINE per-Plant FOLLOWS_PLAN-Edges (Plan gilt fuer den ganzen Run)
```

---

**Hinweise fuer RAG-Integration:**
- Keywords: Pflanzdurchlauf, Planting Run, Batch-Operation, Gruppenmanagement, Monokultur, Klon, Batch-Erstellung, Run-Level Phasenwechsel, Batch-Ernte, Batch-Entfernung, Seed-to-Shelf, Traceability, Sukzessions-Aussaat, Staffelanbau, Dual-Modell, Standalone, Detach, Pflanzen-Tagebuch, Plant Diary
- Fachbegriffe: PlantingRun, PlantingRunEntry, PlantDiaryEntry, SuccessionPlan, Mutterpflanze, Steckling, Klon-Generation, Staffelanbau, Succession Planting, Detach-Kategorie, Male Plant, Bewurzelungsrate, Keimrate, HarvestBatch, State Machine, ID-Generierung, NutrientPlan-Zuweisung, RUN_FOLLOWS_PLAN, Dual-Support, current_phase, phase_history, has_task, has_care_profile
- Verknuepfung: Baut auf REQ-001 (Species/Cultivar), REQ-002 (Location/Substrate), REQ-003 (Phasensteuerung, Dual-Support), REQ-004 (NutrientPlan) auf; liefert an REQ-006 (Run-Tasks), REQ-007 (Batch-Ernte), REQ-009 (Dashboard), REQ-010 (IPM, Dual-Support), REQ-014 (Giessplan), REQ-022 (Care, Dual-Support), REQ-028 (Mischkultur ueber Standort-Graph), REQ-050 (KI-Analyse von Tagebuch-Eintraegen)
