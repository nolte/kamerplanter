# Gartenrose — Rosa spp.

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Pflanzen-Kölle Rosen, Gartenratgeber Rosen, Hortipendium Rosen, Grafin-von-Zeppelin Rosen

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Rosa spp. | `species.scientific_name` |
| Volksnamen (DE/EN) | Gartenrose, Edelrose, Rose; Garden Rose | `species.common_names` |
| Familie | Rosaceae | `species.family` → `botanical_families.name` |
| Gattung | Rosa | `species.genus` |
| Ordnung | Rosales | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | fibrous | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
<!-- Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht wiederholt über mehrere Jahre) | `lifecycle_configs.flowering_strategy` |
<!-- /Quelle: growing-phase-auditor (WP-10 flowering-strategy backfill #453) -->
| Photoperiode | long_day | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temperature, °C) | 5.2 | `species.base_temp` |
| Lebensdauer (lifespan, Jahre) | 10–30 (Hybridteerosen 6–10; Strauch-/Alte Rosen 20–50+) | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | true (Winterchilling nötig für synchronen Knospenbruch) | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false (moderne remontierende Rosen sind tagneutral/photoperiod-insensitiv; keine Kälte-Blüteinduktion) | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage | — (nicht zutreffend) | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (critical day length, h) | <!-- DATEN FEHLEN --> (moderne Gartenrosen tagneutral; keine kritische Tageslänge für Blüteninduktion) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| USDA Zonen | 3a–9b (je nach Art/Sorte) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Je nach Sorte unterschiedlich: moderne Edelrosen bis -15°C; robuste Strauchrosen bis -25°C; Norddeutschland Zone 7b–8a: Hybridteerosen brauchen Winterschutz; Strauchrose gut überwinternder | `species.hardiness_detail` |
| Heimat | Nordhalbkugel (Europa, Asien, Nordamerika) | `species.native_habitat` |
| Allelopathie-Score | 0.0 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | heavy_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 0 (Pflanzung wurzelnackter Rosen: Herbst Oktober–November oder März–April) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | 5, 6, 7, 8, 9, 10 (je nach Sorte; Hagebutten Oktober–Dezember) | `species.harvest_months` |
| Blütemonate | 5, 6, 7, 8, 9, 10 (je nach Sorte; einmalig/öfterblühend) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem, grafting | `species.propagation_methods` |
| Schwierigkeit | moderate | `species.propagation_difficulty` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Bestäuber erforderlich (requires pollinator) | false (selbstfruchtbar bzw. insektenbestäubt; Hagebutten sind nicht das Anbauziel; kein Pollenspender für Zier-/Schnittnutzung nötig) | `species.requires_pollinator` |
| Bestäuber-Gruppe (pollinator group) | <!-- nicht zutreffend --> (pollinator_group ist eine Obst-Kreuzbefruchtungsgruppe; bei selbstfruchtbarer Zier-/Schnittrose nicht relevant — Selbstfruchtbarkeit ist bereits über requires_pollinator=false abgebildet) | `species.pollinator_group` |
| Kompatible Bestäuber (compatible pollinators) | — (keine Pollenspender-Sorte erforderlich; Insektenbesuch v. a. durch Bienen) | `cultivars.compatible_pollinators` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Dornen (physikalische Verletzung) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | — | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | true (bei Pollenallergikern) | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | spring_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 3, 4 (Hauptschnitt Frühjahr); 6, 7, 8, 9 (Deadheading öfterblühender Sorten) | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | limited | `species.container_suitable` |
| Empf. Topfvolumen (L) | 30–50 | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 40 | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 50–300 (je nach Sorte) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 50–200 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 50–100 | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | limited | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | true (Kletterrosen; Hochstamm-Rosen) | `species.support_required` |
| Substrat-Empfehlung (Topf) | Hochwertige Rosenerde; pH 6,0–6,5; humusreich; gut drainiert | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt (light compensation point, PPFD µmol/m²/s) min | 30 | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt (light compensation point, PPFD µmol/m²/s) max | 70 | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade (optimal full_sun; toleriert lichten Halbschatten mit weniger Blüten & höherem Pilzdruck) | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 30–60 (Feinwurzeln 20–45 cm; Ankerwurzeln bis ~90 cm) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (Wurzelfäule bei „nassen Füßen"; nur in gut drainiertem Boden) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | sensitive | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (salt tolerance threshold, dS/m) | 2.4–3.0 (kultivar-/unterlagenabhängig; Schäden ab 0.5–3.0 dS/m) | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN --> (kein belegter Maas-Hoffman-b-Wert für Rosa) | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (soil pH preference, min–max) | 6.0–6.5 (tolerabel bis 7.0) | `species.soil_ph_preference` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 60 | `species.spacing_cm` |
| Reihenabstand (cm) | — (nicht zutreffend: Ziergehölz, freie Pflanzung bzw. Hecke, keine Reihenkultur) | `species.row_spacing_cm` |
| Quelle Abstände | RHS, „How to grow roses“, https://www.rhs.org.uk/plants/roses/growing-guide („Allow about 60cm (2ft)“ Platz um jede Pflanze, damit sie nicht um Wasser und Licht konkurriert) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | partial_shade (Bestand §1.7) | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „How to grow roses“, https://www.rhs.org.uk/plants/roses/growing-guide („love sun, although some will cope in light shade“; „Plant in a sunny spot, which gets at least four hours of sunlight a day“) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Winterruhe | 90–150 | 1 | false | false | high |
| Austrieb | 21–35 | 2 | false | false | medium |
| Vegetativ | 28–42 | 3 | false | false | medium |
| Erste Blüte | 21–42 | 4 | false | true | medium |
| Nachblüte (öfterblühend) | 28–56 | 5 | true | true | medium |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Blüte

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 400–800 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 25–40 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 14–16 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 18–28 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 12–18 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 55–75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.8–1.5 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (VPD threshold, kPa) | 1.2 (oberhalb sinkt Blattfläche; erhöhter Wassertransport in Blütentrieben) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (VPD sensitivity) | medium | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (photosynthesis temp optimum, °C) | 22–30 (Wachstumsoptimum ~22 °C; akute Netto-Photosynthese-Optima 30–37 °C) | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | <!-- DATEN FEHLEN --> (kein belegter quantitativer Zielwert für Rosa; hohes R:FR fördert Knospenbruch) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 3–5 | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 2000–5000 | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|
| Winterruhe | 0:0:0 | 0.0 | — | — | — | — | — |
| Austrieb | 2:1:1 | 1.0–1.5 | 6.0–6.5 | 100 | 40 | — | 3 |
| Vegetativ | 3:1:2 | 1.5–2.0 | 6.0–6.5 | 150 | 50 | — | 3 |
| Blüte | 1:2:2 | 1.5–2.2 | 6.0–6.5 | 150 | 60 | — | 2 |
| Nachblüte | 1:2:3 | 1.2–1.8 | 6.0–6.5 | 120 | 50 | — | 2 |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoffe (Nährlösung, Soilless-Richtwerte für Rosen)**

Umgerechnet aus rosen-spezifischen Nährlösungs-Richtwerten (Fe 150, Mn 10, Zn 12, Cu 5 µmol/L); für aktive Wachstums-/Blütephasen. Winterruhe: keine Düngung.

| Nährstoff | Wert (ppm) | KA-Feld |
|-----------|-----------|---------|
| Mangan (manganese, Mn) | 0.5 | `nutrient_profiles.manganese_ppm` |
| Zink (zinc, Zn) | 0.5–0.8 | `nutrient_profiles.zinc_ppm` |
| Kupfer (copper, Cu) | 0.3 | `nutrient_profiles.copper_ppm` |
| Molybdän (molybdenum, Mo) | <!-- DATEN FEHLEN --> (keine zwei belegten rosen-spezifischen Nährlösungswerte) | `nutrient_profiles.molybdenum_ppm` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (Outdoor/Beet)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Rosendünger organisch | Compo Bio | organisch | 100–150 g/Pflanze | März, Mai, Anfang Juli | Rosen |
| Hornspäne | Oscorna | organisch-N | 80–100 g/Pflanze | März | Frühjahrs-Schub |
| Kompost | eigen | organisch | 3–5 L/Pflanze | Herbst (Mulch) | alle |
| Algenkalk | Neudorff Algenkalk | Kalk | 100–150 g/m² | Herbst | pH-Stabilisierung |

#### Mineralisch (ergänzend)

| Produkt | Marke | Typ | NPK | Mischpriorität | Phasen |
|---------|-------|-----|-----|-----------------|--------|
| Rosendünger | Compo | mineralisch | 7-5-11 | 1 | Vegetativ, Blüte |
| Bittersalz | — | Mg-Supplement | 0-0-0+16Mg | 2 | bei Mg-Mangel (Gelbblättrigkeit) |

### 3.2 Düngungsplan

| Monat | Phase | Maßnahme | Menge | Hinweise |
|-------|-------|----------|-------|----------|
| März | Austrieb | Kompost + Hornspäne | 3 L + 80 g/Pflanze | Einarbeiten |
| Mai | Blüte | Rosendünger | 100 g/Pflanze | vor erster Blüte |
| Anfang Juli | Nachblüte | Rosendünger | 80 g/Pflanze | letzter Termin! |
| Ab Juli | — | KEIN Dünger mehr | — | Holzreife vor Winter |

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | custom | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 4 | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 5.0 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | drench_and_drain | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Bodengießen; NIE Blätter befeuchten (Sternrußtau!); morgens gießen | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 60 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 3, 5, 7 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 7 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Feb–Mär | Winterschutz entfernen | Kegel/Häufchen abtragen; Härtungsphase | hoch |
| Mär–Apr | Frühjahrsschnitt | Auf 3–5 Augen zurückschneiden; tote/kreuzendes Holz raus | hoch |
| Mär | Erste Düngung | Hornspäne + Kompost | mittel |
| Mai | Zweite Düngung | Rosendünger | mittel |
| Jun–Sep | Deadheading | Verblühte Blüten regelmäßig entfernen; fördert Nachblüte | mittel |
| Anf. Jul | Letzte Düngung | Rosendünger; danach kein Stickstoff mehr | hoch |
| Okt–Nov | Winterschutz | Veredelungsstelle 15–20 cm anbschütten; Kletterrose Reisig | hoch |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | needs_protection | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | earth_up | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 11 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | prune | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 3 | `overwintering_profiles.spring_action_month` |
| Winterquartier Temp min (°C) | — (draußen mit Schutz) | `overwintering_profiles.winter_quarter_temp_min` |
| Winter-Gießen | minimal | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Blattlaus | Macrosiphum rosae | Grüne/rote Kolonien an Triebspitzen | shoot | vegetative | easy |
| Rosenblattrollwespe | Blennocampa phyllocolpa | Eingerollte Blätter | leaf | vegetative | medium |
| Rosenzikade | Edwardsiana rosae | Helles Mosaik-Muster auf Blättern | leaf | vegetative, flowering | difficult |
| Spinnmilbe | Tetranychus urticae | Silbrige Blätter; feine Gespinste | leaf | flowering (Hitze) | medium |
| Rosenkäfer | Cetonia aurata | Fressen in Blüten | flower | flowering | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Sternrußtau | fungal (Diplocarpon rosae) | Schwarze Flecken mit Strahlen; Blattfall | Nässe auf Blättern | 7–14 | alle |
| Echter Mehltau | fungal (Sphaerotheca pannosa) | Weißer Belag auf jungen Blättern | Trocken+warm | 5–10 | vegetative, flowering |
| Falscher Mehltau | fungal (Peronospora sparsa) | Purpurne Flecken oben; weißgrau unten | Kühle Feuchtigkeit | 7–14 | alle |
| Grauschimmel | fungal (Botrytis cinerea) | Brauner Blütenfäulnis | Dauerregen | 3–7 | flowering |
| Rosenrost | fungal (Phragmidium mucronatum) | Orange-gelbe Pusteln | Feuchtigkeit | 7–14 | vegetative, flowering |

### 5.3 Nützlinge

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Marienkäfer | Blattläuse | natürlich einladen | — |
| Florfliege (Chrysoperla carnea) | Blattläuse | 5–10 | 14 |
| Schwebfliegen | Blattläuse | natürlich durch Begleitpflanzen | — |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Bodengießen | cultural | — | NIE Blätter befeuchten | 0 | Sternrußtau |
| Sternrußtau-Fallen-Blätter | cultural | — | Befallene Blätter sofort entfernen, nicht kompostieren | 0 | Sternrußtau |
| Neemöl | biological | Azadirachtin | 0,5% Sprühlösung | 3 | Blattläuse, Sternrußtau |
| Backpulver-Lösung | biological | Natriumbicarbonat | 15 g/L Sprühlösung | 0 | Echter Mehltau |
| Lavendel-/Knoblauch-Begleitung | cultural | — | Begleitpflanzen anbauen | 0 | Blattläuse |
| Fungizid (Kupfer) | chemical | Kupferoktanoat | Sprühen | 7 | Sternrußtau, Rost |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Starkzehrer |
| Fruchtfolge-Kategorie | Gehölze (Rosaceae) |
| Empfohlene Vorfrucht | Hülsenfrüchte; Gründüngung (Neupflanzung nach alter Rose: Bodenaustausch!) |
| Empfohlene Nachfrucht | keine Rosaceae auf gleicher Stelle (Rosmüdigkeit) |
| Anbaupause (Jahre) | 5+ Jahre nach alter Rose (Rosmüdigkeit: Bodenpilze und Nematoden) |
| Zehrerstufe | n/a (Ziergehölz, keine Fruchtfolgekultur; Bestandswert Starkzehrer oben ohne Quelle, unverändert) |
| Zehrerstufe — Quelle | — |
| Zehrerstufe — Konfidenz | <!-- DATEN FEHLEN: Zierpflanze — keine Zehrerstufe in Fruchtfolge-Quellen --> |
| Stickstofffixierer | <!-- DATEN FEHLEN: Zierpflanze — keine gelesene Quelle --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: Zierpflanze; keine Quelle für eine Abweichung (Rosengewächse: Rosmüdigkeit nur im Bestand ohne Quelle) --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Lavendel | Lavandula angustifolia | 0.9 | Blattlaus-Abwehr; ästhetisch | `compatible_with` |
| Knoblauch | Allium sativum | 0.9 | Sternrußtau-Vorbeugung; Blattlaus-Abwehr | `compatible_with` |
| Salbei | Salvia officinalis | 0.8 | Schädlingsabwehr durch Duft | `compatible_with` |
| Tagetes | Tagetes patula | 0.9 | Nematoden; Blattlaus-Ablenkung | `compatible_with` |
| Kapuzinerkresse | Tropaeolum majus | 0.8 | Blattlaus-Trap Crop | `compatible_with` |
| Katzenminze | Nepeta cataria | 0.8 | Blattlaus-Abwehr; Bestäuber | `compatible_with` |
| Thymian | Thymus vulgaris | 0.7 | Schädlingsabwehr | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Fenchel | Foeniculum vulgare | Allelopathische Hemmung durch Terpene | moderate | `incompatible_with` |
| Buchsbaum | Buxus sempervirens | Nährstoffkonkurrenz; Schädlingsübertragung | mild | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Rosa spp. |
|-----|-------------------|-------------|-------------------------------|
| Strauchrose | Rosa (Shrub Rose) | Robustere Arten | Winterhärter; Sternrußtau-resistent |
| Wildrosen | Rosa canina, R. rugosa | Gleiche Gattung | Sehr robust; Hagebutten; Bienenweide |
| Clematis | Clematis spp. | Klettergehölz | Pflegeleichter; kein Sternrußtau |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,frost_sensitivity,harvest_months,bloom_months,pruning_type,pruning_months
Rosa spp.,"Gartenrose;Rose;Garden Rose",Rosaceae,Rosa,perennial,long_day,shrub,fibrous,"3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b;9a;9b",0.0,"Nordhalbkugel",limited,40,40,300,200,75,no,limited,false,true,heavy_feeder,hardy,"5;6;7;8;9;10","5;6;7;8;9;10",spring_pruning,"3;4"
```

---

## Quellenverzeichnis

1. [Pflanzen-Kölle Rosen](https://www.pflanzen-koelle.de/ratgeber/pflanzen-a-z/wie-pflege-ich-meine-rosen-richtig/) — Pflege, Düngung
2. [Gartenratgeber Rosen](https://www.gartenratgeber.net/pflanzen/rosen-buschrosen-strauchrosen.html) — Schnitt, Anbau
3. [Hortipendium Rosen im Garten](https://www.hortipendium.de/Rosen_im_Garten) — IPM, Krankheiten
4. [Grafin von Zeppelin Rosen](https://graefin-von-zeppelin.de/blogs/garten-tipps/rosen-rosa-pflanzen-pflege-standort) — Standort, Pflege
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
5. [Pasian & Lieth: Prediction of flowering rose shoot development based on air temperature and thermal units (Scientia Horticulturae)](https://www.sciencedirect.com/science/article/abs/pii/0304423894900809) — GDD-Basistemperatur 5.2 °C für Rosa hybrida
6. [Pest Prophet: Rose Growing Degree Day Model](https://blog.pestprophet.com/how-to-use-the-rose-growing-degree-day-model/) — GDD-Basisschwelle 41.4 °F (≈5.2 °C), Bestätigung Basistemperatur
7. [Photosynthetic response of Rosa bracteata and Rosa rugosa to temperature and light (Scientia Horticulturae)](https://www.sciencedirect.com/science/article/abs/pii/S0304423899001387) — C3-Charakter, Lichtkompensationspunkt, Schattentoleranz
8. [Ushio et al.: Effects of temperature on photosynthesis and plant growth in the assimilation shoots of a rose (Soil Science & Plant Nutrition)](https://onlinelibrary.wiley.com/doi/10.1111/j.1747-0765.2007.00234.x) — Photosynthese-Temperaturoptimum Rosa hybrida (akut 30–37 °C, Wachstum ~22 °C)
9. [Compensation Point overview (ScienceDirect Topics)](https://www.sciencedirect.com/topics/agricultural-and-biological-sciences/compensation-point) — Lichtkompensationspunkt Einzelstamm-/Miniaturrosen 30–70 µmol/m²/s
10. [Salt Tolerance of Selected Roses / Salinity affects growth & quality of rose (ResearchGate)](https://www.researchgate.net/publication/267277477_Salt_Tolerance_of_Selected_Roses) — Salzempfindlichkeit, ECe-Schwelle 0.5–3.0 dS/m
11. [Cabrera: Effect of Saline Water Irrigation on Rose Rootstocks (HortScience, PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC2817996/) — Salztoleranz-Schwellen, Wachstumsreduktion ab 3.0–6.0 dS/m
12. [Best Soil for Roses / Rose Soil pH (Blooming Expert; Illinois Extension Drainage-Test)](https://www.bloomingexpert.com/tips/roses/best-soil-2/) — Boden-pH 6.0–6.5, Staunässe-Empfindlichkeit, Drainage
13. [High Vapor Pressure Deficits decrease leaf area in rose flower stems (ISHS Acta Horticulturae 751_50)](https://ishs.org/ishs-article/751_50/) — VPD-Sensitivität & -Schwelle für Rosen
14. [Influence of Additional Micronutrient Supply on Rose Cultivars in Soilless Culture (J. Plant Nutrition); Effects of temperature on photosynthesis (Tandfonline)](https://www.tandfonline.com/doi/abs/10.1080/01904160802244662) — Nährlösungs-Mikronährstoffe Fe/Mn/Zn/Cu für Rosen
15. [Make it bloom! CONSTANS contributes to day neutrality in rose (J. Experimental Botany, PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC7337180/) — Tagneutralität moderner remontierender Rosen
16. [How Long Do Rose Bushes Live? (Biology Insights); Epic Gardening Long-Lifespan Roses](https://biologyinsights.com/how-long-do-rose-bushes-live/) — Lebensdauer 6–50+ Jahre nach Typ
17. [The Rose Root System: Depth, Care, and Common Problems (ScienceInsights); Plant IDs](https://scienceinsights.org/the-rose-root-system-depth-care-and-common-problems/) — Wurzeltiefe Feinwurzeln 20–45 cm, Ankerwurzeln bis ~90 cm
18. [What Pollinates Roses? (Biology Insights); David Austin Breeding Programme](https://biologyinsights.com/what-pollinates-roses-and-how-to-attract-them/) — Selbst-/Insektenbestäubung, Bienen
19. RHS, How to grow roses: https://www.rhs.org.uk/plants/roses/growing-guide (60 cm, sunny)
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
