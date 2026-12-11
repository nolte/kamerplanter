# Kaffeepflanze — Coffea arabica

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** [Smart Garden Guide – Coffea arabica](https://smartgardenguide.com/coffee-plant-care-indoors/), [Plantophiles – Coffee Plant Care](https://plantophiles.com/plant-care/coffee-plant-care/), [Bloomscape – Coffee Plant 101](https://bloomscape.com/plant-care-guide/coffee-plant/), [UK Houseplants – Coffee Plants](https://www.ukhouseplants.com/plants/coffee-plants-coffea-arabica)

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Coffea arabica | `species.scientific_name` |
| Volksnamen (DE/EN) | Kaffeepflanze, Arabica-Kaffee; Coffee Plant, Arabian Coffee | `species.common_names` |
| Familie | Rubiaceae | `species.family` → `botanical_families.name` |
| Gattung | Coffea | `species.genus` |
| Ordnung | Gentianales | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | — | `species.kc_plant_type` |
| Wurzeltyp | fibrous | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (mehrjährig wiederholt blühend) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 10a–12b | `species.hardiness_zones` |
| Frostempfindlichkeit | tender | `species.frost_sensitivity` |
| Winterhärte-Detail | Kälteempfindlich; unter 15°C drohen irreversible Blattschäden | `species.hardiness_detail` |
| Heimat | Äthiopien, Jemen (Ursprung), tropisches Hochland | `species.native_habitat` |
| Allelopathie-Score | 0.1 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | medium_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (°C) | 10 | `species.base_temp` |
| Lebensdauer (Jahre) | 30–50 (kultiviert; wirtschaftlich ertragreich 7–20 Jahre) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich | false | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage | — (tropische Art ohne Kältebedarf) | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | — (tagneutral, day_neutral) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: growing-phase-auditor 2026-07-03 (R4/R1-Finding, 3-Quellen-Regel s. Quellenverzeichnis 20-24) -->
| Erster Ertrag (first bearing year) | 3 (früheste Erstblüte/-fruchtansatz im 3. Standjahr; Jahr 1–2 juvenil ohne Blüte, Regelfall 3.–4. Standjahr) | `lifecycle_configs.first_bearing_year` |
<!-- /Quelle: growing-phase-auditor 2026-07-03 -->

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Zimmerpflanze) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Kaffeebohnen erst nach 3–4 Jahren; Reife Okt–Jan) | `species.harvest_months` |
| Blütemonate | 4, 5, 6 (nach Erreichen der Reife ca. 3–4 Jahre) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed, cutting_stem | `species.propagation_methods` |
| Schwierigkeit | moderate | `species.propagation_difficulty` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Bestäuber erforderlich | false | `species.requires_pollinator` |
| Kreuzbefruchtungsgruppe | — (selbstfruchtbar, kein Obst-Fremdbefruchter) | `species.pollinator_group` |
| Empfohlene Befruchter-Sorten | — (selbstfruchtbar, keine Pollenspender-Sorte nötig) | `species.compatible_pollinators` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
> **Freitext-Hinweis Bestäubung:** Coffea arabica ist autogam und in hohem Maße selbstfruchtbar (Selbstbefruchtungsrate ca. 91–96%); die zwittrigen (hermaphroditen) Blüten setzen ohne Fremdbestäuber Frucht an. Insektenbesuch (Honig-/Wildbienen) ist nicht erforderlich, steigert aber nachweislich den Fruchtansatz und Ertrag — dies ist ein Freitext-Hinweis und KEIN Eintrag im Feld `compatible_pollinators`, das ausschließlich Befruchter-Sorten (Cultivars) aufnimmt.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->


### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Blätter, Stängel, unreife Beeren (Kaffeebohnen sind unbedenklich geröstet) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Coffein, Theobromin (in Blättern/Schalen) | `species.toxicity.toxic_compounds` |
| Schweregrad | moderate | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | true | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | spring_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 2, 3 | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | 10–20 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 25 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 60–200 (in Natur bis 900 cm) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 40–100 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | — | `species.spacing_cm` |
| Indoor-Anbau | yes | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | limited | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Saure, humusreiche Erde; pH 6.0–6.5; gute Drainage; z.B. Rhododendronerde + 20% Perlite | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | — <!-- DATEN FEHLEN: kein quellentreuer Coffea-spezifischer Zahlenwert über 2 unabhängige Quellen --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | — <!-- DATEN FEHLEN: kein quellentreuer Coffea-spezifischer Zahlenwert über 2 unabhängige Quellen --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | 30–60 | `species.effective_root_depth_cm` |
| Staunässe-Toleranz | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse | sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | — <!-- DATEN FEHLEN: Coffea nicht in FAO/Maas-Hoffman-Tabelle gelistet --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | — <!-- DATEN FEHLEN: kein Maas-Hoffman-b-Wert für Coffea belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 6.0–6.5 | `species.soil_ph_preference` |

> **Freitext-Hinweis (gehört nicht ins LCP-Feld):** Coffea arabica ist eine ausgesprochene Schattenpflanze (Unterholzart) mit ausgeprägter Schattenanpassung — der Lichtkompensationspunkt ist niedrig und steigt mit zunehmender Anzucht-Lichtintensität. Die Lichtsättigung (light saturation point) liegt je nach Lichtklimatisierung bei ca. 300 µmol/m²/s (schattengezogen) bis 600 µmol/m²/s (sonnengezogen); darüber droht Photoinhibition. Diese Sättigungs- und Optimumwerte sind bewusst NICHT in das Kompensationspunkt-Feld übernommen.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (seed-profile-backfill Batch 5) -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 24 | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 30 | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 2 (nährstoffreiche Anzuchtbeete: 2 cm optimal, statistisch besser als 3 cm; Heimanzucht-Quellen nennen auch ~0.6 cm) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 45 (45–70 Tage bei Samen mit Pergamenthaut/Parchment; Radicula erscheint bereits nach 21–28 Tagen, volle Keimlings-Emergenz dauert deutlich länger) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 0.25 (Kaffeesamen sind recalcitrant/kurzlebig — Keimfähigkeit sinkt bereits nach 3 Monaten deutlich ohne Kühllagerung; unter guten Lagerbedingungen bis zu 6 Monaten [≈0,5 Jahre] erhalten) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | dark | `species.seed_profile.light_germination` |
| Vorbehandlung | presoak (Einweichen in Wasser 24 Std. vor Aussaat; entfernt zusätzlich Fruchtfleisch-Keimhemmstoffe) | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | <!-- DATEN FEHLEN: keine Quelle mit TKG-Wert für Coffea arabica gefunden --> | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | <!-- DATEN FEHLEN: Anzucht erfolgt in Beeten/Töpfen ohne dokumentierte flächenbezogene Aussaatdichte --> | `species.seed_profile.sowing_density_per_m2` |

> **Hinweis:** Kaffeesamen besitzen keine echte Dormanz und keimen prinzipiell sofort nach der Ernte, verlieren aber ihre Keimfähigkeit sehr schnell (kein "trockenlagerbares" orthodoxes Saatgut). Die Radicula-Protrusion erfolgt optimal bei 30 °C im Dunkeln; niedrigere Temperaturen (unter 24 °C) verlängern die Keimzeit auf bis zu 90 Tage.

**Quellen (§1.8):**
- [Scialert — Pre-sowing Treatment of Coffee (Coffea arabica L.) Seeds to Enhance Emergence and Subsequent Growth of Seedlings](https://scialert.net/fulltext/?doi=rjss.2010.218.226) — Einweichen 24 Std., Sowing-Tiefe 2 cm vs. 3 cm, Parchment-Entfernung
- [Wageningen University Repository — Coffee (Coffea arabica cv. Rubi) seed germination: mechanism and regulation](https://edepot.wur.nl/192247) — Radicula-Protrusion bei 30 °C im Dunkeln, Tag 5–6
- [FAO — Arabica coffee manual for Lao PDR](https://www.fao.org/4/ae939e/ae939e04.htm) — Keimdauer 45–70+ Tage bei Pergamenthaut-Samen, 50–90 Tage Keimlings-Emergenz je nach Temperatur
- [ResearchGate — Seed germination performance of nine Arabica coffee varieties after six months storage](https://www.researchgate.net/publication/351000444_Seed_germination_performance_of_nine_Arabica_coffee_Coffea_arabica_L_varieties_under_the_laboratory_condition_after_six_months_of_storage_period) — Keimfähigkeitsverlust nach 3 Monaten ohne Kühllagerung, Erhalt bis 6 Monate möglich
- [ResearchGate — Germination and early seedling growth of three Arabica coffee varieties at four seed soaking water temperatures](https://researchgate.net/publication/370441611_Germination_and_early_seedling_growth_of_three_Arabica_coffee_varieties_at_four_seed_soaking_water_temperatures) — Einweich-Vorbehandlung (presoak), Raumtemperaturwasser optimal
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (seed-profile-backfill Batch 5) -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | — (nicht zutreffend: Zimmerpflanze, keine Beetkultur) | `species.spacing_cm` |
| Reihenabstand (cm) | — (nicht zutreffend: Zimmerpflanze, keine Beetkultur) | `species.row_spacing_cm` |
| Quelle Abstände | — | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | partial_shade | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „Coffea arabica" (Position: Partial shade; Aspect: East- oder West-facing), https://www.rhs.org.uk/plants/4159/wd/details | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 30–60 | 1 | false | false | low |
| Jugendphase | 365–730 (1–2 Jahre) | 2 | false | false | low |
| Vegetativ (Wachstum) | 365–730 (Folgejahre) | 3 | false | false | medium |
| Blüte & Fruchtreife | 270–365 | 4 | false | true | medium |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Vegetativ (Wachstum)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 200–500 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 15–25 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 12–14 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 21–27 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 18–21 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.6–1.0 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.4 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 24–25 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–800 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 5–7 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 300–600 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Blüte & Fruchtreife

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 300–600 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 18–30 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 12–14 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 21–26 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 16–20 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.7–1.1 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.5 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 24–25 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–800 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 4–7 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 400–800 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Keimung | 0:0:0 | 0.0 | 6.0–6.5 | — | — | — | — |
| Jugendphase | 3:1:2 | 0.8–1.2 | 6.0–6.5 | 100 | 50 | — | 3 |
| Vegetativ | 3:1:2 | 1.2–1.8 | 6.0–6.5 | 150 | 60 | — | 3 |
| Blüte & Frucht | 2:2:3 | 1.2–1.8 | 6.0–6.5 | 120 | 60 | — | 2 |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
#### Mikronährstoffe je Phase (Blattgewebe-Suffizienzbereich)

| Phase | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------|----------|----------|----------|
| Jugendphase | 50–200 | 18–25 | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Cu-Suffizienzwert --> | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Mo-Suffizienzwert --> |
| Vegetativ | 50–200 | 18–25 | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Cu-Suffizienzwert --> | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Mo-Suffizienzwert --> |
| Blüte & Frucht | 50–200 | 18–25 | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Cu-Suffizienzwert --> | — <!-- DATEN FEHLEN: kein 2-fach belegter Coffea-Mo-Suffizienzwert --> |

> **Hinweis:** Blattgewebe-Suffizienzbereiche (leaf tissue sufficiency range) nach CTAHR/Hawaii-Kaffeerichtwerten — Mn ist bei niedrigem Substrat-pH toxisch, daher pH 6.0–6.5 einhalten. Bor (B) liegt im Suffizienzbereich 31–50 ppm (kein eigenes KA-Mikronährstofffeld).
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.4 Phasenübergangsregeln

| Von → Nach | Trigger | Tage/GDD | Bedingungen |
|------------|---------|----------|-------------|
| Keimung → Jugendphase | time_based | 30–60 Tage | Keimblätter entfaltet |
| Jugendphase → Vegetativ | time_based | 365–730 Tage | Mehrere Laubblattpaar-Etagen |
| Vegetativ → Blüte | time_based | 1095–1460 Tage (3–4 Jahre) | Pflanze ausreichend groß, Reife |

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Mineralisch (Indoor)

| Produkt | Marke | Typ | NPK | EC/ml/L | Mischpriorität | Phasen |
|---------|-------|-----|-----|---------|-----------------|--------|
| Acidic Plant Fertilizer | Schultz | base | 11-8-11 | 7 Tropfen/L | 1 | vegetativ, blüte |
| Rhododendron-Dünger | Compo | base | 12-4-8 | 5 ml/L | 1 | alle |

#### Organisch (Topf)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Kaffeesatz | — | organisch | 1–2 TL ins Substrat | Frühjahr | medium_feeder |
| Rhododendron-Langzeitdünger | Cuxin | organisch/langsam | 30–50 g/10L Topf | Apr–Sep | medium_feeder |

### 3.2 Düngungsplan

| Woche | Phase | EC (mS) | pH | Produkt A (ml/L) | Hinweise |
|-------|-------|---------|-----|-------------------|----------|
| 1–12 | Keimung/Jugend | 0.8–1.2 | 6.2 | — | Nur bei aktivem Wachstum |
| 13+ | Vegetativ | 1.2–1.8 | 6.2 | 5 | Alle 2–4 Wochen Apr–Sep |
| Blüte | Fruchtphase | 1.2–1.8 | 6.2 | 5 | Regelmäßig, kaliumreich |
| Okt–Feb | Ruhephase | — | — | — | Kein Dünger |

### 3.3 Mischungsreihenfolge

1. Wasser
2. Säuernder Dünger oder Rhododendron-Dünger
3. pH-Kontrolle (Ziel: 6.0–6.5)

### 3.4 Besondere Hinweise zur Düngung

Coffea arabica bevorzugt leicht saure Substrate (pH 6.0–6.5). Normales Leitungswasser (oft pH 7.0+) sollte mit Regenwater gemischt oder leicht angesäuert werden. Gelblich-chlorotische Blätter deuten auf Eisenmangel durch falschen pH hin — Rhododendron-Dünger enthält sequestiertes Eisen.

---

## 4. Pflegehinweise

### 4.1 Care-Profil (KA CareProfile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | tropical | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 6 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 1.5 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | top_water | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Weiches, kalkarmes Wasser; pH 6.0–6.5; Regenwasser ideal | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 14 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3–10 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | 12–18 | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | true | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Ruhephase | Sparsam gießen, nicht düngen, 15–18°C | niedrig |
| Feb–Mär | Rückschnitt | Formschnitt, abgestorbene Äste entfernen | mittel |
| Mär | Umtopfen | In frisches saures Substrat bei Bedarf | mittel |
| Apr | Düngung beginnen | Rhododendron-Dünger oder Azaleendünger | hoch |
| Mai–Sep | Hauptwachstum | Regelmäßig gießen und düngen | hoch |
| Jun–Sep | Beregnung erhöhen | Hohe Luftfeuchtigkeit wichtig (Besprühen) | mittel |
| Okt | Einwintern | Ins Warme, Düngung einstellen | hoch |
| Nov–Dez | Winterpflege | Heller, warmer Standort, sparsam gießen | niedrig |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | frost_free | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | move_indoors | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 9 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | harden_off | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 5 | `overwintering_profiles.spring_action_month` |
| Winterquartier Temp min (°C) | 15 | `overwintering_profiles.winter_quarter_temp_min` |
| Winterquartier Temp max (°C) | 20 | `overwintering_profiles.winter_quarter_temp_max` |
| Winterquartier Licht | bright | `overwintering_profiles.winter_quarter_light` |
| Winter-Gießen | reduced | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Spinnmilben | Tetranychus urticae | Feine Gespinste, gelb-gesprenkelte Blätter | leaf | alle | medium |
| Schildläuse | Coccus hesperidum | Braune Schuppen auf Ästen | stem | alle | difficult |
| Wollläuse | Pseudococcus spp. | Weißer Wollbelag | stem, leaf | alle | medium |
| Blattläuse | Aphis spp. | Deformierte Triebspitzen, Honigtau | stem | vegetative | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Kaffeerost | fungal (Hemileia vastatrix) | Orange-gelbe Pusteln auf Blattunterseite | high_humidity, warm_nights | 7–14 | alle |
| Chlorose | physiological | Gelbe Blätter, grüne Adern | wrong_pH, iron_deficiency | — | alle |
| Wurzelfäule | fungal | Welke, vergilbte Blätter | overwatering | 7–14 | alle |

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Phytoseiulus persimilis | Spinnmilben | 20–50 | 14 |
| Aphidius colemani | Blattläuse | 5–10 | 7–14 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Neemöl | biological | Azadirachtin | Sprühen 0.5% | 0 | Spinnmilben, Wollläuse |
| Eisendünger (chelat) | cultural | EDTA-Eisen | Gießen 2–5 ml/L | 0 | Chlorose |
| Pflanzenstärkungsmittel | biological | Kaliseife | Sprühen 2% | 0 | Blattläuse |

### 5.5 Anfälligkeiten der Art

| Anfälligkeit | Typ | KA-Edge |
|-------------|-----|---------|
| Kaffeerost (Hemileia vastatrix) — C. arabica ist deutlich anfälliger als C. canephora (Robusta) | Krankheit | `susceptible_to` |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Mittelzehrer |
| Fruchtfolge-Kategorie | Zimmerpflanze |
| Empfohlene Vorfrucht | — |
| Empfohlene Nachfrucht | — |
| Anbaupause (Jahre) | — |
| Zehrerstufe | <!-- DATEN FEHLEN: Zimmerpflanze — keine Zehrerstufe in Fruchtfolge-Quellen --> |
| Zehrerstufe — Quelle | <!-- DATEN FEHLEN: keine Quelle, da keine Zehrerstufe belegt --> |
| Zehrerstufe — Konfidenz | <!-- DATEN FEHLEN: keine Zehrerstufe belegt --> |
| Stickstofffixierer | <!-- DATEN FEHLEN: nicht belegt --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: keine Quelle für eine Abweichung vom Familienwert (Rubiaceae: kein Familienwert belegt) --> |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Coffea arabica |
|-----|-------------------|-------------|------------------------------|
| Robusta-Kaffee | Coffea canephora | Gleiche Gattung | Robuster, weniger kälteempfindlich |
| Liberica-Kaffee | Coffea liberica | Gleiche Gattung | Größere Blätter, seltener als Zimmerpflanze |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required
Coffea arabica,Kaffeepflanze;Arabica-Kaffee;Coffee Plant,Rubiaceae,Coffea,perennial,day_neutral,shrub,fibrous,10a;10b;11a;11b;12a;12b,0.1,Äthiopien tropisches Hochland,yes,15,25,200,100,—,yes,limited,false,false
```

---

## Quellenverzeichnis

1. [Smart Garden Guide – Coffea arabica](https://smartgardenguide.com/coffee-plant-care-indoors/) — Indoor Care
2. [Plantophiles – Coffee Plant Care Guide](https://plantophiles.com/plant-care/coffee-plant-care/) — Vollständige Pflegeanleitung
3. [Bloomscape – Coffee Plant 101](https://bloomscape.com/plant-care-guide/coffee-plant/) — Grundpflege
4. [UK Houseplants – Coffea arabica](https://www.ukhouseplants.com/plants/coffee-plants-coffea-arabica) — Detailed Care Guide
5. [Healthy Houseplants – Coffea arabica](https://www.healthyhouseplants.com/indoor-houseplants/coffee-plant-care-guide-growing-coffea-arabica-indoors-and-out/) — Indoor & Outdoor
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
6. [Springer – Shade adaptation of photosynthesis in Coffea arabica (Kumar & Tieszen)](https://link.springer.com/article/10.1007/BF00034977) — C3-Photosynthese, niedriger Lichtkompensationspunkt, Schattenanpassung, Lichtsättigung 300–600 µmol
7. [PMC – Flowering and Fruiting of Coffea arabica: Phenology Perspective](https://pmc.ncbi.nlm.nih.gov/articles/PMC12608170/) — GDD-Basistemperaturen (Tb ~10–12.9 °C), Phänologie
8. [ScienceDirect – Base and upper temperature thresholds for GDD (FAO56rev review)](https://www.sciencedirect.com/science/article/pii/S037837742500469X) — Kaffee Tb 10 °C / TB 32 °C
9. [Epic Gardening – Arabica Coffee Plants](https://www.epicgardening.com/arabica-coffee/) — Lebensdauer (3–100 J., produktiv 7–20 J.), flaches Wurzelsystem, pH 6.0–6.5
10. [MDPI Agronomy – Soil Waterlogging Conditions Affect Coffea arabica](https://www.mdpi.com/2073-4395/12/6/1270) — hohe Staunässe-Empfindlichkeit
11. [ScienceDirect – Drought-tolerant coffee and waterlogging tolerance](https://www.sciencedirect.com/science/article/abs/pii/S0098847220303373) — Coffea sehr staunässeempfindlich
12. [ResearchGate – Root biomass of a coffee agroforestry system (Costa Rica)](https://www.researchgate.net/publication/306435164) — 75 % Feinwurzelmasse in oberen 60–70 cm, Konzentration in oberen 30 cm
13. [Cambridge – Photosynthesis in Coffea arabica I: Light and Temperature](https://www.cambridge.org/core/journals/experimental-agriculture/article/abs/photosynthesis-in-coffea-arabica-i-effects-of-light-and-temperature/A818E778814C05FE50543910CCA6BA49) — Netto-Photosynthese-Optimum ~24–25 °C
14. [BioOne – Stomatal/photochemical limitations under elevated temperatures (Coffea spp.)](https://bioone.org/journals/crop-and-pasture-science/volume-69/issue-3/CP17044/) — Photosynthese sinkt >25 °C, Stomatakontrolle (VPD-Sensitivität)
15. [PFAF – Coffea arabica Plant Database](https://pfaf.org/user/Plant.aspx?LatinName=Coffea+arabica) — Halbschatten (partial_shade), pH-Vorzug, Feuchtebedarf
16. [Siatec – Arabica Coffee: hermaphrodite flowers and self-fertility](https://www.siatecbrasil.com.br/en/arabica-coffee-hermaphrodite-flowers-and-self-fertility/) — Selbstfruchtbarkeit (91–96 % Autogamie)
17. [American Journal of Botany – Bee pollination and fruit set of Coffea arabica](https://bsapubs.onlinelibrary.wiley.com/doi/10.3732/ajb.90.1.153) — Insektenbesuch steigert Fruchtansatz, dennoch selbstfruchtbar
18. [CTAHR Hawaii – Growing Coffee in Hawaii (Plant Tissue Sufficiency)](https://www.ctahr.hawaii.edu/oc/freepubs/pdf/coffee08.pdf) — Blattgewebe-Suffizienz: Mn ~50–200, Zn 18–25, B 31–50 ppm
19. [FAO – Annex 1. Crop salt tolerance data](https://www.fao.org/4/y4263e/y4263e0e.htm) — Coffea NICHT in Maas-Hoffman-Tabelle gelistet (ECe/Slope daher unbelegt)
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: growing-phase-auditor 2026-07-03 (§1.1 first_bearing_year, §1.2 bloom_months Verifikation) -->
20. [NC State Extension Gardener Plant Toolbox – Coffea arabica](https://plants.ces.ncsu.edu/plants/coffea-arabica/) — Blüte Mai–Jun (late spring–early summer), Erstblüte/-frucht 3–4 Jahre nach Pflanzung, Blattfall unter 55 °F, Zone 10a–12b
21. [Plantophiles – Coffee Plant Care Guide](https://plantophiles.com/plant-care/coffee-plant-care/) — Blüte im Frühjahr, Blühreife nach 3–4 Jahren
22. [Bloomscape – Coffee Plant 101](https://bloomscape.com/plant-care-guide/coffee-plant/) — Fruchtansatz nach 3–5 Jahren, produktiv bis ~50 Jahre
23. [Smart Garden Guide – Coffee Plant Care Indoors](https://smartgardenguide.com/coffee-plant-care-indoors/) — Blüte im Frühjahr, keine Beeren vor dem 3.–4. Standjahr
24. [Healthy Houseplants – Coffee Plant Care Guide](https://www.healthyhouseplants.com/indoor-houseplants/coffee-plant-care-guide-growing-coffea-arabica-indoors-and-out/) — Fruchtansatz nach 3–5 Jahren, Blüte nach der Regenzeit, kurze Blühdauer
25. [RHS – Coffea arabica Plant Details](https://www.rhs.org.uk/plants/4159/coffea-arabica/details) — Blüte in Blattachseln im Sommer ab ca. 4 Jahren, Härtegrad H1a (Winterschutz > 15 °C)
26. [UK Houseplants – Coffee Plants (Coffea arabica)](https://www.ukhouseplants.com/plants/coffee-plants-coffea-arabica) — Blüte im Frühsommer (mehrere Wochen), Blattschäden irreversibel unter 15 °C, H1a
27. [Epic Gardening – Arabica Coffee Plants](https://www.epicgardening.com/arabica-coffee/) — Blüte Frühjahr/Sommer, Fruchtbildung 3–5 Jahre, Vermehrung via Samen (Keimung 6–8 Wochen) und Stecklinge (Bewurzelung wenige Monate)
28. [RHS – Coffea arabica Plant Details (Position/Aspect)](https://www.rhs.org.uk/plants/4159/wd/details) — Lichtanspruch (Position: Partial shade; Aspect: East- oder West-facing)
<!-- /Quelle: growing-phase-auditor 2026-07-03 -->
