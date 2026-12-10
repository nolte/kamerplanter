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
Stufe. Ohne eigenen Kc an Phase oder Art rechnet Kamerplanter deshalb für jede
Kultur mit einem einzigen Wert je Pflanzenkategorie, für eine Tomate im
Hochsommer wie für einen Salat kurz nach der Saat.

Nach dieser Änderung trägt jede Art, für die es einen passenden Typ gibt,
ihren Pflanzentyp (Blatt-, Frucht- oder Wurzelgemüse, Kraut, Cannabis,
Beerenstrauch, Zierstrauch, Obstbaum, Rasen, Gründüngung). Quelle ist der
Steckbrief der Art; die Seed-Daten entstehen daraus. Jede Wachstumsphase ist
einer Saisonstufe zugeordnet, und die Bedarfsberechnung rechnet mit dem
Tabellenwert aus Typ und Stufe, solange weder die Phase noch die Art einen
eigenen Kc trägt. Der Bedarfsdatensatz nennt, woher der Kc stammt.

Das ändert Empfehlungen sichtbar: Für Beerensträucher sinkt der Bedarf am
Anfang und am Ende der Saison (0,30 und 0,50 statt bisher eines festen
Werts), für Obstbäume steigt er in der Hauptsaison (1,20). Welche Phase zu
welcher Stufe gehört, ist noch nicht entschieden und wird agrarbiologisch
geprüft, bevor Daten geändert werden. F-29 (Bodenwasser-Bilanz) setzt dieses
Feature voraus.

## Acceptance criteria

- [ ] **acceptance-1** REQ-037 (§2.1, §3.2) beschreibt, bevor Seed-Daten geändert werden: den Pflanzentyp als Feld der Art; die Zuordnung jeder Wachstumsphase zu einer Saisonstufe (`initial`, `mid`, `late`); was für eine Art gilt, zu der keiner der zehn Typen passt; wie `late` innerhalb der Spätphase angesetzt wird (FAO-56 nennt den Wert am Ende der Saison); und nach welcher Regel eine Art ihrem Typ zugeordnet wird, wo die Tabelle es offenlässt (Kürbisgewächse, Möhre, Kartoffel). Zuordnung und Regeln sind agrarbiologisch geprüft (Review unter `spec/analysis/`) und vom Betreiber bestätigt.
- [ ] **acceptance-2** Die Art trägt einen Pflanzentyp aus `vegetable_leafy`, `vegetable_fruit`, `vegetable_root`, `herb`, `cannabis`, `berry`, `shrub`, `tree`, `lawn`, `green_manure` oder keinen. Er ist über die Arten-API lesbar und setzbar; ein unbekannter Wert wird mit 422 abgelehnt.
- [ ] **acceptance-3** Jeder Steckbrief unter `spec/knowledge/plants/` nennt den Pflanzentyp der Art oder ausdrücklich, dass keiner passt. Die Seed-Daten tragen für jede Art genau den Wert ihres Steckbriefs; keine Art ist stillschweigend ohne Angabe. Eine bestehende Installation hat die Typen nach der Migration, und ein zweiter Lauf ändert nichts.
- [ ] **acceptance-4** Die in REQ-037 festgelegte Zuordnung Wachstumsphase → Saisonstufe steht als eine Tabelle im Code; jede Phase der Phasensequenzen in den Seed-Daten hat genau eine Stufe, und Code und Spec stimmen überein.
- [ ] **acceptance-5** Für einen Run, dessen Art einen Pflanzentyp trägt und für den weder die Phase noch die Art einen eigenen Kc nennt, rechnet der Gießbedarf mit dem Tabellenwert aus Typ und Stufe der aktuellen Phase, und der Bedarfsdatensatz nennt als Herkunft den Pflanzentyp (`plant_type_default`). Ein Kc an der Phase oder an der Art geht weiter vor. Für eine Art ohne Pflanzentyp bleibt der Bedarf, wie er heute ist (Wert der Pflanzenkategorie, Regressionstest mit festen Zahlen).
- [ ] **acceptance-6** Die Zeilen der Kc-Tabelle ohne Quelle (`herb`, `cannabis`, `shrub`, `green_manure`) und die Werte je Pflanzenkategorie tragen in REQ-037 je Zeile eine Quelle oder das festgehaltene Ergebnis der Recherche „nicht gefunden“; ein Wert ohne Quelle bleibt als unbelegter Default gekennzeichnet und ändert sich nicht.
- [ ] **acceptance-7** Die Nutzerdoku zum Gießbedarf (DE + EN) beschreibt, dass der Bedarf dem Pflanzentyp und der Saisonstufe folgt, woran der Nutzer die Herkunft des Kc erkennt und was sich gegenüber vorher ändert (Beerensträucher: weniger Wasser am Anfang und Ende der Saison; Obstbäume: mehr in der Hauptsaison).

## Test hooks

- **acceptance-1** — spec diff review of `spec/req/REQ-037_Evapotranspiration-Bewaesserung.md` (§2.1, §3.2, version line) + the recorded agrobiology review under `spec/analysis/` + the operator's recorded confirmation — pending
- **acceptance-2** — unit test of the species model (`KcPlantType` or null); API tests: read, set, unknown value 422 — pending
- **acceptance-3** — unit test over the seed files and the Steckbriefe: for every species the seed value equals the Steckbrief value, none missing without the explicit "no type" marker; migration test run twice (idempotent) — pending
- **acceptance-4** — guard test in the style of `tests/unit/guards/test_req037_kc_tables_match_spec.py` (PR #3253): the phase → stage table equals the spec table and covers every phase key of `phase_sequences.yaml` — pending
- **acceptance-5** — task tests of `compute_irrigation_demand` (`irrigation_tasks.py:138-140`, the only production caller of `resolve_kc`): plant type + stage passed, `kc_source = plant_type_default`; phase Kc and species Kc win; species without a type → today's category value (pinned numbers); written-out examples for `berry` in `initial` and `late` and for `tree` in `mid` — pending
- **acceptance-6** — spec diff review of REQ-037 §2.1 (source column) + the guard of PR #3253 still green (code and spec tables equal) — pending
- **acceptance-7** — `mkdocs build --strict` + doc review (DE + EN) — pending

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
- **Die Zuordnung Phase → Saisonstufe ist nicht entschieden.** Ohne sie sind acceptance-4 und acceptance-5 nicht prüfbar; sie hängt am agrarbiologischen Review und an der Bestätigung des Betreibers (acceptance-1).
- **`late` ist der Endwert der Saison.** FAO-56 lässt Kc in der Spätphase linear von `mid` auf diesen Wert fallen; wer ihn über die ganze Spätphase konstant ansetzt, unterschätzt den Bedarf an ihrem Anfang. Ob interpoliert wird, ist nicht entschieden.
- **Die Empfehlungen ändern sich.** Beerensträucher bekommen in `initial` und `late` weniger Wasser empfohlen (0,30 / 0,50), Obstbäume in `mid` mehr (1,20); beides wird erst mit diesem Feature wirksam.
- **Unbelegte Zeilen.** `herb`, `cannabis`, `shrub`, `green_manure` und alle Werte je Pflanzenkategorie haben keine Quelle; bleiben sie ohne, rechnet Kamerplanter für diese Kulturen weiter mit einem unbelegten Default.
- **Keiner der zehn Typen passt für Zimmerpflanzen, Orchideen, Sukkulenten und Zwiebelgewächse im Zierbereich.** Für sie bleibt der Wert je Pflanzenkategorie; die Zahl der Arten ohne Typ ist erst nach der Steckbrief-Pflege bekannt.
- **Rund 210 Steckbriefe** sind zu pflegen (`spec/knowledge/plants/`, 210 Dateien am 2026-12-10); die Seed-YAML wird daraus erzeugt, nicht von Hand geändert.
- **Kopplung an F-35 (vorzeitiges Schossen).** F-35 führt die Phase `bolting` ein und bindet elf Arten von `indoor_default` an Gemüse-Sequenzen um. Bis dahin rechnet F-36 für diese Arten (darunter Salat) mit den Stufen der Phasen von `indoor_default`; landet F-35 später, liefert es die Stufe für jede neue Phase mit.
- **Der Vorrang eines Kc an der Phase ist heute wirkungslos** für Runs auf einer Phasensequenz (erster Konsistenzlauf): Der Task liest die alten Wachstumsphasen, der Run trägt den Schlüssel eines Sequenz-Eintrags. acceptance-5 sagt den Vorrang zu, ohne zu sagen, ob F-36 ihn im Sequenz-Modell herstellt.
- **Der Seed-Weg ist nicht vorbereitet.** Der Konverter `plant-info-to-seed-yaml`, die Steckbrief-Vorlage, die Seed-Schemas und die Lader kennen das neue Feld nicht; acceptance-3 nennt diese Arbeit nicht.
- **Ein Run, ein Kc.** Die Bedarfsberechnung nimmt die erste Art eines Runs (`irrigation_tasks.py:192-202`); ein Run mit mehreren Arten rechnet mit dem Typ dieser einen Art. F-36 ändert das nicht.

## Open questions

_Stand 2026-12-10, nach dem ersten Konsistenzlauf: F-36 bleibt `draft`. Die erste Frage blockiert `ready`; die mit „(Konsistenzlauf)“ markierten Fragen sind vor `ready` zu beantworten, weil die Kriterien sie offen lassen._

- **Zuordnung Wachstumsphase → Saisonstufe — blockiert `ready`.** Welche Phase gilt als `initial`, welche als `mid`, welche als `late`, und was gilt für Ruhephasen und für Phasen mehrjähriger Arten? Gegenstand des agrarbiologischen Reviews; danach bestätigt der Betreiber. Die Planung schlägt keine Zuordnung vor. Das Review bestätigt oder ersetzt dabei ausdrücklich die Kopfzeile der Kc-Tabelle in REQ-037 („Initial (Keimung) | Mid (Vegetativ/Blüte) | Late (Reife)“), sagt, ob die Stufe nur an der Phase hängt oder auch an Sequenz oder Pflanzentyp, und was für die Entwicklungsphase zwischen `initial` und `mid` gilt.
- **Phase ohne Stufe (Konsistenzlauf, acceptance-4/-5).** Welche Stufe bekommt ein Run ohne Phase, auf einer alten Wachstumsphase oder auf einer selbst angelegten Phase: `mid`, der Wert je Pflanzenkategorie oder keine Berechnung nach Typ? Braucht den Betreiber nach dem Review.
- **Kc an der Phase (Konsistenzlauf, acceptance-5).** Stellt F-36 den Vorrang eines Kc an der Phase auch für Runs im Sequenz-Modell her (heute wirkungslos), oder wird acceptance-5 auf den Kc an der Art und alte Wachstumsphasen begrenzt? Braucht den Betreiber.
- **„Keiner passt“ und Löschen (Konsistenzlauf, acceptance-2/-3).** Ist „keiner der zehn Typen passt“ am Datensatz von „nicht gepflegt“ unterscheidbar (eigener Wert) oder nur im Steckbrief? Muss der Typ über die API wieder gelöscht werden können? Was gilt für Steckbriefe, die keine Art sind (Sammel- und Sortendokumente), und für Seed-Arten ohne Steckbrief? Braucht den Betreiber.
- **Herkunft des Kc sichtbar machen (Konsistenzlauf, acceptance-7).** Wo sieht der Nutzer sie: im Wasserbilanz-Widget (dann Edit an F-31 acceptance-1 und ein weiterer Lauf dort), oder entfällt der Halbsatz in acceptance-7? Braucht den Betreiber.
- **Ansatz von `late`.** Konstant mit dem Endwert oder linear von `mid` auf den Endwert (FAO-56 Kap. 6)? Teil desselben Reviews; entscheidet der Betreiber.
- **Quelle für die unbelegten Zeilen.** Reicht für `herb`, `cannabis`, `shrub`, `green_manure` und die Kategorie-Werte die Regel „Wert innerhalb der Spannen dreier unabhängiger Quellen gilt als belegt“ (Betreiberentscheidung 2026-11-27 zu F-29), und was geschieht mit einer Zeile, für die keine Quelle gefunden wird?
- **Arten zwischen den Typen.** Kürbisgewächse haben in FAO-56 eine eigene Zeile, die kein Schlüssel ist; Möhre steht dort bei den kleinen Gemüsen, Kartoffel weicht ab. Bekommen sie den nächstliegenden Typ, einen eigenen Kc an der Art oder keinen Typ?
- **Anforderungs-Gate.** Für F-36 gibt es kein Artefakt unter `project/requirements/`; der Umfang stammt aus dem Auftrag des Betreibers vom 2026-12-10 (dritte Runde) und aus Issue #3160. Ob das als Override des Gates gilt (wie bei F-35), hat der Betreiber nicht ausdrücklich gesagt.
- **Formularfeld.** acceptance-2 sagt nur die API zu. Ob der Pflanzentyp im Arten-Formular (Expertenmodus, wie das Kc-Feld nach REQ-037 §6) pflegbar sein soll, ist nicht gesagt.

## References

- Issue #3160 und PR #3253 (`fix/3160-kc-three-phase-table`, offen): Kc-Tabelle nach FAO-56 Tab. 12 in REQ-037 §2.1 v1.4 und in `src/backend/app/domain/calculators/crop_coefficient.py`
- Issue #3002, roadmap item R-27; REQ-037 §2.1, §3.2
- F-29 (`soil-water-balance`) setzt dieses Feature voraus
- Steckbriefe `spec/knowledge/plants/*.md` als Quelle der Wahrheit; Seed-YAML daraus erzeugt (`plant-info-to-seed-yaml`)

## Betreiberentscheidungen

- **2026-11-27:** Die Drei-Stufen-Tabelle aus REQ-037 §2.1 ist der Vertrag; der Code folgt ihr (Issue #3160).
- **2026-12-10:** `tree` trägt die FAO-56-Unterzeile mit Bodenbegrünung (0,50 / 1,20 / 0,95). Keine Brücke von der Pflanzenkategorie zum Pflanzentyp, auch nicht für `herb` (PR #3253).
- **2026-12-10 (dritte Runde):** Die Kc-Verdrahtung ist ein eigenes Feature unter R-27 in Sprint 6: Pflanzentyp an der Art samt Pflege der rund 210 Arten über Steckbrief und Seed, eine entschiedene Zuordnung Wachstumsphase → Saisonstufe, und die Bedarfsberechnung übergibt Typ und Stufe. F-29 setzt dieses Feature voraus. Die Zuordnung selbst ist eine offene Frage für das agrarbiologische Review.
