# Sorghum / Hirse — Sorghum bicolor

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-28
> **Quellen:** USDA PLANTS Database, FAO Sorghum Crop Profile, University of Nebraska-Lincoln Extension, ICRISAT (International Crops Research Institute for Semi-Arid Tropics), Bayerische LfL Sorghumhirse

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Sorghum bicolor | `species.scientific_name` |
| Volksnamen (DE/EN) | Sorghum, Mohrenhirse, Großhirse; Sorghum, Great Millet, Guinea Corn | `species.common_names` |
| Familie | Poaceae | `species.family` → `botanical_families.name` |
| Gattung | Sorghum | `species.genus` |
| Ordnung | Poales | `botanical_families.order` |
| Wuchsform | grass <!-- KORREKTUR #680: an Seed-SSOT angeglichen (vorher herb) --> | `species.growth_habit` |
| Pflanzentyp | — | `species.kc_plant_type` |
| Wurzeltyp | fibrous | `species.root_type` |
| Lebenszyklus | annual | `lifecycle_configs.cycle_type` |
| Photoperiode | short_day | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c4 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 10 | `species.base_temp` |
| Lebensdauer (Jahre) | — (einjährig/annuell; stirbt bei Frost) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false (tropische C4-Pflanze ohne Kältebedarf) | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage | — | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (critical day length, h) | 12.5 (fakultativer Kurztagblüher; Blüteninduktion bei Tageslänge ≤ ca. 12,5 h; moderne Kornsorten teils photoperiode-insensitiv) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

**GDD-Basistemperatur-Hinweis:** Die GDD-Basistemperatur (base temp) der Hauptwuchsphase beträgt 10 °C (= 50 °F) — Standardwert für wärmeliebende C4-Sommerkulturen (Mais, Sorghum, Zuckermais). Dies ist die Wuchs-GDD-Basis, NICHT die höhere Keim-Mindestbodentemperatur (15 °C). Konsistent mit optimaler Wachstumstemperatur 25–35 °C (§1.1 Winterhärte-Detail). <!-- Quelle: Steckbrief-Erweiterung 2026-06 -->

**Photoperiode-Hinweis:** Sorghum ist ein fakultativer Kurztagblüher (facultative short-day plant): Langtag verzögert die Blüte, Kurztag (≤ ca. 12,5 h) beschleunigt sie. Die Photoperiode-Sensitivität wird erst nach der ca. 14–21-tägigen Juvenilphase wirksam. Viele moderne Kornsorghum-Sorten sind züchterisch photoperiode-insensitiv (reduzierte Ma-Gene), weshalb in Mitteleuropa-Anbau die Blüte primär temperatur-/GDD-getrieben erfolgt. Die Einstufung `short_day` bleibt für die Art (Wildform/klassische Sorten) korrekt. <!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| USDA Zonen | 7a–11b | `species.hardiness_zones` |
| Frostempfindlichkeit | tender | `species.frost_sensitivity` |
| Winterhärte-Detail | Frostempfindlich; Keimtemperatur min. 15°C (Bodentemperatur); optimale Wachstumstemperatur 25–35°C; stirbt bei Frost; in Mitteleuropa als Sommerkorn ab Ende Mai | `species.hardiness_detail` |
| Heimat | Nordostafrika (Äthiopien, Sudan); domestiziert ca. 3000–4000 v. Chr. | `species.native_habitat` |
| Allelopathie-Score | 0.4 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | heavy_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | true | `species.green_manure_suitable` |

**Allelopathie-Hinweis:** Sorghum bildet Sorgoleone (allelochemischer Stoff) im Wurzelsekret — hemmt Unkrautkeimung wirksam. Als Mulch und Gründüngung daher als natürlicher Unkrautunterdrücker wertvoll. Effekt hält 2–4 Wochen nach Einarbeitung an.

**C4-Photosynthese:** Sorghum nutzt C4-Metabolismus — extrem effiziente Wassernutzung und Hitzetoleranz. Bei 35°C Tageshöchsttemperatur wächst Sorghum stärker als Mais. Ideal für trockene Standorte.

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 3–4 (Anzucht im Warmhaus; Umpflanzen nach Frostende) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | 14–21 (Bodentemperatur mind. 15°C; besser 18°C) | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 5, 6 | `species.direct_sow_months` |
| Erntemonate | 9, 10 | `species.harvest_months` |
| Blütemonate | 8, 9 | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true (Jungpflanzen und gestresste Pflanzen; Dhurrin-Hydrolyse zu HCN) | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true (Jungpflanzen und gestresste Pflanzen; Dhurrin-Hydrolyse zu HCN) | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Jungpflanzen (Dhurrin; cyanogenes Glycosid; bei Stress oder Frost; Weidehaltung beachten) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Dhurrin (cyanogenes Glycosid; v.a. in Jungpflanzen und Stresssituationen) | `species.toxicity.toxic_compounds` |
| Schweregrad | moderate (nur Jungpflanzen / Stresssituation; ausgereifte Körner unbedenklich) | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | true (Gräser-Pollen) | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | after_harvest | `species.pruning_type` |
| Rückschnitt-Monate | 9, 10 | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | limited | `species.container_suitable` |
| Empf. Topfvolumen (L) | 20–40 (sehr tiefe Wurzeln) | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 40 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 100–400 (sortenabhängig) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 30–60 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 30–60 × 70–90 cm Reihenabstand | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | no | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false (hohe Sorten windgefährdet; aber Selbststützer) | `species.support_required` |
| Substrat-Empfehlung (Topf) | Lehmige Erde; pH 5,5–7,5; tiefe Töpfe; trockenheitstolerante Erde | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | full_sun | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | 100–200 (Primärwurzel 100–150 cm, Sekundärsystem bis ~200 cm; max. ~185 cm) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (staunässeempfindlich; mind. 30 frostfreie/staufreie Tage nach Auflauf nötig) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | moderately_tolerant | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m) | 6.8 (Substrat-ECe, Maas-Hoffman a; nicht Gießwasser-EC) | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | 16 (Maas-Hoffman b) | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 5.5–7.5 | `species.soil_ph_preference` |

**Lichtkompensationspunkt-Hinweis:** Sorghum ist ein lichtbedürftiger C4-Crop mit hohem Lichtsättigungspunkt und ausgeprägter Schattenintoleranz (full_sun). Ein belegter Zahlenwert für den Licht-Kompensationspunkt (PPFD, Netto-Photosynthese = 0) in µmol/m²/s war über zwei unabhängige seriöse Quellen nicht auffindbar — daher als DATEN FEHLEN markiert (nicht zu verwechseln mit dem niedrigen CO₂-Kompensationspunkt ~0–10 ppm, der ein anderes Maß ist).

**Salztoleranz-Hinweis:** Maas-Hoffman-Parameter (FAO Annex 1): Schwelle a = 6,8 dS/m bezogen auf den ECe des gesättigten Substrat-Extrakts (NICHT die Gießwasser-EC), darüber 16 % Ertragsverlust je dS/m. Die Einstufung moderately_tolerant (MT) passt zur Schwelle (> 6 dS/m). <!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Batch 11, Issue #301 seed-profile-backfill) -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 15 (Mindest-Bodentemperatur für zuverlässiges Feldauflaufen) | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 27 | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 5 (Spanne 5–7; optimale Feld-Saattiefe für Kornsorghum) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 5 (unterer Wert; Spanne 5–15 je nach Bodentemperatur/-feuchte) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 5 (Spanne 5–10 bei kühler, trockener, dunkler Lagerung) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | <!-- DATEN FEHLEN: kein artspezifischer Beleg aus zwei unabhängigen Quellen zur Licht-/Dunkelkeimung; Saatgut wird praxisüblich abgedeckt (5–7 cm), was auf Dunkelkeimung/Indifferenz hindeutet, aber nicht explizit belegt ist --> | `species.seed_profile.light_germination` |
| Vorbehandlung | keine (kein Stratifizierungs- oder Skarifizierungsbedarf bei domestizierten Kornsorghum-Sorten belegt) | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | 25 (Spanne 21–30; Cross-Check über TKW-Literatur und Saatgutgrößen-Katalogdaten 9.000–22.000 Korn/lb konsistent) | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | 25 (Spanne 21–30, umgerechnet aus 210.000–300.000 Pflanzen/ha Feldversuchsdichten) | `species.seed_profile.sowing_density_per_m2` |

**Quellen (§1.8):** [Sorghum Seed Germination (Jowar) — Agri Farming](https://www.agrifarming.in/sorghum-seed-germination-jowar-period-procedure) (Keimtemperatur/-dauer, Bodentemperatur-Schwelle); [Sorghum Growth Stages — Bayer Crop Science](https://www.cropscience.bayer.us/articles/bayer/sorghum-growth-stages) und [Sorghum Growth Management Guide — EOS](https://eos.com/crop-management-guide/sorghum-growth-stages/) (Auflaufzeit 3–10 Tage, Saattiefe); [Thousand Kernel Weight — Alberta Grains](https://www.albertagrains.com/the-growing-point/articles-library/thousand-kernel-weight) und [Grain Sorghum Planting Rate Considerations — Pioneer](https://www.pioneer.com/us/agronomy/planting_rate.html) (TKW-Cross-Check via Korn/lb); [Sorghum Seeding Rates — Sorghum Checkoff](https://www.sorghumcheckoff.com/agronomy-insights/sorghum-seeding-rates/) und [Grain Sorghum Row Spacing, Plant Population — NMWRRI](https://nmwrri.nmsu.edu/footer_pages/nm-wrri-library-database-files/wrri-library-pdfs/wrrilibrary1/001088.pdf) (Pflanzdichte 210.000–300.000/ha); [Long-Term Storage and Longevity of Orthodox Seeds — PMC systematic review](https://pmc.ncbi.nlm.nih.gov/articles/PMC7347988/) und [Seed viability of sorghum active collection — ResearchGate/genebank data](https://www.researchgate.net/figure/Seed-viability-of-sorghum-active-collection-from-27-years-of-regeneration-conserved-in_tbl1_26628879) (Keimfähigkeitsdauer 5–10 Jahre, Genbank->85 % Viabilität nach 5–21 Jahren).
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: keine gelesene Quelle nennt den Abstand in der Reihe als cm-Wert (nur Saatstärke 25 Körner/m² LTZ bzw. 35–40 Körner/m² TFZ) --> | `species.spacing_cm` |
| Reihenabstand (cm) | 30–50 | `species.row_spacing_cm` |
| Quelle Abstände | LTZ Augustenberg, „Zuckerhirse“ (Saatstärke 25 Körner/m²; „Reihenabstand: 30-50 cm“), https://ltz.landwirtschaft-bw.de/,Len/Kulturpflanzen/Zuckerhirse; TFZ Bayern, Sorghum-Sortenvergleich 2018 („Reihenweiten unter 50 cm bieten einen zügigeren Reihenschluss“, TFZ nutzt 37,5 cm), https://www.tfz.bayern.de/mam/cms08/rohstoffpflanzen/dateien/19pfr002_mb_bayernweiter_sorghum-sortenvergleich_2018_tfz.pdf | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | <!-- DATEN FEHLEN: keine gelesene Quelle --> | `species.shade_tolerance` |
| Quelle Lichtbedarf | NC State Extension, Plant Toolbox „Sorghum bicolor“, https://plants.ces.ncsu.edu/plants/sorghum-bicolor/ — Feld „Light“: „Full sun (6 or more hours of direct sunlight a day)“ als einzige Stufe; Seite führt zudem „shade intolerant“. Zuordnung: einzige genannte Stufe → `full_sun`. (Hinweis: eine zweite Fachquelle wurde nicht gelesen; Wert stützt sich auf diese eine Universitätsquelle.) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 5–10 | 1 | false | false | low |
| Sämling | 14–21 | 2 | false | false | low |
| Vegetativ / Bestockung | 30–60 | 3 | false | false | high |
| Rispenschieben / Blüte | 20–30 | 4 | false | false | low |
| Kornfüllung | 25–35 | 5 | false | false | medium |
| Reife | 14–21 | 6 | true | true | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Keimung

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 0–200 | `requirement_profiles.light_ppfd_target` |
| Temperatur Tag (°C) | 22–35 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 18–28 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–80 | `requirement_profiles.humidity_day_percent` |
| VPD-Ziel (kPa) | 0.5–1.0 | `requirement_profiles.vpd_target_kpa` |
| Gießintervall (Tage) | 2–3 | `requirement_profiles.irrigation_frequency_days` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.3 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 30–35 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (offenes Tageslicht/Freiland-Vollsonne) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

#### Phase: Vegetativ / Bestockung

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 500–1000 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 25–45 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | >12 (Langtagbedingungen verzögern Blüte; Kurztagblüher) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 28–38 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 20–28 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–70 | `requirement_profiles.humidity_day_percent` |
| VPD-Ziel (kPa) | 0.8–1.8 | `requirement_profiles.vpd_target_kpa` |
| Gießintervall (Tage) | 7–14 (sehr trockenheitstolerant) | `requirement_profiles.irrigation_frequency_days` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 2.1 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 30–35 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (offenes Tageslicht/Freiland-Vollsonne) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

#### Phase: Blüte

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 600–1200 | `requirement_profiles.light_ppfd_target` |
| Photoperiode (Stunden) | ≤12 (Kurztagbedingungen für Blüteninduktion) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 25–35 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 20–25 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–65 | `requirement_profiles.humidity_day_percent` |
| VPD-Ziel (kPa) | 1.0–1.8 | `requirement_profiles.vpd_target_kpa` |
| Gießintervall (Tage) | 5–10 | `requirement_profiles.irrigation_frequency_days` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 2.1 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 30–35 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (offenes Tageslicht/Freiland-Vollsonne) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) |
|-------|----------------|---------|-----|----------|----------|
| Keimung | 0:0:0 | 0.0 | 5.5–7.5 | — | — |
| Sämling | 2:1:2 | 0.6–1.0 | 5.5–7.5 | 60 | 25 |
| Vegetativ | 4:1:3 | 1.2–2.0 | 5.5–7.5 | 120 | 50 |
| Blüte | 1:2:3 | 1.0–1.8 | 5.5–7.5 | 100 | 50 |
| Reife | 0:1:2 | 0.6–1.0 | 5.5–7.5 | 60 | 30 |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoffe je Phase (Mn/Zn/Cu/Mo, ppm):** Belegte Phasen-Sufficiency-Ranges für Mangan, Zink, Kupfer und Molybdän (`nutrient_profiles.manganese_ppm` / `zinc_ppm` / `copper_ppm` / `molybdenum_ppm`) waren über zwei unabhängige seriöse Quellen nicht eindeutig auffindbar — daher <!-- DATEN FEHLEN -->. Auffindbar waren lediglich kritische Blatt-Mangelschwellen (z. B. Mn-Blattkritikwert ~10–15 ppm im Booting-Stadium, University of Nebraska-Lincoln), die jedoch Defizienz-Grenzwerte und keine phasenbezogenen Nährlösungs-ppm darstellen. Zink ist neben Eisen der praktisch wichtigste Mikronährstoff bei Sorghum; übrige Mikronährstoffe sind bei Sorghum selten ertragslimitierend. <!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Mineralisch

| Produkt | Marke | Typ | NPK | Ausbringrate | Phasen |
|---------|-------|-----|-----|-------------|--------|
| Kalkammonsalpeter | diverse | Granulat | 27-0-0 | 30–50 g/m² | Vegetativ |
| NPK-Volldünger | diverse | Granulat | 14-14-14 | 30–50 g/m² | Grunddüngung |

#### Organisch

| Produkt | Marke | Typ | Ausbringrate | Saison |
|---------|-------|-----|-------------|--------|
| Hornmehl | diverse | organisch | 60–100 g/m² | Vor Saat |
| Kompost | eigen | organisch | 4–6 L/m² | Herbst/Frühjahr |

### 3.2 Besondere Hinweise zur Düngung

Sorghum hat einen sehr hohen Kalium-Bedarf. Trockenheitstoleranz bedeutet NICHT Nährstofftolerant — bei ausreichender Wasserversorgung ist der Nährstoffbedarf hoch. Überzeugend hohe Stickstoffeffizienz im Vergleich zu Mais.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | outdoor_annual_veg | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 7–14 (sehr trockenheitstolerant) | `care_profiles.watering_interval_days` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Düngeintervall (Tage) | 21–28 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 5–9 | `care_profiles.fertilizing_active_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Apr | Anzucht | Vorkultur im Warmhaus (28–32°C); Saattiefe 2–3 cm | mittel |
| Mai–Jun | Auspflanzung | Nach letztem Frost; Bodentemperatur >15°C | hoch |
| Jul | Düngung | N-Gabe zur Rispenschiebung vorbereiten | mittel |
| Aug–Sep | Blüte / Rispenschieben | Beobachtung; Vogelschutz (Vögel lieben Rispenhirse) | mittel |
| Sep–Okt | Ernte | Körner hart und trocken; Rispen schneiden | hoch |
| Okt–Nov | Einarbeitung | Biomasse hacken und einarbeiten; Sorgoleone-Effekt nutzen | niedrig |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen |
|-----------|-------------------|----------|------------------|------------------|
| Blattläuse | Schizaphis graminum | Kolonien; Gelbfärbung | Blatt | Sämling, Vegetativ |
| Hirse-Bohrwurm | Busseola fusca | Totes Herz; Fraß im Halm | Trieb, Halm | Sämling |
| Stare / Vögel | Sturnus vulgaris | Körnerfrass an der Rispe | Rispe | Reife |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser |
|-----------|-----------|----------|----------|
| Sorghumrost | fungal (Puccinia purpurea) | Rote-braune Pusteln auf Blättern | feucht-warm |
| Kornmutternkrankheit | fungal (Sporisorium spp.) | Befallene Körner durch Pilz ersetzt | Saatgutbefall |
| Echter Mehltau | fungal (Blumeria graminis) | Weißgrauer Belag | trocken-warm |

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Saatgutbeizung | chemical | Fludioxonil | Beize | — | Kornmuttern |
| Vogelschutznetze | cultural | — | Rispe abnetzen | 0 | Vögel |
| Resistente Sorten | cultural | — | Sortenwahl | 0 | Rost, Mehltau |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 5.4 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate/m² | Etablierungszeit |
|----------|--------------------|----------------|-----------------|------------------|
| Blattlaus-Schlupfwespe | Aphidius colemani | Blattläuse (Schizaphis graminum) | 0,5–1 Tier/m² (kurativ höher) | 2–3 Wochen |
| Blattlaus-Gallmücke | Aphidoletes aphidimyza | Blattläuse (Schizaphis graminum) | 1–4 Tiere/m² | 2–3 Wochen |

**Hinweis:** Nützling-Wirt-Zuordnung fachlich auf den Hauptschädling Blattläuse abgestimmt (Aphidius/Aphidoletes → Blattläuse). Im Freiland fördern blühende Säume (z. B. Sesam als Begleitkultur, §6.2) zusätzlich aphidophage Schwebfliegen und Marienkäfer. <!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Starkzehrer |
| Fruchtfolge-Kategorie | Getreide / Hirse (Poaceae) |
| Empfohlene Vorfrucht | Leguminosen (Soja, Erbse); Raps |
| Empfohlene Nachfrucht | Hülsenfrüchte; Gemüse; Leguminosen |
| Anbaupause (Jahre) | 2–3 Jahre auf gleichem Standort |
| Zehrerstufe | heavy_feeder |
| Zehrerstufe — Quelle | LTZ Augustenberg, „Zuckerhirse“ („relativ hoher Nährstoffbedarf … ca. 150-200 kg N/ha, 250 kg K2O/ha, 100 kg P2O5/ha“), https://ltz.landwirtschaft-bw.de/,Len/Kulturpflanzen/Zuckerhirse; TFZ Bayern, Sorghum-Sortenvergleich 2018 (Stickstoff-Bedarfswert 200 kg N/ha, 130 kg N/ha ausreichend; N-Bedarfswert 30 % geringer als Mais), https://www.tfz.bayern.de/mam/cms08/rohstoffpflanzen/dateien/19pfr002_mb_bayernweiter_sorghum-sortenvergleich_2018_tfz.pdf; EIP LUPI-HIRSE-Huhn, Anbauanleitung Körnerhirse 2022 („mittlere Maisdüngung“: 120 kg N/ha), https://www.oekolandbau.rlp.de/Internet/global/Themen.nsf/fa66e38445c2c72cc1258155002a789b/411d5cf0be883720c12589400039cbae/$FILE/Anbaubeschreibung%20Sorghum_%202022.pdf. Hinweis: Ackerbau-Quellen ohne Zehrerklassen-Begriff; Einstufung aus Nährstoffbedarf abgeleitet, daher schwach |
| Zehrerstufe — Konfidenz | low (Ackerbau-Quellen ohne Zehrerklasse, Einstufung indirekt aus kg N/ha; TFZ: Bedarf 30 % unter Mais) |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle nennt für die Art eine Stickstofffixierung bzw. deren Fehlen; Wert bleibt null --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: kein Zahlenwert. LTZ Augustenberg („selbstverträglich, lässt sich gut in Fruchtfolgen integrieren“), https://ltz.landwirtschaft-bw.de/,Len/Kulturpflanzen/Zuckerhirse; EIP LUPI-HIRSE-Huhn 2022 („selbstverträglich“), https://www.oekolandbau.rlp.de/Internet/global/Themen.nsf/fa66e38445c2c72cc1258155002a789b/411d5cf0be883720c12589400039cbae/$FILE/Anbaubeschreibung%20Sorghum_%202022.pdf; KONFLIKT mit Bestandswert 6.1 (2–3 Jahre); Wert bleibt null --> |

**Besonderheit Unkrautunterdrückung:** Sorghum-Biomasse (Mulch, Stroh) hemmt Unkrautkeimung durch Sorgoleone. Bei Einarbeitung als Gründüngung auf nächste Folgekulturen achten — Keimhemmung kann auch Nutzpflanzen betreffen (Möhren, Zwiebeln empfindlich).

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Sojabohne | Glycine max | 0.8 | Klassisches Getreide-Leguminosen-Gemenge; N-Fixierung | `compatible_with` |
| Schwarzaugenbohne | Vigna unguiculata | 0.8 | Trockenheitstolerantes Gemenge; tropisch | `compatible_with` |
| Sesam | Sesamum indicum | 0.7 | Trockenheitsangepasstes Gemenge; Insektenweide | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Möhre | Daucus carota | Sorgoleone hemmt Möhrenkeimung | moderate | `incompatible_with` |
| Kopfsalat | Lactuca sativa | Sorgoleone-Hemmung | moderate | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Sorghum |
|-----|-------------------|-------------|--------------------------|
| Mais | Zea mays | C4-Getreide; Sommeranbau | Höherer Kornertrag in Mitteleuropa |
| Rispenhirse | Panicum miliaceum | Kleines Korn; hitzetolerant | Frühere Reife; glutenfreies Korn |
| Zuckerhirse | Sorghum bicolor var. saccharatum | Unterart | Zuckerreicher Stängel für Saft/Sirup |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,direct_sow_months,harvest_months,bloom_months
Sorghum bicolor,"Sorghum;Mohrenhirse;Großhirse;Great Millet;Guinea Corn",Poaceae,Sorghum,annual,short_day,herb,fibrous,"7a;7b;8a;8b;9a;9b;10a;10b;11a;11b",0.4,"Nordostafrika",limited,no,no,false,false,heavy_feeder,true,tender,"5;6","9;10","8;9"
```

### 8.2 Cultivar CSV-Zeilen

```csv
name,parent_species,traits,days_to_maturity,seed_type
Biomass 133,Sorghum bicolor,"biomass_type;tall;high_yield;drought_tolerant",120,hybrid
BMR-6,Sorghum bicolor,"forage_type;low_lignin;digestible",110,open_pollinated
Bepari,Sorghum bicolor,"grain_sorghum;medium_tall;early",105,open_pollinated
```

---

## Quellenverzeichnis

1. [ICRISAT Sorghum](https://www.icrisat.org/crop/sorghum/) — Taxonomie, Eigenschaften, globale Anbau
2. [USDA PLANTS — Sorghum bicolor](https://plants.usda.gov/plant-profile/SOBI2) — Taxonomie
3. [University of Nebraska Extension — Sorghum Production](https://extension.unl.edu) — Nährstoffbedarf
4. [FAO Sorghum Crop Profile](https://www.fao.org/sorghum) — Globale Anbausysteme
5. [Bayerische LfL — Sorghumhirse](https://www.lfl.bayern.de/ipz/getreide) — Mitteleuropa-Anbau
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
6. [FAO — Annex 1. Crop salt tolerance data](https://www.fao.org/4/y4263e/y4263e0e.htm) — Maas-Hoffman Salztoleranz: ECe-Schwelle 6,8 dS/m, Slope 16 %/dS/m, Rating MT (moderately tolerant)
7. [FAO Land & Water — Sorghum (crop water information)](https://www.fao.org/land-water/databases-and-software/crop-information/sorghum/en/) — Effektive Wurzeltiefe (Primärwurzel 1–1,5 m, Sekundärsystem bis 2 m), Wasserextraktion
8. [Purdue Extension — Understanding Growing Degree Days](https://extension.purdue.edu/news/county/whitley/2025/08/understanding-growing-degree-days.html) — GDD-Basistemperatur 50 °F (10 °C) für Sorghum/Mais
9. [Penn State Extension — Understanding Growing Degree Days](https://extension.psu.edu/understanding-growing-degree-days) — GDD-Basis warm-season crops (Sorghum 10 °C)
10. [Murdy & Yeo / NCBI PMC — Photoperiod response and floral transition in sorghum](https://pmc.ncbi.nlm.nih.gov/articles/PMC5225928/) — Sorghum fakultativer Kurztagblüher, kritische Tageslänge ~12,5 h, Photoperiode-insensitive Sorten
11. [Wikipedia — Salt tolerance of crops](https://en.wikipedia.org/wiki/Salt_tolerance_of_crops) — Bestätigung Sorghum MT, ECe-Schwelle 6,8 dS/m (nach Maas & Hoffman)
12. [CSIRO Functional Plant Biology — Photosynthesis in Sorghum bicolor under temperature changes](https://www.publish.csiro.au/fp/PP9950885) — Photosynthese-Temperaturoptimum 30–35 °C
13. [Butchee et al. 2012, Int. J. Agronomy — Determining Critical Soil pH for Grain Sorghum](https://onlinelibrary.wiley.com/doi/10.1155/2012/130254) — Boden-pH-Optimum/Toleranz, Säureempfindlichkeit
14. [University of Nebraska-Lincoln Extension — Nutrient Management for Grain Sorghum (G1669)](https://extensionpublications.unl.edu/assets/html/g1669/build/g1669.htm) — Mikronährstoffe (Zn, Mn) kritische Blattwerte
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Batch 11, Issue #301 seed-profile-backfill) -->
15. [Sorghum Seed Germination (Jowar), Period, Procedure — Agri Farming](https://www.agrifarming.in/sorghum-seed-germination-jowar-period-procedure) — Keimtemperatur, Keimdauer, Saattiefe
16. [Sorghum Growth Stages — Bayer Crop Science](https://www.cropscience.bayer.us/articles/bayer/sorghum-growth-stages) — Auflaufzeit 3–10 Tage
17. [Sorghum Growth Management In-Depth Guide — EOS](https://eos.com/crop-management-guide/sorghum-growth-stages/) — Auflauf-/Wachstumsstadien
18. [Thousand kernel weight — Alberta Grains](https://www.albertagrains.com/the-growing-point/articles-library/thousand-kernel-weight) — TKW-Konzept/Cross-Check
19. [Grain Sorghum Planting Rate Considerations — Pioneer](https://www.pioneer.com/us/agronomy/planting_rate.html) — Saatgutgröße 9.000–22.000 Korn/lb
20. [Sorghum Seeding Rates — Sorghum Checkoff](https://www.sorghumcheckoff.com/agronomy-insights/sorghum-seeding-rates/) — Aussaatdichte-Empfehlungen
21. [Grain Sorghum Row Spacing, Plant Population, and Irrigation — NMWRRI](https://nmwrri.nmsu.edu/footer_pages/nm-wrri-library-database-files/wrri-library-pdfs/wrrilibrary1/001088.pdf) — Pflanzdichte 210.000–300.000/ha
22. [Long-Term Storage and Longevity of Orthodox Seeds: A Systematic Review — PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC7347988/) — Saatgut-Halbwertszeit 5–10 (ambient) bis 40–60 Jahre (optimal)
23. [Seed viability of sorghum active collection from 27 years of regeneration — ResearchGate (Genbank-Daten)](https://www.researchgate.net/figure/Seed-viability-of-sorghum-active-collection-from-27-years-of-regeneration-conserved-in_tbl1_26628879) — >85 % Viabilität nach 5–21 Jahren Lagerung
24. LTZ Augustenberg — Zuckerhirse (Sorghum bicolor; Reihenabstand 30–50 cm, Nährstoffbedarf, selbstverträglich): https://ltz.landwirtschaft-bw.de/,Len/Kulturpflanzen/Zuckerhirse
25. TFZ Bayern — Bayernweiter Sorghum-Sortenvergleich 2018 (Reihenweite, N-Bedarfswert): https://www.tfz.bayern.de/mam/cms08/rohstoffpflanzen/dateien/19pfr002_mb_bayernweiter_sorghum-sortenvergleich_2018_tfz.pdf
26. EIP LUPI-HIRSE-Huhn — Anbauanleitung Körnerhirse (Sorghum bicolor L.) 2022 (selbstverträglich, mittlere Maisdüngung): https://www.oekolandbau.rlp.de/Internet/global/Themen.nsf/fa66e38445c2c72cc1258155002a789b/411d5cf0be883720c12589400039cbae/$FILE/Anbaubeschreibung%20Sorghum_%202022.pdf
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 -->
