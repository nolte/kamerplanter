# Europäische Eibe — Taxus baccata

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-12-30
> **Prüfstatus:** KI-geprüft 2026-12-30 (`spec/analysis/agrobiology-review-garden-fact-sheets.md`), nicht durch eine Fachperson
> **Quellen:** RHS, GIZ Bonn, Tox Info Suisse, NC State Extension, Penn State Extension, Gartenakademien Rheinland-Pfalz und Hessen (siehe Quellenverzeichnis)

> **SEHR GIFTIG:** Nadeln, Samen, Rinde und Holz der Eibe können tödlich wirken. Schnittgut nicht liegen lassen und nicht an Tiere verfüttern.

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Taxus baccata | `species.scientific_name` |
| Volksnamen (DE/EN) | Europäische Eibe, Gemeine Eibe; English Yew, Common Yew | `species.common_names` |
| Familie | Taxaceae | `species.family` → `botanical_families.name` |
| Gattung | Taxus | `species.genus` |
| Ordnung | Cupressales (Taxonomie nicht gegen POWO nachgeprüft) | `botanical_families.order` |
| Wuchsform | tree (als Hecke strauchförmig gehalten) | `species.growth_habit` |
| Pflanzentyp | `tree` | `species.kc_plant_type` |
| Wurzeltyp | <!-- DATEN FEHLEN: nicht belegt --> | `species.root_type` |
| Photosynthese-Typ (photosynthesis type) | <!-- DATEN FEHLEN: nicht belegt --> | `species.photosynthesis_type` |
| Lebenszyklus | perennial | `lifecycle_configs.cycle_type` |
| Blühstrategie (flowering strategy) | polycarpic | `lifecycle_configs.flowering_strategy` |
| Photoperiode | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.photoperiod_type` |
| GDD-Basistemperatur (base temp, °C) | <!-- DATEN FEHLEN: nicht belegt --> | `species.base_temp` |
| Lebensdauer (Jahre) | <!-- DATEN FEHLEN: nur Wikipedia gelesen, dort mindestens 600 --> | `lifecycle_configs.typical_lifespan_years` |
| Dormanz erforderlich (dormancy required) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization / chilling) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_required` |
| Chilling-Mindestdauer (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.vernalization_min_days` |
| Kritische Tageslänge (h) | <!-- DATEN FEHLEN: nicht belegt --> | `lifecycle_configs.critical_day_length_hours` |
| USDA Zonen | 6a–7b (NC State; Oregon State: winterhart bis Zone (5)6) | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | RHS H7 (unter -20 °C); an zugigen Standorten sind Winterschäden möglich (NC State) | `species.hardiness_detail` |
| Heimat | Europa, Nordafrika, Südwestasien | `species.native_habitat` |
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
| Blütemonate | 3, 4 | `species.bloom_months` |

**Hinweis:** Zweihäusig (männliche und weibliche Pflanzen getrennt). Weibliche Pflanzen tragen ab Herbst rote Samenmäntel (Arillus). Regelmäßig geschnittene Hecken fruchten meist kaum (Hessische Gartenakademie).

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_methods` |
| Schwierigkeit | <!-- DATEN FEHLEN: nicht belegt --> | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | true | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | true | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | true | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | Nadeln, Samen, Rinde, Triebe; nur der rote Samenmantel ist ungiftig | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Taxane/Taxine (v. a. Taxin B); Taxiphyllin | `species.toxicity.toxic_compounds` |
| Schweregrad | severe | `species.toxicity.severity` |
| Kontaktallergen | unknown <!-- DATEN FEHLEN: nicht belegt (RHS empfiehlt Handschuhe) --> | `species.allergen_info.contact_allergen` |
| Pollenallergen | unknown <!-- DATEN FEHLEN: nur eine allgemeine Quelle (Wikipedia: männliche Pflanzen stark allergen) --> | `species.allergen_info.pollen_allergen` |

**Belege:**
- **Kinder:** GIZ Bonn stuft die Eibe als „giftig bis sehr giftig“ ein. Nach Verzehr von Nadeln oder mehr als zwei zerkauten Samen werden laut Literatur Entgiftungsmaßnahmen empfohlen. Das österreichische Gesundheitsportal führt sie unter „stark giftige Pflanzen“ und rät von ihr ab, wo Kinder sind.
- **Einordnung:** Tox Info Suisse sind keine schweren oder tödlichen Vergiftungen bei kleinen Kindern bekannt; schwere Fälle betreffen vor allem Jugendliche und Erwachsene, die Nadeln absichtlich einnehmen. Das ändert nichts an der Gefährlichkeit.
- **Haustiere:** ASPCA: giftig für Hunde, Katzen und Pferde (Zittern, Atemnot, Erbrechen, Krämpfe, plötzlicher Herztod). RHS und NC State warnen ebenfalls vor Gefahr für Tiere.
- **Notfall:** GIZ Bonn 0228 19240; Tox Info Suisse 145; Vergiftungsinformationszentrale Wien 01 406 43 43. Bei Tieren sofort zum Tierarzt.

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | summer_pruning | `species.pruning_type` |
| Rückschnitt-Monate | 7, 8 (Formschnitt; optional zusätzlich 4) | `species.pruning_months` |

**Treibt die Eibe aus altem Holz wieder aus? Ja.** Sie ist unter den Nadelgehölzen die Ausnahme (RHS, Penn State, Hessische Gartenakademie).

| Schnittart | Verträglichkeit | Monate (Mitteleuropa) | Vorgehen |
|------------|-----------------|------------------------|----------|
| Formschnitt (nur Zuwachs) | sehr gut | 7–8; alternativ/zusätzlich 4 | 1–2 Schnitte je Jahr (RHS: Sommer und Herbst; Gartenakademie RLP für Nadelgehölze: April, zweiter Schnitt Juli/August). Unten breiter als oben halten |
| Aufbauschnitt | gut | 6–8 | In den ersten zwei Jahren Leittrieb nicht kappen, nur sparrige Seitentriebe einkürzen (RHS, immergrüne Nadelgehölze) |
| Verjüngungsschnitt / auf den Stock setzen | gut, auch ins alte Holz | 2 (vor dem Austrieb, vor Beginn der Verbotszeit am 1. März). Die RHS nennt für Immergrüne die Mitte des Frühjahrs; das ist die britische Sicht und fällt in Deutschland in die Verbotszeit | Bis etwa 50 % in Höhe oder Breite in einem Schnitt möglich; bei stärkerem Eingriff auf 2–3 Jahre verteilen (erst eine Seite, dann die andere, dann die Höhe). Danach bei Trockenheit wässern und mulchen (RHS) |

**Vermeiden:** Radikalen Komplettschnitt geschwächter Pflanzen; Schnittgut in Reichweite von Kindern, Hunden, Katzen oder Weidetieren; Arbeiten ohne Handschuhe.

**Rechtliche Schnittzeiten:** Vor jedem stärkeren Schnitt die Hinweise in `src/backend/app/migrations/seed_data/care_hints.yaml` prüfen. Die Monate oben sind rein gärtnerisch.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | <!-- DATEN FEHLEN: nicht belegt --> | `species.container_suitable` |
| Empf. Topfvolumen (L) | <!-- DATEN FEHLEN: nicht belegt --> | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | <!-- DATEN FEHLEN: nicht belegt --> | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 900–2000 (ungeschnitten) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 500–800 und mehr (ungeschnitten) | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 für Hecken --> | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | <!-- DATEN FEHLEN: nicht belegt --> | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Durchlässiger Boden (Sand bis Lehm, sauer bis alkalisch); keine Staunässe | — |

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
| Boden-pH-Vorzug (min–max) | <!-- DATEN FEHLEN: keine Zahlenwerte belegt; RHS: sauer, neutral und alkalisch verträglich --> | `species.soil_ph_preference` |

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: nur eine Quelle, RHS nennt 45–60 für Hecken --> | `species.spacing_cm` |
| Reihenabstand (cm) | — (freie Pflanzung, keine Reihenkultur) | `species.row_spacing_cm` |
| Quelle Abstände | [RHS — Hedges: Selection Tips](https://www.rhs.org.uk/plants/types/hedges/choosing) (Code 4–6; bei armem Boden etwas enger) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: RHS nennt sonnig bis schattig ohne Vorzug --> | `species.light_requirement` |
| Schattentoleranz | deep_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | [RHS — Taxus baccata](https://www.rhs.org.uk/plants/18001/taxus-baccata/details) („full shade“) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

Die Dauern sind nicht quellenbelegt.

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Blüte | <!-- DATEN FEHLEN: nicht belegt (März–April) --> | 1 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Austrieb und Wachstum | <!-- DATEN FEHLEN: nicht belegt --> | 2 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Samenreife | <!-- DATEN FEHLEN: nicht belegt (Herbst) --> | 3 | false | false | <!-- DATEN FEHLEN: nicht belegt --> |
| Winterruhe | <!-- DATEN FEHLEN: nicht belegt --> | 4 | true | false | <!-- DATEN FEHLEN: nicht belegt --> |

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
| Gießintervall (Tage) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_frequency_days` |
| Gießmenge (ml/Pflanze) | <!-- DATEN FEHLEN: nicht belegt --> | `requirement_profiles.irrigation_volume_ml_per_plant` |

### 2.3 Nährstoffprofile je Phase

<!-- DATEN FEHLEN: keine artspezifischen NPK-, EC-, pH- oder Nährstoffzielwerte belegt; für eine Freilandhecke nicht erhoben -->

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Empfohlene Düngerprodukte

<!-- DATEN FEHLEN: keine artspezifische Produkt- oder Mengenempfehlung belegt -->

### 3.2 Düngungsplan

<!-- DATEN FEHLEN: nicht belegt -->

### 3.3 Besondere Hinweise zur Düngung

Keine artspezifischen Angaben belegt. Bei Bedarf nach Bodenprobe düngen.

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
| Apr | Erster Formschnitt (optional) | Nur Zuwachs | niedrig |
| Jul–Aug | Formschnitt | Hauptschnitt, Schnittgut vollständig entfernen | hoch |
| Sep–Okt | Samenmäntel prüfen | Fruchtende Triebe entfernen, wenn Kinder oder Tiere Zugang haben | mittel |

### 4.3 Überwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhärte-Rating | hardy | `overwintering_profiles.hardiness_rating` |
| Winter-Maßnahme | none | `overwintering_profiles.winter_action` |
| Frühlings-Maßnahme | — (kein regelmäßiger Frühjahrsschnitt, siehe 1.5) | `overwintering_profiles.spring_action` |
| Frühlings-Maßnahme Monat | — | `overwintering_profiles.spring_action_month` |
| Winter-Gießen | <!-- DATEN FEHLEN: nicht belegt --> | `overwintering_profiles.winter_watering` |

---

## 5. Schädlinge & Krankheiten

### 5.1 Häufige Schädlinge

| Schädling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfällige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Gefurchter Dickmaulrüssler | Otiorhynchus sulcatus | <!-- DATEN FEHLEN: nicht belegt --> | leaf, root | Wachstum | medium |
| Schildläuse, Wollläuse | <!-- DATEN FEHLEN: Art nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | shoot | Wachstum | medium |
| Gallmilben | <!-- DATEN FEHLEN: Art nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | bud | <!-- DATEN FEHLEN --> | difficult |
| Wickler (tortrix moth) | <!-- DATEN FEHLEN: Art nicht belegt --> | <!-- DATEN FEHLEN: nicht belegt --> | shoot | Wachstum | medium |

### 5.2 Häufige Krankheiten

| Krankheit | Erregertyp | Symptome | Auslöser | Inkubation (Tage) | Anfällige Phasen |
|-----------|-----------|----------|----------|-------------------|------------------|
| Phytophthora-Wurzelfäule | oomycete | Wurzelfäule | Staunässe | <!-- DATEN FEHLEN --> | ganzjährig |
| Hallimasch | fungal | <!-- DATEN FEHLEN: nicht belegt --> | <!-- DATEN FEHLEN --> | <!-- DATEN FEHLEN --> | ganzjährig |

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

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Taxus baccata |
|-----|-------------------|-------------|--------------------------------------|
| Hainbuche | Carpinus betulus | Heckenpflanze | Weniger gefährlich als die Eibe (Toxizität hier nicht geprüft) |
| Gewöhnlicher Liguster | Ligustrum vulgare | Heckenpflanze | Heimisch; ebenfalls giftig |

---

## 8. CSV-Import-Daten (KA REQ-012 kompatibel)

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,bloom_months
Taxus baccata,"Europäische Eibe;Gemeine Eibe;English Yew",Taxaceae,Taxus,perennial,,tree,,"6a;6b;7a;7b",,"Europa, Nordafrika, Südwestasien",,,,1500,600,,no,,false,false,,false,hardy,"3;4"
```

---

## Quellenverzeichnis

Gelesen (Seitenabruf):

1. [RHS — Taxus baccata](https://www.rhs.org.uk/plants/18001/taxus-baccata/details) — Wuchs, H7, Schatten, Giftigkeit, Schädlinge
2. [RHS — Hedge renovation](https://www.rhs.org.uk/plants/types/hedges/renovation) — Austrieb aus altem Holz, Staffelung
3. [RHS — Pruning hedges](https://www.rhs.org.uk/plants/types/hedges/pruning-guide) — Form- und Aufbauschnitt
4. [RHS — Hedges: Selection Tips](https://www.rhs.org.uk/plants/types/hedges/choosing) — Pflanzabstand
5. [Penn State Extension — Pruning needled evergreens](https://extension.psu.edu/pruning-needled-evergreens) — schlafende Augen im alten Holz
6. [Hessische Gartenakademie — Hecken-Alternativen](https://llh.hessen.de/bildung/hessische-gartenakademie/freizeit-garten/ziergarten-balkon/hecken-alternativen/) — Rückschnitt, Giftigkeit
7. [Gartenakademie RLP — Schnitt von Hecken](https://www.gartenakademie.rlp.de/Gartenakademie/Tipp-des-Monats/SchnittvonHeckenaberwie) — Schnittmonate Nadelgehölze
8. [GIZ Bonn — Eibe](https://gizbonn.de/giftzentrale-bonn/pflanzen/eibe) — Giftigkeit
9. [Tox Info Suisse — Eibe](https://www.toxinfo.ch/taxus_baccata_eibe_en/1) — Giftigkeit, Kinder
10. [Gesundheit.gv.at — Vergiftung: Pflanzen](https://www.gesundheit.gv.at/krankheiten/vergiftungsinformation/vergiftung-pflanzen.html) — Einstufung
11. [ASPCA — English Yew](https://www.aspca.org/pet-care/aspca-poison-control/toxic-and-non-toxic-plants/english-yew) — Hunde, Katzen, Pferde
12. [NC State Extension — Taxus baccata](https://plants.ces.ncsu.edu/plants/taxus-baccata/) — Zonen, Wuchs, Giftigkeit
13. [Oregon State — Taxus baccata](https://landscapeplants.oregonstate.edu/plants/taxus-baccata) — Zonen, Wuchs, Zweihäusigkeit
14. [InfoFlora — Taxus baccata](https://www.infoflora.ch/de/flora/taxus-baccata.html) — Blütezeit, Höhe
15. [Wikipedia — Taxus baccata](https://en.wikipedia.org/wiki/Taxus_baccata) — nur Alter, Pollen
16. [Vetmeduni Wien — Folder „Giftige Gartenpflanzen für Tiere“ (PDF)](https://www.vetmeduni.ac.at/fileadmin/v/tierernaehrung/Folder_Giftpflanzen_VetmeduniVienna.pdf) — alle Tiere empfindlich, besonders Pferde

**Einstufungen der App ohne Quellenanspruch:** Pflanzentyp, Rückschnitt-Typ, Lebenszyklus, Blühstrategie, Eignung für Indoor und Gewächshaus, Rankhilfe, Gründüngung, Umtopfintervall, Luftfeuchtigkeitsprüfung, die Winterhärte-Einstufung und Winter-Maßnahme in Abschnitt 4.3 sowie Felder mit „—“ sind aus der Wuchsform abgeleitet. Das Winterhärte-Detail gibt die genannte Quelle wieder.

### Wahrscheinliche Werte

- USDA Zonen: 6a–7b (NC State; Oregon State: winterhart bis Zone (5)6) (Quellen 12, 13)
- Rückschnitt-Monate: 7, 8 (Formschnitt; optional zusätzlich 4) (Quellen 3, 7)
- Wuchshöhe (cm): 900–2000 (ungeschnitten) (Quellen 12, 13)
- Wuchsbreite (cm): 500–800 und mehr (ungeschnitten) (Quellen 12, 13)
- Schatten-/Sonnentoleranz: deep_shade (Quellen 1, 13)
- Staunässe-Toleranz: sensitive (Quellen 1, 12)
