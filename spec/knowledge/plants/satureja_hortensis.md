# Sommer-Bohnenkraut — Satureja hortensis

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** [Wikipedia DE – Sommer-Bohnenkraut](https://de.wikipedia.org/wiki/Sommer-Bohnenkraut), [NC State Extension](https://plants.ces.ncsu.edu/plants/satureja-hortensis/), [PFAF Plant Database](https://pfaf.org/user/Plant.aspx?LatinName=Satureja+hortensis), [RHS](https://www.rhs.org.uk/plants/16483/satureja-hortensis/details), [grove.eco Mischkultur](https://www.grove.eco/en/plants/satureja-hortensis/)

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Satureja hortensis | `species.scientific_name` |
| Volksnamen (DE/EN) | Sommer-Bohnenkraut; Summer Savory | `species.common_names` |
| Familie | Lamiaceae | `species.family` → `botanical_families.name` |
| Gattung | Satureja | `species.genus` |
| Ordnung | Lamiales | `botanical_families.order` |
| Wuchsform | herb | `species.growth_habit` |
| Pflanzentyp | `herb` | `species.kc_plant_type` |
| Wurzeltyp | taproot | `species.root_type` |
| Lebenszyklus | annual | `lifecycle_configs.cycle_type` |
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 3a–11b (annual) | `species.hardiness_zones` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (°C) | 10 | `species.base_temp` |
| Lebensdauer (Jahre) | – (einjährig) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich | false | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage | – | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: tagneutral, kein echter Kurztag-/Langtag-Blüher --> | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| Frostempfindlichkeit | tender | `species.frost_sensitivity` |
| Winterhärte-Detail | Einjährig — stirbt nach erstem Frost; Winter-Bohnenkraut (S. montana) ist winterhart bis -15°C | `species.hardiness_detail` |
| Heimat | Östliches Mittelmeergebiet, Kleinasien | `species.native_habitat` |
| Allelopathie-Score | 0.2 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | light_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

**Hinweis zu verwandten Arten:** Satureja montana (Winter-Bohnenkraut) ist mehrjährig und winterhart bis -15°C. S. hortensis (Sommer-Bohnenkraut) ist einjährig und frostempfindlich. Beide werden in der Küche verwendet; S. montana hat ein intensiveres, schärferes Aroma.

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Hinweis zur Photoperiode (Korrektur):** Die frühere Einstufung `long_day` ist nicht belegt. Sommer-Bohnenkraut blüht entwicklungsgesteuert mit Erreichen der Blühreife (etwa 70–80 Tage nach Aussaat, Blütezeit Juli–September) und nicht in Reaktion auf eine kritische Tageslänge. Es ist daher als tagneutral (`day_neutral`) einzustufen; die Werte in §1.1, §2.2 (`photoperiod_hours` als Kulturlicht-Empfehlung, nicht als Blühtrigger) und §8 wurden entsprechend harmonisiert. Als C3-Pflanze nutzt die Art den normalen C3-Photosyntheseweg (kein C4/CAM). Die GDD-Basistemperatur von 10 °C entspricht der Konvention für wärmeliebende, frostempfindliche Sommerannuelle der Lamiaceae (analog Basilikum, Keim-/Wuchsstillstand unterhalb ~10 °C) und bezieht sich auf die Hauptwuchsphase, nicht auf Keim-Kardinaltemperaturen.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.2 Aussaat- & Erntezeiten

*Für Norddeutschland (Zone 7b–8a), letzter Frost ca. 15. Mai (Eisheiligen).*

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 6 | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | 7–14 | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 5, 6 | `species.direct_sow_months` |
| Erntemonate | 6, 7, 8, 9, 10 | `species.harvest_months` |
| Blütemonate | 7, 8, 9 | `species.bloom_months` |

**Hinweis:** Direktsaat ist dem Pikieren vorzuziehen, da junge Pflanzen Umpflanzen schlecht vertragen. Sukzessionsaussaat alle 4 Wochen von Mai bis Juli verlängert die Ernteperiode. Beste Aromenqualität kurz vor und zu Blühbeginn — zu diesem Zeitpunkt ernten für Trocknung.

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

**Hinweis:** Als einjährige Pflanze ausschließlich durch Samen. Keimtemperatur 18–20°C; Lichtkeimer — Samen nur leicht andrücken, nicht abdecken. Keimung in 10–14 Tagen. Samen 2–3 Jahre keimfähig.

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | keine | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | keine | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

**Hinweis:** Sommer-Bohnenkraut ist als Küchenkraut unbedenklich. Die ätherischen Öle (Carvacrol, Thymol) können in hohen Konzentrationen (Aromatherapie, konzentrierte Extrakte) schleimhautreizend wirken — im normalen Küchengebrauch kein Risiko.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | none | `species.pruning_type` |
| Rückschnitt-Monate | – | `species.pruning_months` |

**Hinweis:** Als einjährige Pflanze kein klassischer Rückschnitt. Regelmäßiges Ernten/Entspitzen fördert buschiges Wachstum und verzögert das Schossen. Blütenansätze entfernen verlängert die Blatternteperiode.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | 1–3 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 15 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 20–40 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 15–25 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 20–25 | `species.spacing_cm` |
| Indoor-Anbau | limited | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | yes | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Durchlässige Kräutererde mit 20–30 % Perlite oder Grobsand; pH 6.5–7.5; keine nährstoffreiche Universalerde | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | 15 | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | 30 | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz | full_sun | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | 15–25 | `species.effective_root_depth_cm` |
| Staunässe-Toleranz | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse | moderately_sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: kein belegter Maas-Hoffman-a-Wert; nur Keim-/Sämlingsdaten verfügbar --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: kein belegter Maas-Hoffman-b-Wert --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 6.0–7.0 | `species.soil_ph_preference` |

**Hinweis:** Als ausgesprochene Sonnen- und Magerstandort-Pflanze des Mittelmeerraums verlangt Sommer-Bohnenkraut volle Sonne (`full_sun`) — PFAF und NC State Extension geben übereinstimmend an, dass die Art im Schatten nicht gedeiht. Der Lichtkompensationspunkt (light compensation point, LCP) ist als grobe Spanne für lichtbedürftige krautige C3-Sonnenpflanzen angegeben; nicht zu verwechseln mit Lichtsättigung oder Optimum. Die Art ist sehr staunässeempfindlich (`sensitive`): dauerfeuchte Böden führen rasch zu Wurzelfäule. Salztoleranz: Keim- und Sämlingsversuche (Iran) zeigen bereits ab ~40–150 mM NaCl deutliche Keimminderung — die Art gilt als `moderately_sensitive`; ein belastbarer Maas-Hoffman-Schwellenwert (bezogen auf Substrat-ECe) für etablierte Pflanzen liegt nicht vor und bleibt offen. Der Boden-pH-Vorzug 6.0–7.0 ist quellentreu übernommen (zusätzlich werden leicht alkalische Böden gut vertragen) und harmonisiert mit den pH-Angaben in §2.3 (6.0–7.0); die etwas höhere Topfsubstrat-Empfehlung in §1.6 (6.5–7.5) berücksichtigt die Pufferung gedüngter Kräutererde und steht dazu nicht im Widerspruch.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 18 | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 24 | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 0 (Lichtkeimer — nur andrücken, nicht bedecken; siehe §1.3) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 7 (Spanne 7–14 Tage) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 2 (Spanne 1–3 Jahre je nach Lagerbedingung) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | light | `species.seed_profile.light_germination` |
| Tausendkornmasse (g) | 0.4–0.6 | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | ca. 25–30 (berechnet aus Reihenabstand 25 cm × Abstand in der Reihe 10–15 cm nach Vereinzeln) | `species.seed_profile.sowing_density_per_m2` |

**Vorbehandlung:** Keine dokumentierte Vorbehandlung — Lichtkeimer, keine Stratifikation/Skarifikation in den Quellen genannt.

Quellen (§1.8):
1. [Johnny's Selected Seeds — Summer Savory Key Growing Information](https://www.johnnyseeds.com/growers-library/herbs/savory/summer-savory-key-growing-information.html) — Keimtemperatur 18–20 °C, Lichtkeimer, nicht bedecken
2. [Sow Right Seeds — Growing Summer Savory from Seed](https://sowrightseeds.com/blogs/planters-library/summer-savory-how-to-grow-from-seed) — Lichtkeimer, Keimdauer 7–14 Tage, Keimtemperatur 18–24 °C
3. [Wikifarmer — Satureja hortensis Summer savory seeds](https://wikifarmer.com/library/en/article/satureja-hortensis-summer-savory-seeds) — TKG ≈0,42 g/1000 Korn (100 Korn = 0,042 g)
4. [SUBA Seeds Company — Summer Savory](https://subaseeds.com/products/herbs/summer-savory/) — 1500–2000 Samen/g (≈0,5–0,67 g/1000 Korn)
5. [finchandfolly.com — Seed Viability](https://www.finchandfolly.com/seed-viability) — Keimfähigkeit 3 Jahre bei kühler/dunkler Lagerung (4–10 °C)
6. [Seed Viability Chart — Empress of Dirt](https://empressofdirt.net/seed-viability-chart/) — Bohnenkraut 1–2 Jahre keimfähig (kühl gelagert länger)
7. Bestehende §1.6-Abstandsangaben (Reihenabstand 25 cm, in der Reihe 10–20 cm nach Vereinzeln) als Berechnungsgrundlage für Aussaatdichte
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 25 | `species.spacing_cm` |
| Reihenabstand (cm) | 30 | `species.row_spacing_cm` |
| Quelle Abstände | Plantura, „Bohnenkraut: Pflanzenporträt“ (Reihenabstand 30 cm, Pflanzabstand 25 cm; Ratgeberseite, keine Hochschul-/Kammerquelle), https://www.plantura.garden/kraeuter/bohnenkraut/bohnenkraut-pflanzenportrait | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | full_sun | `species.shade_tolerance` |
| Quelle Lichtbedarf | Plantura, „Bohnenkraut: Pflanzenporträt“ („Sonniger und warmer Standort“), https://www.plantura.garden/kraeuter/bohnenkraut/bohnenkraut-pflanzenportrait | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 10–14 | 1 | false | false | low |
| Sämling | 14–21 | 2 | false | false | low |
| Vegetativ | 21–35 | 3 | false | true | medium |
| Blüte/Reife | 28–56 | 4 | true | true | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Keimung

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 50–100 (Lichtkeimer, kein Abdecken) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 3–6 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 18–22 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 16–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.4–0.8 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.1 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 20–24 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 1–2 (Substrat feucht halten) | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 20–50 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Sämling

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 150–300 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 8–15 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 18–24 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 14–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 55–65 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 60–70 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.6–1.0 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.3 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 22–26 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–600 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 2–3 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 30–80 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Vegetativ

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 300–600 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 15–25 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 20–28 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 14–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 45–60 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 50–65 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.8–1.4 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.7 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 24–28 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–800 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 3–5 (zwischen Gaben gut abtrocknen lassen) | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 100–200 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Blüte/Reife

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 400–700 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 18–28 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 12–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 22–30 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 14–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 40–55 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 45–60 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 1.0–1.6 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.9 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 24–28 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–600 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 4–7 (trockener Standort bevorzugt) | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 80–150 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| Keimung | 0:0:0 | 0.0–0.4 | 6.0–6.5 | – | – | – | – | – | – | – | – |
| Sämling | 1:1:1 | 0.4–0.8 | 6.0–6.8 | 50 | 20 | – | 1 | 0.5 | 0.1 | 0.05 | 0.02 |
| Vegetativ | 2:1:1.5 | 0.8–1.2 | 6.0–7.0 | 80 | 30 | – | 1.5 | 0.5–1.0 | 0.2–0.5 | 0.05–0.1 | 0.02–0.05 |
| Blüte/Reife | 1:1:2 | 0.6–1.0 | 6.0–7.0 | 60 | 25 | – | 1 | 0.5 | 0.2 | 0.05 | 0.02 |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Hinweis Mikronährstoffe:** Die Mangan- (Mn), Zink- (Zn), Kupfer- (Cu) und Molybdän- (Mo) Werte entsprechen den allgemeinen Empfehlungsbereichen für leichtzehrende Kräuter/Blattpflanzen in nährstofflöslicher Kultur. Da Sommer-Bohnenkraut ein Schwachzehrer (`light_feeder`) ist, sind die unteren Bandbreiten anzustreben; in gedüngter Kräutererde sind diese Mikronährstoffe meist bereits ausreichend enthalten.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

**Hinweis:** Zu viel Stickstoff fördert übermäßiges Blattwachstum auf Kosten des Aromas. Der Carvacrol- und Thymolgehalt ist bei leicht gestresstem, magerbodenwachsendem Bohnenkraut am höchsten. EC-Werte niedrig halten!

### 2.4 Phasenübergangsregeln

| Von → Nach | Trigger | Tage/GDD | Bedingungen |
|------------|---------|----------|-------------|
| Keimung → Sämling | time_based | 10–14 Tage | Keimblätter vollständig entfaltet |
| Sämling → Vegetativ | time_based | 14–21 Tage | 3–4 echte Blattpaare; Pflanze 5–8 cm |
| Vegetativ → Blüte/Reife | event_based | ab 45–60 Tagen | Erste Blütenknospen sichtbar; entwicklungsgesteuert mit Blühreife (tagneutral, kein Tageslängen-Trigger) <!-- Quelle: Steckbrief-Erweiterung 2026-06 --> |

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (Outdoor/Beet — bevorzugt für Kräuter)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Kompost reif | eigen/Gartencenter | organisch | 1–2 L/m² | Frühjahr vor Aussaat | light_feeder |
| Hornspäne | – | organisch | 20–40 g/m² | Einmalig Frühjahr | light_feeder |
| Kräuterdünger | Neudorff Organic Herbs, Substral Naturen | organisch-mineralisch | 1× im Frühjahr | April–Mai | Kräuter allgemein |
| Algenkalk | – | Bodenverbesserer | 100–150 g/m² | Herbst oder Frühjahr | pH-Erhöhung bei saurem Boden |

#### Mineralisch (Topfkultur/Indoor)

| Produkt | Marke | Typ | NPK | EC/ml/L | Mischpriorität | Phasen |
|---------|-------|-----|-----|---------|-----------------|--------|
| Terra Grow | Plagron | base | 3-1-3 | 1–1.5 ml/L → EC 0.8–1.0 | 3 | vegetativ |
| Kräuter-Flüssigdünger | Compo, Neudorff | base | 4-3-5 | nach Etikett, 1/4 Dosis | 2 | vegetativ |
| CalMag | Plagron, GHE | supplement | – | 0.5–1 ml/L | 2 | alle |

### 3.2 Düngungsplan (Freiland)

| Zeitpunkt | Phase | Maßnahme | Produkt | Menge | Hinweise |
|-----------|-------|----------|---------|-------|----------|
| Vor Aussaat | – | Grundversorgung | Reifer Kompost | 1–2 L/m² einarbeiten | Ausreichend für die gesamte Saison |
| April/Mai | Sämling | Optional: Startdüngung | Hornspäne | 20–30 g/m² | Nur bei sehr mageren Böden |
| Juni–August | Vegetativ | KEIN Stickstoffdünger | – | – | Zu viel N = artenärmer, weich, pilzanfällig |
| Topf: alle 4 Wochen | Vegetativ | Flüssigdüngung | Kräuter-Flüssigdünger | 1/4–1/3 der empf. Dosis | Wässrig-wüchsig → geringeres Aroma |

### 3.3 Mischungsreihenfolge (Topfkultur, mineralisch)

> **Hinweis:** Bei Kräutern generell konservative EC-Werte anstreben — Aroma entsteht bei leichtem Nährstoffstress.

1. Wasser (Ausgangs-EC messen)
2. CalMag (wenn nötig bei weichem Wasser)
3. Basisdünger
4. pH-Korrektur (IMMER zuletzt) → Ziel pH 6.0–7.0

### 3.4 Besondere Hinweise zur Düngung

Sommer-Bohnenkraut ist ein typischer Magerstandort-Bewohner des Mittelmeerraums. Hohe Nährstoffgaben, besonders Stickstoff, führen zu:
- Geringerem Gehalt ätherischer Öle (Carvacrol, Thymol, p-Cymol)
- Weicherem Gewebe mit erhöhter Pilzanfälligkeit
- Schlechterem Aroma und weniger ausgeprägtem Geschmack

**Empfehlung:** Im Garten reicht eine Kompostgabe vor der Aussaat. In Töpfen sehr niedrig dosieren (1/4 der empfohlenen Dosis), da handelsübliche Kräutererde meist bereits gedüngt ist. Lieber magerer wachsen lassen — das Aroma dankt es.

---

## 4. Pflegehinweise

### 4.1 Care-Profil (KA CareProfile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | mediterranean | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 4–6 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | – (einjährig) | `care_profiles.winter_watering_multiplier` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Kalkhaltiges Wasser toleriert; pH 6.5–7.5 bevorzugt | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 28–42 (sehr niedrig dosiert) | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 5–8 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | – (einjährig) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Feb | Saatgut bestellen | Sorten wählen: klassisch oder „Aromata" | niedrig |
| Mär | Vorkultur (optional) | Aussaat in Anzuchtschalen bei 18–20°C; Lichtkeimer — nicht abdecken | mittel |
| Apr | Vorkultur weiterführen | Pikieren bei 3–4 Blattpaaren; Abstand 5 cm | mittel |
| Mai (nach Eis.) | Direktsaat / Auspflanzen | Direktsaat 1–1.5 cm tief; Reihenabstand 25 cm; Vorkulturen auspflanzen nach Eisheiligen | hoch |
| Mai–Jul | Sukzessionsaussaat | Alle 4 Wochen nachs säen für kontinuierliche Ernte | mittel |
| Jun–Okt | Ernte | Triebspitzen 5–10 cm lang schneiden; vor Blühbeginn für höchstes Aroma; regelmäßig entspitzen | hoch |
| Jul–Aug | Blühbeginn | Wer Samen gewinnen möchte: ein Teil stehen lassen; Blüten für Bestäuber belassen | niedrig |
| Aug–Sep | Samenernte | Reife Samenstände abschneiden, trocknen, dreschen | niedrig |
| Sep–Okt | Trockenernte | Triebe vor erstem Frost für Wintervorrat bündeln und trocknen | mittel |
| Okt–Nov | Ende der Saison | Pflanze stirbt nach erstem Frost; Beete abräumen; Kompostierung | niedrig |

### 4.3 Überwinterung

Sommer-Bohnenkraut ist einjährig und wird nicht überwintert. Die Pflanze stirbt nach dem ersten Frost ab. Für mehrjährige Alternative: Satureja montana (Winter-Bohnenkraut) anpflanzen — überwintert bis -15°C bei Laubschutz.

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Schwarze Bohnenlaus | Aphis fabae | Kolonien an Triebspitzen; Honigtau; Verkrümmungen | Triebspitzen, Blätter | vegetativ | easy |
| Grüne Zikaden | Cassida viridis, diverse | Silbrige Stippen auf Blättern; Saugschäden | Blätter | vegetativ, blüte | medium |
| Blattläuse (allgemein) | Aphididae | Klebrige Honigtauschicht; deformierte Blätter | Blätter, Triebe | sämling, vegetativ | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Falscher Mehltau | fungal | Hellgelbe Flecken oben, grauer Belag unten | hohe Luftfeuchte, Staunässe, Nässe | 5–10 | sämling, vegetativ |
| Grauschimmel | fungal | Grauer, watteartiger Pilzbelag; Fäulnis | kühle feuchte Witterung, enge Pflanzung | 3–7 | sämling, vegetativ |
| Wurzelfäule | fungal | Welke bei ausreichend Wasser; braune Wurzeln | Staunässe, schwerer Boden | 5–14 | alle |
| Rost | fungal | Orangebraune Pusteln auf Unterseite | Nässe, Wärme | 7–14 | blüte |

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Marienkäfer (Coccinella septempunctata) | Blattläuse allgemein | natürliche Population fördern | sofort |
| Chrysoperla carnea (Florfliege) | Schwarze Bohnenlaus, Blattläuse | 5–10 Larven/m² | 7–14 |
| Schlupfwespen (Aphidius colemani) | Blattläuse | 5–10/m² | 14–21 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Neemöl | biological | Azadirachtin | 0.5% Sprühlösung, abends | 3 | Blattläuse, Zikaden |
| Kaliseife (Schmierseife) | biological | Kaliumoleat | 1–2% Sprühlösung | 1 | Blattläuse |
| Befallene Triebe entfernen | cultural | – | Abschneiden, entsorgen | 0 | Blattläuse, Mehltau |
| Weiter Pflanzabstand | cultural | – | 20–25 cm Abstand einhalten | 0 | Mehltau, Grauschimmel |
| Trocken gießen | cultural | – | Nur Bodenguss, kein Überbrausen | 0 | Falscher Mehltau, Grauschimmel |
| Kupferkalkbrühe | chemical | Kupferhydroxid | Sprühen bei ersten Symptomen | 14 | Falscher Mehltau |

### 5.5 Resistenzen der Art

| Resistenz gegen | Typ | KA-Edge |
|----------------|-----|---------|
| Trockenheit | Stresstoleranz | `resistant_to` |
| Wärme | Stresstoleranz | `resistant_to` |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Schwachzehrer (light_feeder) |
| Fruchtfolge-Kategorie | Kräuter / Labiaten |
| Empfohlene Vorfrucht | Hülsenfrüchte (Fabaceae) oder Brassicaceae; beliebig als Begleitpflanze |
| Empfohlene Nachfrucht | Beliebig — Bohnenkraut verbessert Bodenstruktur kaum, stört aber nicht |
| Anbaupause (Jahre) | 2–3 Jahre Pause für Lamiaceae auf gleicher Fläche (Bodenmüdigkeit, Welke-Pilze) |
| Zehrerstufe | light_feeder |
| Zehrerstufe — Quelle | LKSH, „Fruchtfolge im Garten“ (Schwachzehrer: „Erbsen, Bohnen, Kräuter“; nur Sammelgruppe, Art nicht namentlich), https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf; Landwirtschaftskammer NRW, „Fruchtfolge im Gemüsegarten planen“ (2020) (Schwachzehrer: „alle Hülsenfrüchte, Möhren, Zwiebeln sowie Kräuter“; nur Gruppe), https://www.landwirtschaftskammer.de/presse/aa-2020-06-03.htm; Natur im Garten Burgenland, „Fruchtfolge im Gemüsegarten“ (Schwachzehrer-Beet: „Kräuter“; nur Gruppe), https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf |
| Zehrerstufe — Konfidenz | low (nur Sammelgruppe „Kräuter“, Art nicht namentlich) |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle nennt für die Art eine Stickstofffixierung bzw. deren Fehlen; Wert bleibt null --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: kein Familienwert Lamiaceae in botanical_families.yaml und keine gelesene artspezifische Quelle zur Anbaupause --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Bohne | Phaseolus vulgaris | 1.0 | Klassische Partnerschaft: hält Schwarze Bohnenlaus fern; verbessert Bohnengeschmack | `compatible_with` |
| Tomate | Solanum lycopersicum | 0.8 | Repellent-Effekt gegen diverse Schadinsekten durch ätherische Öle | `compatible_with` |
| Zwiebel | Allium cepa | 0.8 | Gegenseitige Schädlingsabwehr; Platzsparend | `compatible_with` |
| Gurke | Cucumis sativus | 0.7 | Stärkung der Gurke; Schädlingsabwehr | `compatible_with` |
| Kohl | Brassica oleracea | 0.7 | Kohlweißling- und Kohlfliegenschutz durch ätherische Öle | `compatible_with` |
| Rose | Rosa spp. | 0.6 | Reduziert Mehltaubefall auf Rosen (empirisch beobachtet) | `compatible_with` |
| Möhre | Daucus carota | 0.7 | Möhrenfliegen-Verwirrung durch Duft | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Basilikum | Ocimum basilicum | Konkurrenz um Wasser und Nährstoffe; ähnliche Duftöle, kein Synergie-Effekt | mild | `incompatible_with` |
| Liebstöckel | Levisticum officinale | Liebstöckel wächst sehr dominant und beschattet Bohnenkraut; allelopathischer Verdacht | moderate | `incompatible_with` |
| Fenchel | Foeniculum vulgare | Allelopathie: Fenchel hemmt viele Küchenkräuter | moderate | `incompatible_with` |

### 6.4 Familien-Kompatibilität

| Verwandte Familie | Beziehung | Geteilte Risiken | KA-Edge |
|-------------------|-----------|------------------|---------|
| Lamiaceae (alle) | `shares_pest_risk` | Echter/Falscher Mehltau, Bodenmüdigkeit bei enger Fruchtfolge | `shares_pest_risk` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Satureja hortensis |
|-----|-------------------|-------------|--------------------------------------|
| Winter-Bohnenkraut | Satureja montana | Gleiches Genus, ähnliches Aroma | Mehrjährig, winterhart bis -15°C; einmal pflanzen, viele Jahre ernten |
| Thymian | Thymus vulgaris | Lamiaceae, ähnliches Aroma, gleiche Kücheneinsatze | Sehr winterhart, mehrjährig; vielseitiger in der Küche |
| Oregano | Origanum vulgare | Lamiaceae, Mittelmeer, ätherische Öle | Mehrjährig; intensiveres Aroma für mediterrane Küche |
| Majoran | Origanum majorana | Nächster Verwandter; ähnliches Verwendungsprofil | Intensiveres, süßlicheres Aroma; komplementär zu Bohnenkraut |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required
Satureja hortensis,Sommer-Bohnenkraut;Summer Savory,Lamiaceae,Satureja,annual,day_neutral,herb,taproot,3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b;9a;9b;10a;10b;11a;11b,0.2,Östliches Mittelmeer; Kleinasien,yes,1,15,20,25,20,limited,yes,false,false
```

### 8.2 Cultivar CSV-Zeilen (bekannte Sorten)

```csv
name,parent_species,breeder,breeding_year,traits,days_to_maturity,disease_resistances,seed_type
Aromata,Satureja hortensis,–,–,compact;high_aroma_oil,55–65,–,open_pollinated
Saturn,Satureja hortensis,–,–,high_yield;aromatic,60–70,–,open_pollinated
```

---

## Quellenverzeichnis

1. [Wikipedia DE — Sommer-Bohnenkraut](https://de.wikipedia.org/wiki/Sommer-Bohnenkraut) — Taxonomie, Botanik, Inhaltsstoffe
2. [NC State Extension — Satureja hortensis](https://plants.ces.ncsu.edu/plants/satureja-hortensis/) — Kulturbedingungen, Boden, Licht
3. [PFAF Plant Database — Satureja hortensis](https://pfaf.org/user/Plant.aspx?LatinName=Satureja+hortensis) — Mischkultur, Anbau, Verwertung
4. [Royal Horticultural Society (RHS)](https://www.rhs.org.uk/plants/16483/satureja-hortensis/details) — Kultivierungshinweise
5. [grove.eco — Nachbarn und Fruchtfolge](https://www.grove.eco/en/plants/satureja-hortensis/) — Mischkultur-Daten, Aussaatzeiten
6. [Harvest to Table — Savory Growing Guide](https://harvesttotable.com/how_to_grow_savory/) — Wachstumsphasen, Ernte
7. [GartenVielfalt — Satureja hortensis](https://www.garten-vielfalt.de/de-de/gartenwelt/pflanzeninfothek/pflanzen/1313/satureja-hortensis) — Anbau Norddeutschland, Praxis
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
8. [PFAF — Satureja hortensis (Growing Conditions)](https://pfaf.org/user/Plant.aspx?LatinName=Satureja+hortensis) — Volle Sonne (kein Schatten), Staunässe-Intoleranz, Boden-pH-Reaktion (Quelle für §1.7 shade_tolerance, waterlogging_tolerance)
9. [Johnny's Selected Seeds — Summer Savory Key Growing Information](https://www.johnnyseeds.com/growers-library/herbs/savory/summer-savory-key-growing-information.html) — Keim-/Wuchstemperaturen (Tag 30 °C / Nacht 20 °C), Abstand, Wuchshöhe (Quelle für base_temp-Konsistenz, T_opt)
10. [Gardener's Path — How to Plant and Grow Summer Savory](https://gardenerspath.com/plants/herbs/summer-savory-tasty-herb-kitchen-garden/) — Blüte ab Hochsommer, Ernte vor Blüte, entwicklungsgesteuerte Blühreife (Quelle für day_neutral-Korrektur)
11. [PlotMyGarden — How to Grow Summer Savory](https://plotmygarden.com/en/plants/summer-savory) — Boden-pH 6.0–7.0, gut durchlässig, kein Staunässe (Quelle für §1.7 soil_ph_preference)
12. [Keshavarzi et al. — Effect of Salt Stress on Germination and Early Seedling Growth of Savory (Satureja hortensis)](https://www.researchgate.net/publication/221963341_Effect_of_Salt_Stress_on_Germination_and_Early_Seedling_Growth_of_Savory_Satureja_hortensis) — Keimminderung ab ~40–150 mM NaCl (Quelle für salt_tolerance_class moderately_sensitive)
13. [Silver nanoparticles on salt tolerance of Satureja hortensis (Heliyon/PMC7895726)](https://pmc.ncbi.nlm.nih.gov/articles/PMC7895726/) — Salzempfindlichkeit bei Keimung/Sämling (Quelle für salt_tolerance_class)
14. [Effect of salinity on germination and seedling growth of … Satureja hortensis (ScienceDirect)](https://www.sciencedirect.com/science/article/pii/S1658077X17302011) — Salinitätsreaktion Keimung/Wuchs (Quelle für salt_tolerance_class)
15. [ZE Bees and Trees Wiki — Hydroponic Nutrients for Leafy Greens](https://zebat.wiki/articles/tutorials/hydroponic_nutrients_leafygreens/) — Mikronährstoff-Bereiche Mn/Zn/Cu/Mo (Quelle für §2.3 Mikronährstoffe)
16. [Harvest to Table — Root Depth / Container Depth Savory](https://harvesttotable.com/how_to_grow_savory/) — flacher Wurzelraum (~20 cm) (Quelle für effective_root_depth_cm)
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
17. [Wikifarmer — Satureja hortensis Summer savory seeds](https://wikifarmer.com/library/en/article/satureja-hortensis-summer-savory-seeds) — TKG 0,42 g/1000 Korn
18. [SUBA Seeds Company — Summer Savory](https://subaseeds.com/products/herbs/summer-savory/) — Samenzahl/g
19. [Sow Right Seeds — Growing Summer Savory from Seed](https://sowrightseeds.com/blogs/planters-library/summer-savory-how-to-grow-from-seed) — Lichtkeimer, Keimdauer/-temperatur
20. [finchandfolly.com — Seed Viability](https://www.finchandfolly.com/seed-viability) / [Empress of Dirt — Seed Viability Chart](https://empressofdirt.net/seed-viability-chart/) — Keimfähigkeitsdauer
21. Plantura — Bohnenkraut Pflanzenporträt (Reihenabstand 30 cm, Pflanzabstand 25 cm; sonniger, warmer Standort): https://www.plantura.garden/kraeuter/bohnenkraut/bohnenkraut-pflanzenportrait
22. LKSH — Fruchtfolge im Garten (Zehrergruppen, Anbaupausen): https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf
23. Natur im Garten Burgenland — Fruchtfolge im Gemüsegarten (Zehrerbeete): https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf
24. Landwirtschaftskammer NRW — Fruchtfolge im Gemüsegarten planen (2020): https://www.landwirtschaftskammer.de/presse/aa-2020-06-03.htm
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
