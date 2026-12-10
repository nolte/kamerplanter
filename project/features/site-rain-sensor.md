---
id: F-28
title: Gemessener Regen neben der Prognose
status: ready
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: null
verifies_sprint_value: null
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
Tageswert und summiert nicht selbst. Home Assistant ist die einzige
Regenquelle. Der Gießbedarf wählt je Tag eindeutig: den Regen aus der Messung,
Temperatur, Feuchte und Wind aus der Prognose. Die Rollen bleiben wie heute:
Die Leitung setzt die Wetterquelle des Standorts, das Auflisten von
HA-Entitäten braucht die Admin-Zuständigkeit `technical`.

## Acceptance criteria

- [ ] **acceptance-1** Ist an einem wetterrelevanten Standort (Outdoor, Gewächshaus, Balkon) eine HA-Niederschlags-Entität gebunden und eine öffentliche Prognosequelle aktiv, liegen für einen Tag beide Datensätze vor (`observed` und `forecast`). Der Messwert ist die Tagessumme, die die Entität liefert; ein späterer Abruf desselben Tages ersetzt den früheren. Kamerplanter summiert nicht selbst.
- [ ] **acceptance-2** Das Binden folgt den bestehenden Regeln: nur Leitung (REQ-049 §2.10), nur freigegebene Entitäten (sonst 422; im Light-Modus wird die Entität beim Binden freigegeben, REQ-005 §4c), nur `device_class: precipitation` (sonst 422). Die Entitäts-ID erscheint in keinem Log, auch nicht in den Warnungen des Wetter-Adapters, die sie heute nennen.
- [ ] **acceptance-3** Für einen Tag mit `observed`- und `forecast`-Datensatz nimmt der Gießbedarf den Niederschlag aus dem Messwert und Temperatur, Feuchte und Wind aus der Prognose. Für den laufenden Tag gilt der Messwert nur, wenn er höchstens 6 Stunden alt ist, sonst die Prognose. Ein Standort, dessen Messwert keine Temperatur trägt, verliert seinen Bedarf dadurch nicht; Datensätze einer nicht mehr aktiven Quelle werden nicht gewählt.
- [ ] **acceptance-4** Der Messwert zählt für den lokalen Tag des Standorts (`Site.timezone`). Wie dieser Tag den UTC-Tagen der Prognose zugeordnet wird, ist festgelegt und dokumentiert (§12a / #858).
- [ ] **acceptance-5** Ist HA nicht erreichbar oder liefert die Entität keinen Zahlwert, wird kein Messwert geschrieben; die Prognose wird unverändert geholt. Der Plan-Export lässt die Entitäts-ID weiterhin weg.
- [ ] **acceptance-6** REQ-046 beschreibt den Messwert neben der Prognose (§3.5 „die erste erfolgreiche Quelle gewinnt“ ist angepasst) und Home Assistant als einzige Regenquelle; die Nutzerdoku zu den Wetterquellen (DE + EN) beschreibt den Regenmesser neben der Prognose und was der Tagessummen-Helfer in Home Assistant liefern muss (Millimeter, Rücksetzen um die lokale Mitternacht).
- [ ] **acceptance-7** Die übrigen Leser der Wetterdaten zeigen je Tag weiter genau einen Wert je Größe: Das Vorhersage-Widget zeigt eine Zeile je Tag (den Regen mit seiner Herkunft), und Frostwarnung, Saison-Signal und Umgebungs-Snapshot liefern mit einem zusätzlichen `observed`-Datensatz, der nur Regen trägt, dasselbe Ergebnis wie ohne ihn.

## Test hooks

- **acceptance-1** — repository/integration test: observed + forecast per (site, day), same-day overwrite, all three weather-relevant site types; no summing code path — pending
- **acceptance-2** — API tests: non-lead 403, ungranted 422, light-mode admit, wrong device_class 422; log capture: no entity id in any record of the weather adapter (`home_assistant_weather_adapter.py`) — pending
- **acceptance-3** — unit tests of the day selection per field (fresh observed, stale observed, forecast only, rain-only observed record beside a forecast, record of an inactive source) — pending
- **acceptance-4** — unit test around local midnight vs. UTC for a site with a non-UTC `timezone` — pending
- **acceptance-5** — unit test: HA error / non-numeric state → no observed record, forecast still written; plan-export test — pending
- **acceptance-6** — spec diff review + `mkdocs build --strict` — pending
- **acceptance-7** — service/unit tests of the four readers with a rain-only observed record + forecast on one day; vitest on `WeatherForecastWidget` — pending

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

## Risks

- Die Tagessumme ist ein Helfer, den der Betreiber in Home Assistant baut; liefert er etwas anderes als eine um die lokale Mitternacht zurückgesetzte Summe in Millimetern, rechnet die Bilanz falsch, ohne dass Kamerplanter es erkennt.
- Kamerplanter liest die Entität nur beim Wetterabruf (Intervall mindestens 6 Stunden). Der letzte Abruf eines Tages liegt vor Mitternacht; Regen danach bis zum Rücksetzen fehlt im Wert des abgeschlossenen Tages (siehe „Offene Punkte“).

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

## Offene Punkte (Stand 2026-12-10)

Keine offene Betreiberentscheidung blockiert den Start von F-28. Vor dem jeweiligen Kriterium zu klären:

- **`device_class` des Helfers (acceptance-2).** Das Kriterium verlangt `precipitation`. Ob der Helfer des Betreibers diese Klasse trägt, ist nicht gemessen; der Wetterpfad prüft `device_class` heute nicht.
- **Regen nach dem letzten Abruf des Tages (Risiko).** Mit einem Abruf alle 6 Stunden und einem Helfer, der um Mitternacht zurücksetzt, fehlt dem abgeschlossenen Tag der Regen zwischen letztem Abruf und Mitternacht. Wege: ein zweiter Helfer „Regen gestern“, den Kamerplanter zusätzlich liest; ein eigener Abruf kurz vor der lokalen Mitternacht; oder die Lücke hinnehmen. Nicht entschieden.
- **Mapping mit Temperatur (acceptance-7), neu aus dem zweiten Lauf vom 2026-12-10.** acceptance-7 prüft nur einen Messdatensatz, der allein Regen trägt. Trägt das Mapping auch Temperatur, ist offen, welche Temperatur die eine Zeile des Vorhersage-Widgets zeigt und ob der Messwert die Frostwarnung auslösen darf; REQ-046 `:387` sagt nein, der Code schließt es nicht aus. Vor acceptance-7 zu entscheiden: REQ-046 `:387` über acceptance-6 nachziehen oder den Code an die Spec angleichen.
- **Umfang des Vorhersage-Widgets (acceptance-7).** Das Widget zeigt heute keinen Regen; das Kriterium verlangt eine neue Regenanzeige und die Zusammenführung zweier Datensätze je Tag. Wo zusammengeführt wird (Server oder Client), ist Entwurfsarbeit.
- **Entitäts-ID im Mandanten-Export.** Der Mandanten-Export trägt die HA-Entitäts-IDs des `sensor_mapping` heute mit (`tenant_export_engine.py:430`). acceptance-5 nennt deshalb nur noch den Plan-Export. Ob der Mandanten-Export sie weglassen soll, berührt die vollständige Wiederherstellung aus R-19 und ist nicht entschieden.
