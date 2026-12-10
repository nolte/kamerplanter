---
id: F-31
title: Wasserbilanz-Widget mit gemessenem Regen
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
---

## Description

REQ-037 sieht auf der Standort-Detailseite ein Widget „Wasserbilanz“ vor, das
es nicht gibt; auch einen Endpunkt zum Lesen des Gießbedarfs gibt es nicht.
Nutzer sehen deshalb nicht, warum Kamerplanter zum Gießen rät oder nicht.

Nach dieser Änderung zeigt das Widget für wetterrelevante Standorte (Outdoor,
Gewächshaus, Balkon) den heutigen Tag und die Folgetage der Vorausrechnung
(F-29) mit ET₀, ETc, Niederschlag, Speicherstand und Netto-Bedarf (mm und
Liter), die verwendete Methode und je Tag, ob der Niederschlag gemessen oder
vorhergesagt ist. Weichen Messung und Prognose stark voneinander ab, weist es
darauf hin, ohne einen Wert zu ändern. Das Widget liegt auf der
Standort-Detailseite; ein Dashboard-Widget ist es nicht.

## Acceptance criteria

- [ ] **acceptance-1** Ein mandantengebundener Lese-Endpunkt liefert den Gießbedarf eines Standorts je Run und Tag; Mitglieder des Mandanten dürfen lesen, Fremde erhalten 404.
- [ ] **acceptance-2** Das Widget auf der Standort-Detailseite wetterrelevanter Standorte (Outdoor, Gewächshaus, Balkon) zeigt für heute und die Folgetage der Vorausrechnung aus F-29 je Tag ET₀, ETc, Niederschlag, Speicherstand, Netto-Bedarf in mm und Litern sowie Methode und Qualität. Für einen Ort ohne Speicher (erdlose Kultur, Kübel, Töpfe und Zelte, Rückfall ohne Kapazität) sagt es, warum kein Speicherstand erscheint; wo Regen nicht zählt (unter Glas oder Dach, F-29 acceptance-10), kennzeichnet es den Niederschlag als nicht angerechnet.
- [ ] **acceptance-3** Je Tag ist erkennbar, ob der Niederschlag gemessen oder vorhergesagt ist (gleiche Kennzeichnung wie `WeatherProvenanceBadge`).
- [ ] **acceptance-4** Weichen Messung und Prognose an einem abgeschlossenen Tag um mindestens 10 mm voneinander ab (Review §7 Nr. 15, z. B. 0 mm gemessen gegen 20 mm vorhergesagt), zeigt das Widget einen Hinweis, sofern der Regen dort in die Bilanz eingeht; keiner der Werte wird automatisch korrigiert.
- [ ] **acceptance-5** Leer-, Lade- und Fehlerzustand sind gestaltet; das Widget ist mobil ohne horizontales Scrollen lesbar; Beschriftungen DE + EN.
- [ ] **acceptance-6** REQ-037 (§4, §6 und die Definition of Done) beschreibt den Lese-Endpunkt, die Standorttypen einschließlich Balkon und den Ort des Widgets so, wie sie gebaut sind.

## Test hooks

- **acceptance-1** — API tests: member read, foreign tenant 404 — pending
- **acceptance-2** — vitest on the widget with a multi-day payload (today + look-ahead days); shown for outdoor, greenhouse and balcony sites, hidden for indoor sites; reason text for a location without a balance — pending
- **acceptance-3** — vitest: observed vs. forecast badge per day — pending
- **acceptance-4** — vitest with diverging measured/forecast series: hint at 10 mm on a completed day, none below it, none for the current day — pending
- **acceptance-5** — vitest empty/loading/error + mobile breakpoint; i18n completeness check — pending
- **acceptance-6** — spec diff review of REQ-037 (`:401`, `:463`, `:511`) — pending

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

## Risks

- Speicherstand und Folgetage kommen aus F-29; F-31 steht in der Reihenfolge nach F-29 und ist vorher nur mit dem Lese-Endpunkt (acceptance-1) baubar.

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

## Offene Punkte (Stand 2026-12-10)

Keine offene Betreiberentscheidung blockiert den Start von F-31.

- **Schwelle 10 mm (acceptance-4) — bestätigt am 2026-12-10.** Der Wert ist der Vorschlag des Reviews (§7 Nr. 15, dort als Festlegung des Betreibers geführt, ohne Quelle). Der Betreiber hat die Parameter des Reviews am 2026-12-10 bestätigt (zweite Runde, siehe F-29); die Planung liest das als Bestätigung auch dieses Werts.
- **Orte ohne Speicher (acceptance-2), nachgezogen am 2026-12-10.** Seit der Betreiberentscheidung zu F-29 stehen Kübel, Töpfe und Zelte im Rückfall und führen keinen Speicher; die Aufzählung in acceptance-2 nennt sie deshalb mit. Kein neues Verhalten des Widgets: Es zeigt den Grund für den fehlenden Speicherstand. Der Bedarfsdatensatz trägt diesen Grund nach F-29 heute nur für erdlose Orte (siehe den nächsten Punkt).
- **Nacharbeit aus dem zweiten Konsistenzlauf vom 2026-12-10 — vor dem Start von F-31 nachzuziehen, danach erneuter Lauf.** (a) Festlegen, wer die Angaben liefert, die F-29 nicht zusagt: Grund für Kübel, Töpfe, Zelte und fehlende Kapazität, Merkmal „Regen nicht angerechnet“, rohe Regenmenge, ET₀/ETc/Liter/Methode/Qualität je Folgetag, Folgetage für Orte ohne Speicher — als Zusage in F-29 (acceptance-4/-10/-12) oder als Feld des Lese-Endpunkts hier (acceptance-1/-2). (b) acceptance-4: welcher abgeschlossene Tag im Widget steht und ob der Hinweis je Run oder je Standort gilt; Hooks dazu. (c) acceptance-6: Abschnittsangabe berichtigen („Autorisierung“ statt §6) und entscheiden, ob REQ-037 `:45`, `:204`, `:347` und der Widget-Inhalt in `:401` dazugehören.
- **Ort des Widgets (acceptance-6).** REQ-037 nennt in der Definition of Done „Standort + Pflege-Dashboard“ (`:511`); diese Datei baut nur das Widget der Standort-Detailseite. Ob REQ-037 das Pflege-Dashboard streicht oder ein späteres Feature es liefert, ist nicht entschieden; acceptance-6 zieht die Spec nach dem nach, was gebaut ist.
- **Bindung an F-29 (acceptance-2).** Aus der Reihenfolge F-28 → F-29 → F-31 → F-30 der Roadmap folgt, dass das Widget Speicherstand und Folgetage zeigt; die Variante „vor F-29 nur die Tagesbilanz von heute“ ist damit nicht gewählt.
