# Rhododendron — Rhododendron spp.

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Deutsche Rhododendron-Gesellschaft, Lubera Rhododendron düngen, Plantura Rhododendron düngen, Pflanzen-Kölle Rhododendron, Love the Garden Rhododendron

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Rhododendron spp. | `species.scientific_name` |
| Volksnamen (DE/EN) | Rhododendron, Alpenrose; Rhododendron | `species.common_names` |
| Familie | Ericaceae | `species.family` → `botanical_families.name` |
| Gattung | Rhododendron | `species.genus` |
| Ordnung | Ericales | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | fibrous | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
<!-- Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht wiederholt über mehrere Jahre) | `lifecycle_configs.flowering_strategy` |
<!-- /Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 4a–8b (sortenabhängig) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Viele Sorten winterhart bis -25°C; Spätfrostgefahr für Knospen! Norddeutschland Zone 7b–8a: geeignet mit windgeschütztem Standort | `species.hardiness_detail` |
| Heimat | Asien (Himalaya, China), Amerika, Europa | `species.native_habitat` |
| Allelopathie-Score | -0.3 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | light_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 5 | `species.base_temp` |
| Lebensdauer (Jahre) | 30–50 (Gartenkultur; Botanische Gärten >100) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | true | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | true | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | 28 (4–6 Wochen Kälte zum Brechen der Blütenknospen-Endodormanz) | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: tagneutral, kein echter Kurz-/Langtagblüher --> | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

**Hinweis:** Rhododendron hat ausgeprägte Allelopathie durch Phenole — Bodenanreicherung mit Laubabwurf hemmt Nachbarpflanzen unter dem Strauch.

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Hinweis (Photosynthese & GDD):** Rhododendron ist eine immergrüne C3-Pflanze. Die GDD-Basistemperatur 5 °C entspricht dem für holzige Gehölze etablierten Wuchs-/Knospenbruch-Basiswert (Budbreak Tb ≈ 5 °C; Blüh-Tb 6–7 °C). Es handelt sich NICHT um einen Keim-Basiswert. Die "Vernalisation" ist botanisch korrekt ein Kältebedürfnis (Chilling/Endodormanz-Bruch der Blütenknospen), keine echte Vernalisation krautiger Pflanzen.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Stecklinge oder Kauf als Containerpflanze) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierpflanze) | `species.harvest_months` |
| Blütemonate | 4, 5, 6 (sortenabhängig; Einjährig-Frühblüher April, Hauptblüte Mai) | `species.bloom_months` |

**WICHTIG für Norddeutschland:** Spätfrostgefahr nach den Eisheiligen (Mitte Mai) kann Knospen schädigen. Spätblühende Sorten oder geschützter Standort wählen.

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem, layering | `species.propagation_methods` |
| Schwierigkeit | difficult | `species.propagation_difficulty` |

**Hinweis:** Stecklinge im Sommer (Juli/August); Bewurzelung dauert 6–12 Monate. Absenker einfacher. Aussaat extrem langsam (5–10 Jahre bis zur Blüte). Kauf als Containerpflanze empfohlen.

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | alle Teile, besonders Blätter | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Grayanotoxine (Andromedotoxine), Arbutin | `species.toxicity.toxic_compounds` |
| Schweregrad | severe | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

**WARNUNG:** Alle Pflanzenteile stark giftig (Grayanotoxine wirken auf Herzmuskel und Nervensystem).

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | after_harvest | `species.pruning_type` |
| Rückschnitt-Monate | 5, 6 (direkt nach der Blüte) | `species.pruning_months` |

**Hinweis:** Rhododendron bildet Knospen auf altem Holz — Schnitt NUR direkt nach der Blüte (Mai/Juni). Nicht im Winter oder Spätsommer schneiden. Verwelkte Blüten ("Verblühtes auslichten") sofort entfernen, um Kraft für neue Knospen zu sparen.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | 20–60 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 35 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 50–300 (sortenabhängig) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 60–300 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 80–200 | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | yes | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Saure Rhododendronerde; pH 4,0–5,5; torfarme Alternative: Nadelerde + Kokosfaser + Perlite; KEIN Kalk! | — |

**pH-KRITISCH:** pH >6,0 führt zu Chlorose (Eisenmangel). Regelmäßig pH messen!

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | 5 | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | 11 | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | 30–45 | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Substrat-ECe, dS/m) | <!-- DATEN FEHLEN: kein belegter Maas-Hoffman-a-Wert für Rhododendron --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: kein belegter Maas-Hoffman-b-Wert --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | 4.5–5.5 | `species.soil_ph_preference` |

**Hinweise zur Umgebungs-Physiologie:**
- **Lichtkompensationspunkt:** Niedrig (5–11 µmol/m²/s, gemessen an drei *Rhododendron*-Arten) — typisch für schattentolerante Unterwuchs-Pflanzen. Der separate Lichtsättigungspunkt (LSP) liegt deutlich höher bei ~510–665 µmol/m²/s (nicht in das LCP-Feld eintragen).
- **Salztoleranz:** Als holziges Moorbeet-Gehölz mit feinem, flachem Faserwurzelsystem ist Rhododendron salzempfindlich (Klasse `sensitive`); deshalb auch die Empfindlichkeit gegen hartes/salzhaltiges Gießwasser (vgl. §3.3, §4.1). Es liegt keine quantifizierte Maas-Hoffman-Schwelle (Substrat-ECe) für die Gattung vor.
- **pH-Konsistenz:** Der Vorzugsbereich 4,5–5,5 (RHS/Extension) liegt innerhalb des in §1.6/§2.3 genannten tolerierten Kulturbereichs pH 4,0–5,5; pH >6,0 löst Chlorose aus.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 50–100 | `species.spacing_cm` |
| Reihenabstand (cm) | — (nicht zutreffend: Zierstrauch in Einzel- bzw. Gruppenpflanzung, kein Reihenanbau) | `species.row_spacing_cm` |
| Quelle Abstände | Plantura, „Rhododendron pflanzen“ („schwachwüchsige Arten … circa 50 cm, starkwachsende Verwandte bis zu 100 cm“; Ratgeberseite), https://www.plantura.garden/gehoelze/rhododendron/rhododendron-pflanzen | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | partial_shade | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „Rhododendron: Growing guide“ („Choose a site with dappled shade in sheltered conditions“), https://www.rhs.org.uk/plants/rhododendron/growing-guide; Plantura (bevorzugt halbschattige Standorte), https://www.plantura.garden/gehoelze/rhododendron/rhododendron-pflanzen | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Frühjahrsaustrieb | 14–28 | 1 | false | false | low |
| Blüte | 21–42 | 2 | false | false | low |
| Vegetatives Wachstum | 60–90 | 3 | false | false | medium |
| Knospendifferenzierung (Sommer) | 60–90 | 4 | false | false | high |
| Winterruhe | 120–150 | 5 | true | false | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Blüte

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 100–400 (Halbschatten; kein direktes Mittagssonnen) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 8–20 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 12–20 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 5–10 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60–75 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65–80 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.4–0.8 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.1 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | high | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 15–22 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5–0.6 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 4–7 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 2000–5000 | `requirement_profiles.irrigation_volume_ml_per_plant` |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Hinweise zur Blüte-Phase:** Die VPD-Schwelle (1,1 kPa) liegt deutlich oberhalb des Zielkorridors (Oberkante 0,8 kPa) und markiert den kritischen Punkt des stomatären Kollaps für diese feuchteliebende Halbschatten-Phase. VPD-Sensitivität ist `high` (dünne, immergrüne Blätter, flaches Faserwurzelsystem reagieren empfindlich auf trockene Luft). Die Far-Red-Fraction 0,5–0,6 entspricht dem teilbeschatteten Standort (offenes Tageslicht ≈ 0,5; unter leichtem Gehölz-/Unterwuchsschatten leicht erhöht).
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Blüte | 1:2:1 | 0.6–1.0 | 4.0–5.5 | 50 | 30 | — | 3 |
| Vegetativ/Knospendiff. | 1:1:1 | 0.6–1.0 | 4.0–5.5 | 60 | 40 | — | 3 |
| Winterruhe | 0:0:0 | 0.0 | — | — | — | — | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoffe je Phase (Mn/Zn/Cu/Mo, ppm):**

| Phase | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------|----------|----------|----------|
| Blüte | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Vegetativ/Knospendiff. | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |

**Hinweis (Mikronährstoffe):** Für Rhododendron sind KEINE artspezifischen Mn/Zn/Cu/Mo-Zielwerte aus seriösen Quellen belegt; daher als DATEN FEHLEN markiert (KA-Felder `nutrient_profiles.manganese_ppm/zinc_ppm/copper_ppm/molybdenum_ppm`). Als grobe Orientierung gilt für schwachzehrende Ericaceen die allgemeine Gewächshaus-Nährlösungs-Spanne (Mn ≈ 0,25; Zn ≈ 0,13; Cu ≈ 0,02; Mo ≈ 0,02 ppm), die NICHT als artspezifischer Wert eingetragen wird. Entscheidend bleibt der niedrige Substrat-pH (4,0–5,5): Bei korrektem pH sind Mn/Fe gut verfügbar; pH >6,0 verursacht Mangan-/Eisen-Chlorose.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

**WARNUNG:** KEIN Kalk, KEIN kalkhaltiger Dünger, KEIN Leitungswasser in Kalkregionen → Chlorose!

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Spezialdünger Rhododendron

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Compo Rhododendron Langzeitdünger | Compo | mineralisch-sauer wirkend | 80–100 g/m² | Mai + August | Ansäuernde Wirkung |
| Lubera Rhododendron Dünger | Lubera | organisch-mineralisch | nach Herstellerangabe | Mai + August | light_feeder |
| Schüco Azaleen-Dünger | Schüco | mineralisch | nach Herstellerangabe | Mai + August | Azaleen, Rhododendron |
| Gebrauchte Kaffeesätze | — | organisch | 50–100 g/m² | monatlich | pH-Absenkung |
| Regenwasser | — | Wasser | — | ganzjährig | KEIN Leitungswasser in Kalkregionen |

### 3.2 Düngungsplan

| Monat | Phase | Produkt | Menge | Hinweise |
|-------|-------|---------|-------|----------|
| Mai | Nach Blüte | Rhododendron-Langzeitdünger | 80 g/m² | Erste Düngung NACH der Blüte, nicht davor |
| August | Knospendiff. | Rhododendron-Dünger (Herbsttypus mit P+K) | einmalig | Letzte Düngung bis Ende August! |
| KEIN Dünger | Ab September | — | — | Sonst keine Knospendifferenzierung |

### 3.3 Besondere Hinweise zur Düngung

Rhododendron ist ein Schwachzehrer — zu viel Dünger schadet. Düngung ERST nach der Blüte (Mai/Juni), NICHT davor. Kein Dünger nach Ende August. Leitungswasser mit hohem Kalkgehalt unbedingt vermeiden — Regenwasser oder entkalktes Wasser verwenden.

**Chlorose-Behandlung:** Bei gelblichen Blättern (Eisen-/Mangan-Mangel durch zu hohen pH): Flüssiges Eisenchelat sprühen + pH des Substrats senken (Schwefelsäure in Gießwasser: 1 ml 96%ige Schwefelsäure auf 10 L Wasser).

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | custom | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 4 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 2.5 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | KEIN hartes Leitungswasser; Regenwasser bevorzugt; pH des Wassers maximal 6,0; weiches Wasser zwingend | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 90 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 5–8 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | 36–48 | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Apr–Mai | pH-Kontrolle | Boden-pH messen; ggf. ansäuern | hoch |
| Mai–Jun | Blüte | Verblühte Blütenstände ausbrechen (nicht schneiden!) | hoch |
| Mai | Düngung 1 | Rhododendron-Langzeitdünger | mittel |
| Aug | Düngung 2 | Letzte Düngung; P+K-betont | mittel |
| Aug | Gießkontrolle | Trockenstress vermeiden — Knospen fallen sonst | hoch |
| Nov | Wintervorbereitung | Mulchen; Windschutz für empfindliche Sorten | mittel |
| Ganzjährig | Wasser-Qualität | Nur Regenwasser oder weiches Wasser | hoch |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | needs_protection | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | mulch | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 11 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | uncover | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 3 | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | minimal | `overwintering_profiles.winter_watering` |

**Hinweis:** Rhododendron im Winter an frostklaren Sonnentagen gießen (Frosttrockne vermeiden). Windschutz durch Vlies bei empfindlichen Sorten. Kübelpflanzen an frostfreien Ort stellen (unbeheiztes Gewächshaus; Garage) oder tief einwickeln.

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Rhododendron-Zikade | Graphocephala fennahi | Blattflecken; überträgt Knospenfäule | leaf | vegetative (Aug–Sep) | medium |
| Dickmaulrüssler | Otiorhynchus sulcatus | Buchtige Blattrandfraßstellen; Larven fressen Wurzeln | leaf, root | ganzjährig | medium |
| Rhododendron-Spinnmilbe | Oligonychus ilicis | Rötliche Verfärbung; Gespinste | leaf | vegetative (Hitze/Trockenheit) | difficult |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Rhododendron-Knospenfäule | fungal (Seifertia azaleae, übertragen durch Zikade) | Knospen werden braun, trocknen ein | Zikaden-Befall im Sommer | — | Herbst (Erscheinung) |
| Phytophthora-Wurzelfäule | fungal-like (Phytophthora cinnamomi) | Welken; braune Wurzeln; Absterben | Staunässe | 14–28 | alle |
| Chlorose | Physiologisch (Fe, Mn Mangel) | Blätter vergilben zwischen grünen Blattadern | pH zu hoch | — | alle |

**Zikade → Knospenfäule:** Zikade bekämpfen (Insektizid Juli–September) = Knospenfäule verhindern!

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Heterorhabditis bacteriophora | Dickmaulrüssler-Larven | nach Herstellerangabe | 7–14 (>12°C Bodentemperatur) |
| Phytoseiulus persimilis | Spinnmilbe | 10–20 | 14–21 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Gelbtafeln | cultural | — | Aufhängen Juli–September | 0 | Rhododendron-Zikade fangen |
| Neemöl | biological | Azadirachtin | 0.5% sprühen; abends | 3 | Zikade, Spinnmilbe |
| Nematoden (Heterorhabditis) | biological | Nematoden | Gießen auf Boden | 0 | Dickmaulrüssler-Larven |
| Eisenchelat | biological | Fe-EDTA / Fe-EDDHA | Flüssig sprühen oder gießen | 0 | Chlorose |
| Drainage verbessern | cultural | — | Bodenlockerung; Hochbeet | 0 | Phytophthora-Vorbeugung |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Schwachzehrer |
| Fruchtfolge-Kategorie | Moorbeetsträucher |
| Anbaupause (Jahre) | Mehrjährig; Standort dauerhaft |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Astilbe | Astilbe chinensis | 0.9 | Gleiche pH-Ansprüche; Halbschatten | `compatible_with` |
| Heidelbeere | Vaccinium corymbosum | 0.9 | Gleiche saure Bodenbedingungen (pH 4–5) | `compatible_with` |
| Farn | Dryopteris filix-mas | 0.8 | Gleicher Halbschatten-Standort | `compatible_with` |
| Pieris | Pieris japonica | 0.9 | Gleiche Ericaceae-Familie; gleiche Bedingungen | `compatible_with` |
| Hosta | Hosta spp. | 0.8 | Gleicher Halbschatten; toleriert leicht sauren Boden | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Kalksträucher (Flieder, Forsythie) | Syringa, Forsythia | Entgegengesetzte pH-Ansprüche (Rhodo: sauer; diese: neutral/basisch) | severe | `incompatible_with` |
| Gemüsekulturen (allgemein) | diverse | Allelopathische Wirkung durch Rhododendron-Blattabfall | moderate | `incompatible_with` |

### 6.4 Familien-Kompatibilität

| Verwandte Familie | Beziehung | Geteilte Risiken | KA-Edge |
|-------------------|-----------|------------------|---------|
| Ericaceae | `shares_pest_risk` | Dickmaulrüssler, Phytophthora | `shares_pest_risk` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Rhododendron spp. |
|-----|-------------------|-------------|--------------------------------------|
| Pieris | Pieris japonica | Ericaceae; ähnliche Standortansprüche | Dekoratives Frühjahrsaustrieb rot; ähnlich pflegend |
| Lorbeer-Rose | Kalmia latifolia | Ericaceae; ähnlich | Einheimischer in NA; exotische Blüten |
| Azalee (laubwerfend) | Rhododendron luteum | Gleiches Genus; laubabwerfend | Wunderschöner Herbstfarbe; herrlicher Duft |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Rhododendron spp.,"Rhododendron;Alpenrose",Ericaceae,Rhododendron,perennial,day_neutral,shrub,fibrous,"4a;4b;5a;5b;6a;6b;7a;7b;8a;8b",-0.3,"Asien, Amerika, Europa",yes,40,35,200,200,120,no,yes,false,false,light_feeder,false,hardy,"4;5;6"
```

---

## Quellenverzeichnis

1. [Deutsche Rhododendron-Gesellschaft](https://www.rhodo.org/wissenswertes) — Wissenswertes, Zikade, Knospenfäule
2. [Lubera — Rhododendron düngen](https://www.lubera.com/de/gartenbuch/rhododendron-duengen-p4888) — Düngung, pH
3. [Plantura — Rhododendron düngen](https://www.plantura.garden/gehoelze/rhododendron/rhododendron-duengen) — Dünger, Zeitpunkt
4. [Pflanzen-Kölle — Rhododendron](https://www.pflanzen-koelle.de/ratgeber/pflanzen-a-z/wie-pflege-ich-meinen-rhododendron-richtig/) — Dickmaulrüssler, Schnitt
5. [Love the Garden — Rhododendron Pflege](https://www.lovethegarden.com/de-de/artikel/rhododendron-pflege) — Standort, Chlorose
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
6. [PMC — How do leaf anatomies and photosynthesis of three Rhododendron species relate to their natural environments?](https://pmc.ncbi.nlm.nih.gov/articles/PMC5432949/) — peer-reviewed: Lichtkompensationspunkt (LCP 5,16–10,84 µmol/m²/s), Lichtsättigungspunkt (LSP ~510–665 µmol/m²/s), C3-Charakter
7. [PMC — The Light Dependence of Mesophyll Conductance in Evergreen Sclerophyllous Rhododendron Species](https://pmc.ncbi.nlm.nih.gov/articles/PMC7697185/) — peer-reviewed: Photosynthese RuBP-carboxylierungslimitiert (C3), immergrüne Sklerophyllie
8. [Glendoick — What's wrong with my Rhododendron?](https://glendoick.com/Rhododendron-Problems) — Staunässe-Empfindlichkeit (häufigste Todesursache), pH 4,5–5,5, Phytophthora durch schlechte Drainage
9. [JARS / Virginia Tech — Soil pH And Rhododendrons](https://scholar.lib.vt.edu/ejournals/JARS/v41n4/v41n4-delp.htm) — Boden-pH-Vorzug 4,5–5,5, Mikronährstoff-Verfügbarkeit
10. [Pacific Northwest Pest Management — Rhododendron Phytophthora Root Rot](https://pnwhandbooks.org/plantdisease/host-disease/rhododendron-phytophthora-root-rot) — University Extension: Wurzelfäule bei Staunässe, Salz-/Drainage-Empfindlichkeit
11. [greg.app — Rhododendron Roots](https://greg.app/rhododendron-plants-roots/) — Wurzeltiefe 30–45 cm, flaches Faserwurzelsystem
12. [PMC — Interactive Effects of Chilling, Photoperiod, and Forcing Temperature on Flowering Phenology of Temperate Woody Plants](https://pmc.ncbi.nlm.nih.gov/articles/PMC7176907/) — peer-reviewed: GDD-Basistemperatur Budbreak ~5 °C, Chilling-Bedürfnis holziger Sträucher
13. [ISHS — Flowering Response of Azalea (Rhododendron simsii) to Cold Treatment](https://ishs.org/ishs-article/990_7/) — Chilling/Kältebedarf 4–6 Wochen zum Brechen der Blütenknospen-Dormanz
14. [USU Extension — Salinity and Plant Tolerance](https://extension.usu.edu/irrigation/research/salinity-and-plant-tolerance) — University Extension: ECe-Klassifizierung (sensitive <2 dS/m), holzige Ziergehölze überwiegend salzempfindlich
15. RHS — Rhododendron: Growing guide (Standort in lichtem Halbschatten („dappled shade“)): https://www.rhs.org.uk/plants/rhododendron/growing-guide
16. Plantura — Rhododendron pflanzen (Pflanzabstand 50–100 cm; halbschattiger Standort): https://www.plantura.garden/gehoelze/rhododendron/rhododendron-pflanzen
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
17. [ASPCA APCC](https://www.aspca.org/pet-care/aspca-poison-control/toxic-and-non-toxic-plants/rhododendron) — Toxizität: giftig für Katzen, Hunde (ganze Gattung)
18. [Pet Poison Helpline](https://www.petpoisonhelpline.com/poison/azalea/) — Toxizität: giftig für Katzen (ganze Gattung)
19. [Bertero 2020 (review)](https://www.frontiersin.org/journals/veterinary-science/articles/10.3389/fvets.2020.00487/full) — Toxizität: giftig für Katzen, Hunde (ganze Gattung)
20. [Siroka 2023 (Toxins review)](https://mdpi-res.com/d_attachment/toxins/toxins-15-00346/article_deploy/toxins-15-00346.pdf) — Toxizität: giftig für Katzen, Hunde (ganze Gattung)
21. [Katzen Magazin leaflet](https://assets.contentstack.io/v3/assets/blt7f746f0684174ee8/bltea5c773830b22457/KatzenMagazin_Merkblatt_Giftpflanzen.pdf) — Toxizität: giftig für Katzen (Art)
22. [Pet Poison Helpline](https://www.petpoisonhelpline.com/poison/rhododendrons/) — Toxizität: giftig für Hunde (ganze Gattung)
23. [CliniTox Zurich](https://www.vetpharm.uzh.ch/GIFTDB/PFLANZEN/0076_tox.htm) — Toxizität: giftig für Hunde (Art)
24. [Blue Cross](https://www.bluecross.org.uk/advice/dog/health-and-injuries/plants-poisonous-to-dogs) — Toxizität: giftig für Hunde (ganze Gattung)
25. [American Kennel Club](https://www.akc.org/expert-advice/health/poisonous-plants-for-dogs/) — Toxizität: giftig für Hunde (ganze Gattung)
26. [GIZ Bonn](https://gizbonn.de/giftzentrale-bonn/pflanzen) — Toxizität: giftig für Kinder (ganze Gattung)
27. [BfR](https://www.bundesanzeiger.de/pub/publication/cb9rFDxrsetJdU4RBZu/content/cb9rFDxrsetJdU4RBZu/BAnz%20AT%2002.07.2021%20B4.pdf) — Toxizität: giftig für Kinder (ganze Gattung)
28. [Giftnotruf Berlin](https://giftnotruf.charite.de/fileadmin/user_upload/microsites/ohne_AZ/m_cc05/giftnotruf/pdf/Giftnotruf-Berlin-Info.pdf) — Toxizität: giftig für Kinder (ganze Gattung)
29. [RHS/HTA](https://www.rhs.org.uk/prevention-protection/potentially-harmful-garden-plants) — Toxizität: giftig für Kinder (ganze Gattung)
30. [UC ANR](https://class.ucanr.edu/sites/default/files/2020-08/331780.pdf) — Toxizität: giftig für Kinder (ganze Gattung)
31. [US Poison Control](https://www.poison.org/articles/plant) — Toxizität: giftig für Kinder (ganze Gattung)
32. [NC State Extension](https://plants.ces.ncsu.edu/plants/rhododendron/) — Toxizität: giftig für Kinder (ganze Gattung)
<!-- /Quelle: Toxizitätsrecherche 2026-12 (#3456) -->
