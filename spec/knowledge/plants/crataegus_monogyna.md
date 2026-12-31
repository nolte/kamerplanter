# Eingriffeliger Weißdorn — Crataegus monogyna

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** RHS, BUND Schleswig-Holstein, LfULG Sachsen, JKI, Woodland Trust, Giftnotruf Berlin, NaturaDB (vollständig im Quellenverzeichnis)
> **Rechtliches:** Dieser Steckbrief trifft keine rechtlichen Aussagen. Hinweise zu Schnitt- und Schutzzeiten siehe `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Crataegus monogyna | `species.scientific_name` |
| Volksnamen (DE/EN) | Eingriffeliger Weißdorn, Hagedorn [2]; Common Hawthorn [3] | `species.common_names` |
| Familie | Rosaceae [2] | `species.family` → `botanical_families.name` |
| Gattung | Crataegus | `species.genus` |
| Ordnung | Rosales | `botanical_families.order` |
| Wuchsform | shrub (Mittel- bis Großstrauch, auch kleiner Baum [2]) | `species.growth_habit` |
| Pflanzentyp | `shrub` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nur eine Quelle, NaturaDB: Tiefwurzler --> | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | <!-- DATEN FEHLEN: nur eine Quelle, NaturaDB nennt ab Zone 5 --> | `species.hardiness_zones` |
| Frostempfindlichkeit | very_hardy [3][4] | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H7 [3]; bis -28 °C [4] | `species.hardiness_detail` |
| Heimat | Europa bis Westasien, Nordafrika; Wälder, Waldränder, Hecken [2][4] | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | nicht belegt <!-- DATEN FEHLEN --> (BUND: stickstoffarmer Boden [2]) | `species.nutrient_demand_level` |
| Gründüngung geeignet | false (Gehölz) | `species.green_manure_suitable` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nur eine Quelle und kein typischer Wert, BUND: einzelne Exemplare bis 500 --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt (sommergrün) --> | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | <!-- DATEN FEHLEN: nur eine Quelle, RHS: Saatgut im Spätsommer sammeln und säen; Keimung unregelmäßig, oft erst nach dem zweiten Winter --> | `species.direct_sow_months` |
| Erntemonate | 9, 10 (Früchte [2][4], Wildobst) | `species.harvest_months` |
| Blütemonate | 5, 6 [2][3][6] | `species.bloom_months` |

**Blühholz:** Blüten und Früchte entwickeln sich am mehrjährigen Holz [2]; Blütenknospen bilden sich an mindestens einjährigem, ausgereiftem Holz [7]. Jährlich streng geschnittene Hecken blühen kaum [7]; längere Schnittintervalle verbessern die Blüte [1].

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed [1][4]; Sorten werden auf Sämlingsunterlagen veredelt [1]. Stecklinge sind sehr schwierig [1] | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nur eine Quelle, RHS: unregelmäßige Keimung, Stratifikation über Winter --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | unknown (RHS: Früchte nicht an Haustiere [3]; ASPCA "non-toxic" nur für die verwandte Art C. douglasii [8]) <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | unknown (wie oben) <!-- DATEN FEHLEN --> | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | unknown: Fruchtfleisch ungiftig [9][2], Kerne laut RHS toxinhaltig [3], rohe Früchte können leichte Magenbeschwerden machen [6] | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | unknown <!-- DATEN FEHLEN: nur eine Quelle, RHS: Samen enthalten Giftstoffe --> | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | <!-- DATEN FEHLEN: nicht belegt --> | `species.toxicity.toxic_compounds` |
| Schweregrad | unknown <!-- DATEN FEHLEN --> | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN --> | `species.allergen_info.pollen_allergen` |

**Verletzungsgefahr:** Der Strauch ist dornig [2][6]. Beim Schnitt Handschuhe und Augenschutz tragen.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | winter_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 1, 2 | `species.pruning_months` |

#### Schnittart

| Nutzung | Schnitt |
|---------|---------|
| Freiwachsender Strauch oder Baum | kaum schneiden; tote, gebrochene, kranke und kreuzende Äste entfernen [1][7] |
| Freiwachsende Hecke (mit Blüte und Frucht) | einmal jährlich oder alle zwei Jahre [1]; für gute Blüte eher alle drei bis vier Jahre strukturell schneiden [7] |
| Formhecke | zweimal oder öfter [1]; kostet Blüte und Früchte [2][7] |

#### Monate für Mitteleuropa

| Maßnahme | Zeitpunkt |
|----------|-----------|
| Aufbau-, Auslichtungs- und Baumschnitt | Mittwinter, Januar/Februar [1]; später Winter [7] |
| Formhecke | spätes Frühjahr bis Sommer, letzter Schnitt Frühherbst [1]; alternativ nach der Blüte oder im Herbst [3] |

Die Quellen stammen aus Großbritannien und Irland. Welche Termine hier genutzt werden dürfen, regelt nicht dieser Steckbrief (siehe `care_hints.yaml`).

#### Verjüngung

- Verträgt auch einen vollständigen Rückschnitt [2].
- Überalterte Hecken im Mittwinter zurücknehmen; wird mehr als die Hälfte von Höhe und Breite entfernt, auf zwei bis drei Jahre verteilen [1].
- Traditionelle Alternative: Heckenlegen (Stämme an der Basis anschneiden, umlegen, fixieren) [1].

#### Zu vermeidende Zeiten

- Brut- und Nistzeit: Die RHS rät, zwischen März und August nicht zu schneiden [1]; der Strauch ist ein wertvolles Nistgehölz [2]. Verbindliche Zeiträume: siehe `care_hints.yaml`.
- Während der Blüte, wenn Blüten und Früchte erhalten bleiben sollen [2][7].
- Feuchtwarme Witterung: Feuerbrand-Bakterien treten dann als Schleim aus [10][11]; die Verschleppung über Schnittwerkzeug ist ein Verbreitungsweg [11]. Das Meiden solcher Tage ist eine eigene Ableitung.
- Bei Frost unter -6 °C (allgemeine Regel) [12].

#### Schnitthygiene (Feuerbrand)

Werkzeug desinfizieren: 15–30 Sekunden in 70-prozentigen Alkohol tauchen oder abflammen [10]. Verdächtige Pflanzen nicht auf eigene Faust schneiden, zuerst den zuständigen Pflanzenschutzdienst einschalten [11].

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: keine Quelle; Wildgehölz, laut NaturaDB tiefwurzelnd --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | — | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | — | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 300–1000 [2][3][4]; bis 1500 [6]; als Hecke bis 300, gut auf 140–250 zu halten [1] | `species.mature_height_cm` |
| Wuchsbreite (cm) | <!-- DATEN FEHLEN: Quellen widersprechen sich: NaturaDB 100–300, RHS 400–800 --> | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 für Hecken --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: keine Quelle --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | — (Freiland: fast jeder Boden außer sehr sauer [2], keine Staunässe [1][3]) | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | <!-- DATEN FEHLEN: nur eine Quelle, RHS: nasse Böden gehen, Staunässe nicht --> | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | neutral bis alkalisch bevorzugt [2][4], verträgt auch sauer [3]; Zahlenspanne nicht belegt <!-- DATEN FEHLEN --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 für Hecken --> | `species.spacing_cm` |
| Reihenabstand (cm) | <!-- DATEN FEHLEN: nicht belegt (zweireihig möglich [1]) --> | `species.row_spacing_cm` |
| Quelle Abstände | [RHS, How to grow hawthorn](https://www.rhs.org.uk/plants/hawthorn/growing-guide) (gilt für Heckenpflanzung) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: Quellen nennen Sonne bis Halbschatten ohne klare Bevorzugung --> | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | RHS [1][3], BUND [2], NaturaDB [4] | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte (Mai–Juni) | <!-- DATEN FEHLEN: nicht belegt --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtentwicklung (Sommer) | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtreife (September–Oktober) | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | true | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 4 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

<!-- DATEN FEHLEN: Phasendauern und Stresstoleranz -->

### 2.2 Phasen-Anforderungsprofile

#### Phase: Fruchtentwicklung (Sommer)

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
| CO₂ (ppm) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.co2_ppm` |
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

<!-- DATEN FEHLEN -->

### 2.3 Nährstoffprofile je Phase

| Phase | NPK-Verhältnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| alle | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | – | – | – | – | – | – | – | – |

<!-- DATEN FEHLEN -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

#### Organisch (Freiland)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet für |
|---------|-------|-----|-------------|--------|-------------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — | — | <!-- DATEN FEHLEN --> |

### 3.2 Düngungsplan

| Zeitpunkt | NPK-Fokus | Produkt | Menge | Hinweis |
|-----------|-----------|---------|-------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | — | <!-- DATEN FEHLEN --> |

### 3.3 Besondere Hinweise zur Düngung

Der Weißdorn ist anspruchslos [2]. Ein Düngeprogramm ist aus den Quellen nicht ableitbar.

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
| Schädlingskontroll-Intervall (Tage) | <!-- DATEN FEHLEN: nicht belegt (Feuerbrand: Kontrolle in der Vegetationsperiode [11]) --> | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Jan–Feb | Auslichten, Verjüngen | Mittwinter [1] | mittel |
| Mai–Okt | Feuerbrand-Kontrolle | Symptome an Blüten und Triebspitzen [11] | hoch |
| Sep–Okt | Früchte ernten | Wildobst [2] | niedrig |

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
| Blattrand-Gallmilbe [1][6] | Eriophyidae | helle, eingerollte Blattränder; kosmetisch [1] | leaf | vegetative | easy |
| Blattläuse [1][6] | Aphidina | meist ohne Bekämpfungsbedarf [1] | leaf, shoot | vegetative | easy |
| Raupen [1] | Lepidoptera | Fraß; meist ohne Bekämpfungsbedarf | leaf | vegetative | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Feuerbrand (Erwinia amylovora) [10][11] | bacterial | braun-schwarze, welke Blüten und Triebe; hakenförmig gekrümmte Triebspitzen; bernsteinfarbener Schleim; "wie verbrannt" | feuchtwarme Witterung; Verbreitung durch Regen, Wind, Insekten, Werkzeug | <!-- DATEN FEHLEN: nicht belegt --> | Blüte, Triebwachstum |
| Blattfleckenpilze [1] | fungal | dunkle Flecken mit grauer Mitte | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Echter Mehltau [1] | fungal | <!-- DATEN FEHLEN: nicht belegt --> | Trockenheit | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Hallimasch [1] | fungal | Kümmern, Absterben | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | alle |

**Feuerbrand im Hausgarten:** Weißdorn ist eine hochanfällige Wirtspflanze und kann Kernobst (Apfel, Birne, Quitte) gefährden [10]. In der Nähe von Obstanlagen, Baumschulen, Kleingartenanlagen und Streuobstwiesen (bis 500 m) rät das LfULG von hochanfälligen Wirtspflanzen ab; größere Hecken besser gemischt als rein aus Weißdorn pflanzen [10]. Symptome sind mit Monilia, Pseudomonas syringae, Fusarium oder Trockenschäden verwechselbar [11].

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Rückschnitt weit ins gesunde Holz oder Rodung, nach Abklärung mit dem Pflanzenschutzdienst [10][11] | cultural | – | Befallsgut vernichten oder geschlossen entsorgen [10] | 0 | Feuerbrand |
| Werkzeugdesinfektion [10] | cultural | Alkohol 70 % | 15–30 s tauchen | 0 | Feuerbrand |
| Befallene Blätter absammeln [1] | cultural | – | bei Bedarf | 0 | Gallmilbe |
| Mulchen und wässern [1] | cultural | – | bei Trockenheit | 0 | Echter Mehltau |

### 5.4 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate/m² | Etablierungszeit |
|----------|--------------------|----------------|-----------------|------------------|
| Vögel und räuberische Insekten (natürliches Vorkommen [1]) | — | Blattläuse, Raupen | — | — |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | Mischhecke mit Nichtwirten senkt das Feuerbrandrisiko [10]; konkrete Partner nicht belegt <!-- DATEN FEHLEN --> | `compatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Crataegus monogyna |
|-----|-------------------|-------------|--------------------------------------|
| Zweigriffeliger Weißdorn | Crataegus laevigata | Gleiche Gattung, häufig Bastarde [2] | Verträgt mehr Schatten [2]; ebenfalls feuerbrandanfällig [10] |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Crataegus monogyna,"Eingriffeliger Weißdorn;Hagedorn;Common Hawthorn",Rosaceae,Crataegus,perennial,,shrub,,,,"Europa bis Westasien, Nordafrika",,,,1000,,,no,,false,false,,false,very_hardy,"5;6"
```

---

## Quellenverzeichnis

1. [RHS: How to grow hawthorn](https://www.rhs.org.uk/plants/hawthorn/growing-guide)
2. [BUND Schleswig-Holstein: Eingriffliger und Zweigriffliger Weißdorn](https://www.bund-sh.de/fileadmin/sh/Internes/Themen-PDFs-LV/Wildstraeucher/weissdorn.pdf)
3. [RHS: Crataegus monogyna, Pflanzendetails](https://www.rhs.org.uk/plants/4775/crataegus-monogyna/details)
4. [NaturaDB: Crataegus monogyna](https://www.naturadb.de/pflanzen/crataegus-monogyna/)
6. [Woodland Trust: Hawthorn](https://www.woodlandtrust.org.uk/trees-woods-and-wildlife/british-trees/a-z-of-british-trees/hawthorn/)
7. [Irish Examiner, Gartenfrage zum Weißdornschnitt (Tagespresse)](https://www.irishexaminer.com/property/homeandgardens/arid-41937375.html)
8. [ASPCA: Black Hawthorn (Crataegus douglasii)](https://www.aspca.org/node/4637)
9. [Giftnotruf Berlin (Charité): Merkblätter](https://giftnotruf.charite.de/fileadmin/user_upload/microsites/ohne_AZ/m_cc05/giftnotruf/pdf/Giftnotruf-Berlin-Info.pdf)
10. [LfULG Sachsen: Feuerbrand an Kernobst und Ziergehölzen (Stand 2014)](https://publikationen.sachsen.de/bdb/artikel/11722/documents/30516)
11. [JKI: Pflanzengesundheitliches Datenblatt Erwinia amylovora (03/2021)](https://kompendium.julius-kuehn.de/mediaPublic/Schaedlingsdatenblaetter/ERWIAM_3-2022.pdf)
12. [Gartenakademie Rheinland-Pfalz: Schnittkurs "Aufbaukurs" (Unterlage von 2001)](https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Boden_Pflanze)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf)

(Nummer 5 ist nicht vergeben.)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- Frostempfindlichkeit: very_hardy (Quellen 3, 4)
- Heimat: Europa bis Westasien, Nordafrika; Wälder, Waldränder, Hecken (Quellen 2, 4)
- Erntemonate: 9, 10 (Früchte, Wildobst) (Quellen 2, 4)
- Vermehrungsmethoden: seed; Sorten werden auf Sämlingsunterlagen veredelt. Stecklinge sind sehr schwierig (Quellen 1, 4)
- Rückschnitt-Monate: 1, 2 (Quellen 1, 7)
- Wuchshöhe (cm): 300–1000; bis 1500; als Hecke bis 300, gut auf 140–250 zu halten (Quellen 2, 3, 4)
