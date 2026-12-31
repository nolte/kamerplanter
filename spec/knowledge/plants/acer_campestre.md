# Feldahorn — Acer campestre

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-hedges-and-seeds.md`), nicht durch eine Fachperson
> **Quellen:** LWF Bayern (Aas), RHS, NC State Extension, PFAF, Umweltamt Wiesbaden (vollständige Liste am Ende)
> **Schwerpunkt:** Hausgarten, Schnitthecke und Baum. Rechtliche Vorgaben zum Schnitt stehen nicht hier, sondern in `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Acer campestre | `species.scientific_name` |
| Volksnamen (DE/EN) | Feldahorn, Maßholder; Field Maple, Hedge Maple | `species.common_names` |
| Familie | Sapindaceae | `species.family` → `botanical_families.name` |
| Gattung | Acer | `species.genus` |
| Ordnung | Sapindales | `botanical_families.order` |
| Wuchsform | tree (oft mehrstämmig; als Hecke geschnitten) | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | nicht belegt <!-- DATEN FEHLEN: LWF „flaches Herz-Senkerwurzelsystem", kein passender Enum-Wert gesichert --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: typische Lebensdauer nicht belegt; Höchstalter etwa 200 --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | 5a–8b (NC State; PFAF 4–8) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H6 (etwa -20 bis -15 °C) | `species.hardiness_detail` |
| Heimat | Europa bis Westrussland, Kleinasien, Kaukasus, Nordiran | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | <!-- DATEN FEHLEN: nicht belegt --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Gehölz, Pflanzware) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zier-/Heckengehölz) | `species.harvest_months` |
| Blütemonate | 4, 5 | `species.bloom_months` |

**Hinweis:** Blüte Mitte April bis Mitte Mai mit dem Laubaustrieb, insektenbestäubt (LWF); PFAF nennt abweichend Mai–Juni. Samenreife August–September (PFAF: September–Oktober).

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

**Hinweis:** Im Hausgarten wird Baumschulware gepflanzt.

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | unknown <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | <!-- DATEN FEHLEN: nicht belegt --> | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | <!-- DATEN FEHLEN: nicht belegt --> | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

**Hinweis:** PFAF führt „keine bekannten Gefahren". Für Pferde relevant: Hypoglycin A, der Auslöser der atypischen Weidemyopathie, wurde im Feldahorn nicht nachgewiesen (Studie in Toxins/PMC9504185), anders als beim Bergahorn. Das ist eine einzelne Studie und keine Freigabe für Pferdeweiden. Bergahorn kann für Pferde tödlich sein, deshalb Samen und Keimlinge auf Weiden sicher bestimmen. Auch für Kinder, Hunde und Katzen folgt daraus keine Unbedenklichkeit.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 8 (Formschnitt Hecke) | `species.pruning_months` |

**Formschnitt (nur der Zuwachs)**
- Hecke: Spätsommer, spätestens September (allgemeiner Heckenleitfaden Wiesbaden). Der August ist eine **Ableitung** aus diesem Fenster und der Neigung der Ahorne zum Bluten im Spätwinter und Frühjahr; eine artspezifische Quelle für den Heckenschnitttermin wurde nicht gelesen.
- Hecke nach oben schmaler schneiden.

**Aufbauschnitt**
- Baum: wenig Schnitt nötig (RHS Schnittgruppe 1). RHS: nur von Spätherbst bis Hochwinter schneiden (November–Januar, frostfrei).
- Hecke: Feldahorn wegen des Saftflusses nur von November bis Januar schneiden. Allgemein gilt für Laubholzhecken ein Rückschnitt im Winter nach der Pflanzung und im Folgewinter um etwa ein Drittel; die RHS-Tabelle nennt den Feldahorn dabei nicht.
- Konkurrenzgabeln früh entfernen (Gartenakademie, allgemein).

**Verjüngungsschnitt und auf den Stock setzen**
- Verträglichkeit: gut. Starkes Stockausschlagvermögen (LWF), verträgt starken Rückschnitt (NC State), historisch auf den Stock gesetzt (PFAF).
- Zeitraum: November–Januar (RHS-Schnittfenster für die Art). Der Wiesbadener Leitfaden nennt allgemein Oktober bis Ende Februar; der Februar ist beim Ahorn wegen Saftfluss riskanter.
- Staffelung über 2–3 Jahre ist eine allgemeine Heckenempfehlung; die RHS führt den Feldahorn nicht in ihrer Verjüngungsliste. Schnitthöhe und Intervall für das Auf-den-Stock-Setzen: nicht belegt.

**Vermeiden**
- Schnitt im Spätwinter und zeitigen Frühjahr (Saftfluss, „Bluten"; meist unschädlich, aber vermeidbar).
- Schnitt bei Frost.
- Aststummel stehen lassen oder den Astring verletzen.
- Schnitt ohne vorherige Kontrolle auf brütende Vögel. Zu Schonzeiten siehe `care_hints.yaml`.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 1000–2000 (max. 2800) als Baum; NC State nennt 750–1070 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 400–1070 (RHS 400–800) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45 in der Heckenreihe --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Freiland: mäßig trockene bis frische, lehmige, nährstoffreiche Böden; kalkverträglich | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | <!-- DATEN FEHLEN: nicht belegt --> | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: Quellen widersprechen sich: PFAF 6.0–8.0, NC State sauer unter 6.0, RHS neutral --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45 in der Heckenreihe --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (einreihig) | `species.row_spacing_cm` |
| Quelle Abstände | RHS „Hedges: choosing"; abweichend Wiesbaden: 4–5 Pflanzen je Meter für Schnitthecken allgemein | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | nicht belegt <!-- DATEN FEHLEN: RHS nennt „Full sun or partial shade" ohne Vorzug --> | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | LWF Aas („Halbschattbaumart") | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Frühjahrsaustrieb mit Blüte | <!-- DATEN FEHLEN: nicht belegt (April–Mai) --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Vegetatives Wachstum | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtreife | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 4 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Vegetatives Wachstum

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
| VPD-Sensitivität (vpd sensitivity) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (°C) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.far_red_fraction` |
| CO₂ (ppm) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

Für dieses Freilandgehölz sind keine Zielwerte belegt. <!-- DATEN FEHLEN -->

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| Frühjahrsaustrieb | — | — | — | — | — | — | — | — | — | — | — |
| Vegetativ | — | — | — | — | — | — | — | — | — | — | — |
| Winterruhe | — | — | — | — | — | — | — | — | — | — | — |

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch/Mineralisch (Freiland)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Hornspäne | <!-- DATEN FEHLEN: nicht belegt --> | organisch | <!-- DATEN FEHLEN: nicht belegt --> | vor/während des Wachstums | Hecke bei Bedarf |
| Kompost | eigen | organisch | <!-- DATEN FEHLEN: nicht belegt --> | vor/während des Wachstums | Hecke bei Bedarf |

Mineralische Produkte und Marken: nicht belegt.

### 3.2 Düngungsplan

| Monat | Phase | Produkt | Menge | Hinweise |
|-------|-------|---------|-------|----------|
| März–Juni | Austrieb/Wachstum | Kompost oder Hornspäne | <!-- DATEN FEHLEN: nicht belegt --> | nur bei Bedarf |

### 3.3 Besondere Hinweise zur Düngung

Hecken brauchen meist keine Düngung; eine Mulchschicht aus Laub hilft (Wiesbaden).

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
| Umtopfintervall (Monate) | 0 (Freilandpflanzung) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

Frisch gepflanzte Gehölze in längeren Trockenphasen wässern.

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Okt–Nov | Pflanzung | Beste Pflanzzeit; möglich bis April bei frostfreiem Boden | mittel |
| Nov–Jan | Aufbau-/Verjüngungsschnitt | Frostfrei, siehe 1.5 | mittel |
| Feb–Apr | Kein Schnitt | Saftfluss | mittel |
| Aug | Formschnitt | Nur Zuwachs, vorher Nestkontrolle | hoch |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | — | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Gallmilben | <!-- DATEN FEHLEN: nicht belegt --> | Gallen an Blättern | leaf | vegetative | <!-- DATEN FEHLEN: nicht belegt --> |
| Blattläuse | Aphidoidea | Kolonien, Honigtau | leaf, shoot | vegetative | easy |
| Raupen | Lepidoptera | Blattfraß | leaf | vegetative | <!-- DATEN FEHLEN: nicht belegt --> |
| Rosskastanien-Napfschildlaus (RHS: horse chestnut scale) | <!-- DATEN FEHLEN: nicht belegt --> | Beläge an Trieben | stem | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Teerfleckenkrankheit | fungal | Schwarze Blattflecken | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Verticillium-Welke | fungal | Welke, absterbende Triebe | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Echter Mehltau | fungal | Weißer Belag | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Hallimasch | fungal | Absterben | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Dulden, Nützlinge schonen | cultural | — | Spritzen ist in heimischen Hecken in der Regel unnötig (Wiesbaden) | 0 | Blattläuse, Raupen |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtfolge-Kategorie | Gehölze / Heckenpflanzen |
| Anbaupause (Jahre) | Mehrjährig; Standort dauerhaft |
| Zehrerstufe | <!-- DATEN FEHLEN: Gehölz — nicht belegt --> |
| Zehrerstufe — Quelle | <!-- DATEN FEHLEN --> |
| Zehrerstufe — Konfidenz | <!-- DATEN FEHLEN --> |
| Stickstofffixierer | <!-- DATEN FEHLEN: nicht belegt --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN --> |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Hainbuche | Carpinus betulus | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |
| Rotbuche | Fagus sylvatica | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |
| Liguster | Ligustrum vulgare | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Acer campestre |
|-----|-------------------|-------------|--------------------------------------|
| Hainbuche | Carpinus betulus | Heimisches Heckengehölz | Winterlaub als Sichtschutz |
| Rotbuche | Fagus sylvatica | Heckengehölz | Winterlaub, schattentoleranter |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Acer campestre,"Feldahorn;Maßholder;Field Maple",Sapindaceae,Acer,perennial,,tree,,"5a;5b;6a;6b;7a;7b;8a;8b",,"Europa, Westasien",,,,1500,600,,no,,false,false,,false,hardy,"4;5"
```

---

## Quellenverzeichnis

1. [LWF Wissen 77 — Aas: Der Feldahorn](https://www.lwf.bayern.de/mam/cms04/service/dateien/w77_der_feldahorn_verwandtschaft_morphologie_bf_gesch.pdf) — Wuchs, Blüte, Alter, Wurzel, Stockausschlag, Standort
2. [RHS — Acer campestre](https://www.rhs.org.uk/plants/166/acer-campestre/details) — H6, Größe, Schnittfenster, Schädlinge, Krankheiten
3. [RHS — Bleeding from pruning cuts](https://www.rhs.org.uk/pruning/bleeding-from-cuts) — Saftfluss (Beispiele Japanische und Schlangenhaut-Ahorne)
4. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-hedges) — allgemeiner Aufbauschnitt
5. [RHS — Hedges: choosing](https://www.rhs.org.uk/plants/types/hedges/choosing) — Pflanzabstand
6. [NC State Extension — Acer campestre](https://plants.ces.ncsu.edu/plants/acer-campestre/) — Zonen, Größe, Schnittverträglichkeit, Krankheiten
7. [PFAF — Acer campestre](https://pfaf.org/user/Plant.aspx?LatinName=Acer+campestre) — Zonen, Blüte, pH, Gefahrenangabe
8. [Hypoglycin A in Acer-Arten (PMC9504185)](https://pmc.ncbi.nlm.nih.gov/articles/PMC9504185) — Pferde
9. [Umweltamt Wiesbaden — Lebensraum Gartenhecke (PDF)](https://kommbio.de/wp-content/uploads/2023/07/lebensraum-gartenhecke.pdf) — Heckenpflege, Pflanzzeit
10. [Gartenakademie RLP — Grundkurs Schnitt](https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf) — allgemeine Schnitttechnik
11. [Gartenakademie RLP — Schnitt von Hecken](https://www.gartenakademie.rlp.de/Gartenakademie/Tipp-des-Monats/SchnittvonHeckenaberwie) — Schnitttermin August für Laub abwerfende Hecken (nicht artspezifisch)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 5a–8b (NC State; PFAF 4–8) (Quellen 6, 7)
- Blütemonate: 4, 5 (Quellen 1, 6)
- Rückschnitt-Monate: 8 (Formschnitt Hecke) (Quellen 9, 11)
- Wuchshöhe (cm): 1000–2000 (max. 2800) als Baum; NC State nennt 750–1070 (Quellen 1, 2, 7)
- Wuchsbreite (cm): 400–1070 (RHS 400–800) (Quellen 2, 6)
