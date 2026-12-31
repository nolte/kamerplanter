# Abendländischer Lebensbaum — Thuja occidentalis

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** LWG Bayern, Hessische Gartenakademie, RHS, GIZ Bonn, BfR, NC State Extension (siehe Quellenverzeichnis)

> **GIFTIG:** Vor allem Zweigspitzen und Zapfen. Handschuhe beim Schnitt tragen.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Thuja occidentalis | `species.scientific_name` |
| Volksnamen (DE/EN) | Abendländischer Lebensbaum, Lebensbaum; American Arborvitae, Northern White-Cedar | `species.common_names` |
| Familie | Cupressaceae | `species.family` → `botanical_families.name` |
| Gattung | Thuja | `species.genus` |
| Ordnung | Cupressales (Taxonomie nicht gegen POWO nachgeprüft) | `botanical_families.order` |
| Wuchsform | tree (als Hecke strauchförmig gehalten) | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | <!-- DATEN FEHLEN: nur eine Quelle, NC State nennt 3a–7b --> | `species.hardiness_zones` |
| Frostempfindlichkeit | very_hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H7 (unter -20 °C, Sorte 'Smaragd'); Schäden durch Frosttrocknis bei gefrorenem Boden und Sonne, Schneebruch möglich | `species.hardiness_detail` |
| Heimat | Östliches Nordamerika | `species.native_habitat` |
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
| Blütemonate | <!-- DATEN FEHLEN: Quellen widersprechen sich: BfR April bis Mai, GIZ Bonn Sommer --> | `species.bloom_months` |

**Pflanzzeit:** Herbst ab Oktober/November bevorzugt (Hessische Gartenakademie); Containerware fast ganzjährig, Ballenware im Spätsommer (LWG Bayern).

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown <!-- DATEN FEHLEN: keine Quelle nennt Katzen ausdrücklich; BfR: giftig für Tiere, nicht verfüttern --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | unknown <!-- DATEN FEHLEN: keine Quelle nennt Hunde ausdrücklich; BfR: giftig für Tiere, nicht verfüttern --> | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Zweigspitzen (vor allem), Zapfen, Holz | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Ätherische Öle mit Monoterpenen, u. a. Thujon | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN: nur Gesundheit.gv.at stuft für Menschen ein („mäßige Giftigkeit“); VetPharm Zürich nennt für Tiere „sehr stark giftig +++“ --> | `species.toxicity.severity` |
| Kontaktallergen | true (Hautreizung, allergieähnliche Reaktion) | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN: nicht belegt --> | `species.allergen_info.pollen_allergen` |

**Belege:**
- **Kinder:** GIZ Bonn: giftig, kritische Dosis nicht bekannt; meist Magen-Darm-Beschwerden, selten Leber- und Nierenschäden oder Krämpfe. BfR: giftig für Menschen; nach sehr großen Mengen (v. a. als Tee) Bewusstseinsstörungen und Krämpfe. Gesundheit.gv.at: „mäßige Giftigkeit“, bei Kleinkindern Arzt aufsuchen.
- **Haustiere:** BfR: giftig für Tiere, nicht verfüttern. VetPharm Zürich: „sehr stark giftig +++“, alle Pflanzenteile. Der Folder der Vetmeduni Wien nennt Pferd und Rind als empfindlich. Hund und Katze nennt keine gelesene Quelle ausdrücklich, deshalb steht dort `unknown`. Das ist keine Entwarnung: Schnittgut für alle Tiere unzugänglich halten.
- **Notfall:** GIZ Bonn 0228 19240; Tox Info Suisse 145. Bei Tieren zum Tierarzt.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 6, 7 | `species.pruning_months` |

**Treibt der Lebensbaum aus altem Holz wieder aus? Nein bzw. kaum.** Schnitt ins braune, unbenadelte Holz hinterlässt meist dauerhafte Lücken (LWG Bayern, Hessische Gartenakademie, RHS, Penn State).

| Schnittart | Verträglichkeit | Monate (Mitteleuropa) | Vorgehen |
|------------|-----------------|------------------------|----------|
| Formschnitt (nur Zuwachs) | gut | 6–7 (Gartenakademie RLP für Nadelgehölze auch 4 und 7–8) | Jährlich ab Pflanzung, Trapezform (oben schmaler), nur im grünen Bereich; nicht an sonnigen Tagen (LWG) |
| Aufbauschnitt | gut | 6–7 | Von Anfang an jährlich; Leittrieb bis zur Zielhöhe nicht kappen, sparrige Seitentriebe einkürzen (RHS, immergrüne Nadelgehölze) |
| Verjüngungsschnitt / auf den Stock setzen | **nicht verträglich** | keine | Nicht durchführen. Verkahlte oder überalterte Hecken ersetzen. Die RHS lässt bei Nadelgehölzen notfalls ein Drittel der Höhe wegnehmen, im April; das ist die britische Sicht und fällt in Deutschland in die Verbotszeit (1. März bis 30. September) |

**Vermeiden:** Schnitt ins alte Holz; Jahre ohne Formschnitt (innen und im Schatten verkahlt die Hecke, später nicht mehr verkleinerbar); Schnitt bei praller Sonne; späten Schnitt nach August (RHS: kahle Stellen möglich).

**Rechtliche Schnittzeiten:** Hinweise in `src/backend/app/migrations/seed_data/care_hints.yaml` prüfen. Die Monate oben sind rein gärtnerisch.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 1200–1800 (Wildform; Sorte 'Smaragd' 150–250) | `species.mature_height_cm` |
| Wuchsbreite (cm) | <!-- DATEN FEHLEN: nur eine Quelle, NC State nennt 300–450; Sorte 'Smaragd' laut RHS 150–250 --> | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, Hessische Gartenakademie nennt 40–50 für Hecken --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Durchlässig, gleichmäßig feucht, pH neutral bis alkalisch; saure Böden, Sand, schwerer Ton und Staunässe ungünstig | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | <!-- DATEN FEHLEN: Quellen widersprechen sich: LWG Bayern und Hessische Gartenakademie raten von Staunässe ab, NC State nennt nasse Standorte verträglich --> | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nur eine Quelle, LWG Bayern beschreibt Streusalzschäden --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: nur eine Quelle, NC State nennt neutral bis alkalisch --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, Hessische Gartenakademie nennt 40–50 für Hecken --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung, keine Reihenkultur) | `species.row_spacing_cm` |
| Quelle Abstände | [Hessische Gartenakademie — Lebensbaum-Hecken](https://llh.hessen.de/bildung/hessische-gartenakademie/freizeit-garten/ziergarten-balkon/lebensbaum-hecken/) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | [NC State](https://plants.ces.ncsu.edu/plants/thuja-occidentalis/) (Sonne/Halbschatten, im Vollschatten lückig); [RHS 'Smaragd'](https://www.rhs.org.uk/plants/75683/thuja-occidentalis-smaragd/details) (volle Sonne) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

Die Dauern sind nicht quellenbelegt.

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte | <!-- DATEN FEHLEN: nicht belegt (April–Mai) --> | 1 | false | false | <!-- DATEN FEHLEN --> |
| Austrieb und Wachstum | <!-- DATEN FEHLEN: nicht belegt (Austrieb Nadelgehölze ab Mai) --> | 2 | false | false | <!-- DATEN FEHLEN --> |
| Zapfenreife | <!-- DATEN FEHLEN --> | 3 | false | false | <!-- DATEN FEHLEN --> |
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
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nur eine Quelle, im Anwuchsjahr 1–3 mal pro Woche durchdringend --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

<!-- DATEN FEHLEN: keine artspezifischen NPK-, EC- oder ppm-Zielwerte belegt -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| Mehrnährstoffdünger mit Magnesium | <!-- DATEN FEHLEN: keine Marke belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nur eine Quelle, LWG Bayern nennt 25 g je laufendem Meter als einmalige Gabe --> | Frühjahr im 2. und 3. Jahr nach der Pflanzung (LWG Bayern) | junge Hecken |
| Kompost | eigen | organisch | <!-- DATEN FEHLEN: nur eine Quelle, LWG Bayern: 1 L je laufendem Meter auf beiden Seiten reicht aus --> | zu Beginn der Wachstumszeit in den Folgejahren (LWG Bayern) | ältere Hecken |

### 3.2 Düngungsplan

| Monat | Phase | Produkt | Menge | Hinweise |
|-------|-------|---------|-------|----------|
| <!-- DATEN FEHLEN: kein Monat belegt, LWG Bayern nennt das Frühjahr --> | Austrieb | siehe 3.1 | siehe 3.1 | nur nach Bedarf; die Hessische Gartenakademie rät zur Bodenprobe |

### 3.3 Besondere Hinweise zur Düngung

Sparsam düngen, starkes Düngen trägt zur Versalzung bei (LWG Bayern). Bedarfsgerecht nach einer Bodenprobe düngen (Hessische Gartenakademie). Die beiden Mengen in 3.1 stammen aus einer Quelle und sind keine Empfehlung der App.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | <!-- DATEN FEHLEN: kein passender belegter Stil für Freilandgehölze --> | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | etabliert: nur bei längerer Trockenheit <!-- DATEN FEHLEN: kein Intervall belegt --> | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.winter_watering_multiplier` |
| Gießmethode | <!-- DATEN FEHLEN: nur eine Quelle, LWG Bayern: durchdringend wässern --> | `care_profiles.watering_method` |
| Wasserqualität-Hinweis | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.water_quality_hint` |
| Düngeintervall (Tage) | <!-- DATEN FEHLEN: kein Intervall belegt --> | `care_profiles.fertilizing_interval_days` |
| Dünge-Aktivmonate | <!-- DATEN FEHLEN: kein Monat belegt, LWG Bayern nennt das Frühjahr --> | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | 0 (Freilandpflanze) | `care_profiles.repotting_interval_months` |
| Schädlingskontroll-Intervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Wintergießen | In langen trockenen, sonnigen, frostfreien Perioden wässern | hoch |
| Frühjahr | Düngung prüfen | Nur nach Bedarf, siehe 3.1 bis 3.3 | niedrig |
| Jun–Jul | Formschnitt | Nur im Grünen, nicht bei Sonne | hoch |
| Sep–Nov | Pflanzung | Neue Hecken setzen | mittel |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | <!-- DATEN FEHLEN: keine nötig belegt --> | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nur eine Quelle, LWG Bayern: bei Trockenheit an frostfreien Tagen gießen --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Thuja-Miniermotte | <!-- DATEN FEHLEN: Art nicht belegt --> | Fraßgänge in Triebspitzen, Braunfärbung; Eiablage Juli | shoot | Wachstum | medium |
| Thuja-Borkenkäfer | <!-- DATEN FEHLEN: Art nicht belegt --> | Absterbende Zweige, kleine Schwellungen am Ansatz; v. a. nach Dürre | shoot, stem | Sommer | difficult |
| Thuja-Prachtkäfer | <!-- DATEN FEHLEN: Art nicht belegt --> | <!-- DATEN FEHLEN --> | stem | <!-- DATEN FEHLEN --> | difficult |
| Spinnmilben, Schildläuse | <!-- DATEN FEHLEN: Art nicht belegt --> | <!-- DATEN FEHLEN --> | leaf, shoot | Wachstum | medium |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Kabatina-Triebsterben (Kabatina thujae) | fungal | Braune Triebe, kleine schwarze Sporenlager | Schwächung, Staunässe | <!-- DATEN FEHLEN --> | Wachstum |
| Phytophthora | oomycete | <!-- DATEN FEHLEN --> | Staunässe | <!-- DATEN FEHLEN --> | ganzjährig |
| Hallimasch | fungal | <!-- DATEN FEHLEN --> | Schwächung | <!-- DATEN FEHLEN --> | ganzjährig |
| Frosttrocknis / Trockenschaden | physiological | Braune Triebe, oft erst Monate später | Trockenheit, gefrorener Boden mit Sonne | — | Winter, Sommer |

### 5.3 Nützlinge (Biologische Bekämpfung)

<!-- DATEN FEHLEN: nicht belegt -->

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Befallene Triebe entfernen | cultural | — | Ausschneiden, in die Biotonne | 0 | Miniermotte, Borkenkäfer, Kabatina |
| Gleichmäßig wässern, Staunässe vermeiden | cultural | — | Mulchen, Boden lockern | 0 | Trockenschäden, Pilze |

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

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Thuja occidentalis |
|-----|-------------------|-------------|--------------------------------------|
| Europäische Eibe | Taxus baccata | Immergrüne Nadelholzhecke | Treibt aus altem Holz aus, schattenverträglich; stärker giftig |
| Hainbuche | Carpinus betulus | Heckenpflanze | Schnittverträglicher |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Thuja occidentalis,"Abendländischer Lebensbaum;Lebensbaum;American Arborvitae",Cupressaceae,Thuja,perennial,,tree,,,,"Östliches Nordamerika",,,,1500,,,no,,false,false,,false,very_hardy,
```

---

## Quellenverzeichnis

Gelesen (Seitenabruf):

1. [LWG Bayern — Thuja, Lebensbaum](https://www.lwg.bayern.de/gartenakademie/gartendokumente/infoschriften/081355/index.php) — Schnitt, Boden, Düngung, Krankheiten
2. [Hessische Gartenakademie — Lebensbaum-Hecken](https://llh.hessen.de/bildung/hessische-gartenakademie/freizeit-garten/ziergarten-balkon/lebensbaum-hecken/) — altes Holz, Abstand, Schäden
3. [RHS — Hedge renovation](https://www.rhs.org.uk/plants/types/hedges/renovation) — Nadelgehölze und altes Holz
4. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-guide) — Aufbauschnitt, später Schnitt
5. [Penn State Extension — Pruning needled evergreens](https://extension.psu.edu/pruning-needled-evergreens) — altes Holz
6. [Gartenakademie RLP — Schnitt von Hecken](https://www.gartenakademie.rlp.de/Gartenakademie/Tipp-des-Monats/SchnittvonHeckenaberwie) — Schnittmonate
7. [RHS — Thuja occidentalis 'Smaragd'](https://www.rhs.org.uk/plants/75683/thuja-occidentalis-smaragd/details) — H7, Größe, Giftigkeit
8. [NC State Extension — Thuja occidentalis](https://plants.ces.ncsu.edu/plants/thuja-occidentalis/) — Zonen, Größe, pH, Licht
9. [GIZ Bonn — Lebensbaum](https://gizbonn.de/giftzentrale-bonn/pflanzen/lebensbaum) — Giftigkeit
10. [BfR-Giftgarten — Lebensbaum](https://www.bfr.bund.de/bfr-giftgarten/lebensbaum/) — Giftigkeit, Tiere, Blüte
11. [Gesundheit.gv.at — Vergiftung: Pflanzen](https://www.gesundheit.gv.at/krankheiten/vergiftungsinformation/vergiftung-pflanzen.html) — Einstufung
12. [Vetmeduni Wien — Folder „Giftige Gartenpflanzen für Tiere“ (PDF)](https://www.vetmeduni.ac.at/fileadmin/v/tierernaehrung/Folder_Giftpflanzen_VetmeduniVienna.pdf) — empfindlich: Pferd, Rind; Hund und Katze nicht genannt
13. [VetPharm Zürich — Thuja occidentalis](https://www.vetpharm.uzh.ch/GIFTDB/PFLANZEN/0040_bot.htm) — „sehr stark giftig +++“, alle Pflanzenteile

Nur als Suchausschnitt gesehen: [Missouri Botanical Garden](https://missouribotanicalgarden.org/PlantFinder/PlantFinderDetails.aspx?kempercode=c246) (Heimat, Zonen 2–7, Höhe 6–12 m).

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- Frostempfindlichkeit: very_hardy (Quellen 7, 8)
- Heimat: Östliches Nordamerika (Quellen 2, 8)
- Rückschnitt-Monate: 6, 7 (Quellen 1, 6)
- Wuchshöhe (cm): 1200–1800 (Wildform; Sorte 'Smaragd' 150–250) (Quellen 8, 10)
- Schatten-/Sonnentoleranz: partial_shade (Quellen 2, 8)
- Lichtanspruch (Standort): full_sun (Quellen 7, 8)
