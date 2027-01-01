# Spezifikation: REQ-001 - Stammdatenverwaltung

```yaml
ID: REQ-001
Titel: Stammdatenverwaltung von Pflanzen-Entitätszyklen
Kategorie: Stammdaten
Fokus: Beides
Technologie: Python, ArangoDB
Status: Entwurf
Version: 4.24 (#3505, F-62: eine eigene Art wird nicht gelöscht, solange Pflanzen, Durchläufe oder Pläne sie nennen, §3); 4.23 (#3393, F-62: eine eigene Art wird mit allem gelöscht, wonach sie wächst, §3); 4.22 (#3460, F-60: auch Steuerprofile, Gießabstände von Sorten und schlafende Aufgaben halten eine Phase, §3); 4.21 (#3393, F-55: Standardphasen, Namenskorrekturen der Seed-Dateien und eigene Phasenziele, §3); 4.20 (#3393, F-55: ein umbenannter mitgelieferter Eintrag gehört dem Plattform-Admin, §3); 4.19 (#3393, F-55: eigene Einträge mit einem mitgelieferten Namen bleiben beim Start unberührt, §3); 4.18 (#3393, F-55: gemeinsame Katalogeinträge haben einen eindeutigen Namen, §3); 4.17 (#3456: Toxizität je Gruppe mit drei Zuständen giftig/nicht giftig/unbekannt, Vorgabe unbekannt); 4.16 (#2857 Teil B: `LifecycleConfig.photoperiod_type` mit `unspecified` als Vorgabe); 4.15 (#2902: serverseitig gebildete Artnamen folgen der Anzeigeregel in der Sprache der Anfrage, `Accept-Language`); 4.14 (#2902: `common_names_i18n` — Volksnamen je Sprache, Anzeigeregel UI-Sprache → `de` → wissenschaftlicher Name); 4.13 (Zierpflanzen-Tabelle auf `nutrient_demand` umgestellt, `nutrient_demand_level` hat außer M6 keinen Leser mehr — E-17 Variante A); 4.12 (REQ-053 Welle 1 WP 1.6 / Migration M6 v0096 umgesetzt: `NutrientDemand` = `*_feeder`, Species-Felder `nutrient_demand`/`_source`/`_confidence`, `nitrogen_fixing`, `rotation_pause_years`, `row_spacing_cm`, `light_requirement`, Familie `rotation_pause_years`); 4.11 (REQ-053 v1.4 Welle 0: NutrientDemand/nitrogen_fixing/PlanRole-Split, rotation_pause_years, row_spacing_cm, light_requirement vs. shade_tolerance)
Abhängigkeit: REQ-024 v1.3 (Platform-Tenant, tenant_has_access), REQ-031 v2.0 (parent_species_key für KI-Fallback), NFR-011 v1.5 (R-24 Promotion-Audit-Retention; bis NFR-011 v1.4 als R-19 geführt), REQ-053 v1.4 (§16.3 GP-FR-138/139, GP-FR-061, GP-FR-131, GP-FR-160)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 4.24 | 2027-01-01 | **#3505, F-62 (Betreiberentscheidung 2027-01-01):** §3 „Eigene Art löschen“: Solange eine Pflanze, ein Pflanzdurchlauf oder ein Plan irgendeines Gartens die Art nennt, wird die Löschung abgelehnt (409, `used_by`). Die Tabelle dort entscheidet jedes Feld, das eine Art nennt. Prüfung und Löschung sind ein Schritt, auch gegen gleichzeitig angelegte Pflanzen. Das gilt auch beim Löschen einer einzelnen Wachstumsphase; der Vorzustand eines rücknehmbaren Phasenwechsels hält sie ebenfalls. |
| 4.23 | 2027-01-01 | **#3393, F-62:** §3, neuer Abschnitt „Eigene Art löschen“: Lebenszyklus, Phasen, Zielwerte, Übergangsregeln und Erntezeichen gehen in einem Schritt mit der Art; was noch benutzt wird, bleibt und wird protokolliert. Eine gelöschte Wachstumsphase nimmt auch die Regeln mit, die an ihr enden; solange eine Pflanze, ein Durchlauf oder ein Verlauf sie nennt, wird die Löschung abgelehnt (409). Phase und Zielwerte ohne übergeordneten Eintrag werden abgelehnt (422). |
| 4.22 | 2026-12-31 | **#3460, F-60:** §3: Beim Entfernen einer doppelten Wachstumsphase oder eines Lebenszyklus zählen neben eigenen Phasenzielen auch Steuerprofile (REQ-018 §2), die Gießabstände je Phase einer Sorte, auch einer gemeinsamen, und schlafende Aufgaben, die auf die Phase warten, als Verweis. |
| 4.21 | 2026-12-31 | **#3393, F-55 (dritte Prüfung vor dem Merge):** §3: Unveränderte Standardphasen aus der Zeit vor `shipped_as` werden beim Start gekennzeichnet. Eine Namenskorrektur in den Seed-Dateien braucht eine Migration. Ein Eintrag ohne Kennzeichen mit genau dem mitgelieferten Namen gilt als mitgeliefert, auch wenn er später entsteht. Eigene Phasenziele eines Gartens (REQ-003 §3a) sperren das Entfernen der Phase, deren Namen sie nennen. |
| 4.20 | 2026-12-31 | **#3393, F-55 (zweite Prüfung vor dem Merge):** §3: Ab der Umbenennung gehört ein mitgelieferter Eintrag samt allem, was an ihm hängt, dem Plattform-Admin; kein Seed-Lader schreibt ihn mehr. Wachstumsphasen einer Art ersetzt ein Lader nur, wenn alle mitgeliefert und unverändert benannt sind. Antworten nennen Phasen und Phasenabläufe zusätzlich mit ihren Anzeigenamen (`label_parts`, `details[0].existing_parts`). |
| 4.19 | 2026-12-31 | **#3393, F-55 (Prüfung vor dem Merge):** §3 „Eindeutige Namen gemeinsamer Katalogeinträge“ regelt, woran ein Seed-Lader seinen Eintrag erkennt und dass er einen Eintrag, der den Namen nur in anderer Schreibweise oder nach einer Umbenennung trägt, nie ändert. Antworten auf einen vergebenen Namen tragen ihn in `details[0].existing`; ist ein Duplikat inzwischen geklärt, lautet der Code `catalogue_entry_not_duplicated`. |
| 4.18 | 2026-12-31 | **#3393, F-55 (Betreiberentscheidung 2026-12-31):** Gemeinsame Einträge in neun Katalogen haben einen eindeutigen Namen (neuer Abschnitt „Eindeutige Namen gemeinsamer Katalogeinträge“ in §3, gilt auch für REQ-003, REQ-004, REQ-006 und REQ-019). Vorhandene Duplikate bleiben unverändert; der Plattform-Admin klärt sie in der Plattform-Verwaltung. |
| 4.17 | 2026-12-31 | **#3456 (Betreiberentscheidung 2026-12-31):** Jede Gruppe in `ToxicityInfo` (Katzen, Hunde, Kinder) ist giftig, nicht giftig oder unbekannt; Vorgabe ist unbekannt (vorher `false`). Der Hinweis „Toxizitätsdaten unbekannt“ gilt für mitgelieferte und selbst angelegte Arten auf jeder Erfahrungsstufe. Neuer Abschnitt „Unbekannte Toxizität“ mit der Regel für gespeicherte `false`-Werte (Migration v0121) und für die Saatdaten (drei unabhängige Quellen). `AllergenInfo` kennt „unbekannt“ genauso. API und MCP können je Gruppe `null` liefern. |
| 4.16 | 2026-11-15 | **#2857 Teil B:** `LifecycleConfig.photoperiod_type` kennt zusätzlich `unspecified` und hat es als Vorgabe (vorher `day_neutral`; Modell, API-Body, Pflegemaske und Kern-Saat setzten es auch für nie eingestufte Arten). `day_neutral` ist damit eine Aussage über die Pflanze, die der Zelt-Hinweis REQ-053 §9.2a auswertet. Ein Typ wird nur aus einer Quelle gesetzt (E-10: `lifecycle_configs` der Saatdaten, `lifecycles_outdoor.yaml`, Eingabe einer Person); Migration v0113 überführt gespeicherte Vorgabewerte und setzt bei Hanf den belegten `short_day`. Additiver Enum-Wert (M-9). Der sortenbezogene Typ (`Cultivar.photoperiod_type`, unten) ist weiterhin nicht umgesetzt. |
| 4.15 | 2026-11-13 | **#2902 (Slice C):** Serverseitig gebildete Einzelnamen (Pflegeübersicht, Dashboard-Pflanzenraster, Aussaatkalender, Pflanzenzustände/gesäte Slots, Fruchtfolge-Empfehlung, Winterhärte-Übersicht, Workflow-Listen/-Ausführungen, Tagebuch, Druck, MCP) folgen der Anzeigeregel über einen Resolver (`app/domain/models/species_names.py`). Die Sprache ist die der Anfrage: Die Oberfläche sendet `i18n.language` als `Accept-Language`, der Server löst sie einmal auf (`get_request_locale`, NFR-017 R-112/R-114, `de`/`en`, sonst `de`); Druck nutzt `locale`. Texte ohne Anfrage und persistierte Namen entstehen auf Deutsch und behalten ihre Sprache. Anzeigeregel präzisiert: „erster Eintrag von `common_names`“ ist nur bei Arten mit Sprachzuordnung unzulässig, ohne Zuordnung der Rückfall vor dem wissenschaftlichen Namen. |
| 4.14 | 2026-11-12 | **#2902 (UI-NFR-007 R-009a):** `Species.common_names_i18n` (Sprachcode → Namen in Vorzugsreihenfolge, heute `de` und `en`) neben der flachen Liste `common_names`, die Suche, Formulare und CSV-Import weiter nutzen. Jeder Name der Zuordnung steht auch in `common_names` (sonst 422). Anzeige: UI-Sprache → `de` → wissenschaftlicher Name, nie „erster Eintrag der Liste“. Additiv und ohne Migration: die 213 Seed-Einträge tragen die Zuordnung aus der Steckbrief-Zeile „Volksnamen (DE/EN)“, der Seed-Abgleich schreibt sie nur auf globale Katalogzeilen. Die Leser im Frontend und im Backend folgen in eigenen Änderungen. |
| 4.13 | 2026-11-06 | **E-17 Variante A nachgezogen (REQ-053 §32.3, #2685):** Die Spalte der Zierpflanzen-Seed-Tabelle heißt `nutrient_demand` (Werte unverändert, keine Art war `nitrogen_fixer`). `Species.nutrient_demand_level` bleibt als Alt-Feld im Modell, damit alte Bestände starten; seit dem Wegfall von `_FEEDER_EC_FACTOR` (REQ-053 WP 8.11, #2654) liest es außer Migration M6 kein Code mehr — es skaliert keine EC und speist keine Warnung. |
| 4.12 | 2026-10-16 | **Migration M6 umgesetzt (REQ-053 WP 1.6, #2325, `v0096_nutrient_demand_split`):** `common/enums.NutrientDemand` trägt jetzt `heavy_feeder`/`medium_feeder`/`light_feeder`; die Seed-Tabelle der Familien (§Seed-Daten) zeigt die neuen Werte; `Species` erhält im Code die v4.11-Felder `nutrient_demand`, `nutrient_demand_source`, `nutrient_demand_confidence`, `nitrogen_fixing` (Optional, `null` = unbelegt), `rotation_pause_years`, `row_spacing_cm` (Range-String), `light_requirement`; `BotanicalFamily.rotation_pause_years`; Importer (`seed_plant_info.py` und Geschwister) leiten die Felder weiter. `nutrient_demand_level` bleibt als Alt-Feld (EC-Resolver), ist nie Quelle für `nutrient_demand` (E-10). Nutzerseitige Edits behalten die belegten Werte (`SPECIES_FIELDS_KEPT_ON_EDIT`). |
| 4.11 | 2026-10-15 | **Angleichung an REQ-053 v1.4 (Grafische Garten-/Beetplanung, Welle 0 — Anhang A Issues 55/57/77):** *Nachtrag 2026-10-16 (Spec-Readiness-Review REQ-053):* `Species.row_spacing_cm` ist ein **Range-String** wie `spacing_cm` (`Optional[str]`, Pattern `distance_cm_string`, Parser „unterer Wert"; Bereich 5–1 500 prüft der `seed-data-validator`), kein `int` mit `le=`; `site_fit`-Mapping an GP-FR-160 angeglichen (sonniger als der Anspruch → `marginal`/`poor`, nicht `ok`; `shade_tolerance = null` bei genau einer Stufe schattiger → `marginal` „Toleranz unbekannt", GP-ACC-053). (a) **Zehrerstufe, Stickstofffixierung und Planrolle getrennt** (REQ-053 §16.3, GP-FR-138, K-001): `NutrientDemand = heavy_feeder \| medium_feeder \| light_feeder` an `Species.nutrient_demand` (**Pflicht bei Nutzpflanzen**, mit `nutrient_demand_source`/`nutrient_demand_confidence`, H-004) und `BotanicalFamily.typical_nutrient_demand` (Werte `light`/`medium`/`heavy` → `light_feeder`/`medium_feeder`/`heavy_feeder`); `nitrogen_fixing: bool` neu an `Species` (an `BotanicalFamily` vorhanden); `PlanRole = main_crop \| green_manure \| fallow` **nur** an `PlantingRun` (REQ-013) und `CropRotationPlan` (REQ-002), nie an Spezies/Familie. `Species.nutrient_demand_level` (4 Werte inkl. `nitrogen_fixer`) wird per Migration **M6** `M6_nutrient_demand_split` abgelöst (GP-FR-139): `nitrogen_fixer` → `nitrogen_fixing = true`, `nutrient_demand` aus dem Steckbrief, sonst `null` + Dry-Run-Report — **kein stiller Default**. (b) `BotanicalFamily.rotation_pause_years` (Default je Familie) + `Species.rotation_pause_years` (Override); `rotation_window_years` Obergrenze 8 (GP-FR-131, K-004). (c) **Neu** `Species.row_spacing_cm` (5–1 000, GP-FR-061, O-11) und `Species.light_requirement ∈ {full_sun, partial_shade, shade}` als **Lichtanspruch**; `Species.shade_tolerance` bleibt **Toleranz** („verträgt Schatten bis Stufe X") — Semantik festgeschrieben (E-05, O-16), `site_fit`-Mapping in REQ-053 GP-FR-160 referenziert. (d) Agronomische Werte **nur mit Quelle** (E-10): fehlt eine belastbare Quelle, bleibt das Feld `null` und steht in der Lückenliste. Keine Code-Änderung in dieser Version; Schema/Seeds/Migration folgen in REQ-053 Welle 1 (Issue 57, M6). |
| 4.10 | 2026-10-10 | **Enum-Werte an das Modell angeglichen (#2183):** `Species.root_type` (§Datenmodell + `SpeciesDefinition` + `RootType`-Enum) nennt jetzt die Werte des Code-Enums `RootType` — `corm` neu, `rhizomatous`/`aerial` entfallen (die Seed-Daten führen solche Arten als `fibrous`). `Species.frost_sensitivity` nennt die Werte von `FrostTolerance` (`very_hardy`/`hardy`/`moderate`/`sensitive`) statt `hardy`/`half_hardy`/`tender`; die dreistufige Ampel-Sprache bleibt die abgeleitete Sicht von REQ-039/REQ-022 (feste Abbildung, s. §Datenmodell). Zierpflanzen-Seed-Tabelle auf die gespeicherten Werte umgestellt. Der Guard `test_spec_literal_discriminators_match_models.py` vergleicht beide Felder jetzt mit dem Code. |
| 4.9 | 2026-10-04 | **`Species.regulatory_class` (REQ-055 O-05):** Additives optionales Feld `regulatory_class: Optional[Literal['cannabis']]` (`None` = unreguliert). Zweck: Funktionen mit Außenwirkung — zuerst öffentliche Pflanzenprofile und Social-Veröffentlichung (REQ-055 PS-PRI-040, KCanG § 6 Werbe- und Sponsoringverbot) — sperren sich für Arten dieser Klasse per Default; der Betreiber kann die Sperre instanzweit aufheben. Gepflegt im Seed (`species.yaml`) für die Gattung *Cannabis*; bis zur Seed-Pflege gilt als Fallback der Gattungsabgleich auf `scientific_name` beginnend mit `Cannabis ` (REQ-055 §17.5). Kein Einfluss auf Stammdatensichtbarkeit (die bleibt beim Tenant-Overlay §2), keine Migration (Feld fehlt = unreguliert). Weitere Klassen (z. B. invasive Arten, Artenschutz) sind bewusst nicht vorweggenommen. (v4.8 — Rechte-Vokabular REQ-049 — hatte keinen eigenen Eintrag.) |
| 4.7 | 2026-07-19 | **Seed↔Phase-Sequence-Tracking (#611 WS1, Audit #576/#586):** (1) `LifecycleConfig.growth_determinacy: Optional[GrowthDeterminacy]` (`determinate`/`indeterminate`/`semi_determinate`) im Body **nachgezogen** — das Feld existierte bereits in `species.schema.yaml`/`_defs.schema.yaml`, im `LifecycleConfig`-Model, in `species.yaml/lifecycle_overrides` und in REQ-003 §E4, war aber nie in REQ-001 geführt (selbst ein „not-carried-through"-Spec-Gap). Neuer `GrowthDeterminacy`-Enum. (2) **Lifecycle-Resolution-Pflichtfelder** explizit gemacht: `cultivation_cycle_type`, `flowering_strategy` und `growth_determinacy` sind verbindliche **Resolution-Inputs je Species** (nicht optionale Metadaten) — sie speisen den attributgetriebenen Phase-Sequence-Resolver (REQ-003 §D14), `resolve_effective_cycle` und die REQ-047-Überwinterungs-Kopplung. Fehlen sie, fällt die Art auf das strukturell falsche `indoor_default`-Blankett. Reine Spec-Schärfung, keine Code-/Migration-Änderung. |
| 4.6 | 2026-07-19 | **`cultivation_flexible`-Flag (ADR-006 E6, #615):** Additives Boolean `Species.cultivation_flexible` (default `false`) — Fähigkeits-Signal „diese Art kann fakultativ annuell ODER perennial kultiviert werden" (frostzarte Staude überwintert vs. neu gekauft, einjährig gezogene Erdbeere). Drückt die *Fähigkeit* aus, nicht den Wert (der Default bleibt `cycle_type`/`cultivation_cycle_type`, #297 unangetastet). Master-Data-gepflegt aus `species.yaml/lifecycle_overrides` (Steckbrief-belegte Kohorte), in `SpeciesResponse` exponiert; die Pflanz-Anlage-Maske gated damit die per-Instanz-Kulturführungs-Wahl (ADR-006 E1/#539). Non-breaking, keine Migration nötig. |
| 4.5 | 2026-07-02 | **Spec-Audit D-Umsetzung (WP-1/WP-3/WP-4):** Die in v4.4 angekündigten Felder sind nun tatsächlich im Body definiert. `GrowthHabit`-Enum real erweitert (12 Werte: +`subshrub`, `grass`, `succulent`, `bulb_geophyte`, `fern`, `aquatic`, `epiphyte`) — beide `growth_habit`-Literal-Stellen mitgezogen. `LifecycleConfig.cultivation_cycle_type: Optional[CycleType]` (Kultur-Praxis vs. botanisch) + abgeleitetes `grown_as_annual`-Flag. Neuer Enum `FloweringStrategy` (`monocarpic`/`polycarpic`) + `LifecycleConfig.flowering_strategy` (Voraussetzung für monokarpe Terminal-Transition REQ-003 §D6, Bulb-Geophyt-Zyklus §D7). Alle Felder optional, non-breaking. Quelle: Spec-Audit-Findings D6/D7 + `.audits/datenmodell-pflanzeneigenschaften-plan.md` WP-1/3/4. |
| 4.4 | 2026-06-15 | **Phase A — additive Stammdaten-Felder (Plan WP-1/WP-3):** `GrowthHabit`-Enum auf die reale botanische Bandbreite erweitert (+`subshrub`, `grass`, `succulent`, `bulb_geophyte`, `fern`, `aquatic`, `epiphyte`). Lebensdauer-Split: `LifecycleConfig.cultivation_cycle_type` (Kultur-Praxis) ergänzt `cycle_type` (botanisch) — bildet „einjährig in Kultur"/tender perennial ab. Alle Felder optional, non-breaking. Quelle: `spec/knowledge/PFLANZEN-EIGENSCHAFTEN-REFERENZ.md` §1.2/§2.1. _(v4.5: tatsächlich im Body umgesetzt.)_ |
| 4.3 | 2026-06-15 | **Vermehrung strukturiert (ADR-004, Plan WP-5):** Die flachen Species-Felder `propagation_methods`/`propagation_months`/`propagation_notes`/`propagation_difficulty` werden durch ein strukturiertes Feld `propagation_configs: list[PropagationConfig]` ersetzt — Zeitfenster (`months`), Reifegrad (`wood_stage`), Schwierigkeit (`difficulty`) und Hinweise (`notes`) je Methode statt je Art. `PropagationMethod`-Enum-Drift zu REQ-017 geschlossen (+`air_layering`, `tissue_culture`, `bulbil`, `water_propagation`; jetzt 17 Werte); `PropagationDifficulty`- und `WoodStage`-Enums neu. **Breaking Change** (API + Frontend mitgezogen); Seeder adaptiert flache Altdaten rückwärtskompatibel. Quelle: `spec/knowledge/PFLANZEN-EIGENSCHAFTEN-REFERENZ.md` §3.3. |
| 4.2 | 2026-06-11 | **Umgebungs-Physiologie (Plant-Profile Environmental Research):** Neue physiologische Steuer-Felder auf Species: `light_compensation_point_ppfd_min/max` (LCP für Standort-Eignungscheck), `shade_tolerance`, `photosynthesis_type` (C3/C4/CAM-Modifikator), `effective_root_depth_cm` + `waterlogging_tolerance` (Wurzelzone/Crop-Steering), `salt_tolerance_class/_ece_threshold_ds_m/_slope_pct` (Maas-Hoffman), optionaler `soil_ph_preference`-Override (ergänzt Family-Default, gated Mikronährstoff-Verfügbarkeit REQ-004). Quelle: `spec/analysis/plant-profile-completeness-research.md` (Deep-Research, adversarial verifiziert). |
| 4.1 | 2026-04-27 | **ADR-002 (W-006 Tenant-Species im KI-Kontext + Export):** `parent_species_key` als optionales Feld auf Species (KI-Genus-Fallback REQ-031 §4.2). `revision`-Feld + `promoted_at` + `promoted_from_tenant` auf Species/Cultivar. Promotion-Workflow als atomare AQL-Transaktion mit Optimistic Locking spezifiziert. Cultivars werden NICHT automatisch mit Species mitpromoted (Workshop-Entscheidung). Neue Collection `promotion_audit_log` (5J Retention, NFR-011 R-19, seit NFR-011 v1.5: R-24). |
| 4.0 | 2026-03-16 | **Stammdaten-Scoping:** `origin`-Feld + `tenant_key` auf Species/Cultivar. Drei-Schichten-Architektur: Globale Stammdaten (KA-Admin) → Tenant-Overlay (`tenant_species_config`, `tenant_cultivar_config`) → Tenant-eigene Stammdaten. Edge `tenant_has_access` für Sichtbarkeitssteuerung. Cultivar-Zuweisung transitiv über Species. Promotion-Workflow (tenant→system in-place). Merge-Logik im Service. Neue User Stories, AQL-Queries, Akzeptanzkriterien. |
| 3.1 | 2026-03 | Agrarbiologie-Review Korrekturen |

## 1. Business Case

**User Story:** "Als Systemadministrator möchte ich botanische Stammdaten und Lebenszyklus-Typen definieren, um automatisierte Pflegepläne basierend auf der Biologie der Pflanze zu generieren."

<!-- Quelle: Stammdaten-Scoping v4.0 -->
**User Story (KA-Admin — Stammdaten kuratieren):** "Als Plattform-Administrator möchte ich steuern können, welche Pflanzenarten und Sorten ein bestimmter Tenant sieht — damit ein Cannabis Social Club nicht mit Tomaten-Stammdaten überflutet wird und ein Gemüse-Gemeinschaftsgarten keine Cannabis-Einträge sieht."

**User Story (Tenant-Overlay):** "Als Gärtnerin möchte ich zu einer globalen Pflanzenart eigene Notizen, angepasste Phasendauern und bevorzugte Sorten hinterlegen können — ohne die globalen Stammdaten zu verändern, damit meine lokalen Anpassungen erhalten bleiben, auch wenn die globalen Daten aktualisiert werden."

**User Story (Tenant-eigene Stammdaten):** "Als ambitionierter Züchter möchte ich eigene Pflanzensorten und Kreuzungen anlegen können, die nur in meinem Tenant sichtbar sind — weil diese Stammdaten für andere Tenants irrelevant sind und ich meine Zuchtarbeit nicht öffentlich teilen möchte."

**User Story (Promotion):** "Als KA-Admin möchte ich eine von einem Tenant erstellte Pflanzenart in die globalen Stammdaten übernehmen können — damit qualitativ hochwertige Tenant-Beiträge allen Nutzern zugänglich werden."
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

**Beschreibung:**
Das System verwaltet die botanische Taxonomie und physiologische Charakteristika von Pflanzenarten als zentrale Wissensgrundlage. Es unterscheidet zwischen:
- **Einjährige (Annual):** Vollständiger Lebenszyklus in einer Vegetationsperiode, harter Abschluss nach Samenreife
- **Zweijährige (Biennial):** Vegetatives Wachstum im ersten Jahr, Blüte/Samenbildung im zweiten Jahr
- **Mehrjährige (Perennial):** Wiederkehrendes Wachstum über mehrere Jahre, mit Dormanz-/Winterruhe-Phasen

Zusätzlich erfasst das System:
- **Botanische Klassifikation** (Familie, Gattung, Art, Sorte)
- **Photoperiodismus** (Kurztagspflanze, Langtagspflanze, tagneutral)
- **Klimazone-Anforderungen** (Hardiness Zones nach USDA)
- **Wuchsform und Habitustypen** (Kraut, Strauch, Baum, Kletterpflanze)
- **Wurzelsystem-Typen** (Flachwurzler, Tiefwurzler, Pfahlwurzel)
- **Allelochemische Eigenschaften** (Allelopathie für Mischkultur-Planung)
<!-- Quelle: Outdoor-Garden-Planner Review G-001, G-006 -->
- **Freiland-Gartenplanung** (Aussaatkalender, Frostempfindlichkeit, Erntefenster)
- **Obstbau-Stammdaten** (Unterlage, Befruchtersorte, Alternanz, Standzeit)
- **Fruchtfolge-Attribute** (Nährstoffbedarf-Stufe, Gründüngungseignung)
<!-- /Quelle: G-001, G-006 -->

## 2. ArangoDB-Modellierung

### Nodes:
- **`:Species`** - Botanische Art
  - Properties:
    <!-- Quelle: Stammdaten-Scoping v4.0 -->
    - `origin: Literal['system', 'enrichment', 'import', 'tenant']` (Default: `'system'`) — Herkunft des Datensatzes. `system`: Seed-Daten oder KA-Admin-gepflegt. `enrichment`: Automatisch via REQ-011. `import`: CSV-Import via REQ-012. `tenant`: Von einem Tenant-Admin erstellt.
    - `tenant_key: Optional[str]` (Default: `null`) — Nur gesetzt bei `origin: 'tenant'` oder `origin: 'import'` mit Tenant-Bezug. `null` = globaler Datensatz, sichtbar für alle Tenants mit `tenant_has_access`-Kante.
    <!-- /Quelle: Stammdaten-Scoping v4.0 -->
    <!-- Quelle: ADR-002 / W-006 -->
    - `parent_species_key: Optional[str]` (Default: `null`) — Bei `origin='tenant'`: Verweis auf eine globale Species, die als botanische Verwandte für KI-Kontext-Fallback dient (REQ-031 §4.2 Genus/Family-Fallback). **Empfohlen, nicht erzwungen**: Tenant-Species ohne `parent_species_key` führen zu KI-Antworten mit `confidence: low`. Bei `origin != 'tenant'` MUSS `null` sein.
    - `revision: int` (Default: `1`) — Optimistic-Locking-Token. Wird bei jeder Änderung inkrementiert. Verwendet vom Promotion-Workflow (siehe §3) und von der API zur Konflikt-Erkennung bei parallelen Edits.
    - `promoted_at: Optional[datetime]` (Default: `null`) — Nur gesetzt nach Promotion (tenant→system). Dokumentiert den Promotion-Zeitpunkt für Audit.
    - `promoted_from_tenant: Optional[str]` (Default: `null`) — Nur gesetzt nach Promotion. Speichert den ursprünglichen `tenant_key`. Read-only nach Promotion.
    <!-- /Quelle: ADR-002 / W-006 -->
    - `scientific_name: str` (Binomiale Nomenklatur, z.B. "Solanum lycopersicum")
    - `common_names: list[str]` (Landessprachliche Namen) — flache Liste **aller** Volksnamen in allen Sprachen. Sie dient der Suche, dem Bearbeitungsformular und dem CSV-Import. Ihre Reihenfolge trägt **keine** Sprachaussage: Die Seed-Dateien führen teils den englischen, teils den deutschen Namen zuerst (#2902).
    <!-- Quelle: #2902 Volksnamen nach Sprache -->
    - `common_names_i18n: dict[str, list[str]]` (Default: `{}`) — Sprachcode → Volksnamen dieser Sprache in Präferenzreihenfolge (der erste Name ist der bevorzugte). Schlüssel sind kleingeschriebene ISO-639-Sprachcodes (2–3 Buchstaben); heute belegt sind `de` und `en`. Regeln:
        - Jeder Name in `common_names_i18n` MUSS auch in `common_names` stehen. Die Map ordnet vorhandene Namen einer Sprache zu und führt **keinen** eigenen Namen ein. Ein API-Create/-Update mit einem Namen außerhalb von `common_names` wird mit **422** abgelehnt, nicht stillschweigend ergänzt.
        - Ein Name, der in beiden Sprachen gleich lautet (z.B. „Zucchini", „Dill", „Kohlrabi"), steht in beiden Listen.
        - Eine Sprache ohne belegten Namen fehlt als Schlüssel. Es wird kein Name übersetzt oder erfunden (E-10). Ein Name, der weder eindeutig deutsch noch englisch ist (z.B. ein botanisches Epitheton wie „Adansonii"), bleibt nur in `common_names`.
        - Quelle der Sprachzuordnung ist die Steckbrief-Zeile „Volksnamen (DE/EN)" (`spec/knowledge/plants/*.md`). Dort trennt `;` die deutschen von den englischen Namen.
        - Ein Update ohne das Feld `common_names_i18n` behält die gespeicherte Map. Namen, die das Update aus `common_names` entfernt, verschwinden dabei auch aus der Map.
        - **Anzeigeregel:** Der angezeigte Volksname ist der erste Name in `common_names_i18n[<UI-Sprache>]`, sonst der erste in `common_names_i18n['de']` (kanonische Sprache, UI-NFR-007 R-009a), sonst der `scientific_name`. „Erster Eintrag von `common_names`" ist für Arten **mit** Sprachzuordnung **keine** zulässige Anzeigeregel; ohne Zuordnung (`{}`: tenant-eigene oder per CSV importierte Art) ist er der Rückfall vor dem `scientific_name`, weil die Liste dann alles ist, was der Datensatz sagt. Leere Einträge werden dabei übersprungen.
        - **Serverseitig gebildete Namen:** Wo das Backend selbst einen einzelnen Namen bildet (Pflegeübersicht, Dashboard-Pflanzenraster, Aussaatkalender, Pflanzenzustände und gesäte Slots im Beetplan, Fruchtfolge-Empfehlung, Winterhärte-Übersicht, Workflow-Listen und -Ausführungen, Tagebuch-Übersicht, Druck-PDFs, MCP-Zusammenfassungen), gilt dieselbe Regel über genau einen Resolver (`app/domain/models/species_names.py`). Die Sprache ist die der Anfrage: Die Web-Oberfläche sendet ihre Oberflächensprache bei jeder Anfrage als `Accept-Language`, der Server löst sie einmal auf (`get_request_locale`, NFR-017 R-112/R-114; unterstützt `de` und `en`, alles andere oder ein fehlender Header → `de`). Ein Druck-PDF nimmt die Sprache seines Parameters `locale`. Texte ohne Anfrage (Celery-Tasks, Erinnerungen, Benachrichtigungen, MCP-Zusammenfassungen) und persistierte Namen (z. B. der Name eines generierten Workflow-Templates) entstehen in der kanonischen Sprache `de` und bleiben in der Sprache ihres Entstehens.
        - Bestehende Installationen erhalten die Map über den Seed-Abgleich (`common_names` und `common_names_i18n` gehören zu den bei jedem Seed-Lauf abgeglichenen Feldern globaler Arten), nicht über eine Migration. Tenant-eigene Arten werden dabei nicht überschrieben.
    <!-- /Quelle: #2902 Volksnamen nach Sprache -->
    - `family: str` (Botanische Familie, z.B. "Solanaceae")
    - `genus: str`
    - `hardiness_zones: list[str]` (z.B. ["7a", "7b", "8a"])
    - `native_habitat: str`
    - `growth_habit: GrowthHabit` (herb, shrub, subshrub, tree, vine, groundcover, grass, succulent, bulb_geophyte, fern, aquatic, epiphyte — Wuchsform; steuert Stütz-/Pflanztiefe-/Bewässerungs-Defaults) <!-- Spec-Audit 2026-07-02 A3 -->
    - `root_type: Literal['fibrous', 'taproot', 'tuberous', 'bulbous', 'corm']` — `corm`: Sprossknolle (Krokus, Gladiole). Rhizom-bildende Arten (Calathea, Ingwer, Iris, viele Farne) und Luftwurzel-Arten (Monstera, Philodendron, Orchideen) haben **keinen eigenen Wert** im Modell (`RootType`, #2183); die Seed-Daten führen sie als `fibrous`. Optional ergänzend: `root_adaptations: list[str]` für Arten mit Mehrfachzuweisung (z.B. Monstera hat Faserwurzeln UND Luftwurzeln).
    - `root_adaptations: list[str]` (z.B. `["aerial", "epiphytic", "stoloniferous"]` — ergänzende Wurzelanpassungen über den Primärtyp hinaus)
    - `allelopathy_score: float` (-1.0 = stark hemmend, 0 = neutral, 1.0 = fördernd) — generelle allelopathische Tendenz der Art. Hinweis: Allelopathische Wirkungen sind stark partnerabhängig (z.B. *Juglans nigra* hemmt *Solanum lycopersicum*, aber kaum *Phaseolus vulgaris*). Die paarspezifischen `compatible_with`/`incompatible_with`-Edges sind die autoritativen Daten; dieser Score dient nur als Erstindikator.
    - `toxicity: Optional[ToxicityInfo]` — Embedded-Objekt, siehe ToxicityInfo-Definition (U-001)
    - `air_purification_score: Optional[float]` (0.0–1.0; basiert auf NASA Clean Air Study / Wolverton 1989. 0.0 = keine nachgewiesene Wirkung, 1.0 = stark luftreinigend. Caveat: Bei realistischen Pflanzendichten in Wohnräumen vernachlässigbar — Cummings & Waring 2020.)
    - `removes_compounds: list[str]` (Schadstoffe die die Art nachweislich filtert, z.B. `["formaldehyde", "benzene", "trichloroethylene", "xylene", "toluene", "ammonia"]`)
    - `allergen_info: Optional[AllergenInfo]` — Embedded-Objekt mit Pollen-, Kontakt- und VOC-Allergenrisiko (siehe AllergenInfo-Definition)
    - `propagation_methods: list[str]` (Unterstützte Vermehrungsmethoden: `'seed'`, `'cutting_stem'`, `'cutting_leaf'`, `'division'`, `'offset'`, `'layering'`, `'grafting'`, `'spore'`)
    - `propagation_difficulty: Optional[Literal['easy', 'moderate', 'difficult']]` (Schwierigkeit für Einsteiger — wird im Beginner-Modus REQ-021 angezeigt)
    - `propagation_months: list[int]` (Empfohlene Monate (1–12) für die *vegetative* Vermehrung — Teilung, Steckling, Offset; Aussaat-Zeitpunkte separat über die Aussaatfelder)
    - `propagation_notes: Optional[str]` (Freitext-Hinweise zur Vermehrung — Besonderheiten und worauf der Nutzer achten muss)
    <!-- Quelle: Outdoor-Garden-Planner Review G-001, G-006 -->
    # Freiland-/Gartenplanung (Quelle: Outdoor-Garden-Planner Review G-001)
    - `frost_sensitivity: Optional[Literal['very_hardy', 'hardy', 'moderate', 'sensitive']]` (Enum `FrostTolerance`: very_hardy = übersteht strengen Frost, hardy = übersteht Frost, moderate = leichter Frost ok, sensitive = frostfrei halten). Die Winterhärte-Ampel (REQ-039 §3, REQ-022) rechnet in der dreistufigen Ampel-Sprache `hardy`/`half_hardy`/`tender`; die Abbildung ist fest: `very_hardy` + `hardy` → `hardy`, `moderate` → `half_hardy`, `sensitive` → `tender` (`map_frost_sensitivity`, #2183). Gespeichert wird immer der `FrostTolerance`-Wert.
    - `hardiness_detail: Optional[str]` (z.B. "Winterhart bis -15°C, Wurzelschutz empfohlen")
    <!-- Quelle: REQ-055 O-05 -->
    - `regulatory_class: Optional[Literal['cannabis']]` (Regulierungsklasse mit Außenwirkung; `None` = unreguliert; sperrt per Default öffentliche Profile und Social-Veröffentlichung, REQ-055 PS-PRI-040)
    - `sowing_indoor_weeks_before_last_frost: Optional[int]` (Voranzucht: Wochen vor letztem Frost, z.B. 8 für Tomaten)
    - `sowing_outdoor_after_last_frost_days: Optional[int]` (Direktsaat: Tage nach letztem Frost, z.B. 0 für Erbsen, 14 für Bohnen)
    - `direct_sow_months: Optional[list[int]]` (Monate für Direktsaat, z.B. [3,4,5] für Möhren)
    - `harvest_months: Optional[list[int]]` (Erntemonate, z.B. [7,8,9] für Tomaten)
    - ~~`nutrient_demand_level: Optional[Literal['heavy_feeder', 'medium_feeder', 'light_feeder', 'nitrogen_fixer']]`~~ — **abgelöst durch Migration M6** (REQ-053 §16.3 GP-FR-138/139, v4.11): `nitrogen_fixer` ist **keine** Zehrerstufe — eine Erbse ist Schwachzehrer *und* N-Fixierer (K-001). Das Feld bleibt im Modell (`NutrientDemandLevel`) lesbar, damit alte Bestände starten; außer M6 liest es kein Code mehr (E-17 Variante A, v4.13). Neue Daten pflegen die drei Felder darunter.
    <!-- Quelle: REQ-053 §16.3 GP-FR-138, 2026-10-15 -->
    - `nutrient_demand: Optional[NutrientDemand]` = `heavy_feeder | medium_feeder | light_feeder` (Zehrerstufe für die Fruchtfolge. **Pflicht bei Nutzpflanzen** (`traits` enthält `edible` oder Art ist im Steckbrief als Nutzpflanze geführt) — im JSON-Schema `plant_info.schema.yaml` nullable (Bestandsseeds ohne Wert müssen validieren), die Pflicht setzt der `seed-data-validator` durch (Warnung bis zur Anreicherung REQ-053 WP 0.5b, danach Fehler), im Modell `Optional`, weil Bestandsdaten ohne belegte Quelle `null` bleiben (E-10). Dasselbe Enum wie `BotanicalFamily.typical_nutrient_demand` und `CropRotationPlan.nutrient_demand` (REQ-002). Fallback-Kaskade für die Rotationslogik: `Species.nutrient_demand` → `BotanicalFamily.typical_nutrient_demand` → Hinweis „unbekannt".)
    - `nutrient_demand_source: Optional[str]`, `nutrient_demand_confidence: Optional[Literal['high', 'medium', 'low']]` (Quelle und Belastbarkeit je Wert — H-004/E-10: Werte ohne Quelle werden nicht gesetzt; der Steckbrief nennt die Quelle, `plant-info-to-seed-yaml` überträgt sie.)
    - `nitrogen_fixing: Optional[bool] = None` (**neu** an der Art; an `BotanicalFamily` vorhanden. `null` = nicht belegt (E-10: `false` ist eine Behauptung, kein Platzhalter); die Rotationslogik fällt beim Lesen auf `BotanicalFamily.nitrogen_fixing` zurück, das Stammdatum selbst leitet nichts ab. Orthogonal zur Zehrerstufe: liefert die N-Gutschrift einer Leguminosen-Vorfrucht in der Rotationslogik (REQ-053 GP-FR-131/133). Validierung wie bei der Familie: `nitrogen_fixing = true` + `nutrient_demand = heavy_feeder` ist ungültig. Default aus `BotanicalFamily.nitrogen_fixing`, wenn die Art keinen eigenen Wert trägt.)
    - `rotation_pause_years: Optional[int]` (0–8; **Override** des Familien-Defaults `BotanicalFamily.rotation_pause_years` für Arten, die von ihrer Familie abweichen — z. B. Erdbeere 4 Jahre wegen Verticillium bei Rosaceae-Default 2. Fallback-Kette im Beet-Validator (REQ-053 GP-FR-131): Art → Familie → `rotation_window_years` (Obergrenze 8, K-004). Nur mit Quelle, sonst `null`.)
    - `green_manure_suitable: bool = False` (Eignung als Gründüngung — z.B. Phacelia, Senf, Lupine. Ein `PlantingRun` mit `plan_role = green_manure` (REQ-013) verlangt `green_manure_suitable = true` an der Art — REQ-053 GP-FR-138. **`PlanRole` selbst (`main_crop | green_manure | fallow`) steht nie an Spezies oder Familie**, nur am Durchlauf und am Rotationsplan.)
    <!-- /Quelle: REQ-053 §16.3 GP-FR-138 -->
    <!-- Quelle: REQ-053 GP-FR-061 (O-11, W-001), 2026-10-15 -->
    - `row_spacing_cm: Optional[str]` (**neu**; **Range-String** wie `spacing_cm` — Einzelwert `"80"` oder Bereich `"60--80"`, Schema `_defs.schema.yaml#/$defs/distance_cm_string`; numerisch geparst: unterer Wert; Wertebereich 5–1 500 cm prüft der `seed-data-validator`, nicht das Pattern. Empfohlener **Reihenabstand** für die Layout-Vorbelegung im Bepflanzen-Dialog (REQ-053 §11.2, GP-FR-060/061). Ergänzt die **vorhandenen** Schemafelder `spacing_cm` (Pflanzabstand in der Reihe, Range-String, numerisch geparst: unterer Wert), `mature_height_cm`, `mature_width_cm`, `support_required`, `sowing_depth_cm`, `recommended_container_volume_l`, `min_container_depth_cm` (`species.schema.yaml:150–174, 347`) — **kein** `spacing_cm_default`-Duplikat. Steckbrief-Abschnitt „Pflanzabstand und Reihenabstand"; `seed-data-validator` prüft den Bereich. Fehlt eine belastbare Quelle, bleibt der Wert `null` (E-10) — der Dialog nimmt dann „zuletzt verwendet" (F-11), nie einen stillen Default.)
    <!-- /Quelle: REQ-053 GP-FR-061 -->
    - `pruning_months: Optional[list[int]]` (Empfohlene Schnittmonate, z.B. [2,3] für Kernobst)
    - `pruning_type: Optional[Literal['winter_pruning', 'summer_pruning', 'after_harvest', 'spring_pruning', 'none']]`
    - `bloom_months: Optional[list[int]]` (Blütemonate — für Blühkalender und Bestäuber-Planung)
    <!-- /Quelle: G-001, G-006 -->
    <!-- Quelle: Agrarbiologie-Review AB-004, 2026-03 -->
    - `traits: Optional[list[str]]` (Tags auf Species-Ebene, z.B. `['ornamental']`. Analog zu Cultivar.traits, aber für art-übergreifende Eigenschaften. Gültige Werte: `'ornamental'`, `'edible'`, `'medicinal'`, `'fragrant'`, `'bee_friendly'`, `'native'`. Validierung identisch zu Cultivar.traits-Validator.)
    <!-- Quelle: Plant-Profile Environmental Research 2026-06 -->
    # Umgebungs-Physiologie / Standortqualität (Quelle: spec/analysis/plant-profile-completeness-research.md)
    - `light_compensation_point_ppfd_min: Optional[int]` (LCP-Untergrenze in µmol/m²/s — Lichtintensität, bei der die Netto-Photosynthese null ist. Treibt den Standort-Eignungscheck: verfügbares Licht muss LCP unter Sommer-Worst-Case mit ~20 % Puffer über 12 h übersteigen, sonst Warnung „Platz zu dunkel". Akklimatisationsplastisch → als Range modellieren, kein Einzelwert. Indoor-Bereich generell 10–15.)
    - `light_compensation_point_ppfd_max: Optional[int]` (LCP-Obergrenze, sonnenadaptiert — z.B. *Ficus benjamina* ~6 schatten- bis ~17 sonnenadaptiert.)
    - `shade_tolerance: Optional[Literal['deep_shade', 'shade', 'partial_shade', 'full_sun']]` (**Toleranz**, nicht Anspruch — Semantik festgeschrieben 2026-10-15 (REQ-053 O-16/E-05, v4.11): „verträgt Schatten **bis** Stufe X" — die schattigste Stufe, bei der die Art noch brauchbar wächst. `full_sun` bedeutet hier „verträgt **keinen** Schatten", `deep_shade` „verträgt sogar Tiefschatten". Ergänzt LCP qualitativ. Der **Anspruch** steht in `light_requirement` (nächste Zeile); beide Felder sind unabhängig zu pflegen, weil Toleranz ≠ Optimum (Salat: Anspruch `full_sun`, Toleranz `partial_shade`).)
    <!-- Quelle: REQ-053 GP-FR-160 / O-16 / E-05, 2026-10-15 -->
    - `light_requirement: Optional[Literal['full_sun', 'partial_shade', 'shade']]` (**neu, Lichtanspruch** — die Stufe, die die Art für vollen Ertrag/Habitus **braucht**. Grundlage der Eignungs-Ampel `site_fit` im Bepflanzen-Dialog (REQ-053 GP-FR-160, `site_fit_calculator.compute(sun_exposure, light_requirement, shade_tolerance) → ok | marginal | poor | unknown`, Python + TS-Port gegen gemeinsame Testvektoren). Mapping — verbindlich in REQ-053 GP-FR-160, hier referenziert: Stufenfolge `full_sun > partial_shade > shade > deep_shade`; `ok`, wenn `Location.sun_exposure` genau der Anspruchsstufe entspricht; **schattiger:** `marginal`, wenn das Beet genau eine Stufe schattiger ist **und** `shade_tolerance` diese Stufe deckt; ebenfalls `marginal` mit Begründung „Toleranz unbekannt", wenn das Beet genau eine Stufe schattiger ist und `shade_tolerance = null` (nicht belegt) — kein stiller `poor`; `poor`, wenn zwei oder mehr Stufen schattiger oder die belegte Toleranz die Stufe nicht deckt; **sonniger** (Verbrennung, Trockenstress): `marginal` bei genau einer Stufe, `poor` ab zwei Stufen; `unknown`, wenn eine Seite fehlt (kein Hinweis). Testvektoren GP-ACC-053. Nicht blockierend. Steckbrief-Abschnitt „Lichtbedarf", `seed-data-validator` prüft das Enum. Nur mit Quelle, sonst `null` (E-10).)
    <!-- /Quelle: REQ-053 GP-FR-160 -->
    - `photosynthesis_type: Optional[Literal['c3', 'c4', 'cam']]` (Photosynthese-Typ als WUE-/Transpirations-**Modifikator** für VPD-/Bewässerungslogik — NICHT als alleiniger Trockenheits-/Klima-Prädiktor verwenden (adversarial widerlegt). `cam` = invertierte Stomata-/VPD-Logik (nächtliche Öffnung), relevant für Sukkulenten/Orchideen.)
    - `effective_root_depth_cm: Optional[int]` (Typische effektive Wurzeltiefe für Bewässerungstiefe/Crop-Steering. Umweltabhängig-plastisch: Infiltration von oben + Grundwasser von unten; im Kübel durch Topfvolumen begrenzt. Richtwert, kein fixer Artkonstantwert.)
    - `waterlogging_tolerance: Optional[Literal['sensitive', 'moderate', 'tolerant']]` (Staunässe-/Sauerstoffmangel-Toleranz der Wurzelzone — steuert Drainage-Empfehlung und Gießobergrenze. `sensitive` = wurzelfäulegefährdet bei Staunässe.)
    - `salt_tolerance_class: Optional[Literal['sensitive', 'moderately_sensitive', 'moderately_tolerant', 'tolerant']]` (Qualitative Salztoleranz-Klasse nach Maas-Hoffman, S/MS/MT/T.)
    - `salt_tolerance_ece_threshold_ds_m: Optional[float]` (Schwellen-ECe in dS/m (= mS/cm), ab der der Ertrag sinkt (Maas-Hoffman-Parameter `a`). Art-individuelle EC-Grenze, ergänzt den phasenbezogenen Ziel-EC. Relevant für Leitungswasser-Härte und Düngesalz-Akkumulation in Kübel/Hydro/Coco.)
    - `salt_tolerance_slope_pct: Optional[float]` (Ertragsverlust in %/dS/m oberhalb der Schwelle (Maas-Hoffman-Parameter `b`); Modell `Yr = 100 − b(ECe − a)`.)
    - `soil_ph_preference: Optional[PhRange]` (Art-spezifischer pH-Vorzugsbereich (min_ph, max_ph) — optionaler Override des `BotanicalFamily.soil_ph_preference`-Defaults für Arten, die von der Familie abweichen, z.B. Heidelbeere/Rhododendron sauer 4.5–5.5. Gated die pH-abhängige Mikronährstoff-Verfügbarkeit (REQ-004).)
    <!-- /Quelle: Plant-Profile Environmental Research 2026-06 -->

- **`:Cultivar`** - Sorte/Zuchtform
  - Properties:
    <!-- Quelle: Stammdaten-Scoping v4.0 -->
    - `origin: Literal['system', 'enrichment', 'import', 'tenant']` (Default: `'system'`) — Identisch zu Species.origin.
    - `tenant_key: Optional[str]` (Default: `null`) — Identisch zu Species.tenant_key.
    <!-- /Quelle: Stammdaten-Scoping v4.0 -->
    <!-- Quelle: ADR-002 / W-006 -->
    - `revision: int` (Default: `1`) — Optimistic-Locking-Token, identisch zu Species.revision.
    - `promoted_at: Optional[datetime]`, `promoted_from_tenant: Optional[str]` — Identisch zu Species; Cultivars werden nicht automatisch mit der Species mitpromoted (Workshop-Entscheidung 2026-04-27, Frage 2), sondern separat einzeln durch KA-Admin.
    <!-- /Quelle: ADR-002 / W-006 -->
    - `name: str` (z.B. "San Marzano")
    - `breeder: str`
    - `breeding_year: int`
    - `traits: list[str]` (z.B. ["disease_resistant", "high_yield", "compact"])
    - `patent_status: str`
    <!-- Quelle: Cannabis Indoor Grower Review G-009 -->
    - `photoperiod_type: Optional[Literal['photoperiodic', 'autoflower', 'day_neutral']]` — Lichtreaktion auf Cultivar-Ebene (überschreibt Species-Level `PhotoperiodType` wenn gesetzt):
      - `photoperiodic`: Blüte wird durch Lichtperiodenwechsel ausgelöst (z.B. 12/12 bei Cannabis). Standard für die meisten Cannabis-Sorten.
      - `autoflower`: Blüte nach Alter (unabhängig von Lichtperiode), typisch bei Cannabis-ruderalis-Hybriden. Durchgehend 20/4 oder 18/6 Licht, kürzerer Gesamtzyklus (60–90 Tage), keine Topping-Empfehlung.
      - `day_neutral`: Tagneutrale Pflanzen (z.B. bestimmte Erdbeersorten, immertragende Sorten). Blüte unabhängig von Tageslänge.
    - `autoflower_days_to_flower: Optional[int]` — Nur bei `photoperiod_type='autoflower'`: Tage nach Keimung bis zum automatischen Blüte-Eintritt (typisch 21–30 Tage)
    - `autoflower_total_cycle_days: Optional[int]` — Nur bei `photoperiod_type='autoflower'`: Erwartete Gesamtdauer Keimung bis Ernte (typisch 60–90 Tage)
    <!-- /Quelle: G-009 -->
    <!-- Quelle: Outdoor-Garden-Planner Review G-001, G-006 -->
    # Obstbau & Dauerkulturen (Quelle: Outdoor-Garden-Planner Review G-006)
    - `rootstock: Optional[str]` (Unterlage bei Obstbäumen, z.B. "M9" für Zwergwuchs, "M26" für Halbstamm)
    - `requires_pollinator: Optional[bool]` (Benötigt Befruchtersorte — z.B. true für die meisten Apfelsorten)
    - `pollinator_group: Optional[str]` (Befruchtungsgruppe, z.B. "3" — kompatible Gruppen: n-1, n, n+1)
    - `compatible_pollinators: Optional[list[str]]` (Empfohlene Befruchtersorten, z.B. ["Goldparmäne", "James Grieve"])
    - `years_to_first_harvest: Optional[int]` (Jahre bis Erstertrag, z.B. 3-5 bei Apfel auf M9)
    - `biennial_bearing: Optional[bool]` (Alternanz — Tendenz zu Ertragsschwankungen jedes 2. Jahr)
    - `berry_type: Optional[Literal['summer_bearing', 'autumn_bearing', 'everbearing']]` (Himbeeren: Sommer- vs. Herbsthimbeere — unterschiedliche Schnittregeln!)
    - `max_stand_years: Optional[int]` (Maximale Standzeit, z.B. 3-4 für Erdbeeren, dann neu pflanzen)
    - `seed_type: Optional[Literal['open_pollinated', 'f1_hybrid', 'f2', 'landrace', 'clone']]` (samenfest vs. F1-Hybrid — relevant für eigene Saatgutgewinnung)
    <!-- /Quelle: G-001, G-006 -->

- **`:LifecycleConfig`** - Lebenszyklus-Konfiguration
  - Properties:
    - `cycle_type: Literal['annual', 'biennial', 'perennial']`
    - `typical_lifespan_years: Optional[int]`
    - `dormancy_required: bool`
    - `vernalization_required: bool` (Kälteperiode für Blüteninduktion)
    - `vernalization_min_days: Optional[int]`
    - `photoperiod_type: Literal['short_day', 'long_day', 'day_neutral', 'unspecified'] = 'unspecified'` (#2857: `unspecified` = keine Quelle stuft die Art ein; `day_neutral` ist eine Aussage — „blüht unabhängig von der Tageslänge“ — und wird nur aus einer Quelle oder von einer Person gesetzt)
    - `critical_day_length_hours: Optional[float]`
    <!-- Spec-Audit 2026-07-02 A1/A2 + D6: Lebenszyklus-Felder umgesetzt (datenmodell-pflanzeneigenschaften-plan.md WP-3/WP-4). -->
    - `cultivation_cycle_type: Optional[CycleType]` (Kultur-Praxis-Lebensdauer; überschreibt die **botanische** `cycle_type` für Überwinterungs- und Saison-Ende-Hinweise. Beispiel: Tomate botanisch `perennial`, in Kultur `annual`. Abgeleitetes Read-Flag `grown_as_annual = cultivation_cycle_type == 'annual' and cycle_type != 'annual'`. `null` = Kultur folgt der botanischen `cycle_type`.)
    - `flowering_strategy: Optional[FloweringStrategy]` (Reproduktions-Achse `monocarpic`/`polycarpic`, orthogonal zu `cycle_type`. `monocarpic` = „blüht einmal, stirbt danach" (Agave, viele Bambusse; **alle Bienniale sind monokarp**) auch bei mehrjährigem Wuchs → erzwingt eine terminale Nach-Blüte-Transition, siehe REQ-003 §Monokarp-Terminal (D6). `polycarpic` = blüht wiederholt über mehrere Saisons. `null` = unspezifiziert.)
    <!-- Spec-Audit 2026-07-19 #611 WS1: growth_determinacy in Schema/Model/Seed vorhanden, aber bislang nicht in REQ-001 geführt (not-carried-through-Spec-Gap). Hier nachgezogen. -->
    - `growth_determinacy: Optional[GrowthDeterminacy]` (Wuchs-Determiniertheit `determinate`/`indeterminate`/`semi_determinate`, orthogonal zu Lebensdauer und Blühstrategie. `indeterminate` = Pflanze verbleibt in einer stabilen produktiven Phase (`fruiting`/`flowering_fruit`, wiederkehrend) mit gleichzeitigem Veg-/Blüh-/Frucht-Wachstum (`harvest_pattern='continuous'`); `determinate` = lineare Sequenz bis zur Terminalphase. `null` = wie `determinate` behandelt. Steuert REQ-003 §E4 (Indeterminate/gleichzeitige Phasen).)

<!-- Spec-Audit 2026-07-19 #611 WS1 (Audit #576/#586 → #616): die drei Lebenszyklus-Achsen sind Pflicht-Inputs der Sequenz-Resolution, nicht optionale Metadaten. -->
    - **Lifecycle-Resolution-Pflichtfelder:** `cultivation_cycle_type`, `flowering_strategy` und `growth_determinacy` sind zwar am Datentyp `Optional` (schemalos, kein Backfill-Zwang für Bestandsdaten), gelten aber als **verbindliche Resolution-Inputs je Species**: Sie speisen den attributgetriebenen Phase-Sequence-Resolver (REQ-003 §D14, Präzedenz `flowering_strategy → photosynthesis_type → photoperiod_type → growth_habit → cycle_type`), die Zyklus-Kaskade `resolve_effective_cycle` (REQ-003 v2.13) und die Überwinterungs-Kopplung (REQ-047). Fehlt eine dieser Achsen, fällt die Art auf das strukturell falsche `indoor_default`-Blankett zurück — genau der von Audit #586 aufgedeckte „specified-but-not-carried-through"-Defekt. Der Steckbrief (`spec/knowledge/plants/*.md`) ist die Quelle der Wahrheit; die Master-Data-Pflege füllt diese Achsen für jede kultivierbare Art. Die Anlage-/Pflegemaske (REQ-001 Capture-UI) exponiert sie als strukturierte Auswahlfelder (Enum-Dropdowns), nicht als Freitext (vgl. #610).

- **`:GrowthPhase`** - Wachstumsphase
  - Properties:
    - `name: str` (z.B. "Keimung", "Vegetatives Wachstum", "Blüte", "Fruchtbildung")
    - `typical_duration_days: int`
    - `temperature_optimum_c: float`
    - `temperature_tolerance_range: tuple[float, float]`
    - `light_requirements_ppfd: int` (Photosynthetic Photon Flux Density)
    - `critical_for_yield: bool`

- **`:BotanicalFamily`** - Pflanzenfamilie
  - Properties:
    - `name: str` (z.B. "Brassicaceae", "Fabaceae") — muss auf "-aceae" enden
    - `common_name_de: str` (Deutscher Anzeigename, z.B. "Nachtschattengewächse")
    - `common_name_en: str` (Englischer Anzeigename, z.B. "Nightshade family")
    - `order: Optional[str]` (Taxonomische Ordnung, z.B. "Solanales") — muss auf "-ales" enden, wenn angegeben
    - `description: str` (Botanische Kurzbeschreibung)
    - `typical_nutrient_demand: NutrientDemand` = `Literal['heavy_feeder', 'medium_feeder', 'light_feeder']` (bis v4.10 `light`/`medium`/`heavy`; Migration M6 bildet `light → light_feeder`, `medium → medium_feeder`, `heavy → heavy_feeder` ab — REQ-053 GP-FR-139. Dasselbe Enum wie `Species.nutrient_demand`; Familien-Default für Arten ohne eigenen Wert.)
    - `nitrogen_fixing: bool` (default: false) — Stickstofffixierung (z.B. Fabaceae=true). Validierung: `nitrogen_fixing=true` + `typical_nutrient_demand='heavy_feeder'` ist ungültig (N-Fixierer sind Schwach-/Mittelzehrer). Familien-Default für `Species.nitrogen_fixing`.
    <!-- Quelle: REQ-053 GP-FR-131 (K-004), 2026-10-15 -->
    - `rotation_pause_years: Optional[int]` (0–8; **Anbaupause** in Jahren, nach der dieselbe Familie wieder auf dasselbe Beet darf — Default je Familie, geprüft O-17 (2026-10-15): Brassicaceae 4 (Kohlhernie), Solanaceae 4, Apiaceae 4, Amaryllidaceae 4, Cucurbitaceae 4, Asteraceae 3, Amaranthaceae 3, Fabaceae 6 (Erbsenmüdigkeit; Art-Override *Phaseolus vulgaris* 4), Poaceae `null`. Die Beet-Fruchtfolge (REQ-053 GP-FR-131) liest `Species.rotation_pause_years` → diese Familie → `rotation_window_years` (Obergrenze 8). `rotation_category` bleibt die qualitative Einordnung. Werte nur mit Quelle (E-10), sonst `null` — Quellen je Wert in `spec/analysis/agrobiology-thresholds-req-053.md` (REQ-053 O-17).)
    <!-- /Quelle: REQ-053 GP-FR-131 -->
    - `typical_root_depth: RootDepth` (Enum: SHALLOW / MEDIUM / DEEP)
    - `soil_ph_preference: Optional[PhRange]` (Embedded: min_ph, max_ph)
    - `frost_tolerance: FrostTolerance` (Enum: SENSITIVE / MODERATE / HARDY / VERY_HARDY)
    - `typical_growth_forms: list[GrowthHabit]` (Reuse bestehendes Enum)
    - `common_pests: list[str]`
    - `common_diseases: list[str]` (Pilz-/Bakterienkrankheiten, z.B. ["Mehltau", "Kraut- und Braunfäule"])
    - `pollination_type: list[PollinationType]` (Enum: INSECT / WIND / SELF)
    - `rotation_category: str` (Für Fruchtfolge)

<!-- Quelle: Stammdaten-Scoping v4.0 -->
### Tenant-Overlay Collections:

- **`:TenantSpeciesConfig`** — Tenant-spezifische Anpassungen auf globale Species
  - Collection: `tenant_species_config`
  - Properties:
    - `tenant_key: str` (Pflicht — Referenz auf `tenants._key`)
    - `species_key: str` (Pflicht — Referenz auf `species._key`)
    - `custom_notes: Optional[str]` (Freitext-Notizen, z.B. "Unsere Hausorte bevorzugen Halbschatten")
    - `custom_phase_durations: Optional[dict[str, int]]` (Überschriebene Phasendauern in Tagen, z.B. `{"vegetative": 45, "flowering": 60}`)
    - `preferred_cultivars: Optional[list[str]]` (Bevorzugte Cultivar-Keys für diesen Tenant, z.B. `["cultivar/san-marzano"]`)
    - `default_nutrient_plan_key: Optional[str]` (Standard-Nährstoffplan für diese Species im Tenant)
    - `tags: list[str]` (Tenant-eigene Tags, z.B. `["Hauptkultur", "Gewächshaus"]`)
    - `hidden: bool` (Default: `false`) — Tenant kann eine zugewiesene Species ausblenden, ohne die `tenant_has_access`-Kante zu entfernen
    - `created_at: datetime`
    - `updated_at: datetime`
  - Indizes:
    - PERSISTENT INDEX on `[tenant_key, species_key]` UNIQUE
    - PERSISTENT INDEX on `[tenant_key]`
  - Composite Key: `{tenant_key}__{species_key}` (deterministisch)

- **`:TenantCultivarConfig`** — Tenant-spezifische Anpassungen auf globale Cultivars
  - Collection: `tenant_cultivar_config`
  - Properties:
    - `tenant_key: str` (Pflicht)
    - `cultivar_key: str` (Pflicht — Referenz auf `cultivars._key`)
    - `custom_notes: Optional[str]` (z.B. "Saatgut von Dreschflegel, keimt langsam")
    - `custom_sowing_dates: Optional[dict[str, str]]` (z.B. `{"indoor_start": "02-15", "outdoor_start": "05-15"}`)
    - `expected_yield_per_plant_g: Optional[float]` (Erwarteter Ertrag in Gramm pro Pflanze)
    - `tags: list[str]` (z.B. `["Bewährt", "Eigenanbau"]`)
    - `created_at: datetime`
    - `updated_at: datetime`
  - Indizes:
    - PERSISTENT INDEX on `[tenant_key, cultivar_key]` UNIQUE
    - PERSISTENT INDEX on `[tenant_key]`
  - Composite Key: `{tenant_key}__{cultivar_key}` (deterministisch)

**Merge-Logik:**

Beim Abrufen von Stammdaten im Tenant-Kontext werden Overlay-Felder über die globalen Felder gelegt. Nur explizit gesetzte Felder (nicht `null`) im Overlay überschreiben den globalen Wert:

```python
def merge_species_with_overlay(
    species: Species, overlay: TenantSpeciesConfig | None
) -> MergedSpecies:
    """Merged globale Species mit Tenant-Overlay.
    Overlay-Felder überschreiben nur wenn explizit gesetzt (nicht None)."""
    if overlay is None:
        return MergedSpecies(**species.model_dump(), has_overlay=False)

    merged = species.model_dump()
    overlay_data = overlay.model_dump(exclude={"tenant_key", "species_key", "created_at", "updated_at"})
    for key, value in overlay_data.items():
        if value is not None:
            merged[key] = value
    return MergedSpecies(**merged, has_overlay=True)
```
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

### Edges (ArangoDB Edge Collections):

<!-- Quelle: Stammdaten-Scoping v4.0 -->
**Stammdaten-Sichtbarkeit:**
- **`tenant_has_access`**: `Species → Tenant` (Sichtbarkeitszuweisung)
  - Collection: `tenant_has_access` (Edge Collection)
  - Richtung: `(Species)-[:tenant_has_access]->(Tenant)` = "Tenant hat Zugriff auf diese Species"
  - Properties:
    - `assigned_at: datetime` (Zeitpunkt der Zuweisung)
    - `assigned_by: Optional[str]` (user_key des zuweisenden KA-Admins, `null` bei Auto-Assign)
  - **Cultivar-Zuweisung ist transitiv:** Wenn ein Tenant Zugriff auf eine Species hat, hat er automatisch Zugriff auf alle Cultivars dieser Species (über `has_cultivar`-Kante). Es gibt keine separate `tenant_has_access`-Kante auf Cultivar-Ebene.
  - **BotanicalFamily bleibt ungefiltert:** Familien sind rein taxonomische Referenzdaten und werden nicht per Tenant eingeschränkt.
  - Indizes:
    - PERSISTENT INDEX on `[_to]` (Lookup: alle Species eines Tenants)
    - PERSISTENT INDEX on `[_from]` (Lookup: alle Tenants einer Species)
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

**Spezies-Kanten:**
- **`belongs_to_family`**: `Species → BotanicalFamily`
- **`has_cultivar`**: `Species → Cultivar`
- **`has_lifecycle`**: `Species → LifecycleConfig`
  - Properties: (keine)
- **`consists_of`**: `LifecycleConfig → GrowthPhase`
  - Properties: `sequence: int`
- **`compatible_with`**: `Species → Species` (Mischkultur) — siehe **REQ-028** für vollständige Edge-Definition, Effekt-Typen und Seed-Daten
- **`incompatible_with`**: `Species → Species` (Allelopathie) — siehe **REQ-028**

**Familien-Kanten:**
- **`rotation_after`**: `BotanicalFamily → BotanicalFamily` (gerichtet)
  - Richtung: `(A)-[:rotation_after]->(B)` = "A ist guter Nachfolger NACH B"
  - Properties:
    - `benefit_score: float` (0.0–1.0)
    - `benefit_reason: str` (z.B. "nitrogen_fixation", "soil_structure", "biofumigation", "pest_break")
- **`shares_pest_risk`**: `BotanicalFamily ↔ BotanicalFamily` (bidirektional)
  - Properties:
    - `shared_pests: list[str]` (gemeinsame Schädlinge)
    - `shared_diseases: list[str]` (gemeinsame Krankheiten)
    - `risk_level: Literal['low', 'medium', 'high']`
- **`family_compatible_with`**: `BotanicalFamily ↔ BotanicalFamily` (bidirektional)
  - Properties:
    - `benefit_type: str` (z.B. "nitrogen_fixation", "pest_deterrent", "pollinator_attraction")
    - `compatibility_score: float` (0.0–1.0)
    - `notes: str`
- **`family_incompatible_with`**: `BotanicalFamily ↔ BotanicalFamily` (bidirektional)
  - Properties:
    - `reason: str`
    - `severity: Literal['mild', 'moderate', 'severe']`

### AQL-Beispielqueries (ArangoDB 3.11+):

**1. Familie mit allen Beziehungen laden (Graph-Traversal):**
```aql
LET family = DOCUMENT("botanical_families", @family_key)

LET rotation_targets = (
    FOR v, e IN 1..1 OUTBOUND family rotation_after
    RETURN { family: v.name, benefit_score: e.benefit_score, benefit_reason: e.benefit_reason }
)

LET pest_risks = (
    FOR v, e IN 1..1 ANY family shares_pest_risk
    RETURN { family: v.name, shared_pests: e.shared_pests, shared_diseases: e.shared_diseases, risk_level: e.risk_level }
)

LET compatible = (
    FOR v, e IN 1..1 ANY family family_compatible_with
    RETURN { family: v.name, benefit_type: e.benefit_type, score: e.compatibility_score }
)

LET incompatible = (
    FOR v, e IN 1..1 ANY family family_incompatible_with
    RETURN { family: v.name, reason: e.reason, severity: e.severity }
)

RETURN MERGE(family, {
    rotation_targets,
    pest_risks,
    compatible_families: compatible,
    incompatible_families: incompatible
})
```

**2. Erweiterte Fruchtfolge-Validierung (mit Pest-Risiko):**

Hinweis: Fruchtfolge-Warnungen werden nur bei Outdoor-/Boden-basierten Standorten erzeugt. Bei Indoor-Hydroponik (Substrattyp `none`, `clay_pebbles`, `rockwool_slab`) und Zimmerpflanzen ist Fruchtfolge nicht anwendbar — das Substrat wird zwischen Zyklen gewechselt oder sterilisiert (siehe REQ-019). Die Validierung wird übersprungen wenn `site.type == 'indoor'` UND `substrate.type NOT IN ['soil', 'living_soil', 'coco']`.

```aql
// Guard: Fruchtfolge nur für bodenbasierte Standorte relevant
LET slot_substrate = FIRST(
    FOR sub IN 1..1 OUTBOUND DOCUMENT('slots', @slot_key) GRAPH 'kamerplanter_graph'
        OPTIONS { edgeCollections: ['filled_with'] }
        RETURN sub.type
)
LET slot_site = FIRST(
    FOR site IN sites FILTER site._key == @site_key RETURN site
)

// Überspringe Validierung bei Indoor-Hydroponik und Zimmerpflanzen
FILTER slot_site.type IN ['outdoor', 'greenhouse']
    OR slot_substrate IN ['soil', 'living_soil', 'coco']

LET current_species = FIRST(FOR s IN species FILTER s.scientific_name == @planned_species RETURN s)
LET previous_species = FIRST(FOR s IN species FILTER s.scientific_name == @last_species RETURN s)

LET f1 = FIRST(FOR v IN 1..1 OUTBOUND current_species belongs_to_family RETURN v)
LET f2 = FIRST(FOR v IN 1..1 OUTBOUND previous_species belongs_to_family RETURN v)

LET same_family = f1._id == f2._id

LET rotation_edge = FIRST(
    FOR v, e IN 1..1 OUTBOUND f2 rotation_after
    FILTER v._id == f1._id
    RETURN e
)

LET pest_risk = FIRST(
    FOR v, e IN 1..1 ANY f1 shares_pest_risk
    FILTER v._id == f2._id
    RETURN e
)

RETURN {
    status: same_family ? "CRITICAL" : (pest_risk.risk_level == "high" ? "WARNING" : (rotation_edge ? "OK" : "INFO")),
    message: same_family
        ? CONCAT("Gleiche Familie (", f1.name, ") — Mindestabstand 3 Jahre")
        : (pest_risk != null
            ? CONCAT("Gemeinsames Schädlingsrisiko: ", pest_risk.shared_pests, " (", pest_risk.risk_level, ")")
            : (rotation_edge != null
                ? CONCAT("Gute Nachfolge: ", rotation_edge.benefit_reason, " (Score: ", rotation_edge.benefit_score, ")")
                : "Keine spezifische Empfehlung")),
    nitrogen_benefit: f1.nitrogen_fixing ? "Stickstofffixierung: N-Düngung kann reduziert werden" : null,
    pest_risk: pest_risk,
    rotation_benefit: rotation_edge
}
```

**3. Familien-Level Mischkultur-Fallback:**

> Vollständige AQL-Abfragen für Companion-Empfehlungen und Run-Kompatibilitäts-Checks: siehe **REQ-028 §3.4**.

**4. Optimale Rotationssequenz-Empfehlung (3-Jahres-Plan):**
```aql
// Erstellt einen optimalen 3-Jahres-Rotationsplan basierend auf der aktuellen Familie
LET current_family = DOCUMENT("botanical_families", @current_family_key)

LET year1_options = (
    FOR v, e IN 1..1 OUTBOUND current_family rotation_after
    SORT e.benefit_score DESC
    RETURN { family: v, score: e.benefit_score, reason: e.benefit_reason }
)

LET best_year1 = FIRST(year1_options)

LET year2_options = best_year1 != null ? (
    FOR v, e IN 1..1 OUTBOUND best_year1.family rotation_after
    FILTER v._id != current_family._id  // Nicht zurück zur Ausgangsfamilie
    SORT e.benefit_score DESC
    RETURN { family: v, score: e.benefit_score, reason: e.benefit_reason }
) : []

RETURN {
    current: { name: current_family.name, common_name_de: current_family.common_name_de },
    year1: best_year1 != null ? { name: best_year1.family.name, common_name_de: best_year1.family.common_name_de, score: best_year1.score, reason: best_year1.reason } : null,
    year2: LENGTH(year2_options) > 0 ? { name: FIRST(year2_options).family.name, common_name_de: FIRST(year2_options).family.common_name_de, score: FIRST(year2_options).score, reason: FIRST(year2_options).reason } : null,
    alternatives_year1: SLICE(year1_options, 1, 3)
}

<!-- Quelle: Stammdaten-Scoping v4.0 -->
**5. Tenant-Scoped Species-Query (alle Species die ein Tenant sieht):**
```aql
// Zugewiesene globale Species (über tenant_has_access-Kante)
LET global_species = (
  FOR edge IN tenant_has_access
    FILTER edge._to == CONCAT("tenants/", @tenant_key)
    FILTER STARTS_WITH(edge._from, "species/")
    LET s = DOCUMENT(edge._from)
    FILTER s != null
    RETURN s
)

// Tenant-eigene Species (origin: 'tenant' oder 'import' mit tenant_key)
LET tenant_species = (
  FOR s IN species
    FILTER s.tenant_key == @tenant_key
    RETURN s
)

// Merge + Overlay anwenden
FOR s IN UNION(global_species, tenant_species)
  LET overlay = FIRST(
    FOR c IN tenant_species_config
      FILTER c.tenant_key == @tenant_key
      FILTER c.species_key == s._key
      FILTER c.hidden != true
      RETURN c
  )
  // Ausblenden wenn overlay.hidden == true
  FILTER overlay == null OR overlay.hidden != true
  RETURN MERGE(
    s,
    overlay != null
      ? UNSET(overlay, "_key", "_id", "_rev", "tenant_key", "species_key", "created_at", "updated_at", "hidden")
      : {},
    { has_overlay: overlay != null }
  )
```

**6. Cultivars einer Species im Tenant-Kontext (transitiv):**
```aql
// Alle Cultivars einer zugewiesenen Species — keine eigene tenant_has_access-Kante nötig
LET species_doc = DOCUMENT("species", @species_key)

// Globale Cultivars der Species
LET global_cultivars = (
  FOR c IN 1..1 OUTBOUND species_doc has_cultivar
    FILTER c.tenant_key == null
    RETURN c
)

// Tenant-eigene Cultivars der Species
LET tenant_cultivars = (
  FOR c IN 1..1 OUTBOUND species_doc has_cultivar
    FILTER c.tenant_key == @tenant_key
    RETURN c
)

// Merge + Overlay
FOR c IN UNION(global_cultivars, tenant_cultivars)
  LET overlay = FIRST(
    FOR cfg IN tenant_cultivar_config
      FILTER cfg.tenant_key == @tenant_key
      FILTER cfg.cultivar_key == c._key
      RETURN cfg
  )
  RETURN MERGE(
    c,
    overlay != null
      ? UNSET(overlay, "_key", "_id", "_rev", "tenant_key", "cultivar_key", "created_at", "updated_at")
      : {},
    { has_overlay: overlay != null }
  )
```

**7. Promotion: Tenant-Species → Global (KA-Admin):**

<!-- Quelle: ADR-002 / W-006 -->
**Atomare Promotion mit Optimistic Locking (ADR-002):**

Die Promotion läuft als **single-Transaktion** mit Optimistic Locking via `revision`-Feld. Parallele Modifikationen während der Promotion werden mit HTTP 409 erkannt und abgebrochen — der KA-Admin muss die aktuelle Version neu laden und retry.

```aql
// In einer ArangoDB-Transaktion (db.transaction):
// 1. Species lesen + Revision prüfen
LET current = DOCUMENT("species", @species_key)
FILTER current.revision == @expected_revision   // Optimistic Lock
// 2. Species in-place updaten + revision inkrementieren
UPDATE @species_key WITH {
  origin: "system",
  tenant_key: null,
  revision: current.revision + 1,
  promoted_at: DATE_ISO8601(DATE_NOW()),
  promoted_from_tenant: current.tenant_key,
  updated_at: DATE_ISO8601(DATE_NOW())
} IN species OPTIONS { keepNull: false }
// 3. Audit-Log-Eintrag in promotion_audit_log erstellen (siehe Node-Definition unten)
INSERT {
  species_key: @species_key,
  scientific_name: current.scientific_name,
  promoted_by: @platform_admin_user_key,
  promoted_at: DATE_ISO8601(DATE_NOW()),
  original_tenant_key: current.tenant_key,
  resource_type: "species",
} IN promotion_audit_log
// 4. tenant_has_access-Kanten für alle Tier-1+2-Tenants programmatisch im Service
//    (Broadcast außerhalb der Transaktion, idempotent via UPSERT)
```

Bei `revision`-Mismatch:

```json
HTTP/1.1 409 Conflict
{
  "error_code": "species.revision_mismatch",
  "message": "Species wurde während der Promotion modifiziert. Bitte neu laden und erneut versuchen.",
  "current_revision": 5,
  "expected_revision": 4
}
```

**Cultivar-Behandlung (Workshop-Entscheidung 2026-04-27, Frage 2):**

Cultivars der promoteten Species werden **NICHT automatisch mitpromoted**. Sie behalten ihren `origin='tenant'` und `tenant_key`. Begründung: Sortenrechte und Datenqualität sind oft tenant-spezifisch (z.B. selbst-gezüchtete F1-Hybriden). KA-Admin promoted jedes Cultivar einzeln und prüft dabei jede Sorte separat. UI muss diese Trennung kommunizieren.
<!-- /Quelle: ADR-002 / W-006 -->

<!-- /Quelle: Stammdaten-Scoping v4.0 -->

<!-- Quelle: ADR-002 / W-006 -->
### Promotion-Audit-Log (ADR-002, Workshop-Frage 4)

Neue Document Collection für persistente Audit-Spur jeder Promotion. Aufbewahrung **5 Jahre** (NFR-011 R-24; bis NFR-011 v1.4 als R-19 geführt) — bei Sortenrechts-Streitigkeiten relevant.

- **`:PromotionAuditLog`** — Audit-Spur Promotion-Vorgang
  - Collection: `promotion_audit_log`
  - Properties:
    - `species_key: Optional[str]` — Bei Species-Promotion gesetzt
    - `cultivar_key: Optional[str]` — Bei Cultivar-Promotion gesetzt (genau eines von species_key/cultivar_key)
    - `scientific_name: str` — Snapshot zur Promotion-Zeit (auch wenn Species später umbenannt wird)
    - `resource_type: Literal['species', 'cultivar']`
    - `promoted_by: str` — Platform-Admin-User-Key
    - `promoted_at: datetime`
    - `original_tenant_key: str` — Tenant, von dem promoted wurde
    - `revision_before: int` — `revision` vor der Promotion
  - Indizes:
    - PERSISTENT INDEX on `[promoted_at]` (für TTL-Cleanup nach 5 Jahren)
    - PERSISTENT INDEX on `[original_tenant_key]` (für Tenant-Sicht)
    - PERSISTENT INDEX on `[species_key, cultivar_key]` (für Such-Lookup)
<!-- /Quelle: ADR-002 / W-006 -->

### Seed-Daten: BotanicalFamily

> **Vokabular (v4.12):** Die Spalte `typical_nutrient_demand` zeigt die Werte seit Migration M6 (`v0096`, REQ-053 GP-FR-139): `light_feeder`/`medium_feeder`/`heavy_feeder`. Die Spalte der Zierpflanzen-Tabelle heißt seit v4.13 `nutrient_demand` (früher `nutrient_demand_level`; `nitrogen_fixer` → `nitrogen_fixing = true`). `rotation_pause_years` wird je Familie erst mit Quelle gesetzt (Welle 1, Issue 57) und ist deshalb hier nicht aufgeführt.

Die folgenden 9 Pflanzenfamilien bilden die initiale Datenbasis:

| name | common_name_de | common_name_en | order | typical_nutrient_demand | nitrogen_fixing | typical_root_depth | frost_tolerance | pollination_type |
|------|---------------|---------------|-------|------------------------|----------------|-------------------|----------------|-----------------|
| Solanaceae | Nachtschattengewächse | Nightshade family | Solanales | heavy_feeder | false | MEDIUM | SENSITIVE | INSECT, SELF |
| Brassicaceae | Kreuzblütler | Mustard family | Brassicales | heavy_feeder | false | MEDIUM | HARDY | INSECT |
| Fabaceae | Hülsenfrüchtler | Legume family | Fabales | light_feeder | true | DEEP | MODERATE | INSECT, SELF |
| Cucurbitaceae | Kürbisgewächse | Gourd family | Cucurbitales | heavy_feeder | false | SHALLOW | SENSITIVE | INSECT |
| Apiaceae | Doldenblütler | Carrot family | Apiales | medium_feeder | false | DEEP | HARDY | INSECT |
| Asteraceae | Korbblütler | Daisy family | Asterales | medium_feeder | false | MEDIUM | MODERATE | INSECT, WIND |
| Poaceae | Süßgräser | Grass family | Poales | medium_feeder | false | SHALLOW | VERY_HARDY | WIND, SELF |
| Lamiaceae | Lippenblütler | Mint family | Lamiales | light_feeder | false | SHALLOW | MODERATE | INSECT |
| Cannabaceae | Hanfgewächse | Hemp family | Rosales | heavy_feeder | false | DEEP | SENSITIVE | WIND |
| Violaceae | Veilchengewächse | Violet family | Malpighiales | light_feeder | false | SHALLOW | HARDY | INSECT, SELF |

<!-- Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03 -->
### Seed-Daten: Zierpflanzen-Species

Die folgenden Zierpflanzen-Species erweitern die initiale Datenbasis um gängige Balkon- und Beetpflanzen:

| scientific_name | common_names (DE) | family | growth_habit | root_type | frost_sensitivity | cycle_type | sowing_indoor_weeks_before_last_frost | bloom_months | nutrient_demand | traits |
|----------------|-------------------|--------|-------------|-----------|-------------------|-----------|--------------------------------------|-------------|----------------------|--------|
| *Viola x wittrockiana* | Stiefmütterchen, Gartenstiefmütterchen | Violaceae | herb | fibrous | hardy | annual | 12 | [3, 4, 5, 6, 9, 10] | light_feeder | ornamental |
| *Viola cornuta* | Hornveilchen | Violaceae | herb | fibrous | hardy | perennial | 12 | [3, 4, 5, 6, 7, 8, 9, 10] | light_feeder | ornamental |
| *Petunia x hybrida* | Petunie | Solanaceae | herb | fibrous | sensitive | annual | 10 | [5, 6, 7, 8, 9, 10] | medium_feeder | ornamental |
| *Pelargonium zonale* | Geranie, Stehende Geranie | Geraniaceae | herb | fibrous | sensitive | perennial | 12 | [5, 6, 7, 8, 9, 10] | medium_feeder | ornamental |
| *Tagetes patula* | Studentenblume, Tagetes | Asteraceae | herb | fibrous | sensitive | annual | 6 | [6, 7, 8, 9, 10] | light_feeder | ornamental |
| *Lobelia erinus* | Männertreu, Blaue Lobelie | Campanulaceae | herb | fibrous | sensitive | annual | 10 | [5, 6, 7, 8, 9] | light_feeder | ornamental |
| *Osteospermum ecklonis* | Kapkörbchen, Kapmargerite | Asteraceae | herb | fibrous | moderate | perennial | 8 | [5, 6, 7, 8, 9, 10] | medium_feeder | ornamental |
| *Impatiens walleriana* | Fleißiges Lieschen | Balsaminaceae | herb | fibrous | sensitive | annual | 10 | [5, 6, 7, 8, 9, 10] | light_feeder | ornamental |
| *Calibrachoa × hybrida* | Zauberglöckchen, Calibrachoa | Solanaceae | herb | fibrous | sensitive | annual | 10 | [5, 6, 7, 8, 9, 10] | heavy_feeder | ornamental |
| *Primula vulgaris* | Primel, Kissenprimel | Primulaceae | herb | fibrous | hardy | perennial | 10 | [2, 3, 4, 5] | light_feeder | ornamental |

<!-- Quelle: Agrarbiologie-Review AB-011, AB-012, AB-013, 2026-03 -->
**Korrekturen gegenüber v3.0:**
- **AB-001:** *Calibrachoa* → *Calibrachoa × hybrida* (Hybridzeichen nach APG IV Binomialnomenklatur)
- **AB-011:** *Lobelia erinus* `frost_sensitivity` von `half_hardy` → `tender` (Sämlinge sind frostempfindlich; Auspflanzen erst nach Eisheiligen) — im Modell-Vokabular `sensitive` (#2183)
- **AB-012:** *Viola x wittrockiana* + *Viola cornuta* `sowing_indoor_weeks_before_last_frost` von `8` → `12` (8 Wochen ergibt zu kleine Pflanzen; kommerzieller Standard: 12–16 Wochen)
- **AB-004:** `traits`-Spalte ergänzt — alle Zierpflanzen-Species erhalten `ornamental` (lowercase, konsistent mit Cultivar.validate_traits)

**Ergänzende Direktsaat-Daten (AB-013):**
- *Tagetes patula*: `direct_sow_months: [5, 6]` — Direktsaat nach Eisheiligen möglich, Blüte ca. 2–3 Wochen später als bei Voranzucht

**Artspezifische Keimtemperaturen (AB-007):**

| Species | Keimtemperatur optimal (°C) | Keimtemperatur min (°C) | Besonderheit |
|---------|----------------------------|------------------------|-------------|
| *Viola x wittrockiana* | 15–18 | 10 | Thermoinhibition ab 22°C — NICHT auf Heizmatte! Lichtkeimer. |
| *Viola cornuta* | 15–18 | 10 | Wie Viola x wittrockiana |
| *Petunia x hybrida* | 22–25 | 18 | Bodenwärme empfohlen (Heizmatte). Lichtkeimer. |
| *Tagetes patula* | 20–25 | 15 | Schnelle Keimung (3–5 Tage). Dunkelkeimer. |
| *Lobelia erinus* | 20–22 | 16 | Lichtkeimer — Samen nur andrücken, nicht bedecken. Keimdauer 14–21 Tage. |
| *Impatiens walleriana* | 22–25 | 18 | Lichtkeimer. Keimdauer 10–14 Tage. |
| *Calibrachoa × hybrida* | 22–25 | 18 | Lichtkeimer. Professionelle Anzucht empfohlen. |
| *Primula vulgaris* | 12–15 | 5 | Kaltkeimer — 2–4 Wochen Stratifikation bei 0–5°C förderlich. Lichtkeimer. |

Zusätzliche BotanicalFamily-Einträge für Zierpflanzen (sofern nicht bereits vorhanden):

| name | common_name_de | common_name_en | order | typical_nutrient_demand | nitrogen_fixing | typical_root_depth | frost_tolerance | pollination_type |
|------|---------------|---------------|-------|------------------------|----------------|-------------------|----------------|-----------------|
| Geraniaceae | Storchschnabelgewächse | Geranium family | Geraniales | medium_feeder | false | SHALLOW | SENSITIVE | INSECT |
| Campanulaceae | Glockenblumengewächse | Bellflower family | Asterales | light_feeder | false | SHALLOW | MODERATE | INSECT |
| Balsaminaceae | Balsaminengewächse | Balsam family | Ericales | light_feeder | false | SHALLOW | SENSITIVE | INSECT |
| Primulaceae | Primelgewächse | Primrose family | Ericales | light_feeder | false | SHALLOW | HARDY | INSECT, SELF |

<!-- Quelle: Agrarbiologie-Review AB-002, 2026-03 -->
> **Taxonomie-Hinweis (APG IV):** *Primulaceae* und *Balsaminaceae* gehören seit APG III (2009) zur Ordnung **Ericales** (nicht zur historischen Ordnung Primulales bzw. einer eigenen Ordnung). Dies ist korrekt nach aktuellem molekulargenetischem Stand.

<!-- Quelle: Agrarbiologie-Review AB-015, 2026-03 -->
**Toxizitätsdaten: Zierpflanzen-Species**

Rechercheliste, kein gespeicherter Stand: siehe „Seed-Daten: Species-Toxizität“ (#3456).

| Species | is_toxic_cats | is_toxic_dogs | is_toxic_children | toxic_compounds | toxic_parts | severity | source |
|---------|:---:|:---:|:---:|---------|---------|----------|--------|
| *Viola x wittrockiana* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Viola cornuta* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Petunia x hybrida* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Pelargonium zonale* | true | true | unbekannt | geraniol, linalool | leaves, stems | mild | ASPCA |
| *Tagetes patula* | true | true | unbekannt | thiophene_derivatives | leaves, flowers | mild | ASPCA |
| *Lobelia erinus* | true | true | true | lobeline (alkaloid) | all, especially seeds | moderate | Giftnotruf Bonn |
| *Osteospermum ecklonis* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Impatiens walleriana* | unbekannt | unbekannt | unbekannt | saponins (trace) | all | – | ASPCA |
| *Calibrachoa × hybrida* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Primula vulgaris* | unbekannt | true | unbekannt | primin (contact dermatitis) | leaves, stems | mild | ASPCA |
<!-- /Quelle: Zierpflanzen-Analyse Stiefmütterchen-Use-Case 2026-03 -->

**Seed-Daten: rotation_after-Kanten (~16 gerichtete Kanten):**

| Von (Nachfolger) | Nach (Vorgänger) | benefit_score | benefit_reason |
|-------------------|-------------------|--------------|----------------|
| Fabaceae | Solanaceae | 0.95 | nitrogen_fixation |
| Fabaceae | Brassicaceae | 0.90 | nitrogen_fixation |
| Fabaceae | Cucurbitaceae | 0.90 | nitrogen_fixation |
| Fabaceae | Cannabaceae | 0.90 | nitrogen_fixation |
| Brassicaceae | Fabaceae | 0.85 | soil_structure |
| Apiaceae | Brassicaceae | 0.80 | pest_break |
| Solanaceae | Fabaceae | 0.85 | nitrogen_fixation |
| Cucurbitaceae | Fabaceae | 0.85 | nitrogen_fixation |
| Cannabaceae | Fabaceae | 0.85 | nitrogen_fixation |
| Asteraceae | Solanaceae | 0.75 | pest_break |
| Lamiaceae | Solanaceae | 0.70 | pest_break |
| Poaceae | Brassicaceae | 0.80 | soil_structure |
| Brassicaceae | Poaceae | 0.75 | biofumigation |
| Apiaceae | Cucurbitaceae | 0.70 | pest_break |
| Cucurbitaceae | Poaceae | 0.75 | soil_structure |
| Asteraceae | Cucurbitaceae | 0.70 | pest_break |

**Seed-Daten: shares_pest_risk-Kanten (~7 bidirektionale Paare):**

| Familie A | Familie B | shared_pests | shared_diseases | risk_level |
|-----------|-----------|-------------|-----------------|------------|
| Solanaceae | Cucurbitaceae | Blattläuse, Weiße Fliege | – | medium |
| Solanaceae | Solanaceae | Kartoffelkäfer, Blattläuse | Kraut- und Braunfäule, Fusarium | high |
| Brassicaceae | Brassicaceae | Kohlweißling, Erdflöhe | Kohlhernie, Mehltau | high |
| Cucurbitaceae | Cucurbitaceae | Spinnmilben, Blattläuse | Mehltau, Falscher Mehltau | high |
| Brassicaceae | Apiaceae | Blattläuse | Mehltau | low |
| Cannabaceae | Cannabaceae | Spinnmilben, Thripse, Trauermücken | Botrytis, Mehltau, Fusarium | high |
| Cannabaceae | Cucurbitaceae | Spinnmilben, Blattläuse | Mehltau | medium |

**Seed-Daten: family_compatible_with / family_incompatible_with:**

> Vollständige Mischkultur-Seed-Daten (Spezies-Level und Familien-Level): siehe **REQ-028 §6**.

### Seed-Daten: Species-Toxizität

Die folgenden Tabellen sind eine Rechercheliste, kein gespeicherter Stand (#3456). Gespeichert wird als `ToxicityInfo`-Objekt nur, was die Saatdaten mit drei unabhängigen Quellen belegen. Ein `true` hier ist ein Hinweis, dem nachzugehen ist; „nicht giftig“ ohne Beleg steht als „unbekannt“. Primärquellen: ASPCA Animal Poison Control (aspca.org), Giftinformationszentrale Bonn (gizbonn.de).

**Zimmerpflanzen (aus Starter-Kit `zimmerpflanzen` und `zimmerpflanzen-haustierfreundlich`):**

| Species | is_toxic_cats | is_toxic_dogs | is_toxic_children | toxic_compounds | toxic_parts | severity | source |
|---------|:---:|:---:|:---:|---------|---------|----------|--------|
| *Monstera deliciosa* | true | true | true | calcium_oxalate_raphides | leaves, stems | moderate | ASPCA |
| *Ficus lyrata* | true | true | true | ficin, furocoumarins | leaves, stems, sap | moderate | ASPCA |
| *Epipremnum aureum* | true | true | true | calcium_oxalate_raphides | leaves, stems | moderate | ASPCA |
| *Dracaena trifasciata* | true | true | true | saponins | leaves | mild | ASPCA |
| *Chlorophytum comosum* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Chamaedorea elegans* | false | false | false | – | – | none | ASPCA |
| *Pilea peperomioides* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Maranta leuconeura* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |

**Nutzpflanzen (aus Starter-Kits):**

| Species | is_toxic_cats | is_toxic_dogs | is_toxic_children | toxic_compounds | toxic_parts | severity | source |
|---------|:---:|:---:|:---:|---------|---------|----------|--------|
| *Solanum lycopersicum* | true | true | unbekannt | solanin, tomatidin | leaves, stems, unripe_fruits | mild | ASPCA |
| *Cannabis sativa* | true | true | true | THC, CBD | flowers, leaves | moderate | ASPCA |
| *Capsicum chinense* | unbekannt | unbekannt | unbekannt | capsaicin | fruits | – | Giftnotruf Bonn |
| *Ocimum basilicum* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Mentha spicata* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |
| *Lactuca sativa* | unbekannt | unbekannt | unbekannt | – | – | – | ASPCA |

**Weitere häufige Zimmerpflanzen (nicht in Starter-Kits, aber oft manuell angelegt):**

| Species | is_toxic_cats | is_toxic_dogs | is_toxic_children | toxic_compounds | toxic_parts | severity | source |
|---------|:---:|:---:|:---:|---------|---------|----------|--------|
| *Dieffenbachia seguine* | true | true | true | calcium_oxalate_raphides, proteolytic_enzymes | leaves, stems, sap | severe | ASPCA |
| *Spathiphyllum wallisii* | true | true | true | calcium_oxalate_raphides | leaves, stems | moderate | ASPCA |
| *Zamioculcas zamiifolia* | true | true | true | calcium_oxalate_raphides | all | moderate | ASPCA |
| *Euphorbia pulcherrima* | true | true | true | diterpen_esters | sap, leaves | mild | Giftnotruf Bonn |
| *Aloe vera* | true | true | unbekannt | anthraquinones, saponins | gel, sap | mild | ASPCA |
| *Philodendron hederaceum* | true | true | true | calcium_oxalate_raphides | leaves, stems | moderate | ASPCA |
| *Nerium oleander* | true | true | true | oleandrin, neriine | all | severe | Giftnotruf Bonn |

**Unbekannte Toxizität (#3456):**

- Jede Gruppe (`is_toxic_cats`, `is_toxic_dogs`, `is_toxic_children`) hat drei Zustände: `true` = giftig, `false` = nicht giftig, `null` oder nicht vorhanden = unbekannt. Vorgabe ist unbekannt. `false` ist eine belegte Aussage, nie ein Platzhalter.
- Unbekannt darf nirgends wie „nicht giftig“ wirken: Anlegen, Import, Saat, API, MCP und Mandanten-Export/-Import reichen es unverändert durch. `severity: none` sagt nichts über eine Gruppe, deren Wert unbekannt ist. Ein `toxicity`-Objekt ohne jede Angabe gilt als fehlend (`null`).
- Die Detailseite der Art zeigt bei fehlenden Daten den Hinweis: „Toxizitätsdaten unbekannt — Vorsicht bei Haustieren und Kleinkindern.“ Er gilt für **mitgelieferte und selbst angelegte** Arten, auf jeder Erfahrungsstufe, und ist ruhiger gestaltet als die Giftwarnung.
- Ist nur ein Teil der Gruppen bekannt, nennt die Seite die unbekannten Gruppen: unter der Warnung, wenn die Art giftig ist, sonst im Hinweis. Eine Art, die für alle drei Gruppen als nicht giftig belegt ist, zeigt weder Warnung noch Hinweis.
- Ein Starter-Kit ohne Gifthinweis ist keine Entwarnung; die Kit-Auswahl sagt das.
- **Saatdaten:** Ein Wert wird nur mit drei unabhängigen Quellen eingetragen, denen keine andere widerspricht. Der Steckbrief allein ist kein Beleg. Eine Quelle zur ganzen Gattung zählt für eine Warnung, nicht für „nicht giftig“; eine Quelle, die nur eine andere Art der Gattung nennt, zählt nicht. `severity` gilt für die Art: Bei verschiedenen Angaben steht dort die ernstere, und das Feld bleibt leer, wenn die Quellen für eine Gruppe weit auseinanderliegen, außer eine andere Gruppe ist als `severe` belegt. Leer bleibt es auch, wenn eine Quelle deutlich ernstere Fälle beschreibt als die übrigen; der Steckbrief nennt den Widerspruch. Die Saat füllt bei gespeicherten Arten nur unbekannte Teile und ersetzt nie einen bekannten Wert. Wer einen ausgelieferten Wert korrigiert (etwa `false` zu `true` oder eine höhere `severity`), braucht deshalb eine Migration; sonst erreicht die Korrektur bestehende Installationen nicht. Nennt ein Steckbrief eine Art giftig und fehlt der Wert in der Saat, steht die Art in einer Liste, die nur kürzer werden darf (`test_fact_sheet_toxicity_reaches_the_seeds.py`).
- **Bestand (Migration v0121):** Ein gespeichertes `false` bleibt nur, wo die mitgelieferten Daten es für diese Art und Gruppe belegen; sonst wird die Gruppe unbekannt, und `severity: none` derselben Art entfällt. `true` wird nie geändert. Die alten Werte bleiben am Dokument in `toxicity_before_v0121` erhalten, die Migration ist umkehrbar. Ein Mandanten-Archiv von vor v0121 bringt `false` ohne Beleg mit; der Import übernimmt diese Gruppen als unbekannt.

Die externe Stammdatenanreicherung (REQ-011) kann Toxizitätsdaten automatisch über die ASPCA-API oder ähnliche Quellen nacherfassen.

### Seed-Daten: Luftreinigungseigenschaften (U-006)

Basierend auf der NASA Clean Air Study (Wolverton et al. 1989). Caveat: Bei realistischen Pflanzendichten in Wohnräumen (< 1 Pflanze/m²) ist der Luftreinigungseffekt vernachlässigbar (Cummings & Waring, 2020). Die Daten dienen primär als Zusatzinformation, nicht als Gesundheitsversprechen.

| Species | air_purification_score | removes_compounds |
|---------|:---:|---------|
| *Spathiphyllum wallisii* | 0.9 | formaldehyde, benzene, trichloroethylene, xylene, ammonia |
| *Chlorophytum comosum* | 0.8 | formaldehyde, xylene, toluene |
| *Epipremnum aureum* | 0.8 | formaldehyde, benzene, xylene |
| *Dracaena trifasciata* | 0.7 | formaldehyde, benzene, trichloroethylene, xylene, toluene |
| *Ficus lyrata* | 0.5 | formaldehyde |
| *Monstera deliciosa* | 0.3 | – (keine NASA-Studie, geringe Evidenz) |
| *Chamaedorea elegans* | 0.7 | formaldehyde, xylene |
| *Philodendron hederaceum* | 0.7 | formaldehyde |
| *Aloe vera* | 0.5 | formaldehyde, benzene |
| *Maranta leuconeura* | 0.2 | – (keine belastbare Evidenz) |

### Seed-Daten: Allergenpotenzial (U-007)

Primärquellen: European Aeroallergen Network (EAN), ECHA-Datenbank, Fachpublikationen zu Indoor-Allergenen.

| Species | latex_sap | contact_allergen | pollen_allergen | allergenic_compounds | cross_reactive_with |
|---------|:---:|:---:|:---:|---------|---------|
| *Ficus lyrata* | true | false | false | latex_proteins, furocoumarins | latex (Latex-Frucht-Syndrom) |
| *Ficus benjamina* | true | false | true | latex_proteins (Raumluft-Emission!) | latex |
| *Euphorbia pulcherrima* | true | true | false | diterpen_esters | latex |
| *Monstera deliciosa* | false | true | false | calcium_oxalate_raphides | – |
| *Dieffenbachia seguine* | false | true | false | calcium_oxalate_raphides, proteolytic_enzymes | – |
| *Epipremnum aureum* | false | true | false | calcium_oxalate_raphides | – |
| *Philodendron hederaceum* | false | true | false | calcium_oxalate_raphides | – |
| *Chlorophytum comosum* | false | false | false | – | – |
| *Chamaedorea elegans* | false | false | false | – | – |
| *Dracaena trifasciata* | false | false | false | – | – |

Hinweis: *Ficus benjamina* emittiert nachweislich Latexproteine in die Raumluft — bei Latexallergikern (1–3% der Bevölkerung) können Kreuzreaktionen auftreten. Das System zeigt bei `latex_sap: true` den Hinweis: „Enthält Milchsaft — Vorsicht bei Latexallergie."

### Seed-Daten: Vermehrungsmethoden (U-008)

| Species | propagation_methods | propagation_difficulty |
|---------|---------|:---:|
| *Monstera deliciosa* | cutting_stem, layering | easy |
| *Epipremnum aureum* | cutting_stem | easy |
| *Chlorophytum comosum* | offset, division | easy |
| *Ficus lyrata* | cutting_stem | moderate |
| *Dracaena trifasciata* | cutting_leaf, division | easy |
| *Pilea peperomioides* | offset | easy |
| *Maranta leuconeura* | division | easy |
| *Chamaedorea elegans* | seed | difficult |
| *Philodendron hederaceum* | cutting_stem, layering | easy |
| *Spathiphyllum wallisii* | division | easy |
| *Zamioculcas zamiifolia* | cutting_leaf, division | moderate |
| *Aloe vera* | offset | easy |
| *Dieffenbachia seguine* | cutting_stem | moderate |
| *Nerium oleander* | cutting_stem | moderate |
| *Solanum lycopersicum* | seed, cutting_stem, grafting | easy |
| *Cannabis sativa* | seed, cutting_stem | easy |
| *Ocimum basilicum* | seed, cutting_stem | easy |

Ergänzend zu Methode und Schwierigkeit werden je Art zwei weitere Vermehrungsfelder gepflegt: `propagation_months` hält den **Zeitpunkt** der vegetativen Vermehrung fest (empfohlene Monate für Teilung, Steckling, Offset), und `propagation_notes` enthält **fachliche Freitext-Hinweise** dazu, worauf bei der Vermehrung dieser Art zu achten ist (Besonderheiten, Tipps). Beide Felder werden in der Vermehrungs-Übersicht der Aussaatübersicht angezeigt und sind dort editierbar — so weiß der Nutzer pro Art nicht nur *wie* und *womit*, sondern auch *wann* und *worauf zu achten* er sie vermehrt.

Hinweis: Im Einsteiger-Modus (REQ-021) werden nur Arten mit `propagation_difficulty: 'easy'` als Vermehrungskandidaten vorgeschlagen. Detaillierte Vermehrungsanleitungen werden über REQ-017 (Vermehrungsmanagement) abgebildet.

## 3. Technische Umsetzung (Python)

### Logik-Anforderungen:

**1. Dormanz-Trigger für mehrjährige Pflanzen:**
```python
from datetime import datetime, timedelta
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

class DormancyTrigger(BaseModel):
    """Steuerung der Winterruhe bei mehrjährigen Pflanzen"""

    trigger_type: Literal['temperature', 'photoperiod', 'manual']
    temperature_threshold_c: Optional[float] = Field(None, ge=-20, le=25)
    consecutive_days_required: int = Field(default=7, ge=1)
    photoperiod_threshold_hours: Optional[float] = Field(None, ge=0, le=24)

    @field_validator('temperature_threshold_c')
    @classmethod
    def validate_temp_trigger(cls, v, info):
        if info.data.get('trigger_type') == 'temperature' and v is None:
            raise ValueError("Temperatur-Schwelle erforderlich für temperature-Trigger")
        return v

    def is_triggered(
        self,
        observations: list[dict],  # Letzte N Tage Sensor-Daten
        current_daylight_hours: float
    ) -> tuple[bool, str]:
        """
        Prüft ob Dormanz-Bedingungen erfüllt sind
        Returns: (is_dormancy_triggered, reason)
        """
        if self.trigger_type == 'manual':
            return False, "Manuelle Steuerung aktiv"

        if self.trigger_type == 'temperature':
            recent_temps = [obs['temperature_c'] for obs in observations[-self.consecutive_days_required:]]
            if len(recent_temps) < self.consecutive_days_required:
                return False, "Nicht genügend Temperatur-Daten"

            if all(temp < self.temperature_threshold_c for temp in recent_temps):
                return True, f"Temperatur < {self.temperature_threshold_c}°C für {self.consecutive_days_required} Tage"

        if self.trigger_type == 'photoperiod':
            if current_daylight_hours < self.photoperiod_threshold_hours:
                return True, f"Tageslänge < {self.photoperiod_threshold_hours}h"

        return False, "Bedingungen nicht erfüllt"
```

**2. Vernalisations-Tracker:**
```python
from datetime import date

class VernalizationTracker(BaseModel):
    """Tracking der Kälteperiode für blütenbildende Zweijährige"""

    required_days: int = Field(ge=0, le=180)
    temperature_range: tuple[float, float] = Field(default=(0.0, 10.0))
    accumulated_days: int = Field(default=0, ge=0)
    start_date: Optional[date] = None
    completion_date: Optional[date] = None

    def update(self, current_temp: float, observation_date: date) -> dict:
        """
        Aktualisiert den Vernalisations-Fortschritt
        Returns: Status-Update mit Fortschritt
        """
        if self.completion_date:
            return {
                'status': 'completed',
                'progress_percent': 100.0,
                'completed_on': self.completion_date
            }

        temp_in_range = self.temperature_range[0] <= current_temp <= self.temperature_range[1]

        if temp_in_range:
            if self.start_date is None:
                self.start_date = observation_date
            self.accumulated_days += 1

            if self.accumulated_days >= self.required_days:
                self.completion_date = observation_date
                return {
                    'status': 'completed',
                    'progress_percent': 100.0,
                    'completed_on': observation_date
                }

        progress = (self.accumulated_days / self.required_days * 100) if self.required_days > 0 else 0

        return {
            'status': 'in_progress' if self.accumulated_days > 0 else 'pending',
            'progress_percent': round(progress, 1),
            'accumulated_days': self.accumulated_days,
            'remaining_days': max(0, self.required_days - self.accumulated_days)
        }
```

**3. Photoperiod-Calculator:**
```python
import math
from datetime import date

class PhotoperiodCalculator:
    """Berechnet Tageslänge basierend auf Breitengrad und Datum"""

    @staticmethod
    def calculate_day_length(latitude: float, observation_date: date) -> float:
        """
        Berechnet Tageslänge in Stunden
        Args:
            latitude: Breitengrad in Dezimalgrad (-90 bis 90)
            observation_date: Datum der Berechnung
        Returns:
            Tageslänge in Stunden
        """
        # Vereinfachte Formel nach Forsythe et al. (1995)
        day_of_year = observation_date.timetuple().tm_yday

        # Deklination der Sonne
        declination = 23.44 * math.sin(math.radians((360/365) * (day_of_year - 81)))

        # Stundenwinkel
        lat_rad = math.radians(latitude)
        dec_rad = math.radians(declination)

        cos_hour_angle = -math.tan(lat_rad) * math.tan(dec_rad)

        # Grenzfälle (Polartag/-nacht)
        if cos_hour_angle > 1:
            return 0.0  # Polarnacht
        if cos_hour_angle < -1:
            return 24.0  # Polartag

        hour_angle = math.degrees(math.acos(cos_hour_angle))
        day_length = (2 * hour_angle) / 15  # 15° pro Stunde

        return round(day_length, 2)

    @staticmethod
    def is_critical_photoperiod(
        current_day_length: float,
        photoperiod_type: Literal['short_day', 'long_day', 'day_neutral'],
        critical_day_length: Optional[float]
    ) -> tuple[bool, str]:
        """
        Prüft ob kritische Photoperiode für Blüteninduktion erreicht ist
        """
        if photoperiod_type == 'day_neutral':
            return True, "Tagneutrale Pflanze - Photoperiode irrelevant"

        if critical_day_length is None:
            return False, "Kritische Tageslänge nicht definiert"

        if photoperiod_type == 'short_day':
            triggered = current_day_length < critical_day_length
            reason = f"Tageslänge {current_day_length}h {'<' if triggered else '>='} kritisch {critical_day_length}h"
            return triggered, reason

        if photoperiod_type == 'long_day':
            triggered = current_day_length > critical_day_length
            reason = f"Tageslänge {current_day_length}h {'>' if triggered else '<='} kritisch {critical_day_length}h"
            return triggered, reason

        return False, "Unbekannter Photoperiod-Typ"
```

**4. Species-Validator:**
```python
from typing import Optional
from pydantic import BaseModel, field_validator, model_validator, Field

class ToxicityInfo(BaseModel):
    """Toxizitätsdaten auf Species-Ebene für Haustier-/Kindersicherheit.

    Primärquellen: ASPCA Animal Poison Control (aspca.org),
    Giftinformationszentrale Bonn (gizbonn.de).
    """
    is_toxic_cats: Optional[bool] = None  # None = unbekannt, nie „nicht giftig“ (#3456)
    is_toxic_dogs: Optional[bool] = None  # None = unbekannt, nie „nicht giftig“ (#3456)
    is_toxic_children: Optional[bool] = None  # None = unbekannt, nie „nicht giftig“ (#3456)
    toxic_compounds: list[str] = Field(default_factory=list, description="z.B. ['calcium_oxalate_raphides', 'saponins']")
    toxic_parts: list[str] = Field(default_factory=list, description="z.B. ['leaves', 'stems', 'sap', 'roots', 'seeds', 'flowers']")
    severity: Optional[Literal['none', 'mild', 'moderate', 'severe']] = None
    source: str = Field('', description="Datenquelle, z.B. 'ASPCA', 'Giftnotruf Bonn'")

class AllergenInfo(BaseModel):
    """Allergen-Potenzial einer Spezies.

    Primärquellen: ARIA (Allergic Rhinitis and its Impact on Asthma),
    European Aeroallergen Network (EAN), ECHA-Datenbank für Kontaktallergene.
    """
    latex_sap: bool = Field(False, description="Milchsaft vorhanden — Kontaktdermatitis-Risiko (z.B. Ficus, Euphorbia)")
    contact_allergen: Optional[bool] = Field(None, description="Kontaktallergen, z.B. Calciumoxalat-Raphide (Dieffenbachia, Monstera)")
    pollen_allergen: Optional[bool] = Field(None, description="Pollenallergen — relevant für blühende Zimmerpflanzen im Innenraum")
    allergenic_compounds: list[str] = Field(default_factory=list, description="z.B. ['latex_proteins', 'furocoumarins', 'linalool']")
    cross_reactive_with: list[str] = Field(default_factory=list, description="Kreuzreaktionen, z.B. ['latex'] bei Ficus (Latex-Frucht-Syndrom)")
    source: str = Field('', description="Datenquelle, z.B. 'EAN', 'ECHA'")

class SpeciesDefinition(BaseModel):
    """Vollständige Spezies-Definition für Stammdaten"""

    scientific_name: str = Field(regex=r'^[A-Z][a-z]+ [a-z]+$', description="Binomiale Nomenklatur")
    common_names: list[str] = Field(min_items=1)
    common_names_i18n: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Sprachcode (de, en, ...) -> Volksnamen in Präferenzreihenfolge; jeder Name auch in common_names (#2902)"
    )
    family: str
    genus: str
    cycle_type: Literal['annual', 'biennial', 'perennial']
    photoperiod_type: Literal['short_day', 'long_day', 'day_neutral']
    hardiness_zones: list[str] = Field(min_items=1)
    growth_habit: GrowthHabit  # Spec-Audit 2026-07-02 A3: erweitert (12 Werte, s. GrowthHabit-Enum)
    root_type: Literal['fibrous', 'taproot', 'tuberous', 'bulbous', 'corm']
    root_adaptations: list[str] = Field(
        default_factory=list,
        description="Ergänzende Wurzelanpassungen, z.B. ['aerial', 'epiphytic', 'stoloniferous']"
    )
    toxicity: Optional[ToxicityInfo] = Field(None, description="Toxizitätsdaten für Haustiere und Kinder; None = unbekannt (#3456)")
    air_purification_score: Optional[float] = Field(
        None, ge=0.0, le=1.0,
        description="NASA Clean Air Study Bewertung (0=keine Wirkung, 1=stark luftreinigend). Caveat: Effekt bei realistischen Pflanzendichten vernachlässigbar."
    )
    removes_compounds: list[str] = Field(
        default_factory=list,
        description="Gefilterte Schadstoffe, z.B. ['formaldehyde', 'benzene', 'toluene']"
    )
    allergen_info: Optional[AllergenInfo] = Field(
        None,
        description="Allergenpotenzial — Pollen, Kontaktallergene, VOC-Emissionen"
    )
    propagation_methods: list[Literal[
        'seed', 'cutting_stem', 'cutting_leaf', 'division',
        'offset', 'layering', 'grafting', 'spore'
    ]] = Field(default_factory=list, description="Unterstützte Vermehrungsmethoden (REQ-017)")
    propagation_difficulty: Optional[Literal['easy', 'moderate', 'difficult']] = Field(
        None,
        description="Schwierigkeitsgrad für Einsteiger — wird im Beginner-Modus (REQ-021) angezeigt"
    )
    propagation_months: list[int] = Field(
        default_factory=list,
        description="Empfohlene Monate (1–12) für die vegetative Vermehrung (Teilung, Steckling, Offset) — "
                    "Aussaat-Zeitpunkte werden separat über die Aussaatfelder gepflegt"
    )
    propagation_notes: Optional[str] = Field(
        None, max_length=1000,
        description="Freitext-Hinweise zur Vermehrung — Besonderheiten und worauf der Nutzer achten muss"
    )
    vernalization_required: bool = False
    vernalization_days: Optional[int] = Field(None, ge=0, le=180)

    # Freiland-/Gartenplanung (Quelle: Outdoor-Garden-Planner Review G-001)
    frost_sensitivity: Optional[Literal['very_hardy', 'hardy', 'moderate', 'sensitive']] = Field(
        None, description="very_hardy = strenger Frost ok, hardy = übersteht Frost, moderate = leichter Frost ok, sensitive = frostfrei halten"
    )
    hardiness_detail: Optional[str] = Field(
        None, description="z.B. 'Winterhart bis -15°C, Wurzelschutz empfohlen'"
    )

    # Regulierung mit Außenwirkung (Quelle: REQ-055 O-05, KCanG § 6)
    regulatory_class: Optional[Literal['cannabis']] = Field(
        None, description="None = unreguliert; 'cannabis' sperrt per Default öffentliche Profile und Social-Veröffentlichung (REQ-055 PS-PRI-040)"
    )
    sowing_indoor_weeks_before_last_frost: Optional[int] = Field(
        None, ge=1, le=20, description="Voranzucht: Wochen vor letztem Frost, z.B. 8 für Tomaten"
    )
    sowing_outdoor_after_last_frost_days: Optional[int] = Field(
        None, ge=-30, le=90, description="Direktsaat: Tage nach letztem Frost, z.B. 0 für Erbsen, 14 für Bohnen"
    )
    direct_sow_months: Optional[list[int]] = Field(
        None, description="Monate für Direktsaat, z.B. [3,4,5] für Möhren"
    )
    harvest_months: Optional[list[int]] = Field(
        None, description="Erntemonate, z.B. [7,8,9] für Tomaten"
    )
    # Alt-Feld nutrient_demand_level (4 Werte inkl. 'nitrogen_fixer') — abgelöst durch Migration M6 (REQ-053 GP-FR-138/139), kein Leser außer M6 (E-17 A):
    nutrient_demand: Optional[NutrientDemand] = Field(
        None, description="Zehrerstufe heavy_feeder/medium_feeder/light_feeder — Pflicht bei Nutzpflanzen im Steckbrief; null nur ohne belegte Quelle (E-10)"
    )
    nutrient_demand_source: Optional[str] = Field(None, max_length=500, description="Quelle des Werts (H-004)")
    nutrient_demand_confidence: Optional[Literal['high', 'medium', 'low']] = None
    nitrogen_fixing: Optional[bool] = Field(
        None, description="Stickstofffixierung der Art (orthogonal zur Zehrerstufe); null = nicht belegt (E-10), Lesefallback auf BotanicalFamily.nitrogen_fixing nur in der Rotationslogik"
    )
    rotation_pause_years: Optional[int] = Field(
        None, ge=0, le=8, description="Anbaupause in Jahren — Override des Familien-Defaults (REQ-053 GP-FR-131)"
    )
    green_manure_suitable: bool = Field(
        False, description="Eignung als Gründüngung — z.B. Phacelia, Senf, Lupine; Voraussetzung für PlantingRun.plan_role = green_manure"
    )
    # Quelle: REQ-053 GP-FR-061 / GP-FR-160 (O-11, E-05)
    row_spacing_cm: Optional[str] = Field(
        None,
        pattern=r'^\d+(\.\d+)?(\s*[-–—]+\s*\d+(\.\d+)?)?$',  # Range-String wie spacing_cm ("80", "60--80"); 5–1500 prüft der seed-data-validator
        description="Empfohlener Reihenabstand in cm als Range-String (unterer Wert wird geparst; Layout-Vorbelegung REQ-053 §11); null ohne Quelle"
    )
    light_requirement: Optional[Literal['full_sun', 'partial_shade', 'shade']] = Field(
        None, description="Lichtanspruch (Optimum) — Grundlage für site_fit (REQ-053 GP-FR-160); shade_tolerance ist die Toleranz"
    )

    @model_validator(mode='after')
    def validate_nitrogen_fixing_demand(self):
        # Spiegel des Familien-Validators (REQ-053 GP-FR-138): N-Fixierer sind Schwach-/Mittelzehrer
        if self.nitrogen_fixing and self.nutrient_demand == 'heavy_feeder':
            raise ValueError("nitrogen_fixing=true ist inkompatibel mit nutrient_demand='heavy_feeder'")
        return self
    pruning_months: Optional[list[int]] = Field(
        None, description="Empfohlene Schnittmonate, z.B. [2,3] für Kernobst"
    )
    pruning_type: Optional[Literal['winter_pruning', 'summer_pruning', 'after_harvest', 'spring_pruning', 'none']] = None
    bloom_months: Optional[list[int]] = Field(
        None, description="Blütemonate — für Blühkalender und Bestäuber-Planung"
    )
    # /Quelle: Outdoor-Garden-Planner Review G-001

    # Quelle: Agrarbiologie-Review AB-004, 2026-03
    traits: list[str] = Field(
        default_factory=list,
        description="Tags auf Species-Ebene, z.B. ['ornamental']. Analog zu Cultivar.traits."
    )

    @field_validator('scientific_name')
    @classmethod
    def validate_scientific_name(cls, v):
        """Validiert Binomialnomenklatur und Hybridnotation.

        Akzeptiert:
        - "Genus species" (2 Teile, Standard-Binomial)
        - "Genus x species" oder "Genus × species" (3 Teile, Hybrid-Notation)
        """
        parts = v.split()
        if len(parts) == 3 and parts[1] in ('x', '×'):
            return v  # Gültige Hybrid-Notation (z.B. "Viola x wittrockiana", "Calibrachoa × hybrida")
        if len(parts) != 2:
            raise ValueError(
                "Wissenschaftlicher Name muss Binomialnomenklatur (Gattung Art) "
                "oder Hybridnotation (Gattung × Art) sein"
            )
        return v

    @field_validator('vernalization_days')
    @classmethod
    def validate_vernalization(cls, v, info):
        if info.data.get('vernalization_required') and v is None:
            raise ValueError("Vernalisations-Dauer erforderlich wenn vernalization_required=True")
        if not info.data.get('vernalization_required') and v is not None:
            raise ValueError("Vernalisations-Dauer nur bei vernalization_required=True")
        return v

    @field_validator('cycle_type')
    @classmethod
    def validate_biennial_vernalization(cls, v, info):
        if v == 'biennial' and not info.data.get('vernalization_required'):
            import warnings
            warnings.warn(
                "Zweijährige ohne Vernalisation — bitte prüfen. "
                "Die meisten Zweijährigen benötigen Vernalisation, aber nicht alle "
                "(z.B. Beta vulgaris kann unter Langtagsbedingungen auch ohne Kälteperiode schossen)."
            )
        return v

class CultivarDefinition(BaseModel):
    """Sorte/Zuchtform innerhalb einer Spezies"""

    name: str
    parent_species: str  # scientific_name der Stammspezies
    breeder: Optional[str] = None
    breeding_year: Optional[int] = Field(None, ge=1800, le=2100)
    traits: list[str] = Field(default_factory=list)
    days_to_maturity: Optional[int] = Field(None, ge=1, le=365)
    disease_resistances: list[str] = Field(default_factory=list)

    # Quelle: Cannabis Indoor Grower Review G-009
    photoperiod_type: Optional[Literal['photoperiodic', 'autoflower', 'day_neutral']] = None
    autoflower_days_to_flower: Optional[int] = Field(
        None, ge=14, le=45,
        description="Tage nach Keimung bis Blüte-Eintritt (nur bei autoflower)"
    )
    autoflower_total_cycle_days: Optional[int] = Field(
        None, ge=45, le=120,
        description="Erwartete Gesamtdauer Keimung bis Ernte (nur bei autoflower)"
    )
    # /Quelle: G-009

    # Obstbau & Dauerkulturen (Quelle: Outdoor-Garden-Planner Review G-006)
    rootstock: Optional[str] = Field(
        None, description="Unterlage bei Obstbäumen, z.B. 'M9' für Zwergwuchs, 'M26' für Halbstamm"
    )
    requires_pollinator: Optional[bool] = Field(
        None, description="Benötigt Befruchtersorte — z.B. true für die meisten Apfelsorten"
    )
    pollinator_group: Optional[str] = Field(
        None, description="Befruchtungsgruppe, z.B. '3' — kompatible Gruppen: n-1, n, n+1"
    )
    compatible_pollinators: Optional[list[str]] = Field(
        None, description="Empfohlene Befruchtersorten, z.B. ['Goldparmäne', 'James Grieve']"
    )
    years_to_first_harvest: Optional[int] = Field(
        None, ge=1, le=30, description="Jahre bis Erstertrag, z.B. 3-5 bei Apfel auf M9"
    )
    biennial_bearing: Optional[bool] = Field(
        None, description="Alternanz — Tendenz zu Ertragsschwankungen jedes 2. Jahr"
    )
    berry_type: Optional[Literal['summer_bearing', 'autumn_bearing', 'everbearing']] = Field(
        None, description="Himbeeren: Sommer- vs. Herbsthimbeere — unterschiedliche Schnittregeln!"
    )
    max_stand_years: Optional[int] = Field(
        None, ge=1, le=100, description="Maximale Standzeit, z.B. 3-4 für Erdbeeren, dann neu pflanzen"
    )
    seed_type: Optional[Literal['open_pollinated', 'f1_hybrid', 'f2', 'landrace', 'clone']] = Field(
        None, description="samenfest vs. F1-Hybrid — relevant für eigene Saatgutgewinnung"
    )
    # /Quelle: Outdoor-Garden-Planner Review G-006

    @field_validator('traits')
    @classmethod
    def validate_traits(cls, v):
        valid_traits = {
            'disease_resistant', 'pest_resistant', 'high_yield', 'compact',
            'drought_tolerant', 'cold_hardy', 'heat_tolerant', 'early_maturing',
            'long_season', 'ornamental', 'heirloom', 'hybrid', 'f1',
            'autoflower',  # Quelle: G-009
            'self_cleaning',  # Quelle: AB-016 — verblühte Blüten fallen von selbst (kein Deadheading nötig)
        }
        invalid = set(v) - valid_traits
        if invalid:
            raise ValueError(f"Ungültige Traits: {invalid}")
        return v

    # Quelle: Cannabis Indoor Grower Review G-009
    @model_validator(mode='after')
    def validate_autoflower_fields(self):
        """Autoflower-spezifische Felder nur bei photoperiod_type='autoflower' erlaubt"""
        if self.photoperiod_type != 'autoflower':
            if self.autoflower_days_to_flower is not None:
                raise ValueError(
                    "autoflower_days_to_flower nur bei photoperiod_type='autoflower' erlaubt"
                )
            if self.autoflower_total_cycle_days is not None:
                raise ValueError(
                    "autoflower_total_cycle_days nur bei photoperiod_type='autoflower' erlaubt"
                )
        else:
            # Bei Autoflower: Empfehlung, falls Gesamtzyklus nicht gesetzt
            if self.autoflower_days_to_flower and self.autoflower_total_cycle_days:
                if self.autoflower_days_to_flower >= self.autoflower_total_cycle_days:
                    raise ValueError(
                        "autoflower_days_to_flower muss kleiner als "
                        "autoflower_total_cycle_days sein"
                    )
        return self
    # /Quelle: G-009
```

### Eindeutige Namen gemeinsamer Katalogeinträge

*(v4.18, #3393, F-55.)* Ein gemeinsamer Eintrag (ohne `tenant_key`, auch nicht über seinen Elterneintrag) ist in seinem Katalog durch seinen natürlichen Schlüssel eindeutig. Der Schlüssel `_key` der Datenbank sagt außerhalb der eigenen Installation nichts; am natürlichen Schlüssel erkennt der Umzug eines Gartens, welcher Eintrag gemeint ist.

| Katalog | Natürlicher Schlüssel | Klärung eines Duplikats |
|---|---|---|
| `cultivars` | Art + Name | umbenennen |
| `substrates` (REQ-019) | Typ + Marke + deutscher Name | umbenennen (deutscher Name) |
| `phase_sequences` (REQ-003) | Name | umbenennen |
| `phase_sequence_entries` (REQ-003) | Phasenablauf + Phase | entfernen |
| `lifecycle_configs` | Art | entfernen |
| `growth_phases` (REQ-003) | Art + Phasenname | entfernen |
| `nutrient_plans` (REQ-004) | Name | umbenennen |
| `workflow_phases` (REQ-006) | Vorlage + Name | umbenennen |
| `task_templates` (REQ-006) | Vorlage + Workflow-Phase + Name | umbenennen |

- **Vergleich:** Groß- und Kleinschreibung und Leerzeichen am Rand zählen nicht. Es gibt eine Regel für Dienstprüfung, Seed-Lader, Migration und Index.
- **Anlegen, Umbenennen, Klonen** auf einen vergebenen Namen: `409 DUPLICATE_ENTRY`; die Meldung nennt den vorhandenen gemeinsamen Eintrag, `details[0].existing` trägt seine Namen, `details[0].existing_parts` dieselben einzeln mit den Anzeigenamen des Katalogs. Die Oberfläche zeigt Phasen und Phasenabläufe damit so, wie sie auf den übrigen Seiten heißen; ein Name, den der Plattform-Admin ändern kann, steht immer im Wortlaut. Das gilt auch, wenn zwei Anlagen gleichzeitig laufen: Ein dünn besetzter eindeutiger Index über das gespeicherte Feld `catalogue_identity` lässt genau eine zu. Er entsteht beim Start und nur in einem Katalog ohne Duplikate; bis zum nächsten Start nach dem Aufräumen schützt nur die Prüfung im Dienst.
- **Eigene Einträge eines Gartens** tragen das Feld nie. Sie dürfen untereinander und wie ein gemeinsamer Eintrag heißen; eine Meldung nennt nie einen Eintrag eines anderen Gartens.
- **Vorhandene Duplikate** verhindern den Start nicht. Nichts wird automatisch geändert, zusammengelegt oder gelöscht.
- **Klären** kann nur der Plattform-Admin, in der Plattform-Verwaltung (auch im Light-Modus): `GET /api/v1/admin/catalogue-duplicates` listet die Duplikate je Katalog mit Namen und abweichenden Angaben; die Oberfläche zeigt jede Angabe in Worten, nie als Feldnamen, Enum-Wert oder JSON. `PATCH …/{catalogue}/{key}` ändert ausschließlich den Namen, auch bei gemeinsamen Nährstoffplänen, Workflow-Phasen und Aufgabenvorlagen. `DELETE …/{catalogue}/{key}` entfernt ein Duplikat ohne eigenen Namen samt seinen Verknüpfungen im Katalog; ein Lebenszyklus nimmt seine Wachstumsphasen, deren Profile und Übergangsregeln mit.
- **Entfernen ist gesperrt** (`409 RESOURCE_IN_USE`), solange Einträge darauf verweisen, fast immer solche von Gärten — die Antwort nennt ihre Zahl in `details[0].references` (`code: catalogue_entry_in_use`), nie einen Garten — oder wenn es der einzige Eintrag dieses Namens ist (`code: catalogue_entry_not_duplicated`). Eigene Phasenziele eines Gartens (REQ-003 §3a), Steuerprofile (REQ-018 §2), die Gießabstände einer Sorte (`phase_watering_overrides`, auch einer gemeinsamen: sie gingen sonst in jedem Garten verloren) und schlafende Aufgaben an einer vorhandenen Pflanze der Art (`trigger_phase_override`, sonst `trigger_phase`) nennen eine Phase über Art und genauen Namen; sie zählen als Verweis, wenn die Art nach dem Entfernen keine Phase dieses Namens mehr hätte.
- **Mitgelieferte Einträge** merken sich in `shipped_as` den Namen aus der Seed-Datei. Die Seed-Lader finden sie darüber und gleichen sie bei jedem Start mit der Seed-Datei ab, solange der Name genau so lautet wie in `shipped_as`. Ein gemeinsamer Eintrag ohne `shipped_as` gilt nur bei genau gleichem Namen als mitgeliefert. Das gilt auch für einen, den der Plattform-Admin erst später unter diesem Namen anlegt: Der nächste Start kennzeichnet ihn und gleicht ihn mit der Seed-Datei ab, soweit der Lader vorhandene Einträge abgleicht. Wachstumsphasen haben eine strengere Regel, siehe unten. Substrate wurden vorher an Typ und deutschem Namen (ohne Namen: Marke) erkannt; beim ersten Start nach dem Update gilt das noch einmal, damit eine geänderte Marke keinen zweiten Eintrag ergibt. Alle erkannten Substrate werden dabei in einem Schritt gekennzeichnet, damit ein abgebrochener Start nichts verdoppelt.
- **Namenskorrektur in einer Seed-Datei:** Ändert ein Release den Namen eines mitgelieferten Eintrags, braucht es dafür eine Migration, die `name` und `shipped_as` der unveränderten Einträge zusammen umstellt. Ohne sie findet der Seed-Lader den alten Eintrag unter dem neuen Namen nicht und legt einen zweiten an.
- **Umbenannter mitgelieferter Eintrag** (Entscheidung 2026-12-31): Weicht der Name von `shipped_as` ab, auch nur in der Groß- und Kleinschreibung, gehört der Eintrag ab dann dem Plattform-Admin. Er bleibt gekennzeichnet und verknüpft, und unter dem alten Namen entsteht kein neuer. Kein Seed-Lader ändert seinen Inhalt oder schreibt oder löscht etwas, das an ihm hängt (Einträge eines Phasenablaufs oder Nährstoffplans, Schritte einer Workflow-Phase, Profile und Übergangsregeln einer Wachstumsphase). Verbesserungen der Seed-Datei kommen bei ihm nicht mehr an. Die Regel steht an einer Stelle (`SeedRows`).
- **Wachstumsphasen einer Art** ersetzt ein Seed-Lader nur als Ganzes und nur, wenn jede mitgeliefert ist und noch so heißt. Eine Phase ohne Kennzeichen gilt nur dann als mitgelieferte Standardphase, wenn sie in allen Angaben der Seed-Datei gleicht; ein Name wie „flowering“ allein genügt nicht. Solche Standardphasen kennzeichnet der Start, damit ein späteres Release sie auf einer aktualisierten Installation behandelt wie auf einer neuen; eine geänderte Phase bleibt ohne Kennzeichen.
- **Eigener Eintrag mit dem Namen eines mitgelieferten** (Entscheidung 2026-12-31): Trägt ein gemeinsamer Eintrag den Namen nur in anderer Schreibweise („Perennial_Standard“ statt „perennial_standard“) oder hat ihn ein eigener Eintrag durch Umbenennen bekommen, gehört er dem, der ihn angelegt hat. Kein Seed-Lader ändert, benennt, kennzeichnet oder löscht ihn oder etwas an ihm. Der mitgelieferte Eintrag entsteht daneben nicht, weil der Name vergeben ist; spätere Seeds, die ihn brauchen, verknüpfen den vorhandenen. Das Protokoll nennt ihn einmal je Start (`seed_name_held_by_own_entry`).
- `catalogue_identity` und `shipped_as` stehen weder in API-Antworten noch im Mandanten-Archiv (REQ-056 §8.3).

### Eigene Art löschen (v4.24, #3393, #3505, F-62)

Die Zeilen unter einer Art nennen keinen Garten; wem sie gehören, sagt allein die Art (REQ-056 §8.3). Blieben sie ohne die Art zurück, gehörten sie niemandem: Kein Archiv trüge sie, und keine Löschung eines Gartens fände sie.

- **Solange die Art benutzt wird, wird sie nicht gelöscht (v4.24, #3505):** Nennt eine Pflanze, ein Pflanzdurchlauf oder ein Plan irgendeines Gartens die Art, endet die Löschung mit `409 RESOURCE_IN_USE` (`catalogue_entry_in_use`), und nichts ändert sich. `details[0].used_by` nennt die Arten von Einträgen des eigenen Gartens, ohne Zahl und Namen. Benutzt nur ein anderer Garten die Art (Freigabe, auch eine zurückgezogene), fehlt `used_by`: Die Antwort sagt dann nur, dass die Art noch verwendet wird.

  | Feld, das eine Art nennt | Folge | Grund |
  |---|---|---|
  | Pflanze, auch eine entfernte | sperrt (`plants`) | sie verlöre Namen, Phasen und den Sinn ihres Verlaufs |
  | Eintrag eines Pflanzdurchlaufs | sperrt (`planting_runs`) | er sagt, was gepflanzt wird |
  | Staffelplan, Nährstoffplan, Workflow-Vorlage | sperrt (`succession_plans`, `nutrient_plans`, `workflow_templates`) | der Plan sagt, wofür er gilt |
  | Steuerprofil | sperrt (`phase_control_profiles`) | ein Aktor nimmt seine Zielwerte aus der Phase der Art |
  | Sorte | sperrt (`cultivars`) | sie hat Saatgut und Pflanzen; sie zu löschen ist eine eigene Entscheidung |
  | Vermehrung, Bewurzelungsprotokoll | sperrt (`propagation_events`, `rooting_protocols`) | Erfolgsquoten und Empfehlungen zählen nach Art |
  | nachgetragene Kultur eines Beets | sperrt (`crop_rotation`) | die Anbaupause rechnet mit ihr; eine zurückgenommene oder ersetzte zählt nicht |
  | Lebenszyklus, Erntezeichen, Phasenziele der Gärten | geht mit | gehört allein zu dieser Art |
  | Treffer einer Bilderkennung | wird geleert | ein früherer Vorschlag; leer heißt: keine solche Art im Katalog |
  | Einrichtungsassistent eines Kontos | bleibt | eine Wahl des Kontos; eine fehlende Art wird dort übersprungen |
  | Phasenablauf, externe Zuordnung, Überwinterungsvorlage, Referenzbild-Auftrag, Starter-Kit | bleibt | nennt nur gemeinsame Arten; die Bindung an den Phasenablauf ist eine Kante und geht mit |

  Kanten sperren nicht: Jede Kante einer Art geht mit ihr, auch Mischkultur, Favoriten und Freigaben.
- **Prüfung und Löschung sind ein Schritt (v4.24):** Beide laufen in einer Transaktion. Wer gleichzeitig eine Pflanze, einen Durchlauf oder einen Plan zur Art anlegt, wartet auf sie und bekommt danach `404` für die Art; war der andere zuerst da, wird die Löschung abgelehnt. Vermehrungen und nachgetragene Kulturen übernehmen ihre Art aus einer Pflanze oder einem vergangenen Jahr und werden auch gespeichert, wenn die Art fehlt. Ein vorhandener Eintrag, dessen Art schon fehlt, lässt sich weiter bearbeiten, umsetzen und entfernen; abgelehnt wird nur, was eine fehlende Art neu nennt, also auch neue Pflanzen aus einem solchen Durchlauf.
- **Nicht betroffen:** Die endgültige Löschung eines ganzen Gartens (REQ-024) und die Rücknahme eines gescheiterten Imports (REQ-056 §8.3) fragen nicht danach.
- **Eigene Art:** Löscht die Leitung eine Art ihres Gartens, gehen Lebenszyklus, Wachstumsphasen, Klima- und Nährstoffziele, Übergangsregeln, Erntezeichen, die eigenen Phasenziele der Gärten (REQ-003 §3a) und alle Kanten an diesen Zeilen in einer Transaktion mit. Scheitert sie, ist nichts gelöscht.
- **Was benutzt wird, bleibt:** Eine Zeile bleibt mit allem darunter, solange etwas, das nicht mitgeht, auf sie verweist, gleich aus welchem Garten und gleich ob über eine Kante oder ein Feld: eine Pflanze oder ein Pflanzdurchlauf in der Phase, ein Phasenverlauf, eine Ernte-Beobachtung, ein Pflegeplan zum Lebenszyklus, eine andere Art. Seit v4.24 kann das nur noch eine Zeile sein, die die Art selbst nicht nennt, etwa die Pflanze einer anderen Art in dieser Phase. Bleibt eine Phase, bleiben auch die Phasen, zu denen sie weiterführt. Pflanzen und ihr Verlauf behalten so ihre Phase. Was bleibt, steht im Protokoll (`species.deleted_rows_kept`, Sammlung und Schlüssel). Endet die Nutzung später, bleibt die Zeile liegen: Sie gehört zu keinem Garten mehr, und auch dessen Löschung findet sie nicht.
- **Gemeinsame Art:** Löscht der Plattform-Admin eine gemeinsame Art, bleibt alles unter ihr wie bisher stehen. Es gehört dem Katalog, und Pflanzen anderer Gärten können darauf verweisen.
- **Einzelne Wachstumsphase löschen:** Solange eine Pflanze, ein Pflanzdurchlauf, ein Phasenverlauf oder eine Aufgabenvorlage irgendeines Gartens die Phase nennt, endet die Löschung mit `409 RESOURCE_IN_USE` und der Zahl der Verweise, ohne einen Garten zu nennen. Als genannt gilt auch die Phase, in die ein Durchlauf oder seine Pflanzen zurückkehren, wenn ein Phasenwechsel zurückgenommen wird (REQ-013 §4.3b). Zählung und Löschung sind eine Transaktion, die auf laufende Schreibvorgänge wartet. Sonst gilt: Zielwerte und Übergangsregeln der Phase gehen mit, ebenso die Regeln anderer Phasen, die an ihr enden; sie führten nirgendwohin. Das gilt wie beim Entfernen eines Duplikats (oben).
- **Anlegen ohne übergeordneten Eintrag:** Eine Wachstumsphase ohne Lebenszyklus und ein Klima- oder Nährstoffziel ohne Phase werden mit 422 abgelehnt.

### Datenvalidierung (Type Hinting):
```python
from typing import Literal, Optional
from enum import Enum

class GrowthHabit(str, Enum):
    # Spec-Audit 2026-07-02 A3/D7: Erweitert auf die reale botanische Bandbreite
    # (datenmodell-pflanzeneigenschaften-plan.md WP-1). Ermöglicht Bulb-Geophyten
    # (Dahlie/Tulpe), Gräser, Sukkulenten, Farne etc. einen korrekten Habitus —
    # Voraussetzung für den D7-Knollenzyklus (siehe REQ-003, seasonal_cycles).
    HERB = "herb"
    SHRUB = "shrub"
    SUBSHRUB = "subshrub"        # Halbstrauch (Lavendel, Salbei, Thymian)
    TREE = "tree"
    VINE = "vine"
    GROUNDCOVER = "groundcover"
    GRASS = "grass"              # Süß-/Ziergräser (Poaceae)
    SUCCULENT = "succulent"      # Sukkulenten/Kakteen (CAM, Wasserspeicherung)
    BULB_GEOPHYTE = "bulb_geophyte"  # Zwiebel-/Knollengeophyt (Tulpe, Dahlie, Gladiole)
    FERN = "fern"               # Farne (sporenbildend, kein Blütenzyklus)
    AQUATIC = "aquatic"         # Wasser-/Sumpfpflanzen (Seerose)
    EPIPHYTE = "epiphyte"       # Aufsitzerpflanzen (viele Orchideen, Tillandsien)

class RootType(str, Enum):
    FIBROUS = "fibrous"
    TAPROOT = "taproot"
    TUBEROUS = "tuberous"
    BULBOUS = "bulbous"
    CORM = "corm"                # Sprossknolle (Krokus, Gladiole); Rhizom-/Luftwurzel-Arten → FIBROUS (#2183)

class PhotoperiodType(str, Enum):
    SHORT_DAY = "short_day"
    LONG_DAY = "long_day"
    DAY_NEUTRAL = "day_neutral"

# Quelle: Cannabis Indoor Grower Review G-009
class CultivarPhotoperiodType(str, Enum):
    """Cultivar-spezifische Lichtreaktion (überschreibt Species-Level PhotoperiodType)"""
    PHOTOPERIODIC = "photoperiodic"  # Blüte durch Lichtperiodenwechsel (z.B. 12/12)
    AUTOFLOWER = "autoflower"        # Blüte nach Alter, durchgehend 20/4 oder 18/6
    DAY_NEUTRAL = "day_neutral"      # Tagneutral (z.B. immertragende Erdbeeren)
# /Quelle: G-009

CycleType = Literal['annual', 'biennial', 'perennial']

# REQ-053 §16.3 GP-FR-138 (v4.11): drei getrennte Begriffe statt eines gemischten Enums.
# Zehrerstufe — an Species.nutrient_demand, BotanicalFamily.typical_nutrient_demand, CropRotationPlan.nutrient_demand (REQ-002).
# Bis v4.10: Literal['light', 'medium', 'heavy'] — Migration M6 bildet light→light_feeder, medium→medium_feeder, heavy→heavy_feeder ab.
NutrientDemand = Literal['heavy_feeder', 'medium_feeder', 'light_feeder']

# Planrolle — NUR an PlantingRun.plan_role (REQ-013) und CropRotationPlan.plan_role (REQ-002); nie an Species oder BotanicalFamily.
# 'fallow' ist der einzige Wert ohne Pflanzdurchlauf; 'green_manure' am Run verlangt Species.green_manure_suitable = true.
PlanRole = Literal['main_crop', 'green_manure', 'fallow']

# Stickstofffixierung ist ein Bool (Species.nitrogen_fixing, BotanicalFamily.nitrogen_fixing), keine Zehrerstufe (K-001).

# Spec-Audit 2026-07-02 A1/WP-4: Blüh-Strategie (Reproduktions-Achse), orthogonal zu CycleType.
class FloweringStrategy(str, Enum):
    """Ob eine Pflanze einmal oder wiederholt blüht — unabhängig von der Lebensdauer."""
    MONOCARPIC = "monocarpic"   # blüht einmal, stirbt danach (Agave, Bambus, alle Bienniale)
    POLYCARPIC = "polycarpic"   # blüht wiederholt über mehrere Saisons

# Spec-Audit 2026-07-19 #611 WS1: Wuchs-Determiniertheit (REQ-003 §E4), orthogonal zu Lebensdauer/Blühstrategie.
# Bereits in species.schema.yaml/_defs.schema.yaml, LifecycleConfig-Model und species.yaml/lifecycle_overrides
# vorhanden; hier nachgezogen (not-carried-through-Spec-Gap).
class GrowthDeterminacy(str, Enum):
    """Ob der Wuchs linear zu einer Terminalphase führt oder unbegrenzt produktiv bleibt."""
    DETERMINATE = "determinate"          # lineare Sequenz bis Terminalphase
    INDETERMINATE = "indeterminate"      # stabile produktive Phase, gleichzeitiges Veg-/Blüh-/Fruchtwachstum
    SEMI_DETERMINATE = "semi_determinate" # Zwischenform (begrenzt unbestimmt)

class RootDepth(str, Enum):
    """Typische Wurzeltiefe einer Pflanzenfamilie"""
    SHALLOW = "shallow"      # < 30 cm
    MEDIUM = "medium"        # 30–60 cm
    DEEP = "deep"            # > 60 cm

class FrostTolerance(str, Enum):
    """Frosttoleranz-Stufe"""
    SENSITIVE = "sensitive"      # Schäden ab 0°C
    MODERATE = "moderate"        # Tolerant bis -2°C
    HARDY = "hardy"              # Tolerant bis -5°C
    VERY_HARDY = "very_hardy"    # Tolerant unter -5°C

class PollinationType(str, Enum):
    """Bestäubungstyp"""
    INSECT = "insect"    # Insektenbestäubung
    WIND = "wind"        # Windbestäubung
    SELF = "self"        # Selbstbestäubung
```

**Embedded Model — PhRange:**
```python
class PhRange(BaseModel):
    """pH-Bereich-Präferenz für Bodenmilieu"""

    min_ph: float = Field(ge=3.0, le=9.0, description="Minimaler pH-Wert")
    max_ph: float = Field(ge=3.0, le=9.0, description="Maximaler pH-Wert")

    @field_validator('max_ph')
    @classmethod
    def validate_ph_range(cls, v, info):
        if 'min_ph' in info.data and v < info.data['min_ph']:
            raise ValueError(f"max_ph ({v}) muss >= min_ph ({info.data['min_ph']}) sein")
        return v
```

**BotanicalFamily-Validator:**
```python
class BotanicalFamilyDefinition(BaseModel):
    """Vollständige Pflanzenfamilien-Definition mit erweiterten Attributen"""

    name: str = Field(description="Botanischer Familienname, muss auf '-aceae' enden")
    common_name_de: str = Field(description="Deutscher Anzeigename")
    common_name_en: str = Field(description="Englischer Anzeigename")
    order: Optional[str] = Field(None, description="Taxonomische Ordnung, muss auf '-ales' enden")
    description: str = Field(default="", description="Botanische Kurzbeschreibung")
    typical_nutrient_demand: NutrientDemand  # heavy_feeder | medium_feeder | light_feeder (ab M6, REQ-053 GP-FR-139)
    nitrogen_fixing: bool = Field(default=False, description="Stickstofffixierung (Fabaceae=true)")
    rotation_pause_years: Optional[int] = Field(
        None, ge=0, le=8, description="Anbaupause in Jahren (Familien-Default, REQ-053 GP-FR-131); null ohne Quelle"
    )
    typical_root_depth: RootDepth
    soil_ph_preference: Optional[PhRange] = None
    frost_tolerance: FrostTolerance
    typical_growth_forms: list[GrowthHabit] = Field(min_items=1)
    common_pests: list[str] = Field(default_factory=list)
    common_diseases: list[str] = Field(default_factory=list)
    pollination_type: list[PollinationType] = Field(min_items=1)
    rotation_category: str

    @field_validator('name')
    @classmethod
    def validate_family_name(cls, v):
        if not v.endswith('aceae'):
            raise ValueError(f"Familienname '{v}' muss auf '-aceae' enden")
        return v

    @field_validator('order')
    @classmethod
    def validate_order_name(cls, v):
        if v is not None and not v.endswith('ales'):
            raise ValueError(f"Ordnungsname '{v}' muss auf '-ales' enden")
        return v

    @field_validator('nitrogen_fixing')
    @classmethod
    def validate_nitrogen_fixing_demand(cls, v, info):
        if v and info.data.get('typical_nutrient_demand') == 'heavy_feeder':
            raise ValueError(
                "nitrogen_fixing=true ist inkompatibel mit typical_nutrient_demand='heavy_feeder'. "
                "Stickstofffixierende Familien sind Schwach- oder Mittelzehrer."
            )
        return v
```

## 4. Authentifizierung & Autorisierung

> **Hinweis (SEC-H-001):** Dieser Abschnitt wurde nachträglich ergänzt, um die Auth-Anforderungen
> gemäß REQ-023 (Authentifizierung) und REQ-024 (Mandantenverwaltung) zu dokumentieren.

**Standardregel:** Alle Endpunkte dieses REQ erfordern Authentifizierung (JWT Bearer Token)
und Tenant-Mitgliedschaft, sofern nicht anders angegeben.

<!-- Quelle: Stammdaten-Scoping v4.0 — Auth-Erweiterung -->
Stammdaten unterliegen einer **dreistufigen Autorisierung** basierend auf dem Stammdaten-Scoping:

**Schicht 1 — Globale Stammdaten (origin: system/enrichment):**
Lesezugriff für alle authentifizierten Benutzer (gefiltert durch `tenant_has_access`-Kante). Schreibzugriff nur für **Platform-Admins** (Membership im Platform-Tenant, REQ-023 v1.6).

**Schicht 2 — Tenant-Overlay (tenant_species_config, tenant_cultivar_config):**
Anlegen und Ändern **ab Gärtner**, Löschen **nur Leitung**. Lesen für alle Rollen des Mandanten.

**Schicht 3 — Mandanteneigene Stammdaten (origin: tenant/import, tenant_key gesetzt):**
Anlegen und Ändern ab Gärtner, Löschen nur Leitung. Lesen für alle Rollen des Mandanten.

> **Vokabular:** Tabelle nach **REQ-049 §3.3/§3.4**. `Tenant-Admin` ist dort ein **verbotener**
> Begriff (er bezeichnete im alten Modell Rolle und Verwaltung zugleich) und wird hier zu
> **Ab Gärtner** bzw. **Nur Leitung** aufgelöst — mandanteneigene Stammdaten sind Fachdaten,
> keine Mandantenverwaltung. `Platform-Admin` heißt **Plattform-Admin**.

| Ressource/Endpoint-Gruppe | Lesen | Anlegen | Ändern | Löschen |
|---------------------------|-------|---------|--------|---------|
| BotanicalFamilies (global, ungefiltert) | Alle Rollen, auch ohne Mandant | Plattform-Admin | Plattform-Admin | Plattform-Admin |
| Species (global, via tenant_has_access) | Alle Rollen | Plattform-Admin | Plattform-Admin | Plattform-Admin |
| Species (mandanteneigen, origin: tenant) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung |
| Cultivars (transitiv via Species) | Alle Rollen | Plattform-Admin (global) / Ab Gärtner (mandanteneigen) | dito | Plattform-Admin (global) / Nur Leitung (mandanteneigen) |
| TenantSpeciesConfig (Overlay) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung |
| TenantCultivarConfig (Overlay) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung |
| tenant_has_access (Zuweisung) | — | Plattform-Admin | Plattform-Admin | Plattform-Admin |
| Promotion (tenant→system) | — | Plattform-Admin | — | — |
| CompanionPlanting (Graph-Beziehungen) | Alle Rollen, auch ohne Mandant | Plattform-Admin | Plattform-Admin | Plattform-Admin |
| CropRotation (Graph-Beziehungen) | Alle Rollen, auch ohne Mandant | Plattform-Admin | Plattform-Admin | Plattform-Admin |
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

## 5. Abhängigkeiten

**Erforderliche externe Datenquellen:**
- USDA Plant Database (Hardiness Zones, native Habitats)
- GRIN Taxonomy (Germplasm Resources Information Network)
- Sortenkataloge (EU-Sortenkatalog, nationale Register)

**Systemabhängigkeiten:**
- REQ-024 v1.3 (Platform-Tenant, tenant_has_access-Kante, Tenant-Scoping)
- REQ-023 v1.6 (Platform-Admin-Rolle für globale Stammdaten-Verwaltung)

**Wird benötigt von:**
- REQ-002 (Standortverwaltung) - Familie für Fruchtfolge; **HOCH:** shares_pest_risk + nitrogen_fixing für erweiterte Rotation-Validierung nutzen
- REQ-003 (Phasensteuerung) - Lifecycle für Phasen-Übergänge
- REQ-004 (Düngung) - Familie für Nährstoffbedarf; **MITTEL:** N-Reduktion bei nitrogen_fixing=true, soil_ph_preference als Default-Zielwert
- REQ-007 (Ernte) - Reife-Zeitpunkte
- REQ-010 (IPM) - Familienspezifische Schädlinge; **HOCH:** common_diseases + shares_pest_risk für automatische IPM-Inspektionsplanung
- REQ-011 (Externe Enrichment) - **MITTEL:** GBIF-Adapter: `order`-Feld mappen
- REQ-012 (CSV-Import) - **NIEDRIG:** Neue BotanicalFamily-Felder im Import unterstützen
- REQ-013 (Pflanzdurchlauf) - `green_manure_suitable` als Voraussetzung für `PlantingRun.plan_role = green_manure`; `spacing_cm`/`row_spacing_cm` für die Entry-Vorbelegung
- REQ-053 (Garten-/Beetplanung) - **HOCH:** `nutrient_demand` + `nitrogen_fixing` + `rotation_pause_years` für den Beet-Fruchtfolge-Validator (GP-FR-131/138); `row_spacing_cm`, `spacing_cm`, `mature_width_cm`, `sowing_depth_cm` für die Layout-Vorbelegung (GP-FR-061); `light_requirement` + `shade_tolerance` für `site_fit` (GP-FR-160)

### Erweitert durch REQ-053 (Grafische Garten-/Beetplanung)

REQ-001 bleibt Quelle der Stammdaten; REQ-053 v1.4 legt drei Begriffe fest, die REQ-001 übernimmt (§16.3), und braucht vier Steckbrief-Werte für Layout und Standort-Eignung. Bei Widerspruch zu REQ-053 §16.3/GP-FR-061/GP-FR-160 gilt REQ-053.

| Begriff | Enum / Typ | Träger | Nicht an |
|---------|-----------|--------|----------|
| Zehrerstufe `NutrientDemand` | `heavy_feeder \| medium_feeder \| light_feeder` | `Species.nutrient_demand` (Pflicht bei Nutzpflanzen, mit `source`/`confidence`), `BotanicalFamily.typical_nutrient_demand`, `CropRotationPlan.nutrient_demand` (REQ-002) | — |
| Stickstofffixierung | `bool` | `Species.nitrogen_fixing` (neu), `BotanicalFamily.nitrogen_fixing` | `PlantingRun`, `CropRotationPlan` |
| Planrolle `PlanRole` | `main_crop \| green_manure \| fallow` | `PlantingRun.plan_role` (REQ-013, Default `main_crop`), `CropRotationPlan.plan_role` (REQ-002, ersetzt `demand_level`) | `Species`, `BotanicalFamily` (Validator: `fallow` nie an Spezies/Familie/Run) |
| Anbaupause | `int` 0–8 | `BotanicalFamily.rotation_pause_years` (Default), `Species.rotation_pause_years` (Override); Fallback `rotation_window_years` ≤ 8 | — |
| Reihenabstand | Range-String wie `spacing_cm` (`"80"`, `"60--80"`; Parser „unterer Wert"), 5–1 500 cm | `Species.row_spacing_cm` (neu) neben vorhandenem `spacing_cm` | — |
| Lichtanspruch / -toleranz | `light_requirement` 3 Stufen / `shade_tolerance` 4 Stufen | `Species` | — |

Migration **M6** `M6_nutrient_demand_split` (REQ-053 Welle 1, GP-FR-139) stellt `_defs.schema.yaml`, `species.schema.yaml`, `plant_info.schema.yaml`, `botanical_families.schema.yaml`, Seeds und `seed-data-validator` um; der Dry-Run-Report listet jede Art, deren `nutrient_demand` mangels Quelle `null` bleibt. Die Steckbrief-Vorlage (`spec/knowledge/plants/*.md`) erhält die Abschnitte „Pflanzabstand und Reihenabstand" und „Lichtbedarf"; `plant-info-to-seed-yaml` extrahiert sie (Issue 57).

## 6. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **Taxonomische Vollständigkeit:** Mindestens 50 Spezies mit vollständigen botanischen Metadaten im System
- [ ] **Lifecycle-Konfiguration:** Jede Spezies hat eine valide LifecycleConfig mit mindestens 3 GrowthPhases
- [ ] **Familienbeziehungen:** Alle Spezies sind einer BotanicalFamily zugeordnet
- [ ] **Sortenvielfalt:** Mindestens 3 Cultivars pro häufiger Nutzpflanze (z.B. Tomate, Paprika, Salat)
- [ ] **Mischkultur-Matrix:** Siehe **REQ-028 §9** (Datenmodell & Seed-Daten DoD)
- [ ] **Fruchtfolge-Regeln:** Rotation-Empfehlungen zwischen den 9 wichtigsten Pflanzenfamilien
- [ ] **Erweiterte BotanicalFamily:** Alle 9 Seed-Familien mit vollständigen erweiterten Attributen (common_name_de/en, order, nitrogen_fixing, typical_root_depth, frost_tolerance, pollination_type, common_diseases, soil_ph_preference)
- [ ] **Familien-Kanten (rotation_after):** Mind. 16 gerichtete rotation_after-Kanten mit benefit_score und benefit_reason
- [ ] **Familien-Kanten (shares_pest_risk):** Mind. 7 bidirektionale shares_pest_risk-Kanten mit shared_pests/diseases und risk_level
- [ ] **Familien-Kanten (family_compatible_with / family_incompatible_with):** Siehe **REQ-028 §9** (Datenmodell & Seed-Daten DoD)
- [ ] **CropRotationValidator:** Differenzierte Warnungen (CRITICAL/WARNING/INFO) basierend auf Familien-Kanten und Pest-Risiko
- [ ] **CompanionPlantingEngine:** Siehe **REQ-028 §9** (Empfehlungs-Engine DoD)
- [ ] **i18n-Anzeige:** common_name_de/en in UI je nach Spracheinstellung angezeigt
- [ ] **Validierung (BotanicalFamily):** Familienname endet auf "-aceae", Ordnungsname auf "-ales", nitrogen_fixing=true + `heavy_feeder`-Demand wird abgelehnt (Werte ab M6: `heavy_feeder`/`medium_feeder`/`light_feeder`)
<!-- Quelle: REQ-053 §16.3 / GP-FR-061 / GP-FR-160, v4.11 -->
- [ ] **NutrientDemand-Split (M6):** `Species.nutrient_demand` (3 Werte) + `nitrogen_fixing` ersetzen `nutrient_demand_level`; `nitrogen_fixer` → `nitrogen_fixing=true`; Arten ohne belegte Quelle bleiben `nutrient_demand=null` und stehen im Dry-Run-Report — kein stiller Default
- [ ] **PlanRole nie an Stammdaten:** Ein Validator lehnt `plan_role`/`fallow`/`green_manure` als Wert an Species oder BotanicalFamily ab; `green_manure` am Run verlangt `green_manure_suitable=true`
- [ ] **rotation_pause_years:** Familien-Default + Art-Override (0–8), Fallback `rotation_window_years` ≤ 8; Werte nur mit Quelle
- [ ] **row_spacing_cm + light_requirement:** Steckbrief-Abschnitte „Pflanzabstand und Reihenabstand" / „Lichtbedarf" werden extrahiert; `seed-data-validator` prüft 5–1 500 cm bzw. das Enum; `shade_tolerance` bleibt Toleranz, `light_requirement` ist Anspruch (E-05)
<!-- /Quelle: REQ-053 -->

<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
- [ ] **Cultivar-Photoperiod-Type:** Cultivar-Feld `photoperiod_type` (photoperiodic/autoflower/day_neutral) überschreibt Species-Level `PhotoperiodType`
- [ ] **Autoflower-Validierung:** `autoflower_days_to_flower` und `autoflower_total_cycle_days` nur bei `photoperiod_type='autoflower'` akzeptiert
- [ ] **Autoflower-Trait:** Trait `'autoflower'` als valider Cultivar-Trait akzeptiert
<!-- /Quelle: G-009 -->
- [ ] **Photoperiod-Berechnung:** Automatische Tageslängen-Berechnung basierend auf Standort-Koordinaten
- [ ] **Vernalisations-Tracking:** System erkennt Kälteperioden und triggert Blüteninduktion bei Zweijährigen
- [ ] **Dormanz-Steuerung:** Automatischer Übergang in Winterruhe bei mehrjährigen Pflanzen
- [ ] **Validierung:** Import-Funktion prüft wissenschaftliche Namen gegen GRIN-Datenbank
- [ ] **Duplikatsprüfung:** System verhindert Mehrfach-Einträge derselben Spezies
- [x] **Eindeutige Namen gemeinsamer Einträge (v4.18):** Ein zweiter gemeinsamer Eintrag mit vergebenem Namen wird in allen neun Katalogen mit `409` abgelehnt; der Plattform-Admin sieht und klärt vorhandene Duplikate
- [ ] **Versionierung:** Änderungen an Spezies-Definitionen werden historisiert
- [ ] **API-Export:** GraphQL/REST-Endpoint für externe Nutzung der Stammdaten
- [ ] **Bulk-Import:** CSV/JSON-Import für initiale Datenbefüllung
- [ ] **Kulturdatenblätter:** Automatische Generierung von Pflege-Empfehlungen aus Stammdaten
<!-- Quelle: Tabellen-Analyse UI-NFR-010 §7.2, §8.1 -->
- [ ] **Listenansicht-Filter:** Species-Liste bietet optionalen Familien-Filter (Dropdown: BotanicalFamily-Referenz); URL-Parameter `?family_key=...` (UI-NFR-010 §7.2)
- [ ] **Tablet-Spaltenprioritäten:** SpeciesList blendet auf Tablet Nährstoffbedarf aus; Primärspalten: Deutscher Name, Familie (UI-NFR-010 §8.1)
<!-- Quelle: Stammdaten-Scoping v4.0 -->
- [ ] **Stammdaten-Scoping — origin-Feld:** Species und Cultivars haben ein `origin`-Feld (system/enrichment/import/tenant) und ein optionales `tenant_key`-Feld
- [ ] **Stammdaten-Scoping — tenant_has_access:** Edge Collection `tenant_has_access` (Species→Tenant) steuert Sichtbarkeit globaler Stammdaten pro Tenant
- [ ] **Stammdaten-Scoping — Cultivar transitiv:** Tenant mit Zugriff auf eine Species sieht automatisch alle Cultivars dieser Species
- [ ] **Stammdaten-Scoping — Tenant-Overlay:** `tenant_species_config` und `tenant_cultivar_config` Collections ermöglichen Tenant-spezifische Anpassungen ohne Änderung globaler Daten
- [ ] **Stammdaten-Scoping — Merge-Logik:** API liefert gemergte Ansicht (global + Overlay), `has_overlay: bool` im Response zeigt an ob ein Overlay aktiv ist
- [ ] **Stammdaten-Scoping — hidden-Flag:** Overlay mit `hidden: true` blendet zugewiesene Species im Tenant aus
- [ ] **Stammdaten-Scoping — Tenant-eigene Species:** Ab der Rolle Gärtner können mandanteneigene Species/Cultivars angelegt werden (löschen nur Leitung) (`origin: 'tenant'`, `tenant_key` gesetzt), sichtbar nur im eigenen Tenant
- [ ] **Stammdaten-Scoping — Promotion:** KA-Admin kann Tenant-Species in-place zu globalen Stammdaten promoten (`origin: 'tenant'` → `'system'`, `tenant_key` → `null`)
- [ ] **Stammdaten-Scoping — BotanicalFamily ungefiltert:** Familien bleiben global ohne `tenant_has_access`-Filterung
- [ ] **Stammdaten-Scoping — Weitere Collections:** Pests, Diseases, Treatments (REQ-010), Fertilizers, NutrientPlans (REQ-004) erhalten ebenfalls `origin`/`tenant_key`-Felder und `tenant_has_access`-Kanten (definiert in REQ-024 v1.3)
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

### Testszenarien:

**Szenario 1: Einjährige Pflanze - Vollständiger Zyklus**
```
GIVEN: Basilikum (Ocimum basilicum) als einjährige Langtagspflanze
WHEN: Alle Phasen durchlaufen (Keimung → Vegi → Blüte → Samen)
THEN:
  - System markiert Pflanze nach Samenernte als "Lifecycle Complete"
  - Standort wird für neue Anpflanzung freigegeben
  - Keine Dormanz-Phase wird generiert
```

**Szenario 2: Zweijährige mit Vernalisation**
```
GIVEN: Petersilie (Petroselinum crispum) als Zweijährige
WHEN: Erste Vegetationsperiode abgeschlossen, Winter mit 45 Tagen < 10°C
THEN:
  - VernalizationTracker zeigt 100% Fortschritt
  - System aktiviert Blüten-Phase für zweite Saison
  - Alert: "Petersilie schießt - Ernte nicht mehr möglich"
```

**Szenario 3: Mehrjährige Dormanz**
```
GIVEN: Erdbeere (Fragaria × ananassa) als mehrjährige Pflanze
WHEN: Temperatur < 5°C für 7 aufeinanderfolgende Tage im November
THEN:
  - DormancyTrigger aktiviert Winterruhe
  - Bewässerungs- und Dünge-Tasks werden pausiert
  - System plant Reaktivierung für März (basierend auf Klimazone)
```

**Szenario 4: Photoperiod-Blüte**
```
GIVEN: Cannabis (Cannabis sativa) als photoperiodische Kurztagspflanze, kritische Tageslänge: 12-13h
  - Vegetative Phase: ≥18h Licht / ≤6h Dunkelheit (Indoor-Standard 18/6)
  - Blüte-Phase: ≤12h Licht / ≥12h ununterbrochene Dunkelheit (Indoor-Standard 12/12)
  - Autoflowering-Sorten (ruderalis-Hybriden): tagneutral, blühen unabhängig von Photoperiode
WHEN: Tageslänge fällt unter 13h (Outdoor: ca. Mitte September, 50°N) ODER Indoor-Lichtzyklus wird auf 12/12 umgestellt
THEN:
  - System erkennt Blüten-Trigger
  - Automatischer Übergang von Vegi → Blüte-Phase
  - Düngeprofil wechselt zu Blüte-NPK
  - Bei Autoflowering: Phasenübergang nach konfigurierten GDD oder Kalendertagen
```

<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
**Szenario 4a: Autoflower-Cultivar anlegen**
```
GIVEN: Nutzer erstellt Cultivar "Northern Lights Auto" für Species "Cannabis sativa"
  - photoperiod_type: 'autoflower'
  - autoflower_days_to_flower: 25 (Tage nach Keimung)
  - autoflower_total_cycle_days: 75
  - traits: ['autoflower', 'compact']
WHEN: Cultivar wird gespeichert
THEN:
  - System validiert autoflower-spezifische Felder (days_to_flower < total_cycle_days)
  - Species-Level PhotoperiodType (short_day) wird durch Cultivar-Level 'autoflower' überschrieben
  - REQ-003 verwendet autoflower_days_to_flower für automatischen Vegi→Blüte Übergang
  - REQ-003 setzt Lichtprofil auf 20/4 oder 18/6 durchgehend (kein 12/12 Wechsel)
  - REQ-006 zeigt Warnung bei HST-Tasks (Topping/FIM) für diesen Cultivar
```

**Szenario 4b: Photoperiodischer Cultivar (Standard)**
```
GIVEN: Nutzer erstellt Cultivar "Northern Lights" für Species "Cannabis sativa"
  - photoperiod_type: 'photoperiodic' (oder None → übernimmt Species-Level short_day)
WHEN: Cultivar wird gespeichert
THEN:
  - Kein autoflower_days_to_flower erlaubt (Validierungsfehler falls gesetzt)
  - REQ-003 verwendet manuelle oder photoperiod-basierte Blüte-Einleitung
  - Lichtprofil wechselt bei Blüte auf 12/12
  - HST-Tasks (Topping/FIM) sind ohne Einschränkung erlaubt in Vegi-Phase
```
<!-- /Quelle: G-009 -->

**Szenario 5: Fruchtfolge-Validierung**
```
GIVEN: Letzte Kultur war Tomate (Solanaceae), geplant ist Kartoffel (Solanaceae)
WHEN: Nutzer versucht Kartoffel am gleichen Slot zu pflanzen
THEN:
  - System zeigt CRITICAL-Warnung
  - Empfiehlt Mindestabstand: 3 Jahre
  - Schlägt alternative Familien vor (z.B. Fabaceae, Brassicaceae)
```

**Szenario 6: Stickstoff-Rotation-Empfehlung**
```
GIVEN: Letzte Kultur war Brokkoli (Brassicaceae, Starkzehrer)
WHEN: Nutzer fragt nach Rotationsempfehlung für nächste Saison
THEN:
  - System empfiehlt Fabaceae als Nachfolger (benefit_score: 0.90, reason: "nitrogen_fixation")
  - Hinweis: "Hülsenfrüchtler fixieren Stickstoff und regenerieren den Boden nach Starkzehrern"
  - 3-Jahres-Plan: Brassicaceae → Fabaceae → Solanaceae (basierend auf rotation_after-Ketten)
```

**Szenario 7: Familien-Level Pest-Warnung**
```
GIVEN: Vorkultur war Tomate (Solanaceae), geplant ist Gurke (Cucurbitaceae)
WHEN: Fruchtfolge-Validierung wird ausgeführt
THEN:
  - System zeigt WARNING (nicht CRITICAL, da verschiedene Familien)
  - Warnung: "Gemeinsames Schädlingsrisiko: Blattläuse, Weiße Fliege (medium)"
  - Quelle: shares_pest_risk-Kante zwischen Solanaceae und Cucurbitaceae
  - Empfehlung: "Schädlingsmonitoring verstärken oder Lamiaceae als Zwischenkultur"
```

**Szenario 8: Familien-Level Mischkultur-Fallback**

> Testszenarien für Mischkultur-Empfehlungen und Kompatibilitäts-Checks: siehe **REQ-028 §10**.

<!-- Quelle: Stammdaten-Scoping v4.0 -->
**Szenario 9: Tenant sieht nur zugewiesene Species**
```
GIVEN: 3 globale Species (Tomate, Cannabis, Basilikum), 2 Tenants
  - Tenant "Gemüsegarten" hat tenant_has_access auf Tomate + Basilikum
  - Tenant "Grow-Op" hat tenant_has_access auf Cannabis
WHEN: Tenant "Gemüsegarten" ruft GET /api/v1/t/gemuese/species ab
THEN:
  - Response enthält nur Tomate + Basilikum (nicht Cannabis)
  - Jede Species enthält has_overlay: false (kein Overlay konfiguriert)
```

**Szenario 10: Tenant-Overlay überschreibt globale Daten**
```
GIVEN: Globale Species "Tomate" mit typical_phase_durations = {vegetative: 30}
  - Tenant "Profi-Farm" hat TenantSpeciesConfig mit custom_phase_durations = {vegetative: 45}
WHEN: Tenant "Profi-Farm" ruft GET /api/v1/t/profi/species/tomato ab
THEN:
  - Response zeigt custom_phase_durations = {vegetative: 45}
  - has_overlay: true
  - custom_notes und tags aus dem Overlay sind enthalten
  - Alle nicht überschriebenen Felder (scientific_name, family, etc.) kommen aus der globalen Species
```

**Szenario 11: Tenant erstellt eigene Species**
```
GIVEN: Tenant "Züchter" mit Admin-Rolle
WHEN: Admin erstellt Species "Hybrid-X" mit origin='tenant'
THEN:
  - Species wird mit tenant_key="zuechter" gespeichert
  - Nur Mitglieder des Tenants "Züchter" sehen diese Species
  - Andere Tenants sehen "Hybrid-X" nicht
```

**Szenario 12: KA-Admin promoted Tenant-Species**
```
GIVEN: Tenant-eigene Species "Super-Tomate" (origin: 'tenant', tenant_key: 'zuechter')
WHEN: KA-Admin führt Promotion durch
THEN:
  - Species wird in-place geändert: origin → 'system', tenant_key → null
  - Species ist jetzt global und kann per tenant_has_access zugewiesen werden
  - Bestehende Referenzen (PlantInstances, PlantingRuns) bleiben intakt
```
<!-- /Quelle: Stammdaten-Scoping v4.0 -->

---

**Hinweise für RAG-Integration:**
- Keywords: Taxonomie, Lebenszyklus, Photoperiodismus, Vernalisation, Dormanz, Fruchtfolge, Mischkultur, Stickstofffixierung, Schädlingsrisiko, Familien-Kompatibilität
- Botanische Fachbegriffe: Binomiale Nomenklatur, Allelopathie, Vernalisation, Photoperiode, Hardiness Zones, Frosttoleranz, Bestäubungstyp, Wurzeltiefe
- Verknüpfung: Basis-Modul für alle REQ-002 bis REQ-012
