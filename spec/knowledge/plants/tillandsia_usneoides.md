# Spanisches Moos — Tillandsia usneoides

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** [Gardenia.net – Tillandsia usneoides](https://www.gardenia.net/plant/tillandsia-usneoides-spanish-moss), [Missouri Botanical Garden – Tillandsia usneoides](https://www.missouribotanicalgarden.org/PlantFinder/PlantFinderDetails.aspx?kempercode=f427), [USDA Plant Guide – Tillandsia usneoides](https://plants.usda.gov/DocumentLibrary/plantguide/pdf/pg_tius.pdf), [Air Plant City – Care Guide](https://www.airplantcity.com/pages/air-plant-care)

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Tillandsia usneoides | `species.scientific_name` |
| Volksnamen (DE/EN) | Spanisches Moos, Louisianamoos; Spanish Moss, Old Man's Beard | `species.common_names` |
| Familie | Bromeliaceae | `species.family` → `botanical_families.name` |
| Gattung | Tillandsia | `species.genus` |
| Ordnung | Poales | `botanical_families.order` |
| Wuchsform | epiphyte <!-- KORREKTUR #680: an Seed-SSOT angeglichen (vorher herb) --> | `species.growth_habit` |
| Pflanzentyp | — | `species.kc_plant_type` |
| Wurzeltyp | aerial | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | — (nicht art-spezifisch belegt; Gattungs-Monokarpie für _T. usneoides_ nicht gesichert, growing-phase-auditor 2026-07) | `lifecycle_configs.flowering_strategy` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | cam | `species.photosynthesis_type` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photoperiode | day_neutral | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 8a–11b | `species.hardiness_zones` |
| Frostempfindlichkeit | half_hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Kurze Fröste bis -5°C möglich; in Mitteleuropa Zimmer/Gewächshaus | `species.hardiness_detail` |
| Heimat | Südosten USA, Mexiko, Mittel- und Südamerika, Karibik | `species.native_habitat` |
| Allelopathie-Score | 0.0 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | light_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| GDD-Basistemperatur Wuchs (base temp, °C) | <!-- DATEN FEHLEN: keine belegte Wuchs-/Phänologie-GDD-Basis für CAM-Epiphyt; nur CO2-Gaswechsel-Physiologie publiziert --> | `species.base_temp` |
| Lebensdauer (Jahre, perennial) | <!-- DATEN FEHLEN: nur "langlebig perennierend" belegt, keine quantifizierte Spanne --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false | `lifecycle_configs.vernalization_required` |
| Vernalisation Mindest-Tage | — (tropischer Epiphyt, kein Kältebedarf) | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | — (tagneutral, siehe `photoperiod_type` = day_neutral) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

**Biologische Besonderheit:** Epiphytische Bromeliade ohne funktionale Wurzeln — nimmt Wasser und Nährstoffe ausschließlich über spezialisierte Trichome (Schuppenhaare) auf. Kein Substrat erforderlich. Parasitiert keine Wirtsbäume — nur mechanische Befestigung.

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Zimmerpflanze) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — | `species.harvest_months` |
| Blütemonate | 5, 6, 7 (kleine, duftende gelblich-grüne Blüten) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem, division, seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | keine bekannt | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | keine bekannt | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | false | `species.allergen_info.pollen_allergen` |

**Wichtiger Hinweis:** In der Natur kann Spanisches Moos als Lebensraum für Bisse verursachende Insekten (Chiggers, Redbugs) dienen — keine Toxizität der Pflanze selbst.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | none | `species.pruning_type` |
| Rückschnitt-Monate | — | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes | `species.container_suitable` |
| Empf. Topfvolumen (L) | — (kein Substrat nötig; Aufhängen) | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | — | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 30–600 (hängend, je nach Bedingungen) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 10–30 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | — | `species.spacing_cm` |
| Indoor-Anbau | yes | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | limited | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | true | `species.support_required` |
| Substrat-Empfehlung (Topf) | Kein Substrat! Aufhängen an Ästen, Drahtrahmen oder dekorativen Trägern; gute Luftzirkulation unbedingt erforderlich | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: kein expliziter Kompensationspunkt für T. usneoides publiziert. Hinweis (nicht ins Feld): CAM-Säureakkumulation sättigt bei ~200 µmol/m²/s, O₂-Entwicklung bei ~500 µmol/m²/s --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | — (wurzelloser Epiphyt; Wurzeln nur mechanische Befestigung, keine Wasseraufnahme, kein durchwurzeltes Substrat) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: als Küstenpflanze salzsprüh-exponiert, aber keine quantitative Maas-Hoffman-Einstufung für Substrat-ECe publiziert --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | — (substratloser Epiphyt; kein Boden-pH anwendbar. Maßgeblich ist der Gießwasser-pH 5.5–6.0, siehe §4.1 Wasserqualität) | `species.soil_ph_preference` |

**Hinweis zur Standort-Physiologie:** *T. usneoides* ist ein obligater CAM-Epiphyt (crassulacean acid metabolism) ohne funktionale Wurzeln und ohne durchwurzeltes Substrat — bodenbezogene Felder (Wurzeltiefe, Boden-pH, Substrat-ECe) sind physiologisch nicht anwendbar. Lichtphysiologisch ist die Art lichthungrig (eine der lichtbedürftigsten Tillandsien), verträgt aber keine tiefe Beschattung; natürlicher Standort ist halbschattig-gefiltertes Licht (dappled shade) bis lichte Sonne. Die Pflanze muss nach Befeuchtung vollständig abtrocknen — anhaltende Nässe führt zu Fäule (daher Staunässe-Toleranz `sensitive`).
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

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
| Schattentoleranz | siehe Bestandswert in §1.6/§1.7 (unverändert, nicht Gegenstand dieser Anreicherung) | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS, „Tillandsia usneoides“ (Position: Full sun; Kulturtext: "Grow epiphytically under glass in bright, indirect light" — Quelle intern uneinheitlich, Kulturtext (helles indirektes Licht) gewählt, Konflikt gemeldet), https://www.rhs.org.uk/plants/18258/tillandsia-usneoides/details — Quelle intern widersprüchlich (Position-Feld Full sun vs. Kulturtext helles indirektes Licht); Einstufung folgt dem Kulturtext, Konfidenz gering. | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Etablierung | 14–30 | 1 | false | false | low |
| Vegetativ (Wachstum) | 180–270 | 2 | false | false | medium |
| Blüte | 30–60 | 3 | false | false | medium |
| Ruhephase | 90–120 | 4 | false | false | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Vegetativ (Wachstum)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | 200–500 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | 12–25 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 12–14 | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | 18–27 | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | 13–22 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50–75 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 60–80 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.6–1.2 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.6 | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (vpd sensitivity) | low | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | 15–20 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.5–0.7 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO₂ (ppm) | 400–800 | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | 3–5 (Tauchbad 20–30 Min. 1×/Woche oder Sprühen 2–3×/Woche) | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | 100–300 (Tauchen, dann vollständig trocknen!) | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Vegetativ | 1:1:1 | 0.1–0.3 | 5.5–7.0 | 20 | 10 | — | 0.5 | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Blüte | 0:1:1 | 0.1–0.2 | 5.5–7.0 | 15 | 10 | — | 0.3 | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> |
| Ruhephase | 0:0:0 | 0.0 | — | — | — | — | — | — | — | — | — |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
**Mikronährstoff-Hinweis (Mn/Zn/Cu/Mo):** Für *T. usneoides* sind keine artspezifischen Mikronährstoff-Sollwerte (Mn, Zn, Cu, Mo) aus seriösen Quellen belegt. Als ausgesprochener Schwachzehrer (`light_feeder`) wird der Spurenelementbedarf über die stark verdünnte (¼-Dosis) Bromelien-/Orchideen-Düngerlösung beim Tauchbad mitgedeckt; eine gesonderte Mikronährstoff-Dosierung ist nicht erforderlich. Werte daher als `<!-- DATEN FEHLEN -->` markiert statt geschätzt.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

### 2.4 Phasenübergangsregeln

| Von → Nach | Trigger | Tage/GDD | Bedingungen |
|------------|---------|----------|-------------|
| Etablierung → Vegetativ | time_based | 14–30 Tage | Neues Wachstum sichtbar |
| Vegetativ → Blüte | time_based | 180–270 Tage | Frühsommer |
| Blüte → Ruhephase | time_based | 30–60 Tage | Herbst |

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Mineralisch (Indoor)

| Produkt | Marke | Typ | NPK | EC/ml/L | Mischpriorität | Phasen |
|---------|-------|-----|-----|---------|-----------------|--------|
| Orchideendünger (stark verdünnt) | Substral | base | 5-5-5 | 1/4 Normaldosis | 1 | vegetativ |
| Air Plant Fertilizer | Tillandsia-Spezial | base | 17-8-22 | 1/4 Normaldosis | 1 | vegetativ |

### 3.2 Düngungsplan

| Monat | Phase | EC (mS) | Hinweise |
|-------|-------|---------|----------|
| Apr–Sep | Vegetativ | 0.1–0.3 | Alle 2–4 Wochen beim Tauchen, stark verdünnt |
| Okt–Mär | Ruhephase | 0.0 | Kein Dünger |

### 3.3 Besondere Hinweise zur Düngung

Tillandsia usneoides nimmt alle Nährstoffe über spezialisierte Trichome (Schuppenhaare) auf Blatt- und Stängeloberfläche auf — **nie in Substrat düngen** (kein Substrat vorhanden). Düngerlösung beim Tauchbad verwenden: 1/4 der empfohlenen Dosis eines Bromelien- oder Orchideendüngers ins Tauchwasser geben. Nach dem Tauchen muss die Pflanze vollständig trocknen (max. 4 Stunden) — Nasse Pflanze in schlecht belüfteter Position fault!

---

## 4. Pflegehinweise

### 4.1 Care-Profil (KA CareProfile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | orchid | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | 3 (Sprühen 2–3×/Woche oder Tauchen 1×/Woche; bei niedriger Luftfeuchte <50% häufiger) | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 2.0 | `care_profiles.winter_watering_multiplier` |
| Gießmethode | soak | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | Weiches Wasser oder Regenwasser; kein chloriertes Leitungswasser; nach dem Tauchen vollständig trocknen | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | 28 | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | 4–9 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — (kein Topf) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | 21 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | true | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Winterpflege | Gießintervall erhöhen, Tauchbad 1x/Monat | niedrig |
| Mär | Frühjahrspflege | Häufigeres Tauchen (2x/Monat), Licht erhöhen | mittel |
| Apr | Düngung | Beim Tauchen Dünger beimengen | mittel |
| Mai–Sep | Wachstum | 1–2x/Woche Tauchen oder Besprühen + 1x/Monat Tauchen | hoch |
| Okt | Einwintern | Gießen reduzieren | mittel |
| Nov–Dez | Ruhephase | Minimal Tauchen (1x/Monat) | niedrig |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Winterhärte-Rating | frost_free | `overwintering_profiles.hardiness_rating` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| Winter-Maßnahme | move_indoors | `overwintering_profiles.winter_action` |
| Winter-Maßnahme Monat | 10 | `overwintering_profiles.winter_action_month` |
| Frühlings-Maßnahme | move_outdoors | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 5 | `overwintering_profiles.spring_action_month` |
| Winterquartier Temp min (°C) | 5 | `overwintering_profiles.winter_quarter_temp_min` |
| Winterquartier Temp max (°C) | 20 | `overwintering_profiles.winter_quarter_temp_max` |
| Winterquartier Licht | bright | `overwintering_profiles.winter_quarter_light` |
| Winter-Gießen | minimal | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Spinnmilben | Tetranychus urticae | Feine Gespinste, Trichome beschädigt | stem, leaf | alle | medium |
| Wollläuse | Pseudococcus spp. | Weißer Wollbelag | stem | alle | medium |
| Schildläuse | Coccus spp. | Braune Schuppen | stem | alle | difficult |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Fäule (Braun/Schwarz) | fungal/bacterial | Braune, weiche Bereiche | wet_no_airflow, too_long_wet | 3–7 | alle |

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Phytoseiulus persimilis | Spinnmilben | 20–50 | 14 |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Tauchbad mit Insektizid-Seife | biological | Kaliseife | Tauchen 30 Min. in 1% Lösung | 0 | Spinnmilben, Wollläuse |
| Luftzirkulation verbessern | cultural | — | Ventilator, weniger dichte Aufhängung | 0 | Fäule |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Schwachzehrer |
| Fruchtfolge-Kategorie | Zimmerpflanze, Epiphyt |
| Anbaupause (Jahre) | — |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Air Plants | Tillandsia ionantha | 0.9 | Gleiche Pflege, gleiche Familie | `compatible_with` |
| Orchideen | Phalaenopsis spp. | 0.7 | Ähnliche Licht-/Luftfeuchtebedürfnisse | `compatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Tillandsia usneoides |
|-----|-------------------|-------------|------------------------------|
| Veilchen-Tillandsie | Tillandsia ionantha | Gleiche Gattung | Kompakter, bunte Blüten |
| Ionantha | Tillandsia cyanea | Gleiche Gattung | Einfacher zu handhaben |
| Guzmania | Guzmania lingulata | Gleiche Familie | Topf-kultivierbar |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required
Tillandsia usneoides,Spanisches Moos;Louisianamoos;Spanish Moss,Bromeliaceae,Tillandsia,perennial,day_neutral,herb,aerial,8a;8b;9a;9b;10a;10b;11a;11b,0.0,Südosten USA Mittelamerika,yes,0,0,600,30,—,yes,limited,false,true
```

---

## Quellenverzeichnis

1. [Gardenia.net – Tillandsia usneoides](https://www.gardenia.net/plant/tillandsia-usneoides-spanish-moss) — Care Guide
2. [Missouri Botanical Garden – Tillandsia usneoides](https://www.missouribotanicalgarden.org/PlantFinder/PlantFinderDetails.aspx?kempercode=f427) — Botanik
3. [USDA Plant Guide – Tillandsia usneoides](https://plants.usda.gov/DocumentLibrary/plantguide/pdf/pg_tius.pdf) — Wissenschaftlich fundiert
4. [Air Plant City – Care Guide](https://www.airplantcity.com/pages/air-plant-care) — Tillandsia Care
5. [Houseplant Central – Tillandsia usneoides](https://houseplantcentral.com/tillandsia-usneoides-care-info/) — Indoor Care
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
6. [Martin & Siedow (1981) / Adams & Martin – CAM in Tillandsia usneoides, PubMed 24468815](https://pubmed.ncbi.nlm.nih.gov/24468815/) — Obligater CAM, Abhängigkeit des CO₂-Gaswechsels von Licht, Temperatur und Wassergehalt; Temperaturoptimum CO₂-Aufnahme 15–20 °C
7. [Responses of photosynthetic O₂ evolution to PPFD in the CAM epiphyte Tillandsia usneoides, PubMed 24424609](https://pubmed.ncbi.nlm.nih.gov/24424609/) — O₂-Sättigung ~500 µmol/m²/s, keine PPFD-Akklimatisierung
8. [Effects of Irradiance on CAM in the Epiphyte Tillandsia usneoides, Plant Physiology 80(1):23 (Oxford Academic)](https://academic.oup.com/plphys/article/80/1/23/6081610) — CAM-Säureakkumulation sättigt bei ~200 µmol/m²/s
9. [North Carolina Extension Gardener Plant Toolbox – Tillandsia usneoides](https://plants.ces.ncsu.edu/plants/tillandsia-usneoides/) — Lichttoleranz (Full Sun / Partial Shade), Küstenpflanze, USDA-Zonen
10. [RHS – Tillandsia usneoides](https://www.rhs.org.uk/plants/18258/tillandsia-usneoides/details) — perennierender immergrüner Epiphyt, Pflege
11. [Foliage Factory – Tillandsia usneoides](https://www.foliage-factory.com/tillandsia-usneoides) — Temperatur-/Frosttoleranz (kurze Fröste bis ca. -5/-6 °C, frostfrei überwintern), Lichtbedarf
RHS -- Tillandsia usneoides (Position/Aspect: Full sun; Lichtanspruch): https://www.rhs.org.uk/plants/18258/tillandsia-usneoides/details
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
