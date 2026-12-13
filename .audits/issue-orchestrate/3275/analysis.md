# Issue orchestration — #3275 pre-analysis

- Issue: nolte/kamerplanter#3275 — "Decide whether the season signal's live tier may read a measured Home Assistant temperature (season_signal_resolver._try_live)"
- Author: nolte (repo owner, trusted). Labels: bug, spec, backend. Comments: none.
- Mode: lane (backlog partition 2026-12-13). Worktree: /home/nolte/repos/.worktrees/kamerplanter/3275-season-signal-forecast, branch fix/3275-season-signal-forecast, base f633ecbda (origin/develop).
- Requirements gate: no project/requirements artefact; explicit operator override = partition gate decision Q1 (2026-12-13) "Nur Prognosen".

## Classification
- Primary: bug. Secondary: spec-change.
- Rationale: REQ-047 §2.1/§3.1 define `forecast_first_frost_date` as the next *forecast* frost date, yet `_try_live` fills it (and reason `frostForecast`) from a measured HA reading or a reanalysis record — a false statement to the user under any reading. REQ-047 tier 1 currently also admits "Außen-Sensorik" (§1 table l.49, §3.1 l.207-208/226-229, §3.2 l.257); Q1 narrows that, so the spec changes too.

## Established facts
- E1 `src/backend/app/domain/services/season_signal_resolver.py:113-115` reads `find_by_site` and filters only on `temp_min_c` and the date window (re-verified at f633ecbda).
- E2 Reproduced by run: a record built by `HomeAssistantWeatherAdapter.fetch_daily` in `sensor_mapping` mode (`observed`, `is_current_conditions=True`, -4 °C) → `SeasonSignal(tier=live, forecast_first_frost_date=today, reason=pages.season.trigger.frostForecast)`; a `data_kind="reanalysis"` record (source nasa-power) → same.
- E3 Frost engine predicate: `src/backend/app/domain/engines/frost_warning_engine.py:160-176` `_is_daily_forecast` = `data_kind == "forecast" and not is_current_conditions` (allow-list), used at l.140 (#3258, 3b8606bd3).
- E4 nasa-power is a selectable keyless public source (`weather_source_resolver.py:86`) and every resolved record is upserted into `weather_forecasts` (`tasks/weather_tasks.py:227`) — reanalysis records can be in the store.
- E5 i18n `pages.season.trigger.liveTemp` = "Nach gemessener Außentemperatur" / "Based on measured outdoor temperature" (`src/frontend/src/i18n/locales/{de,en}/pages.json:1330`) — becomes wrong once the tier reads forecasts only.
- E6 Baseline: tests/unit/domain/services/test_season_signal_resolver.py + test_measured_rain_readers.py — 24 passed.

## Scope
- In: resolver live-tier predicate; single owner for the forecast predicate; caller-level regression test; class guard; i18n text of `liveTemp`; REQ-047 v1.7 (+ REQ-046 cross-ref); user docs DE/EN + changelog.
- Out: irrigation/F-28 selection rule (`measured_rain_engine.py:184/222`); renaming the `liveTemp` key; migrating already-advanced SeasonStates.

## Class sweep
Predicate (run): `cd src/backend && grep -rnE "(weather|forecast)\w*\.find_by_site\(" app | grep -v "^app/migrations"` → 6 hits.

| Reader | Verdict |
|---|---|
| domain/services/season_signal_resolver.py:113 | defect (this issue) |
| domain/services/frost_forecast.py:44 | covered (→ evaluate_forecast_frost_warning → _is_daily_forecast) |
| tasks/frost_forecast_tasks.py:88 | covered (→ site_frost_verdict) |
| domain/services/environment_snapshot_service.py:488 | decided: reads current conditions on purpose |
| domain/services/sensor_service.py:549 | decided: widget rows carry data_kind provenance |
| tasks/irrigation_tasks.py:208 | different contract (F-28); reanalysis counts as base for ET0 — low, note only |

Raw AQL reads of `WEATHER_FORECASTS` outside the repository: none.

## Work packages

| ID | Problem | Acceptance criterion | Files | Specialist | Depends |
|---|---|---|---|---|---|
| WP-1 | REQ-047 admits measured readings in tier 1 | REQ-047 v1.7: tier-1 row, "Nur Vorhersagen" paragraph, §3.1 docstrings, §3.2 comment, AC-30, history row; REQ-046 §3.5a cross-ref | spec/req/REQ-047_Saison-Ueberwinterungs-Automatik.md, spec/req/REQ-046*.md | skill nolte-shared:spec | — |
| WP-2 | `_try_live` ignores record kind; predicate has no single owner | `WeatherForecast.is_daily_forecast` property; frost engine + resolver use it; test via `SeasonStateService.evaluate_site` with an adapter-built sensor-mapping record and a reanalysis record → tier 2/3, never live/frostForecast; beside a forecast → same signal as without; existing frost + resolver tests green | app/domain/models/weather.py, app/domain/engines/frost_warning_engine.py, app/domain/services/season_signal_resolver.py, tests | project agent fullstack-developer | WP-1 |
| WP-3 | class has no guard | `tests/unit/guards/test_weather_record_readers_decide_the_kind.py`: derived population (functions calling `.find_by_site(` on a weather/forecast receiver), pass = names `is_daily_forecast`, calls a known delegate, or on DECIDED with reason; stale DECIDED fails; only the repository reads `WEATHER_FORECASTS` in AQL; falsification with the WP-2 fix reverted is red | tests/unit/guards/… | fullstack-developer | WP-2 |
| WP-4 | `liveTemp` text claims a measurement | DE "Nach vorhergesagter Tiefsttemperatur", EN "Based on the forecast minimum temperature"; key unchanged | src/frontend/src/i18n/locales/{de,en}/pages.json | fullstack-developer | WP-2 |
| WP-5 | docs don't say a sensor mapping doesn't drive the live tier | season-automation.md DE/EN (tier table note, FAQ), changelog unreleased DE/EN | docs/{de,en}/user-guide/season-automation.md, docs/{de,en}/changelog/unreleased.md | project agent mkdocs-documentation | WP-1 |

Verify: quality-gate (fast) + independent diff review (nolte-engineering:python-code-reviewer), findings with head SHA below.

## Route
Direct implementation — one outcome, one PR strand, no roadmap item.

## Class guard (closing condition)
WP-3. Shared predicate (WP-2) removes the copy; the guard refuses a new stored-weather reader that has not decided the record kind.

## Risks
- SeasonStates already advanced by a measurement do not revert (backward-transition ban within season_year); no migration planned.
- Sites whose only weather source is an HA sensor mapping drop from tier `live` to 2/3 on the next evaluation — intended per Q1; docs must say so.

## Open questions
- Q2 predicate owner: recommend model property `WeatherForecast.is_daily_forecast`.
- Q3 keep i18n key `liveTemp`, change text only: recommend yes.
- Q4 irrigation reanalysis-as-base: recommend note in PR `## Class sweep`, no issue (low).
- Q5 no migration of advanced SeasonStates: recommend yes, note in Risk / rollout.
- Q6 REQ-046 §3.5a cross-reference: recommend yes.

## Findings
(filled at verify: reviewer, head SHA, finding, triage)

## Dispatch log
