# Gelbsenf / Weißer Senf — Sinapis alba

> **Import-Ziel:** Kamerplanter Stammdaten (REQ-001, REQ-003, REQ-004, REQ-010, REQ-013, REQ-022)
> **Erstellt:** 2026-03-11
> **Quellen:** Agrarshop-online Gelbsenf, Samen.de Gelbsenf, Naturadb Sinapis alba, Gartensaatgut.de Gelbsenf

---

## 1. Taxonomie & Stammdaten

### 1.1 Botanische Einordnung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Wissenschaftlicher Name | Sinapis alba | `species.scientific_name` |
| Volksnamen (DE/EN) | Gelbsenf, Weißer Senf; White Mustard, Yellow Mustard | `species.common_names` |
| Familie | Brassicaceae | `species.family` → `botanical_families.name` |
| Gattung | Sinapis | `species.genus` |
| Ordnung | Brassicales | `botanical_families.order` |
| Wuchsform | herb | `species.growth_habit` |
| Pflanzentyp | `green_manure` | `species.kc_plant_type` |
| Wurzeltyp | taproot | `species.root_type` |
| Lebenszyklus | annual | `lifecycle_configs.cycle_type` |
| Photoperiode | long_day | `lifecycle_configs.photoperiod_type` |
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
| Photosynthese-Typ (photosynthesis type) | c3 | `species.photosynthesis_type` |
| GDD-Basistemperatur (base temp, °C) | 0–4 (kühlliebende Brassicaceae; Herbst-Entwicklung ~0 °C, Frühjahr ~4 °C — Wuchs-/Biomasse-GDD, NICHT Keim-Tb von 5 °C) | `species.base_temp` |
| Dormanz erforderlich (dormancy required) | false (einjährig, keine Knospen-/Samenruhe im Kulturzyklus) | `lifecycle_configs.dormancy_required` |
| Vernalisation erforderlich (vernalization required) | false (fakultativer Langtag-Annueller; blüht ohne Kältereiz, Vernalisation steigert nur die Photoperiode-Sensitivität via FLC-Repression) | `lifecycle_configs.vernalization_required` |
| Kritische Tageslänge (critical day length, h) | 10 (klassischer Langtagblüher; bei < 10 h keine Blüteninduktion, maximale Induktion ab ~18 h) | `lifecycle_configs.critical_day_length_hours` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
| USDA Zonen | 2a–9b | `species.hardiness_zones` |
| Frostempfindlichkeit | half_hardy | `species.frost_sensitivity` |
| Winterhärte-Detail | Kälteverträglich bis ca. -5°C; stirbt bei Frost ab (Gründüngungseffekt: Biomasse gefriert zu Mulch); Herbstaussaat bis September möglich | `species.hardiness_detail` |
| Heimat | Mittelmeer, Vorderasien | `species.native_habitat` |
| Allelopathie-Score | 0.3 | `species.allelopathy_score` |
| Nährstoffbedarf-Stufe | light_feeder | `species.nutrient_demand_level` |
| Gründüngung geeignet | true | `species.green_manure_suitable` |

**WICHTIG — Kohlhernie:** Gelbsenf gehört zu den Kreuzblütlern (Brassicaceae) und kann Kohlhernie (Plasmodiophora brassicae) im Boden anreichern! NICHT auf Flächen aussäen, auf denen Kohlgewächse geplant sind. Für Kohlbauern ist Phacelia (Boraginaceae) als Gründüngung besser geeignet.

### 1.2 Aussaat- & Erntezeiten

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vorkultur (Wochen vor letztem Frost) | 0 (Direktsaat; keine Vorkultur) | `species.sowing_indoor_weeks_before_last_frost` |
| Direktsaat nach letztem Frost (Tage) | -14 (kältetolerante Frühaussaat ab April möglich) | `species.sowing_outdoor_after_last_frost_days` |
| Direktsaat-Monate | 4, 5, 6, 7, 8, 9 (Staffelaussaat; letzter Termin Mitte September) | `species.direct_sow_months` |
| Erntemonate | — (Gründüngung wird eingearbeitet; keine Ernte) | `species.harvest_months` |
| Blütemonate | 6, 7, 8, 9 (je nach Aussaatzeitpunkt; gelbe Blüten; Bienenweide) | `species.bloom_months` |

### 1.3 Vermehrung

| Feld | Wert | KA-Feld |
|------|------|---------|
| Vermehrungsmethoden | seed | `species.propagation_methods` |
| Schwierigkeit | easy | `species.propagation_difficulty` |

### 1.4 Toxizität & Allergene

| Feld | Wert | KA-Feld |
|------|------|---------|
| Giftig für Katzen | false | `species.toxicity.is_toxic_cats` |
| Giftig für Hunde | false | `species.toxicity.is_toxic_dogs` |
| Giftig für Kinder | false | `species.toxicity.is_toxic_children` |
| Giftige Pflanzenteile | — (Samen sind Nahrungsmittel; Senfgewürz) | `species.toxicity.toxic_parts` |
| Giftige Inhaltsstoffe | — | `species.toxicity.toxic_compounds` |
| Schweregrad | none | `species.toxicity.severity` |
| Kontaktallergen | true (Senfpollen; Senf-Allergie möglich; Mustard ist großer EU-Allergen) | `species.allergen_info.contact_allergen` |
| Pollenallergen | true (Kreuzblütler-Pollen) | `species.allergen_info.pollen_allergen` |

### 1.5 Rückschnitt

| Feld | Wert | KA-Feld |
|------|------|---------|
| Rückschnitt-Typ | none (Einarbeitung als Gründüngung vor Samenreife) | `species.pruning_type` |
| Rückschnitt-Monate | 7, 8, 9 (vor Einarbeitung) | `species.pruning_months` |

### 1.6 Anbaubedingungen

| Feld | Wert | KA-Feld |
|------|------|---------|
| Topfkultur geeignet | no | `species.container_suitable` |
| Empf. Topfvolumen (L) | — | `species.recommended_container_volume_l` |
| Min. Topftiefe (cm) | — | `species.min_container_depth_cm` |
| Wuchshöhe (cm) | 50–100 | `species.mature_height_cm` |
| Wuchsbreite (cm) | 20–40 | `species.mature_width_cm` |
| Platzbedarf Freiland (cm) | 5–15 (Gründüngung: Breitwurf 2–3 g/m²) | `species.spacing_cm` |
| Indoor-Anbau | no | `species.indoor_suitable` |
| Balkon-/Terrassenanbau | no | `species.balcony_suitable` |
| Gewächshaus empfohlen | false | `species.greenhouse_recommended` |
| Rankhilfe/Stütze nötig | false | `species.support_required` |
| Substrat-Empfehlung (Topf) | — (ausschließlich Freilandkultur) | — |

<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
### 1.7 Umgebungs-Physiologie & Standortqualität

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtkompensationspunkt (light compensation point, PPFD µmol/m²/s) | 20–40 (typische C3-Spanne sonniger Kräuter/Gemüse; kein artspezifischer Messwert für Sinapis alba belegt) <!-- DATEN FEHLEN: artspezifischer LCP-Messwert --> | `species.light_compensation_point_ppfd_min` / `_max` |
| Schatten-/Sonnentoleranz (shade tolerance) | full_sun (bevorzugt volle Sonne; toleriert lichten Halbschatten, aber Blüte/Samenansatz nur in voller Sonne optimal) | `species.shade_tolerance` |
| Effektive Wurzeltiefe (effective root depth, cm) | 30–90 (tiefe Pfahlwurzel/taproot, bodenlockernd; Hauptdurchwurzelung 30–60 cm, Pfahlwurzel bis ~90 cm) | `species.effective_root_depth_cm` |
| Staunässe-Toleranz (waterlogging tolerance) | sensitive (verträgt keine nassen/staunassen Böden; Wurzelfäule- und Krankheitsrisiko bei schlechter Drainage) | `species.waterlogging_tolerance` |
| Salztoleranz-Klasse (salt tolerance class) | moderately_tolerant (toleriert leicht saline und alkalische Böden; in der Literatur als „ähnlich Gerste/barley" eingestuft) | `species.salt_tolerance_class` |
| Salztoleranz ECe-Schwelle (Maas-Hoffman a, dS/m, Substrat-ECe) | — <!-- DATEN FEHLEN: kein artspezifischer Maas-Hoffman-ECe-Schwellenwert für Sinapis alba belegt; Vergleich „ähnlich Gerste" ist qualitativ, kein gemessener Schwellenwert --> | `species.salt_tolerance_ece_threshold_ds_m` |
| Salztoleranz Slope (Maas-Hoffman b, %/dS/m) | — <!-- DATEN FEHLEN: kein artspezifischer Slope-Wert belegt --> | `species.salt_tolerance_slope_pct` |
| Boden-pH-Vorzug (soil pH preference, min–max) | 5.5–7.5 (Optimumbereich; weite Toleranz 4.5–8.2, pH-unempfindlich) | `species.soil_ph_preference` |
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->

<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
### 1.8 Saatgut & Keimung (Seed Profile)

| Feld | Wert | KA-Feld |
|------|------|---------|
| Keimtemperatur min (°C) | <!-- DATEN FEHLEN: keine dual belegte Keim-Kardinaltemperatur (nur Wuchs-GDD-Basis 0–4 °C in §1.1 belegt, das ist nicht dasselbe wie eine Keimtemperaturschwelle) --> | `species.seed_profile.germination_temp_min_c` |
| Keimtemperatur max (°C) | <!-- DATEN FEHLEN: siehe min --> | `species.seed_profile.germination_temp_max_c` |
| Saattiefe (cm) | 0.4–0.5 | `species.seed_profile.sowing_depth_cm` |
| Tage bis Keimung | 4 (Spanne 4–7 Tage) | `species.seed_profile.days_to_germination` |
| Keimfähigkeitsdauer (Jahre) | 4 (Spanne 3–5 Jahre) | `species.seed_profile.seed_viability_years` |
| Licht-/Dunkelkeimer | <!-- DATEN FEHLEN: keine dual belegte Licht-/Dunkelkeimer-Einstufung; eine Studie zeigt lichthemmende Wirkung nur unter Wasserstress, keine generelle Aussage ableitbar --> | `species.seed_profile.light_germination` |
| Tausendkornmasse (g) | 4–7 | `species.seed_profile.thousand_seed_weight_g` |
| Aussaatdichte (Korn/m²) | ca. 300–500 (Gründüngung, berechnet aus Aussaatmenge 2–3 g/m² ÷ TKG 4–7 g; siehe §1.2/§4.2); bei Ölsaatanbau abweichend 70–110 Pflanzen/m² | `species.seed_profile.sowing_density_per_m2` |

**Vorbehandlung:** Keine dokumentierte Vorbehandlung — schnellkeimender Kreuzblütler, keine Stratifikation/Skarifikation in den Quellen genannt.

Quellen (§1.8):
1. [Canadian Food Inspection Agency — The biology of Sinapis alba L. (mustard)](https://inspection.canada.ca/en/plant-varieties/plants-novel-traits/applicants/directive-94-08/biology-documents/sinapis-alba) — TKG 4–6,1 g/1000 Korn
2. [US Patent 7279618 — Seeds, oils and seed meals produced from Sinapis alba](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7279618) — TKG 5–6 g/1000 Korn (großsamig)
3. [Saskatchewan Mustard — Seeding Rate](https://saskmustard.com/production-manual/seeding/seeding-rate/index.html) — Zielbestand 70–110 Pflanzen/m² bei Ölsaatanbau, 7,8–11,2 kg/ha
4. [Fedco Seeds / Chiltern Seeds — White Mustard](https://www.fedcoseeds.com/seeds/yellow-white-mustard-seed-herb-4642) — Keimdauer <1 Woche, Saattiefe 4–5 mm
5. [Mustard Seeds Shelf Life — TexasRealFood](https://discover.texasrealfood.com/food-shelf-life/mustard-seeds) — Senfsaatgut 3–4 Jahre keimfähig
6. [Homestead and Chill — Seed Viability Chart](https://homesteadandchill.com/old-seeds-viability-chart/) — Brassicaceae/Senf bis 4–5 Jahre keimfähig
7. Bestehende §1.2/§4.2-Angabe Aussaatmenge 2–3 g/m² (Gründüngung, bereits im Dokument sourced) als Berechnungsgrundlage
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->

### 1.9 Pflanzabstand und Reihenabstand

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflanzabstand in der Reihe (cm) | <!-- DATEN FEHLEN: Gründüngung per Breitsaat nach Saatstärke (Sämereien-Datenblätter ohne Fachquelle); keine Kammer-/Hochschulquelle gelesen --> | `species.spacing_cm` |
| Reihenabstand (cm) | <!-- DATEN FEHLEN: keine Kammer-/Hochschulquelle mit Reihenabstand gelesen (Händlerangaben zählen nicht) --> | `species.row_spacing_cm` |
| Quelle Abstände | — (keine Fachquelle gelesen) | — |

### 1.10 Lichtbedarf

| Feld | Wert | KA-Feld |
|------|------|---------|
| Lichtanspruch (Standort) | <!-- DATEN FEHLEN: keine Fachquelle zum Lichtanspruch gelesen --> | `species.light_requirement` |
| Schattentoleranz | full_sun | `species.shade_tolerance` |
| Quelle Lichtbedarf | — | — |

---

## 2. Wachstumsphasen

### 2.1 Phasenübersicht

| Phase | Dauer (Tage) | Reihenfolge | Terminal | Ernte erlaubt | Stresstoleranz |
|-------|-------------|-------------|----------|---------------|----------------|
| Keimung | 4–10 | 1 | false | false | high |
| Rosetten-Wachstum | 14–21 | 2 | false | false | high |
| Vegetativ | 14–28 | 3 | false | false | high |
| Blüte (Bienenweide) | 14–28 | 4 | true | false | high |

---

## 3. Düngung & Nährstoffversorgung

### 3.1 Besondere Hinweise zur Düngung

Als Gründüngungspflanze braucht Gelbsenf keine Düngung. Im Gegenteil: Die Pflanze soll den Boden begrünen und Nährstoffe binden. Ihre Stärke ist die extrem schnelle Keimung und Bodenbegrünung — sie schließt Flächen nach Ernte von Frühgemüse. Senf bindet Nährstoffe im Aufwuchs und gibt sie beim Einarbeiten zurück. Die tiefe Pfahlwurzel lockert den Boden.

---

## 4. Pflegehinweise

### 4.1 Care-Profil

| Feld | Wert | KA-Feld |
|------|------|---------|
| Pflege-Stil | outdoor_annual_veg | `care_profiles.care_style` |
| Gießintervall Sommer (Tage) | — (Regen reicht; keine Bewässerung nötig) | `care_profiles.watering_interval_days` |
| Düngeintervall (Tage) | — (kein Dünger) | `care_profiles.fertilizing_interval_days` |
| Schädlingskontroll-Intervall (Tage) | 14 | `care_profiles.pest_check_interval_days` |
| Luftfeuchtigkeitsprüfung | false | `care_profiles.humidity_check_enabled` |

### 4.2 Pflegearbeiten im Jahresverlauf

| Monat | Arbeitsschritt | Beschreibung | Priorität |
|-------|---------------|--------------|-----------|
| Apr–Sep | Direktsaat | Breitwurf 2–3 g/m²; einrechen; kein Abdecken | hoch |
| Jun–Aug | Einarbeitung | Vor Samenreife mulchen und einarbeiten (Schlegelmähder/Spaten) | hoch |
| Aug–Sep | Herbst-Nachsaat | Lücken nach Sommerernte begrünen | mittel |
| Nov | Frost-Einarbeitung | Abgestorbene Biomasse in Boden einarbeiten | niedrig |

---

## 5. Schädlinge & Krankheiten

Gelbsenf ist robust und schnellwüchsig. Als Gründüngungskultur ist der Befall kaum relevant.

### 5.1 Relevante Aspekte

- Kohlhernie (Plasmodiophora brassicae): Gelbsenf kann als Wirtspflanze dienen und Kohlhernie-Sporen im Boden anreichern. NICHT vor Kohlgemüse aussäen!
- Kohlweißling (Pieris spp.): Kann Eier auf Gelbsenf legen; als Lockkulturfunktion genutzt.

---

## 6. Fruchtfolge & Mischkultur

### 6.1 Fruchtfolge-Einordnung

| Feld | Wert |
|------|------|
| Nährstoffbedarf | Schwachzehrer |
| Fruchtfolge-Kategorie | Gründüngung (Brassicaceae) |
| Empfohlene Vorfrucht | Starkzehrer (Kürbis, Mais, Kohlrabi) |
| Empfohlene Nachfrucht | Alles AUSSER Kreuzblütler (kein Kohl!); Hülsenfrüchte, Salat, Möhren ideal |
| Anbaupause (Jahre) | 3–4 Jahre vor/nach Kreuzblütlern auf gleicher Fläche |
| Zehrerstufe | <!-- DATEN FEHLEN: Gründüngung ohne Zehrerklasse in den gelesenen Quellen (NiG Burgenland führt Gelbsenf als Gründünger im Erholungs-Beet) --> |
| Zehrerstufe — Quelle | — |
| Zehrerstufe — Konfidenz | — |
| Stickstofffixierer | <!-- DATEN FEHLEN: keine gelesene Quelle --> |
| Anbaupause (Jahre, Art-Abweichung) | Familienwert gilt (Brassicaceae 4 Jahre); keine artspezifische Quelle gelesen |

### 6.2 Mischkultur — Gute Nachbarn

| Partner | Wissenschaftl. Name | Kompatibilitäts-Score | Nutzen | KA-Edge |
|---------|-------------------|----------------------|--------|---------|
| Phacelia | Phacelia tanacetifolia | 0.8 | Blühende Mischung; Bienenweide | `compatible_with` |
| Buchweizen | Fagopyrum esculentum | 0.8 | Bienenweide; Gründüngungsmix | `compatible_with` |

### 6.3 Mischkultur — Schlechte Nachbarn

| Partner | Wissenschaftl. Name | Grund | Schweregrad | KA-Edge |
|---------|-------------------|-------|-------------|---------|
| Kohl | Brassica oleracea spp. | Gleiche Familie; Kohlhernie-Anreicherung | severe | `incompatible_with` |
| Brokkoli | Brassica oleracea var. italica | Gleiche Familie | severe | `incompatible_with` |

---

## 7. Ähnliche Arten & Alternativen

| Art | Wissenschaftl. Name | Ähnlichkeit | Vorteil gegenüber Gelbsenf |
|-----|-------------------|-------------|---------------------------|
| Phacelia | Phacelia tanacetifolia | Gründüngung | Keine Brassicaceae; universal einsetzbar; stärker Nematoden-hemmend |
| Rotklee | Trifolium pratense | Gründüngung | Stickstoff-Fixierung! Langzeit-Wirkung |
| Buchweizen | Fagopyrum esculentum | Gründüngung + Bienenweide | Essbar; Wärmeliebend; anderes Nährstoffprofil |
| Winterraps | Brassica napus | Gleiche Familie | Überwintert; aber Kohlhernie-Risiko |

---

## 8. CSV-Import-Daten

### 8.1 Species CSV-Zeile

```csv
scientific_name,common_names,family,genus,cycle_type,photoperiod_type,growth_habit,root_type,hardiness_zones,allelopathy_score,native_habitat,container_suitable,indoor_suitable,balcony_suitable,greenhouse_recommended,support_required,nutrient_demand_level,green_manure_suitable,frost_sensitivity,direct_sow_months,bloom_months
Sinapis alba,"Gelbsenf;Weißer Senf;White Mustard;Yellow Mustard",Brassicaceae,Sinapis,annual,long_day,herb,taproot,"2a;2b;3a;3b;4a;4b;5a;5b;6a;6b;7a;7b;8a;8b;9a;9b",0.3,"Mittelmeer, Vorderasien",no,no,no,false,false,light_feeder,true,half_hardy,"4;5;6;7;8;9","6;7;8;9"
```

---

## Quellenverzeichnis

1. [Agrarshop-online Gelbsenf](https://www.agrarshop-online.com/weisser-senf-gelbsenf.php) — Agrarpraxis, Aussaatmengen
2. [Samen.de Gelbsenf Gründüngung](https://samen.de/blog/gruenduengung-mit-senf.html) — Gründüngungspraxis
3. [Naturadb Sinapis alba](https://www.naturadb.de/pflanzen/sinapis-alba/) — Steckbrief
4. [Gartensaatgut.de Gelbsenf](https://www.gartensaatgut.de/anbau-von-krautern/aussaat-und-anbau-gelbsenf/) — Anbauanleitung
<!-- Quelle: Steckbrief-Erweiterung 2026-06 -->
5. [PFAF — Sinapis alba (White Mustard)](https://pfaf.org/user/plant.aspx?LatinName=Sinapis+alba) — Standortansprüche, pH-Toleranz 4.5–8.2, Salztoleranz „ähnlich Gerste", Volllichtbedarf
6. [Useful Temperate Plants — Sinapis alba](https://temperate.theferns.info/plant/Sinapis+alba) — Klima-/Bodenansprüche, pH-Bereich, Salztoleranz, Staunässe-Empfindlichkeit
7. [Kinet/Bernier — *Sinapis alba, a Plant requiring a Single Long Day or a Single Short Day for Flowering*, Nature 236:406 (1972)](https://www.nature.com/articles/236406a0) — Langtag-Charakter, kritische Photoperiode > 10 h, maximale Induktion ab 18 h
8. [D'Aloia et al. — *Gene activation cascade triggered by a single photoperiodic cycle inducing flowering in Sinapis alba*, Plant Journal (2009)](https://onlinelibrary.wiley.com/doi/10.1111/j.1365-313X.2009.03927.x) — Langtag-Blühphysiologie (SaCO/SaFT), kritische Tageslänge ~10 h
9. [Brennan & Smith — *Mustard Cover Crops for Biomass Production and Weed Suppression in the Great Lakes Region*, Agronomy Journal (2015), MSU-Fassung](https://www.canr.msu.edu/foodsystems/uploads/files/mustard-cover.pdf) — GDD-Basis 0 °C (Herbst) / 4 °C (Frühjahr) für Biomasse-Entwicklung von Sinapis alba
10. [Pest Prophet — Mustard Growing Degree Day Model](https://blog.pestprophet.com/how-to-use-the-mustard-growing-degree-day-model/) — Senf-GDD-Modell mit unterer Schwelle 0 °C ab Aussaat
11. [eOrganic — Brassicas and Mustards for Cover Cropping in Organic Farming](https://eorganic.org/node/2554) — Wurzelsystem (tiefe Pfahlwurzel), Standort- und Drainageansprüche
12. [FAO — Annex 1. Crop salt tolerance data](https://www.fao.org/4/y4263e/y4263e0e.htm) — Maas-Hoffman-Methodik (ECe-Schwelle/Slope), Gerste als toleranter Referenzwert (ECe ≈ 8 dS/m)
<!-- /Quelle: Steckbrief-Erweiterung 2026-06 -->
<!-- Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
13. [Canadian Food Inspection Agency — The biology of Sinapis alba L. (mustard)](https://inspection.canada.ca/en/plant-varieties/plants-novel-traits/applicants/directive-94-08/biology-documents/sinapis-alba) — TKG 4–6,1 g/1000 Korn
14. [US Patent 7279618 — Seeds, oils and seed meals produced from Sinapis alba](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7279618) — TKG 5–6 g/1000 Korn
15. [Saskatchewan Mustard — Seeding Rate](https://saskmustard.com/production-manual/seeding/seeding-rate/index.html) — Zielbestand Ölsaatanbau
16. [Mustard Seeds Shelf Life — TexasRealFood](https://discover.texasrealfood.com/food-shelf-life/mustard-seeds) / [Homestead and Chill — Seed Viability Chart](https://homesteadandchill.com/old-seeds-viability-chart/) — Keimfähigkeitsdauer 3–5 Jahre
<!-- /Quelle: Steckbrief-Erweiterung 2026-07 (Seed-Profile-Backfill, Batch 10, Issue #301) -->
