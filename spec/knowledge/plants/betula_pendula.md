# Hänge-Birke — Betula pendula

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** LWF Bayern (Aas), RHS, NC State Extension, Gartenakademie RLP, Woodland Trust, Allergieinformationsdienst, NaturaDB (vollständig im Quellenverzeichnis)
> **Rechtliches:** Dieser Steckbrief trifft keine rechtlichen Aussagen. Hinweise zu Schnitt- und Fällzeiten siehe `src/backend/app/migrations/seed_data/care_hints.yaml`.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Betula pendula Roth (Syn. B. verrucosa Ehrh.) [1] | `species.scientific_name` |
| Volksnamen (DE/EN) | Hänge-Birke, Warzen-Birke, Sand-Birke, Weiß-Birke [1]; Silver Birch [5] | `species.common_names` |
| Familie | Betulaceae | `species.family` → `botanical_families.name` |
| Gattung | Betula | `species.genus` |
| Ordnung | Fagales | `botanical_families.order` |
| Wuchsform | tree | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | fibrous (mäßig tiefes, intensiv verzweigtes Herzwurzelsystem [1]; Herzwurzler [7]) | `species.root_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic (blüht ab 5–10 Jahren, danach meist jährlich [1]) | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| USDA Zonen | 2a–7b [3]; ab Zone 2 [7] | `species.hardiness_zones` |
| Frostempfindlichkeit | very_hardy [1][3][7] | `species.frost_sensitivity` |
| Winterhärte-Detail | Bis unter -40 °C; junge Triebe überstehen in der Vegetationszeit -5 °C [1]; bis -45 °C [7] | `species.hardiness_detail` |
| Heimat | Europa bis Sibirien (eurosibirisch) [1]; Europa und Asien [3] | `species.native_habitat` |
| Allelopathie-Score | <!-- DATEN FEHLEN: nicht belegt --> | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | <!-- DATEN FEHLEN: nicht belegt --> | `species.nutrient_demand_level` |
| Gründüngung geeignet | false (Gehölz) | `species.green_manure_suitable` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | 100–120, selten älter [1]; bis etwa 150 [7] | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt (sommergrün [1]) --> | `lifecycle_configs.dormancy_required` |
| Vernalisation/Chilling erforderlich (chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Vernalisation/Chilling Mindest-Tage | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | — (Baumschulware) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | — | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | — | `species.direct_sow_months` |
| Erntemonate | — (Ziergehölz) | `species.harvest_months` |
| Blütemonate | 4, 5 (Kätzchen mit dem Laubaustrieb) [3][5] | `species.bloom_months` |

**Blühholz:** Die männlichen Kätzchen sitzen an der Spitze vorjähriger Triebe und überwintern nackt; die weiblichen Kätzchen stehen an beblätterten Kurztrieben [1] (nur eine Quelle). Für den Hausgarten ist die Blüte kein Schnittkriterium.

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed (Aussaat frisch im Herbst oder nach Kühllagerung im Februar, Lichtkeimung an der Oberfläche, 10–15 °C [6]) <!-- nur RHS nennt krautige Stecklinge, April–Juni bei 18–24 °C --> | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nur eine Quelle, RHS: bei Stecklingen gelten 50 % Erfolg als gut --> | `species.propagation_difficulty` |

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
| Pollenallergen | true (stark) [7][8] | `species.allergen_info.pollen_allergen` |

**Allergie im Hausgarten:** Die Birke ist windbestäubt [1], ihre Pollen sind stark allergen [7]. Das Hauptallergen Bet v 1 kann Kreuzreaktionen auf Apfel, Haselnuss, Kirsche, Karotte, Sellerie, Soja und Erdnuss auslösen (möglich, nicht zwingend) [8]. Vor einer Pflanzung nahe Terrasse, Schlafzimmerfenster oder Spielfläche die Betroffenheit im Haushalt klären. Ein Schnitt ist kein Mittel gegen den Pollenflug.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 8 (nur bei Bedarf) | `species.pruning_months` |

#### Schnittart

- Grundsatz: möglichst gar nicht schneiden [6][9]; kein starker Rückschnitt [6].
- Bei Bedarf: Totholz, beschädigte oder kranke Äste entfernen [6][7].
- Aufasten (Stamm bis etwa 2 m freistellen) am jungen Baum [6].

#### Monate für Mitteleuropa

Die Quellen widersprechen sich im genauen Fenster; einig sind sie, dass Spätwinter und Frühjahr ausscheiden.

| Quelle | Empfehlung |
|--------|------------|
| RHS, Bleeding [9] | falls überhaupt: Spätsommer bis Mittwinter |
| RHS, How to grow birch [6] | Vegetationsruhe im frühen Winter; Aufasten zwischen Früh- und Mittwinter |
| NC State [3] | Ruhezeit, aber nicht im Winter oder Frühjahr schneiden (Saftfluss) |
| Gartenakademie RLP [4] | stark blutende Gehölze im frühen Winter oder im Sommer (Birke nicht namentlich genannt) |
| NaturaDB [7] | nur im Sommer bei voller Belaubung; Totholz jederzeit |

Die Festlegung auf August ist die Schnittmenge aus „Spätsommer" [9] und „Sommer" [4][7]; der frühe Winter (etwa November/Dezember) ist nach [4][6][9] die Alternative. Die Zuordnung der Jahreszeiten zu Monaten stammt nicht aus den Quellen.

#### Verjüngung

Ein Verjüngungsschnitt ist nicht vorgesehen: kein starker Rückschnitt [6]. Allgemein vertragen an der Spitze verzweigende Gehölze radikale Rückschnitte schlecht [4]. Wird der Baum zu groß, ist das eine Frage der Standortwahl beziehungsweise der Fachfirma.

#### Zu vermeidende Zeiten

- Spätwinter bis Frühjahr: die Birke "blutet" dann stark (Saftfluss beginnt sehr früh) [3][6][9].
- Bei Frost unter -6 °C (Splittergefahr, allgemeine Regel) [4].
- Bluten ist meist harmlos, kann in seltenen Fällen bei langer Dauer schwächen; Verschließen oder Verbinden der Wunde hilft nicht und kann die Heilung stören [9].

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: keine Quelle; Großbaum --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | — | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | — | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 1000–3000 [3][5][7]; bis 3500 [1] | `species.mature_height_cm` |
| Wuchsbreite (cm) | 300–1000 [3][7] | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: keine Quelle; Großbaum --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | — (Freiland: mäßig fruchtbar, frisch, durchlässig [6]) | — |

### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD µmol/m²/s) | <!-- DATEN FEHLEN: nicht belegt --> | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | full_sun | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | <!-- DATEN FEHLEN: nur eine Quelle, RHS: gelegentliche Nässe wird vertragen, anhaltende führt zu Schäden --> | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (dS/m, Substrat-ECe) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (%/dS/m) | <!-- DATEN FEHLEN: nicht belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (min–max) | sauer bis neutral [3][7]; Zahlenspanne nicht belegt <!-- DATEN FEHLEN --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | nicht belegt <!-- DATEN FEHLEN --> (die 90 cm in [6] gelten nur für mehrstämmige Gruppenpflanzung) | `species.spacing_cm` |
| Reihenabstand (cm) | — (Solitär) | `species.row_spacing_cm` |
| Quelle Abstände | — | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | full_sun | `species.light_requirement` |
| Schattentoleranz | full_sun | `species.shade_tolerance` |
| Quelle Lichtbedarf | LWF [1] ("ausgeprägte Lichtbaumart"), RHS [6] (Sonne oder Halbschatten), NC State [3] | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte (Frühjahr) | <!-- DATEN FEHLEN: nicht belegt --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Triebwachstum (Sommer) | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Fruchtreife und Samenflug (Juli–Oktober [1]) | <!-- DATEN FEHLEN: nicht belegt --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 4 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

<!-- DATEN FEHLEN: Phasendauern und Stresstoleranz -->

### 2.2 Phasen-Anforderungsprofile

#### Phase: Triebwachstum (Sommer)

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

<!-- DATEN FEHLEN: Freilandbaum, keine Sollwerte in den gelesenen Quellen -->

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
| Gartenkompost oder Laubkompost als Mulch | eigen | organisch | mindestens 5 cm Schicht, Stammfuß frei [6] | <!-- DATEN FEHLEN: nicht belegt --> | junge Bäume |

Produktbezogene Düngerempfehlungen für Birken sind nicht belegt. <!-- DATEN FEHLEN -->

### 3.2 Düngungsplan

| Zeitpunkt | NPK-Fokus | Produkt | Menge | Hinweis |
|-----------|-----------|---------|-------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | — | — | eingewachsene Bäume: kein Plan belegt <!-- DATEN FEHLEN --> |

### 3.3 Besondere Hinweise zur Düngung

Die Birke verträgt arme Böden [1][6]. Ein Düngeprogramm ist aus den Quellen nicht ableitbar.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | <!-- DATEN FEHLEN: nicht belegt --> | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | <!-- DATEN FEHLEN: nicht belegt (junge Bäume bei Trockenheit feucht halten [3]) --> | `care_profiles.watering_interval_days` |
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
| Apr–Mai | Pollenflug beachten | Blütezeit [1][5] | mittel |
| Aug | Bedarfsschnitt | Nur Totholz und störende Äste | niedrig |
| Nov–Mär | Pflanzung | Bei frostfreiem, nicht nassem Boden; wurzelnackt November bis Anfang März [6] | mittel |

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
| Blattläuse [3][5] | Aphidina | <!-- DATEN FEHLEN: nicht belegt --> | leaf | vegetative | <!-- DATEN FEHLEN: nicht belegt --> |
| Wildverbiss und Rindenschäden [6] | — | abgezogene Rinde an Jungbäumen | stem | alle | easy |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Echter Mehltau [6] | fungal | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | vegetative |
| Hallimasch (honey fungus) [6] | fungal | Absterbeerscheinungen | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | alle |
| Phytophthora-Wurzelfäule [6] | oomycete | Absterbeerscheinungen | Staunässe | <!-- DATEN FEHLEN: nicht belegt --> | alle |
| Verticillium-Welke [6] | fungal | Welke | Stress | <!-- DATEN FEHLEN: nicht belegt --> | alle |

### 5.3 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Stammschutzmanschette [6] | cultural | – | an Jungbäumen | 0 | Wildverbiss |
| Staunässe vermeiden [6] | cultural | – | Standortwahl | 0 | Phytophthora |

### 5.4 Nützlinge (Biologische Bekämpfung)

| Nützling | Wissenschaftl. Name | Ziel-Schädling | Ausbringrate/m² | Etablierungszeit |
|----------|--------------------|----------------|-----------------|------------------|
| Marienkäfer (natürliches Vorkommen [5]) | Coccinellidae | Blattläuse | — | — |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| <!-- DATEN FEHLEN: nicht belegt --> | — | — | Die Wurzeln gelten als sehr konkurrenzstark [7] <!-- DATEN FEHLEN --> | `compatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Betula pendula |
|-----|-------------------|-------------|----------------------------------|
| Moor-Birke | Betula pubescens | Gleiche Gattung [1] | Noch frosthärter [1]; bleibt mit maximal etwa 20 m in Mitteleuropa niedriger [1] |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Betula pendula,"Hänge-Birke;Warzen-Birke;Sand-Birke;Silver Birch",Betulaceae,Betula,perennial,,tree,fibrous,"2a;2b;3a;3b;4a;4b;5a;5b;6a;6b;7a;7b",,"Europa bis Sibirien",,,,3000,1000,,no,,false,false,,false,very_hardy,"4;5"
```

---

## Quellenverzeichnis

1. [LWF Bayern, G. Aas: Hängebirke und andere einheimische Birken (LWF-Bericht 28)](https://www.lwf.bayern.de/mam/cms04/boden-klima/dateien/w28_haengebirke_und_andere_einheimische_birken-dendrologische_anmerkungen.pdf)
3. [NC State Extension: Betula pendula](https://plants.ces.ncsu.edu/plants/betula-pendula/)
4. [Gartenakademie Rheinland-Pfalz: Schnittkurs "Aufbaukurs" (Unterlage von 2001)](https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Boden_Pflanze)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf)
5. [Woodland Trust: Silver birch](https://www.woodlandtrust.org.uk/trees-woods-and-wildlife/british-trees/a-z-of-british-trees/silver-birch/)
6. [RHS: How to grow birch](https://www.rhs.org.uk/plants/birch/how-to-grow-birch)
7. [NaturaDB: Betula pendula](https://www.naturadb.de/pflanzen/betula-pendula/)
8. [Allergieinformationsdienst (Helmholtz Munich): Nahrungsmittelallergene und Kreuzallergene](https://www.allergieinformationsdienst.de/immunsystem-und-allergie/allergene/nahrungsmittel)
9. [RHS: Bleeding from pruning cuts](https://www.rhs.org.uk/pruning/bleeding-from-cuts)

(Nummer 2 ist nicht vergeben.)

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- Wurzeltyp: fibrous (mäßig tiefes, intensiv verzweigtes Herzwurzelsystem; Herzwurzler) (Quellen 1, 7)
- USDA Zonen: 2a–7b; ab Zone 2 (Quellen 3, 7)
- Heimat: Europa bis Sibirien (eurosibirisch); Europa und Asien (Quellen 1, 3)
- Lebensdauer (Jahre): 100–120, selten älter; bis etwa 150 (Quellen 1, 7)
- Blütemonate: 4, 5 (Kätzchen mit dem Laubaustrieb) (Quellen 3, 5)
- Vermehrungsmethoden: seed (Aussaat frisch im Herbst oder nach Kühllagerung im Februar, Lichtkeimung an der Oberfläche, 10–15 °C) (Quellen 3, 6)
- Pollenallergen: true (stark) (Quellen 7, 8)
- Rückschnitt-Monate: 8 (nur bei Bedarf) (Quellen 7, 9)
- Wuchshöhe (cm): 1000–3000; bis 3500 (Quellen 3, 5, 7)
- Wuchsbreite (cm): 300–1000 (Quellen 3, 7)
- Schatten-/Sonnentoleranz: full_sun (Quellen 1, 7)
- Lichtanspruch (Standort): full_sun (Quellen 1, 7)
