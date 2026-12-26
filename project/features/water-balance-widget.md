---
id: F-31
title: Wasserbilanz-Widget mit gemessenem Regen
status: done
roadmap_item: R-27
sprint: 6
created: 2026-11-17
ended: 2026-12-26
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-30
    resolution: proceed
    evidence: acceptance-6 hier und rain-deferred-watering-reminder.md acceptance-6 nennen beide REQ-037 :503 ('Autorisierung') und :549 (Definition of Done); F-31 ändert 'Kein eigener Endpunkt' und die Standorttypen, F-30 den Leser und 'täglich um 06:40 UTC'.
    rationale: Zwei gemeinsame Zeilen, je verschiedene Satzteile; kein Feature baut, was das andere beschreibt. Ein gemeinsames Kriterium wäre schlechter, weil jedes Feature dann Spec-Text für nicht gebautes Verhalten prüfen müsste. F-30 ändert auf dem Stand von F-31 und darf dessen Satzteil nicht zurücksetzen.
  - kind: drift
    target: F-36
    resolution: revisit-after Betreiberentscheidung, ob das Widget Kc-Herkunft und die Vermerke zeigt (offen, nicht blockierend)
    evidence: species-kc-plant-type-stage.md acceptance-7 legt kc_source und ein Vermerk-Feld an den Bedarfsdatensatz; acceptance-1 hier schließt die Kc-Angaben aus der zugesagten Antwort aus. Kein Widerspruch; bei 'ja' ändern sich acceptance-1/-2.
  - kind: drift
    target: project/features/water-balance-widget.md (Hooks acceptance-1, -4)
    resolution: revisit-after Edit der Hooks (Zwei-Quellen-Fall in den Service-Test von acceptance-1)
    evidence: Den Fall 'zwei eingeschaltete Quellen' prüft nur der vitest-Hook zu acceptance-4; die Auswahl fällt serverseitig, der Service-Hook zu acceptance-1 spricht von 'the active source'.
  - kind: drift
    target: src/backend/app/domain/models/planting_run.py:124
    resolution: proceed
    evidence: '''location_key: str | None = None'': höchstens ein Ort. Runs ohne Ort liefert planting_run_repository.py:381 nicht; der Fall fällt in den Leerzustand (acceptance-2).'
  - kind: drift
    target: project/features/water-balance-widget.md (acceptance-2)
    resolution: revisit-after Edit acceptance-2 (welcher Tag 'kein Bedarfsdatensatz' meint; Rückfall mit nur einer Regenmenge)
    evidence: Offen, ob ein Datensatz von gestern bei ausgefallener Berechnung heute als vorhanden gilt; 'die beiden Regenmengen' steht gegen F-29 acceptance-4 (ohne Messwert des Vortags kein Eintrag).
  - kind: drift
    target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:185
    resolution: proceed
    evidence: Der Docstring in §2.2 nennt Balkon nicht und steht nicht im Hook zu acceptance-6; das Kriterium nennt §2.2 und deckt ihn inhaltlich.
  - kind: prior-art
    target: src/backend/app/tasks/irrigation_tasks.py:151
    resolution: proceed
    evidence: IrrigationDemand entsteht je Run mit demand_date=today (:151-171), ohne Run kein Datensatz (:95-98); Speicherstand, Folgetage, Grund und 'angerechnet' liefert erst F-29.
---

## Description

REQ-037 sieht auf der Standort-Detailseite ein Widget „Wasserbilanz“ vor, das
es nicht gibt; auch einen Endpunkt zum Lesen des Gießbedarfs gibt es nicht.
Nutzer sehen deshalb nicht, warum Kamerplanter zum Gießen rät oder nicht.

Nach dieser Änderung zeigt das Widget für wetterrelevante Standorte (Outdoor,
Gewächshaus, Balkon) den heutigen Tag und die Folgetage der Vorausrechnung
(F-29) mit ET₀, ETc, Niederschlag, Speicherstand und Netto-Bedarf (mm und
Liter), die verwendete Methode und je Tag, ob der Niederschlag gemessen oder
vorhergesagt ist. Weichen Messung und Prognose am Vortag stark voneinander ab,
weist es darauf hin, ohne einen Wert zu ändern. Das Widget liegt auf der
Standort-Detailseite; ein Dashboard-Widget ist es nicht.

## Acceptance criteria

- [x] **acceptance-1** Ein mandantengebundener Lese-Endpunkt liefert den Gießbedarf eines Standorts je Run und Tag mit den Angaben, die F-29 am Bedarfsdatensatz festhält (Kapazitätsstufe und Grund im Rückfall, Regenmenge mit Herkunft und ob sie angerechnet wurde, Speicherstand, Folgetage für Orte mit Speicher), und für den letzten abgeschlossenen Tag die gemessene und die vorhergesagte Regenmenge des Standorts samt dem Zeitpunkt des Prognoseabrufs, aus dem der vorhergesagte Wert stammt (auch für einen Standort ohne Run); die Angaben zum Kulturkoeffizienten aus F-36 (Herkunft, Vermerke) gehören nicht zur zugesagten Antwort; Mitglieder des Mandanten dürfen lesen, Fremde erhalten 404.
- [x] **acceptance-2** Das Widget auf der Standort-Detailseite wetterrelevanter Standorte (Outdoor, Gewächshaus, Balkon) zeigt für heute und die Folgetage der Vorausrechnung aus F-29 (acceptance-12) je Tag ET₀, ETc, Niederschlag, Speicherstand und Netto-Bedarf in mm und Litern, dazu Methode und Qualität der Berechnung. Für einen Ort ohne Speicher (erdlose Kultur, Kübel, Töpfe und Zelte, Rückfall ohne Kapazität) zeigt es nur den heutigen Tag und sagt mit dem Grund aus dem Bedarfsdatensatz (F-29 acceptance-4, acceptance-11), warum Speicherstand und Folgetage fehlen; die Zeile „heute“ zeigt dort die beiden Regenmengen des Datensatzes getrennt (Vortag und laufender Tag, je mit Herkunft; F-29 acceptance-4). Hat der Standort keinen Bedarfsdatensatz (kein Run, oder die Berechnung ist ausgefallen), zeigt das Widget den Leerzustand; wo Regen nicht zählt (unter Glas oder Dach, F-29 acceptance-10), kennzeichnet es den Niederschlag als nicht angerechnet.
- [x] **acceptance-3** Je Tag ist erkennbar, ob der Niederschlag gemessen oder vorhergesagt ist (gleiche Kennzeichnung wie `WeatherProvenanceBadge`).
- [x] **acceptance-4** Weichen Messung und Prognose am letzten abgeschlossenen Tag (gestern) um mindestens 10 mm voneinander ab (Review §7 Nr. 15, z. B. 0 mm gemessen gegen 20 mm vorhergesagt), zeigt das Widget einen Hinweis für den Standort mit beiden Werten; für den laufenden Tag und unter 10 mm erscheint keiner. Verglichen wird der gespeicherte Prognose-Datensatz, dessen Datum der lokale Vortag des Standorts ist (Datumsgleichheit, F-28 acceptance-4), in seinem zuletzt gespeicherten Stand; liegen Datensätze mehrerer eingeschalteter Quellen vor, gilt der der Quelle mit der höchsten Priorität (F-28 acceptance-3); der Hinweis nennt Datum und Uhrzeit dieses Abrufs in der Zeitzone des Standorts. Bei einer Quelle, deren Abruffenster am UTC-Tag hängt (DWD), kann dieser Stand nach der lokalen Mitternacht noch einmal überschrieben worden sein; dann gilt dieser letzte Stand, und der genannte Zeitpunkt liegt am Folgetag. Datensätze einer nicht mehr aktiven Quelle und Reanalyse-Datensätze zählen nicht als Prognosewert. Fehlt für gestern der Messwert oder der Prognosewert, erscheint kein Hinweis; „gestern“ ist der lokale Tag des Standorts (F-28 acceptance-4). Der Hinweis entfällt, wenn an keinem Ort des Standorts Regen angerechnet wird (F-29 acceptance-10) oder der Standort keinen Bedarfsdatensatz hat. Keiner der Werte wird automatisch korrigiert.
- [x] **acceptance-5** Leer-, Lade- und Fehlerzustand sind gestaltet; das Widget ist mobil ohne horizontales Scrollen lesbar; Beschriftungen DE + EN.
- [x] **acceptance-6** REQ-037 beschreibt den Lese-Endpunkt (Abschnitt „Autorisierung“, bisher „kein eigener Endpunkt“), die Standorttypen einschließlich Balkon (§1, §2.2, §6 und die Definition of Done) sowie Inhalt und Ort des Widgets (§4: Speicherstand, Folgetage, Hinweis; Definition of Done) so, wie sie gebaut sind. §3.3 zieht F-29 acceptance-1 nach.

## Test hooks

- **acceptance-1** — API tests: member read, foreign tenant 404; payload carries tier, fallback reason, rain amount with provenance and the "credited" flag (both amounts for a location in the fallback), store level, the following days of a location with a store and none for a location in the fallback, and yesterday's measured and forecast rain of the site with the time of the forecast fetch, also for a site without a run; service tests of the value pair: "yesterday" is the site's local day, the forecast record of the active source with that date in its last stored state (`fetched_at`, `weather.py:53`), a DWD record overwritten after local midnight (`dwd_weather_adapter.py:157`) counts with its later time, a record of an inactive source and a `reanalysis` record (`nasa_power_weather_adapter.py:148`) do not count — `src/backend/tests/api/test_site_water_balance_api.py` (member read, foreign site 404, payload), `src/backend/tests/unit/domain/services/test_water_balance_service.py` (value pair, two enabled sources), `src/backend/tests/unit/data_access/arango/test_irrigation_demand_repository.py` and `src/backend/tests/integration/test_irrigation_demand_lookahead_reads.py::TestTheSiteList` (query)
- **acceptance-2** — vitest on the widget with a multi-day payload (today + look-ahead days); shown for outdoor, greenhouse and balcony sites, hidden for indoor sites; a location without a store shows today only with the reason text per reason (container, soilless, no capacity) and both rain amounts of the record; a site without a demand record (no run; computation skipped) shows the empty state; rain marked as not credited under glass or roof — `src/frontend/src/test/pages/SiteWaterBalanceSection.test.tsx` (days, reasons, amounts, credit, empty state), `src/frontend/src/test/pages/SiteDetailPage.test.tsx` (site types)
- **acceptance-3** — vitest: observed vs. forecast badge per day — `src/frontend/src/test/pages/SiteWaterBalanceSection.test.tsx` (“tells measured from forecast rain on every day”)
- **acceptance-4** — vitest with diverging measured/forecast values: hint with both values and date and time of the forecast fetch (site time zone, also when it lies on the following day) at 10 mm for yesterday, none below it, none for the current day, none without a measured or without a forecast value, none when no location of the site has rain credited, none for a site without a demand record; forecast records of two enabled sources for yesterday → the higher-priority source's value — `src/frontend/src/test/pages/SiteWaterBalanceSection.test.tsx` (hint), `src/backend/tests/unit/domain/services/test_water_balance_service.py::TestPreviousDayRain` (the source is chosen on the server: two enabled sources, inactive source, reanalysis)
- **acceptance-5** — vitest empty/loading/error + mobile breakpoint; i18n completeness check — `src/frontend/src/test/pages/SiteWaterBalanceSection.test.tsx` (states, phone width, a11y), `src/frontend/src/test/i18n/waterBalance.test.ts` (completeness)
- **acceptance-6** — spec diff review of REQ-037 v1.4 (`:46`, `:237`, `:441`, the §6 table from `:475`, `:503`, `:549`, `:551`) — read: diff of `spec/req/REQ-037_Evapotranspiration-Bewaesserung.md` v1.7 (§1, §2.2, §3.3, §4, §6, „Autorisierung“, Definition of Done)

## Consistency notes

**Missing widget and endpoint (proceed, D4).** Established: REQ-037 §4 (`:400`)
specifies the widget, `src/frontend/src` has none, and REQ-037:462 notes the
missing read endpoint. Split out of F-30 so the deferral feature stays focused;
ordered before F-30 because F-30's annotation refers to the visible balance.

**Overlap with F-24 (proceed).** F-24 works on the care dashboard; F-31 on the
site detail page. They share only the provenance badge.

### Re-run 2026-11-27

Re-run by `feature-consistency-reviewer@unknown` against develop `cc8531492`; same run, triggers and caveats as recorded in `site-rain-sensor.md` (no test run; resolutions are proposals). The frontmatter holds the six findings of this run; the four findings of 2026-11-17 (`feature-consistency-reviewer@5d01b6c4`) are listed with their fate. The report's verdict: **promotable after the edits below**; no operator decision blocks.

**Findings of 2026-11-17 — fate.**

1. `REQ-037:400` (drift, proceed) — moved to `:401`. Still true: grep for waterBalance / Wasserbilanz / irrigation_demand in `src/frontend/src` has no hit.
2. `REQ-037:462` (drift, proceed) — moved to `:463`. Still true (no endpoint; the only readers are `watering_service` and `irrigation_zone_repository.bed_demands`).
3. `WeatherProvenanceBadge.tsx:15` (prior-art, proceed) — still true.
4. Overlap F-24 (proceed) — still true (F-24 `draft`, different surface).

The block of 2026-11-17 as it stood in the frontmatter until this re-run:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@5d01b6c4
  findings:
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:400
      resolution: proceed
      evidence: "REQ-037 §4 specifies a 'Wasserbilanz' widget on the site detail page, but src/frontend/src has no hit for waterBalance/Wasserbilanz/irrigation demand — split out of F-30 by operator decision D4."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:462
      resolution: proceed
      evidence: "REQ-037 states irrigation_demands has no endpoint — acceptance-1 adds the tenant-scoped read endpoint."
    - kind: prior-art
      target: src/frontend/src/components/weather/WeatherProvenanceBadge.tsx:15
      resolution: proceed
      evidence: "The badge already separates observed vs. forecast via data_kind/is_current_conditions (REQ-046 §4.2 :406) — acceptance-3 reuses it."
    - kind: overlap
      target: F-24
      resolution: proceed
      evidence: "F-24 extends the care dashboard; F-31 lives on the site detail page (REQ-037 §4) — different surface, shared provenance badge."
```

**New findings.**

- **Store level and following days depend on F-29 (drift, `irrigation_tasks.py:156`).** Only `demand_date=today` is written; "the next days, per day" and "store level" exist only once F-29 delivers look-ahead, store level and provenance per day (`IrrigationDemand` has none of the fields today, `irrigation_demand.py:26-49`). acceptance-2 should be bound to F-29; the dependency is now recorded under References.
- **Site types (drift, `enums.py:482`).** Demand also arises for BALCONY; "only outdoor and greenhouse" deviates from the code (REQ-037 §4 `:401` also names only outdoor/greenhouse).
- **Template for the read endpoint (prior-art, proceed, `weather/tenant_router.py:160`).** `GET /sites/{site_key}/weather-forecast` returns `precipitation_mm`, `source`, `data_kind` per day for every member and 404 for foreign sites (`verify_site_owned` `:178`) — the template for acceptance-1 and the source of the comparison in acceptance-4.
- **Bundle (prior-art, proceed, `AppRoutes.tsx:59`, `bundle-budget.json:4`).** `SiteDetailPage` is lazy; the page consists of statically imported sections (`SiteDetailPage.tsx:41-44`, `:493-500`), no tabs. The widget lands in the page chunk, not in the initial bundle (`initialJsGzipKb` 360, "never raise it"); page texts belong in `pages.json` (lazy, `i18n.ts:18-23`), not in the core.
- **Not a dashboard widget (prior-art, proceed, `widgetRegistry.ts:42`).** The REQ-045 registry knows `weather_forecast`, but F-31 lives on the site detail page per REQ-037 §4 and does not extend the registry; REQ-045 has no water or site reference. If it were to become a dashboard widget later it would meet F-22/F-23/F-24 (all `draft`). Recommendation: write the non-goal into the file.

**Further discussion.**

- **Mobile.** The bottom navigation (#3149, `MobileBottomNav.tsx`, `bottomNavOffset.ts`) concerns only fixed elements; a card in the page flow is untouched.
- **acceptance-4.** "Strong deviation" has no threshold (parameter 15 of the F-29 review). After F-28 the weather endpoint returns two rows for today; the comparison can be built from them.
- **acceptance-1** can be built independently of F-28/F-29 and serves F-30 as a test access.

**Already implemented:** nothing of the widget or the endpoint; only the badge, the weather endpoint as a pattern and the collection.

**Cross-feature.** F-31 depends on F-29 (store level, following days). It is no technical precondition for F-30; the roadmap order F-28, F-29, F-31, F-30 (D4) stays defensible because the read endpoint makes the chain visible. The common gaps (among them balcony in the site-type set) and the comparison with issue #3002 are in `site-rain-sensor.md`; the issue does not mention a widget — F-31 comes from the requirements interview and REQ-037 §4.

**Edits required before `ready`** (the report's verdict for F-31, translated):

1. Bind acceptance-2 to F-29 (store level, following days), or state the stand before F-29 explicitly as today's single-day balance.
2. Align the site types with the code.
3. Name the threshold for acceptance-4.
4. Add the non-goal "no dashboard widget".

acceptance-1 (the read endpoint) can be built at once.

### Re-run 2026-12-10

Lauf von `feature-consistency-reviewer@8ed73f4c1` gegen den Arbeitsstand auf `8ed73f4c1` (origin/develop) mit den ungespeicherten Planungsänderungen dieses Tages; ausgelöst von der Planungssitzung, nur lesend, kein Test gelaufen. Der Agent meldet, dass `spec/project/feature/` im Repository fehlt; er folgte dem Auftrag und seinem festen Vokabular. Fundstellen sind die des Agenten; „belegt“ heißt: vom Agenten an der genannten Stelle gelesen, „nicht belegt“: von ihm ausdrücklich nicht geprüft.

Auslöser: Beschreibung, acceptance-2, acceptance-4 und die Hooks sind am 2026-12-10 neu gefasst. **Verdikt des Agenten: keine Blocker für `ready`; keine Überschneidung und keine Duplikation.** F-28, F-29 und F-30 tragen kein Kriterium zu Widget oder Lese-Endpunkt; F-22, F-23 und F-24 keines zu Wasser oder Standort-Detailseite (F-22 und F-23 nur durchsucht, nicht ganz gelesen).

**Im selben Change eingearbeitet (drei Empfehlungen des Agenten).** acceptance-2 und -4 sagen jetzt, wie das Widget Orte behandelt, an denen Regen nicht zählt; acceptance-6 zieht REQ-037 nach (`:401`, `:463`, `:511`); die 10 mm bleiben unter „Offene Punkte“ als unbestätigt geführt.

**Schicksal der sechs Befunde vom 2026-11-27.** Vorausrechnung und Speicherstand (`irrigation_tasks.py:156`, jetzt `:155`): in der Datei gelöst (acceptance-2 hängt an F-29 acceptance-12); Code unverändert, `irrigation_demand.py:26-49` hat die Felder nicht. Standorttypen (`enums.py:482`, jetzt `:495`): gelöst; dieselbe Abweichung steht jetzt gegen REQ-037 und ist durch acceptance-6 gedeckt. Vorlage des Endpunkts, Bundle, Seite: gelten weiter (`SiteDetailPage.tsx:493-500`). Kein Dashboard-Widget (`widgetRegistry.ts:42`, jetzt `:45`): gilt weiter; das Nicht-Ziel trifft REQ-037 `:511` (siehe „Offene Punkte“).

**Offen aus dem Lauf.** Die Regenexposition lässt sich je Ort überschreiben, das Widget liegt am Standort; Zeilen je Run können sie tragen, kein Kriterium sagt es ausdrücklich. F-29 acceptance-12 sagt je Folgetag weniger zu, als acceptance-2 zeigt (ET₀, ETc, Liter, Methode, Qualität).

**Vom Agenten nicht geprüft (nicht belegt).** Ob der Prognose-Datensatz eines abgeschlossenen Tages in `weather_forecasts` erhalten bleibt; REQ-045 über die Suche hinaus; die Aussage zu den nachgeladenen Sprachdateien.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-11-27
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:156
      resolution: revisit-after Edit acceptance-2 (an F-29 binden)
      evidence: "Nur demand_date=today wird geschrieben; 'die nächsten Tage je Tag' und 'Speicherstand' gibt es erst, wenn F-29 Vorausrechnung, Speicherstand und Herkunft je Tag liefert (IrrigationDemand hat heute keines der Felder, irrigation_demand.py:26-49)."
    - kind: drift
      target: src/backend/app/common/enums.py:482
      resolution: revisit-after Edit acceptance-2
      evidence: "Bedarf entsteht auch für BALCONY; 'nur Outdoor und Gewächshaus' weicht vom Code ab (REQ-037 §4 :401 nennt ebenfalls nur outdoor/greenhouse)."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:160
      resolution: proceed
      evidence: "GET /sites/{site_key}/weather-forecast liefert je Tag precipitation_mm, source, data_kind für jedes Mitglied, 404 für fremde Standorte (verify_site_owned :178) - Vorlage für acceptance-1 und Quelle für den Vergleich in acceptance-4."
    - kind: prior-art
      target: src/frontend/src/routes/AppRoutes.tsx:59
      resolution: proceed
      evidence: "SiteDetailPage ist lazy; die Seite besteht aus statisch importierten Sektionen (SiteDetailPage.tsx:41-44, :493-500), keine Tabs. Das Widget landet im Seiten-Chunk, nicht im Initial-Bundle."
    - kind: prior-art
      target: src/frontend/bundle-budget.json:4
      resolution: proceed
      evidence: "initialJsGzipKb 360, 'never raise it'; Seitentexte gehören in pages.json (lazy, i18n.ts:18-23), nicht in den Kern."
    - kind: prior-art
      target: src/frontend/src/components/dashboard/widgetRegistry.ts:42
      resolution: proceed
      evidence: "Die REQ-045-Registry kennt weather_forecast, aber F-31 liegt laut REQ-037 §4 auf der Standort-Detailseite und erweitert die Registry nicht; REQ-045 enthält keinen Wasser- oder Standort-Bezug (Grep ohne Treffer)."
```

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen. Auslöser: acceptance-2 und -4 waren nach dem ersten Lauf geändert, acceptance-6 neu, und die Klammer in acceptance-2 ist nach der Betreiberentscheidung zu F-29 um Kübel, Töpfe und Zelte erweitert; keine dieser Änderungen war geprüft. Die Feature-Spec hat der Agent diesmal gelesen (`claude-shared/spec/project/feature/en.md`). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `3f4d5935f`.

**Verdikt des Agenten: keine Blocker für `ready`.** Kein Befund der Art `overlap` oder `duplication`; nur diese sperren (`feature/en.md:80`). Drei `drift`-Befunde verlangen Nacharbeit an Kriterien. Sie ist in diesem Change **nicht** eingearbeitet, weil jede Kernänderung eines Kriteriums einen weiteren Lauf auslöst; sie steht unter „Offene Punkte“ und ist vor dem Start von F-31 nachzuziehen.

1. **F-29 sagt nicht alles zu, was das Widget zeigen soll (belegt).** Zugesagt sind am Bedarfsdatensatz: Herkunft des Regens je Tag (F-29 acceptance-3), die Kapazitätsstufe (acceptance-4), ein Grund für erdlose Orte (acceptance-11) und je Folgetag Speicherstand, Bedarf und Herkunft (acceptance-12). Nicht zugesagt: ein Grund „Kübel, Topf, Zelt“ und „Rückfall ohne Kapazität“ (nur mittelbar über die Stufe); ein Merkmal „Regen nicht angerechnet“ (aus `effective_precipitation_mm = 0` nicht ableitbar, `irrigation_demand.py:44`); die rohe Niederschlagsmenge; der Speicherstand für heute (nur mittelbar aus acceptance-5); ET₀, ETc, Liter, Methode und Qualität je Folgetag; Folgetage für Orte ohne Speicher; die Zuordnung der Runs zu einer Zeile des Standorts. Der Satz unter „Offene Punkte“, das Widget zeige „den Grund, den der Bedarfsdatensatz trägt“, stimmt deshalb für Gefäße und für fehlende Kapazität nicht. Für heute vorhanden sind ET₀, ETc, Netto-Bedarf, Liter, Methode und Qualität (`irrigation_demand.py:35-47`).
2. **acceptance-4 hat im Widget keinen Ort (belegt).** acceptance-2 zeigt heute und die Folgetage, acceptance-4 vergleicht einen abgeschlossenen Tag; ob der Regen „dort in die Bilanz eingeht“, hängt an der Überschreibung je Ort, das Widget liegt am Standort. Die Hooks prüfen weder „kein Hinweis, wo Regen nicht zählt“ noch die Kennzeichnung „nicht angerechnet“.
3. **acceptance-6 nennt den falschen Abschnitt (belegt).** „Kein eigener Endpunkt“ (REQ-037 `:463`) steht unter „Autorisierung“ (`:452`), nicht in §6 (`:435`, Abhängigkeiten). Die Standorttypen ohne Balkon stehen auch in `:45`, `:204` und `:347`, die weder dieses Kriterium noch F-29 acceptance-1 nennt; `:509` hat zwei Anwärter. Der Inhalt des Widgets in `:401` (kein Speicherstand, „effektiver“ Niederschlag) ist nicht Gegenstand von acceptance-6.

**10 mm (proceed).** Belegt: Der Wert steht im Review (`:632`) als Produktentscheidung. Dass der Betreiber ihn bestätigt hat, ist die Lesart der Planung („Parameter des Reviews bestätigt“); wörtlich nennt keine Entscheidung die 10 mm.

**Keine Überschneidung (belegt, soweit gelesen).** F-28 acceptance-7 betrifft das vorhandene Vorhersage-Widget des Dashboards (`widgetRegistry.ts:32`, `:45`), eine andere Oberfläche; F-30 hat kein Kriterium zu Widget oder Lese-Endpunkt; F-22, F-23 und F-24 (`draft`) handeln von Dashboards und Pflege-Widgets. Im Code gibt es weder Widget noch Endpunkt.

**Schicksal der acht Befunde des ersten Laufs.** (1) Regen unter Glas: als Text erledigt, der Rest geht in Befund 1 über. (2) REQ-037 `:463`: acceptance-6 ist aufgenommen, besteht fort als Befund 3. (3) F-29 acceptance-12: gilt weiter, in Befund 1 erweitert. (4) `sensor_service.py:462`: unverändert. (5) Review `:632`: laut Planung eingetreten. (6) bis (8) Vorlagen im Code: unverändert.

**Außerhalb von F-31 beobachtet.** REQ-037 `:402` (Gieß-Karten im Pflege-Dashboard mit Badge „regenbedingt verschoben“) deckt weder F-31 acceptance-6 noch F-30 acceptance-6.

**Vom Agenten nicht geprüft (nicht belegt).** Issue #3002 selbst; REQ-037 außerhalb der Trefferzeilen; F-28 ab `:96`, F-30 ab `:101`; F-22 bis F-24 außerhalb der Kriterien; die übrigen Feature-Dateien inhaltlich; ob eine Aufbewahrungsaufgabe Prognose-Datensätze vergangener Tage löscht.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: drift
      target: F-29
      resolution: revisit-after Edit acceptance-2/-4 (Regen zählt unter Glas/Dach nicht)
      evidence: "F-29 acceptance-10 sagt, Regen füllt den Speicher für Gewächshaus und Balkon nicht; das Widget zeigte dort Niederschlag, Speicherstand und den 10-mm-Hinweis ohne Kennzeichnung. Im selben Change nachgezogen."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:463
      resolution: revisit-after Edit (Spec-Kriterium für REQ-037 §4/§6/DoD)
      evidence: "':463 Kein eigener Endpunkt … hat keine eigene Route', ':401 outdoor/greenhouse, 1-3 Tage', ':511 Widget (Standort + Pflege-Dashboard)' widersprechen acceptance-1, Balkon und dem Nicht-Ziel. Als acceptance-6 im selben Change aufgenommen."
    - kind: drift
      target: F-29
      resolution: proceed
      evidence: "F-29 acceptance-12 hält je Folgetag 'Speicherstand, Bedarf und Herkunft des Regens' fest; acceptance-2 will je Folgetag auch ET0, ETc, Liter, Methode und Qualität, die F-29 nicht zusagt."
    - kind: drift
      target: src/backend/app/domain/services/sensor_service.py:462
      resolution: proceed
      evidence: "get_site_weather_forecast filtert today <= forecast_date <= horizon_end; das Paar Messung/Prognose eines abgeschlossenen Tages (acceptance-4) liefert der bestehende Endpunkt nicht, es muss über den Endpunkt aus acceptance-1 kommen."
    - kind: drift
      target: spec/analysis/agrobiology-soil-water-balance-review-3002.md:632
      resolution: revisit-after Betreiberbestätigung von Parameter 15
      evidence: "'>= 10 mm, nur abgeschlossene Tage … nicht gefunden; Produktentscheidung'; F-29 führt Parameter 15 als unbestätigt; acceptance-4 ist mit dem vorgeschlagenen Wert prüfbar."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:160
      resolution: proceed
      evidence: "Lesen für Mitglieder über get_current_tenant plus verify_site_owned (:178) bleibt die Vorlage für acceptance-1; unter src/backend/app/api kein Treffer für irrigation_demand."
    - kind: prior-art
      target: src/frontend/src/pages/standorte/SiteDetailPage.tsx:495
      resolution: proceed
      evidence: "isWeatherRelevantSiteType(current.type) schaltet die Wetter-Sektionen bereits, passend zu enums.py:495 {OUTDOOR, GREENHOUSE, BALCONY}; die Seite ist lazy (AppRoutes.tsx:59); bundle-budget.json:4 steht bei 360."
    - kind: prior-art
      target: src/frontend/src/components/weather/WeatherProvenanceBadge.tsx:15
      resolution: proceed
      evidence: "DATA_KIND_COLOR trennt forecast und observed; für acceptance-3 wiederverwendbar."
```

### Re-run 2026-12-10, dritter Lauf

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. Auslöser: Beschreibung, acceptance-1, -2, -4, -6 und die Hooks sind nach der dritten Betreiberrunde geändert. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag.

**Verdikt des Agenten: kein Gate-Blocker.** Eine Überschneidung (F-30) trägt `proceed`; die Begründung steht unten. Start von F-31: ja, mit zwei Einschränkungen zum Kriterien-Vertrag.

**Die drei Nacharbeiten des zweiten Laufs.** (1) F-29 sagt zu, was das Widget zeigt: weitgehend erledigt, drei Restlücken (unten). (2) acceptance-4 hat einen Ort: erledigt (gestern, je Standort, beide Werte, Entfall-Regel; der Hook prüft alle vier Klauseln). (3) acceptance-6 nennt die richtigen Abschnitte: erledigt, alle sieben Zeilen stimmen (`:45` in §1, `:204` in §2.2, `:401` in §4, `:442` in §6, `:463` unter „Autorisierung“, `:509` und `:511` in der Definition of Done). Erledigt sind auch die Befunde zu Review `:632` (die 10 mm sind wörtlich bestätigt) und zum Ort von acceptance-4.

**Kriterien-Vertrag (nicht sperrend für `ready`, vor dem Start von acceptance-4 zu klären).**

1. **„Vorhergesagte Regenmenge von gestern“ ist nicht festgelegt (belegt).** `upsert_daily` ist idempotent je Standort, Tag und Quelle (`weather_forecast_repository.py:20-28`), jeder Abruf schreibt alle gelieferten Tage neu (`weather_tasks.py:244-246`), Open-Meteo liefert ab heute sieben Tage (`open_meteo_weather_adapter.py:67`). Der Datensatz von gestern bleibt erhalten, enthält aber den Stand des letzten Abrufs am Tag selbst, nicht die Morgenprognose. Nicht geregelt sind außerdem: kein Messwert oder kein Prognose-Datensatz für gestern, zwei Prognose-Datensätze nach einem Quellenwechsel, lokaler Tag gegen UTC-Tag (`sensor_service.py:458-464` rechnet mit dem UTC-Datum; F-28 acceptance-4 bindet den Tag an `Site.timezone`).
2. **acceptance-1 bündelt drei Prüfungen** (Durchreichen der F-29-Angaben, Wertepaar von gestern, Autorisierung). Vom Agenten als hinnehmbar eingestuft.

**Restlücken F-29 → F-31 (belegt, Nacharbeit).** L1: Den Speicherstand für heute sagt F-29 nur mittelbar zu (acceptance-5, -9), acceptance-12 nennt ihn „je Folgetag“. L2: Methode und Qualität je Folgetag sagt F-29 nicht zu; acceptance-2 lässt offen, ob einmal je Widget oder je Tag. L3: Der Bedarfsdatensatz hängt am Run (`irrigation_demand.py:32`), Stufe, Grund und Regenexposition am Ort; kein Kriterium sagt, was ein Run über mehrere Orte trägt und ob das Widget je Run einen Block zeigt. L4: Die Entfall-Regel in acceptance-4 hat für einen Standort ohne Run kein definiertes Ergebnis (`irrigation_tasks.py:96-98`).

**Überschneidung mit F-30 (overlap, proceed) — Begründung.** F-31 acceptance-6 und F-30 acceptance-6 ändern beide die Zeile `irrigation_demands` im Abschnitt „Autorisierung“ von REQ-037 (`:463`), aber verschiedene Aussagen darin. F-31 ersetzt „Kein eigener Endpunkt“ und „Das Widget … hat keine eigene Route“ durch den Lese-Endpunkt und passt die Spalte „Lesen“ an; F-30 ersetzt „gelesen vom `CareReminderEngine`“ durch den Leser, der die Verschiebung auslöst. Keines der beiden Features baut, was das andere beschreibt, die Aussagen widersprechen sich nicht, und alle übrigen Zeilen der beiden Kriterien sind verschieden (`:401`/`:402`, `:441`/`:442`, `:509`/`:510`). Ein gemeinsames Kriterium wäre schlechter, weil jedes Feature dann Spec-Text für nicht gebautes Verhalten prüfen müsste. Das Risiko liegt im Vollzug: Das zweite Feature darf den Satzteil des ersten nicht zurücksetzen, und jeder Spec-Diff-Hook prüft nur seinen Satzteil. In der Reihenfolge F-31 vor F-30 ändert F-30 die Zeile auf dem Stand, den F-31 hinterlässt.

**Keine weitere Überschneidung (belegt, soweit gelesen).** F-28 acceptance-7 betrifft das Vorhersage-Widget (andere Komponente, gemeinsam nur das Badge); F-22, F-23 und F-24 haben kein Kriterium zu Wasser, Regen oder Standort-Detailseite. Die Vorlagen im Code sind unverändert.

**Weitere Beobachtungen.** Der Satz unter „Risks“ („vorher nur mit dem Lese-Endpunkt baubar“) widersprach dem neuen acceptance-1 und ist in diesem Change berichtigt (kein Kriterium). Horizont: REQ-037 `:401` sagt „1–3 Tage“, F-29 acceptance-12 „drei Tage“; ob das Widget drei oder vier Tage zeigt, legt kein Kriterium fest. REQ-037 `:402` (F-30) und `:511` (F-31) betreffen beide das Pflege-Dashboard, das es als Seite nicht gibt. Im Hook zu acceptance-6 fehlt `:152` (Docstring in §2.2).

**Vom Agenten nicht geprüft (nicht belegt).** Adapter für DWD, OpenWeatherMap und NASA POWER (ob sie vergangene Tage liefern und den Datensatz von gestern überschreiben); ob Bedarfsdatensätze vergangener Tage erhalten bleiben; was `get_current_tenant` einem Nicht-Mitglied antwortet; REQ-037 vor `:396` außer Trefferzeilen; REQ-045, REQ-046, REQ-053; F-28 ab `:110`; F-36 und die übrigen Feature-Dateien inhaltlich; Roadmap und Sprint-Datei; Issue #3002.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: drift
      target: F-29
      resolution: revisit-after Edit F-29 acceptance-4/-10/-12 (Angaben am Bedarfsdatensatz) oder F-31 acceptance-1/-2
      evidence: "soil-water-balance.md:77 sagt nur 'nennt die verwendete Stufe', :84 einen Grund nur für erdlose Orte, :83 kein Merkmal 'Regen angerechnet' am Datensatz, :85 je Folgetag nur Speicherstand, Bedarf und Herkunft; water-balance-widget.md:65 und :229 setzen Grund, Kennzeichnung und acht Werte je Tag voraus."
    - kind: drift
      target: project/features/water-balance-widget.md:67
      resolution: revisit-after Edit acceptance-4 (welche abgeschlossenen Tage, wo der Hinweis steht, je Run oder je Standort)
      evidence: "acceptance-2 (:65) zeigt 'heute und die Folgetage', acceptance-4 (:67) vergleicht 'an einem abgeschlossenen Tag'; die Bedingung 'sofern der Regen dort in die Bilanz eingeht' hängt an der Überschreibung je Ort (soil-water-balance.md:83), das Widget liegt am Standort. Die Hooks (:74, :76) prüfen die neuen Klauseln nicht."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:463
      resolution: revisit-after Edit acceptance-6 (Abschnittsangabe und Umfang)
      evidence: ":463 steht unter '## Autorisierung' (:452), nicht in §6 '## 6. Abhängigkeiten' (:435); nur outdoor/greenhouse auch in :45 (§1), :204 (§2.2), :347 (§3.3), :442 (§6), :509 (DoD); :401 nennt '1-3 Tage' und 'effektiven Niederschlag' ohne Speicherstand."
    - kind: drift
      target: src/backend/app/domain/services/sensor_service.py:462
      resolution: proceed
      evidence: "'today <= record.forecast_date <= horizon_end' steht unverändert an :462; das Paar Messung/Prognose eines abgeschlossenen Tages muss über den Endpunkt aus acceptance-1 kommen."
    - kind: drift
      target: spec/analysis/agrobiology-soil-water-balance-review-3002.md:632
      resolution: proceed
      evidence: ":632 '>= 10 mm, nur abgeschlossene Tage | nicht gefunden; Produktentscheidung'; die Bestätigung steht als Lesart der Planung in soil-water-balance.md ('Parameter 1 bis 15') und hier unter 'Offene Punkte'; die 10 mm sind in keiner Entscheidung wörtlich genannt."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:160
      resolution: proceed
      evidence: "GET /sites/{site_key}/weather-forecast mit get_current_tenant (:163) und verify_site_owned (:178); unter src/backend/app/api kein Treffer für irrigation_demand."
    - kind: prior-art
      target: src/frontend/src/pages/standorte/SiteDetailPage.tsx:495
      resolution: proceed
      evidence: "isWeatherRelevantSiteType(current.type) an :495, Sektionen nur mit GPS (:496-506); enums.py:495 {OUTDOOR, GREENHOUSE, BALCONY}; AppRoutes.tsx:59 lazy; bundle-budget.json:4 = 360."
    - kind: prior-art
      target: src/frontend/src/components/weather/WeatherProvenanceBadge.tsx:15
      resolution: proceed
      evidence: "DATA_KIND_COLOR mit forecast/observed/reanalysis (:15-19); Props source, dataKind, isCurrentConditions (:21-26)."
```

### Re-run 2026-12-10, vierter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen. Auslöser: acceptance-1 und -4 und ihre Hooks sind nach der vierten Betreiberrunde geändert (Prognosestand des letzten Abrufs, Uhrzeit). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`.

**Verdikt des Agenten: kein Gate-Blocker; Start von F-31 möglich (nach F-28 und F-29); keine offene Betreiberentscheidung sperrt.** Vor acceptance-2 sind L3 und die neue Lücke „Regen im Rückfall“ nachzuziehen, vor acceptance-4 die Tagesgrenze des Abrufs; alle drei sind Entwurfsarbeit ohne Betreiber.

**Kriterien-Vertrag:**

1. **acceptance-4 ist für eine Quelle bestimmt (belegt).** Der „Zeitpunkt des letzten Abrufs“ ist `fetched_at` des Prognose-Datensatzes von gestern (`weather.py:53`, `weather_forecast_repository.py:26-28`).
2. **Tagesgrenze nicht bestimmt (belegt).** „An diesem Tag“ gilt nur, wenn der Adapter ab dem lokalen Heute liefert: Open-Meteo ja (`open_meteo_weather_adapter.py:66-67`), DWD ab dem UTC-Heute (`dwd_weather_adapter.py:157`); bei DWD kann der Datensatz von „gestern“ nach lokaler Mitternacht noch überschrieben werden.
3. **Quellenwechsel (belegt, Entwurfsarbeit).** Zwei Datensätze, zwei `fetched_at`; F-28 acceptance-3 schließt inaktive Quellen nur für den Bedarf aus.
4. **Prüfbarkeit (belegt).** acceptance-1 ist prüfbar und bündelt jetzt vier Prüfungen. acceptance-4 ist im Widget prüfbar; „lokaler Tag“ und „letzter Abruf“ prüft kein Hook serverseitig. Ob die Uhrzeit in Standort- oder Browserzeit erscheint: nicht belegt.
5. **Falscher Hinweis ohne zweiten Helfer (belegt).** Ohne „Regen gestern“ bleibt der zuletzt gelesene Messwert des Vortags stehen (F-28 acceptance-8); Regen danach erzeugt einen Hinweis, obwohl die Prognose stimmte. In diesem Change unter „Risks“ ergänzt (kein Kriterium).
6. **L1 bis L4 des dritten Laufs bestehen alle;** der Horizont (drei oder vier Tage) bleibt offen. Neu: Welche Regenmenge die Zeile „heute“ eines Orts im Rückfall zeigt (Summe aus Vortag und heute oder nur heute), sagt kein Kriterium.
7. **F-36:** Die Klammer in acceptance-1 ist abschließend formuliert; der Endpunkt muss die Felder aus F-36 nicht tragen. Gibt er den ganzen Datensatz heraus, kommen sie stillschweigend mit; der Hook legt keine Feldliste fest.

**Überschneidung mit F-30 (overlap, proceed) — Begründung.** Beide Kriterien ändern REQ-037 `:463` und jetzt auch `:509`, aber verschiedene Aussagen: F-31 ersetzt „Kein eigener Endpunkt“ samt Spalte „Lesen“ und ergänzt Balkon; F-30 ersetzt den Leser `CareReminderEngine` und den Zeitplan. Kein Feature baut, was das andere beschreibt, und die Aussagen widersprechen sich nicht. Ein gemeinsames Kriterium wäre schlechter, weil jedes Feature dann Spec-Text für nicht gebautes Verhalten prüfen müsste. Das Risiko liegt im Vollzug: Das zweite Feature darf den Satzteil des ersten nicht zurücksetzen; bei F-31 vor F-30 ändert F-30 auf dem Stand von F-31.

**Vom Agenten nicht geprüft (nicht belegt).** Das Fenster von OpenWeatherMap; die Antwort von `get_current_tenant` für Nicht-Mitglieder; die Aufbewahrung von `weather_forecasts` und von Bedarfsdatensätzen; REQ-037 `:45` und `:204` (nur Trefferzeilen), §3.3; die Frontend-Vorlagen in diesem Lauf; F-22 bis F-24 und die übrigen Feature-Dateien inhaltlich; Roadmap, Sprint-Datei, Issue #3002.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: drift
      target: F-29
      resolution: revisit-after Edit F-29 acceptance-12 (Speicherstand für heute; Methode/Qualität je Folgetag) und Festlegung Run-zu-Ort in F-29 oder F-31 acceptance-2
      evidence: "soil-water-balance.md:100 sagt Speicherstand nur 'je Folgetag' zu, für heute nur mittelbar (:93, :97); Methode und Qualität je Folgetag fehlen dort, water-balance-widget.md:65 zeigt sie. Der Datensatz hängt am Run (irrigation_demand.py:32, irrigation_tasks.py:100-101), Stufe, Grund und Regenexposition am Ort (soil-water-balance.md:92, :98); kein Kriterium sagt, wie ein Run über mehrere Orte eine Zeile bekommt."
    - kind: drift
      target: src/backend/app/data_access/arango/weather_forecast_repository.py:20
      resolution: revisit-after Festlegung in acceptance-4 (welcher Prognosestand gilt; kein Hinweis ohne Mess- oder Prognosewert)
      evidence: "upsert_daily ist idempotent je (site_key, forecast_date, source) (:20-28, :37-44); weather_tasks.py:244-246 schreibt bei jedem Abruf alle gelieferten Tage, Open-Meteo liefert ab heute sieben Tage (open_meteo_weather_adapter.py:67). Der Datensatz von gestern bleibt erhalten, enthält aber den Stand des letzten Abrufs am Tag selbst, nicht die Morgenprognose."
    - kind: drift
      target: project/features/water-balance-widget.md:263
      resolution: revisit-after Edit Risks (acceptance-1 ist nicht mehr vor F-29 baubar)
      evidence: ":263 'vorher nur mit dem Lese-Endpunkt (acceptance-1) baubar'; acceptance-1 (:64) und sein Hook (:73) verlangen jetzt Stufe, Grund, 'angerechnet', Speicherstand und Folgetage aus F-29 sowie das Wertepaar von gestern aus F-28."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "water-balance-widget.md:69 und rain-deferred-watering-reminder.md:100 nennen beide den Abschnitt 'Autorisierung' von REQ-037, die Hooks beide :463 (:78 bzw. :112). Verschiedene Satzteile derselben Tabellenzeile; Begründung in den Consistency notes."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:463
      resolution: proceed
      evidence: "Abschnittsangaben in acceptance-6 stimmen: :45 in §1 (:23), :204 in §2.2 (:143), :401 in §4 (:399), :442 in §6 (:435), :463 unter 'Autorisierung' (:452), :509 und :511 in der Definition of Done (:503). Nicht im Hook: :152 (Docstring in §2.2, 'Outdoor-/Gewaechshaus-Standort')."
    - kind: drift
      target: src/backend/app/domain/services/sensor_service.py:462
      resolution: proceed
      evidence: "'today <= record.forecast_date <= horizon_end' unverändert (:458-464, UTC-Datum); das Wertepaar von gestern kommt nur über den Endpunkt aus acceptance-1. 'Gestern' ist in acceptance-4 nicht an Site.timezone gebunden (F-28 acceptance-4, site-rain-sensor.md:87)."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:160
      resolution: proceed
      evidence: "GET /sites/{site_key}/weather-forecast mit get_current_tenant (:163) und verify_site_owned (:178) unverändert; unter src/backend/app/api kein Treffer für irrigation_demand/IrrigationDemand."
    - kind: prior-art
      target: src/frontend/src/pages/standorte/SiteDetailPage.tsx:495
      resolution: proceed
      evidence: "isWeatherRelevantSiteType(current.type) an :495, Sektionen nur mit GPS (:496-506) unverändert; in src/frontend/src kein Treffer für waterBalance/Wasserbilanz/irrigationDemand."
    - kind: prior-art
      target: src/frontend/src/components/weather/WeatherProvenanceBadge.tsx:15
      resolution: proceed
      evidence: "DATA_KIND_COLOR forecast/observed/reanalysis (:15-19), Props source, dataKind, isCurrentConditions, size (:21-26) unverändert."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker; drei `revisit-after` (Zeilenanker zu REQ-037 v1.4, mehrere eingeschaltete Prognosequellen, Run über mehrere Orte). Alle drei sind in `955e146e9` behandelt. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, keine Betreiberfrage sperrt den Start; alle sieben Anker stimmen gegen REQ-037 v1.4.

Nacharbeit beim Feature-Start (nicht mehr geprüft): der Zwei-Quellen-Fall gehört in den Service-Hook von acceptance-1; acceptance-2 – für welchen Tag „kein Bedarfsdatensatz“ gilt und die Zeile „heute“ mit nur einer Regenmenge; der Docstring REQ-037 `:185` im Hook zu acceptance-6. Offen und nicht blockierend (Betreiber): Kc-Herkunft und Vermerke im Widget.

Nicht geprüft: die Wetter-Adapter, die Frontend-Vorlagen, REQ-045, REQ-046, REQ-053, das Review, 31 Feature-Dateien, die Aufbewahrung der Datensätze.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "water-balance-widget.md:73 (Hook :82) und rain-deferred-watering-reminder.md:108 (Hook :120) ändern beide REQ-037 :463 (Abschnitt 'Autorisierung') und jetzt auch :509 (Definition of Done): F-31 die Standorttypen 'outdoor/greenhouse', F-30 den Zeitplan 'täglich um 06:40 UTC'."
      rationale: "Zwei gemeinsame Zeilen, je verschiedene Satzteile; kein Feature baut, was das andere beschreibt. Der dritte Lauf nannte :509/:510 noch als getrennt, das stimmt für :509 nicht mehr. Absatz in den Consistency notes."
    - kind: drift
      target: F-36
      resolution: revisit-after Betreiberentscheidung, ob das Widget Kc-Herkunft, 'Stufe angenommen', 'unbelegt' und 'Freiland-Kc' zeigt
      evidence: "species-kc-plant-type-stage.md:108-109 legt vier Angaben an den Bedarfsdatensatz, :179 fragt nach dem Widget; water-balance-widget.md:68 zählt nur F-29-Angaben auf. kc_used und kc_source stehen schon heute am Modell (irrigation_demand.py:41-42) und fehlen in der Aufzählung. Kein Kriterium von F-36 betrifft Endpunkt oder Widget, deshalb keine Überschneidung."
    - kind: drift
      target: F-29
      resolution: revisit-after Edit F-29 acceptance-12 (Speicherstand für heute; Methode/Qualität je Folgetag) und Festlegung Run-zu-Ort in F-29 oder F-31 acceptance-2
      evidence: "soil-water-balance.md:92 hält 'je Folgetag ET0, ETc, Niederschlag mit Herkunft, Speicherstand und Netto-Bedarf' fest, weder Methode/Qualität noch den Speicherstand für heute; water-balance-widget.md:69 zeigt beides. Der Datensatz hängt am Run (irrigation_demand.py:32), Stufe, Grund und Regenexposition am Ort. L1 bis L3 des dritten Laufs bestehen unverändert."
    - kind: drift
      target: project/features/soil-water-balance.md:84
      resolution: revisit-after Edit acceptance-2/-3 (welche Regenmenge die Zeile 'heute' eines Orts im Rückfall zeigt)
      evidence: "soil-water-balance.md:84: im Rückfall zählen die Summe des abgeschlossenen Vortags und der am laufenden Tag gemessene Regen zusammen; :90 hält 'je Tag die … Regenmenge' fest. water-balance-widget.md:69 zeigt für solche Orte 'nur den heutigen Tag', :70 ein Herkunftskennzeichen je Tag. Ob die Zeile die Summe aus zwei Tagen oder nur den Wert von heute trägt, sagt kein Kriterium. Neu durch die Änderung an F-29."
    - kind: prior-art
      target: src/backend/app/domain/models/weather.py:53
      resolution: proceed
      evidence: "fetched_at steht am Tagesdatensatz; jeder Adapter setzt es je Abruf (open_meteo_weather_adapter.py:84, :104), upsert_daily ersetzt den Datensatz je (site_key, forecast_date, source) (weather_forecast_repository.py:26-28). Der bestehende Wetter-Endpunkt gibt es nicht heraus (sensor_service.py:484-495). Der Befund 'welcher Prognosestand gilt' des dritten Laufs ist damit erledigt."
    - kind: drift
      target: src/backend/app/data_access/external/dwd_weather_adapter.py:157
      resolution: revisit-after Festlegung im REQ-037-Text (acceptance-6) und Ergänzung der Hooks zu acceptance-1/-4
      evidence: "DWD fragt ab today_utc() (:157), Open-Meteo ab dem lokalen Tag (open_meteo_weather_adapter.py:66-67). Bei DWD kann der Datensatz von 'gestern' nach lokaler Mitternacht noch überschrieben werden; die Uhrzeit läge dann am Folgetag. Nach einem Quellenwechsel liegen zwei Datensätze mit je eigenem fetched_at vor (collections.py:2812). Kein Hook prüft Tagesgrenze, Quellenwechsel oder den Ausschluss von data_kind 'reanalysis' (nasa_power_weather_adapter.py:148)."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:95
      resolution: revisit-after Edit acceptance-4 (Standort ohne Run)
      evidence: "Ohne Run wird der Standort übersprungen (:95-98), es entsteht kein Bedarfsdatensatz; die Entfall-Regel 'an keinem Ort Regen angerechnet' (water-balance-widget.md:71) hat dafür kein Ergebnis, ebenso offen, ob acceptance-1 das Wertepaar von gestern dann liefert. L4 besteht."
    - kind: prior-art
      target: src/backend/app/api/v1/tenant_scoped/weather/tenant_router.py:160
      resolution: proceed
      evidence: "GET /sites/{site_key}/weather-forecast mit get_current_tenant (:163) und verify_site_owned (:178) unverändert; 0 Treffer für irrigation_demand/IrrigationDemand unter src/backend/app/api, 0 für waterBalance/Wasserbilanz unter src/frontend/src. sensor_service.py:458-462 filtert weiter ab dem UTC-Heute."
```

## Risks

- Stufe, Grund, „angerechnet“, Speicherstand und Folgetage kommen aus F-29, das Wertepaar von gestern aus F-28; F-31 steht in der Reihenfolge nach beiden und ist vorher nicht baubar, auch der Lese-Endpunkt (acceptance-1) nicht.
- Die „vorhergesagte Regenmenge von gestern“ (acceptance-4) ist der Stand des letzten Prognoseabrufs an diesem Tag, nicht die Morgenprognose (Betreiberentscheidung 2026-12-10, vierte Runde). Der Hinweis erscheint deshalb seltener und vergleicht nicht mit der Prognose, auf die sich der Nutzer morgens verlassen hat; das Widget nennt dafür die Uhrzeit des Abrufs.
- Ohne den zweiten Helfer „Regen gestern“ (F-28 acceptance-8) bleibt als Messwert des Vortags der zuletzt gelesene Stand stehen; Regen danach fehlt im Wertepaar, und der Hinweis kann erscheinen, obwohl die Prognose stimmte (vierter Konsistenzlauf, 2026-12-10).
- Die Tagesgrenze des Prognoseabrufs ist je Quelle verschieden (Open-Meteo lokaler Tag, DWD UTC-Tag, `dwd_weather_adapter.py:157`): Bei DWD kann der Datensatz von „gestern“ nach lokaler Mitternacht noch überschrieben werden. acceptance-4 nimmt dann diesen letzten Stand und nennt Datum und Uhrzeit (Festlegung der Planung, fünfte Runde); der Vergleich läuft damit bei DWD gegen einen Wert, der schon einen Teil des Tages als Rückblick kennt, und der Hinweis erscheint dort seltener. Der REQ-037-Text hält die Regel fest (acceptance-6).

## References

- Issue #3002, roadmap item R-27, REQ-037 §4
- `project/requirements/measured-rain-soil-water-balance.md` (R5, R8)
- Depends on F-29 (store level, following days) — recorded by the consistency re-run 2026-11-27

## Offene Betreiberentscheidungen (Re-run 2026-11-27)

_Stand 2026-12-10: Die drei Punkte sind in die Kriterien übernommen (Nicht-Ziel in der Beschreibung, Schwelle in acceptance-4, Bindung an F-29 in acceptance-2); siehe „Offene Punkte (Stand 2026-12-10)“. Der Text unten bleibt als Stand vom 2026-11-27 stehen._

Keine Entscheidung blockiert F-31. Festzuhalten sind:

- **Nicht-Ziel: kein Dashboard-Widget.** F-31 liegt auf der Standort-Detailseite (REQ-037 §4) und erweitert die Widget-Registry des Dashboards nicht (`src/frontend/src/components/dashboard/widgetRegistry.ts:42`). Ein Dashboard-Widget träfe F-22, F-23 und F-24 (alle `draft`).
- **Schwelle für acceptance-4 („starke Abweichung“ zwischen Messung und Prognose).** Heute gibt es keine Schwelle; sie ist Parameter 15 des agrarbiologischen Reviews von F-29 und wird dort mit bestätigt.
  - **Schwelle aus dem Review übernehmen:** acceptance-4 wird erst mit dem bestätigten Wert prüfbar.
  - **Ohne Schwelle:** Das Kriterium bleibt nicht testbar.
- **Stand vor F-29 (acceptance-2).** Heute schreibt der Task nur den Bedarf von heute (`irrigation_tasks.py:156`); Speicherstand und Folgetage gibt es erst mit F-29.
  - **An F-29 binden:** Das Widget zeigt Speicherstand und die nächsten Tage, kommt aber erst nach F-29.
  - **Tagesbilanz von heute festschreiben:** Das Widget ist vor F-29 lieferbar und zeigt nur den heutigen Tag.

## Betreiberentscheidungen 2026-12-10 (dritte Runde)

- **Die Schwelle von 10 mm ist bestätigt** (acceptance-4, Review §7 Nr. 15). Damit sind auch die übrigen Parameter des Reviews ausdrücklich bestätigt, einschließlich „Balkon zählt nicht“ (F-29 acceptance-10); die Lesart der Planung aus der zweiten Runde ist vom Betreiber gedeckt.

Im selben Change ohne Betreiber nachgezogen (die drei Nacharbeiten des zweiten Konsistenzlaufs): (a) F-29 sagt jetzt die Angaben zu, die das Widget zeigt (Grund im Rückfall in acceptance-4, Regenmenge und „angerechnet“ in acceptance-10, Werte je Folgetag in acceptance-12), und acceptance-1 reicht sie durch; Orte ohne Speicher zeigen nur den heutigen Tag. (b) acceptance-4 nennt den Tag (gestern), den Ort des Hinweises (am Standort, weil Messung und Prognose am Standort hängen) und wann er entfällt; die Hooks prüfen das. (c) acceptance-6 nennt den Abschnitt „Autorisierung“ statt §6 für den Endpunkt und nimmt §1 (`:45`), §2.2 (`:204`) und den Widget-Inhalt in §4 (`:401`) auf.

Festlegung der Planung zu (b), nicht vom Betreiber entschieden und vor dem Start von acceptance-4 widerrufbar: Der Hinweis gilt je Standort und für den letzten abgeschlossenen Tag.

## Betreiberentscheidungen 2026-12-10 (vierte Runde)

- **Prognosestand in acceptance-4.** Verglichen wird der gespeicherte Stand des letzten Abrufs des Tages; das Widget nennt dessen Uhrzeit. Ein zusätzlich festgehaltener Morgenwert wird nicht gebaut.

Im selben Change ohne Betreiber festgelegt, wie in den offenen Punkten der dritten Runde angekündigt, und vor dem Start von acceptance-4 widerrufbar: kein Hinweis ohne Mess- oder ohne Prognosewert; „gestern“ ist der lokale Tag des Standorts. acceptance-1 liefert den Zeitpunkt des Abrufs mit.

## Festlegungen der Planung 2026-12-10 (fünfte Runde)

Der Betreiber hat die mechanische Nacharbeit aus den Konsistenzläufen an die Planung übertragen. Festlegungen der Planung, jeweils die engere Lesart, vor dem Start des jeweiligen Kriteriums widerrufbar:

- **Tagesgrenze des Prognoseabrufs (acceptance-4, acceptance-1).** Verglichen wird der Datensatz der aktiven Quelle mit dem Datum des lokalen Vortags in seinem zuletzt gespeicherten Stand, auch wenn eine UTC-Quelle (DWD) ihn nach lokaler Mitternacht noch überschrieben hat; der Hinweis nennt Datum und Uhrzeit in der Zeitzone des Standorts. Inaktive Quellen und Reanalyse-Daten zählen nicht.
- **Standort ohne Run (acceptance-2, acceptance-4).** Leerzustand, kein Hinweis.
- **Zeile „heute“ im Rückfall (acceptance-2).** Beide Regenmengen des Datensatzes getrennt (F-29 acceptance-4).
- **Kc-Angaben aus F-36 gehören nicht zur zugesagten Antwort (acceptance-1).** Planungsstand zur offenen, nicht blockierenden Frage; bei „ja“ des Betreibers ändern sich acceptance-1/-2.

## Offene Punkte (Stand 2026-12-10, nach der fünften Runde)

Keine offene Betreiberentscheidung blockiert den Start von F-31.

- **Herkunft des Kulturkoeffizienten im Widget (aus F-36) — offen, nicht blockierend.** Planungsstand: nicht in F-31.
- **Run über mehrere Orte — erledigt.** Ein Run liegt an höchstens einem Ort (`planting_run.py:124`); ohne Ort entsteht kein Bedarfsdatensatz (Leerzustand); Stufe, Grund und Regenexposition folgen diesem Ort (F-29).
- **Drei oder vier Zeilen.** Das Widget zeigt heute und die Folgetage, die F-29 acceptance-12 festhält; die Zahl folgt dem Horizont dort und ist hier nicht eigens festgelegt.
- **Ort des Widgets (acceptance-6).** REQ-037 nennt in der Definition of Done „Standort + Pflege-Dashboard“ (`:551`); diese Datei baut nur das Widget der Standort-Detailseite. acceptance-6 zieht die Spec nach dem nach, was gebaut ist.
- **Bindung an F-29 (acceptance-2).** Das Widget zeigt Speicherstand und Folgetage und kommt nach F-29; Speicherstand für heute und Methode/Qualität je Folgetag sagt F-29 acceptance-12 seit der fünften Runde zu.

## Festlegungen der Planung nach dem fünften Prüflauf (2026-12-10, widerruflich)

- **Mehrere eingeschaltete Prognosequellen (acceptance-4).** Es gilt der Datensatz der Quelle mit der höchsten Priorität, wie in F-28 acceptance-3.
- **Leerzustand (acceptance-2).** Er hängt am fehlenden Bedarfsdatensatz, nicht am fehlenden Run.

## Start 2026-12-26

Gestartet im Rahmen des Backlog-Laufs vom 2026-12-26. F-28, F-36 und F-29 sind
`done` und liegen auf `develop` (`770895081`); Sprint 6 und R-27 bleiben `active`. Die
Kriterien sind unverändert. Der Zwei-Quellen-Fall aus dem Hook zu acceptance-4
liegt im Service-Test, weil die Auswahl auf dem Server fällt (Nacharbeit aus dem
Konsistenzlauf).

## Abschluss 2026-12-26

F-31 ist auf dem Branch `feat/water-balance-widget` umgesetzt; der PR steht noch aus. Alle sechs Kriterien sind belegt, acceptance-1 mit der Lesart unten. Sprint 6 bleibt `active` (F-30 ist `ready`). #3002 bleibt offen: F-31 ist nur ein Teil davon.

**Belege zu den Hooks.** Lokal liefen die in den Hooks genannten Backend-Unit-, API- und Frontend-Tests grün. Für die Auswahl von Tag, Quelle und Datensatz, die Eigentumsprüfung, die 10-mm-Schwelle und die Standorttypen ist gezeigt, dass die Tests ohne die jeweilige Regel rot sind.

**Nicht oder nur durch Lesen belegt:**

- Der Integrationstest der neuen Abfrage (`TestTheSiteList`) lief lokal nicht, weil keine ArangoDB erreichbar war; er läuft erst in der CI.
- **acceptance-6** ganz: Abgleich des Spec-Texts mit dem Code.
- **acceptance-5, mobil:** Der Test prüft, dass es keine Tabelle gibt und jede Tageskarte auf dem Telefon die volle Breite nimmt. Im Browser und gegen das laufende Backend ist das Widget nicht geprüft.

**Lesarten und technische Festlegungen der Umsetzung (dem Betreiber vorzulegen, widerruflich):**

- **acceptance-1, „Fremde erhalten 404“:** Der Standort eines anderen Mandanten antwortet wie ein unbekannter mit 404. Wer nicht Mitglied des adressierten Mandanten ist, erhält 403 aus der gemeinsamen Mandantenprüfung, wie auf jeder Mandanten-Route; F-31 ändert diese Prüfung nicht.
- **acceptance-2, Leerzustand:** Er hängt am tatsächlichen Datensatz von heute (UTC). Zwischen 00:00 UTC und der ersten Berechnung des Tages ist das Widget leer; weder der Datensatz von gestern noch der gestern vorausgerechnete Folgetag ersetzt ihn. „Heute“ kann um Mitternacht vom lokalen Datum des Standorts abweichen.
- Der Task schreibt auch für abgeschlossene Durchläufe Bedarfsdatensätze. Das Widget zeigt sie zuletzt und hinter einer Schaltfläche, solange es andere gibt.
- **acceptance-3:** Der Datensatz hält zur Regenmenge keine Quelle fest; die Kennzeichnung nennt deshalb nur gemessen oder vorhergesagt. Ein Tag ohne Wetterwert (`gap`) trägt keine der beiden.
- **acceptance-4:** Die Quelle wird vor ihrer Menge gewählt, wie in F-28: Hat die Prognose der höchsten Priorität keine Regenmenge, gibt es keinen Prognosewert. Ohne Quellenkonfiguration ist keine Quelle ausgeschlossen. Den Vergleich mit 10 mm rechnet das Widget, auf 0,01 mm gerundet.
- Das Widget erscheint auch ohne GPS-Koordinaten; der Leerzustand nennt sie als Voraussetzung.
- Nicht in der Antwort: Kc-Angaben, angerechnetes Gießen, Vermerke zur Bilanz und der erste Tag mit Bedarf.
