# Europäischer Pfeifenstrauch — Philadelphus coronarius

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** RHS, NC State Extension, Gartenakademie RLP, NaturaDB, Pet Poison Helpline (vollständig im Quellenverzeichnis)
> **Rechtliches:** Dieser Steckbrief trifft keine rechtlichen Aussagen. Hinweise zu Schnitt- und Schutzzeiten siehe `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Philadelphus coronarius | `species.scientific_name` |
| Volksnamen (DE/EN) | Europäischer Pfeifenstrauch [3], Bauernjasmin (Zuordnung zur Art nicht an einer gelesenen Quelle geprüft); Fragrant Mock Orange [2], Common Mock Orange [4] | `species.common_names` |
| Familie | Hydrangeaceae | `species.family` → `botanical_families.name` |
| Gattung | Philadelphus | `species.genus` |
| Ordnung | Cornales | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | fibrous (Herzwurzler ohne Ausläufer [3], nur eine Quelle) | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | nicht belegt <!-- DATEN FEHLEN --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 4a–8b [2] | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy [2][3][4] | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H6, etwa -20 bis -15 °C [4]; bis -28 °C [3] | `species.hardiness_detail` |
| Heimat | nicht belegt <!-- DATEN FEHLEN --> | `species.native_habitat` |
| Allelopathie-Score | nicht belegt <!-- DATEN FEHLEN --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | nicht belegt <!-- DATEN FEHLEN --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false (Gehölz) | `species.green_manure_suitable` |
| Photosynthese-Typ (photosynthesis type) | c3 (nicht belegt, gattungsübliche Annahme) <!-- DATEN FEHLEN --> | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | nicht belegt <!-- DATEN FEHLEN --> | `species.base_temp` |
| Lebensdauer (Jahre) | nicht belegt <!-- DATEN FEHLEN --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | nicht belegt (sommergrün [4]) <!-- DATEN FEHLEN --> | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | nicht belegt <!-- DATEN FEHLEN --> | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | nicht belegt <!-- DATEN FEHLEN --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | nicht belegt <!-- DATEN FEHLEN --> | `lifecycle_configs.critical_day_length_hours` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Stecklingsvermehrung) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierstrauch) | `species.harvest_months` |
| Blütemonate | 5, 6 (weiß, duftend) [2][4] | `species.bloom_months` |

**Blühholz:** Der Strauch blüht am vorjährigen Holz [2]: Triebe wachsen im ersten Jahr unverzweigt und blühen im zweiten an Kurztrieben [3]. Ein Schnitt nach der Blüte fördert neues Blühholz [1]. Wer im Spätsommer oder später zurückschneidet, entfernt die nächste Blüte [2].

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem (krautige Stecklinge Frühjahr bis Frühsommer [1]) | `species.propagation_methods` |
| Schwierigkeit | easy (bewurzelt meist leicht; Blüte nach zwei bis drei Jahren [1]) | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown (eine Quelle nennt „Mock Orange“ ungiftig, Artbezug nicht gesichert [6]) <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | unknown (eine Quelle nennt „Mock Orange“ ungiftig, Artbezug nicht gesichert [6]) <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | unknown (Blüten "nicht oder nur schwach giftig", vom Verzehr wird abgeraten [3]) <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | unknown <!-- DATEN FEHLEN --> | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | unknown <!-- DATEN FEHLEN --> | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | after_harvest (hier: nach der Blüte) | `species.pruning_type` |
| Rückschnitt-Monate | 6, 7 (direkt nach der Blüte) | `species.pruning_months` |

#### Schnittart

- Abgeblühte Triebe bis zum nächsten kräftigen Jungtrieb oder zur Knospe zurücknehmen [3].
- Altes Holz auf tiefer sitzende Neutriebe zurücksetzen und von der Basis auslichten [1].
- Jährlicher Schnitt ist nicht zwingend, fördert aber neues Blühholz [1].
- Junge Pflanzen: nur totes, krankes, beschädigtes Holz und kreuzende Triebe nach der Blüte entfernen [1].

#### Monate für Mitteleuropa

Juni/Juli, unmittelbar nach der Blüte [1][2] (Monate aus der Blütezeit abgeleitet).

**Abweichende Quelle:** Die Gartenakademie RLP empfiehlt für spät blühende Frühsommerblüher wie Philadelphus das Auslichten im Winter, weil der Neuaustrieb schwach sei [5]. Für den Hausgarten folgt dieser Steckbrief der Mehrheit [1][2][3]; ein Winterschnitt darf dann nur ganze alte Triebe entfernen, nicht die jungen Triebe kürzen (eigene Ableitung).

#### Verjüngung

| Quelle | Umfang |
|--------|--------|
| RHS [1] | höchstens jeder fünfte alte Trieb pro Jahr ganz entfernen |
| NaturaDB [3] | alle zwei bis drei Jahre etwa ein Viertel der alten Äste bodennah |
| NC State [2] | etwa ein Drittel der älteren Äste |

Empfehlung: schrittweise über mehrere Jahre, im Zweifel ein Fünftel pro Jahr.

#### Zu vermeidende Zeiten

- Spätsommer bis zur Blüte: kostet die kommende Blüte [2].
- Bei Frost unter -6 °C (allgemeine Regel) [5].
- Brut- und Schutzzeiten: siehe `care_hints.yaml`.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | nicht belegt <!-- DATEN FEHLEN --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | nicht belegt | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | nicht belegt | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 150–370 (150–250 [4]; 200–300, gelegentlich 500 [3]; 300–370 [2]) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 80–370 (80–120 [3]; 150–250 [4]; 300–370 [2]; Quellen weichen stark ab) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | nicht belegt <!-- DATEN FEHLEN --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | nicht belegt | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | nicht belegt (Freiland: fruchtbar, durchlässig [1][2]) | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | nicht belegt <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | nicht belegt <!-- DATEN FEHLEN --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | nicht belegt <!-- DATEN FEHLEN --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (verträgt schlechte Drainage nicht [2]) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | nicht belegt <!-- DATEN FEHLEN --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | nicht belegt <!-- DATEN FEHLEN --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | nicht belegt <!-- DATEN FEHLEN --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | sauer bis alkalisch vertragen [4], kalkhaltig bevorzugt [3]; Zahlenspanne nicht belegt <!-- DATEN FEHLEN --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | nicht belegt <!-- DATEN FEHLEN --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung) | `species.row_spacing_cm` |
| Quelle Abstände | — (RHS verweist auf die Endbreite laut Etikett [1]) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS [1][4], NC State [2], NaturaDB [3] (mehr Sonne, mehr Blüten) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte (Mai–Juni) | nicht belegt | 1 | false | false | nicht belegt |
| Triebwachstum (Sommer) | nicht belegt | 2 | false | false | nicht belegt |
| Winterruhe | nicht belegt | 3 | true | false | nicht belegt |

<!-- DATEN FEHLEN: Phasendauern und Stresstoleranz -->

### 2.2 Phasen-Anforderungsprofile

#### Phase: Triebwachstum (Sommer — Blühholz für das Folgejahr)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | nicht belegt | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | nicht belegt | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | nicht belegt | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | nicht belegt | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | nicht belegt | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | nicht belegt | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | nicht belegt | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | nicht belegt | `requirement_profiles.vpd_target_kpa` |
| VPD-Schwelle (kPa) | nicht belegt | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (VPD sensitivity) | nicht belegt | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | nicht belegt | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | nicht belegt | `requirement_profiles.far_red_fraction` |
| CO₂ (ppm) | nicht belegt | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | nicht belegt | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | nicht belegt | `requirement_profiles.irrigation_volume_ml_per_plant` |

<!-- DATEN FEHLEN -->

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| alle | nicht belegt | nicht belegt | nicht belegt | – | – | – | – | – | – | – | – |

<!-- DATEN FEHLEN -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (Freiland)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Gut verrotteter Kompost oder Mist | eigen | organisch | nicht belegt | zur Pflanzung [1] | Bodenverbesserung |
| Mulch | — | organisch | nicht belegt | Spätherbst bis Spätwinter [1] | Feuchte, Unkrautunterdrückung |

Produktbezogene Düngerempfehlungen sind nicht belegt. <!-- DATEN FEHLEN -->

### 3.2 Düngungsplan

| Zeitpunkt | NPK-Fokus | Produkt | Menge | Hinweis |
|-----------|-----------|---------|-------|---------|
| nicht belegt | — | — | — | <!-- DATEN FEHLEN --> |

### 3.3 Besondere Hinweise zur Düngung

Ein Düngeprogramm ist aus den Quellen nicht ableitbar.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | nicht belegt <!-- DATEN FEHLEN --> | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | nicht belegt | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | nicht belegt | `care_profiles.winter_watering_multiplier` |
| Gießmethode | nicht belegt | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | nicht belegt | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | nicht belegt | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | nicht belegt | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — (Freilandgehölz) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | nicht belegt | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Mai–Jun | Blüte | — | niedrig |
| Jun–Jul | Schnitt nach der Blüte | Abgeblühtes zurücknehmen, alte Triebe auslichten [1][3] | hoch |
| Nov–Feb | Mulchen | [1] | niedrig |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | — (kein Frühjahrsschnitt) | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Schwarze Bohnenlaus (Winter- und Frühjahrswirt) [1] | Aphis fabae | Kolonien, gerollte Blätter; meist tolerierbar | leaf, shoot | Frühjahr, Frühsommer | easy |
| Schildläuse [2] | Coccoidea | nicht belegt | stem | nicht belegt | nicht belegt |
| Minierfliegen und andere Blattminierer [2] | nicht belegt | nicht belegt | leaf | vegetative | nicht belegt |
| Nematoden [2] | Nematoda | nicht belegt | nicht belegt | nicht belegt | nicht belegt |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Blattflecken [2] | nicht belegt | nicht belegt | nicht belegt | nicht belegt | vegetative |
| Echter Mehltau [2] | fungal | nicht belegt | nicht belegt | nicht belegt | vegetative |
| Rost [2] | fungal | nicht belegt | nicht belegt | nicht belegt | vegetative |
| Rindenkrebs (canker) [2] | nicht belegt | nicht belegt | nicht belegt | nicht belegt | alle |

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Tolerieren [1] | cultural | – | keine Bekämpfung nötig | 0 | Blattläuse |

### 5.4 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate/m² | Etablierungszeit |
|----------|--------------------|----------------|-----------------|------------------|
| nicht belegt | — | — | — | — |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| nicht belegt | — | — | <!-- DATEN FEHLEN --> | `compatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Philadelphus coronarius |
|-----|-------------------|-------------|-------------------------------------------|
| Pfeifenstrauch-Hybriden | Philadelphus-Hybriden | Gleiche Gattung | Viele bleiben mit 1–2 m kompakter [3]; Giftigkeit nicht übertragbar, Hybriden können mehr von giftigeren Arten enthalten [3] |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Philadelphus coronarius,"Europäischer Pfeifenstrauch;Bauernjasmin;Fragrant Mock Orange",Hydrangeaceae,Philadelphus,perennial,,shrub,fibrous,"4a;4b;5a;5b;6a;6b;7a;7b;8a;8b",,,,,,370,370,,no,,false,false,,false,hardy,"5;6"
```

---

## Quellenverzeichnis

1. [RHS: How to grow philadelphus](https://www.rhs.org.uk/plants/philadelphus/growing-guide)
2. [NC State Extension: Philadelphus coronarius](https://plants.ces.ncsu.edu/plants/philadelphus-coronarius/)
3. [NaturaDB: Philadelphus coronarius](https://www.naturadb.de/pflanzen/philadelphus-coronarius/)
4. [RHS: Philadelphus coronarius, Pflanzendetails](https://www.rhs.org.uk/plants/92563/wd/details)
5. [Gartenakademie Rheinland-Pfalz: Schnittkurs "Aufbaukurs" (Unterlage von 2001)](https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Boden_Pflanze)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf)
6. [Pet Poison Helpline: Mock Orange](https://www.petpoisonhelpline.com/poison/mock-orange/)
