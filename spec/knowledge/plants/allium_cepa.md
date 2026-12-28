# Küchenzwiebel — Allium cepa

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Floragard Allium cepa, Bio-Gärtner.de Zwiebeln, Utopia.de, Samen.de Mischkultur

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Allium cepa | `species.scientific_name` |
| Volksnamen (DE/EN) | Küchenzwiebel, Speisezwiebel; Onion | `species.common_names` |
| Familie | Amaryllidaceae | `species.family` → `botanical_families.name` |
| Gattung | Allium | `species.genus` |
| Ordnung | Asparagales | `botanical_families.order` |
| Wuchsform | bulb_geophyte <!-- KORREKTUR #680: an Seed-SSOT angeglichen (vorher herb) --> | `species.growth_habit` |
| Pflanzentyp | `vegetable_leafy` | `species.kc_plant_type` |
| Wurzeltyp | bulbous | `species.root_type` |
| Lebenszyklus | biennial (als Gemüse einjährig kultiviert) | `lifecycle_configs.cycle_type` |
| Phasensequenz | biennial_vernalization | `phase_sequences.name` |
| Blühstrategie (flowering strategy) | monocarpic (blüht einmal, dann Absterben) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | long_day | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 5a–10b | `species.hardiness_zones` |
| Frostempfindlichkeit | half_hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Steckzwiebeln überwintern im Boden bis −10 °C; Winterzwiebeln (Allium fistulosum-Hybriden) härter | `species.hardiness_detail` |
| Heimat | Zentralasien (Iran, Afghanistan) | `species.native_habitat` |
| Allelopathie-Score | 0.3 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | medium_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 5 (Zwiebelwachstum/Bulbing; konsistent mit kühl-Klasse) | `species.base_temp` |
| Dormanz erforderlich (dormancy required) | true (echte Knollendormanz: Rest → Endodormanz → Ökodormanz) | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | true (Blühinduktion im 2. Jahr durch Kälte; im Gemüseanbau einjährig kultiviert, Schossen unerwünscht) | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage (vernalization min days) | 60–120 (≈ 4 °C, 2–4 Monate) | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (critical day length, h) | 13.75–14 (Langtag-Trigger der Zwiebelbildung/Bulbing) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 10–12 (Aussaat in Wärme ab Januar/Februar) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | 0 (verträgt leichten Frost) | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 3, 4, 9, 10 (Frühjahrs-Steckzwiebeln/Saatzwiebeln März–April; Wintersteckzwiebeln September–Oktober, siehe §4.3 Überwinterung) <!-- Quelle: growing-phase-auditor 2026-07 -- Korrektur von '3;4' auf '3;4;9;10'; Herbststeckung war bereits in §4.3 dokumentiert, fehlte aber im KA-Feld; siehe Quellen 16, 18, 19 --> | `species.direct_sow_months` |
| Erntemonate | 6, 7, 8, 9 (Wintersteckzwiebeln Ernte ab Juni, siehe §4.3; Frühzwiebeln/Steckzwiebel Juli, Saatzwiebel August–September) <!-- Quelle: growing-phase-auditor 2026-07 -- Korrektur von '7;8;9' auf '6;7;8;9'; Juni-Ernte der Wintersteckzwiebeln ergänzt; siehe Quellen 16, 18, 19 --> | `species.harvest_months` |
| Blütemonate | 6, 7 (nur im 2. Kulturjahr nach Vernalisation -- Saatzwiebel-/Samenproduktion; im gängigen Gemüseanbau durch Ernte bereits im 1. Jahr üblicherweise vermieden) <!-- Quelle: growing-phase-auditor 2026-07 -- Klarstellung ergänzt, Zahlenwert unverändert bestätigt; siehe Quellen 17, 20 --> | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed, offset (Steckzwiebeln) | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false (in normalen Mengen; roh große Mengen problematisch) | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | alle Teile für Katzen und Hunde (Thiosulfate) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | N-Propyl-Disulfid, Allicin (für Tiere) | `species.toxicity.toxic_compounds` |
| Schweregrad | moderate (für Tiere: severe) | `species.toxicity.severity` |
| Kontaktallergen | true (Zwiebelwasser reizt Augen und Haut) | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | none | `species.pruning_type` |
| Rückschnitt-Monate | — | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | limited (Balkonkästen für Schnittlauchzwiebeln) | `species.container_suitable` |
| Empf. Topfvolumen (L) | 10–20 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 20 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 30–60 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 10–15 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 10–15 cm in Reihe, 25–30 cm Reihenabstand | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | limited | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Lockere, nährstoffreiche Erde, pH 6,0–7,0; gute Drainage | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> (keine artspezifischen Allium-cepa-Werte aus 2 unabhängigen Quellen) | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | full_sun (mind. 6–8 h direkte Sonne; im Schatten Blattmasse statt Zwiebel) | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 30–45 (flachwurzelnd; Hauptwurzelmasse in den oberen 18–20 cm, Maximum bis ~60–76 cm) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (flachwurzelnd, sehr empfindlich gegen nasse Böden/Hypoxie) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Maas-Hoffman a, dS/m) | 1.2 (Bezugsgröße: Substrat-Sättigungsextrakt-ECe, nicht Gießwasser-EC) | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (Maas-Hoffman b, %/dS/m) | 16 (Ertragsrückgang je dS/m oberhalb der Schwelle) | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (soil pH preference, min–max) | 6.0–7.0 | `species.soil_ph_preference` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.8 Saatgut & Keimung (Seed Profile)

<!-- Quelle: seed-profile-backfill 2026-07 -->
| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 10 (unterhalb erfolgt Keimung nur sehr langsam) | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 25 (Optimalbereich 20–25 °C) | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 1.5 (Spanne 1–2 cm je nach Quelle) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 7 (unterer Wert der Spanne 7–14 Tage bei Optimaltemperatur) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 2 (Zwiebelsaatgut zählt zu den kurzlebigsten Kultursaaten; deutlicher Keimfähigkeitsverlust bereits nach 1 Jahr) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | dark (keine Lichtkeimung erforderlich; Saatgut wird ca. 1–2 cm mit Substrat bedeckt) | `species.seed_profile.light_germination` |
| Vorbehandlung | <!-- DATEN FEHLEN: keine Stratifikation/Skarifikation/Einweichen für Zwiebelsaatgut dokumentiert; Direktsaat ohne Vorbehandlung üblich --> | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | 3.5 (Sortenspanne ca. 3.0–4.5 g) | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | 80 (Zieldichte Feldanbau bei Direktsaat; deckt sich mit Pflanzabstand 5–10 cm × 15–20 cm aus §1.6) | `species.seed_profile.sowing_density_per_m2` |

**Quellen (§1.8, je ≥2 unabhängige Quellen pro Wert):**
- Keimtemperatur: [USU Extension — Planting and Spacing](https://extension.usu.edu/vegetableguide/onion/planting-spacing); [Seedsstories — Onion Seeds: 7 Proven Tips For Best Germination Temperature](https://seedsstories.com/onion-seeds-germination-temperatures/)
- Saattiefe: [Hazera Africa — Basic guidelines to soil preparation and onion sowing](https://af.hazera.com/basic-guidelines-to-soil-preparation-and-onion-sowing/) (10–12 mm); [USU Extension — Planting and Spacing](https://extension.usu.edu/vegetableguide/onion/planting-spacing) (~1 cm)
- Tage bis Keimung: [Gardening Tips — Onion Seed Germination, Time, Temperature, Process](https://gardeningtips.in/onion-seed-germination-time-temperature-process); [Agri Farming — Onion Seed Germination, Time, Temperature, Procedure](https://www.agrifarming.in/onion-seed-germination-time-temperature-procedure)
- Keimfähigkeitsdauer: [Journal of Applied and Natural Science — Loss of seed viability in onion (Allium cepa L.) in relation to degradation of lipids during storage](https://journals.ansfoundation.org/index.php/jans/article/view/2431); [ResearchGate — Loss of vigour and viability in aged onion (Allium cepa L.) seeds](https://www.researchgate.net/publication/230582883_Loss_of_vigour_and_viability_in_aged_onion_Allium_cepa_L_seeds)
- Licht-/Dunkelkeimer: [Potato Onion Guy — Onion Seed Planting](https://www.potatoonionguy.com/grow/onion-seed-planting); [Epic Gardening — Do Seeds Need Light to Germinate?](https://www.epicgardening.com/do-seeds-need-light-to-germinate/)
- Tausendkornmasse: [scialert.net — Screening the Local Varieties of Onion (Allium cepa L.) for Seed Production](https://scialert.net/fulltext/?doi=ajps.2003.688.691) (3.0–4.2 g); [Easyseeds — Allium cepa (Onion) Klaria](https://www.easyseeds.eu/en/allium-cepa-onion-klaria/) (~4.5 g)
- Aussaatdichte: [Hazera Africa — Basic guidelines to soil preparation and onion sowing](https://af.hazera.com/basic-guidelines-to-soil-preparation-and-onion-sowing/) (80–90 Pflanzen/m² Zieldichte); [USU Extension — Planting and Spacing](https://extension.usu.edu/vegetableguide/onion/planting-spacing) (Pflanzabstand-Querrechnung ≈ 76–90/m²)
<!-- /Quelle: seed-profile-backfill 2026-07 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 10–15 | `species.spacing_cm` |
| Reihenabstand (cm) | 25–30 | `species.row_spacing_cm` |
| Quelle Abstände | RHS, „Grow your own: Onions“ (Steckzwiebeln 10–15 cm in Reihen 20–30 cm; aus Saat vorgezogene Pflanzen 10 cm in Reihen 25–30 cm), https://www.rhs.org.uk/vegetables/onions/grow-your-own (abgerufen 2026-10-16); LWG Bayern, Merkblatt 2111 „Fruchtfolge für Gemüsebeete“ (2016; Steckzwiebeln 25 cm Reihenabstand, 10 cm in der Reihe), https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/2111-2016.pdf | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | full_sun | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „Grow your own: Onions“ („A warm, sunny spot in well-drained soil is ideal“), https://www.rhs.org.uk/vegetables/onions/grow-your-own (abgerufen 2026-10-16); FiBL/Bioland/KÖN/Bio Austria, „Biologischer Anbau von Zwiebeln“ (2007; „liebt warmes Sommerwetter und viel Licht“), https://www.fibl.org/fileadmin/documents/shop/1436-zwiebeln.pdf | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 7–14 | 1 | false | false | low |
| Sämling / Jungpflanze | 21–42 | 2 | false | false | low |
| Vegetativ (Blattwachstum) | 28–56 | 3 | false | false | medium |
| Zwiebelbildung | 28–56 | 4 | false | true | medium |
| Reife / Einzug | 14–21 | 5 | true | true | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Vegetativ (Blattwachstum)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 400–600 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 18–25 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 (Langtag fördert Zwiebelbildung) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 15–25 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 10–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 55–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.8–1.3 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.7 (kritischer Punkt des stomatären Kollaps, oberhalb des 0.8–1.3-Korridors) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 20–25 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (offenes Tageslicht; nicht mit R:FR-Verhältnis verwechseln) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 5–7 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 200–400 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Zwiebelbildung & Reife

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 400–600 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 18–25 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 20–28 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 15–20 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–65 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 55–70 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 1.0–1.5 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.9 (kritischer Punkt des stomatären Kollaps, oberhalb des 1.0–1.5-Korridors) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 20–27 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (offenes Tageslicht) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 7–10 (Reife: Wasser reduzieren für Lagerqualität) | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 150–300 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| Keimung | 0:0:0 | 0.0 | 6.5 | — | — | — | — | — | — | — | — |
| Sämling | 2:1:1 | 0.8–1.2 | 6.0–7.0 | 80 | 30 | — | 2 | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Vegetativ | 3:1:2 | 1.2–1.8 | 6.0–7.0 | 100 | 40 | 20 | 3 | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Zwiebelbildung | 1:2:3 | 1.5–2.0 | 6.0–7.0 | 100 | 50 | 25 | 2 | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Reife | 0:0:1 | 0.5–1.0 | 6.0–7.0 | — | — | — | — | — | — | — | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 --> Mikronährstoffe (Mn/Zn/Cu/Mo): Keine belegten artspezifischen ppm-Sollwerte für Zwiebel-Nährlösungen aus 2 unabhängigen seriösen Quellen verfügbar; Felder bleiben als `DATEN FEHLEN` markiert statt geschätzt zu werden. <!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.4 Phasenübergangsregeln

| Von → Nach | Trigger | Tage | Bedingungen |
|------------|---------|------|-------------|
| Keimung → Sämling | time_based | 7–14 Tage | Keimblatt sichtbar |
| Sämling → Vegetativ | time_based | 21–42 Tage | Pflanze hat 2–3 Blätter, Pikierbereit |
| Vegetativ → Zwiebelbildung | event_based | Tageslänge >14h | Langtag-Trigger in Norddeutschland ab Juni |
| Zwiebelbildung → Reife | event_based | — | Laub knickt ein, wird gelblich |

### 2.5 Vorzeitiges Schossen

Schosst die Pflanze aus einer der genannten Phasen, ist das vorzeitig und beendet das Erntefenster (REQ-003 E6). Das planmäßige Schossen im zweiten Jahr, nach der Winterruhe, ist davon nicht erfasst. Kamerplanter erkennt es nicht selbst; der Nutzer setzt die Phase von Hand.

| Feld | Wert | KA-Feld |
|------|------|---------|
| Beginn aus Phasen | vegetative | `species.premature_bolting_from_phases` |

| Auslöser | Belegklasse | Quellen |
|----------|-------------|---------|
| Kältereiz nach der Jugendphase | 3/3 | Q4, Q28, Q6, Q5, Q29 |

Die Tageslänge löst das Schossen nicht aus; sie steuert die Zwiebelbildung (Q28). Die Temperatur ist nicht ausreichend belegt (2/3), die Angaben zur Dauer widersprechen sich.

Belegklasse: Zahl der unabhängigen Quellen von drei geforderten; Auswertung in `spec/analysis/agrobiology-premature-bolting-review-3152.md`.

- Q4: Zandstra u. a.: „Commercial Vegetable Recommendations: Onions“, MSU Extension Bulletin E1307, 1996 (Archivkopie), <https://archive.lib.msu.edu/DMC/extension_publications/e1307/E1307-1996.PDF>
- Q28: University of Missouri, Integrated Pest Management: „Why Onions Bolt, Failing to Bulb?“, Missouri Produce Growers Bulletin, 01.11.2010, <https://ipm.missouri.edu/mpg/2010/11/Why-Onions-Bolt-Failing-to-Bulb>
- Q6: Royal Horticultural Society: „Bolting in vegetables“ (o. J.), <https://www.rhs.org.uk/advice/profile?pid=262>
- Q5: Johnson: „Bolting in Spring Planted Vegetables“, University of Delaware Cooperative Extension, Weekly Crop Update, 19.05.2023, <https://sites.udel.edu/weeklycropupdate/?p=22287>
- Q29: NC State Extension: „Bulb Onions“ (o. J.), <https://content.ces.ncsu.edu/publication/bulb-onions>

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Mineralisch

| Produkt | Marke | Typ | NPK | Ausbringrate | Phasen |
|---------|-------|-----|-----|---------|--------|
| Zwiebel- und Knoblauch-Dünger | Compo | base | 7-5-10 | 40–60 g/m² | Pflanzung |
| Kali-Magnesia | K+S | supplement | 0-0-30+10MgO | 30 g/m² | Zwiebelbildung |

#### Organisch

| Produkt | Marke | Typ | Ausbringrate | Saison |
|---------|-------|-----|-------------|--------|
| Kompost | eigen | organisch | 3–4 L/m² | Frühjahr |
| Hornspäne | Oscorna | organisch-N | 60–80 g/m² | Pflanzung |

### 3.2 Besondere Hinweise zur Düngung

Zwiebeln sind Mittelzehrer. Überdüngung (besonders Stickstoff) fördert Blattwachstum auf Kosten der Zwiebelbildung und verschlechtert die Lagerfähigkeit. Kein Frischdünger. Ab der Zwiebelbildungsphase Stickstoff reduzieren und Kalium erhöhen. Frischen Stallmist meiden — erhöht Fäulnis-Risiko.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | outdoor_annual_veg | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 5–7 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | — (einjährig) | `care_profiles.winter_watering_multiplier` |
| Gießmethode | top_water | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Normales Leitungswasser; Staunässe vermeiden | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 21 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3–7 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 7 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Vorkultur (Saatzwiebel) | Aussaat in Anzuchtschalen bei 15–18 °C | mittel |
| Mär–Apr | Steckzwiebeln pflanzen | 5 cm tief, Spitze knapp über dem Boden | hoch |
| Apr | Jäten | Zwiebelfeind Nummer 1 ist Unkraut; regelmäßig jäten | hoch |
| Mai | Hackschicht aufrechterhalten | Lockere Oberfläche gegen Austrocknung | mittel |
| Jun | Langtag beobachten | Zwiebelbildung beginnt selbständig | niedrig |
| Jul | Frühzwiebeln ernten | Steckzwiebeln sind reif wenn Laub knickt | mittel |
| Aug | Haupternte | Saatzwiebeln ernten; 1–2 Wochen nachtrocknen lassen | hoch |
| Sep | Lagerung | Kühl, trocken, luftig einlagern (5–10 °C) | mittel |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 4.3 Überwinterung

Betrifft ausschließlich **Wintersteckzwiebeln** (Sorten wie 'Radar', 'Shakespeare'): Sie werden im Herbst gesteckt und überwintern im Freilandbeet, um eine frühe Ernte im Folgejahr zu liefern. Sommer-Steckzwiebeln und Saatzwiebeln werden dagegen im Sommer geerntet und trocken eingelagert (keine Überwinterung im Beet).

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Einstufung (hardiness rating) | hardy (überwintert im Beet bis ≈ −10 °C; Schutz bei strengerem Frost) | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme (winter action) | mulch | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 11 (5 cm Mulch/Laub/Reisig bzw. Schutzvlies bei drohendem Frost; Mulch nicht an den Zwiebelhals) | `overwintering_profiles.winter_action_month` |
| Frühjahrs-Maßnahme (spring action) | uncover | `overwintering_profiles.spring_action` |
| Frühjahrs-Maßnahme Monat | 3 (Abdeckung entfernen, sobald kein Dauerfrost mehr droht) | `overwintering_profiles.spring_action_month` |
| Winterquartier Temperatur (°C) | im Beet (keine Einlagerung; verträgt bis ≈ −10 °C) | `overwintering_profiles.winter_quarter_temp_c` |
| Winterquartier Licht | Freiland-Tageslicht (kommt mit winterlich wenig Licht aus) | `overwintering_profiles.winter_quarter_light` |
| Winterquartier Gießen | keine Zusatzbewässerung; Staunässe unbedingt vermeiden | `overwintering_profiles.winter_quarter_watering` |

**Steck-/Erntefenster:** Stecken Mitte September–Oktober; Ernte ab Ende Mai/Juni des Folgejahres.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Zwiebelfliege | Delia antiqua | Larven in Zwiebel, Fäulnis; gelbes Laub | root, stem | seedling, vegetative | difficult |
| Thripse | Thrips tabaci | Silbrige Streifen auf Laub, Wachstumsrückstand | leaf | vegetative | medium |
| Zwiebelblattlaus | Neotoxoptera formosana | Gekräuseltes Laub, Honigtau | leaf | vegetative | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Falscher Mehltau | fungal (Peronospora destructor) | Grauer Pilzrasen auf Laub, Einrollen | Feuchtigkeit, kühle Nächte | 7–14 | vegetative |
| Zwiebelbotrytis (Halsgrau) | fungal (Botrytis allii) | Grauer Belag am Blattansatz, Fäulnis | Feuchte, Verletzungen | 5–10 | ripening, storage |
| Zwiebelbrand | fungal (Urocystis cepulae) | Schwarze Streifen in Keimblättern | infizierter Boden | 7–21 | seedling |

### 5.3 Nützlinge

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Steinernema feltiae | Zwiebelfliegen-Larven | 500.000/m² | 7–14 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Insektenschutznetz | cultural | — | Engmaschiges Netz ab Pflanzung | 0 | Zwiebelfliege, Thripse |
| Neemöl | biological | Azadirachtin | Sprühen, 0.5% | 3 | Thripse, Blattläuse |
| Zwiebeln anhäufeln | cultural | — | Lockere Erdschicht über Zwiebeln | 0 | Zwiebelfliege |
| Fruchtfolge | cultural | — | 3 Jahre keine Lauchgewächse | 0 | Boden-Pathogene, Nematoden |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Mittelzehrer |
| Fruchtfolge-Kategorie | Lauchgewächse (Amaryllidaceae/Alliaceae) |
| Empfohlene Vorfrucht | Tomaten, Kohlarten (Starkzehrer) |
| Empfohlene Nachfrucht | Salat, Spinat, Möhren |
| Anbaupause (Jahre) | 3 Jahre selbe Familie |
| Zehrerstufe | medium_feeder |
| Zehrerstufe — Quelle | Südtiroler Bauernbund (INNOProdukte), „Fruchtfolgen im Gemüsebau“ (2022), https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf (Speisezwiebel = Mittelzehrer); Natur im Garten Burgenland / Land NÖ, „Fruchtfolge im Gemüsegarten“ (2022), https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf (Zwiebel = Mittelzehrer); Gegenstimmen: Landwirtschaftskammer NRW, Pressemeldung vom 25.02.2016, https://www.landwirtschaftskammer.de/presse/archiv/2016/aa-2016-06-04.htm (Zwiebeln = Schwachzehrer); FiBL/Bioland/KÖN/Bio Austria, „Biologischer Anbau von Zwiebeln“ (2007), https://www.fibl.org/fileadmin/documents/shop/1436-zwiebeln.pdf (Zwiebeln gelten als Schwachzehrer) |
| Zehrerstufe — Konfidenz | low |
| Stickstofffixierer | false (keine Leguminose; Südtiroler Bauernbund, „Fruchtfolgen im Gemüsebau“ 2022, https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf — Schmetterlingsblütler und Lauchgewächse als getrennte Familien; LKSH, „Fruchtfolge im Garten“, https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf — Hülsenfrüchte und Liliengewächse getrennt geführt) |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: keine Quelle für eine Abweichung vom Familienwert (Amaryllidaceae 4) --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Möhre | Daucus carota | 0.9 | Gegenseitige Schädlingsabwehr (Zwiebelfliege ↔ Möhrenfliege) | `compatible_with` |
| Salat | Lactuca sativa | 0.8 | Platzsparend, keine Konkurrenz | `compatible_with` |
| Tomate | Solanum lycopersicum | 0.7 | Zwiebelduft hält Schädlinge fern | `compatible_with` |
| Spinat | Spinacia oleracea | 0.7 | Gegenseitig förderlich | `compatible_with` |
| Erdbeere | Fragaria × ananassa | 0.8 | Zwiebelduft hält Grauschimmel fern | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Erbse | Pisum sativum | Zwiebelduft hemmt Erbsenwachstum | moderate | `incompatible_with` |
| Bohne | Phaseolus vulgaris | Gegenseitige Wachstumshemmung | moderate | `incompatible_with` |
| Knoblauch | Allium sativum | Gleiche Familie, gleiche Schädlinge; zu dicht = Konkurrenz | mild | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Zwiebel |
|-----|-------------------|-------------|--------------------------|
| Schalotte | Allium cepa var. ascalonicum | Fast identisch | Feineres Aroma, bessere Lagerfähigkeit |
| Lauch | Allium porrum | Gleiche Familie | Kältetoleranter, längere Erntezeit |
| Schnittlauch | Allium schoenoprasum | Gleiche Familie | Perennial, kein Aufwand für Knollen |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,frost_sensitivity,direct_sow_months,harvest_months
Allium cepa,"Küchenzwiebel;Speisezwiebel;Onion",Amaryllidaceae,Allium,biennial,long_day,herb,bulbous,"5a;5b;6a;6b;7a;7b;8a;8b;9a;9b;10a;10b",0.3,"Zentralasien",limited,15,20,60,15,12,no,limited,false,false,medium_feeder,half_hardy,"3;4;9;10","6;7;8;9"
```

### 8.2 Cultivar CSV-Zeilen

```csv
name,parent_species,breeder,breeding_year,traits,days_to_maturity,disease_resistances,seed_type
Stuttgarter Riesen,Allium cepa,–,–,"classic;round;good_storage",120,,open_pollinated
Red Baron,Allium cepa,Bejo,–,"red;medium_early",110,,f1_hybrid
Sturon,Allium cepa,–,–,"long_storage;classic_round",120,,open_pollinated
```

---

## Quellenverzeichnis

1. [Zwiebeln — Der Bio-Gärtner](https://www.bio-gaertner.de/Pflanzen/Zwiebeln) — Anbaupraxis, Bio-Tipps
2. [Zwiebeln pflanzen — Utopia.de](https://utopia.de/ratgeber/zwiebeln-pflanzen-anbauzeit-pflege-und-ernte_76710/) — Anbauzeit, Pflege
3. [Zwiebel-Mischkultur — Samen.de](https://samen.de/blog/mischkultur-mit-zwiebeln-optimale-partnerpflanzen.html) — Mischkultur-Partner
4. [Floragard Allium cepa](https://www.floragard.de/de-de/pflanzeninfothek/pflanze/gemuese/allium-cepa) — Pflegehinweise
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
5. [FAO — Annex 1: Crop salt tolerance data](https://www.fao.org/4/y4263e/y4263e0e.htm) — Salztoleranz Zwiebel: ECe-Schwelle 1.2 dS/m, Slope 16 %/dS/m, Klasse "sensitive" (nach Maas & Hoffman 1977)
6. [Shannon & Grieve — Tolerance of vegetable crops to salinity (USDA-ARS)](https://www.ars.usda.gov/arsuserfiles/20360500/pdf_pubs/P1567.pdf) — Bestätigung Salztoleranz-Parameter Allium cepa (Maas-Hoffman-Modell)
7. [Bulbing in Onions: Photoperiod and Temperature Requirements (Annals of Botany)](https://academic.oup.com/aob/article-abstract/78/4/423/2587501) — kritische Tageslänge ~13.75 h, Bulbing-Schwellenwerte
8. [Growth responses of tropical onion cultivars based on growing degree days (ResearchGate)](https://www.researchgate.net/publication/264893889) — GDD-Basistemperatur ≈ 5 °C für Zwiebelwachstum, C3-Photosynthese
9. [Screening of Onion Genotypes for Waterlogging Tolerance (Frontiers in Plant Science, PMC8766973)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8766973/) — Staunässe-Empfindlichkeit (flachwurzelnd), optimale Wachstumstemperatur 20–25 °C
10. [The root systems of onion and Allium fistulosum (WUR / edepot 121472)](https://edepot.wur.nl/121472) — Wurzeltiefe: Hauptmasse obere 18–20 cm, Maximum bis ~76 cm
11. [Vernalization Responses in Onion — Pre-flowering and Reproductive Phases (ResearchGate)](https://www.researchgate.net/publication/327572392) — Vernalisation (4 °C, 3–4 Monate) als Blühinduktion
12. [A Short Review on Onion Bulb Dormancy Metabolism (Juniper Publishers)](https://juniperpublishers.com/aibm/AIBM.MS.ID.555915.php) — Knollendormanz: Rest → Endodormanz → Ökodormanz
13. [UMN Extension — Growing onions in home gardens](https://extension.umn.edu/vegetables/growing-onions) — Vollsonne-Bedarf, Boden-pH 6.0–7.0
14. [Wintersteckzwiebeln: Anbau & Pflege (beetfreunde.de)](https://www.beetfreunde.de/magazin/wintersteckzwiebeln/) — Überwinterung im Beet bis −10 °C, Mulch/Vlies-Schutz, Steck-/Erntefenster
15. [Wintersteckzwiebeln — ÖKO-TEST](https://www.oekotest.de/freizeit-technik/Wintersteckzwiebeln-Jetzt-pflanzen-im-Fruehjahr-ernten_15838_1.html) — Bestätigung Überwinterungspraxis und Frosttoleranz
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: growing-phase-auditor 2026-07 -->
16. [Autumn Planting Onions — gardenfocused.co.uk](https://gardenfocused.co.uk/vegetable/onions/autumn-plant.php) — Pflanzung Sept.–Okt., Haupternte Juni–Juli des Folgejahres (Überwinterungs-/Wintersteckzwiebeln)
17. [Allium cepa — PFAF (Plants For A Future)](https://pfaf.org/user/plant.aspx?LatinName=Allium+cepa) — "in flower from June to July"; kultivierte Formen sterben nach der Blüte im 2. Jahr ab (biennial in der Kultur)
18. [Overwintering Onions in the UK — mygardeningjourney.com](https://mygardeningjourney.com/2025/09/08/overwintering-onions-uk/) — Steckung Sept.–Okt., Ernte Juni–Juli
19. [Planting onions in the fall — savvygardening.com](https://savvygardening.com/planting-onions-in-the-fall/) — Bestätigung Herbststeckung 4–6 Wochen vor erstem Frost, Frühsommerernte
20. [Allium cepa — pflanzen-lexikon.com](https://www.pflanzen-lexikon.com/index.php?a=allium-cepa&l=de) — "Blütezeit: meist Juni–Juli"; zweijähriger Kulturzyklus (Jahr 1 nur Laub, Überwinterung, Jahr 2 Blütenstand + Spätsommerernte)
<!-- /Quelle: growing-phase-auditor 2026-07 -->
<!-- Quelle: WP 0.5b Steckbrief-Anreicherung 2026-10 -->
21. [RHS — Grow your own: Onions (abgerufen 2026-10-16)](https://www.rhs.org.uk/vegetables/onions/grow-your-own) — Pflanz-/Reihenabstand (Steckzwiebeln, vorgezogene Pflanzen), sonniger Standort
22. [LWG Bayern, Bayerische Gartenakademie — Merkblatt 2111 „Fruchtfolge für Gemüsebeete“ (2016)](https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/2111-2016.pdf) — Steckzwiebeln: Reihenabstand 25 cm, Abstand in der Reihe 10 cm
23. [FiBL/Bioland/KÖN/Bio Austria — Biologischer Anbau von Zwiebeln (Merkblatt 2007)](https://www.fibl.org/fileadmin/documents/shop/1436-zwiebeln.pdf) — Standortansprüche (viel Licht), Zwiebeln = Schwachzehrer, Anbaupause ≥ 4 Jahre nach Zwiebelgewächsen
24. [Südtiroler Bauernbund (INNOProdukte) — Fruchtfolgen im Gemüsebau (2022)](https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf) — Speisezwiebel = Mittelzehrer; Lauchgewächse Anbaupause 4 Jahre; Schmetterlingsblütler als eigene Familie
25. [Natur im Garten Burgenland / Land NÖ — Fruchtfolge im Gemüsegarten (2022)](https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf) — Zwiebel, Lauch, Knoblauch = Mittelzehrer; Kräuter = Schwachzehrer
26. [Landwirtschaftskammer NRW — Fruchtfolge im Gemüsegarten planen (Pressemeldung 25.02.2016)](https://www.landwirtschaftskammer.de/presse/archiv/2016/aa-2016-06-04.htm) — Zwiebeln und Kräuter = Schwachzehrer, Porree = Mittelstarkzehrer
27. [Landwirtschaftskammer Schleswig-Holstein (LKSH) — Fruchtfolge im Garten (PDF, ohne Jahresangabe)](https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf) — Porree = Starkzehrer, Kräuter = Schwachzehrer; Liliengewächse und Hülsenfrüchte als getrennte Familien
<!-- /Quelle: WP 0.5b Steckbrief-Anreicherung 2026-10 -->
