# Rotbuche — Fagus sylvatica

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-hedges-and-seeds.md`), nicht durch eine Fachperson
> **Quellen:** LWF Bayern (Aas, Türk), RHS, NC State Extension, PFAF, Umweltamt Wiesbaden (vollständige Liste am Ende)
> **Schwerpunkt:** Hausgarten, Schnitthecke und Baum. Rechtliche Vorgaben zum Schnitt stehen nicht hier, sondern in `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Fagus sylvatica | `species.scientific_name` |
| Volksnamen (DE/EN) | Rotbuche; European Beech, Common Beech | `species.common_names` |
| Familie | Fagaceae | `species.family` → `botanical_families.name` |
| Gattung | Fagus | `species.genus` |
| Ordnung | Fagales | `botanical_families.order` |
| Wuchsform | tree (als Hecke geschnitten) | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (unregelmäßige Mastjahre) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: typische Lebensdauer nicht belegt; Höchstalter 250–300 (max. 500) --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | nicht belegt <!-- DATEN FEHLEN: belegt ist nur die Samenruhe der Bucheckern --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | 4a–7b (NC State; PFAF 4–7) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H6 (etwa -20 bis -15 °C); junge Blätter und Jungpflanzen spätfrostempfindlich | `species.hardiness_detail` |
| Heimat | West- und Mitteleuropa; im Süden Gebirgsbaum | `species.native_habitat` |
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

**Hinweis:** Bäume blühen erst spät (je nach Quelle ab 30–80 Jahren, im Bestand mit 40–50). Bucheckern reifen im Herbst (PFAF: September–Oktober).

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

**Hinweis:** Bucheckern haben eine Samenruhe, die über den Winter abgebaut wird (LWF). Im Hausgarten wird Baumschulware gepflanzt.

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown <!-- DATEN FEHLEN: keine Quelle nennt Katzen ausdrücklich --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true (rohe Bucheckern in größerer Menge) | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | rohe Samen (Bucheckern) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | <!-- DATEN FEHLEN: nur eine Quelle, LWF nennt Fagin, Alkaloide, Oxalsäure und Saponine --> | `species.toxicity.toxic_compounds` |
| Schweregrad | mild (Mensch und Hund; für Pferde gefährlich, siehe Hinweis) | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

**Hinweis:** Rohe oder unreife Bucheckern können in größerer Menge bei Menschen und Hunden Erbrechen, Durchfall und Bauchschmerzen auslösen (NC State, LWF, RHS). Für Pferde und Rinder ist das Risiko deutlich höher (Pet Poison Helpline): Bucheckern nicht verfüttern und fruchtende Buchen an Weiden sichern. Erhitzte Bucheckern sind essbar (NC State). Junge Schnitthecken fruchten kaum.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 8 (Formschnitt Hecke) | `species.pruning_months` |

**Formschnitt (nur der Zuwachs)**
- Hecke: einmal jährlich im Spätsommer, ab dem dritten Jahr die Flanken in der zweiten Augustwoche; die Spitze erst kappen, wenn die Zielhöhe erreicht ist (RHS).
- Der Augustschnitt lässt das Laub über den Winter an der Hecke.
- Versäumt: im folgenden Frühjahr nachholen, nach Nestkontrolle (RHS).

**Aufbauschnitt**
- Gut verzweigte Jungpflanzen brauchen keinen Schnitt. Sparrige Pflanzen: Leittrieb und lange Triebe um bis zu ein Drittel einkürzen (RHS).
- Zeitpunkt: im Winter oder direkt nach der Pflanzung, im zweiten Jahr wiederholen. Ab dem dritten Jahr folgt der Formschnitt im August (RHS Buchenratgeber und Heckentabelle).
- Baum: Schnittgruppe 1 (wenig Schnitt). Untere Seitenäste behalten, bis die Krone ausgebildet ist; das schützt den Stamm vor Sonnenbrand und begrenzt Mehrfachleittriebe. Ziel-Stammhöhe 2,4–3 m (RHS).

**Verjüngungsschnitt und auf den Stock setzen**
- Verjüngung der Hecke: verträglich laut RHS. Zeitraum Februar bzw. Hochwinter (Dezember–Februar), nicht bei starkem Frost.
- Bis etwa 50 % in Höhe und Breite; stärkere Reduktion auf mindestens zwei Jahre verteilen. Bei schwachem Austrieb den zweiten Schnitt um zwölf Monate verschieben (RHS).
- **Auf den Stock setzen: nicht empfohlen.** Die Rotbuche treibt nur mäßig aus dem Stock aus (LWF Aas); PFAF stuft sie als sehr unverträglich ein. Laut LWF Türk ist das Ausschlagvermögen nur im klimatischen Optimum besser als an anderen Standorten.

**Vermeiden**
- Auf den Stock setzen oder radikaler Rückschnitt in einem Zug.
- Schnitt bei starkem Frost.
- Freistellen der Rinde durch plötzliches Aufasten (Sonnenbrandgefahr).
- Schnitt ohne vorherige Kontrolle auf brütende Vögel. Zu Schonzeiten siehe `care_hints.yaml`.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 2500–4000 (max. 4500) als Baum; Hecke 90–240 (RHS) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 1000–1500 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 in der Heckenreihe --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Freiland: tiefgründig, frisch, gut durchlässig, auch kalkhaltig; keine nassen oder stark verdichteten Böden | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | nicht belegt <!-- DATEN FEHLEN: nur qualitativ, stark sauer bis kalkreich --> | `species.soil_ph_preference` |

**Hinweis:** Empfindlich gegen Staunässe, Trockenheit (unter 500–600 mm Jahresniederschlag) und Spätfrost. Auf schweren, nassen Böden oder in Frostmulden ist die Hainbuche die bessere Wahl (RHS).

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 in der Heckenreihe --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (einreihig) | `species.row_spacing_cm` |
| Quelle Abstände | RHS Buchenratgeber und „Hedges: choosing"; abweichend Wiesbaden: 4–5 Pflanzen je Meter für Schnitthecken allgemein | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | nicht belegt <!-- DATEN FEHLEN: RHS nennt Sonne oder Halbschatten ohne Vorzug --> | `species.light_requirement` |
| Schattentoleranz | shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | LWF Aas („hohe Schattentoleranz") | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Frühjahrsaustrieb | etwa 28 (Streckung der Langtriebe) | 1 | false | false | low (Spätfrost) |
| Blüte | <!-- DATEN FEHLEN: nicht belegt (April–Mai) --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Vegetatives Wachstum | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtreife | <!-- DATEN FEHLEN: nicht belegt --> | 4 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 5 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

Die Vegetationszeit muss mindestens etwa 140 Tage betragen (LWF).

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
| Blüte | — | — | — | — | — | — | — | — | — | — | — |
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

Hecken brauchen meist keine Düngung (Wiesbaden). Nach einem Verjüngungsschnitt nur düngen, wenn der Austrieb schwach ist (RHS, Hedge renovation). Der RHS-Buchenratgeber empfiehlt danach stets Dünger auf beiden Seiten; dieser Steckbrief folgt der sparsameren Angabe.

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

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Okt–Nov | Pflanzung | Beste Pflanzzeit; möglich bis April bei frostfreiem Boden | mittel |
| Dez–Feb | Verjüngungsschnitt | Nur bei Bedarf, siehe 1.5 | niedrig |
| Apr–Mai | Spätfrost beobachten | Junger Austrieb ist empfindlich | mittel |
| Jun–Aug | Wässern bei Trockenheit | Vor allem Jungpflanzen | hoch |
| Aug | Formschnitt | Zweite Augustwoche, vorher Nestkontrolle | hoch |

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
| Buchenblattlaus (wollige) | <!-- DATEN FEHLEN: nicht belegt --> | Wollige Kolonien; meist geringer Schaden | leaf | vegetative | easy |
| Buchenwollschildlaus (RHS: beech bark scale) | <!-- DATEN FEHLEN: nicht belegt --> | Beläge auf der Rinde | stem | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Kaninchen, Wild | — | Rindenfraß an Jungpflanzen | stem | Winter | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Kernfäule | fungal (Ganoderma) | Geschwächte Altbäume, Bruchgefahr | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | Altbaum |
| Hallimasch | fungal | Absterben | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |
| Echter Mehltau | fungal | Weißer Belag | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |

NC State nennt außerdem Rindenkrebs und die Buchenrindenkrankheit.

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Dulden | cultural | — | Blattlausschaden meist gering (RHS) | 0 | Buchenblattlaus |
| Verbissschutz | cultural | — | Jungpflanzen schützen | 0 | Kaninchen, Wild |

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
| Feldahorn | Acer campestre | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |
| Liguster | Ligustrum vulgare | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Fagus sylvatica |
|-----|-------------------|-------------|--------------------------------------|
| Hainbuche | Carpinus betulus | Heckengehölz mit Winterlaub | Verträgt schwere Böden, Spätfrost und starken Rückschnitt besser |
| Feldahorn | Acer campestre | Heimisches Heckengehölz | Starker Stockausschlag |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Fagus sylvatica,"Rotbuche;European Beech",Fagaceae,Fagus,perennial,,tree,,"4a;4b;5a;5b;6a;6b;7a;7b",,"West- und Mitteleuropa",,,,3500,1500,,no,,false,false,,false,hardy,"4;5"
```

---

## Quellenverzeichnis

1. [LWF Wissen 86 — Aas: Die Rotbuche](https://lwf.bayern.de/mam/cms04/waldbau-bergwald/dateien/lwf_wissen_86_aas.pdf) — Wuchs, Standort, Schatten, Inhaltsstoffe, Stockausschlag
2. [LWF Bayern — Türk: Hainbuche, Vergleichstabelle zur Rotbuche](https://www.lwf.bayern.de/mam/cms04/boden-klima/dateien/w12_die_hainbuche_in_mitteleuropa_und_bayern.pdf) — Höhe, Alter, Spätfrost
3. [RHS — How to grow beech](https://www.rhs.org.uk/plants/beech/growing-guide) — Schnitt, Boden, Abstand, Probleme
4. [RHS — Fagus sylvatica](https://www.rhs.org.uk/plants/7127/fagus-sylvatica/details) — H6, Größe, Giftigkeit Hund
5. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-hedges) — Aufbau- und Formschnitt
6. [RHS — Hedge renovation](https://www.rhs.org.uk/plants/types/hedges/renovation) — Verjüngung
7. [RHS — Hedges: choosing](https://www.rhs.org.uk/plants/types/hedges/choosing) — Pflanzabstand
8. [NC State Extension — Fagus sylvatica](https://plants.ces.ncsu.edu/plants/fagus-sylvatica/) — Zonen, Blüte, Giftigkeit, Krankheiten
9. [PFAF — Fagus sylvatica](https://pfaf.org/user/Plant.aspx?LatinName=Fagus+sylvatica) — Zonen, Blüte, Stockausschlag
10. [Pet Poison Helpline — Beech Trees](https://www.petpoisonhelpline.com/poison/beech-trees/) — Tiertoxizität
11. [Umweltamt Wiesbaden — Lebensraum Gartenhecke (PDF)](https://kommbio.de/wp-content/uploads/2023/07/lebensraum-gartenhecke.pdf) — Heckenpflege, Pflanzzeit
12. [Gartenakademie RLP — Schnitt von Hecken](https://www.gartenakademie.rlp.de/Gartenakademie/Tipp-des-Monats/SchnittvonHeckenaberwie) — Schnitttermin August für Laub abwerfende Hecken (nicht artspezifisch)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 4a–7b (NC State; PFAF 4–7) (Quellen 8, 9)
- Blütemonate: 4, 5 (Quellen 8, 9)
- Schweregrad: mild (Mensch und Hund; für Pferde gefährlich, siehe Hinweis) (Quellen 8, 10)
- Rückschnitt-Monate: 8 (Formschnitt Hecke) (Quellen 3, 12)
- Wuchshöhe (cm): 2500–4000 (max. 4500) als Baum; Hecke 90–240 (RHS) (Quellen 1, 9)
- Wuchsbreite (cm): 1000–1500 (Quellen 8, 9)
- Schatten-/Sonnentoleranz: shade (Quellen 1, 9)
