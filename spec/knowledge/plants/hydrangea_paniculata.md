# Rispenhortensie — Hydrangea paniculata

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** NC State Extension, RHS, Trees and Shrubs Online, LWG Bayern, Gartenakademie/DLR Rheinland-Pfalz (siehe Quellenverzeichnis)
> **Rechtliches:** Dieser Steckbrief enthält keine Rechtsaussagen. Hinweise zu Schnittzeiten, Vogelschutz und Entsorgung stehen in `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Hydrangea paniculata | `species.scientific_name` |
| Volksnamen (DE/EN) | Rispenhortensie (Gartenakademie RLP, LWG); Panicle Hydrangea (RHS), Peegee Hydrangea (NC State, für 'Grandiflora') | `species.common_names` |
| Familie | Hydrangeaceae | `species.family` → `botanical_families.name` |
| Gattung | Hydrangea | `species.genus` |
| Ordnung | Cornales (nicht gegen POWO geprüft) | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt (nur „flach wurzelnd", NC State) --> | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht jährlich am neuen Trieb) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 3a–8b | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H5; USDA 3–8; in einem finnischen Versuch LT50 von -37 °C bei 'Grandiflora' (Trees and Shrubs Online) | `species.hardiness_detail` |
| Heimat | Süd- und Ostchina, Taiwan, Japan, Sachalin, Kurilen | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | <!-- DATEN FEHLEN: nicht belegt --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt (sommergrün) --> | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Gehölz, Stecklingsvermehrung) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierpflanze) | `species.harvest_months` |
| Blütemonate | 7, 8, 9 (am diesjährigen Holz) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | <!-- DATEN FEHLEN: nur eine Quelle, NC State nennt Samen und Stecklinge --> | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true (bei Verzehr, v. a. größerer Mengen) | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | alle Pflanzenteile (Gattungsangabe) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | cyanogene Glykoside (Gattungsangabe) | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN: nur eine Quelle und nur zur Gattung, NC State nennt „Low“ --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

> **Einschränkung:** Nur NC State markiert die Art selbst („poisonous to humans", „problem for cats/dogs/horses", ohne Schweregrad). Die übrigen Angaben gelten der Gattung: Pet Poison Helpline nennt dabei „PeeGee", eine Sorte dieser Art, AboutKidsHealth führt Hortensien in der Liste giftiger Pflanzen. Das Gattungsprofil von NC State nennt nur *H. macrophylla* sicher als giftig und stuft sie als „low" ein. Die ASPCA-Angabe bezieht sich auf *H. arborescens*. Auch für Pferde ist die Pflanze ein Problem (NC State).

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | spring_pruning (Spätwinter, vor dem Austrieb) | `species.pruning_type` |
| Rückschnitt-Monate | 3 | `species.pruning_months` |

**Blühholz:** diesjähriges Holz (NC State, Trees and Shrubs Online, Gartenakademie RLP; LWG führt die Art in derselben Schnittgruppe). Bestätigt.

**Schnittart:** jährlicher Rückschnitt der Vorjahrestriebe auf ein dauerhaftes, niedriges Grundgerüst. Totholz und schwache Triebe mit entfernen. Zwingend nötig ist laut RHS nur das Entfernen von Totholz; der jährliche Rückschnitt bringt mehr Blüten.

**Stärke:**

| Ziel | Schnitt | Quelle |
|------|---------|--------|
| Wenige, sehr große Rispen | auf das unterste gesunde Knospenpaar bzw. 2 Knospen; Gerüst meist höchstens 25 cm hoch | RHS, Trees and Shrubs Online |
| Mehr, mittelgroße Rispen | auf etwa 4 Knospen | Trees and Shrubs Online |
| Höherer Strauch | Gerüst auf etwa 60 cm | RHS |
| Standardempfehlung DE | Vorjahrestriebe auf Stummel mit 2–3 Augen | LWG Bayern |

**Monate Mitteleuropa:** März (LWG); Ende des Winters (DLR Rheinpfalz). Nach Spätfrostschaden auf das erste unbeschädigte Knospenpaar nachschneiden (RHS).

**Verjüngung:** Bei vergreisten, von unten verkahlten Sträuchern die ältesten, dicksten Triebe bodennah entfernen, in der Vegetationsruhe (Gartenakademie RLP, allgemein für Ziersträucher). Ein artspezifisches Verjüngungsschema ist nicht belegt.

**Zu vermeiden:**
- Januar/Februar: Frost- und Infektionsrisiko an frischen Wunden (LWG)
- Später Schnitt nach Austriebsbeginn: schwächt den Neutrieb (LWG)
- Schnitt erst Ende April: kann die Blüte verzögern (Trees and Shrubs Online)
- Brutzeit und gesetzliche Fristen: siehe `care_hints.yaml`

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 240–450 ungeschnitten (bis 760 möglich); mit jährlichem Rückschnitt deutlich niedriger | `species.mature_height_cm` |
| Wuchsbreite (cm) | <!-- DATEN FEHLEN: nur eine Quelle, NC State nennt 180–760 --> | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false (Triebe sind windbrüchig) | `species.support_required` |
| Substrat-Empfehlung (Topf) | <!-- DATEN FEHLEN: nicht belegt; Freiland: sauer bis neutral, Mulchschicht --> | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | <!-- DATEN FEHLEN: nur eine Quelle, NC State: Morgensonne und Nachmittagsschatten; volle Sonne wird vertragen --> | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | <!-- DATEN FEHLEN: nicht belegt --> | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: nicht belegt (qualitativ sauer bis neutral) --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung) | `species.row_spacing_cm` |
| Quelle Abstände | — | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: nur eine Quelle, NC State: Morgensonne und Nachmittagsschatten; volle Sonne wird vertragen --> | `species.light_requirement` |
| Schattentoleranz | <!-- DATEN FEHLEN: nur eine Quelle, NC State: Morgensonne und Nachmittagsschatten; volle Sonne wird vertragen --> | `species.shade_tolerance` |
| Quelle Lichtbedarf | NC State Extension, https://plants.ces.ncsu.edu/plants/hydrangea-paniculata/ | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Triebwachstum (Frühjahr) | <!-- DATEN FEHLEN: nicht belegt --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Blüte (Sommer) | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Abreife (Herbst) | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 4 | true | false | high |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Triebwachstum

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m²/Tag) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (°C) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (°C) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.vpd_target_kpa` |
| VPD-Schwelle (kPa) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivität (VPD sensitivity) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.far_red_fraction` |
| CO₂ (ppm) | — (Freiland) | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

<!-- DATEN FEHLEN: Anforderungsprofil -->

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| alle | <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – | – | – | – | – | – | – |

<!-- DATEN FEHLEN: artspezifische Nährstoffprofile -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (Freiland)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – | – |

### 3.2 Düngungsplan

| Zeitpunkt | NPK-Fokus | Produkt | Menge | Hinweis |
|-----------|-----------|---------|-------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – |

### 3.3 Besondere Hinweise zur Düngung

nicht belegt <!-- DATEN FEHLEN: keine Fachquelle zur Düngung gelesen -->

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.winter_watering_multiplier` |
| Gießmethode | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | — (Freilandgehölz) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Mär | Rückschnitt | Vorjahrestriebe einkürzen, Totholz entfernen | hoch |
| Apr–Mai | Frostkontrolle | erfrorene Austriebe nachschneiden | mittel |
| Frühjahr | Mulchen | flach wurzelnd | mittel |
| Jul–Sep | Blüte | nicht schneiden (außer Schadholz) | niedrig |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | prune | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | 3 | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

Laut NC State selten problematisch; Wildverbiss möglich.

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Blattläuse | Aphidoidea | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Schildläuse | Coccoidea | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Milben | Acari | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Nematoden | Nematoda | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Echter Mehltau | fungal | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Blattflecken | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Rost | fungal | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Bakterielle Welke | bacterial | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – | – |

### 5.4 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate/m² | Etablierungszeit |
|----------|--------------------|----------------|-----------------|------------------|
| <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | `compatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Hydrangea paniculata |
|-----|-------------------|-------------|------------------------------------------|
| Waldhortensie | Hydrangea arborescens | gleiche Gattung, ebenfalls Sommerblüher | <!-- DATEN FEHLEN: nicht belegt --> |

Bekannte Sorten (bei NC State geführt): 'Grandiflora', 'Limelight'.

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Hydrangea paniculata,"Rispenhortensie;Panicle Hydrangea",Hydrangeaceae,Hydrangea,perennial,,shrub,,"3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b",,"China, Japan, Taiwan, Sachalin, Kurilen",,,,450,,,no,,false,false,,false,hardy,"7;8;9"
```

---

## Quellenverzeichnis

Gelesen (Seite bzw. PDF abgerufen):

1. [NC State Extension — Hydrangea paniculata](https://plants.ces.ncsu.edu/plants/hydrangea-paniculata/)
2. [NC State Extension — Hydrangea (Gattung)](https://plants.ces.ncsu.edu/plants/hydrangea/)
3. [RHS — Hydrangea pruning guide](https://www.rhs.org.uk/plants/hydrangea/pruning-guide)
4. [Trees and Shrubs Online — Hydrangea paniculata](https://www.treesandshrubsonline.org/articles/hydrangea/hydrangea-paniculata/)
5. [ASPCA — Hydrangea (H. arborescens)](https://www.aspca.org/pet-care/animal-poison-control/toxic-and-non-toxic-plants/hydrangea)
6. [LWG Bayern, Gartenakademie — Ziersträucher jetzt schneiden](https://www.lwg.bayern.de/gartenakademie/gartendokumente/gartencast/213100/index.php)
7. [Gartenakademie RLP — Schnitt von Ziersträuchern](https://www.gartenakademie.rlp.de/Gartenakademie/-/Zierpflanzen/SchnittvonZierstraeuchern)
8. [DLR Rheinpfalz — Das Grüne Blatt 4/2007](https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf)
9. [Pet Poison Helpline — Hydrangea](https://www.petpoisonhelpline.com/poison/hydrangea/) — Gattung, „PeeGee“ namentlich; Hunde und Katzen
10. [AboutKidsHealth (SickKids) — Plant safety](https://aboutkidshealth.ca/plant-safety) — Hydrangea in der Liste für Kinder giftiger Pflanzen (Gattung)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 3a–8b (Quellen 1, 4)
- Frostempfindlichkeit: hardy (Quellen 1, 4)
- Heimat: Süd- und Ostchina, Taiwan, Japan, Sachalin, Kurilen (Quellen 1, 4)
- Blütemonate: 7, 8, 9 (am diesjährigen Holz) (Quellen 1, 4)
- Giftig für Katzen: true (Quellen 1, 9)
- Giftig für Hunde: true (Quellen 1, 9)
- Giftig für Kinder: true (bei Verzehr, v. a. größerer Mengen) (Quellen 1, 10)
- Giftige Pflanzenteile: alle Pflanzenteile (Gattungsangabe) (Quellen 2, 9)
- Giftige Inhaltsstoffe: cyanogene Glykoside (Gattungsangabe) (Quellen 2, 9)
- Rückschnitt-Monate: 3 (Quellen 6, 8)
- Wuchshöhe (cm): 240–450 ungeschnitten (bis 760 möglich); mit jährlichem Rückschnitt deutlich niedriger (Quellen 1, 4)
