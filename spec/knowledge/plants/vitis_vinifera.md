# Weinrebe — Vitis vinifera

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Pflanzen-Kölle Weintrauben, Plantura Weinreben düngen, Gaertnernwir Weinrebe, Naturadb Vitis vinifera, Hausgarten Weintrauben

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Vitis vinifera | `species.scientific_name` |
| Volksnamen (DE/EN) | Weinrebe, Weintraube; Grape Vine | `species.common_names` |
| Familie | Vitaceae | `species.family` → `botanical_families.name` |
| Gattung | Vitis | `species.genus` |
| Ordnung | Vitales | `botanical_families.order` |
| Wuchsform | vine | `species.growth_habit` |
| Pflanzentyp | — | `species.kc_plant_type` |
| Wurzeltyp | taproot | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
<!-- Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht wiederholt über mehrere Jahre) | `lifecycle_configs.flowering_strategy` |
<!-- /Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 10 | `species.base_temp` |
| Lebensdauer (Jahre) | 20–50 (Standort produktiv; einzelne Reben deutlich älter) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | true | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (chilling/Endodormanz-Bruch, nicht echte Vernalisation) | true | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage (chilling, abgeleitet aus ~600 h bei 0–7°C) | 25 | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: tagneutral, kein photoperiodischer Blühtrigger --> | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

| USDA Zonen | 5a–9b | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Winterhart bis -20°C (europäische Sorten); PIWI-Sorten (pilzwiderstandsfähig) besser für Norddeutschland; auf Reblaus-resistente Unterlagen achten | `species.hardiness_detail` |
| Heimat | Vorderasien, Kaukasus, Mittelmeerraum | `species.native_habitat` |
| Allelopathie-Score | 0.0 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | medium_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Bestäuber erforderlich (requires pollinator) | false | `species.requires_pollinator` |
| Kreuzbefruchtungsgruppe (pollinator group) | <!-- leer: selbstfruchtbar, keine pomologische Gruppe --> | `species.pollinator_group` |
| Empfohlene Befruchter-Sorten (compatible pollinators) | <!-- leer: selbstfruchtbar --> | `species.compatible_pollinators` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Bestäubung:** Kultivierte Weinreben tragen zwittrige (hermaphrodite), selbstfruchtbare Blüten und sind auf Selbstbestäubung (Windbestäubung) ausgelegt — eine zweite Sorte als Pollenspender ist NICHT erforderlich. Insekten spielen eine untergeordnete Rolle; ungünstige Witterung (Wind/Regen) zur Blüte kann den Fruchtansatz beeinträchtigen.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->


### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Stecklinge oder veredelte Pflanzen) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | 9, 10 (September–Oktober; für Norddeutschland frühe Sorten wählen) | `species.harvest_months` |
| Blütemonate | 6 (Juni; unscheinbar, windbestäubt/selbstfruchtbar) | `species.bloom_months` |

**Für Norddeutschland:** Früh reifende Sorten wählen — 'Lakemont' (kernlos, früh), 'Phoenix', 'Regent', 'Birstaler Muskat'. PIWI-Sorten (pilzwiderstandsfähig) stark empfohlen: 'Regent', 'Johanniter', 'Solaris' (weniger Fungizidbehandlungen nötig).

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem, grafting | `species.propagation_methods` |
| Schwierigkeit | moderate | `species.propagation_difficulty` |

**Hinweis:** Holzige Stecklinge im Winter (Dezember–Februar), 3–5 Augen lang. Bewurzelung im Gewächshaus. Veredelung auf Reblaus-resistente Unterlagen (SO4, 125 AA, Teleki 5C) schützt vor Reblaus.

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Früchte (für Hunde und Katzen; Nierenversagen!) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Unbekannte Verbindungen (nephrotoxisch für Hunde/Katzen) | `species.toxicity.toxic_compounds` |
| Schweregrad | severe (für Hunde/Katzen) / none (für Menschen) | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

**WARNUNG:** Weintrauben sind für Hunde und Katzen HOCHGIFTIG (Nierenversagen auch bei kleinen Mengen). Zugang unbedingt unterbinden!

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | winter_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 1, 2, 3 (Januar–März, im laublosen Zustand; VOR dem Saftfluss) | `species.pruning_months` |

**KRITISCH:** Schnitt im laublosem Zustand (Dezember–Februar). Trauben wachsen NUR an einjährigen Trieben, die auf zweijährigem Holz stehen. Einjährige Fruchttriebe auf 2–3 Augen zurückschneiden. Je nach Erziehungsform (Einstiel, Mehrstiel, Halbbogen). Starker Rückschnitt = weniger Trauben, aber bessere Qualität.

**Warnzeichen:** Weinreben "bluten" bei zu spätem Schnitt (Saftfluss). Das ist nicht direkt schädlich, aber kräftezehrend — besser im Januar/Februar schneiden.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | 30–60 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 50 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 200–600 (rankend; sortenabhängig) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 200–400 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 150–250 | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | yes | `species.balcony_suitable` |
| Gewächshaus empfohlen | true | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | true | `species.support_required` |
| Substrat-Empfehlung (Topf) | Mineralarmes, tiefgründiges Substrat; pH 6,0–7,5; durchlässig; Splitt/Kies-Anteil für Mineralisierung; Drainageschicht | — |

**Norddeutschland:** Spalier an Südwand empfohlen für maximale Wärmeausbeute. Gewächshaus oder Folientunnel verlängert die Saison und schützt vor Pilzkrankheiten (weniger Niederschlag auf Laub).

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: in Literatur untersucht, aber kein konsistenter Zahlenwert aus 2 Quellen --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz | full_sun | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | 30–100 (Hauptmasse Feinwurzeln 30–45 cm; in lockerem Boden tiefer) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | moderately_sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Substrat-ECe, dS/m; Maas-Hoffman a) | 1.5 | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m; Maas-Hoffman b) | 9.6 | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 6.0–6.5 | `species.soil_ph_preference` |

**Hinweise:** Lichtsättigung (light saturation) liegt deutlich höher (~550–1200 µmol/m²/s, temperaturabhängig) — gehört NICHT in den Kompensationspunkt. Weinrebe reagiert morphologisch eher auf Blaulicht-Attenuierung als auf R:FR. Der pH-Vorzug 6.0–6.5 ist enger als die in §1.6/§2.3 genannte Toleranzspanne (pH 6.0–7.5), die den noch verträglichen Bereich beschreibt — das Optimum liegt bei pH ~6.5. ECe-Schwelle bezieht sich auf den Bodensättigungsextrakt (soil saturation extract ECe), NICHT auf die Gießwasser-EC.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 120–150 | `species.spacing_cm` |
| Reihenabstand (cm) | 150–180 | `species.row_spacing_cm` |
| Quelle Abstände | RHS, „How to grow grapes“ (Hausgarten-Empfehlung: „If planting more than one vine, set them 1.2-1.5m (4-5ft) apart. If you have room for a mini-vineyard … space the rows 1.5–1.8m (5–6ft) apart“), https://www.rhs.org.uk/fruit/grapes/grow-your-own. Hinweis: Wert gilt für Hausgarten-Rebanlage (RHS); Erwerbsrebanlagen-Abstände wurden nicht gelesen und sind nicht übertragbar | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | full_sun (siehe 1.7) | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „How to grow grapes“ („for a successful crop of ripe grapes, they need a warm, sheltered, sunny location“), https://www.rhs.org.uk/fruit/grapes/grow-your-own | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Austrieb | 14–28 | 1 | false | false | low |
| Vegetatives Wachstum | 60–90 | 2 | false | false | medium |
| Blüte | 7–14 | 3 | false | false | medium |
| Fruchtreife (Véraison bis Ernte) | 60–90 | 4 | false | true | high |
| Holzreife / Winterruhe | 90–150 | 5 | true | false | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Fruchtreife

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 500–900 (vollsonnig) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 30–50 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 22–32 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 15–20 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 40–60 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 45–65 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.8–1.6 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 2.0 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 25–30 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (Vollsonne, R:FR ≈ 1.1) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 7–14 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 5000–15000 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Vegetatives Wachstum

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 400–700 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 25–40 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 18–28 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 12–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 55–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.6–1.2 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.6 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 25–30 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5 (Vollsonne, R:FR ≈ 1.1) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 5–10 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 5000–15000 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Austrieb | 2:1:1 | — | 6.0–7.5 | 100 | 50 | — | 3 |
| Vegetativ | 2:1:2 | — | 6.0–7.5 | 120 | 60 | — | 3 |
| Fruchtreife | 1:1:3 | — | 6.0–7.5 | 80 | 50 | — | 2 |
| Holzreife | 0:1:2 | — | 6.0–7.5 | 60 | 40 | — | 1 |
| Winterruhe | 0:0:0 | 0.0 | — | — | — | — | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoffe (micronutrients) je Phase:**

| Phase | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------|----------|----------|----------|
| Austrieb | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Vegetativ | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Fruchtreife | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |

> Hinweis: Mn/Zn/Cu/Mo werden von der Weinrebe nur in sehr geringen Mengen benötigt; ihre Verfügbarkeit ist stark pH-abhängig. Spitzenbedarf (Zn, B) tritt um Blüte und Véraison auf, dann oft als Blattdüngung (foliar) appliziert. Belastbare, quellengestützte ppm-Sollwerte für Nährlösungen (fertigation) ließen sich nicht aus zwei unabhängigen Quellen bestätigen — Felder daher als DATEN FEHLEN markiert (KA-Felder: `nutrient_profiles.manganese_ppm` / `zinc_ppm` / `copper_ppm` / `molybdenum_ppm`).
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch/Mineralisch (Freiland)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Kompost (gut verrottet) | eigen | organisch | 3–5 L/m² | Herbst/Frühjahr | Bodenverbesserung |
| Hornspäne | Oscorna | organisch | 50–70 g/m² | März–April | Stickstoff |
| Kaliumsulfat (Sulfate of Potash) | diverse | mineralisch | 30–50 g/m² | September | Holzreife; Fruchtqualität |
| Basaltmehl | diverse | mineralisch | 100–200 g/m² | Frühjahr | Mineralversorgung |

### 3.2 Düngungsplan

| Monat | Phase | Produkt | Menge | Hinweise |
|-------|-------|---------|-------|----------|
| März–Apr | Austrieb | Kompost + Hornspäne | 3 L/m² + 50 g/m² | Pflanzung: Kompost in Pflanzloch |
| Sep | Holzreife | Kaliumsulfat | 40 g/m² | Holzreife fördern; Winterfestigkeit |
| KEIN | Stickstoff nach Jul | — | — | Stickstoff erhöht Blattkrankheiten |

### 3.3 Besondere Hinweise zur Düngung

Kein stickstoffreicher Dünger ab Juli — weiche Triebe sind anfällig für Peronospora und Oidium. Weinreben auf mineralarmem Boden auspflanzen (fördert Aromaentwicklung). Kali im September stärkt die Holzreife und Frostresistenz.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | mediterranean | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 7 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 5.0 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Sparsam gießen — Trockenstress fördert Aroma; kein Staunässe; Tröpfchenbewässerung ideal (Laub trockenhaltend) | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 90 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3–6, 9 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | 24–36 | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | true | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Rückschnitt | Im laublosen Zustand; VOR dem Saftfluss | hoch |
| März–Apr | Pflanzung möglich | Containerware; Spalier vorbereiten | mittel |
| Jun | Fungizidbehandlung | Besonders bei Regen; PIWI-Sorten: weniger | hoch |
| Jul–Aug | Einblättern | Blätter um Trauben entfernen (Auslichten) | mittel |
| Sep–Okt | Ernte | Vollreife; Zucker messen (Oechsle-Grad) | hoch |
| Sep | Kali-Düngung | Holzreife | mittel |
| Nov | Bodenbearbeitung | Kompost einarbeiten; Rebe mulchen | niedrig |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | needs_protection | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | mulch | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 11 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | prune | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 1 | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | none | `overwintering_profiles.winter_watering` |

**Hinweis für Norddeutschland:** Winterschutz empfehlenswert in Zone 7b — Stammbereich mulchen; junge Pflanzen und Kübelpflanzen einwickeln oder in Schutzraum. Bei starkem Frost (unter -15°C): Gefrierschäden an Holz möglich.

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Reblaus | Daktulosphaira vitifoliae | Gallen an Blättern; Wurzelgallen → Absterben | root, leaf | alle | difficult |
| Traubenwickler | Lobesia botrana | Larven in Trauben; Schimmeleintritt | fruit | Fruchtreife | medium |
| Spinnmilben | Panonychus ulmi | Rötlichbraune Blätter; Gespinste | leaf | vegetative (Hitze) | medium |
| Rebzikade | Empoasca vitis | Blattrandverbräunung ("Vergilbungskrankheit") | leaf | vegetative | difficult |

**Reblaus:** Ausschließlich auf veredelten Unterlagen (SO4, Teleki 5C) pflanzen — absoluter Schutz vor Reblaus. Europäische Sorten auf eigener Wurzel (Freilandreben ohne Unterlage) sind extrem anfällig.

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Peronospora (Falscher Mehltau) | fungal-like (Plasmopara viticola) | Ölflecken auf Blättern; weißes Sporenlager unten; Trauben verdorren | Feuchtigkeit > 10 mm; Temp >12°C | 5–15 (3 Ausbrüche/Jahr) | vegetative, fruiting |
| Oidium (Echter Mehltau) | fungal (Erysiphe necator) | Weißlich-grauer Belag; Reißen der Beerenoberfläche | Trocken-warm; schlechte Luftzirkulation | 7–14 | vegetative, fruiting |
| Botrytis-Grauschimmel | fungal (Botrytis cinerea) | Grauer Schimmel auf reifen Trauben | Feuchtigkeit; enge Bestandsstruktur | 3–7 | Fruchtreife |

**PIWI-Sorten:** Pilzwiderstandsfähige Sorten (Regent, Johanniter, Solaris, Phoenix, Lakemont) brauchen deutlich weniger Fungizidbehandlungen — ideal für ökologischen Anbau in Norddeutschland.

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Typhlodromus pyri (Raubmilbe) | Spinnmilben | natürliche Ansiedlung | 14–28 |
| Trichogramma brassicae | Traubenwickler-Eier | nach Herstellerangabe | 7–14 |
| Lacewings / Chrysoperla | diverse | 5–10 | 14 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Schwefel-Präparate | chemical | Schwefel | Sprühen alle 10–14 Tage | 14 | Oidium |
| Kupfer-Präparate | chemical | Kupferoxydul | Max. 3 kg Cu/ha/Jahr | 14 | Peronospora |
| Kaliumhydrogencarbonat | biological | KHCO3 | Sprühen | 0 | Oidium (schwach) |
| Einblättern / Auslichten | cultural | — | Luftzirkulation verbessern | 0 | Botrytis, Oidium |
| PIWI-Sortenwahl | cultural | — | Bei Pflanzung | 0 | Peronospora, Oidium |

### 5.5 Resistenzen der Art

| Resistenz gegen | Typ | KA-Edge |
|----------------|-----|---------|
| PIWI-Sorten (Regent, Johanniter): Peronospora-/Oidium-resistent | Krankheit | `resistant_to` |
| Veredelung auf SO4/Teleki: Reblaus-resistent | Schädling | `resistant_to` |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Mittelzehrer |
| Fruchtfolge-Kategorie | Kletterpflanzen / Weichenobst |
| Anbaupause (Jahre) | Mehrjährig; Standort 20–50 Jahre |
| Zehrerstufe | light_feeder |
| Zehrerstufe — Quelle | RHS, „How to grow grapes“ (Reben in regelmäßig gemulchtem Boden „shouldn’t need any additional feeding“), https://www.rhs.org.uk/fruit/grapes/grow-your-own; UC IPM (Univ. of California), Grape Fertilization Guide (Dünger „may rarely be needed in some aeras with rich soil“ [sic]; „Avoid excessive fertilization and rich soil, however, because they will contribute to excessive vine vigor“), https://ipm.ucanr.edu/home-and-landscape/grape-fertilization-guide/. Beide Quellen sind indirekt (keine nennt Schwach-/Mittel-/Starkzehrer) und Hausgarten-Ratgeber; widerspricht dem Bestandswert Mittelzehrer in dieser Tabelle. |
| Zehrerstufe — Konfidenz | low (indirekte Aussagen zu geringem Düngebedarf, keine Zehrerklassifikation; Widerspruch zum Bestandswert) |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle nennt für die Art eine Stickstofffixierung bzw. deren Fehlen; Wert bleibt null --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: Dauerkultur (Rebe), keine gelesene Quelle für eine Anbaupause; Wert bleibt null --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Lavendel | Lavandula angustifolia | 0.8 | Bestäuber; Spinnmilbenabwehr; trockener Standort | `compatible_with` |
| Tagetes | Tagetes patula | 0.8 | Nematoden-Abwehr | `compatible_with` |
| Wilde Möhre | Daucus carota | 0.7 | Schwebfliegen anlocken (Nützlinge) | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Kohl-Arten | Brassica spp. | Fördert Botrytis durch hohe Feuchtigkeit in Nachbarschaft | mild | `incompatible_with` |

---

## 7. CSV-Import-Daten (KA REQ-012 kompatibel)

### 7.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months,harvest_months
Vitis vinifera,"Weinrebe;Weintraube;Grape Vine",Vitaceae,Vitis,perennial,day_neutral,vine,taproot,"5a;5b;6a;6b;7a;7b;8a;8b;9a;9b",0.0,"Vorderasien, Kaukasus, Mittelmeerraum",yes,45,50,500,300,200,no,yes,true,true,medium_feeder,false,hardy,"6","9;10"
```

---

## Quellenverzeichnis

1. [Pflanzen-Kölle — Weintrauben](https://www.pflanzen-koelle.de/ratgeber/pflanzen-a-z/wie-pflege-ich-meine-weintrauben-richtig/) — Pflege, Schnitt
2. [Plantura — Weinreben düngen](https://www.plantura.garden/obst/weintrauben/weinreben-duengen) — Düngung
3. [Gaertnernwir — Weinrebe](https://gaertnernwir.de/weinrebe-vitis-vinifera/) — Schädlinge, Krankheiten
4. [Naturadb — Vitis vinifera](https://www.naturadb.de/pflanzen/vitis-vinifera/) — Steckbrief
5. [Hausgarten — Weintrauben](https://www.hausgarten.net/weintrauben-vitis/) — Pflege umfassend
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
6. [eVineyard Blog — Growing Degree Days in the Vineyard](https://www.evineyardapp.com/blog/2017/03/01/why-the-need-to-calculate-growing-degree-days-in-vineyard/) — GDD-Basistemperatur 10°C, Phänologie
7. [AJEV — Budbreak and Flowering Base Temperatures for Vitis vinifera (Douro)](https://www.ajevonline.org/content/49/1/74) — GDD-Basistemperatur, Phänologie-Schwellen
8. [Frontiers in Plant Science — Current progress in salt tolerance in Vitis vinifera (PMC10881718)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10881718/) — Salztoleranz-Klasse moderately sensitive, ECe-Schwelle, Slope
9. [USDA-ARS — Grape Rootstock Response to Salinity (Suarez 2019)](https://www.ars.usda.gov/ARSUSERFILES/51100/2019SuarezAgronomy.PDF) — Maas-Hoffman ECe-Schwellen je Unterlage
10. [StonePost Gardens — How Deep Do Grapevine Roots Grow](https://stonepostgardens.com/how-deep-do-grapevine-roots-grow/) — effektive Wurzeltiefe, Feinwurzelzone
11. [Cornell — Soil pH and Mineral Nutrition of Vitis vinifera Varieties](https://blogs.cornell.edu/newfruit/files/2017/01/Soil-pH-and-Mineral-Nutrition-of-Vitis-vinifera-Varieties-copy-16qst74.pdf) — Boden-pH-Vorzug 6.0–6.5
12. [Greer & Weedon, Plant Cell & Environment — Photosynthetic responses to temperature of Vitis vinifera Semillon](https://pubmed.ncbi.nlm.nih.gov/22150771/) — T_opt ~30°C, Lichtsättigung 550–1200 µmol
13. [Frontiers in Plant Science — Flooding Responses on Grapevine (PMC6443911)](https://pmc.ncbi.nlm.nih.gov/articles/PMC6443911/) — Staunässe-/Hypoxie-Empfindlichkeit
14. [Canadian Journal of Plant Science — Bud dormancy, chilling requirement, cold hardiness in Vitis vinifera](https://cdnsciencepub.com/doi/10.1139/cjps-2020-0332) — Endodormanz/Chilling-Bedarf (~600 h bei 0–7°C)
15. [Trione Vineyards — Vitis vinifera Vines are Hermaphroditic / self-pollinating](https://trionewinery.com/2021/04/21/vitis-vinifera-vines-are-hermaphroditic/) — Selbstfruchtbarkeit, Windbestäubung
16. [PNAS — Multiple independent recombinations led to hermaphroditism in grapevine (PMC8053984)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8053984/) — zwittrige, selbstfruchtbare Blüten
17. [Blue light attenuation mediates shade acclimation of Vitis vinifera cv. Malbec (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S0098847218310268) — Vollsonne R:FR ≈ 1.1, Schatten/Unterwuchs R:FR < 1.1
18. RHS — How to grow grapes (Pflanzabstand 1,2–1,5 m, Reihen 1,5–1,8 m im Hausgarten; sonniger Standort; Düngung): https://www.rhs.org.uk/fruit/grapes/grow-your-own
19. UC IPM — Grape Fertilization Guide (Düngebedarf gering, Übermaß fördert Wuchs): https://ipm.ucanr.edu/home-and-landscape/grape-fertilization-guide/
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
20. [Pet Poison Helpline](https://www.petpoisonhelpline.com/poison/grapes/) — Toxizität: giftig für Hunde (ganze Gattung)
21. [CliniTox Zurich](https://www.vetpharm.uzh.ch/GIFTDB/PFLANZEN/0054_tox.htm) — Toxizität: giftig für Hunde (Art)
22. [Blue Cross](https://www.bluecross.org.uk/advice/dog/health-and-injuries/plants-poisonous-to-dogs) — Toxizität: giftig für Hunde (Art)
23. [PDSA](https://www.pdsa.org.uk/pet-help-and-advice/looking-after-your-pet/all-pets/poisonous-plants) — Toxizität: giftig für Hunde (Art)
24. [MSD Vet Manual (grape chapter)](https://www.msdvetmanual.com/toxicology/food-hazards/grape-raisin-and-tamarind-vitis-spp-tamarindus-spp-toxicosis-in-dogs) — Toxizität: giftig für Hunde (ganze Gattung)
25. [Cornell Riney Canine Health Center](https://www.vet.cornell.edu/departments-centers-and-institutes/riney-canine-health-center/canine-health-information/grape-and-raisin-toxicity) — Toxizität: giftig für Hunde (ganze Gattung)
<!-- /Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
