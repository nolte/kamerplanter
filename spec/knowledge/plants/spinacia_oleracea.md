# Spinat — Spinacia oleracea

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Plantura Spinat, Gartendialog.de, Samen.de, Meine-Ernte.de

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Spinacia oleracea | `species.scientific_name` |
| Volksnamen (DE/EN) | Spinat, Echter Spinat; Spinach | `species.common_names` |
| Familie | Amaranthaceae | `species.family` → `botanical_families.name` |
| Gattung | Spinacia | `species.genus` |
| Ordnung | Caryophyllales | `botanical_families.order` |
| Wuchsform | herb | `species.growth_habit` |
| Pflanzentyp | `vegetable_leafy` | `species.kc_plant_type` |
| Wurzeltyp | taproot | `species.root_type` |
| Lebenszyklus | annual | `lifecycle_configs.cycle_type` |
| Phasensequenz | annual_harvest | `phase_sequences.name` |
| Photoperiode | long_day | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 4 | `species.base_temp` |
| Kritische Tageslänge (critical day length, h) | 13–14 | `lifecycle_configs.critical_day_length_hours` |
| Dormanz erforderlich (dormancy required) | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false | `lifecycle_configs.vernalization_required` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!--
  Begründung Photosynthese-Typ: Spinat ist eine klassische C3-Modellpflanze der
  Photosynthese-Forschung (Yamori 2005; PMC9962497). base_temp 4 °C ist die belegte
  Wuchs-/Phänologie-GDD-Basis für das Kühlsaison-Gemüse (ResearchGate fig. 296109699,
  Iowa State Extension), KEIN Keimwert. critical_day_length 13–14 h: Schossen (bolting)
  setzt oberhalb ~13 h ein (0 % bei 10 h, >85 % bei 16 h; HortScience 36(5):889).
  Da Spinat über Tageslänge gesteuert wird (echte Langtagpflanze), keine Vernalisation/
  Dormanz erforderlich — photoperiod_type=long_day bleibt korrekt.
-->

| USDA Zonen | 3a–9b | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Winterspinatsorten überstehen −10 °C bis −15 °C; schießt bei langen Tagen >14h schnell | `species.hardiness_detail` |
| Heimat | Westasien (Persien) | `species.native_habitat` |
| Allelopathie-Score | 0.0 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | medium_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 0 (Direktsaat) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | -30 (kann 4–6 Wochen vor letztem Frost gesät werden) | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 2, 3, 4, 5, 8, 9, 10 (Frühling und Herbst) | `species.direct_sow_months` |
| Erntemonate | 4, 5, 6, 9, 10, 11 | `species.harvest_months` |
| Blütemonate | 5, 6, 7 (bei Langtag, schießen) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | — | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Oxalsäure (bei sehr hohem Verzehr: Nierensteine-Risiko) | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | after_harvest | `species.pruning_type` |
| Rückschnitt-Monate | 4, 5, 9, 10 | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | 5–10 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 15 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 20–40 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 15–25 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 15–20 | `species.spacing_cm` |
| Indoor-Anbau | limited (Fensterbank) | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | yes | `species.balcony_suitable` |
| Gewächshaus empfohlen | false (für Frühsaat empfehlenswert) | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Nährstoffreiche, lockere Erde; pH 6,5–7,5; gut durchlässig | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | 8 | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | 16 | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 30–46 | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | moderately_sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Substrat-ECe, dS/m) | 2.0 | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | 7.6 | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 6.0–7.0 | `species.soil_ph_preference` |

<!--
  Hinweise:
  - LCP 8–16 µmol/m²/s = generischer C3-Kompensationspunkt (Netto-Photosynthese = 0),
    auf Spinat als C3-Modellpflanze übertragen. Sättigung erst bei ~800–1000 µmol/m²/s
    (PMC9962497) — diese Sättigungswerte gehören NICHT ins LCP-Feld.
  - Wurzeltiefe 30–46 cm = maximale Durchwurzelung; Hauptwurzelmasse flach (15–30 cm),
    daher container_suitable und min_container_depth 15 cm konsistent.
  - salt_tolerance_ece_threshold bezieht sich auf die Substrat-Sättigungsextrakt-ECe
    (ECe), NICHT auf die Gießwasser-EC. ECe 2.0 / Slope 7.6 % stammen aus der
    Maas-Hoffman-Tabelle (FAO Annex 1; USDA Handbook 60) → Klasse moderately_sensitive.
  - pH-Vorzug 6.0–7.0 quellentreu (UC IPM 6.0–6.5, UMass 6.5–6.8); harmonisiert mit der
    breiteren Topf-Empfehlung pH 6,5–7,5 in §1.6 / §2.3 (Überlappungsbereich 6,5–7,0).
-->
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Batch 11, Issue #301 seed-profile-backfill) -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 5 (Keimung möglich zwischen 5–30 °C) | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 24 (Optimum ~20 °C; Keimhemmung ab >20–25 °C, bei 35 °C vollständig unterdrückt) | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 1.3 (½ Zoll) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 7 (unterer Wert; Spanne 7–14 Tage) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 3 (Spanne 1–5 je nach Quelle/Lagerbedingung) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | dark (negativ photoblastisch) | `species.seed_profile.light_germination` |
| Vorbehandlung | presoak (optional; beschleunigt Keimung, ist aber nicht zwingend erforderlich) | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | 13 (Spanne 12–15; errechnet aus Sortenkatalogdaten 69–81 Korn/g) | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | 100 (Spanne ~90–110 bei Reihensaat, z. B. 12–15 Korn/Fuß Reihenlänge bzw. 9 Korn/sqft) | `species.seed_profile.sowing_density_per_m2` |

**Quellen (§1.8):** [How to grow Bloomsdale long standing spinach — UNH Extension](https://extension.unh.edu/resource/how-grow-bloomsdale-long-standing-spinach-spinacia-oleracea) und [Effect of Temperature on Seed Germination in Spinach — ResearchGate](https://www.researchgate.net/publication/312048125_Effect_of_Temperature_on_Seed_Germination_in_Spinach_Spinacia_oleracea) (Keimtemperatur 5–30 °C, Optimum 20 °C, Keimdauer 7–14 Tage); [Spinach Growing Guide — UF Seeds](https://www.ufseeds.com/spinach-growing-info.html) und [Grow Spinach from Seed — Backbone Valley Nursery](https://backbonevalleynursery.com/grow-spinach-from-seed-in-the-garden/) (Saattiefe ½ Zoll); [Do Spinach Seeds Need Light to Germinate? — Chef's Resource](https://www.chefsresource.com/do-spinach-seeds-need-light-to-germinate/) und [7 Seeds That Need Light / 8 That Require Darkness — Gardening Know How](https://www.gardeningknowhow.com/garden-how-to/seeds/seeds-that-need-light-and-seeds-that-need-darkness-to-germinate) (Dunkelkeimer); [Seed Viability Chart — High Mowing Organic Seeds](https://www.highmowingseeds.com/blog/seed-viability-chart/) und [Seed Storage Guidelines — Johnny's Selected Seeds](https://www.johnnyseeds.com/growers-library/reference-documents/seed-storage-guidelines.html) (Keimfähigkeitsdauer 1–5 Jahre); [Bloomsdale Organic Spinach Seeds — UF Seeds](https://www.ufseeds.com/product/bloomsdale-organic-spinach-seeds---1-ounce/OSPBL-1+Ounce.html) (69 Korn/g) und [Seaside F1 Spinach Seeds — UF Seeds](https://www.ufseeds.com/product/seaside-f1-spinach-seeds---500000-seeds/SPSS-500,000seeds.html) (81 Korn/g) für die Tausendkornmasse; [Direct Seeding Guidelines — Johnny's Selected Seeds](https://www.johnnyseeds.com/growers-library/methods-tools-supplies/direct-seeding/direct-seeding-guidelines.html) (12–15 Korn/Fuß Reihenlänge) und Square-Foot-Gardening-Konvention (9 Korn/sqft, zitiert u.a. bei [Eden Brothers Planting Guide](https://grow.edenbrothers.com/planting-guides/spinach-seeds/)) für die Aussaatdichte.
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 15 (Auspflanzen; Ausdünnen auf 7,5 cm) | `species.spacing_cm` |
| Reihenabstand (cm) | 20 | `species.row_spacing_cm` |
| Quelle Abstände | RHS, „Spinach: Grow your own“ („Space additional rows 20cm (8in) apart“; „Space young spinach plants 15cm (6in) apart“; Ausdünnen der Sämlinge auf 7,5 cm), https://www.rhs.org.uk/vegetables/spinach/grow-your-own | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: Quelle nennt Spanne ohne Vorzug (RHS: „Choose a sowing site in sun or partial shade"; „sunny or lightly shaded planting site") — Sonne und Halbschatten gleichrangig, keine einzelne belegte Standortstufe (E-10, #2516) --> | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | — (RHS, „Spinach: Grow your own", https://www.rhs.org.uk/vegetables/spinach/grow-your-own, gelesen; nur Spanne „sun or partial shade", bei Wärme leichter Schatten gegen Schossen, ohne bevorzugte Stufe, daher kein Wert) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 7–14 | 1 | false | false | medium |
| Sämling | 14–21 | 2 | false | false | medium |
| Rosetten-Wachstum | 21–35 | 3 | true | true | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Rosetten-Wachstum & Ernte

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 200–400 (Halbschatten toleriert!) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 10–17 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 10–12 (verhindert Schießen) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 10–18 (kühle Temperaturen bevorzugt) | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 2–10 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–80 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–85 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.4–0.8 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.2 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 15–20 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 3–5 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 150–300 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Keimung | 0:0:0 | 0.0 | 7.0 | — | — | — | — |
| Sämling | 2:1:1 | 0.8–1.2 | 6.5–7.0 | 80 | 30 | — | 2 |
| Rosetten-Wachstum | 3:1:2 | 1.0–1.5 | 6.5–7.5 | 100 | 40 | — | 3 |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
#### Mikronährstoffe je Phase

| Phase | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------|----------|----------|----------|
| Keimung | — | — | — | — |
| Sämling | 0.5 | 0.05 | 0.02 | 0.01 |
| Rosetten-Wachstum | 0.5 | 0.05 | 0.02 | 0.05 |

<!--
  KA-Felder: nutrient_profiles.manganese_ppm / zinc_ppm / copper_ppm / molybdenum_ppm.
  Werte aus dem etablierten Hoagland-Standard-Mikronährstoffregime für Blattgemüse
  (Mn 0,5 / Zn 0,05 / Cu 0,02 / Mo 0,01–0,05 ppm); Mo in der Wuchsphase leicht erhöht,
  da Spinat über Nitratreduktase (Mo-Cofaktor) stark N-verstoffwechselt.
-->
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.4 Vorzeitiges Schossen

Schosst die Pflanze aus einer der genannten Phasen, ist das vorzeitig und beendet das Erntefenster (REQ-003 E6). Kamerplanter erkennt es nicht selbst; der Nutzer setzt die Phase von Hand.

| Feld | Wert | KA-Feld |
|------|------|---------|
| Beginn aus Phasen | vegetative, ripening | `species.premature_bolting_from_phases` |

| Auslöser | Belegklasse | Quellen |
|----------|-------------|---------|
| Langtag | 3/3 | Q5, Q6, Q13 |
| Wärme beschleunigt | 3/3 | Q5, Q14, Q15 |
| Trockenheit | 1/3 | Q6 |

Die kritische Tageslänge (§1.1) ist für das Schossen nicht belegt und setzt keinen Schwellenwert. Jede Blüte vor dem Ende der Ernte ist vorzeitig.

Belegklasse: Zahl der unabhängigen Quellen von drei geforderten; Auswertung in `spec/analysis/agrobiology-premature-bolting-review-3152.md`.

- Q5: Johnson: „Bolting in Spring Planted Vegetables“, University of Delaware Cooperative Extension, Weekly Crop Update, 19.05.2023, <https://sites.udel.edu/weeklycropupdate/?p=22287>
- Q6: Royal Horticultural Society: „Bolting in vegetables“ (o. J.), <https://www.rhs.org.uk/advice/profile?pid=262>
- Q13: Verkerk, Volosky Yadlin: „The effect of daylength, gibberellin, seedvernalization and their interaction on spinach“, Netherlands Journal of Agricultural Science, 1959; Parlevliet: „The influence of sowing date and germination temperature on yield of spinach and chervil“, Neth. J. Agric. Sci. 16:53–57, 1968, <https://library.wur.nl/ojs/index.php/njas/article/download/17674/17088/18795>
- Q14: Utah State University Extension: „How to Grow Spinach in Your Garden“ (o. J.), <https://extension.usu.edu/yardandgarden/research/spinach-in-the-garden>
- Q15: University of Arizona Cooperative Extension: „Growing Spinach“, Backyard Gardener Nr. 173 (o. J.), <https://extension.arizona.edu/sites/default/files/attachment/Spinach.pdf>

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch

| Produkt | Marke | Typ | Ausbringrate | Saison |
|---------|-------|-----|-------------|--------|
| Kompost | eigen | organisch | 3–4 L/m² | Vor der Aussaat |
| Brennnesseljauche | selbst | organisch-N | 1:10 verdünnt | 1× nach Auflaufen |

#### Mineralisch (nur bei Bedarf)

| Produkt | Marke | Typ | NPK | Ausbringrate | Phasen |
|---------|-------|-----|-----|-------------|--------|
| Blattdünger Blattgrün | Compo | supplement | 7-2-5 | 20 ml/10L | Wachstum |

### 3.2 Besondere Hinweise zur Düngung

Spinat tendiert zur Nitratspeicherung — daher organische Düngung bevorzugen und Mineraldünger mit hohem Stickstoffanteil meiden. Nitratgehalt im Spinat wird durch Ernte am Morgen, bei bewölktem Wetter oder vor Sonnenaufgang erhöht — Ernte am Nachmittag nach Sonnenstunden senkt den Nitratgehalt (Licht treibt Nitratreduktase). Kalkung bei pH unter 6,5. Spinat mag keine Staunässe.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | outdoor_annual_veg | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 3 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 2.0 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | top_water | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Gleichmäßig feucht; Staunässe vermeiden | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 21 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3–5, 8–10 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 7 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Feb | Frühaussaat | Im Frühbeet oder Gewächshaus direkt säen | mittel |
| Mär–Apr | Direktsaat Frühjahr | Im Freien 2 cm tief, 20 cm Reihen | hoch |
| Apr–Mai | Ernte Frühsatz | Blätter von außen nach innen ernten | hoch |
| Mai | Sommerspinat schießt | Schießende Pflanzen entfernen oder als Gründüngung einarbeiten | mittel |
| Aug–Sep | Herbstaussaat | Für Herbst- und Winterspinat | hoch |
| Sep–Nov | Herbst-Ernte | Laufend ernten bis Frost | hoch |
| Nov–Mär | Winterspinatsorten | Frostschutzsorten bleiben stehen; geschützt mit Vlies | niedrig |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Blattläuse | Myzus persicae u.a. | Kolonien, Kräuselung, Honigtau | leaf | vegetative | easy |
| Spinnmilbe | Tetranychus urticae | Feine Gespinste, Gelbpunkte (bei Trockenheit) | leaf | vegetative | medium |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Falscher Mehltau | fungal (Peronospora farinosa f.sp. spinaciae) | Gelbliche Flecken oben, violett-grauer Belag unten | Feuchtigkeit, kühle Nächte | 5–10 | seedling, vegetative |
| Schwarzbeinigkeit | fungal (Pythium spp.) | Einschnürung am Stängelgrund | Staunässe, kalt | 3–7 | seedling |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Reihenabstand einhalten | cultural | — | 20 cm Abstand | 0 | Mehltau, Luftzirkulation |
| Neemöl | biological | Azadirachtin | Sprühen, 0.3% | 3 | Blattläuse, Spinnmilbe |
| Fruchtfolge (2 Jahre) | cultural | — | Keine Amaranthaceen 2 Jahre | 0 | Mehltau-Dauersporen |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 5.5 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate (pro m²) | Etablierungszeit |
|----------|---------------------|----------------|-----------------------|------------------|
| Blattlaus-Schlupfwespe | Aphidius colemani | Blattläuse (Myzus persicae u.a.) | 0,25–4 / Freisetzung, 3× wiederholen | 2–3 Wochen |
| Gallmücke | Aphidoletes aphidimyza | Blattläuse | 1–10 / Freisetzung, wöchentlich | 2–3 Wochen |
| Raubmilbe | Phytoseiulus persimilis | Spinnmilbe (Tetranychus urticae) | 2–50 / Freisetzung (Standard ~20) | 2–3 Wochen (T 13–27 °C, rF >70 %) |

<!--
  Nützling-Wirt-Zuordnung passend zu §5.1: Aphidius colemani + Aphidoletes aphidimyza
  gegen Blattläuse, Phytoseiulus persimilis gegen Spinnmilben. Raten aus Koppert /
  University-IPM-Tech-Sheets. Phytoseiulus benötigt rF >70 % und 13–27 °C zur Etablierung.
-->
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Mittelzehrer |
| Fruchtfolge-Kategorie | Fuchsschwanzgewächse (Amaranthaceae) |
| Empfohlene Vorfrucht | Tomaten, Kohlarten (Starkzehrer) |
| Empfohlene Nachfrucht | Bohnen, Erbsen (N-Fixierer) oder Kohlarten |
| Anbaupause (Jahre) | 2 Jahre keine Amaranthaceen (Spinat, Mangold, Rote Bete) |
| Zehrerstufe | medium_feeder |
| Zehrerstufe — Quelle | Landwirtschaftskammer NRW, „Fruchtfolge im Gemüsegarten planen“ (2020) (Mittelstarkzehrer: „Spinat“), https://www.landwirtschaftskammer.de/presse/aa-2020-06-03.htm; LKSH, „Fruchtfolge im Garten“ (Mittelzehrer: „Möhren, Spinat, Radies“), https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf; WIDERSPRUCH: Südtiroler Bauernbund, Merkblatt „Fruchtfolgen im Gemüsebau“ (2022), Tabelle 2 (Schwachzehrer: Spinat), https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf; Natur im Garten Burgenland, „Fruchtfolge im Gemüsegarten“ (Schwachzehrer-Beet: Spinat), https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf |
| Zehrerstufe — Konfidenz | low (widersprüchlich: 2 Quellen Mittelzehrer, 2 Quellen Schwachzehrer; Wert medium_feeder nach LKSH/LK NRW) |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle nennt für die Art eine Stickstofffixierung bzw. deren Fehlen; Wert bleibt null --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: keine gelesene artspezifische Quelle zur Anbaupause; SBB 2022 Tabelle 1 nennt für die Familie Gänsefußgewächse (Spinat, Rote Bete, Mangold) 3–4 Jahre (Familienwert, kein Art-Override), https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf; Bestandswert in 6.1 (2 Jahre) bleibt unverändert und widerspricht der Quelle --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Erdbeere | Fragaria × ananassa | 0.8 | Bodenbeschattung, platzsparend | `compatible_with` |
| Zwiebeln | Allium cepa | 0.7 | Schädlingsabwehr | `compatible_with` |
| Radieschen | Raphanus sativus | 0.8 | Schnell-Ernte zwischen Spinatreihen | `compatible_with` |
| Salat | Lactuca sativa | 0.8 | Gleiche Bedürfnisse, gute Kombination | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Mangold | Beta vulgaris | Gleiche Familie, gleiche Krankheiten | moderate | `incompatible_with` |
| Rote Bete | Beta vulgaris | Gleiche Familie | moderate | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Spinat |
|-----|-------------------|-------------|--------------------------|
| Mangold | Beta vulgaris subsp. vulgaris | Ähnliche Verwendung | Wärmetoleranter, schießt nicht so schnell |
| Neuseeländer Spinat | Tetragonia tetragonioides | Ähnliche Verwendung | Wärmeliebend, schießt nicht |
| Guter Heinrich | Chenopodium bonus-henricus | Gleiche Familie | Perennial, pflegeleicht |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,frost_sensitivity,direct_sow_months,harvest_months
Spinacia oleracea,"Spinat;Echter Spinat;Spinach",Amaranthaceae,Spinacia,annual,long_day,herb,taproot,"3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b;9a;9b",0.0,"Westasien (Persien)",yes,8,15,40,25,18,limited,yes,false,false,medium_feeder,hardy,"2;3;4;5;8;9;10","4;5;6;9;10;11"
```

---

## Quellenverzeichnis

1. [Spinat anbauen — Plantura](https://www.plantura.garden/gemuese/spinat/spinat-anbauen) — Anbaupraxis
2. [Spinat anbauen — Gartendialog.de](https://www.gartendialog.de/spinat-anbau/) — Pflege, Schädlinge
3. [Spinat optimal aussäen — Samen.de](https://samen.de/blog/spinat-optimal-aussaeen-fruehjahr-und-herbst-im-fokus.html) — Aussaatzeiten
4. [Spinat anbauen, pflegen, ernten — meine-ernte.de](https://www.meine-ernte.de/pflanzen-a-z/gemuese/spinat/) — Lagerung
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
5. [Floral Development and Bolting of Spinach as Affected by Photoperiod — HortScience 36(5):889 (2001)](https://journals.ashs.org/hortsci/view/journals/hortsci/36/5/article-p889.xml) — kritische Tageslänge / Bolting (0 % bei 10 h, >85 % bei 16 h), Langtag-Steuerung
6. [The importance of photoperiodic response for the breeding of glasshouse spinach — Euphytica (Springer)](https://link.springer.com/article/10.1007/BF00035662) — Photoperiodische Reaktion, Langtagpflanze
7. [Light Intensity Affects the Assimilation Rate and Carbohydrates Partitioning in Spinach — PMC9962497](https://pmc.ncbi.nlm.nih.gov/articles/PMC9962497/) — C3-Photosynthese, Lichtsättigung ~800–1000 µmol/m²/s
8. [Temperature acclimation of photosynthesis in spinach leaves — Yamori 2005, Plant Cell & Environment](https://onlinelibrary.wiley.com/doi/10.1111/j.1365-3040.2004.01299.x) — Photosynthese-Temperaturoptimum, C3-Modellpflanze
9. [Crop salt tolerance data — FAO Annex 1, Table A1.1](https://www.fao.org/4/y4263e/y4263e0e.htm) — Salztoleranz Spinat: ECe-Schwelle 2.0 dS/m, Slope 7.6 %, moderately sensitive (Maas-Hoffman)
10. [Plant Salt Tolerance — USDA-ARS Handbook 60 (Chapter 13, P2246)](https://www.ars.usda.gov/ARSUserFiles/20360500/pdf_pubs/P2246.pdf) — Maas-Hoffman-Klassifikation, Spinat moderately sensitive
11. [Cultural Tips for Growing Spinach — UC IPM](https://ipm.ucanr.edu/home-and-landscape/cultural-tips-for-growing-spinach/) — Boden-pH 6.0–6.5
12. [Spinach — New England Vegetable Management Guide, UMass Amherst](https://nevegetable.org/crops/spinach) — Boden-pH 6.5–6.8
13. [Vegetable Root Depths Revealed — GrowVeg](https://www.growveg.com/guides/vegetable-root-depths-revealed-use-this-guide-to-make-smarter-planting-decisions/) — Wurzeltiefe Spinat (flachwurzelnd)
14. [Spinach Roots 101 — Greg](https://greg.app/spinach-roots/) — effektive Durchwurzelung 30–46 cm, staunässeempfindlich
15. [Using Growing Degree Days to Manage the Home Garden — Iowa State Extension](https://yardandgarden.extension.iastate.edu/how-to/using-growing-degree-days-manage-home-garden) — GDD-Basis Kühlsaison-Gemüse
16. [Aphidius colemani — Koppert](https://www.koppert.com/crop-protection/biological-pest-control/parasitic-wasps/aphidius-colemani/) — Blattlaus-Nützling, Ausbringrate
17. [Aphidend (Aphidoletes aphidimyza) — Koppert](https://www.koppert.com/aphidend/) — Gallmücke gegen Blattläuse, Ausbringrate
18. [Phytoseiulus persimilis — Koppert](https://www.koppertus.com/crop-protection/biological-pest-control/predatory-mites/phytoseiulus-persimilis/) — Spinnmilben-Raubmilbe, Rate / Klimabedarf
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Batch 11, Issue #301 seed-profile-backfill) -->
19. [How to grow Bloomsdale long standing spinach — UNH Extension](https://extension.unh.edu/resource/how-grow-bloomsdale-long-standing-spinach-spinacia-oleracea) — Keimtemperatur/-dauer
20. [Effect of Temperature on Seed Germination in Spinach — ResearchGate](https://www.researchgate.net/publication/312048125_Effect_of_Temperature_on_Seed_Germination_in_Spinach_Spinacia_oleracea) — Keimtemperatur-Optimum 20 °C, Inhibition >20–25 °C
21. [Spinach Growing Guide — UF Seeds](https://www.ufseeds.com/spinach-growing-info.html) — Saattiefe ½ Zoll
22. [Grow Spinach from Seed in the Garden — Backbone Valley Nursery](https://backbonevalleynursery.com/grow-spinach-from-seed-in-the-garden/) — Saattiefe ½ Zoll
23. [Do Spinach Seeds Need Light to Germinate? — Chef's Resource](https://www.chefsresource.com/do-spinach-seeds-need-light-to-germinate/) — Dunkelkeimer (negativ photoblastisch)
24. [7 Seeds That Need Light and 8 That Require Darkness — Gardening Know How](https://www.gardeningknowhow.com/garden-how-to/seeds/seeds-that-need-light-and-seeds-that-need-darkness-to-germinate) — Dunkelkeimer-Bestätigung
25. [Seed Viability Chart — High Mowing Organic Seeds](https://www.highmowingseeds.com/blog/seed-viability-chart/) — Keimfähigkeitsdauer 1–5 Jahre
26. [Seed Storage Guidelines — Johnny's Selected Seeds](https://www.johnnyseeds.com/growers-library/reference-documents/seed-storage-guidelines.html) — Keimfähigkeitsdauer, Lagerbedingungen
27. [Bloomsdale Organic Spinach Seeds — UF Seeds](https://www.ufseeds.com/product/bloomsdale-organic-spinach-seeds---1-ounce/OSPBL-1+Ounce.html) — 69 Korn/g
28. [Seaside F1 Spinach Seeds — UF Seeds](https://www.ufseeds.com/product/seaside-f1-spinach-seeds---500000-seeds/SPSS-500,000seeds.html) — 81 Korn/g
29. [Direct Seeding Guidelines — Johnny's Selected Seeds](https://www.johnnyseeds.com/growers-library/methods-tools-supplies/direct-seeding/direct-seeding-guidelines.html) — 12–15 Korn/Fuß Reihenlänge
30. [How to Plant Spinach Seeds — Eden Brothers Planting Guides](https://grow.edenbrothers.com/planting-guides/spinach-seeds/) — Square-Foot-Gardening-Dichte (9 Korn/sqft)
31. RHS — Spinach: Grow your own (Pflanzabstand 15 cm, Reihenabstand 20 cm; Sonne oder Halbschatten): https://www.rhs.org.uk/vegetables/spinach/grow-your-own
32. Südtiroler Bauernbund, Merkblatt „Fruchtfolgen im Gemüsebau“ (2022) — Tabelle 1 Anbaupausen, Tabelle 2 Zehrerklassen: https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf
33. LKSH — Fruchtfolge im Garten (Zehrergruppen, Anbaupausen): https://www.lksh.de/fileadmin/PDFs/Gartenbau/Fruchtfolge_im_Garten.pdf
34. Natur im Garten Burgenland — Fruchtfolge im Gemüsegarten (Zehrerbeete): https://www.burgenland.at/fileadmin/user_upload/NiG_BGLD_Fruchtfolge_im_Gemuesegarten.pdf
35. Landwirtschaftskammer NRW — Fruchtfolge im Gemüsegarten planen (2020): https://www.landwirtschaftskammer.de/presse/aa-2020-06-03.htm
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 -->
