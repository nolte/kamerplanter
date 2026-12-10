---
id: F-36
title: Kulturkoeffizient nach Pflanzentyp und Saisonstufe im Gießbedarf
status: draft
roadmap_item: R-27
sprint: null
created: 2026-12-10
ended: null
verifies_sprint_value: null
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
---

## Description

Der Gießbedarf rechnet die Verdunstung einer Kultur mit einem
Kulturkoeffizienten (Kc). REQ-037 §2.1 führt dafür eine Tabelle je Pflanzentyp
mit drei Saisonstufen (`initial`, `mid`, `late`); mit Issue #3160 (PR #3253,
noch nicht gemergt) steht sie auch im Code. Sie wirkt aber nicht: Die Arten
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
mit der Hauptsaison und hält fest, dass die Stufe angenommen wurde. In Zelten
und an Indoor-Standorten gilt die Typ-Tabelle nicht. Der Bedarfsdatensatz
nennt, woher der Kc stammt.

Das ändert Empfehlungen sichtbar: Für Beerensträucher sinkt der Bedarf am
Anfang der Saison, für Obstbäume steigt er in der Hauptsaison. F-29
(Bodenwasser-Bilanz) setzt dieses Feature voraus.

## Acceptance criteria

- [ ] **acceptance-1** REQ-037 (§2.1, §3.2) beschreibt, bevor Seed-Daten geändert werden: den Pflanzentyp als Feld der Art; die Zuordnung Kernrolle der Wachstumsphase → Saisonstufe als Vertragstabelle (Inhalt wie acceptance-5), darin als Festlegung ohne Quelle gekennzeichnet: `ripening` für mehrjährige Typen, `flushing`, `juvenile`, `bolting` und `bud_break`; dass Ruhephasen keine Stufe haben; die Rechenregel der Spätstufe (acceptance-6), wobei die Tabelle den Endwert aus FAO-56 behält; die Regel für fehlende oder unbekannte Phasen (acceptance-7); den Geltungsbereich (acceptance-8); und die Zeilen ohne Quelle (`herb`, `cannabis`, `shrub`, `green_manure`, die Werte je Pflanzenkategorie) als unbelegt, ohne ihre Werte zu ändern. REQ-037 nennt als bekannte Grenze, dass `vegetative` = `mid` den Bedarf im frühen Wachstum überschätzt. Das agrarbiologische Review der Zuordnung liegt unter `spec/analysis/`; seine FAO-56-Zahlen sind dort an der Quelle geprüft.
- [ ] **acceptance-2** Die Art trägt einen Pflanzentyp aus `vegetable_leafy`, `vegetable_fruit`, `vegetable_root`, `herb`, `cannabis`, `berry`, `shrub`, `tree`, `lawn`, `green_manure`, `cucurbits`, `legumes`, `strawberry` oder keinen. Er ist über die Arten-API lesbar und setzbar; ein unbekannter Wert wird mit 422 abgelehnt.
- [ ] **acceptance-3** Die Kc-Werte der drei neuen Typen `cucurbits`, `legumes` und `strawberry` sind vor ihrer Aufnahme an FAO-56 Tabelle 12 abgelesen: REQ-037 §2.1 nennt je Zeile die Tabellenzeile der Quelle, für `legumes` auch die gewählte Variante, und Code und Spec tragen dieselben Werte. Ein Wert, der nicht an der Quelle abgelesen ist, wird nicht aufgenommen.
- [ ] **acceptance-4** Jeder Steckbrief unter `spec/knowledge/plants/` nennt den Pflanzentyp der Art oder ausdrücklich, dass keiner passt. Die Seed-Daten tragen für jede Art genau den Wert ihres Steckbriefs; keine Art ist stillschweigend ohne Angabe. Eine bestehende Installation hat die Typen nach der Migration, und ein zweiter Lauf ändert nichts.
- [ ] **acceptance-5** Die Zuordnung steht als eine Tabelle im Code, geschlüsselt nach der Kernrolle der Phase (`core_phase()`), nicht nach Phasennamen: `germination`, `seedling`, `rooting`, `hardening_off`, `acclimatization`, `repotting_recovery`, `bud_break` → `initial`; `vegetative`, `active_growth`, `maintenance`, `bolting`, `flowering`, `fruit_development` → `mid`; `senescence`, `flushing` → `late`; `ripening` → `late` für die einjährigen Typen (`vegetable_*`, `herb`, `cannabis`, `green_manure`, `cucurbits`, `legumes`) und `mid` für `tree`, `berry`, `shrub`, `lawn` und `strawberry`; `dormancy` → keine Stufe. Jede Kernrolle hat genau einen Eintrag, eine neue Kernrolle ohne Eintrag lässt einen Test scheitern, und Code und REQ-037 stimmen überein.
- [ ] **acceptance-6** Für einen Run im Freiland, dessen Art einen Pflanzentyp trägt und keinen eigenen Kc nennt, rechnet der Gießbedarf mit dem Tabellenwert aus Typ und Stufe der aktuellen Phase: in `initial` und `mid` mit dem Tabellenwert, in `late` mit dem Mittel aus `mid` und `late` der Tabelle. Steht die Pflanze in einer Ruhephase (Kernrolle `dormancy`, etwa `winter_rest`, `summer_rest`, `rest_phase`, `dry_storage`), gilt kein Typ-Kc; der Bedarf entsteht dort wie heute. Ein Kc an der Art geht weiter vor. Für eine Art ohne Pflanzentyp bleibt der Bedarf, wie er heute ist (Wert der Pflanzenkategorie, Regressionstest mit festen Zahlen).
- [ ] **acceptance-7** Hat ein Run mit bekanntem Pflanzentyp keine Phase oder eine Phase, deren Kernrolle die Tabelle nicht kennt (selbst angelegte Phase), rechnet der Gießbedarf mit `mid`, und der Bedarfsdatensatz hält fest, dass die Stufe angenommen wurde. Nie wird dafür stillschweigend ein niedrigerer Wert verwendet. Der Bedarfsdatensatz nennt in jedem Fall die Herkunft des Kc: Pflanzentyp (`plant_type_default`), Art, Pflanzenkategorie oder Standardwert; für eine Zeile ohne Quelle ist erkennbar, dass der Wert unbelegt ist.
- [ ] **acceptance-8** An Indoor-Standorten und an Zelt-Orten wird die Typ-Tabelle nicht angewandt; dort bleibt der Kc, wie er heute ist. Für Kübel und Töpfe im Freiland rechnet der Gießbedarf mit der Typ-Tabelle, und der Bedarfsdatensatz trägt den Hinweis „Freiland-Kc“.
- [ ] **acceptance-9** Die Nutzerdoku zum Gießbedarf (DE + EN) beschreibt, dass der Bedarf dem Pflanzentyp und der Saisonstufe folgt, dass der Bedarfsdatensatz die Herkunft des Kc festhält, wo die Typ-Tabelle nicht gilt (Zelt, Indoor) und was sich gegenüber vorher ändert (Beerensträucher: weniger Wasser am Anfang der Saison; Obstbäume: mehr in der Hauptsaison).

## Test hooks

- **acceptance-1** — spec diff review of `spec/req/REQ-037_Evapotranspiration-Bewaesserung.md` (§2.1 including the table header `:130`, §3.2 `:333`, version line) + the agrobiology review recorded under `spec/analysis/` with its FAO-56 numbers checked at the source — pending
- **acceptance-2** — unit test of the species model (`KcPlantType` with thirteen values, or null); API tests: read, set, unknown value 422 — pending
- **acceptance-3** — spec diff review of REQ-037 §2.1 (source line per new row, the legume variant named) + the guard of PR #3253 (`tests/unit/guards/test_req037_kc_tables_match_spec.py`) covering the three new rows — pending
- **acceptance-4** — unit test over the seed files and the Steckbriefe: for every species the seed value equals the Steckbrief value, none missing without the explicit "no type" marker; migration test run twice (idempotent) — pending
- **acceptance-5** — guard test in the style of `test_ec_phase_covers_every_core_phase` (`phase_role_map.py:96-122`): the table has exactly one entry per member of `CORE_PHASES` and equals the spec table; unit tests: `ripening` per plant type, extended names resolve through `core_phase()` (`establishment`, `sprouting`, `tuber_formation`, `winter_rest`, `dry_storage`) — pending
- **acceptance-6** — task tests of `compute_irrigation_demand` (`irrigation_tasks.py:138-140`, the only production caller of `resolve_kc`) driven by a sequence-entry phase key resolved to its phase name: plant type + stage passed, written-out examples for `berry` in `initial`, for `tree` in `mid` and one `late` case equal to (mid + late) / 2; a plant in a rest phase gets today's value, not a type Kc; species Kc wins; species without a type → today's category value (pinned numbers) — pending
- **acceptance-7** — task tests: run without a phase and run on a custom phase with a known plant type → `mid` and the "stage assumed" mark on the demand record; never a value below the type's `mid`; `kc_source` per origin (`plant_type_default`, species, category, default) and the unsourced mark for a row without a source — pending
- **acceptance-8** — task tests: indoor site and tent location → today's Kc, no type table; container or pot outdoors → type table and the note "Freiland-Kc" on the demand record — pending
- **acceptance-9** — `mkdocs build --strict` + doc review (DE + EN) — pending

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

## Risks

- **Voraussetzung PR #3253 (Issue #3160).** `KcPlantType`, `KcStage`, `KC_DEFAULTS`, `KC_CATEGORY_FALLBACK` und die neue Signatur von `resolve_kc` stehen erst mit diesem PR auf `develop`; er ist am 2026-12-10 offen. Vorher ist F-36 nicht baubar.
- **Die FAO-56-Zahlen des Reviews sind nicht an der Quelle geprüft.** Das agrarbiologische Review vom 2026-12-10 lief nur lesend und nannte seine Zahlen aus dem Gedächtnis des Reviewers, auch die der drei neuen Typen (Kürbisgewächse 0,50 / 1,00 / 0,80; Hülsenfrüchte 0,40 / 1,15 / 0,55; Erdbeere 0,40 / 0,85 / 0,75). acceptance-1 und -3 verlangen das Ablesen an FAO-56 Tabelle 12, bevor ein Wert in Spec oder Code kommt; die Zahlen hier sind Anhaltswerte.
- **`vegetative` = `mid` überschätzt den Bedarf im frühen Wachstum.** FAO-56 kennt zwischen Anfang und Hauptsaison eine Entwicklungsphase mit steigendem Kc; `KcStage` hat drei Stufen. Bekannt und hingenommen; eine Interpolation ist ein späterer Schritt.
- **`late` ist der Endwert der Saison.** Die Software rechnet in der Spätstufe mit dem Mittel aus `mid` und `late`; das nähert den linearen Abfall aus FAO-56 mit einem Wert an und überschätzt am Ende, unterschätzt am Anfang der Spätstufe.
- **Festlegungen ohne Quelle in der Zuordnung:** `ripening` für mehrjährige Typen, `flushing`, `juvenile`, `bolting`, `bud_break`. Sie sind in REQ-037 als solche gekennzeichnet (acceptance-1).
- **Kartoffel und Zwiebel weichen in der Spätstufe ab** (FAO-56 führt für sie eigene Endwerte). Vorerst hingenommen; sie rechnen mit der Zeile ihres Typs.
- **Die Empfehlungen ändern sich.** Beerensträucher bekommen am Anfang der Saison weniger Wasser empfohlen, Obstbäume in der Hauptsaison mehr; beides wird erst mit diesem Feature wirksam.
- **Unbelegte Zeilen bleiben.** `herb`, `cannabis`, `shrub`, `green_manure` und alle Werte je Pflanzenkategorie haben keine Quelle und sind als unbelegt gekennzeichnet; Kamerplanter rechnet für diese Kulturen weiter mit einem unbelegten Default. Die Quellenrecherche ist nicht Teil von F-36.
- **Der Vorrang eines Kc an der Phase bleibt wirkungslos** für Runs auf einer Phasensequenz: Der Task liest die alten Wachstumsphasen, der Run trägt den Schlüssel eines Sequenz-Eintrags. F-36 stellt den Vorrang nicht her (Betreiberentscheidung 2026-12-10, vierte Runde); die Lücke ist bekannt und bleibt.
- **Ruhephasen in der Bedarfsberechnung.** Die Bedarfsberechnung selbst kennt heute keine Ruhelogik (`irrigation_tasks.py` ohne Treffer zu `dormancy` oder `rest`, gelesen am 2026-12-10); die bestehende Ruhelogik sitzt in `is_rest_phase` (`phase_role_map.py:144-146`) und ihren Lesern (`watering_volume_engine.py`, `phase_resource_resolver.py`). „Wie heute“ in acceptance-6 heißt deshalb: Kc der Art oder der Pflanzenkategorie; ob für `dry_storage` ein Bedarf gar nicht erst entsteht, ändert F-36 nicht.
- **Gewächshaus.** Die Entscheidung nimmt Zelt und Indoor aus; ein Gewächshaus ist wetterrelevanter Standort und rechnet mit der Typ-Tabelle, obwohl deren Werte Freilandwerte sind.
- **Keiner der dreizehn Typen passt für Zimmerpflanzen, Orchideen, Sukkulenten und Zwiebelgewächse im Zierbereich.** Für sie bleibt der Wert je Pflanzenkategorie; die Zahl der Arten ohne Typ ist erst nach der Steckbrief-Pflege bekannt.
- **Rund 210 Steckbriefe** sind zu pflegen (`spec/knowledge/plants/`, 210 Dateien am 2026-12-10); die Seed-YAML wird daraus erzeugt, nicht von Hand geändert.
- **Der Seed-Weg ist nicht vorbereitet.** Der Konverter `plant-info-to-seed-yaml`, die Steckbrief-Vorlage, die Seed-Schemas und die Lader kennen das neue Feld nicht; acceptance-4 nennt diese Arbeit nicht eigens, sie ist Voraussetzung dafür.
- **Kopplung an F-35 (vorzeitiges Schossen).** F-35 führt die Phase `bolting` als Sequenz-Eintrag ein und bindet elf Arten von `indoor_default` an Gemüse-Sequenzen um. Weil die Tabelle nach Kernrolle geschlüsselt ist und `bolting` eine Kernrolle mit Eintrag (`mid`) ist, braucht F-35 keinen neuen Tabelleneintrag. Bis F-35 umgebunden hat, rechnet F-36 für diese Arten (darunter Salat) mit den Phasen von `indoor_default`.
- **Ein Run, ein Kc.** Die Bedarfsberechnung nimmt die erste Art eines Runs (`irrigation_tasks.py:192-202`); ein Run mit mehreren Arten rechnet mit dem Typ dieser einen Art. F-36 ändert das nicht.

## Open questions

_Stand 2026-12-10, nach der vierten Betreiberrunde: Die Zuordnung Phase → Saisonstufe, die Regel für Phasen ohne Stufe, der Ansatz von `late`, der Umgang mit den unbelegten Zeilen, der Kc an der Phase und das Anforderungs-Gate sind entschieden (siehe „Betreiberentscheidungen“). Keine der verbleibenden Fragen blockiert `ready`; welche vor dem Start welches Kriteriums beantwortet sein muss, steht je Frage._

- **Variante für Hülsenfrüchte (acceptance-3) — braucht den Betreiber nach dem Ablesen an der Quelle; blockiert die Aufnahme der Zeile `legumes`, nicht `ready`.** FAO-56 Tabelle 12 führt Hülsenfrüchte in mehreren Zeilen (frisch geerntet, trocken geerntet, einzelne Arten). Welche gilt, ist offen.
- **„Keiner passt“ und Löschen (acceptance-2, acceptance-4) — der Betreiber ist dazu nicht gefragt worden; vor dem Start von acceptance-2 und -4 zu beantworten, blockiert `ready` nicht.** Ist „keiner der Typen passt“ am Datensatz von „nicht gepflegt“ unterscheidbar (eigener Wert) oder nur im Steckbrief und im Seed? Muss der Typ über die API wieder gelöscht werden können (das Repository verwirft `None` beim Zusammenführen, `species_service.py:51-53`)? Was gilt für Steckbriefe, die keine Art sind (Sammel- und Sortendokumente), und für Seed-Arten ohne Steckbrief? Die Kriterien sind auf der Ebene Steckbrief und Seed prüfbar; die Antwort legt das Datenmodell fest.
- **Wo der Nutzer die Herkunft des Kc sieht (acceptance-9) — der Betreiber ist dazu nicht gefragt worden; blockiert weder `ready` noch ein Kriterium.** Der Bedarfsdatensatz hält die Herkunft fest (acceptance-7); `irrigation_demands` hat bis F-31 keinen Endpunkt, und F-31 acceptance-1 liefert `kc_used` und `kc_source` nicht. Soll das Wasserbilanz-Widget sie zeigen (dann Edit an F-31 acceptance-1/-2 und ein weiterer Lauf dort)? acceptance-9 beschreibt bis dahin nur, dass der Datensatz sie festhält.
- **Umbenennung von `vegetable_leafy` — vom Review vorgeschlagen, nicht entschieden; blockiert nichts.** Die FAO-56-Gruppe „Small Vegetables“ enthält auch Möhre und Zwiebel; der Schlüssel `vegetable_leafy` passt dafür nicht. Daran hängt, welchen Typ Möhre und Zwiebel im Steckbrief bekommen (`vegetable_leafy` nach der FAO-Gruppe oder `vegetable_root` nach dem Namen); bis zur Entscheidung legt das der Steckbrief je Art fest (Fachfrage, acceptance-4).
- **Formularfeld — blockiert nichts.** acceptance-2 sagt nur die API zu. Ob der Pflanzentyp im Arten-Formular (Expertenmodus, wie das Kc-Feld nach REQ-037 §6) pflegbar sein soll, ist nicht gesagt.
- **Entwurfsarbeit ohne Betreiber:** die Schreibweise der drei neuen Schlüssel (hier `cucurbits`, `legumes`, `strawberry`); woran ein Kübel oder Topf im Freiland erkannt wird (dieselbe Frage wie in F-29, „Offene Punkte“); die Anpassung von Konverter, Steckbrief-Vorlage, Seed-Schemas und Ladern.

## References

- Issue #3160 und PR #3253 (`fix/3160-kc-three-phase-table`, offen): Kc-Tabelle nach FAO-56 Tab. 12 in REQ-037 §2.1 v1.4 und in `src/backend/app/domain/calculators/crop_coefficient.py`
- Issue #3002, roadmap item R-27; REQ-037 §2.1, §3.2
- `src/backend/app/domain/engines/phase_role_map.py` (`core_phase()`, `CORE_PHASES`, `_CORE_TO_EC_PHASE` als Vorlage)
- F-29 (`soil-water-balance`) setzt dieses Feature voraus
- Steckbriefe `spec/knowledge/plants/*.md` als Quelle der Wahrheit; Seed-YAML daraus erzeugt (`plant-info-to-seed-yaml`)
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
