# Spezifikation: REQ-005 - Hybrid-Sensorik

```yaml
ID: REQ-005
Titel: Hybrid-Sensorik & Home Assistant Integration
Kategorie: Monitoring
Fokus: Beides
Technologie: Python, Home Assistant API, MQTT, TimescaleDB
Status: Entwurf
Version: 2.16 (#3460, F-60: Quelle der Alarmschwellen je Phase in §3 richtiggestellt); 2.15 (#3460: Alarmschwellen je Phase sind nicht gebaut, Quelle wäre REQ-003 §3a); 2.14 (F-30: die Prognoseregel für Gieß-Erinnerungen ist gestrichen, gemessener Regen wirkt über REQ-037 §3.4); 2.13 (#3243: Neuberechnen nach dem Löschen dauerhaft vorgemerkt und im Hintergrund nachgeholt); 2.12 (#3140 / F-16: Löschen von Messwerten berechnet seinen Zeitraum in den Stunden- und Tageswerten neu); 2.11 (#2934: Wetterabruf im Abrufintervall, Frost und Bewässerung nach jedem erfolgreichen Abruf und täglich); 2.10 (#2112 / MT-015: Single-Household-Instanz, HA-Entity-Freigaben je Mandant); 2.9 (Rechte-Tabelle auf REQ-049 §3.3/§3.4 umgestellt)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 2.16 | 2026-12-31 | **#3460 (F-60):** Auch das Modell `PhaseAlertProfile` (§3) nennt jetzt die geltenden Phasenziele nach REQ-003 §3a als Quelle; ein `PhaseControlProfile` hat keine eigenen mehr (REQ-018 v1.8). Es ist weiterhin nicht gebaut. |
| 2.15 | 2026-12-31 | **#3460 (F-58):** Phasenabhängige Alarmschwellen sind nicht gebaut. Als ihre Quelle war `PhaseControlProfile` genannt; es sind die geltenden Phasenziele nach REQ-003 §3a, eigene Werte des Gartens eingeschlossen. |
| 2.14 | 2026-12-26 | **F-30 (#3266, Betreiberentscheidung 2026-12-10: nur gemessener Regen verschiebt):** Die Regel „mehr als 5 mm Regen vorhergesagt → Gieß-Erinnerung unterdrücken oder verschieben“ ist gestrichen, mit dem Task `adjust_watering_reminders`, dem Hinweis „Es regnet — Gießen wahrscheinlich nicht nötig“ und Szenario 9. Sie war nie gebaut. An ihre Stelle tritt das Verschieben nach der Bodenwasser-Bilanz (REQ-037 §3.4). |
| 2.13 | 2026-12-09 | **#3243 (Betreiberentscheidung: Outbox in TimescaleDB):** Das Löschen von Messwerten schreibt die Neuberechnungs-Fenster in derselben Transaktion in die Tabelle `aggregate_refresh_outbox` (Migration 004); der Beat `catch_up_aggregate_refreshes` (alle 5 Minuten) holt sie nach und wiederholt ein gescheitertes Neuberechnen. Ersetzt die Grenze aus v2.12 „Zeitraum geht bei gescheitertem Neuberechnen verloren“; Sensor-Löschen und Mandantenlöschung warten nicht mehr auf das Neuberechnen. Rollback und Aufräumlauf eines Imports berechnen weiterhin vor der Rückkehr neu. Eine Rohwert- oder Stundenwert-Policy ohne lesbares `drop_after` blockiert das Löschen nicht mehr (außer beim Import-Rollback), sondern das Nachholen. Nach dem Review: Reihenfolge „nie versucht, dann am längsten nicht versucht“ (scheiternde Zeilen halten neuere nicht auf), Warnung `aggregate_refresh_pending_stuck` ab dem fünften Fehlversuch, keine Dead-Letter-Ablage, Zeitlimit zählt keinen Fehlversuch; Advisory-Lock zwischen der Messwert-Phase eines Imports und jedem Nachholen (gemessen: ein Nachholen zwischen zwei Seiten des Imports hinterließ einen falschen Stundenwert in der Überlappung); Migration 004 nur beim Start der API. Nach dem zweiten Review: Sperre exklusiv (Importe schreiben ihre Messwerte nacheinander), Warten mit Heartbeat und Obergrenze, Prüfung der Sperrverbindung je Seite, das weiche Zeitlimit bricht das laufende Statement ab und zählt eine Unterbrechung (`interrupted_count`), Neuberechnen der Policy-Fenster am Ende des Imports. Nach dem dritten Review: Das weiche Zeitlimit einer Mandantenlöschung (`resume_tenant_erasures`, `run_tenant_erasure`) unterbricht das sofortige Neuberechnen eines gescheiterten Imports wie das Nachholen (Unterbrechung statt Fehlversuch, der Task endet); Zeitpunkt, Fristen, Stichtage und Policy-Reichweite liest der Import erst, wenn er die Sperre hält. |
| 2.12 | 2026-12-09 | **#3140 / F-16 (Betreiberentscheidung F, 2026-11-28):** Neuer Abschnitt „Löschen von Messwerten“ in §3: Das Löschen der Messwerte eines Sensors oder eines Mandanten entfernt Rohwerte, Stunden- und Tageswerte und berechnet danach den gelöschten Zeitraum an **einer** Stelle im Datenzugriff gezielt neu, Stundenwerte nur innerhalb der Rohwert-, Tageswerte nur innerhalb der Stundenwert-Aufbewahrung. Vorher blieb der Zeitraum in TimescaleDB vorgemerkt; ein späteres Neuberechnen darüber hätte Stunden- und Tageswerte anderer Mandanten löschen können. Gilt auch für Rollback und Aufräumlauf eines Mandanten-Imports (REQ-056 §8.4 Schritt 7). Nach dem Review von PR #3242: Fensterende an der Grenze der Refresh-Policy, unlesbare Retention-Policy als Fehler, ehrliche Grenzen der Zusage bei gescheitertem Neuberechnen, `metadata` der Erfassung höchstens 131072 Zeichen und 32 Ebenen (`422`, Verhaltensänderung für API-Nutzer). |
| 2.11 | 2026-11-22 | **#2934:** `fetch_weather_forecasts` läuft nicht mehr täglich um 06:00, sondern im Abrufintervall `fetch_interval_hours` (Minimum und Default 6 h, stündliche Fälligkeitsprüfung) und auf Anstoß des Plattform-Admins; Frost-Frühwarnung und Bewässerungsbedarf folgen jedem erfolgreichen Abruf und laufen zusätzlich täglich als Sicherheitsnetz. Maßgeblich ist REQ-046 §3.6a. |
| 2.10 | 2026-10-05 | **#2112 / MT-015 umgesetzt (Betreiberentscheidung Modell A, 2026-10-04).** Neuer §4c: Kamerplanter ist mit **einer** Home-Assistant-Instanz verbunden (Single-Household-Instanz, ein Token des Betreibers für alle Mandanten). Welche Entitäten dieser Instanz ein Mandant nutzen darf, legt der Plattform-Admin je Mandant fest (`tenant_ha_entity_grants`). Anlegen/Ändern von Sensor, Aktor (REQ-018), Wetterquelle (REQ-046) und HA-Benachrichtigungsziel (REQ-030) mit nicht freigegebener Entität → `422 HA_ENTITY_NOT_GRANTED` (wertfrei). Live-Lesen, Ingest, Tank-Sync, Regelkreis und Wetterabruf überspringen nicht freigegebene Entitäten (Zähler im Log, nie Entity-ID oder Wert). Die Entity-Listen der Instanz (`/ha/weather-entities`, `/ha/sensor-entities`, `/tanks/ha-entities`) verlangen jetzt `technical` und enthalten nur freigegebene Entitäten. Bestand: Migration v0084 gibt jede vorher referenzierte Entität dem referenzierenden Mandanten frei. Im Light-Modus gibt das Binden die Entität frei (kein Admin-Bereich). §4a korrigiert: die HA-Verbindung ist installationsweit und wird vom Plattform-Admin eingerichtet, nicht von jedem Nutzer für sich. Rechte-Tabelle §4 um Entity-Liste und Freigaben ergänzt. |
| 2.7 | 2026-04-27 | **ADR-003 (W-014 Sensor-Retention für Perennials):** Klassifizierungs-getriebener Drop-Chunks-Job `enforce_classified_sensor_retention` ergänzt — differenzierte Retention pro `Location.data_classification` (REQ-002). Default 5y Stufe 3, Opt-in-Verlängerungen für `greenhouse` (10y) und `outdoor_open` (20y, Stufe 2 = 5y). Forward-only-Klassifizierungs-Wechsel-Semantik. Saison-Aggregat (REQ-003 §2 `sensor_aggregates`) als 4. Datenebene ergänzt. |
| 2.6 | (vorher) | Smart-Home-Gesamtdeaktivierung über UserPreference. |
| 2.8 | 2026-07-11 | Konsistenz-Klarstellung (Überwinterungs-Cluster, REQ-047 v1.1): Bei fehlenden Livedaten degradiert REQ-047 auf die klimatologische Stufe (Ist-Stand: Standort-Durchschnittsfrostdaten + Zonen-Frosttermine); ClimateNormal (REQ-041) ist Ausbaupfad. Keine Modell-/Feld-Änderung. |

## 1. Business Case

**User Story:** "Als Gärtner möchte ich Klimadaten entweder automatisch per Smart-Home empfangen oder manuell eingeben, damit das System auch ohne teure Sensorik voll funktionsfähig bleibt und ich flexibel zwischen verschiedenen Monitoring-Levels wählen kann."

**Beschreibung:**
Das System implementiert einen Hybrid-Ansatz für Datenerfassung mit nahtloser Degradation:

**Drei Betriebsmodi:**
- **Vollautomatisch (Auto-Mode):** Home Assistant liefert Echtzeit-Daten via MQTT/REST API
- **Semi-Automatisch:** Kritische Parameter automatisch, optionale Werte manuell
- **Manuell (Manual-Mode):** Komplette Funktionalität durch periodische Nutzer-Eingaben

**Überwachte Parameter:**

**Klima-Monitoring:**
- Temperatur (intern °C, Anzeige gemäß `temperature_unit`-Präferenz °C/°F, siehe REQ-020 v1.2) - Lufttemperatur und Blatttemperatur-Differenz
- Blatttemperatur (°C) - Infrarot-Messung für Leaf-VPD (Leaf-VPD = f(leaf_temp, RH) ist präziser als Air-VPD; Blätter sind typisch 1-3°C kühler als Luft durch Transpiration, abhängig von Transpirationsrate, Lichtintensität und Luftbewegung). Ohne IR-Sensor: konfigurierbarer Offset `leaf_temp_offset_c` pro Lichttyp (LED: -1°C, HPS: -3°C, Sonnenlicht: -2°C, Default: -2°C)
- Luftfeuchte (%) - Relative Luftfeuchtigkeit
- VPD (kPa) - Vapor Pressure Deficit (berechnet oder gemessen)
- CO2-Konzentration (ppm) - Photosynthese-Optimierung
- Luftdruck (hPa) - Wettervorhersage
- Luftbewegung (m/s) - Ventilation-Monitoring

**Substrat-Monitoring:**
- Bodenfeuchte (%) - Tensiometer oder Kapazitive Sensoren
- Substrat-Temperatur (°C) - Wurzelzonen-Überwachung
- EC (mS/cm) - Elektrische Leitfähigkeit
- pH-Wert - Nährstoff-Verfügbarkeit

**Licht-Monitoring:**
- PPFD (μmol/m²/s) - Photosynthetic Photon Flux Density
- DLI (mol/m²/d) - Daily Light Integral (akkumuliert)
- Spektrum-Analyse - Rot/Blau/Far-Red-Verhältnis (R:FR-Ratio steuert Phytochrom-Gleichgewicht und damit Streckungswachstum; relevant für REQ-018 `target_light_spectrum`)
- Fotoperiode - Tatsächliche Beleuchtungsdauer

**Hydro-Systeme:**
- Reservoir-Füllstand (L oder %)
- Wassertemperatur (°C)
- Durchflussrate (L/h)
- TDS (ppm) - Total Dissolved Solids
- Gelöster Sauerstoff (mg/L) - für DWC-Systeme

**Integration-Strategien:**
- **Home Assistant:** REST API und WebSocket für Live-Updates
- **MQTT:** Lightweight Messaging für IoT-Sensoren
- **Modbus/I2C:** Direkte Sensor-Integration für Advanced-User
- **Manuelle Eingabe:** Web-UI und Mobile-App mit Validierung

**Intelligente Fallback-Mechanismen:**
- Automatische Erkennung von Sensor-Ausfällen (>6h ohne Daten)
- Task-Generierung für manuelle Messungen
- Interpolation bei kurzen Ausfällen (<2h)
- Historische Daten-Analyse für Plausibilitätsprüfung

<!-- Quelle: Outdoor-Garden-Planner Review G-010 -->
### Wetter-Integration (Freiland)

> **SSOT-Hinweis (REQ-046):** Dieses Kapitel bleibt SSOT für das **Basis-Datenmodell** `:WeatherForecast`, die `has_forecast`-Edge, den `source`-Provenance-Enum, die Warn-Tabelle und die Celery-Tasks. Die **Datenquellen-Schicht darüber** — das `WeatherAdapter`-ABC, die `WeatherAdapterRegistry`, die nutzerseitige Quellen-Auswahl/-Priorisierung (`:WeatherSourceConfig`, ehem. `Site.weather_source_priority`), die konkreten öffentlichen Adapter (DWD / OpenWeatherMap / Open-Meteo) **und** die HA-Wetterquelle (`HomeAssistantWeatherAdapter`) — ist nach **REQ-046 (Wetterdienst-Datenquellen)** ausgelagert. Die dort additiv eingeführten `:WeatherForecast`-Felder (`data_kind`, `is_current_conditions`) und der `source`-Wert `ha_weather` erweitern das hier definierte Basismodell. **Harte Abhängigkeit REQ-046 → REQ-005.**

**Wetter-Integration für Freilandgärten:**

Neben den Indoor-Sensoren (Home Assistant, MQTT) unterstützt das System eine **Wetter-API-Anbindung** als zusätzliche Datenquelle für Freiland-Standorte. Die Wetterdaten ergänzen die Sensor-Fallback-Kette (automatisch → semi-automatisch → manuell) um eine vierte Stufe: **extern (Wetter-API)**.

**Datenquellen (Adapter-Pattern, wie REQ-011; konkrete Adapter + Konfiguration → REQ-046):**
- **DWD Open Data** (Deutscher Wetterdienst) — kostenlos, DACH-Region, offizielle Daten
- **OpenWeatherMap** — global, Freemium (1000 Calls/Tag gratis)
- **Open-Meteo** — kostenlos, Open Source, keine API-Key nötig
- **Home Assistant** als Wetterquelle (native `weather.*`-Entität oder Einzel-Sensor-Mapping) — neu in REQ-046
- Erweiterbar über die `WeatherAdapterRegistry` (REQ-046; Muster analog REQ-011)

**Wetter-basierte Benachrichtigungen:**

| Warnung | Trigger | Aktion | Verknüpfung |
|---------|---------|--------|-------------|
| **Frostwarnung** | Nachttemperatur < 2°C vorhergesagt | Push: "Frost heute Nacht! 7 frostempfindliche Pflanzen schützen!" | REQ-022 OverwinteringProfile, REQ-001 `frost_sensitivity`, **REQ-047 SeasonState** (Live-Winter-Trigger `growing→pre_winter→winter_dormancy`) |
| **Hitzewellenwarnung** | Tagesmax > 35°C für ≥3 Tage | Push: "Hitzewelle! Morgens/abends gießen, Salat schattieren" | REQ-022 Gießerinnerungen |
| **Trockenperiode** | <2mm Regen in letzten 7 Tagen | Push: "Trockenperiode — Gießbedarf erhöht" | REQ-022 |
| **Starkwind** | Böen >60 km/h | Push: "Sturm erwartet — Tomaten-Stützen prüfen, Folien sichern" | REQ-006 Tasks |
| **Hagel** | Hagelwarnung | Push: "Hagel möglich — Schutznetze über empfindliche Kulturen" | REQ-006 Tasks |

**Wetter-Datenmodell:**

- **`:WeatherForecast`** — Zwischengespeicherte Wettervorhersage pro Site
  - Collection: `weather_forecasts`
  - Properties:
    - `site_key: str` (Referenz auf Site)
    - `forecast_date: date`
    - `temp_min_c: float`
    - `temp_max_c: float`
    - `precipitation_mm: float`
    - `wind_speed_kmh: float`
    - `wind_gust_kmh: Optional[float]`
    - `humidity_percent: float`
    - `weather_code: str` (WMO-Code)
    - `source: str` (z.B. "openweathermap", "dwd", "open-meteo")
    - `fetched_at: datetime`

**Celery-Tasks:**
- `fetch_weather_forecasts`: Im Abrufintervall `fetch_interval_hours` (Minimum und Default 6 h; ein stündlicher Beat prüft die Fälligkeit) sowie auf manuellen Anstoß des Plattform-Admins, für alle Outdoor-Sites mit GPS-Koordinaten — Details REQ-046 §3.6a (#2934)
- `check_frost_warnings`: Nach jedem **erfolgreichen** Wetterabruf und zusätzlich täglich um 06:35 UTC (Sicherheitsnetz bei langem Intervall oder Ausfall) — prüft alle Sites auf Frost und generiert Warnungen (umgesetzt als `evaluate_forecast_frost_warnings`, #392)

**Integration mit bestehenden Modulen:**
- **REQ-002 (Sites):** Nur Sites mit `type: 'outdoor'` oder `type: 'greenhouse'` erhalten Wetterdaten. GPS-Koordinaten (`gps_coordinates`) werden für den API-Call verwendet.
- **REQ-022 (Pflegeerinnerungen):** Die Gieß-Erinnerung folgt der Bodenwasser-Bilanz aus REQ-037: Gemessener Regen, der den Bedarf deckt, verschiebt sie (REQ-037 §3.4); eine bloße Vorhersage ändert sie nicht.
- **REQ-006 (Aufgaben):** Frostwarnung generiert automatisch einen Task "Frostschutz anbringen" mit hoher Priorität.
- **REQ-047 (Saison-/Überwinterungs-Automatik):** Die `SeasonSignalResolver`-Kaskade konsumiert die `:WeatherForecast`-Frost-/Min-Temp-Vorhersage (`temp_min_c`, Frostschwelle < 2°C) und die Außentemperatur-Sensorik als **Live-Stufe** (Stufe 1) der Saison-Zustandserkennung. Fehlen frische Livedaten (`data_freshness` CRITICAL), degradiert REQ-047 auf die klimatologische Stufe (Ist-Stand: Standort-Durchschnittsfrostdaten REQ-002/015-A + Zonen-Frosttermine REQ-039; ClimateNormal REQ-041 als Ausbaupfad) bzw. den Kalender-Fallback.
- **Dashboard (REQ-009):** Wetter-Widget zeigt 3-Tages-Vorhersage für aktive Outdoor-Sites.

## 2. ArangoDB-Modellierung

### Nodes:
- **`:Sensor`** - Physischer oder virtueller Sensor
  - Properties:
    - `sensor_id: str` (Eindeutige ID)
    - `sensor_type: Literal['physical', 'virtual', 'calculated']`
    - `parameter: str` (z.B. "temperature", "humidity", "ec")
    - `unit: str` (z.B. "°C", "%", "mS/cm")
    - `location_type: Literal['air', 'substrate', 'water', 'light']`
    - `ha_entity_id: Optional[str]` (Home Assistant Entity ID)
    - `mqtt_topic: Optional[str]`
    - `modbus_address: Optional[int]`
    - `calibration_offset: float` (Kalibrierungs-Korrektur)
    - `calibration_factor: float` (Multiplikator)
    - `measurement_interval_seconds: int`
    - `alert_threshold_min: Optional[float]`
    - `alert_threshold_max: Optional[float]`
    - `last_calibration_date: Optional[date]`
    - `sensor_model: Optional[str]` (z.B. "DHT22", "SCD30")
    - `accuracy_percent: Optional[float]`
    - `mounting_height_cm: Optional[int]` (Montagehöhe über Boden/Substrat — Qualitätsfaktor für Repräsentativität)
    - `mounting_position: Optional[Literal['canopy_level', 'above_canopy', 'substrate_level', 'root_zone', 'reservoir', 'wall_mounted', 'freestanding']]`
    - `representative_area_m2: Optional[float]` (Fläche, die der Sensor repräsentativ abdeckt — bei mehreren Sensoren pro Zone dient dies der gewichteten Aggregation)

- **`:Observation`** - Einzelner Messwert
  - Properties:
    - `observation_id: str`
    - `timestamp: datetime`
    - `value: float`
    - `raw_value: Optional[float]` (Vor Kalibrierung)
    - `source: Literal['ha_auto', 'mqtt_auto', 'modbus_auto', 'manual', 'interpolated', 'fallback', 'weather_api']`
    - `quality_score: float` (0-1, Vertrauenswürdigkeit)
    - `validated: bool`
    - `outlier: bool` (Statistischer Ausreißer)
    - `validation_notes: Optional[str]`

- **`:SensorCalibration`** - Kalibrierungs-Event
  - Properties:
    - `calibration_id: str`
    - `calibration_date: datetime`
    - `calibration_type: Literal['single_point', 'two_point', 'multi_point']`
    - `reference_values: list[float]` (Sollwerte)
    - `measured_values: list[float]` (Istwerte)
    - `offset_calculated: float`
    - `factor_calculated: float`
    - `r_squared: Optional[float]` (Kalibrierungs-Qualität)
    - `calibrated_by: str` (User-ID)
    - `calibration_solution: Optional[str]` (z.B. "pH 7.0 Buffer")

- **`:Alert`** - Schwellenwert-Überschreitung
  - Properties:
    - `alert_id: str`
    - `triggered_at: datetime`
    - `severity: Literal['info', 'warning', 'critical']`
    - `message: str`
    - `threshold_type: Literal['min', 'max', 'range', 'rate_of_change']`
    - `threshold_value: float`
    - `actual_value: float`
    - `acknowledged: bool`
    - `acknowledged_at: Optional[datetime]`
    - `acknowledged_by: Optional[str]`
    - `resolved_at: Optional[datetime]`
    - `auto_resolved: bool`

- **`:AggregatedMetric`** - Aggregierte Zeitreihen
  - Properties:
    - `metric_id: str`
    - `aggregation_type: Literal['hourly', 'daily', 'weekly']`
    - `period_start: datetime`
    - `period_end: datetime`
    - `value_min: float`
    - `value_max: float`
    - `value_avg: float`
    - `value_stddev: float`
    - `sample_count: int`

- **`:ManualEntry`** - Manuelle Messung
  - Properties:
    - `entry_id: str`
    - `entered_at: datetime`
    - `entered_by: str` (User-ID)
    - `value: float`
    - `confidence: Literal['high', 'medium', 'low']`
    - `measurement_tool: Optional[str]` (z.B. "Apera pH20")
    - `notes: Optional[str]`
    - `photo_reference: Optional[str]`

<!-- Quelle: Outdoor-Garden-Planner Review G-010 -->
- **`:WeatherForecast`** - Zwischengespeicherte Wettervorhersage pro Site
  - Collection: `weather_forecasts`
  - Properties:
    - `forecast_id: str`
    - `site_key: str` (Referenz auf Site)
    - `forecast_date: date`
    - `temp_min_c: float`
    - `temp_max_c: float`
    - `precipitation_mm: float`
    - `wind_speed_kmh: float`
    - `wind_gust_kmh: Optional[float]`
    - `humidity_percent: float`
    - `weather_code: str` (WMO-Code)
    - `source: str` (z.B. "openweathermap", "dwd", "open-meteo")
    - `fetched_at: datetime`

- **`:SensorHealth`** - Sensor-Status-Tracking
  - Properties:
    - `health_id: str`
    - `checked_at: datetime`
    - `status: Literal['online', 'degraded', 'offline', 'maintenance']`
    - `uptime_percent: float` (Letzte 24h)
    - `last_successful_reading: datetime`
    - `consecutive_failures: int`
    - `battery_level_percent: Optional[int]`
    - `signal_strength_dbm: Optional[int]`

### Edges:
```
Edge Collection          _from              _to                     Attribute
─────────────────────────────────────────────────────────────────────────────
located_at               sensors            slots / locations
recorded                 sensors            observations
validates                observations       requirement_profiles
triggered                observations       alerts
last_calibrated          sensors            sensor_calibrations
has_health_status        sensors            sensor_health
aggregated_into          observations       aggregated_metrics
replaced_by              sensors            sensors                 replacement_date: datetime
confirms                 manual_entries     observations            // Manuelle Verifizierung von Auto-Werten
resolved_by_action       alerts             tasks
part_of_system           sensors            monitoring_systems      // z.B. "Growzelt_1_Climate"
monitors_tank            sensors            tanks                   // Sensor überwacht Tank-Parameter (REQ-014). Sensor.parameter bestimmt TankState-Feld.
has_forecast             sites              weather_forecasts       // Wetter-Integration (G-010)
```

### AQL-Beispiellogik:

**Aktuelle Werte mit Fallback-Hierarchie:**
```aql
LET loc_id = @loc_id
LET parameter = @parameter

// Finde Sensoren an diesem Standort
FOR sensor IN sensors
  FILTER sensor.parameter == parameter
  FOR v, e IN 1..1 OUTBOUND sensor located_at
    FILTER v._id == CONCAT("locations/", loc_id) OR v._id == CONCAT("slots/", loc_id)

    // Versuche automatische Readings (letzte 15 Minuten)
    LET auto_observations = (
      FOR obs IN 1..1 OUTBOUND sensor GRAPH 'kamerplanter_graph'
        FILTER IS_DOCUMENT(obs) AND IS_SAME_COLLECTION("observations", obs)
        FILTER obs.source IN ['ha_auto', 'mqtt_auto', 'modbus_auto']
          AND obs.timestamp > DATE_SUBTRACT(DATE_NOW(), 15, "minutes")
        SORT obs.timestamp DESC
        LIMIT 1
        RETURN obs
    )

    // Fallback auf manuelle Eingaben (letzte 1 Stunde)
    LET manual_observations = (
      FOR obs IN 1..1 OUTBOUND sensor GRAPH 'kamerplanter_graph'
        FILTER IS_DOCUMENT(obs) AND IS_SAME_COLLECTION("observations", obs)
        FILTER obs.source == 'manual'
          AND obs.timestamp > DATE_SUBTRACT(DATE_NOW(), 1, "hours")
        SORT obs.timestamp DESC
        LIMIT 1
        RETURN obs
    )

    LET latest_auto = LENGTH(auto_observations) > 0 ? auto_observations[0] : null
    LET latest_manual = LENGTH(manual_observations) > 0 ? manual_observations[0] : null
    LET latest_obs = latest_auto != null ? latest_auto : latest_manual

    LET age_minutes = latest_obs != null
      ? DATE_DIFF(latest_obs.timestamp, DATE_NOW(), "minutes")
      : null

    RETURN {
      sensor_id: sensor.sensor_id,
      parameter: sensor.parameter,
      current_value: latest_obs != null ? latest_obs.value : 'NO_DATA',
      source: latest_obs != null ? latest_obs.source : null,
      age_minutes: age_minutes,
      data_freshness: latest_obs == null ? 'CRITICAL'
        : (age_minutes > 60 ? 'WARNING' : 'OK')
    }
```

**Sensor-Health-Check mit Auto-Task-Generierung:**
```aql
// Finde Sensoren mit Health-Problemen
FOR sensor IN sensors
  FOR health IN 1..1 OUTBOUND sensor has_health_status
    FILTER health.status == 'offline'
      OR health.consecutive_failures > 5
      OR DATE_DIFF(health.last_successful_reading, DATE_NOW(), "hours") > 24

    // Finde zugeordneten Standort
    LET locations = (
      FOR loc IN 1..1 OUTBOUND sensor located_at
        RETURN loc
    )
    LET location = LENGTH(locations) > 0 ? locations[0] : null

    // Prüfe ob bereits Manual-Task existiert
    LET existing_tasks = (
      FOR slot IN 1..1 OUTBOUND location has_slot
        FOR plant IN 1..1 INBOUND slot placed_in
          FOR task IN 1..1 OUTBOUND plant has_task
            FILTER task.status == 'pending'
              AND task.category == 'manual_measurement'
              AND task.due_date >= DATE_FORMAT(DATE_NOW(), "%yyyy-%mm-%dd")
            RETURN task
    )

    // Erstelle Task nur wenn noch keiner existiert
    FILTER LENGTH(existing_tasks) == 0

    // Generiere Manual-Measurement Task
    LET new_task_key = UUID()
    INSERT {
      _key: new_task_key,
      task_id: new_task_key,
      name: CONCAT('Manual ', sensor.parameter, ' Messung erforderlich'),
      category: 'manual_measurement',
      instruction: CONCAT('Sensor ', sensor.sensor_id, ' offline seit ',
                          DATE_DIFF(health.last_successful_reading, DATE_NOW(), "hours"),
                          'h. Bitte manuell messen.'),
      due_date: DATE_FORMAT(DATE_NOW(), "%yyyy-%mm-%dd"),
      priority: 'high',
      status: 'pending',
      created_at: DATE_NOW()
    } INTO tasks
    LET new_task = NEW

    // Verknüpfe Task mit Pflanzen an diesem Standort
    LET linked_plants = (
      FOR slot IN 1..1 OUTBOUND location has_slot
        FOR plant IN 1..1 INBOUND slot placed_in
          INSERT { _from: plant._id, _to: new_task._id } INTO has_task
          RETURN plant._id
    )

    RETURN {
      failed_sensor: sensor.sensor_id,
      generated_task_id: new_task.task_id,
      action: 'Manual measurement task created'
    }
```

**Multi-Sensor-Aggregation für Redundanz:**
```aql
LET loc_id = @loc_id
LET parameter = @parameter

// Sammle neueste validierte Readings pro Sensor
LET readings = (
  FOR sensor IN sensors
    FILTER sensor.parameter == parameter
    FOR loc IN 1..1 OUTBOUND sensor located_at
      FILTER loc._key == loc_id

      // Neueste validierte Observation der letzten 15 Minuten
      LET latest_obs = FIRST(
        FOR obs IN 1..1 OUTBOUND sensor recorded
          FILTER obs.timestamp > DATE_SUBTRACT(DATE_NOW(), 15, "minutes")
            AND obs.validated == true
          SORT obs.timestamp DESC
          LIMIT 1
          RETURN obs
      )

      FILTER latest_obs != null

      RETURN {
        sensor_id: sensor.sensor_id,
        value: latest_obs.value,
        timestamp: latest_obs.timestamp,
        quality: latest_obs.quality_score
      }
)

// Berechne gewichteten Durchschnitt basierend auf Quality-Score
LET weighted_sum = SUM(FOR r IN readings RETURN r.value * r.quality)
LET total_quality = SUM(FOR r IN readings RETURN r.quality)

RETURN {
  aggregated_value: weighted_sum / total_quality,
  sensor_count: LENGTH(readings),
  individual_readings: readings,
  aggregation_method: 'quality_weighted_average',
  confidence: LENGTH(readings) >= 3 ? 'high'
    : (LENGTH(readings) == 2 ? 'medium' : 'low')
}
```

**Trend-Analyse und Anomalie-Erkennung:**
```aql
LET sensor_id = @sensor_id

FOR sensor IN sensors
  FILTER sensor.sensor_id == sensor_id

  // Sammle validierte Observations der letzten 7 Tage
  LET observations = (
    FOR obs IN 1..1 OUTBOUND sensor recorded
      FILTER obs.timestamp > DATE_SUBTRACT(DATE_NOW(), 7, "days")
        AND obs.validated == true
      SORT obs.timestamp ASC
      RETURN { value: obs.value, timestamp: obs.timestamp }
  )

  LET values = observations[*].value
  LET n = LENGTH(values)

  // Berechne statistische Metriken
  LET mean = SUM(values) / n
  LET stddev = SQRT(
    SUM(FOR v IN values RETURN POW(v - mean, 2)) / n
  )

  // Identifiziere Ausreißer (>2 Standardabweichungen)
  FOR idx IN 0..n-1
    LET value = values[idx]
    LET timestamp = observations[idx].timestamp
    LET z_score = ABS(value - mean) / stddev

    // Zweistufige Anomalie-Bewertung:
    // Z-Score > 3.0 = warning (auffällig, prüfenswert)
    // Z-Score > 4.0 = critical (sehr wahrscheinlich Sensor-Fehler oder echtes Extremereignis)
    // Gleitendes Fenster: Statistik basiert auf den letzten 7 Tagen (oben definiert),
    // kann bei stabilen Umgebungen auf 24h reduziert werden für höhere Sensitivität.
    FILTER z_score > 3.0

    LET anomaly_severity = (z_score > 4.0 ? 'critical' : 'warning')

    SORT z_score DESC

    RETURN {
      parameter: sensor.parameter,
      outlier: {
        timestamp: timestamp,
        value: value,
        z_score: z_score,
        deviation_from_mean: value - mean,
        severity: anomaly_severity,
        is_outlier: true
      },
      mean: mean,
      stddev: stddev,
      window_days: 7
    }
```

**Kalibrierungs-Historie und Drift-Erkennung:**
```aql
LET sensor_id = @sensor_id

FOR sensor IN sensors
  FILTER sensor.sensor_id == sensor_id

  // Hole alle Kalibrierungen über Graph-Traversal (bis zu 10 Stufen)
  LET calibrations = (
    FOR v IN 1..10 OUTBOUND sensor last_calibrated
      SORT v.calibration_date DESC
      RETURN v
  )

  LET cal = calibrations[0]  // Neueste Kalibrierung

  LET offset_history = calibrations[*].offset_calculated
  LET date_history = calibrations[*].calibration_date

  // Berechne Drift-Rate
  LET drift_per_day = LENGTH(offset_history) >= 2
    ? (offset_history[0] - LAST(offset_history)) /
      DATE_DIFF(LAST(date_history), date_history[0], "days")
    : 0

  LET days_since_calibration = DATE_DIFF(cal.calibration_date, DATE_NOW(), "days")

  RETURN {
    parameter: sensor.parameter,
    last_calibrated: cal.calibration_date,
    days_since_calibration: days_since_calibration,
    current_offset: cal.offset_calculated,
    drift_per_day: drift_per_day,
    calibration_status: days_since_calibration > 90 ? 'OVERDUE'
      : (ABS(drift_per_day) > 0.01 ? 'HIGH_DRIFT' : 'OK'),
    historical_offsets: offset_history
  }
```

## 3. Technische Umsetzung (Python)

### Logik-Anforderungen:

**1. Sensor Reading mit Quality Scoring:**
```python
from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional
from datetime import datetime, timedelta
import statistics

class SensorReading(BaseModel):
    """Einzelne Sensor-Messung mit Metadaten"""

    sensor_id: str
    parameter: Literal['temp', 'humidity', 'ec', 'ph', 'ppfd', 'co2', 'soil_moisture', 'water_level']
    value: float
    unit: str
    source: Literal['ha_auto', 'mqtt_auto', 'modbus_auto', 'manual', 'interpolated', 'fallback', 'weather_api']
    timestamp: datetime = Field(default_factory=datetime.now)
    quality_score: float = Field(default=1.0, ge=0, le=1.0)

    # Validierungs-Ranges pro Parameter
    VALID_RANGES = {
        'temp': (-10, 50),
        'humidity': (0, 100),
        'ec': (0, 15),          # Hydro-Stammlösungen bis 12+ mS/cm
        'ph': (0, 14),
        'ppfd': (0, 2500),      # Gewächshäuser mit Supplemental-Beleuchtung erreichen >2000 μmol/m²/s
        'co2': (150, 10000),    # Outdoor-Minimum ~150, Anreicherung bis 10000 ppm
        'soil_moisture': (0, 100),
        'water_level': (0, 100),
        'leaf_temp': (-5, 50),
        'substrate_temp': (-5, 45),
        'water_temp': (0, 40),
        'do': (0, 20),          # Dissolved Oxygen mg/L
        'orp': (-500, 1000),    # Oxidation-Reduction Potential mV
        'flow_rate': (0, 1000), # L/h
        'air_velocity': (0, 20),  # m/s
        'r_fr_ratio': (0.1, 10.0),   # Dimensionslos — typisch 0.5-3.0 (Sonnenlicht ~1.2, LED variabel)
        'blue_fraction': (0, 100),    # Prozent des PAR-Spektrums im Blaubereich (400-500nm)
    }

    def validate_plausibility(self) -> dict:
        """
        Plausibilitätsprüfung mit detailliertem Feedback
        Returns: {valid: bool, error: Optional[str], warning: Optional[str]}
        """
        min_val, max_val = self.VALID_RANGES.get(self.parameter, (-1000, 1000))

        # Kritische Verletzung
        if not (min_val <= self.value <= max_val):
            return {
                'valid': False,
                'error': f'{self.parameter} = {self.value}{self.unit} außerhalb physikalisch möglichem Bereich: {min_val}-{max_val}{self.unit}',
                'severity': 'critical'
            }

        # Warnung bei extremen aber möglichen Werten
        warning_margin = (max_val - min_val) * 0.1
        if self.value < (min_val + warning_margin) or self.value > (max_val - warning_margin):
            return {
                'valid': True,
                'warning': f'{self.parameter} nahe Grenzbereich - bitte visuell bestätigen',
                'severity': 'warning'
            }

        return {'valid': True, 'severity': 'ok'}

    def calculate_quality_score(
        self,
        previous_values: list[float],
        time_since_last: timedelta
    ) -> float:
        """
        Berechnet Quality-Score basierend auf Konsistenz
        Faktoren:
        - Statistische Konsistenz mit Historie
        - Zeitliche Kontinuität
        - Source-Vertrauenswürdigkeit
        """
        score = 1.0

        # 1. Source-basierte Basis-Qualität
        # Manuelle Eingaben differenziert bewerten: Ein kalibriertes Profi-Gerät
        # (z.B. Apera pH20) liefert annähernd Auto-Qualität, während eine
        # grobe Schätzung ohne Werkzeug deutlich weniger zuverlässig ist.
        # Die Basisbewertung 0.85 gilt für manuelle Eingaben MIT kalibriertem
        # Messgerät. Adjustierung erfolgt in calculate_manual_quality_score().
        source_scores = {
            'ha_auto': 1.0,
            'mqtt_auto': 0.95,
            'modbus_auto': 0.95,
            'manual': 0.85,       # Basis — wird durch Gerätegenauigkeit/Kalibrierung adjustiert
            'weather_api': 0.7,   # Wetter-API — ortsbezogene Vorhersage, nicht standortexakt (G-010)
            'interpolated': 0.6,
            'fallback': 0.4
        }
        score *= source_scores.get(self.source, 0.5)

        # 2. Zeitliche Aktualität (penalisiere alte Daten)
        if time_since_last.total_seconds() > 3600:  # >1h
            age_penalty = 1 - min(0.5, time_since_last.total_seconds() / 7200)
            score *= age_penalty

        # 3. Statistische Konsistenz
        if len(previous_values) >= 3:
            mean = statistics.mean(previous_values)
            stddev = statistics.stdev(previous_values) if len(previous_values) > 1 else 0

            if stddev > 0:
                z_score = abs(self.value - mean) / stddev

                # Penalisiere Ausreißer
                if z_score > 3:  # >3 Standardabweichungen
                    score *= 0.5
                elif z_score > 2:
                    score *= 0.8

        self.quality_score = max(0.0, min(1.0, score))
        return self.quality_score

class SensorReadingValidator:
    """Erweiterte Validierung mit Kontext"""

    @staticmethod
    def validate_reading_sequence(
        readings: list[SensorReading],
        max_rate_of_change: Optional[dict[str, float]] = None
    ) -> dict:
        """
        Prüft eine Sequenz von Messungen auf Anomalien

        Args:
            readings: Chronologisch sortierte Readings
            max_rate_of_change: Dict[parameter, max_change_per_minute]

        Returns:
            Validierungs-Bericht
        """
        if not max_rate_of_change:
            # Defaults: Maximale Änderungsrate pro Minute
            max_rate_of_change = {
                'temp': 0.5,           # 0.5°C/min
                'humidity': 2.0,       # 2%/min
                'ec': 0.05,           # 0.05 mS/min
                'ph': 0.1,            # 0.1 pH/min
                'co2': 50.0,          # 50 ppm/min
                'ppfd': 100.0,        # 100 μmol/m²/s/min — Wolkendurchzug oder Lampen-Schaltung
                'soil_moisture': 1.0,  # 1%/min — schnellere Änderungen deuten auf Sensorverschiebung hin
                'water_temp': 0.3,     # 0.3°C/min
                'leaf_temp': 0.8,      # 0.8°C/min — reagiert schneller als Lufttemperatur
            }

        anomalies = []

        for i in range(1, len(readings)):
            prev = readings[i-1]
            curr = readings[i]

            if prev.parameter != curr.parameter:
                continue

            # Zeitdifferenz in Minuten
            time_diff = (curr.timestamp - prev.timestamp).total_seconds() / 60

            if time_diff == 0:
                continue

            # Änderungsrate
            rate_of_change = abs(curr.value - prev.value) / time_diff
            max_allowed = max_rate_of_change.get(curr.parameter, float('inf'))

            if rate_of_change > max_allowed:
                anomalies.append({
                    'timestamp': curr.timestamp,
                    'parameter': curr.parameter,
                    'previous_value': prev.value,
                    'current_value': curr.value,
                    'rate_of_change': round(rate_of_change, 3),
                    'max_allowed': max_allowed,
                    'severity': 'critical' if rate_of_change > (max_allowed * 2) else 'warning',
                    'message': f'Unplausibel schnelle Änderung: {rate_of_change:.2f} {curr.unit}/min (Max: {max_allowed})'
                })

        return {
            'valid': len(anomalies) == 0,
            'anomaly_count': len(anomalies),
            'anomalies': anomalies,
            'total_readings_checked': len(readings)
        }
```

**2. Home Assistant Connector:**
```python
import requests
from typing import Optional, Dict
import json

class HomeAssistantConnector:
    """Integration mit Home Assistant für automatische Sensor-Daten.

    Credentials-Herkunft: ha_url und ha_token werden aus dem User-Profil
    geladen (REQ-023 §2 User-Modell: ha_url, ha_token_encrypted).
    Der Token wird serverseitig AES-256-entschlüsselt bevor er hier
    als Bearer-Token verwendet wird.

    Temperatureinheit: Alle von HA empfangenen Temperaturwerte werden
    intern in °C gespeichert. Die Anzeige-Konvertierung nach °F erfolgt
    gemäß UserPreference.temperature_unit (REQ-020 v1.2) im Frontend.
    """

    def __init__(self, ha_url: str, ha_token: str, verify_ssl: bool = True):
        self.base_url = ha_url.rstrip('/')
        self.headers = {
            'Authorization': f'Bearer {ha_token}',
            'Content-Type': 'application/json'
        }
        self.verify_ssl = verify_ssl
        self.timeout = 10

    def test_connection(self) -> dict:
        """Prüft Verbindung zu HA"""
        try:
            response = requests.get(
                f'{self.base_url}/api/',
                headers=self.headers,
                timeout=5,
                verify=self.verify_ssl
            )

            if response.status_code == 200:
                data = response.json()
                return {
                    'connected': True,
                    'ha_version': data.get('version'),
                    'message': data.get('message')
                }
            else:
                return {
                    'connected': False,
                    'error': f'HTTP {response.status_code}: {response.text}'
                }
        except requests.exceptions.RequestException as e:
            return {
                'connected': False,
                'error': str(e)
            }

    def get_sensor_state(self, entity_id: str) -> Optional[SensorReading]:
        """
        Liest aktuellen Zustand eines HA-Sensors

        Args:
            entity_id: HA Entity ID (z.B. "sensor.growzelt_temperature")

        Returns:
            SensorReading oder None bei Fehler
        """
        try:
            response = requests.get(
                f'{self.base_url}/api/states/{entity_id}',
                headers=self.headers,
                timeout=self.timeout,
                verify=self.verify_ssl
            )

            if response.status_code == 200:
                data = response.json()

                # Extrahiere Wert (HA speichert als String)
                try:
                    value = float(data['state'])
                except (ValueError, KeyError):
                    return None

                # Extrahiere Unit
                unit = data.get('attributes', {}).get('unit_of_measurement', '')

                # Mapping von HA-Sensor zu Parameter-Typ
                parameter = self._infer_parameter_from_entity(entity_id, unit)

                return SensorReading(
                    sensor_id=entity_id,
                    parameter=parameter,
                    value=value,
                    unit=unit,
                    source='ha_auto',
                    timestamp=datetime.fromisoformat(data['last_updated'].replace('Z', '+00:00'))
                )

            return None

        except requests.exceptions.RequestException as e:
            print(f"HA Request Error: {e}")
            return None

    def get_sensor_history(
        self,
        entity_id: str,
        start_time: datetime,
        end_time: Optional[datetime] = None
    ) -> list[SensorReading]:
        """
        Holt historische Daten aus HA

        Args:
            entity_id: HA Entity ID
            start_time: Start-Zeitpunkt
            end_time: End-Zeitpunkt (default: jetzt)

        Returns:
            Liste von SensorReadings
        """
        if not end_time:
            end_time = datetime.now()

        # HA History API Format
        start_iso = start_time.isoformat()
        end_iso = end_time.isoformat()

        try:
            response = requests.get(
                f'{self.base_url}/api/history/period/{start_iso}',
                params={
                    'filter_entity_id': entity_id,
                    'end_time': end_iso
                },
                headers=self.headers,
                timeout=self.timeout,
                verify=self.verify_ssl
            )

            if response.status_code == 200:
                data = response.json()

                readings = []
                for entity_data in data:
                    for state in entity_data:
                        try:
                            value = float(state['state'])
                            unit = state.get('attributes', {}).get('unit_of_measurement', '')
                            parameter = self._infer_parameter_from_entity(entity_id, unit)

                            readings.append(SensorReading(
                                sensor_id=entity_id,
                                parameter=parameter,
                                value=value,
                                unit=unit,
                                source='ha_auto',
                                timestamp=datetime.fromisoformat(state['last_updated'].replace('Z', '+00:00'))
                            ))
                        except (ValueError, KeyError):
                            continue

                return readings

            return []

        except requests.exceptions.RequestException as e:
            print(f"HA History Error: {e}")
            return []

    def _infer_parameter_from_entity(self, entity_id: str, unit: str) -> str:
        """
        Inferiert Parameter-Typ aus Entity-ID und Unit.

        EMPFEHLUNG: Die Inferenz basierend auf Entity-Naming ist fehleranfällig —
        z.B. kann 'sensor.garden_humidity' sowohl Luft- als auch Bodenfeuchte sein.
        Bei der erstmaligen Zuordnung eines HA-Sensors SOLLTE das UI den inferierten
        Typ dem Nutzer zur Bestätigung vorlegen. Das Ergebnis wird dann im
        Sensor-Node unter `parameter` persistent gespeichert, sodass die Inferenz
        nur beim Onboarding nötig ist.
        """

        entity_lower = entity_id.lower()
        unit_lower = unit.lower()

        # Temperatur
        if 'temp' in entity_lower or unit_lower in ['°c', 'c', 'celsius', '°f', 'f']:
            return 'temp'

        # Luftfeuchte
        if 'hum' in entity_lower or unit_lower == '%':
            return 'humidity'

        # EC
        if 'ec' in entity_lower or 'conductivity' in entity_lower:
            return 'ec'

        # pH
        if 'ph' in entity_lower:
            return 'ph'

        # CO2
        if 'co2' in entity_lower or unit_lower == 'ppm':
            return 'co2'

        # PPFD/Licht
        if 'light' in entity_lower or 'ppfd' in entity_lower or unit_lower in ['μmol/m²/s', 'umol']:
            return 'ppfd'

        # Soil Moisture
        if 'soil' in entity_lower or 'moisture' in entity_lower:
            return 'soil_moisture'

        return 'unknown'

    def subscribe_to_updates(self, entity_ids: list[str], callback):
        """
        WebSocket-Subscription für Real-Time Updates
        (Vereinfachtes Beispiel - in Produktion mit websocket-client)
        """
        # TODO: Implement WebSocket connection
        pass
```

**3. Sensor Fallback Manager:**
```python
from datetime import datetime, timedelta
from typing import Optional

class SensorFallbackManager:
    """Erkennt Sensor-Ausfälle und orchestriert Fallback-Strategien"""

    # Konfigurierbare Schwellenwerte (Defaults — parameterspezifisch überschreibbar)
    MAX_AGE_CRITICAL_HOURS = 24
    MAX_AGE_WARNING_HOURS = 6
    MAX_AGE_INTERPOLATION_HOURS = 2

    # Parameterspezifische Schwellenwerte für Sensor-Ausfälle:
    # Schnell-veränderliche Parameter (Temperatur, VPD) benötigen häufigere Updates
    # als träge Parameter (EC im Substrat, Bodenfeuchte).
    PARAMETER_WARNING_HOURS: dict[str, float] = {
        'temp':           2.0,    # Temperatur ändert sich schnell — 2h Warning
        'humidity':       2.0,    # Feuchte ebenso
        'vpd':            2.0,    # Abgeleiteter Wert von temp+humidity
        'co2':            3.0,    # Moderat dynamisch
        'ppfd':           4.0,    # Relevant nur bei Licht-an — toleranter
        'ec':             6.0,    # Ändert sich langsam im Substrat
        'ph':             6.0,    # Ändert sich langsam
        'soil_moisture':  8.0,    # Träge, besonders in Erde
        'water_level':    8.0,    # Reservoir-Level ändert sich langsam
        'leaf_temp':      2.0,    # Schnell veränderlich (Licht-/Luftbewegung)
        'water_temp':     4.0,    # Reservoir-Temperatur ist träger
        'do':             4.0,    # DWC-kritisch, aber nicht sekundenschnell
    }

    # Parameterspezifische maximale Interpolationsdauer:
    # Schnell-veränderliche Parameter dürfen nur kurz interpoliert werden,
    # da lineare Interpolation bei hoher Dynamik zu ungenauen Werten führt.
    MAX_INTERPOLATION_HOURS: dict[str, float] = {
        'temp':           2.0,
        'humidity':       2.0,
        'vpd':            1.0,    # Abgeleitet — Interpolation weniger zuverlässig
        'co2':            1.0,    # Stark von Lüftung abhängig — nicht linear
        'ppfd':           0.5,    # Licht ändert sich sprunghaft (Wolken, Schaltung)
        'ec':             4.0,    # Träge im Substrat
        'ph':             4.0,
        'soil_moisture':  6.0,    # Sehr träge in Erde
        'water_level':    6.0,
        'leaf_temp':      1.0,
        'water_temp':     3.0,
        'do':             2.0,
    }

    def __init__(self, arango_db):
        self.db = arango_db

    def check_sensor_health(
        self,
        sensor_id: str,
        last_reading_time: Optional[datetime],
        parameter: Optional[str] = None
    ) -> dict:
        """
        Überprüft Sensor-Gesundheit und empfiehlt Actions

        Returns:
            {
                status: 'OK' | 'WARNING' | 'CRITICAL',
                action: Optional[str],
                message: str,
                age_hours: float
            }
        """
        if not last_reading_time:
            return {
                'status': 'CRITICAL',
                'action': 'CREATE_MANUAL_TASK',
                'message': 'Sensor hat noch nie Daten geliefert',
                'age_hours': float('inf')
            }

        age = datetime.now() - last_reading_time
        age_hours = age.total_seconds() / 3600

        # Parameterspezifische Schwellenwerte verwenden, falls verfügbar
        warning_hours = self.PARAMETER_WARNING_HOURS.get(
            parameter, self.MAX_AGE_WARNING_HOURS
        ) if parameter else self.MAX_AGE_WARNING_HOURS
        interpolation_hours = self.MAX_INTERPOLATION_HOURS.get(
            parameter, self.MAX_AGE_INTERPOLATION_HOURS
        ) if parameter else self.MAX_AGE_INTERPOLATION_HOURS

        if age_hours > self.MAX_AGE_CRITICAL_HOURS:
            return {
                'status': 'CRITICAL',
                'action': 'CREATE_MANUAL_TASK',
                'message': f'Sensor seit {age_hours:.1f}h offline - Manuelle Messung erforderlich',
                'age_hours': age_hours,
                'task_priority': 'high',
                'suggested_measurement_frequency': 'daily'
            }

        elif age_hours > warning_hours:
            return {
                'status': 'WARNING',
                'action': 'NOTIFY_USER',
                'message': f'Sensor seit {age_hours:.1f}h ohne Update - bitte prüfen',
                'age_hours': age_hours,
                'threshold_hours': warning_hours,
                'check_battery': True,
                'check_connectivity': True
            }

        elif age_hours > interpolation_hours:
            return {
                'status': 'OK',
                'action': 'USE_INTERPOLATION',
                'message': f'Kurzer Ausfall ({age_hours:.1f}h) - Interpolation verwenden',
                'age_hours': age_hours
            }

        return {
            'status': 'OK',
            'message': 'Sensor liefert aktuelle Daten',
            'age_hours': age_hours
        }

    def interpolate_missing_values(
        self,
        sensor_id: str,
        gap_start: datetime,
        gap_end: datetime
    ) -> list[SensorReading]:
        """
        Interpoliert fehlende Werte zwischen zwei bekannten Punkten
        Verwendet lineare Interpolation für kurze Lücken
        """
        # Hole Wert vor und nach der Lücke via AQL
        cursor = self.db.aql.execute("""
            FOR sensor IN sensors
              FILTER sensor.sensor_id == @sensor_id
              LET before_obs = FIRST(
                FOR obs IN 1..1 OUTBOUND sensor recorded
                  FILTER obs.timestamp < @gap_start
                  SORT obs.timestamp DESC
                  LIMIT 1
                  RETURN obs
              )
              LET after_obs = FIRST(
                FOR obs IN 1..1 OUTBOUND sensor recorded
                  FILTER obs.timestamp > @gap_end
                  SORT obs.timestamp ASC
                  LIMIT 1
                  RETURN obs
              )
              RETURN { before_obs, after_obs }
        """, bind_vars={
            'sensor_id': sensor_id,
            'gap_start': gap_start.isoformat(),
            'gap_end': gap_end.isoformat()
        })

        result = next(cursor, None)

        if not result or not result['before_obs'] or not result['after_obs']:
            return []

        before = result['before_obs']
        after = result['after_obs']

        # Lineare Interpolation
        time_span = (after['timestamp'] - before['timestamp']).total_seconds()
        value_span = after['value'] - before['value']

        interpolated = []
        current_time = gap_start

        # Generiere stündliche Interpolations-Punkte
        while current_time < gap_end:
            time_fraction = (current_time - before['timestamp']).total_seconds() / time_span
            interpolated_value = before['value'] + (value_span * time_fraction)

            interpolated.append(SensorReading(
                sensor_id=sensor_id,
                parameter=before['parameter'],
                value=interpolated_value,
                unit=before['unit'],
                source='interpolated',
                timestamp=current_time,
                quality_score=0.6  # Reduzierte Qualität für interpolierte Daten
            ))

            current_time += timedelta(hours=1)

        return interpolated

    def create_manual_measurement_task(
        self,
        sensor_id: str,
        parameter: str,
        location_id: str
    ) -> str:
        """
        Generiert einen Task für manuelle Messung

        Returns:
            task_id
        """
        # Erstelle Task und verknüpfe mit Pflanzen via AQL
        cursor = self.db.aql.execute("""
            // Erstelle Task
            LET new_task_key = UUID()
            INSERT {
                _key: new_task_key,
                task_id: new_task_key,
                name: CONCAT('Manuelle ', @parameter, ' Messung'),
                category: 'manual_measurement',
                instruction: CONCAT('Sensor ', @sensor_id,
                    ' offline. Bitte ', @parameter,
                    ' manuell messen und eingeben.'),
                due_date: DATE_FORMAT(DATE_NOW(), "%yyyy-%mm-%dd"),
                priority: 'high',
                status: 'pending',
                created_at: DATE_NOW(),
                requires_photo: false,
                estimated_duration_minutes: 5
            } INTO tasks
            LET new_task = NEW

            // Verknüpfe mit Pflanzen an diesem Standort
            FOR location IN locations
              FILTER location._key == @location_id
              FOR slot IN 1..1 OUTBOUND location has_slot
                FOR plant IN 1..1 INBOUND slot placed_in
                  INSERT { _from: plant._id, _to: new_task._id } INTO has_task

            RETURN new_task.task_id
        """, bind_vars={
            'sensor_id': sensor_id,
            'parameter': parameter,
            'location_id': location_id
        })

        result = next(cursor, None)
        return result if result else None
```

**4. Manual Input Validator:**
```python
from datetime import timedelta
from typing import Optional

class ManualInputValidator:
    """Validiert und scored manuelle Eingaben"""

    @staticmethod
    def validate_manual_entry(
        parameter: str,
        value: float,
        previous_value: Optional[float],
        time_since_last: Optional[timedelta],
        user_confidence: Literal['high', 'medium', 'low']
    ) -> dict:
        """
        Prüft ob manuelle Eingabe plausibel ist

        Returns:
            {
                suspicious: bool,
                confidence_score: float,
                warnings: list[str],
                confirm_required: bool
            }
        """
        warnings = []
        suspicious = False

        # 1. Basis-Plausibilität (Wertebereich)
        reading = SensorReading(
            sensor_id='manual',
            parameter=parameter,
            value=value,
            unit='',
            source='manual'
        )

        plausibility = reading.validate_plausibility()
        if not plausibility['valid']:
            return {
                'suspicious': True,
                'confidence_score': 0.0,
                'warnings': [plausibility['error']],
                'confirm_required': True
            }

        # 2. Vergleich mit letztem Wert
        if previous_value and time_since_last:
            hours = time_since_last.total_seconds() / 3600

            # Maximal erwartete Änderung pro Stunde
            max_change_per_hour = {
                'temp': 3.0,
                'humidity': 15.0,
                'ec': 0.3,
                'ph': 0.5,
                'co2': 200.0
            }

            expected_max_change = max_change_per_hour.get(parameter, 999) * hours
            actual_change = abs(value - previous_value)

            if actual_change > expected_max_change:
                suspicious = True
                warnings.append(
                    f'Ungewöhnlich starke Änderung: {actual_change:.1f} '
                    f'(erwartet max {expected_max_change:.1f} in {hours:.1f}h)'
                )

        # 3. User Confidence Score
        confidence_scores = {
            'high': 1.0,
            'medium': 0.8,
            'low': 0.6
        }
        base_confidence = confidence_scores.get(user_confidence, 0.5)

        # 4. Finale Bewertung
        if suspicious:
            final_confidence = base_confidence * 0.6  # Penalty für Verdacht
        else:
            final_confidence = base_confidence

        return {
            'suspicious': suspicious,
            'confidence_score': final_confidence,
            'warnings': warnings,
            'confirm_required': suspicious and final_confidence < 0.7
        }

    @staticmethod
    def calculate_manual_quality_score(
        user_confidence: Literal['high', 'medium', 'low'],
        measurement_tool: Optional[str] = None,
        tool_last_calibrated_days_ago: Optional[int] = None,
        tool_accuracy_percent: Optional[float] = None,
    ) -> float:
        """
        Differenzierter Quality-Score für manuelle Eingaben.
        Berücksichtigt Kalibrierungsstatus und Gerätegenauigkeit statt
        pauschalem Score.

        Returns:
            Quality-Score 0.0-1.0
        """
        # Basis nach User-Confidence
        confidence_scores = {'high': 0.9, 'medium': 0.75, 'low': 0.55}
        score = confidence_scores.get(user_confidence, 0.6)

        # Bonus für bekanntes, kalibriertes Messgerät
        if measurement_tool:
            score += 0.05  # Gerät angegeben = leichter Bonus

            # Kalibrierungsstatus
            if tool_last_calibrated_days_ago is not None:
                if tool_last_calibrated_days_ago <= 7:
                    score += 0.05   # Frisch kalibriert
                elif tool_last_calibrated_days_ago > 90:
                    score -= 0.1    # Überfällige Kalibrierung
                elif tool_last_calibrated_days_ago > 30:
                    score -= 0.05   # Kalibrierung empfohlen

            # Gerätegenauigkeit
            if tool_accuracy_percent is not None:
                if tool_accuracy_percent <= 2.0:
                    score += 0.05   # Hochpräzises Gerät
                elif tool_accuracy_percent > 10.0:
                    score -= 0.1    # Geringes Präzisionsniveau
        else:
            # Kein Messgerät angegeben = Schätzung
            score -= 0.15

        return max(0.1, min(1.0, score))

    @staticmethod
    def suggest_measurement_tool(parameter: str) -> dict:
        """Empfiehlt geeignetes Mess-Tool"""

        tools = {
            'temp': {
                'recommended': ['Infrarot-Thermometer', 'DHT22', 'DS18B20'],
                'accuracy': '±0.5°C',
                'notes': 'Für Blatttemperatur IR-Thermometer verwenden'
            },
            'humidity': {
                'recommended': ['DHT22', 'SHT31', 'BME280'],
                'accuracy': '±2%',
                'notes': 'Sensor auf Höhe der Pflanzen positionieren'
            },
            'ec': {
                'recommended': ['Apera EC60', 'Bluelab Conductivity Pen', 'Milwaukee EC59'],
                'accuracy': '±2%',
                'notes': 'Vor Messung kalibrieren, Temperaturkompensation beachten'
            },
            'ph': {
                'recommended': ['Apera pH20', 'Bluelab pH Pen', 'Hanna HI98107'],
                'accuracy': '±0.1 pH',
                'notes': 'Regelmäßig mit pH 4.0 und 7.0 Pufferlösungen kalibrieren'
            },
            'ppfd': {
                'recommended': ['Apogee MQ-500', 'LI-COR LI-250A', 'Dr.Meter LX1330B (Budget)'],
                'accuracy': '±5%',
                'notes': 'In Höhe der Pflanzenspitzen messen'
            }
        }

        return tools.get(parameter, {
            'recommended': ['Nicht spezifiziert'],
            'accuracy': 'N/A',
            'notes': 'Verwende kalibriertes Messgerät'
        })
```

### Datenvalidierung (Type Hinting):
```python
from typing import Literal, Optional, List
from pydantic import BaseModel, Field, field_validator
from datetime import datetime, date

SensorType = Literal['physical', 'virtual', 'calculated']
ParameterType = Literal[
    'temp', 'humidity', 'ec', 'ph', 'ppfd', 'co2', 'soil_moisture', 'water_level', 'vpd',
    'leaf_temp',        # Blatttemperatur für Leaf-VPD-Berechnung
    'substrate_temp',   # Wurzelzonen-Temperatur (REQ-019)
    'water_temp',       # Reservoir/Nährlösung
    'do',               # Dissolved Oxygen (Hydro-Systeme)
    'orp',              # Oxidation-Reduction Potential
    'flow_rate',        # Durchfluss (L/h)
    'air_velocity',     # Luftbewegung (m/s)
    'r_fr_ratio',       # Rot/Far-Red-Verhältnis — steuert Phytochrom-Gleichgewicht (Streckungswachstum)
    'blue_fraction',    # Blauanteil (%) im PAR-Spektrum — beeinflusst Kompaktwuchs und Stomata-Öffnung
    'par_spectrum'      # PAR-Spektralverteilung (JSON-kodiert: {nm_range: μmol/m²/s}) — für detaillierte Lichtanalyse
]
SourceType = Literal['ha_auto', 'mqtt_auto', 'modbus_auto', 'manual', 'interpolated', 'fallback', 'weather_api']
AlertSeverity = Literal['info', 'warning', 'critical']
SensorStatus = Literal['online', 'degraded', 'offline', 'maintenance']

class SensorDefinition(BaseModel):
    """Vollständige Sensor-Definition"""

    sensor_id: str = Field(regex=r'^[a-zA-Z0-9_-]+$')
    sensor_type: SensorType
    parameter: ParameterType
    unit: str = Field(min_length=1, max_length=20)
    location_id: str
    ha_entity_id: Optional[str] = Field(None, regex=r'^[a-z_]+\.[a-z0-9_]+$')
    mqtt_topic: Optional[str] = None
    calibration_offset: float = Field(default=0.0)
    calibration_factor: float = Field(default=1.0, gt=0)
    measurement_interval_seconds: int = Field(ge=10, le=3600)
    alert_threshold_min: Optional[float] = None
    alert_threshold_max: Optional[float] = None
    # Hinweis: Alert-Schwellenwerte sind phasenabhängig (REQ-003).
    # VPD-Ziel vegetativ: 0.8-1.5 kPa, Blüte: 0.4-0.8 kPa.
    # Statische Schwellenwerte hier sind Sicherheits-Maxima;
    # Phasenspezifische Thresholds sind nicht gebaut; Quelle wären die geltenden Phasenziele (REQ-003 §3a).
    sensor_model: Optional[str] = None
    accuracy_percent: Optional[float] = Field(None, ge=0, le=100)
    mounting_height_cm: Optional[int] = Field(None, ge=0, le=500,
        description="Montagehöhe über Boden/Substrat in cm. Qualitätsfaktor: "
                    "PPFD-Sensoren sollten auf Canopy-Level sein, Temperatur-Sensoren "
                    "nicht direkt an der Lichtquelle.")
    mounting_position: Optional[Literal[
        'canopy_level', 'above_canopy', 'substrate_level',
        'root_zone', 'reservoir', 'wall_mounted', 'freestanding'
    ]] = None
    representative_area_m2: Optional[float] = Field(None, ge=0,
        description="Fläche die der Sensor repräsentativ abdeckt. "
                    "Wird bei Multi-Sensor-Aggregation zur Gewichtung genutzt.")

    # Substratfeuchte-Differenzierung: Verschiedene Messprinzipien liefern
    # unterschiedliche Werte und Einheiten. Ein kapazitiver Sensor in Coco
    # misst anders als ein Tensiometer in Erde.
    soil_moisture_method: Optional[Literal[
        'capacitive',        # Kapazitiv (Standard für die meisten Hobby-Sensoren, misst Dielektrizität)
        'resistive',         # Widerstandsmessung (günstig, korrosionsanfällig)
        'tensiometer',       # Saugspannung in kPa/cbar (misst Pflanzenverfügbarkeit direkt)
        'tdr',               # Time Domain Reflectometry (Profi, sehr genau)
        'gravimetric',       # Wiegung (Labor-Referenz)
    ]] = None  # Nur relevant für parameter='soil_moisture'
    soil_moisture_unit: Optional[Literal[
        'percent_vwc',       # Volumetrischer Wassergehalt (%) — Standard für kapazitiv/TDR
        'percent_raw',       # Rohwert des Sensors (%) — oft herstellerspezifisch skaliert
        'kpa',               # Saugspannung (Tensiometer) — 0=gesättigt, 80+=trocken
        'cbar',              # Centibar (= kPa, alternative Einheit für Tensiometer)
    ]] = None
    substrate_type_key: Optional[str] = None  # Referenz auf REQ-019 Substrat — beeinflusst Interpretation der Messwerte

    @field_validator('calibration_factor')
    @classmethod
    def validate_reasonable_calibration(cls, v):
        if not (0.5 <= v <= 2.0):
            raise ValueError("Calibration factor außerhalb vernünftigem Bereich (0.5-2.0)")
        return v

    @field_validator('ha_entity_id')
    @classmethod
    def validate_ha_entity(cls, v):
        if v and not v.startswith(('sensor.', 'binary_sensor.')):
            raise ValueError("HA Entity muss mit 'sensor.' oder 'binary_sensor.' beginnen")
        return v


class PhaseAlertProfile(BaseModel):
    """
    Phasenabhängiges Alert-Profil: Verknüpft Sensorparameter mit Wachstumsphasen
    für dynamisches Alerting. Statische Schwellenwerte auf dem Sensor-Node sind
    Sicherheits-Maxima; die hier definierten Schwellenwerte kämen aus den geltenden
    Phasenzielen des Gartens (REQ-003 §3a) und würden bei jedem Phasenwechsel
    aktualisiert. Nicht gebaut (v2.15).

    Beispiel: VPD-Warnung bei 0.6 kPa in der vegetativen Phase (Ziel 0.8-1.5),
    aber VPD-Warnung erst bei 0.3 kPa in der Blüte (Ziel 0.4-0.8).
    """

    profile_id: str
    phase_name: str  # z.B. 'vegetative', 'flowering'
    parameter: ParameterType
    warning_min: Optional[float] = None
    warning_max: Optional[float] = None
    critical_min: Optional[float] = None
    critical_max: Optional[float] = None
    target_min: float  # Optimaler Bereich — untere Grenze
    target_max: float  # Optimaler Bereich — obere Grenze

    # Quelle: die geltenden Phasenziele (REQ-003 §3a), nicht PhaseControlProfile
    # Bei Phasenwechsel läse die Engine sie und aktualisierte
    # aktive Alert-Schwellenwerte für alle Sensoren am Standort.

    PHASE_DEFAULTS: dict[str, dict[str, tuple]] = {
        'vegetative': {
            'vpd':       (0.4, 0.8, 1.5, 2.0),   # (crit_min, warn_min/target_min, target_max/warn_max, crit_max)
            'temp':      (15, 20, 30, 35),
            'humidity':  (30, 40, 70, 85),
            'ppfd':      (100, 200, 600, 1000),
        },
        'flowering': {
            'vpd':       (0.2, 0.4, 0.8, 1.2),
            'temp':      (18, 20, 28, 32),
            'humidity':  (40, 45, 60, 70),
            'ppfd':      (200, 400, 800, 1200),
        },
        'seedling': {
            'vpd':       (0.2, 0.4, 0.8, 1.0),
            'temp':      (20, 22, 28, 30),
            'humidity':  (50, 60, 80, 90),
            'ppfd':      (50, 100, 300, 500),
        },
    }

class CalibrationRecord(BaseModel):
    """Kalibrierungs-Event"""

    sensor_id: str
    calibration_date: datetime
    calibration_type: Literal['single_point', 'two_point', 'multi_point']
    reference_values: List[float] = Field(min_items=1, max_items=10)
    measured_values: List[float] = Field(min_items=1, max_items=10)
    calibrated_by: str
    calibration_solution: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=500)

    @field_validator('measured_values')
    @classmethod
    def validate_value_count_match(cls, v, info):
        ref_vals = info.data.get('reference_values', [])
        if len(v) != len(ref_vals):
            raise ValueError("Anzahl measured_values muss reference_values entsprechen")
        return v

    def calculate_calibration_params(self) -> dict:
        """Berechnet Offset und Factor aus Kalibrierpunkten"""

        if self.calibration_type == 'single_point':
            # Offset-Korrektur
            offset = self.reference_values[0] - self.measured_values[0]
            return {'offset': offset, 'factor': 1.0}

        elif self.calibration_type == 'two_point':
            # Lineare Regression
            ref = self.reference_values
            meas = self.measured_values

            # y = mx + b wobei y=reference, x=measured
            factor = (ref[1] - ref[0]) / (meas[1] - meas[0])
            offset = ref[0] - (factor * meas[0])

            return {'offset': offset, 'factor': factor}

        else:
            # Multi-Point: Least-Squares
            import numpy as np

            meas = np.array(self.measured_values)
            ref = np.array(self.reference_values)

            # Lineare Regression
            coeffs = np.polyfit(meas, ref, 1)
            factor = coeffs[0]
            offset = coeffs[1]

            # R²-Berechnung
            predictions = factor * meas + offset
            ss_res = np.sum((ref - predictions) ** 2)
            ss_tot = np.sum((ref - np.mean(ref)) ** 2)
            r_squared = 1 - (ss_res / ss_tot)

            return {
                'offset': float(offset),
                'factor': float(factor),
                'r_squared': float(r_squared)
            }
```

### TimescaleDB-Downsampling-Strategie:

Alle Sensor-Rohdaten werden primär in TimescaleDB als Hypertable gespeichert.
ArangoDB-Observations bleiben als Metadaten-Graph (Sensor→Observation-Edges, Quality-Scores,
Alerts); die eigentlichen Zeitreihenwerte liegen in TimescaleDB.

```sql
-- Hypertable für Sensor-Rohdaten
CREATE TABLE sensor_readings (
    time        TIMESTAMPTZ NOT NULL,
    sensor_id   TEXT NOT NULL,
    parameter   TEXT NOT NULL,
    value       DOUBLE PRECISION NOT NULL,
    quality_score DOUBLE PRECISION DEFAULT 1.0,
    source      TEXT NOT NULL  -- 'ha_auto', 'mqtt_auto', 'manual', etc.
);
SELECT create_hypertable('sensor_readings', 'time');

-- Index für häufige Abfragen
CREATE INDEX idx_sensor_readings_sensor_param
    ON sensor_readings (sensor_id, parameter, time DESC);

-- Retention Policy: Rohdaten 90 Tage, danach nur Aggregate
-- ADR-003 / W-014: Stufe 1 (Rohdaten) ist für alle Locations gleich (90 Tage).
-- Stufe 2 + 3 werden je nach Location.data_classification (REQ-002) differenziert.
-- Die folgende Policy gilt nur für Rohdaten — die differenzierten Stufen 2 + 3
-- werden in der Aggregat-Definition unten und im Drop-Chunks-Job (NFR-011) gesteuert.
SELECT add_retention_policy('sensor_readings', INTERVAL '90 days');

-- Continuous Aggregate: Stündliche Zusammenfassung
CREATE MATERIALIZED VIEW sensor_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    sensor_id,
    parameter,
    AVG(value) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    STDDEV(value) AS stddev_value,
    COUNT(*) AS sample_count,
    AVG(quality_score) AS avg_quality
FROM sensor_readings
GROUP BY bucket, sensor_id, parameter;

-- Refresh-Policy: stündlich aktualisieren
SELECT add_continuous_aggregate_policy('sensor_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- Continuous Aggregate: Tägliche Zusammenfassung (inkl. DLI-Akkumulation)
CREATE MATERIALIZED VIEW sensor_daily
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 day', time) AS bucket,
    sensor_id,
    parameter,
    AVG(value) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    STDDEV(value) AS stddev_value,
    COUNT(*) AS sample_count,
    -- DLI-Akkumulation: Summe der PPFD-Werte × Messintervall in Sekunden / 1e6
    -- Ergibt mol/m²/d bei parameter='ppfd' und regelmäßigem Messintervall
    SUM(CASE WHEN parameter = 'ppfd'
        THEN value * EXTRACT(EPOCH FROM '60 seconds'::interval) / 1e6
        ELSE 0 END) AS dli_mol_m2_d
FROM sensor_readings
GROUP BY bucket, sensor_id, parameter;

SELECT add_continuous_aggregate_policy('sensor_daily',
    start_offset => INTERVAL '3 days',
    end_offset   => INTERVAL '1 day',
    schedule_interval => INTERVAL '1 day');

-- Retention für Aggregate: differenziert nach Location.data_classification (ADR-003)
-- Diese pauschalen Werte werden vom NFR-011-getriebenen Drop-Chunks-Job überlagert,
-- der pro chunk die zugeordnete Location und deren data_classification prüft.
SELECT add_retention_policy('sensor_hourly', INTERVAL '730 days');  -- Default 2y
-- sensor_daily: differenzierte Retention via Custom-Job (siehe NFR-011 R-14)
```

<!-- Quelle: ADR-003 / W-014 -->
**Klassifizierungs-getriebene Retention (ADR-003):**

Die pauschalen TimescaleDB-Retention-Policies werden durch einen Custom-Drop-Chunks-Job überlagert, der pro Sensor-Chunk die zugeordnete Location und deren `data_classification` (REQ-002) prüft. Implementierung: Celery-Task läuft täglich und ruft pro Klassifikations-Klasse `drop_chunks()` mit dem entsprechenden Cutoff auf.

```python
@shared_task
def enforce_classified_sensor_retention():
    """ADR-003: Differenzierte Sensor-Retention nach Location.data_classification.

    Läuft täglich. Pro Klassifikations-Klasse werden die zugehörigen Sensor-Chunks
    mit dem klassifikations-spezifischen Cutoff via TimescaleDB drop_chunks() entfernt.
    """
    cutoffs = {
        # (data_classification, optin) → (hourly_cutoff_days, daily_cutoff_days)
        ("indoor_private", False): (730, 5 * 365),       # 2y / 5y (Default)
        ("indoor_public",  False): (730, 5 * 365),       # 2y / 5y
        ("greenhouse",     False): (730, 5 * 365),       # 2y / 5y (ohne Opt-in)
        ("greenhouse",     True):  (730, 10 * 365),      # 2y / 10y (Opt-in)
        ("outdoor_open",   False): (730, 5 * 365),       # 2y / 5y (ohne Opt-in)
        ("outdoor_open",   True):  (5 * 365, 20 * 365),  # 5y / 20y (Opt-in)
        ("unknown",        False): (730, 5 * 365),       # = indoor_private
    }
    for (classification, optin), (hourly_days, daily_days) in cutoffs.items():
        location_keys = location_repo.find_by_classification(classification, optin)
        for loc_key in location_keys:
            run_drop_chunks_for_location(
                view_name="sensor_hourly",
                location_key=loc_key,
                older_than=timedelta(days=hourly_days),
            )
            run_drop_chunks_for_location(
                view_name="sensor_daily",
                location_key=loc_key,
                older_than=timedelta(days=daily_days),
            )
```

**Forward-only-Klassifizierungs-Wechsel:** Wenn eine Location ihre `data_classification` ändert, gelten die neuen Cutoffs nur für **neu erfasste** Sensor-Werte (ab `data_classification_set_at`). Bestehende Daten behalten ihre ursprüngliche Schutzklasse — der Drop-Chunks-Job berücksichtigt das via Zeitstempel-Filter. Verhindert nachträgliche Schutz-Senkung.
<!-- /Quelle: ADR-003 / W-014 -->

**Downsampling-Stufen (Default ohne Opt-in):**
| Datenebene | Granularität | Retention (Default) | Verwendung |
|-----------|-------------|---------------------|------------|
| Rohdaten | Messintervall (10s-60s) | 90 Tage (alle Klassifikationen) | Echtzeit-Dashboard, Anomalie-Erkennung |
| Stündlich | 1h-Aggregate | 2 Jahre Default; 5 Jahre für `outdoor_open` | Trend-Analyse, 7-Tage-Charts |
| Täglich | 1d-Aggregate (+DLI) | 5 Jahre Default; 10/20 Jahre via Opt-in (NFR-011 R-14) | Langzeit-Vergleich, Saison-Überblick |
| Saison-Aggregat | pro `seasonal_cycle` | Unbegrenzt (REQ-003 §2 `sensor_aggregates`) | Mehrjähresvergleich für Dauerkulturen |

**DLI-Berechnung:** Der Daily Light Integral wird als Continuous Aggregate über die
tägliche PPFD-Summe berechnet (`dli_mol_m2_d`). Bei lückenhaften Daten (z.B. durch
Interpolation) wird der DLI-Wert mit dem Anteil der verfügbaren Datenpunkte skaliert
und ein `dli_confidence`-Flag gesetzt.

**Löschen von Messwerten (v2.12, #3140 / F-16):** Messwerte eines Sensors (`IObservationRepository.delete_by_sensor`) oder eines Mandanten (`delete_by_tenant`, aus dem Löschinventar — Mandantenlöschung, Rollback und Aufräumlauf eines Imports) werden in einer Transaktion gelöscht: Rohwerte aus `sensor_readings` sowie die Buckets aus `sensor_hourly` und `sensor_daily` direkt in deren Materialisierungstabellen. Jedes Löschen merkt in TimescaleDB seinen Zeitraum für das nächste Neuberechnen vor; ein späteres Neuberechnen über diesen Zeitraum bildet die Buckets **aller** Mandanten aus den Rohwerten neu und löscht die, für die es keine Rohwerte mehr gibt. Deshalb schuldet jedes Löschen ein Neuberechnen genau seines Zeitraums, das an genau einer Stelle im Datenzugriff ausgeführt wird:

- `sensor_hourly` über den Zeitraum der gelöschten Rohwerte, auf ganze Stunden erweitert und auf die wirksame Rohwert-Aufbewahrung begrenzt;
- `sensor_daily` über den Zeitraum der gelöschten Rohwerte und Stundenwerte, auf ganze Tage erweitert und auf die wirksame Stundenwert-Aufbewahrung begrenzt.

Die Fristen liest das Repository aus den Retention-Policies der Datenbank (ohne Policy: 90 Tage Rohwerte, 730 Tage Stundenwerte); eine Retention-Policy ohne lesbares `drop_after` (etwa `drop_created_before`) gilt als Fehler, nicht als Konstante — sie könnte weniger behalten. Das Neuberechnen scheitert dann, bis die Policy korrigiert ist (siehe unten: die Fenster bleiben vorgemerkt). Jenseits der Fristen berechnet es nichts neu, denn dort fehlen die Quellzeilen, und ein Neuberechnen löschte die Werte anderer Mandanten. Das Ende jedes Fensters liegt beim letzten Bucket, den die Refresh-Policy schon hinter sich hat (`end_offset`, 1 Stunde bzw. 1 Tag): Ein explizites Neuberechnen begrenzt sein Ende nicht selbst auf „jetzt“ und materialisierte sonst die laufende Stunde und den laufenden Tag aller Mandanten vorzeitig (gemessen, TimescaleDB 2.32.1); diesen jüngsten Zeitraum baut die Refresh-Policy. Hat das Löschen nichts entfernt, berechnet es nichts neu.

**Dauerhaft vorgemerkt, im Hintergrund nachgeholt (v2.13, #3243):** Das Löschen schreibt die beiden Fenster — schon auf ganze Buckets erweitert und auf die zum Löschzeitpunkt wirksamen Fristen und das `end_offset` begrenzt — in **derselben Transaktion** als eine Zeile in die TimescaleDB-Tabelle `aggregate_refresh_outbox` (Migration 004). Die Zeile enthält nur die Zeitfenster, Erstellzeit, Versuchszähler, Zeitpunkt und Fehlertext des letzten Versuchs — keinen Mandanten- oder Sensorschlüssel, denn das Neuberechnen gilt einem Zeitraum über alle Mandanten. Ein Löschen, das zurückgerollt wird, hinterlässt keine Zeile; ein bestätigtes Löschen hat seine Fenster vor jedem möglichen Fehlschlag gesichert.

Der Celery-Beat `catch_up_aggregate_refreshes` (alle 5 Minuten, nur mit `TIMESCALEDB_ENABLED`) arbeitet die Zeilen ab: höchstens 50 je Lauf, jede höchstens einmal, zuerst die nie versuchten, dann die am längsten nicht versuchte (`ORDER BY last_attempt_at NULLS FIRST, id`), je Zeile `sensor_hourly` vor `sensor_daily`. Zeilen, die dauerhaft scheitern, halten so keine neuere auf: Ein Fehlversuch stellt die Zeile hinter alle seither nicht versuchten. Jedes Fenster wird beim Ausführen **erneut** auf die dann wirksamen Fristen begrenzt — eine spät ausgeführte Zeile darf nicht vor die inzwischen weitergewanderte Aufbewahrung reichen (#3172). Erst wenn beide Fenster neu berechnet sind, wird die Zeile gelöscht; scheitert ein Neuberechnen, protokolliert das Repository `aggregate_refresh_after_change_failed` (Sicht, Zeitraum) und `aggregate_refresh_pending_failed` (Zeile, Versuch), die Zeile behält ihre Fenster, zählt den Versuch hoch, speichert Zeitpunkt und Fehlertext und wird bei einem späteren Lauf wiederholt; ab dem fünften Fehlversuch meldet jeder weitere zusätzlich `aggregate_refresh_pending_stuck` (Warnung). Es gibt keine Dead-Letter-Ablage: Eine Zeile bleibt, bis sie gelingt oder der Betreiber sie löscht. Erreicht der Lauf das weiche Zeitlimit des Tasks (30 Minuten; Celery löst es per Signal mitten im laufenden Statement aus), bricht das Repository das laufende Statement auf dem Server ab (`cancel`) und wartet, bis der Server es beendet hat, zählt an der Zeile eine Unterbrechung (`interrupted_count`, mit Zeitpunkt in `last_attempt_at`, kein Fehlversuch, `aggregate_refresh_pending_interrupted`) und beendet den Lauf mit dem Zeitlimit; ab der zweiten Unterbrechung derselben Zeile meldet jede weitere `aggregate_refresh_pending_stuck` (Grund `time_limit`) — ein Neuberechnen, das länger als das Zeitlimit dauert, gelingt nie. Durch den Zeitpunkt rückt die Zeile hinter alle seither nicht versuchten. Vorher ersetzte ein Fehler beim Zurücksetzen der Verbindung das Zeitlimit, die Zeile zählte einen Fehlversuch mit irreführendem Text, und der Lauf ging bis zum harten Abbruch weiter (gemessen, Review). Zwei Worker gleichzeitig nehmen verschiedene Zeilen: Die Zeile wird mit `FOR UPDATE SKIP LOCKED` auf einer eigenen Verbindung gesperrt, deren Transaktion endet, wenn das Neuberechnen zurückgekehrt ist oder abgebrochen wurde; das Neuberechnen selbst läuft auf einer zweiten Verbindung im Autocommit, weil `refresh_continuous_aggregate` nicht in einem Transaktionsblock laufen kann. Stirbt ein Worker (harter Abbruch, `SIGKILL`, Knotenverlust), beendet der Server die Claim-Transaktion, sobald er die geschlossene Verbindung bemerkt, und die Zeile bleibt; das Statement auf der zweiten Verbindung kann dann noch weiterlaufen, bis es fertig ist oder dem Client antworten will — das kann der Client nicht abdecken.

**Kein Neuberechnen, während ein Import Messwerte schreibt (v2.13-Review):** Ein Mandanten-Import schreibt Rohwerte seitenweise, jede Seite in eigener Transaktion, und die archivierten Stunden- und Tageswerte vor seinen Stichtagen direkt, nur wo noch keiner steht (REQ-056 §8.4 Schritt 7). Ein Neuberechnen zwischen zwei Seiten bildet eine Stunde (oder einen Tag) aus einem Teil der Zeilen darunter; der Import überspringt dann den archivierten Wert und berechnet ihn selbst nicht neu — der falsche Wert bliebe (gemessen, TimescaleDB 2.32.2: Stunde mit zwei Rohwerten, eingeschobenes Nachholen nach dem ersten → Wert aus einem Rohwert statt des Archivwerts). Dasselbe tat das eigene Neuberechnen eines zweiten, gleichzeitigen Imports (gemessen). Deshalb hält die Messwert-Phase eines Imports (vom ersten Schreiben bis nach seinem eigenen Neuberechnen) die PostgreSQL-Advisory-Sperre `READINGS_WRITE_LOCK` **exklusiv** (Sitzungssperre auf einer eigenen Verbindung außerhalb des Pools, mit dem Verbindungs-Timeout des Pools, auf jedem Ausgang geschlossen): Die Messwert-Phasen mehrerer Importe laufen nacheinander. Ein wartender Import versucht die Sperre jede Sekunde erneut und hält dabei seinen Heartbeat am Leben (alle 30 Sekunden), damit der Aufräumlauf ihn nicht nach sechs Stunden als verwaist behandelt; nach einer Stunde Warten scheitert er (`tenant_import.readings_lock_wait_exceeded`) und wird zurückgerollt. Seinen Zeitpunkt, die Fristen, die Stichtage und die Reichweite der Refresh-Policies liest der Import erst, wenn er die Sperre hält: Mit der Reichweite von vor dem Warten übersprang er Stundenwerte ohne Rohwerte darunter als `in_refresh_window`, die nach dem Warten keine Policy mehr erreicht — nichts hätte sie gebildet (#3243, drittes Review). Die Sperrverbindung ruht die ganze Phase und kann unbemerkt sterben (Idle-Timeout, Pooler, Firewall) — mit ihr die Sperre: Der Import prüft sie vor jedem Schreiben und Neuberechnen und beim Verlassen der Phase; eine verlorene Sperre lässt den Import scheitern (`tenant_import.readings_lock_lost`), statt dass er `completed` endet. Nachholen und das sofortige Ausführen nach einem gescheiterten Import versuchen die Sperre je Zeile nur in der Claim-Transaktion (`pg_try_advisory_xact_lock`) und warten nie: Ist sie belegt — ein Import schreibt, **oder** ein anderer Worker berechnet gerade eine Zeile neu (die Sperre ist auch unter Neuberechnungen exklusiv) —, endet der Lauf als `deferred`, die Zeilen bleiben für den nächsten Beat. Ein Import, der während eines Nachholens beginnt, wartet höchstens das Neuberechnen dieser einen Zeile ab. Das eigene Neuberechnen des Imports nimmt die Sperre nicht und kann nicht auf sich selbst warten; stirbt der Worker, gibt der Server die Sperre mit der Verbindung frei. Ein Nachholen **nach** dem Import (Löschen → Import → Nachholen) bildet die Stunden aus allen eingespielten Rohwerten und ergibt dieselben Werte wie das Archiv (gemessen). Eine ununterbrochene Folge sich überlappender Importe verschiebt das Nachholen entsprechend.

**Die Refresh-Policies von TimescaleDB nehmen keine Sperre:** Ein Lauf des Tages-Jobs zwischen zwei Seiten bildet etwa bei einem Garten, dessen erste Werte vorgestern liegen, den vorgestrigen Tag aus einer Stunde, und der archivierte Tageswert wird übersprungen (gemessen); der nächste Lauf der Policy käme erst, wenn der Tag ihr Fenster schon verlassen hat. Deshalb berechnet der Import am Ende seiner Messwert-Phase seine eigenen Daten innerhalb der Policy-Fenster noch einmal neu — `sensor_hourly` ab der ersten ganzen Stunde nach `jetzt − start_offset`, `sensor_daily` ab dem ersten ganzen Tag danach (`policy_window_refresh_periods`). Das tut nichts, was der nächste Policy-Lauf nicht auch täte: Gemessen gegen die Nachbar-Zustände `aged`, `policy_only`, `no_raw` und `empty` ändert es keinen Wert anderer Mandanten; ein künstlich ohne Ebene darunter geschriebener Tageswert im Policy-Fenster — den der Import selbst nie schreibt — verschwindet dabei, aber ebenso beim nächsten Lauf des Policy-Jobs ohne dieses Neuberechnen (gemessen).

Wer wann neu berechnet:

- **Sensor-Löschen** (HTTP) und das **Zurücknehmen eines Messwerts**, dessen Sensor während der Erfassung verschwand (`ObservationService`): nur vorgemerkt, die Anfrage wartet nicht auf das Neuberechnen.
- **Mandantenlöschung**: nur vorgemerkt. Ein erneuter Lauf derselben Löschung findet keine Messwerte mehr, schuldet nichts Neues — und verliert nichts, denn die Zeile des ersten Laufs bleibt bis zum erfolgreichen Nachholen bestehen.
- **Rollback und Aufräumlauf eines gescheiterten Imports** (`abandoned_import`): vorgemerkt **und** vor der Rückkehr versucht (die eigene Zeile, wartet notfalls auf einen Worker, der sie gerade hält, nicht aber auf einen laufenden Import). Scheitert es (`aggregate_refresh_drain_left_after_failure`) oder ist die Sperre belegt — ein Import schreibt Messwerte oder der Beat berechnet gerade irgendeine Zeile neu (`aggregate_refresh_drain_deferred`) —, bleibt die Zeile für den Beat, und das Löschen selbst gilt als erfolgreich; auch dann läuft das Nachholen nie zwischen zwei Seiten eines neu gestarteten Imports (Sperre oben). Die Stichtage dieses Falls stehen in der Zeile und werden beim Nachholen nicht aus den — dann gelöschten — Zeilen neu abgeleitet; ist eine der beiden Fristen nicht lesbar, scheitert dieses Löschen, bevor etwas entfernt wird, denn ohne Fristen gibt es keine Stichtage. Wiederholt der Beat `resume_tenant_erasures` oder der Task `run_tenant_erasure` einen solchen Löschauftrag (Herkunft `abandoned_import`) und erreicht dabei sein weiches Zeitlimit, gilt dasselbe wie beim Nachholen: Das Statement wird abgebrochen, die Zeile zählt eine Unterbrechung, keinen Fehlversuch; der Löschauftrag wird als offener Versuch vermerkt (`partially_completed` — die Wiederholung findet die Messwerte gelöscht und schließt ab), und der Task endet mit dem Zeitlimit, statt bis zum harten Abbruch weiterzulaufen. Rollback und Aufräumlauf eines Imports löschen in einem eigenen Thread der asynchronen Brücke; das Zeitlimit, ein Signal, erreicht nur den Hauptthread des Tasks und unterbricht dieses Löschen nicht.

**Grenzen der Zusage:** Zwischen dem Löschen und dem Nachholen (bis zu einem Beat-Intervall, bei Fehlern länger) bleibt der Zeitraum in TimescaleDB vorgemerkt; ein Neuberechnen, das in dieser Zeit aus anderem Grund über ihn läuft, ist ebenfalls auf die Fristen begrenzt. Ohne TimescaleDB (`TIMESCALEDB_ENABLED=false`) löscht und vormerkt nichts, und der Beat ist nicht eingeplant. Die Tabelle legt nur der Start der API an (Migration 004, `app/main.py`), nicht der Worker: Läuft ein Worker der neuen Version vor der API, scheitert jedes Löschen von Messwerten im Worker mit `UndefinedTable` und wird ganz zurückgerollt (gemessen; der Auftrag wird später wiederholt), und der Beat meldet `UndefinedTable` — beim Update daher die API zuerst starten. Während eines rollenden Updates hält ein Import auf einem Worker der alten Version keine Sperre, während ein neuer Worker schon nachholt: Importe vor dem Update beenden oder währenddessen keine starten.

**Grenze für `metadata` bei der Erfassung (v2.12):** Eine Messwert-Erfassung über die API lehnt `metadata` ab, die als JSON länger als 131072 Zeichen oder tiefer als 32 Ebenen ist (`422`). Das ist die Grenze des Archivlesers eines Mandanten-Exports (REQ-056 §8.3); ein gespeicherter Messwert lässt so die Rückleseprüfung des Exports nicht scheitern.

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
| Sensor-Daten (Tenant-scoped) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Sensor-Konfiguration | Alle Rollen | Technik | Technik | Technik | Technische Konfiguration im Mandanten, §3.4 |
| HA-Integration-Config | Technik | Technik | Technik | Technik | Enthält Zugangsdaten — auch Lesen ist Technik |
| HA-Entity-Liste der Instanz (`/ha/*-entities`, `/tanks/ha-entities`) | Technik | — | — | — | Nur die dem Mandanten freigegebenen Entitäten (§4c) |
| HA-Entity-Freigaben (`tenant_ha_entity_grants`) | Plattform-Admin | Plattform-Admin | — | Plattform-Admin | Instanzweit, je Mandant (§4c) |
| Manuelle Messwert-Eingabe | — | Ab Gärtner | Ab Gärtner | — | — |

## 4a. Home Assistant — Optionalitätsprinzip

**Home Assistant ist eine vollständig optionale Integration.** Kamerplanter ist ohne Home Assistant uneingeschränkt nutzbar — alle Funktionen (Phasensteuerung, Düngung, Aufgaben, Ernte, IPM, etc.) arbeiten unabhängig von HA.

### Aktivierungsbedingung

Die HA-Integration gilt als **aktiviert**, wenn der **Plattform-Admin** in den Kontoeinstellungen (Tab „Home Assistant", nur für Plattform-Admins sichtbar; `PUT /api/v1/admin/settings/home-assistant`) oder per Umgebung (`HA_URL`/`HA_ACCESS_TOKEN`) eine `ha_url` und ein Token hinterlegt hat (`ha_token_set == true` in `GET …/weather-sources/available`). Es gibt **eine** Verbindung je Installation, keine je Nutzer oder Mandant (§4c). *(Korrigiert in v2.10: bis dahin stand hier, jeder Nutzer hinterlege URL und Token in seinen eigenen Kontoeinstellungen — die Einstellung ist installationsweit und dem Plattform-Admin vorbehalten; ein `ha_token` am Nutzer gibt es nicht.)*

### UI-Visibility-Regel (systemweit)

Wenn die HA-Integration **nicht aktiviert** ist (`ha_token_set == false` oder `ha_url` nicht gesetzt), werden folgende UI-Elemente **ausgeblendet** (nicht deaktiviert, sondern vollständig nicht gerendert):

| Bereich | Ausgeblendete Elemente |
|---------|----------------------|
| **Sensor-Konfiguration** (REQ-005) | `ha_entity_id`-Feld, HA-Verbindungsstatus-Chip, Auto-Mode-Auswahl |
| **Aktorik** (REQ-018) | `ha_entity_id`-Feld auf Actuator, Protocol-Option `home_assistant`, HA-Service-Call-Logs |
| **Tankmanagement** (REQ-014) | HA-Entity-Zuordnung für Tank-Sensoren |
| **AccountSettingsPage** (REQ-023) | Tab „Integrationen" bleibt sichtbar (dort erfolgt die Aktivierung) |
| **Dashboard** (REQ-009) | HA-Verbindungsstatus-Widget |

**Implementierungshinweis:** Das Frontend prüft `user.ha_token_set` (aus `GET /api/v1/users/me`) und steuert die Sichtbarkeit über einen zentralen `useHaIntegration()`-Hook, der einen Boolean `isHaEnabled` bereitstellt. Komponenten verwenden diesen Hook, um HA-spezifische Felder und Panels bedingt zu rendern.

**Backend-Verhalten ohne HA:** Sensoren und Aktoren können weiterhin angelegt werden — `ha_entity_id` bleibt `Optional[str]` und wird einfach nicht gesetzt. Die Fallback-Kette (Auto → Semi-Auto → Wetter-API → Manual) übergeht die HA-Stufe automatisch, wenn keine HA-Credentials hinterlegt sind.

## 4b. Smart-Home-Gesamtdeaktivierung

**Über die HA-spezifische Deaktivierung (§4a) hinaus** bietet Kamerplanter eine vollständige Smart-Home-Deaktivierung für Nutzer, die keine Sensorik, Aktorik oder IoT-Hardware verwenden. Dies vereinfacht die Oberfläche erheblich und entfernt alle technischen Elemente, die für rein manuelle Pflanzenpflege irrelevant sind.

### Steuerung

Die Deaktivierung erfolgt über das Feld `UserPreference.smart_home_enabled` (REQ-020 v1.6):

- **Default: `false`** — Neue Nutzer starten ohne Smart-Home-Funktionen
- **Aktivierung:** Im Onboarding-Wizard (Schritt 2, Frage: "Nutzt du Smart-Home-Geräte oder Sensoren?") oder jederzeit in AccountSettings → Tab "Integrationen"
- **Vorrang vor `ha_token_set`:** Auch bei konfiguriertem HA-Token werden Smart-Home-Funktionen ausgeblendet, wenn `smart_home_enabled == false`. Der Toggle ist der übergeordnete Schalter.

### Verhältnis zu §4a (HA-Optionalität)

| Zustand | `smart_home_enabled` | `ha_token_set` | Ergebnis |
|---------|---------------------|----------------|----------|
| **Kein Smart Home** | `false` | `false` | Alle Smart-Home-UI ausgeblendet (§4b) |
| **Smart Home ohne HA** | `true` | `false` | Sensoren/Aktoren sichtbar, nur HA-spezifische Felder ausgeblendet (§4a) |
| **Smart Home mit HA** | `true` | `true` | Alles sichtbar |
| **Deaktiviert trotz HA** | `false` | `true` | Alle Smart-Home-UI ausgeblendet (§4b hat Vorrang) |

### UI-Visibility-Matrix (bei `smart_home_enabled == false`)

| Bereich | Ausgeblendete Elemente | Auswirkung |
|---------|----------------------|------------|
| **Navigation** (Sidebar) | Menüpunkte "Sensoren", "Aktoren", "Umgebungssteuerung" | Komplette Sektionen nicht sichtbar |
| **Sensor-Konfiguration** (REQ-005) | Gesamter Sensor-Bereich: Sensor-CRUD, Kalibrierung, Health-Monitoring, Observations-History | Keine Sensor-Verwaltung möglich |
| **Aktorik** (REQ-018) | Gesamter Aktor-Bereich: Actuator-CRUD, Control-Rules, Schedules, Overrides, Emergency-Stop | Keine Aktorik-Steuerung möglich |
| **Tankmanagement** (REQ-014) | Sensor-Binding-Sektion, Live-Query-Button, HA/MQTT-Source-Badges, automatische Zustandserfassung | Tank-Zustände nur manuell erfassbar, ohne Sensor-Hinweise |
| **Düngung** (REQ-004) | Live-EC-Anzeige, automatische EC-Übernahme aus Tank-Sensor, Sensor-EC-Abgleich bei FeedingEvent-Erfassung, Runoff-Sensor-Integration | EC/pH-Werte nur manuell eingebbar, keine Auto-Fill-Funktion |
| **Dashboard** (REQ-009) | Klimadaten-Widgets (VPD-Heatmap, Temperatur-Trends, CO₂-Monitoring, DLI-Tracker), Sensor-Alert-History, Live-Messwert-Karten | Dashboard zeigt nur aufgaben-, pflanzen- und ernte-basierte Widgets |
| **Standort-Detail** (REQ-002) | Sensor-Zuordnung an Slots/Locations, Sensor-Liste pro Standort | Standorte ohne Sensor-Referenzen |
| **Pflanzdurchlauf** (REQ-013) | Sensor-basierte Phase-Transition-Trigger, VPD/EC-Zielwert-Anzeige bei aktiver Phase | Phasenübergänge nur manuell oder zeitbasiert |
| **AccountSettings** (REQ-023) | Tab "Integrationen" zeigt den Smart-Home-Toggle prominent an; HA-Konfiguration nur sichtbar wenn `smart_home_enabled == true` |

### Verhalten bei Deaktivierung

- **Bestehende Sensor-Daten bleiben erhalten:** Deaktivierung löscht keine Daten. Bei Reaktivierung sind alle Sensoren, Observations und Kalibrierungen wieder verfügbar.
- **Celery-Tasks pausiert:** Sensor-Health-Checks, automatische Alert-Generierung und HA-Polling werden für Nutzer mit `smart_home_enabled == false` übersprungen.
- **API-Endpunkte bleiben erreichbar:** Die Deaktivierung ist rein UI-seitig. API-Endpunkte für Sensoren/Aktoren bleiben funktional (M2M-Zugriff, zukünftige Integrationen). Die API liefert jedoch einen Hinweis-Header `X-Smart-Home-Disabled: true` wenn der anfragende User Smart Home deaktiviert hat.
- **Manuelle Messwert-Eingabe entfällt:** Bei `smart_home_enabled == false` werden auch die manuellen Messwert-Eingabeformulare ausgeblendet (Temperatur, Feuchte, EC, pH etc.). Der Nutzer arbeitet ausschließlich mit Planwerten und manuell erfassten Tank-Zuständen über das vereinfachte Tankmanagement-Formular.
- **Wetter-Integration bleibt aktiv:** Wetter-API-Daten für Freiland-Standorte (DWD, Open-Meteo) werden unabhängig von `smart_home_enabled` abgerufen — Wetter ist keine "Smart-Home-Funktion" sondern ein externer Datendienst.

### Frontend-Implementierung

```typescript
// Hook: useSmartHomeEnabled()
// Prüft UserPreference.smart_home_enabled
// Analog zu useHaIntegration(), aber übergeordnet

function useSmartHomeEnabled(): { isSmartHomeEnabled: boolean } {
  const smartHomeEnabled = useSelector(
    (state: RootState) => state.userPreferences.smart_home_enabled
  );
  return useMemo(() => ({
    isSmartHomeEnabled: smartHomeEnabled ?? false,
  }), [smartHomeEnabled]);
}

// Komponenten-Verwendung:
// const { isSmartHomeEnabled } = useSmartHomeEnabled();
// {isSmartHomeEnabled && <SensorSection />}
// {isSmartHomeEnabled && <ActuatorPanel />}
// {isSmartHomeEnabled && <LiveEcDisplay />}
```

### User Stories

- **US-005-SH-01:** "Als Hobby-Gärtner ohne Smart-Home-Geräte möchte ich eine aufgeräumte Oberfläche ohne Sensor- und Aktor-Elemente sehen, damit ich mich auf die reine Pflanzenpflege konzentrieren kann."
- **US-005-SH-02:** "Als Nutzer, der später Sensoren nachrüsten möchte, möchte ich die Smart-Home-Funktionen jederzeit in den Einstellungen aktivieren können, ohne Daten zu verlieren."
- **US-005-SH-03:** "Als fortgeschrittener Nutzer mit Smart-Home möchte ich beim Düngen den EC-Wert automatisch aus dem Tank-Sensor übernehmen können, damit ich keine Werte manuell abtippen muss." (Nur bei `smart_home_enabled == true`)

## 4c. Home Assistant — Single-Household-Instanz und Entity-Freigaben (MT-015)

**Betreiberentscheidung (Modell A, 2026-10-04, #2112):** Kamerplanter ist mit **einer** Home-Assistant-Instanz verbunden — der des Betreibers, mit seinem Token — und diese Verbindung gilt für **alle** Mandanten. Das ist für eine selbst gehostete Haushalts-Installation gedacht. Ein geteiltes SaaS-Angebot braucht eine HA-Verbindung je Mandant (Modell B, Audit MT-015); bis dahin begrenzt eine Freigabeliste, was ein Mandant von dieser einen Instanz nutzen kann.

**Freigaben (`tenant_ha_entity_grants`):** eine Zeile je `(tenant_key, entity_id)`, eindeutig. Gepflegt vom **Plattform-Admin** (`/api/v1/admin/ha-entity-grants/tenants/{tenant_key}`: Liste, Inventur mit Freigabestand, Freigeben, Zurückziehen; UI: Admin → Mandant bearbeiten → „Home-Assistant-Entitäten"). Ein `notify`-Dienst wird wie eine Entität als `notify.<dienst>` freigegeben. Gelöscht mit dem Mandanten (REQ-024-Löschinventar).

**Wo die Freigabe gilt:**

| Pfad | Verhalten ohne Freigabe |
|------|------------------------|
| Sensor anlegen / `ha_entity_id` ändern (Tank, Standort, Location) | `422 HA_ENTITY_NOT_GRANTED`, wertfrei (keine Entity-ID im Fehler) |
| Aktor anlegen / `ha_entity_id` ändern (REQ-018) | `422 HA_ENTITY_NOT_GRANTED` |
| Wetterquelle speichern oder testen, HA-Modus A/B (REQ-046) | `422 HA_ENTITY_NOT_GRANTED` je Feld |
| HA-Benachrichtigungsziel ändern (`notify_service`, `tts_entity_id`, REQ-030) | `422 HA_ENTITY_NOT_GRANTED` |
| `…/sensors/live`, Tank-Live-Status, Frostwarnung, Tagebuch-Umweltsnapshot, Gieß-Vorschlag | Entität wird nicht abgefragt; `errors` meldet `not_granted` |
| Ingest (`ingest_ha_readings`), Tank-Sync, Aktor-Status-Sync, Regelkreis-Messwerte | übersprungen, im Log nur gezählt (`not_granted`), nie Entity-ID oder Wert |
| Aktor schalten (Befehl, Regel, Zeitplan, Not-Aus) | kein HA-Aufruf; Rückfall auf die manuelle Aufgabe wie bei HA-Ausfall |
| Wetterabruf (`fetch_weather_forecasts`) | nicht freigegebene Einzelsensoren bleiben unzugeordnet; nicht freigegebene `weather.*`-Entität → Quelle gilt als nicht verfügbar, die Fallback-Kette geht weiter |
| HA-Benachrichtigung senden | `notify`/`tts` nur, wenn für den **Mandanten der Benachrichtigung** freigegeben (Präferenzen sind nutzerweit) |

Geprüft wird immer gegen den Mandanten des **Elternobjekts** (Tank, Standort, Location über ihren Standort, Aktor). Ein unverändert gespeicherter Bestandswert blockiert das Ändern anderer Felder nicht (Sensor, Aktor, Benachrichtigungsziel); beim Wetter wird die ganze Quellenliste gespeichert, eine zurückgezogene Entität muss dort aus der HA-Quelle entfernt werden.

**Entity-Listen:** `GET /t/{slug}/ha/weather-entities`, `/ha/sensor-entities` und `/tanks/ha-entities` verlangen `technical` (wie `actuators/integrations/home-assistant/entities`) und liefern nur freigegebene Entitäten. Ohne `technical` fragt das Frontend die Listen nicht ab und erklärt stattdessen; die Entity-ID eines Sensors bleibt von Hand eintragbar und wird beim Speichern gegen die Freigaben geprüft.

**Bestand (Migration v0084):** Beim Upgrade wird jede bereits referenzierte Entität dem referenzierenden Mandanten freigegeben (`source: migration`) — Sensoren (Mandant des Elternobjekts), Aktoren, HA-Wetterquellen und HA-Benachrichtigungsziele **aktivierter** Kanäle (allen Mandanten, in denen der Nutzer aktives Mitglied ist; ohne gesetzten Dienst `notify.notify`, der Sende-Standard). Nichts, was vor dem Upgrade funktionierte, hört dadurch auf. Bewusst **keine** zeitliche Altbestandsregel ohne Zeile: eine gesäte Freigabe ist sichtbar und vom Plattform-Admin zurückziehbar. Nicht wohlgeformte Entity-IDs werden nicht freigegeben (sie waren nie lesbar).

**Light-Modus (REQ-027):** ein Haushalt, ein Mandant, der einzige Nutzer ist der Betreiber, und es gibt keinen Admin-Bereich für Mandanten. Dort **gibt das Binden eine Entität frei** (`source: light_mode`) statt mit 422 abzulehnen, und die Entity-Listen zeigen die ganze Inventur; das Speichern eines HA-Benachrichtigungskanals gibt auch den Standarddienst frei, den ein Versand anwählt. Lesen bleibt an echte Freigabe-Zeilen gebunden — dieselben, gegen die nach einem Wechsel in den Full-Modus geprüft wird. Nicht wohlgeformte Entity-IDs werden auch hier abgelehnt.

**Nicht abgedeckt:** HA-Events (`kamerplanter_notification`) und persistente Benachrichtigungen gehen weiter an die eine Instanz; sie adressieren keine Entität.

## 5. Abhängigkeiten

**Erforderliche externe Systeme:**
- Home Assistant (optional, für Auto-Mode — siehe §4a Optionalitätsprinzip)
- MQTT Broker (optional, z.B. Mosquitto)
- TimescaleDB (empfohlen für Zeitreihen)
- Wetter-API (optional, für Freiland): DWD Open Data, OpenWeatherMap oder Open-Meteo <!-- G-010 -->

**Erforderliche Module:**
- REQ-003 (Phasen): RequirementProfile für Soll-Ist-Vergleich
- REQ-002 (Standort): Location für Sensor-Zuordnung, GPS-Koordinaten für Wetter-API <!-- G-010 -->
- REQ-011 (Externe Anreicherung): Adapter-Registry-Pattern für Wetter-Adapter <!-- G-010 -->

**Wird benötigt von:**
- REQ-003 (Phasen): VPD-Berechnung, Klima-Validierung
- REQ-004 (Düngung): EC/pH für Nährlösungs-Kontrolle
- REQ-006 (Aufgaben): Wetter-basierte Task-Generierung (Frostschutz, Sturmsicherung) <!-- G-010 -->
- REQ-009 (Dashboard): Real-Time-Daten für Widgets, Wetter-Widget für Outdoor-Sites <!-- G-010 -->
- REQ-010 (IPM): Klimadaten für Schädlings-Risiko-Modelle
- REQ-014 (Tankmanagement): **MITTEL** — Tank-Sensoren für automatische Zustandserfassung (pH, EC, Füllstand, Wassertemperatur)
- REQ-022 (Pflegeerinnerungen): Wetter-Daten für die Gieß-Erinnerung, mittelbar über die Bodenwasser-Bilanz (REQ-037 §3.4) <!-- G-010 -->

**Python-Bibliotheken:**
- `requests` - HTTP für HA REST API
- `paho-mqtt` - MQTT Client
- `websocket-client` - HA WebSocket
- `psycopg2` / `asyncpg` - TimescaleDB-Client (PostgreSQL)

## 6. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **Graceful Degradation:** System voll funktionsfähig ohne HA/Sensoren
- [ ] **HA-Integration:** REST API + WebSocket für 5+ Sensor-Typen
- [ ] **MQTT-Support:** Subscription auf Topics mit JSON-Parsing
- [ ] **Manuelle Eingabe:** Web-Formular mit Plausibilitätsprüfung
- [ ] **Datenquellen-Kennzeichnung:** UI zeigt deutlich Auto vs. Manual
- [ ] **Quality-Scoring:** Jede Observation hat berechneten Quality-Score
- [ ] **Historical Trending:** 30 Tage Verlauf mit Chart-Visualisierung
- [ ] **Multi-Sensor-Aggregation:** Durchschnitt bei 2+ Sensoren pro Parameter/Location
- [ ] **Sensor-Health-Monitoring:** Automatische Erkennung von Ausfällen
- [ ] **Auto-Task-Generation:** Manual-Measurement-Task bei Ausfall >24h
- [ ] **Interpolation:** Kurze Lücken (<2h) werden interpoliert
- [ ] **Kalibrierungs-Workflow:** UI für 1-Point, 2-Point, Multi-Point Calibration
- [ ] **Kalibrierungs-Erinnerung:** Alert bei >90 Tage seit letzter Kalibration
- [ ] **Anomalie-Erkennung:** Statistische Ausreißer-Erkennung (Z-Score)
- [ ] **Rate-of-Change-Validierung:** Warnung bei unplausiblen Sprüngen
- [ ] **Export-Funktion:** CSV-Export für externe Analysen
- [ ] **Leaf-VPD:** Blatttemperatur-basierte VPD-Berechnung (leaf_temp ParameterType)
- [ ] **Erweiterte ParameterTypes:** leaf_temp, substrate_temp, water_temp, do, orp, flow_rate, air_velocity
- [ ] **Zweistufige Anomalie-Schwelle:** Z-Score > 3.0 = warning, > 4.0 = critical; gleitendes Fenster konfigurierbar
- [ ] **Phasenabhängige Alerts:** Nicht gebaut. PhaseAlertProfile mit dynamischen Schwellenwerten aus den geltenden Phasenzielen (REQ-003 §3a)
- [ ] **Sensorplatzierung:** mounting_height_cm, mounting_position, representative_area_m2 als Qualitätsfaktoren
- [ ] **Parameterspezifische Ausfall-Schwellen:** Schnell-veränderliche Parameter (temp, VPD: 2h) vs. träge (EC, soil_moisture: 6-8h)
- [ ] **Parameterspezifische Interpolation:** ppfd max 0.5h, soil_moisture bis 6h, temp/humidity 2h
- [ ] **Lichtspektrum-Parameter:** r_fr_ratio, blue_fraction, par_spectrum in ParameterType
- [ ] **Substratfeuchte-Differenzierung:** soil_moisture_method + soil_moisture_unit pro Sensor, substrate_type_key
- [ ] **TimescaleDB-Downsampling:** Hypertable + Continuous Aggregates (stündlich, täglich), Retention 90d/1y/unbegrenzt
- [ ] **DLI-Akkumulation:** Daily Light Integral als Continuous Aggregate über PPFD-Summe
- [ ] **Manual Quality-Score:** Differenziert nach Gerätekalibrierung und Gerätegenauigkeit
- [ ] **Entity-ID-Inferenz:** Nutzerbestätigung beim erstmaligen Sensor-Onboarding empfohlen
- [ ] **Alert-System:** Konfigurierbare Min/Max-Schwellenwerte
- [ ] **Battery-Monitoring:** Warnung bei <20% Batterie (wenn verfügbar)
- [ ] **Offline-Modus:** Mobile-App speichert Eingaben lokal und synct später
- [ ] **Wetter-API-Anbindung:** Mindestens ein Wetter-Adapter (DWD/OpenWeatherMap/Open-Meteo) implementiert <!-- G-010 -->
- [ ] **Wetter-Adapter-Registry:** Erweiterbar über Adapter-Pattern analog REQ-011 <!-- G-010 -->
- [ ] **WeatherForecast-Collection:** `weather_forecasts` mit täglicher Aktualisierung für Outdoor/Greenhouse-Sites <!-- G-010 -->
- [ ] **Frostwarnung:** Automatische Push-Benachrichtigung bei Nachttemperatur < 2°C <!-- G-010 -->
- [ ] **Wetter-basierte Task-Generierung:** Frost → "Frostschutz anbringen", Sturm → "Stützen prüfen" (REQ-006) <!-- G-010 -->
- [ ] **Wetter-Widget:** 3-Tages-Vorhersage für Outdoor-Sites im Dashboard (REQ-009) <!-- G-010 -->

### Testszenarien:

**Szenario 1: HA-Sensor-Integration**
```
GIVEN: HA läuft mit sensor.growzelt_temperature (DHT22)
WHEN: System ruft get_sensor_state('sensor.growzelt_temperature')
THEN:
  - SensorReading mit value=24.5°C, source='ha_auto' wird erstellt
  - timestamp = HA last_updated
  - quality_score = 1.0 (Auto-Source, aktuelle Daten)
  - Observation wird in ArangoDB gespeichert
```

**Szenario 2: Sensor-Ausfall mit Auto-Task**
```
GIVEN: Temperatur-Sensor seit 25h offline
WHEN: Stündlicher Health-Check läuft
THEN:
  - SensorHealth.status = 'offline'
  - Task "Manuelle Temperatur Messung" wird generiert
  - Task.priority = 'high', Task.due_date = heute
  - Alert an Dashboard: "Sensor offline - manuelle Messung erforderlich"
```

**Szenario 3: Manuelle Eingabe mit Validierung**
```
GIVEN: Letzter pH-Wert war 6.0 (vor 2h)
WHEN: Nutzer gibt manuell pH 4.5 ein (Änderung: -1.5)
THEN:
  - ManualInputValidator.validate_manual_entry()
  - suspicious = True (>0.5 pH-Änderung in 2h ungewöhnlich)
  - UI zeigt Warnung: "Ungewöhnlich starke Änderung - bitte bestätigen"
  - confirm_required = True
  - Nach Bestätigung: Observation mit quality_score = 0.6 gespeichert
```

**Szenario 4: Multi-Sensor-Aggregation**
```
GIVEN: 3 Temperatur-Sensoren in einem Raum:
  - Sensor A: 24.0°C (quality_score: 1.0)
  - Sensor B: 24.5°C (quality_score: 0.9)
  - Sensor C: 23.8°C (quality_score: 0.8)
WHEN: System aggregiert aktuelle Raumtemperatur
THEN:
  - Gewichteter Durchschnitt: (24.0*1.0 + 24.5*0.9 + 23.8*0.8) / (1.0+0.9+0.8) = 24.2°C
  - confidence = 'high' (3 Sensoren)
  - Einzelwerte bleiben verfügbar für Debugging
```

**Szenario 5: pH-Sensor Kalibrierung (2-Point)**
```
GIVEN: pH-Sensor zeigt 7.2 in pH 7.0 Pufferlösung
       pH-Sensor zeigt 4.3 in pH 4.0 Pufferlösung
WHEN: Nutzer führt 2-Point Calibration durch
THEN:
  - calculate_calibration_params():
    - factor = (7.0 - 4.0) / (7.2 - 4.3) = 1.034
    - offset = 7.0 - (1.034 * 7.2) = -0.445
  - SensorCalibration-Node erstellt
  - Sensor.calibration_offset = -0.445
  - Sensor.calibration_factor = 1.034
  - Nächste Kalibrierung fällig: in 90 Tagen
```

**Szenario 6: Interpolation bei kurzem Ausfall**
```
GIVEN: EC-Sensor Werte:
  - 10:00 → 1.8 mS
  - [Lücke: 10:00-12:00]
  - 12:00 → 2.0 mS
WHEN: interpolate_missing_values(gap_start=10:00, gap_end=12:00)
THEN:
  - Generiere stündliche Interpolations-Punkte:
    - 11:00 → 1.9 mS (source='interpolated', quality_score=0.6)
  - Lineare Interpolation zwischen bekannten Punkten
  - UI zeigt gestrichelte Linie für interpolierte Werte
```

**Szenario 7: Anomalie-Erkennung**
```
GIVEN: Luftfeuchte letzte 7 Tage: Mittelwert=55%, Stddev=3%
WHEN: Neuer Wert: 75% (Z-Score = (75-55)/3 = 6.67)
THEN:
  - Observation.outlier = True
  - quality_score *= 0.5 (Penalty für Ausreißer)
  - Alert: "Statistischer Ausreißer erkannt - Sensor prüfen"
  - Dashboard zeigt roten Marker
```

<!-- Quelle: Outdoor-Garden-Planner Review G-010 -->
**Szenario 8: Frostwarnung mit automatischem Task**
```
GIVEN: Site "Gemüsebeet" (type='outdoor', GPS: 52.52°N 13.41°E)
  - 5 frostempfindliche Pflanzen (Tomaten, Basilikum, Paprika, Zucchini, Gurke)
  - Wettervorhersage: Nachttemperatur 1°C
WHEN: fetch_weather_forecasts + check_frost_warnings läuft
THEN:
  - WeatherForecast-Dokument gespeichert (temp_min_c=1.0, source='dwd')
  - Push-Benachrichtigung: "Frost heute Nacht! 5 frostempfindliche Pflanzen schützen!"
  - Task "Frostschutz anbringen" generiert (priority='high', REQ-006)
  - Betroffene Pflanzen im Task verknüpft
```

**Szenario 9:** entfallen (Version 2.14). Vorhergesagter Regen ändert keine Gieß-Erinnerung; gemessener Regen verschiebt sie über die Bodenwasser-Bilanz (REQ-037 §3.4 und Szenario 3).

---

**Hinweise für RAG-Integration:**
- Keywords: Sensorik, Home Assistant, MQTT, Kalibrierung, Quality-Score, Anomalie-Erkennung, Interpolation, Leaf-VPD, Blatttemperatur, TimescaleDB, Downsampling, Continuous Aggregates, Wetter-Integration, Wettervorhersage, Frostwarnung, Regenvorhersage, Freiland
- Fachbegriffe: PPFD, DLI, Tensiometer, TDS, Z-Score, Lineare Regression, WebSocket, Leaf-VPD, R:FR-Ratio, Phytochrom, Dissolved Oxygen, ORP, Hypertable, Retention Policy, PhaseAlertProfile, VWC, TDR, Saugspannung, PAR-Spektrum, WMO-Code, DWD Open Data, Open-Meteo
- Verknüpfung: Zentral für REQ-003 (VPD, phasenabhängige Schwellenwerte, PhaseAlertProfile), REQ-004 (EC/pH), REQ-006 (Wetter-Tasks: Frost, Sturm), REQ-009 (Dashboard, Wetter-Widget), REQ-010 (IPM-Risiko), REQ-018 (Aktorik-Rückkopplung), REQ-019 (Substrat-Temperatur, substrate_type_key), REQ-022 (Regen-adaptive Gieß-Erinnerungen)
- Protokolle: REST API, MQTT, WebSocket, Modbus, Wetter-API (DWD, OpenWeatherMap, Open-Meteo)
- Datenbank: TimescaleDB Hypertables (Rohdaten 90d, stündliche Aggregate 1y, tägliche Aggregate unbegrenzt), ArangoDB `weather_forecasts` Collection
