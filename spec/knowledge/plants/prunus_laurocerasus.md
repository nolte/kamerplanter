# Kirschlorbeer — Prunus laurocerasus

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** RHS, GIZ Bonn, VetPharm Zürich, NC State Extension, Oregon State University, Hessische Gartenakademie (siehe Quellenverzeichnis)

> **GIFTIG:** Besonders Blätter und Samen (setzen beim Zerkauen Blausäure frei).
> **Ökologie:** Die Hessische Gartenakademie bewertet die Art als invasiv (Verbreitung durch Vögel in Wälder) und ökologisch wenig wertvoll; sie empfiehlt sie nicht.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Prunus laurocerasus | `species.scientific_name` |
| Volksnamen (DE/EN) | Kirschlorbeer, Lorbeerkirsche; Cherry Laurel | `species.common_names` |
| Familie | Rosaceae | `species.family` → `botanical_families.name` |
| Gattung | Prunus | `species.genus` |
| Ordnung | Rosales (Taxonomie nicht gegen POWO nachgeprüft) | `botanical_families.order` |
| Wuchsform | shrub | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nicht belegt (RHS: 20–50 Jahre bis zur Endgröße) --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | 6a–8b | `species.hardiness_zones` |
| Frostempfindlichkeit | <!-- DATEN FEHLEN: Einordnung offen: RHS H5, NC State und Oregon State ab Zone 6; nach langen kalten Wintern sind Schäden möglich --> | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H5 (in Großbritannien meist auch in strengen Wintern hart); nach langen kalten Wintern sind Schäden möglich; Sorten unterscheiden sich | `species.hardiness_detail` |
| Heimat | Südlicher Balkan, Kleinasien | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | <!-- DATEN FEHLEN: nicht belegt --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false | `species.green_manure_suitable` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Heckenpflanze als Jungpflanze) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Zierpflanze, giftig) | `species.harvest_months` |
| Blütemonate | 4, 5 | `species.bloom_months` |

**Hinweis:** Weiße, duftende Blütentrauben; schwarze Steinfrüchte im August–September.

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | <!-- DATEN FEHLEN: nicht belegt (Selbstaussaat durch Vögel belegt) --> | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Blätter und Samen (am stärksten), Stängel; Fruchtfleisch in geringerem Maß | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Cyanogene Glykoside (Freisetzung von Blausäure) | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN: Quellen widersprechen sich: VetPharm Zürich „stark giftig ++“, NC State „high“, Gesundheit.gv.at „mäßige Giftigkeit“; bis zur Fachprüfung wie eine stark giftige Pflanze behandeln --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN: widersprüchlich/nicht belegt --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN: nicht belegt --> | `species.allergen_info.pollen_allergen` |

**Belege:**
- **Kinder:** GIZ Bonn: bis zu drei Beeren verursachen meist keine Symptome, sofern die Kerne nicht zerkaut wurden. Bei zerkauten Kernen oder Blättern und im Zweifel sofort den Giftnotruf anrufen; nach mehreren Beeren oder Blättern Bauchschmerzen, Übelkeit, Erbrechen, selten Kopfschmerz, Schwindel, verlangsamte Atmung, Bewusstlosigkeit. Blätter müssen gründlich zerkaut werden, damit Blausäure frei wird.
- **Haustiere:** NC State: hohe Giftigkeit, Problem für Katzen, Hunde und Pferde; welkendes Material besonders giftig. RHS: beim Verzehr schädlich für Haustiere (u. a. Hunde, Kaninchen).
- **Schweregrad:** VetPharm Zürich „stark giftig ++“, NC State „high“, Gesundheit.gv.at „mäßige Giftigkeit“. Die Quellen widersprechen sich; bis eine Fachperson entscheidet, wie eine stark giftige Pflanze behandeln.
- **Notfall:** GIZ Bonn 0228 19240; Tox Info Suisse 145. Bei Tieren zum Tierarzt.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 6 (optional zusätzlich 8) | `species.pruning_months` |

**Treibt der Kirschlorbeer aus altem Holz wieder aus? Ja, nach den gelesenen Angaben.** NC State nennt ihn verträglich gegenüber starkem Schnitt, der Herstellerratgeber Stihl beschreibt den Austrieb aus altem Holz. Die Fachbasis ist schwächer als bei der Eibe: keine gelesene Fachanstalt oder RHS-Seite bestätigt es ausdrücklich für diese Art.

| Schnittart | Verträglichkeit | Monate (Mitteleuropa) | Vorgehen |
|------------|-----------------|------------------------|----------|
| Formschnitt (nur Zuwachs) | sehr gut | 6 (Ende Juni), optional 8 | 1–2 Schnitte in der Wachstumszeit; möglichst mit Gartenschere oder Astschere, da die Heckenschere große Blätter zerschneidet und braune Ränder hinterlässt (RHS, Stihl) |
| Aufbauschnitt | gut | 4–5 | In den ersten zwei Jahren Leittrieb schonen, sparrige Seitentriebe im Frühjahr einkürzen (RHS, immergrüne Heckenpflanzen) |
| Verjüngungsschnitt / auf den Stock setzen | gut (Rückschnitt auf ca. 50 cm beschrieben) | 2 (Spätwinter bis Ende Februar, frostfrei; Stihl). Die RHS nennt für Immergrüne die Mitte des Frühjahrs; das ist die britische Sicht und fällt in Deutschland in die Verbotszeit ab 1. März | Bei mehr als 50 % Reduktion auf 2–3 Jahre verteilen (RHS, allgemein für Hecken); Totholz entfernen; bei Trockenheit wässern |

**Vermeiden:** Schnitt bei Frost, Nässe oder praller Hitze; Staunässe nach dem Schnitt; Schnittgut für Tiere zugänglich liegen lassen (welkendes Laub); Arbeiten ohne Handschuhe. Ein Herbstschnitt kann die Blüte im Folgejahr kosten (Stihl).

**Rechtliche Schnittzeiten:** Vor jedem stärkeren Schnitt die Hinweise in `src/backend/app/migrations/seed_data/care_hints.yaml` prüfen. Die Monate oben sind rein gärtnerisch.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 300–800 (ungeschnitten; kompakte Sorten deutlich kleiner) | `species.mature_height_cm` |
| Wuchsbreite (cm) | <!-- DATEN FEHLEN: Quellen widersprechen sich: NC State 240–300, RHS über 800 --> | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 60 für die Sorte 'Rotundifolia' --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Feucht, durchlässig, humos; sauer bis alkalisch; auf flachgründigen Kalkböden Chlorose möglich | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | deep_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: keine Zahlenwerte belegt --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 60 für die Sorte 'Rotundifolia' --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung, keine Reihenkultur) | `species.row_spacing_cm` |
| Quelle Abstände | [RHS — Hedges: Selection Tips](https://www.rhs.org.uk/plants/types/hedges/choosing) (Angabe für Sorte 'Rotundifolia') | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: Quellen nennen Sonne bis Schatten ohne Vorzug --> | `species.light_requirement` |
| Schattentoleranz | deep_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | [NC State — Prunus laurocerasus](https://plants.ces.ncsu.edu/plants/prunus-laurocerasus/) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

Die Dauern sind nicht quellenbelegt.

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte | <!-- DATEN FEHLEN: nicht belegt (April–Mai) --> | 1 | false | false | <!-- DATEN FEHLEN --> |
| Austrieb und Wachstum | <!-- DATEN FEHLEN --> | 2 | false | false | <!-- DATEN FEHLEN --> |
| Fruchtreife | <!-- DATEN FEHLEN: nicht belegt (August–September) --> | 3 | false | false | <!-- DATEN FEHLEN --> |
| Winterruhe | <!-- DATEN FEHLEN --> | 4 | true | false | <!-- DATEN FEHLEN --> |

### 2.2 Phasen-Anforderungsprofile

#### Phase: Austrieb und Wachstum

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
| CO₂ (ppm) | <!-- DATEN FEHLEN: Freiland, kein Zielwert --> | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nur "bei Trockenheit regelmäßig" belegt --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

<!-- DATEN FEHLEN: keine artspezifischen NPK-, EC- oder ppm-Zielwerte belegt -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

<!-- DATEN FEHLEN: keine artspezifische Produkt- oder Mengenempfehlung belegt -->

### 3.2 Düngungsplan

<!-- DATEN FEHLEN: nicht belegt -->

### 3.3 Besondere Hinweise zur Düngung

Keine artspezifischen Angaben belegt.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | <!-- DATEN FEHLEN: kein passender belegter Stil für Freilandgehölze --> | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.winter_watering_multiplier` |
| Gießmethode | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | 0 (Freilandpflanze) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Feb | Verjüngungsschnitt | Nur bei Bedarf; bis Ende Februar abschließen (§ 39 BNatSchG), siehe care_hints.yaml | niedrig |
| Jun | Formschnitt | Triebweise schneiden | hoch |
| Aug | Zweiter Formschnitt | Optional | niedrig |
| Aug–Sep | Fruchtstände entfernen | Bei Kindern oder Tieren; begrenzt Ausbreitung durch Vögel | mittel |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | needs_protection | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | mulch | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | — (kein regelmäßiger Frühjahrsschnitt, siehe 1.5) | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Gefurchter Dickmaulrüssler | Otiorhynchus sulcatus | Buchtenfraß an Blatträndern (nachts), Larven an Wurzeln | leaf, root | Wachstum | medium |
| Blattminiermotten | <!-- DATEN FEHLEN: Art nicht belegt --> | Blattschäden | leaf | Wachstum | medium |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Echter Mehltau | fungal | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | Wachstum |
| Schrotschuss | <!-- DATEN FEHLEN: Erreger nicht belegt --> | Löcher in Blättern | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | Wachstum |
| Wurzelfäule | <!-- DATEN FEHLEN: Erreger nicht belegt --> | <!-- DATEN FEHLEN --> | Staunässe | <!-- DATEN FEHLEN --> | ganzjährig |

### 5.3 Nützlinge (Biologische Bekämpfung)

<!-- DATEN FEHLEN: nicht belegt -->

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Staunässe vermeiden | cultural | — | Boden durchlässig halten | 0 | Wurzelfäule |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtfolge-Kategorie | Gehölze / Heckenpflanzen |
| Anbaupause (Jahre) | Mehrjährig; Standort dauerhaft |
| Zehrerstufe | <!-- DATEN FEHLEN: Zierpflanze --> |
| Zehrerstufe — Quelle | <!-- DATEN FEHLEN --> |
| Zehrerstufe — Konfidenz | <!-- DATEN FEHLEN --> |
| Stickstofffixierer | <!-- DATEN FEHLEN: nicht belegt --> |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN --> |

### 6.2 Mischkultur — Gute Nachbarn

<!-- DATEN FEHLEN: keine belegten Partner -->

### 6.3 Mischkultur — Schlechte Nachbarn

<!-- DATEN FEHLEN: keine belegten Partner -->

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Prunus laurocerasus |
|-----|-------------------|-------------|--------------------------------------|
| Europäische Eibe | Taxus baccata | Immergrüne Hecke | Heimisch, gut verjüngbar; stärker giftig |
| Hainbuche | Carpinus betulus | Heckenpflanze | Heimische Alternative |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Prunus laurocerasus,"Kirschlorbeer;Lorbeerkirsche;Cherry Laurel",Rosaceae,Prunus,perennial,,shrub,,"6a;6b;7a;7b;8a;8b",,"Südlicher Balkan, Kleinasien",,,,400,,,no,,false,false,,false,,"4;5"
```

---

## Quellenverzeichnis

Gelesen (Seitenabruf):

1. [RHS — Prunus laurocerasus](https://www.rhs.org.uk/plants/13977/prunus-laurocerasus/details) — Größe, H5, Boden, Schädlinge, Giftigkeit
2. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-guide) — Schnitthäufigkeit, Werkzeug, Aufbauschnitt
3. [RHS — Hedge renovation](https://www.rhs.org.uk/plants/types/hedges/renovation) — Zeitpunkt und Staffelung (allgemein für Immergrüne)
4. [RHS — Hedges: Selection Tips](https://www.rhs.org.uk/plants/types/hedges/choosing) — Pflanzabstand
5. [Stihl — Kirschlorbeer schneiden](https://www.stihl.de/de/ratgeber-projekte/gartenpflege/heckenpflege/hecke-schneiden/kirschlorbeer-schneiden) — Herstellerratgeber: altes Holz, Monate
6. [NC State Extension — Prunus laurocerasus](https://plants.ces.ncsu.edu/plants/prunus-laurocerasus/) — Zonen, Schatten, Giftigkeit, Krankheiten
7. [Oregon State — Prunus laurocerasus](https://landscapeplants.oregonstate.edu/plants/prunus-laurocerasus) — Höhe, Zonen, Blüte
8. [GIZ Bonn — Kirschlorbeer](https://gizbonn.de/giftzentrale-bonn/pflanzen/kirschlorbeer) — Giftigkeit, Blüte, Heimat
9. [VetPharm Zürich — Prunus laurocerasus](https://www.vetpharm.uzh.ch/GIFTDB/PFLANZEN/0060_bot.htm) — Giftigkeit, Blüte
10. [Gesundheit.gv.at — Vergiftung: Pflanzen](https://www.gesundheit.gv.at/krankheiten/vergiftungsinformation/vergiftung-pflanzen.html) — Einstufung
11. [Hessische Gartenakademie — Hecken-Alternativen](https://llh.hessen.de/bildung/hessische-gartenakademie/freizeit-garten/ziergarten-balkon/hecken-alternativen/) — Invasivität, Giftigkeit
12. [Vetmeduni Wien — Folder „Giftige Gartenpflanzen für Tiere“ (PDF)](https://www.vetmeduni.ac.at/fileadmin/v/tierernaehrung/Folder_Giftpflanzen_VetmeduniVienna.pdf) — alle Tiere empfindlich

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 6a–8b (Quellen 6, 7)
- Giftig für Katzen: true (Quellen 6, 12)
- Rückschnitt-Monate: 6 (optional zusätzlich 8) (Quellen 2, 5)
- Wuchshöhe (cm): 300–800 (ungeschnitten; kompakte Sorten deutlich kleiner) (Quellen 1, 6, 7)
- Schatten-/Sonnentoleranz: deep_shade (Quellen 6, 7)
- Staunässe-Toleranz: sensitive (Quellen 5, 7)
