---
id: F-29
title: Bodenwasser-Bilanz im Gießbedarf
status: done
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: 2026-12-11
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-28
    resolution: proceed
    evidence: site-rain-sensor.md acceptance-3 (6-h-Regel) und acceptance-8 ('Regen gestern' ersetzt den observed-Datensatz des Vortags) gegen acceptance-3, -4, -5 hier. F-29 baut nichts davon neu.
    rationale: 'Lieferbeziehung: F-28 schreibt und wählt die Werte, F-29 liest sie für Bilanz, Rückfall und die Neuberechnung des Vortags-Endstands. Die Regel wird einmal gebaut, in F-28.'
  - kind: overlap
    target: F-36
    resolution: proceed
    evidence: species-kc-plant-type-stage.md acceptance-6 und acceptance-7 hier pinnen 'heute' an derselben Naht (irrigation_tasks.py:138-149); acceptance-8 dort trägt dasselbe Ortsmerkmal.
    rationale: 'Kein Kriterium gleicht dem anderen: F-36 bestimmt Kc, kc_source und Vermerke, F-29 Speicher, Stufe, Grund und angerechneten Regen. Gemeinsam sind der Regressions-Pin und das Ortsmerkmal Gefäß/Zelt, das F-36 zuerst baut.'
  - kind: drift
    target: project/features/soil-water-balance.md (acceptance-5)
    resolution: revisit-after Edit acceptance-5 und Hook (Auslöser der Neuberechnung des Vortags-Endstands)
    evidence: acceptance-5 bindet die Neuberechnung an 'die erste Berechnung eines Tages'. Der Wetterabruf tickt stündlich (tasks/__init__.py:738-740) und reiht die Bedarfsberechnung ein (weather_tasks.py:150-154); läuft eine Berechnung zwischen Tageswechsel und Morgen-Kette, rechnet die Berechnung nach dem Lesen von 'Regen gestern' den Endstand nicht mehr neu.
  - kind: drift
    target: project/features/soil-water-balance.md (acceptance-12)
    resolution: revisit-after Edit acceptance-12 und Hook (Rechenschritt im Rückfall; welcher Speicherstand am Datensatz steht)
    evidence: Der aufrufbare Rechenschritt ist nur für Orte mit Speicher zugesagt; F-30 acceptance-3 verlangt dieselben zwei Tage auch im Rückfall. F-29 sagt nicht, welcher Speicherstand (Anfang, Ende) am Tagesdatensatz steht und ob der neu gerechnete Endstand des Vortags dort festgehalten wird.
  - kind: drift
    target: project/features/water-balance-widget.md (acceptance-2)
    resolution: proceed
    evidence: 'acceptance-4 ist in sich gelöst (ohne Messwert des Vortags kein Eintrag für den Vortag). Rest außerhalb von F-29: F-31 acceptance-2 nennt weiter ''die beiden Regenmengen'' ohne den Fall mit einem Eintrag.'
  - kind: prior-art
    target: src/backend/app/domain/models/planting_run.py:124
    resolution: proceed
    evidence: 'location_key ist ''str | None'': höchstens ein Ort. get_runs_at_site filtert Runs ohne Ort aus (planting_run_repository.py:381-384); jeder Run, den die Berechnung erreicht, hat genau einen Ort.'
  - kind: prior-art
    target: src/backend/app/tasks/irrigation_tasks.py:146
    resolution: proceed
    evidence: 'Unverändert: ein Regenwert je Lauf (:146), water_holding_capacity_mm=None (:147), demand_date=today (:155), UTC-Heute (:64), kc_source am Datensatz (:162).'
---

## Description

Der Gießbedarf ist heute eine Tagesbilanz ohne Gedächtnis: ETc des Tages
minus vorhergesagter Niederschlag, pauschal um eine Faustregel gekürzt
(`irrigation_tasks.py:143-149`). Regen von gestern zählt heute nicht mehr.

Nach dieser Änderung führt Kamerplanter je Run eine mehrtägige
Bodenwasser-Bilanz nach FAO-56: Niederschlag und bestätigtes Gießen füllen den
Wurzelraum-Speicher bis zu seiner Kapazität, der Überschuss geht verloren, ETc
zehrt ihn auf. Bedarf entsteht erst, wenn der Speicher um einen festen Anteil
seiner Kapazität geleert ist. Für den laufenden Tag gilt ein höchstens
6 Stunden alter Messwert (F-28), für abgeschlossene Tage der letzte Messwert
des Tages, sonst jeweils die Prognose; die Bilanz rechnet über den
Prognosehorizont voraus. Unter Glas oder Dach zählt Regen nicht. Die
Speicherfähigkeit kommt bei Hochbeeten aus Substrat und Volumen, bei Beeten
aus der Bodenart (bestätigte Tabelle des Reviews), sonst aus einem
Standardwert des Standorts; fehlt
alles, rechnet Kamerplanter wie heute mit der Tagesbilanz und der Faustregel,
ergänzt um den gemessenen Regen des abgeschlossenen Vortags und des laufenden
Tages. Auf dieselbe
Tagesbilanz fallen Kübel, Töpfe und Zelte zurück und ebenso erdlose Kultur:
Für sie führt Kamerplanter keinen Speicher. Modell und Parameter sind
agrarbiologisch geprüft
(`spec/analysis/agrobiology-soil-water-balance-review-3002.md`) und vom
Betreiber am 2026-12-10 bestätigt. Der Kulturkoeffizient, mit dem die Bilanz
ETc rechnet, kommt aus F-36 (Pflanzentyp und Saisonstufe); F-29 setzt F-36
voraus.

## Acceptance criteria

- [x] **acceptance-1** Das Bilanzmodell und seine Parameter sind von `agrobiology-requirements-reviewer` geprüft, vom Betreiber bestätigt und in REQ-037 §3.1/§3.3 beschrieben, bevor Code entsteht. Ein Wert innerhalb der Spannen dreier unabhängiger Quellen gilt als belegt und ist als „aus Spannen“ gekennzeichnet. Die Faustregel bleibt dort nur als Rückfall ohne Kapazität; die Regel für den effektiven Niederschlag bei gemessenem Regen ist dabei geprüft und beschrieben, und das Akzeptanzkriterium zur Deckelung (§7) ist neu gefasst.
- [x] **acceptance-2** Regen über die Speicherkapazität hinaus senkt den Bedarf späterer Tage nicht; Regen darunter senkt ihn, bis ETc ihn aufgezehrt hat.
- [x] **acceptance-3** Für den laufenden Tag rechnet die Bilanz mit einem Messwert, der höchstens 6 Stunden alt ist, für abgeschlossene Tage mit dem letzten Messwert des Tages, sonst mit der Prognose; der Bedarfsdatensatz trägt die Herkunft je Tag.
- [x] **acceptance-4** Die Kapazität folgt der Kette Substrat × Volumen (nur Hochbeete; REQ-037 §3.3) → Bodenart des Beets nach der bestätigten Tabelle des Reviews (§7 Nr. 3: `sand` 5, `loamy_sand` 8, `sandy_loam` 12, `loam` 16, `silt_loam` 17, `clay` 13 mm je dm; `clay_loam` und `unknown` haben keinen Wert und fallen auf die nächste Stufe) → Standardwert des Standorts → Rückfall auf die Tagesbilanz mit Faustregel und gemessenem Regen. Im Rückfall zählen der Regen des abgeschlossenen Vortags und der Regen des laufenden Tages zusammen, jeder Tag nach der Regel aus acceptance-3: für den Vortag der gemessene Wert („Regen gestern“ oder der zuletzt gelesene Stand, F-28 acceptance-8), für den laufenden Tag der Messwert, wenn er höchstens 6 Stunden alt ist, auch wenn die Prognose mehr Regen nennt, sonst die Prognose des laufenden Tages. Ein vorhergesagter Wert für den Vortag zählt im Rückfall nicht: Ohne Messwert des Vortags zählt nur der laufende Tag, und der Datensatz trägt für den Vortag keinen Eintrag. Die Faustregel für den effektiven Niederschlag wirkt auf die Summe beider Tage (3 mm + 3 mm zählen als 4,8 mm). Der heutige Bedarfsdatensatz trägt beide Mengen getrennt, je mit Tag, Herkunft (gemessen oder vorhergesagt) und ob sie angerechnet wurde. Der Bedarfsdatensatz nennt die verwendete Stufe und im Rückfall genau einen Grund, den ersten zutreffenden aus Gefäß, erdlose Kultur, keine Kapazität. Kübel, Töpfe und Zelte stehen immer im Rückfall und führen keinen Speicher, auch wenn Substrat und Volumen bekannt sind (Review §3 und §7, letzte Zeile); REQ-053 GP-FR-113 ist für die Stufe Substrat × Volumen auf Hochbeete eingeschränkt. Außer dieser Tabelle liefert Kamerplanter keinen eingebauten Kapazitätswert; der Standardwert des Standorts hat keine Vorgabe. Jeder Tabellenwert trägt seine Quelle („aus Spannen“, acceptance-1; REQ-053 E-10).
- [x] **acceptance-5** Mehrere Neuberechnungen am selben Tag (F-13) starten vom Endstand des Vortags und zehren den Speicher nicht mehrfach auf. Die erste Berechnung eines Tages rechnet den Endstand des Vortags nach der Regel für abgeschlossene Tage (acceptance-3) neu, bevor der laufende Tag darauf aufsetzt; dass der morgendliche Lesevorgang den gemessenen Regen des Vortags ersetzt hat (F-28 acceptance-8), ist ein Fall davon, dass die letzte Berechnung des Vortags noch die Prognose nahm, obwohl inzwischen ein Messwert vorliegt, ein zweiter.
- [x] **acceptance-6** In die Bilanz gehen gemessener Niederschlag und bestätigtes Gießen ein: Eine Gießbestätigung mit Menge füllt den Speicher um diese Menge, eine ohne Menge füllt ihn vollständig. Ein `rainfall`-Pflegeereignis ohne Menge zählt nicht (REQ-053 §32.6 Pkt. 11 und GP-FR-113 sind angeglichen).
- [x] **acceptance-7** Ein Freiland-Standort ohne Messwert und ohne Kapazität liefert denselben Bedarf wie heute (Regressionstest mit festen Zahlen). Zonenstatus und ET-Gießmenge folgen dem neuen Bedarf: Für je ein durchgerechnetes Beispiel mit Bedarf und ohne Bedarf stehen die erwarteten Werte im Test.
- [x] **acceptance-8** Die Leitung kann den Standardwert der Speicherkapazität am Standort setzen und löschen.
- [x] **acceptance-9** Bedarf entsteht erst, wenn der Speicher um den Anteil seiner Kapazität geleert ist, den das Review nennt (0,40 × Kapazität, Review §7 Nr. 4); darunter zeigt der Bedarfsdatensatz keinen Bedarf.
- [x] **acceptance-10** Unter Glas oder Dach zählt Regen nicht, weder gemessener noch vorhergesagter, weder im Speicher noch im Rückfall auf die Tagesbilanz: Die Vorgabe richtet sich nach dem Standorttyp (Freiland zählt; Gewächshaus und Balkon zählen nicht, Review §7 Nr. 9), und die Leitung kann sie je Ort überschreiben, etwa für ein Frühbeet im Freiland oder einen offenen Balkon. Der Bedarfsdatensatz trägt je Tag die gemessene oder vorhergesagte Regenmenge und ob sie angerechnet wurde.
- [x] **acceptance-11** Für erdlose Kultur führt Kamerplanter keinen Speicher. Ausgeschlossen ist ein Ort, wenn eines gilt (Liste des Reviews, §2 Nr. 10): das Bewässerungssystem ist `hydro`, `nft`, `ebb_flow` oder `mist`; das Kulturmedium ist `mineral_substrate`; das Substrat ist `clay_pebbles`, `rockwool_slab`, `rockwool_plug`, `perlite`, `vermiculite`, `pon_mineral`, `hydro_solution` oder `none`; oder es ist `orchid_bark` oder `sphagnum`. `coco` ist nicht ausgeschlossen und zählt wie `soil`, `living_soil` und `peat`. Ein ausgeschlossener Ort fällt auf die Tagesbilanz zurück (wie die letzte Stufe aus acceptance-4); der Bedarfsdatensatz nennt den Grund.
- [x] **acceptance-12** Für Orte mit Speicher rechnet die Bilanz über den Prognosehorizont voraus (REQ-037 §3.3, drei Tage) und hält je Folgetag ET₀, ETc, Niederschlag mit Herkunft, Speicherstand und Netto-Bedarf (mm und Liter) sowie Methode und Qualität der Berechnung fest; auch der heutige Datensatz trägt den Speicherstand. Die Folgetage rechnen mit dem Kc des laufenden Tages (F-36). Daraus ergibt sich der erste Tag mit Bedarf, oder dass im Horizont keiner liegt. Der Rechenschritt ist ab einem vorgegebenen Speicherstand mit vorgegebenen Regenmengen für Vortag, laufenden Tag und Folgetage aufrufbar; F-30 (acceptance-3, -4) rechnet so ohne vorhergesagten Regen. Orte im Rückfall (acceptance-4, acceptance-11) bekommen keine Folgetage: Ihr Bedarf entsteht wie heute je Tag neu.

## Test hooks

- **acceptance-1** — spec diff of REQ-037 + recorded agrobiology review (`spec/analysis/agrobiology-soil-water-balance-review-3002.md`, §7) + the operator's recorded confirmation of the parameters — passing (2026-12-11, PR #3267: read, not run: REQ-037 v1.6 §2.2/§3.1/§3.3/§7 and REQ-053 v1.64 in the tree of `cc3b0d586`; the spec commit `fe8ae57ba` precedes the first code commit `434d87220` on the branch of PR #3267; review §7 and the operator confirmations recorded in this file)
- **acceptance-2** — calculator unit tests over a multi-day series (fill, overflow, depletion) — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestMultiDaySeries` (overflow, rain below the capacity, depletion to zero, day chaining))
- **acceptance-3** — unit tests: current-day fresh/stale, completed day last value, forecast only; provenance on the record — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestRainOfADay`; on the record: `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestProvenance`)
- **acceptance-4** — unit tests per capacity tier (raised bed with substrate × volume; each soil texture of the confirmed table, `clay_loam` falling through; site default; fallback); fallback rain input with written-out numbers: rain only in "rain yesterday" covers today's demand, yesterday's and today's measured rain add up, fresh measurement 0 mm beside a 10 mm forecast → 0 mm counts, yesterday measured and today's measurement missing or older than 6 h → yesterday's measured rain plus today's forecast, no measurement at all → today's forecast only (a forecast for yesterday never counts, and the record carries no entry for yesterday), the effective-rain rule on the sum (3 mm + 3 mm → 4.8 mm; `evapotranspiration_calculator.py:262-265`), both amounts on today's record with day, provenance and the "credited" flag; `unknown` falls through like `clay_loam`; exactly one fallback reason in the order container, soilless, no capacity; containers, pots and tents land in the fallback although substrate and volume are known; the tier and, in the fallback, the reason on the demand record; each table value carries its source (E-10); spec diff of REQ-053 GP-FR-113 (restricted to raised beds) — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestCapacityChain`, `::TestFallbackRain`; `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestChainAtTaskLevel`; spec diff of REQ-053 GP-FR-113 read, not run)
- **acceptance-5** — unit test: two recomputations on one day give the same result; the first computation of a day recomputes yesterday's end level by the rule for completed days and today starts from it — cases: the morning read replaced yesterday's measured rain; yesterday's last computation used the forecast although a measurement exists now — passing (2026-12-11, PR #3267: `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestPreviousDayAndIdempotency` (same records on two computations; morning read replaced the rain; forecast replaced by a measurement))
- **acceptance-6** — unit tests: watering confirmation with a volume, without a volume (store full), quantity-less rainfall event ignored; spec diff of REQ-053 — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestWatering`; `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestWatering` (with volume, without volume, `rainfall` with and without quantity ignored); spec diff of REQ-053 read, not run)
- **acceptance-7** — regression test pinning today's single-day result; zone-status and watering-volume tests with written-out expected values for one case with and one without demand — passing (2026-12-11, PR #3267: `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestFallbackRegression`; `src/backend/tests/unit/domain/services/test_soil_water_balance_consumers.py::TestZoneStatus`, `::TestEtWateringVolume` (with and without demand); the real reader path in `src/backend/tests/integration/test_irrigation_demand_lookahead_reads.py`)
- **acceptance-8** — API test (lead only) + vitest on the site form — passing (2026-12-11, PR #3267: `src/backend/tests/api/test_soil_water_balance_settings_api.py::TestSiteDefault`; `src/frontend/src/test/pages/SiteSoilWaterCapacity.test.tsx`)
- **acceptance-9** — calculator unit tests at, just below and just above the threshold — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestThreshold`)
- **acceptance-10** — unit tests per site type (measured and forecast rain) and with a per-location override; the rain amount and the "credited" flag per day on the demand record; API test of the override (lead only) — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestRainExposure`; `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestRainExposure`; `src/backend/tests/api/test_soil_water_balance_settings_api.py::TestRainOverride`; `src/backend/tests/unit/domain/services/test_garden_resource_service.py::TestTheRainOverride`)
- **acceptance-11** — task-level tests: no store for each excluded irrigation system, growing-medium kind and substrate type of the written-out list; the excluded location gets the daily balance, the reason on the demand record; `coco` is balanced like `soil` — passing (2026-12-11, PR #3267: `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestSoillessAtTaskLevel`; `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestSoilless`)
- **acceptance-12** — unit tests of the look-ahead (ET₀, ETc, rain with provenance, store level, net demand in mm and litres, method and quality per following day; today's record carries the store level; following days use today's Kc; first day with demand; no demand day within the horizon; the step called with a given start level and given rain amounts for yesterday, today and the following days); task-level test: a location in the fallback gets today's record only — passing (2026-12-11, PR #3267: `src/backend/tests/unit/domain/engines/test_soil_water_balance_engine.py::TestCallableStep`; `src/backend/tests/unit/tasks/test_irrigation_tasks_soil_water_balance.py::TestLookAhead`)

## Consistency notes

**Wrong section reference (proceed).** Established: REQ-037 §7 is the
acceptance criteria; formula and FAO rule are §3.1 (`:296-311`) and §3.3
(`:335-381`). The requirement artifact (R9) and `irrigation_tasks.py:1` carried
the same misreference.

**Capacity semantics and chain (proceed, D6).** Established: today
`water_holding_capacity_mm` caps a single application (`:270-271`, REQ-037
AC `:483`); the bucket redefines it, so the AC is rewritten in the same change.
REQ-037 §3.3 and REQ-053 GP-FR-113 already source capacity from substrate ×
volume for containers — that tier leads the chain. E-10 forbids a built-in
default; the lead-set site value is allowed.

**Freshness (proceed, D2).** The reviewer showed that a per-day 6-h rule would
drop yesterday's measured total the next morning; the operator decided that
completed days use the day's last value and the 6-h rule applies to the
current day only.

**Overlap with F-13 (proceed).** F-13 recomputes after every fetch; the demand
is upserted per (site, run, day). The bucket must be a function of yesterday's
end state plus today's inputs, so repeated runs are idempotent (acceptance-5).

**Downstream consumers (proceed).** Zone status (`irrigation_zone_service.py:451`)
and the ET watering volume (`watering_service.py:468-475`) read the demand;
acceptance-7 pins them.

### Re-run 2026-11-27

Re-run by `feature-consistency-reviewer@unknown` against develop `cc8531492`; same run, triggers and caveats as recorded in `site-rain-sensor.md` (no test run; resolutions are proposals; line references into this file are those of `cc8531492`). The frontmatter holds the seven findings of this run; the ten findings of 2026-11-17 (`feature-consistency-reviewer@5d01b6c4`) are listed with their fate. The report's verdict: **blocked** on the agrobiology review plus operator confirmation, see the German section below.

**Findings of 2026-11-17 — fate.**

1. `REQ-037:465` (drift, proceed) — moved: §7 `:466`, §3.1 `:218` (formula `:297-312`), §3.3 `:336-387`. `irrigation_tasks.py:1` still carries "REQ-037 §7". Still true.
2. `REQ-037:483` (drift, proceed) — moved to `:483-486` (scenario 4). Still true.
3. `REQ-037:362`, `REQ-053:1012` (drift, proceed) — moved to `REQ-037:363` and `REQ-053:1036`. Still true.
4. `REQ-053:2372` (drift, proceed) — moved to `:2398` (located by match only, not read in full).
5. `project/requirements/measured-rain-soil-water-balance.md:51` (drift, proceed) — still true.
6. `irrigation_zone_service.py:451`, `watering_service.py:468-475` (drift, proceed) — still true (`:451-454`; `:468-477`).
7. Calculator `:238`, `irrigation_tasks.py:146` (prior-art, proceed) — calculator unchanged (`:238`, cap `:270-271`, rule of thumb `:38-41`); the task moved to `:147`. The description of this file names `:145`; the calculation is now at `:143-149`.
8. `site.py:290` (prior-art, proceed) — still true (`:290-291`).
9. `irrigation_demand.py:26` (prior-art, proceed) — still true.
10. Overlap F-13, `irrigation_tasks.py:150-170` (proceed) — moved to `:151-171`. Still true; REQ-037 v1.3 (`:20`, `:387`) now names up to five runs per day.

The block of 2026-11-17 as it stood in the frontmatter until this re-run:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@5d01b6c4
  findings:
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:465
      resolution: proceed
      evidence: "REQ-037 §7 holds the acceptance criteria; formula and FAO rule live in §3.1 (:296-311) and §3.3 (:335-381) — acceptance-1 now names §3.1/§3.3/§7; the docstring of irrigation_tasks.py:1 carries the same wrong reference and is fixed with it."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:483
      resolution: proceed
      evidence: "The existing AC 'net_demand 9, water_holding_capacity 6 → capped 6' pins a per-application cap; acceptance-1 rewrites it together with the bucket."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:362
      resolution: proceed
      evidence: "REQ-037 §3.3 sources capacity from the REQ-019 substrate and REQ-053 GP-FR-113 (:1012) uses usable capacity × volume for planters/raised beds/tents — added as tier 1 of acceptance-4 (operator decision D6)."
    - kind: drift
      target: spec/req/REQ-053_Grafische-Garten-Beetplanung.md:2372
      resolution: proceed
      evidence: "§32.6 item 11 (quantity-less 'rainfall' events do not enter the balance) vs. GP-FR-113 (:1012) — acceptance-6 settles it: only measured quantities enter."
    - kind: drift
      target: project/requirements/measured-rain-soil-water-balance.md:51
      resolution: proceed
      evidence: "A 6-h freshness per day would drop yesterday's final total the next morning; operator decision D2: completed days use the day's last value, the 6-h rule applies to the current day only (agent proposed revisit-after agrobiology review)."
    - kind: drift
      target: src/backend/app/domain/services/irrigation_zone_service.py:451
      resolution: proceed
      evidence: "Zone status (GP-FR-113) and the WateringService ET volume (watering_service.py:468-475) consume net_demand_mm / recommended_volume_liters — acceptance-7 pins their behaviour under the bucket."
    - kind: prior-art
      target: src/backend/app/domain/calculators/evapotranspiration_calculator.py:238
      resolution: proceed
      evidence: "calculate_water_balance already takes water_holding_capacity_mm (cap semantics :270-271) and the rule of thumb (:38-41); irrigation_tasks.py:146 passes None — the seam to replace."
    - kind: prior-art
      target: src/backend/app/domain/models/site.py:290
      resolution: proceed
      evidence: "soil_texture-derived values stay null until R-008 (E-10, REQ-053:2286) — the texture tier yields nothing today; no built-in default capacity (E-10)."
    - kind: prior-art
      target: src/backend/app/domain/models/irrigation_demand.py:26
      resolution: proceed
      evidence: "The record has weather_source but no per-day provenance or capacity tier; irrigation_demands is part of tenant export/erasure — new fields travel with them (acceptance-3/4)."
    - kind: overlap
      target: F-13
      resolution: proceed
      evidence: "F-13 recomputes irrigation after every fetch (up to 4×/day) with an upsert per (site, run, day) (irrigation_tasks.py:150-170) — acceptance-5 requires the bucket to start from yesterday's end state."
```

**New findings.**

- **Watering as inflow (drift, this file `:80`).** "Nur gemessene Niederschlagsmengen gehen in die Bilanz ein" — no criterion names watering as an inflow; without it the deficit grows without bound despite watering. acceptance-6 is worded against quantity-less `rainfall` events and, read literally, excludes watering. Available would be `watering_logs` (`volume_liters`) and `care_events` with a quantity; many confirmations carry none. The review has to fix what a confirmation without a quantity does.
- **Rain exposure per site type (drift, `irrigation_tasks.py:63`).** `find_site_docs_by_types(WEATHER_RELEVANT_SITE_TYPES)` includes greenhouse and balcony and subtracts precipitation there (`:146`); measured rain does not fill the store under glass or a roof. The error exists today for the forecast; with measured rain and deferral (F-30) it takes effect: a tomato in the greenhouse would no longer be reminded because of rain. `Location.frost_exposed` (`:654`) is a pattern for a per-location override; there is no rain counterpart.
- **Look-ahead over the forecast horizon (drift, `irrigation_tasks.py:156`).** `demand_date=today` — only today's record is written; REQ-037 §3.3 (`:352`) foresees `horizon_days=3`. F-30 ("first day with demand") and F-31 ("the next days") need following days, F-29 does not require them. A criterion is missing.
- **Soilless culture is not excluded (drift, `site.py:645`).** `Location.irrigation_system` knows hydro/nft/ebb_flow/mist (`enums.py:498-504`), `SubstrateType` knows hydro_solution/none/clay_pebbles/rockwool (`:507-521`); the task excludes none of them.
- **Building blocks of the tier "substrate × volume" (prior-art, proceed, `substrate.py:92`).** `water_holding_capacity_percent`, `water_retention` (`:39`), `air_porosity_percent` (`:51`), `bulk_density_g_per_l` (`:96`), `volume_liters` (`:146`); `SoilProfile.substrate_key` (`site.py:281`), `Location.height_m` (`:662`) and `area_m2`.
- **Second, measured moisture source (prior-art, proceed, `watering_service.py:479`).** The soil-moisture sensor override acts after the ET override on the same watering volume — a measured source beside the computed store.
- **No overlap with soil hazards (prior-art, proceed, `site.py:277`).** `SoilProfile` has `drainage`, `site_water_regime`, `conditions[waterlogged/compacted]` (`enums.py:2329-2355`), `stone_content_class` (`:292`); `soil_hazards` (F-20, `:709`) are pathogen entries without a water-balance relation.

**Further discussion.**

- **Tier "evidenced soil type".** It yields nothing today (R-008, E-10) and is testable only as "yields no value". In practice substrate × volume and the site default remain.
- **Testability.** acceptance-7 "nachvollziehbar" is not a checkable result; name expected values for zone status and ET watering volume. acceptance-1 is a process gate and should contain the operator confirmation (decision of 2026-11-27: the agent reviews, the operator confirms; the criterion names only the agent).
- The 6-hour freshness is fixed (2026-11-27) and not part of the review.

**Cross-feature.** F-28 → F-29 (reading and provenance per day); F-30 and F-31 depend on F-29 (demand threshold, look-ahead, store level, following days). The order, the common gaps, the stale line references, the spec follow-up outside any criterion and the comparison with issue #3002 are in `site-rain-sensor.md`. The issue's point "agrobiology review of the effective-precipitation rule for measured values" is parameter 5 of the list below.

**Edits required before `ready`** (the report's verdict for F-29, translated): blocked on the agrobiology review of the 15 parameters by the agent and the operator's confirmation; watering as inflow, rain exposure of greenhouse/balcony, the demand threshold and the exclusion of soilless culture must be settled. After it:

1. Add the section "Betreiberentscheidungen 2026-11-27" (done in this change).
2. Add a criterion on the look-ahead.
3. Sharpen acceptance-6 and acceptance-7.
4. Update the line references.

### Re-run 2026-12-10

Lauf von `feature-consistency-reviewer@8ed73f4c1` gegen den Arbeitsstand auf `8ed73f4c1` (origin/develop) mit den ungespeicherten Planungsänderungen dieses Tages; ausgelöst von der Planungssitzung, nur lesend, kein Test gelaufen. Der Agent meldet, dass `spec/project/feature/` im Repository fehlt; er folgte dem Auftrag und seinem festen Vokabular. Fundstellen sind die des Agenten; „belegt“ heißt: vom Agenten an der genannten Stelle gelesen, „nicht belegt“: von ihm ausdrücklich nicht geprüft.

Auslöser: Beschreibung, Kriterien (jetzt acceptance-1 bis -12) und Hooks sind am 2026-12-10 nach den Entscheidungen vom 2026-11-27 abends neu gefasst. **Verdikt des Agenten: fünf Blocker für `ready`.** Drei sind in diesem Change behoben (Regenexposition im Rückfall, Standorttyp gegen Ortstyp, Begründung der Überschneidung mit F-28); zwei hängen an Antworten des Betreibers und halten F-29 auf `draft`:

1. **Kübel, Töpfe und Zelte (acceptance-4).** Belegt: Review §3 (`:506-513`) und §7 (`:633`) wollen sie im Rückfall; acceptance-4 und GP-FR-113 führen sie in der ersten Stufe. Der Betreiber hat die Zeile nicht bestätigt.
2. **Ausgeschlossene Substrate (acceptance-11).** Belegt: Das Review zählt die Substrate auf (`:369-372`), lässt `coco` offen (`:381`) und lässt Ausgeschlossene auf die Tagesbilanz zurückfallen (`:376`). Die Entscheidung sagt nur „erdlose Kultur ist ausgeschlossen“.

**Schicksal der sieben Befunde vom 2026-11-27.** Gießen als Zufluss: erledigt durch acceptance-6 und die Abendentscheidung. Regenexposition (`irrigation_tasks.py:63`): im Kriterium erledigt (acceptance-10); Code unverändert (`:63`, `:146`). Vorausrechnung (`:156`, jetzt `:155`): erledigt durch acceptance-12. Erdlose Kultur (`site.py:645`, jetzt `:658`; `enums.py:511-534`): erledigt durch acceptance-11, Liste offen. Bausteine Substrat × Volumen (`substrate.py:92`): gilt weiter, ergänzt um `:93`. Bodenfeuchte-Übersteuerung (`watering_service.py:479-490`): gilt weiter. Keine Überschneidung mit Bodengefahren: gilt weiter (`enums.py:2329-2355` nicht belegt).

**Überschneidung mit F-28 (proceed).** Belegt: Beide Dateien nennen die 6-Stunden-Regel für den laufenden Tag. Begründung: F-28 baut die Regel für die Auswahl des heutigen Werts; F-29 verwendet sie in der Bilanz weiter und ergänzt, was nur die Bilanz braucht (abgeschlossene Tage, Herkunft je Tag). Kein zweiter Bau derselben Regel.

**Gegen Review und Entscheidung.** acceptance-9 (0,40) ist der Vorschlag des Reviews (`:192`, `:620`) und durch die Entscheidung gedeckt; nur die Bestätigungsspalte nennt auch 0,30. acceptance-10 (Balkon) folgt dem Vorschlag des Reviews (`:343`). acceptance-6 widerspricht Review §7 Nr. 7 und §6 (`:603`) und ist durch die Betreiberentscheidung gedeckt. Die unbestätigten Parameter 1, 2, 3, 5, 6, 8, 11, 12, 13 sichert acceptance-1 vor dem Code ab; kein Kriterium legt dort eine Zahl fest (Einschätzung des Agenten). „Drei Tage“ in acceptance-12 ist Parameter 14, unbestätigt, aber vorhandene Konfiguration.

**Vom Agenten nicht geprüft (nicht belegt).** Der Status von F-13; die Regel „mehr als zehn Kriterien“; REQ-019 und REQ-053 nur als Trefferzeilen; andere Feature-Dateien als F-28, F-30 und F-31.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-11-27
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: drift
      target: project/features/soil-water-balance.md:80
      resolution: revisit-after agrarbiologisches Review + Betreiberbestätigung (Zufluss durch Gießen)
      evidence: "'Nur gemessene Niederschlagsmengen gehen in die Bilanz ein' - kein Kriterium nennt das Gießen als Zufluss; ohne ihn wächst das Defizit trotz Gießen unbegrenzt."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:63
      resolution: revisit-after agrarbiologisches Review (Regenexposition je Standorttyp)
      evidence: "find_site_docs_by_types(WEATHER_RELEVANT_SITE_TYPES) rechnet Gewächshaus und Balkon mit und zieht dort Niederschlag ab (:146); gemessener Regen füllt den Speicher unter Glas oder Dach nicht."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:156
      resolution: revisit-after Edit (Kriterium zur Vorausrechnung)
      evidence: "demand_date=today - es entsteht nur der heutige Datensatz; REQ-037 §3.3 (:352) sieht horizon_days=3 vor. F-30 ('erster Tag mit Bedarf') und F-31 ('die nächsten Tage') brauchen Folgetage, F-29 fordert sie nicht."
    - kind: drift
      target: src/backend/app/domain/models/site.py:645
      resolution: revisit-after agrarbiologisches Review (Ausschluss erdloser Kultur)
      evidence: "Location.irrigation_system kennt hydro/nft/ebb_flow/mist (enums.py:498-504), SubstrateType kennt hydro_solution/none/clay_pebbles/rockwool (:507-521); der Task schließt nichts davon aus."
    - kind: prior-art
      target: src/backend/app/domain/models/substrate.py:92
      resolution: proceed
      evidence: "water_holding_capacity_percent, water_retention (:39), air_porosity_percent (:51), bulk_density_g_per_l (:96), volume_liters (:146); SoilProfile.substrate_key (site.py:281), Location.height_m (:662) und area_m2 - die Bausteine der Stufe 'Substrat x Volumen'."
    - kind: prior-art
      target: src/backend/app/domain/services/watering_service.py:479
      resolution: proceed
      evidence: "Die Bodenfeuchte-Sensor-Übersteuerung wirkt nach der ET-Übersteuerung auf dieselbe Gießmenge - eine zweite, gemessene Feuchtequelle neben dem gerechneten Speicher."
    - kind: prior-art
      target: src/backend/app/domain/models/site.py:277
      resolution: proceed
      evidence: "SoilProfile hat drainage, site_water_regime, conditions[waterlogged/compacted] (enums.py:2329-2355), stone_content_class (:292); soil_hazards (F-20, :709) sind Schaderreger-Einträge ohne Wasserhaushalt-Bezug - keine Überschneidung."
```

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen. Auslöser: Beschreibung, acceptance-4, acceptance-11 und ihre Hooks sind nach der zweiten Betreiberrunde vom 2026-12-10 geändert. Die Feature-Spec hat der Agent diesmal gelesen (`claude-shared/spec/project/feature/en.md`). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `3f4d5935f`.

**Verdikt des Agenten: keine Blocker für `ready`.** Die beiden früheren Blocker (acceptance-4, acceptance-11) sind durch die Edits erledigt; die einzige Überschneidung (F-28) trägt `proceed` mit Begründung; kein Befund braucht eine Antwort des Betreibers. F-29 geht deshalb über `sprint-plan` auf `ready` und in Sprint 6 (Bedingung des Betreibers vom 2026-12-10: nur wenn der Lauf keinen Blocker lässt).

**acceptance-11 stimmt mit Review und Enum (belegt).** Bewässerungssysteme (Review `:369`, `enums.py:514-517`), `mineral_substrate` (`:370`, `enums.py:2325`), die acht Substrate (`:371`, `enums.py:523-534`), `orchid_bark` und `sphagnum` (`:372`); eingeschlossen `soil`, `living_soil`, `peat`, `coco` (`:374`). Alle 14 `SubstrateType`-Werte sind zugeordnet, keiner fehlt oder ist falsch geschrieben. Nicht zugeordnet sind `GrowingMediumKind.OTHER` und ein fehlendes Kulturmedium; sie laufen durch die Kette. Das Detail des Reviews „jeweils nur mit EAW-Wert“ steht in keinem Kriterium.

**acceptance-4 stimmt mit Review §3 (`:506-513`) und §7, letzte Zeile (`:633`) (belegt).**

**Keine inneren Widersprüche (belegt).** acceptance-7 (nur Freiland) und acceptance-10 (weder im Speicher noch im Rückfall) vertragen sich; für Gewächshaus und Balkon steigt der Bedarf gegenüber heute, weil der Task dort heute Prognoseregen abzieht (`irrigation_tasks.py:146`) — gewollt. Die Schwelle aus acceptance-9 gilt für den Speicher; im Rückfall gibt es keinen.

**Nacharbeit, in diesem Change nicht eingearbeitet.** Der Agent schlug für diese Befunde `proceed` vor, weil acceptance-1 den REQ-037-Text vor dem ersten Code erzwingt, und empfahl kleine Edits an acceptance-4 und -12 im selben Change. Die Planung hat die Kriterien **nicht** mehr geändert, damit kein Kriterium ungeprüft im Sprint steht; die Punkte stehen als `revisit-after` im Frontmatter und unter „Offene Punkte“:

1. **acceptance-4, Stufe „belegte Bodenart“.** Belegt: R-008 ist die Ziel-pH-Ableitung (`site.py:291-292`), kein Lieferant von Speicherwerten; mit der Bestätigung von Parameter 3 (nFK-Tabelle je Bodenart) ist offen, ob diese Stufe Werte liefert und was „kein eingebauter Kapazitätswert“ dann heißt.
2. **acceptance-4, Grund im Rückfall.** Belegt: Zugesagt ist nur die Stufe; Gefäß und fehlende Kapazität sind am Datensatz nicht unterscheidbar, F-31 acceptance-2 braucht den Grund.
3. **acceptance-12, Folgetage im Rückfall.** Belegt: Ob Orte ohne Speicher Folgetags-Datensätze bekommen, sagt kein Kriterium; F-30 acceptance-1 braucht den ersten Tag mit Bedarf, F-31 zeigt Folgetage.
4. **Gemessener 24-h-Regen des Rückfalls.** Aus dem Lauf zu F-28: F-28 liefert die Tagessumme je lokalem Tag, keine gleitende 24-Stunden-Größe.

**Überholt.** Der Absatz „Capacity semantics and chain (proceed, D6)“ am Anfang dieser Notizen („… for containers — that tier leads the chain“) gilt seit dem 2026-12-10 nicht mehr: Die Stufe Substrat × Volumen gilt nur für Hochbeete.

**Schicksal der acht Befunde des ersten Laufs.** (1) Kübel, Töpfe, Zelte: erledigt durch Edit und Entscheidung; `GROW_TENT` fehlt weiter in `enums.py:495`. (2) Regen im Rückfall: erledigt. (3) Standorttyp gegen Ortstyp: im Kriterium erledigt, Restabweichung als eigener Befund. (4) Ausschlussliste und `coco`: erledigt. (5) Überschneidung F-28: gilt weiter. (6) REQ-037 `:45`: gilt weiter. (7) `substrate.py:93`: gilt weiter, ergänzt um die fehlende Fülltiefe. (8) `irrigation_demand.py:26`: unverändert.

**Am Rand.** acceptance-1 ist zum Teil ein Prozess-Gate („geprüft, bestätigt, bevor Code entsteht“); die Feature-Spec verbietet prozessinterne Kriterien (`feature/en.md:66`). Frühere Läufe haben das hingenommen, der Agent hat es nicht als Befund gewertet.

**Vom Agenten nicht geprüft (nicht belegt).** Das Review vor Zeile 340 (Parameter 1 bis 8 im Einzelnen); REQ-037 und REQ-053 im Fließtext (außer `REQ-053:1056`), REQ-019, REQ-005; das Anforderungs-Artefakt; `watering_service.py`, `irrigation_zone_service.py`, Frontend, Tests; die übrigen Feature-Dateien außer F-28, F-30 und F-31 bis Zeile 110.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: drift
      target: project/features/soil-water-balance.md:71
      resolution: revisit-after Betreiberentscheidung "Kübel/Töpfe/Zelte in Stufe 1 oder im Rückfall"
      evidence: "acceptance-4 führt 'Kübel, Hochbeet, Zelt' in Stufe 1; Review §3 (:506-513) und §7 letzte Zeile (:633) wollen sie im Rückfall und acceptance-4/GP-FR-113 auf Hochbeete beschränken; GROW_TENT fehlt in WEATHER_RELEVANT_SITE_TYPES (enums.py:495), der Task sieht Zelt-Standorte nie (irrigation_tasks.py:63)."
    - kind: drift
      target: project/features/soil-water-balance.md:74
      resolution: revisit-after Edit acceptance-7/-10 (Geltung der Regenexposition im Rückfall)
      evidence: "acceptance-7 verlangte ohne Messwert und Kapazität 'denselben Bedarf wie heute'; heute zieht der Task Prognoseregen auch für Gewächshaus/Balkon ab (irrigation_tasks.py:146), acceptance-10 schließt ihn dort aus. Im selben Change nachgezogen."
    - kind: drift
      target: project/features/soil-water-balance.md:77
      resolution: revisit-after Edit acceptance-10 (Standorttyp vs. Ortstyp)
      evidence: "SiteType kennt kein Frühbeet (enums.py:462-468); das Review trennt Standorttyp greenhouse von den Ortstypen greenhouse_bed/cold_frame/tent (:342) und nennt die Ableitung aus location_type_key nicht tragfähig (:345). Im selben Change nachgezogen."
    - kind: drift
      target: project/features/soil-water-balance.md:78
      resolution: revisit-after Betreiberentscheidung "coco und Verhalten ausgeschlossener Orte"
      evidence: "'inertes oder flüssiges Substrat' war keine Liste; das Review zählt acht SubstrateType-Werte plus mineral_substrate, orchid_bark, sphagnum auf (:369-372), lässt coco offen (:381) und lässt Ausgeschlossene auf die Tagesbilanz zurückfallen (:376); F-31 acceptance-2 braucht einen Grund am Datensatz."
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "F-28 acceptance-3 und F-29 acceptance-3 fordern beide die 6-h-Regel für den laufenden Tag, sonst Prognose; F-29 ergänzt abgeschlossene Tage und Herkunft je Tag. Begründung in den Consistency notes."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:45
      resolution: proceed
      evidence: "REQ-037 nennt nur outdoor/greenhouse (:45, :204, :347, :509), der Code auch balcony (enums.py:495); der Spec-Diff aus acceptance-1 muss das mitziehen."
    - kind: prior-art
      target: src/backend/app/domain/models/substrate.py:93
      resolution: proceed
      evidence: "easily_available_water_percent existiert neben water_holding_capacity_percent (:92); Review §7 Nr. 2 (:623) will nur EAW; acceptance-4 nennt kein Feld."
    - kind: prior-art
      target: src/backend/app/domain/models/irrigation_demand.py:26
      resolution: proceed
      evidence: "Der Datensatz hat weder Speicherstand noch Stufe noch Herkunft je Tag (:26-49); der Task schreibt nur demand_date=today (irrigation_tasks.py:155)."
```

### Re-run 2026-12-10, dritter Lauf

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag.

Auslöser: Beschreibung, acceptance-4, -10, -12 und die Hooks sind nach der dritten Betreiberrunde geändert.

**Verdikt des Agenten: kein Gate-Blocker, kein Blocker für den Start von F-29.** Die Überschneidung mit F-28 trägt weiter `proceed` (Begründung im Re-run 2026-12-10, acceptance-3 unverändert); neu ist eine schwache Überschneidung mit F-36, Begründung unten. Eine Betreiberantwort muss vorliegen, bevor acceptance-1 abgeschlossen wird und bevor Rückfall-Code entsteht.

**Kriterien-Vertrag: eine Stelle (belegt).** Der Regen-Eingang des Rückfalls ist nicht eindeutig. acceptance-4 verlangt den „gemessenen 24-h-Regen“; F-28 liefert Tagessummen je lokalem Tag. Dazu ein Widerspruch: acceptance-3 und F-28 acceptance-3 wählen für heute den frischen Messwert **statt** der Prognose, der bestätigte Parameter 13 sagt R = max(gemessen 24 h, Prognose heute) (Review `:439`, `:630`). Bei frischem Messwert 0 mm und Prognose 10 mm ergibt das eine 0, das andere 10. Der Hook „fallback“ hat so keinen eindeutigen Erwartungswert mit Messwert. acceptance-7 ist nicht betroffen („ohne Messwert“); Kette, Tabelle, Stufe und Grund in acceptance-4 sind prüfbar. Der Rückfall-Teil des Nachweises zu F-30 acceptance-1 hängt an derselben Antwort.

**acceptance-4 stimmt mit dem Review (belegt).** Werte wortgleich mit §7 Nr. 3 (`:624`), Kette wie `:585`, der R-008-Verweis ist zu Recht gestrichen. `SoilTexture` hat acht Werte (`enums.py:2332-2339`); sechs tragen einen Wert, `clay_loam` ist genannt, `unknown` (der Default, `site.py:277`) nicht — das Verhalten folgt aus „außer dieser Tabelle kein Wert“. REQ-053 E-10 ist vereinbar (`:2332`, `:1119`); drei Unschärfen: „seine Quelle“ meint bei einem Spannenwert drei Quellen plus die Kennzeichnung, `:1119` nennt Schwellen „Konfiguration“ und acceptance-4 sagt nicht, ob die Tabelle konfigurierbar ist, und der 30-cm-Deckel der Wurzeltiefe (Parameter 1) bestimmt die Kapazität mit und kommt nur über acceptance-1 in REQ-037.

**acceptance-12 und -10 tragen F-30 und F-31 (belegt), mit Resten.** F-30 acceptance-4 deckt alle drei Fälle; F-31 acceptance-1/-2 entsprechen der Zusage. Reste: Den Speicherstand des heutigen Datensatzes sagt F-29 nur mittelbar zu (acceptance-5); Methode und Qualität je Folgetag sind nicht zugesagt; F-30 acceptance-8 nennt weiter den „ersten Tag mit Bedarf“ ohne Verweis auf das Zieldatum; ob Überlauf über die Kapazität als „angerechnet“ gilt, ist nicht festgelegt; die Rangfolge der Rückfall-Gründe für einen Ort, der zugleich Gefäß und erdlos ist, fehlt.

**Überschneidung mit F-36 (overlap, proceed) — Begründung.** F-29 und F-36 arbeiten an derselben Stelle der Bedarfsberechnung (`_materialise_for_run`, `irrigation_tasks.py:138-149`) und am selben Bedarfsdatensatz, bauen aber Verschiedenes. F-36 bestimmt, mit welchem Kulturkoeffizienten ETc gerechnet wird (Pflanzentyp und Saisonstufe, Herkunft `plant_type_default`); F-29 bestimmt, was mit ETc, Regen und Gießen über mehrere Tage im Speicher geschieht. Kein Kriterium von F-29 legt einen Kc fest oder fasst `resolve_kc` an. Gemeinsam sind nur zwei Regressionszusagen „Bedarf wie heute mit festen Zahlen“ (F-29 acceptance-7, F-36 acceptance-5) mit verschiedenen Bedingungen: ohne Messwert und Kapazität gegen Art ohne Pflanzentyp. Wer als Zweites landet, schreibt seinen Pin mit festem Kc aus, damit die Verschiebung der Kc-Werte durch F-36 nicht als Regression von F-29 erscheint. Beide schreiben REQ-037 in getrennten Abschnitten (§2.1/§3.2 gegen §3.1/§3.3). Zusammenlegen wäre schlechter: F-36 hängt an einem eigenen agrarbiologischen Review und an rund 210 Steckbriefen, und F-29 hat schon zwölf Kriterien. Der Agent nennt die Einstufung grenzwertig (geteilte Naht, kein gleiches Kriterium).

**Abhängigkeit von F-36.** Beschreibung und References sagten „setzt voraus“, der Satz unter „Risks“ las sich weich („ohne F-36 rechnet die Bilanz … wie heute“). Der Satz ist in diesem Change auf die Betreiberentscheidung der dritten Runde ausgerichtet (kein Kriterium): F-36 kommt vor F-29.

**Überholt.** Zwei ältere Absätze dieser Notizen gelten nicht mehr: „E-10 forbids a built-in default“ (erster Lauf) und „Tier evidenced soil type … yields nothing today“ (Re-run 2026-11-27); acceptance-4 trägt seit der dritten Runde die bestätigte Tabelle.

**Schicksal der elf Befunde des zweiten Laufs.** Erledigt durch die Edits: acceptance-4 (R-008, Grund im Rückfall) und acceptance-12 (Folgetage im Rückfall). Besteht fort: der 24-h-Regen, erweitert um Messwert gegen Maximum. Gelten weiter: Überschneidung F-28, acceptance-10 Standorttyp gegen Ortstyp. Nicht erneut gelesen, fortgeschrieben: REQ-037 `:45`, REQ-053 `:1056`, die Prior-art-Befunde außer `irrigation_tasks.py:147` und `:155`.

**Vom Agenten nicht geprüft (nicht belegt).** REQ-037 gar nicht; REQ-053 außer `:1117-1119`, `:2332`, `:2387-2389`; das Review vor `:431` außer Trefferzeilen; `substrate.py`, `irrigation_demand.py`, `bed_soil_hazard.py`, Frontend, Tests, Seed-Daten (ob Substrat-Seeds einen EAW-Wert tragen); PR #3253, Issues #3002 und #3160; die übrigen Feature-Dateien außer F-28, F-30, F-31, F-36.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "site-rain-sensor.md:74 (acceptance-3) und soil-water-balance.md:76 (acceptance-3) nennen beide die 6-h-Regel für den laufenden Tag; F-29 ergänzt abgeschlossene Tage und Herkunft je Tag. Begründung in den Consistency notes (Re-run 2026-12-10)."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:45
      resolution: proceed
      evidence: "REQ-037 nennt nur outdoor/greenhouse (:45, :204, :347, :401, :442, :469, :509), der Code auch balcony (enums.py:495). F-31 acceptance-6 deckt §4/§6/DoD, F-29 acceptance-1 §3.3 (:347); :45 (§1) und :204 (§2.2) nennt kein Kriterium."
    - kind: drift
      target: spec/req/REQ-053_Grafische-Garten-Beetplanung.md:1056
      resolution: proceed
      evidence: "GP-FR-113 sagt noch 'Für planter/raised_bed/tent wird die Einzelgabe … gedeckelt' und 'rainfall-Ereignisse gehen als effektiver Niederschlag ein'; acceptance-4 und acceptance-6 fordern die Einschränkung auf Hochbeete und die Angleichung, beide Hooks tragen den Spec-Diff."
    - kind: drift
      target: project/features/soil-water-balance.md:77
      resolution: revisit-after Edit acceptance-4 (R-008, eingebauter Kapazitätswert, Grund im Rückfall)
      evidence: "acceptance-4 nennt 'belegte Bodenart (R-008, E-10)' und 'Kamerplanter liefert keinen eingebauten Kapazitätswert'; R-008 ist laut site.py:291-292 die Ziel-pH-Ableitung (Review :539), und die Bestätigung von Parameter 3 (nFK-Tabelle, Review :624) lässt offen, ob die Stufe Bodenart Werte liefert. acceptance-4 sagt nur die Stufe zu; Gefäß und fehlende Kapazität tragen beide 'Rückfall' (F-31 acceptance-2 braucht den Grund). Der Agent schlug proceed vor; die Planung führt es als Nacharbeit."
    - kind: drift
      target: project/features/soil-water-balance.md:85
      resolution: revisit-after Edit acceptance-12 (Folgetage für Orte im Rückfall)
      evidence: "acceptance-12 hält je Folgetag 'Speicherstand, Bedarf und Herkunft' fest und sagt nicht, ob Orte im Rückfall (Kübel, Töpfe, Zelte, erdlos, ohne Kapazität) Folgetags-Datensätze bekommen; F-30 acceptance-1 braucht den ersten Tag mit Bedarf, F-31 acceptance-2 zeigt Folgetage auch ohne Speicher. Der Agent schlug proceed vor; die Planung führt es als Nacharbeit."
    - kind: drift
      target: F-28
      resolution: revisit-after Edit acceptance-4 (woraus der gemessene 24-h-Regen des Rückfalls entsteht)
      evidence: "Befund des Laufs zu F-28: soil-water-balance.md:65 und :77 verlangen im Rückfall den 'gemessenen Regen der letzten 24 Stunden'; F-28 acceptance-1 (site-rain-sensor.md:72) liefert nur die Tagessumme je lokalem Tag und summiert nicht."
    - kind: drift
      target: project/features/soil-water-balance.md:112
      resolution: proceed
      evidence: "Die Notiz ':112-114 … already source capacity from substrate × volume for containers — that tier leads the chain' widerspricht dem neuen acceptance-4. Im selben Change als überholt gekennzeichnet."
    - kind: drift
      target: project/features/soil-water-balance.md:83
      resolution: proceed
      evidence: "acceptance-10 setzt die Vorgabe nur nach Standorttyp; das Review setzt auch die Ortstypen greenhouse_bed, cold_frame, tent auf 0 (:342, :619). Ein Zelt- oder Frühbeet-Ort auf einem Freiland-Standort bekommt im Rückfall Regen angerechnet, bis die Leitung überschreibt; die Ableitung aus dem Ortstyp nennt das Review selbst nicht tragfähig (:345)."
    - kind: prior-art
      target: src/backend/app/domain/models/substrate.py:93
      resolution: proceed
      evidence: "easily_available_water_percent (:93) neben water_holding_capacity_percent (:92); acceptance-4 nennt kein Feld. Location.height_m (site.py:674-675) ist die Höhe von Hochbeet oder Kübel, nicht die Fülltiefe, die das Review für die Stufe Hochbeet braucht (:508, :559, :585-586)."
    - kind: prior-art
      target: src/backend/app/domain/models/irrigation_demand.py:26
      resolution: proceed
      evidence: "Der Datensatz (:26-49) hat weder Speicherstand noch Stufe, Grund oder Herkunft je Tag, nur weather_source (:39); der Task schreibt nur demand_date=today (irrigation_tasks.py:155) und übergibt water_holding_capacity_mm=None (:147)."
    - kind: prior-art
      target: src/backend/app/domain/models/bed_soil_hazard.py:38
      resolution: proceed
      evidence: "CONTAINER_LOCATION_TYPES = frozenset({'planter', 'tent', 'shelf'}) unterscheidet Gefäß-Orte bereits; v0094_location_type_bed_flags.py:60/:63 führt BED_TYPE_KEYS und LAYOUT_ONLY_TYPE_KEYS. Vorlage für den offenen Punkt 'woran ein Kübel erkannt wird'; Ortstypen sind nutzererweiterbar (Review :345)."
```

### Re-run 2026-12-10, vierter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen. Auslöser: acceptance-4 und sein Hook sind nach der vierten Betreiberrunde geändert (Regen im Rückfall). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`.

**Verdikt des Agenten: kein Gate-Blocker; Start möglich, sobald F-28 und F-36 gelandet sind; keine blockierende Betreiberfrage.** Beide Überschneidungen (F-28, F-36) tragen `proceed` mit Begründung. Vor dem Rückfall-Code von acceptance-4 fehlt eine Festlegung der Planung (Punkt 3); eine Betreiberantwort braucht sie nach Einschätzung des Agenten nicht.

**Kriterien-Vertrag:**

1. Belegt: Der frühere Widerspruch (Messwert gegen Maximum) ist aufgelöst. 0 mm frisch gemessen neben 10 mm Prognose ergibt 0 mm (acceptance-4 `:84`, Hook `:99`).
2. Belegt: acceptance-4 verträgt sich mit acceptance-3 (`:83`), acceptance-10 (`:90`; auch die Vortagssumme zählt unter Glas nicht), acceptance-12 (`:92`), F-28 acceptance-3/-8 und F-30 acceptance-1/-3/-4.
3. Belegt: Drei Restklauseln ohne festen Erwartungswert. (a) Vortagssumme gemessen, heutiger Messwert fehlt oder ist älter als 6 Stunden: Vortag + Prognose heute, nur die Prognose oder nur der Vortag? (b) Wirkt die Faustregel für den effektiven Niederschlag (`evapotranspiration_calculator.py:262-265`, Schwelle 5 mm, Faktor 0,8) auf die Summe oder je Tag (3 mm + 3 mm ergibt 4,8 oder 6,0)? (c) Trägt der heutige Datensatz beide Mengen mit Herkunft? acceptance-10 sagt „je Tag“ eine Menge zu, F-30 braucht Menge und Messtag.
4. Belegt: Die Beschreibung (`:69-70`) nennt noch „den gemessenen Regen der letzten 24 Stunden“.
5. Belegt: Zwischen acceptance-1 und der Abweichung von Parameter 13 bleibt kein sperrender Widerspruch; die Bestätigung des Betreibers ist aufgezeichnet, nur „geprüft“ trifft für die neue Regel nicht zu (das Review schlug das Maximum vor, „nie die Summe“, Review `:439`, `:591`, `:630`). Der Hook zu acceptance-1 nennt die Abweichung nicht. Fachlich: Mit der Lesart „jede Berechnung des Tages“ stehen spät am Tag bis zu zwei Kalendertage Regen gegen ein Tages-ETc; das Risiko ist benannt.
6. Nicht belegt: wie der lokale Vortag dem UTC-Heute des Tasks (`irrigation_tasks.py:64`) zugeordnet wird (hängt an F-28 acceptance-4); mit welchem Kc und welcher Stufe acceptance-12 die Folgetage rechnet (F-36 nennt nur die aktuelle Phase).

**Überschneidung mit F-28 (overlap, proceed) — Begründung.** F-28 legt die Auswahl je Feld und die beiden Tagessummen fest und landet zuerst. F-29 liest diese Werte, ergänzt abgeschlossene Tage und die Herkunft je Tag und addiert im Rückfall Vortag und heute. Die Addition steht nur in F-29, die 6-h-Regel wird nur in F-28 gebaut. Zusammenlegen würde F-29 über zwölf Kriterien treiben.

**Überschneidung mit F-36 (overlap, proceed) — Begründung.** Der Neuzuschnitt von F-36 schafft keine neue inhaltliche Überschneidung. F-36 bestimmt den Kc und drei Vermerke (Herkunft, „Stufe angenommen“, „Freiland-Kc“), F-29 den Speicher, Stufe, Grund und angerechneten Regen. Gemeinsam sind der Regressions-Pin „wie heute“ und das Merkmal „Kübel/Topf im Freiland“. F-36 landet zuerst und baut das Merkmal, F-29 verwendet es und schreibt seinen Pin mit festem Kc. Der Kübel im Freiland trägt dann zugleich „Freiland-Kc“ und den Rückfall-Grund „Gefäß“; das widerspricht sich nicht. `merge-into` widerspräche der Betreiberentscheidung der dritten Runde.

**Vom Agenten nicht geprüft (nicht belegt).** Die übrigen 31 Feature-Dateien (nur Trefferzählung); F-28, F-30 und F-31 nur in Kriterien, Hooks und Trefferzeilen; REQ-037 und das Review nur als Trefferzeilen; REQ-053, REQ-005, REQ-046; `irrigation_demand.py`, `substrate.py`, `site.py`, `enums.py`, Frontend, Tests; PR #3253; kein Test gelaufen. Die Prior-art-Befunde des dritten Laufs außerhalb von `irrigation_tasks.py` und dem Calculator gelten ungeprüft fort.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "site-rain-sensor.md:86 (acceptance-3) und soil-water-balance.md:91 (acceptance-3) nennen beide die 6-h-Regel für den laufenden Tag; unverändert seit dem zweiten Lauf, Begründung in den Consistency notes (Re-run 2026-12-10)."
    - kind: overlap
      target: F-36
      resolution: proceed
      evidence: "species-kc-plant-type-stage.md:48 (acceptance-5) und soil-water-balance.md:95 (acceptance-7) pinnen beide 'Bedarf wie heute, Regressionstest mit festen Zahlen' an derselben Naht (irrigation_tasks.py:138-149) und erweitern denselben Bedarfsdatensatz. Begründung in den Consistency notes (dritter Lauf)."
    - kind: drift
      target: project/features/species-kc-plant-type-stage.md:4
      resolution: revisit-after Betreiberwort (F-36 harte Startbedingung für F-29 oder nicht) und Eintrag von F-36 in Roadmap/Sprint
      evidence: "soil-water-balance.md:83-85 und :367 sagen 'setzt F-36 voraus', :360 sagt 'ohne F-36 rechnet die Bilanz mit dem Kategorie-Rückfall wie heute'. F-36 ist draft, sprint null (:4-6), hängt an offener Zuordnung Phase→Stufe (:81) und PR #3253 (:68); roadmap.md und sprints/0006 (:10) nennen F-36 nicht."
    - kind: drift
      target: F-28
      resolution: revisit-after Betreiberantwort (woraus der gemessene 24-h-Regen des Rückfalls entsteht, und ob das Maximum mit der Prognose auch bei frischem Messwert gilt)
      evidence: "soil-water-balance.md:92 verlangt im Rückfall 'gemessenen 24-h-Regen'; F-28 liefert Tagessummen je lokalem Tag (site-rain-sensor.md:84, :91). acceptance-3 (:91) wählt Messwert statt Prognose, Parameter 13 (Review :439, :630) das Maximum beider; der Hook 'fallback' (:107) hat so keinen eindeutigen Erwartungswert."
    - kind: drift
      target: project/features/soil-water-balance.md:92
      resolution: proceed
      evidence: "acceptance-4 stimmt mit Review :624 und :585; SoilTexture.UNKNOWN (enums.py:2339, Default site.py:277) ist nicht genannt, das Review nennt es (:169). 'Seine Quelle (E-10)' ist mit REQ-053:2332 und :1119 vereinbar, meint bei Spannenwerten aber drei Quellen plus Kennzeichnung."
    - kind: drift
      target: project/features/soil-water-balance.md:100
      resolution: proceed
      evidence: "acceptance-12 deckt F-30 acceptance-4 (rain-deferred-watering-reminder.md:98) und F-31 acceptance-1/-2 (water-balance-widget.md:64-65). Rest: Speicherstand des heutigen Datensatzes nur mittelbar (acceptance-5, :93); F-30 acceptance-8 (:102) nennt 'ersten Tag mit Bedarf' ohne Verweis auf acceptance-4."
    - kind: drift
      target: project/features/soil-water-balance.md:128
      resolution: proceed
      evidence: "Überholte Notizen: 'E-10 forbids a built-in default' (:128-129) und 'Tier evidenced soil type … yields nothing today' (:222) widersprechen acceptance-4 mit der bestätigten Tabelle; ':127-128 that tier leads the chain' ist bereits als überholt gekennzeichnet (:308)."
    - kind: drift
      target: project/features/soil-water-balance.md:98
      resolution: proceed
      evidence: "Unverändert aus dem zweiten Lauf: acceptance-10 setzt die Vorgabe nach Standorttyp, das Review auch nach Ortstyp (:619, 'Gewächshaus, Frühbeet, Zelt 0'); die Überschreibung je Ort fängt es auf."
    - kind: prior-art
      target: src/backend/app/tasks/irrigation_tasks.py:147
      resolution: proceed
      evidence: "Unverändert: water_holding_capacity_mm=None (:147), demand_date=today (:155), today als UTC-Tag (:64), kc_source bereits am Datensatz (:162). Die Befunde zu substrate.py:93, irrigation_demand.py:26 und bed_soil_hazard.py:38 gelten ungeprüft fort."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker; zwei Formulierungs-Reste (acceptance-5, Halbsatz in acceptance-4), beide in `955e146e9` eingearbeitet. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, keine Betreiberfrage sperrt den Start; acceptance-4 ist gelöst.

Nacharbeit beim Feature-Start (nicht mehr geprüft): acceptance-5 – die Neuberechnung des Vortags-Endstands an geänderte Eingänge des Vortags binden statt an „die erste Berechnung des Tages“ (engere Lesart: jede Berechnung rechnet ihn idempotent neu); acceptance-12 – Rechenschritt für den Rückfall und welcher Speicherstand am Tagesdatensatz steht (F-30 acceptance-3 liest davon). Vor dem Code zu diesen beiden Kriterien einzuarbeiten.

Nicht geprüft: REQ-037, REQ-053, REQ-005, REQ-046 und das Review; die Nachbar-Features nur in den Kriterien; `WeatherFetchService.is_due`; Kanten wie `run_planned_at`.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "site-rain-sensor.md:122 (acceptance-3) und soil-water-balance.md:83 (acceptance-3) nennen beide die 6-h-Regel für den laufenden Tag; neu liest acceptance-4 (:84) die Vortagssumme aus F-28 acceptance-8 (site-rain-sensor.md:127). F-29 baut nichts davon neu."
      rationale: "F-28 liefert und wählt die Werte (Tagessumme heute, 'Regen gestern', 6-h-Regel), F-29 verwendet sie in Bilanz und Rückfall; die Regel wird einmal gebaut. Absatz in den Consistency notes."
    - kind: overlap
      target: F-36
      resolution: proceed
      evidence: "species-kc-plant-type-stage.md:107 (acceptance-6, 'bleibt der Bedarf, wie er heute ist, Regressionstest mit festen Zahlen') und soil-water-balance.md:87 (acceptance-7) pinnen 'heute' an derselben Naht (irrigation_tasks.py:138-149). Neu: Beide brauchen das Merkmal 'Kübel/Topf im Freiland' (F-36 :109, F-29 :84; beide als Entwurfsarbeit offen) und erweitern denselben Bedarfsdatensatz."
      rationale: "Kein Kriterium gleicht dem anderen: F-36 schreibt Kc-Herkunft, 'Stufe angenommen' und 'Freiland-Kc', F-29 Stufe, Grund und angerechneten Regen. Absatz in den Consistency notes."
    - kind: drift
      target: project/features/soil-water-balance.md:84
      resolution: revisit-after Edit acceptance-4 und Hook (Lesart der Planung, vor dem Rückfall-Code; löst einen weiteren Lauf aus)
      evidence: "Drei Klauseln ohne festen Erwartungswert. (1) Vortagssumme vorhanden, heutiger Messwert fehlt oder ist älter als 6 h: 'die Prognose zählt nur, wenn kein Messwert vorliegt' sagt nicht, ob dann Vortag + Prognose heute, nur die Prognose oder nur der Vortag gilt; der Hook (:99) kennt nur vier andere Fälle. (2) Ob die Faustregel (evapotranspiration_calculator.py:262-265, Schwelle 5 mm, Faktor 0,8) auf die Summe oder je Tag wirkt: 3 mm + 3 mm ergibt 4,8 oder 6,0. (3) Ob der heutige Datensatz beide Mengen mit Herkunft trägt; acceptance-10 (:90) sagt 'je Tag' eine Menge zu, F-30 acceptance-1/-3 brauchen Menge und Messtag."
    - kind: drift
      target: project/features/soil-water-balance.md:69
      resolution: revisit-after Edit der Beschreibung (Angleichung an acceptance-4, kein neuer Inhalt)
      evidence: ":69-70 sagt weiter 'ergänzt um den gemessenen Regen der letzten 24 Stunden'; acceptance-4 (:84) und die Entscheidung (:514) nennen die Summe des Vortags plus den heute gemessenen Regen."
    - kind: drift
      target: project/features/soil-water-balance.md:81
      resolution: proceed
      evidence: "acceptance-1 sagt 'Parameter … geprüft … bestätigt'; die neue Rückfall-Regel hat das Review nicht geprüft. Es schlug R = max(gemessen 24 h, Prognose heute), 'nie die Summe' vor (Review :439, :630, :591). Die Betreiberentscheidung (:514) deckt die Abweichung und verweist auf den REQ-037-Text; der Hook zu acceptance-1 (:96) nennt sie nicht. Gleiches Muster wie die hingenommene Abweichung zu §7 Nr. 7 (:489)."
    - kind: drift
      target: project/features/site-rain-sensor.md:26
      resolution: proceed
      evidence: "Die Frontmatter-Befunde in site-rain-sensor.md:26-29 und rain-deferred-watering-reminder.md:34-37 führten den '24-h-Regen' beim Lauf noch als offen; soil-water-balance.md:84 hat ihn entschieden, F-30 acceptance-1 ist angeglichen. Mit den Läufen von F-28 und F-30 vom selben Tag ersetzt."
    - kind: prior-art
      target: src/backend/app/tasks/irrigation_tasks.py:146
      resolution: proceed
      evidence: "Unverändert: ein Regenwert je Lauf (forecast.precipitation_mm, :146), water_holding_capacity_mm=None (:147), demand_date=today (:155), UTC-Heute (:64), kc_source am Datensatz (:162). Faustregel in evapotranspiration_calculator.py:40-41, :262-265, Deckel :270-271. REQ-037: Faustregel :303, horizon_days=3 :352, Version 1.3 (:10). crop_coefficient.py ohne Treffer für KcPlantType, KcStage, plant_type_default (PR #3253 nicht im Baum)."
```

## Risks

- Beete mit der Bodenart `clay_loam` oder ohne Bodenart rechnen nur mit einem von der Leitung gesetzten Standardwert, sonst im Rückfall. (Stand 2026-12-10, dritte Runde: Die Stufe Bodenart füllt die bestätigte Tabelle des Reviews; „R-008“ ist die Ziel-pH-Ableitung und kein Lieferant von Speicherwerten, der frühere Verweis ist aus acceptance-4 gestrichen.)
- F-29 setzt F-36 (Kc nach Pflanzentyp und Saisonstufe) voraus (Betreiberentscheidung 2026-12-10, dritte Runde): F-36 kommt in der Reihenfolge vor F-29 und ist seit der fünften Runde `ready` und in Sprint 6 gelistet. Technisch liefe die Bilanz auch mit dem Kategorie-Rückfall des Kulturkoeffizienten wie heute; das ist kein gewählter Weg. Der Regressionstest aus acceptance-7 wird mit festem Kc ausgeschrieben, damit die Kc-Änderung aus F-36 nicht als Regression erscheint.
- Im Rückfall zählt Regen vom Vorabend an zwei Tagen: am Tag, an dem er fiel, und am Folgetag über „Regen gestern“ (Betreiberentscheidung 2026-12-10, vierte Runde). Das ist hingenommen; der Rückfall führt keinen Speicher, der es ausgleichen könnte. Ohne den zweiten Helfer „Regen gestern“ zählt am Folgetag der zuletzt gelesene Wert des Vortags (F-28 acceptance-8).

## References

- Issue #3002, roadmap item R-27, REQ-037 §3.1/§3.3/§7, REQ-053 GP-FR-113
- `project/requirements/measured-rain-soil-water-balance.md` (R3, R4, R5, R9)
- Depends on F-28 (measured rain) and F-36 (`species-kc-plant-type-stage`, Kc by plant type and season stage) — operator decision 2026-12-10, third round

## Betreiberentscheidungen 2026-11-27

- Das agrarbiologische Review macht ein Agent; der Betreiber bestätigt die Parameter.
- Die Datenfrische von 6 Stunden ist fest.
- ADR-008 ist keine Vorbedingung.

## Offene Betreiberentscheidungen (Re-run 2026-11-27)

_Entschieden am 2026-11-27 abends; siehe „Betreiberentscheidungen 2026-11-27 (abends)“ am Ende dieser Datei. Der Text unten bleibt als Stand vor der Entscheidung stehen._

F-29 ist auf das agrarbiologische Review der folgenden 15 Parameter und die Bestätigung des Betreibers blockiert. Die 6-h-Frische gehört nicht dazu (fest).

**Zuerst zu klären (vier Punkte):**

- **Gießen als Zufluss (Parameter 7).** Heute sagt acceptance-6 „nur gemessene Niederschlagsmengen gehen in die Bilanz ein“; kein Kriterium nennt das Gießen. Mengen lägen in `watering_logs` (`volume_liters`) und `care_events`; viele Bestätigungen tragen keine.
  - **Gießen füllt den Speicher:** Das Defizit sinkt nach dem Gießen; festzulegen ist, was eine Bestätigung ohne Menge bewirkt.
  - **Gießen zählt nicht:** Das Defizit wächst trotz Gießen unbegrenzt.
- **Regenexposition von Gewächshaus und Balkon (Parameter 9).** Heute rechnet der Task Gewächshaus und Balkon mit und zieht dort Niederschlag ab (`irrigation_tasks.py:63`, `:146`); ein Regen-Pendant zu `Location.frost_exposed` (`site.py:654`) gibt es nicht.
  - **Regen zählt dort nicht (je Standorttyp oder je Ort überschreibbar):** Gemessener Regen füllt den Speicher unter Glas und Dach nicht; die Tomate im Gewächshaus wird weiter erinnert.
  - **So lassen:** Mit F-30 verschiebt gemessener Regen auch Erinnerungen für Pflanzen, die keinen Regen abbekommen.
- **Bedarfsschwelle (Parameter 4).** Ab welcher Entleerung gilt „Bedarf“ — heute gibt es keinen Speicher, nur die Tagesbilanz (`evapotranspiration_calculator.py:238`).
  - **Jedes Defizit ist Bedarf:** F-30 holt eine verschobene Erinnerung am ersten Tag mit Defizit zurück.
  - **Erst ab einem Anteil der Kapazität:** Die Erinnerung bleibt länger verschoben; der Anteil ist festzulegen.
- **Ausschluss erdloser Kultur (Parameter 10).** Heute schließt der Task weder `irrigation_system` hydro/nft/ebb_flow/mist (`enums.py:498-504`) noch die Substrattypen hydro_solution/none/clay_pebbles/rockwool (`:507-521`) aus (`site.py:645`).
  - **Ausschließen:** Für diese Standorte entsteht keine Bodenwasser-Bilanz.
  - **Mitrechnen:** Die Bilanz rechnet einen Bodenspeicher, den es dort nicht gibt.

**Alle 15 Parameter des Reviews:**

1. Wurzelraumtiefe je Kultur/Phase für die Umrechnung von Volumenanteil in mm.
2. Bedeutung von `water_holding_capacity_percent` (Gesamtkapazität oder pflanzenverfügbar) und die Umrechnung über Volumen und Fläche in mm.
3. Pflanzenverfügbares Wasser je `soil_texture` (R-008; bis dahin null).
4. Bedarfsschwelle: ab welcher Entleerung „Bedarf“ gilt (jedes Defizit oder erst ab einem Anteil). Sie bestimmt F-30s „ersten Tag mit Bedarf“.
5. Effektiver Niederschlag im Speichermodell: Bleibt die 5-mm/80-%-Regel (`evapotranspiration_calculator.py:38-41`) neben dem Überlauf bestehen? Gefahr des doppelten Abzugs.
6. Anfangsfüllstand (erster Tag, neuer Run, Datenlücke) und Verhalten nach Lücken.
7. Zufluss durch Gießen, mit und ohne Menge.
8. Untergrenze und Deckel der Empfehlung (Defizit höchstens Kapazität; ersetzt Szenario 4).
9. Regenexposition je Standorttyp/Ort (Gewächshaus, Balkon, Zelt).
10. Ausschluss erdloser Systeme und Substrate.
11. Einfluss von Drainage, Wasserregime, Staunässe, Steingehalt, Mulch — berücksichtigen oder ausdrücklich nicht.
12. Standardwert des Standorts: Einheit, zulässiger Bereich, ein Wert für alle Beete; Hilfetext ohne eingebaute Werte (E-10).
13. Rückfall „Faustregel + gemessener 24-h-Regen“: Die 24 h überlappen Vortag und heute; Doppelzählung mit der Tagesprognose.
14. Prognosehorizont der Vorausrechnung und wie vorhergesagter Regen künftige Tage füllt.
15. Schwelle „starke Abweichung“ zwischen Messung und Prognose (F-31 acceptance-4).

**Aus Issue #3002, in keinem Kriterium:** Das Issue verlangt ein agrarbiologisches Review der Regel für den effektiven Niederschlag, wenn der Regen gemessen statt vorhergesagt ist. Hier steht es nur als Parameter 5 der Liste oben. Vor `ready` wird daraus ein eigenes Abnahmekriterium oder Teil von acceptance-1.

## Betreiberentscheidungen 2026-11-27 (abends)

Aus dem Kommentar des Betreibers in Issue #3002; das Review der 15 Parameter ist mit #3158 gemergt (`spec/analysis/agrobiology-soil-water-balance-review-3002.md`).

- **Gießen füllt den Speicher:** um die bestätigte Menge, oder vollständig, wenn die Bestätigung keine Menge trägt (acceptance-6). Das weicht vom Vorschlag des Reviews ab („ohne Menge keine Gutschrift“, §7 Nr. 7); die Entscheidung des Betreibers gilt.
- **Regen zählt unter Glas oder Dach nicht:** Vorgabe je Standorttyp, je Ort überschreibbar (acceptance-10).
- **Die Bedarfsschwelle ist ein Anteil der Kapazität, übernommen aus dem Review** (acceptance-9).
- **Erdlose Kultur ist ausgeschlossen** (acceptance-11).
- **Ein Wert innerhalb der Spannen dreier unabhängiger Quellen gilt als belegt** und wird als „aus Spannen“ gekennzeichnet (acceptance-1).

## Betreiberentscheidungen 2026-12-10 (zweite Runde)

Der Betreiber folgt dem agrarbiologischen Review (`spec/analysis/agrobiology-soil-water-balance-review-3002.md`):

- **Kübel, Töpfe und Zelte stehen im Rückfall** (Tagesbilanz), nicht in der ersten Stufe; die Stufe Substrat × Volumen gilt nur für Hochbeete (acceptance-4, Review §3 und §7 letzte Zeile).
- **Die Liste der ausgeschlossenen Substrate ist die des Reviews** (§2 Nr. 10); `coco` ist **nicht** ausgeschlossen (acceptance-11).
- **Ausgeschlossene Orte fallen auf die Tagesbilanz zurück** (acceptance-11). Das präzisiert „Erdlose Kultur ist ausgeschlossen“ vom 2026-11-27: ausgeschlossen vom Speicher, nicht vom Gießbedarf.
- **Die Parameter des Reviews sind bestätigt, wie diese Datei sie führt**, einschließlich der Schwelle 0,40 (acceptance-9). Die Planung liest das als Bestätigung der Vorschlagsspalte der Entscheidungsvorlage (Review §7) für die Parameter 1 bis 15, mit der einen Abweichung, die der Betreiber am 2026-11-27 selbst entschieden hat (Gießen ohne Menge füllt den Speicher vollständig, acceptance-6). Damit ist der Teil „vom Betreiber bestätigt“ aus acceptance-1 erbracht; offen bleibt dort der Spec-Text in REQ-037.
- **Ob die zwölf Kriterien geteilt werden, ist nicht beantwortet.** Sie bleiben in einem Feature; die Frage steht unter „Offene Punkte“.

## Betreiberentscheidungen 2026-12-10 (dritte Runde)

- **F-29 behält seine zwölf Kriterien**; es wird nicht geteilt.
- **Die Kc-Verdrahtung ist ein eigenes Feature (F-36) unter R-27 in Sprint 6**; F-29 setzt es voraus.
- **Die Parameter des Reviews sind ausdrücklich bestätigt**, einschließlich „Balkon zählt nicht“ (Parameter 9) und der 10 mm im Widget (Parameter 15, F-31). Die Lesart der Planung aus der zweiten Runde ist damit vom Betreiber gedeckt; das schließt die Tabelle der nutzbaren Feldkapazität je Bodenart (Parameter 3) und den Rückfall R = max(gemessen 24 h, Prognose heute) (Parameter 13) ein.
- **Orte ohne Speicher bekommen kein Zieldatum aus einer Vorausrechnung:** Eine verschobene Erinnerung wandert dort auf morgen und wird täglich mit der neuen Tagesbilanz neu bewertet (F-30 acceptance-4). acceptance-12 sagt deshalb für Orte im Rückfall keine Folgetage zu.

## Betreiberentscheidungen 2026-12-10 (vierte Runde)

- **Regen im Rückfall (acceptance-4).** Am Morgen zählen der abgeschlossene Vortag („Regen gestern“) und der bis zum Versand gemessene Regen des laufenden Tages zusammen. Ein frischer Messwert entscheidet allein; die Prognose zählt nur, wenn kein Messwert vorliegt. Das ersetzt für den Fall mit Messwert den am 2026-12-10 (dritte Runde) bestätigten Parameter 13 des Reviews (R = max(gemessen 24 h, Prognose heute)): Bei 0 mm frisch gemessen und 10 mm vorhergesagt zählen 0 mm. Der REQ-037-Text aus acceptance-1 hält die Abweichung vom Review fest.

Lesart der Planung dazu, vor dem Start von acceptance-4 widerrufbar: Die Regel gilt für jede Berechnung des Tages, nicht nur für die am Morgen, damit eine Neuberechnung am Mittag den Bedarf nicht zurückbringt, den der Regen vom Vorabend gedeckt hat.

## Festlegungen der Planung 2026-12-10 (fünfte Runde)

Der Betreiber hat die mechanische Nacharbeit aus den Konsistenzläufen an die Planung übertragen. Festlegungen der Planung, jeweils die engere Lesart, vor dem Start des jeweiligen Kriteriums widerrufbar:

- **Vortagssumme ohne heutigen Messwert (acceptance-4).** Jeder Tag folgt der Regel aus acceptance-3: Der gemessene Vortag zählt; für den laufenden Tag zählt ohne frischen Messwert die Prognose. Ein vorhergesagter Wert für den Vortag zählt im Rückfall nicht.
- **Faustregel auf die Summe (acceptance-4).** Das ist die Lesart, die weniger Regen anrechnet.
- **Beide Mengen am Datensatz (acceptance-4),** getrennt nach Tag, mit Herkunft; F-30 und F-31 lesen sie.
- **`unknown` wie `clay_loam`; genau ein Rückfall-Grund in fester Reihenfolge (acceptance-4).**
- **Endstand des Vortags wird nach dem morgendlichen Lesen neu gerechnet (acceptance-5).** Sonst ginge Regen vom Vorabend an Orten mit Speicher verloren.
- **Speicherstand heute, Methode und Qualität je Folgetag, Folgetage mit dem Kc von heute (acceptance-12).**
- **Die Beschreibung nennt Vortag und laufenden Tag statt „24 Stunden“.**

## Offene Punkte (Stand 2026-12-10, nach der fünften Runde)

Keine offene Betreiberentscheidung blockiert `ready` oder den Start.

- **Überlauf und „angerechnet“ — Entwurfsarbeit, ohne Betreiber.** Ob Regen, der über die Kapazität hinausgeht, als angerechnet gilt, hält der REQ-037-Text aus acceptance-1 fest. Ebenso, ob die nFK-Tabelle fest im Code steht oder Konfiguration im Sinn von REQ-053 `:1119` ist.
- **Gießmenge in Millimetern (acceptance-6).** Der Vorschlag des Reviews (Liter je Fläche × Wirkungsgrad der Zone, ohne Wirkungsgrad ungekürzt und gekennzeichnet, §7 Nr. 7) ist mit den Parametern bestätigt, steht aber in keinem Kriterium; er kommt mit acceptance-1 in REQ-037.
- **Zelt-Standorte.** Standorte vom Typ `GROW_TENT` sieht der Task heute nicht; acceptance-4 ändert das nicht. Der Rückfall gilt für Zelt-Orte auf wetterrelevanten Standorten.
- **Woran ein Gefäß erkannt wird.** F-36 acceptance-8 legt die Ortstypen fest (`planter`, `shelf`, `container`; Zelt: `tent`) und landet zuerst; F-29 verwendet dasselbe Merkmal.
- **Lokaler Vortag gegen das UTC-Heute des Tasks.** Hängt an F-28 acceptance-4.
- **Die Rückfall-Regel weicht vom Review ab** (Parameter 13; Betreiberentscheidung der vierten Runde). Der REQ-037-Text aus acceptance-1 hält die Abweichung fest; das Review hat sie nicht geprüft.

**Nachtrag 2026-12-10, aus dem Abschluss von F-28 (PR #3259, `5c54324d9`); beim Start von F-29 zu klären, kein Kriterium geändert:**

- **Welcher Tag den Bedarfsdatensatz schlüsselt.** F-28 wählt das Wetter nach dem lokalen Tag des Standorts (`irrigation_tasks.py:99`) und speichert den Bedarf weiter unter dem UTC-Datum (`:177`).
- **Herkunft des gemessenen Regens im Bedarfsdatensatz.** `weather_source` nennt dort die Prognosequelle; dass der Regen aus der Messung stammt, steht am Datensatz nicht.
- **Standort nur mit Home Assistant.** Ist der Messwert des laufenden Tages älter als 6 Stunden und gibt es keine Prognose, rechnet der Bedarf mit 0 mm Regen.


## Festlegungen der Planung nach dem fünften Prüflauf (2026-12-10, widerruflich)

- **Endstand des Vortags (acceptance-5).** Die erste Berechnung eines Tages rechnet ihn immer nach der Regel für abgeschlossene Tage neu; der morgendliche Lesevorgang ist ein Fall davon.
- **Rückfall ohne Messwert des Vortags (acceptance-4).** Der Datensatz trägt dann keinen Eintrag für den Vortag.
- **Aufrufbarer Rechenschritt (acceptance-12).** Mit vorgegebenem Speicherstand und vorgegebenen Regenmengen; F-30 braucht ihn für die Rechnung ohne vorhergesagten Regen.
- **Run und Ort.** Ein Run liegt an höchstens einem Ort (`planting_run.py:124`), und ein Run ohne Ort erreicht die Bedarfsberechnung nicht (`planting_run_repository.py:381`); Stufe, Grund und Regenexposition des Datensatzes folgen diesem Ort. Eine Regel für mehrere Orte braucht es nicht.
- **Zeilenangaben zu REQ-037.** Frontmatter und ältere Notizen nennen Zeilen vor v1.4 (`:303`, `:352`; jetzt `:336`, `:392`); beim Feature-Start nachziehen.

## Start 2026-12-11

Gestartet auf Anweisung des Betreibers („Setze F-29 um“). `sprint-execute` hat
F-29 von `ready` auf `in_progress` gesetzt; Sprint 6 bleibt `active`, R-27
bleibt `active`. F-28 und F-36 sind `done` und liegen auf `develop`
(`07d4fc5aa`). Die Kriterien und Hooks sind unverändert. Die Nacharbeit aus dem
fünften Konsistenzlauf (acceptance-5: Neuberechnung des Vortags-Endstands;
acceptance-12: Rechenschritt und Speicherstand am Datensatz) und die drei
Punkte des Nachtrags aus F-28 (Tagesschlüssel des Bedarfsdatensatzes, Herkunft
des gemessenen Regens, Standort nur mit Home Assistant) sind Entwurfsarbeit der
Umsetzung; der REQ-037-Text aus acceptance-1 hält ihre Lösung fest, bevor Code
entsteht.

## Abschluss 2026-12-11

F-29 ist umgesetzt und als PR #3267 nach `develop` gemergt (`cc3b0d586`). Nach dem Abgleich aller zwölf Kriterien gegen diesen Baum steht das Feature seit dem 2026-12-11 auf `done`; Sprint 6 bleibt `active` (F-31 und F-30 sind `ready`; F-31 startet nur auf Anweisung des Betreibers). #3002 bleibt offen: F-29 ist nur ein Teil davon.

**Belege zu den Hooks.** Die in den Hooks genannten Tests liefen in der CI am Kopf von PR #3267 (`78e691084`, derselbe Baum wie der Merge-Commit): `lint-test (3.15)` (Backend-Unit- und API-Tests), `Integration tests (ArangoDB)`, `Write-route and tree guards` und `lint-test-build (22)` (Frontend, vitest) waren grün, insgesamt 24 Checks bestanden, 7 übersprungen, keiner rot. Lokal liefen vor dem letzten Push `tests/unit/`, `tests/contracts/` und `tests/api/` (30025 bestanden, 20 übersprungen) und `tests/integration/` gegen eine temporäre ArangoDB (3086 bestanden, 95 übersprungen, alle wegen fehlender TimescaleDB). Der erste CI-Lauf des PR war an drei Stellen rot (ein umbenannter Import in einem Integrationstest, der Zähler unaufgelöster Aufrufe, die MCP-Parität von `create_location`); alle drei sind an der Ursache behoben.

**Nur durch Lesen belegt, nicht durch einen Lauf:**

- **acceptance-1** ganz: der Spec-Text (REQ-037 v1.6, REQ-053 v1.64), das Review und die Bestätigungen. „Bevor Code entsteht“ ist an der Commit-Reihenfolge des Branches abgelesen (`fe8ae57ba` vor `434d87220`); der Squash-Merge bewahrt sie nur in der Commit-Liste von PR #3267. REQ-037 wurde danach im selben PR mit einem weiteren Commit (`d860a9086`) an zwei Stellen nachgezogen (ET₀ des Bilanztags aus dem Wetter desselben Datums).
- Die Spec-Diffs zu REQ-053 in **acceptance-4** und **acceptance-6**.
- **acceptance-12, „Folgetage rechnen mit dem Kc des laufenden Tages“:** Der Test prüft `kc_used == 1.0` an jedem Folgetag, der Kc ist in der Fixture aber durchgehend 1,0; ein Folgetag mit eigenem Kc ergäbe denselben Wert. Dass der Task den Kc des laufenden Tages weiterreicht, ist am Code abgelesen (`irrigation_tasks.py`, `context.demand_kc.kc`).
- Die Oberfläche (Standardwert am Standort, „Regen zählt hier“ am Ort) ist per vitest geprüft, nicht im Browser und nicht gegen das laufende Backend.

**Betreiberentscheidungen 2026-12-11 (Runde 10), weil das Review sie nicht deckt:**

- Die Fülltiefe eines Hochbeets ist `Location.height_m` als Obergrenze des Wurzelraums; ein Hochbeet ohne Höhe hat keine Substratstufe.
- Eine Art ohne `effective_root_depth_cm` rechnet mit 30 cm.

**Lesarten und technische Festlegungen der Umsetzung (dem Betreiber vorgelegt, widerruflich):**

- **acceptance-5:** Jede Berechnung eines Tages, nicht nur die erste, rechnet den Endstand des Vortags neu. Das ist die engere Lesart; sie erfüllt den Wortlaut.
- **acceptance-10:** Die Vorgabe folgt nur dem Standorttyp. Das Review nennt zusätzlich Ortstypen (Frühbeet, Gewächshausbeet); ein solcher Ort auf einem Freiland-Standort zählt Regen, bis die Leitung ihn überschreibt.
- **acceptance-7:** Die Zahlen für Zonenstatus und ET-Gießmenge stehen im Konsumenten-Test am Rechner; den echten Lesepfad (AQL, `zone_status`) prüft der Integrationstest.
- Im Speicherpfad kommen ET₀ und Regen eines Bilanztags aus dem Wetter desselben UTC-Datums; der Rückfall behält die Auswahl aus F-28.
- Ein Folgetags-Datensatz zählt nie als Bedarf des Tages; überholte Folgetage löscht jeder Lauf.
- Ein Run ohne Ort rechnet im Rückfall mit Grund „keine Kapazität“.
- Gießmenge: Liter je Fläche des Orts, `l_per_m2` direkt als mm, eine nicht umrechenbare Einheit wie eine Bestätigung ohne Menge; ohne gespeicherten Wirkungsgrad der Zone ungekürzt mit Vermerk.
- Folgetag ohne Prognose: Regen 0 (Herkunft `gap`), ETc des Vortags, Qualität `low`.
- Das MCP-Tool `create_location` nimmt `rain_exposed` nicht an; das Garten-Plan-Backup führt es mit (Import und Restore sind der Leitung vorbehalten).
- Eine Rolle unter der Leitung schreibt die zwei Einstellungen nie, auch nicht den unveränderten Wert.

**Bekannte Grenzen; kein Kriterium verlangt sie anders.**

- An Tagen ohne Berechnung läuft der Speicher mit Regen 0 und der letzten ETc weiter, auch wenn für den Tag ein Messwert oder eine Gießbestätigung vorliegt (bestätigter Parameter des Reviews).
- Die neuen Felder des Bedarfsdatensatzes gibt keine API aus; das Lese-Widget ist F-31.
- Die Unterdrückung der Gießerinnerung über den Bedarf ist unabhängig von F-29 wirkungslos (#3266).
- `IRRIGATION_ROOT_ZONE_DEPTH_MM` ist weiter als Einstellung definiert, aber kein Code liest sie mehr; ob die Variable entfällt, ist offen.
