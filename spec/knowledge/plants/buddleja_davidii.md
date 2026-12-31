# Schmetterlingsflieder — Buddleja davidii

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** InfoFlora, BfN, NC State Extension, RHS, Trees and Shrubs Online, LWG Bayern, Gartenakademie/DLR Rheinland-Pfalz
> **Rechtliches:** Dieser Steckbrief enthält keine Rechtsaussagen. Hinweise zu Schnittzeiten, Vogelschutz, gebietsfremden Arten und Entsorgung stehen in `src/backend/app/migrations/seed_data/care_hints.yaml`.

> **Ausbreitungsverhalten: gebietsfremd, potenziell invasiv.** Das BfN führt die Art als etablierte, potenziell invasive Art auf der Handlungsliste (Bewertungsstand 31.03.2024). Details unter „Ausbreitungsverhalten" nach Abschnitt 1.1.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Buddleja davidii Franch. | `species.scientific_name` |
| Volksnamen (DE/EN) | Schmetterlingsflieder, Schmetterlingsstrauch, Sommerflieder (InfoFlora); Butterfly Bush (NC State) | `species.common_names` |
| Familie | Scrophulariaceae | `species.family` → `botanical_families.name` |
| Gattung | Buddleja | `species.genus` |
| Ordnung | Lamiales (nicht gegen POWO geprüft) | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (ausdauernd, blüht jährlich am neuen Trieb) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 5a–9b (Trees and Shrubs Online: bis 10) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H6; in USDA 5–6 oft Zurückfrieren bis zum Boden mit kräftigem Neuaustrieb | `species.hardiness_detail` |
| Heimat | Zentral- und Südchina bis Tibet | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | <!-- DATEN FEHLEN: nicht belegt --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt (sommergrün bis teils wintergrün) --> | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |

#### Ausbreitungsverhalten (gebietsfremd, invasiv)

| Aspekt | Befund | Quelle |
|--------|--------|--------|
| Herkunft | als Zierstrauch aus China eingeführt, in Europa verwildert | InfoFlora |
| Einstufung Deutschland | potenziell invasiv, Handlungsliste, etabliert (31.03.2024) | BfN |
| Samenmenge | 100 000 bis 3 000 000 je Strauch (InfoFlora); bis 40 000 je Blütenstand (NC State) | InfoFlora, NC State |
| Keimfähigkeit im Boden | etwa 3 Jahre (InfoFlora); 3–5 Jahre (NC State) | InfoFlora, NC State |
| Geschlechtsreife | keimfähige Samen schon im ersten Jahr möglich | InfoFlora |
| Ausbreitungswege | Wind, Wasser, Fahrzeuge; Verschleppung mit Erde und Gartenabfällen; Austrieb aus Stamm- und Wurzelstücken | InfoFlora |
| Besiedelte Standorte | Auen, Kiesbänke, Brachen, Bahnanlagen, Verkehrswege, Kiesgruben, Mauerritzen | InfoFlora |
| Wirkung | dichte Bestände verdrängen heimische Vegetation und blockieren die Sukzession auf Pionierflächen | InfoFlora |
| International | in Teilen der USA und in Neuseeland problematisch; laut Trees and Shrubs Online in Europa meist nicht als schwerwiegend invasiv angesehen (abweichende Einschätzung) | NC State, Trees and Shrubs Online |
| „Sterile" Sorten | keine Garantie; viele können nach einigen Jahren Samen bilden | InfoFlora |

**Empfehlung für den Hausgarten (fachlich):**
- Nicht in der Nähe von Gewässern, Kiesflächen, Bahnanlagen oder der freien Landschaft pflanzen; bei Neupflanzung eine Alternative erwägen.
- Verblühte Rispen vor der Samenreife abschneiden.
- Sämlinge früh mit möglichst viel Wurzel ausreißen.
- Schnittgut mit Samenständen und Wurzeln nicht auf den Gartenkompost (InfoFlora); siehe auch `care_hints.yaml`.

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Stecklingsvermehrung) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierpflanze) | `species.harvest_months` |
| Blütemonate | 7, 8 (am diesjährigen Holz) <!-- September nennt nicht jede Quelle --> | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | cutting_stem (Weich-, halbreife oder Steckholz; RHS) | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: keine Quelle bewertet die Vermehrung --> | `species.propagation_difficulty` |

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

> Keine belastbare Giftigkeitsbewertung gefunden. InfoFlora nennt keine bekannten Gesundheitsauswirkungen; das ist keine toxikologische Entwarnung.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | spring_pruning (starker Rückschnitt); zusätzlich Ausputzen nach der Blüte | `species.pruning_type` |
| Rückschnitt-Monate | 3, 4 | `species.pruning_months` |

**Blühholz:** diesjähriges Holz (RHS, NC State, DLR Rheinpfalz, Gartenakademie RLP). Bestätigt. Andere Arten wie *B. alternifolia* blühen am Vorjahresholz und werden anders geschnitten (RHS).

**Schnittart:** jährlicher starker Rückschnitt auf ein niedriges, dauerhaftes Grundgerüst; im Sommer Entfernen verblühter Rispen (fördert eine Nachblüte und begrenzt die Versamung).

**Stärke:** sehr kräftig, nicht zaghaft (Gartenakademie RLP). Vorjahrestriebe auf Stummel mit 2–3 Augen (LWG). Mit jährlichem Schnitt etwa 180–240 cm Höhe (RHS).

**Monate Mitteleuropa:** März (LWG); Ende März bis Mitte April (RHS, britisches Klima); Ausgang des Winters (DLR Rheinpfalz).

**Verjüngung:** älteste, dicke Triebe bodennah herausnehmen, in der Vegetationsruhe (Gartenakademie RLP, allgemein). Die Art treibt nach Rückschnitt kräftig aus (InfoFlora); Schneiden allein beseitigt sie nicht.

**Zu vermeiden:**
- Januar/Februar: Frost- und Infektionsrisiko an frischen Wunden (LWG)
- Später Schnitt nach Austriebsbeginn: schwächt den Neutrieb (LWG)
- Samenstände über den Herbst stehen lassen (Versamung)
- Brutzeit und gesetzliche Fristen: siehe `care_hints.yaml`

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: keine Quelle; Einschätzung: nur Zwergsorten --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 180–400 (Zwergsorten 100–150) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 120–450 (RHS: 400–800) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: keine Quelle; Einschätzung: nur Zwergsorten --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false (lange Triebe windbruchgefährdet) | `species.support_required` |
| Substrat-Empfehlung (Topf) | durchlässig, keine Staunässe | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | full_sun | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: nicht belegt (sauer bis alkalisch, RHS) --> | `species.soil_ph_preference` |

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
| Schattentoleranz | full_sun | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS Growing Guide, https://www.rhs.org.uk/plants/buddleja/growing-guide ; NC State Extension | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Triebwachstum (Frühjahr) | <!-- DATEN FEHLEN: nicht belegt --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Blüte (Sommer) | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Samenreife (Herbst) | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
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
| Mär–Apr | Starker Rückschnitt | auf niedriges Gerüst | hoch |
| Apr–Jun | Sämlinge entfernen | mit Wurzel ausreißen, auch Fugen und Kiesflächen kontrollieren | hoch |
| Jul–Sep | Ausputzen | verblühte Rispen laufend vor der Samenreife entfernen | hoch |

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
| Blattläuse (seit 2023, RHS/Großbritannien) | Aphidoidea | gekräuselte Blätter mit hellen Flecken | leaf | vegetative | easy |
| Spinnmilben (bei Trockenheit) | Tetranychidae | <!-- DATEN FEHLEN: nicht belegt --> | leaf | <!-- DATEN FEHLEN: nicht belegt --> | medium |

### 5.2 Häufige Krankheiten

Laut RHS und NC State meist gesund.

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Wurzelfäule | <!-- DATEN FEHLEN: nicht belegt (Erreger nicht benannt) --> | <!-- DATEN FEHLEN: nicht belegt --> | Staunässe im Winter | <!-- DATEN FEHLEN: nicht belegt --> | Winterruhe |

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Durchlässiger Standort | cultural | – | bei Pflanzung | 0 | Wurzelfäule |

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

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Buddleja davidii |
|-----|-------------------|-------------|------------------------------------------|
| Wechselblättriger Sommerflieder | Buddleja alternifolia | gleiche Gattung; blüht am Vorjahresholz | Invasivität nicht geprüft |

Bekannte Sorten: 'Black Knight', 'White Profusion', 'Nanho', Buzz-Serie (Trees and Shrubs Online, RHS). „Zwergig" oder „steril" bedeutet nicht sicher samenfrei.

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Buddleja davidii,"Schmetterlingsflieder;Sommerflieder;Butterfly Bush",Scrophulariaceae,Buddleja,perennial,,shrub,,"5a;5b;6a;6b;7a;7b;8a;8b;9a;9b",,"China, Tibet",,,,400,450,,no,,false,false,,false,hardy,"7;8"
```

---

## Quellenverzeichnis

Gelesen (Seite bzw. PDF abgerufen):

1. [InfoFlora (2024) — Factsheet Buddleja davidii](https://www.infoflora.ch/assets/content/documents/neophyten/inva_budd_dav_d.pdf)
2. [BfN — Gefäßpflanzen, Invasivitätsbewertung](https://www.bfn.de/gefaesspflanzen)
3. [NC State Extension — Buddleja davidii](https://plants.ces.ncsu.edu/plants/buddleja-davidii/common-name/butterfly-bush)
4. [RHS — How to grow buddlejas](https://www.rhs.org.uk/plants/buddleja/growing-guide)
5. [RHS — Buddleja davidii, Detailseite](https://www.rhs.org.uk/plants/2448/buddleja-davidii/details)
6. [Trees and Shrubs Online — Buddleja davidii](https://www.treesandshrubsonline.org/articles/buddleja/buddleja-davidii/)
7. [LWG Bayern, Gartenakademie — Ziersträucher jetzt schneiden](https://www.lwg.bayern.de/gartenakademie/gartendokumente/gartencast/213100/index.php)
8. [Gartenakademie RLP — Schnitt von Ziersträuchern](https://www.gartenakademie.rlp.de/Gartenakademie/-/Zierpflanzen/SchnittvonZierstraeuchern)
9. [DLR Rheinpfalz — Das Grüne Blatt 4/2007](https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 5a–9b (Trees and Shrubs Online: bis 10) (Quellen 3, 6)
- Vermehrungsmethoden: cutting_stem (Weich-, halbreife oder Steckholz; RHS) (Quellen 3, 4)
- Rückschnitt-Monate: 3, 4 (Quellen 4, 7)
- Wuchshöhe (cm): 180–400 (Zwergsorten 100–150) (Quellen 1, 3, 5)
- Wuchsbreite (cm): 120–450 (RHS: 400–800) (Quellen 3, 5)
- Schatten-/Sonnentoleranz: full_sun (Quellen 3, 4)
- Staunässe-Toleranz: sensitive (Quellen 3, 4)
- Lichtanspruch (Standort): full_sun (Quellen 3, 4)
