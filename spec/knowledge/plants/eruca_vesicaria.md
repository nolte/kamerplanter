# Rucola -- Eruca vesicaria

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-28
> **Quellen:** NaturaDB, Hortipendium, Meine-Ernte, Plantura, Derkleinegarten, Mein-gartenexperte, pflanzenfreunde.com, mein-garten.info

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Eruca vesicaria | `species.scientific_name` |
| Volksnamen (DE/EN) | Rucola; Senfrauke; Garten-Senfrauke; Rucolasalat; Rocket; Arugula; Roquette; Garden Rocket | `species.common_names` |
| Familie | Brassicaceae | `species.family` -> `botanical_families.name` |
| Gattung | Eruca | `species.genus` |
| Ordnung | Brassicales | `botanical_families.order` |
| Wuchsform | herb | `species.growth_habit` |
| Pflanzentyp | `vegetable_leafy` | `species.kc_plant_type` |
| Wurzeltyp | taproot | `species.root_type` |
| Lebenszyklus | annual (in milden Wintern auch biennial moeglich) | `lifecycle_configs.cycle_type` |
| Phasensequenz | annual_harvest | `phase_sequences.name` |
| Photoperiode | long_day (Schoessung durch lange Tage ausgeloest; schnell bolting in Sommerhitze) | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 (Brassicaceae-Blattgemuese; keine CAM-/C4-Merkmale) | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, degC) | 4 (Wuchs-GDD-Basis kuehler Brassicaceae/Blattsalate; NICHT die Keim-Basis) | `species.base_temp` |
| Dormanz erforderlich (dormancy required) | false | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false (einjaehrig; Schossung photoperioden-/hitzegetrieben, nicht kaeltegetrieben) | `lifecycle_configs.vernalization_required` |
| Kritische Tageslaenge (critical day length, h) | -- (Schossungstrigger ~12--13 h; siehe Freitext; kein klassischer Kurztag-Bluehmechanismus) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

| USDA Zonen | 3a; 3b; 4a; 4b; 5a; 5b; 6a; 6b; 7a; 7b; 8a; 8b; 9a; 9b; 10a; 10b | `species.hardiness_zones` |
| Frostempfindlichkeit | hardy (vertraegt leichte Froeste bis -5 degC; Herbst-/Winteranbau moeglich) | `species.frost_sensitivity` |
| Winterhaerte-Detail | Uebersteht leichte Froeste (bis -5 degC). Winteranbau im Kalthaus oder unter Vlies moeglich. Im milden Winter ueberwintert Rucola im Freien in Zone 7+. | `species.hardiness_detail` |
| Heimat | Mittelmeerraum; Vorderasien; Nordafrika | `species.native_habitat` |
| Allelopathie-Score | 0.1 | `species.allelopathy_score` |
| Naehrstoffbedarf-Stufe | light_feeder | `species.nutrient_demand_level` |
| Gruenduengung geeignet | false | `species.green_manure_suitable` |
| Traits | edible; aromatic; cut_and_come_again | `species.traits` |

**Wichtige Unterscheidung:** Die im Handel als "Rucola" angebotene Pflanze ist meist *Eruca vesicaria* subsp. *sativa* (Garten-Senfrauke) mit breiteren, milderen Blaettern. Der "Wilde Rucola" ist *Diplotaxis tenuifolia* (Schmalblättrige Doppelsame) und gehoert einer anderen Gattung an -- deutlich staerkeres Aroma, mehrjaehrig.

### 1.2 Aussaat- & Erntezeiten

Angaben fuer Mitteleuropa (Zone 7--8). Rucola ist ein Sukzessionsgemuese par excellence -- alle 3--4 Wochen neu saeen!

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | -- (keine Vorkultur noetig; Direktsaat bevorzugt) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | 0 (kann direkt nach letztem Frost gesaet werden; Kaltkeimer) | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 3; 4; 5; 8; 9; 10 (Vorsaison + Herbstsaison bevorzugt; Sommer-Aussaat schosst schnell) | `species.direct_sow_months` |
| Erntemonate | 4; 5; 6; 9; 10; 11; 12 (Fruehjahr und Herbst beste Qualitaet; Sommer: bitterer und schosst schnell) | `species.harvest_months` |
| Bluetemonate | 5; 6; 7; 8 (Schoessung besonders bei Hitze und langen Tagen) | `species.bloom_months` |

**Sukzessions-Empfehlung:** Alle 3--4 Wochen neu saeen fuer kontinuierliche Ernte. Erste Ernte nach 3--5 Wochen. Herbst-Aussaat (Aug/Sep) liefert beste Qualitaet ohne Bitterkkeit und hält bis Winterbeginn.

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | easy (schnell keimend; robust; auch Anfaenger problemlos) | `species.propagation_difficulty` |

**Keimhinweise:**
- Optimale Keimtemperatur: 10--20 degC (Kaltkeimer; Keimt auch bei 6 degC!)
- Keimdauer: 3--7 Tage
- Direktsaat in Reihen oder als Streusaat (Breitwurf)
- Saattiefe: 0.5--1 cm
- Auch als Microgreens nach 7--10 Tagen erntbar
- Kein Pikieren; Bestandsdichte durch Ausdunnen regulieren

### 1.4 Toxizitaet & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig fuer Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig fuer Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig fuer Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | -- | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | Glucosinolate (Isothiocyanate; typisch Brassicaceae) -- bei normaler Verzehrmenge unbedenklich; potentiell goitrogen bei exzessivem Konsum | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | false | `species.allergen_info.contact_allergen` |
| Pollenallergen | true (Kreuzreaktion mit anderen Brassicaceae-Pollen moeglich) | `species.allergen_info.pollen_allergen` |

### 1.5 Rueckschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rueckschnitt-Typ | after_harvest | `species.pruning_type` |
| Rueckschnitt-Monate | 4; 5; 6; 8; 9; 10; 11 | `species.pruning_months` |

**Cut-and-Come-Again:** Aeuessere Blaetter einzeln ernten (Pflanze weiterwachsen lassen) oder Pflanze 3--4 cm ueber Boden abschneiden (Wiederaustrieb in 2--3 Wochen). Bluetentriebe entfernen verlaengert die Ernte-Saison.

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | yes (hervorragend im Topf und Kistchen; Balkon; Fensterbrett) | `species.container_suitable` |
| Empf. Topfvolumen (L) | 3--10 (je nach Anzahl Pflanzen) | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | 15 | `species.min_container_depth_cm` |
| Wuchshoehe (cm) | 20--60 (ohne Schoessen 20--30 cm; geschosst bis 60 cm) | `species.mature_height_cm` |
| Wuchsbreite (cm) | 15--25 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 5--10 in der Reihe; 20 cm Reihenabstand (oder Streusaat) | `species.spacing_cm` |
| Indoor-Anbau | yes (Fensterbrett mit Suedausrichtung gut; als Microgreens) | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | yes (Balkonkasten; halbschattig im Sommer besser als Vollsonne) | `species.balcony_suitable` |
| Gewaechshaus empfohlen | false (Freiland bevorzugt; Gewaechshaus fuer Winteranbau nuetzlich) | `species.greenhouse_recommended` |
| Rankhilfe/Stuetze noetig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | Leichte bis mittelschwere, gut drainierte Kraeutererde. pH 5.5--7.0. Moderate Naehrstoffversorgung -- Ueberduentung foerdert milden Geschmack statt Aromatik! | -- |

### 1.7 Umgebungs-Physiologie & Standortqualitaet

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt min (LCP, PPFD umol/m2/s) | 15 | `species.light_compensation_point_ppfd_min` |
| Lichtkompensationspunkt max (LCP, PPFD umol/m2/s) | 25 | `species.light_compensation_point_ppfd_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | partial_shade | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 15--30 (Hauptwurzelmasse in obersten ~15 cm; Pfahlwurzel in lockerem Boden tiefer) | `species.effective_root_depth_cm` |
| Staunaesse-Toleranz (waterlogging tolerance) | sensitive (Staunaesse foerdert Umfallkrankheit/Wurzelfaeule) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | moderately_tolerant | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Substrat-ECe, dS/m) | -- <!-- DATEN FEHLEN: kein eindeutiger Maas-Hoffman-Threshold (a) fuer kultivierte Rucola belegt; Ashraf & Sarwar 2002 nennen ~11 dS/m als 50%-Ertragsschwelle, das ist nicht der Maas-Hoffman-a-Wert --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (Maas-Hoffman b, %/dS/m) | -- <!-- DATEN FEHLEN: kein belegter Maas-Hoffman-Slope fuer Eruca --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (soil pH preference) | 6.0--6.8 | `species.soil_ph_preference` |

**Hinweis Lichtkompensationspunkt:** Der LCP von Blattgemuese inkl. Rucola liegt bei ca. 20 umol/m2/s (ISHS-Studie). Davon zu trennen sind Saettigung/Photoinhibition: Rucola reagiert empfindlich auf Dauer-Starklicht -- 24-h-Belichtung mit ~217 umol/m2/s loeste schwere Blattchlorose aus (kein LCP-Wert!).

**Hinweis Schatten/Sonne:** Rucola vertraegt volle Sonne, profitiert im Sommer aber von leichtem Schatten (Halbschatten bremst Schossen). Bezugsgroesse der Salztoleranz ist die Substrat-Saettigungsextrakt-Leitfaehigkeit (ECe), nicht die Giesswasser-EC.
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: seed-profile-backfill 2026-07 -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | 10 | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | 20 | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 0.5 (flach; Licht muss die Samen zumindest teilweise erreichen können) | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 3 | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 3 | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | light (Samen benötigen direktes Licht zur Keimung und sollten nicht tief vergraben werden) | `species.seed_profile.light_germination` |
| Vorbehandlung | <!-- keine erforderlich --> | `species.seed_profile.pretreatment` |
| Tausendkornmasse (g) | <!-- DATEN FEHLEN: verfügbare Quellenangaben zu Samen/Unze widersprechen sich stark (2,2 g vs. rechnerisch ~0,5 g je nach Bezugsquelle) — kein belastbarer konsistenter Wert --> | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | 2.000–4.000 (Cut-and-Come-Again-Streusaat für Baby-Leaf-Ernte; deutlich geringer bei Reihensaat mit Ausdünnen) | `species.seed_profile.sowing_density_per_m2` |

**Hinweis:** Rucola ist zwei­fach belegt ein Lichtkeimer — Samen sollten nicht tief vergraben werden, da Lichtexposition die Keimung deutlich fördert (Seed Savers Exchange, Sow True Seed). Die geringe Saattiefe (0,5 cm) aus §1.3 ist damit konsistent, da eine dünne Substratschicht noch ausreichend Lichtdurchlässigkeit erlaubt. Die Aussaatdichte bezieht sich auf die intensive Streusaat für Baby-Leaf-Cut-and-Come-Again-Kultur; bei klassischer Reihensaat mit Ausdünnen auf Endabstand (vgl. §1.6) liegt die Bestandsdichte deutlich niedriger.

Quellen (§1.8): [Wisconsin Horticulture — Arugula, Eruca sativa](https://hort.extension.wisc.edu/articles/arugula/) (Keimtemperatur 10–21 °C, bereits als Quelle 9 im Hauptquellenverzeichnis gelistet); [Johnny's Selected Seeds — Arugula Key Growing Information](https://www.johnnyseeds.com/growers-library/vegetables/greens/arugula-key-growing-information.html) (7–14 Tage, Saattiefe 1/8 in, bereits als Quelle 10 gelistet); [Seed Savers Exchange — How to Grow and Save Arugula](https://seedsavers.org/wp-content/uploads/2023/07/PDF-Grow-_-Save-Arugula-1.pdf) (Lichtkeimer, nicht vergraben); [Sow True Seed — Planting Guide and Seed Saving Notes for Arugula](https://sowtrueseed.com/pages/planting-guide-and-seed-saving-notes-for-arugula) (Keimfähigkeit 3–4 Jahre); [Northwest Edible Life — How To Grow Arugula In The Pacific Northwest](https://nwedible.com/how-to-grow-arugula/) (Aussaatdichte Baby-Leaf-Streusaat); [Harvest to Table — The Ultimate Arugula Growing Guide](https://harvesttotable.com/how-to-grow-arugula/) (Aussaatdichte ~200 Korn/sq ft für Cut-and-Come-Again)
<!-- /Quelle: seed-profile-backfill 2026-07 -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | 15–23 | `species.spacing_cm` |
| Reihenabstand (cm) | 15 | `species.row_spacing_cm` |
| Quelle Abstände | Pflanzabstand: Oregon State University, „Arugula" (Oregon Vegetables, 2010; „plants 6-9 inches apart in the row", Erwerbsanbau), https://horticulture.oregonstate.edu/oregon-vegetables/arugula-0; Reihenabstand: LWG Bayern, Merkblatt 2168 „Rucola – die Rauke" (2017; „Reihenabstand 15 cm"), https://www.lwg.bayern.de/mam/cms06/gartenakademie/bilder/2168-2016.pdf (OSU nennt für den Erwerbsanbau abweichend Reihen 12–15 in = 30–38 cm) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: Quelle nennt Spanne ohne Vorzug (LWG Bayern Merkblatt 2168: „sonnige bis halbschattige Lage") --> | `species.light_requirement` |
| Schattentoleranz | partial_shade | `species.shade_tolerance` |
| Quelle Lichtbedarf | — (LWG Bayern, Merkblatt 2168 (2017), https://www.lwg.bayern.de/mam/cms06/gartenakademie/bilder/2168-2016.pdf, gelesen, aber Spanne ohne Vorzug) | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenuebersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung (germination) | 3--7 | 1 | false | false | medium |
| Saemling (seedling) | 7--14 | 2 | false | false | medium |
| Blattentwicklung/Ernte (leaf_development) | 14--35 | 3 | false | true | high |
| Schoessen (bolting) | 7--21 | 4 | true | limited | high |

**Hinweis:** Rucola hat einen sehr kurzen Lebenszyklus. Bei Hitze (>25 degC) und langen Tagen schoesst die Pflanze innerhalb von 4--6 Wochen. Die Blattentwicklungsphase ist die Erntephase. Nach dem Schoessen werden Blaetter sehr bitter -- Neuaussaat empfohlen.

### 2.2 Phasen-Anforderungsprofile

#### Phase: Keimung (germination)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (umol/m2/s) | 0--100 (Kaltkeimer; Licht nicht erforderlich) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m2/Tag) | 0--5 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | beliebig | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (degC) | 10--20 (optimal 15--18; kühle Temperaturen bevorzugt!) | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (degC) | 8--15 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 60--80 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 65--85 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.3--0.8 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.1 (kritischer Punkt oberhalb des Zielkorridors; feuchteliebende Keimphase) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivitaet (vpd sensitivity) | medium (C3-Blattgemuese) | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (degC) | 15--18 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.4--0.5 (diffuses Licht/Halbschatten in der Keimphase) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO2 (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Giessintervall (Tage) | 1 (feucht halten) | `requirement_profiles.irrigation_frequency_days` |
| Giessmenge (ml/Pflanze) | 5--15 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Saemling (seedling)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (umol/m2/s) | 100--250 | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m2/Tag) | 6--12 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 10--14 (kurze Tage verzoegern Schoessen!) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (degC) | 12--20 (kuehl halten; > 22 degC: Schoessgefahr steigt) | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (degC) | 8--15 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 55--70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 60--75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.4--0.9 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.3 (kritischer Punkt oberhalb des Zielkorridors) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivitaet (vpd sensitivity) | medium (C3-Blattgemuese) | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (degC) | 15--18 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.3--0.5 | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO2 (ppm) | 400 | `requirement_profiles.co2_ppm` |
| Giessintervall (Tage) | 1--2 | `requirement_profiles.irrigation_frequency_days` |
| Giessmenge (ml/Pflanze) | 15--40 | `requirement_profiles.irrigation_volume_ml_per_plant` |

#### Phase: Blattentwicklung/Ernte (leaf_development)

| Parameter | Wert | KA-Feld |
|-----------|------|---------|
| Licht PPFD (umol/m2/s) | 150--350 (Halbschatten im Sommer bremst Schoessen!) | `requirement_profiles.light_ppfd_target` |
| DLI (mol/m2/Tag) | 8--18 | `requirement_profiles.dli_target_mol` |
| Photoperiode (Stunden) | 10--14 (je kuerzer, desto laenger bis Schoessen) | `requirement_profiles.photoperiod_hours` |
| Temperatur Tag (degC) | 12--22 (optimal 15--18; ueber 25 degC = Schoessen in Tagen!) | `requirement_profiles.temperature_day_c` |
| Temperatur Nacht (degC) | 8--16 | `requirement_profiles.temperature_night_c` |
| Luftfeuchtigkeit Tag (%) | 50--70 | `requirement_profiles.humidity_day_percent` |
| Luftfeuchtigkeit Nacht (%) | 55--75 | `requirement_profiles.humidity_night_percent` |
| VPD-Ziel (kPa) | 0.5--1.2 | `requirement_profiles.vpd_target_kpa` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| VPD-Schwelle (kPa) | 1.6 (kritischer Punkt deutlich oberhalb der Korridor-Oberkante; stomataerer Kollaps) | `requirement_profiles.vpd_threshold_kpa` |
| VPD-Sensitivitaet (vpd sensitivity) | medium (C3-Blattgemuese) | `requirement_profiles.vpd_sensitivity` |
| Photosynthese-T_opt (degC) | 16--18 | `requirement_profiles.photosynthesis_temp_opt_c` |
| Far-Red-Fraction FR/(R+FR) | 0.50 (Erntephase im Freiland in direkter Sonne/offenem Tageslicht ≈ 0.5) | `requirement_profiles.far_red_fraction` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| CO2 (ppm) | 400--600 | `requirement_profiles.co2_ppm` |
| Giessintervall (Tage) | 2--4 | `requirement_profiles.irrigation_frequency_days` |
| Giessmenge (ml/Pflanze) | 50--150 | `requirement_profiles.irrigation_volume_ml_per_plant` |

**Ernte:** Blaetter ab 7--10 cm Groesse erntbar. Aeuessere Blaetter einzeln abschneiden oder Pflanze 3 cm ueber Boden abschneiden. Erste Ernte 3--5 Wochen nach Aussaat. Bis zu 3--4 Ernten moeglich.

### 2.3 Naehrstoffprofile je Phase

| Phase | NPK-Verhaeltnis | EC (mS) | pH | Ca (ppm) | Mg (ppm) | S (ppm) | Fe (ppm) | Mn (ppm) | Zn (ppm) | Cu (ppm) | Mo (ppm) |
|-------|----------------|---------|-----|----------|----------|---------|----------|----------|----------|----------|----------|
| Keimung | 0-0-0 | 0.0 | 6.0--7.0 | -- | -- | -- | -- | -- | -- | -- | -- |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Saemling | 1-0.5-1 | 0.4--0.8 | 5.5--7.0 | 40 | 20 | -- | 1 | 0.5 | 0.3 | 0.05 | 0.03 |
| Blattentwicklung | 2-0.5-1 | 0.8--1.4 | 5.5--7.0 | 60 | 25 | 20 | 2 | 0.5--1.0 | 0.3--0.5 | 0.05 | 0.03--0.05 |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->


**Hinweis:** Rucola ist ein Schwachzehrer. Ueberduentung (insbesondere zu viel Stickstoff) macht die Blaetter zwar gross, aber geschmacklos und mild -- der typische nussig-pfeffrige Rucolafgeschmack kommt von mildem Naehrstoffstress. Organische Duengung (Kompost) genuegt fuer die meisten Standorte.

### 2.4 Phasenuebergangsregeln

| Von -> Nach | Trigger | Tage/GDD | Bedingungen |
|------------|---------|----------|-------------|
| Keimung -> Saemling | time_based | 3--7 Tage | Keimblaetter sichtbar |
| Saemling -> Blattentwicklung | time_based | 7--14 Tage | 2--3 echte Blaetter; Ausdunnen auf 5--10 cm Abstand |
| Blattentwicklung -> Schoessen | event_based | -- | Taglaenge > 14 h; Temperaturen > 25 degC dauerhaft; Neuaussaat empfohlen |

### 2.5 Vorzeitiges Schossen

Schosst die Pflanze aus einer der genannten Phasen, ist das vorzeitig und beendet das Erntefenster (REQ-003 E6). Kamerplanter erkennt es nicht selbst; der Nutzer setzt die Phase von Hand.

| Feld | Wert | KA-Feld |
|------|------|---------|
| Beginn aus Phasen | vegetative, ripening | `species.premature_bolting_from_phases` |

| Auslöser | Belegklasse | Quellen |
|----------|-------------|---------|
| Langtag | 3/3 | Q3, Q20, Q21 |
| Hitze | 2/3 | Q20, Q21 |
| Trockenheit | 2/3 | Q20, Q6 |

Ein Schwellenwert der Tageslänge ist nicht ausreichend belegt (1/3).

Belegklasse: Zahl der unabhängigen Quellen von drei geforderten; Auswertung in `spec/analysis/agrobiology-premature-bolting-review-3152.md`.

- Q3: Hortipendium, DLR Rheinpfalz: Kulturseite Rucola (o. J.), <https://www.hortipendium.de/Rucola_Erwerbsanbau>
- Q20: University of Wisconsin–Madison Extension, Wisconsin Horticulture: „Arugula, Eruca sativa“ (o. J.), <https://hort.extension.wisc.edu/articles/arugula>
- Q21: University of Illinois Extension, Good Growing: „Arugula: A New Trendy Green from the Old World“, 07.11.2018, <https://extension.illinois.edu/blogs/good-growing/2018-11-07-arugula-new-trendy-green-old-world>
- Q6: Royal Horticultural Society: „Bolting in vegetables“ (o. J.), <https://www.rhs.org.uk/advice/profile?pid=262>

---

## 3. Duengung & Naehrstoffversorgung

### 3.1 Empfohlene Duengerprodukte

#### Mineralisch (Topf/Indoor)

| Produkt | Marke | Typ | NPK | EC/ml/L | Mischprioritaet | Phasen |
|---------|-------|-----|-----|---------|-----------------|--------|
| Kraeuterduenger | Floria / div. | base | 6-4-6 | 0.5--0.8 g/L | 2 | Blattentwicklung |
| Volduenger Blau | Compo | base | 12-8-16 | Granulat 10--15 g/m2 | 1 | Aussaat-Vorbereitung |

#### Organisch (Freiland bevorzugt)

| Produkt | Marke | Typ | Ausbringrate | Saison | Geeignet fuer |
|---------|-------|-----|-------------|--------|-------------|
| Reifkompost | Eigenerzeugung | organisch | 2--3 L/m2 | Vor Aussaat einarbeiten | light_feeder |
| Hornmehl | Oscorna | organisch (N, schnell) | 20--30 g/m2 | Bei Aussaat einstreuen | Blattentwicklung |
| Brennnesseljauche | Eigenerzeugung | organisch (N) | 1:20 verduennt (sehr schwach!) | alle 14 Tage | Blattentwicklung |

**Hinweis:** In humusreichen Boeden oder nach Kompostduengung ist oft keinerlei zusaetzliche Duengung noetig. Rucola neigt bei zu viel N zu uebermassigem Blattwachstum mit mildem Geschmack.

### 3.2 Duengungsplan (vereinfacht)

| Woche | Phase | Massnahme | Menge | Hinweise |
|-------|-------|-----------|-------|----------|
| 0 | Aussaat-Vorbereitung | Kompost einarbeiten | 2--3 L/m2 | Genuegt oft fuer die gesamte Kulturzeit |
| 2--3 | Saemling | Keine Duengung | -- | Substrat-Naehrstoffe genuegen |
| 4--6 | Blattentwicklung | Optionale Kraeuterduengung | 1:20 Brennnesseljauche | Nur wenn Pflanze blass oder langsam waechst |

### 3.3 Mischungsreihenfolge

1. Wasser temperieren (Zimmertemperatur genuegt; 15--20 degC)
2. Organischen Fluessigduenger (Brennnesseljauche sehr stark verduennt 1:20)
3. pH pruefen (toleriert 5.5--7.0)

### 3.4 Besondere Hinweise zur Duengung

- **Weniger ist mehr:** Zu viel Stickstoff = grosser Rucolasalat ohne Biss und Wuezze. Magere Boeden foerdern intensiveres Aroma.
- **Nitratakkumulation vermeiden:** Bei Kunstlicht oder wenig Sonne sowie hoher N-Duengung reichert Rucola Nitrat an. Vor Ernte 4--6 h Licht (Abbauprozess).
- **Bodenfeuchte gleichmaessig:** Trockenstress beschleunigt Schoessen und macht Blaetter bitter; Staunaesse foerdert Umfallkrankheit.

---

## 4. Pflegehinweise

### 4.1 Care-Profil (KA CareProfile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | mediterranean | `care_profiles.care_style` |
| Giessintervall Sommer (Tage) | 2--3 (regelmaessig aber nicht uebergiessen) | `care_profiles.watering_interval_days` |
| Winter-Multiplikator | 1.5 (Winterrucola sparsamer giessen) | `care_profiles.winter_watering_multiplier` |
| Giessmethode | top_water | `care_profiles.watering_method` |
| Wasserqualitaet-Hinweis | Kalkvertraeglich. Normaltemperatur (15--20 degC). Blaetter koennen befeuchtet werden. Gleichmaessige Feuchte. | `care_profiles.water_quality_hint` |
| Duengeintervall (Tage) | 14 (oder gar nicht bei humusreichem Boden) | `care_profiles.fertilizing_interval_days` |
| Duenge-Aktivmonate | 3; 4; 5; 8; 9; 10 | `care_profiles.fertilizing_active_months` |
| Umtopfintervall (Monate) | -- (einjaehrig; bei neuem Aussaat-Zyklus neues Substrat) | `care_profiles.repotting_interval_months` |
| Schaedlingskontroll-Intervall (Tage) | 7 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitspruefung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Prioritaet |
|-------|---------------|--------------|-----------|
| Maerz | 1. Aussaat | Direktsaat im Freiland unter Vlies; oder Fensterbrett | hoch |
| Apr | Ernte 1 | Erste Ernte 3--5 Wochen nach Aussaat; aeuessere Blaetter | hoch |
| Apr | 2. Aussaat | Sukzession: Nochmals saeen fuer Folge-Ernte | mittel |
| Mai | Schoessen-Management | Bei Hitze: Bluetentriebe entfernen verlaengert Saison | mittel |
| Jun--Jul | Sommer-Pause | Hitze und lange Tage foerdern Schoessen; Pause oder Halbschatten-Standort | niedrig |
| Aug | Herbst-Aussaat | Beste Aussaatzeit fuer lange Herbsternte; Aug/Sep | hoch |
| Sep--Nov | Herbsternte | Beste Qualitaet; wenig Schoessneigung; mild + aromatisch | hoch |
| Nov--Feb | Winterrucola | Im Kalthaus oder unter Vlies; minimales Giessen | niedrig |

### 4.3 Ueberwinterung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Winterhaerte-Rating | needs_protection | `overwintering_profiles.hardiness_rating` |
| Winter-Massnahme | fleece | `overwintering_profiles.winter_action` |
| Winter-Massnahme Monat | 11 | `overwintering_profiles.winter_action_month` |
| Fruehjahrs-Massnahme | uncover | `overwintering_profiles.spring_action` |
| Fruehjahrs-Massnahme Monat | 3 | `overwintering_profiles.spring_action_month` |
| Winterquartier Temp min (degC) | 2 (Kalthaus oder Kaltgewächshaus) | `overwintering_profiles.winter_quarter_temp_min` |
| Winterquartier Temp max (degC) | 10 | `overwintering_profiles.winter_quarter_temp_max` |
| Winterquartier Licht | bright | `overwintering_profiles.winter_quarter_light` |
| Winter-Giessen | minimal | `overwintering_profiles.winter_watering` |

---

## 5. Schaedlinge & Krankheiten

### 5.1 Haeufige Schaedlinge

| Schaedling | Wissenschaftl. Name | Symptome | Betroffene Teile | Anfaellige Phasen | Erkennungsschwierigkeit |
|-----------|-------------------|----------|-------------------|-------------------|------------------------|
| Erdfloeh | Phyllotreta spp. | Viele kleine Loecher in den Blaettern (typisches Schrotschuss-Muster) | leaf | seedling; leaf_development | easy |
| Weisse Fliege | Trialeurodes brassicae | Honigtau; weisse Fliegen an Blattunterseite | leaf | leaf_development | easy |
| Blattlaeuse | Brevicoryne brassicae | Kolonien an Triebspitzen; Honigtau; Wachstumshemmung | leaf; shoot | leaf_development | easy |
| Kohldrehherzmücke | Contarinia nasturtii | Deformierte Herzlaetter | shoot | seedling; leaf_development | difficult |
| Schnecken | Arion spp. | Frasslocher; Keimlingszerstoerung | leaf | seedling | easy |
| Kohlweissling | Pieris brassicae | Skelettfraß; Blattloecher | leaf | leaf_development | easy |

### 5.2 Haeufige Krankheiten

| Krankheit | Erregertyp | Symptome | Ausloeser | Inkubation (Tage) | Anfaellige Phasen |
|-----------|-----------|----------|----------|-------------------|-------------------|
| Falscher Mehltau | oomycete (Peronospora parasitica) | Gelbliche Flecken; grauweisser Belag Blattunterseite | high_humidity; cool_wet | 4--8 | seedling; leaf_development |
| Umfallkrankheit (Damping Off) | fungal (Pythium; Rhizoctonia) | Saemling knickt um; Stengelbasis verfault | overwatering; cold_wet | 2--5 | seedling |
| Kohlhernie | oomycete (Plasmodiophora brassicae) | Wurzelgallen; Welke; Blattvergelbung | acidic_soil; contaminated | 14--28 | leaf_development |
| Blattfleckenkrankheit | fungal (Alternaria brassicola) | Dunkle konzentrische Flecken | warm_wet | 5--10 | leaf_development |
| Weissrost | oomycete (Albugo candida) | Weisse warzenartige Flecken | cool_wet | 7--14 | leaf_development |

### 5.3 Nuetzlinge (Biologische Bekaempfung)

| Nuetzling | Ziel-Schaedling | Ausbringrate (/m2) | Etablierungszeit (Tage) |
|----------|---------------|---------------------|------------------------|
| Chrysoperla carnea | Blattlaeuse | 5--10 Larven/m2 | 7--14 |
| Marienkaefer (Coccinella) | Blattlaeuse | Spontan durch Begleitpfl. | -- |
| Schneckenkoerner (Ferramol) | Schnecken | 5 g/m2 | sofort |

### 5.4 Behandlungsmethoden

| Methode | Typ | Wirkstoff | Anwendung | Karenzzeit (Tage) | Gegen |
|---------|-----|-----------|-----------|-------------------|-------|
| Kulturschutznetz | cultural | -- | 0.8 mm engmaschig | 0 | Erdfloehe (sehr effektiv!); Schmetterling; Mücken |
| Kalkmilch (Anstrich) | cultural | Calciumhydroxid | Pflanzen bestauben | 0 | Erdfloehe |
| Pyrethrum | approved_organic | Pyrethrine | Bei Befall spruehen | 3 | Erdfloehe; Blattlaeuse |
| Neemoelextrakt | biological | Azadirachtin | 0.3% spruehen abends | 3 | Blattlaeuse; Weisse Fliege |
| pH-Anhebung (Kalk) | cultural | Kalk | Boden pH > 7.0 halten | 0 | Kohlhernie-Praevention |
| Ferramol (Schneckenkorn) | approved_organic | Eisen(III)-phosphat | 5 g/m2 streuen | 0 | Schnecken |

### 5.5 Resistenzen der Art

| Resistenz gegen | Typ | KA-Edge |
|----------------|-----|---------|
| Kohlhernie (partiell) | Krankheit | `resistant_to` |

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Naehrstoffbedarf | Schwachzehrer |
| Fruchtfolge-Kategorie | Kohl-/Kreuzbluetengewaechse (Brassicaceae) |
| Empfohlene Vorfrucht | Leguminosen (Erbsen, Bohnen); Gruenduengung; Zwiebeln |
| Empfohlene Nachfrucht | Tomate; Paprika; Aubergine (Starkzehrer nach Rucola-Erschoepfung minimal) |
| Anbaupause (Jahre) | 2--3 Jahre fuer Brassicaceae (Kohlhernie-Praevention) |
| Zehrerstufe | light_feeder |
| Zehrerstufe — Quelle | Südtiroler Bauernbund, Merkblatt „Fruchtfolgen im Gemüsebau" (2022; Tabelle 2: „Salatrauke" unter Schwachzehrer), https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf |
| Zehrerstufe — Konfidenz | low |
| Stickstofffixierer | false (keine Leguminose; Südtiroler Bauernbund, Merkblatt „Fruchtfolgen im Gemüsebau" 2022 führt Schmetterlingsblütler als eigene Familie, Rucola unter Kreuzblütlern, https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf) |
| Anbaupause (Jahre, Art-Abweichung) | <!-- DATEN FEHLEN: keine Quelle für eine Abweichung vom Familienwert (Brassicaceae 4); SBB 2022 nennt für Kreuzblütler inkl. Rucola 4-5 Jahre --> |

### 6.2 Mischkultur -- Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitaets-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Basilikum | Ocimum basilicum | 0.8 | Gegenseitige Aromaverbesserung; Nuetzlingsanlocken | `compatible_with` |
| Zwiebeln | Allium cepa | 0.8 | Blattlaus-Abwehr durch Schwefelverbindungen; Erdfloh-Verwirrung | `compatible_with` |
| Sellerie | Apium graveolens | 0.7 | Erdfloh-Abschreckung durch Sellerieduft | `compatible_with` |
| Ringelblume | Calendula officinalis | 0.7 | Nuetzlingsanlocken; Blattlaus-Abwehr | `compatible_with` |
| Schnittlauch | Allium schoenoprasum | 0.7 | Pilzpraevention; Blattlaus-Abwehr; Compactheit | `compatible_with` |
| Tomate | Solanum lycopersicum | 0.6 | Unterschiedliche Naehrstoffaufnahme; nutzt Raum gut aus | `compatible_with` |

### 6.3 Mischkultur -- Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Andere Brassicaceae | Brassica oleracea; Raphanus sativus | Gleiche Schaderreger (Kohlhernie; Falscher Mehltau; Kohlweissling); Naehrstoffkonkurrenz | severe | `incompatible_with` |
| Erdbeere | Fragaria x ananassa | Konkurrenz; Boden-Pilz-Uebertragung moeglich | mild | `incompatible_with` |

### 6.4 Familien-Kompatibilitaet

| Verwandte Familie | Beziehung | Geteilte Risiken | KA-Edge |
|-------------------|-----------|------------------|---------|
| Brassicaceae | `shares_pest_risk` | Kohlhernie (Plasmodiophora brassicae); Falscher Mehltau; Erdfloehe; Kohlweissling; Weissrost | `shares_pest_risk` |

---

## 7. Aehnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Aehnlichkeit | Vorteil gegenueber Rucola |
|-----|-------------------|-------------|--------------------------|
| Wilder Rucola | Diplotaxis tenuifolia | Aehnliches Aroma; Blattform schmaler | Mehrjaehrig; toleranter; intensiveres Aroma; hitzeresistenter |
| Senf (Blattsenf) | Brassica juncea | Gleiche Familie; Salatblatt | Groessere Ernte; winterharter; andere Aromarichtung |
| Feldsalat | Valerianella locusta | Aehnliche Ernte-Saison (Herbst/Winter) | Winterhaerter; weniger Bitterkeit; andere Textur |
| Brunnenkresse | Nasturtium officinale | Aehnlich pfeffrig-scharf | Mehrjaehrig; wasserliebend; kein Schoessen-Problem |

---

## 8. Sorten / Cultivars

| Sorte | Typ | Blattform | Schossneigung | Besonderheiten |
|-------|-----|-----------|--------------|----------------|
| Rucola Selezione | Standard | breit; gelappt | mittel | Ga Standardsorte; milde Wuerze |
| Slow Bolt | Schoss-verzogert | breit | niedrig | Bleibt laenger erntbar; fuer Sommersaison |
| Wasabi Rocket | Scharf | schmal; tief gelappt | mittel | Intensiver Wasabi-Note; wilder Typ |
| Runway | F1 Hybrid | breit | niedrig | Sehr hoher Ertrag; laengere Saison |
| Wild Rocket | Wildtyp (D. tenuifolia) | schmal; fein gelappt | niedrig (mehrjaehrig) | Aufrecht; intensiveres Aroma; mehrjaehrig |

---

## 9. CSV-Import-Daten (KA REQ-012 kompatibel)

### 9.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,recommended_container_volume_l,min_container_depth_cm,mature_height_cm,mature_width_cm,spacing_cm,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,frost_sensitivity
Eruca vesicaria,Rucola;Senfrauke;Rocket;Arugula,Brassicaceae,Eruca,annual,long_day,herb,taproot,3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b;9a;9b,0.1,Mittelmeerraum; Vorderasien,yes,3,15,40,20,8,yes,yes,false,false,light_feeder,hardy
```

---

## Quellenverzeichnis

1. [NaturaDB -- Eruca vesicaria subsp. sativa](https://www.naturadb.de/pflanzen/eruca-vesicaria-ssp-sativa/) -- Botanische Grunddaten; Standort
2. [Hortipendium -- Rucola](https://hortipendium.de/Rucola) -- Professioneller Anbau; Schädlinge
3. [Meine-Ernte -- Rucola](https://www.meine-ernte.de/pflanzen-a-z/gemuese/rucola/) -- Praxis-Anbauguide
4. [Derkleinegarten.de -- Rucola anbauen](https://www.derkleinegarten.de/nutzgarten-kleingarten/gemuesegarten-anlegen/blattgemuese/rucola-anbauen.html) -- Anbau; Schossung; Saison
5. [Mein-gartenexperte.de -- Rucola pflanzen](https://www.mein-gartenexperte.de/rucola-pflanzen) -- Standort; Pflege
6. [Pflanzenfreunde.com -- Rucola](https://www.pflanzenfreunde.com/garten/kraeutergarten/rucola-salat-pflanze.htm) -- Kuebelanbau; Winterrucola
7. [Mein-garten.info -- Rucola pflanzen](https://mein-garten.info/rucola-pflanzen-pflegen-und-ernten/) -- Companion Planting; Sorten
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
8. [MDPI Agronomy -- Photosynthesis & Quality of Hydroponic Arugula (Eruca sativa Mill.)](https://www.mdpi.com/2073-4395/11/7/1340) -- C3-Photosynthese; Temperaturoptimum (~16.6 degC fuer Photosynthese, ~22 degC fuer Blattflaeche)
9. [Wisconsin Horticulture (UW-Extension) -- Arugula, Eruca sativa](https://hort.extension.wisc.edu/articles/arugula/) -- Standort (volle Sonne/Halbschatten), Boden-pH, Halbschatten bremst Schossen
10. [Johnny's Selected Seeds -- Arugula Key Growing Information](https://www.johnnyseeds.com/growers-library/vegetables/greens/arugula-key-growing-information.html) -- pH 6.0--6.8, Kuehlkultur, Bolting durch Hitze/Photoperiode
11. [Harvest to Table -- Arugula Growing Guide](https://harvesttotable.com/how-to-grow-arugula/) -- Wurzeltiefe (Hauptmasse obere ~15 cm; flach wurzelnd)
12. [ScienceDirect -- Base/upper temperature thresholds for GDD (FAO56rev) Review](https://www.sciencedirect.com/science/article/pii/S037837742500469X) -- Wuchs-GDD-Basistemperatur kuehler Kulturen (Lettuce 3.5--4.5 degC, Brassica/Cole 3--5 degC, Spinat ~4 degC)
13. [PeerJ -- Evaluation of salt tolerance in Eruca sativa accessions](https://peerj.com/articles/9749/) -- Salztoleranz (relativ tolerant; Sortenvariation)
14. [ISHS Acta Horticulturae 1337_15 -- Light compensation point of indoor leafy greens](https://www.ishs.org/ishs-article/1337_15) -- Lichtkompensationspunkt Blattgemuese ~20 umol/m2/s
15. [Penn State Extension -- Hydroponics Nutrient Solution Recipes](https://extension.psu.edu/hydroponics-systems-nutrient-solution-programs-and-recipes) -- Mikronaehrstoff-Richtwerte Blattgemuese (Mn/Zn/Cu/Mo ppm)
16. [West Coast Seeds -- How to Grow Arugula from Seed](https://www.westcoastseeds.com/blogs/wcs-academy/how-to-grow-arugula) -- Kuehlkultur 10--18 degC; Bolting-Trigger Photoperiode > 12--13 h + Bodentemperatur
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
17. [LWG Bayern -- Merkblatt 2168 „Rucola – die Rauke" (2017)](https://www.lwg.bayern.de/mam/cms06/gartenakademie/bilder/2168-2016.pdf) -- Reihenabstand 15 cm, Lage sonnig bis halbschattig
18. [Oregon State University -- Arugula (Oregon Vegetables, 2010)](https://horticulture.oregonstate.edu/oregon-vegetables/arugula-0) -- Pflanzabstand in der Reihe 6–9 in, Reihen 12–15 in
19. [Südtiroler Bauernbund -- Merkblatt Fruchtfolgen im Gemüsebau (2022)](https://sbb.it/public/fileadmin/user_upload/Innovation/Hauptseite_Innovation/INNOProdukte/221123_Fruchtfolge.pdf) -- Zehrerstufe (Salatrauke Schwachzehrer), Kreuzblütler-Anbaupause 4-5 Jahre, Leguminosen als eigene Familie
