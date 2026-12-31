# Hainbuche — Carpinus betulus

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-hedges-and-seeds.md`), nicht durch eine Fachperson
> **Quellen:** RHS (Artseite, Hecken-Ratgeber), LWF Bayern (Türk), NC State Extension, Umweltamt Wiesbaden, PFAF (vollständige Liste am Ende)
> **Schwerpunkt:** Hausgarten, Schnitthecke und Baum. Rechtliche Vorgaben zum Schnitt stehen nicht hier, sondern in `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Carpinus betulus | `species.scientific_name` |
| Volksnamen (DE/EN) | Hainbuche, Weißbuche, Hagebuche; Common Hornbeam | `species.common_names` |
| Familie | Betulaceae | `species.family` → `botanical_families.name` |
| Gattung | Carpinus | `species.genus` |
| Ordnung | Fagales | `botanical_families.order` |
| Wuchsform | tree (als Hecke geschnitten) | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: typische Lebensdauer nicht belegt; Höchstalter 120–150 --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | 5a–7b (PFAF 5–7; NC State nennt weiter 4–8) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H7 (höchste RHS-Stufe); Spätfrostgefährdung gering, deutlich geringer als bei der Rotbuche | `species.hardiness_detail` |
| Heimat | Europa (Südengland und Südschweden bis Italien und Nordgriechenland, östlich bis Westrussland) | `species.native_habitat` |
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
| Blütemonate | 4, 5 (unscheinbare Kätzchen) | `species.bloom_months` |

**Hinweis:** Die Fruchtstände (hopfenähnlich, bis 8 cm) erscheinen im Herbst am ungeschnittenen Baum.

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

**Hinweis:** PFAF führt „keine bekannten Gefahren". RHS und NC State machen keine Angabe. Eine einzelne Quelle ist keine Entwarnung, daher `unknown`.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 7, 8 (Formschnitt Hecke) | `species.pruning_months` |

**Formschnitt (nur der Zuwachs)**
- Hecke: einmal jährlich im Hoch- bis Spätsommer (Juli–August, RHS).
- Kein Schnitt im zeitigen Frühjahr: Die Hainbuche blutet dann. Die RHS nennt für die Art Spätsommer bis Hochwinter. Der Wiesbadener Leitfaden nennt das zeitige Frühjahr nur für Hecken allgemein.
- Hecke nach oben schmaler schneiden, damit die unteren Zweige Licht erhalten. Nicht bei praller Sonne schneiden.

**Aufbauschnitt**
- Hecke: im Winter direkt nach der Pflanzung und im folgenden Winter (Hochwinter, Dezember–Januar, frostfrei; später im Winter blutet die Art). Leittriebe und Seitentriebe um etwa ein Drittel oberhalb bzw. hinter einer Knospe einkürzen (RHS).
- Baum: RHS führt die Art in Schnittgruppe 1 (wenig Schnitt nötig). Konkurrenzgabeln früh entfernen (Gartenakademie, allgemein). Artspezifische Monate für den Kronenaufbau: nicht belegt.

**Verjüngungsschnitt und auf den Stock setzen**
- Verträglichkeit: sehr gut. Stockausschlagvermögen „sehr hoch" (LWF); RHS bestätigt gute Erholung nach Verjüngung; historisch Niederwaldart (LWF, PFAF).
- Zeitraum: Winterruhe, RHS „Hochwinter" (Dezember–Januar). Der Wiesbadener Leitfaden nennt für Hecken allgemein Oktober bis Ende Februar, frostfrei; wegen des Saftflusses ist der Februar für die Hainbuche die schlechtere Wahl (RHS, Bleeding).
- Je Schnitt höchstens etwa 50 % in Höhe und Breite. Starke Eingriffe über 2–3 Jahre staffeln: Jahr 1 eine Flanke, Jahr 2 die andere, Jahr 3 die Höhe (RHS).
- Auf den Stock setzen: verträglich; artspezifische Schnitthöhe und Intervall nicht belegt.

**Vermeiden**
- Schnitt bei Frost.
- Beide Flanken und die Höhe im selben Jahr radikal kappen.
- Aststummel stehen lassen oder den Astring verletzen (Gartenakademie).
- Schnitt ohne vorherige Kontrolle auf brütende Vögel. Zu Schonzeiten siehe `care_hints.yaml`.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 2000–2500 (max. 3000) als Baum; Hecke nach Schnitt | `species.mature_height_cm` |
| Wuchsbreite (cm) | 900–1200 (NC State); über 800 (RHS) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45 in der Heckenreihe --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Freiland: fruchtbar, durchlässig; Kalk, Ton, Lehm, Sand (RHS); verträgt schwere Tonböden | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | moderate | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | nicht belegt <!-- DATEN FEHLEN: PFAF nur qualitativ, schwach sauer bis alkalisch, nicht sehr sauer --> | `species.soil_ph_preference` |

**Hinweis:** Verträgt kurze Überschwemmungen und wechselfeuchte Böden besser als die Rotbuche, ist aber nicht stark überflutungstolerant (LWF). Auf Frost- und Schwerbodenlagen empfiehlt die RHS sie statt der Rotbuche.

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
| Quelle Lichtbedarf | RHS Artseite; LWF Türk (Lichtbedürfnis „mittel") | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Frühjahrsaustrieb | <!-- DATEN FEHLEN: nicht belegt --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Blüte | <!-- DATEN FEHLEN: nicht belegt (April–Mai) --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Vegetatives Wachstum | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtreife | <!-- DATEN FEHLEN: nicht belegt --> | 4 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 5 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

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
| März–Juni | Austrieb/Wachstum | Kompost oder Hornspäne | <!-- DATEN FEHLEN: nicht belegt --> | nur bei Bedarf, ein- bis zweimal jährlich |

### 3.3 Besondere Hinweise zur Düngung

Hecken brauchen meist keine Düngung; eine Mulchschicht aus Laub hilft (Umweltamt Wiesbaden). Nach einem Verjüngungsschnitt nur düngen, wenn der Austrieb schwach ist (RHS).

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
| Dez–Jan | Aufbau-/Verjüngungsschnitt | Frostfrei, siehe 1.5 | mittel |
| Mär–Apr | Mulchen, ggf. düngen | Junge Hecke von Konkurrenzkraut freihalten | niedrig |
| Jul–Aug | Formschnitt | Nur Zuwachs, vorher Nestkontrolle | hoch |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | — | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

Das Laub bleibt an der Schnitthecke trocken bis zum Frühjahr hängen.

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Schmetterlingsraupen | Lepidoptera (mehrere Arten) | Blattfraß | leaf | vegetative | <!-- DATEN FEHLEN: nicht belegt --> |
| Grauhörnchen (NC State, v. a. Nordamerika/England) | Sciurus carolinensis | Rindenschäden | stem | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> |

NC State nennt keine ernsten Schädlings- oder Krankheitsprobleme. LWF: in Bayern bislang keine Waldschutzrisiken.

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Blattflecken | fungal | Flecken auf den Blättern | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |

### 5.3 Nützlinge (Biologische Bekämpfung)

| Nützling | Ziel-Schädling | Ausbringrate (/m²) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Dulden, Nützlinge schonen | cultural | — | Spritzen ist in heimischen Hecken in der Regel unnötig (Wiesbaden) | 0 | Raupen |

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
| Rotbuche | Fagus sylvatica | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |
| Feldahorn | Acer campestre | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |
| Liguster | Ligustrum vulgare | <!-- DATEN FEHLEN: nicht belegt --> | Gemischte Schnitthecke (Wiesbaden) | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Carpinus betulus |
|-----|-------------------|-------------|--------------------------------------|
| Rotbuche | Fagus sylvatica | Heckengehölz mit Winterlaub | Schattentoleranter, langlebiger |
| Feldahorn | Acer campestre | Heimisches Heckengehölz | Gelbe Herbstfärbung |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Carpinus betulus,"Hainbuche;Weißbuche;Common Hornbeam",Betulaceae,Carpinus,perennial,,tree,,"5a;5b;6a;6b;7a;7b",,"Europa",,,,2500,900,,no,,false,false,,false,hardy,"4;5"
```

---

## Quellenverzeichnis

1. [RHS — Carpinus betulus](https://www.rhs.org.uk/plants/3136/carpinus-betulus/details) — H7, Größe, Boden, Licht, Schnittgruppe
2. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-hedges) — Aufbau- und Formschnitt
3. [RHS — Hedge renovation](https://www.rhs.org.uk/plants/types/hedges/renovation) — Verjüngung
4. [RHS — Hedges: choosing](https://www.rhs.org.uk/plants/types/hedges/choosing) — Pflanzabstand
5. [LWF Bayern — Türk: Die Hainbuche in der Vegetation](https://www.lwf.bayern.de/mam/cms04/boden-klima/dateien/w12_die_hainbuche_in_mitteleuropa_und_bayern.pdf) — Höhe, Alter, Stockausschlag, Spätfrost, Boden
6. [LWG/AWG Bayern — Herkunftsempfehlung Hainbuche](https://lwg.bayern.de/mam/cms02/asp/dateien/huv_carpinus_betulus_3.pdf) — Verbreitung
7. [NC State Extension — Carpinus betulus](https://plants.ces.ncsu.edu/plants/carpinus-betulus/) — USDA-Zonen, Blüte, Schädlinge
8. [PFAF — Carpinus betulus](https://pfaf.org/user/Plant.aspx?LatinName=Carpinus+betulus) — Blüte, Boden, Gefahrenangabe
9. [Umweltamt Wiesbaden — Lebensraum Gartenhecke (PDF)](https://kommbio.de/wp-content/uploads/2023/07/lebensraum-gartenhecke.pdf) — Heckenpflege, Pflanzzeit
10. [Gartenakademie RLP — Grundkurs Schnitt](https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf) — allgemeine Schnitttechnik
11. [RHS — Bleeding from pruning cuts](https://www.rhs.org.uk/pruning/bleeding-from-cuts) — Saftfluss, Schnittzeit
12. [Gartenakademie RLP — Schnitt von Hecken](https://www.gartenakademie.rlp.de/Gartenakademie/Tipp-des-Monats/SchnittvonHeckenaberwie) — Schnitttermin August für Laub abwerfende Hecken (nicht artspezifisch)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 5a–7b (PFAF 5–7; NC State nennt weiter 4–8) (Quellen 7, 8)
- Blütemonate: 4, 5 (unscheinbare Kätzchen) (Quellen 7, 8)
- Rückschnitt-Monate: 7, 8 (Formschnitt Hecke) (Quellen 2, 12)
- Wuchshöhe (cm): 2000–2500 (max. 3000) als Baum; Hecke nach Schnitt (Quellen 5, 8)
- Wuchsbreite (cm): 900–1200 (NC State); über 800 (RHS) (Quellen 1, 7)
- Schatten-/Sonnentoleranz: partial_shade (Quellen 1, 5)
- Staunässe-Toleranz: moderate (Quellen 5, 7)
