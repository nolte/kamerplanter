---
id: F-28
title: Gemessener Regen neben der Prognose
status: done
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: 2026-12-10
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@444e5752b
  findings:
  - kind: overlap
    target: F-13
    resolution: proceed
    evidence: 'weather-fetch-scheduling.md:81 (Erfolg je Lauf), :82 (Standorte mit Fehler); weather_tasks.py:111 (is_successful_run), :120 (sites_failed), :238-245 (site_written).'
    rationale: F-13 (done) besitzt Takt und Erfolgsregel je Lauf; F-28 baut nichts davon neu, sondern legt in acceptance-5 und -9 fest, wie ein Standort mit HA-Bindung in der vorhandenen Zählung steht. Zusammenlegen scheidet aus, F-13 ist abgeschlossen.
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: 'soil-water-balance.md:78 (6-h-Regel), :79 (Regen gestern, F-28 acceptance-8), :80 (Endstand des Vortags); measured_rain_engine.py:124-171 (Auswahl einmal gebaut).'
    rationale: 'Lieferbeziehung: F-28 schreibt die beiden Tagessummen und baut Auswahl, 6-h-Regel, lokalen Tag und Einheitenregel einmal; F-29 liest. Die Entscheidung "ohne Einheit = Millimeter" berührt kein Kriterium von F-29.'
  - kind: overlap
    target: F-30
    resolution: proceed
    evidence: 'rain-deferred-watering-reminder.md:95 (Kette, Zeitgrenze), :99 (Hook acceptance-1); weather_tasks.py:249-257 (read_measured_rain ohne Beat und ohne Dispatch).'
    rationale: Die Kette steht nur in F-30; F-28 liefert das Lesen als eigenen Schritt und ist vor F-30 abschließbar.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: 'water-balance-widget.md:64 verweist auf Datumsgleichheit (F-28 acceptance-4) und höchste Priorität (acceptance-3); measured_rain_engine.py:145-146.'
    rationale: F-31 liest zwei Auswahlregeln aus F-28 und baut sie nicht neu; "gestern = lokaler Tag" stimmt überein.
  - kind: drift
    target: project/features/site-rain-sensor.md (acceptance-2 gegen acceptance-5, Helfer ohne Einheit)
    resolution: proceed
    evidence: 'Durch die Betreiberentscheidung aufgelöst und nachgeprüft: measured_rain_engine.py:41-62; home_assistant_weather_adapter.py:225; weather_source_service.py:344-349; REQ-046 §3.5a; docs/de/user-guide/weather-sources.md:73.'
    rationale: Binden und jedes Lesen fragen dieselbe Funktion; kein Satz der Datei sagt noch unwiderrufen "ohne Einheit kein Messwert".
  - kind: drift
    target: src/backend/app/tasks/weather_tasks.py:238
    resolution: proceed
    evidence: 'acceptance-5 Zählsatz erstmals geprüft: site_written zählt nur geschriebene Datensätze (:238-245); der Adapter liefert keinen Datensatz ohne Wert (home_assistant_weather_adapter.py:189-193).'
    rationale: Wortlaut, Hook und Code stimmen überein; kein Widerspruch zu acceptance-9 oder F-13.
  - kind: drift
    target: src/backend/app/data_access/arango/weather_forecast_repository.py:33
    resolution: proceed
    evidence: 'acceptance-5 Lesezeitpunkt erstmals geprüft: upsert_daily übernimmt bei observed ohne Niederschlag precipitation_mm und precipitation_read_at des Bestands (:35-45); die 6-h-Regel misst daran (measured_rain_engine.py:65-76).'
    rationale: Auch ein Mapping mit Temperatur, das den Datensatz neu schreibt, behält Summe und Lesezeitpunkt.
  - kind: drift
    target: src/backend/app/domain/services/weather_source_resolver.py:231
    resolution: proceed
    evidence: 'acceptance-9 Zusatz erstmals geprüft: ein Mapping ohne jede freigegebene Entität fällt weg (:171-172, :222-224), der Fehler entsteht nur, wenn nichts aufgelöst ist und jeder Eintrag so scheiterte (:231-232).'
    rationale: 'Stimmt für Modus B. Der Code zählt auch eine nicht freigegebene weather.*-Entität (Modus A) als einzige Quelle unter die Fehler; REQ-046 sagt "jede HA-Bindung". Weiter als das Kriterium, kein Widerspruch.'
  - kind: drift
    target: spec/req/REQ-005_Hybrid-Sensorik.md:1868
    resolution: revisit-after Edit REQ-005 §4c (Bestandsbindung ohne Freigabe; morgendlicher Lesepfad)
    evidence: ':1868 und :1860 sagen, eine nicht freigegebene Bestandsentität blockiere das Speichern der Wetterquelle; acceptance-9 und weather_source_service.py:315-320 sagen das Gegenteil; :1865 kennt read_measured_rain nicht.'
    rationale: Kein Kriterium von F-28 nennt REQ-005; Spec-Nacharbeit außerhalb der Kriterien.
  - kind: drift
    target: project/features/soil-water-balance.md:80
    resolution: revisit-after Lauf vor dem Start von F-29 (welcher Tag den Bedarfsdatensatz schlüsselt)
    evidence: 'F-28 wählt das Wetter nach dem lokalen Tag (irrigation_tasks.py:93) und speichert unter dem UTC-Datum (:75, :171). F-29 acceptance-5 "Endstand des Vortags" nennt keinen Tag.'
    rationale: Kein Widerspruch im Wortlaut; in F-28 ist nichts zu ändern.
  - kind: drift
    target: project/features/rain-deferred-watering-reminder.md:99
    resolution: proceed
    evidence: 'Der Hook gilt nach der Betreiberentscheidung für einen Stub mit mm, l/m² oder ohne Einheit (measured_rain_engine.py:56-62).'
    rationale: Der frühere Befund "Stub muss die Einheit mm liefern" ist erledigt.
  - kind: drift
    target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:403
    resolution: revisit-after Betreiberentscheidung zu Issue 3258 (Frostwarnung aus Messwerten, außerhalb F-28)
    evidence: '"HA-Sensor-Ist-Werte … triggern keine Vorhersage-Frühwarnungen" gegen frost_warning_engine.py:139-145.'
    rationale: acceptance-7 und Risks grenzen den Fall aus.
---

## Description

Ein Regenmesser (z. B. Netatmo über Home Assistant) lässt sich heute schon als
Wetterquelle eines Standorts binden (REQ-046 Modus B, `precipitation_entity`).
Der Wetter-Resolver nimmt aber pro Lauf nur eine Quelle: Ein HA-Mapping
verdrängt die öffentliche Prognose, und gibt es für einen Tag beide Datensätze,
greift der Gießbedarf zufällig einen davon.

Nach dieser Änderung speichert Kamerplanter den gemessenen Regen **neben** der
Prognose: Die öffentliche Quelle liefert weiter die Vorhersage, die gebundene
HA-Entität die gemessene Tagessumme mit Herkunft. Die Tagessumme bildet der
Betreiber als Helfer in Home Assistant; Kamerplanter liest weiter einen
Tageswert und summiert nicht selbst. Ein zweiter Helfer „Regen gestern“ liefert
die Summe des abgeschlossenen Vortags; Kamerplanter liest ihn am Morgen, damit
Regen nach dem letzten Abruf des Tages nicht verloren geht. Als Einheit gelten
Millimeter und Liter je Quadratmeter. Home Assistant ist
die einzige Regenquelle. Der Gießbedarf wählt je Tag eindeutig: den Regen aus der Messung,
Temperatur, Feuchte und Wind aus der Prognose. Die Rollen bleiben wie heute:
Die Leitung setzt die Wetterquelle des Standorts, das Auflisten von
HA-Entitäten braucht die Admin-Zuständigkeit `technical`. Die gebundenen
Entitäts-IDs reisen im Mandanten-Export mit; ohne Freigabe in der
Zielinstallation bleibt die Zuordnung erhalten, wirkt aber nicht.

## Acceptance criteria

- [x] **acceptance-1** Ist an einem wetterrelevanten Standort (Outdoor, Gewächshaus, Balkon) eine HA-Niederschlags-Entität gebunden und eine öffentliche Prognosequelle aktiv, liegen für einen Tag beide Datensätze vor (`observed` und `forecast`). Der Messwert ist die Tagessumme, die die Entität liefert; ein späterer Abruf desselben Tages ersetzt den früheren. Kamerplanter summiert nicht selbst.
- [x] **acceptance-2** Das Binden folgt den bestehenden Regeln: nur Leitung (REQ-049 §2.10), nur freigegebene Entitäten (sonst 422; im Light-Modus wird die Entität beim Binden freigegeben, REQ-005 §4c), nur Entitäten mit der Einheit Millimeter. Als Millimeter gelten, ohne Rücksicht auf Groß- und Kleinschreibung und umgebende Leerzeichen, genau `mm`, `l/m²` und `l/m2` (1 l/m² = 1 mm). Jede andere nicht leere Einheit (etwa `in`, `cm`, `mm/h`) wird mit 422 abgelehnt; die Einheit wird geprüft, bevor im Light-Modus eine Freigabe eingetragen wird, sodass eine abgelehnte Bindung keine Freigabe hinterlässt; dieselbe Reihenfolge gilt für den Probeabruf einer Quelle, der im Light-Modus ebenfalls freigibt. Liefert Home Assistant die Entität ohne Einheit, gilt ihr Wert als Millimeter (Betreiberentscheidung 2026-12-10): Die Bindung wird angenommen, und die Antwort des Speicherns und der Dialog der Wetterquelle zeigen einen Hinweis, der das sagt. Lässt sich die Einheit nicht prüfen (Home Assistant nicht erreichbar, Entität dort unbekannt), wird die Bindung ebenfalls angenommen, und Antwort und Dialog zeigen einen Hinweis, der sagt, dass die Einheit nicht geprüft ist und ein späteres Lesen mit einer anderen Einheit als Millimeter keinen Messwert schreibt (acceptance-5). Dieselbe Prüfung gilt bei jedem Speichern der Quellenliste auch für bereits gebundene, freigegebene Entitäten: Eine Bestandsbindung mit anderer Einheit lässt das Speichern mit 422 scheitern. Eine fehlende oder andere `device_class` als `precipitation` lehnt das Binden nicht ab; Antwort und Dialog zeigen dann einen Hinweis. Die Entitäts-ID erscheint in keinem Log, auch nicht in den Warnungen des Wetter-Adapters, die sie heute nennen.
- [x] **acceptance-3** Für einen Tag mit `observed`- und `forecast`-Datensatz nimmt der Gießbedarf den Niederschlag aus dem Messwert, sofern der Messdatensatz einen Niederschlag trägt (sonst aus der Prognose), und Temperatur, Feuchte und Wind aus der Prognose. Der laufende Tag ist der lokale Kalendertag des Standorts (`Site.timezone`), derselbe Tag wie in acceptance-4; der Bedarf wählt die Datensätze dieses Datums. Das Datum, unter dem der Bedarfsdatensatz gespeichert wird, ändert F-28 nicht (UTC-Datum wie bisher). Für den laufenden Tag gilt der Messwert nur, wenn er höchstens 6 Stunden alt ist, sonst die Prognose. Ein Standort, dessen Messwert keine Temperatur trägt, verliert seinen Bedarf dadurch nicht; Datensätze einer nicht mehr aktiven Quelle werden nicht gewählt. Liegen für einen Tag Prognose-Datensätze mehrerer eingeschalteter Quellen vor, gilt der der Quelle mit der höchsten Priorität in der Quellenliste.
- [x] **acceptance-4** Der Messwert zählt für den lokalen Tag des Standorts (`Site.timezone`). Er wird dem Prognose-Datensatz mit demselben Kalenderdatum zugeordnet (Datumsgleichheit), auch wenn die Quelle ihre Tage nach UTC schneidet; die Regel ist dokumentiert (§12a / #858).
- [x] **acceptance-5** Ist HA nicht erreichbar oder liefert die Entität keinen Zahlwert, wird kein Messwert geschrieben; die Prognose wird unverändert geholt. Dasselbe gilt bei jedem Lesen eines Regen-Helfers (Wetterabruf und morgendlicher Lesevorgang nach acceptance-8) für die Einheit, die Home Assistant mit dem Wert liefert: Geschrieben wird der Niederschlag, wenn sie als Millimeter gilt (acceptance-2) oder wenn Home Assistant den Wert ohne Einheit liefert (er zählt dann als Millimeter, Betreiberentscheidung 2026-12-10); liefert Home Assistant ihn mit einer anderen Einheit, wird für diesen Helfer kein Niederschlag geschrieben. In allen diesen Fällen bleibt eine früher am Tag gelesene Tagessumme mit ihrem Lesezeitpunkt stehen (nach 6 Stunden gilt für sie die Prognose, acceptance-3), und der ausbleibende Niederschlag macht den Standort nicht zu einem Standort mit Fehler (anders als ohne Freigabe, acceptance-9): Er zählt als geschrieben, wenn der Lauf für ihn mindestens einen Datensatz geschrieben hat (Prognose oder Messdatensatz mit anderen Werten), sonst weder als geschrieben noch als Fehler. Ein Datensatz ohne jeden Wert wird nicht geschrieben. Der Plan-Export lässt die Entitäts-ID weiterhin weg.
- [x] **acceptance-6** REQ-046 beschreibt den Messwert neben der Prognose (§3.5 „die erste erfolgreiche Quelle gewinnt“ ist angepasst), den zweiten Helfer „Regen gestern“ mit dem morgendlichen Lesen und Home Assistant als einzige Regenquelle; die Nutzerdoku zu den Wetterquellen (DE + EN) beschreibt den Regenmesser neben der Prognose und was die beiden Helfer in Home Assistant liefern müssen (Millimeter; „Regen heute“ setzt um die lokale Mitternacht zurück, „Regen gestern“ hält die Summe des abgeschlossenen Vortags) und dass eine abweichende `device_class` nur einen Hinweis auslöst.
- [x] **acceptance-7** Die übrigen Leser der Wetterdaten zeigen je Tag weiter genau einen Wert je Größe: Das Vorhersage-Widget zeigt eine Zeile je Tag (den Regen mit seiner Herkunft; die Temperatur der Zeile nach der Auswahl aus acceptance-3, also aus der Prognose, sobald für den Tag ein Prognose-Datensatz vorliegt; ohne ihn die des Messdatensatzes, und fehlt auch sie, bleibt die Temperatur leer; der Regen der Zeile folgt derselben Auswahl einschließlich der 6-Stunden-Regel), und Frostwarnung, Saison-Signal und Umgebungs-Snapshot liefern mit einem zusätzlichen `observed`-Datensatz, der nur Regen trägt, dasselbe Ergebnis wie ohne ihn. Für ein Mapping, das neben dem Regen auch Temperatur bindet, sagt F-28 zu diesen drei Lesern nichts zu.
- [x] **acceptance-8** Neben der Tagessumme des laufenden Tages lässt sich ein zweiter Helfer „Regen gestern“ binden (Summe des abgeschlossenen lokalen Vortags; Regeln wie in acceptance-2), aber nur zusammen mit dem ersten: Ohne gebundene Tagessumme des laufenden Tages wird er mit 422 abgelehnt. Der morgendliche Lesevorgang ist ein eigener, aufrufbarer Schritt, der beide Helfer liest: Der Wert von „Regen gestern“ ersetzt als `observed`-Datensatz des Vortags die Tagessumme, die der letzte Abruf des Vortags gelesen hat, sodass Regen nach diesem Abruf zählt; die Tagessumme des laufenden Tages wird dabei mitgelesen. Der Lesevorgang ändert an beiden Datensätzen nur den Niederschlag und dessen Lesezeitpunkt, an dem die 6-Stunden-Regel aus acceptance-3 misst: Übrige Werte eines Datensatzes (etwa Temperatur aus einem Mapping mit Temperatur) bleiben, wie der letzte Abruf sie geschrieben hat; gibt es den Datensatz noch nicht, entsteht er mit dem Niederschlag allein. Ohne zweiten Helfer bleibt für den Vortag der zuletzt gelesene Wert stehen. Fehlt ein Wert oder ist Home Assistant nicht erreichbar, schreibt der Lesevorgang für diesen Helfer nichts, und der bisherige Datensatz bleibt stehen; eine Prognose holt der Lesevorgang nicht. F-28 liefert nur dieses Lesen als eigenen, aufrufbaren Schritt: Dass der Versand der fälligen Pflegeaufgaben hinter ihm läuft, sagt F-28 nicht zu; die Kette samt Zeitgrenze baut und prüft F-30 (acceptance-9).
- [x] **acceptance-9** Der Mandanten-Export trägt die gebundenen HA-Entitäts-IDs der Wetterquelle mit (vollständige Wiederherstellung, R-19); die Freigaben reisen nicht mit. Nach einem Import bleibt die Zuordnung erhalten und ist ohne Freigabe wirkungslos: Es wird kein Messwert gelesen oder geschrieben, und die Wetterquelle des Standorts zeigt an der Bindung „Freigabe fehlt“, ob daneben eine öffentliche Quelle aktiv ist oder nicht. Hat der Standort daneben eine aktive öffentliche Quelle, läuft die Prognose unverändert, der Standort zählt nicht als fehlgeschlagen, und kein Lauf schlägt deshalb fehl. Ist das HA-Mapping seine einzige Quelle und keine seiner gebundenen Entitäten freigegeben, zählt der Abruf den Standort unter den Standorten mit Fehler, einmal je Standort und Lauf; die Erfolgsregel je Lauf aus F-13 (mindestens ein Standort geschrieben) bleibt, wie sie ist. Die Leitung kann die Quellenliste weiter speichern, etwa um eine öffentliche Quelle zu ergänzen: Im Full-Modus wird eine unverändert übernommene HA-Bindung ohne Freigabe dabei nicht mit 422 abgelehnt und nicht auf ihre Einheit geprüft; sie bleibt wirkungslos. Im Light-Modus gilt das Speichern für sie als Binden nach acceptance-2: erst die Einheit, dann die Freigabe. Wird eine Bindung erst durch eine spätere Freigabe wirksam, gilt für sie die Einheitenprüfung bei jedem Lesen (acceptance-5): Mit einer anderen Einheit als Millimeter schreibt kein Lesen ihren Niederschlag. Eine neue oder geänderte Entitäts-ID wird geprüft wie in acceptance-2. Gibt ein Plattform-Admin die Entitäten frei, wirkt die Zuordnung in beiden Fällen ohne erneutes Binden. REQ-056 hält fest, dass die Entitäts-IDs der Wetterquelle zum Exportumfang gehören und die Freigaben nicht.

## Test hooks

- **acceptance-1** — `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestObservedBesideForecast` (observed + forecast per site and day for outdoor, greenhouse and balcony; a later fetch of the same day replaces the sum — 7.5, not 10.5 — and leaves one record; no summing code path); `src/backend/tests/unit/domain/services/test_weather_source_resolver_measured_rain.py::TestMeasurementBesideForecast::test_both_records_for_the_day`; repository/integration test `src/backend/tests/integration/test_weather_forecast_repository_data_kind.py` (forecast and measurement of one day and source are two records; runs in the CI lane "Integration tests (ArangoDB)") — passing
- **acceptance-2** — API tests `src/backend/tests/api/test_weather_source_measured_rain_api.py::TestBindRules`: non-lead 403, ungranted 422, light-mode grant at bind, units `mm`, `l/m²`, `l/m2`, ` MM ` accepted, `in`, `cm`, `mm/h` 422, a refused binding leaves no grant in light mode (unit before grant, `weather_source_service.py:302-374`, `_admit_ha_binding` / `_check_rain_units`), the same order on the test route of a source (`weather_source_service.py:484`), no unit (HA answers, the entity has no `unit_of_measurement`) accepted as millimetres with the hint `unit_missing_counts_as_millimetre` in the save response (operator decision 2026-12-10), unit not checkable (HA unreachable, entity unknown, no client) accepted with the hint `unit_not_determinable`, saving the source list with an existing granted binding in a different unit 422, missing or different `device_class` accepted with the hint `device_class_not_precipitation`; vitest `src/frontend/src/test/pages/WeatherSourceSection.test.tsx` ("shows the hints of the save beside the entry they concern": the three hint texts, including the consequence that a later read with another unit reads no measurement, in the weather-source section of the site); log capture `src/backend/tests/unit/adapters/test_home_assistant_weather_adapter_measured_rain.py::TestNoEntityIdInLogs` and `src/backend/tests/unit/domain/services/test_measured_rain_log_privacy.py`: no entity id in any record of the weather adapter, the bind-time unit check or the morning read (`home_assistant_weather_adapter.py:105`, `:149`, `:218`, `:227` log the field name) — passing
- **acceptance-3** — unit tests of the day selection per field `src/backend/tests/unit/domain/engines/test_measured_rain_engine.py::TestSelectDailyWeather` (fresh observed, stale observed, forecast only, rain-only observed record beside a forecast, record of an inactive source, forecast records of two enabled sources for one day → the higher-priority source's record, an observed record without precipitation beside a forecast → the forecast's precipitation; `measured_rain_engine.py:79`, `:162`) and `::TestFreshness` (6 hours); `src/backend/tests/unit/tasks/test_irrigation_tasks_measured_rain.py::TestRainFromTheMeasurement` (a rain-only measurement does not cost the site its demand) and `::TestLocalDayAroundMidnight` (non-UTC `timezone`: the demand picks the records of the site's local date, `irrigation_tasks.py:99`, while `demand_date`, `:177`, stays the UTC date) — passing
- **acceptance-4** — unit test around local midnight vs. UTC for a site with a non-UTC `timezone`: `src/backend/tests/unit/domain/engines/test_measured_rain_engine.py::TestLocalDay` (the local day's measurement pairs with the forecast record of the same calendar date), `src/backend/tests/unit/adapters/test_home_assistant_weather_adapter_measured_rain.py::TestLocalDayStamp` (`home_assistant_weather_adapter.py:174` stamps the site's local day) and `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestTheSiteTimezoneReachesTheAdapterAndTheReader`; the rule is written down in REQ-046 §3.5a ("Lokaler Tag", "Auswahl je Tag") and at the adapter (`:157-170`, with the #858 history) — passing
- **acceptance-5** — unit tests `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestRainWithoutValueOrInAnotherUnit` (HA error / non-numeric state / another unit → no observed record, forecast still written; the site counts as written when the run wrote at least one record for it and otherwise neither as written nor as failed, `weather_tasks.py:224-231`; no record without any value; a sum read earlier that day stays with its read time when a mapping with temperature rewrites the record, and is stale after 6 hours) and `::TestWeatherEntityBesideSensorMapping::test_a_failed_rain_read_keeps_the_measured_sum_and_never_stamps_forecast_rain`; unit at read time `src/backend/tests/unit/adapters/test_home_assistant_weather_adapter_measured_rain.py::TestUnitAtRead` (`mm`, `l/m²`, `l/m2` and no unit → precipitation written, another unit → none and no empty record; `home_assistant_weather_adapter.py:203-229`, the state carries the unit, `ha_client.py:223`), the same in the morning read `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestMorningRead` (helpers without a unit written as millimetres; HA error, no value or another unit write nothing); `src/backend/tests/unit/data_access/arango/test_weather_forecast_repository.py::TestObservedPrecipitationKeepsItsReadTime` (`weather_forecast_repository.py:25-55`); plan-export test `src/backend/tests/unit/domain/models/test_garden_plan_export_has_no_rain_binding.py` — passing
- **acceptance-6** — spec diff review of REQ-046 v1.5 (§3.5, §3.5a, §3.5b, §4.1a, AC-19..AC-21) and of `docs/de/user-guide/weather-sources.md` / `docs/en/user-guide/weather-sources.md` (section "Regenmesser neben der Prognose" / "Rain Gauge Beside the Forecast") + `mkdocs build --strict` — passing
- **acceptance-7** — service/unit tests of the four readers with a rain-only observed record + forecast on one day: `src/backend/tests/unit/domain/services/test_measured_rain_readers.py` (`TestFrostWarning`, `TestSeasonSignal`, `TestForecastWidgetRows`: one row per day, forecast temperature, measured rain with its provenance, 6-hour rule, without a forecast record the observed record's temperature or none; `sensor_service.py:437`) and `src/backend/tests/unit/domain/services/test_environment_snapshot_service.py` (`test_same_snapshot_with_and_without_the_rain_only_record`); vitest `src/frontend/src/test/components/WeatherForecastWidget.test.tsx` ("shows one row per day: forecast temperature, measured rain marked as measured"); no assertion on the three backend readers for a mapping that also binds temperature — passing
- **acceptance-8** — API tests `src/backend/tests/api/test_weather_source_measured_rain_api.py::TestSecondHelper` (second helper bound under the rules of acceptance-2: unit and grant; 422 without the first helper); task test of the morning read as a step of its own `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestMorningRead` (`weather_tasks.py:236`, `measured_rain_reader.py:58`): the previous local day's `observed` record is replaced by the value of "rain yesterday", today's sum is read in the same run, no forecast is fetched; the other fields of both records (a temperature from a mapping with temperature) are unchanged, after it today's sum counts as fresh for acceptance-3, a missing record is created with the precipitation alone (`weather_forecast_repository.py:57-100`, `set_precipitation`; `src/backend/tests/unit/data_access/arango/test_weather_forecast_repository.py::TestSetPrecipitation`); without the second helper the previous day's record stays; HA error, missing value or another unit → no write for that helper, the earlier record stays. No chain or dispatch assertion here (F-30 acceptance-9) — passing
- **acceptance-9** — export/import test `src/backend/tests/unit/domain/engines/test_tenant_export_measured_rain.py` (the archive carries the `sensor_mapping` entity ids of `weather_source_configs` and no `tenant_ha_entity_grants`, `tenant_export_engine.py:212`, `:438`; the binding is imported unchanged under the target tenant); fetch tests `src/backend/tests/unit/tasks/test_weather_tasks_measured_rain.py::TestUngrantedBinding` and `src/backend/tests/unit/domain/services/test_weather_source_resolver_measured_rain.py::TestUngrantedBinding` (`weather_source_resolver.py:152-181`, `:236`): public source beside the ungranted mapping → entity never asked of HA, no `observed` record, forecast written, site not among the failed sites, task green; HA mapping as the only source → `sites_failed` (`weather_tasks.py:121`) counts the site once, the run-level rule of F-13 unchanged; after the grant → `observed` record without a new bind in both cases; a binding effective by a later grant that reports a unit other than millimetres writes nothing; morning read does not read an ungranted helper (`::TestMorningRead::test_an_ungranted_helper_is_not_read`); API tests `src/backend/tests/api/test_weather_source_measured_rain_api.py::TestImportedBindingWithoutGrant`: "Freigabe fehlt" as `ungranted_fields` with and without a public source, saving the source list with the unchanged ungranted binding plus a new public source → 200, binding kept, in full mode not unit-checked and still without effect (`weather_source_service.py:230-281`), in light mode unit first and then the grant (wrong unit → 422, no grant), a changed entity id is checked as in acceptance-2; vitest `src/frontend/src/test/pages/WeatherSourceSection.test.tsx` ("marks an imported binding without a grant as \"Grant missing\" with field names only"); spec diff of REQ-056 v1.19 §8.1 (export scope) — passing

## Consistency notes

**Duplication with REQ-046 mode B (proceed, operator decision D1 2026-11-17).**
Established: the site-level HA precipitation binding exists
(`home_assistant_weather_adapter.py:127`, `HaSensorMapping.precipitation_entity`,
`weather.py:114`) and REQ-046:386/477 name it as the measured-rain feed for
REQ-022/037. Missing is coexistence with a public forecast: the resolver takes
one source per run (REQ-046 §3.5). F-28 is therefore narrowed to that extension;
no second binding. The reviewer proposed `revisit-after operator decision`; the
operator chose "extend REQ-046".

**Role (proceed, D1).** The weather source stays LEAD-only
(`tenant_router.py:148`, REQ-049 §2.10); `technical` gates the entity listings
only (REQ-005:1842). The interview answer "technical binds" (requirement R1) is
corrected accordingly.

**Overlap with F-13 (proceed).** F-13 moves the fetch to an interval of at least
6 h. Measured rain on the current day can then be older than the 6-h freshness of
F-29; F-29 applies the freshness rule to the current day only (D2) and reads a
completed day's final value, so the interval does not starve the balance.

### Re-run 2026-11-27

Re-run by `feature-consistency-reviewer@unknown` against develop `cc8531492`. Triggers: merges since 2026-11-17 (#3097 F-13, #3131/#3134/#3143 F-8, #3149, #3151/#3154) and the operator decisions of 2026-11-27. The frontmatter holds the eight findings of this run; the nine findings of 2026-11-17 (`feature-consistency-reviewer@5d01b6c4`) are listed below with their fate. No test was run. Line references into this file are those of `cc8531492`, before this section was added. The reviewer codes a contradiction as `drift`, "adjust" as `revisit-after <edit>` and "block" as `revisit-after <decision>`; the resolutions are proposals, the operator decides. The canonical feature spec (`spec/project/feature/`, `spec/.spec-config.yml`) is not in the repository; the run followed the task, not the spec. The report's verdict: **blocked** on one operator decision, see the German section below.

**Findings of 2026-11-17 — fate.**

1. `home_assistant_weather_adapter.py:127` (duplication, proceed, D1) — still true (`_from_sensor_mapping` `:127`, record `:147-163`). The resolution "proceed, extend the binding" no longer carries, see N1.
2. `irrigation_tasks.py:174` (drift, proceed) — moved to `:175-182` (`return exact[0]` `:181`). Still true, aggravated by N3.
3. `weather/tenant_router.py:148` (drift, proceed) — still true (LEAD at `:148` and `:236`; `technical` only on the listings `:250`/`:263`).
4. `REQ-005:1846` (drift, proceed) — moved to `:1847`. Still true; code: `ha_entity_grant_service.py:110-113`.
5. Adapter `:138`, UTC day (drift, proceed) — still true (`:138-146`, `forecast_date=today_utc()` `:150`). The decision of 2026-11-27 demands the local day boundary; `Site.timezone` exists (`site.py:813`, default `"UTC"`).
6. `weather_forecast_repository.py:20` (prior-art, proceed) — still true. The upsert on (site, date, source) **replaces**; for a sum that is the wrong semantics (N1).
7. `irrigation_zone_service.py:376` (prior-art, proceed) — still true (`_resolve_coupling` `:364-400`). The weather path has no such check: `weather_source_service.py` contains no `device_class`.
8. `garden_plan_import.py:31` (prior-art, proceed) — true for the plan, but it does not support acceptance-5: `ALWAYS_DROPPED_FIELDS` names only `flow_rate_ha_entity_id`, `actuator_key`, `flow_rate_source` (see the export finding below).
9. Overlap F-13 (proceed) — still true; F-13 is `done` (#3097), interval minimum and default 6 h (REQ-046 §3.6a `:392`).

The block of 2026-11-17 as it stood in the frontmatter until this re-run:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@5d01b6c4
  findings:
    - kind: duplication
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:127
      resolution: proceed
      evidence: "REQ-046 mode B already binds HaSensorMapping.precipitation_entity per site and writes data_kind='observed' (:147-162); operator decision D1 2026-11-17: extend this binding instead of a second one (agent proposed revisit-after operator decision)."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:174
      resolution: proceed
      evidence: "_pick_forecast returns exact[0] when an observed and a forecast record share the day — acceptance-3 makes the choice explicit."
    - kind: drift
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:148
      resolution: proceed
      evidence: "The per-site weather source is LEAD-only (REQ-049 §2.10, #2181); D1 keeps it — the 'technical' scope only for entity listings (REQ-005:1842), not a second gate."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:1846
      resolution: proceed
      evidence: "Light mode grants the entity on bind instead of 422 — acceptance-2 states both cases."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:138
      resolution: proceed
      evidence: "weather_forecasts days are UTC (§12a, #858) while an HA 'rain today' counter resets at local midnight — acceptance-4 fixes the day boundary."
    - kind: prior-art
      target: src/backend/app/data_access/arango/weather_forecast_repository.py:20
      resolution: proceed
      evidence: "upsert_daily is idempotent on (site_key, forecast_date, source) — the same-day overwrite of acceptance-1 reuses it."
    - kind: prior-art
      target: src/backend/app/domain/services/irrigation_zone_service.py:376
      resolution: proceed
      evidence: "GP-FR-114 flow-entity bind (grant check, light-mode admit, device_class check, entity id never logged) is the template; device_class 'precipitation' is checked in acceptance-2."
    - kind: prior-art
      target: src/backend/app/domain/models/garden_plan_import.py:31
      resolution: proceed
      evidence: "HA entity ids are always dropped from plan export/import; acceptance-5 keeps that for the rain entity."
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "F-13 moves the fetch to an interval >= 6 h; measured rain arriving via the fetch can be older than 6 h on the current day — see Consistency notes."
```

**New findings.**

- **N1 — the summing rule against D1 (drift, core; `weather_tasks.py:233`).** The REQ-046 binding is read only in `resolve_daily` at the fetch (interval ≥ 6 h); the adapter reads a momentary value (`:133-136`, `get_state`) and `HaClient` has no history method (`ha_client.py:90-178`). A daily sum from hourly or momentary values cannot be built this way. Bindings live in two places: `weather_source_configs.sources[].config.sensor_mapping.precipitation_entity` (REQ-046 mode B; set by `PUT /t/{slug}/sites/{key}/weather-source`, LEAD, grant check `_require_granted_ha_entities` at `weather_source_service.py:263-271`, read at the fetch), and `Sensor` with `site_key` and `ha_entity_id` (REQ-005; 5-minute ingest into TimescaleDB, `metric_type` free text). D1 chose the first. Which one carries depends on the kind of raw entity, which is still to be measured: a monotonically rising counter (daily sum = difference; coarse sampling works, but the day boundary smears by the sampling interval), "rain in the last hour" (needs hourly sampling), or a rate in mm/h (needs integration over dense sampling). Without the decision F-28 cannot be designed.
- **Second existing binding path (prior-art, `sensor_ingestion_tasks.py:12`).** `ingest_ha_readings` reads every sensor entity every 5 min with the grant check into TimescaleDB (beat `tasks/__init__.py:628-632`, only with `timescaledb_enabled`); `Sensor.site_key` binds to the site (`models/sensor.py:16`). Same decision.
- **N3 — selection per field (drift, `irrigation_tasks.py:80`).** `forecast.temp_min_c is None` → skipped; a rain-only observed record beside the forecast can be picked as `exact[0]`, and then the site gets no demand at all. Rain comes from `observed`, temperature/humidity/wind for ET₀ still from the forecast; acceptance-3 pins only "the measured value". `find_by_site` also returns every record ever stored (no filter on the active source); after a source change old records of the same day are present.
- **Other readers of `weather_forecasts` (drift, `sensor_service.py:461`).** `get_site_weather_forecast` returns every record in the horizon; with observed + forecast on the same day the `WeatherForecastWidget` shows two rows. Further readers: `frost_forecast.py:44`, `season_signal_resolver.py:113`, `environment_snapshot_service.py:488`. A new criterion is needed.
- **Tenant export carries the entity id (drift, `tenant_export_engine.py:430`).** `REDACTED_FIELDS['weather_source_configs'] = ('sources.config.api_key_ref',)` — the HA entity ids of the `sensor_mapping` travel in the tenant export today; "keeps leaving them out" (acceptance-5) is not true.
- **The entity id is logged (drift, adapter `:131`).** `logger.warning('ha_weather_invalid_sensor_id', entity_id=entity_id)` (also `:88`) — "the entity id appears in no log" (acceptance-2) does not hold today.
- **Criteria against the decision of 2026-11-27 (drift, this file `:69`).** acceptance-1 ("a later reading replaces the earlier") and risk A1 contradict the decision at `:117` (build the sum yourself); acceptance-3 refers to the "freshness rule of F-29" although F-28 comes first and the 6 h are fixed (`:118`). The circular reference to F-29 has to go.
- **Site types (drift, `enums.py:482`).** `WEATHER_RELEVANT_SITE_TYPES = {OUTDOOR, GREENHOUSE, BALCONY}`; the feature names only outdoor and greenhouse.

**Further discussion.**

- **N2 — `device_class`.** `device_class: precipitation` fits a sum or counter sensor; a rate entity would presumably carry `precipitation_intensity` (Home Assistant knowledge, not evidenced in the repository). Fix it only after the measurement. The flow-sensor pattern (first `device_class`, then the grant in light mode) is the template but has to be rebuilt in the weather path.
- **Freshness and fetch interval.** With an interval of exactly 6 h plus 5 min tolerance a reading written at the fetch is borderline old at the next run; with an interval above 6 h (up to 168 h) it is almost always stale. An own, denser read cadence dissolves this — one more argument for deciding N1.
- **Docs.** `docs/{de,en}/user-guide/weather-services.md` and `weather-sources.md` both exist; acceptance-6 names only the first. Check which one describes the HA sensor mapping.

**Already implemented:** binding, grant check (422 / light admit), LEAD gate, `technical` on the listings, `data_kind="observed"`, idempotent upsert, `WeatherProvenanceBadge`, the UI field `precipitation_entity` (`WeatherSourceAddDialog.tsx:52`). **New:** measurement beside forecast, summing, local day boundary, `device_class` check, selection rule.

**Cross-feature (R-27).**

- Order: the roadmap (`project/roadmap.md:436-439`, D4) fixes F-28, F-29, F-31, F-30. Hard dependencies by the code: F-28 → F-29 (reading and provenance per day), F-29 → F-30 (demand threshold, look-ahead), F-29 → F-31 (store level, following days). F-31 is no technical precondition for F-30 (F-30 acceptance-6 refers to F-24, not F-31); D4 stays defensible because the read endpoint makes the chain visible.
- Common gaps of the four files: the site-type set (balcony is in the code, in none of the files); rain exposure under glass and roof; the mapping site rain → run demand → plant reminder; the look-ahead over following days; the trigger chain after the fetch; and the decisions of 2026-11-27 stood only in this file (F-29 and F-30 gained their sections in this change).
- Stale line references: REQ-037 throughout +1 (the v1.3 line of 2026-11-22), REQ-005 +1, REQ-053 +24/+26, `care_reminder_service.py:1626` → `:1784`, `irrigation_tasks.py` +1.
- Spec follow-up that stands in no criterion: REQ-037 §3.3 and DoD (`:347`, `:509`) name only outdoor/greenhouse; REQ-037 §3.3 `:383` calls `care_reminder_service.apply_irrigation_demand()`, which does not exist; REQ-005 G-010 is described as existing but is not built; REQ-046 §3.5 "the first successful source wins" (`:379`) contradicts the coexistence.
- Health of the run: 26 criteria checked (F-28: 6, F-29: 8, F-30: 7, F-31: 5). Deferred: F-30 acceptance-7 (zone round) read only against the model, not the service; the documentation content of F-28 acceptance-6 and F-30 acceptance-6 not read. Surfaces without a hit: REQ-018 (no rain reference), REQ-045 (no site or water reference).

**Issue #3002 (read 2026-11-27; the reviewer could not and used `project/requirements/measured-rain-soil-water-balance.md` instead).** The issue body (split out of #2934) is narrower than the feature set: its three acceptance criteria — measured value with documented precedence over the forecast, provenance visible on the demand record, REQ-037 describes the sensor source — are covered by F-28 and F-29; the deferral of reminders (F-30) and the widget (F-31) come from the requirements interview, not from the issue. Its operator comment (dated 2026-11-27 in the text) agrees with the sections of the files: the Netatmo gauge exposes no daily sum, so F-28 needs a summing rule over hourly/momentary readings with the local-day boundary; the agrobiology review is done by the agent and confirmed by the operator (F-29 acceptance-1); the 6-hour freshness is fixed and ADR-008 is no precondition. It decides none of the open points: it does not say where and how often the raw entity is read, and "the postponement uses the existing care scheduling" does not choose between the two existing mechanisms (retiming or a new occurrence) nor settle the scope for watering-plan tasks. Two points of the issue are not covered by any feature as written: the open design point "source precedence per the REQ-005 fallback chain (sensor/MQTT → Home Assistant → weather API)" — D1 binds through REQ-046 mode B and no feature treats an automatic/MQTT rain sensor, unless the open decision picks the REQ-005 sensor path — and the "agrobiology review of the effective-precipitation rule for measured values", which appears only as parameter 5 of the F-29 review list, not in a criterion. A label differs: the requirement artefact (`:69-70`) calls the reuse of the care scheduling A2 and the fixed 6-hour freshness A3; the section "Betreiberentscheidungen 2026-11-27" below records the freshness as "A2 bestätigt".

**Edits required before `ready`** (the report's verdict for F-28, translated): blocked on the decision where and how often the raw entity is read. After it:

1. acceptance-1: sum instead of replace.
2. acceptance-2: `device_class` after the measurement; the log statement against adapter `:88`/`:131`.
3. acceptance-3: selection per field, name the 6 h directly, no reference to F-29.
4. acceptance-4: local day through `Site.timezone`.
5. acceptance-5: the tenant export does not redact the entity id today.
6. A new criterion on the other readers of `weather_forecasts`.
7. Site types.
8. Delete risk A1.

### Re-run 2026-12-10

Lauf von `feature-consistency-reviewer@8ed73f4c1` gegen den Arbeitsstand auf `8ed73f4c1` (origin/develop) mit den ungespeicherten Planungsänderungen dieses Tages; ausgelöst von der Planungssitzung, nur lesend, kein Test gelaufen. Der Agent meldet, dass `spec/project/feature/` im Repository fehlt; er folgte dem Auftrag und seinem festen Vokabular. Fundstellen sind die des Agenten; „belegt“ heißt: vom Agenten an der genannten Stelle gelesen, „nicht belegt“: von ihm ausdrücklich nicht geprüft.

Auslöser: Beschreibung, Kriterien (jetzt acceptance-1 bis -7) und Hooks sind am 2026-12-10 nach den Entscheidungen vom 2026-11-27 abends neu gefasst. **Verdikt des Agenten: keine Blocker für `ready`; kein Kriterium hängt an einer offenen Betreiberentscheidung.**

**Schicksal der acht Befunde vom 2026-11-27.** Summierung (`weather_tasks.py:233`) und zweiter Bindungsweg (`sensor_ingestion_tasks.py:12`): überholt durch die Abendentscheidung (Helfer in Home Assistant, HA als einzige Quelle); die zweite Datei hat der Agent nicht erneut gelesen (nicht belegt). Auswahl je Feld (`irrigation_tasks.py:80`): im Kriterium gelöst (acceptance-3), Code unverändert. Übrige Leser (`sensor_service.py:461`, jetzt `:454-473`): durch acceptance-7 gelöst. Mandanten-Export (`tenant_export_engine.py:430`, jetzt `:438`): für das Kriterium gelöst, acceptance-5 nennt nur noch den Plan-Export; die Frage steht unter „Offene Punkte“. Log (Adapter `:131`): gelöst, acceptance-2 nennt die Warnungen; die Zeilen `:88` und `:131` stehen noch. Kriterien gegen die Entscheidung (`:69`): gelöst. Standorttypen (`enums.py:482`, jetzt `:495`): gelöst.

**Überschneidung mit F-29 (proceed).** Belegt: F-29 acceptance-3 nennt dieselbe 6-Stunden-Regel für den laufenden Tag. Begründung: F-28 legt die Auswahl je Feld für den heutigen Bedarf fest und kommt zuerst; F-29 übernimmt die Regel in die mehrtägige Bilanz und ergänzt abgeschlossene Tage und die Herkunft je Tag. Die Regel wird einmal gebaut (F-28) und in F-29 wiederverwendet, nicht zweimal. Bis F-29 landet, mindert gemessener Regen den Bedarf auch unter Glas — ein Zwischenzustand innerhalb des Sprints, kein Widerspruch.

**Überschneidung mit F-13 (proceed).** Belegt: F-13 ist `done`, das Abrufintervall beträgt mindestens 6 Stunden, und der Bedarf wird direkt nach dem Abruf angestoßen (`weather_tasks.py:166`). Begründung: F-28 ändert den Takt nicht; die Folge für den abgeschlossenen Tag steht als Risiko und offener Punkt in dieser Datei.

**Im selben Change eingearbeitet.** acceptance-7 ist auf einen Messdatensatz eingeengt, der nur Regen trägt: Trägt das Mapping auch Temperatur oder Feuchte, ist es gewollt, dass Snapshot, Frost und Saison-Signal den gemessenen Wert sehen.

**Vom Agenten nicht geprüft (nicht belegt).** Ob `HaClient.get_state` bei einem Nicht-Zahlwert `None` liefert (acceptance-5); der Inhalt der Nutzerdoku (nur `docs/de/user-guide/weather-sources.md` hat HA-Treffer, EN nicht gelesen); die Fundstelle „§12a“ aus acceptance-4 (kein Treffer in REQ-046); REQ-037 und REQ-049 nur per Suche; welche `device_class` der Helfer des Betreibers trägt.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-11-27
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: drift
      target: src/backend/app/tasks/weather_tasks.py:233
      resolution: revisit-after Betreiberentscheidung "Wo und wie oft wird die Roh-Entität gelesen" (nach der Messung der Entität)
      evidence: "Die REQ-046-Bindung wird nur in resolve_daily beim Abruf gelesen (Intervall >= 6 h); der Adapter liest einen Momentanwert (adapter :133-136, get_state) und HaClient hat keine History-Methode (ha_client.py :90-178). Eine Tagessumme aus Stunden-/Momentanwerten ist so nicht bildbar."
    - kind: prior-art
      target: src/backend/app/tasks/sensor_ingestion_tasks.py:12
      resolution: revisit-after dieselbe Entscheidung
      evidence: "ingest_ha_readings liest alle 5 min jede Sensor-Entität mit Freigabe-Prüfung nach TimescaleDB (Beat tasks/__init__.py:628-632, nur bei timescaledb_enabled); Sensor.site_key bindet an den Standort (models/sensor.py:16). Zweiter vorhandener Bindungsweg neben weather_source_configs."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:80
      resolution: revisit-after Edit acceptance-3 (Auswahl je Feld)
      evidence: "forecast.temp_min_c is None -> skipped; ein Regen-only-observed-Datensatz neben der Prognose kann als exact[0] gewählt werden, dann entsteht für den Standort gar kein Bedarf."
    - kind: drift
      target: src/backend/app/domain/services/sensor_service.py:461
      resolution: revisit-after Edit (neues Kriterium zu den übrigen Lesern)
      evidence: "get_site_weather_forecast gibt jeden Datensatz im Horizont aus; mit observed + forecast am selben Tag zeigt das WeatherForecastWidget zwei Zeilen. Weitere Leser: frost_forecast.py:44, season_signal_resolver.py:113, environment_snapshot_service.py:488."
    - kind: drift
      target: src/backend/app/domain/engines/tenant_export_engine.py:430
      resolution: revisit-after Edit acceptance-5
      evidence: "REDACTED_FIELDS['weather_source_configs'] = ('sources.config.api_key_ref',) - die HA-Entitäts-IDs des sensor_mapping reisen heute im Mandanten-Export mit; 'weiterhin weglassen' trifft nicht zu."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:131
      resolution: revisit-after Edit acceptance-2
      evidence: "logger.warning('ha_weather_invalid_sensor_id', entity_id=entity_id) (auch :88) - 'die Entitäts-ID erscheint in keinem Log' gilt heute nicht."
    - kind: drift
      target: project/features/site-rain-sensor.md:69
      resolution: revisit-after Edit acceptance-1/-2/-3/-4
      evidence: "acceptance-1 'ein späterer Messwert ersetzt den früheren' und Risiko A1 widersprechen der Entscheidung :117 (Summe selbst bilden); acceptance-3 verweist auf die 'Frischeregel von F-29', obwohl F-28 zuerst kommt und die 6 h fest sind (:118)."
    - kind: drift
      target: src/backend/app/common/enums.py:482
      resolution: revisit-after Edit (Standorttypen)
      evidence: "WEATHER_RELEVANT_SITE_TYPES = {OUTDOOR, GREENHOUSE, BALCONY}; das Feature nennt nur Outdoor und Gewächshaus."
```

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen. Auslöser: acceptance-7 war nach dem ersten Lauf eingeengt und nicht nachgeprüft; F-29 ist am 2026-12-10 geändert. Die Feature-Spec hat der Agent diesmal gelesen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `3f4d5935f`.

**Verdikt des Agenten: keine Blocker für `ready`.** Die beiden Überschneidungen (F-29, F-13) tragen `proceed` mit Begründung im Abschnitt darüber. Drei neue Befunde sperren das Gate nicht; zwei verlangen eine Festlegung vor dem Start des jeweiligen Kriteriums. Kein Kriterium ist in diesem Change geändert.

**acceptance-7 stimmt für die drei Leser im Backend (belegt).** Frostwarnung (`frost_warning_engine.py:139-145`) und Saison-Signal (`season_signal_resolver.py:113-117`) nehmen nur Datensätze mit Tiefsttemperatur; der Umgebungs-Snapshot (`environment_snapshot_service.py:494-505`) liefert mit einem Datensatz, der nur Regen trägt, dasselbe leere Ergebnis wie ohne ihn. Diese drei Klauseln gelten schon heute: Ihre Tests sind Pins und vor jeder Codeänderung grün.

**Das Vorhersage-Widget ist mehr Arbeit, als „zeigt weiter“ sagt (belegt).** Es zeigt heute keinen Niederschlag und je Datensatz eine Zeile mit einem Badge (`WeatherForecastWidget.tsx:155-180`); „den Regen mit seiner Herkunft“ heißt neue Regenanzeige, Zusammenführung je Tag (Server oder Client ist nicht festgelegt) und zwei Herkünfte in einer Zeile.

**Berichtigung einer Notiz des ersten Laufs.** Dort steht, es sei „gewollt“, dass Snapshot, Frost und Saison-Signal den gemessenen Wert sehen, wenn das Mapping auch Temperatur trägt. Belegt: REQ-046 `:387` sagt das Gegenteil für die Frostwarnung („HA-Sensor-Ist-Werte … triggern keine Vorhersage-Frühwarnungen“), der Code schließt sie nicht aus. Das ist **nicht entschieden**: Für ein Mapping mit Temperatur legt kein Kriterium fest, welche Temperatur die eine Zeile des Widgets zeigt und ob die Messung die Frostwarnung auslösen darf. Der Fall steht unter „Offene Punkte“.

**Gemessener 24-h-Regen (F-29).** Belegt: F-29 verlangt im Rückfall den gemessenen Regen der letzten 24 Stunden; F-28 liefert die Tagessumme je lokalem Tag. Die Auflösung gehört in F-29 und ist dort als Nacharbeit geführt.

**Neu belegt.** acceptance-5 verlangt eine Änderung: Heute schreibt der Abruf auch bei einem Nicht-Zahlwert einen Datensatz mit leerem Niederschlag (`ha_client.py:210-216`, Adapter `:147-163`). Die 6-Stunden-Frische aus acceptance-3 hat als einzige Zeitbasis `fetched_at` (Adapter `:159`). „§12a“ in acceptance-4 ist `spec/style-guides/BACKEND.md:779`.

**Schicksal der neun Befunde des ersten Laufs.** (1) Snapshot: erledigt; Rest ist REQ-046 `:387`. (2) bis (9): gelten weiter, Zeilen wie im Frontmatter.

**Vom Agenten nicht geprüft (nicht belegt).** Die Freigabe im Light-Modus beim Binden; der Inhalt der Nutzerdoku und von BACKEND.md §12a; Plan-Export-Code, `SiteDetailPage.tsx`, `sensor_ingestion_tasks.py`; REQ-049, Issue #3002; die `device_class` des Helfers des Betreibers.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: drift
      target: src/backend/app/domain/services/environment_snapshot_service.py:496
      resolution: revisit-after Edit acceptance-7
      evidence: "Der Snapshot liest gezielt den frischesten is_current_conditions-Datensatz (:496-505), den nur HA-Modus B schreibt; Frost (frost_warning_engine.py:143-144) und Saison-Signal (season_signal_resolver.py:115) werten dessen temp_min_c mit. 'Dasselbe Ergebnis wie ohne ihn' gilt nur für einen reinen Regen-Datensatz. Im selben Change eingeengt."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:150
      resolution: proceed
      evidence: "forecast_date=today_utc() ist laut Kommentar :138-146 bewusst (#858); acceptance-4 verlangt 'festgelegt und dokumentiert' ohne beobachtbare Regel. Ein Abruf zwischen lokaler und UTC-Mitternacht ersetzte die Tagessumme per Upsert durch den zurückgesetzten Helferwert - Entwurfsarbeit der Umsetzung."
    - kind: prior-art
      target: src/backend/app/domain/services/weather_source_resolver.py:203
      resolution: proceed
      evidence: "'if forecasts: return forecasts' - die erste nicht-leere Quelle gewinnt; Modus B liefert immer genau einen Datensatz (Adapter :147-163). Die Naht für acceptance-1/-5/-6."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:181
      resolution: proceed
      evidence: "'return exact[0]' und der Skip bei temp_min_c None (:80) stehen unverändert; find_by_site filtert keine Quelle (weather_forecast_repository.py:60-66). acceptance-3 deckt alle drei Punkte."
    - kind: prior-art
      target: src/backend/app/domain/services/weather_source_service.py:263
      resolution: revisit-after Messung der device_class des HA-Helfers
      evidence: "_require_granted_ha_entities prüft nur die Freigabe; die Datei enthält kein device_class. ha_client.py:106/:158 liefert das Attribut, irrigation_zone_service.py:376-398 ist die Vorlage."
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md acceptance-3 wiederholt die 6-h-Regel von F-28 acceptance-3 und ergänzt abgeschlossene Tage; acceptance-10 nimmt Gewächshaus und Balkon vom Regen aus. Begründung in den Consistency notes."
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "Intervall mindestens 6 h (weather-fetch-scheduling.md:79, done); der Bedarf wird direkt nach dem Abruf angestoßen (weather_tasks.py:166). Begründung in den Consistency notes."
    - kind: drift
      target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:379
      resolution: proceed
      evidence: "'erste erfolgreiche Quelle gewinnt' - acceptance-6 passt §3.5 an. :460 nennt für den Abschnitt 'Wetterquelle' nur outdoor/greenhouse; SiteDetailPage.tsx:121 und acceptance-1 kennen Balkon."
    - kind: prior-art
      target: src/backend/app/domain/models/garden_plan_import.py:31
      resolution: proceed
      evidence: "ALWAYS_DROPPED_FIELDS nennt keine Wetterfelder; der Plan-Export trägt die Wetterquelle gar nicht. acceptance-5 ist dort heute trivial erfüllt, der Test ist ein Pin."
```

### Re-run 2026-12-10, dritter Lauf

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag.

Auslöser: Beschreibung, acceptance-2 und -6 geändert, acceptance-8 und -9 neu (dritte Betreiberrunde).

**Verdikt des Agenten: kein Gate-Blocker; keine offene Betreiberentscheidung ist Voraussetzung für den Start.** Die zwei Überschneidungen (F-13, F-29) tragen `proceed`; Begründungen unten. Zwei Klauseln sind Lesarten der Planung, nicht Betreiberwort: 422 bei anderer Einheit (acceptance-2) und „liest auch den laufenden Tag, vor dem Versand“ (acceptance-8).

**Kriterien-Vertrag: vier Stellen, jede vor dem Start ihres Kriteriums per Edit zu schließen (belegt):**

1. **acceptance-2 — Einheit nicht feststellbar.** Das Binden ruft Home Assistant heute nicht auf (`weather_source_service.py:188-191`); die Einheitenprüfung führt einen Fehlerfall ein, den das Kriterium nicht regelt (HA nicht erreichbar, Entität unbekannt oder ohne Einheit). Ungeregelt außerdem: Die PUT-Route speichert die ganze Quellenliste (REQ-005 `:1868`), eine Bestandsbindung mit anderer Einheit scheitert beim nächsten Speichern; ob die Regel für die Testroute gilt (`:349`); im Light-Modus trägt `require_granted` die Freigabe ein, bevor die Einheit geprüft ist (`ha_entity_grant_service.py:110-113`). Für den Hinweis gibt es kein Feld: `WeatherSourceConfigResponse` (`schemas.py:121-126`) hat keins, PUT und GET geben dasselbe Modell zurück.
2. **acceptance-9 — „kein Lauf schlägt deshalb fehl“** stimmt nicht für einen Standort, dessen einzige aktive Quelle das HA-Mapping ist: Der Resolver liefert dann nichts (`weather_source_resolver.py:205`), der Standort schreibt nichts, und ist er der einzige, gilt der Lauf nach F-13 acceptance-3 als fehlgeschlagen (`weather_fetch.py:68-76`). Der Hook setzt stillschweigend eine öffentliche Quelle voraus. Der Exportteil stimmt und ist ein Pin (`tenant_export_engine.py:437-439`, `:212-214`), ebenso „ohne Freigabe wirkungslos“ und „wirkt nach Freigabe ohne erneutes Binden“ (`_only_granted_entities`, `:121-149`); der Morgenlauf ist ein neuer Lesepfad und braucht dieselbe Prüfung. **Nicht belegt:** dass die Bindung den Import übersteht — im Import-Pfad gab es keinen Treffer zu `weather_source`.
3. **acceptance-4 und -8 — lokaler Tag gegen UTC-Tag.** Die Zuordnung ist weiter nur „festgelegt und dokumentiert“; acceptance-8 („Datensatz des Vortags“, „am Morgen“) hängt daran. Der Adapter stempelt `today_utc()` (`home_assistant_weather_adapter.py:150`), der Bedarf rechnet mit dem UTC-Heute (`irrigation_tasks.py:64`), der Versand läuft 06:05 UTC; westlich von etwa UTC−6 liegt das vor der lokalen Mitternacht.
4. **acceptance-8 gegen acceptance-5.** „Die Prognose wird unverändert geholt“ passt nicht auf einen reinen HA-Morgenlauf.

**acceptance-8 im Einzelnen (belegt).** `HaSensorMapping` hat acht optionale Felder und genau eine `precipitation_entity` (`models/weather.py:104-117`); ein zweites Feld ist additiv und an Modell, `schemas.py:31-41`, `:89-97` und `WeatherSourceAddDialog.tsx:52/:65` zu spiegeln; beide Freigabeprüfungen erfassen es über `model_dump()`. Nichts verankert den Abruf am Morgen (`tasks/__init__.py:738-741`). `upsert_daily` ersetzt das ganze Dokument (`base_repository.py:1195-1196`): Trägt das Mapping auch Temperatur, überschreibt oder leert der Morgenlauf die übrigen Werte des Vortags (gehört zum offenen Punkt „Mapping mit Temperatur“). acceptance-8 sagt nicht, ob der zweite Helfer ohne den ersten gebunden werden darf.

**Überschneidung mit F-13 (overlap, proceed) — Begründung.** F-13 ist `done` und legt Takt und Erfolgsregel des Wetterabrufs fest: Intervall mindestens 6 Stunden, stündliche Fälligkeitsprüfung, Erfolg erst ab einem geschriebenen Standort. F-28 ändert davon nichts und baut nichts zweimal. acceptance-8 ergänzt einen morgendlichen Lesevorgang für Home Assistant, den das Intervall von F-13 nicht garantieren kann, weil der Abruf nicht an eine Uhrzeit gebunden ist. Die Überschneidung ist der gemeinsame Zeitplan, nicht dieselbe Arbeit. Sie bleibt nur widerspruchsfrei, wenn der Morgenlauf die öffentliche Quelle nicht zusätzlich abruft und das Intervall nicht neu startet (REQ-046 `:394-395`, F-13 acceptance-4); das ist als Entwurfsarbeit unter „Risks“ geführt. Zusammenlegen oder Aufteilen wäre schlechter: F-13 ist abgeschlossen, und der Morgenlauf hat ohne den zweiten Helfer keinen Zweck.

**Überschneidung mit F-29 (overlap, proceed) — Begründung.** Beide Features nennen die 6-Stunden-Regel für den laufenden Tag. F-28 baut sie für die Auswahl des heutigen Werts und kommt zuerst; F-29 verwendet sie in der mehrtägigen Bilanz weiter und ergänzt abgeschlossene Tage und die Herkunft je Tag. Die Regel entsteht einmal. Neu seit der dritten Runde: Den „letzten Messwert des Tages“, den F-29 für abgeschlossene Tage liest, ersetzt acceptance-8 am Morgen. Das ist eine Lieferbeziehung (F-28 schreibt, F-29 liest), keine doppelte Arbeit; die Folge für den Endstand des Vortags gehört in F-29 und steht dort als Nacharbeit. Zusammenlegen wäre schlechter, weil F-28 ohne Bilanz lieferbar ist und F-29 erst nach seinem acceptance-1 Code bekommt.

**Reine Nacharbeit (belegt).** Der Spec-Diff zu acceptance-6 muss über §3.5 hinaus REQ-046 AC-4 (`:557`), §2.2 (`:93`), „höchstens vier Abrufe am Tag“ (`:394-395`) und „erste erfolgreiche Quelle gewinnt“ (`:379`) treffen; REQ-005 §4c (`:1865`) nennt als Lesepfad nur den Wetterabruf, ein eigener Morgenlauf hätte dort keine Zeile, und kein Kriterium von F-28 nennt REQ-005. REQ-056 nennt zu `weather_source_configs` nur `api_key_ref` (`:37`, `:382`). Die Notiz in F-15 (`:365`), die die Export-Frage offen nennt, ist überholt. Neun Kriterien liegen über dem Richtwert; acceptance-2, -8 und -9 bündeln je vier bis fünf Prüfungen (Hinweis, kein Blocker).

**Nicht in den Block übernommen.** Der Widget-Befund (`WeatherForecastWidget.tsx:168`) aus dem zweiten Lauf betrifft das unveränderte acceptance-7 und bleibt im historischen Block gültig.

**Vom Agenten nicht geprüft (nicht belegt).** Der Import-Pfad des Mandanten-Archivs; ob Mandanten-Import und Admin-Freigaberoute im Light-Modus erreichbar sind; der Rumpf von `dispatch_due_care`; `WeatherForecastWidget.tsx`, `frost_warning_engine.py`, `sensor_service.py`; die Nutzerdoku; REQ-037, REQ-049, Issue #3002; welche Einheit und `device_class` die Helfer des Betreibers tragen; 31 Feature-Dateien.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: drift
      target: src/frontend/src/components/dashboard/widgets/WeatherForecastWidget.tsx:168
      resolution: proceed
      evidence: "Die Zeile zeigt nur Datum, Temperaturspanne und ein Badge je Datensatz (:168-178, key forecast_date-source :157); Regen zeigt das Widget heute gar nicht. acceptance-7 '(den Regen mit seiner Herkunft)' ist neue Anzeige plus zweite Herkunft je Zeile; sensor_service.py:461-473 liefert weiter jeden Datensatz."
    - kind: drift
      target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:387
      resolution: revisit-after Edit acceptance-6 oder Betreiberwort (Frost bei Mapping mit Temperatur)
      evidence: "'HA-Sensor-Ist-Werte (is_current_conditions=True) triggern keine Vorhersage-Frühwarnungen'; frost_warning_engine.py:139-145 schließt nur 'reanalysis' aus. Die Notiz des ersten Laufs nannte es 'gewollt', dass Frost den gemessenen Wert sieht. Im selben Change ist die Notiz berichtigt und der Fall als offener Punkt geführt."
    - kind: drift
      target: F-29
      resolution: revisit-after F-29 legt fest, woraus der 'gemessene 24-h-Regen' des Rückfalls entsteht
      evidence: "soil-water-balance.md:65 und :77 verlangen im Rückfall den 'gemessenen Regen der letzten 24 Stunden'; F-28 acceptance-1 (site-rain-sensor.md:72) liefert nur die Tagessumme je lokalem Tag und summiert nicht."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:150
      resolution: proceed
      evidence: "forecast_date=today_utc() steht unverändert, Kommentar :138-146 (#858); '§12a' ist spec/style-guides/BACKEND.md:779, nicht REQ-046. acceptance-4 nennt weiter keine beobachtbare Zuordnungsregel - Entwurfsarbeit der Umsetzung."
    - kind: prior-art
      target: src/backend/app/domain/services/weather_source_resolver.py:203
      resolution: proceed
      evidence: "'if forecasts: return forecasts' (:203-204); Modus B liefert immer genau einen Datensatz (Adapter :147-163), auch mit lauter None, solange das Mapping nicht leer ist (:146). Die Naht für acceptance-1/-5/-6."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:181
      resolution: proceed
      evidence: "'return exact[0]' (:181), Skip bei temp_min_c/temp_max_c None (:80), Nächster-Tag-Rückfall über alle Datensätze (:182); find_by_site filtert keine Quelle (weather_forecast_repository.py:60-66). acceptance-3 deckt alle Punkte."
    - kind: prior-art
      target: src/backend/app/domain/services/weather_source_service.py:263
      resolution: revisit-after Messung der device_class des HA-Helfers
      evidence: "_require_granted_ha_entities (:263-271) prüft nur die Freigabe; kein device_class in der Datei. Vorlage irrigation_zone_service.py:385-396; ha_client.py:106/:158 liefert das Attribut."
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md:76 (acceptance-3) wiederholt die 6-h-Regel von F-28 acceptance-3; :83 (acceptance-10) nimmt Gewächshaus und Balkon vom Regen aus. Begründung in den Consistency notes (Re-run 2026-12-10)."
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "weather-fetch-scheduling.md:79 (Intervall mindestens 6 h, status done :4); weather_tasks.py:164-166 stößt Frost und Bedarf nach dem Abruf an. Begründung in den Consistency notes (Re-run 2026-12-10)."
    - kind: drift
      target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:379
      resolution: proceed
      evidence: "'erste erfolgreiche Quelle gewinnt' (:379); :460 nennt für den Abschnitt 'Wetterquelle' nur outdoor/greenhouse; enums.py:495 kennt BALCONY. acceptance-6 passt §3.5 an; der Standorttyp in :460 steht in keinem Kriterium."
    - kind: prior-art
      target: src/backend/app/domain/models/garden_plan_import.py:31
      resolution: proceed
      evidence: "ALWAYS_DROPPED_FIELDS = ('flow_rate_ha_entity_id', 'actuator_key', 'flow_rate_source') - keine Wetterfelder. Der Test zu acceptance-5 bleibt ein Pin."
```

### Re-run 2026-12-10, vierter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen. Auslöser: acceptance-2, -8 und -9 und ihre Hooks sind nach der vierten Betreiberrunde geändert. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`.

**Verdikt des Agenten: kein Gate-Blocker; Start von F-28 möglich, keine offene Betreiberentscheidung ist Voraussetzung.** Drei Überschneidungen (F-13, F-29, F-30) tragen `proceed` mit Begründung. Fünf Vertragsstellen sind per Edit vor dem Start von acceptance-2, -8 und -9 zu schließen.

**Kriterien-Vertrag:**

1. **acceptance-2, Einheit nicht feststellbar und Bestandsbindung — gelöst (belegt).** Passt zum Code: PUT trägt die ganze Liste (`schemas.py:78-83`), `save_config` läuft über jeden Eintrag (`weather_source_service.py:189-191`).
2. **acceptance-2, Restpunkte (belegt, offen).** Die Einheit ist ein freier String (`ha_client.py:223`); „erkennbar andere Einheit“ hat nur das Beispiel Zoll, für „l/m²“, „cm“ oder „mm/h“ fehlt das erwartete Ergebnis. Weiter offen: die Reihenfolge von Freigabe und Einheitenprüfung im Light-Modus, die Testroute, und ob der Hinweis nur in der PUT-Antwort oder auch im GET steht.
3. **acceptance-9, einzige Quelle — gelöst (belegt),** mit Rest: Ein Standort mit nur nicht freigegebenem Mapping ist heute weder „geschrieben“ noch „fehlgeschlagen“ (`weather_tasks.py:116`, `:238-250`); die Erfolgsregel von F-13 gilt je Lauf. Das Kriterium braucht eine beobachtbare Größe für „zählt für diesen Standort als fehlgeschlagen“. Für den Fall mit öffentlicher Quelle nennt es keine Anzeige.
4. **acceptance-9 gegen acceptance-2 (belegt, neu).** `save_config` prüft die Freigabe jeder HA-Quelle der Liste und wirft 422 (`weather_source_service.py:189-191`, `:263-271`): Nach einem Import ohne Freigabe kann die Leitung die Quellenliste nicht speichern, auch nicht, um eine öffentliche Quelle zu ergänzen, ohne das Mapping zu entfernen. Das steht gegen „die Bindung bleibt erhalten“.
5. **Lokaler Tag gegen UTC-Tag und acceptance-8 gegen acceptance-5 bestehen fort (belegt).**
6. **acceptance-8, bevor F-30 gebaut ist (belegt, neu).** Die Zeitgrenze steht nur in F-30; F-28 allein sagt nicht, ob versendet wird, wenn das Lesen fehlschlägt.
7. **Freigabe im Light-Modus (belegt).** Dort gibt es kein Admin-Panel (`ha_entity_grant_service.py:152-155`); „ein Plattform-Admin gibt frei“ ist so nicht erreichbar.
8. **Nicht belegt:** dass die Bindung den Import übersteht (Schreibpfad nicht gelesen).

**Überschneidung mit F-13 (overlap, proceed) — Begründung.** F-13 ist abgeschlossen und bestimmt Intervall und Erfolg je Lauf. F-28 ändert beides nicht; acceptance-9 nimmt die Regel hin und verlangt zusätzlich, dass ein Standort ohne geschriebenen Datensatz als fehlgeschlagen zählt. Das ist eine Erweiterung des Status von F-13, keine doppelte Arbeit. Zusammenlegen scheidet aus, weil F-13 `done` ist.

**Überschneidung mit F-29 (overlap, proceed) — Begründung.** F-29 acceptance-4 liest jetzt ausdrücklich „Regen gestern“ und den laufenden Tag; der Befund „gemessener 24-h-Regen“ des dritten Laufs ist damit im Kriterium gelöst. F-28 schreibt, F-29 liest; F-28 ist ohne Bilanz lieferbar.

**Überschneidung mit F-30 (overlap, proceed) — Begründung.** Beide Kriterien verlangen denselben Kettentest. Die Betreiberentscheidung der vierten Runde weist die Kette F-30 zu; F-28 kommt in der Reihenfolge zuerst und liefert das erste Glied. Das trägt nur, wenn acceptance-8 auf das Lesen begrenzt wird oder F-28 erst mit F-30 schließt. Zusammenlegen wäre schlechter: Das Lesen hat ohne Verschiebung einen eigenen Nutzen (F-29).

**Nicht blockierende Fragen des Agenten:** Gilt „l/m²“ als Millimeter, und wird jede andere nicht leere Einheit abgelehnt? Soll ein Standort mit öffentlicher Quelle neben dem wirkungslosen Mapping ebenfalls „Freigabe fehlt“ zeigen?

**Vom Agenten nicht geprüft (nicht belegt).** Der Spec-Korpus in diesem Lauf (REQ-046, REQ-005, REQ-056, REQ-049); 31 der 36 Feature-Dateien; `tenant_import_engine.py`, `notification_tasks.py`, `irrigation_tasks.py`, das Frontend außer einer Suche; die Sprint-Datei; ob der Mandanten-Import im Light-Modus erreichbar ist; Einheit und `device_class` der Helfer des Betreibers.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "weather-fetch-scheduling.md:79-82 (Intervall mindestens 6 h, Erfolgsregel, done); tasks/__init__.py:738-741 tickt stündlich ohne Morgenanker. acceptance-8 fügt einen Morgenlauf hinzu; als erzwungener Abruf verstieße er gegen REQ-046 :394-395. Begründung in den Consistency notes."
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md:91 (acceptance-3) wiederholt die 6-h-Regel von F-28 acceptance-3 und liest für abgeschlossene Tage 'den letzten Messwert des Tages', den acceptance-8 jetzt nachträglich ersetzt. Begründung in den Consistency notes."
    - kind: drift
      target: project/features/soil-water-balance.md:93
      resolution: revisit-after Edit F-29 acceptance-3/-5 (Endstand des Vortags nach dem morgendlichen Ersetzen)
      evidence: "F-29 acceptance-5 startet 'vom Endstand des Vortags'; acceptance-8 ändert am Morgen den Regen des Vortags, nachdem dessen Endstand gerechnet ist. Kein Kriterium sagt, dass der Vortag neu gerechnet wird."
    - kind: drift
      target: F-29
      resolution: revisit-after F-29 legt fest, woraus der 'gemessene 24-h-Regen' des Rückfalls entsteht
      evidence: "Übernommen und nachgelesen: soil-water-balance.md:92 verlangt den 'gemessenen 24-h-Regen', :448 führt ihn als offen ('braucht den Betreiber'); F-28 liefert jetzt zwei Tagessummen, keinen gleitenden Wert."
    - kind: drift
      target: project/features/rain-deferred-watering-reminder.md:103
      resolution: proceed
      evidence: "F-30 acceptance-9 und Hook :115 verlangen Lesen, Bedarf und Verschiebung vor 06:05 UTC; das Bedarfs-Sicherheitsnetz läuft 06:40 UTC (tasks/__init__.py:774-777). F-28 acceptance-8 sagt nur das Lesen zu; wer den Bedarf danach anstößt, liegt bei F-30."
    - kind: drift
      target: src/backend/app/domain/models/weather_fetch.py:68
      resolution: revisit-after Edit acceptance-9 (Fall 'HA-Mapping ist die einzige aktive Quelle' nennen oder ausnehmen)
      evidence: "is_successful_run verlangt sites_written >= 1 (F-13 acceptance-3). Ein Standort nur mit nicht freigegebenem HA-Mapping schreibt nichts (weather_source_resolver.py:185-186, :205; weather_tasks.py:229, :248); ist er der einzige, gilt der Lauf als fehlgeschlagen - gegen 'kein Lauf schlägt deshalb fehl'."
    - kind: prior-art
      target: src/backend/app/domain/services/weather_source_resolver.py:121
      resolution: proceed
      evidence: "_only_granted_entities (:121-149, Aufruf :183-187) prüft die Freigabe bei jedem Abruf (Snapshot weather_tasks.py:198; REQ-005 :1865). 'Ohne Freigabe wirkungslos' und 'wirkt nach Freigabe ohne erneutes Binden' sind Pins; der Morgenlauf braucht dieselbe Prüfung."
    - kind: prior-art
      target: src/backend/app/domain/engines/tenant_export_engine.py:438
      resolution: proceed
      evidence: "REDACTED_FIELDS nennt nur 'sources.config.api_key_ref' (:437-439); 'tenant_ha_entity_grants' steht in EXCLUDED (:212-214). Der Exportteil von acceptance-9 ist ein Pin."
    - kind: drift
      target: spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:382
      resolution: proceed
      evidence: "REQ-056 nennt zu weather_source_configs nur api_key_ref (:37, :382); §8.3 (:380) nennt das HA-Token, weder Entitäts-IDs noch Freigaben. acceptance-9 trägt den Nachzug."
    - kind: prior-art
      target: src/backend/app/domain/models/weather.py:104
      resolution: proceed
      evidence: "HaSensorMapping hat acht optionale Felder und eine precipitation_entity (:114). Ein zweites Feld ist additiv, zu spiegeln in schemas.py:31-41 und :89-97 sowie WeatherSourceAddDialog.tsx:52/:65; beide Freigabeprüfungen laufen über model_dump()."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:150
      resolution: revisit-after Edit acceptance-4 (Zuordnungsregel lokaler Tag zu UTC-Tag nennen)
      evidence: "forecast_date=today_utc() (:150), Bedarf mit UTC-Heute (irrigation_tasks.py:64), Versand 06:05 UTC (tasks/__init__.py:616-618). acceptance-8 'Datensatz des lokalen Vortags' und 'am Morgen' hängen an der Regel, die acceptance-4 nicht nennt; westlich von etwa UTC-6 liegt 06:05 UTC vor der lokalen Mitternacht."
    - kind: drift
      target: src/backend/app/data_access/arango/weather_forecast_repository.py:28
      resolution: revisit-after Klärung des offenen Punkts 'Mapping mit Temperatur'
      evidence: "upsert_daily ersetzt das ganze Dokument (base_repository.py:1195-1196). Das morgendliche Ersetzen überschreibt oder leert bei einem Mapping mit Temperatur die übrigen Felder des Vortags; ob der Vortagsdatensatz is_current_conditions trägt, ist offen (environment_snapshot_service.py:494-505 nimmt den frischesten)."
    - kind: drift
      target: src/backend/app/domain/services/weather_source_service.py:188
      resolution: revisit-after Edit acceptance-2 (Einheit nicht feststellbar; Bestandsbindung; Testroute; Reihenfolge im Light-Modus)
      evidence: "save_config ruft Home Assistant heute nicht auf (:188-191). Die Einheit kommt aus ha_client.py:223 bzw. :105/:157; was bei HA-Ausfall, unbekannter Entität oder fehlender Einheit gilt, sagt acceptance-2 nicht. Die PUT-Route speichert die ganze Liste (REQ-005 :1868); require_granted trägt im Light-Modus die Freigabe vor einer späteren Ablehnung ein (ha_entity_grant_service.py:110-113)."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/schemas.py:121
      resolution: proceed
      evidence: "WeatherSourceConfigResponse (:121-126) hat kein Hinweisfeld; PUT und GET geben dasselbe Modell zurück (tenant_router.py:133-157). Der 'Hinweis in der Antwort' braucht ein neues Feld; device_class liefern nur ha_client.py:106/:158 und get_state_attributes (:163-176)."
    - kind: drift
      target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:557
      resolution: proceed
      evidence: "AC-4 'genau einen Ist-Datensatz … unavailable/unknown werden zu None' (:557), §2.2 mit einer precipitation_entity (:93), 'höchstens vier Abrufe am Tag' (:394-395), 'erste erfolgreiche Quelle gewinnt' (:379). acceptance-6 nennt nur §3.5 wörtlich; der Spec-Diff muss auch diese Stellen treffen."
    - kind: drift
      target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:387
      resolution: revisit-after Edit acceptance-6 oder Betreiberwort (Frost bei Mapping mit Temperatur)
      evidence: "Übernommen, Spec-Zeile nachgelesen: 'HA-Sensor-Ist-Werte … triggern keine Vorhersage-Frühwarnungen' (:387, AC-10 :563). Der Code-Teil (frost_warning_engine.py) ist in diesem Lauf nicht erneut gelesen."
    - kind: drift
      target: spec/req/REQ-005_Hybrid-Sensorik.md:1865
      resolution: revisit-after Entwurf des morgendlichen Lesevorgangs (eigener Lauf oder Teil des Abrufs)
      evidence: "§4c nennt als Lesepfad nur fetch_weather_forecasts (:1865). Ein eigener Morgenlauf wäre ein weiterer Pfad ohne Zeile; kein Kriterium von F-28 nennt REQ-005."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:181
      resolution: proceed
      evidence: "Übernommen und nachgelesen: 'return exact[0]' (:179-181), Heute ist UTC (:64); find_by_site filtert keine Quelle (weather_forecast_repository.py:60-66). acceptance-3 deckt es."
    - kind: prior-art
      target: src/backend/app/domain/models/garden_plan_import.py:31
      resolution: proceed
      evidence: "Übernommen und nachgelesen: ALWAYS_DROPPED_FIELDS nennt keine Wetterfelder. Der Plan-Export-Teil von acceptance-5 bleibt ein Pin; kein Widerspruch zu acceptance-9 (anderer Export)."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:132
      resolution: proceed
      evidence: ":132 'F-28 acceptance-2 verlangt device_class: precipitation' und :133 'Regen zwischen dem letzten Abruf und Mitternacht geht … verloren (F-28, offener Punkt)' sind seit der dritten Runde überholt."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker; vier `revisit-after` (acceptance-8 Formulierung des Lesens, Light-Modus in acceptance-9 gegen -2, Testroute, lokaler Tag gegen UTC-Tag). Alle vier sind in `955e146e9` eingearbeitet. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, keine Betreiberfrage sperrt den Start; die fünf nachgearbeiteten Stellen sind gegen F-13, F-29, F-30 und F-31 widerspruchsfrei.

Nacharbeit beim Feature-Start (nicht mehr geprüft, das Limit von zwei Läufen ist erreicht): Einheitenprüfung beim Abruf und der Fall „Einheit nicht feststellbar“ (acceptance-9); welches „heute“ der Bedarf nimmt (acceptance-3, engere Lesart: lokaler Tag); überholte Sätze unter „Offene Punkte“ und „Risks“; Festlegung „Mapping mit Temperatur“ vor acceptance-7.

Nicht geprüft: der Spec-Korpus (Fundstellen aus früheren Läufen übernommen), 31 der 36 Feature-Dateien, `weather_tasks.py`, `tenant_export_engine.py`, der Import-Schreibpfad, `home_assistant_weather_adapter.py`, das Frontend.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "weather-fetch-scheduling.md:81 (Erfolg je Lauf, mindestens ein Standort geschrieben), :82 (Status nennt 'Standorte mit Fehler'); weather_fetch.py:68-76; acceptance-9 (site-rain-sensor.md:128) beruft sich auf die 'Erfolgsregel aus F-13' je Standort."
      rationale: "F-13 (done) legt Takt und Erfolgsregel fest; F-28 baut nichts davon neu, acceptance-9 stützt sich auf die Regel und ergänzt eine Zählung je Standort. Absatz in den Consistency notes."
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md:83 (6-h-Regel, 'letzter Messwert des Tages'), :84 (Rückfall: 'Regen gestern' aus F-28 acceptance-8 plus laufender Tag), :85 (Endstand des Vortags, unverändert; dort als Nacharbeit geführt)."
      rationale: "Lieferbeziehung: F-28 schreibt die beiden Tagessummen, F-29 liest sie; die 6-h-Regel entsteht einmal in F-28. Absatz in den Consistency notes."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "site-rain-sensor.md:127 'der Versand ist hinter dieses Lesen gekettet' und Hook :139 gegen rain-deferred-watering-reminder.md:111 (Lesen → Bedarf → Verschiebung → Versand, Zeitgrenze als Sicherheitsnetz) und Hook :123. Im vorigen Block als drift geführt."
      rationale: "Dieselbe Kettenklausel steht in beiden Features; F-28 liefert nur das erste Glied (Lesen), die Kette samt Zeitgrenze gehört F-30. Absatz in den Consistency notes."
    - kind: drift
      target: src/backend/app/tasks/weather_tasks.py:116
      resolution: revisit-after Edit acceptance-9 (beobachtbare Größe für 'zählt für diesen Standort als fehlgeschlagen' nennen)
      evidence: "sites_failed=len(outcome.errors) (:116), errors entstehen nur bei einer Exception (:238-241). Ein Standort mit nur nicht freigegebenem HA-Mapping liefert [] (weather_source_resolver.py:185-186, :205) und ist heute weder 'geschrieben' noch 'fehlgeschlagen' (:248-250). Die Erfolgsregel von F-13 gilt je Lauf, nicht je Standort (weather_fetch.py:68-76)."
    - kind: drift
      target: src/backend/app/domain/services/weather_source_service.py:189
      resolution: revisit-after Edit acceptance-9 oder -2 (Speichern der Quellenliste mit importierter, nicht freigegebener Bindung)
      evidence: "save_config prüft die Freigabe jeder HA-Quelle der ganzen Liste (:189-191, :263-271) und wirft 422 (ha_entity_grant_service.py:107-126). Nach einem Import ohne Freigabe kann die Leitung die Liste nicht speichern, auch nicht um eine öffentliche Quelle zu ergänzen, ohne das Mapping zu entfernen - gegen 'die Bindung bleibt erhalten'. Kein Kriterium nennt den Fall."
    - kind: drift
      target: src/backend/app/data_access/external/ha_client.py:223
      resolution: revisit-after Edit acceptance-2 (Menge der angenommenen Einheiten; Light-Modus-Reihenfolge; Testroute)
      evidence: "Die Einheit ist ein freier String ('unit': unit_of_measurement, :223; 404 → None :206-207; sonst raise :208). 'Erkennbar andere Einheit' hat nur das Beispiel Zoll; für 'l/m²', 'cm', 'mm/h' fehlt das erwartete Ergebnis. Weiter offen: require_granted trägt im Light-Modus die Freigabe vor der Einheitenprüfung ein (ha_entity_grant_service.py:110-113); Testroute (weather_source_service.py:349)."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/schemas.py:121
      resolution: proceed
      evidence: "WeatherSourceConfigResponse (:121-126) und WeatherSourceEntryResponse (:113-118) tragen weder Hinweis noch Freigabezustand; GET und PUT geben dasselbe Modell (tenant_router.py:86-95, :133, :144), GET ist für jedes Mitglied offen (:136). Im Frontend kein Treffer für 'Freigabe fehlt'. Beide Flächen sind neu; 'units_hint' (:61, :110) ist ein anderes Feld der öffentlichen Quelle."
    - kind: drift
      target: src/backend/app/data_access/external/home_assistant_weather_adapter.py:150
      resolution: revisit-after Edit acceptance-4 und -8 (Zuordnung lokaler Tag zu UTC-Tag; 'am Morgen'; acceptance-5 gegen einen reinen HA-Morgenlauf)
      evidence: "forecast_date=today_utc() unverändert (:150, Kommentar :138-146). acceptance-4 (site-rain-sensor.md:123) und 'Datensatz des Vortags' / 'am Morgen' (:127) unverändert; acceptance-8 verweist weiter auf acceptance-5 'die Prognose wird unverändert geholt' (:124). Punkte 3 und 4 des dritten Laufs bestehen fort."
    - kind: prior-art
      target: src/backend/app/tasks/tenant_gate.py:85
      resolution: proceed
      evidence: "notifications.dispatch_due_care ist Beat (tasks/__init__.py:616-618) und in TENANT_WRITING_BEATS (:85); gekettete Tasks stehen in TENANT_WRITING_CHAINED_TASKS (:98-103), abgeleitet aus weather_tasks._dispatch_followups (:150-166). Die Morgenkette ist ein neuer Dispatch-Ort; die Guards sind mitzuziehen. weather_source_resolver._only_granted_entities (:121-149) und tenant_export_engine.py:212-214, :437-439 bleiben Pins für acceptance-9."
```

### Re-run 2026-12-10, vor dem Start (zwei Läufe)

Zwei Läufe von `feature-consistency-reviewer@5ebcf686f` gegen den **Arbeitsbaum** auf `5ebcf686f` mit den ungespeicherten Änderungen dieses Changes, nur lesend, kein Test gelaufen. Auslöser: acceptance-3, -5, -7, -8 und -9 sind vor dem Start in einem Durchgang geändert (Abschnitt „Festlegungen der Planung vor dem Start“). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen.

**Verdikt beider Läufe: kein Gate-Blocker, keine Duplikation.** Erster Lauf: sechs Formulierungslücken (Lesezeitpunkt in acceptance-8, Zählung in acceptance-5, Sonst-Zweig und „wie vor F-28“ in acceptance-7, Datum des Bedarfsdatensatzes und Messdatensatz ohne Niederschlag in acceptance-3, Folge im Hinweis von acceptance-2, „kein Lesen“ in acceptance-9); alle vor dem zweiten Lauf eingearbeitet. Zweiter Lauf (Block im Frontmatter): fünf der sechs geschlossen; acceptance-2, -3, -7, -8 und -9 sind in jedem Satzteil prüfbar; keine neue Betreiberfrage.

**Nach dem zweiten Lauf geändert und von keinem Lauf geprüft** (das Limit von zwei Läufen ist erreicht): in acceptance-5 der Zählsatz (der Standort zählt als geschrieben, wenn der Lauf mindestens einen Datensatz für ihn geschrieben hat; ein Datensatz ohne jeden Wert wird nicht geschrieben) und der Lesezeitpunkt der stehengebliebenen Summe, beide im Wortlaut des Agenten; in acceptance-9 der Zusatz „und keine seiner gebundenen Entitäten freigegeben“ (belegt: ein teilweise freigegebenes Mapping schreibt heute einen Datensatz, `weather_source_resolver.py:142-149`). Vor dem Start von acceptance-5 gegenzulesen.

**Betreiberfrage des ersten Laufs, nicht blockierend.** Soll ein Helfer, den Home Assistant ohne Einheit liefert, Werte liefern? Die Festlegung der Planung sagt: nie (engere Lesart). Sie widerspricht dem Betreiberwort der vierten Runde nicht wörtlich (es betraf das Binden), macht aus „mit Hinweis gebunden“ für diesen Fall aber „gebunden und wirkungslos“. Nicht belegt: welche Einheit die Helfer des Betreibers tragen. Widerrufbar bis zum Start von acceptance-5.

**Überschneidung mit F-13 (overlap, proceed) — Begründung.** F-13 ist `done` und besitzt Takt und Erfolgsregel je Lauf (belegt: `weather-fetch-scheduling.md:81-82`, `weather_fetch.py:68-76`). F-28 baut davon nichts neu; acceptance-5 und acceptance-9 legen nur fest, wie ein Standort mit HA-Bindung in der vorhandenen Zählung steht. Zusammenlegen scheidet aus, weil F-13 abgeschlossen ist.

**Überschneidung mit F-29 (overlap, proceed) — Begründung.** F-28 schreibt die beiden Tagessummen und baut Auswahl, 6-Stunden-Regel, lokalen Tag und Einheitenprüfung einmal; F-29 liest (belegt: `soil-water-balance.md:78-80`). Fehlt der Messwert wegen der Einheit, greift in F-29 der vorhandene Zweig ohne Messwert. Folgearbeit für den Lauf vor dem Start von F-29: Zwischen lokaler und UTC-Mitternacht schreibt eine Bedarfsberechnung die Auswahl des lokalen Tages unter dem UTC-Datum des Vortags; für F-28 ist das benannt und im Hook, für „Endstand des Vortags“ (F-29 acceptance-5) wird es zum Fehler, sobald dort ein Speicherstand am Datensatz hängt.

**Überschneidung mit F-30 (overlap, proceed) — Begründung.** Die Kette samt Zeitgrenze steht nur in F-30 (belegt: `rain-deferred-watering-reminder.md:95`); F-28 liefert das Lesen als erstes Glied und ist vor F-30 abschließbar. Folgearbeit beim Start von F-30: Der Stub im Hook zu acceptance-1 muss die Einheit `mm` liefern.

**Überschneidung mit F-31 (overlap, proceed) — Begründung.** F-31 acceptance-4 liest Datumsgleichheit, höchste Priorität und den lokalen Tag aus F-28 (belegt: `water-balance-widget.md:64`) und baut sie nicht neu; „gestern = lokaler Tag“ stimmt mit acceptance-3 und -4 überein. Die Funktion „lokaler Tag des Standorts“ entsteht in F-28 und ist in F-31 wiederzuverwenden.

**Vorlagen (prior-art, belegt).** Einheitentabelle beim Lesen im Durchfluss-Sensor (`ha_flow_rate_sensor.py:24-39`, `:90-93`); `ZoneInfo(site.timezone)` in `garden_plan_service.py:206` als einzige heutige Auswertung der Standort-Zeitzone.

**Von den Läufen nicht gelesen (nicht belegt).** 31 der 36 Feature-Dateien außer einer Suche; der Spec-Korpus außer REQ-046 `:374-397`; `weather_source_service.py`, `base_repository.py`, `season_signal_resolver.py`, `environment_snapshot_service.py`, das Frontend-Widget im zweiten Lauf, Tests außer einem Suchtreffer; Einheit und `device_class` der Helfer des Betreibers.

Der Block, der bis zu diesen Läufen im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-13
    resolution: proceed
    evidence: 'weather-fetch-scheduling.md:81 (Erfolg je Lauf: mindestens ein Standort geschrieben), :82 (Standorte mit Fehler); acceptance-9 zählt den Standort einmal je Lauf und lässt die Erfolgsregel aus F-13 unverändert.'
    rationale: F-13 (done) besitzt Takt und Erfolgsregel; F-28 baut nichts davon neu, sondern füllt die vorhandene Zählung um einen Fall (HA-Mapping als einzige Quelle ohne Freigabe). Zusammenlegen scheidet aus, F-13 ist abgeschlossen.
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: soil-water-balance.md acceptance-3 (6-h-Regel), acceptance-4 ('Regen gestern' oder zuletzt gelesener Stand), acceptance-5 (Endstand des Vortags neu).
    rationale: 'Lieferbeziehung: F-28 schreibt die beiden Tagessummen und baut die 6-h-Regel einmal, F-29 liest sie. F-28 bleibt ohne Bilanz lieferbar.'
  - kind: overlap
    target: F-30
    resolution: proceed
    evidence: 'acceptance-8: F-28 liefert nur das Lesen als aufrufbaren Schritt, Hook ''No chain or dispatch assertion here''; rain-deferred-watering-reminder.md acceptance-9 baut Kette und Zeitgrenze.'
    rationale: Die Kettenklausel steht nur noch in F-30; F-28 liefert das erste Glied und ist vor F-30 abschließbar. Die Abgrenzung ist auf beiden Seiten gleich formuliert.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: water-balance-widget.md acceptance-4 verweist auf Datumsgleichheit (F-28 acceptance-4) und höchste Priorität (F-28 acceptance-3).
    rationale: F-31 verwendet zwei Auswahlregeln von F-28 für seinen Vergleich; die Regel entsteht einmal in F-28 und wird in F-31 gelesen, nicht neu gebaut.
  - kind: drift
    target: project/features/site-rain-sensor.md (acceptance-9)
    resolution: revisit-after Edit acceptance-9 (welche Bindungen der Abruf auf die Einheit prüft; Fall 'Einheit beim Abruf nicht feststellbar')
    evidence: '''Wird eine Bindung erst durch eine spätere Freigabe wirksam, schreibt der Abruf ihren Wert nur, wenn ihre Einheit als Millimeter gilt'' gegen acceptance-2 (Bindung ohne feststellbare Einheit wird angenommen). Der Abruf kennt heute nur die Freigabe (weather_source_resolver.py:121-149); die Einheit liegt bei jedem Lesen vor (ha_client.py:223).'
  - kind: drift
    target: src/backend/app/tasks/irrigation_tasks.py:64
    resolution: revisit-after Edit acceptance-3 ('laufender Tag' als lokaler Tag des Standorts benennen oder UTC ausdrücklich belassen)
    evidence: today = datetime.now(UTC).date() (:64); acceptance-4 legt den Messwert auf den lokalen Tag, acceptance-3 sagt nicht, welches 'heute' der Bedarf nimmt.
  - kind: drift
    target: project/features/site-rain-sensor.md (Offene Punkte, Risks)
    resolution: revisit-after Edit der Abschnitte 'Offene Punkte' und 'Risks' (überholte Sätze)
    evidence: Sätze zur nicht ausgeschriebenen Tageszuordnung und zu 'eigener Lauf oder Teil des Wetterabrufs' sind durch acceptance-4 und F-30 acceptance-9 überholt.
  - kind: prior-art
    target: src/backend/app/domain/models/weather.py:158
    resolution: proceed
    evidence: '''priority list — index 0 has the highest priority''; weather_source_resolver.py:177 filtert enabled. ''Höchste Priorität'' ist die Listenposition.'
  - kind: prior-art
    target: src/backend/app/domain/services/weather_source_service.py:349
    resolution: proceed
    evidence: Die Testroute ruft _require_granted_ha_entities (:349) vor dem HA-Client; require_granted trägt im Light-Modus die Freigabe ein (ha_entity_grant_service.py:110-113). Beide Stellen sind die Nähte für 'erst Einheit, dann Freigabe'.
  - kind: drift
    target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:387
    resolution: revisit-after Entscheidung der Planung 'Mapping mit Temperatur' (vor acceptance-7; betrifft auch das morgendliche Ersetzen in acceptance-8)
    evidence: Aus früheren Läufen übernommen, in diesem Lauf nicht neu gelesen; das Ersetzen des ganzen Dokuments beim Upsert (base_repository.py:1195-1196) steht in keinem offenen Punkt für acceptance-8.
```

### Nachtrag 2026-12-10 — Betreiberentscheidung „Helfer ohne Einheit“, kein Prüflauf (überholt)

**Überholt** durch den Abschnitt „Re-run 2026-12-10, nach der Betreiberentscheidung (Baum 444e5752b)“ unten: Der Prüflauf, der hier aussteht, ist gelaufen; der Text bleibt als Verlauf unverändert stehen.

acceptance-2, acceptance-5 und acceptance-9 sowie ihre Hooks sind nach der Betreiberentscheidung vom 2026-12-10 (Abschnitt „Betreiberentscheidung 2026-12-10 (Helfer ohne Einheit)“) umformuliert. Der `feature-consistency-reviewer` ist dafür **nicht gelaufen**: Die Umsetzungs-Lane konnte keinen Agenten starten. Der `consistency_check`-Block im Frontmatter ist deshalb unverändert und gibt den Stand vor dieser Änderung wieder; sein Befund „acceptance-2 gegen acceptance-5“ (`revisit-after Betreiberwort 'Helfer ohne Einheit'`) ist durch die Entscheidung inhaltlich beantwortet, aber nicht nachgeprüft. Ebenfalls weiter von keinem Lauf geprüft: in acceptance-5 der Zählsatz und der Lesezeitpunkt der stehengebliebenen Summe, in acceptance-9 der Zusatz „und keine seiner gebundenen Entitäten freigegeben“. Ein Lauf steht vor dem Abhaken der Kriterien aus.

### Re-run 2026-12-10, nach der Betreiberentscheidung (Baum 444e5752b)

Lauf des `feature-consistency-reviewer` gegen den Baum `444e5752b`, nach der Betreiberentscheidung „Helfer ohne Einheit“. Der Frontmatter-Block trägt seine Befunde. Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@5ebcf686f
  findings:
  - kind: overlap
    target: F-13
    resolution: proceed
    evidence: 'weather-fetch-scheduling.md:81 (Erfolgsregel), :82 (Standorte mit Fehler); weather_fetch.py:68-76; weather_tasks.py:116, :248-250.'
    rationale: F-13 (done) besitzt Takt und Erfolgsregel; F-28 baut nichts davon neu, sondern legt fest, wie ein Standort mit HA-Bindung gezählt wird (acceptance-5, acceptance-9). Zusammenlegen scheidet aus, F-13 ist abgeschlossen.
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: 'soil-water-balance.md:78 (6-h-Regel), :79 (Regen gestern), :80 (Endstand des Vortags); F-28 acceptance-3 lässt demand_date auf UTC (irrigation_tasks.py:155).'
    rationale: 'Lieferbeziehung: F-28 schreibt die beiden Tagessummen und baut Auswahl und 6-h-Regel einmal, F-29 liest sie. F-29 nennt für "laufender Tag" und "Vortag" weder UTC noch lokal, widerspricht also nicht; welcher Tag den Bedarfsdatensatz schlüsselt, gehört in den Lauf vor dem Start von F-29.'
  - kind: overlap
    target: F-30
    resolution: proceed
    evidence: 'rain-deferred-watering-reminder.md:95 (Kette, Zeitgrenze); F-28 acceptance-8 und Hook "No chain or dispatch assertion here".'
    rationale: Die Kette steht nur in F-30; F-28 liefert das erste Glied und ist vor F-30 abschließbar. Der Stub mit Einheit mm für F-30 acceptance-1 ist Folgearbeit dort.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: 'water-balance-widget.md:64 (lokaler Vortag, Datumsgleichheit, höchste Priorität) verweist auf F-28 acceptance-3/-4.'
    rationale: F-31 liest zwei Auswahlregeln aus F-28 und baut sie nicht neu; "gestern = lokaler Tag" stimmt mit acceptance-3/-4 überein.
  - kind: drift
    target: src/backend/app/tasks/weather_tasks.py:243-250
    resolution: revisit-after Edit acceptance-5 (Zählsatz und Behauptung "ändert F-28 nicht")
    evidence: 'site_written zählt jeden Datensatz, auch observed (:244-249); _from_sensor_mapping schreibt heute immer einen Datensatz, auch ohne Zahlwert (home_assistant_weather_adapter.py:147-163). Der geprüfte Wortlaut sagte "zählt als geschrieben, wenn seine Prognose geschrieben ist, und sonst weder ... noch". Der Edit ist im selben Change nach dem Lauf erfolgt und von keinem Lauf geprüft.'
  - kind: drift
    target: project/features/site-rain-sensor.md (acceptance-5, Lesezeitpunkt)
    resolution: revisit-after Edit acceptance-5 (stehengebliebene Summe behält ihren Lesezeitpunkt)
    evidence: 'acceptance-8 nennt den Lesezeitpunkt des Niederschlags als Basis der 6-h-Regel; der geprüfte Wortlaut von acceptance-5 sagte nur "bleibt stehen". Ein Mapping mit Temperatur schreibt den Datensatz neu (fetched_at, Adapter :159). Der Edit ist im selben Change nach dem Lauf erfolgt und von keinem Lauf geprüft.'
  - kind: drift
    target: project/features/site-rain-sensor.md (acceptance-2 gegen acceptance-5)
    resolution: revisit-after Betreiberwort 'Helfer ohne Einheit' oder Messung der Einheit seiner Helfer
    evidence: 'Aus dem ersten Lauf des Tages übernommen: acceptance-2 nimmt eine Bindung ohne feststellbare Einheit mit Hinweis an, acceptance-5 schreibt einen Wert ohne Einheit nie. Kein logischer Widerspruch; die Folge steht als widerrufliche Festlegung der Planung in der Datei.'
  - kind: drift
    target: src/backend/app/tasks/irrigation_tasks.py:64
    resolution: proceed
    evidence: 'acceptance-3 benennt jetzt lokalen Tag für die Auswahl und UTC für demand_date (:155); Hook prüft beides. Leser: irrigation_zone_service.py:452 (on_date = UTC-Datum).'
  - kind: drift
    target: project/features/rain-deferred-watering-reminder.md:99
    resolution: revisit-after Edit des Hooks zu F-30 acceptance-1 (Stub liefert die Einheit mm)
    evidence: 'Aus dem ersten Lauf des Tages übernommen: "stubbed HA client reading → observed record"; nach acceptance-5 schreibt ein Wert ohne Einheit nichts. Kein Widerspruch in den Kriterien von F-30.'
  - kind: prior-art
    target: src/backend/app/data_access/external/ha_flow_rate_sensor.py:90
    resolution: proceed
    evidence: 'Aus dem ersten Lauf des Tages übernommen: Einheitentabelle beim Lesen, unbekannte Einheit liefert keinen Wert (:24-39, :90-93). Vorlage für acceptance-5; dort exakter Vergleich, acceptance-2 verlangt ohne Groß-/Kleinschreibung und Leerzeichen.'
  - kind: prior-art
    target: src/backend/app/domain/services/garden_plan_service.py:206
    resolution: proceed
    evidence: 'Aus dem ersten Lauf des Tages übernommen: ZoneInfo(site.timezone) ist die einzige Auswertung von Site.timezone (site.py:826, Default UTC); common/datetimes.py:47 kennt nur today_utc. F-28 baut den lokalen Tag des Standorts, F-31 acceptance-4 verwendet ihn.'
  - kind: prior-art
    target: src/backend/app/domain/models/weather.py:158
    resolution: proceed
    evidence: Aus früheren Läufen übernommen, nicht neu gelesen (Priorität = Listenposition).
  - kind: prior-art
    target: src/backend/app/domain/services/weather_source_service.py:349
    resolution: proceed
    evidence: Aus früheren Läufen übernommen, nicht neu gelesen (Naht "erst Einheit, dann Freigabe").
  - kind: drift
    target: spec/req/REQ-046_Wetterdienst-Datenquellen.md:387
    resolution: revisit-after eigenes Issue oder Betreiberentscheidung zur Frostwarnung aus Messwerten (außerhalb F-28)
    evidence: 'Im ersten Lauf des Tages nachgelesen: "HA-Sensor-Ist-Werte … triggern keine Vorhersage-Frühwarnungen"; frost_warning_engine.py:139-145 schließt nur reanalysis aus. acceptance-7 und Risks grenzen den Fall aus.'
```

## Risks

- Die Tagessumme ist ein Helfer, den der Betreiber in Home Assistant baut; liefert er etwas anderes als eine um die lokale Mitternacht zurückgesetzte Summe in Millimetern, rechnet die Bilanz falsch, ohne dass Kamerplanter es erkennt.
- Kamerplanter liest die Tagessumme beim Wetterabruf (Intervall mindestens 6 Stunden) und am Morgen (acceptance-8). Regen nach dem letzten Abruf eines Tages zählt nur, wenn der Betreiber den zweiten Helfer „Regen gestern“ gebaut und gebunden hat; ohne ihn fehlt dieser Regen im Wert des abgeschlossenen Tages.
- Regen nach dem morgendlichen Lesen erreicht die Erinnerung des Tages nicht mehr (bekannte Grenze von Sprint 6, siehe F-30).
- Der morgendliche Lesevorgang ist ein eigener Schritt (acceptance-8), den erst die Kette aus F-30 (acceptance-9) aufruft; bis F-30 gebaut ist, ruft ihn nichts auf, und für den Vortag bleibt der zuletzt gelesene Wert stehen.
- Ein Helfer, den Home Assistant ohne Einheit liefert, zählt als Millimeter (Betreiberentscheidung 2026-12-10, acceptance-2/-5). Liefert er in Wahrheit eine andere Größe (etwa Zoll ohne Einheitsangabe), rechnet die Bilanz falsch, ohne dass Kamerplanter es erkennt; der Hinweis beim Speichern ist die einzige Warnung.
- Mit einem Mapping, das auch Temperatur bindet, sehen Frostwarnung, Saison-Signal und Umgebungs-Snapshot nach F-28 Prognose und Messdatensatz nebeneinander, wo vorher eine Quelle die andere verdrängte; F-28 sagt dazu nichts zu (acceptance-7), und REQ-046 `:387` widerspricht dem Code schon heute.

## References

- Issue #3002, roadmap item R-27, REQ-046 §3.5 / mode B
- `project/requirements/measured-rain-soil-water-balance.md` (R1, R2)

## Betreiberentscheidungen 2026-11-27

- **Annahme A1 trifft nicht zu.** Der Regenmesser (Netatmo) liefert in Home Assistant **keine Tagessumme**. F-28 braucht deshalb eine Summierregel: Aus den gelieferten Stunden- oder Momentanwerten wird die Tagessumme bis zur lokalen Tagesgrenze selbst gebildet. Vor dem Entwurf ist zu messen, welche Entität und welche Auflösung tatsächlich ankommt.
- A2 bestätigt: Die Frische von 6 Stunden ist fest und nicht einstellbar.

## Offene Betreiberentscheidungen (Re-run 2026-11-27)

_Entschieden am 2026-11-27 abends; siehe „Betreiberentscheidungen 2026-11-27 (abends)“ am Ende dieser Datei. Der Text unten bleibt als Stand vor der Entscheidung stehen._

F-28 ist auf diese Entscheidung blockiert. Sie fällt, **nachdem gemessen ist**, was die Netatmo-Entität liefert (Art und Auflösung): ein steigender Zähler erlaubt grobes Abtasten (Tagessumme = Differenz, die Tagesgrenze verschmiert um das Abtastintervall), „Regen der letzten Stunde“ braucht stündliches Abtasten, eine Rate in mm/h braucht dichtes Abtasten und Integration.

- **Wo und wie oft wird die Roh-Entität gelesen?** Heute liest die REQ-046-Bindung die Entität nur beim Wetterabruf (`weather_tasks.py:233`, Intervall mindestens 6 h) als Momentanwert (`home_assistant_weather_adapter.py:133-136`); `HaClient` kennt keine History-Abfrage (`ha_client.py:90-178`), und der Upsert je (Standort, Tag, Quelle) ersetzt den früheren Wert (`weather_forecast_repository.py:20`). Eine Tagessumme entsteht so nicht.
  - **Eigener Lesetakt an der REQ-046-Bindung:** Ein eigener Beat nur für die HA-Entität (lokal, kein Kontingentproblem); die Bindung und D1 vom 2026-11-17 bleiben.
  - **HA-History-API:** Eine neue Methode im `HaClient`; die Summe wird beim Abruf aus der Historie gebildet, ohne eigenen Takt.
  - **REQ-005-Sensor mit TimescaleDB:** Nutzt den vorhandenen 5-Minuten-Ingest (`sensor_ingestion_tasks.py:12`, Beat `tasks/__init__.py:628-632`) und ein Aggregat; hängt an `timescaledb_enabled` (Light-Modus zu klären) und ist ein zweiter Bindungsweg neben D1.
  - **Summe in Home Assistant bilden (Helfer):** D1 bleibt unverändert, Kamerplanter liest weiter einen Tageswert; die Summierregel liegt dann beim Betreiber in Home Assistant.
- **Danach festzuschreiben: `device_class`.** `precipitation` passt zu Summe oder Zähler, eine Raten-Entität trägt vermutlich `precipitation_intensity` (nicht im Repo belegt). Der Wetterpfad prüft `device_class` heute gar nicht (`weather_source_service.py`).
- **Rangfolge der Regenquellen (aus Issue #3002, in keinem Kriterium).** Das Issue nennt die Fallback-Kette aus REQ-005 (eigener Sensor/MQTT → Home Assistant → Wetterdienst → Handeingabe). Die Entscheidung D1 vom 2026-11-17 bindet den Regen nur über die Home-Assistant-Zuordnung von REQ-046; ein MQTT-Regensensor nach REQ-005 hat keinen Weg in die Bilanz.
  - **Nur Home Assistant (heutiger Entwurf):** F-28 bleibt klein; ein MQTT-Regensensor wird nicht ausgewertet. Das Issue wird in diesem Punkt angepasst.
  - **Volle Kette nach REQ-005:** F-28 muss beide Bindungswege lesen und eine Rangfolge festlegen; das hängt an der Entscheidung, wo die Roh-Entität gelesen wird.

## Betreiberentscheidungen 2026-11-27 (abends)

Aus dem Kommentar des Betreibers in Issue #3002:

- **Die Tagessumme bildet der Betreiber als Helfer in Home Assistant.** Kamerplanter liest weiter einen Tageswert; die Entscheidung „Summe selbst bilden“ vom selben Tag ist damit ersetzt, und die Frage, wo und wie oft die Roh-Entität gelesen wird, entfällt (acceptance-1).
- **Home Assistant ist die einzige Regenquelle.** Ein MQTT-Regensensor nach REQ-005 wird nicht ausgewertet; die Fallback-Kette aus dem Issue gilt für den Regen nicht (acceptance-6).

## Betreiberentscheidungen 2026-12-10 (dritte Runde)

- **Zweiter Helfer „Regen gestern“.** Kamerplanter liest am Morgen einen zweiten Home-Assistant-Helfer mit der Summe des abgeschlossenen Vortags, damit Regen nach dem letzten Abruf des Tages nicht verloren geht (acceptance-8).
- **`device_class`.** Die Einheit Millimeter genügt; eine fehlende oder andere `device_class` erzeugt nur einen Hinweis und lehnt die Zuordnung nicht ab (acceptance-2).
- **Mandanten-Export.** Die gebundenen HA-Entitäts-IDs reisen im Mandanten-Export mit (vollständige Wiederherstellung, R-19); beim Import in eine andere Installation bleibt die Zuordnung ohne Freigabe wirkungslos, statt verloren zu gehen (acceptance-9). Die Angleichung von REQ-056 ist Spec-Nacharbeit dieses Kriteriums.

Lesarten der Planung zu diesen Antworten, vor dem Start des jeweiligen Kriteriums widerrufbar: Eine Entität mit anderer Einheit als Millimeter wird mit 422 abgelehnt (acceptance-2); der morgendliche Lesevorgang liest auch die Tagessumme des laufenden Tages und läuft vor dem Versand der fälligen Pflegeaufgaben (acceptance-8), weil der Wertsatz von Sprint 6 Regen „bis zum morgendlichen Versand“ zusagt.

## Betreiberentscheidungen 2026-12-10 (vierte Runde)

- **Einheit beim Binden (acceptance-2).** Lässt sich die Einheit nicht feststellen, wird mit Hinweis gebunden; eine erkennbar andere Einheit (etwa Zoll) wird mit 422 abgelehnt. Bestandsbindungen werden beim Speichern genauso geprüft. Die Lesart „andere Einheit → 422“ der dritten Runde ist damit bestätigt.
- **Import ohne Freigabe, HA als einzige Quelle (acceptance-9).** Hingenommen: Die Bindung bleibt, der Abruf zählt als fehlgeschlagen, der Standort zeigt „Freigabe fehlt“; gibt ein Plattform-Admin die Entität frei, wirkt die Bindung ohne erneutes Binden.
- **Morgendliche Reihenfolge (acceptance-8, aus F-30).** Der Versand am Morgen wird hinter Regenabruf, Bedarfsberechnung und Verschiebung gekettet, mit einer Zeitgrenze als Sicherheitsnetz; kein Verlass auf Uhrzeit-Abstände. Die Kette selbst ist Kriterium von F-30 (acceptance-9).

## Festlegungen der Planung 2026-12-10 (fünfte Runde)

Der Betreiber hat die mechanische Nacharbeit aus den Konsistenzläufen an die Planung übertragen. Die folgenden Punkte sind **Festlegungen der Planung**, jeweils die engere Lesart, und vor dem Start des jeweiligen Kriteriums widerrufbar:

- **Einheiten (acceptance-2).** Als Millimeter gelten `mm`, `l/m²` und `l/m2` (1 l/m² = 1 mm); jede andere nicht leere Einheit wird abgelehnt. Ob „l/m²“ als Millimeter zählt, hat der Betreiber nicht entschieden; die Festlegung „ja“ ist widerrufbar. Die Einheit wird vor der Freigabe im Light-Modus geprüft.
- **Zweiter Helfer nur mit dem ersten (acceptance-8).**
- **acceptance-8 auf das Lesen begrenzt.** Die Kette aus Lesen, Bedarf, Verschiebung und Versand samt Zeitgrenze gehört allein F-30 (acceptance-9); F-28 ist damit vor F-30 abschließbar.
- **Zählung je Standort (acceptance-9).** „Zählt als fehlgeschlagen“ heißt: Der Standort steht einmal unter den Standorten mit Fehler des Laufs; die Erfolgsregel je Lauf aus F-13 bleibt.
- **„Freigabe fehlt“ auch neben einer öffentlichen Quelle (acceptance-9).** Eine Bedingung für die Anzeige statt zwei.
- **Speichern mit nicht freigegebener Bestandsbindung (acceptance-9).** Eine unverändert übernommene Bindung blockiert das Speichern nicht; neue oder geänderte IDs werden geprüft wie bisher.

## Offene Punkte (Stand 2026-12-10, nach der fünften Runde)

Keine offene Betreiberentscheidung blockiert den Start von F-28. Die Nacharbeit zu acceptance-2, -8 und -9 aus dem vierten Konsistenzlauf ist eingearbeitet (siehe oben). Vor dem jeweiligen Kriterium zu klären, ohne Betreiber:

- **Lokaler Tag ↔ UTC-Tag (acceptance-4).** Erledigt: Datumsgleichheit steht im Kriterium, und der Bedarf nimmt als „heute“ den lokalen Tag des Standorts (acceptance-3, Festlegung vom 2026-12-10 vor dem Start). Entwurfsarbeit bleibt, dass der Adapter den Datensatz heute mit dem UTC-Tag stempelt (`home_assistant_weather_adapter.py:150`, Kommentar `:138-146`, #858) und Frostwarnung und Widget gegen das UTC-Heute filtern.
- **Weitere Spec-Stellen (acceptance-6):** REQ-046 AC-4, §2.2; REQ-005 §4c. Dass die Bindung den Import übersteht, ist am Code gelesen (2026-12-10): `weather_source_configs` steht im Inventar (`tenant_erasure_engine.py:123`), nicht unter den ausgeschlossenen Sammlungen, der Import behandelt jede Sammlung des Archivs gleich (`tenant_import_engine.py:109-116`, `:314-340`) und prüft das Dokument gegen `WeatherSourceConfig` (`tenant_document_check.py:219`); einen Sonderfall für die Wetterquelle gibt es nicht. Der Import-Test in acceptance-9 bleibt der Beweis.
- **Mapping mit Temperatur (acceptance-7).** Für F-28 festgelegt (2026-12-10 vor dem Start, widerruflich): Die Zeile des Widgets zeigt die Temperatur der Prognose, der morgendliche Lesevorgang ändert nur den Niederschlag, und zu Frostwarnung, Saison-Signal und Snapshot sagt F-28 für ein solches Mapping nichts zu. Offen und außerhalb von F-28 bleibt, ob ein gemessener Wert die Frostwarnung auslösen darf: REQ-046 `:387` sagt nein, der Code schließt es nicht aus (`frost_warning_engine.py:139-145`); das braucht den Betreiber oder ein eigenes Issue und sperrt kein Kriterium von F-28.
- **Umfang des Vorhersage-Widgets (acceptance-7).** Das Widget zeigt heute keinen Regen; das Kriterium verlangt eine neue Regenanzeige und die Zusammenführung zweier Datensätze je Tag. Wo zusammengeführt wird (Server oder Client), ist Entwurfsarbeit.
- **Wann der morgendliche Lesevorgang läuft (acceptance-8).** Entschieden in F-30 acceptance-9: Die Kette dort ruft den Schritt auf; ohne Wetterabruf oder Bedarfsberechnung gibt es keine Kette und keinen morgendlichen Lesevorgang. F-28 liefert und prüft nur den Schritt.

## Festlegungen der Planung nach dem fünften Prüflauf (2026-12-10, widerruflich)

- **Datumsgleichheit (acceptance-4).** Der Messwert des lokalen Tages gehört zum Prognose-Datensatz desselben Kalenderdatums; F-31 acceptance-4 vergleicht nach derselben Regel.
- **Mehrere eingeschaltete Prognosequellen (acceptance-3).** Es gilt der Datensatz der Quelle mit der höchsten Priorität.
- **Light-Modus beim Speichern (acceptance-9).** Die unveränderte Bindung gilt als Binden: Einheit, dann Freigabe. Der Probeabruf folgt derselben Reihenfolge (acceptance-2).
- **Später freigegebene Bindung (acceptance-9).** Ohne Millimeter-Einheit schreibt kein Lesen ihren Niederschlag (seit dem 2026-12-10 als Regel für jedes Lesen in acceptance-5; für einen Helfer ohne Einheit ersetzt durch die Betreiberentscheidung 2026-12-10, siehe unten).

## Festlegungen der Planung vor dem Start (2026-12-10, widerruflich)

Nacharbeit aus dem Konsistenzlauf gegen `955e146e9` und aus Warnung 2 der Readiness-Prüfung von Sprint 6, vor dem Start von F-28 in einem Durchgang eingearbeitet. Es sind **Festlegungen der Planung**, jeweils die engere Lesart, nicht vom Betreiber entschieden und vor dem Start des jeweiligen Kriteriums widerrufbar. Sie widersprechen keiner Betreiberentscheidung dieser Datei: Eine Bindung ohne feststellbare Einheit wird weiter mit Hinweis angenommen (vierte Runde); neu ist nur, was das Lesen mit ihrem Wert tut.

- **Einheit bei jedem Lesen (acceptance-5, acceptance-9).** Home Assistant liefert die Einheit mit jedem Wert (`ha_client.py:223`); der Adapter verwirft sie heute (`home_assistant_weather_adapter.py:128-136`). Wetterabruf und morgendlicher Lesevorgang schreiben den Niederschlag eines Helfers nur, wenn die gelieferte Einheit als Millimeter gilt; ohne Einheit oder mit einer anderen wird nichts geschrieben. **Für den Helfer ohne Einheit ersetzt durch die Betreiberentscheidung vom 2026-12-10 (siehe „Betreiberentscheidung 2026-12-10 (Helfer ohne Einheit)“): Er zählt als Millimeter.** Die Regel gilt für jede Bindung gleich (beim Binden geprüft, mit Hinweis angenommen, importiert, später freigegeben, Einheit in Home Assistant nachträglich geändert) und ersetzt den Sonderfall „später freigegebene Bindung“. Der Fall „Einheit beim Lesen nicht feststellbar“ war damit: Wert ohne Einheit → kein Messwert (ersetzt, siehe oben: Wert ohne Einheit → Millimeter). Eine eigene Anzeige dafür verlangt F-28 nicht; der Hinweis beim Speichern (acceptance-2) bleibt der einzige und nennt die Folge. Eine früher am Tag gelesene Tagessumme bleibt mit ihrem Lesezeitpunkt stehen. Der Standort zählt als geschrieben, wenn der Lauf für ihn mindestens einen Datensatz geschrieben hat, sonst weder als geschrieben noch als Fehler; ein Datensatz ohne jeden Wert wird nicht mehr geschrieben (heute schreibt der Adapter immer einen, `home_assistant_weather_adapter.py:147-163`, und der Standort zählt als geschrieben, `weather_tasks.py:243-250`). **Zweite Folge:** Besteht eine Installation nur aus Standorten, deren einzige Quelle ein Regen-Helfer ohne Zahlwert oder mit einer anderen Einheit als Millimeter ist, schreibt kein Standort, und der Lauf gilt nach der Erfolgsregel aus F-13 als fehlgeschlagen (`weather_fetch.py:68-76`). **Folge, die der Betreiber kennen muss (vom Betreiber am 2026-12-10 widerrufen):** Ein Helfer, den Home Assistant ohne `unit_of_measurement` liefert, ist gebunden und liefert nie einen Messwert, bis er in Home Assistant eine Millimeter-Einheit trägt oder diese Festlegung widerrufen ist; welche Einheit die Helfer des Betreibers tragen, ist nicht gemessen.
- **Welches „heute“ (acceptance-3).** Der laufende Tag des Bedarfs ist der lokale Kalendertag des Standorts (`Site.timezone`, `site.py:826`), derselbe wie in acceptance-4. Heute nimmt der Bedarf das UTC-Datum (`irrigation_tasks.py:64`). Das gespeicherte Datum des Bedarfsdatensatzes (`:155`) bleibt in F-28 das UTC-Datum, weil seine Leser damit rechnen (`irrigation_zone_service.py:446-452`, `care_reminder_service.py:170`); ob es auf den lokalen Tag wechselt, gehört zu F-29 und F-30 und in deren Läufe vor dem Start. Ein Messdatensatz ohne Niederschlag lässt den Regen auf die Prognose zurückfallen.
- **Mapping mit Temperatur (acceptance-7, acceptance-8).** (1) Die Zeile des Vorhersage-Widgets zeigt die Temperatur nach der Auswahl aus acceptance-3: aus der Prognose, sobald ein Prognose-Datensatz des Tages vorliegt. Ohne Prognose-Datensatz zeigt sie die des Messdatensatzes oder keine; der Regen der Zeile folgt derselben Auswahl. (2) Der morgendliche Lesevorgang ändert an den Datensätzen nur den Niederschlag und dessen Lesezeitpunkt (die 6-Stunden-Regel hat heute nur `fetched_at` als Zeitbasis, Adapter `:159`); `upsert_daily` ersetzt heute das ganze Dokument (`weather_forecast_repository.py:20-28`). (3) Zu Frostwarnung, Saison-Signal und Umgebungs-Snapshot sagt F-28 für ein solches Mapping nichts zu; die Frostwarnung nimmt heute jeden Datensatz mit Tiefsttemperatur außer `reanalysis` (`frost_warning_engine.py:139-145`), gegen REQ-046 `:387`. Dieser Widerspruch besteht ohne F-28 und ist nicht Teil von F-28.
- **Überholte Sätze** unter „Risks“ und „Offene Punkte“ sind berichtigt (Morgenlauf als eigener Schritt, lokaler Tag, Import-Schreibpfad).

## Betreiberentscheidung 2026-12-10 (Helfer ohne Einheit)

- **Ein Regen-Helfer, für den Home Assistant keine Einheit liefert, zählt als Millimeter** (acceptance-2, acceptance-5, acceptance-9). Ersetzt die Festlegung der Planung „ohne Einheit kein Messwert“ (Abschnitt „Festlegungen der Planung vor dem Start“, Punkt „Einheit bei jedem Lesen“). Ein Helfer mit einer anderen, nicht leeren Einheit bleibt unverändert: 422 beim Binden, beim Lesen wird nichts geschrieben.
- Folge beim Binden: Antwortet Home Assistant und trägt die Entität kein `unit_of_measurement`, wird die Bindung angenommen, und der Hinweis sagt, dass der Wert als Millimeter zählt. Lässt sich die Einheit gar nicht prüfen (kein Home-Assistant-Client, Home Assistant nicht erreichbar, Entität dort unbekannt), wird die Bindung weiter mit Hinweis angenommen; der Hinweis sagt, dass die Einheit nicht geprüft ist und ein späteres Lesen mit einer anderen Einheit nichts schreibt.

## Abschluss 2026-12-10

F-28 ist umgesetzt und als PR #3259 nach `develop` gemergt (`5c54324d9`). `sprint-execute` hat das Feature am 2026-12-10 auf `done` gesetzt; Sprint 6 bleibt `active` (F-36, F-29, F-31 und F-30 sind `ready`).

**Belege zu den Hooks (Lauf am 2026-12-10 auf dem Baum `5c54324d9`).** Backend: 18 Testdateien (die in den Hooks genannten und die angepassten Bestandstests zu Adapter, Resolver, Service und Task-Guard), 288 bestanden, 3 übersprungen. Die drei übersprungenen sind `tests/integration/test_weather_forecast_repository_data_kind.py` (lokal keine ArangoDB); sie laufen in der CI-Lane „Integration tests (ArangoDB)“, die am Kopf von PR #3259 grün war (24 Checks bestanden). Frontend: `WeatherSourceSection.test.tsx`, `WeatherForecastWidget.test.tsx`, `WeatherSourceAddDialog.test.tsx`, `i18n/keyCatalog.test.ts`, 63 bestanden.

Vier Stellen sind beim Abgleich Kriterium gegen Test als Ermessensurteil entschieden und hier festgehalten:

- **acceptance-2, „Dialog der Wetterquelle“.** Die Hinweise des Speicherns erscheinen im Abschnitt „Wetterquelle“ der Standortseite neben dem betroffenen Eintrag (`WeatherSourceSection.tsx`), nicht im Dialog „Quelle hinzufügen“: Gespeichert wird im Abschnitt, der Dialog ist dann schon geschlossen. Der vitest prüft die Anzeige dort.
- **acceptance-4, „die Regel ist dokumentiert (§12a / #858)“.** Die Regel steht in REQ-046 §3.5a („Lokaler Tag“, „Auswahl je Tag“) und im Kommentar am Adapter, der #858 nennt. `spec/style-guides/BACKEND.md` §12a ist unverändert und nennt den lokalen Tag des Standorts nicht. Gelesen ist die Klammer als Verweis auf die UTC-Regel, von der der Messwert abweicht (so die Urfassung des Kriteriums in `1c2970791`), nicht als Ablageort.
- **acceptance-5, „Messdatensatz mit anderen Werten“ zählt als geschrieben.** Die Zählung unterscheidet keine Datensatzarten (`weather_tasks.py:224-231`); die Tests pinnen „mindestens ein Datensatz → geschrieben“ mit einer Prognose und „kein Datensatz → weder noch“. Ein eigener Test für einen Standort, dessen einziger geschriebener Datensatz ein Messdatensatz mit Temperatur ohne Niederschlag ist, fehlt; eine Stichprobe am 2026-12-10 (nicht eingecheckt) ergab dafür `sites_written = 1`, `sites_failed = 0`.
- **acceptance-6, `mkdocs build --strict`.** Kein Check von PR #3259 baut die Doku; der Strict-Build läuft in CI nur beim Release (`release-cd-deliver-docs.yml`). Lokal am 2026-12-10 gegen `5c54324d9` ausgeführt: keine Link- oder Nav-Warnung, nichts zu `weather-sources`; der Lauf endet mit „Aborted with 45 warnings in strict mode“, alle 45 vom git-revision-date-Plugin auf den lokal erzeugten, git-ignorierten Katalogseiten (`docs/*/skills`, `agents`, `tags`) – derselbe Befund wie bei F-5 (`platform-settings-in-admin.md`, acceptance-5).

**Folgearbeit, die zu späteren Features gehört.**

- **F-30:** Wetterabruf und morgendliches Lesen können sich überschneiden. Beide lesen den Bestand und schreiben danach (kein eindeutiger Index), sodass eine Aktualisierung verloren gehen oder ein zweites `observed`-Dokument für denselben Tag entstehen kann. Das ist mit der Kette aus F-30 zu lösen, die das Lesen erstmals aufruft.
- **F-30:** Mit der Kette entfallen der Hinweis „Noch nicht implementiert“ in `docs/{de,en}/user-guide/weather-sources.md` und der Eintrag für `read_measured_rain` in `_NOT_STARTED_BY_THE_APP` (`tests/unit/guards/test_every_task_is_scheduled_or_dispatched.py`).
- **F-29:** Welcher Tag den Bedarfsdatensatz schlüsselt (F-28 wählt nach dem lokalen Tag und speichert unter dem UTC-Datum).
- **F-29:** Herkunft des gemessenen Regens im Bedarfsdatensatz; `weather_source` nennt dort die Prognosequelle.
- **F-29:** Ein Standort, dessen einzige Quelle Home Assistant ist, rechnet mit 0 mm, sobald der Messwert älter als 6 Stunden ist.
- **REQ-005 §4c** sagt weiter, eine nicht freigegebene Bestandsentität blockiere das Speichern der Wetterquelle, und kennt das morgendliche Lesen nicht (Spec-Nacharbeit außerhalb der Kriterien von F-28).
- **Issue #3258:** Frostwarnung aus einer gemessenen Temperatur. Dazu gehört, dass der Stempel mit dem lokalen Tag den Messwert westlich von UTC zwischen UTC- und lokaler Mitternacht vor den Frost-Lesern verbirgt.
