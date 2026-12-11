---
id: F-36
title: Kulturkoeffizient nach Pflanzentyp und Saisonstufe im Gießbedarf
status: done
roadmap_item: R-27
sprint: 6
created: 2026-12-10
ended: 2026-12-11
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-11
  agent_version: feature-consistency-reviewer@1c6994639 (tree read)
  findings:
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: Unverändert zum Lauf gegen 4d230eb04 (soil-water-balance.md:79, :82, :87); Stichwortsuche in soil-water-balance.md nach Hülsenfrucht, Namensvariante und den sechs Artnamen ohne Treffer.
    rationale: F-29 baut Speicher, Kapazitätskette, Regenanrechnung und Vorausrechnung und nimmt den Kc als gegeben; F-36 ändert nur, welcher Kc in dieselbe Rechnung geht. Die zwei Entscheidungen vom 2026-12-11 fügen eine Tabellenzeile und sechs Namenspaare hinzu und berühren kein Kriterium von F-29. Der Regressions-Pin von F-29 mit festem Kc bleibt gültig, weil eine Art ohne Pflanzentyp weiter den Kategoriewert rechnet (acceptance-6).
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: Unverändert (water-balance-widget.md:61, :66); Stichwortsuche nach denselben Begriffen ohne Treffer.
    rationale: Beide schreiben in REQ-037 an verschiedenen Sätzen. Die neue Zeile legumes steht in §2.1, das F-31 nicht anfasst; die Namenspaare betreffen REQ-037 nicht. Kein Feature baut, was das andere beschreibt.
  - kind: overlap
    target: F-35
    resolution: proceed
    evidence: premature-bolting-phase-sequence.md:76 (acceptance-3) nennt Raphanus sativus, Foeniculum vulgare, Daucus carota und Brassica oleracea var. capitata mit einem Steckbrief-Abschnitt als Quelle; das sind vier der sechs Paare aus acceptance-4 hier. F-35 kennt die Namensabweichung (:198, :384).
    rationale: Verschiedene Felder am selben Träger; kein Kriterium liefert, was das andere zusagt. F-36 schreibt die Zuordnung Steckbrief zu Seed-Art für vier Arten fest, die F-35 ebenfalls aus dem Steckbrief speist; das ist ein gemeinsames Hilfsmittel, kein doppelt gebautes Ergebnis. F-35 steht in Sprint 8, landet nach F-36 und verwendet dessen Paarliste.
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (acceptance-4, Sortendokumente gegen Namensregel)
    resolution: proceed
    evidence: acceptance-4 nahm 'die dahlia_*-Dateien' aus der Grundmenge und paarte zugleich über den gleichen wissenschaftlichen Namen; dahlia_x_hybrida_armateras.md:29 trägt 'Dahlia pinnata', die Seed-Art heißt 'Dahlia pinnata' (plant_info.yaml:43). Nach dem Lauf im Wortlaut geschlossen (Festlegung 19, armateras gehört zur Grundmenge).
  - kind: drift
    target: src/backend/app/migrations/seed_steckbrief_consistency.py:12
    resolution: proceed
    evidence: Das Modul erklärt 'Seed-YAML = Source of Truth' (:12-13), 'There is no generator' (:6) und rät 'align the Steckbrief to the seed value' (:590); F-36 sagt für den Pflanzentyp das Gegenteil. Die Umsetzung kehrt die Richtung für dieses Feld ausdrücklich um; die Paarliste gilt nur für den Pflanzentyp (Festlegung 20).
  - kind: prior-art
    target: src/backend/app/migrations/seed_steckbrief_consistency.py:279
    resolution: proceed
    evidence: Paarung heute über den ersten Tabelleneintrag mit dem Anker species.scientific_name (:323-335), Klammerzusatz abgeschnitten (:332), _normalize_name (:279-282), exakter Schlüsselvergleich (:437); kein Alias- oder Paarmechanismus, ALLOWED_DISCREPANCIES (:126) erlaubt nur Wertabweichungen; Seed-Arten ohne Steckbrief listet das Modul nicht; verglichen wird nur, wenn beide Seiten einen Wert tragen (:444-445).
  - kind: prior-art
    target: src/backend/app/common/enums.py:32
    resolution: proceed
    evidence: KcPlantType hat zehn Mitglieder (:33-42), KC_DEFAULTS zehn Zeilen (crop_coefficient.py:62-75), sechs davon mit fao56_row; cucurbits, legumes und strawberry fehlen an beiden Stellen; resolve_kc greift ohne Default zu (:119). Erwarteter Stand für in_progress.
---

## Description

Der Gießbedarf rechnet die Verdunstung einer Kultur mit einem
Kulturkoeffizienten (Kc). REQ-037 §2.1 führt dafür eine Tabelle je Pflanzentyp
mit drei Saisonstufen (`initial`, `mid`, `late`); seit Issue #3160 (PR #3253,
gemergt am 2026-12-10) steht sie auch im Code. Sie wirkt aber nicht: Die Arten
tragen keinen Pflanzentyp, und die Bedarfsberechnung übergibt weder Typ noch
Stufe. Ohne eigenen Kc an der Art rechnet Kamerplanter deshalb für jede
Kultur mit einem einzigen Wert je Pflanzenkategorie, für eine Tomate im
Hochsommer wie für einen Salat kurz nach der Saat.

Nach dieser Änderung trägt jede Art, für die es einen passenden Typ gibt,
ihren Pflanzentyp: Blatt-, Frucht- oder Wurzelgemüse, Kraut, Cannabis,
Beerenstrauch, Zierstrauch, Obstbaum, Rasen, Gründüngung und neu
Kürbisgewächse, Hülsenfrüchte und Erdbeere. Quelle ist der Steckbrief der
Art; die Seed-Daten entstehen daraus. Jede Wachstumsphase gehört über ihre
Kernrolle zu einer Saisonstufe; Ruhephasen haben keine. Im Freiland rechnet
die Bedarfsberechnung mit dem Tabellenwert aus Typ und Stufe, solange die Art
keinen eigenen Kc trägt; in der Spätstufe mit dem Mittel aus dem Wert der
Hauptsaison und dem Endwert der Tabelle. Ist die Phase unbekannt, rechnet sie
mit der Hauptsaison und hält fest, dass die Stufe angenommen wurde. An
Zelt-Orten gilt die Typ-Tabelle nicht; Indoor-Standorte erreichen die
Bedarfsberechnung wie bisher gar nicht. Gefäße im Freiland, im Gewächshaus und auf
dem Balkon rechnen mit der Typ-Tabelle und einem Vermerk. Ist der Pflanzentyp einer Art
leer, rechnet sie wie bisher mit dem Wert ihrer Pflanzenkategorie. Der
Bedarfsdatensatz nennt, woher der Kc stammt.

Das ändert Empfehlungen sichtbar: Für Beerensträucher sinkt der Bedarf am
Anfang der Saison, für Obstbäume steigt er in der Hauptsaison. F-29
(Bodenwasser-Bilanz) setzt dieses Feature voraus.

## Acceptance criteria

- [x] **acceptance-1** REQ-037 (§2.1, §2.2, §3.2) beschreibt, bevor Seed-Daten geändert werden: den Pflanzentyp als optionales Feld der Art (leer steht für „keiner passt“ ebenso wie für „nicht gepflegt“); die Zuordnung Kernrolle der Wachstumsphase → Saisonstufe als Vertragstabelle (Inhalt wie acceptance-5), darin als Festlegung ohne Quelle gekennzeichnet: `ripening` für mehrjährige Typen, `flushing`, `bolting` und `bud_break`; neben der Tabelle, dass ein erweiterter Phasenname der Stufe seiner Kernrolle folgt, mit `juvenile` (Kernrolle `vegetative`, also `mid`) als Festlegung ohne Quelle genannt; dass Ruhephasen keine Stufe haben; die Rechenregel der Spätstufe (acceptance-6), wobei die Tabelle den Endwert aus FAO-56 behält; die Regel für fehlende oder unbekannte Phasen und die Vermerke und `kc_source` am Bedarfsdatensatz (§2.2, acceptance-7); den Geltungsbereich in §3.2 als die wetterrelevanten Standorttypen der Bedarfsberechnung samt den Ortstypen für Zelt und Gefäß (acceptance-8), wobei F-31 acceptance-6 die übrigen Nennungen der Standorttypen nachzieht; und die Zeilen ohne Quelle (`herb`, `cannabis`, `shrub`, `green_manure`, die Werte je Pflanzenkategorie) als unbelegt, ohne ihre Werte zu ändern. REQ-037 nennt als bekannte Grenze, dass `vegetative` = `mid` den Bedarf im frühen Wachstum überschätzt. Das agrarbiologische Review der Zuordnung liegt unter `spec/analysis/`; seine FAO-56-Zahlen sind dort an der Quelle geprüft.
- [x] **acceptance-2** Die Art trägt ein optionales Feld Pflanzentyp. Zulässig sind dreizehn Werte: die zehn der bestehenden Tabelle (`vegetable_leafy`, `vegetable_fruit`, `vegetable_root`, `herb`, `cannabis`, `berry`, `shrub`, `tree`, `lawn`, `green_manure`) und die drei neuen (`cucurbits`, `legumes`, `strawberry`), deren Tabellenzeilen nach acceptance-3 aufgenommen sind; einen zulässigen Wert ohne Tabellenzeile gibt es nicht. Das Feld darf leer sein: Leer steht für „keiner passt“ ebenso wie für „nicht gepflegt“, einen eigenen Wert dafür gibt es nicht, und die Art rechnet dann wie heute mit dem Wert ihrer Pflanzenkategorie (acceptance-6). Der Pflanzentyp ist über die Arten-API lesbar, setzbar und wieder leerbar: Nach einem Aufruf, der ihn ausdrücklich leert, liest die API keinen Typ mehr; ein Aufruf, der das Feld nicht nennt, lässt ihn unverändert. Ein unbekannter Wert wird mit 422 abgelehnt.
- [x] **acceptance-3** Die Kc-Werte der drei neuen Typen `cucurbits`, `legumes` und `strawberry` sind vor ihrer Aufnahme an FAO-56 Tabelle 12 abgelesen: REQ-037 §2.1 nennt je Zeile die Tabellenzeile der Quelle, für `legumes` auch die gewählte Variante, und Code und Spec tragen dieselben Werte. `cucurbits` trägt die Gruppenzeile „c. Vegetables - Cucumber Family (Cucurbitaceae)“ (0,50 / 1,00 / 0,80), `strawberry` die Zeile „Strawberries“ der Gruppe „f. Perennial Vegetables“ (0,40 / 0,85 / 0,75), `legumes` die Zeile „Beans, green“ der Gruppe „e. Legumes (Leguminosae)“ (0,50 / 1,05 / 0,90; vom Betreiber am 2026-12-11 als Variante gewählt). Ein Wert, der nicht an der Quelle abgelesen ist, wird nicht aufgenommen. Kein Steckbrief und kein Seed-Eintrag trägt einen Typ, der keine Tabellenzeile hat.
- [x] **acceptance-4** Jeder Steckbrief unter `spec/knowledge/plants/`, aus dem eine Seed-Art erzeugt wird, trägt eine Zeile „Pflanzentyp“ mit einem zulässigen Wert oder leer; Sammel- und Sortendokumente, die keiner Seed-Art über den Namen zugeordnet sind (`drachenpalmen.md` und die vier Sortendokumente `dahlia_embassy.md`, `dahlia_hapet_daydream.md`, `dahlia_pinnata_great_silence.md`, `dahlia_x_hybrida_lavender_perfection.md`), gehören nicht zu dieser Grundmenge; `dahlia_x_hybrida_armateras.md` nennt als Art „Dahlia pinnata“ und ist der Steckbrief dieser Seed-Art. Steckbrief und Seed-Art gehören zusammen, wenn ihr wissenschaftlicher Name gleich ist, und in sechs ausdrücklich geführten Paaren, deren Gewächs im Seed unter einer Namensvariante steht (`daucus_carota.md`, `foeniculum_vulgare.md`, `raphanus_sativus_var_sativus.md`, `mentha_x_piperita.md`, `brassica_oleracea_var_capitata.md`, `phalaenopsis_spp.md`); eine weitere Namensvariante zählt erst als Paar, wenn sie in dieser Liste steht. Die Seed-Daten tragen für jede dieser Arten genau den Wert ihres Steckbriefs; leer bleibt leer. Seed-Arten ohne Steckbrief bleiben ohne Typ und werden aufgelistet (Ausgabe des Tests); sie blockieren nicht. Eine bestehende Installation hat die Typen nach der Migration, und ein zweiter Lauf ändert nichts.
- [x] **acceptance-5** Die Zuordnung steht als eine Tabelle im Code, geschlüsselt nach der Kernrolle der Phase (`core_phase()`), nicht nach Phasennamen: `germination`, `seedling`, `rooting`, `hardening_off`, `acclimatization`, `repotting_recovery`, `bud_break` → `initial`; `vegetative`, `active_growth`, `maintenance`, `bolting`, `flowering`, `fruit_development` → `mid`; `senescence`, `flushing` → `late`; `ripening` → `late` für die einjährigen Typen (`vegetable_*`, `herb`, `cannabis`, `green_manure`, `cucurbits`, `legumes`) und `mid` für `tree`, `berry`, `shrub`, `lawn` und `strawberry`; `dormancy` → keine Stufe. Die Tabelle im Code nennt nur zulässige Typen. Jede Kernrolle hat genau einen Eintrag, eine neue Kernrolle ohne Eintrag lässt einen Test scheitern, und Code und REQ-037 stimmen überein.
- [x] **acceptance-6** Für einen Run an einem Ort, an dem die Typ-Tabelle gilt (acceptance-8), dessen Art einen Pflanzentyp trägt und keinen eigenen Kc nennt, rechnet der Gießbedarf mit dem Tabellenwert aus Typ und Stufe der aktuellen Phase des Runs (`current_phase_key`, in beiden Schlüsselräumen aufgelöst): in `initial` und `mid` mit dem Tabellenwert, in `late` mit dem Mittel aus `mid` und `late` der Tabelle. Steht die Pflanze in einer Ruhephase (Kernrolle `dormancy`, etwa `winter_rest`, `summer_rest`, `rest_phase`, `dry_storage`), gilt kein Typ-Kc: Der Kc folgt dort wie heute der bestehenden Kaskade ohne Typ-Tabelle (Phase, Art, Pflanzenkategorie, Standardwert). Ein Kc an der Art geht dem Typ-Kc in jeder Phase vor; der bestehende Zweig `phase` steht weiter davor (acceptance-7). Für eine Art ohne Pflanzentyp bleibt der Bedarf, wie er heute ist (Wert der Pflanzenkategorie, Regressionstest mit festen Zahlen).
- [x] **acceptance-7** Hat ein Run mit bekanntem Pflanzentyp keine Phase, einen Phasenschlüssel, der sich nicht auflösen lässt, oder eine Phase, deren Kernrolle die Tabelle nicht kennt (selbst angelegte Phase), rechnet der Gießbedarf mit der Stufe `mid`, nie mit `initial` oder `late`, und der Bedarfsdatensatz trägt den Vermerk „Stufe angenommen“, wenn der Kc aus der Typ-Tabelle stammt (nicht bei einem Kc der Phase oder der Art und nicht an einem Zelt-Ort); der Vorrang eines Kc an der Art (acceptance-6) bleibt davon unberührt, auch wenn dieser unter dem `mid`-Wert liegt. Der Bedarfsdatensatz nennt in `kc_source` die Herkunft des Kc mit einem der fünf bestehenden Werte (`phase`, `species`, `plant_type_default`, `category_default`, `global_default`); den bestehenden Zweig `phase` lässt F-36 unverändert, es stellt ihn nicht her und entfernt ihn nicht. Die Vermerke stehen in einem eigenen Feld des Bedarfsdatensatzes neben `kc_source`, als Liste aus einem festen Vokabular mit genau drei Einträgen: „Stufe angenommen“, „unbelegt“ und „Freiland-Kc“ (acceptance-8); gespeichert werden englische Schlüssel, die deutschen Wörter hier sind ihre Bezeichnungen. „Unbelegt“ trägt jeder Datensatz, dessen Kc aus einem Wert ohne Quelle stammt: aus einer der Typzeilen `herb`, `cannabis`, `shrub`, `green_manure`, aus einem Wert je Pflanzenkategorie oder aus dem Standardwert; ein Kc von Art oder Phase trägt ihn nicht.
- [x] **acceptance-8** Die Typ-Tabelle gilt an wetterrelevanten Standorten (Freiland, Gewächshaus, Balkon), ausgenommen Zelt-Orte. Indoor-Standorte (`indoor`, `windowsill`, `grow_tent`) erreichen die Bedarfsberechnung nicht: Für sie entsteht wie heute kein Bedarfsdatensatz, und F-36 ändert das nicht. Für einen Run an einem Zelt-Ort eines wetterrelevanten Standorts wird die Typ-Tabelle nicht angewandt; Zelt-Ort ist ein Ort mit dem Ortstyp `tent` und jeder Ort, über dem in der Ortshierarchie ein solcher liegt. Der Kc folgt dort wie heute der bestehenden Kaskade ohne Typ-Tabelle (Phase, Art, Pflanzenkategorie, Standardwert). Für einen Run in einem Gefäß (Ortstyp `planter`, `shelf` oder `container`, kein Zelt-Ort) an einem wetterrelevanten Standort, auch im Gewächshaus und auf dem Balkon, rechnet der Gießbedarf mit der Typ-Tabelle, und der Bedarfsdatensatz trägt den Vermerk „Freiland-Kc“, wenn der Kc aus der Typ-Tabelle stammt. Der Run trägt höchstens einen Ort (`location_key`); der Ortstyp dieses Orts entscheidet, auch wenn einzelne Pflanzen des Runs an einem anderen Ort stehen. Jeder andere Ortstyp, auch ein leerer, rechnet mit der Typ-Tabelle ohne Vermerk. Ein Run ohne Ort oder mit einem Ort, den es nicht mehr gibt, erreicht die Bedarfsberechnung nicht.
- [x] **acceptance-9** Die Nutzerdoku zum Gießbedarf (DE + EN) beschreibt, dass der Bedarf dem Pflanzentyp und der Saisonstufe folgt, dass der Bedarfsdatensatz die Herkunft des Kc festhält, wo die Typ-Tabelle nicht gilt (Zelt-Orte; Indoor-Standorte haben keinen Gießbedarf aus dem Wetter) und was sich gegenüber vorher ändert (Beerensträucher: weniger Wasser am Anfang der Saison; Obstbäume: mehr in der Hauptsaison).

## Test hooks

- **acceptance-1** — spec diff review of `spec/req/REQ-037_Evapotranspiration-Bewaesserung.md` v1.5 (version line `:10`, history `:20`; §2.1: optional `Species.kc_plant_type`, empty for "none fits" as for "not maintained", `:128-138`; the contract table "Zuordnung Kernrolle → Saisonstufe" `:174-194` with `bud_break`, `bolting`, `flushing` and `ripening` of the perennial types marked "Festlegung ohne Quelle"; `juvenile` beside the table, not as a row, `:198`; rest phases without a stage `:200`; the late-stage rule, the table keeps the end value, `:201`; missing or unknown phase `:202`; the known limit `vegetative` = `mid` `:203`; the unsourced rows and category values, values unchanged against v1.4, `:223`; §2.2: `kc_source` and `kc_notes` `:249-290`; §3.2: scope with the tent and vessel location types, the other mentions of the site types left to F-31, `:446-454`); order: the spec commit `b9ebf3858` precedes the seed commit `073a98060` in PR #3262; guard `src/backend/tests/unit/guards/test_req037_kc_tables_match_spec.py` (stage table equals the code, `juvenile` beside the table); the review `spec/analysis/agrobiology-review-req-037-kc-plant-type-stage.md` — its Table 12 numbers are checked against the reading of 2026-12-11 recorded in this file, not against the FAO page (see "Abschluss 2026-12-11") — passing
- **acceptance-2** — `src/backend/tests/unit/domain/calculators/test_crop_coefficient.py::TestPlantTypeRowsOfF36::test_every_plant_type_has_a_row` (thirteen members, each with a row in `KC_DEFAULTS`) and `::TestKcProfile::test_every_plant_type_has_a_profile`; API tests `src/backend/tests/api/test_species_kc_plant_type_api.py` (`TestRead`: stored type and `null` for none; `TestSet`: each of the thirteen values set and read back, create stores the type, unknown value 422 and nothing written; `TestClearAndKeep`: an explicit `null` clears the type and the next read has none although the plain merge keeps it, a body without the field leaves it; `TestWriteRules`); the clear against a real ArangoDB `src/backend/tests/integration/test_species_kc_plant_type_clear.py` (skipped locally, green in the CI lane "Integration tests (ArangoDB)" at the head of PR #3262); empty type → category value: `src/backend/tests/unit/tasks/test_irrigation_tasks.py::TestKcByPlantTypeAndStage::test_a_species_without_a_type_computes_todays_category_value` — passing
- **acceptance-3** — spec diff review of REQ-037 §2.1 (`:156-158`: source row per new type, `legumes` with the variant "Beans, green"; notes `:163-165`) + guard `src/backend/tests/unit/guards/test_req037_kc_tables_match_spec.py::TestKcTablesMatchTheSpec` (plant types exactly the enum, values and FAO-56 row equal between spec and `KC_DEFAULTS`) + `src/backend/tests/unit/domain/calculators/test_crop_coefficient.py::TestPlantTypeRowsOfF36::test_the_new_rows` (`cucurbits` 0.50 / 1.00 / 0.80, `legumes` 0.50 / 1.05 / 0.90, `strawberry` 0.40 / 0.85 / 0.75 with their rows); read at the source: FAO-56 Table 12, reading of 2026-12-11 in "Vor dem Start 2026-12-11", read again at the close-out; no type without a table row: `src/backend/tests/unit/migrations/test_steckbrief_seed_plant_type.py` (`test_the_literal_value_set_is_the_enum_and_every_value_has_a_table_row`, `test_every_base_set_steckbrief_carries_the_row_with_a_table_value_or_empty`, `test_a_value_outside_the_table_is_a_drift`, `test_a_seed_species_without_a_steckbrief_may_not_carry_a_type`) — passing
- **acceptance-4** — `src/backend/tests/unit/migrations/test_steckbrief_seed_plant_type.py`: `test_steckbriefe_and_seed_agree_on_the_plant_type` (no drift over the real Steckbriefe and seed files, every seed occurrence compared), `test_the_base_set_is_every_named_pair_plus_the_six_explicit_ones` (205 pairs; each of the six pairs of `EXPLICIT_NAME_PAIRS`, `seed_steckbrief_consistency.py:141-148`, is paired; `dahlia_x_hybrida_armateras.md` ↔ Dahlia pinnata; the five collective and cultivar documents outside), `test_every_base_set_steckbrief_carries_the_row_with_a_table_value_or_empty` (81 typed), `test_seed_species_without_a_steckbrief_are_listed_and_do_not_fail` (prints Dahlia x cultorum, Dracaena fragrans), `test_an_explicit_pair_reaches_a_seed_species_of_another_name` (a name variant pairs only when listed) and the rules broken once each; loaders: `src/backend/tests/unit/migrations/test_seed_growing_periods_carry.py::TestKcPlantTypeCarry`; migration `src/backend/tests/unit/migrations/versions/test_v0115_species_kc_plant_type.py` (`TestUp::test_a_second_run_writes_nothing`, frozen table equals the seed) and, on a real ArangoDB, `src/backend/tests/integration/test_v0115_species_kc_plant_type.py` and `test_seed_common_names_sync.py` (skipped locally, green in the CI lane "Integration tests (ArangoDB)" at the head of PR #3262) — passing
- **acceptance-5** — guard `src/backend/tests/unit/domain/engines/test_kc_stage_table.py`: the key set of `_CORE_TO_KC_STAGE` (`phase_role_map.py:156-181`) equals `CORE_PHASES` (17), the lookup has no default, every core phase with its stage, `ripening` per plant type (each of the thirteen exactly once), no plant type outside `KcPlantType`, rest phases (`dormancy`, `winter_rest`, `summer_rest`, `rest_phase`, `dry_storage`) without a stage, extended names through `core_phase()` (`establishment`, `sprouting`, `tuber_formation`, `corm_ripening`, `juvenile`); equality with the spec table: `src/backend/tests/unit/guards/test_req037_kc_tables_match_spec.py::TestKcTablesMatchTheSpec::test_the_stage_table_is_the_code_table` — passing
- **acceptance-6** — task tests `src/backend/tests/unit/tasks/test_irrigation_tasks.py::TestKcByPlantTypeAndStage` (`_materialise_for_run` → `resolve_demand_kc`, `irrigation_tasks.py`): `berry` in `initial` 0.30 and `tree` in `mid` 1.20 on a sequence-entry key, `legumes` in `late` 0.975 = (mid + late) / 2, one case on a legacy growth-phase key (`PhaseKeyResolver`), a plant in a rest phase gets the species Kc, else the category value, the species Kc wins over the type Kc in every phase, a species without a type keeps the category value (1.05 / 0.90 / 0.85 / 0.40); the `phase` branch first: `::TestComputeIrrigationDemand::test_the_phase_kc_wins_over_a_plant_type`; engine rules case by case `src/backend/tests/unit/domain/engines/test_demand_kc_engine.py::TestStageAndValue`; the late rule for every row `src/backend/tests/unit/domain/calculators/test_crop_coefficient.py::TestPlantTypeRowsOfF36` — passing
- **acceptance-7** — task tests `src/backend/tests/unit/tasks/test_irrigation_tasks.py::TestKcSourceAndNotes`: run without a phase, custom phase, dangling phase key and sequence entry without its definition → `mid` (1.05 for `berry`, not 0.30 or 0.775) with `stage_assumed`; a species Kc below the type's `mid` wins without the note; a phase Kc on a custom phase carries no note (`test_a_phase_kc_on_a_custom_phase_carries_no_stage_note`, added at the close-out); `unsourced` for each of the four unsourced type rows and for the global default, absent for a sourced row; a tent location carries no stage note (`::TestScopeOfTheTypeTable::test_a_tent_location_carries_no_stage_note`); `kc_source` `phase`, `species`, `plant_type_default`, `category_default` (with `unsourced`) and `global_default` across the task tests; notes field: `src/backend/tests/unit/domain/models/test_irrigation_demand_kc_notes.py` (own list field `kc_notes`, exactly three English keys `stage_assumed`, `unsourced`, `open_field_kc`, any other value refused); engine `src/backend/tests/unit/domain/engines/test_demand_kc_engine.py::TestNotes` — passing
- **acceptance-8** — task tests `src/backend/tests/unit/tasks/test_irrigation_tasks.py`: `::TestComputeIrrigationDemand::test_no_indoor_site_type_reaches_the_task` (only `WEATHER_RELEVANT_SITE_TYPES` are queried; `indoor`, `windowsill`, `grow_tent` are not among them) and `::TestScopeOfTheTypeTable`: `tent` on an outdoor site, a `planter` below a `tent` and a `shelf` two levels below one → cascade without the type table; a `planter` with a dangling parent is no tent location; `planter`, `shelf`, `container` on an outdoor, a balcony and a greenhouse site → type table with `open_field_kc`; a bed and an empty type key → type table without the note; only the run's `location_key` is read; a run without a location or with a missing one never reaches the task (pin on the query of `get_runs_at_site`, `planting_run_repository.py`); the two named sets and the hierarchy walk: `src/backend/tests/unit/domain/engines/test_demand_kc_engine.py::TestLocationScope` (`TENT_LOCATION_TYPES`, `VESSEL_LOCATION_TYPES`, `room` / `building` open) — passing
- **acceptance-9** — doc review of `docs/de/user-guide/watering-log.md` and `docs/en/user-guide/watering-log.md` (section "Wie der Faktor Kc bestimmt wird" / "How the Kc factor is determined", `:104-141` each: plant type and season stage, the recorded source of the Kc and the three notes, tent locations and indoor sites, berry bushes less at the start of the season, fruit trees more in mid-season); `mkdocs build --strict` run locally on 2026-12-11 aborts with 45 warnings, all on generated catalogue pages and none about these pages (see "Abschluss 2026-12-11") — passing (doc review; the strict build did not complete)

## Consistency notes

### Erster Lauf 2026-12-10

Lauf von `feature-consistency-reviewer@fdd939915` gegen den Arbeitsbaum auf `fdd939915`, nur lesend, kein Test gelaufen. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Arbeitsbaums vor diesem Eintrag; die Zahlen der Beschreibung (0,30 / 0,50 / 1,20) sind nur gegen PR #3253 prüfbar, den der Agent nicht einsehen konnte.

**Verdikt des Agenten: F-36 kann nicht auf `ready`.** Das formale Gate sperrt nicht (zwei Überschneidungen mit `proceed`, Begründungen unten, kein Duplikat); es sperren die offene Zuordnung Phase → Saisonstufe und fünf Kriterien-Edits, von denen die meisten eine Betreiberantwort brauchen. F-36 bleibt `draft`, ohne Sprint.

**Kriterien-Vertrag (belegt):**

1. **acceptance-4 und -5 sind unprüfbar**, solange die Zuordnung offen ist.
2. **acceptance-5 behauptet ein Verhalten, das es im Produktionsweg nicht gibt.** „Ein Kc an der Phase geht weiter vor“ greift für Runs auf einer Phasensequenz nie: `_resolve_phase_kc` liest die alten Wachstumsphasen (`lifecycle_repository.py:112-113`), der Run trägt aber den Schlüssel eines Sequenz-Eintrags (`planting_run_service.py:111-120`, `:1059`); `PhaseDefinition` und `PhaseSequenceEntry` haben kein Kc-Feld (`phase_sequence.py:8-24`, `:52-62`). Der Task-Test verdeckt das mit einem `MagicMock` (`test_irrigation_tasks.py:91`, `:119`). `PhaseKeyResolver` löst beide Schlüsselräume schon auf einen Phasennamen auf; der Task nutzt ihn nicht.
3. **acceptance-4 deckt den Schlüsselraum nicht.** Ohne Sequenz fällt der Run auf die erste alte Wachstumsphase zurück (`planting_run_service.py:122-129`); deren Namen stammen aus 17 Kern- und 35 erweiterten Phasen (`phase_role_map.py:19-81`), darunter `bolting`, `bud_break`, `hardening_off`, die in `phase_sequences.yaml` fehlen. Kein Kriterium sagt, welche Stufe eine unbekannte oder fehlende Phase bekommt; die PR-Signatur `stage=KcStage.MID` ergäbe stillschweigend `mid`. acceptance-4 legt außerdem die Form „eine Tabelle Phase → Stufe“ fest, bevor das Review entschieden hat, ob die Stufe auch von Sequenz oder Pflanzentyp abhängt (`ripening` ist bei Blattkulturen die Erntephase, bei Obst die Reife).
4. **acceptance-3 lässt drei Dinge offen:** wie „keiner passt“ gegenüber „nicht gepflegt“ dargestellt wird (Vorbild: `nitrogen_fixing`, `species.py:411-415`); was für Steckbriefe gilt, die keine Art sind (`drachenpalmen.md`, Dahlien-Sortendokumente); was für Seed-Arten ohne Steckbrief gilt. Kein Kriterium nennt die Anpassung von `plant-info-to-seed-yaml`, der Steckbrief-Vorlage, der Seed-Schemas (`species.schema.yaml:273-277`, `:334`) und der Positivlisten-Lader (`seed_plant_info.py:176-188`); ohne sie ist „Seed wird erzeugt, nicht von Hand geändert“ nicht erfüllbar.
5. **acceptance-7 hat keine Oberfläche.** „Woran der Nutzer die Herkunft des Kc erkennt“ ist nirgends sichtbar: `irrigation_demands` hat keinen Endpunkt (REQ-037 `:463`), F-31 acceptance-1 liefert `kc_used` und `kc_source` nicht, das Kc-Feld im Expertenmodus (REQ-037 §4 `:403`) gibt es nicht.
6. **acceptance-2:** Das Repository verwirft `None` beim Zusammenführen (`species_service.py:51-53`); ein PUT ohne Typ löscht ihn nicht. Ob das Zurücksetzen über die API verlangt ist, sagt das Kriterium nicht.
7. **acceptance-1 ist zum Teil ein Prozess-Gate** (wie F-29 acceptance-1 und F-35 acceptance-1; nicht als Blocker gewertet), acceptance-6 reiner Spec-Text.

**Zur Zuordnung (belegt).** REQ-037 legt mit dem Tabellenkopf „Initial (Keimung) | Mid (Vegetativ/Blüte) | Late (Reife)“ (`:130`) und `:107-109` schon eine grobe Zuordnung nahe; §3.2 (`:333`) sagt nur „`stage` aus aktueller Phase abgeleitet“. Das Review muss die Kopfzeile ausdrücklich bestätigen oder ersetzen. Hinweis des Agenten aus Fachwissen, nicht aus dem Repository belegt: FAO-56 kennt vier Abschnitte (Anfang, Entwicklung, Mitte, Spät), `KcStage` drei; die Entwicklungsphase zwischen `initial` und `mid` gehört in dieselbe Review-Frage.

**Vorlagen im Code (prior-art, proceed).** `core_phase()` (`phase_role_map.py:125-129`) bildet alle 28 Phasennamen der Seed-Sequenzen auf 17 Kernrollen ab, und `_CORE_TO_EC_PHASE` (`:99-122`) ist bereits eine Tabelle „Kernrolle → grobe Stufe“ mit Vollständigkeits-Guard — die naheliegende Stelle und Form für acceptance-4. Ein Feld für den Pflanzentyp gibt es nicht; am nächsten liegen `harvested_part`, `growth_habit`, `green_manure_suitable` und `plant_category` (Gegenprobe, nicht Quelle: keine Brücke von der Kategorie, Entscheidung 2026-12-10). Die Kaskade Phase → Art → Kategorie → 0,8 und `kc_source` am Bedarfsdatensatz bestehen (`crop_coefficient.py:61-67`); kein Seed setzt einen Phasen- oder Art-Kc, keine API nimmt einen an.

**Die Behauptung der Beschreibung stimmt, mit zwei Präzisierungen (belegt).** Tomate (`species.yaml:24`) und Salat (`:1630`) tragen beide `outdoor_vegetable`, also 1,05, unabhängig von Phase und Jahreszeit; ebenso Apfel, Süßkirsche, Johannisbeere, Himbeere, Heidelbeere, Phacelia und Gelbsenf. Präzisierung 1: Eine Art ohne Kategorie rechnet mit 0,8, nicht mit einem Kategoriewert. Präzisierung 2: „steht sie auch im Code“ gilt nur auf dem PR-Zweig — der Worktree steht auf REQ-037 v1.3 mit acht Tabellenzeilen, `KcSource` kennt `plant_type_default` nicht.

**Überschneidung mit F-29 (overlap, proceed) — Begründung.** F-29 baut die mehrtägige Bodenwasser-Bilanz und nimmt den Kulturkoeffizienten als gegeben; F-36 ändert nur, welchen Kc der Task in dieselbe Rechnung gibt. Kein Kriterium von F-29 sagt Pflanzentyp, Saisonstufe oder Herkunft des Kc zu, und F-36 sagt nichts zu Speicher, Regen oder Vorausrechnung; es wird nichts doppelt gebaut. Gemeinsam ist beiden ein Regressionstest „Bedarf wie heute“ auf `compute_irrigation_demand` und der Spec-Text in REQ-037 (F-36: §2.1/§3.2; F-29: §3.1/§3.3/§7). Weil F-36 nach Betreiberentscheidung vor F-29 landet, ist „heute“ in F-29 acceptance-7 danach der Stand mit F-36: Der Test dort verwendet eine Art ohne Pflanzentyp oder legt seine Zahlen mit festem Kc fest. Die Versionszeile von REQ-037 schreiben PR #3253, F-36, F-29, F-31 und F-30 nacheinander; die Reihenfolge der Sprint-Datei regelt das. `merge-into F-29` widerspräche der Betreiberentscheidung (eigenes Feature, F-29 behält zwölf Kriterien).

**Überschneidung mit F-35 (overlap, proceed) — Begründung.** Beide Features pflegen je Art einen Wert im Steckbrief und übernehmen ihn in den Seed, aber verschiedene Felder in verschiedenen Abschnitten: F-36 den Pflanzentyp, F-35 den Abschnitt „Vorzeitiges Schossen“ und die Sequenz-Bindung. Keines liefert, was das andere zusagt. Die Kopplung liegt im Phasenbestand: F-35 führt die Systemphase `bolting` ein und bindet elf Arten von `indoor_default` an Gemüse-Sequenzen um, möglicherweise mit einer neuen geteilten Vorlage; F-36 acceptance-4 verlangt für jede Phase der Seed-Sequenzen genau eine Stufe. Landet F-36 zuerst, liefert F-35 für jede neue Phase die Stufe mit, sonst wird der Guard aus F-36 rot (in F-35 unter „Risks“ vermerkt). Bis F-35 umgebunden hat, rechnet F-36 für diese elf Arten (darunter Salat) mit den Stufen der Phasen von `indoor_default`; das ist hinzunehmen und unter „Risks“ genannt. Eine gemeinsame „Steckbrief-Runde“ als eigenes Feature würde Sprint 6 an den späteren Sprint von F-35 koppeln.

**Vom Agenten nicht geprüft (nicht belegt).** PR #3253 und Issue #3160 (REQ-037 v1.4, `KcPlantType`, `KcStage`, `KC_CATEGORY_FALLBACK`, die neue Signatur, der Guard); wie `species.yaml` zu `Species` wird und ob der Kern-Lader eine Positivliste ist; `phase_sequence_resolver.py`; ob jede Seed-Art einen Steckbrief hat und umgekehrt; Arten-Router, Berechtigungen und Formular im Einzelnen; Tenant-Export und -Import der Arten; REQ-001, REQ-003, REQ-012; REQ-037 `:150-290`; alle Features außer F-29 und F-35 im Volltext; kein Test gelaufen.

### Re-run 2026-12-10, zweiter Lauf

Lauf von `feature-consistency-reviewer@c84e729de` gegen den Commit `c84e729de`, nur lesend, kein Test gelaufen. Auslöser: Die Kriterien sind nach der vierten Betreiberrunde neu geschnitten (neun statt sieben). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Fundstellen in dieser Datei sind die des Commits `c84e729de`. Der Befund zu `species_service.py:51` fasst die Punkte 4 bis 6 der Notizen des Agenten zu einem Frontmatter-Eintrag zusammen; der Agent führte sie in den Notizen und unter seinen sperrenden Fragen, nicht als eigenen Befund.

**Verdikt des Agenten: kein Gate-Blocker (keine Duplikation, zwei Überschneidungen mit `proceed` und Begründung), aber noch nicht `ready`.** Fünf Klauseln in acceptance-1, -2, -4, -7 und -8 haben kein eindeutiges Soll-Ergebnis. Drei sind Edits der Planung, zwei brauchen ein Betreiberwort oder eine festgehaltene Lesart. **F-36 bleibt deshalb `draft`, `sprint: null`.**

**Kriterien-Vertrag:**

1. **acceptance-8, Indoor (belegt).** Indoor-Standorte erreichen den Bedarfs-Task nie (`enums.py:495`, `irrigation_tasks.py:63`); das Soll kann dort nur „kein Bedarfsdatensatz“ heißen. Ein Zelt-Ort auf einem Freiland-Standort erreicht ihn (Ortstyp `tent`, `bed_soil_hazard.py:38`), dort ist „wie heute“ die bestehende Kaskade und prüfbar. Der Balkon erreicht den Task und fiele unter die Typ-Tabelle; das Kriterium nennt ihn nicht. Woran ein Kübel erkannt wird, ist offen (`planter`, `shelf` als Vorlage).
2. **acceptance-7, „unbelegt“ und Herkunft (belegt).** Die drei Vermerke haben keinen Träger am Datensatz (`irrigation_demand.py:41-42`); ob auch jeder Kategoriewert „unbelegt“ trägt, ist nicht gesagt; die bestehende Herkunft `phase` (`crop_coefficient.py:27`, `:61-62`, REQ-037 `:331`) fehlt in der Aufzählung. „Nie ein niedrigerer Wert“ kollidiert mit dem Vorrang des Art-Kc aus acceptance-6, wenn dieser unter `mid` liegt. Das Kriterium bündelt drei Prüfungen.
3. **acceptance-6, Ruhephase (belegt, prüfbar).** Mit Lesart 3 ist das Soll der Kc der Art oder Kategorie mit festen Zahlen. Folge: Ein Beerenstrauch rechnet in der Ruhe mit dem Kategoriewert, der über seinem `initial` liegen kann. Das Kriterium selbst nennt die Lesart nicht.
4. **acceptance-3 gegen acceptance-2 (belegt).** acceptance-2 schreibt dreizehn Werte fest, acceptance-3 erlaubt, eine Zeile nicht aufzunehmen. Was eine Art mit `legumes` ohne Tabellenzeile rechnet, ist nicht gesagt.
5. **acceptance-4, Grundmenge (belegt).** „Jeder Steckbrief“ schließt Dokumente ein, die keine Art sind (`drachenpalmen.md`, fünf `dahlia_*`-Dateien); Seed-Arten ohne Steckbrief haben kein Soll.
6. **acceptance-2, Löschen (belegt).** „Setzbar … oder keinen“ sagt nicht, ob das Zurücksetzen über die API verlangt ist (`species_service.py:51-53`).
7. **acceptance-1 (belegt).** `juvenile` ist ein erweiterter Name mit Kernrolle `vegetative` (`phase_role_map.py:53`) und passt nicht in eine Tabelle nach Kernrolle; das Kriterium hat rund neun Klauseln und ein Reihenfolge-Gate.
8. **Entscheidung E „zeigt die Herkunft“ (belegt).** Die Kriterien liefern nur „hält fest“; es gibt keinen Endpunkt (REQ-037 `:21`). Das steht nicht unter den drei Lesarten.

**Entscheidungen A bis F:** Kein Kriterium widerspricht ihnen. Alle erweiterten Namen aus A und B lösen über `_EXTENDED_TO_CORE` (`phase_role_map.py:19-59`) auf die Stufe aus acceptance-5 auf; die Tabelle deckt alle 17 Kernrollen genau einmal.

**Überschneidung mit F-29 (overlap, proceed) — Begründung.** F-29 baut Speicher, Regenanrechnung und Vorausrechnung; F-36 ändert nur den Kc, der in dieselbe Rechnung geht. Gemeinsam sind der Regressionstest „wie heute“ am selben Aufruf und das Merkmal für Gefäß- und Zelt-Orte. Weil F-36 vor F-29 landet, schreibt F-29 seinen Test mit festem Kc. Das Merkmal sollte einmal festgelegt werden, in REQ-037 über F-36 acceptance-1. `merge-into F-29` widerspräche der Betreiberentscheidung der dritten Runde.

**Überschneidung mit F-35 (overlap, proceed) — Begründung.** Beide pflegen Steckbrief und Seed, aber verschiedene Felder; keines liefert, was das andere zusagt. Die Phasen-Kopplung ist mit der Kernrollen-Tabelle entfallen. Es bleibt das Konfliktrisiko auf denselben Steckbriefen, Seed-Schemas und Ladern; die serielle Reihenfolge fängt es auf.

**Offene Fragen, je Frage (Einschätzung des Agenten).** Hülsenfrucht-Variante, Sichtbarkeit der Herkunft, Umbenennung von `vegetable_leafy`, Formularfeld und die Entwurfsarbeit blockieren `ready` nicht. Für „keiner passt und Löschen“ stimmt die frühere Angabe dieser Datei nicht: Die Frage lässt das Soll von acceptance-2 und -4 offen und **sperrt `ready`**, ebenso die Grundmenge in acceptance-4. Beide ließen sich nach dem Agenten ohne Betreiber schließen, wenn die Planung eine engere, widerrufbare Lesart ins Kriterium schriebe; die Vorgabe der vierten Runde war, zu diesen Punkten nichts zu entscheiden, deshalb bleiben sie beim Betreiber. Die Punkte 1, 2, 4 und 7 sind Edits der Planung ohne Betreiber. Jeder Kriterien-Edit löst einen weiteren Lauf aus.

**Vom Agenten nicht geprüft (nicht belegt).** PR #3253 und Issue #3160 (`KcPlantType`, `KcStage`, `plant_type_default`, neue Signatur, Guard, REQ-037 v1.4, die Zahlen der Beschreibung); FAO-56 Tabelle 12; Seed-Lader, Seed-Schemas, `species.yaml`, `phase_sequences.yaml`; Species-Modell, -Schemas und -Router; `planting_run_service.py`, `PhaseKeyResolver`, Tests; REQ-037 außerhalb `:1-150` und `:318-347`; F-28 und F-30 nur über Trefferzeilen, F-31, F-35 und F-29 nur in den Kriterienzeilen; die übrigen 31 Feature-Dateien; der Spec-Korpus außer REQ-037.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@fdd939915
  findings:
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md:95 (acceptance-7, 'denselben Bedarf wie heute, Regressionstest mit festen Zahlen') und F-36 acceptance-5 ('bleibt der Bedarf, wie er heute ist, Regressionstest mit festen Zahlen') pinnen beide 'heute' am selben Task (irrigation_tasks.py:138-149). F-29 hat kein Kc-Kriterium, nur den Verweis :83-85 und :360. Begründung in den Consistency notes."
    - kind: overlap
      target: F-35
      resolution: proceed
      evidence: "premature-bolting-phase-sequence.md:83 und :90 (acceptance-3, -10) und F-36 acceptance-3 führen je Art einen Wert vom Steckbrief in den Seed, mit idempotenter Migration, auf denselben Dateien. F-35 acceptance-2 (:82) führt die Systemphase bolting ein, die unter den 28 Phasendefinitionen fehlt (phase_sequences.yaml:7-332); F-36 acceptance-4 verlangt für jede Phase genau eine Stufe. Begründung in den Consistency notes."
    - kind: drift
      target: src/backend/app/tasks/irrigation_tasks.py:188
      resolution: revisit-after Edit acceptance-5 (Phasen-Kc im Schlüsselraum der Phasensequenzen)
      evidence: "_resolve_phase_kc liest growth_phases (lifecycle_repository.py:112-113), der Run trägt aber den Schlüssel eines Sequenz-Eintrags (planting_run_service.py:111-120, :1059); PhaseDefinition und PhaseSequenceEntry haben kein Kc-Feld (phase_sequence.py:8-24, :52-62). Der Task-Test verdeckt das mit einem MagicMock (test_irrigation_tasks.py:91, :119)."
    - kind: drift
      target: src/backend/app/domain/services/planting_run_service.py:122
      resolution: revisit-after Edit acceptance-4/-5 (Phase ohne Stufe, alte Wachstumsphasen, eigene Phasen)
      evidence: "Ohne Sequenz fällt der Run auf die erste alte Wachstumsphase zurück (:122-129); deren Namen stammen aus 17 Kern- und 35 erweiterten Phasen (phase_role_map.py:19-81), darunter bolting, bud_break, hardening_off, die in phase_sequences.yaml fehlen. acceptance-4 deckt nur die Seed-Sequenzen; kein Kriterium sagt, welche Stufe eine unbekannte oder fehlende Phase bekommt."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:130
      resolution: revisit-after agrarbiologisches Review + Betreiberbestätigung (Zuordnung Phase → Stufe)
      evidence: "Der Tabellenkopf 'Initial (Keimung) | Mid (Vegetativ/Blüte) | Late (Reife)' und die Feldbeschreibung :107-109 legen schon eine grobe Zuordnung nahe; §3.2 :333 sagt nur '`stage` aus aktueller Phase abgeleitet'. Das Review muss diese Kopfzeile ausdrücklich bestätigen oder ersetzen."
    - kind: prior-art
      target: src/backend/app/domain/engines/phase_role_map.py:19
      resolution: proceed
      evidence: "core_phase() (:125-129) bildet alle 28 Phasennamen der Seed-Sequenzen auf 17 Kernrollen ab, und _CORE_TO_EC_PHASE (:99-122) ist bereits eine Tabelle 'Kernrolle → grobe Stufe' mit Vollständigkeits-Guard (:96-98). Das ist die naheliegende Stelle und Form für acceptance-4; die Inhalte bleiben Sache des Reviews."
    - kind: prior-art
      target: src/backend/app/domain/models/species.py:473
      resolution: proceed
      evidence: "Ein Feld plant_type oder crop_type gibt es nicht (0 Treffer in migrations/ und frontend/). Am nächsten liegen harvested_part (:473; enums.py:177-189), growth_habit (:370; enums.py:31-43), green_manure_suitable (:400) und plant_category (:393). Sie taugen als Gegenprobe, nicht als Quelle (Entscheidung 2026-12-10: keine Brücke von der Kategorie)."
    - kind: drift
      target: .claude/agents/plant-info-to-seed-yaml.md:240
      resolution: revisit-after Edit acceptance-3 (Darstellung von 'keiner passt', Werkzeuge und Schemas)
      evidence: "Der Agent schreibt für einen fehlenden Wert 'explizit null' mit '# MISSING' (:240) und nennt sein Template die vollständige Feldreferenz (:249); acceptance-3 braucht 'keiner passt' unterscheidbar von 'fehlt'. Die Lader für plant_info sind Positivlisten (seed_plant_info.py:176-188, seed_plant_info_extended.py:189-202), die Seed-Schemas schließen unbekannte Felder aus (species.schema.yaml:273-277, :334)."
    - kind: drift
      target: spec/knowledge/plants/allium_cepa.md:13
      resolution: revisit-after Edit acceptance-3 (Steckbriefe, die keine Art sind; Arten ohne Steckbrief)
      evidence: "210 Dateien, gezählt über die H1-Zeile; keine trägt eine Zeile species.plant_category (0 Treffer), die Kategorie steht nur im Seed. Darunter sind Dokumente, die keine Art sind (drachenpalmen.md, mehrere dahlia_*-Sortendokumente). Ob jede Seed-Art einen Steckbrief hat, ist nicht geprüft."
    - kind: drift
      target: src/backend/app/domain/services/species_service.py:51
      resolution: revisit-after Edit acceptance-2 (Löschen des Typs über die API)
      evidence: "SpeciesCreate ist eine feste Feldliste (species/schemas.py:30-81), das Feld muss dort und in SpeciesResponse (:96ff) ergänzt werden. Das Repository 'merges and drops a None' (:51-53): Ein PUT ohne Typ löscht ihn nicht. acceptance-2 sagt 'oder keinen', ohne zu sagen, ob das Zurücksetzen über die API verlangt ist."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:463
      resolution: revisit-after Edit acceptance-7 (Oberfläche für die Herkunft des Kc)
      evidence: "irrigation_demands hat 'keinen eigenen Endpunkt' (:463); F-31 acceptance-1 (water-balance-widget.md:64) zählt die gelieferten Angaben auf, kc_used und kc_source sind nicht dabei (0 Treffer für Kc in F-28, F-30, F-31). Das Kc-Feld im Expertenmodus aus §4 :403 und DoD :511 gibt es nicht (0 Treffer in src/frontend/src, 0 in api/v1)."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:120
      resolution: revisit-after sprint-plan / roadmap-plan (F-36 in Sprint 6 und R-27 eintragen)
      evidence: "'Out of scope: Kc-Tabelle (#3160) — danach' (:120), features: [F-28, F-29, F-31, F-30] (:10) und die Reihenfolge :41 kennen F-36 nicht; roadmap.md:464-467 listet es unter R-27 nicht. Die Entscheidung der dritten Runde sagt Sprint 6, vor F-29."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:10
      resolution: proceed
      evidence: "Der Worktree steht auf v1.3 mit acht Tabellenzeilen ('berry / shrub', 'lawn / green_manure' zusammengefasst, tree 0.45/0.95/0.70; :130-139) und KcSource ohne plant_type_default (crop_coefficient.py:27). Die Zahlen der Beschreibung (0,30/0,50; 1,20) und die Hooks zu acceptance-4 bis -6 sind nur gegen PR #3253 prüfbar. Risiko ist in der Datei benannt."
    - kind: prior-art
      target: src/backend/app/domain/calculators/crop_coefficient.py:32
      resolution: proceed
      evidence: "Die Kaskade Phase → Art → Kategorie → 0,8 (:61-67) und kc_source am Bedarfsdatensatz (irrigation_demand.py:42, irrigation_tasks.py:162) bestehen. Kein Seed setzt einen Phasen- oder Art-Kc (0 Treffer in migrations/), keine API nimmt einen an (species_service.py:55-58; phase_service.py:34)."
```

### Re-run 2026-12-10, fünfte Runde (zwei Läufe)

Erster Lauf gegen `b5060676a`: kein Gate-Blocker, keine Betreiberfrage sperrt `ready`; alle sechs `revisit-after` des zweiten Laufs erledigt; zwei Formulierungs-Reste (Mehr-Orte-Klausel in acceptance-8 ohne Gegenstand, „Stufe angenommen“ nur bei Kc aus der Typ-Tabelle), beide in `955e146e9` eingearbeitet. Zweiter Lauf gegen `955e146e9` (Block im Frontmatter): kein Gate-Blocker, `ready` haltbar. **Damit ist F-36 `ready` und in Sprint 6 gelistet; das Verdikt „bleibt draft“ der früheren Läufe ist überholt.**

Nach dem zweiten Lauf nachgetragen und nicht mehr geprüft: Halbsatz zum Mehr-Orte-Fall in Festlegung (8) gestrichen; acceptance-8 sagt „höchstens ein Ort“ (ein Run ohne Ort erreicht die Bedarfsberechnung nicht).

Nacharbeit beim Feature-Start: ein dritter Testfall „Gefäß im Gewächshaus“ für den Hook zu acceptance-8; ob die Ortstyp-Schlüssel `tent`, `planter`, `shelf`, `container` als Seed-Werte so existieren. Offen und nicht blockierend (Betreiber): Hülsenfrucht-Variante (sperrt nur `legumes`), Herkunft des Kc in der Oberfläche, Umbenennung von `vegetable_leafy`.

Nicht geprüft: die übrigen Feature-Dateien außer Trefferzeilen, REQ-037 außerhalb `:1-179`, `phase_role_map.py`, Seed-Lader und Steckbriefe, FAO-56 Tabelle 12 an der Quelle.

Block des vierten Laufs, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@c84e729de
  findings:
    - kind: overlap
      target: F-29
      resolution: proceed
      evidence: "soil-water-balance.md:87 (acceptance-7, 'denselben Bedarf wie heute, Regressionstest mit festen Zahlen') und F-36 acceptance-6 (letzter Satz, species-kc-plant-type-stage.md:107) pinnen 'heute' am selben Aufruf (irrigation_tasks.py:138-149). F-29 acceptance-4 (:84) und F-36 acceptance-8 (:109) brauchen beide das Merkmal 'Kübel/Topf/Zelt-Ort'."
      rationale: "F-29 baut Speicher und Vorausrechnung und nimmt den Kc als gegeben; F-36 ändert nur, welcher Kc in dieselbe Rechnung geht. Absatz in den Consistency notes."
    - kind: overlap
      target: F-35
      resolution: proceed
      evidence: "premature-bolting-phase-sequence.md:92 und :99 (acceptance-3, -10) und F-36 acceptance-4 (:105) führen je Art einen Wert vom Steckbrief in den Seed, mit idempotenter Migration. Die frühere Kopplung über die Phase bolting ist aufgelöst: bolting ist Kernrolle (phase_role_map.py:67) und hat in acceptance-5 den Eintrag mid."
      rationale: "Verschiedene Felder, kein Kriterium deckt das andere; gemeinsam sind nur Dateien und Seed-Weg. Absatz in den Consistency notes."
    - kind: prior-art
      target: src/backend/app/domain/engines/phase_role_map.py:61
      resolution: proceed
      evidence: "CORE_PHASES hat 17 Mitglieder (:61-81); acceptance-5 nennt 7 initial + 6 mid + 2 late + ripening + dormancy = 17, jedes genau einmal, keines fehlt, keines fremd. core_phase() gibt einen unbekannten Namen unverändert zurück (:125-129), damit ist 'Kernrolle, die die Tabelle nicht kennt' in acceptance-7 prüfbar. _CORE_TO_EC_PHASE mit Guard (:96-122) bleibt die Vorlage."
    - kind: drift
      target: src/backend/app/common/enums.py:495
      resolution: revisit-after Edit acceptance-8 (Soll-Ergebnis für Indoor-Standorte)
      evidence: "WEATHER_RELEVANT_SITE_TYPES = {OUTDOOR, GREENHOUSE, BALCONY}; der Task iteriert nur diese (irrigation_tasks.py:63). Für indoor, windowsill und grow_tent entsteht heute kein Bedarfsdatensatz, 'dort bleibt der Kc, wie er heute ist' hat dort kein Objekt. Balkon erreicht den Task und fiele unter die Typ-Tabelle; das Kriterium nennt ihn nicht."
    - kind: drift
      target: src/backend/app/domain/calculators/crop_coefficient.py:27
      resolution: revisit-after Edit acceptance-7 (Herkunft 'phase')
      evidence: "KcSource kennt 'phase' und resolve_kc gibt den Phasen-Kc zuerst zurück (:61-62); REQ-037 §3.2 führt ihn als Priorität 1 (:331). acceptance-7 zählt 'in jedem Fall' vier Herkünfte auf, ohne 'phase'; acceptance-6 nennt nur den Vorrang der Art. Ob der bestehende Zweig bleibt, sagt weder ein Kriterium noch Entscheidung F eindeutig."
    - kind: drift
      target: src/backend/app/domain/models/irrigation_demand.py:42
      resolution: revisit-after Edit acceptance-7/-8 (Träger der drei Vermerke, Umfang von 'unbelegt')
      evidence: "Der Datensatz hat nur kc_used und kc_source: str (:41-42). 'Stufe angenommen', 'unbelegt' und 'Freiland-Kc' haben keinen Träger. Nach Entscheidung E sind auch alle Kategoriewerte unbelegt; ob jeder category_default-Datensatz den Vermerk trägt, sagt acceptance-7 nicht. F-31 acceptance-1 liefert keinen dieser Werte (water-balance-widget.md:68)."
    - kind: drift
      target: src/backend/app/domain/engines/phase_role_map.py:53
      resolution: revisit-after Edit acceptance-1 (juvenile ist keine Kernrolle)
      evidence: "acceptance-1 verlangt, in der Vertragstabelle 'Inhalt wie acceptance-5' die Einträge ripening, flushing, juvenile, bolting, bud_break als Festlegung zu kennzeichnen. juvenile ist ein erweiterter Name mit Kernrolle vegetative (:53), in einer Tabelle nach Kernrolle gibt es die Zeile nicht."
    - kind: drift
      target: src/backend/app/services/species_service.py:51
      resolution: revisit-after Betreiberantwort 'Löschen des Pflanzentyps über die API; keiner passt als eigener Wert; Grundmenge der Steckbriefe' (acceptance-2, -4)
      evidence: "acceptance-2 'setzbar … oder keinen' sagt nicht, ob das Zurücksetzen über die API verlangt ist (species_service.py:51-53). acceptance-4 'jeder Steckbrief' schließt Dokumente ein, die keine Art sind (drachenpalmen.md, fünf dahlia_*-Dateien unter spec/knowledge/plants/); Seed-Arten ohne Steckbrief haben kein Soll. acceptance-2 schreibt dreizehn Werte fest, acceptance-3 erlaubt, eine Zeile nicht aufzunehmen: was eine Art mit 'legumes' ohne Tabellenzeile rechnet, ist nicht gesagt."
    - kind: drift
      target: src/backend/app/domain/engines/phase_resource_resolver.py:145
      resolution: proceed
      evidence: "is_rest_phase( wird im Backend nur hier gelesen (:145, :198), nicht im Bedarfs-Task. Entscheidung B sagt 'die bestehende Ruhelogik entscheidet (dry_storage ohne Gießen)'; acceptance-6 liefert über Lesart 3 den Kc der Art oder Kategorie. Die Lesart ist in der Datei festgehalten und widerrufbar. Den in 'Risks' genannten Leser watering_volume_engine.py fand der Grep nicht."
    - kind: drift
      target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:130
      resolution: revisit-after Merge PR #3253
      evidence: "Der Baum steht auf v1.3 (:10) mit acht Zeilen, 'berry / shrub' und 'lawn / green_manure' zusammengefasst, tree 0.45/0.95/0.70 (:130-139). KcPlantType, KcStage und plant_type_default gibt es im Backend nicht (0 Treffer in src/backend/app). acceptance-2, -3, -5, -6, -7 sind gegen diesen Baum nicht prüfbar."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:176
      resolution: proceed
      evidence: "Beim Lauf nannte die Sprint-Datei 'F-36 sieben' Kriterien (:176), es sind neun; :38 und :169 führten die Zuordnung Phase → Stufe noch als offen. Im selben Change nachgezogen (Sprint-Datei, Nachtrag vierte Runde)."
```

### Vor dem Start 2026-12-11

Anlass: Der Betreiber hat am 2026-12-11 „F-36 starten“ angewiesen. Vor dem Start sind die Nacharbeit des Laufs gegen `955e146e9`, die Warnung 1 der Readiness-Prüfung (fünfter und sechster Lauf der Sprint-Datei: Konsistenzlauf vor dem Start von F-36) und das Ablesen von FAO-56 Tabelle 12 erledigt. Gelesen gegen den Arbeitsbaum auf `2d8ecc5f6`; kein Test gelaufen.

**FAO-56 Tabelle 12 an der Quelle (belegt).** Abgerufen am 2026-12-11 von <https://www.fao.org/4/X0490E/x0490e0b.htm> (FAO Irrigation and Drainage Paper 56, Kapitel 6, „TABLE 12. Single (time-averaged) crop coefficients, Kc, and mean maximum plant heights for non stressed, well-managed crops in subhumid climates (RHmin ≈ 45%, u2 ≈ 2 m/s) for use with the FAO Penman-Monteith ETo“). Die Seite wurde roh geladen (HTTP 200, 235 891 Bytes) und die Tabelle aus dem HTML gelesen, nicht über eine Zusammenfassung. Zeilennamen wörtlich, Werte Kc ini / Kc mid / Kc end; ein leeres Feld heißt in der Tabelle, dass der Wert der Gruppenzeile gilt.

| Zeile in Tabelle 12 | Kc ini | Kc mid | Kc end | Verwendung |
|---|---|---|---|---|
| a. Small Vegetables | 0.7 | 1.05 | 0.95 | `vegetable_leafy` (Code 0.70 / 1.05 / 0.95) |
| b. Vegetables - Solanum Family (Solanaceae) | 0.6 | 1.15 | 0.80 | `vegetable_fruit` (Code 0.60 / 1.15 / 0.80) |
| d. Roots and Tubers | 0.5 | 1.10 | 0.95 | `vegetable_root` (Code 0.50 / 1.10 / 0.95) |
| m. Grapes and Berries: Berries (bushes) | 0.30 | 1.05 | 0.50 | `berry` (Code gleich) |
| n. Fruit Trees: Apples, Cherries, Pears - active ground cover, killing frost | 0.50 | 1.20 | 0.95 (Fußnote 18) | `tree` (Code gleich) |
| j. Forages: Turf grass - cool season (Fußnote 15) | 0.90 | 0.95 | 0.95 | `lawn` (Code gleich) |
| c. Vegetables - Cucumber Family (Cucurbitaceae) | 0.5 | 1.00 | 0.80 | `cucurbits` (neu, Festlegung 10) |
| Cantaloupe | 0.5 | 0.85 | 0.60 | Einzelzeile, nicht verwendet |
| Cucumber - Fresh Market | 0.6 | 1.00 (Fußnote 2) | 0.75 | Einzelzeile, nicht verwendet |
| Cucumber - Machine harvest | 0.5 | 1.00 | 0.90 | Einzelzeile, nicht verwendet |
| Pumpkin, Winter Squash | (leer) | 1.00 | 0.80 | Einzelzeile, nicht verwendet |
| Squash, Zucchini | (leer) | 0.95 | 0.75 | Einzelzeile, nicht verwendet |
| Sweet Melons | (leer) | 1.05 | 0.75 | Einzelzeile, nicht verwendet |
| Watermelon | 0.4 | 1.00 | 0.75 | Einzelzeile, nicht verwendet |
| f. Perennial Vegetables (with winter dormancy and initially bare or mulched soil) | 0.5 | 1.00 | 0.80 | Gruppenzeile zu Strawberries, nicht verwendet |
| Strawberries | 0.40 | 0.85 | 0.75 | `strawberry` (neu, Festlegung 10) |
| e. Legumes (Leguminosae) | 0.4 | 1.15 | 0.55 | Kandidat `legumes` |
| Beans, green | 0.5 | 1.05 (Fußnote 2) | 0.90 | Kandidat `legumes`, Empfehlung der Planung |
| Beans, dry and Pulses | 0.4 | 1.15 (Fußnote 2) | 0.35 | Kandidat `legumes` |
| Chick pea | (leer) | 1.00 | 0.35 | nicht vorgeschlagen |
| Fababean (broad bean) - Fresh | 0.5 | 1.15 (Fußnote 2) | 1.10 | Kandidat `legumes` |
| Fababean (broad bean) - Dry/Seed | 0.5 | 1.15 (Fußnote 2) | 0.30 | nicht vorgeschlagen |
| Grabanzo | 0.4 | 1.15 | 0.35 | nicht vorgeschlagen |
| Green Gram and Cowpeas | (leer) | 1.05 | 0.60-0.35 (Fußnote 6) | nicht vorgeschlagen |
| Groundnut (Peanut) | (leer) | 1.15 | 0.60 | nicht vorgeschlagen |
| Lentil | (leer) | 1.10 | 0.30 | nicht vorgeschlagen |
| Peas - Fresh | 0.5 | 1.15 (Fußnote 2) | 1.10 | Kandidat `legumes` |
| Peas - Dry/Seed | (leer) | 1.15 | 0.30 | nicht vorgeschlagen |
| Soybeans | (leer) | 1.15 | 0.50 | nicht vorgeschlagen |

Fußnoten, die zählen (sinngemäß): (1) Kc ini sind allgemeine Werte bei üblicher Bewässerung; bei häufiger Benetzung können sie auf 1,0 bis 1,2 steigen. (2) Bohnen, Erbsen, Hülsenfrüchte, Tomaten, Paprika und Gurken an 1,5 bis 2 m hohen Stangen brauchen höhere Werte: 1,15 für grüne Bohnen, Paprika und Gurken, 1,20 für Tomaten, Trockenbohnen und Erbsen. (6) Der erste Kc end gilt für Frischernte, der zweite für Trockenernte. (15) Die 0,95 für Rasen gelten für 6 bis 8 cm Schnitthöhe; bei sparsamer Bewässerung 0,10 weniger. (18) Kc end der Obstbäume gilt vor dem Laubfall; danach etwa 0,20 auf kahlem Boden und 0,50 bis 0,80 mit wachsender Bodenbegrünung. Unter der Tabelle: Kc mid und Kc end gelten für subhumides Klima (RHmin etwa 45 %, Wind im Mittel 2 m/s).

**Vergleich mit dem Code (belegt).** Alle sechs Zeilen von `KC_DEFAULTS`, die eine Quelle nennen (`src/backend/app/domain/calculators/crop_coefficient.py:63-65`, `:68`, `:70-73`), stimmen in den drei Zahlen und im Zeilennamen (`fao56_row`) mit der Quelle überein; keine Abweichung. Die vier Zeilen ohne Quelle (`herb`, `cannabis`, `shrub`, `green_manure`, `:66-67`, `:69`, `:74`) haben in Tabelle 12 keine Entsprechung und bleiben unbelegt (Entscheidung E). Die Zahlen des Reviews vom 2026-12-10 für die drei neuen Typen stimmen mit den Gruppenzeilen c und e und der Zeile „Strawberries“ überein.

**Hülsenfrüchte, Vorlage für den Betreiber.** Fünf Kandidaten (Tabelle oben). Im Hausgarten werden Bohnen, Erbsen und Dicke Bohnen frisch geerntet; dafür stehen „Beans, green“ (0,50 / 1,05 / 0,90) und die beiden Frisch-Zeilen von Erbse und Dicker Bohne (je 0,50 / 1,15 / 1,10). Die Gruppenzeile (0,40 / 1,15 / 0,55) schließt die Trockenernte ein und ergäbe mit der Rechenregel der Spätstufe 0,85. Empfehlung der Planung: „Beans, green“; sie ist die Frisch-Zeile mit dem niedrigeren Wert der Hauptsaison (Buschform) und ergibt in der Spätstufe 0,975. Die Wahl liegt beim Betreiber; bis dahin bleibt `legumes` gesperrt (acceptance-2, -3).

**Nacharbeit des Laufs gegen `955e146e9` (belegt).**

1. *„Höchstens ein Ort“ in acceptance-8.* Der Run trägt genau ein Feld für den Ort (`src/backend/app/domain/models/planting_run.py:124`), und die Bedarfsberechnung liest nur Runs mit Ort, dessen Standort der berechnete ist (`src/backend/app/data_access/arango/planting_run_repository.py:381-384`). Der Satz stimmt und bleibt (Festlegung 11).
2. *Ortstyp-Schlüssel.* `tent`, `planter`, `shelf` und `container` gibt es als Seed-Werte (`src/backend/app/migrations/seed_data/location_types.yaml:80`, `:125`, `:134`, `:143`); der Ort trägt den Schlüssel in `location_type_key` (`src/backend/app/domain/models/site.py:652`). `CONTAINER_LOCATION_TYPES` enthält weiter `tent` (`bed_soil_hazard.py:38`), `container` steht eigens (`:48`).
3. *Dritter Testfall.* Der Hook zu acceptance-8 nennt jetzt „Gefäß im Gewächshaus“ (Festlegung 12).
4. *Was F-28 an derselben Stelle geändert hat.* Der Aufruf von `resolve_kc` steht seit F-28 (PR #3259) in `_materialise_for_run` (`src/backend/app/tasks/irrigation_tasks.py:162`, vorher `:138-140`) und übergibt weiter nur `phase_kc`, `species_kc` und `plant_category`. Neu davor: Das Wetter des Tages wählt `_pick_weather` über `measured_rain_engine` (`:94-101`, `:197-214`), nach dem lokalen Tag des Standorts; der Bedarfsdatensatz bleibt unter dem UTC-Datum (`:76-79`, `:177`). Der Kc ist davon nicht berührt. Die erste Art des Runs liest `_resolve_species_kc` (`:224-234`), den Phasen-Kc `_resolve_phase_kc` (`:217-221`, weiter über die alten Wachstumsphasen). Der Task hat heute keinen Zugriff auf die Phasensequenzen (`:46-56`); die Auflösung des Phasenschlüssels auf einen Namen gibt es in `PhaseKeyResolver` (`src/backend/app/domain/engines/phase_key_resolver.py:50-99`). Die Hooks zu acceptance-6 und die Zeile „Ein Run, ein Kc“ unter „Risks“ tragen die neuen Zeilen.
5. *Überholter Text im Code, den acceptance-1 und die Umsetzung ersetzen.* `crop_coefficient.py:10-12` und `:17-18` („no production caller does yet … planned with R-27 / F-29“), `irrigation_tasks.py:4` („outdoor or greenhouse“, der Task iteriert auch den Balkon, `enums.py:515`) und `:10` (Kaskade ohne Pflanzentyp).

**Kriterien-Edit dieses Abschnitts.** acceptance-3 nennt jetzt die abgelesenen Zeilen und Werte für `cucurbits` und `strawberry` und sagt für `legumes`, dass der Betreiber die Variante entscheidet. Kein anderes Kriterium ist im Wortlaut geändert.

### Re-run 2026-12-11, erster Lauf vor dem Start

Lauf von `feature-consistency-reviewer@469e5ae52` gegen den Commit `469e5ae52`, nur lesend, kein Test gelaufen. Auslöser: der Edit an acceptance-3, der nie geprüfte Satz in acceptance-8 und die neuen Zeilenanker nach F-28. „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen.

**Verdikt des Agenten: kein Gate-Blocker für `ready → in_progress`** (keine Duplikation, drei Überschneidungen mit `proceed` und Begründung). Dazu zehn Wortlaut-Korrekturen ohne Betreiber und eine Frage zur Substanz von acceptance-8 (Gefäß unter einem Zelt-Ort), die der Agent nicht als Blocker für den Start wertet.

**Überschneidung mit F-29 (overlap, proceed) — Begründung (belegt).** F-29 baut Speicher, Kapazitätskette, Regenanrechnung und Vorausrechnung und nimmt den Kc als gegeben (`soil-water-balance.md:87`: „Die Folgetage rechnen mit dem Kc des laufenden Tages (F-36)“). F-36 ändert nur, welcher Kc in dieselbe Rechnung geht, und legt Herkunft und Vermerke an den Datensatz. Kein Kriterium der einen Datei sagt zu, was eines der anderen zusagt; die Felder am Bedarfsdatensatz sind verschieden. Gemeinsam sind der Regressions-Pin am Aufruf `irrigation_tasks.py:162` (`soil-water-balance.md:82`) und das Ortsmerkmal (`:79`, `:645`). Beides löst die Reihenfolge: F-36 landet zuerst, F-29 schreibt seinen Pin mit festem Kc und bildet seinen Grund „Gefäß“ aus den zwei Mengen, die F-36 getrennt baut (Zelt-Orte, Gefäße). Ein Zusammenlegen ergäbe 21 Kriterien in einer Datei. Folgepunkt für F-29, nicht für F-36: Die Anker in F-29 auf `irrigation_tasks.py` sind seit F-28 veraltet (`soil-water-balance.md:22`, `:43`, `:50`).

**Überschneidung mit F-31 (overlap, proceed) — Begründung (belegt).** F-31 acceptance-6 (`water-balance-widget.md:66`) und acceptance-1 hier schreiben beide den Balkon in REQ-037, an verschiedenen Stellen und für Verschiedenes: F-31 berichtigt, wo Task und Widget überhaupt gelten (§1 `:46`, §2.2 `:237`, §6 `:482`, Definition of Done `:549`), F-36 beschreibt in §3.2, wo innerhalb dieses Bereichs die Typ-Tabelle gilt. Kein Feature baut, was das andere beschreibt; F-31 liefert die Kc-Angaben ausdrücklich nicht (`:61`). Zwischen den beiden Merges nennt REQ-037 den Balkon in §3.2 und in §1 noch nicht; acceptance-1 bindet den Geltungsbereich deshalb an §3.2 und nennt F-31 für die übrigen Stellen. Der Lauf gegen `955e146e9` führte dies als `drift` gegen `REQ-037:46`.

**Überschneidung mit F-35 (overlap, proceed) — Begründung (belegt).** Unverändert: verschiedene Felder am selben Träger (Steckbrief, Seed-Schema, Lader; `premature-bolting-phase-sequence.md:76`, `:80`, `:83`), kein Kriterium liefert, was das andere zusagt. F-35 steht in Sprint 8 und landet nach F-36; `bolting` hat als Kernrolle den Eintrag `mid` (`phase_role_map.py:67`).

**Kein Treffer (belegt):** F-30 (gemeinsam nur die Versionszeile von REQ-037, `rain-deferred-watering-reminder.md:92`) und F-28 (`done`, kein Kc-Kriterium unter den gelesenen Zeilen). Kein Kriterium der vier Dateien sagt ein Vermerk-Feld, einen Pflanzentyp oder eine Zuordnung Phase → Stufe zu.

**Anker.** Alle Zeilenanker der Hooks, des Abschnitts „Vor dem Start 2026-12-11“ und unter „Risks“ hat der Agent bestätigt, mit drei Ungenauigkeiten: Den Test `test_ec_phase_covers_every_core_phase` gibt es nicht (nur als Kommentar in `phase_role_map.py:97`); die Tabelle `_CORE_TO_EC_PHASE` steht in `:99-122`; `PhaseKeyResolver.resolve` reicht bis `phase_key_resolver.py:99` (oben steht `:50-92`). Die Hooks sind berichtigt.

**Wortlaut-Korrekturen, nach dem Lauf eingearbeitet (W1 bis W10 des Agenten).** acceptance-6 und -8: Der Art-Kc geht dem Typ-Kc vor, der bestehende Zweig `phase` steht weiter davor; „wie heute“ ist die bestehende Kaskade ohne Typ-Tabelle. acceptance-5: `legumes` zählt erst mit aufgenommener Zeile, die Tabelle im Code nennt nur zulässige Typen. acceptance-6 und -7: Die Phase ist `current_phase_key`, in beiden Schlüsselräumen aufgelöst; ein nicht auflösbarer Schlüssel zählt wie eine fehlende Phase. acceptance-1: §2.2 ist genannt, der Geltungsbereich an §3.2 gebunden. acceptance-8: Der Ortstyp des Run-Orts entscheidet, andere und leere Ortstypen rechnen mit der Typ-Tabelle ohne Vermerk, ein Run mit verwaistem Ort erreicht die Berechnung nicht. acceptance-7: Die Vermerke sind englische Schlüssel. acceptance-4: „Beschreibung des PR“ gestrichen (prozessintern). Beschreibung: „im Gewächshaus“ ergänzt. Hooks zu acceptance-1, -5, -6, -7, -8 nachgezogen.

**Frage des Agenten zur Substanz, von der Planung geschlossen.** Orte sind verschachtelt (`site.py:651`); nach dem alten Wortlaut hätte ein `planter` unter einem `tent` mit der Typ-Tabelle und „Freiland-Kc“ gerechnet, Entscheidung D nimmt Zelte aus. Festlegung (14) nimmt die engere Lesart: Ein Zelt irgendwo über dem Ort schließt die Typ-Tabelle aus. Eine Regel, die einen `planter` unter einem `tent` verbietet, ist nicht gefunden (kein Treffer für eine Eltern-Typ-Regel in `site.py` und `location_types.yaml`; nicht erschöpfend gesucht). `room` und `building` rechnen nach Festlegung (15) mit der Typ-Tabelle ohne Vermerk. Beide Festlegungen sind dem Betreiber genannt und widerrufbar.

**Vom Agenten nicht gelesen.** FAO-56 an der Quelle (kein Netz); diese Datei `:100-269` (ältere Läufe); F-28, F-30, F-31, F-35 jenseits der zitierten Zeilen, F-29 nur Frontmatter, Kriterien und Hooks; die übrigen 30 Feature-Dateien außer Frontmatter und Stichworten; Arten-API, Seed-Schemas, Lader, Konverter, Migrationen; `src/frontend`; REQ-037 `:261-357` und `:440-472`, alle anderen Specs; Sprint-Datei und Roadmap.

Block des Laufs gegen `955e146e9`, bis zum Lauf gegen `469e5ae52` im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@955e146e9
  findings:
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: soil-water-balance.md acceptance-7 (Regressionstest mit festen Zahlen) und acceptance-6 hier pinnen 'heute' am selben Aufruf (irrigation_tasks.py:138-140); F-29 acceptance-4 und acceptance-8 hier brauchen dasselbe Ortsmerkmal.
    rationale: F-29 baut Speicher, Regenanrechnung und Vorausrechnung und nimmt den Kc als gegeben; F-36 ändert nur, welcher Kc in dieselbe Rechnung geht. Kein Kriterium deckt das andere. F-36 landet zuerst, F-29 schreibt seinen Regressionstest mit festem Kc und verwendet das Gefäß-Merkmal aus F-36.
  - kind: overlap
    target: F-35
    resolution: proceed
    evidence: premature-bolting-phase-sequence.md acceptance-3, -10 und acceptance-4 hier führen je Art einen Wert vom Steckbrief in den Seed, mit idempotenter Migration; bolting hat in acceptance-5 den Eintrag mid.
    rationale: Verschiedene Felder (Pflanzentyp gegen Abschnitt 'Vorzeitiges Schossen'), kein Kriterium liefert, was das andere zusagt; gemeinsam sind nur Steckbriefe, Seed-Schemas und Lader. Die serielle Reihenfolge fängt den Dateikonflikt auf.
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (Festlegung 8)
    resolution: proceed
    evidence: Der Halbsatz 'bei mehreren Orten eines Runs gilt der vorsichtigere Fall' widersprach acceptance-8; nach dem Lauf gestrichen. Nach dem Lauf sagt acceptance-8 außerdem 'höchstens ein Ort' statt 'genau einem Ort' (ein Run ohne Ort erreicht die Berechnung nicht); dieser Wortlaut ist nicht geprüft.
  - kind: prior-art
    target: src/backend/app/domain/models/bed_soil_hazard.py:38
    resolution: proceed
    evidence: CONTAINER_LOCATION_TYPES = {planter, tent, shelf} (:38), NON_BED_VESSEL_LOCATION_TYPES = {container} (:48); der Hook zu acceptance-8 verlangt ein eigenes Set, weil das bestehende tent enthält. WEATHER_RELEVANT_SITE_TYPES in enums.py:515.
  - kind: prior-art
    target: src/backend/app/domain/calculators/crop_coefficient.py:35
    resolution: proceed
    evidence: KcSource hat genau die fünf Werte aus acceptance-7; resolve_kc nimmt plant_type und stage schon an (:99-122), der Task übergibt beide nicht (irrigation_tasks.py:140). is_rest_phase wird nur in phase_resource_resolver.py:145 und :198 gelesen.
  - kind: drift
    target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:46
    resolution: proceed
    evidence: REQ-037 v1.4 sagt 'outdoor, greenhouse' (:46), acceptance-8 nennt auch den Balkon (wie enums.py:515); den Balkon zieht F-31 acceptance-6 nach. :20 und :158 sowie crop_coefficient.py:12 nennen noch 'R-27 / F-29' und 'kein Feld für den Pflanzentyp'; acceptance-1 ersetzt diese Sätze.
```

### Re-run 2026-12-11, zweiter Lauf vor dem Start

Lauf von `feature-consistency-reviewer@4d230eb04` gegen den Commit `4d230eb04`, nur lesend, kein Test gelaufen; eng auf den geänderten Wortlaut (acceptance-1, -4, -5, -6, -7, -8, Beschreibung, Hooks, Festlegungen 14 bis 18). Der Block dieses Laufs steht im Frontmatter.

**Verdikt des Agenten: kein Gate-Blocker für `ready → in_progress`; keine neue Betreiberfrage, die die Substanz eines Kriteriums ändert.** Die neun Kriterien sind im jetzigen Wortlaut bestimmbar und widersprechen weder einander noch den Hooks noch den Entscheidungen A bis F und der fünften Runde. Offen bleiben die drei bekannten Punkte (Hülsenfrucht-Variante, Namensvarianten, `room`/`building`).

**Überschneidung mit F-29 (overlap, proceed) — Begründung (belegt).** Wie im ersten Lauf des Tages. Festlegung (14) verkleinert die Reibung: Die Vereinigung aus Zelt-Menge (samt Orten darunter) und Gefäß-Menge ist genau das, was F-29 unter „Gefäß“ in den Rückfall stellt (`soil-water-balance.md:79`); ein Gefäß im Zelt fällt in beiden Features auf dieselbe Seite. Folgepunkt für F-29 beim Start: `soil-water-balance.md:645` nennt als Zelt nur `tent`.

**Überschneidung mit F-31 (overlap, proceed) — Begründung (belegt).** acceptance-1 nennt jetzt auch §2.2; das trifft denselben Abschnitt wie F-31 acceptance-6 (`water-balance-widget.md:66`), aber nicht denselben Satz: F-31 berichtigt die Standorttypen, F-36 ergänzt `kc_source` und das Vermerk-Feld am Modell (`REQ-037:184-222`). Kein Feature baut, was das andere beschreibt.

**Überschneidung mit F-35 (overlap, proceed) — Begründung (belegt).** Unverändert; acceptance-4 hat nur den prozessinternen Halbsatz verloren.

**acceptance-8 gegen den Code (belegt), jeder Fall mit genau einem Ergebnis:** `tent` oder ein Ort mit `tent` darüber → Kaskade ohne Typ-Tabelle, kein Vermerk (`site.py:651`); `planter`, `shelf`, `container` ohne Zelt darüber → Typ-Tabelle und „Freiland-Kc“ (`location_types.yaml:125`, `:134`, `:143`); jeder andere Ortstyp, auch leer → Typ-Tabelle ohne Vermerk (Default `''`, `site.py:652`); Run ohne Ort oder mit verwaistem Ort → kein Datensatz (`planting_run_repository.py:381`, `:383-384`); Indoor-Standort → kein Datensatz (`enums.py:515`, `irrigation_tasks.py:74`). Ein Elternverweis ins Leere macht den Ort nicht zum Zelt-Ort.

**Anker.** Alle geänderten Anker bestätigt (Hooks zu acceptance-1, -5, -6, -8).

**Nach dem Lauf nachgezogen, nur Wortlaut (N1, N2 des Agenten), kein weiterer Lauf:** die Klammer in acceptance-7 nennt auch den Kc der Phase; der Hook zu acceptance-6 sagt „über den Typ-Kc“; der Hook zu acceptance-8 prüft ein Zelt zwei Ebenen darüber, einen Elternverweis ins Leere und den verwaisten Ort.

**Vom Agenten nicht gelesen.** Diese Datei `:118-299`; die Feature-Dateien außer F-29, F-30, F-31, F-35 (dort die Kriterien); REQ-037 außerhalb `:14-225` und `:358-379`; `site_service.py` (ob es eine Vorfahren-Schleife oder einen Zyklenschutz gibt); `SiteType`; Arten-API, Seed-Weg, Migrationen, Frontend, Steckbriefe, Sprint-Datei, Roadmap, FAO-56.

Block des Laufs gegen `469e5ae52`, bis zum Lauf gegen `4d230eb04` im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-11
  agent_version: feature-consistency-reviewer@469e5ae52
  findings:
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: soil-water-balance.md:82 (acceptance-7, 'denselben Bedarf wie heute') und acceptance-6 hier pinnen 'heute' am selben Aufruf (irrigation_tasks.py:162); soil-water-balance.md:79 führt 'Kübel, Töpfe und Zelte' unter einem Grund 'Gefäß', acceptance-8 hier trennt Zelt-Ort und Gefäß; soil-water-balance.md:645 sagt 'F-29 verwendet dasselbe Merkmal'.
    rationale: F-29 baut Speicher, Regenanrechnung und Vorausrechnung und nimmt den Kc als gegeben (soil-water-balance.md:87); F-36 ändert nur, welcher Kc in dieselbe Rechnung geht. Kein Kriterium deckt das andere. F-36 landet zuerst, F-29 schreibt seinen Pin mit festem Kc und bildet seinen Grund 'Gefäß' aus den zwei Mengen, die F-36 getrennt baut.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: water-balance-widget.md:66 (acceptance-6) sagt die Standorttypen einschließlich Balkon in REQ-037 §1, §2.2, §6 und der Definition of Done zu; acceptance-1 hier sagt den Geltungsbereich nach acceptance-8 (mit Balkon) in §3.2 zu; REQ-037:46 nennt nur outdoor und greenhouse. water-balance-widget.md:61 schließt die Kc-Angaben aus der Antwort aus.
    rationale: Beide schreiben den Balkon in REQ-037, an verschiedenen Stellen und für Verschiedenes; F-31 berichtigt, wo Task und Widget gelten, F-36 beschreibt in §3.2, wo darin die Typ-Tabelle gilt. acceptance-1 bindet den Geltungsbereich an §3.2 und nennt F-31 für die übrigen Stellen.
  - kind: overlap
    target: F-35
    resolution: proceed
    evidence: premature-bolting-phase-sequence.md:76 und :83 (acceptance-3, -10) führen je Art einen Steckbrief-Abschnitt und eine Zeile 'Phasensequenz' in die Seed-Daten, mit idempotenter Migration (:80); acceptance-4 hier führt die Zeile 'Pflanzentyp' denselben Weg. bolting ist Kernrolle (phase_role_map.py:67) mit Eintrag mid.
    rationale: Verschiedene Felder am selben Träger, kein Kriterium liefert, was das andere zusagt. F-35 steht in Sprint 8 und landet nach F-36; die serielle Reihenfolge fängt den Dateikonflikt auf.
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (acceptance-6 gegen acceptance-7)
    resolution: proceed
    evidence: acceptance-6 sagte 'Ein Kc an der Art geht in jeder Phase vor'; resolve_kc gibt phase_kc vor species_kc zurück (crop_coefficient.py:114-117), acceptance-7 lässt den Zweig phase unverändert. Nach dem Lauf im Wortlaut berichtigt (acceptance-6, -8).
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (acceptance-5 gegen acceptance-2, -3)
    resolution: proceed
    evidence: acceptance-5 nannte legumes unter den einjährigen Typen, obwohl legumes ohne Tabellenzeile kein zulässiger Wert ist (enums.py:32-42). Nach dem Lauf im Wortlaut berichtigt.
  - kind: drift
    target: src/backend/app/domain/engines/phase_role_map.py:97
    resolution: proceed
    evidence: Der Hook zu acceptance-5 nannte als Vorlage test_ec_phase_covers_every_core_phase; den Test gibt es nicht (einziger Treffer ist der Kommentar :97), der nächste ist tests/unit/domain/engines/test_phase_role_map.py:63-67. Hook nach dem Lauf berichtigt.
  - kind: drift
    target: spec/req/REQ-037_Evapotranspiration-Bewaesserung.md:184
    resolution: proceed
    evidence: Das Modell IrrigationDemand in §2.2 (:184-222) kennt weder kc_source noch ein Vermerk-Feld; acceptance-1 nannte nur §2.1 und §3.2. Zu ersetzende Sätze stehen in :20, :149, :154, :156, :158, :366, :372, :374. Kriterium und Hook nach dem Lauf ergänzt.
  - kind: prior-art
    target: src/backend/app/domain/models/site.py:651
    resolution: proceed
    evidence: Orte sind verschachtelt (parent_location_key, :651); ein planter unter einem tent hätte nach dem alten Wortlaut mit der Typ-Tabelle gerechnet, Entscheidung D nimmt Zelte aus. tent, shelf, room und building tragen is_indoor true (location_types.yaml:83, :137, :56, :47). Der Agent führte den Befund als Betreiberfrage (revisit-after); die Planung hat ihn nach dem Lauf mit der engeren Lesart geschlossen (Festlegung 14, 15).
  - kind: prior-art
    target: src/backend/app/domain/models/planting_run.py:124
    resolution: proceed
    evidence: location_key ist ein einzelnes optionales Feld (:124); get_runs_at_site filtert location_key != null und verlangt einen vorhandenen Ort am berechneten Standort (planting_run_repository.py:381-384). Pflanzen tragen einen eigenen Ort (planting_run_service.py:1503).
  - kind: prior-art
    target: src/backend/app/domain/models/planting_run.py:121
    resolution: proceed
    evidence: Die Phase des Runs ist current_phase_key (:121, gesetzt in planting_run_service.py:1536 und :1319-1322); _resolve_phase_kc liest nur die alten Wachstumsphasen (irrigation_tasks.py:217-221); PhaseKeyResolver.resolve löst beide Schlüsselräume auf und liefert name '' bei fehlender Definition (phase_key_resolver.py:61-99, :80).
  - kind: prior-art
    target: src/backend/app/domain/calculators/crop_coefficient.py:35
    resolution: proceed
    evidence: KcSource hat die fünf Werte aus acceptance-7 (:35); resolve_kc nimmt plant_type und stage an (:99-122) und liefert für late den Tabellenwert, nicht das Mittel (:119); einziger Produktionsaufruf irrigation_tasks.py:162 ohne beide. IrrigationDemand.kc_source ist ein freier str (irrigation_demand.py:42), ein Vermerk-Feld fehlt.
```

### Re-run 2026-12-11, nach den zwei Betreiberentscheidungen (nach dem Start)

Lauf von `feature-consistency-reviewer` gegen den **Arbeitsbaum** auf `1c6994639` (Baum gelesen, die Kriterien-Edits waren nicht committet), nur lesend, kein Test gelaufen. Auslöser: Edits an acceptance-2, -3, -4, -5 und den Hooks zu -3 und -4 nach den Betreiberentscheidungen vom 2026-12-11 (Hülsenfrüchte = „Beans, green“; sechs ausdrückliche Namenspaare). „Belegt“ heißt: vom Agenten an der genannten Stelle gelesen. Der Block dieses Laufs steht im Frontmatter.

**Verdikt des Agenten: kein Gate-Blocker; F-36 bleibt `in_progress`.** Keine Duplikation. acceptance-2, -3 und -5 sind untereinander und mit -6, -7, -8, den Hooks, der Beschreibung und den Entscheidungen widerspruchsfrei: dreizehn Werte, drei benannte Quellzeilen, `ripening` deckt alle dreizehn Typen genau einmal (acht einjährige, fünf mehrjährige); 0,50 / 1,05 / 0,90 steht übereinstimmend in acceptance-3, im Hook, in der abgelesenen Tabelle und in der Entscheidung; `legumes` ist eine belegte Zeile und trägt kein „unbelegt“.

**Überschneidung mit F-29 (overlap, proceed) — Begründung (belegt).** Unverändert: F-29 nimmt den Kc als gegeben (`soil-water-balance.md:87`), F-36 ändert nur, welcher Kc in die Rechnung geht. Eine Tabellenzeile und sechs Namenspaare berühren kein Kriterium von F-29 (Stichwortsuche ohne Treffer).

**Überschneidung mit F-31 (overlap, proceed) — Begründung (belegt).** Unverändert (`water-balance-widget.md:61`, `:66`): Die Zeile `legumes` steht in REQ-037 §2.1, das F-31 nicht anfasst.

**Überschneidung mit F-35 (overlap, proceed) — Begründung (belegt).** Vier der sechs Paare (Radieschen, Fenchel, Möhre, Weißkohl) nennt auch F-35 acceptance-3 als Steckbrief-Quelle (`premature-bolting-phase-sequence.md:76`, `:198`, `:384`). Verschiedene Felder am selben Träger; F-35 landet nach F-36 und verwendet dessen Paarliste statt einer zweiten (Notiz für F-35 beim Start).

**Die sechs Paare am Baum (belegt):** `daucus_carota.md:15` „Daucus carota subsp. sativus“ ↔ Daucus carota (`species.yaml:607`); `foeniculum_vulgare.md:15` „Foeniculum vulgare var. azoricum“ ↔ Foeniculum vulgare (`:646`); `raphanus_sativus_var_sativus.md:15` ↔ Raphanus sativus (`:962`); `mentha_x_piperita.md:15` „Mentha × piperita“ ↔ Mentha piperita (`:418`); `brassica_oleracea_var_capitata.md:15` „… f. alba“ ↔ Brassica oleracea var. capitata (`:1049`); `phalaenopsis_spp.md:15` ↔ Phalaenopsis hybrida (`plant_info_indoor_3.yaml:488`).

**Befund zur Grundmenge (drift, proceed; belegt).** `dahlia_x_hybrida_armateras.md:29` nennt als Art „Dahlia pinnata“ und paart über den Namen mit der Seed-Art (`plant_info.yaml:43`), während acceptance-4 „die `dahlia_*`-Dateien“ ausnahm. Die Planung schließt das mit Festlegung (19): armateras gehört zur Grundmenge; das ist die Lesart, auf der die Zählung „199 Paare, vier `dahlia_*`-Dateien ohne Seed-Art“ schon beruht.

**Befund zum Prüfwerkzeug (drift und prior-art, proceed; belegt).** `seed_steckbrief_consistency.py:12-13` führt den Vertrag als „Seed = Quelle, Steckbrief folgt“ und kennt keine Namenspaare (`:279-282`, `:437`). Für den Pflanzentyp kehrt die Umsetzung die Richtung um; die Paarliste gilt nach Festlegung (20) nur für den Pflanzentyp, damit das bestehende Gate für die fünf Lebenszyklus-Attribute der sechs Steckbriefe nicht ungeprüft erweitert wird.

**Wortlaut-Korrekturen, nach dem Lauf eingearbeitet (W1 bis W9 des Agenten), kein weiterer Lauf:** „Risks“ und „Open questions“ sagen nicht mehr, `legumes` sei gesperrt oder die sechs Arten blieben ohne Typ; der Hook zu acceptance-4 nennt die sechs Seed-Namen; acceptance-4 und sein Hook nennen die fünf Dokumente außerhalb der Grundmenge beim Namen; die Entscheidung sagt „tragen die Zeile (Wert oder leer)“ statt „bekommen einen Typ“ (Phalaenopsis bleibt voraussichtlich leer). Überholte Sätze in datierten Einträgen (Entscheidung D, fünfte Runde, Festlegungen 4 und 18) bleiben als Chronik stehen; der Eintrag vom 2026-12-11 nach dem Start hebt sie auf.

**Vom Agenten nicht gelesen.** Diese Datei `:251-292` und `:368-403`; F-29, F-31, F-35 im Volltext (nur Stichworttreffer und die zitierten Zeilen); alle übrigen Feature-Dateien; REQ-037, `spec/analysis/`, FAO-56 an der Quelle (die Werte für „Beans, green“ nur gegen die hier abgelegte Tabelle); die Guards `test_req037_kc_tables_match_spec.py` und `test_steckbrief_seed_consistency.py`; `.pre-commit-config.yaml`, `backend.yml`; Seed-Dateien außer den Namenszeilen (die Zahlen 210 / 207 / 199 nicht nachgezählt); ob die sechs Steckbriefe in den fünf bestehenden Attributen von ihren Seed-Gegenstücken abweichen; Arten-API, Seed-Schemas, Lader, Migrationen, Frontend, `phase_role_map.py`, `irrigation_tasks.py`, Sprint-Datei, Roadmap. Die drei drift- und zwei prior-art-Einträge des Blocks `@4d230eb04` hat der Agent nicht neu bewertet; sie sind von den zwei Entscheidungen unberührt und gelten weiter.

Block des Laufs gegen `4d230eb04`, bis zu diesem Lauf im Frontmatter, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-11
  agent_version: feature-consistency-reviewer@4d230eb04
  findings:
  - kind: overlap
    target: F-29
    resolution: proceed
    evidence: soil-water-balance.md:79 (acceptance-4, 'Kübel, Töpfe und Zelte stehen immer im Rückfall', ein Grund 'Gefäß') gegen acceptance-8 hier (Zelt-Ort ist tent und jeder Ort darunter; Gefäß ist planter, shelf oder container, kein Zelt-Ort); soil-water-balance.md:82 und acceptance-6 hier pinnen 'heute' am selben Aufruf (irrigation_tasks.py:162); soil-water-balance.md:87 nimmt den Kc als gegeben.
    rationale: F-29 baut Speicher, Kapazitätskette, Regenanrechnung und Vorausrechnung und nimmt den Kc als gegeben; F-36 ändert nur, welcher Kc in dieselbe Rechnung geht, und legt Herkunft und Vermerke an den Datensatz. Kein Kriterium deckt das andere. Die Vereinigung aus Zelt-Menge und Gefäß-Menge ist, was F-29 unter 'Gefäß' in den Rückfall stellt. F-36 landet zuerst, F-29 schreibt seinen Pin mit festem Kc.
  - kind: overlap
    target: F-31
    resolution: proceed
    evidence: water-balance-widget.md:66 (acceptance-6, Standorttypen mit Balkon in REQ-037 §1, §2.2, §6, Definition of Done) gegen acceptance-1 hier (Geltungsbereich in §3.2; kc_source und Vermerk-Feld am Modell in §2.2, REQ-037:184-222); water-balance-widget.md:61 schließt die Kc-Angaben aus der Antwort aus.
    rationale: Beide schreiben in REQ-037, an verschiedenen Sätzen und für Verschiedenes; F-31 berichtigt, wo Task und Widget gelten, F-36 beschreibt, wo darin die Typ-Tabelle gilt, und ergänzt zwei Felder. Kein Feature baut, was das andere beschreibt; die serielle Reihenfolge fängt den Dateikonflikt auf.
  - kind: overlap
    target: F-35
    resolution: proceed
    evidence: premature-bolting-phase-sequence.md:76 und :83 (acceptance-3, -10) und :80 (idempotente Migration) gegen acceptance-4 hier (Zeile 'Pflanzentyp', selber Weg); bolting ist Kernrolle (phase_role_map.py:67) mit Eintrag mid in acceptance-5.
    rationale: Verschiedene Felder am selben Träger (Steckbrief, Seed-Schema, Lader); kein Kriterium liefert, was das andere zusagt. F-35 steht in Sprint 8 und landet nach F-36.
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (acceptance-7, Klammer zum Vermerk 'Stufe angenommen')
    resolution: proceed
    evidence: Die Klammer nannte 'nicht bei einem Kc der Art und nicht an einem Zelt-Ort', nicht den Zweig phase, der vor beiden steht (crop_coefficient.py:114-115; irrigation_tasks.py:217-221). Die Bedingung davor entscheidet richtig. Nach dem Lauf ergänzt.
  - kind: drift
    target: project/features/species-kc-plant-type-stage.md (Hook acceptance-8 gegen acceptance-8)
    resolution: proceed
    evidence: Der Hook prüfte nur den direkten Elternort und pinnte nur den Run ohne Ort (planting_run_repository.py:381), nicht den verwaisten Ort (:383-384). Nach dem Lauf ergänzt.
  - kind: drift
    target: project/features/soil-water-balance.md:645
    resolution: revisit-after Start von F-29
    evidence: F-29 :645 nennt 'Zelt, tent'; nach Festlegung 14 ist Zelt-Ort auch jeder Ort unter einem tent. Notiz in F-29, kein Kriterium.
  - kind: prior-art
    target: src/backend/app/data_access/arango/planting_run_repository.py:381
    resolution: proceed
    evidence: get_runs_at_site filtert location_key != null (:381) und 'loc != null AND loc.site_key == @site_key' (:384); der letzte Satz von acceptance-8 ist heutiges Verhalten. Location.location_type_key hat den Default '' (site.py:652).
  - kind: prior-art
    target: src/backend/app/domain/engines/phase_role_map.py:61
    resolution: proceed
    evidence: CORE_PHASES hat 17 Einträge (:61-81), acceptance-5 nennt genau diese (7 initial, 6 mid, 2 late, ripening, dormancy). core_phase gibt einen unbekannten Namen unverändert zurück (:129), auch '' aus phase_key_resolver.py:80; beides fällt nach acceptance-7 auf mid.
```

## Risks

- **Voraussetzung PR #3253 (Issue #3160) — erfüllt.** `KcPlantType`, `KcStage`, `KC_DEFAULTS`, `KC_CATEGORY_FALLBACK` und die neue Signatur von `resolve_kc` stehen seit dem Merge vom 2026-12-10 (`20eb4e2a7`) auf `develop`.
- **FAO-56 Tabelle 12 ist am 2026-12-11 an der Quelle abgelesen** (Einzelheiten unter „Consistency notes“, Abschnitt „Vor dem Start 2026-12-11“). Die Zahlen des Reviews vom 2026-12-10 für die drei neuen Typen stimmen mit den Gruppenzeilen der Quelle überein (Kürbisgewächse 0,50 / 1,00 / 0,80; Hülsenfrüchte 0,40 / 1,15 / 0,55; Erdbeere 0,40 / 0,85 / 0,75), ebenso die sechs belegten Zeilen im Code. `legumes` trägt nach der Betreiberentscheidung vom 2026-12-11 nicht die Gruppenzeile, sondern „Beans, green“ (0,50 / 1,05 / 0,90). Offen bleibt der Bericht des Reviews unter `spec/analysis/` (acceptance-1).
- **Die Tabellenwerte gelten für ein subhumides Klima** (RHmin etwa 45 %, Wind etwa 2 m/s; Kopfzeile von Tabelle 12) und für gut versorgte Bestände. F-36 korrigiert nicht nach Klima oder Wuchshöhe; an Stangen gezogene Gurken oder Bohnen (Fußnote 2 der Tabelle: 1,15 statt 1,00 / 1,05) rechnen mit dem Zeilenwert. Kc ini ist nach Fußnote 1 nur ein Richtwert bei üblicher Benetzung.
- **`vegetative` = `mid` überschätzt den Bedarf im frühen Wachstum.** FAO-56 kennt zwischen Anfang und Hauptsaison eine Entwicklungsphase mit steigendem Kc; `KcStage` hat drei Stufen. Bekannt und hingenommen; eine Interpolation ist ein späterer Schritt.
- **`late` ist der Endwert der Saison.** Die Software rechnet in der Spätstufe mit dem Mittel aus `mid` und `late`; das nähert den linearen Abfall aus FAO-56 mit einem Wert an und überschätzt am Ende, unterschätzt am Anfang der Spätstufe.
- **Festlegungen ohne Quelle in der Zuordnung:** `ripening` für mehrjährige Typen, `flushing`, `juvenile`, `bolting`, `bud_break`. Sie sind in REQ-037 als solche gekennzeichnet (acceptance-1).
- **Kartoffel und Zwiebel weichen in der Spätstufe ab** (FAO-56 führt für sie eigene Endwerte). Vorerst hingenommen; sie rechnen mit der Zeile ihres Typs.
- **Die Empfehlungen ändern sich.** Beerensträucher bekommen am Anfang der Saison weniger Wasser empfohlen, Obstbäume in der Hauptsaison mehr; beides wird erst mit diesem Feature wirksam.
- **Unbelegte Zeilen bleiben.** `herb`, `cannabis`, `shrub`, `green_manure` und alle Werte je Pflanzenkategorie haben keine Quelle und sind als unbelegt gekennzeichnet; Kamerplanter rechnet für diese Kulturen weiter mit einem unbelegten Default. Die Quellenrecherche ist nicht Teil von F-36.
- **Der Vorrang eines Kc an der Phase bleibt wirkungslos** für Runs auf einer Phasensequenz: Der Task liest die alten Wachstumsphasen, der Run trägt den Schlüssel eines Sequenz-Eintrags. F-36 stellt den Vorrang nicht her (Betreiberentscheidung 2026-12-10, vierte Runde); die Lücke ist bekannt und bleibt.
- **Ruhephasen in der Bedarfsberechnung.** Die Bedarfsberechnung selbst kennt heute keine Ruhelogik (`irrigation_tasks.py` ohne Treffer zu `dormancy` oder `rest`, gelesen am 2026-12-10); die bestehende Ruhelogik sitzt in `is_rest_phase` (`phase_role_map.py:144-146`) und ihrem Leser (`phase_resource_resolver.py:145`, `:198`). „Wie heute“ in acceptance-6 heißt deshalb: Kc der Art oder der Pflanzenkategorie; ob für `dry_storage` ein Bedarf gar nicht erst entsteht, ändert F-36 nicht.
- **Gewächshaus und Balkon.** Die Entscheidung nimmt Zelt und Indoor aus; Gewächshaus und Balkon sind wetterrelevante Standorte und rechnen mit der Typ-Tabelle, obwohl deren Werte Freilandwerte sind. Gefäße tragen dafür den Vermerk „Freiland-Kc“ (acceptance-8).
- **Die meisten Datensätze tragen „unbelegt“.** Alle Werte je Pflanzenkategorie sind ohne Quelle; solange eine Art keinen Typ mit belegter Zeile trägt, steht der Vermerk an ihrem Bedarfsdatensatz (acceptance-7).
- **Keiner der Typen passt für Zimmerpflanzen, Orchideen, Sukkulenten und Zwiebelgewächse im Zierbereich.** Für sie bleibt der Wert je Pflanzenkategorie; die Zahl der Arten ohne Typ ist erst nach der Steckbrief-Pflege bekannt.
- **Rund 210 Steckbriefe** sind zu pflegen (`spec/knowledge/plants/`, 210 Dateien am 2026-12-10); die Seed-YAML wird daraus erzeugt, nicht von Hand geändert.
- **Der Seed-Weg ist nicht vorbereitet.** Der Konverter `plant-info-to-seed-yaml`, die Steckbrief-Vorlage, die Seed-Schemas und die Lader kennen das neue Feld nicht; acceptance-4 nennt diese Arbeit nicht eigens, sie ist Voraussetzung dafür.
- **Kopplung an F-35 (vorzeitiges Schossen).** F-35 führt die Phase `bolting` als Sequenz-Eintrag ein und bindet elf Arten von `indoor_default` an Gemüse-Sequenzen um. Weil die Tabelle nach Kernrolle geschlüsselt ist und `bolting` eine Kernrolle mit Eintrag (`mid`) ist, braucht F-35 keinen neuen Tabelleneintrag. Bis F-35 umgebunden hat, rechnet F-36 für diese Arten (darunter Salat) mit den Phasen von `indoor_default`.
- **Ein Run, ein Kc.** Die Bedarfsberechnung nimmt die erste Art eines Runs (`irrigation_tasks.py:224-234`); ein Run mit mehreren Arten rechnet mit dem Typ dieser einen Art. F-36 ändert das nicht.

## Open questions

_Stand 2026-12-11 (Start von F-36); die Lage nach der fünften Betreiberrunde vom 2026-12-10 gilt weiter: „Keiner passt“, das Leeren des Pflanzentyps und die Grundmenge der Steckbriefe sind entschieden (siehe „Betreiberentscheidungen“); die Nacharbeit der Planung aus dem zweiten Konsistenzlauf ist in acceptance-1, -2, -3, -7 und -8 eingearbeitet. Keine offene Frage sperrt `ready`. Die Hülsenfrucht-Variante und die Namensvarianten sind seit dem 2026-12-11 (nach dem Start) entschieden._

- **Variante für Hülsenfrüchte (acceptance-3) — am 2026-12-11 entschieden: „Beans, green“ (siehe „Betreiberentscheidungen“); der folgende Stand ist der vor der Entscheidung.** Seit dem 2026-12-11 an der Quelle abgelesen. Kandidaten aus FAO-56 Tabelle 12 (Kc ini / mid / end): Gruppenzeile „e. Legumes (Leguminosae)“ 0,40 / 1,15 / 0,55; „Beans, green“ 0,50 / 1,05 / 0,90; „Peas - Fresh“ und „Fababean (broad bean) - Fresh“ je 0,50 / 1,15 / 1,10; „Beans, dry and Pulses“ 0,40 / 1,15 / 0,35. Empfehlung der Planung: „Beans, green“ (frisch geerntete Buschbohne; in der Spätstufe gerechnet 0,975). Die Gruppenzeile mittelt über Trockenernte und ergäbe in der Spätstufe 0,85, obwohl frisch geerntete Hülsenfrüchte bis zur Ernte grün stehen. Bis zur Entscheidung war `legumes` kein zulässiger Wert; seit ihr ist er zulässig (acceptance-2, -3, -5).
- **Namensvarianten zwischen Steckbrief und Seed (acceptance-4) — am 2026-12-11 entschieden: die sechs Paare werden ausdrücklich geführt (siehe „Betreiberentscheidungen“); der folgende Stand ist der vor der Entscheidung.** Gemessen am 2026-12-11: 210 Steckbriefe, 207 verschiedene Seed-Arten, 199 Paare über den wissenschaftlichen Namen. Elf Steckbriefe haben keine Seed-Art gleichen Namens: `drachenpalmen.md` und vier `dahlia_*`-Dateien (Sammel- und Sortendokumente, außerhalb der Grundmenge) sowie sechs, deren Gewächs im Seed unter einem anderen Namen steht (`daucus_carota.md`, `foeniculum_vulgare.md`, `raphanus_sativus_var_sativus.md`, `mentha_x_piperita.md`, `brassica_oleracea_var_capitata.md`, `phalaenopsis_spp.md`). Acht Seed-Arten haben keinen Steckbrief gleichen Namens, sechs davon sind diese Gegenstücke (Daucus carota, Foeniculum vulgare, Raphanus sativus, Mentha piperita, Brassica oleracea var. capitata, Phalaenopsis hybrida), dazu Dracaena fragrans und Dahlia x cultorum. Nach Festlegung (18) wären Möhre, Fenchel, Radieschen, Pfefferminze und Weißkohl ohne Typ geblieben; mit der Entscheidung gehören die sechs Paare zur Grundmenge (acceptance-4).
- **Ortstypen `room` und `building` an wetterrelevanten Standorten (acceptance-8) — dem Betreiber am 2026-12-11 vorgelegt, kein Einwand; bleibt widerrufbare Festlegung der Planung, blockiert nichts.** Sie tragen `is_indoor: true` und rechnen nach Festlegung (15) mit der Typ-Tabelle ohne Vermerk; Entscheidung D nennt nur Zelte und Indoor-Standorte. Ebenso zur Kenntnis: Festlegung (14), Gefäß unter einem Zelt-Ort ohne Typ-Tabelle.
- **Wo der Nutzer die Herkunft des Kc sieht — nicht entschieden, blockiert nichts.** Planungsstand: nicht in F-31. Der Bedarfsdatensatz hält Herkunft und Vermerke fest (acceptance-7); kein Kriterium von F-36 oder F-31 zeigt sie an.
- **Umbenennung von `vegetable_leafy` — vom Review vorgeschlagen, nicht entschieden; blockiert nichts.** Die FAO-56-Gruppe „Small Vegetables“ enthält auch Möhre und Zwiebel. Bis zur Entscheidung legt der Steckbrief je Art fest, ob sie `vegetable_leafy` (nach der FAO-Gruppe) oder `vegetable_root` (nach dem Namen) trägt.
- **Formularfeld — blockiert nichts.** acceptance-2 sagt nur die API zu. Ob der Pflanzentyp im Arten-Formular pflegbar sein soll, ist nicht gesagt.
- **Entwurfsarbeit ohne Betreiber:** die Schreibweise der drei neuen Schlüssel (hier `cucurbits`, `legumes`, `strawberry`); der Feldname der Vermerke am Bedarfsdatensatz; wie das Leeren des Pflanzentyps am Repository vorbeikommt, das ein `None` verwirft; die Anpassung von Konverter, Steckbrief-Vorlage, Seed-Schemas und Ladern.

## References

- Issue #3160 und PR #3253 (`fix/3160-kc-three-phase-table`, am 2026-12-10 gemergt als `20eb4e2a7`, nach dem zweiten Konsistenzlauf): Kc-Tabelle nach FAO-56 Tab. 12 in REQ-037 §2.1 v1.4 und in `src/backend/app/domain/calculators/crop_coefficient.py`
- Issue #3002, roadmap item R-27; REQ-037 §2.1, §3.2
- `src/backend/app/domain/engines/phase_role_map.py` (`core_phase()`, `CORE_PHASES`, `_CORE_TO_EC_PHASE` als Vorlage)
- F-29 (`soil-water-balance`) setzt dieses Feature voraus
- Steckbriefe `spec/knowledge/plants/*.md` als Quelle der Wahrheit; Seed-YAML daraus erzeugt (`plant-info-to-seed-yaml`). Für die fünf Lebenszyklus-Attribute führt `seed_steckbrief_consistency.py:12-13` die Richtung bisher umgekehrt; für den Pflanzentyp gilt der Steckbrief
- **Anforderungs-Gate (`spec/project/requirements-elicitation/` § Consumer contract): Override des Betreibers vom 2026-12-10 (vierte Runde).** Für F-36 gibt es kein Artefakt unter `project/requirements/` und kein `U_gate`; der Betreiber hat das Gate ausdrücklich übersteuert: kein `requirements-elicit`, Issue #3160, das Review und die Entscheidungen dieser Datei genügen.

## Betreiberentscheidungen

- **2026-11-27:** Die Drei-Stufen-Tabelle aus REQ-037 §2.1 ist der Vertrag; der Code folgt ihr (Issue #3160).
- **2026-12-10:** `tree` trägt die FAO-56-Unterzeile mit Bodenbegrünung (0,50 / 1,20 / 0,95). Keine Brücke von der Pflanzenkategorie zum Pflanzentyp, auch nicht für `herb` (PR #3253).
- **2026-12-10 (dritte Runde):** Die Kc-Verdrahtung ist ein eigenes Feature unter R-27 in Sprint 6: Pflanzentyp an der Art samt Pflege der rund 210 Arten über Steckbrief und Seed, eine entschiedene Zuordnung Wachstumsphase → Saisonstufe, und die Bedarfsberechnung übergibt Typ und Stufe. F-29 setzt dieses Feature voraus. Die Zuordnung selbst ist eine offene Frage für das agrarbiologische Review.
- **2026-12-10 (vierte Runde),** auf Grundlage eines agrarbiologischen Reviews vom selben Tag. Das Review lief nur lesend; seine FAO-56-Zahlen stammen aus dem Gedächtnis des Reviewers und sind **nicht an der Quelle geprüft**. Ein Bericht unter `spec/analysis/` liegt noch nicht vor (acceptance-1).
  - **A — Zuordnung übernommen, geschlüsselt nach der Kernrolle** (`core_phase()` in `src/backend/app/domain/engines/phase_role_map.py`), nicht nach den 28 Phasennamen der Seed-Daten. `initial`: `germination`, `seedling`, `rooting`, `hardening_off`, `acclimatization`, `repotting_recovery`, `establishment`, `pup_establishment`, `bud_break`, `sprouting`, `sprout_formation`. `mid`: `vegetative`, `juvenile`, `mature`, `active_growth`, `maintenance`, `young_palm`, `shaft_growth`, `leaf_phase`, `bolting`, `flowering`, `short_day_induction`, `bract_coloring`, `fruiting` / `fruit_development`, `tuber_formation`. `late`: `senescence`, `flushing`; `ripening` ist `late` für die einjährigen Typen (`vegetable_*`, `herb`, `cannabis`, `green_manure`) und `mid` für `tree`, `berry`, `shrub`, `lawn`. Die Tabelle wird Vertrag in REQ-037 (acceptance-1, acceptance-5); die Einträge ohne Quelle sind als Festlegung gekennzeichnet (`ripening` für mehrjährige Typen, `flushing`, `juvenile`, `bolting`, `bud_break`). Bekannt und dokumentiert: `vegetative` = `mid` überschätzt den Bedarf im frühen Wachstum; eine Interpolation ist ein späterer Schritt.
  - **B — Ruhephasen** (`dormancy`, `winter_rest`, `summer_rest`, `winter_hull_change`, `rest_phase`, `dry_storage`): keine Stufe, kein Typ-Kc. Die Zuordnung liefert „keine Stufe“, und die bestehende Ruhelogik entscheidet (`dry_storage` ohne Gießen) (acceptance-5, acceptance-6).
  - **C — Spätstufe und fehlende Phase.** In `late` rechnet die Software mit (`mid` + `late`) / 2; die Tabelle behält den Endwert aus FAO-56. Fehlende, unbekannte oder selbst angelegte Phase bei bekanntem Pflanzentyp → `mid`, und der Bedarfsdatensatz vermerkt, dass die Stufe angenommen wurde. Nie ein stillschweigender Rückfall auf einen niedrigeren Wert (acceptance-6, acceptance-7).
  - **D — Drei neue Pflanzentypen:** Kürbisgewächse, Hülsenfrüchte, Erdbeere. Ihre Werte sind vor der Aufnahme an FAO-56 Tabelle 12 abzulesen (acceptance-3); welche Variante für Hülsenfrüchte gilt, bleibt offen. In Zelten und an Indoor-Standorten wird die Typ-Tabelle nicht angewandt (wie der bestehende Indoor-Ausschluss in REQ-037); Kübel im Freiland rechnen mit dem Hinweis „Freiland-Kc“ (acceptance-8). Die Umbenennung von `vegetable_leafy` ist vorgeschlagen, nicht entschieden. Die Abweichung von Kartoffel und Zwiebel in der Spätstufe ist vorerst hingenommen.
  - **E — Zeilen ohne Quelle** (`herb`, `cannabis`, `shrub`, `green_manure`, die Werte je Pflanzenkategorie) bleiben und sind als unbelegt gekennzeichnet; der Bedarfsdatensatz zeigt die Herkunft des Kc; die Quellenrecherche blockiert F-36 nicht (acceptance-1, acceptance-7).
  - **F — Kein Vorrang eines Kc an der Phase in F-36.** Er ist im Sequenz-Modell wirkungslos und wird hier nicht hergestellt; bekannte Lücke (siehe „Risks“). **Das Anforderungs-Gate ist übersteuert** (kein `requirements-elicit`; siehe „References“).

Lesarten der Planung zu diesen Antworten, vor dem Start des jeweiligen Kriteriums widerrufbar: (1) `ripening` ist für die neuen Typen `cucurbits` und `legumes` `late` (einjährig) und für `strawberry` `mid` (mehrjährig); die Antwort nennt die neuen Typen bei `ripening` nicht. (2) Die erweiterten Phasennamen, die die Antwort nicht nennt, folgen ihrer Kernrolle (etwa `corm_ripening` → `senescence` → `late`, `climbing` → `vegetative` → `mid`, `rest_after_bloom` → `dormancy` → keine Stufe). (3) In einer Ruhephase bleibt der Kc, wie er heute ist (Wert der Art oder der Pflanzenkategorie); „die bestehende Ruhelogik entscheidet“ ändert an ihm nichts.

- **2026-12-10 (fünfte Runde):**
  - **Pflanzentyp, enge Lesart.** Der Pflanzentyp ist ein optionales Feld, das sich wie jedes Feld wieder leeren lässt. „Keiner passt“ und „nicht gepflegt“ sind beide schlicht leer (Rückfall auf den Wert der Pflanzenkategorie); es gibt keinen eigenen Wert dafür (acceptance-2).
  - **Grundmenge.** Ein Pflanzentyp wird für jeden Steckbrief gepflegt, aus dem eine Seed-Art erzeugt wird. Sammel- und Sortendokumente gehören nicht dazu. Seed-Arten ohne Steckbrief werden aufgelistet und blockieren nicht (acceptance-4).
  - **Weiter offen und nicht blockierend:** die Hülsenfrucht-Variante (sperrt nur die Zeile `legumes`), die Herkunft des Kc im Widget (Planungsstand: nicht in F-31), die Umbenennung von `vegetable_leafy`.

Festlegungen der Planung vom 2026-12-10 (fünfte Runde), vom Betreiber an die Planung übertragen, jeweils die engere Lesart und vor dem Start des jeweiligen Kriteriums widerrufbar: (4) Ein neuer Typ ist erst mit seiner Tabellenzeile ein zulässiger Wert; bis dahin bleiben die betroffenen Arten ohne Typ (acceptance-2, -3). (5) Ein API-Aufruf, der das Feld nicht nennt, lässt den Pflanzentyp unverändert; nur ein ausdrückliches Leeren entfernt ihn (acceptance-2). (6) Die Zeile „Pflanzentyp“ steht in jedem Steckbrief der Grundmenge, auch wenn sie leer ist (acceptance-4). (7) `juvenile` hat keine eigene Tabellenzeile und folgt seiner Kernrolle `vegetative` (acceptance-1). (8) Indoor-Standorte: kein Bedarfsdatensatz wie heute; Zelt-Orte: Kaskade ohne Typ-Tabelle; Balkon wie Freiland; Gefäß ist der Ortstyp `planter`, `shelf` oder `container`; ein Run liegt an höchstens einem Ort (acceptance-8). (9) Die Vermerke stehen in einem eigenen Feld mit drei festen Einträgen; „unbelegt“ gilt auch für jeden Kategoriewert und den Standardwert; `phase` bleibt als bestehende Herkunft unangetastet; „nie ein niedrigerer Wert“ gilt für die angenommene Stufe, nicht gegen den Vorrang des Art-Kc (acceptance-7).

- **2026-12-11:** „F-36 starten.“ Die Hülsenfrucht-Variante ist damit nicht entschieden; die Zeile `legumes` bleibt gesperrt (überholt durch die Entscheidung vom selben Tag nach dem Start, siehe unten). `sprint-execute` hat F-36 am selben Tag nach dem Konsistenzlauf gegen `4d230eb04` von `ready` auf `in_progress` gesetzt (Sprint 6 `active`, R-27 `active`).

Festlegungen der Planung vom 2026-12-11 (vor dem Start, je die engere Lesart, vor dem Start des jeweiligen Kriteriums widerrufbar): (10) `cucurbits` trägt die Gruppenzeile „c. Vegetables - Cucumber Family (Cucurbitaceae)“ (0,50 / 1,00 / 0,80), nicht eine Einzelzeile (etwa „Cucumber - Fresh Market“ 0,60 / 1,00 / 0,75), wie die bestehenden Zeilen `vegetable_leafy`, `vegetable_fruit` und `vegetable_root` ihre Gruppenzeilen tragen; `strawberry` trägt die einzige Zeile „Strawberries“ (0,40 / 0,85 / 0,75) (acceptance-3). (11) „Ein Run liegt an höchstens einem Ort“ bleibt im Wortlaut; der Satz ist am Code gelesen (acceptance-8). (12) Ein Gefäß im Gewächshaus rechnet wie eines im Freiland und auf dem Balkon mit der Typ-Tabelle und dem Vermerk „Freiland-Kc“; das Kriterium sagt das mit „an einem wetterrelevanten Standort“ schon, der Hook nennt den Fall jetzt eigens (acceptance-8). (13) F-36 wendet keine Klima- oder Wuchshöhenkorrektur aus FAO-56 an (siehe „Risks“). (14) Zelt-Ort ist auch jeder Ort unter einem Ort mit dem Ortstyp `tent`: Ein Gefäß in einem Zelt rechnet ohne Typ-Tabelle, wie Entscheidung D es für Zelte sagt (acceptance-8; der Konsistenzlauf gegen `469e5ae52` nannte das als Frage an den Betreiber, die Planung nimmt die engere Lesart). (15) Die übrigen Ortstypen an einem wetterrelevanten Standort, auch `room` und `building` mit `is_indoor: true` und ein leerer Ortstyp, rechnen mit der Typ-Tabelle ohne Vermerk (acceptance-8). (16) Die Phase des Runs ist `current_phase_key`, in beiden Schlüsselräumen aufgelöst; ein nicht auflösbarer Schlüssel zählt wie eine fehlende Phase (acceptance-6, -7). (17) Die drei Vermerke werden als englische Schlüssel gespeichert (acceptance-7). (18) Die Grundmenge der Steckbriefe bestimmt der wissenschaftliche Name wie in `seed_steckbrief_consistency.py`; Namensvarianten desselben Gewächses zählen bis zu einer Betreiberantwort nicht als Paar (acceptance-4, siehe „Open questions“).

- **2026-12-11 (nach dem Start):**
  - **Hülsenfrüchte.** Die Zeile `legumes` trägt die Zeile „Beans, green“ aus FAO-56 Tabelle 12 (0,50 / 1,05 / 0,90). Die Zeile ist damit nicht mehr gesperrt; `legumes` ist ein zulässiger Wert (acceptance-2, -3, -5).
  - **Namensvarianten.** Die sechs Steckbriefe, deren Gewächs im Seed unter einer Namensvariante steht (Möhre, Fenchel, Radieschen, Pfefferminze, Weißkohl, Phalaenopsis), werden als ausdrückliche Paare geführt; diese Steckbriefe gehören damit zur Grundmenge und tragen die Zeile „Pflanzentyp“ (Wert oder leer) wie jeder andere (acceptance-4). Das ersetzt für diese sechs die Folge aus Festlegung (18); für jede weitere Namensvariante gilt (18) weiter.
  - **Zur Kenntnis, nicht bestätigt.** Die Festlegungen (14) (Gefäß unter einem Zelt-Ort ohne Typ-Tabelle) und (15) (`room`, `building` und leerer Ortstyp mit Typ-Tabelle ohne Vermerk) wurden dem Betreiber vorgelegt; er hat nicht widersprochen. Sie bleiben widerrufbare Festlegungen der Planung und sind keine Betreiberentscheidung.

Folge für die früheren Festlegungen: (4) hat nach der Aufnahme aller drei Zeilen keinen Anwendungsfall mehr (jeder der dreizehn Werte hat eine Tabellenzeile), die Regel „kein zulässiger Wert ohne Tabellenzeile“ bleibt in acceptance-2. Lesart (1) gilt unverändert: `ripening` ist für `legumes` `late`.

Festlegungen der Planung vom 2026-12-11 (nach dem Konsistenzlauf gegen den Arbeitsbaum auf `1c6994639`, je die engere Lesart, widerrufbar): (19) `dahlia_x_hybrida_armateras.md` nennt als Art „Dahlia pinnata“, paart über den Namen mit der Seed-Art gleichen Namens und gehört zur Grundmenge; außerhalb bleiben `drachenpalmen.md` und die vier übrigen `dahlia_*`-Dateien. Das ist die Lesart, auf der die Zählung „199 Paare, vier `dahlia_*`-Dateien ohne Seed-Art“ schon beruht (acceptance-4). (20) Die sechs ausdrücklichen Namenspaare gelten für den Pflanzentyp; den Vergleich der fünf Lebenszyklus-Attribute in `seed_steckbrief_consistency.py` weiten sie nicht aus (acceptance-4).

## Abschluss 2026-12-11

F-36 ist umgesetzt und als PR #3262 nach `develop` gemergt (`dd3e0d9c0`). Nach dem Abgleich aller neun Kriterien gegen diesen Baum steht das Feature seit dem 2026-12-11 auf `done`; Sprint 6 bleibt `active` (F-29, F-31 und F-30 sind `ready`).

**Belege zu den Hooks (Lauf am 2026-12-11 auf dem Baum `dd3e0d9c0`).** Backend: 17 Testdateien (die in den Hooks genannten und die angepassten Bestandstests zu Lader, Enum-Abgleich und Regen-Task), 401 bestanden, 16 übersprungen. Die 16 übersprungenen sind `tests/integration/test_species_kc_plant_type_clear.py`, `tests/integration/test_v0115_species_kc_plant_type.py` und `tests/integration/test_seed_common_names_sync.py` (lokal keine ArangoDB); sie laufen in der CI-Lane „Integration tests (ArangoDB)“, die am Kopf von PR #3262 (`a6d6cb6b0`, derselbe Baum wie der Merge-Commit) grün war. Frontend: lokal nicht gelaufen (im Arbeitsbaum fehlen die Abhängigkeiten); `SpeciesDetailPageEdit.test.tsx` („does not name the Kc plant type on a save“) lief in der CI-Lane „lint-test-build (22)“ am selben Kopf grün. Kein Hook nennt einen Frontend-Test.

Sechs Stellen sind beim Abgleich Kriterium gegen Beleg als Ermessensurteil entschieden und hier festgehalten:

- **acceptance-1, „seine FAO-56-Zahlen sind dort an der Quelle geprüft“.** Der Bericht unter `spec/analysis/` sagt selbst, das Review habe kein Netz gehabt: Seine Zahlen sind gegen die abgelegte Ablesung vom 2026-12-11 geprüft („Vor dem Start 2026-12-11“ in dieser Datei, FAO-56 Tabelle 12 von der FAO-Seite roh geladen), nicht gegen die FAO-Seite selbst. Die Prüfung an der Quelle steht also in zwei Schritten in zwei Dateien und nicht im Bericht. Beim Abschluss sind die Zeilen a, b, c, d, e, „Beans, green“, f, „Strawberries“, „Berries (bushes)“, „Turf grass - cool season“ und beide Unterzeilen „Apples, Cherries, Pears“ erneut von <https://www.fao.org/4/X0490E/x0490e0b.htm> gelesen (über ein Abrufwerkzeug mit Zusammenfassung, nicht roh); alle Werte stimmen mit REQ-037 §2.1 und `KC_DEFAULTS` überein. Der Bericht trägt seit dem Abschluss einen Nachtrag vom 2026-12-11, der die neun Zeilen mit Quellzeile gegen die roh geladene FAO-Seite hält; die Prüfung steht damit auch im Bericht selbst, nachgetragen von der Abschluss-Sitzung und nicht vom Reviewer. Gelesen ist die Klausel als „die Zahlen des Reviews sind an der Quelle geprüft“; die Aussagen R-001 bis R-005 des Berichts (Fachwissen, als nicht verifiziert gekennzeichnet) sind keine Tabellenzahlen, und REQ-037 stützt sich auf keine davon.
- **acceptance-1, „bevor Seed-Daten geändert werden“.** Der Squash-Commit trägt Spec und Seed gemeinsam. Die Reihenfolge ist an den Commits des PR belegt: `b9ebf3858` (REQ-037 v1.5) liegt vor `073a98060` (Steckbriefe und Seed).
- **acceptance-2, „liest die API keinen Typ mehr“ bei einer globalen Katalog-Art.** Das Leeren wirkt und ist getestet. Für eine globale Katalog-Art, deren Steckbrief einen Typ nennt, schreibt der Seed ihn beim nächsten Start wieder (REQ-037 §2.1: Der Steckbrief führt); die eigene Art eines Mandanten berührt der Seed nicht. Das Kriterium sagt über den Zustand nach einem Neustart nichts; gelesen ist es als Aussage über den Aufruf und das folgende Lesen.
- **acceptance-7, „nicht bei einem Kc der Phase“.** Für den Vermerk „Stufe angenommen“ bei einem Kc der Phase fehlte ein Test, der nur an dieser Klausel scheitert (der bestehende Fall nutzte eine bekannte Phase). Beim Abschluss nachgezogen: `tests/unit/tasks/test_irrigation_tasks.py::TestKcSourceAndNotes::test_a_phase_kc_on_a_custom_phase_carries_no_stage_note`. Gegenprobe: Mit einer Regel, die die Vermerke auch bei `kc_source='phase'` setzt, wird genau dieser Test rot (1 von 108), danach wiederhergestellt; kein Produktionscode geändert.
- **acceptance-8, Pins statt Lauf.** „Kein Bedarfsdatensatz für Indoor-Standorte“ ist über die abgefragte Menge der Standorttypen belegt, „ein Run ohne Ort oder mit einem Ort, den es nicht mehr gibt“ über den Wortlaut der Abfrage in `get_runs_at_site` (zwei `FILTER`-Zeilen), wie es der Hook als Pin vorsieht. Einen Test, der die Abfrage gegen eine Datenbank ausführt, gibt es dafür nicht.
- **acceptance-9, `mkdocs build --strict`.** Kein Check von PR #3262 baut die Doku. Lokal am 2026-12-11 gegen `dd3e0d9c0` ausgeführt, nach `gen_catalog.py` und `gen_fact_tables.py`: keine Link-, Anker- oder Nav-Warnung, nichts zu `watering-log`; der Lauf endet mit „Aborted with 45 warnings in strict mode“, alle 45 vom git-revision-date-Plugin auf den lokal erzeugten, git-ignorierten Katalogseiten (`docs/*/skills`, `agents`, `tags`) – derselbe Befund wie bei F-28 (`site-rain-sensor.md`, acceptance-6) und F-5. Der Strict-Build ist damit nicht durchgelaufen; belegt ist das Kriterium über das Lesen beider Seiten gegen seinen Wortlaut.

**Bekannte Grenzen, dem Betreiber vorgelegt; kein Kriterium verlangt sie anders.**

- Die Befunde F-02 (Vermerk „Freiland-Kc“ auch am Standort Gewächshaus) und F-03 (`room` / `building` wie ein Zelt-Ort) des agrarbiologischen Reviews sind nicht umgesetzt; REQ-037 §3.2 nennt beide als bekannte Grenze, acceptance-8 verlangt für ein Beet und für „jeden anderen Ortstyp“ ausdrücklich die Typ-Tabelle ohne Vermerk.
- 81 der 205 Steckbriefe der Grundmenge tragen einen Typ, 124 sind leer; die zwei Seed-Arten ohne Steckbrief (Dahlia x cultorum, Dracaena fragrans) bleiben ohne Typ.
- `kc_source` und `kc_notes` stehen am Bedarfsdatensatz und werden weder von einer API noch in der Oberfläche ausgegeben (REQ-037 §2.2; in der Nutzerdoku als „Noch nicht implementiert“ gekennzeichnet).
- Das Arten-Formular hat kein Feld für den Pflanzentyp; acceptance-2 sagt nur die API zu.
