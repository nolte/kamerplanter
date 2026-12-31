# Rhabarber — Rheum rhabarbarum

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Plantura Rhabarber, Lubera Rhabarber 13 Tipps, Pflanzen-Kölle Rhabarber, Meine-Ernte.de Rhabarber

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Rheum rhabarbarum | `species.scientific_name` |
| Volksnamen (DE/EN) | Rhabarber, Gemüserhabarber; Rhubarb, Garden Rhubarb | `species.common_names` |
| Familie | Polygonaceae | `species.family` → `botanical_families.name` |
| Gattung | Rheum | `species.genus` |
| Ordnung | Caryophyllales | `botanical_families.order` |
| Wuchsform | herb | `species.growth_habit` |
| Pflanzentyp | — | `species.kc_plant_type` |
| Wurzeltyp | rhizomatous | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
<!-- Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht wiederholt über mehrere Jahre) | `lifecycle_configs.flowering_strategy` |
<!-- /Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 5 (Kühlsaison-Staude; Austrieb ab ~4–7 °C) | `species.base_temp` |
| Lebensdauer (Jahre) | 10–15 | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | true (Endodormanz; Kälte < 4 °C nötig für Austrieb) | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich | true (chilling — Knospenruhe-Bruch, ca. 5 Wochen bei 4 °C) | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | 35 | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: Blüte/Schossen vernalisations- und hitzegesteuert, nicht photoperiodisch; Wuchs wird durch Langtag gefördert, Dormanz durch Kurztag induziert --> | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| USDA Zonen | 3a–8b | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Sehr winterhart bis −25 °C; benötigt Kältephasen für gutes Wachstum (Vernalisierung); ideal für Norddeutschland | `species.hardiness_detail` |
| Heimat | Zentralasien (China, Sibirien) | `species.native_habitat` |
| Allelopathie-Score | 0.0 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | heavy_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Pflanzung von Rhizomteilen) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | 4, 5, 6 (traditionell bis Johannistag; erstes Jahr nicht ernten!) | `species.harvest_months` |
| Blütemonate | 5, 6, 7 (Blütenstand sollte abgeschnitten werden!) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | division, seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true (BLÄTTER giftig — nur Stiele essbar!) | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Blätter (hochgiftig!), Blüten; Stiele essbar | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Oxalsäure (Blätter: 0.5–1% Oxalsäure); Anthrachinone | `species.toxicity.toxic_compounds` |
| Schweregrad | severe (Blätter) | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | after_harvest (Blütenstände SOFORT abschneiden sobald sichtbar) | `species.pruning_type` |
| Rückschnitt-Monate | 5, 6, 11 | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | limited (sehr große Kübel min. 50 L) | `species.container_suitable` |
| Empf. Topfvolumen (L) | 50–80 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 40 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 60–150 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 80–120 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 80–100 | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | limited | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung | Tiefgründige, humose, gut durchlässige Erde; pH 5,5–6,5; kein Staunässe | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt (light compensation point) min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: kein artspezifischer Messwert für Rheum rhabarbarum belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade (bevorzugt volle Sonne, toleriert lichten Schatten) | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 30–45 (fleischige Speicherwurzeln 12–18 in) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (Phytophthora-Kronenfäule bei schlechter Drainage) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: keine 2 unabhängigen seriösen Quellen mit Maas-Hoffman-Einstufung für Rhabarber --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Substrat-ECe, dS/m) | <!-- DATEN FEHLEN --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (soil pH preference) | 5.5–6.5 (konsistent mit §1.6/§2.3; toleriert bis ~6.8) | `species.soil_ph_preference` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
### 1.8 Saatgut & Keimung (Seed Profile)

> Rhabarber wird überwiegend vegetativ durch Rhizomteilung vermehrt (siehe §1.3); Aussaat ist als Sekundärmethode dokumentiert (v. a. für Sortenzüchtung/neue Pflanzen aus Samen) und wird hier recherchiert.

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 13 | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 27 | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 1–2.5 | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 10 (Spanne 10–30 Tage) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 3 (Quellen uneinheitlich: 2–3 Jahre vs. 3–5 Jahre bei kühler/trockener Lagerung) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | light (Gattungs-Studie an Himalaya-Rhabarber-Arten zeigt 87 % Keimung im Licht vs. 9,6 % im Dunkeln; Gattungsevidenz, nicht art-spezifisch belegt für R. rhabarbarum) | `species.seed_profile.light_germination` |
| Vorbehandlung | presoak (1–6 h warmes Wasser); vereinzelt zusätzlich cold_stratification empfohlen | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | <!-- DATEN FEHLEN: keine belegte TKG-Angabe aus 2 unabhängigen Quellen --> | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | <!-- DATEN FEHLEN: Aussaat erfolgt in Presstöpfen/Anzuchtschalen zur Einzelpflanzenanzucht, keine Flächen-Direktsaat --> | `species.seed_profile.sowing_density_per_m2` |

Quellen (§1.8):
1. [RHS — How to grow rhubarb](https://www.rhs.org.uk/vegetables/rhubarb/grow-your-own) — Saattiefe 2,5 cm, Keimtemperatur 13–18 °C, bis zu 30 Tage
2. [Seeds and Soil Organics — Rhubarb Victoria](https://seedsandsoilorganics.com/product/rhubarb-victoria-rheum-rhabarbarum/) — Keimtemperatur 21–27 °C, Keimdauer 7–14 Tage
3. [The Seed Collection — How to Grow Rhubarb Seeds](https://www.theseedcollection.com.au/growguide/rhubarb-seeds) — Saattiefe 10 mm
4. [Gardener's Path — How to Grow Rhubarb From Seed](https://gardenerspath.com/plants/vegetables/propagate-rhubarb-seed/) — Einweichen 4–6 h, Stratifikation als ergänzende Maßnahme genannt
5. [Practical Self Reliance — Growing Rhubarb from Seed](https://practicalselfreliance.com/growing-rhubarb-from-seed/) — Einweichen 1–2 h vor Aussaat
6. [Survival Garden Seeds — Victoria Rhubarb Seeds](https://survivalgardenseeds.com/products/victoria-rhubarb-seeds) — Keimfähigkeit 3–5 Jahre bei kühler/trockener Lagerung
7. [Growplant.org — Rhubarb Life Cycle](https://growplant.org/blog/rhubarb-life-cycle/) — Keimfähigkeit 2–3 Jahre
8. [Effect of light, temperature and seed mass on germination of two species of the Himalayan rhubarb — ResearchGate](https://www.researchgate.net/publication/235633636_Effect_of_light_temperature_and_seed_mass_on_germination_of_two_species_of_the_Himalayan_rhubarb) — Lichtkeimung 87 % vs. Dunkelkeimung 9,6 % (Gattung Rheum, andere Arten)
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 75–90 | `species.spacing_cm` |
| Reihenabstand (cm) | 91–122 | `species.row_spacing_cm` |
| Quelle Abstände | In der Reihe: RHS, „How to grow rhubarb“, https://www.rhs.org.uk/vegetables/rhubarb/grow-your-own („space them 75–90cm (30–35in) apart“). Reihenabstand und Gegenprobe: University of Arkansas Extension FSA-6076 „Rhubarb“, https://www.uaex.uada.edu/publications/PDF/FSA-6076.pdf („Space roots 36 to 48 inches apart in rows 3 to 4 feet apart“ = 91–122 cm) und UConn Home & Garden Education Center, https://homegarden.cahnr.uconn.edu/factsheets/rhubarb („spaced 3-4’ apart in rows that are also 3-4’ apart“) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | partial_shade (Bestand §1.7) | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „How to grow rhubarb“, https://www.rhs.org.uk/vegetables/rhubarb/grow-your-own („grows best in an open, sunny site“, verträgt leichten Schatten); University of Arkansas FSA-6076, https://www.uaex.uada.edu/publications/PDF/FSA-6076.pdf („Light – sunny“) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht (Saisonaler Zyklus)

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Winterruhe / Dormanz | 90–120 | 1 | false | false | high |
| Frühjahrsaustrieb | 21–35 | 2 | false | false | medium |
| Ernte-Phase | 42–60 | 3 | false | true | high |
| Sommer-Regeneration | 90–120 | 4 | true | false | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Ernte-Phase (April–Juni)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 200–500 (halbschattig verträglich) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 12–22 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 12–22 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 4–12 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–75 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–80 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.5–1.0 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.4 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 15–21 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (Freiland/Vollsonne) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 5–7 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 1000–3000 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Dormanz | 0:0:0 | 0.0 | — | — | — | — | — |
| Austrieb | 3:1:2 | 1.2–1.8 | 5.5–6.5 | 100 | 50 | — | 3 |
| Ernte | 2:1:2 | 1.0–1.5 | 5.5–6.5 | 80 | 50 | — | 2 |
| Regeneration | 3:1:2 | 1.5–2.0 | 5.5–6.5 | 120 | 60 | — | 3 |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoffe je Phase** (general-purpose Richtwerte einer ausgewogenen Nährlösung; keine rhabarber-spezifischen Messwerte publiziert):

| Phase | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------|----------|----------|----------|
| Dormanz | 0.0 | 0.0 | 0.0 | 0.0 |
| Austrieb | 0.5 | 0.25 | 0.05 | 0.05 |
| Ernte | 0.5 | 0.25 | 0.05 | 0.05 |
| Regeneration | 0.5 | 0.25 | 0.05 | 0.05 |

KA-Felder: `nutrient_profiles.manganese_ppm`, `nutrient_profiles.zinc_ppm`, `nutrient_profiles.copper_ppm`, `nutrient_profiles.molybdenum_ppm`.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (bevorzugt)

| Produkt | Marke | Typ | Ausbringrate | Saison |
|---------|-------|-----|-------------|--------|
| Reifer Stallmist | — | organisch | 5–10 L/m² | Herbst/Winter (um die Pflanze, NICHT aufs Herz!) |
| Kompost | eigen | organisch | 5–8 L/m² | Herbst |
| Hornspäne | Oscorna | organisch-N | 80–100 g/m² | Frühjahr nach der Ernte |

#### Mineralisch (Ergänzung)

| Produkt | Marke | Typ | NPK | Ausbringrate | Phasen |
|---------|-------|-----|-----|-------------|--------|
| Gemüsedünger | Compo | base | 14-7-17 | 60–80 g/m² | Nach der Ernte (Jun) |

### 3.2 Besondere Hinweise zur Düngung

Rhabarber ist Starkzehrer mit hohem Stickstoffbedarf. Wichtig: Dünger NIE direkt auf das Herzstück legen (Fäulnis!). Die wichtigste Düngephase ist NACH der Ernte im Juni, wenn die Pflanze für die nächste Saison Reservestoffe aufbaut. Stallmist im Herbst und Hornspäne im Frühjahr sind die beste Strategie.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | custom | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 5 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 5.0 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Regelmäßig feucht; bei Trockenheit verholzt der Stiel; Staunässe vermeiden | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 30 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3, 6–8 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — (Standzeit 10 Jahre; alle 10 Jahre teilen) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Feb–Mär | Mulch entfernen | Auftauen lassen; Mulch zur Seite räumen | mittel |
| Mär | Frühjahrsdüngung | Hornspäne einarbeiten | hoch |
| Apr–Jun | Ernte | Stiele drehen (nicht abschneiden); immer 3–4 Stiele stehen lassen | hoch |
| Mai–Jun | Blütenstände abschneiden | Sofort abschneiden sobald sichtbar — spart Energie | hoch |
| Jun | Erntestopp | Johanni-Regel: nach dem 24. Juni Ernte beenden | hoch |
| Jun–Aug | Regeneration | Gut gießen und düngen; stehen lassen | mittel |
| Nov | Wintervorbereitung | Laub abschneiden; Kompost/Mist um die Krone legen | mittel |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | mulch (Kompost/Mist um die Krone) | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 11 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | uncover | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 3 | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | none | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Blattläuse | Aphis fabae u.a. | Kolonien, Kräuselung | leaf | vegetative | easy |
| Schnecken | Arion spp. | Fraßschäden | leaf, stem | seedling | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Wurzelfäule | fungal (Phytophthora) | Welke, braune Wurzeln | Staunässe | 7–14 | all |
| Echter Mehltau | fungal | Weißer Belag | Trockene Hitze | 7–14 | summer |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate | Etablierungszeit |
|----------|--------------------|-----------------|--------------|-------------------|
| Schlupfwespe (parasitic wasp) | Aphidius colemani | Blattläuse (Aphis fabae u.a.) | 0,25–4 /m² je Freilassung, präventiv wiederholt | 2–4 Wochen |
| Gallmücke (predatory gall midge) | Aphidoletes aphidimyza | Blattläuse | ca. 0,5–1 /m² wöchentlich bis etabliert | 2–4 Wochen |
| Nematode (molluscicidal nematode) | Phasmarhabditis hermaphrodita | Nacktschnecken (Arion spp.) | ca. 300.000 Juvenile /m² (≈ 3 Mrd./ha), abends auf feuchten Boden | Wirkung nach ~1 Woche |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 6. Fruchtfolge & Mischkultur

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Spinat | Spinacia oleracea | 0.8 | Bodenbeschattung; gleiche Bedürfnisse | `compatible_with` |
| Zwiebeln | Allium cepa | 0.7 | Schädlingsabwehr | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Mangold | Beta vulgaris subsp. vulgaris | Ähnlich hoher Oxalsäuregehalt; Konkurrenz um Nährstoffe bei eng benachbarter Pflanzung | mild | `incompatible_with` |

### 6.4 Fruchtfolge-Einordnung (Beetplanung)

| Feld | Wert |
|------|------|
| Zehrerstufe | medium_feeder |
| Zehrerstufe — Quelle | University of Arkansas Division of Agriculture, FSA-6076 „Rhubarb“ (Craig R. Andersen): „Fertility – medium to rich“, „Fertilizer – medium“, https://www.uaex.uada.edu/publications/PDF/FSA-6076.pdf; abweichend UConn Home & Garden Education Center: „little to no fertilizer“ nötig, https://homegarden.cahnr.uconn.edu/factsheets/rhubarb |
| Zehrerstufe — Konfidenz | low (eine artspezifische Aussage, eine abweichende; keine DACH-Fruchtfolgequelle nennt Rhabarber) |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle, die Nicht-Fixierung belegt --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: Dauerkultur (Arkansas: Pflanzen nach 5–6 Jahren teilen/ersetzen, keine Anbaupause genannt); keine Quelle für einen Fruchtfolgewert --> |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,frost_sensitivity,harvest_months
Rheum rhabarbarum,"Rhabarber;Gemüserhabarber;Rhubarb;Garden Rhubarb",Polygonaceae,Rheum,perennial,day_neutral,herb,rhizomatous,"3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b",0.0,"Zentralasien",limited,65,40,150,120,90,no,limited,false,false,heavy_feeder,hardy,"4;5;6"
```

---

## Quellenverzeichnis

1. [Rhabarber Pflanzenportrait — Plantura](https://www.plantura.garden/gemuese/rhabarber/rhabarber-pflanzenportrait) — Stammdaten, Toxizität
2. [13 Tipps zum Rhabarber — Lubera](https://www.lubera.com/de/gartenbuch/die-13-wichtigsten-tipps-zum-rhabarber-rheum-rhabarbarum-p626) — Praxis-Tipps
3. [Rhabarber pflegen — Pflanzen-Kölle](https://www.pflanzen-koelle.de/ratgeber/pflanzen-a-z/wie-pflege-ich-meinen-rhabarber-richtig/) — Düngung
4. [Rhabarber — Meine-Ernte.de](https://www.meine-ernte.de/pflanzen-a-z/obst/rhabarber/) — Ernte, Lagerung
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
5. [Rhubarb — Oregon State University, College of Agricultural Sciences](https://horticulture.oregonstate.edu/oregon-vegetables/rhubarb-0) — Kältebedarf/Dormanz-Bruch (< 4 °C), Wuchstemperaturen, Standort
6. [Growth Cessation and Dormancy Induction in Micropropagated Plantlets of Rheum rhaponticum 'Raspberry' — PMC9820587](https://pmc.ncbi.nlm.nih.gov/articles/PMC9820587) — Kurztag induziert Dormanz, Langtag fördert Wuchs; Temperatur als Modulator; Hitze-Dormanz
7. [Regulation of the Bud Dormancy Development and Release in Micropropagated Rhubarb 'Malinowy' — PMC8835828](https://pmc.ncbi.nlm.nih.gov/articles/PMC8835828/) — Chilling-Bedarf (ca. 5 Wochen bei 4 °C) zum Dormanz-Bruch
8. [Rhubarb — University of Connecticut Home Garden Education Office](https://homegarden.cahnr.uconn.edu/factsheets/rhubarb/) — Boden-pH (5.0–6.8), Wurzeltiefe (12–18 in), Drainage/Phytophthora-Empfindlichkeit, Standort
9. [How to Grow Rhubarb in Your Garden — Utah State University Extension](https://extension.usu.edu/yardandgarden/research/rhubarb-in-the-garden) — Lebensdauer 10–15 Jahre, Teilung
10. [Sun and Soil Requirements for Growing Rhubarb — Food Gardening Network](https://foodgardening.mequoda.com/articles/sun-and-soil-requirements-for-growing-rhubarb/) — pH-Optimum 6.0–6.8, Vollsonne/Halbschatten
11. [Rhubarb: Planting, Growing, and Harvesting — The Old Farmer's Almanac](https://www.almanac.com/plant/rhubarb) — Lebensdauer, Wuchs-/Sommertemperaturen
12. [Aphidius colemani Tech Sheet — Sound Horticulture](https://soundhorticulture.com/pages/aphidius-colemani-tech-sheet) — Ausbringraten Blattlaus-Nützlinge (Aphidius/Aphidoletes)
13. [SLUGTECH SP (Phasmarhabditis hermaphrodita) — Dudutech](https://www.dudutech.com/products/slugtech-sp/) — Nematoden-Ausbringrate gegen Nacktschnecken
14. RHS, How to grow rhubarb: https://www.rhs.org.uk/vegetables/rhubarb/grow-your-own (75–90 cm, open sunny site)
15. University of Arkansas FSA-6076 Rhubarb: https://www.uaex.uada.edu/publications/PDF/FSA-6076.pdf (36–48 in, Reihen 3–4 ft, sunny, Fertilizer medium)
16. UConn Rhubarb: https://homegarden.cahnr.uconn.edu/factsheets/rhubarb (3–4 ft × 3–4 ft; little fertilizer)
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
17. [ASPCA APCC](https://www.aspca.org/pet-care/aspca-poison-control/toxic-and-non-toxic-plants/rhubarb) — Toxizität: giftig für Katzen, Hunde (Art)
18. [PDSA](https://www.pdsa.org.uk/pet-help-and-advice/looking-after-your-pet/all-pets/poisonous-plants) — Toxizität: giftig für Katzen, Hunde (Art)
19. [Pet Poison Helpline](https://www.petpoisonhelpline.com/poison/rhubarb/) — Toxizität: giftig für Katzen, Hunde (Art)
20. [Blue Cross](https://www.bluecross.org.uk/advice/dog/health-and-injuries/plants-poisonous-to-dogs) — Toxizität: giftig für Hunde (ganze Gattung)
21. [Royal Kennel Club](https://www.royalkennelclub.com/toadstools) — Toxizität: giftig für Hunde (Art)
22. [RHS/HTA](https://www.rhs.org.uk/prevention-protection/potentially-harmful-garden-plants) — Toxizität: giftig für Kinder (ganze Gattung)
23. [UC ANR](https://class.ucanr.edu/sites/default/files/2020-08/331780.pdf) — Toxizität: giftig für Kinder (Art)
24. [US Poison Control](https://www.poison.org/articles/plant) — Toxizität: giftig für Kinder (Art)
25. [CAPQ Quebec](https://www.ciusss-capitalenationale.gouv.qc.ca/antipoison/sites/d8/files/Microsites/CAPQ/dep-capq-plantes-toxiques-fra_web.pdf) — Toxizität: giftig für Kinder (Art)
26. [Canadian English-language poison lists (Alberta/Ontario/SickKids, largely the same list)](https://www.ontariopoisoncentre.ca/for-families/common-poisons/plants/) — Toxizität: giftig für Kinder (Art)
27. [NC State Extension](https://plants.ces.ncsu.edu/plants/rheum-rhabarbarum/) — Toxizität: giftig für Kinder (Art)
<!-- /Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
