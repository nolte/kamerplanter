# Spezifikation: REQ-002 - Standortverwaltung

```yaml
ID: REQ-002
Titel: Räumliche Platzierung und Standort-Hierarchie
Kategorie: Infrastruktur
Fokus: Beides
Technologie: Python, ArangoDB
Status: Entwurf
Version: 4.9 (Frosttermine der Site mit Herkunft, im Formular editierbar, #3467; vorher 4.8: `site_key` entscheidet die Site-Zugehörigkeit einer Location — Baum, Löschen und Umhängen lesen eine Definition, #2561; vorher 4.7: `orientation` mit 8 Himmelsrichtungen, abgeleitet aus `aspect_deg`; vorher 4.6: REQ-053 v1.4 Welle 0: `bed_*`-Felder superseded, Geometrie statt `dimensions`/`position`, `is_bed`/`supports_layout`, NutrientDemand/PlanRole, kein `tenant_key` auf Location/Slot)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 4.9 | 2026-12-30 | **Frosttermine am Standort eingeben (#3467, Betreiberentscheidung 2026-12-30):** `last_frost_date_avg`, `first_frost_date_avg` und `eisheilige_date` sind im Standort-Formular als Tag und Monat editierbar. Neu und additiv: `last_frost_date_source` / `first_frost_date_source`. Beim Ändern behält ein fehlender Schlüssel den gespeicherten Termin, `null` löscht ihn. Regeln: REQ-015-A §4. |
| 4.8 | 2026-11-16 | **Eine Definition für „die Locations einer Site" (#2561, Betreiberentscheidung D1; #2560):** Das Feld `site_key` einer Location entscheidet, zu welcher Site sie gehört — nicht die `contains`-Kante. Standort-Baum (`GET /sites/{key}/location-tree`), Top-Level-Liste, Site-Löschung und das Freigeben von Beeten beim Löschen einer Beet-Vorlage lesen dieselbe Definition: jede Location, die die Site nennt (beliebige Tiefe, auch ohne Kante), plus Altbestands-Locations ohne `site_key`, die der `contains`-Baum unter der Site erreicht — ohne Tiefenlimit (der Baum war `1..10`, die Vorlagen-Freigabe `1..20`). Wechselt eine Location per `PUT /locations/{key}` Site oder Eltern-Location, wird ihre `contains`-Kante in derselben Transaktion umgehängt. Überlebt eine Kind-Location das Löschen ihrer Eltern-Location (weil sie eine andere Site nennt), wird sie Wurzel ihrer Site (`parent_location_key` entfernt, `contains` von der Site). Migration `v0102` liest bereits das Feld (Zeilen, die eine lebende Site nennen, fasst sie nie an) und bleibt unverändert. Ein Slot wird mit allen aus dem Graphen abgeleiteten Kanten gelöscht (`placed_in`, `log_slot`, `run_planned_at`, `system_has_growbed` blieben vorher stehen). |
| 4.7 | 2026-11-04 | **`Location.orientation` mit 8 Werten (#2667, REQ-053 WP 8.24):** additiv um `northeast`, `southeast`, `southwest`, `northwest` erweitert; bei gesetztem `site_conditions.aspect_deg` wird der Wert abgeleitet (8 Sektoren à 45°, eine Grenze gehört zum Sektor, der dort beginnt), sonst bleibt die manuelle Pflege. |
| 4.6 | 2026-10-15 | **Angleichung an REQ-053 v1.4 (Grafische Garten-/Beetplanung, Welle 0 — Anhang A Issues 4/55):** (a) Die im Business Case (G-003) vorgesehenen Location-Felder `bed_width_cm`, `bed_length_cm`, `bed_orientation`, `bed_type`, `bed_rows`, `row_spacing_cm` sowie `Slot.dimensions_cm` sind **superseded durch REQ-053 §20.8** — sie werden **nicht eingeführt**: Maße liegen in `Location.geometry`/`Slot.geometry`, der Beettyp in `LocationType.is_bed`, Reihen und Reihenabstand am `PlantingRunEntry` (REQ-013). (b) `Location.dimensions` (3-Tupel) und `Slot.position` (row, col) werden in REQ-053 **Welle 1** per Migration M1 in `geometry` + `height_m` bzw. `geometry` + `row_index`/`sequence` überführt und danach **entfernt** (O-01/O-02, D-16). (c) `LocationType` erhält `is_bed` und `supports_layout`; neue System-Seeds `raised_bed`, `planter`, `greenhouse_bed`, `cold_frame` (GP-FR-040, W-016.1) — 14 statt 10 Seeds. (d) `CropRotationPlan.demand_level` wird durch `nutrient_demand` (`NutrientDemand`, 3 Werte) + `plan_role` (`PlanRole`) ersetzt (GP-FR-138/139, Migration M6); `CropRotationValidator.rotation_window_years` Obergrenze 8 (K-004). (e) Explizit festgehalten: `Location` und `Slot` tragen **kein `tenant_key`** — Eigentümer ist die Site, Prädikat `domain/services/location_ownership.py` (E-01, #2107/MT-010). (f) Neuer Abschnitt „Erweitert durch REQ-053" in §5. |
| 4.5 | 2026-10-10 | **Enum-Werte an das Modell angeglichen (#2183):** `Site.type` nennt alle Werte von `SiteType` (+`windowsill`, `balcony`, `grow_tent`). `Location.irrigation_system` nennt an allen drei Stellen (§Datenmodell, `LocationDefinition`, `IrrigationSystem`-Alias) die Werte von `IrrigationSystem` (`manual`, `drip`, `hydro`, `mist`, `nft`, `ebb_flow`); `sprinkler`, `sub_irrigation` und `aeroponics` entfallen. Der Guard `test_spec_literal_discriminators_match_models.py` vergleicht beide Felder jetzt mit dem Code. |
| 4.4 | 2026-07-12 | **GPS-Erfassung per Browser (opt-in):** Standortkoordinaten können zusätzlich zur manuellen Eingabe per Browser-Geolocation-API (`navigator.geolocation`) übernommen werden — permission-gated, nur im sicheren Kontext, mit Graceful Degradation und ohne serverseitige Ortung. Business-Case-Subsektion + DoD-Kriterium ergänzt (Issue #572). |
| 4.3 | 2026-04-27 | **ADR-003 (W-014 Sensor-Retention für Perennials):** `data_classification`-Feld auf Location ergänzt (5 Werte: `indoor_private`, `indoor_public`, `greenhouse`, `outdoor_open`, `unknown`). `extended_retention_optin` als Tenant-Admin-Opt-in für verlängerte Retention. `data_classification_set_at` für Audit. Steuert NFR-011 R-14 Sensor-Retention. Forward-only-Wechsel-Semantik. |
| 4.2 | (vorher) | Wasserquellen-Konfiguration. |

## 1. Business Case

**User Story:** "Als Gärtner möchte ich jede Pflanze einem exakten Platz zuordnen, um Ressourcen präzise zu steuern, Fruchtfolgen einzuhalten und Mikroklimata optimal zu nutzen."

**Beschreibung:**
Das System verwaltet eine **rekursiv verschachtelbare** Standort-Struktur: **Site → Location (beliebig tief) → Slot**. Locations können weitere Locations enthalten (z.B. Haus → Zimmer → Grow Zelt). Slots (Pflanzplätze) sind immer Blatt-Ebene und können an jeder Location-Tiefe angehängt werden.

**Outdoor-Bereich:**
- **Beetflächen** mit GPS-Koordinaten und Himmelsrichtung
- **Freiland-Reihen** mit Pflanzabständen und Wegeplanung
- **Container/Hochbeete** mit mobiler Positionierung

**Indoor-Bereich:**
- **Growzelte** mit Raster-Slot-System und kontrolliertem Klima
- **Hydroponik-Systeme** (NFT, DWC, Aeroponik) mit Nährlösungs-Kreisläufen
- **Vertikale Farmen** mit mehreren Ebenen

**GPS-Erfassung der Standortkoordinaten:**

Die geografischen Koordinaten (`gps_coordinates`, Latitude/Longitude) eines Standorts können auf zwei Wegen erfasst werden:

- **Manuelle Eingabe** von Breiten- und Längengrad — der Standardweg, immer verfügbar.
- **Automatische Ermittlung per Browser** (opt-in): Auf Wunsch übernimmt das System die Koordinaten aus der Geräteposition über die Browser-Geolocation-API (`navigator.geolocation.getCurrentPosition`). Das erspart dem Nutzer das Nachschlagen der Koordinaten in externen Kartendiensten und ist besonders auf Mobilgeräten komfortabel (dort liefert das Gerät meist einen präzisen Fix).

Randbedingungen der Browser-Ermittlung:

- **Nur mit Nutzerfreigabe:** Die Ermittlung erfolgt ausschließlich, wenn Browser und Nutzer die Standortfreigabe erteilen. Ohne Freigabe bleibt die manuelle Eingabe unverändert nutzbar (die Funktion ist reine Komfort-Ergänzung, kein Pflichtweg).
- **Nur im sicheren Kontext:** Die API steht ausschließlich über HTTPS (bzw. `localhost`) und in Browsern mit Geolocation-Unterstützung zur Verfügung; andernfalls wird die Funktion ausgeblendet oder deaktiviert (mit erklärendem Hinweis).
- **Graceful Degradation:** Verweigerte Freigabe (`PERMISSION_DENIED`), nicht ermittelbare Position (`POSITION_UNAVAILABLE`) und Timeouts (`TIMEOUT`) führen zu einer verständlichen, lokalisierten Meldung (DE/EN), ohne bestehende Eingaben zu überschreiben.
- **Keine serverseitige Ortung:** Es findet keine IP- oder serverbasierte Standortbestimmung statt; die Koordinaten stammen ausschließlich vom Endgerät und werden erst nach expliziter Nutzeraktion in den bestehenden `gps_coordinates`-Vertrag (`[lat, lon]`) übernommen. Der Backend-Vertrag bleibt unverändert.

Die so erfassten Koordinaten speisen unverändert die nachgelagerte Nutzung (Hemisphären-Ableitung, Sonnenstandberechnung für `light_type: natural`/`mixed`, sowie Wetter-/Frostfunktionen der weather-relevanten Standorttypen, REQ-046).

**Fruchtfolge-Engine:**
- Tracking der letzten 3-5 Jahre Kulturhistorie pro Standort
- Automatische Warnung bei kritischen Wiederholungen (gleiche Pflanzenfamilie)
- Berücksichtigung von Vor-/Nachfrucht-Effekten und Gründüngung

**Wasserquellen-Konfiguration (Site-Ebene):**

Ein Haushalt hat in der Regel eine Wasserleitung und optional eine Osmoseanlage. Die Wasserquelle bestimmt die Basis-EC, den pH-Wert und die Mineralzusammensetzung des Gießwassers — und damit das verfügbare EC-Budget für Dünger (REQ-004) sowie den CalMag-Korrekturbedarf.

- **Leitungswasser-Profil:** 8 Parameter (EC, pH, Alkalinität/KH, GH, Calcium, Magnesium, Chlor, Chloramin) werden einmalig pro Site hinterlegt und dienen als Default-Grundlage für alle EC-Budget-Berechnungen (REQ-004) und Tankbefüllungen (REQ-014)
- **Osmoseanlage als optionale Ausstattung:** Toggle `has_ro_system` bestimmt, ob Osmosewasser als Mischkomponente verfügbar ist. Wenn aktiviert, kann pro Nährstoffplan (REQ-004) und pro Tankbefüllung (REQ-014) ein Osmose/Leitungswasser-Verhältnis gewählt werden
- **Automatische Basis-Berechnung:** Der `WaterMixCalculator` (REQ-004) berechnet aus dem Mischverhältnis den gewichteten Durchschnitt aller Wasserparameter — das erspart dem Nutzer die manuelle Eingabe pro Mischung
- **Messalter-Tracking:** Das Datum der letzten Wasseranalyse wird erfasst, um veraltete Werte zu erkennen (Soft-Warnung nach 12 Monaten)

<!-- Quelle: Outdoor-Garden-Planner Review G-003, G-004 -->
**Visuelle Beetplanung (Outdoor-Modus):**

> **Superseded durch REQ-053 (v4.6, 2026-10-15):** Die grafische Garten-/Beetplanung ist in **REQ-053 „Grafische Garten-Beetplanung"** vollständig spezifiziert (Geometriemodell §9/§20, Beetverwaltung §10, Pflanzplanung §11, Fruchtfolge/Mischkultur §16). Die hier aufgeführten Punkte bleiben als fachliche Motivation stehen; die in diesem Business Case ursprünglich vorgesehenen Felder `bed_width_cm`, `bed_length_cm`, `bed_orientation`, `bed_type`, `bed_rows`, `row_spacing_cm` (Location) und `dimensions_cm` (Slot) werden **nicht eingeführt** — Auflösung in REQ-053 §20.8.

Freilandgärtner benötigen eine einfache 2D-Darstellung ihrer Beete, um Pflanzen visuell anzuordnen:
- **Beet-Layout:** Rechteckige Beete mit konfigurierbaren Maßen (z.B. 3,0 × 1,2 m)
- **Reihen-Ansicht:** Pflanzen in Reihen mit empfohlenen Pflanzabständen (aus Species-Daten)
- **Mischkultur-Overlay:** Farbliche Markierung guter/schlechter Nachbarn (basierend auf `compatible_with`/`incompatible_with`-Edges, REQ-001)
- **Historische Ansicht:** "Was stand 2024 auf Beet B3?" — Fruchtfolge-Visualisierung pro Beet über mehrere Jahre
- **Drag & Drop:** Pflanzen auf Beete ziehen, System zeigt Mischkultur-Kompatibilität und Pflanzabstände an

**Erweiterter 4-Jahres-Fruchtfolgeplan:**
Das bestehende 3-5-Jahres-Fruchtfolge-Tracking wird um einen expliziten Rotationsplaner erweitert:
- **Nährstoffbedarfs-Rotation:** Starkzehrer → Mittelzehrer → Schwachzehrer → Gründüngung (4-Jahres-Zyklus) — Zehrerstufe = `NutrientDemand` (3 Werte), Gründüngung/Brache = `PlanRole` (REQ-053 §16.3, GP-FR-138)
- **Visuelle Rotationsmatrix:** Tabellarische Übersicht pro Beet × Jahr mit Farbcode (rot = Starkzehrer, gelb = Mittelzehrer, grün = Schwachzehrer, blau = Gründüngung)
- **Planungsvorschläge:** "Beet B3 hatte 2024 Tomaten (Starkzehrer) → 2025: Möhren/Salat (Mittelzehrer) empfohlen"
- **Gründüngung als Fruchtfolge-Glied:** Phacelia, Senf, Lupine, Inkarnatklee als eigenständige Phase im Rotationsplan (Verknüpfung mit REQ-001 `green_manure_suitable`)
- **Vor-/Nachfrucht-Kompatibilität:** Kartoffeln nach Kohl = schlecht; Bohnen vor Kohl = gut (Stickstoff-Fixierung)

## 2. ArangoDB-Modellierung

### Nodes:
- **`:Site`** - Oberste Ebene (z.B. Garten, Gewächshaus, Indoor-Facility)
  - Properties:
    - `name: str`
    - `type: Literal['outdoor', 'greenhouse', 'indoor', 'windowsill', 'balcony', 'grow_tent']` (Enum `SiteType`, #2183; `balcony` zählt wie `outdoor`/`greenhouse` als frost- und wetterrelevant — `OVERWINTERING_SITE_TYPES`/`WEATHER_RELEVANT_SITE_TYPES`, REQ-047/REQ-046 —, `windowsill` und `grow_tent` wie `indoor` als klimatisiert)
    - `gps_coordinates: Optional[tuple[float, float]]` (Latitude, Longitude)
    - `climate_zone: str` (USDA Hardiness Zone)
    - `total_area_m2: float`
    - `last_frost_date_avg: Optional[date]`, `first_frost_date_avg: Optional[date]`, `eisheilige_date: Optional[date]` — durchschnittlicher letzter und erster Frost sowie Eisheilige. Nur Tag und Monat zählen (REQ-015-A §4). Editierbar im Formular bei `outdoor`, `greenhouse` und `balcony`, mit denselben Rechten wie die übrigen Site-Felder
    - `last_frost_date_source: Optional[Literal['manual', 'zone']]`, `first_frost_date_source` — Herkunft des Termins, vom Server gesetzt, nie aus dem Request-Body. `null` neben einem Datum = ältere Angabe unbekannter Herkunft; sie wird wie eine eigene Angabe behandelt und nie automatisch überschrieben (REQ-039)
    - `timezone: str` — IANA-Zeitzone (z.B. "Europe/Berlin"), Default: "UTC"
    - `hemisphere: Literal['northern', 'southern']` — Default: `'northern'`. Automatisch ableitbar aus `gps_coordinates` (Breitengrad ≥ 0 → northern). Bestimmt saisonale Monatszuordnung: Wintermonate Nov–Feb (northern) bzw. Mai–Aug (southern). Wird von REQ-022 CareReminderEngine für `WINTER_MONTHS` und `fertilizing_active_months` genutzt.
    - `water_source: Optional[WaterSource]` — Wasserquellen-Konfiguration (eingebettetes Submodell, siehe unten). Definiert Leitungswasser-Profil und Osmoseanlage für diese Site. Wird von REQ-004 (EC-Budget-Berechnung, CalMag-Korrektur) und REQ-014 (Tankbefüllungs-Defaults) als Basis-Datenquelle referenziert. `null` = keine Wasserquellen-Daten hinterlegt (manuelle Eingabe pro Befüllung).

  **Eingebettete Submodelle für `water_source`:**

  **`WaterSource`** — Container für Wasserquellen-Konfiguration (eingebettet in Site-Dokument, keine eigene Collection):
  - `has_ro_system: bool` (Default: `false`) — Osmoseanlage vorhanden. Wenn `true`, kann pro NutrientPlan (REQ-004) und TankFillEvent (REQ-014) ein Osmose/Leitungswasser-Mischverhältnis gewählt werden.
  - `tap_water_profile: Optional[TapWaterProfile]` — Leitungswasser-Analyse. `null` = noch keine Analyse hinterlegt.
  - `ro_water_profile: Optional[RoWaterProfile]` — Osmosewasser-Restmineralisation. Nur relevant wenn `has_ro_system=true`. `null` = Standard-Defaults (EC 0.02, pH 6.5).

  **`TapWaterProfile`** — Leitungswasser-Analysedaten (eingebettet in WaterSource):
  - `ec_ms: Optional[float]` (ge=0, le=2.0) — Elektrische Leitfähigkeit in mS/cm. Typisch: 0.2–0.8 mS für weiches bis mittleres Wasser, >1.0 mS für sehr hartes Wasser.
  - `ph: Optional[float]` (ge=4.0, le=9.5) — pH-Wert. Typisch: 6.8–8.2 für kommunales Trinkwasser.
  - `alkalinity_ppm: Optional[float]` (ge=0, le=500) — Karbonathärte/Alkalinität (CaCO₃-Äquivalent) in ppm. Bestimmt die pH-Pufferkapazität: weiches Wasser ~30 ppm, hartes Wasser ~250 ppm. Konsistent mit REQ-004 `base_water_alkalinity_ppm` und REQ-014 `alkalinity_ppm`.
  - `gh_ppm: Optional[float]` (ge=0, le=1000) — Gesamthärte in ppm CaCO₃-Äquivalent. Typisch: 0–60 (weich), 60–120 (mittel), 120–180 (hart), >180 (sehr hart). Plausibilitätsprüfung gegen `calcium_ppm` + `magnesium_ppm` (siehe Validierung).
  - `calcium_ppm: Optional[float]` (ge=0, le=500) — Calcium-Konzentration in ppm. Relevant für CalMag-Korrektur (REQ-004): Bereits im Wasser vorhandenes Ca reduziert den CalMag-Supplement-Bedarf.
  - `magnesium_ppm: Optional[float]` (ge=0, le=200) — Magnesium-Konzentration in ppm. Analog zu Calcium für CalMag-Korrektur.
  - `chlorine_ppm: Optional[float]` (ge=0, le=5) — Freies Chlor im Leitungswasser (ppm). Typisch: 0.1–1.0 ppm. Verflüchtigt durch 24h Abstehen. Konsistent mit REQ-014 TankFillEvent `chlorine_ppm` (der dort 0–10 ppm erlaubt, da auch Brunnenwasser etc. abgedeckt wird).
  - `chloramine_ppm: Optional[float]` (ge=0, le=5) — Gebundenes Chlor/Chloramin (ppm). NICHT flüchtig — Ascorbinsäure oder Aktivkohle-Filter nötig. >0.5 ppm tötet Mykorrhiza ab.
  - `measurement_date: Optional[date]` — Datum der letzten Wasseranalyse. Für Messalter-Warnung (>12 Monate).
  - `source_note: Optional[str]` (max_length=500) — Freitext: Herkunft der Daten (z.B. "Stadtwerke München Jahresanalyse 2025", "Eigenmessung API Testsatz").

  **`RoWaterProfile`** — Osmosewasser-Restmineralisation (eingebettet in WaterSource):
  - `ec_ms: float` (ge=0, le=0.2, Default: 0.02) — Rest-EC nach Membran. Typisch: 0.01–0.05 mS bei intakter Membran. >0.05 mS deutet auf Membranverschleiß hin (Soft-Warnung).
  - `ph: float` (ge=3.0, le=8.0, Default: 6.5) — pH des Osmosewassers. Typisch: 5.5–7.0, kann stark schwanken (wenig Pufferkapazität).

  **Validierungsregeln (WaterSource):**
  - **GH-Plausibilitäts-Check:** Wenn `calcium_ppm` und `magnesium_ppm` gesetzt sind, wird die berechnete Gesamthärte (`Ca * 2.497 + Mg * 4.116`) gegen den angegebenen `gh_ppm`-Wert geprüft. Bei >30% Abweichung: Soft-Warnung (kein Hardblock) — "GH-Wert weicht von Ca+Mg-Berechnung ab. Daten prüfen."
  - **Messalter-Warnung:** Wenn `measurement_date` gesetzt und >12 Monate alt: Soft-Warnung — "Wasseranalyse ist über ein Jahr alt. Erneute Messung empfohlen."
  - **RO-Membran-Warnung:** Wenn `has_ro_system=true` und `ro_water_profile.ec_ms > 0.05`: Soft-Warnung — "RO-Membran-EC über 0.05 mS — Membranverschleiß prüfen."
  - **Konsistenz:** `ro_water_profile` wird ignoriert wenn `has_ro_system=false`.

- **`:Location`** - Räumlicher Container (Beet, Zelt, Raum) — rekursiv verschachtelbar
  - **Kein `tenant_key`** (REQ-053 E-01, #2107/MT-010, v4.6): Eine Location gehört über `site_key` ihrer Site; die Mandantenzugehörigkeit prüft der Service ausschließlich über das Site-Anker-Prädikat `domain/services/location_ownership.py`. Ein nie geschriebenes `tenant_key: ""` las sich früher als *global* und war selbst die Leck-Quelle (#706/#1397) — deshalb wird das Feld bewusst **nicht** gestempelt (REQ-053 D-18 revidiert). Dasselbe gilt für `Slot` und `GardenObject` (REQ-053 §20.4).
  - Properties:
    - `name: str` (z.B. "Beet A", "Growzelt 1")
    - `site_key: str` — Referenz auf das Root-Site (wird bei Erstellung vom Eltern-Standort geerbt); **einziger Eigentümer-Anker** (s. o.)
    - `parent_location_key: Optional[str]` — Eltern-Location (`null` = direkt unter Site)
    - `location_type_key: str` — Referenz auf `location_types._key` (nutzerpflegbare Stammdaten, siehe Collection unten)
    <!-- Quelle: ADR-003 / W-014 -->
    - `data_classification: Literal['indoor_private', 'indoor_public', 'greenhouse', 'outdoor_open', 'unknown']` (Default: `'unknown'`) — DSGVO-Risikogruppe für Sensor-Daten an diesem Standort. Steuert Sensor-Retention (NFR-011 R-14). `unknown` wird wie `indoor_private` behandelt (DSGVO-konservativ). Wechsel ist forward-only — bestehende Sensor-Werte behalten ihre ursprüngliche Schutzklasse.
    - `data_classification_set_at: Optional[datetime]` — Zeitpunkt der letzten expliziten Klassifizierungs-Setzung. Wird bei Wechsel aktualisiert. `null` solange `data_classification == 'unknown'`.
    - `extended_retention_optin: bool = False` — Tenant-Admin hat verlängerte Retention für `greenhouse`/`outdoor_open` aktiviert (NFR-011 R-14). Ohne Opt-in greift Default-5y auf Stufe 3.
    <!-- /Quelle: ADR-003 / W-014 -->
    - `depth: int` — Tiefe in der Hierarchie (0 = direkt unter Site), berechnet
    - `path: str` — Materialisierter Pfad für Baum-Abfragen (z.B. `"haus/arbeitszimmer/growzelt1"`)
    - `area_m2: float`
    - `orientation: Optional[Literal['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest']]` — Ausrichtung bei Outdoor-Beeten; bei gesetztem `site_conditions.aspect_deg` daraus abgeleitet (8 Sektoren à 45°, REQ-053 GP-FR-168)
    - `window_orientation: Optional[Literal['north', 'south', 'east', 'west', 'northeast', 'northwest', 'southeast', 'southwest']]` — Himmelsrichtung des Fensters bei Indoor-Locations. Relevant für Zimmerpflanzen-Lichtberechnung: Südfenster ≈ 4–6h direkte Sonne, Nordfenster ≈ nur diffuses Licht. Wird mit `glazing_transmission_factor` kombiniert für DLI-Schätzung (REQ-003).
    - `glazing_transmission_factor: Optional[float]` — Lichttransmission der Verglasung (0.0–1.0). Typisch: Einfachglas 0.85, Doppelverglasung 0.70, Dreifachverglasung 0.60, verschmutztes Fenster 0.50. Default: 0.70 (Standard-Isolierverglasung).
    - `light_type: Literal['natural', 'led', 'hps', 'cmh', 'mixed']`
    - `irrigation_system: Literal['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow']` (Enum `IrrigationSystem`; Primäres Bewässerungssystem — beschreibt die Infrastruktur. Ergänzendes manuelles Gießen per Gießkanne ist immer möglich, auch bei automatischen Systemen, z.B. für organische Dünger, die nicht über Tropfer/Pumpen appliziert werden sollten. Siehe REQ-004 Applikationsmethoden und REQ-014 WateringEvent.)
    - ~~`dimensions: tuple[float, float, float]` (length, width, height in meters)~~ — **wird in REQ-053 Welle 1 entfernt** (O-02, D-16, Issue 56): Migration M1 übernimmt `(l, b)` als `rect`-Geometrie mit `origin = (0,0)` für Locations ohne `geometry` und `h` als `height_m`; alle Leser (Backend + Frontend) werden auf `geometry`/`height_m` umgestellt. Keine Spiegelung, keine zwei Wahrheiten für Maße. Bis zur Migration gilt das Feld als Bestandsfeld ohne dokumentierte Semantik (REQ-053 §3.1).
    - `geometry: Optional[Geometry]` (**neu, REQ-053 §20.1/§20.3**) — eingebetteter Werttyp `{kind ∈ {rect, circle, polygon, point, polyline}, origin, width_m/length_m | radius_m | points, rotation_deg}` im Rahmen des Eltern-Bereichs; Quelle von `area_m2` (bei gesetzter Geometrie berechnet) und `bbox`. Für Zelte, Regale, Beete und Kübel **dasselbe** Modell (REQ-053 §9.2a, O-01).
    - `height_m: Optional[float]` (**neu, REQ-053 GP-FR-043**) — Höhe für `raised_bed`/`planter` (0,1–1,5), kein Pflichtfeld.
    - weitere REQ-053-Felder (additiv, dort spezifiziert): `description`, `notes`, `bed_status` + abgeleiteter `season_state` (§7.4), `sun_exposure ∈ {full_sun, partial_shade, shade, deep_shade, unknown}` (§10.2), `soil_profile` (§15), `irrigation_zone_key` (§14), `pitch_m` (Migrations-Annahme für Alt-Slots, Standard 0,30), `adjacency_factor`, `locked`, `z_order`, `photo_refs`/`cover_photo_ref`
    - `lights_on: Optional[str]` — Uhrzeit Licht-Ein im Format HH:MM (z.B. "06:00")
    - `lights_off: Optional[str]` — Uhrzeit Licht-Aus im Format HH:MM (z.B. "22:00")
    - `use_dynamic_sunrise: bool` — Dynamische Sonnenstandberechnung aus GPS-Koordinaten aktivieren (nur bei `light_type: natural` oder `mixed`)
    <!-- Quelle: Outdoor-Garden-Planner Review G-003 -->
    # Visuelle Beetplanung — SUPERSEDED durch REQ-053 §20.8 (v4.6, 2026-10-15): die folgenden Felder werden NICHT eingeführt.
    - ~~`bed_width_cm: Optional[int]`~~, ~~`bed_length_cm: Optional[int]`~~ → `geometry.width_m`/`length_m`
    - ~~`bed_orientation: Optional[Literal['north_south', 'east_west', 'diagonal']]`~~ → abgeleitet aus `geometry.rotation_deg` + `Site.plan.north_angle_deg` (REQ-053 GP-FR-017)
    - ~~`bed_type: Optional[Literal['ground_bed', 'raised_bed', 'container', 'cold_frame', 'polytunnel']]`~~ → `location_type_key` mit `LocationType.is_bed = true` (s. u.)
    - ~~`bed_rows: Optional[int]`~~, ~~`row_spacing_cm: Optional[int]`~~ → `PlantingRunEntry.layout_strategy = rows` + `row_spacing_cm` (REQ-013); Reihen sind Slots mit `slot_role = row` — Reihen hängen an der Pflanzung, nicht am Beet (REQ-053 D-10)

  **LocationType-Collection (`location_types`):**

  Nutzerpflegbare Stammdaten (CRUD) — analog zu Species/Cultivar. Der Nutzer kann eigene Standort-Typen anlegen (z.B. "Hügelbeet", "Hochbeet", "Frühbeetkasten").

  Document-Collection `location_types`:
  - `_key: str` — Slug-Identifier (z.B. `"garden"`, `"tent"`, `"hugelbeet"`)
  - `name: str` — Anzeigename (z.B. `"Garten"`, `"Grow-Zelt"`, `"Hügelbeet"`)
  - `name_en: Optional[str]` — Englischer Name für i18n
  - `icon: Optional[str]` — MUI-Icon-Name für UI (z.B. `"Park"`, `"Yard"`)
  - `is_indoor: bool` — Unterscheidung indoor/outdoor für kontextabhängige Logik (z.B. Lichtsteuerung)
  - `is_bed: bool` (Default `false`; **neu, REQ-053 GP-FR-040**) — Typ ist ein Beettyp: Beetliste, Beet-Detailseite, Beetstatus (`bed_status`), Bodenprofil und Fruchtfolge-Hinweise hängen daran. **Nicht** `is_bed`: `shelf` (Tisch/Regal trägt Kübel, die selbst `planter` sind — O-09), `tent`, `room`, `garden`, `greenhouse`, `building`, `balcony`, `terrace`.
  - `supports_layout: bool` (Default `false`; **neu, REQ-053 §9.2a, W-016.1**) — Location darf eine Geometrie mit Slot-Layout tragen; `true` für alle `is_bed`-Typen **und** `tent`, `shelf`. Bepflanzen-Dialog, `compute_layout` und Run-Layout hängen an `supports_layout`, nicht an `is_bed`.
  - `is_system: bool` — System-Seed vs. nutzerdefiniert (System-Einträge können nicht gelöscht werden)
  - `sort_order: int` — Reihenfolge in Dropdowns
  - `description: Optional[str]` — Kurzbeschreibung
  - `created_at: datetime`
  - `updated_at: datetime`

  **14 Default-Seed-Einträge** (werden bei Erstinstallation angelegt, `is_system: true`; die vier mit † markierten kommen mit REQ-053 Welle 1/3 hinzu, GP-FR-040):

  | `_key` | `name` | `name_en` | `is_indoor` | `is_bed` | `supports_layout` | `icon` | `sort_order` |
  |--------|--------|-----------|-------------|----------|-------------------|--------|-------------|
  | `garden` | Garten | Garden | `false` | `false` | `false` | `Park` | 10 |
  | `greenhouse` | Gewächshaus | Greenhouse | `false` | `false` | `false` | `Warehouse` | 20 |
  | `building` | Gebäude | Building | `true` | `false` | `false` | `Home` | 30 |
  | `room` | Zimmer | Room | `true` | `false` | `false` | `MeetingRoom` | 40 |
  | `balcony` | Balkon | Balcony | `false` | `false` | `false` | `Balcony` | 50 |
  | `terrace` | Terrasse | Terrace | `false` | `false` | `false` | `Deck` | 60 |
  | `tent` | Grow-Zelt | Grow Tent | `true` | `false` | `true` | `Campaign` | 70 |
  | `bed` | Beet (Bodenbeet) | Bed | `false` | `true` | `true` | `Grass` | 80 |
  | `raised_bed` † | Hochbeet | Raised Bed | `false` | `true` | `true` | `Deck` | 82 |
  | `greenhouse_bed` † | Gewächshausbeet | Greenhouse Bed | `false` | `true` | `true` | `Grass` | 84 |
  | `cold_frame` † | Frühbeet | Cold Frame | `false` | `true` | `true` | `Window` | 86 |
  | `planter` † | Pflanzkübel / Topf-Gruppe | Planter | `false` | `true` | `true` | `Inventory2` | 88 |
  | `shelf` | Regal | Shelf | `true` | `false` | `true` | `Shelves` | 90 |
  | `container` | Topf-/Container-Gruppe | Container Group | `false` | `false` | `false` | `Inventory2` | 100 |

  > **Hinweis zu `planter`/`container`:** `planter` ersetzt `container` fachlich (beweglicher Kübel mit Geometrie, GP-FR-048); der Seed `container` bleibt aus Kompatibilität bestehen, ist aber kein Beettyp. Die Icon-Werte der †-Seeds sind Vorschläge; verbindlich ist `src/backend/app/migrations/seed_location_types.py`. Für `planter`, `tent`, `shelf` ist die Fruchtfolge-Prüfung standardmäßig aus (REQ-053 GP-FR-137 — Substratwechsel ersetzt die Rotation).

  > **Hinweis:** `location_type_key` ist ein einfaches String-Feld (Fremdschlüssel) — keine Edge-Collection nötig, da 1:1-Beziehung ohne Graph-Traversal-Bedarf. Konsistent mit `site_key`, `species_key` etc.

- **`:Slot`** - Einzelner Pflanzplatz
  - **Kein `tenant_key`** (REQ-053 E-01): Eigentümer ist die Site über `location_key → site_key`; Prädikat `location_ownership.py`.
  - Properties:
    - `id: str` (Format: "LOCATION_SLOT_NUMBER", z.B. "TENT01_A1"; REQ-053 GP-FR-064 nutzt dasselbe Format für Layout-Slots, z.B. `BEET03_R2P05`)
    - ~~`position: tuple[int, int]` (Grid-Position oder Reihe/Platz)~~ — **wird in REQ-053 Welle 1 entfernt** (O-01, §9.2a, D-16): Migration M1 leitet für jeden Slot ohne `geometry` einen Punkt `origin = (col × pitch, row × pitch)` mit `pitch = location.pitch_m` (Standard 0,30 m) ab und setzt `geometry_source = migrated_grid`; Sortierungen nutzen danach `row_index`/`sequence`. Keine Spiegelung.
    - `geometry: Optional[Geometry]` (**neu, REQ-053 §20.5**) — Position im beet-/zelt-lokalen Rahmen in Metern; `point` für `slot_role = position`, `polyline` für `row`, `polygon` für `zone`. Für Zelt-Töpfe und Beet-Positionen **dasselbe** Modell (O-01).
    - `slot_role: Literal['position', 'row', 'zone']` (Default `position`; **neu**), `row_index: Optional[int]`, `sequence: Optional[int]`, `geometry_source: Literal['editor', 'layout', 'migrated_grid', 'season_copy']`, `container_volume_l: Optional[float]` (Topfvolumen, W-016), `sown_at: Optional[date]` (Direktsaat, REQ-053 §11.3), `archived_at: Optional[datetime]` (Slot eines abgeschlossenen Runs, GP-FR-055), `planned_spacing_cm: Optional[int]` — alle REQ-053 §20.5
    - `capacity_plants: int` (1 für Einzelkultur, >1 für Mischkultur; bei `slot_role = position` immer 1)
    - `currently_occupied: bool`
    - `last_sanitization: Optional[datetime]`

### Lichtzeiten-Verwaltung (Sunrise/Sunset)

Das System unterstützt die Verwaltung von Lichtzeiten pro Location. Das Verhalten richtet sich nach dem `light_type`:

| `light_type` | Verhalten |
|---|---|
| `natural` | Dynamische Berechnung aus GPS-Koordinaten + Datum mittels SunCalculator. Optional manueller Override durch `lights_on`/`lights_off`. |
| `led`, `hps`, `cmh` | Nutzer setzt `lights_on` und `lights_off` frei (Kunstlicht-Zeitplan). |
| `mixed` | Nutzer setzt Kunstlicht-Zeiten; natürlicher Sonnenstand wird informativ aus GPS berechnet. |

**SunCalculator:**
- Algorithmus: Astronomische Sonnenstandberechnung basierend auf GPS-Koordinaten (Latitude, Longitude), Datum und Zeitzone
- Eingabe: `latitude: float`, `longitude: float`, `date: date`, `timezone: str` (IANA)
- Ausgabe: `sunrise: time`, `sunset: time`, `dawn: time` (bürgerliche Dämmerung), `dusk: time`, `day_length_hours: float`
- Bibliothek: `astral` (Python, MIT-Lizenz)

**Akzeptanzkriterien:**
- Für `light_type=natural`: Sonnenauf-/untergang wird aus GPS + Datum dynamisch berechnet, falls `use_dynamic_sunrise=true`
- Für `light_type=led/hps/cmh`: Nutzer kann `lights_on` und `lights_off` im Format HH:MM setzen
- Für `light_type=mixed`: Kunstlicht-Zeiten werden gepflegt, Sonnenstand informativ angezeigt
- Der PhotoperiodCalculator verwendet `lights_on` aus dem Standort statt des Hardcodes 06:00
- Site-Zeitzone wird bei Sonnenstandberechnung berücksichtigt

- **`:PlantInstance`** - Konkrete Pflanze (aus REQ-001)
  - Properties:
    - `instance_id: str`
    - `planted_on: date`
    - `removed_on: Optional[date]`

- **`:CropRotationPlan`** - Fruchtfolge-Plan
  - Properties:
    - `season: str` (z.B. "2025_Spring")
    - `planned_families: list[str]`
    - `optimization_goal: Literal['nutrient_balance', 'pest_control', 'soil_health']`
    <!-- Quelle: Outdoor-Garden-Planner Review G-004 -->
    # Erweiterter 4-Jahres-Fruchtfolgeplan
    - `year: int` (Planjahr, z.B. 2026)
    - `season_period: Literal['spring', 'summer', 'autumn', 'winter', 'full_year']`
    - ~~`demand_level: Literal['heavy_feeder', 'medium_feeder', 'light_feeder', 'green_manure', 'fallow']`~~ — **ersetzt durch zwei Felder** (REQ-053 §16.3 GP-FR-138/139, Migration M6 `M6_nutrient_demand_split`, v4.6): ein Enum mischte Zehrerstufe und Planrolle.
    - `nutrient_demand: Optional[NutrientDemand]` = `heavy_feeder | medium_feeder | light_feeder` (geplante Zehrerstufe des Jahres; `null` bei `plan_role = fallow`). Dasselbe Enum wie `Species.nutrient_demand` und `BotanicalFamily.typical_nutrient_demand` (REQ-001).
    - `plan_role: PlanRole` = `main_crop | green_manure | fallow` (Default `main_crop`). `fallow` ist der **einzige** Wert ohne Pflanzdurchlauf; `green_manure` verlangt in `planned_species_keys` Arten mit `Species.green_manure_suitable = true`. Dasselbe Enum trägt `PlantingRun.plan_role` (REQ-013). Migration M6: `demand_level ∈ {heavy_feeder, medium_feeder, light_feeder}` → `nutrient_demand` + `plan_role = main_crop`; `green_manure` → `plan_role = green_manure`, `nutrient_demand = null` (eine Gründüngung hat keine eigene Zehrerstufe — korrigiert 2026-10-16, REQ-053 GP-FR-139/GP-ACC-037); `fallow` → `plan_role = fallow`, `nutrient_demand = null`.
    - `planned_species_keys: list[str]` (Geplante Pflanzenarten)
    - `actual_species_keys: Optional[list[str]]` (Tatsächlich angebaut — nachträglich erfasst)
    - `notes: Optional[str]`
    - `created_at: datetime`

- **Edge:** `rotation_for_location`: `CropRotationPlan → Location` (N:1, Rotationsplan für Beet)

### Edges (ArangoDB Edge Collections):
```
contains:        sites/locations → locations           (Rekursive Verschachtelung)
has_slot:        locations → slots
placed_in:       plant_instances → slots
succeeds:        plant_instances → plant_instances     (Fruchtfolge-Kette, Attribut: interval_days)
follows_plan:    locations → crop_rotation_plans
rotation_for_location: crop_rotation_plans → locations  (N:1, Rotationsplan für Beet — Quelle: G-004)
adjacent_to:     slots → slots                         (Nachbarschafts-Beziehungen, Attribut: distance_cm)
```

**ArangoDB-Graph-Definition für `contains`-Edge:**
```json
{
  "edge_collection": "contains",
  "from_vertex_collections": ["sites", "locations"],
  "to_vertex_collections": ["locations"]
}
```
> **Hinweis:** Die `contains`-Edge-Collection akzeptiert sowohl `sites` als auch `locations` als Ausgangspunkt, um die rekursive Standort-Hierarchie abzubilden.

### AQL-Beispiellogik:

**Fruchtfolge-Historie eines Slots (letzte 3 Jahre):**
```aql
// Alle Pflanzen eines Slots mit Spezies und botanischer Familie
// Zeitfenster: letzte 3 Jahre (1095 Tage)
LET slot = DOCUMENT(CONCAT('slots/', @slot_id))
LET cutoff = DATE_SUBTRACT(DATE_NOW(), 1095, 'day')

FOR plant IN plant_instances
    FOR pi_edge IN placed_in
        FILTER pi_edge._from == plant._id AND pi_edge._to == slot._id
        FILTER plant.planted_on > cutoff
        FOR species_edge IN belongs_to_species
            FILTER species_edge._from == plant._id
            LET species = DOCUMENT(species_edge._to)
            FOR family_edge IN belongs_to_family
                FILTER family_edge._from == species._id
                LET family = DOCUMENT(family_edge._to)
                SORT plant.planted_on DESC
                RETURN {
                    family: family.name,
                    planted: plant.planted_on,
                    harvested: plant.removed_on,
                    species: species.scientific_name
                }
```

**Verfügbare Slots fur neue Anpflanzung finden:**
```aql
// Findet alle Slots einer Location, die nicht belegt sind
FOR loc IN locations
    FILTER loc.location_type_key == @location_type_key
    FOR slot IN 1..1 OUTBOUND loc GRAPH 'kamerplanter_graph'
        FILTER IS_SAME_COLLECTION('has_slot', CURRENT_EDGE)
        // Pruefen ob Slot aktuell belegt ist
        LET is_occupied = LENGTH(
            FOR plant IN plant_instances
                FILTER plant.removed_on == null
                FOR pi_edge IN placed_in
                    FILTER pi_edge._from == plant._id AND pi_edge._to == slot._id
                    RETURN 1
        ) > 0
        FILTER NOT is_occupied
        // Letzten abgeschlossenen Anbau finden
        LET last_plant = FIRST(
            FOR plant IN plant_instances
                FILTER plant.removed_on != null
                FOR pi_edge IN placed_in
                    FILTER pi_edge._from == plant._id AND pi_edge._to == slot._id
                    SORT plant.removed_on DESC
                    LIMIT 1
                    RETURN plant
        )
        LET days_fallow = last_plant != null
            ? DATE_DIFF(last_plant.removed_on, DATE_ISO8601(DATE_NOW()), 'day')
            : null
        SORT days_fallow DESC
        RETURN {
            slot_id: slot._key,
            position: slot.position,
            last_used: last_plant.removed_on,
            days_fallow: days_fallow
        }
```

**Fruchtfolge-Validierung vor Anpflanzung:**
```aql
// Prueft ob die geplante Spezies eine kritische Familien-Wiederholung darstellt
LET slot = DOCUMENT(CONCAT('slots/', @slot_id))
LET cutoff = DATE_SUBTRACT(DATE_NOW(), @rotation_window_days, 'day')

// Vorherige Pflanzen im Rotationsfenster mit ihren Familien
LET previous_families = (
    FOR plant IN plant_instances
        FOR pi_edge IN placed_in
            FILTER pi_edge._from == plant._id AND pi_edge._to == slot._id
            FILTER plant.planted_on > cutoff
            FOR v, e IN 2..2 OUTBOUND plant
                GRAPH 'kamerplanter_graph'
                FILTER IS_SAME_COLLECTION('botanical_families', v)
                RETURN DISTINCT {
                    family_name: v.name,
                    rotation_category: v.rotation_category
                }
)

// Familie der geplanten Spezies
LET new_species = FIRST(
    FOR s IN species
        FILTER s.scientific_name == @new_species_name
        FOR family_edge IN belongs_to_family
            FILTER family_edge._from == s._id
            LET fam = DOCUMENT(family_edge._to)
            RETURN { family_name: fam.name, rotation_category: fam.rotation_category }
)

FOR prev_fam IN previous_families
    RETURN {
        same_family: prev_fam.family_name == new_species.family_name,
        previous_category: prev_fam.rotation_category,
        planned_category: new_species.rotation_category,
        rotation_status: prev_fam.family_name == new_species.family_name
            ? 'CRITICAL'
            : (prev_fam.rotation_category == new_species.rotation_category
                ? 'WARNING'
                : 'OK')
    }
```

**Optimale Mischkultur-Nachbarn finden:**
```aql
// Findet Nachbar-Slots und prueft Kompatibilitaet mit geplanter Spezies
LET target_slot = DOCUMENT(CONCAT('slots/', @slot_id))

FOR neighbor IN 1..1 OUTBOUND target_slot adjacent_to
    // Aktuelle Pflanze im Nachbar-Slot
    FOR neighbor_plant IN plant_instances
        FILTER neighbor_plant.removed_on == null
        FOR pi_edge IN placed_in
            FILTER pi_edge._from == neighbor_plant._id AND pi_edge._to == neighbor._id
            // Spezies der Nachbar-Pflanze
            FOR ns_edge IN belongs_to_species
                FILTER ns_edge._from == neighbor_plant._id
                LET neighbor_species = DOCUMENT(ns_edge._to)
                // Geplante Spezies
                LET planned = FIRST(
                    FOR s IN species FILTER s.scientific_name == @planned_species RETURN s
                )
                // Kompatibilitaet pruefen
                LET compat = FIRST(
                    FOR c IN compatible_with
                        FILTER c._from == planned._id AND c._to == neighbor_species._id
                        RETURN c
                )
                LET incompat = FIRST(
                    FOR i IN incompatible_with
                        FILTER i._from == planned._id AND i._to == neighbor_species._id
                        RETURN i
                )
                RETURN {
                    neighbor_slot_id: neighbor._key,
                    neighbor_plant: neighbor_species.common_names[0],
                    compatibility: compat != null ? compat.compatibility_score : 0,
                    incompatibility_reason: incompat != null ? incompat.reason : null
                }
```

### AQL-Beispielqueries (Rekursive Standort-Hierarchie):

**1. Vollständigen Standort-Baum ab Site laden:**
```aql
// Traversiert den gesamten Baum: Site → Locations (beliebige Tiefe) → Slots
FOR site IN sites
    FILTER site._key == @site_key
    LET tree = (
        FOR v, e, p IN 1..10 OUTBOUND site
            GRAPH 'kamerplanter_graph'
            OPTIONS { order: "bfs", uniqueVertices: "global" }
            FILTER IS_SAME_COLLECTION('contains', e) OR IS_SAME_COLLECTION('has_slot', e)
            RETURN { vertex: v, edge: e, depth: LENGTH(p.edges) }
    )
    RETURN {
        site: site,
        locations: (FOR t IN tree FILTER IS_SAME_COLLECTION('locations', t.vertex) RETURN t),
        slots: (FOR t IN tree FILTER IS_SAME_COLLECTION('slots', t.vertex) RETURN t)
    }
```

**2. Alle Slots eines Standorts inkl. Kind-Standorte:**
```aql
// Findet alle Slots unterhalb einer Location (z.B. alle Plätze im "Arbeitszimmer")
FOR v, e, p IN 1..10 OUTBOUND CONCAT('locations/', @location_key)
    GRAPH 'kamerplanter_graph'
    OPTIONS { uniqueVertices: "global" }
    FILTER IS_SAME_COLLECTION('contains', e) OR IS_SAME_COLLECTION('has_slot', e)
    FILTER IS_SAME_COLLECTION('slots', v)
    RETURN {
        slot: v,
        path_names: (FOR vertex IN p.vertices[* FILTER IS_SAME_COLLECTION('locations', CURRENT)] RETURN vertex.name)
    }
```

**3. Breadcrumb-Pfad eines Standorts auflösen:**
```aql
// Traversiert rückwärts zum Root-Site für Breadcrumb-Navigation
// Ergebnis z.B.: ["Zuhause", "Haus", "Arbeitszimmer", "Grow Zelt 1"]
FOR v, e, p IN 0..10 INBOUND CONCAT('locations/', @location_key)
    GRAPH 'kamerplanter_graph'
    OPTIONS { uniqueVertices: "path" }
    FILTER IS_SAME_COLLECTION('contains', e) OR e == null
    PRUNE IS_SAME_COLLECTION('sites', v)
    RETURN v.name
```

**4. Freie Slots in einem Teilbaum finden:**
```aql
// Findet alle unbelegten Slots unter einem Standort (z.B. freie Plätze im Arbeitszimmer-Bereich)
FOR v, e, p IN 1..10 OUTBOUND CONCAT('locations/', @location_key)
    GRAPH 'kamerplanter_graph'
    OPTIONS { uniqueVertices: "global" }
    FILTER IS_SAME_COLLECTION('slots', v)
    LET is_occupied = LENGTH(
        FOR plant IN plant_instances
            FILTER plant.removed_on == null
            FOR pe IN placed_in
                FILTER pe._from == plant._id AND pe._to == v._id
                RETURN 1
    ) > 0
    FILTER NOT is_occupied
    RETURN {
        slot_id: v._key,
        slot_name: v.id,
        parent_location: LAST(p.vertices[* FILTER IS_SAME_COLLECTION('locations', CURRENT)]).name,
        last_sanitization: v.last_sanitization
    }
```

## 3. Technische Umsetzung (Python)

### Logik-Anforderungen:

**1. Fruchtfolge-Engine:**
```python
from datetime import datetime, timedelta
from typing import Literal, Optional
from pydantic import BaseModel, Field

class CropRotationValidator(BaseModel):
    """Validiert Fruchtfolge-Konformität vor Anpflanzung"""

    rotation_window_years: int = Field(default=3, ge=1, le=8)  # Obergrenze 8 statt 5 (REQ-053 GP-FR-131, K-004); Fallback, wenn BotanicalFamily.rotation_pause_years / Species.rotation_pause_years (REQ-001) fehlen
    family_repeat_penalty: float = Field(default=1.0, ge=0, le=1.0)
    nutrient_demand_balance: bool = True

    def validate_planting(
        self,
        slot_id: str,
        planned_species: str,
        previous_crops: list[dict],  # [{family, planted_on, nutrient_demand}]
        db  # python-arango StandardDatabase
    ) -> tuple[bool, str, dict]:
        """
        Returns: (is_valid, message, recommendations)
        """
        window_start = datetime.now() - timedelta(days=365 * self.rotation_window_years)

        # Prüfe auf Familien-Wiederholung
        recent_families = [
            crop['family'] for crop in previous_crops
            if crop['planted_on'] > window_start
        ]

        # Hole Familie der geplanten Spezies (AQL)
        cursor = db.aql.execute("""
            FOR s IN species
                FILTER s.scientific_name == @species_name
                FOR edge IN belongs_to_family
                    FILTER edge._from == s._id
                    LET f = DOCUMENT(edge._to)
                    RETURN { family: f.name, demand: f.typical_nutrient_demand }
        """, bind_vars={'species_name': planned_species})

        result = next(cursor, None)

        if not result:
            return False, "Spezies nicht in Datenbank", {}

        planned_family = result['family']
        planned_demand = result['demand']

        # KRITISCH: Gleiche Familie in Rotation
        if planned_family in recent_families:
            last_occurrence = max([
                crop['planted_on'] for crop in previous_crops
                if crop['family'] == planned_family
            ])
            years_since = (datetime.now() - last_occurrence).days / 365

            return False, (
                f"KRITISCH: {planned_family} wurde vor {years_since:.1f} Jahren "
                f"am gleichen Standort angebaut. Empfohlener Abstand: {self.rotation_window_years} Jahre."
            ), self._get_alternative_families(planned_family, db)

        # WARNUNG: Nährstoff-Ungleichgewicht
        if self.nutrient_demand_balance:
            recent_demands = [crop['nutrient_demand'] for crop in previous_crops[-2:]]
            if all(d == 'heavy' for d in recent_demands) and planned_demand == 'heavy':
                return True, (
                    "WARNUNG: Drei aufeinanderfolgende Starkzehrer. "
                    "Erwäge Gründüngung oder Schwachzehrer."
                ), {}

        return True, "Fruchtfolge OK", {}

    def _get_alternative_families(self, current_family: str, db) -> dict:
        """Schlägt alternative Pflanzenfamilien vor"""
        cursor = db.aql.execute("""
            FOR current IN botanical_families
                FILTER current.name == @family_name
                FOR v, e, p IN 1..2 OUTBOUND current
                    GRAPH 'kamerplanter_graph'
                    FILTER IS_SAME_COLLECTION('rotation_after', e)
                    LIMIT 5
                    RETURN {
                        family: v.name,
                        demand: v.typical_nutrient_demand
                    }
        """, bind_vars={'family_name': current_family})

        return {'alternatives': list(cursor)}
```

**2. Slot-Kapazitäts-Manager:**
```python
from typing import Optional
from pydantic import BaseModel, field_validator

class SlotCapacityCalculator(BaseModel):
    """Berechnet optimale Pflanzendichte basierend on Slot-Dimensionen"""

    slot_area_m2: float = Field(gt=0)
    plant_spacing_cm: int = Field(ge=10, le=200)
    plant_diameter_cm: int = Field(ge=5, le=150)
    cultivation_system: Literal['soil', 'hydro', 'aeroponic', 'vertical']

    @field_validator('plant_spacing_cm')
    @classmethod
    def validate_spacing(cls, v, info):
        plant_diam = info.data.get('plant_diameter_cm', 0)
        if v < plant_diam:
            raise ValueError("Pflanzabstand muss mindestens Pflanzendurchmesser entsprechen")
        return v

    def calculate_capacity(self) -> dict:
        """
        Berechnet maximale Pflanzenanzahl pro Slot
        """
        area_cm2 = self.slot_area_m2 * 10000

        # Effektive Fläche pro Pflanze (Quadratisch angeordnet)
        space_per_plant_cm2 = self.plant_spacing_cm ** 2

        # Basis-Kapazität
        base_capacity = int(area_cm2 / space_per_plant_cm2)

        # System-spezifische Modifikatoren
        system_multipliers = {
            'soil': 1.0,
            'hydro': 1.2,  # Dichtere Bepflanzung möglich
            'aeroponic': 1.3,
            'vertical': 2.5  # Mehrere Ebenen
        }

        adjusted_capacity = int(base_capacity * system_multipliers[self.cultivation_system])

        # Optimalbereich (80-90% der Max-Kapazität für Luftzirkulation)
        optimal_min = int(adjusted_capacity * 0.8)
        optimal_max = int(adjusted_capacity * 0.9)

        return {
            'max_capacity': adjusted_capacity,
            'optimal_range': (optimal_min, optimal_max),
            'spacing_cm': self.plant_spacing_cm,
            'area_per_plant_m2': space_per_plant_cm2 / 10000,
            'cultivation_system': self.cultivation_system
        }
```

**3. Hydro-System-Monitor:**
```python
from datetime import datetime, timedelta

class HydroSystemMonitor(BaseModel):
    """Spezielle Überwachung für hydroponische Systeme"""

    system_type: Literal['dwc', 'nft', 'ebb_flow', 'aeroponics', 'drip']
    reservoir_volume_liters: float
    plant_count: int
    target_ph: float = Field(ge=4.0, le=8.0)
    target_ec_ms: float = Field(ge=0.5, le=3.5)

    def calculate_monitoring_frequency(self, current_phase: str) -> dict:
        """
        Bestimmt Mess-Intervalle basierend auf System-Typ und Phase
        """

        # Basis-Frequenz nach System-Typ
        base_intervals = {
            'dwc': 12,  # Stunden
            'nft': 8,
            'ebb_flow': 12,
            'aeroponics': 4,  # Kritischstes System
            'drip': 24
        }

        base_interval = base_intervals[self.system_type]

        # Phase-spezifische Modifikatoren
        phase_multipliers = {
            'germination': 1.0,
            'seedling': 0.8,  # Häufiger messen
            'vegetative': 1.0,
            'flowering': 0.6,  # Kritische Phase
            'harvest': 1.2
        }

        multiplier = phase_multipliers.get(current_phase, 1.0)
        adjusted_interval = base_interval * multiplier

        # Warnung bei kleinen Reservoirs
        if self.reservoir_volume_liters / self.plant_count < 5:
            adjusted_interval *= 0.5
            warning = "WARNUNG: Reservoir zu klein - erhöhte Instabilität"
        else:
            warning = None

        return {
            'measurement_interval_hours': adjusted_interval,
            'daily_measurements': int(24 / adjusted_interval),
            'warning': warning,
            'parameters': ['pH', 'EC', 'temperature', 'dissolved_oxygen']
        }

    def calculate_solution_change_schedule(
        self,
        last_change: datetime,
        ec_drift: float,
        ph_drift: float
    ) -> dict:
        """Berechnet wann Nährlösung gewechselt werden sollte"""

        # Basis-Wechselintervall nach System
        base_change_days = {
            'dwc': 7,
            'nft': 10,
            'ebb_flow': 14,
            'aeroponics': 7,
            'drip': 21
        }

        days_since_change = (datetime.now() - last_change).days
        scheduled_change_days = base_change_days[self.system_type]

        # Früher wechseln bei Drift
        critical_drift = (abs(ph_drift) > 0.5) or (abs(ec_drift) > 0.3)

        if critical_drift:
            recommended_change = datetime.now()
            reason = "Kritische Parameter-Drift erkannt"
        elif days_since_change >= scheduled_change_days:
            recommended_change = datetime.now()
            reason = "Regulärer Wechsel-Zeitpunkt erreicht"
        else:
            recommended_change = last_change + timedelta(days=scheduled_change_days)
            reason = "Auf Plan"

        return {
            'next_change_date': recommended_change,
            'days_until_change': (recommended_change - datetime.now()).days,
            'reason': reason,
            'current_age_days': days_since_change,
            'max_age_days': scheduled_change_days
        }
```

### Datenvalidierung:
```python
from typing import Literal, Optional, Tuple
from pydantic import BaseModel, field_validator, Field, model_validator
from datetime import date

class LocationTypeDefinition(BaseModel):
    """Nutzerpflegbare Stammdaten für Standort-Typen (CRUD)"""

    name: str = Field(min_length=1, max_length=100, description="Anzeigename (z.B. 'Garten', 'Hügelbeet')")
    name_en: Optional[str] = Field(None, max_length=100, description="Englischer Name für i18n")
    icon: Optional[str] = Field(None, max_length=50, description="MUI-Icon-Name (z.B. 'Park', 'Yard')")
    is_indoor: bool = Field(description="Indoor/Outdoor-Unterscheidung für kontextabhängige Logik")
    # REQ-053 GP-FR-040 / §9.2a (v4.6)
    is_bed: bool = Field(default=False, description="Beettyp: Beetliste, Beetstatus, Bodenprofil, Fruchtfolge-Hinweise")
    supports_layout: bool = Field(default=False, description="Geometrie + Slot-Layout erlaubt (is_bed-Typen, tent, shelf)")
    is_system: bool = Field(default=False, description="System-Seed (true) vs. nutzerdefiniert (false)")
    sort_order: int = Field(default=0, ge=0, description="Reihenfolge in Dropdowns")
    description: Optional[str] = Field(None, max_length=500)

    # _key wird auto-generiert aus name (slugify) oder manuell gesetzt


MAX_LOCATION_DEPTH = 5  # Empfohlene maximale Verschachtelungstiefe (konfigurierbar, kein harter Fehler)

class LocationDefinition(BaseModel):
    """Definition eines Anbau-Standorts — rekursiv verschachtelbar"""

    name: str = Field(min_length=1, max_length=100)
    site_key: str = Field(description="Referenz auf das Root-Site (geerbt vom Eltern-Standort)")
    parent_location_key: Optional[str] = Field(
        None, description="Eltern-Location (null = direkt unter Site)"
    )
    location_type_key: str = Field(description="Referenz auf location_types._key")
    depth: int = Field(ge=0, description="Tiefe in der Hierarchie (0 = direkt unter Site), berechnet")
    path: str = Field(
        description="Materialisierter Pfad für Baum-Abfragen, z.B. 'haus/arbeitszimmer/growzelt1'"
    )
    area_m2: float = Field(gt=0, le=10000)
    orientation: Optional[Literal['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest']] = None
    light_type: Optional[Literal['natural', 'led', 'hps', 'cmh', 'mixed']] = Field(
        None, description="Wenn nicht gesetzt, wird vom Eltern-Standort geerbt (Runtime)"
    )
    irrigation_system: Optional[Literal['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow']] = Field(
        None, description="Wenn nicht gesetzt, wird vom Eltern-Standort geerbt (Runtime)"
    )
    # dimensions: Optional[Tuple[float, float, float]]  — ENTFÄLLT in REQ-053 Welle 1 (O-02, M1): ersetzt durch geometry + height_m
    geometry: Optional["Geometry"] = None  # REQ-053 §20.1 (Pydantic-Werttyp, dort definiert)
    height_m: Optional[float] = Field(None, ge=0.1, le=1.5)  # REQ-053 GP-FR-043
    # bed_width_cm / bed_length_cm / bed_orientation / bed_type / bed_rows / row_spacing_cm:
    # NICHT einführen — superseded durch REQ-053 §20.8
    gps_coordinates: Optional[Tuple[float, float]] = Field(None)
    climate_zone: Optional[str] = Field(None, regex=r'^\d{1,2}[a-b]$')

    @field_validator('gps_coordinates')
    @classmethod
    def validate_coordinates(cls, v):
        if v is not None:
            lat, lon = v
            if not (-90 <= lat <= 90):
                raise ValueError("Latitude muss zwischen -90 und 90 liegen")
            if not (-180 <= lon <= 180):
                raise ValueError("Longitude muss zwischen -180 und 180 liegen")
        return v

    @model_validator(mode='after')
    def validate_depth_warning(self):
        """Warnung bei Überschreitung der empfohlenen Tiefe"""
        if self.depth > MAX_LOCATION_DEPTH:
            import warnings
            warnings.warn(
                f"Verschachtelungstiefe {self.depth} überschreitet Empfehlung von {MAX_LOCATION_DEPTH}"
            )
        return self

class SlotDefinition(BaseModel):
    """Einzelner Pflanzplatz"""

    id: str = Field(regex=r'^[A-Z0-9]+_[A-Z0-9]+$')  # Format: LOCATION_POSITION
    # position: Tuple[int, int]  — ENTFÄLLT in REQ-053 Welle 1 (O-01, M1): ersetzt durch geometry + row_index/sequence
    geometry: Optional["Geometry"] = None  # REQ-053 §20.5: point | polyline (row) | polygon (zone)
    slot_role: Literal['position', 'row', 'zone'] = 'position'
    row_index: Optional[int] = Field(None, ge=0)
    sequence: Optional[int] = Field(None, ge=0)
    geometry_source: Optional[Literal['editor', 'layout', 'migrated_grid', 'season_copy']] = None
    capacity_plants: int = Field(ge=1, le=20)
    # dimensions_cm: NICHT einführen — superseded durch Slot.geometry (REQ-053 §20.8)

    @field_validator('id')
    @classmethod
    def validate_slot_format(cls, v):
        if '_' not in v:
            raise ValueError("Slot-ID muss Format LOCATION_POSITION haben")
        return v.upper()

# Werte des Code-Enums `IrrigationSystem` (#2183) — `sprinkler`, `sub_irrigation`
# und `aeroponics` kennt das Modell nicht.
IrrigationSystem = Literal['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow']
```

### API-Endpoints für LocationType-Stammdaten:

```
GET    /api/v1/location-types          — Alle Typen auflisten (sortiert nach sort_order)
POST   /api/v1/location-types          — Neuen Typ anlegen
GET    /api/v1/location-types/{key}    — Einzelnen Typ abrufen
PUT    /api/v1/location-types/{key}    — Typ aktualisieren
DELETE /api/v1/location-types/{key}    — Typ löschen (nur wenn is_system=false UND nicht in Verwendung)
```

**Lösch-Schutz-Validierung:**
```python
def validate_location_type_deletion(location_type_key: str, repository) -> None:
    """Prüft ob ein LocationType gelöscht werden darf."""
    location_type = repository.get_location_type(location_type_key)

    # System-Typen sind geschützt
    if location_type.is_system:
        raise PermissionError("System-Typen können nicht gelöscht werden")  # HTTP 403

    # Referenzielle Integrität prüfen
    usage_count = repository.count_locations_by_type(location_type_key)
    if usage_count > 0:
        raise ConflictError(
            f"Typ wird von {usage_count} Location(s) verwendet"
        )  # HTTP 409
```

### Validierungsregeln (Rekursive Standort-Hierarchie):

**1. Zirkuläre Referenzen verhindern:**
Beim Erstellen oder Updaten einer Location muss sichergestellt werden, dass kein Zyklus entsteht. Der Service traversiert die Eltern-Kette aufwärts und prüft, ob die Ziel-Location bereits im Pfad vorkommt.

```python
def validate_no_circular_reference(location_key: str, new_parent_key: str, repository) -> bool:
    """
    Traversiert die Eltern-Kette von new_parent_key aufwärts.
    Wenn location_key gefunden wird → Zirkularität → Fehler.
    """
    current = new_parent_key
    visited = set()
    while current is not None:
        if current == location_key:
            raise ValueError(f"Zirkuläre Referenz: {location_key} ist bereits Vorfahre von {new_parent_key}")
        if current in visited:
            raise ValueError("Korrupte Hierarchie: Zyklus in Eltern-Kette erkannt")
        visited.add(current)
        parent = repository.get_location(current)
        current = parent.parent_location_key if parent else None
    return True
```

**2. Site-Konsistenz:**
Der `site_key` eines Kind-Standorts muss mit dem `site_key` des Eltern-Standorts übereinstimmen. Wird automatisch beim Erstellen gesetzt:

```python
def resolve_site_key(parent_location_key: Optional[str], explicit_site_key: str, repository) -> str:
    """Stellt sicher, dass site_key mit der Eltern-Kette konsistent ist."""
    if parent_location_key is not None:
        parent = repository.get_location(parent_location_key)
        if parent.site_key != explicit_site_key:
            raise ValueError(
                f"Site-Inkonsistenz: Eltern-Location gehört zu Site '{parent.site_key}', "
                f"aber '{explicit_site_key}' wurde angegeben"
            )
    return explicit_site_key
```

**3. Tiefenlimit (Soft):**
- Empfohlene maximale Tiefe: 5 Ebenen (konfigurierbar via `MAX_LOCATION_DEPTH`)
- Überschreitung erzeugt eine Warnung, keinen harten Fehler
- UI zeigt Hinweis ab Tiefe > `MAX_LOCATION_DEPTH`

**4. Slot-Platzierung:**
- Slots können an jeder Location-Ebene hängen, nicht nur an Blättern
- Ein Raum kann gleichzeitig Slots und Kind-Locations haben

**5. Properties-Vererbung (optional-override Pattern):**
Einige Location-Properties werden vom Eltern-Standort geerbt, wenn nicht explizit gesetzt:
- `light_type`: Grow Zelt erbt von Room, wenn nicht überschrieben
- `irrigation_system`: gleiches Prinzip
- `orientation`: Zimmer erbt von Gebäude

Die Vererbung wird **nicht** in der DB gespeichert, sondern zur Laufzeit im Service-Layer aufgelöst:

```python
def resolve_inherited_property(location: LocationDefinition, prop: str, repository) -> Optional[str]:
    """Löst vererbte Properties auf, indem die Eltern-Kette traversiert wird."""
    current = location
    while current is not None:
        value = getattr(current, prop, None)
        if value is not None:
            return value
        if current.parent_location_key is None:
            break
        current = repository.get_location(current.parent_location_key)
    return None
```

**6. Kaskadierendes Löschen:**
Beim Löschen einer Location werden alle Kind-Locations und deren Slots rekursiv gelöscht. Vor dem Löschen wird geprüft, ob belegte Slots im Teilbaum existieren:

> **Site-Zugehörigkeit (v4.8, #2561, D1).** Welche Locations zu einer Site gehören, entscheidet ihr `site_key` —
> eine Definition für Baum, Top-Level-Liste, Site-Löschung und Vorlagen-Freigabe: jede Location, die die Site
> nennt, plus Altbestands-Locations ohne `site_key`, die der `contains`-Baum unter der Site erreicht (ohne
> Tiefenlimit). Eine Kind-Location, die eine *andere* Site nennt, gehört nicht zum gelöschten Teilbaum: sie bleibt,
> verliert `parent_location_key` und hängt danach als Wurzel an ihrer Site. Ein `PUT /locations/{key}`, das Site
> oder Eltern-Location ändert, hängt die `contains`-Kante in derselben Transaktion um. Jede Location- und
> Slot-Löschung entfernt alle Kanten, die der Graph an diesen Collections enden lässt (abgeleitet aus
> `GRAPH_EDGE_DEFINITIONS`, nicht von Hand gelistet; Guard `tests/unit/guards/test_deletes_reach_their_derived_edges.py`).

```python
def validate_cascading_delete(location_key: str, repository) -> list[str]:
    """
    Prüft ob der Teilbaum löschbar ist (keine aktiven Pflanzen).
    Gibt Liste aller betroffenen Slot-IDs zurück.
    """
    # AQL: Alle Slots im Teilbaum finden
    affected_slots = repository.find_slots_in_subtree(location_key)
    occupied = [s for s in affected_slots if s.currently_occupied]
    if occupied:
        raise ValueError(
            f"Kann nicht löschen: {len(occupied)} belegte Slots im Teilbaum "
            f"({', '.join(s.id for s in occupied[:3])}...)"
        )
    return [s.id for s in affected_slots]
```

### Beispiel-Daten (Rekursive Standort-Hierarchie):

```
Site: "Zuhause" (indoor, Klimazone 8a, GPS: 52.52°N 13.405°E)
├── Location: "Garten" (location_type_key=garden, depth=0, path="garten")
│   └── Slot: GARTEN_1, GARTEN_2, ...
└── Location: "Haus" (location_type_key=building, depth=0, path="haus")
    ├── Location: "Wohnzimmer" (location_type_key=room, depth=1, path="haus/wohnzimmer")
    ├── Location: "Schlafzimmer" (location_type_key=room, depth=1, path="haus/schlafzimmer")
    └── Location: "Arbeitszimmer" (location_type_key=room, depth=1, path="haus/arbeitszimmer")
        ├── Location: "Grow Zelt 1" (location_type_key=tent, depth=2, path="haus/arbeitszimmer/growzelt1")
        │   dimensions: 120×120×200cm, light_type=led, irrigation_system=manual
        │   ├── Slot: GROWZELT1_1 (pos 0,0)
        │   ├── Slot: GROWZELT1_2 (pos 0,1)
        │   └── Slot: GROWZELT1_3 (pos 1,0)
        └── Location: "Grow Zelt 2" (location_type_key=tent, depth=2, path="haus/arbeitszimmer/growzelt2")
            dimensions: 60×60×160cm, light_type=led, irrigation_system=manual
            ├── Slot: GROWZELT2_1 (pos 0,0)
            └── Slot: GROWZELT2_2 (pos 0,1)
```

**ArangoDB-Dokumente (Auszug):**
```json
// sites collection
{ "_key": "zuhause", "name": "Zuhause", "type": "indoor", "climate_zone": "8a" }

// location_types collection (Seed-Daten, is_system: true)
{ "_key": "garden", "name": "Garten", "name_en": "Garden", "is_indoor": false, "is_system": true, "icon": "Park", "sort_order": 10 }
{ "_key": "greenhouse", "name": "Gewächshaus", "name_en": "Greenhouse", "is_indoor": false, "is_system": true, "icon": "Warehouse", "sort_order": 20 }
{ "_key": "building", "name": "Gebäude", "name_en": "Building", "is_indoor": true, "is_system": true, "icon": "Home", "sort_order": 30 }
{ "_key": "room", "name": "Zimmer", "name_en": "Room", "is_indoor": true, "is_system": true, "icon": "MeetingRoom", "sort_order": 40 }
{ "_key": "balcony", "name": "Balkon", "name_en": "Balcony", "is_indoor": false, "is_system": true, "icon": "Balcony", "sort_order": 50 }
{ "_key": "terrace", "name": "Terrasse", "name_en": "Terrace", "is_indoor": false, "is_system": true, "icon": "Deck", "sort_order": 60 }
{ "_key": "tent", "name": "Grow-Zelt", "name_en": "Grow Tent", "is_indoor": true, "is_system": true, "icon": "Campaign", "sort_order": 70 }
{ "_key": "bed", "name": "Beet", "name_en": "Bed", "is_indoor": false, "is_system": true, "icon": "Grass", "sort_order": 80 }
{ "_key": "shelf", "name": "Regal", "name_en": "Shelf", "is_indoor": true, "is_system": true, "icon": "Shelves", "sort_order": 90 }
{ "_key": "container", "name": "Topf-/Container-Gruppe", "name_en": "Container Group", "is_indoor": false, "is_system": true, "icon": "Inventory2", "sort_order": 100 }

// locations collection
{ "_key": "garten", "name": "Garten", "site_key": "zuhause", "parent_location_key": null, "location_type_key": "garden", "depth": 0, "path": "garten" }
{ "_key": "haus", "name": "Haus", "site_key": "zuhause", "parent_location_key": null, "location_type_key": "building", "depth": 0, "path": "haus" }
{ "_key": "arbeitszimmer", "name": "Arbeitszimmer", "site_key": "zuhause", "parent_location_key": "haus", "location_type_key": "room", "depth": 1, "path": "haus/arbeitszimmer" }
{ "_key": "growzelt1", "name": "Grow Zelt 1", "site_key": "zuhause", "parent_location_key": "arbeitszimmer", "location_type_key": "tent", "depth": 2, "path": "haus/arbeitszimmer/growzelt1", "dimensions": [1.2, 1.2, 2.0], "light_type": "led", "irrigation_system": "manual" }
{ "_key": "growzelt2", "name": "Grow Zelt 2", "site_key": "zuhause", "parent_location_key": "arbeitszimmer", "location_type_key": "tent", "depth": 2, "path": "haus/arbeitszimmer/growzelt2", "dimensions": [0.6, 0.6, 1.6], "light_type": "led", "irrigation_system": "manual" }

// contains edge collection
{ "_from": "sites/zuhause", "_to": "locations/garten" }
{ "_from": "sites/zuhause", "_to": "locations/haus" }
{ "_from": "locations/haus", "_to": "locations/arbeitszimmer" }
{ "_from": "locations/arbeitszimmer", "_to": "locations/growzelt1" }
{ "_from": "locations/arbeitszimmer", "_to": "locations/growzelt2" }

// has_slot edge collection
{ "_from": "locations/growzelt1", "_to": "slots/GROWZELT1_1" }
{ "_from": "locations/growzelt1", "_to": "slots/GROWZELT1_2" }
{ "_from": "locations/growzelt1", "_to": "slots/GROWZELT1_3" }
{ "_from": "locations/growzelt2", "_to": "slots/GROWZELT2_1" }
{ "_from": "locations/growzelt2", "_to": "slots/GROWZELT2_2" }
```

## 4. Authentifizierung & Autorisierung

> **Hinweis (SEC-H-001):** Dieser Abschnitt wurde nachträglich ergänzt, um die Auth-Anforderungen
> gemäß REQ-023 (Authentifizierung) und REQ-024 (Mandantenverwaltung) zu dokumentieren.

**Standardregel:** Alle Endpunkte dieses Dokuments erfordern Anmeldung und Mitgliedschaft im
adressierten Mandanten, sofern nicht anders angegeben.

> **Vokabular:** Diese Tabelle folgt dem verbindlichen Schema aus **REQ-049 §3.3** und wurde nach
> den Migrationsregeln aus **REQ-049 §3.4** umgeschrieben. Die früheren Werte `Mitglied` und
> `Admin` sind dort ausdrücklich **verboten**: `Mitglied` umfasst den Beobachter und erlaubte in
> der Spalte „Schreiben" jeder Zeile dem Beobachter das Schreiben — im Widerspruch zu REQ-024.
> `Admin` stand überwiegend für „darf löschen" (jetzt **Nur Leitung**) und an den übrigen Stellen
> für Mandantenverwaltung (**Verwaltung**), technische Konfiguration (**Technik**) oder globale
> Stammdaten (**Plattform-Admin**). Die Spalte „Schreiben" ist nach §3.3 in **Anlegen** und
> **Ändern** aufgeteilt. Bei Widerspruch gilt REQ-049.

| Ressource | Lesen | Anlegen | Ändern | Löschen | Sonderaktionen |
|-----------|-------|---------|--------|---------|----------------|
| Sites | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Locations | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Slots | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Substrates | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| LocationTypes (System-Stammdaten) | Alle Rollen, auch ohne Mandant | Plattform-Admin | Plattform-Admin | Plattform-Admin | Globaler Katalog — mandantenübergreifend, §3.4 |

## 5. Abhängigkeiten

**Erforderliche Module:**
- REQ-001 (Stammdaten): Species und BotanicalFamily für Fruchtfolge
- ArangoDB Geo-Index für räumliche Queries bei GPS-Koordinaten

**Wird benötigt von:**
- REQ-019 (Substrat): Slot-Zuordnung via `filled_with`-Edge
- REQ-003 (Phasen): Slot-Belegung für Ressourcen-Zuweisung
- REQ-004 (Düngung): Location-Kontext für Düngeereignisse
- REQ-005 (Sensorik): Slot-Position für Sensor-Zuordnung
- REQ-006 (Tasks): Standort-spezifische Aufgaben
- REQ-010 (IPM): Standort-Historie für Schädlings-Muster
- REQ-004 (Düngung): **HOCH** — `WaterSource.tap_water_profile` als Default-Basis für `base_water_ec_ms`, `base_water_alkalinity_ppm` und CalMag-Korrektur im `WaterMixCalculator`
- REQ-014 (Tankmanagement): **HOCH** — Location für Tank-Zuordnung, `irrigation_system` für Pflicht-Validierung; `WaterSource` als Default-Quelle in der Wasserquellen-Kaskade für TankFillEvent-Felder
- REQ-013 (Pflanzdurchlauf): Location für `run_at_location`; Slots für `run_planned_at` (geplante Belegung mit Zeitfenster) und `placed_in`

### Erweitert durch REQ-053 (Grafische Garten-/Beetplanung)

REQ-002 **bleibt Quelle der Hierarchie** (Site → Location → Slot, LocationTypes, `adjacent_to`). REQ-053 v1.4 erweitert sie additiv und löst die hier ehemals vorgesehenen Beetfelder auf (REQ-053 §2.4, §20.8). Verbindlich ist bei Widerspruch REQ-053 für alles, was Geometrie, Beetverwaltung, Pflanzplanung im Beet und Pflegeprotokoll betrifft.

| Bereich | REQ-002 (Bestand) | REQ-053 (Erweiterung) | Wo |
|---------|-------------------|-----------------------|----|
| Maße einer Location | `dimensions` (3-Tupel, ohne Semantik) | `geometry` (Werttyp `Geometry`) + `height_m`; `dimensions` wird in Welle 1 **entfernt** (M1, O-02) | §20.1, §20.3, §20.8 |
| Position eines Slots | `position: (row, col)` als Rasterzelle | `geometry` im beet-/zelt-lokalen Rahmen in Metern + `row_index`/`sequence`; `position` wird in Welle 1 **entfernt** (M1, O-01) — ein Modell für Zelt **und** Beet | §9.2a, §20.5 |
| Beettyp | `bed_type` (Business Case) | `LocationType.is_bed`; Seeds `bed`, `raised_bed`, `planter`, `greenhouse_bed`, `cold_frame` | GP-FR-040 |
| Layout-Fähigkeit | — | `LocationType.supports_layout` (`is_bed`-Typen + `tent`, `shelf`) | §9.2a, W-016.1 |
| Reihen/Reihenabstand | `bed_rows`, `row_spacing_cm` am Beet | `PlantingRunEntry.layout_strategy`/`row_spacing_cm` (REQ-013); Slots mit `slot_role = row` | GP-FR-060, D-10 |
| Beet-Ausrichtung | `bed_orientation` | abgeleitet aus `geometry.rotation_deg` + `Site.plan.north_angle_deg` | GP-FR-017 |
| Site-Plan | — | `Site.plan {boundary, north_angle_deg, scale, background, terrain}` | §20.2 |
| Beetstatus | — | `Location.bed_status` (Lebenszyklus) + abgeleiteter `season_state` | §7.4, D-19 |
| Standortmerkmale | `orientation`, `frost_exposed` | `sun_exposure` (5 Stufen), `microclimate`, `wind_exposure`, `access_sides` | §10.2 |
| Boden | kein Träger-Entity | `Location.soil_profile` | §15 |
| Gartenobjekte | — | Collection `garden_objects` (Wege, Bäume, Wasserquellen …), Edge `has_garden_object` | §20.4 |
| Nachbarschaft | `adjacent_to` manuell/programmatisch | aus Slot-Geometrie abgeleitet (Adjacency-Engine), manuelle Kanten bleiben | GP-FR-130 |
| Fruchtfolge | `CropRotationValidator` je Slot, `demand_level` | Beet-Ebene `validate_planting_in_location`, `NutrientDemand` + `PlanRole`, `rotation_pause_years` je Familie/Art, `rotation_window_years` ≤ 8; für `planter`/`tent`/`shelf` standardmäßig aus | §16.3, GP-FR-131/137/138 |
| Bewässerung | `irrigation_system`, `tank_key` | `irrigation_zones` + `Location.irrigation_zone_key` | §14 |
| Pflegeprotokoll | verteilt | `care_events` (eigene Collection, `entity_type = location` erste Klasse) | §13 |
| Mandant | — | **kein `tenant_key`** auf Location/Slot/GardenObject; Site-Anker `location_ownership` | E-01, §22.3 |

## 6. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **Hierarchische Struktur:** Site → Location (rekursiv) → Slot voll implementiert
- [ ] **Rekursive Location-Hierarchie:** Location unterstützt beliebige Verschachtelungstiefe via `parent_location_key`
- [ ] **Zirkularitäts-Prüfung:** Zirkuläre Referenzen werden beim Erstellen/Updaten verhindert
- [ ] **Site-Konsistenz:** `site_key` wird automatisch vom Eltern-Standort geerbt und validiert
- [ ] **Standort-Baum:** Vollständiger Standort-Baum per AQL-Graph-Traversal ladbar
- [ ] **Teilbaum-Slots:** Alle Slots eines Teilbaums effizient abfragbar
- [ ] **Breadcrumb-Pfad:** Breadcrumb-Pfad für jeden Standort generierbar
- [ ] **LocationType-CRUD:** Nutzer kann eigene Standort-Typen anlegen, bearbeiten und löschen
- [ ] **LocationType-System-Seed:** 10 vordefinierte Typen (garden, greenhouse, building, room, balcony, terrace, tent, bed, shelf, container) werden bei Erstinstallation als `is_system=true` angelegt; mit REQ-053 kommen `raised_bed`, `planter`, `greenhouse_bed`, `cold_frame` hinzu (14), jeder Seed trägt `is_bed` und `supports_layout` (GP-FR-040, §9.2a)
- [ ] **Kein `tenant_key` auf Location/Slot:** Mandantenzugehörigkeit wird ausschließlich über das Site-Anker-Prädikat `location_ownership` geprüft (REQ-053 E-01, #2107); Guard `tests/unit/guards/test_keyed_service_writes_take_the_tenant.py`
- [ ] **LocationType-Lösch-Schutz:** System-Typen (`is_system=true`) können nicht gelöscht werden (HTTP 403)
- [ ] **LocationType-Referenzielle Integrität:** Typen, die von Locations referenziert werden, können nicht gelöscht werden (HTTP 409)
- [ ] **LocationType-Dropdown:** LocationType-Dropdown im Create/Edit-Dialog zeigt alle verfügbaren Typen (sortiert nach `sort_order`)
- [ ] **LocationType-Indoor/Outdoor:** Typ-Eigenschaft `is_indoor` steuert kontextabhängige UI-Logik (z.B. Lichtsteuerung)
- [ ] **Kaskadierendes Löschen:** Funktioniert über beliebige Verschachtelungstiefe mit Prüfung auf belegte Slots
- [ ] **Eine Site-Zugehörigkeit (v4.8, #2561):** Standort-Baum und Site-Löschung umfassen dieselben Locations (`site_key` entscheidet; Tiefe > 10 und Locations ohne `contains`-Kante eingeschlossen); eine per `PUT` umgehängte Location zieht ihre `contains`-Kante mit und erscheint weder im Baum der alten Site noch wird sie mit ihr gelöscht (`tests/integration/test_site_location_ownership.py`)
- [ ] **Slot-Löschung mit abgeleiteten Kanten (v4.8, #2560):** Kein Kantentyp, den der Graph an `slots` enden lässt, überlebt den gelöschten Slot (`tests/integration/test_slot_edge_cleanup.py`)
- [ ] **Properties-Vererbung:** `light_type`, `irrigation_system`, `orientation` werden bei Bedarf vom Eltern-Standort geerbt
- [ ] **Slot-ID-Generierung:** Automatische Generierung eindeutiger IDs nach Schema
- [ ] **Fruchtfolge-Validierung:** 3-Jahres-Historie wird bei Anpflanzung geprüft
- [ ] **Kapazitätsberechnung:** Automatische Berechnung optimaler Pflanzendichte
- [ ] **Hydro-Monitoring:** Spezielle Überwachungslogik für NFT, DWC, Aero-Systeme
- [ ] **Nachbarschafts-Graph:** ADJACENT_TO-Beziehungen für Mischkultur-Analyse
- [ ] **GPS-Integration:** Outdoor-Beete mit Koordinaten für Sonnenstand-Berechnung
- [ ] **GPS-Browser-Erfassung (opt-in):** Nutzer kann die Standortkoordinaten im Site-Formular (Anlegen + Bearbeiten) per Browser-Geolocation (`navigator.geolocation`) übernehmen — nur mit Nutzerfreigabe und im sicheren Kontext (HTTPS/`localhost`), mit Graceful Degradation bei verweigert/nicht verfügbar/Timeout und unveränderter manueller Eingabe; keine serverseitige Ortung
- [ ] **Slot-Verfügbarkeit:** Echtzeit-Status "belegt/frei" mit Last-Used-Datum
- [ ] **Sanitärungs-Tracking:** Letzte Desinfektion pro Slot dokumentiert
- [ ] **Mischkultur-Planer:** Kompatibilitäts-Check mit benachbarten Slots
- [ ] **Vertical-Farming:** Support für mehrere Ebenen (z-Koordinate)
- [ ] **Mobile-Erfassung:** QR-Codes für Slots zur schnellen Identifikation
- [ ] **WaterSource auf Site:** `water_source` als optionales eingebettetes Submodell auf Site-Dokument speicher-/lesbar
- [ ] **TapWaterProfile:** 8 Wasserparameter (EC, pH, Alkalinität, GH, Ca, Mg, Chlor, Chloramin) + Messdatum + Freitext speicher-/lesbar
- [ ] **RoWaterProfile:** Rest-EC und pH des Osmosewassers speicher-/lesbar, Defaults (0.02 mS, pH 6.5) bei Nicht-Angabe
- [ ] **GH-Plausibilitäts-Check:** Soft-Warnung bei >30% Abweichung zwischen angegebenem GH und berechnetem GH (Ca*2.497 + Mg*4.116)
- [ ] **Messalter-Warnung:** Soft-Warnung wenn `measurement_date` >12 Monate alt
- [ ] **RO-Membran-Warnung:** Soft-Warnung wenn `ro_water_profile.ec_ms > 0.05 mS`
- [ ] **has_ro_system Toggle:** Boolean-Flag steuert Sichtbarkeit des RO-Profils und Verfügbarkeit des Mischverhältnisses in REQ-004/REQ-014

### Testszenarien:

**Szenario 1: Fruchtfolge-Kritische Wiederholung**
```
GIVEN: Slot "BEET_A_ROW1" hatte 2023 Tomaten, 2024 Paprika (beide Solanaceae)
WHEN: Nutzer plant Aubergine (Solanaceae) für 2025
THEN:
  - System blockiert Anpflanzung
  - Zeigt Warnung: "KRITISCH: Solanaceae 3 Jahre in Folge"
  - Schlägt Alternativen vor: Fabaceae (Bohnen), Brassicaceae (Kohl)
```

**Szenario 2: Hydroponik Parameter-Drift**
```
GIVEN: DWC-System, letzte Messung pH 5.8, aktuelle Messung pH 7.2
WHEN: System berechnet Monitoring-Frequenz
THEN:
  - Empfohlene Nährlösungs-Wechsel: SOFORT
  - Messfrequenz erhöht auf 4h (statt 12h)
  - Alert: "Kritische pH-Drift: +1.4 Einheiten"
```

**Szenario 3: Kapazitäts-Optimierung**
```
GIVEN: Growzelt 120x120cm, Cannabis, 30cm Pflanzabstand
WHEN: System berechnet optimale Belegung
THEN:
  - Max Kapazität: 16 Pflanzen (4x4 Grid)
  - Optimal: 12-14 Pflanzen (für Luftzirkulation)
  - Warnung wenn >14: "Überbelegung erhöht Schimmel-Risiko"
```

**Szenario 4: 5-Ebenen-Standort-Hierarchie**
```
GIVEN: Site "Zuhause" mit verschachtelter Struktur:
       Zuhause > Haus > Arbeitszimmer > Grow Zelt 1 > (Slots)
WHEN: Nutzer lädt den vollständigen Standort-Baum für "Zuhause"
THEN:
  - Baum enthält alle 5 Ebenen (Site + 4 Location-Ebenen + Slots)
  - Jeder Standort hat korrekten depth-Wert (Haus=0, Arbeitszimmer=1, Grow Zelt=2)
  - Materialisierte Pfade stimmen (z.B. "haus/arbeitszimmer/growzelt1")
  - Alle Slots unter Grow Zelt 1 und 2 sind im Ergebnis enthalten
```

**Szenario 5: Zirkuläre Referenz verhindern**
```
GIVEN: Location "Arbeitszimmer" (parent: "Haus"), Location "Haus" (parent: null)
WHEN: Nutzer versucht "Haus" als Kind von "Arbeitszimmer" zu setzen
       (parent_location_key von "Haus" → "Arbeitszimmer")
THEN:
  - System lehnt die Änderung ab
  - Fehlermeldung: "Zirkuläre Referenz: 'Haus' ist bereits Vorfahre von 'Arbeitszimmer'"
  - Bestehende Hierarchie bleibt unverändert
```

**Szenario 6: Teilbaum-Slot-Abfrage**
```
GIVEN: "Arbeitszimmer" enthält "Grow Zelt 1" (3 Slots) und "Grow Zelt 2" (2 Slots)
       Slot GROWZELT1_1 ist belegt, alle anderen frei
WHEN: Nutzer sucht freie Slots unter "Arbeitszimmer"
THEN:
  - Ergebnis enthält 4 freie Slots (GROWZELT1_2, GROWZELT1_3, GROWZELT2_1, GROWZELT2_2)
  - GROWZELT1_1 wird nicht angezeigt (belegt)
  - Jeder Slot zeigt seinen Eltern-Standort-Namen (z.B. "Grow Zelt 1")
```

**Szenario 7: Kaskadierendes Löschen mit Belegungs-Check**
```
GIVEN: "Arbeitszimmer" mit 2 Kind-Locations (Grow Zelte) und 5 Slots insgesamt
       Slot GROWZELT1_1 ist belegt (aktive Pflanze)
WHEN: Nutzer versucht "Arbeitszimmer" zu löschen
THEN:
  - System blockiert das Löschen
  - Fehlermeldung: "Kann nicht löschen: 1 belegter Slot im Teilbaum (GROWZELT1_1)"
  - Keine Daten werden gelöscht
```

---

**Hinweise für RAG-Integration:**
- Keywords: Standort, Slot, Fruchtfolge, Hydroponik, Kapazität, Rotation, Hierarchie, Verschachtelung, LocationType, location_types, Stammdaten, CRUD, Teilbaum, Breadcrumb
- Technische Begriffe: ArangoDB Geo-Index, GPS-Koordinaten, NFT, DWC, Aeroponik, EC-Drift, Graph-Traversal, AQL, materialisierter Pfad, kaskadierendes Löschen
- Verknüpfung: Zentral für REQ-019, REQ-003, REQ-004, REQ-005, REQ-010, REQ-014
