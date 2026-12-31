# Japanischer Spierstrauch — Spiraea japonica

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** RHS, NC State Extension, Morton Arboretum, Trees and Shrubs Online, Clemson HGIC, UConn, Gartenakademie/DLR Rheinland-Pfalz
> **Rechtliches:** Dieser Steckbrief enthält keine Rechtsaussagen. Hinweise zu Schnittzeiten, Vogelschutz und Entsorgung stehen in `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Spiraea japonica | `species.scientific_name` |
| Volksnamen (DE/EN) | Japanischer Spierstrauch (Quelle für den deutschen Namen nicht gelesen); Japanese Spiraea (NC State), Japanese Spirea (Morton Arboretum) | `species.common_names` |
| Familie | Rosaceae | `species.family` → `botanical_families.name` |
| Gattung | Spiraea | `species.genus` |
| Ordnung | Rosales (nicht gegen POWO geprüft) | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt (bildet Ausläufer) --> | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht jährlich am neuen Trieb) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 4a–7b (NC State nennt weiter 3–8) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H6 | `species.hardiness_detail` |
| Heimat | Japan, China <!-- nur UConn nennt zusätzlich Korea --> | `species.native_habitat` |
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

> **Ausbreitung:** gebietsfremd; in Teilen der USA als invasiv geführt (NC State, Clemson, UConn), versamt sich stark und bildet Ausläufer (NC State). Für Deutschland/Europa keine Bewertung belegt; auf der gelesenen BfN-Seite wurde die Art nicht gefunden (keine Entwarnung).

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Stecklingsvermehrung) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierpflanze) | `species.harvest_months` |
| Blütemonate | 6, 7, 8 (am diesjährigen Holz) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem (außerdem Samen, Ausläufer; NC State) | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | unknown <!-- DATEN FEHLEN --> | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | unknown <!-- DATEN FEHLEN --> | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

> Keine belastbare Giftigkeitsbewertung gefunden. Fehlende Angaben in den Pflanzendatenbanken sind keine Entwarnung.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | spring_pruning (Spätwinter, vor dem Austrieb) | `species.pruning_type` |
| Rückschnitt-Monate | 3 | `species.pruning_months` |

**Blühholz:** diesjähriges Holz (RHS, Morton Arboretum, Trees and Shrubs Online, DLR Rheinpfalz für sommerblühende Spiersträucher). Bestätigt. Frühjahrsblühende Spieren blühen dagegen am älteren Holz und werden nach der Blüte geschnitten (Gartenakademie RLP).

**Schnittart:** jährlicher Rückschnitt und Auslichten alter, schwacher Triebe; nach der Blüte Verblühtes entfernen.

**Stärke:**

| Variante | Schnitt | Quelle |
|----------|---------|--------|
| Kompakt halten | alle Triebe auf höchstens 30 cm über dem Boden | RHS |
| Auslichten | so viel altes Holz vollständig entfernen, dass kein Gedränge entsteht | Trees and Shrubs Online |
| Zurückhaltend (Bumalda-Sorten) | weniger stark als andere Spieren; alte, schwache Triebe bodennah entfernen | Clemson HGIC |

**Monate Mitteleuropa:** März (abgeleitet aus „Ausgang des Winters", DLR Rheinpfalz, und „early spring", Morton Arboretum; eine deutsche artspezifische Monatsangabe wurde nicht gelesen).

**Verjüngung:** Kompletter Rückschnitt bis zum Boden wird vertragen, der Strauch treibt aus der Wurzel neu aus (Morton Arboretum). Alternativ die ältesten Triebe bodennah entnehmen (Gartenakademie RLP).

**Nach der Blüte:** Entfernen der Blütenstände kann eine zweite, schwächere Blüte anregen und begrenzt die Versamung.

**Zu vermeiden:**
- Zurückfrierende Schnittstellen durch zu frühen Winterschnitt; besser Ausgang des Winters (DLR Rheinpfalz)
- Halbkugeliger Heckenschnitt („Bubikopf"): verdichtet und mindert die Blüte (Gartenakademie RLP, allgemein)
- Brutzeit und gesetzliche Fristen: siehe `care_hints.yaml`

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 100–150 (Spanne der Quellen 60–180, sortenabhängig) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 100–150 (Spanne der Quellen 90–210) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | <!-- DATEN FEHLEN: nicht belegt; Freiland: frisch, durchlässig --> | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt (nur Sprühsalz-Toleranz, Morton) --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: nicht belegt (verträgt alkalischen Boden) --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung) | `species.row_spacing_cm` |
| Quelle Abstände | — | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | Morton Arboretum, https://mortonarb.org/plant-and-protect/trees-and-plants/japanese-spirea/ ; NC State Extension | — |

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
| Mär | Rückschnitt | Triebe einkürzen, altes Holz auslichten | hoch |
| Jun–Aug | Ausputzen | Verblühtes entfernen | mittel |
| Sommer | Ausläufer und Sämlinge entfernen | Ausbreitung begrenzen | mittel |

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

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Blattläuse | Aphidoidea | <!-- DATEN FEHLEN: nicht belegt --> | shoot | vegetative (Frühjahr) | easy |
| Wicklerraupen | Tortricidae | <!-- DATEN FEHLEN: nicht belegt --> | leaf | <!-- DATEN FEHLEN: nicht belegt --> | medium |
| Schildläuse | Coccoidea | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | medium |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Blattflecken | fungal | <!-- DATEN FEHLEN: nicht belegt --> | nasse Böden, Überkopfbewässerung | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Echter Mehltau | fungal | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt; Morton nennt „nasse Böden“, die KI-Prüfung hält das für unplausibel --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Feuerbrand | bacterial | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Wurzelfäule | <!-- DATEN FEHLEN: nicht belegt (Erreger nicht benannt) --> | <!-- DATEN FEHLEN: nicht belegt --> | schlecht dränierter Boden | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

> Bei Verdacht auf Feuerbrand: Hinweise in `care_hints.yaml` und beim Pflanzenschutzdienst beachten.

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Bodennah statt über Kopf gießen | cultural | – | laufend | 0 | Blattflecken |
| Kaliseife | biological | Kaliumsalze von Fettsäuren | abends sprühen, bei Bedarf wiederholen (Clemson) | 0 | Blattläuse |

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

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Spiraea japonica |
|-----|-------------------|-------------|------------------------------------------|
| Bumalda-Spiere | Spiraea × bumalda | Kreuzung mit S. japonica, Sommerblüher | keiner belegt (möglicherweise ebenfalls invasiv, Clemson) |

Bekannte Sorten: 'Anthony Waterer', 'Limemound' (Clemson führt sie unter den Bumalda-Spieren).

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Spiraea japonica,"Japanischer Spierstrauch;Japanese Spiraea",Rosaceae,Spiraea,perennial,,shrub,,"4a;4b;5a;5b;6a;6b;7a;7b",,"Japan, China",,,,150,150,,no,,false,false,,false,hardy,"6;7;8"
```

---

## Quellenverzeichnis

Gelesen (Seite bzw. PDF abgerufen):

1. [RHS — Spiraea japonica](https://www.rhs.org.uk/plants/23532/spiraea-japonica/details)
2. [NC State Extension — Spiraea japonica](https://plants.ces.ncsu.edu/plants/spiraea-japonica/common-name/japanese-spirea)
3. [Morton Arboretum — Japanese spirea](https://mortonarb.org/plant-and-protect/trees-and-plants/japanese-spirea/)
4. [Trees and Shrubs Online — Spiraea japonica](https://www.treesandshrubsonline.org/articles/spiraea/spiraea-japonica/)
5. [Clemson HGIC — Spirea](https://hgic.clemson.edu/factsheet/spirea/)
6. [UConn Plant Database — Spiraea japonica](https://plantdatabase.uconn.edu/detail.php?pid=465)
7. [Gartenakademie RLP — Schnitt von Ziersträuchern](https://www.gartenakademie.rlp.de/Gartenakademie/-/Zierpflanzen/SchnittvonZierstraeuchern)
8. [DLR Rheinpfalz — Das Grüne Blatt 4/2007](https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf)
9. [BfN — Gefäßpflanzen](https://www.bfn.de/gefaesspflanzen)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 4a–7b (NC State nennt weiter 3–8) (Quellen 2, 3, 6)
- Blütemonate: 6, 7, 8 (am diesjährigen Holz) (Quellen 2, 3)
- Rückschnitt-Monate: 3 (Quellen 3, 8)
- Wuchshöhe (cm): 100–150 (Spanne der Quellen 60–180, sortenabhängig) (Quellen 1, 2, 6)
- Wuchsbreite (cm): 100–150 (Spanne der Quellen 90–210) (Quellen 1, 3)
- Schatten-/Sonnentoleranz: partial_shade (Quellen 2, 5)
- Staunässe-Toleranz: sensitive (Quellen 2, 5)
- Lichtanspruch (Standort): full_sun (Quellen 3, 5)
