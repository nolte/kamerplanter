# Spezifikation: REQ-003 - Phasensteuerung

```yaml
ID: REQ-003
Titel: Phänologische Phasensteuerung & Ressourcen-Profile
Kategorie: Wachstumslogik
Fokus: Beides
Technologie: Python, ArangoDB
Status: Entwurf
Version: 2.41 (#3460, F-60: Steuerprofile lesen die geltenden Ziele, §3a); 2.40 (#3393, F-56: eigene Zielwerte zu einer freigegebenen Art reisen mit dem Garten, §3a); 2.39 (#3393, F-55: gemeinsame Phasenfolgen, ihre Einträge und Wachstumsphasen sind eindeutig, REQ-001 §3); 2.38 (#3460: eigene Klima- und Lichtziele eines Gartens je Art und Phase, §3a); 2.37 (#3477: Klima- und Nährstoffziele einer Pflanze über den Phasennamen, §3 Artabweichungen); 2.36 (#3446: Zyklus-Neustart führt in die erste Wachstumsphase nach der Ruhe, REQ-047 §3.5.1); 2.35 (#3433: erwarteter Erntebeginn einer Pflanze hat einen Ort, §3 Artabweichungen); 2.34 (#3420: Rückgängigmachen des letzten Durchlaufwechsels ist kein Rückwärtswechsel, §3 1a); 2.33 (#3402: Erntebeginn der Speisezwiebel in `vegetative`); 2.32 (#3402: Erntebeginn innerhalb der Phase, `harvest_from_day`); 2.31 (#3402: Artabweichungen an der Sequenz-Bindung, D1-Erntefenster berichtigt); 2.30 (#3417: `vpd_target_kpa` darf leer sein); 2.29 (#3404: automatische Wechsel bleiben für Pflanzen eines aktiven Durchlaufs erlaubt, §3 1a); 2.28 (#3404: Run-Membership-Guard mit Ausnahme für vorzeitiges Schossen, §3 1a); 2.27 (#3152 F-35: vorzeitiges Schossen im Phasensequenz-Modell, E6); 2.26 (#2888 F-20: `juglone` ist kein Erreger eines Ausfalls); 2.25 (#2888 F-19: E5-Tabelle trennt `unknown` von leerer Ursache); 2.24 (#2888 F-19: Feldnamen von Erreger und Bestätigung am Ausfall, E5); 2.23 (#2888 F-18: Ursache `bolting` und Ursachenklasse `failure_cause_class` am Ausfall, E5); 2.22 (#2857 Teil B: `photoperiod_type = unspecified` als Vorgabe, kein Photo-Trigger); 2.21 (#2857: Herkunft der Lichtdauer `photoperiod_source` am Anforderungsprofil); 2.20 (E8: keine EC-Skalierung nach Zehrerstufe, E-17 Variante A); 2.19 (Rechte-Tabelle auf REQ-049 §3.3/§3.4 umgestellt)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 2.41 | 2026-12-31 | **#3460, F-60:** §3a: Auch Steuerprofile (REQ-018 §2) lesen die geltenden Ziele. Ein Wert, der die Grenzen verletzt, verhindert das Lesen und Ändern der eigenen Ziele nicht mehr; eine Änderung setzt ihn zurück. |
| 2.40 | 2026-12-31 | **#3393, F-56:** §3a „Lebensdauer“: Verweist der Garten auf die Art eines anderen Gartens, reisen seine Zielwerte zu ihr im Archiv mit; die Art wird im Ziel über ihren Namen gefunden (REQ-056 §8.4). |
| 2.39 | 2026-12-31 | **#3393, F-55 (Betreiberentscheidung 2026-12-31):** Gemeinsame Phasenfolgen (Name), Einträge einer Phasenfolge (Folge + Phase), Lebenszyklen (Art) und Wachstumsphasen (Art + Phasenname) sind eindeutig; Regel, Meldung und Klärung vorhandener Duplikate stehen in REQ-001 §3 „Eindeutige Namen gemeinsamer Katalogeinträge“. Der Resolver (§D14) findet eine mitgelieferte Phasenfolge auch nach einer Umbenennung über ihren Seed-Namen. |
| 2.38 | 2026-12-31 | **#3460 (F-58, F-59; Betreiberentscheidungen 2026-12-30 und 2026-12-31):** Ein Garten kann eigene Klima- und Lichtziele je Art und Phase setzen und auf den Katalogwert zurücksetzen (neuer §3a). Eine Stelle löst auf, welcher Wert gilt; Pflanzenseite, Beetplaner und Gießvorschlag nutzen sie. Die Grenzen im Modell von §3 „Datenvalidierung“ gelten nicht für den Katalog (berichtigt). Additiv, keine Migration. |
| 2.37 | 2026-12-31 | **#3477:** Welche Klima- und Nährstoffziele für die aktuelle Phase einer Pflanze gelten, steht an einem Ort (neuer Absatz „Zielwerte der aktuellen Phase einer Pflanze“). Pflanzen mit Phasensequenz zeigten auf der Pflanzenseite keine, weil der Schlüssel ihres Sequenz-Eintrags als Schlüssel einer Wachstumsphase gelesen wurde. Ziele gibt es nur aus Wachstumsphasen der eigenen, lesbaren Art; das gilt auch für den Beetplaner. Die Pflanzenkarten im Dashboard nennen die Phase auch bei Arten mit Phasensequenz. Neuer Endpunkt `GET …/phases/current/targets`. Additiv, keine Migration. |
| 2.36 | 2026-12-30 | **#3446 (Betreiberentscheidung 2026-12-30):** Ist der Neustart-Eintrag einer Sequenz selbst eine Ruhephase, führt der Zyklus-Neustart in die nächste Wachstumsphase. Der Wechsel aus der Ruhe, die den Umlauf schließt, in eine beliebige Wachstumsphase beginnt den neuen Zyklus; `cycle_number` steigt je Umlauf genau einmal. Regel und Zählweise: REQ-047 §3.5.1. |
| 2.35 | 2026-12-30 | **#3433:** Der erwartete Erntebeginn einer Pflanze hat genau einen Ort im Backend und folgt der wirksamen Phasensequenz der Art; Pflanzenseite, Kalender-Phasenbalken, Gießvorschau, Sortenseite und Phasenvorlagen eines Workflows lesen dieselben Phasen (neuer Absatz „Erwarteter Erntebeginn“ nach den Artabweichungen). Neue Felder `expected_harvest_date` und `is_harvest_open` in `GET …/phases/current`. |
| 2.34 | 2026-12-29 | **#3420 (Betreiberentscheidung 2026-12-29):** Der letzte Phasenwechsel eines Durchlaufs lässt sich 24 Stunden lang durch die Leitung rückgängig machen (REQ-013 §4.3b). Das Verbot des Rückwärtswechsels bleibt unverändert (§3 1a). Verlaufseinträge erhalten dafür `run_transition`, `undone_at` und `undone_by_user_key`. |
| 2.33 | 2026-12-29 | **#3402 (Betreiberentscheidung 2026-12-29, dritte):** Die Speisezwiebel wird ohne Phasenwechsel erntereif: `vegetative` erlaubt ihr die Ernte ab Tag 78 der Phase (Tag 120 nach Aussaat) und dauert 96 Tage; `dormancy` ist für sie keine Erntephase mehr. Klargestellt: Eine abgelaufene Dauer wechselt keine Phase. Additiv, keine Migration. |
| 2.32 | 2026-12-29 | **#3402 (Betreiberentscheidung 2026-12-29, zweite):** Dritter optionaler Wert der Artabweichung: `harvest_from_day` — die Ernte öffnet erst nach N Tagen in der Phase. Damit ist der in v2.31 offene Erntebeginn von Möhre, Roter Bete, Stangen- und Knollensellerie, Kohlrabi und Kopfkohl entschieden; sie bleiben an `biennial_first_year_harvest`, `dormancy` erlaubt bei ihnen keine Ernte. Additiv, keine Migration. |
| 2.31 | 2026-12-29 | **#3402 (Betreiberentscheidung 2026-12-29):** Dauer und Ernteerlaubnis einer Phase können je Art von der gemeinsamen Vorlage abweichen; die Abweichung steht an der Bindung Art → Phasensequenz (`has_phase_sequence.entry_overrides`), nicht in einer eigenen Vorlage und nicht als zusätzlicher Vorlagen-Eintrag (Abschnitt „Artabweichungen an der Bindung“). D1 berichtigt: Speicherorgan und Kopf sind nicht ab dem ersten Tag von `vegetative` erntereif. Werte mit Quellen: `spec/analysis/agrobiology-harvest-windows-research-3402.md`. **Offen:** der Erntebeginn mitten in `vegetative` bei sechs Zweijährigen. Additiv, keine Migration. |
| 2.30 | 2026-12-28 | **#3417 (Betreiberentscheidung 2026-12-28):** Ein Anforderungsprofil übernimmt seinen VPD-Zielwert aus dem Steckbrief der Art. Nennt der Steckbrief keinen (`null`, `--`, „irrelevant“, „nicht anwendbar“ — z. B. eine ruhende Knolle ohne Gaswechsel), bleibt `vpd_target_kpa` leer; weder `0` noch die Vorgabe `1.0` steht dafür. In den Saatdaten wird das Feld immer ausgeschrieben (`null` statt Weglassen). Additiv, keine Migration. |
| 2.29 | 2026-12-28 | **#3404 (Betreiberentscheidung 2026-12-28, zweite):** Automatische Wechsel bleiben für Pflanzen eines aktiven Durchlaufs erlaubt; der in v2.28 offene Punkt ist damit entschieden (§3 1a). Ein Durchlauf holt eine vorausgeeilte Pflanze nicht zurück, er bewegt seine Pflanzen nur vorwärts (REQ-013 v2.12). Offen bleiben: das Löschen des aktuellen Verlaufseintrags einer Durchlaufpflanze und Einzelwechsel, während der Durchlauf auf `harvesting` steht. |
| 2.28 | 2026-12-28 | **#3404 (Betreiberentscheidung 2026-12-28, Spec vor Code):** Der Run-Membership-Guard (§3 1a) bekommt eine Ausnahme: Der Wechsel auf den Eintrag „Schossen“ außerhalb des linearen Pfads (E6) bleibt an der einzelnen Pflanze möglich, auch in einem aktiven Durchlauf. Jeder andere direkte Wechsel liefert 409 `phase.run_owned`, auch mit `force`. Berichtigt: Der Guard sitzt im Service des Einzelwechsels statt in der Engine, weil die Engine auch die Pflanzen bewegt, die ihrem Durchlauf folgen (REQ-013 v2.11); `run_key`, `plant_key` und `remediation` stehen in `details[0]` des Fehlerumschlags (NFR-006); `remediation` nennt den vorhandenen Endpunkt `POST …/transition`. Damals offen, mit v2.29 entschieden: automatische Wechsel (Celery, Saison-Kopplung). |
| 2.27 | 2026-12-27 | **#3152 / F-35 (Sprint 0008, Spec vor Code):** E6 beschreibt das vorzeitige Schossen im Phasensequenz-Modell statt als Übergangsregel der alten Wachstumsphasen: `bolting` als Eintrag **außerhalb des linearen Pfads**, je Art die Phasen, aus denen es beginnen kann (`premature_bolting_from_phases`, Phasennamen), `is_premature` allein durch den Handwechsel des Nutzers. Kein automatischer Auslöser, kein Schwellenwert. Ein Wechsel nach „Schossen“ außerhalb der Angaben wird angenommen, aber nicht markiert. Die Angabe tragen genau dreizehn Arten (Liste in E6). E5 verweist auf die Markierung nach dieser Regel. Das planmäßige Schossen zweijähriger Arten (D1, E2) ist unverändert. Quelle: `spec/analysis/agrobiology-premature-bolting-review-3152.md`. |
| 2.26 | 2026-11-27 | **#2888 / F-20 (Review D4):** Ein Ausfall nennt seinen Erreger aus der Liste der Bodengefahren **ohne `juglone`** — Juglon ist die Allelopathie eines Walnussbaums neben oder früher auf dem Beet, kein Erreger der Pflanze (Recherche §2), und wird nur am Beet von Hand eingetragen (REQ-054 §5.2, REQ-053 §11.3a Nr. 5). Ein neuer Ausfall mit `juglone` wird abgelehnt (`422`); vor dieser Version gespeicherte Ausfälle mit `juglone` bleiben lesbar. Regeländerung gegenüber v2.24, vom Betreiber zu bestätigen (`project/features/bed-soil-hazards.md` „Offene Betreiberentscheidungen (F-20)“ O4). |
| 2.25 | 2026-11-27 | **#2888 / F-19 (Review):** Die Vorbelegungstabelle in E5 trennt `unknown` (Vorbelegung `unknown`) von einer leeren Ursache: Ohne Ursache entsteht keine Klasse (Altdaten, „Beet räumen“); eine ausdrücklich angegebene Klasse ohne Ursache wird angenommen. So sagte es schon der Satz von v2.24; die Zeile `unknown` / leer → `unknown` widersprach ihm. Keine Regeländerung im Code. |
| 2.24 | 2026-11-27 | **#2888 / F-19 (Klarstellung bei der Umsetzung):** E5 nennt die Felder, die ein bodenbürtiger Ausfall zum Erreger trägt — `failure_pathogen` (Schlüssel der Bodengefahren-Liste), `failure_pathogen_confirmed` und `failure_pathogen_source` (`lab_test` / `advisory_service` / `clear_symptoms`, eine Kategorie statt eines Namens) — und wann `bolting` vorbelegt ist: Die Phase, in der die Pflanze steht, ist `bolting` und wurde mit `is_premature` betreten. Eine Klasse ohne Ursache ist zulässig, entsteht aber nie von selbst. Keine Regeländerung. |
| 2.23 | 2026-11-26 | **#2888 / F-18 (Sprint 0004, Spec vor Code):** E5 erhält den Ursachenwert `bolting` (Schossen, abiotisch) und das neue Feld `failure_cause_class` (`abiotic` / `pest_foliar` / `pest_soil` / `disease_soil` / `disease_foliar` / `mechanical` / `unknown`), vorbelegt aus `termination_cause` nach der Tabelle in E5, bei `disease`/`pest` Pflichtauswahl Blatt/Boden. `bolting` wird vorbelegt, wenn die Pflanze vorzeitig in die Schoss-Phase ging (E6, `is_premature`). Pflanzen ohne Klasse (Altdaten, „Beet räumen“) verhalten sich wie bisher. Verbraucher: Nachpflanz-Hinweis und Bodengefahren REQ-053 §11.3a v1.55, Wissenstabelle REQ-054 §5.2a v1.4. Quelle: `spec/analysis/agrobiology-soil-hazards-research-2888.md` §5, R-004.1 (Schossen-Ursachen 3/3, §7.10). Additiv, Umsetzung F-19. |
| 2.22 | 2026-11-15 | **#2857 Teil B:** `LifecycleConfig.photoperiod_type` und `PhaseSequence.photoperiod_type` haben den zusätzlichen Wert `unspecified` als Vorgabe (vorher `day_neutral`, das damit von „nie eingestuft“ nicht zu unterscheiden war). `unspecified` löst wie `day_neutral` keinen Photo-Trigger aus (E1) und greift in keiner Resolver-Regel (§D14). Migration v0113 überführt gespeicherte Vorgabewerte; der Saatlauf setzt einen Typ nur aus einer Quelle (`lifecycle_configs`, `lifecycles_outdoor.yaml`). Verbraucher: Zelt-Hinweis REQ-053 §9.2a v1.51 (tagneutrale Pflanzen ohne Konflikt, Datenfehler „Kurztagpflanze mit Langtag-Profil in der Blüte“). |
| 2.21 | 2026-11-13 | **#2857 Teil A:** `RequirementProfile.photoperiod_source` (`sourced` / `generated` / `default` / leer) nennt die Herkunft von `photoperiod_hours`; der Server setzt sie, nie der Client: Speichern im Profil-Editor (POST/PUT) ergibt `sourced`, der Generator `generated` bzw. `default`, Saatdaten aus Steckbrief-Phasen `sourced`. Für Arten mit nur allgemeinen Phasen überträgt die Tabelle `species.yaml` `steckbrief_phase_photoperiods` Steckbrief-Lichtstunden je Phase (zuerst Hanf), gegen den Steckbrief geprüft (`seed_steckbrief_consistency`). Additiv, keine Migration. Verbraucher: Zelt-Hinweis REQ-053 §9.2a (v1.42). |
| 2.20 | 2026-11-06 | **E8 an E-17 Variante A angeglichen (REQ-053 §32.3, Betreiberantwort #2643 Frage 1, #2685):** Die EC-Zielwerte je Phase werden **nicht** mehr nach Zehrerstufe skaliert — weder im Boden noch in Substrat/Nährlösung (die EC-Logik von REQ-004-A bleibt phasenbasiert und braucht kein `nutrient_demand`). Das Alt-Feld `species.nutrient_demand_level` (vier Werte inkl. `nitrogen_fixer`) ist abgelöst durch `nutrient_demand` (drei Stufen) + `nitrogen_fixing` (REQ-001 v4.11, REQ-053 §16.3); die Zehrerstufe steuert Hinweistext (REQ-053 GP-FR-125) und Fruchtfolge, nie eine Menge. Boden-EC ist nur ein Salz-Hinweis (REQ-053 §15.1). |
| 2.18 | 2026-08-07 | **Resolver-Fallback, Zuweisungspunkt und MCP-Oberfläche (Issue #949):** (1) **§D14 Regel 6 aufgespalten:** Die bisherige Sammelregel „annuell / biennial / **unbekannt** → `indoor_default`" wertete *Abwesenheit einer Antwort* als die stärkstmögliche aus. Eine Art ohne LifecycleConfig (null-`cycle_type`) landete auf einem 126-Tage-Zyklus mit terminaler, ernte-erlaubender Schlussphase — eine _Yucca gigantea_ (immergrün, perennierend, polykarp) war dadurch 126 Tage nach dem Pflanzen als erntereif und lebenszyklus-beendet eingeplant. Neu: Regel 6 gilt nur für **bekannt** determinierte Zyklen (`annual`/`biennial`), Regel 7 schickt jeden unauflösbaren Fall auf `evergreen_foliage_perennial` — eine Sicherheits-, keine botanische Regel (die beiden Irrtümer kosten nicht gleich viel). `LifecycleCreate.cycle_type` verliert seinen `annual`-Default und wird Pflichtfeld. (2) **Null-Semantik dokumentiert:** neue Tabelle in §D14, die je Resolver-Input Quelle und Wirkung eines fehlenden Werts benennt — das Verhalten war aus keinem Schema ablesbar, obwohl `photosynthesis_type` innerhalb `indoor_houseplant` ein tragender Diskriminator ist. (3) **Neuer §D15:** der schreibbare Zuweisungspunkt (`phase_sequence_key` im Lifecycle-Schreib-Schema; `PhaseService.assign_phase_sequence` als einzige Stelle, die Kante **und** Feld schreibt; Auslassung löscht nie) — vorher quittierten beide Schreibwege mit `200`, ohne etwas Dauerhaftes zu ändern. Dazu die acht MCP-Werkzeuge der Phasen-Ebene inkl. `phase_state`, das `never_initialised` von `unresolved` trennt. Sequenz-Authoring bleibt außerhalb der Palette. Siehe REQ-033 §2.1/§2.2/§2.3. |
| 2.17 | 2026-07-19 | **Seed↔Phase-Sequence-Tracking (#611 WS1, Audit #576/#586 → #616):** Der in v2.15 nur als Changelog-Notiz geführte **attributgetriebene Sequenz-Resolver** wird zur **First-Class-Spezifikation** ausgebaut (neuer Abschnitt **§D14**): (1) explizite Präzedenz-Kaskade `flowering_strategy → photosynthesis_type → photoperiod_type → growth_habit → cycle_type` als geordnete Entscheidungsregel mit Zuordnungstabelle; (2) `indoor_default` verbindlich als **Last-Resort-Fallback** deklariert (nur annuell/biennial/unbekannt), nicht als Blankett; (3) die 8 Audit-Archetypen (`cam_succulent_rest`, `cam_double_rest`, `clonal_monocarp`, `photoperiodic_ornamental`, `palm_evergreen`, `fern_spore`, `geophyte_fine`, `evergreen_foliage_perennial`) als benannte First-Class-Sequenzen in den Katalog aufgenommen (Deckung geprüft gegen `phase_sequences.yaml`: 21 Sequenzen / 28 `phase_definitions` auf `develop`); (4) Faktenkorrektur der Migration-Referenz (v0025 → real **v0027**) und der Kohorten-Ausnahmen (Cannabis annuell, Herbst-Anemone + Allium via WP-8 outdoor). Verweis REQ-001 v4.7 (drei Lifecycle-Achsen als **Pflicht-Resolution-Inputs**), REQ-047 (Dormanz-Kopplung der neuen Rest-Phasen bestätigt). Reine Spec-Schärfung, keine Code-/Seed-Änderung — beschreibt den auf `develop` bereits gelandeten Zustand. |
| 2.16 | 2026-07-19 | **ADR-006 E6 Umsetzung (Epic #565 Nachzügler, WP-6/#615 — `cultivation_flexible`-Flag):** Additives Boolean `Species.cultivation_flexible` (default `false`) macht die in v2.13 (E1/#605) eingeführte per-Instanz-Kulturführungs-Wahl **botanisch gated**: Der „Kulturführung"-Select im Plant-Instance-Create-Flow wird nur noch für **fakultative** Arten angeboten (die genuin annuell ODER perennial gezogen werden können), sonst versteckt + informativer Hinweis. Die Steckbrief-belegte Kohorte (Tomate, Paprika, Aubergine, Andenbeere, Basilikum, Geranie, Petunie, Verbene, Stiefmütterchen, Erdbeere, Wachsbegonie, Fleißiges Lieschen) ist in `species.yaml/lifecycle_overrides` geflaggt und wird per idempotentem Seed-Pass (`seed_cultivation_flexible`) auf die Species-Records angewendet; strikt einjährig gezogene botanische Perennials (Kartoffel, Kapuzinerkresse) bleiben bewusst ungeflaggt. `resolve_effective_cycle`-Semantik (v2.13) **unverändert** (non-flexible → Art-Default). Additiv/non-breaking, **keine Migration** (schemaloses Feld, default false). #297 unangetastet — das Flag drückt die *Fähigkeit* aus, nicht den Wert. Siehe REQ-001 v4.6. |
| 2.15 | 2026-07-19 | **CAM-/Monokarp-/Photoperioden-Feintypisierung (Epic #565 Nachzügler, #616 / Audit #576):** Die von Phase 1 (#601 / v0022) bewusst auf den generischen Templates (`evergreen_foliage_perennial` / annuelles `indoor_default`) belassenen Indoor-Kohorten erhalten ihre biologisch präzisen Sequenzen als **First-Class-Templates** (D9–D12). Neu geseedet in `phase_sequences.yaml` (additiv, schema-valide, DE+EN): **`cam_succulent_rest`** (D9a — Aktivwachstum→Blüte→kühl-trockene `winter_rest` ↻), **`cam_double_rest`** (D9b — Lithops/Mesemb mit `winter_hull_change` + `summer_rest`), **`clonal_monocarp`** (D10 — `juvenile`→`mature`→Blüte→`pup_establishment` terminal = klonale Kindel-Fortführung, **kein** Zyklus-Neustart; #390-Präzedenz), **`photoperiodic_ornamental`** (D11 — `short_day_induction`→`bract_coloring`, `critical_day_length_hours: 12`; Weihnachtsstern/Kalanchoe), **`palm_evergreen`**, **`fern_spore`** und **`geophyte_fine`** (D12) — dazu 15 neue `phase_definitions`. Der bisherige Blankett-Link wird durch einen **attributgetriebenen Resolver** (`resolve_phase_sequence_name`) ersetzt: Präzedenz `flowering_strategy → photosynthesis_type → photoperiod_type → growth_habit → cycle_type`, der **vor** dem `indoor_default`-Last-Resort läuft (Kurztag-Induktion nur für Perennials, damit die annuelle Cannabis-Ernte nicht zum blütenlosen Zierzyklus wird). Re-Assignment pro Kohorte: cam_succulent_rest 20, cam_double_rest 1 (Lithops), clonal_monocarp 4, photoperiodic_ornamental 11 (Cannabis annuell + Herbst-Anemone via WP-8 outdoor ausgenommen), palm_evergreen 4, fern_spore 4, geophyte_fine 6 (Allium cepa/sativum via WP-8 ausgenommen). Migration **v0027** (additiv/idempotent) hängt bestehende Installationen von den Blankett-Sequenzen auf das feingetypte Ziel um bzw. legt fehlende Kanten an; WP-8-Outdoor-Arten (v0024) werden durch einen Scope-Guard nicht angetastet. |
| 2.14 | 2026-07-13 | **ADR-006 Umsetzung Phase 3 (Epic #565, WP-8 — Stammdaten-Sweep Lebenszyklus-/Dormanz-Konsistenz):** Bereinigt die Master-Data-Inkonsistenzen im Phasenmodell. (1) **Dormanz-Konsistenz:** Jede Art mit `dormancy_required: true` besitzt jetzt ein korrespondierendes Dormanz-Phasenmodell (literale `dormancy`-Phase, eine botanisch distinkte Ruhephase wie `winter_rest`/`cool_rest`/`summer_dormancy`/`dry_storage`, oder eine gebundene `phase_sequence` mit Dormanzphase). Die 10 Outdoor-Stauden/-Zweijährigen, die Dormanz deklarierten aber kein Phasenmodell hatten (u. a. **Asparagus officinalis**, Buchsbaum, Kornelkirsche, Zwiebel, Knoblauch, Clematis, Rittersporn, Sonnenhut, Prachtspiere, Herbst-Anemone), wurden von `plant_info_outdoor_1.yaml` auf den zyklischen Weg B (`lifecycles_outdoor.yaml`) überführt und je an ein Template mit echter Dormanzphase gebunden (Null-Überlappung zwischen beiden Dateien bleibt gewahrt). Die 7 Indoor-Arten mit abweichend benannten, aber biologisch validen Ruhephasen (Ardisia/Begonie/Klivie/Dendrobium/Ritterstern/Lithops/Mammillaria) bleiben unverändert — ihre `winter_rest`/`cool_rest`/`summer_dormancy`-Namen tragen botanische Bedeutung und werden nicht auf `dormancy` kollabiert. (2) **Kräuter-/Spargel-Modelle:** Lavendel, Rosmarin, Salbei, Thymian (immergrüne mediterrane Halbsträucher mit Winterruhe) über die neue Sequenz `evergreen_subshrub_rest` (Dormanz→Vegetativ→Blüte, ohne Blattfall-Seneszenz); Pfefferminze (krautig, Rhizom-Ausläufer) über `perennial_harvest_veg`; Spargel über `perennial_early_harvest`. (3) **Erdbeer-Feinschliff (ADR-006 E4):** Inline-`growth_phases` von `germination` auf den `establishment`(einmalig)/`sprouting`(zyklisch)-Split umgestellt, konsistent zur gebundenen `perennial_runner`-Sequenz; `is_recurring`-Flags ergänzt (Schema um `is_recurring` auf `phase_entry` erweitert). Neuer Konsistenz-Test `test_dormancy_phase_consistency.py` sperrt die Invariante. Migration **v0024** bindet bestehende Installationen (die die Sweep-Arten noch auf der generischen Phase-1-Bindung `evergreen_foliage_perennial` bzw. dem `indoor_default`-Blankett trugen) auf die präzise Sequenz um (additiv/idempotent). |
| 2.13 | 2026-07-13 | **ADR-006 Umsetzung Phase 2 (Epic #565, E1/Option C — per-Instanz Kulturführung):** Neues additives Feld `PlantInstance.cultivation_cycle_type: CycleType \| None` (`None` = „wie Art", schemalos/kein Backfill; dokumentiert in Migration **v0023**). Die **einzige** Quelle der Zyklus-Wahrheit ist jetzt `resolve_effective_cycle(instance, lifecycle, phase_sequence)` (`app/domain/engines/cycle_resolver.py`) mit der Kaskade **Instanz-Override → Art-`cultivation_cycle_type` → botanisches `cycle_type` → PhaseSequence-`cycle_type`**. Alle Zyklus-Konsumenten lesen die Kaskade statt `species.cycle_type`: der Phasen-Restart-Gate (`check_auto_transitions`/`should_restart_cycle`), die REQ-047-Season-Kopplung (`SeasonPhaseCoupler`), die Restart-Validierung + Zyklusnummer-Inkrement (`PhaseTransitionEngine`) und die Anzeige (`get_current_phase.cycle_type` für Dashboard/Timeline). Ein Instanz-Override ändert den effektiven Flow **end-to-end** (Integrationstest: `annual` an perennial-Art → kein Restart; `perennial` an annual-Art → Restart). **#297 bleibt unberührt:** das botanische `cycle_type` bleibt art-fix; nur die *praktizierte* Achse wird instanz-fähig. Erfassung bei Anlage: optionales Auswahlfeld „Kulturführung" im Plant-Instance-Create-Flow (Default „wie Art"). `cultivation_flexible`-Flag (E6) und der Master-Data-Sweep (WP-8) bleiben Folgephasen. |
| 2.12 | 2026-07-13 | **ADR-006 Umsetzung Phase 1 (Epic #565, WP-1..3 — zyklische Perennierung verdrahtet):** Der Zyklus-Restart-Motor wird jetzt **produktiv aufgerufen**: `check_auto_transitions` schaltet PhaseSequence-getriebene Pflanzen (Weg B) entlang ihrer Sequenz fort **und** feuert aus der Terminalphase den Perennierungs-Neustart am `cycle_restart_entry_order` — gegated durch `CyclicLifecycleEngine.should_restart_cycle` (biennial/monokarp terminieren statt zu loopen). Neues E4-Template `perennial_runner` (Erdbeere): `germination` in einmaliges `establishment` (`is_recurring:false`) + zyklischen `sprouting`-Wiedereinstieg gesplittet, Restart-Anker auf `sprouting`/`vegetative` (nicht `germination`), `dormancy` terminal. Generisches `evergreen_foliage_perennial`-Template für die übrigen Weg-A-Stauden. Migration **v0022** überführt bestehende Perennials von der annuellen `indoor_default`-Blankettbindung auf den zyklischen Pfad (Seed für Neuinstallationen attribut-getrieben). E3-Kopplung (REQ-047 ↔ REQ-003) siehe REQ-047 v1.3. Instanz-Override (E1/WP-5), Master-Data-Sweep (WP-7) und CAM-/Photoperioden-/Geophyten-Feintypisierung bleiben Folgephasen. |
| 2.11 | 2026-07-12 | **ADR-006 (Epic #565, E1–E7-Entscheidungs-Gate):** Verweis auf `spec/decisions/ADR-006-perennial-lifecycle-model.md`. Entscheidet den mehrjährigen Outdoor-Lebenszyklus vor der Implementierung: zyklischen Restart-Motor tatsächlich verdrahten (E2, Konsolidierung auf Template-Weg B), Erdbeer-Restart auf `vegetative`/`sprouting` mit `establishment`/`sprouting`-Split (E4), Kopplung Season-State (REQ-047) → Wachstumsphase, instanz-gegatet (E3), Instanz-Override `PlantInstance.cultivation_cycle_type` + `resolve_effective_cycle`-Kaskade (E1/Option C, nach Verdrahtung), `flowering_strategy` bleibt in `species.yaml` + Konsistenz-Check (E5), `cultivation_flexible`-Flag für fakultative Arten (E6), Weg-A-Backfill als Migration v0020 (E7). Reine Entscheidung, keine Code-Änderung in dieser Version. |
| 2.10 | 2026-07-02 | **Lifecycle-Vollständigkeits-Audit II E1–E8 (Trigger, nicht-lineare Pfade, Ausfall, Bewässerung, Nährstoffe):** (1) **E1** — `photoperiod_based`-Trigger (Blüh-Umschlag automatisierbar über `critical_day_length_hours`, Cannabis 12/12 / Kurz-Langtag). (2) **E2** — `vernalization_based`-Trigger (Kältestunden-Gate für Biennial-`bolting` / perennial-`bud_break`). (3) **E3** — `is_reversion`-Flag für kontrollierte Phasen-Umkehr / Re-Vegetation (`flowering → vegetative`, Cannabis-Re-Veg/Mutterpflanzen). (4) **E4** — `growth_determinacy` (determinate/indeterminate); indeterminate = stabile produktive Phase mit nebenläufigen Prozessen (bewusste Abstraktion, keine Parallel-Phasen). (5) **E5** — terminaler `plant_instance.status='dead'` + `termination_cause` (ungeplanter Verlust ≠ `cancelled`/`completed`; Phase eingefroren, Ausfall-Analytics). (6) **E6** — stressinduziertes vorzeitiges Schossen (`vegetative → bolting`, `is_premature`). (7) **E7** — Bewässerung über den Lebenszyklus (phasen-Regelwerk, ET/Sensor-Override, Ruhephasen minimal). (8) **E8** — Nährstoffbedarf über den Lebenszyklus (NPK/EC/pH je Phase, Feeder-Skalierung, pH-Gating, Flush/Dormanz kein Feed). Quelle: `spec/analysis/lifecycle-flow-completeness-audit.md`. |
| 2.9 | 2026-07-02 | **Lifecycle-Vollständigkeits-Audit D8–D13 (Abgleich Vokabular ↔ Seed-Daten, 210 Arten):** (1) **D8** — `PhaseType` von 17 (Engine-Kern) auf **53 Werte** erweitert = deckungsgleich mit dem Seed-Schema-Enum `phase_entry.name`; Engine-Rollen-Mapping-Tabelle für alle 36 erweiterten Phasen. (2) **D9** — CAM-/Sukkulenten-(Doppel-)Ruhe-Template (`winter_rest`/`summer_rest`/`cool_rest`/`winter_hull_change`; 42× real, biologisch verschieden von perennial-`dormancy`). (3) **D10** — Kindel-Monokarpie-Template (Agave/Bromelie: terminale Blüte + klonale Fortführung via `pup_establishment` statt Zyklus-Neustart). (4) **D11** — Photoperioden-Zier-Induktion (`short_day_induction` → `bract_coloring`, Weihnachtsstern/Kalanchoe). (5) **D12** — Palme/Farn/feingranulare-Geophyten-Templates. (6) **D13** — `harvest`-Legacy-Migration + Schema-Enum-Sync (`_defs`/`plant_info`/`lifecycles`/`fertilizers` um die 6 Kern-Phasen `bolting`/`bud_break`/`fruit_development`/`acclimatization`/`maintenance`/`repotting_recovery` ergänzt). Quelle: `spec/analysis/lifecycle-flow-completeness-audit.md`. |
| 2.8 | 2026-07-02 | **Spec-Audit D-Umsetzung (vollständige Lebenszyklus-Abbildung über Arten):** (1) **B1/D2** — kanonisches `PhaseType`-Literal um `germination`, `rooting` + `bolting` ergänzt (17 Werte), einzige maßgebliche Phasen-Wertliste. (2) **D6** — monokarpe Terminal-Transition: `flowering_strategy=monocarpic` (REQ-001) erzwingt terminale Nach-Blüte-Seneszenz statt `is_cycle_restart`. (3) **D1** — Biennial-Lebenszyklus: `CyclicLifecycleEngine` (ehem. `PerennialCycleEngine`) unterstützt `cycle_type IN ('perennial','biennial')`; Biennial-Phasentemplate (Jahr 1 → Dormanz → Jahr 2 Schossen/Blüte/Samen → terminal). (4) **D4** — Juvenil-Skip als maturity-gated `conditional`-Transition (mehrwertige `next_phase` + `required_conditions`). (5) **D3** — expliziter Post-Harvest-Handoff Lifecycle→REQ-008-Batch. Quelle: Spec-Audit-Findings B1/D1–D6 (phase-0-Drift-Reconciliation). |
| 2.7 | 2026-06-15 | **Phase A — Lebenszyklus-Felder (Plan WP-3/WP-4):** `LifecycleConfig.flowering_strategy` (`monocarpic`/`polycarpic`) als eigene Reproduktions-Achse — „blüht einmal, stirbt dann" (Agave, viele Bambusse) auch bei mehrjährigem Wuchs. `cultivation_cycle_type` trennt die Kultur-Praxis von der botanischen `cycle_type`. Beide optional, non-breaking. Quelle: `spec/knowledge/PFLANZEN-EIGENSCHAFTEN-REFERENZ.md` §2.1/§2.2. _(v2.8: Felder in REQ-001 v4.5 im Body umgesetzt; Phasen-Logik hier ergänzt.)_ |
| 2.6 | 2026-06-11 | **Umgebungs-Physiologie (Plant-Profile Environmental Research):** `requirement_profiles` um `vpd_threshold_kpa` + `vpd_sensitivity` (artspezifische VPD-Schwelle als echter Automatik-Trigger), `photosynthesis_temp_opt_c` (T_opt getrennt vom Tag-Zielwert) und `far_red_fraction` (phytochrom-prädiktive Shade-Avoidance-Metrik, ableitbar aus `light_spectrum`) erweitert. Quelle: `spec/analysis/plant-profile-completeness-research.md`. |
| 2.5 | 2026-04-27 | **ADR-003 (W-014 Sensor-Retention für Perennials):** SeasonalCycle um `sensor_aggregates`, `aggregate_computed_at`, `aggregate_computed_by`, `aggregate_source_retention_horizon`, `aggregate_config` erweitert. Neue `SensorAggregateEngine` mit avg/min/max/p10/p90 für Quantile-Sensoren und sum/avg_per_day für DLI. Celery-Task `compute_seasonal_aggregates_task` triggert beim Saisonende. Lazy Re-Computation bei Sensor-Drift. Backfill-Migration für bestehende Saisons. |
| 2.4 | 2026-04-27 | **W-003 Fix (Run-Membership-Guard):** Direkter Phasenwechsel auf einer `PlantInstance`, die Mitglied eines aktiven `PlantingRun` ist (`run_contains` mit `detached_at = null`, `run.status = 'active'`), wird abgelehnt. `PhaseTransitionEngine.assert_transition_allowed()` führt einen AQL-Lookup durch und wirft `RunMembershipConflictError` → API liefert HTTP 409 mit strukturiertem Fehler-Body. Batch-Phasenwechsel ist All-or-Nothing. Drei neue DoD-Punkte (§6). |
| 2.3 | (vorher) | DORMANCY-Phase für perenniale Zimmerpflanzen, Abgrenzung FLUSHING vs. DORMANCY. |

## 1. Business Case

**User Story:** "Als Gärtner möchte ich, dass das System die aktuelle Wachstumsphase automatisch erkennt und Ressourcen (Licht, Wasser, Nährstoffe) dynamisch anpasst, um optimale Wachstumsbedingungen zu gewährleisten."

**Beschreibung:**
Das System implementiert eine State-Machine für phänologische Phasenübergänge mit:
- **Automatische Transitions:** Zeitbasiert (nach N Tagen) oder ereignisgesteuert (manuelle Blüte-Einleitung)
- **Phasenspezifische Ressourcen-Profile:** Für Licht (PPFD, Spektrum, Photoperiode), Wasser (Frequenz, Volumen), Nährstoffe (NPK-Ratio, EC-Zielwerte)
- **Rückwärts-Kompatibilität:** Support für Spezies ohne definierte Phasen (Standardprofil)
- **Stress-Phasen:** Temporäre Zustände wie Hardening-Off, Drought-Stress für Terpen-Induktion

Typische Phasen-Sequenzen:
- **Annuelle (Ernte):** Keimung → Sämling → Vegetativ → Blüte → Fruchtreife → Seneszenz
- **Annuelle (Zierpflanze):** Keimung → Sämling → Vegetativ → Abhärtung → Blüte → Seneszenz (kein Ernte-Schritt; `allows_harvest: false` auf allen Phasen, `is_terminal: true` auf Seneszenz). Die `hardening_off`-Phase (7–14 Tage) ist obligatorisch bei Indoor-Voranzucht → Outdoor-Auspflanzung (AB-009).
<!-- Quelle: Agrarbiologie-Review AB-008, AB-009, 2026-03 -->
> **Pikier-Übergang (AB-008):** Der Übergang `seedling → vegetative` entspricht dem Pikieren. Nach dem Pikieren benötigen Zierpflanzen 3–5 Tage Erholungszeit (erhöhte Luftfeuchtigkeit 70–80%, gedämpftes Licht ~100 µmol/m²/s). Dies wird als Stress-Phase-Annotation auf dem Phasenübergang modelliert (analog `repotting_recovery` bei Zimmerpflanzen), nicht als eigene Phase.
- **Perenniale (Outdoor):** [Keimung → ...] → Dormanz → Neuaustrieb → [Wiederholt Vegetativ/Blüte]
- **Bienniale:** Jahr 1: Keimung → Vegetativ → Dormanz | Jahr 2: Neuaustrieb → Blüte → Samenreife
<!-- Quelle: Nährstoffplan-Review Monstera 2026-03 -->
- **Perenniale Zimmerpflanze (Indoor):** Bewurzelung → Juvenil → [Aktives Wachstum (Mär-Okt) → Dormanz (Nov-Feb)] ↻. Kein Ernteziel, kein Flushing im Hydro-Sinne. Die Dormanz-Phase (`dormancy`) bildet die saisonale Ruhephase ab: reduzierter Stoffwechsel, keine Düngung, verlängertes Gießintervall. `is_recurring: true` auf den zyklischen Phasen. Beispiel-Arten: Monstera, Ficus, Alocasia, Calathea.
- **Abgrenzung DORMANCY vs. FLUSHING:** `dormancy` ist biologisch bedingt (Photoperiode, Temperatur, genetisches Programm) und wiederholt sich saisonal. `flushing` ist eine aktive Kulturmaßnahme (Pre-Harvest-Flush, Substrat-Entsalzung) mit definiertem Anfang und Ende. Eine Zimmerpflanze in Winterruhe befindet sich in `dormancy`, nicht in `flushing`. Beide Phasen haben gemeinsam, dass keine oder minimale Düngung erfolgt, unterscheiden sich aber in Ursache und Kontext.
<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
- **Autoflower (Cultivar-Level):** Keimung (3–5d) → Sämling (7–10d) → Vegetativ (14–21d) → Blüte (35–56d) → Ernte. Verkürzte Gesamtdauer (60–90 Tage). Übergang Vegi→Blüte ist zeitgesteuert (nach `autoflower_days_to_flower` Tagen), kein manueller/photoperiodischer Trigger. Lichtprofil bleibt durchgehend bei 20/4 oder 18/6 (kein Wechsel auf 12/12).
<!-- /Quelle: G-009 -->
<!-- Spec-Audit 2026-07-02 D8-D13: spezialisierte Archetypen -->
- **Sukkulente/CAM (Indoor):** Aktivwachstum (Mär–Okt) → Kühl-trockene Winterruhe (`winter_rest`, Nov–Feb) ↻ — biologisch verschieden von perennial-`dormancy` (Template D9). Manche mit Sommerruhe (`summer_rest`).
- **Kindel-Monokarp (Agave/Bromelie):** Jahre vegetativ (`juvenile → mature`) → einmalige terminale Blüte → Mutter stirbt; Fortführung über **Kindel** (`pup_establishment`, neue Instanz) statt Zyklus-Neustart (Template D10).
- **Photoperioden-Zier (Weihnachtsstern/Kalanchoe):** Aktivwachstum → Kurztag-Induktion (`short_day_induction`) → Hochblattfärbung (`bract_coloring`) → Ruhe ↻ (Template D11).
- **Palme/Farn/feingranulare Geophyten:** immergrün ohne Blüte bzw. sporen-/knollenbasiert — Etablierungs-, Wedel- und Speicherorgan-Phasen (Template D12).

**Dauerkulturen-Modus (Perennial):**
Mehrjährige Pflanzen (Obstbäume, Beerensträucher, Stauden) durchlaufen jährlich wiederkehrende
Zyklen statt eines einmaligen linearen Durchlaufs. Das System unterstützt:
- **Saisonale Zyklen:** Jedes Jahr bildet eine eigene Saison mit eigenem Phasen-Durchlauf
  (Dormanz → Austrieb → Vegetativ → Blüte → Fruchtentwicklung → Reife → Seneszenz → Dormanz)
- **Reifegrad-Tracking:** Juvenile Phase (kein Ertrag), Produktive Phase, Ertragsrückgang
- **Saison-Vergleich:** Ertrag und Performance über Jahre hinweg vergleichbar
- **Vernalisierung:** Kältestunden-Akkumulation pro Saison (nutzt VernalizationTracker aus REQ-001)

## 2. ArangoDB-Modellierung

### Dokumentsammlungen (Collections):
- **`growth_phases`** - Wachstumsphase
  - Properties:
    - `name: str` (z.B. "vegetative", "flowering", "dormancy", "ripening"). **Kanonischer Wertebereich = `PhaseType`-Literal (siehe Abschnitt 3, „TransitionTriggerType / PhaseType").** <!-- Spec-Audit 2026-07-02 B1: Diese Prosa-Liste war früher eine abweichende 7er-Teilmenge. Maßgeblich ist das kanonische `PhaseType`-Literal (17 Werte, inkl. der 2026-07-02 ergänzten `germination`, `rooting` und `bolting`). `harvest` ist dort bewusst NICHT enthalten (= Ernte-Event REQ-007, keine Phase); `drying`/`curing` sind Post-Harvest-Batch-Zustände (REQ-008), keine `growth_phases`. -->
    - `display_name: str` (z.B. "Vegetative Wachstumsphase")
    - `typical_duration_days: int`
    - `sequence_order: int`
    - `is_terminal: bool` (Letzte Phase vor Ernte/Tod — bei annuellen Zierpflanzen ist `senescence` terminal ohne `is_cycle_restart`)
    - `allows_harvest: bool` (Bei Zierpflanzen durchgehend `false`)
    - `allows_disposal: bool` (Default: `false`. Bei `true` kann die Pflanze nach Abschluss dieser Phase als entsorgt markiert werden — relevant für annuelle Zierpflanzen nach der Blüte/Seneszenz)
    - `stress_tolerance: Literal['low', 'medium', 'high']`
    - `is_recurring: bool` — Phase wiederholt sich jährlich (true für Dauerkulturen-Phasen)

- **`requirement_profiles`** - Ressourcen-Anforderungen
  - Properties:
    - `light_ppfd_target: int` (μmol/m²/s)
    - `dli_target_mol: Optional[float]` (Daily Light Integral in mol/m²/Tag — DLI = PPFD × h × 3600 / 1.000.000; Zimmerpflanzen Niedriglicht: 2-5, Zimmerpflanzen Mittellicht: 5-12, Zimmerpflanzen Hochlicht: 12-20, Salate: 12-17, Kräuter: 15-20, Tomaten: 20-30, Cannabis: 35-45. Hinweis: Nordfenster Deutschland Winter ≈ 1-2 mol/m²/d — unter Minimum für fast alle Zimmerpflanzen.)
    - `dli_min_mol: Optional[float]` (Minimaler DLI unter dem die Pflanze langfristig Schaden nimmt. Zimmerpflanzen: Schattentolerante 1.5, Halbschatten 3.0, Helles Licht 5.0, Volle Sonne 10.0)
    - `photoperiod_hours: float`
    - `photoperiod_source: Optional[Literal['sourced', 'generated', 'default']]` (Herkunft von `photoperiod_hours`, #2857 — additiv, vom Server gesetzt, nie vom Client:
      - `sourced` — der Wert stammt aus einem Steckbrief (Phasenblock `growth_phases` der Saatdaten, `plant_info*.yaml`, `adventskalender.yaml`; für Arten, die nur die allgemeinen `default_phases` haben, die Tabelle `species.yaml` `steckbrief_phase_photoperiods` mit Verweis auf Steckbrief-Überschrift und -Zeile, abgeglichen durch `seed_steckbrief_consistency`) oder eine Person hat ihn im Profil-Editor eingetragen bzw. gespeichert (`POST`/`PUT /profiles/requirements`). Nur dieser Wert ist eine Aussage über die Pflanze.
      - `generated` — der Profil-Generator hat ihn aus seiner Phasennamen-Tabelle genommen (eingebaute Tabelle oder `species.yaml` `default_phases`; eine Tabelle für alle Arten, z. B. vegetativ 18 h, Blüte 12 h). Auch `POST /profiles/generate-defaults/{phase_key}`.
      - `default` — niemand hat ihn gewählt: Die Tabelle kennt den Phasennamen nicht oder nennt keine Lichtdauer, es gilt der Rückfallwert 18,0 h.
      - `null` — Profil aus der Zeit vor diesem Feld, Herkunft unbekannt. Ohne Datenmigration: Der Saatlauf beim Start stempelt `sourced` überall dort, wo ein Steckbrief die Lichtdauer der Phase nennt (auch bei unverändertem Wert; `adventskalender.yaml` nur, wenn der gespeicherte Wert noch dem Steckbrief entspricht). Werte, die kein Steckbrief nennt, behalten ihre Herkunft — ein Generatorwert wird nie zu `sourced` umetikettiert.
      Verbraucher: der Zelt-Hinweis (REQ-053 §9.2a, V-23) wertet nur `sourced` aus.)
    - `light_spectrum: dict` (z.B. {"blue": 0.25, "green": 0.20, "red": 0.45, "far_red": 0.10}. Zimmerpflanzen: Breitbandiges Weißlicht (2700–6500K CCT) empfohlen. Tropische Grünpflanzen: hoher Blauanteil (400–500nm) für kompakten Wuchs. Sukkulenten: hoher Rotanteil + UV für Stressfärbung. Kurztagspflanzen (Kalanchoe, Schlumbergera): R:FR > 1.5 für Kompaktheit, Far-Red (730nm) für Blüteninduktion.)
    - `temperature_day_c: float`
    - `temperature_night_c: float`
    - `humidity_day_percent: int`
    - `humidity_night_percent: int`
    - `vpd_target_kpa: Optional[float]` (Zielwert aus dem Steckbrief der Art, bei einem Bereich dessen Mittelwert. Leer = der Steckbrief nennt keinen Zielwert, z. B. bei einer ruhenden Knolle ohne Gaswechsel; nie als `0` oder als Vorgabe lesen. Einheit: kPa.)
    <!-- Quelle: Plant-Profile Environmental Research 2026-06 (spec/analysis/plant-profile-completeness-research.md) -->
    - `vpd_threshold_kpa: Optional[float]` (Art-/phasenspezifische VPD-Obergrenze, ab der die stomatäre Leitfähigkeit kollabiert und Photosynthese/Wachstum einbrechen (Carbon-Starvation/hydraulischer Stress). Ergänzt den `vpd_target_kpa`-Zielwert um eine individuelle Schwelle → echter Automatik-Trigger statt globalem Korridor. Einheit: kPa.)
    - `vpd_sensitivity: Optional[Literal['low', 'medium', 'high']]` (Stomatäre Empfindlichkeit gegenüber VPD-Schwankungen — `high` = enger Korridor, vorsichtigere Entfeuchtung/Bewässerung.)
    - `photosynthesis_temp_opt_c: Optional[float]` (Temperaturoptimum der Photosynthese (T_opt) für diese Phase, getrennt von `temperature_day_c`. Akklimatisationsplastisch — verschiebt sich mit der Wuchstemperatur (kalt gewachsen → niedrigeres Optimum). Steuert die Klima-Feinregelung in kontrollierten Umgebungen. Einheit: °C.)
    - `far_red_fraction: Optional[float]` (Dunkelrot-Anteil FR/(R+FR), 0–1 — phytochrom-prädiktive Metrik für Shade-Avoidance/Streckung/Blüteinduktion. Robuster als das R:FR-Verhältnis, das unter schmalbandigem LED gegen unendlich geht. Ableitbar aus `light_spectrum`. Offenes Tageslicht ≈ 0.5; hoher FR-Anteil fördert Streckung.)
    <!-- /Quelle: Plant-Profile Environmental Research 2026-06 -->
    - `co2_ppm: Optional[int]`
    - `irrigation_frequency_days: Optional[float]` (leer = in dieser Phase wird nicht gegossen, z. B. Trockenlager)
    - `irrigation_volume_ml_per_plant: int`

- **`nutrient_profiles`** - NPK und Mikronährstoffe
  - Properties:
    - `npk_ratio: tuple[int, int, int]` (z.B. (3, 1, 2) für Vegi)
    - `target_ec_ms: float`
    - `target_ph: float`
    - `calcium_ppm: Optional[int]`
    - `magnesium_ppm: Optional[int]`
    - `micro_nutrients: dict[str, int]`

- **`phase_transition_rules`** - Übergangslogik
  - Properties:
    - `trigger_type: Literal['time_based', 'manual', 'event_based', 'conditional', 'gdd_based', 'photoperiod_based', 'vernalization_based']`
    - `auto_transition_after_days: Optional[int]`
    - `gdd_threshold: Optional[float]` — Growing Degree Days bis Transition (z.B. Tomate Transplant→Blüte: ~300 GDD). Biologisch akkurater als Kalendertage, da temperaturabhängig.
    - `gdd_base_temp_c: Optional[float]` — Basistemperatur für GDD-Berechnung (Tomate: 10°C, Mais: 10°C, Weizen: 0°C). GDD_tag = max(0, (T_max + T_min) / 2 - T_base)
    - `required_conditions: Optional[dict]` (z.B. {"min_height_cm": 30})
    - `notification_before_days: int` (Warnung vor Auto-Transition)
    - `is_cycle_restart: bool` — Transition startet einen neuen saisonalen Zyklus
      (erlaubt Rückwärts-Transition bei Dauerkulturen, z.B. Seneszenz → Dormanz)
      <!-- Spec-Audit 2026-07-01 C1: Dieselbe zyklische Wiederholung wird auf der
           Nährstoff-/Visualisierungs-Ebene als Integer `cycle_restart_from_sequence`
           auf dem `NutrientPlan` modelliert (REQ-004, Feld
           `NutrientPlan.cycle_restart_from_sequence` = `sequence_order` der
           Wiederhol-Startphase). Beide Darstellungen MÜSSEN konsistent sein: die
           Phase, ab der `NutrientPlan.cycle_restart_from_sequence` zurückspringt,
           entspricht dem `next_phase`-Ziel der Transition mit `is_cycle_restart=true`.
           UI-NFR-016/020 rendern aus dem REQ-004-Feld. -->

- **`phase_histories`** - Historie für Analysen
  - Properties:
    - `entered_at: datetime`
    - `exited_at: Optional[datetime]`
    - `actual_duration_days: Optional[int]`
    - `transition_reason: str`
    - `performance_score: Optional[float]` (0-100, basierend auf Yield/Health)

- **`seasonal_cycles`** - Saisonaler Zyklus (nur Dauerkulturen)
  - Properties:
    - `plant_instance_key: str` — Referenz auf die Pflanze
    - `season_year: int` — Kalenderjahr (z.B. 2025)
    - `season_number: int` — Laufende Saison-Nummer (1-basiert, 1 = erste Saison der Pflanze)
    - `started_at: datetime` — Beginn (typisch: Austrieb nach Dormanz)
    - `ended_at: Optional[datetime]` — Ende (typisch: Eintritt in Dormanz)
    - `maturity_stage: Literal['juvenile', 'productive', 'declining']`
    - `chill_hours_accumulated: int` — Kältestunden der vorangegangenen Dormanz
    - `yield_kg: Optional[float]` — Gesamtertrag der Saison
    - `fruit_count: Optional[int]` — Anzahl Früchte (wenn zählbar)
    - `performance_notes: Optional[str]`
    <!-- Quelle: ADR-003 / W-014 -->
    - `sensor_aggregates: dict` (Default: `{}`) — Saisonale Sensor-Aggregate für Trendanalysen über Pflanzenleben hinweg. Format pro Sensor-Typ: `{"avg": float, "min": float, "max": float, "p10": float, "p90": float, "samples": int}` (für `temperature`, `humidity`, `vpd`, `soil_moisture`); `{"sum": float, "avg_per_day": float, "samples": int}` für `dli` (kumulativ statt Durchschnitt). Wird vom Celery-Task `compute_seasonal_aggregates_task` beim Saisonende berechnet und ist DSGVO-rechtlich unkritisch (keine Anwesenheits-Indikatoren, anonymisiert via `aggregate_computed_by`-Field bei User-Löschung, NFR-011 R-19a).
    - `aggregate_computed_at: Optional[datetime]` — Zeitpunkt der Aggregat-Berechnung. Bei `null` ist die Saison entweder noch aktiv oder das Aggregat wurde noch nicht berechnet.
    - `aggregate_computed_by: Optional[str]` — User-Key des auslösenden Anwenders (Audit). Bei User-Löschung wird auf `null` anonymisiert (NFR-011 R-19a).
    - `aggregate_source_retention_horizon: Optional[Literal['90d', '2y', '5y', '10y', '20y']]` — Bis wann die zugrundeliegenden Rohdaten/Stundenmittel/Tagesmittel zum Berechnungszeitpunkt verfügbar waren. Dokumentiert die Datenquelle für Audit-Zwecke.
    - `aggregate_config: Optional[dict]` — Tenant-spezifische Aggregat-Konfiguration (welche Sensor-Typen, welche Quartile etc.). `null` = Default-Set aus ADR-003.
    <!-- /Quelle: ADR-003 / W-014 -->

### Edge Collections:
```
consists_of:        lifecycle_configs  -> growth_phases         (Attribute: sequence)
next_phase:         growth_phases      -> growth_phases
governed_by:        growth_phases      -> phase_transition_rules
requires_profile:   growth_phases      -> requirement_profiles
uses_nutrients:     requirement_profiles -> nutrient_profiles
current_phase:      planting_runs|plant_instances  -> growth_phases       (Dual-Support: Run primaer, standalone Plant als Fallback; REQ-013 v2.0)
phase_history:      planting_runs|plant_instances  -> phase_histories     (Dual-Support)
was_phase:          phase_histories                -> growth_phases
has_season:         planting_runs|plant_instances  -> seasonal_cycles     (Dual-Support)
season_history:     seasonal_cycles    -> phase_histories    (Zuordnung Phase-History zu Saison)
```

### AQL-Beispiellogik:

**Naechste Phase mit Ressourcen-Profil laden:**

> **Dual-Support (REQ-013 v2.0):** `@entity_id` kann ein `planting_runs/{key}` oder ein `plant_instances/{key}` sein. Innerhalb eines aktiven Runs wird die Phase auf dem Run verwaltet; standalone PlantInstances verwalten ihre eigene Phase.

```aql
LET entity = DOCUMENT(@entity_id)   // planting_runs/... oder plant_instances/...

FOR current_phase IN 1..1 OUTBOUND entity GRAPH 'kamerplanter_graph'
    OPTIONS { edgeCollections: ['current_phase'] }
    FOR next IN 1..1 OUTBOUND current_phase GRAPH 'kamerplanter_graph'
        OPTIONS { edgeCollections: ['next_phase'] }
        FOR req IN 1..1 OUTBOUND next GRAPH 'kamerplanter_graph'
            OPTIONS { edgeCollections: ['requires_profile'] }
            FOR nutr IN 1..1 OUTBOUND req GRAPH 'kamerplanter_graph'
                OPTIONS { edgeCollections: ['uses_nutrients'] }
                LET rules = (
                    FOR rule IN 1..1 OUTBOUND next GRAPH 'kamerplanter_graph'
                        OPTIONS { edgeCollections: ['governed_by'] }
                        RETURN rule
                )
                RETURN { next, req, nutr, rule: FIRST(rules) }
```

**Auto-Transition Kandidaten finden (zeitbasiert):**

> **Dual-Support (REQ-013 v2.0):** Primaer werden aktive PlantingRuns iteriert. Zusaetzlich standalone PlantInstances (nicht in aktivem Run).

```aql
// 1. Aktive Runs pruefen
FOR run IN planting_runs
    FILTER run.status IN ['active', 'harvesting']
    FOR phase IN 1..1 OUTBOUND run GRAPH 'kamerplanter_graph'
        OPTIONS { edgeCollections: ['current_phase'] }
        FOR rule IN 1..1 OUTBOUND phase GRAPH 'kamerplanter_graph'
            OPTIONS { edgeCollections: ['governed_by'] }
            FILTER rule.trigger_type == 'time_based'
            FOR history IN 1..1 OUTBOUND run GRAPH 'kamerplanter_graph'
                OPTIONS { edgeCollections: ['phase_history'] }
                FILTER history.exited_at == null
                FOR hist_phase IN 1..1 OUTBOUND history GRAPH 'kamerplanter_graph'
                    OPTIONS { edgeCollections: ['was_phase'] }
                    FILTER hist_phase._id == phase._id
                    LET actual_duration = DATE_DIFF(history.entered_at, DATE_NOW(), 'days')
                    FILTER actual_duration >= rule.auto_transition_after_days
                    RETURN {
                        entity_type: 'run',
                        entity_key: run._key,
                        current_phase: phase.name,
                        planned_duration: rule.auto_transition_after_days,
                        actual_duration: actual_duration
                    }

// 2. Standalone Plants pruefen (nicht in aktivem Run)
// Analog mit FOR plant IN plant_instances, gefiltert auf Plants ohne aktive run_contains-Edge
```

**VPD-Optimierung fuer aktuelle Phase:**

> **Dual-Support:** `@entity_id` = Run oder standalone Plant. Location wird bei Runs ueber `run_at_location` aufgeloest, bei standalone Plants ueber `placed_in` → Slot → Location.

```aql
LET entity = DOCUMENT(@entity_id)   // planting_runs/... oder plant_instances/...
LET one_hour_ago = DATE_SUBTRACT(DATE_NOW(), 1, 'hours')

FOR phase IN 1..1 OUTBOUND entity GRAPH 'kamerplanter_graph'
    OPTIONS { edgeCollections: ['current_phase'] }
    FOR req IN 1..1 OUTBOUND phase GRAPH 'kamerplanter_graph'
        OPTIONS { edgeCollections: ['requires_profile'] }
        // Location-Aufloesung: Run → run_at_location → Location, oder Plant → placed_in → Slot → Location
        FOR location IN 1..2 OUTBOUND entity GRAPH 'kamerplanter_graph'
            OPTIONS { edgeCollections: ['run_at_location', 'placed_in', 'has_slot'] }
            FOR location IN 1..1 INBOUND slot GRAPH 'kamerplanter_graph'
                OPTIONS { edgeCollections: ['has_slot'] }
                FOR sensor IN 1..1 OUTBOUND location GRAPH 'kamerplanter_graph'
                    OPTIONS { edgeCollections: ['has_sensor'] }
                    FOR obs IN 1..1 OUTBOUND sensor GRAPH 'kamerplanter_graph'
                        OPTIONS { edgeCollections: ['recorded'] }
                        FILTER obs.timestamp > one_hour_ago
                        LET temp = obs.temperature_c
                        LET rh = obs.humidity_percent
                        // Leaf-VPD: Blatttemperatur typisch 2°C unter Lufttemperatur
                        LET leaf_temp = temp - 2.0
                        LET svp_leaf = 610.7 * POW(10, (7.5 * leaf_temp / (237.3 + leaf_temp)))
                        LET avp = 610.7 * POW(10, (7.5 * temp / (237.3 + temp))) * (rh / 100)
                        LET current_vpd = (svp_leaf - avp) / 1000
                        RETURN {
                            target_vpd: req.vpd_target_kpa,
                            current_vpd_kpa: current_vpd,
                            vpd_deviation: req.vpd_target_kpa == null ? null : ABS(req.vpd_target_kpa - current_vpd)
                        }
```

**Saison-Vergleich für Dauerkultur:**
```aql
// Vergleicht Ertrag und Phasen-Dauern über mehrere Saisons einer Pflanze
FOR season IN seasonal_cycles
    FILTER season.entity_key == @entity_key   // planting_run_key oder plant_instance_key (Dual-Support)
    SORT season.season_number ASC
    LET phase_durations = (
        FOR history IN phase_histories
            FOR edge IN season_history
                FILTER edge._from == season._id AND edge._to == history._id
                RETURN {
                    phase: history.phase_name,
                    duration_days: history.actual_duration_days
                }
    )
    RETURN {
        season: season.season_number,
        year: season.season_year,
        maturity: season.maturity_stage,
        yield_kg: season.yield_kg,
        chill_hours: season.chill_hours_accumulated,
        phases: phase_durations
    }
```

## 3. Technische Umsetzung (Python)

### Logik-Anforderungen:

<!-- Quelle: Widerspruchsanalyse W-003 -->
**1a. Run-Membership-Guard (W-003):**

REQ-013 v2.0 etabliert den `PlantingRun` als primäre Verwaltungseinheit für die Phase. Solange eine `PlantInstance` Mitglied eines aktiven Runs ist (`run_contains`-Edge mit `detached_at = null`, Run-Status `active`), wird ihre Phase **ausschließlich** über den Run gesteuert. Direkte Phasenwechsel auf der einzelnen PlantInstance MÜSSEN technisch abgelehnt werden.

**Ausnahme vorzeitiges Schossen (v2.28, #3404):** Der Wechsel auf den Eintrag `bolting` außerhalb des linearen Pfads (`is_off_path`, E6) der Phasensequenz der Pflanze bleibt an der einzelnen Pflanze erlaubt. Schossen betrifft einzelne Pflanzen, nie den ganzen Durchlauf; der Durchlauf kann diese Phase nicht betreten. Die geschossene Pflanze folgt ihrem Durchlauf danach nicht mehr (REQ-013 §4.3) und behält ihre Phase auch beim Detach.

**`force` hebt den Guard nicht auf.** `force` übergeht die Reihenfolge der Phasen, nicht die Zuständigkeit des Durchlaufs.

**Wo der Guard sitzt (v2.28):** im Service des Einzelwechsels (`PhaseService.transition_phase`), durch den REST und MCP laufen, vor dem Aufruf der `PhaseTransitionEngine`. Die Engine selbst prüft ihn nicht: Sie führt auch den Wechsel der Pflanzen aus, die ihrem Durchlauf folgen (REQ-013 §4.3).

**Automatische Wechsel sind erlaubt (v2.29, #3404):** Zeit-, Tageslängen-, Vernalisations- und Dormanz-Auslöser sowie die Saison-Kopplung (REQ-047) bewegen einzelne Pflanzen, auch die eines aktiven Durchlaufs. Der Guard sperrt nur den direkten Wechsel durch Nutzende oder einen Agenten. Ein automatischer Wechsel folgt der Entwicklung der Pflanze; gesperrt blieben alle Pflanzen eines Durchlaufs stehen, denn der Durchlauf selbst wechselt nicht automatisch. Eine so vorausgeeilte Pflanze bleibt auf ihrer Phase, bis der Durchlauf sie einholt: Der Phasenwechsel des Durchlaufs bewegt Pflanzen nur vorwärts (REQ-013 §4.3).

**Rückgängigmachen eines Durchlaufwechsels (v2.34, #3420):** Phasen laufen weiterhin nicht rückwärts. Die Leitung kann aber den **letzten** Phasenwechsel eines Durchlaufs innerhalb von 24 Stunden als Ganzes zurücknehmen (REQ-013 §4.3b). Das ist kein Wechsel: Es entsteht kein neuer Verlaufseintrag, sondern der vorherige läuft mit seinem ursprünglichen Beginn weiter. Der zurückgenommene Eintrag bleibt mit `undone_at` und `undone_by_user_key` erhalten und zählt nicht als durchlaufene Phase. Für einzelne Pflanzen gibt es diese Operation nicht.

**Offen (v2.29):** (1) Das Löschen des aktuellen Verlaufseintrags ändert ebenfalls die Phase und ist nicht gesperrt; es ist heute der einzige Weg, ein irrtümlich eingetragenes Schossen einer Durchlaufpflanze zurückzunehmen. (2) Steht der Durchlauf auf `harvesting`, sind Einzelwechsel erlaubt (Tabelle unten), obwohl der Durchlauf seine Pflanzen auch dann noch bewegt.

**Verhalten bei Verstoß:**

```json
HTTP/1.1 409 Conflict
Content-Type: application/json

{
  "error_code": "phase.run_owned",
  "message": "The phase of this plant is managed by its planting run.",
  "details": [
    {
      "field": "plant_key",
      "code": "phase.run_owned",
      "reason": "The phase of this plant is managed by its planting run.",
      "run_key": "tomaten-hochbeet-a-2025",
      "plant_key": "HOCHBEETA_TOM_05",
      "remediation": "POST /api/v1/t/{tenant_slug}/planting-runs/tomaten-hochbeet-a-2025/transition"
    }
  ]
}
```

Der Frontend-Code kann `error_code='phase.run_owned'` abfangen, dem Anwender die Run-Sicht öffnen und den Phasenwechsel dort anstoßen.

**Lookup-Query (AQL):**

```aql
LET active_run = FIRST(
  FOR rc IN run_contains
    FILTER rc._to == @plant_id
    FILTER rc.detached_at == null
    LET run = DOCUMENT(rc._from)
    FILTER run.status == "active"
    RETURN run
)
RETURN active_run
```

Das Query liefert maximal ein Run-Dokument zurück (Invariante REQ-013 §1: „PlantInstance gehört zu maximal einem aktiven PlantingRun"). Liefert es `null`, ist die Pflanze standalone — der Phasenwechsel verläuft regulär.

**Wann der Guard NICHT greift:**

| Zustand | Phasenwechsel auf PlantInstance |
|---------|--------------------------------|
| Plant hat keine `run_contains`-Edge | erlaubt (standalone) |
| Plant hat `run_contains`-Edge, aber `detached_at != null` | erlaubt (detached → standalone) |
| Plant hat aktive Edge, Run hat aber `status != 'active'` (`completed`, `cancelled`, `harvesting`) | erlaubt (Run-Lifecycle abgeschlossen) |
| Plant hat aktive Edge UND Run ist aktiv | **abgelehnt mit HTTP 409** |
| wie zuvor, Ziel ist der Eintrag „Schossen“ außerhalb des linearen Pfads der eigenen Sequenz (E6) | erlaubt (v2.28) |
| Phasenwechsel zielt auf den Run selbst (`entity_type='run'`) | erlaubt (Run-Phase ist immer erlaubt) |

**Batch-Phasenwechsel (All-or-Nothing):**

Der Batch-Endpoint (`POST /plant-instances/batch-transition`, REQ-013) MUSS denselben Guard für jede einzelne Plant in der Liste anwenden. Bei mindestens einem Konflikt wird der gesamte Batch mit HTTP 409 abgelehnt — keine Plant wird transitioniert. Response enthält die Liste aller konflikten Plants:

```json
HTTP/1.1 409 Conflict
{
  "error_code": "phase.batch_run_owned",
  "message": "Mindestens eine Pflanze ist Mitglied eines aktiven PlantingRun. Der gesamte Batch wurde abgelehnt.",
  "conflicts": [
    {"plant_key": "HOCHBEETA_TOM_05", "run_key": "tomaten-hochbeet-a-2025"},
    {"plant_key": "HOCHBEETA_TOM_07", "run_key": "tomaten-hochbeet-a-2025"}
  ]
}
```

Begründung: Phasenwechsel sind sicherheitsrelevant (Karenz-Gate REQ-010, Erntefreigabe REQ-007). Stilles Überspringen einzelner Plants im Batch wäre fehleranfällig — der Anwender hat 20 Pflanzen gemeint und soll explizit erfahren, welche nicht transitioniert wurden.
<!-- /Quelle: Widerspruchsanalyse W-003 -->

**1. State-Machine für Phasenübergänge:**
```python
from datetime import datetime, timedelta
from typing import Literal, Optional
from pydantic import BaseModel, Field
from enum import Enum

class TransitionTrigger(str, Enum):
    TIME_BASED = "time_based"
    MANUAL = "manual"
    EVENT_BASED = "event_based"
    CONDITIONAL = "conditional"
    GDD_BASED = "gdd_based"  # Growing Degree Days — biologisch akkurater als Kalendertage

class PhaseTransitionEngine(BaseModel):
    """Steuert Uebergaenge zwischen Wachstumsphasen.

    Dual-Support (REQ-013 v2.0): entity_id kann ein planting_runs-Key oder
    ein plant_instances-Key sein. Bei Runs wird die Phase fuer alle Pflanzen
    im Run gesetzt; bei standalone Plants nur fuer die einzelne Pflanze.

    Run-Membership-Guard (W-003): prueft der Service des Einzelwechsels vor
    dem Aufruf der Engine (v2.28, siehe 1a). assert_transition_allowed()
    unten beschreibt die Regel, nicht den Ort.
    """

    entity_id: str         # planting_runs/{key} oder plant_instances/{key}
    entity_type: str       # 'run' oder 'plant'
    current_phase: str
    phase_entered_at: datetime
    auto_transition_days: Optional[int] = None
    gdd_threshold: Optional[float] = None
    gdd_base_temp_c: Optional[float] = None
    accumulated_gdd: float = 0.0
    transition_trigger: TransitionTrigger

    # <!-- Quelle: Widerspruchsanalyse W-003 -->
    def assert_transition_allowed(self, plant_repo) -> None:
        """W-003 Guard: Verbietet direkte Phasenwechsel auf Run-Mitgliedern.

        Wird VOR jedem manuellen Phasenwechsel (REST, MCP) und im
        Batch-Endpoint aufgerufen; automatische Wechsel sind erlaubt, siehe 1a.
        Ausgenommen ist der Wechsel auf das vorzeitige Schossen (E6).

        Raises:
            RunMembershipConflictError: Wenn entity_type='plant' und die
                Plant Mitglied eines aktiven Runs ist (run_contains mit
                detached_at=null, run.status='active').
        """
        if self.entity_type != "plant":
            return  # Run-Phase ist immer erlaubt

        active_run = plant_repo.find_active_run_for_plant(self.entity_id)
        if active_run is not None:
            raise RunMembershipConflictError(
                error_code="phase.run_owned",
                message="Phase wird vom PlantingRun verwaltet.",
                run_key=active_run.key,
                plant_key=self.entity_id,
                remediation=(
                    f"POST /api/v1/t/{{tenant_slug}}/planting-runs/"
                    f"{active_run.key}/transition"
                ),
            )


class RunMembershipConflictError(Exception):
    """W-003: Direkter Phasenwechsel auf Run-gebundener PlantInstance.

    Wird vom API-Layer in HTTP 409 Conflict mit strukturiertem Body
    übersetzt. Bei Batch-Operationen werden alle RunMembershipConflictErrors
    eines Batches gesammelt und in einer einzigen 409-Response als
    'phase.batch_run_owned' zurückgegeben (All-or-Nothing).
    """

    def __init__(
        self,
        *,
        error_code: str,
        message: str,
        run_key: str,
        plant_key: str,
        remediation: str,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.run_key = run_key
        self.plant_key = plant_key
        self.remediation = remediation
        super().__init__(message)
    # <!-- /Quelle: Widerspruchsanalyse W-003 -->

    def check_transition_due(self) -> tuple[bool, str, Optional[str]]:
        """
        Returns: (should_transition, reason, next_phase_name)
        """
        days_in_phase = (datetime.now() - self.phase_entered_at).days

        if self.transition_trigger == TransitionTrigger.TIME_BASED:
            if self.auto_transition_days is None:
                return False, "Keine Auto-Transition konfiguriert", None

            if days_in_phase >= self.auto_transition_days:
                return True, f"Geplante Dauer erreicht ({self.auto_transition_days} Tage)", "next_phase"

            # Warnung 3 Tage vorher
            days_remaining = self.auto_transition_days - days_in_phase
            if days_remaining <= 3 and days_remaining > 0:
                return False, f"WARNUNG: Automatische Transition in {days_remaining} Tagen", None

        if self.transition_trigger == TransitionTrigger.GDD_BASED:
            if self.gdd_threshold is None:
                return False, "Kein GDD-Schwellenwert konfiguriert", None

            if self.accumulated_gdd >= self.gdd_threshold:
                return True, (
                    f"GDD-Schwellenwert erreicht ({self.accumulated_gdd:.0f} "
                    f"von {self.gdd_threshold:.0f} GDD)"
                ), "next_phase"

            gdd_remaining = self.gdd_threshold - self.accumulated_gdd
            # Grobe Warnung bei ~20% verbleibendem GDD
            if gdd_remaining <= self.gdd_threshold * 0.2:
                return False, (
                    f"GDD-Transition nähert sich: {self.accumulated_gdd:.0f}"
                    f"/{self.gdd_threshold:.0f} GDD"
                ), None

        if self.transition_trigger == TransitionTrigger.MANUAL:
            return False, "Manuelle Steuerung aktiv", None

        return False, "Transition-Bedingungen nicht erfüllt", None

    @staticmethod
    def calculate_daily_gdd(
        temp_max_c: float,
        temp_min_c: float,
        base_temp_c: float = 10.0
    ) -> float:
        """
        Berechnet Growing Degree Days für einen Tag.
        GDD = max(0, (T_max + T_min) / 2 - T_base)

        Typische Basistemperaturen:
        - Tomate, Paprika, Mais: 10°C
        - Weizen, Gerste: 0°C
        - Cannabis: 10°C (geschätzt)
        """
        return max(0.0, (temp_max_c + temp_min_c) / 2 - base_temp_c)

    def execute_transition(
        self,
        next_phase_name: str,
        arango_db,
        override_reason: Optional[str] = None
    ) -> dict:
        """
        Führt Phasenübergang durch und aktualisiert Graph
        """
        transition_timestamp = datetime.now()
        actual_duration = (transition_timestamp - self.phase_entered_at).days

        # 1. Schließe aktuelle Phase-History
        arango_db.aql.execute("""
            FOR plant IN plant_instances
                FILTER plant._key == @plant_id
                FOR history IN 1..1 OUTBOUND plant GRAPH 'kamerplanter_graph'
                    OPTIONS { edgeCollections: ['phase_history'] }
                    FILTER history.exited_at == null
                    UPDATE history WITH {
                        exited_at: @exit_time,
                        actual_duration_days: @duration,
                        transition_reason: @reason
                    } IN phase_histories
        """,
        bind_vars={
            'plant_id': self.plant_id,
            'exit_time': transition_timestamp.isoformat(),
            'duration': actual_duration,
            'reason': override_reason or "Automatische Transition"
        })

        # 2. Aktualisiere CURRENT_PHASE (alte Edge entfernen, neue anlegen)
        arango_db.aql.execute("""
            FOR plant IN plant_instances
                FILTER plant._key == @plant_id
                FOR phase, edge IN 1..1 OUTBOUND plant GRAPH 'kamerplanter_graph'
                    OPTIONS { edgeCollections: ['current_phase'] }
                    REMOVE edge IN current_phase
        """, bind_vars={'plant_id': self.plant_id})

        arango_db.aql.execute("""
            LET plant = DOCUMENT(CONCAT('plant_instances/', @plant_id))
            FOR next IN growth_phases
                FILTER next.name == @next_phase
                INSERT { _from: plant._id, _to: next._id } INTO current_phase
        """, bind_vars={'plant_id': self.plant_id, 'next_phase': next_phase_name})

        # 3. Erstelle neue Phase-History
        arango_db.aql.execute("""
            LET plant = DOCUMENT(CONCAT('plant_instances/', @plant_id))
            FOR phase IN growth_phases
                FILTER phase.name == @phase_name
                LET history = FIRST(
                    INSERT {
                        entered_at: @enter_time,
                        exited_at: null,
                        transition_reason: 'New phase started'
                    } INTO phase_histories
                    RETURN NEW
                )
                INSERT { _from: plant._id, _to: history._id } INTO phase_history
                INSERT { _from: history._id, _to: phase._id } INTO was_phase
        """,
        bind_vars={
            'plant_id': self.plant_id,
            'phase_name': next_phase_name,
            'enter_time': transition_timestamp.isoformat()
        })

        # 4. Hole neue Ressourcen-Profile
        cursor = arango_db.aql.execute("""
            FOR phase IN growth_phases
                FILTER phase.name == @phase_name
                FOR req IN 1..1 OUTBOUND phase GRAPH 'kamerplanter_graph'
                    OPTIONS { edgeCollections: ['requires_profile'] }
                    FOR nutr IN 1..1 OUTBOUND req GRAPH 'kamerplanter_graph'
                        OPTIONS { edgeCollections: ['uses_nutrients'] }
                        RETURN { req, nutr }
        """, bind_vars={'phase_name': next_phase_name})
        new_profile = next(cursor, None)

        return {
            'transition_completed': True,
            'previous_phase': self.current_phase,
            'new_phase': next_phase_name,
            'actual_duration_days': actual_duration,
            'new_requirements': new_profile['req'] if new_profile else None,
            'new_nutrients': new_profile['nutr'] if new_profile else None
        }
```

<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
**1a. Autoflower-Transition-Logik:**

Autoflower-Cultivare (Cannabis-ruderalis-Hybriden) unterscheiden sich fundamental von
photoperiodischen Sorten in der Phasensteuerung. Das System erkennt den Cultivar-Level
`photoperiod_type='autoflower'` und passt die Transition-Logik entsprechend an:

```python
class AutoflowerTransitionPreset(BaseModel):
    """
    Vorgefertigte Phasendauern für Autoflower-Cultivare.

    Autoflower blühen altersbasiert (nicht lichtabhängig). Der Übergang
    Vegi → Blüte erfolgt automatisch nach `days_to_flower` Tagen ab Keimung.
    Es gibt keinen manuellen Blüte-Trigger und keinen Photoperioden-Wechsel.

    Typische Gesamtzyklen: 60–90 Tage (vs. 120–180 Tage photoperiodisch).
    """

    days_to_flower: int = Field(ge=14, le=45, description="Tage ab Keimung bis Auto-Blüte")
    total_cycle_days: int = Field(ge=45, le=120, description="Gesamtdauer Keimung→Ernte")
    photoperiod_hours: float = Field(default=20.0, ge=18.0, le=24.0,
        description="Durchgehende Photoperiode (Standard: 20/4, alternativ 18/6)")

    # Standard-Preset für typische Autoflower
    PRESET_FAST: ClassVar[dict] = {
        'germination_days': 3,
        'seedling_days': 7,
        'vegetative_days': 14,
        'flowering_days': 42,   # 6 Wochen
        'total_days': 66,
    }
    PRESET_STANDARD: ClassVar[dict] = {
        'germination_days': 5,
        'seedling_days': 10,
        'vegetative_days': 21,
        'flowering_days': 49,   # 7 Wochen
        'total_days': 85,
    }
    PRESET_LONG: ClassVar[dict] = {
        'germination_days': 5,
        'seedling_days': 10,
        'vegetative_days': 28,
        'flowering_days': 56,   # 8 Wochen
        'total_days': 99,
    }

    def get_phase_durations(self) -> dict[str, int]:
        """Berechnet Phasendauern aus Gesamtzyklus und days_to_flower"""
        flowering_days = self.total_cycle_days - self.days_to_flower
        return {
            'germination': 5,
            'seedling': max(7, self.days_to_flower - 18),
            'vegetative': self.days_to_flower - 12,  # Abzügl. Keimung+Sämling
            'flowering': flowering_days,
        }

    def get_transition_rules(self) -> list[dict]:
        """
        Alle Transitionen sind TIME_BASED — kein manueller Blüte-Trigger.

        Unterschiede zu photoperiodischen Sorten:
        1. Vegi→Blüte ist TIME_BASED (nicht MANUAL/EVENT_BASED)
        2. Photoperiode bleibt konstant (kein PhotoperiodManager-Aufruf)
        3. Kürzere Phasendauern insgesamt
        """
        durations = self.get_phase_durations()
        return [
            {
                'from_phase': 'germination',
                'to_phase': 'seedling',
                'trigger_type': 'time_based',
                'auto_transition_after_days': durations['germination'],
            },
            {
                'from_phase': 'seedling',
                'to_phase': 'vegetative',
                'trigger_type': 'time_based',
                'auto_transition_after_days': durations['seedling'],
            },
            {
                'from_phase': 'vegetative',
                'to_phase': 'flowering',
                'trigger_type': 'time_based',  # KEIN manueller Trigger!
                'auto_transition_after_days': durations['vegetative'],
                'notification_before_days': 2,
                '_note': 'Autoflower: Blüte wird NICHT durch Lichtwechsel ausgelöst',
            },
            {
                'from_phase': 'flowering',
                'to_phase': 'ripening',
                'trigger_type': 'time_based',
                'auto_transition_after_days': durations['flowering'],
            },
        ]


class AutoflowerTrainingGuard:
    """
    Warnung bei High-Stress-Training (HST) für Autoflower-Cultivare.

    Autoflower haben eine fest begrenzte vegetative Phase (14–28 Tage).
    HST-Techniken (Topping, FIM, Supercropping) benötigen 7–14 Tage
    Erholungszeit, die bei Autoflowern nicht zur Verfügung steht.

    - LST (Low-Stress-Training) bleibt ohne Einschränkung erlaubt.
    - HST wird nicht blockiert, aber mit deutlicher Warnung versehen.

    Cross-Ref: REQ-006 (Aufgabenplanung) — HSTValidator
    """

    HST_METHODS = {'topping', 'fim', 'supercropping', 'mainlining', 'manifolding'}
    LST_METHODS = {'lst', 'scrog', 'sog', 'bending', 'defoliation'}

    @staticmethod
    def check_training_allowed(
        training_method: str,
        cultivar_photoperiod_type: Optional[str],
        current_phase: str,
        days_in_veg: int,
    ) -> tuple[bool, Optional[str]]:
        """
        Returns: (is_allowed, warning_message)
        - HST bei Autoflower: allowed=True, aber Warnung
        - HST bei Autoflower in Blüte: allowed=False (wie bei allen Sorten)
        """
        if training_method.lower() in AutoflowerTrainingGuard.LST_METHODS:
            return True, None

        if current_phase != 'vegetative':
            return False, f"HST-Methode '{training_method}' nur in vegetativer Phase erlaubt"

        if cultivar_photoperiod_type == 'autoflower':
            return True, (
                f"WARNUNG: HST-Methode '{training_method}' bei Autoflower nicht empfohlen. "
                f"Autoflower haben eine begrenzte vegetative Phase ({days_in_veg} Tage bisher). "
                f"Erholungszeit nach {training_method} beträgt 7–14 Tage, was bei Autoflowern "
                f"den Ertrag reduzieren kann. LST (Low-Stress-Training) wird stattdessen empfohlen."
            )

        return True, None
```
<!-- /Quelle: G-009 -->

**2. VPD-Calculator:**
```python
import math
from typing import Literal

class VPDCalculator:
    """Berechnet Vapor Pressure Deficit für Transpirationssteuerung"""

    @staticmethod
    def calculate_vpd(
        temperature_c: float,
        relative_humidity_percent: float,
        leaf_temperature_offset_c: float = -2.0,
        ppfd: Optional[int] = None
    ) -> float:
        """
        Berechnet Leaf-to-Air VPD in kPa

        Args:
            temperature_c: Lufttemperatur
            relative_humidity_percent: Relative Luftfeuchte
            leaf_temperature_offset_c: Blatt-Luft-Differenz (Default: -2°C)
            ppfd: Aktuelle Lichtintensität (µmol/m²/s). Wenn angegeben,
                  wird der Blatttemperatur-Offset dynamisch angepasst:
                  - <200 PPFD: -1°C (wenig Strahlungsabsorption)
                  - 200-600 PPFD: -2°C (Standard)
                  - >800 PPFD: +1°C (starke Strahlungserwärmung)
        Returns:
            VPD in kPa (Leaf-to-Air, pflanzenwissenschaftlich relevant)
        """
        # Dynamischer Blatttemperatur-Offset bei bekannter PPFD
        if ppfd is not None:
            if ppfd < 200:
                leaf_temperature_offset_c = -1.0
            elif ppfd > 800:
                leaf_temperature_offset_c = 1.0
            # 200-800: Default -2.0 beibehalten
        # Sättigungsdampfdruck bei Lufttemperatur (in Pa)
        svp_air = 610.7 * (10 ** ((7.5 * temperature_c) / (237.3 + temperature_c)))

        # Tatsächlicher Dampfdruck
        avp = svp_air * (relative_humidity_percent / 100)

        # Sättigungsdampfdruck bei Blatttemperatur
        leaf_temp = temperature_c + leaf_temperature_offset_c
        svp_leaf = 610.7 * (10 ** ((7.5 * leaf_temp) / (237.3 + leaf_temp)))

        # VPD = Differenz in kPa
        vpd_kpa = (svp_leaf - avp) / 1000

        return round(vpd_kpa, 2)

    @staticmethod
    def get_vpd_recommendation(
        phase: str,
        current_vpd_kpa: float,
        species_type: str = 'default'
    ) -> tuple[str, str]:
        """
        Gibt Empfehlungen basierend auf Phase, Spezies-Typ und aktuellem VPD.
        species_type: 'default' (Cannabis/Nachtschatten), 'leafy', 'fruiting'
        Returns: (status, recommendation)
        """
        # Ziel-VPD nach Phase und Spezies-Typ
        # Cannabis/Nachtschatten (Default), Leafy Greens, Tropische Pflanzen
        target_ranges_by_type = {
            'default': {
                'seedling': (0.4, 0.8),
                'vegetative': (0.8, 1.2),
                'flowering': (1.0, 1.5),
                'late_flowering': (1.2, 1.6),
            },
            'leafy': {
                'seedling': (0.3, 0.6),
                'vegetative': (0.5, 1.0),
                'flowering': (0.5, 1.0),
                'late_flowering': (0.5, 1.0),
            },
            'fruiting': {
                'seedling': (0.4, 0.8),
                'vegetative': (0.8, 1.2),
                'flowering': (0.8, 1.3),
                'late_flowering': (1.0, 1.4),
            },
        }
        ranges = target_ranges_by_type.get(species_type, target_ranges_by_type['default'])
        target_min, target_max = ranges.get(phase, (0.8, 1.2))

        if current_vpd_kpa < target_min:
            return "ZU NIEDRIG", f"Erhöhe Temperatur oder senke Luftfeuchte. Ziel: {target_min}-{target_max} kPa"
        elif current_vpd_kpa > target_max:
            return "ZU HOCH", f"Senke Temperatur oder erhöhe Luftfeuchte. Ziel: {target_min}-{target_max} kPa"
        else:
            return "OPTIMAL", f"VPD im Zielbereich ({target_min}-{target_max} kPa)"
```

**3. Ressourcen-Profil-Generator:**
```python
from pydantic import BaseModel, Field

class ResourceProfileGenerator(BaseModel):
    """Generiert automatische Ressourcen-Profile wenn nicht manuell definiert"""

    phase_name: str
    species_type: Literal['leafy', 'fruiting', 'flowering', 'root']
    photoperiod_response: Literal['short_day', 'long_day', 'day_neutral'] = 'short_day'
    substrate_type: Literal['hydro', 'coco', 'soil', 'living_soil'] = 'coco'
    # Quelle: Cannabis Indoor Grower Review G-009
    cultivar_photoperiod_type: Optional[Literal['photoperiodic', 'autoflower', 'day_neutral']] = None
    # /Quelle: G-009

    def generate_light_profile(self) -> dict:
        """
        Generiert Lichtprofil basierend auf Phase, Typ und Photoperiod-Response.

        Photoperiod-Response bestimmt die Blüte-Tageslänge:
        - short_day: Blüte bei <12h (Cannabis, Chrysanthemen, Poinsettia)
        - long_day: Blüte bei >14h (Salat, Spinat, Radieschen)
        - day_neutral: Blüte unabhängig von Tageslänge (viele Tomaten, Erdbeeren)

        Bei Autoflower-Cultivaren (G-009) wird die Photoperiode durchgehend auf
        20h oder 18h gehalten — kein Wechsel auf 12/12 in der Blütephase.

        Spektrum enthält Grünlicht-Anteil: Grün (500-600nm) penetriert 50% tiefer
        in den Bestand und trägt bei dichten Pflanzungen 20-30% zur Photosynthese bei.
        """

        # PPFD-Basiswerte nach species_type (nicht nur Skalierungsfaktor)
        ppfd_by_type = {
            'leafy':     {'seedling':  80, 'vegetative': 250, 'flowering': 300, 'ripening': 200},
            'fruiting':  {'seedling': 200, 'vegetative': 500, 'flowering': 700, 'ripening': 500},
            'flowering': {'seedling': 200, 'vegetative': 400, 'flowering': 600, 'ripening': 400},
            'root':      {'seedling': 100, 'vegetative': 300, 'flowering': 400, 'ripening': 250},
        }

        ppfd = ppfd_by_type.get(self.species_type, ppfd_by_type['flowering']).get(
            self.phase_name, 400
        )

        # Quelle: Cannabis Indoor Grower Review G-009
        # Autoflower-Cultivare: Durchgehend 20/4 oder 18/6, kein Photoperioden-Wechsel
        if self.cultivar_photoperiod_type == 'autoflower':
            photoperiod = 20  # 20/4 Standard für Autoflower (alternativ 18/6)
        # /Quelle: G-009
        # Photoperiode nach Phase und Photoperiod-Response
        elif self.phase_name in ('flowering', 'ripening'):
            photoperiod = {
                'short_day': 12,     # Cannabis, Chrysanthemen
                'long_day': 16,      # Salat, Spinat — Blüte unter Langtag
                'day_neutral': 18,   # Keine Änderung nötig (Tomaten, Erdbeeren)
            }[self.photoperiod_response]
        else:
            photoperiod = 18  # Vegi/Seedling: immer Langtag

        # Spektrum mit Grünlicht-Anteil (Vollspektrum-Ansatz)
        spectra = {
            'seedling':    {'blue': 0.35, 'green': 0.20, 'red': 0.40, 'far_red': 0.05},
            'vegetative':  {'blue': 0.25, 'green': 0.20, 'red': 0.45, 'far_red': 0.10},
            'flowering':   {'blue': 0.15, 'green': 0.15, 'red': 0.50, 'far_red': 0.20},
            'ripening':    {'blue': 0.10, 'green': 0.15, 'red': 0.55, 'far_red': 0.20},
        }
        spectrum = spectra.get(self.phase_name, spectra['vegetative'])

        # DLI berechnen (Daily Light Integral)
        dli = round(ppfd * photoperiod * 3600 / 1_000_000, 1)

        return {
            'ppfd': ppfd,
            'photoperiod': photoperiod,
            'spectrum': spectrum,
            'dli_mol_per_m2_day': dli,
        }

    def generate_nutrient_profile(self) -> dict:
        """
        Generiert NPK-Verhältnis nach Phase und species_type.
        pH-Zielwerte sind substrat-abhängig.
        """

        # NPK nach species_type: Fruchtpflanzen brauchen auch in Reife N für
        # Blatterhalt und Zuckerproduktion; Blütenpflanzen (Cannabis) können auf 0 N gehen
        phase_nutrients_by_type = {
            'flowering': {  # Cannabis-like: aggressiver N-Abbau in Reife
                'seedling':   {'npk': (1, 1, 1), 'ec': 0.8},
                'vegetative': {'npk': (3, 1, 2), 'ec': 1.4},
                'flowering':  {'npk': (1, 3, 3), 'ec': 1.8},
                'ripening':   {'npk': (0, 2, 4), 'ec': 1.2},
                'flushing':   {'npk': (0, 0, 0), 'ec': 0.0},
            },
            'fruiting': {  # Tomate/Paprika: N weiterhin nötig für Fruchtentwicklung
                'seedling':   {'npk': (1, 1, 1), 'ec': 0.8},
                'vegetative': {'npk': (3, 1, 2), 'ec': 1.6},
                'flowering':  {'npk': (2, 3, 3), 'ec': 2.0},
                'ripening':   {'npk': (1, 2, 4), 'ec': 1.6},
                'flushing':   {'npk': (0, 0, 0), 'ec': 0.0},
            },
            'leafy': {  # Salat/Kräuter: gleichmäßig N-betont
                'seedling':   {'npk': (1, 1, 1), 'ec': 0.6},
                'vegetative': {'npk': (4, 1, 3), 'ec': 1.2},
                'flowering':  {'npk': (3, 1, 2), 'ec': 1.0},
                'ripening':   {'npk': (2, 1, 2), 'ec': 0.8},
                'flushing':   {'npk': (0, 0, 0), 'ec': 0.0},
            },
            'root': {  # Karotten/Radieschen: K-betont für Wurzelentwicklung
                'seedling':   {'npk': (1, 1, 1), 'ec': 0.6},
                'vegetative': {'npk': (2, 1, 3), 'ec': 1.2},
                'flowering':  {'npk': (1, 2, 4), 'ec': 1.4},
                'ripening':   {'npk': (1, 1, 4), 'ec': 1.0},
                'flushing':   {'npk': (0, 0, 0), 'ec': 0.0},
            },
        }

        nutrients = phase_nutrients_by_type.get(
            self.species_type, phase_nutrients_by_type['flowering']
        ).get(self.phase_name, {'npk': (3, 1, 2), 'ec': 1.4})

        # pH-Zielwerte substrat-abhängig
        ph_by_substrate = {
            'hydro':       {'seedling': 5.8, 'vegetative': 5.8, 'flowering': 5.9, 'ripening': 6.0, 'flushing': 5.8},
            'coco':        {'seedling': 6.0, 'vegetative': 5.8, 'flowering': 6.0, 'ripening': 6.2, 'flushing': 6.0},
            'soil':        {'seedling': 6.3, 'vegetative': 6.2, 'flowering': 6.3, 'ripening': 6.5, 'flushing': 6.5},
            'living_soil': {'seedling': 6.5, 'vegetative': 6.4, 'flowering': 6.5, 'ripening': 6.8, 'flushing': 6.5},
        }

        ph = ph_by_substrate.get(
            self.substrate_type, ph_by_substrate['coco']
        ).get(self.phase_name, 6.0)

        return {**nutrients, 'ph': ph}
```

**4. Photoperioden-Manager:**
```python
from datetime import time

class PhotoperiodManager(BaseModel):
    """Verwaltet Licht-Zyklen und automatische Umstellung"""

    current_photoperiod_hours: float
    target_photoperiod_hours: float
    transition_days: int = Field(default=7, description="Schrittweise Umstellung")

    def calculate_transition_schedule(self) -> list[dict]:
        """
        Erstellt graduellen Übergang zwischen Photoperioden
        (Vermeidet Stress durch abrupte Änderung)
        """
        hour_diff = self.target_photoperiod_hours - self.current_photoperiod_hours
        daily_increment = hour_diff / self.transition_days

        schedule = []
        for day in range(self.transition_days + 1):
            hours = self.current_photoperiod_hours + (daily_increment * day)
            minutes = int((hours % 1) * 60)
            full_hours = int(hours)

            schedule.append({
                'day': day,
                'photoperiod_hours': round(hours, 2),
                'lights_on_duration': f"{full_hours:02d}:{minutes:02d}",
                'change_from_previous': round(daily_increment, 2) if day > 0 else 0
            })

        return schedule

    @staticmethod
    def calculate_light_times(
        photoperiod_hours: float,
        preferred_lights_on: time = time(6, 0)
    ) -> dict:
        """Berechnet Licht-EIN und AUS Zeiten.

        `preferred_lights_on` wird aus dem Location-Model übernommen
        (Feld `lights_on`), falls gesetzt. Bei natürlichem Licht und
        `use_dynamic_sunrise=True` wird die berechnete Sonnenaufgangszeit
        aus dem SunCalculator (REQ-002) verwendet.
        Default bleibt 06:00 für Abwärtskompatibilität.
        """

        hours_on = int(photoperiod_hours)
        minutes_on = int((photoperiod_hours % 1) * 60)

        lights_on_dt = datetime.combine(datetime.today(), preferred_lights_on)
        lights_off_dt = lights_on_dt + timedelta(hours=hours_on, minutes=minutes_on)

        return {
            'lights_on': lights_on_dt.time(),
            'lights_off': lights_off_dt.time(),
            'duration': f"{hours_on}h {minutes_on}min"
        }
```

**5. Dauerkulturen-Zyklus-Engine:**
```python
class MaturityStage(str, Enum):
    JUVENILE = "juvenile"         # Kein Ertrag (z.B. Apfelbaum < 3 Jahre)
    PRODUCTIVE = "productive"     # Voller Ertrag
    DECLINING = "declining"       # Ertragsrückgang (Alter)

# Spec-Audit 2026-07-02 D1: verallgemeinert von PerennialCycleEngine auf zyklische UND
# begrenzt-zyklische (biennale) Lebenszyklen. `cycle_type` nicht mehr auf 'perennial' fixiert.
class CyclicLifecycleEngine(BaseModel):
    """Verwaltet wiederkehrende Phasenzyklen für Dauerkulturen UND den begrenzten
    Zwei-Jahres-Zyklus biennaler Arten (Jahr 1 vegetativ → Dormanz → Jahr 2
    Neuaustrieb → Schossen → Blüte → Samenreife → terminal). Bienniale sind monokarp:
    nach der Blüte/Samenreife im zweiten Jahr endet der Lebenszyklus (KEIN is_cycle_restart)."""

    plant_id: str
    cycle_type: Literal['perennial', 'biennial'] = 'perennial'
    current_season_number: int = Field(ge=1)
    planted_year: int
    first_bearing_year: Optional[int] = None  # Ab wann Ertrag erwartet
    expected_productive_years: Optional[int] = None
    # Spec-Audit 2026-07-02 D1: begrenzt-zyklische Semantik (Bienniale).
    max_seasons: Optional[int] = None       # None = unbegrenzt (perennial); 2 = biennial (terminal nach Saison 2)
    terminal_after_flowering: bool = False  # True bei biennial/monokarp: Blüte→Samen→terminal statt Neustart

    def get_maturity_stage(self, current_year: int) -> MaturityStage:
        """Bestimmt Reifegrad basierend auf Pflanzenalter"""
        plant_age = current_year - self.planted_year

        if self.first_bearing_year and plant_age < self.first_bearing_year:
            return MaturityStage.JUVENILE

        if self.expected_productive_years:
            productive_end = (self.first_bearing_year or 0) + self.expected_productive_years
            if plant_age > productive_end:
                return MaturityStage.DECLINING

        return MaturityStage.PRODUCTIVE

    def should_restart_cycle(
        self,
        current_phase: str,
        transition_rule: Optional[dict]
    ) -> tuple[bool, str]:
        """
        Prüft ob der saisonale Zyklus neu starten soll.
        Returns: (should_restart, reason)

        Spec-Audit 2026-07-02 D1/D6: Terminale Guard für begrenzt-zyklische und monokarpe
        Lebenszyklen. Bienniale (max_seasons=2) und monokarpe Arten
        (terminal_after_flowering=True) starten nach dem Blüh-/Samenzyklus NICHT neu,
        sondern gehen in eine terminale Seneszenz — auch wenn eine Transition-Regel
        fälschlich is_cycle_restart trüge.
        """
        # D1: Biennial/begrenzter Zyklus — nach der letzten erlaubten Saison kein Neustart.
        if self.max_seasons is not None and self.current_season_number >= self.max_seasons:
            return False, (
                f"Terminaler Lebenszyklus: letzte Saison {self.current_season_number} "
                f"von {self.max_seasons} erreicht (biennial/begrenzt) — kein Neustart, "
                f"Übergang in terminale Seneszenz"
            )
        # D6: Monokarp — nach Blüte/Samenreife terminal, kein Neustart.
        if self.terminal_after_flowering and current_phase in ('flowering', 'fruit_development', 'ripening'):
            return False, "Monokarpe Art: blüht einmal, terminale Seneszenz nach Samenreife"

        if transition_rule and transition_rule.get('is_cycle_restart'):
            return True, f"Saisonaler Neustart: Saison {self.current_season_number + 1}"
        return False, "Kein Zyklus-Neustart"

    def start_new_season(
        self,
        arango_db,
        season_year: int,
        chill_hours: int = 0
    ) -> dict:
        """
        Startet eine neue Saison: erstellt SeasonalCycle-Dokument,
        setzt Pflanze auf erste wiederkehrende Phase (typisch: dormancy oder bud_break).
        """
        new_season_number = self.current_season_number + 1
        maturity = self.get_maturity_stage(season_year)

        # Neuen SeasonalCycle anlegen
        cursor = arango_db.aql.execute("""
            LET plant = DOCUMENT(CONCAT('plant_instances/', @plant_id))
            LET season = FIRST(
                INSERT {
                    plant_instance_key: @plant_id,
                    season_year: @year,
                    season_number: @season_num,
                    started_at: DATE_ISO8601(DATE_NOW()),
                    maturity_stage: @maturity,
                    chill_hours_accumulated: @chill_hours
                } INTO seasonal_cycles
                RETURN NEW
            )
            INSERT { _from: plant._id, _to: season._id } INTO has_season
            RETURN season
        """, bind_vars={
            'plant_id': self.plant_id,
            'year': season_year,
            'season_num': new_season_number,
            'maturity': maturity.value,
            'chill_hours': chill_hours
        })

        return {
            'season_number': new_season_number,
            'season_year': season_year,
            'maturity_stage': maturity.value,
            'chill_hours': chill_hours
        }

    def get_season_comparison(self, arango_db) -> list[dict]:
        """Vergleicht Ertrag und Performance über alle Saisons"""
        cursor = arango_db.aql.execute("""
            FOR season IN seasonal_cycles
                FILTER season.plant_instance_key == @plant_id
                SORT season.season_number ASC
                RETURN {
                    season: season.season_number,
                    year: season.season_year,
                    maturity: season.maturity_stage,
                    yield_kg: season.yield_kg,
                    chill_hours: season.chill_hours_accumulated
                }
        """, bind_vars={'plant_id': self.plant_id})
        return list(cursor)


# Spec-Audit 2026-07-02 D1: Rückwärtskompatibler Alias — vor dem Audit hieß die Klasse
# PerennialCycleEngine (perennial-Sonderfall: max_seasons=None, terminal_after_flowering=False).
# Bestehende Referenzen bleiben gültig.
PerennialCycleEngine = CyclicLifecycleEngine
```

**Erweiterung des PhaseTransitionEngine für Dauerkulturen:**

Die bestehende Rückwärts-Transition-Sperre (`sequence_order`-Vergleich) wird für Dauerkulturen
erweitert: Wenn die `PhaseTransitionRule` das Flag `is_cycle_restart=true` hat, wird eine
Rückwärts-Transition erlaubt. Dies ist der einzige Fall, in dem `sequence_order` rückwärts
gehen darf — es handelt sich um den kontrollierten Saison-Neustart.

Pseudocode-Erweiterung:
```python
def validate_transition(self, plant_key: str, target_phase_key: str) -> list[str]:
    # ... bestehende Logik ...

    # Rückwärts-Check mit Dauerkulturen-Ausnahme
    if target_phase.sequence_order <= current_phase.sequence_order:
        transition_rule = self._find_transition_rule(current_phase.key, target_phase_key)
        if transition_rule and transition_rule.is_cycle_restart:
            warnings.append("Saisonaler Zyklus-Neustart")
        else:
            raise PhaseTransitionError("Rückwärts-Transition nicht erlaubt")
```

<!-- Quelle: ADR-003 / W-014 -->
**6. Saison-Aggregat-Engine (ADR-003):**

```python
from datetime import datetime
from celery import shared_task
from statistics import mean

class SensorAggregateEngine:
    """Berechnet saisonale Sensor-Aggregate für SeasonalCycle (ADR-003).

    Default-Aggregat-Set (Workshop-Frage 1):
      - temperature, humidity, vpd, soil_moisture: avg/min/max/p10/p90
      - dli: sum + avg_per_day (kumulativ statt Durchschnitt)
    """

    DEFAULT_QUANTILE_SENSORS = ("temperature", "humidity", "vpd", "soil_moisture")
    DEFAULT_CUMULATIVE_SENSORS = ("dli",)

    def compute(
        self,
        season: SeasonalCycle,
        sensor_data: dict[str, list[float]],
        config: Optional[dict] = None,
    ) -> dict:
        """Erzeugt sensor_aggregates-Dict für eine abgeschlossene Saison."""
        config = config or self._default_config()
        result = {}
        for sensor_type, values in sensor_data.items():
            if not values:
                continue
            if sensor_type in config.get("quantile_sensors", self.DEFAULT_QUANTILE_SENSORS):
                result[sensor_type] = self._aggregate_quantile(values)
            elif sensor_type in config.get("cumulative_sensors", self.DEFAULT_CUMULATIVE_SENSORS):
                result[sensor_type] = self._aggregate_cumulative(values, season)
        return result

    def _aggregate_quantile(self, values: list[float]) -> dict:
        sorted_v = sorted(values)
        n = len(sorted_v)
        return {
            "avg": mean(values),
            "min": sorted_v[0],
            "max": sorted_v[-1],
            "p10": sorted_v[int(n * 0.10)],
            "p90": sorted_v[int(n * 0.90)],
            "samples": n,
        }

    def _aggregate_cumulative(self, values: list[float], season: SeasonalCycle) -> dict:
        days = max(1, (season.ended_at - season.started_at).days) if season.ended_at else 1
        return {
            "sum": sum(values),
            "avg_per_day": sum(values) / days,
            "samples": len(values),
        }


@shared_task
def compute_seasonal_aggregates_task(season_key: str) -> None:
    """Celery-Task: Wird beim Setzen von SeasonalCycle.ended_at getriggert.

    Idempotent: Mehrfacher Aufruf erzeugt dasselbe Aggregat (deterministische
    Berechnung). Lazy-Update bei Sensor-Korrekturen (Workshop-Frage 4):
    Beim Lesezugriff vergleicht der Service `aggregate_computed_at` mit
    `last_modified_in_window` und triggert Re-Computation bei Drift.
    """
    season = season_repo.get(season_key)
    sensor_data = sensor_repo.fetch_for_season(season)  # Stufe 2 / Stufe 3
    aggregates = SensorAggregateEngine().compute(season, sensor_data, season.aggregate_config)
    season_repo.update(season_key, {
        "sensor_aggregates": aggregates,
        "aggregate_computed_at": datetime.utcnow(),
        "aggregate_source_retention_horizon": _detect_horizon(sensor_data),
    })
```

**Trigger:** Der Celery-Task wird automatisch ausgelöst, wenn `SeasonalCycle.ended_at` gesetzt wird (Saison endet, typisch: Übergang in Dormanz). Optional kann der Tenant-Admin den Task auch manuell für historische Saisons starten — solange Stufe-3-Tagesmittel noch verfügbar sind.

**Migration für bestehende Saisons:** Beim Deployment dieser Spec-Version läuft ein einmaliger Backfill-Task, der für alle abgeschlossenen `seasonal_cycles` ohne `aggregate_computed_at` die Aggregate aus den noch verfügbaren Stufe-2/3-Daten berechnet. Saisons, deren Daten bereits gelöscht wurden, behalten leere Aggregate (Datenverlust nicht reparierbar).
<!-- /Quelle: ADR-003 / W-014 -->

### Datenvalidierung:
```python
from typing import Literal, Optional, Tuple
from pydantic import BaseModel, Field, field_validator

class RequirementProfileDefinition(BaseModel):
    """Ressourcen-Anforderungen einer Phase

    Berichtigt (v2.38): Die Bereiche unten sind Richtwerte für neue Profile. Der Katalog prüft sie nicht und enthält
    gewollt Werte außerhalb (Schnittlauch in der Ruhe: 5/0 °C). Die Grenzen eigener Werte eines Gartens stehen in §3a.
    """

    light_ppfd_target: int = Field(ge=0, le=2000, description="μmol/m²/s")
    dli_target_mol: Optional[float] = Field(
        None, ge=0.0, le=80.0,
        description="Daily Light Integral mol/m²/Tag. Zimmerpflanzen Niedriglicht: 2–5, Mittellicht: 5–12, Hochlicht: 12–20, Nutzpflanzen: 12–45"
    )
    dli_min_mol: Optional[float] = Field(
        None, ge=0.0, le=40.0,
        description="Minimaler DLI — unter diesem Wert nimmt die Pflanze langfristig Schaden"
    )
    light_spectrum: Optional[dict[str, float]] = Field(
        None,
        description="Spektrum-Anteile (Summe ≈ 1.0). Keys: blue, green, red, far_red. Zimmerpflanzen: Breitband-Weiß empfohlen."
    )
    photoperiod_hours: float = Field(ge=0, le=24)
    temperature_day_c: float = Field(ge=10, le=40)
    temperature_night_c: float = Field(ge=5, le=35)
    humidity_day_percent: int = Field(ge=20, le=95)
    humidity_night_percent: int = Field(ge=30, le=95)
    vpd_target_kpa: Optional[float] = Field(ge=0.2, le=2.5, description="kPa; None = Phase ohne VPD-Ziel")

    @field_validator('temperature_night_c')
    @classmethod
    def validate_temp_range(cls, v, info):
        day_temp = info.data.get('temperature_day_c')
        if day_temp and v > day_temp:
            raise ValueError("Nachttemperatur muss niedriger als Tagestemperatur sein")
        return v

    @field_validator('photoperiod_hours')
    @classmethod
    def validate_photoperiod(cls, v):
        """
        Photoperioden unter 8h sind kein Fehler — sie werden verwendet für:
        - Kurztagbehandlung bei Chrysanthemen (8-10h)
        - Vernalisierungs-Lichtregime (6-8h)
        - Forcing-Dunkelperioden (Rhabarber, Chicorée)
        Nur als Warnung loggen, nicht als Validierungsfehler.
        """
        import warnings
        if v < 8 and v > 0:
            warnings.warn(
                f"Photoperiode {v}h ist ungewöhnlich kurz. Normal für "
                f"Kurztagbehandlung oder Vernalisierung, kritisch für "
                f"reguläres Wachstum.", stacklevel=2
            )
        return v

class NutrientProfileDefinition(BaseModel):
    """Nährstoff-Profil für eine Phase"""

    npk_ratio: Tuple[int, int, int] = Field(description="Nitrogen-Phosphor-Kalium Verhältnis")
    target_ec_ms: float = Field(ge=0.0, le=4.0, description="Elektrische Leitfähigkeit in mS/cm")
    target_ph: float = Field(ge=4.0, le=8.0)

    @field_validator('npk_ratio')
    @classmethod
    def validate_npk(cls, v):
        if all(x == 0 for x in v):
            return v  # Flushing-Phase erlaubt
        if any(x < 0 for x in v):
            raise ValueError("NPK-Werte können nicht negativ sein")
        return v

TransitionTriggerType = Literal['time_based', 'manual', 'event_based', 'conditional', 'gdd_based', 'photoperiod_based', 'vernalization_based']
# Spec-Audit 2026-07-02 B1/D2: Kanonisches Phasen-Vokabular. `germination` und `rooting`
# ergänzt, damit beide Lebenszyklus-Eintrittspunkte abgedeckt sind (Samen bzw. vegetative
# Vermehrung). Dies ist die EINZIGE maßgebliche Phasen-Wertliste; die frühere 7er-Prosa-Liste
# und die UI-NFR-016-Anzeige-Palette leiten sich hiervon ab. `harvest` ist KEINE Phase,
# sondern ein Ernte-Event (REQ-007); `drying`/`curing` sind Post-Harvest-Batch-Zustände (REQ-008).
# Spec-Audit 2026-07-02 D8: Vollständiges Phasen-Vokabular. Die frühere 17er-Liste war der
# Engine-KERN; die Seed-Daten (210 Arten) verwenden zusätzlich 36 archetyp-spezifische Phasen
# (v.a. Sukkulenten-Ruhe `winter_rest` 42×). Beide sind jetzt EINE maßgebliche Liste (= Schema-Enum,
# 53 Werte). Jede erweiterte Phase bildet für die State-Machine auf eine Kern-Phase ab — die
# Engine-Rolle (is_recurring/is_terminal/allows_harvest/is_cycle_restart) steht in der Mapping-Tabelle
# im Abschnitt "Lifecycle-Vollständigkeits-Audit D8–D13".
PhaseType = Literal[
    # ── Engine-Kern (17): Eintritt · Wachstum · Reproduktion · Ruhe · Zimmerpflanze ──
    'germination', 'rooting', 'seedling', 'vegetative', 'bolting', 'flowering',
    'ripening', 'dormancy', 'flushing', 'bud_break', 'fruit_development', 'senescence',
    'hardening_off', 'acclimatization', 'active_growth', 'maintenance', 'repotting_recovery',
    # ── Erweitert (36) — Reproduktions-/Blüte-Feinphasen (Zierpflanzen) ──
    'pre_bloom', 'bud_formation', 'budding', 'growth_bloom', 'flowering_fruit', 'fruiting',
    'autumn_growth_bloom', 'rest_after_bloom', 'bract_coloring', 'short_day_induction',
    # ── Erweitert — Sukkulenten-/CAM-Ruhe (winter_rest 42× real) ──
    'winter_rest', 'summer_rest', 'cool_rest', 'rest_phase', 'rest',
    'winter_dormancy', 'summer_dormancy', 'winter_hull_change',
    # ── Erweitert — Geophyten-Feinphasen (Knolle/Zwiebel/Korm) ──
    'sprouting', 'sprout_formation', 'corm_ripening', 'tuber_formation',
    'bulbil_establishment', 'dry_storage',
    # ── Erweitert — Etablierung/Reifegrad/Sonderkultur (Palme, Farn, Kindel-Monokarp) ──
    'establishment', 'pup_establishment', 'young_palm', 'shaft_growth', 'leaf_phase',
    'juvenile', 'climbing', 'mature', 'recovery', 'spring_growth', 'autumn_ripening',
]
# `harvest` ist bewusst KEINE Phase (Ernte = Event, REQ-007/B1). Der frühere Legacy-Altwert
# wurde per D13-Migration (Issue #306) aus allen Seed-Daten und Enums entfernt: feedende
# Ernte-Phasen → `ripening`, 0-0-0-Flush-Phasen → `flushing`; `harvest` bleibt nur als
# Aktivitäts-/Task-Kategorie (nicht als Phase) erhalten.
# germination: generative Keimung — Eintritt bei Samenvermehrung (seed_sowing/bulbil/tissue_culture, REQ-017 §D2)
# rooting: Einwurzelung vegetativer Vermehrung (Steckling/Ableger/Veredlung) — KANONISCH statt
#          der Synonyme 'Bewurzelung'/'Einwurzelung' bzw. 'seedling-für-Stecklinge' (REQ-017 §D2)
# bolting: Schossen — Streckung/Blütenstandsbildung im 2. Jahr biennaler Arten (Biennial-Template, §D1)
# hardening_off: Abhärtungsphase (Stress-Phase, s. Abschnitt "Stress-Phasen")
# acclimatization, active_growth, maintenance, repotting_recovery: Zimmerpflanzen-Phasen (REQ-020)

class SeasonalCycleDefinition(BaseModel):
    """Saisonaler Zyklus einer Dauerkultur"""

    plant_instance_key: str
    season_year: int = Field(ge=2000, le=2100)
    season_number: int = Field(ge=1)
    maturity_stage: Literal['juvenile', 'productive', 'declining']
    chill_hours_accumulated: int = Field(ge=0, default=0)
    yield_kg: Optional[float] = Field(None, ge=0)
    fruit_count: Optional[int] = Field(None, ge=0)

MaturityStage = Literal['juvenile', 'productive', 'declining']
```

**Standard-Phasen für Dauerkulturen (Perennial-Template):**

| Phase | `sequence_order` | `is_recurring` | `typical_duration_days` | `allows_harvest` | Beschreibung |
|---|---|---|---|---|---|
| `dormancy` | 0 | `true` | 90 (variabel) | `false` | Winterruhe, Kältestunden-Akkumulation |
| `bud_break` | 1 | `true` | 14 | `false` | Austrieb, Knospenöffnung |
| `vegetative` | 2 | `true` | 60 | `false` | Trieb- und Blattwachstum |
| `flowering` | 3 | `true` | 21 | `false` | Blüte, Bestäubung |
| `fruit_development` | 4 | `true` | 90 | `false` | Fruchtansatz und -wachstum |
| `ripening` | 5 | `true` | 30 | `true` | Fruchtreife, Ernte möglich |
| `senescence` | 6 | `true` | 30 | `false` | Blattfall, Einlagerung von Reservestoffen |

Transition `senescence → dormancy` hat `is_cycle_restart: true` und startet eine neue Saison. Kommt die Pflanze ohne diesen Wechsel in die Ruhe (z. B. durch das Wintersignal des Standorts), beginnt die neue Saison mit dem Verlassen der Ruhe (REQ-047 §3.5.1).

Für immergrüne Dauerkulturen (z.B. Zitrus) entfällt `senescence`; `dormancy` kann optional sein.

<!-- Spec-Audit 2026-07-02 D1: Biennial-Template -->
**Standard-Phasen für Bienniale (Biennial-Template):**

Bienniale (Karotte, Petersilie, Sellerie, Rote Bete, Fingerhut) durchlaufen einen **begrenzten
Zwei-Saison-Zyklus** und sind **monokarp**: Blüte und Samenreife erfolgen erst im zweiten Jahr,
danach stirbt die Pflanze. Der `CyclicLifecycleEngine` bildet dies mit `cycle_type='biennial'`,
`max_seasons=2`, `terminal_after_flowering=True` ab.

| Phase | `sequence_order` | `season` | `is_recurring` | `typical_duration_days` | `allows_harvest` | Beschreibung |
|---|---|---|---|---|---|---|
| `germination` | 0 | 1 | `false` | 14 | `false` | Keimung (Jahr 1) |
| `seedling` | 1 | 1 | `false` | 21 | `false` | Jungpflanze |
| `vegetative` | 2 | 1 | `false` | 90 (je Art abweichend) | `true` (Vorlage) | Blatt-/Speicherorgan-Aufbau. **Die Ernte im ersten Jahr fällt in diese Phase, beginnt aber nicht mit ihrem ersten Tag — siehe „Artabweichungen an der Bindung“ und Kultur-Hinweis unten** |
| `dormancy` | 3 | 1→2 | `false` | 90 (Vernalisation) | `false` | Überwinterung; **Kältestunden erfüllen `vernalization_required` (REQ-001)** — Voraussetzung fürs Schossen |
| `bud_break` | 4 | 2 | `false` | 14 | `false` | Neuaustrieb (Jahr 2) |
| `bolting` | 5 | 2 | `false` | 21 | `false` | Schossen (Streckungswachstum, Blütenstandsbildung) |
| `flowering` | 6 | 2 | `false` | 30 | `false` | Blüte, Bestäubung |
| `ripening` | 7 | 2 | `false` | 45 | `true` | Samenreife (**Ernte = Saatgut**) |
| `senescence` | 8 | 2 | `false` | 14 | `false` | **`is_terminal: true`, `allows_disposal: true`** — Pflanze stirbt (monokarp) |

- Transition `ripening → senescence` ist **terminal** (`is_cycle_restart: false`); `should_restart_cycle()`
  gibt für Bienniale nach `max_seasons=2` bzw. `terminal_after_flowering` **kein** Neustart zurück.
- Neu im Vokabular: **`bolting`** (Schossen) ist eine biennial-/schossgefährdete-Kultur-Phase; sie ist als
  optionaler Phasenwert zu führen (Anzeige-Katalog UI-NFR-016). Kann bei nicht-schossrelevanten Bienalen entfallen.

> **Kultur-Hinweis (Karotte & Co. — verknüpft `cultivation_cycle_type`, REQ-001 §D2/A2):** Wird ein
> Bienniale für das **Speicherorgan** (Wurzel, Knolle, Blatt) angebaut, endet die Kultur mit der Ernte in
> **Saison 1** (Phase `vegetative`) — die Pflanze wird als Einjährige geführt
> (`cultivation_cycle_type='annual'`, botanische `cycle_type='biennial'`), der Jahr-2-Blüh-/Samenpfad
> entfällt. Nur bei **Saatgutgewinnung** (oder Zierwert der Blüte) wird der volle Zwei-Jahres-Zyklus
> durchlaufen. Damit ist der frühere Widerspruch (Karotte `cycle_type='biennial'`, aber Phasen enden bei
> harvest; `vernalization_required=true` ohne gatende Phase) aufgelöst: die `dormancy`-Phase (seq 3) ist
> die vernalisationsgatende Phase, und `cultivation_cycle_type` entscheidet, ob Saison 2 überhaupt läuft.

<!-- #3402, Betreiberentscheidung 2026-12-29 -->
**Artabweichungen an der Bindung (#3402):**

Mehrere Arten teilen sich eine Vorlage. Wo eine Art andere Zeiten hat, trägt ihre **Bindung** (Kante
`has_phase_sequence` Art → Phasensequenz) die Abweichung im Feld `entry_overrides`: Phasenname →
`{duration_days?, allows_harvest?, harvest_from_day?}`.

- Alle Werte sind optional; ein fehlender Wert heißt „wie die Vorlage“. `duration_days` ist größer als 0.
- `harvest_from_day` (N ≥ 1): Die Ernte öffnet erst, wenn die Pflanze N Tage in der Phase steht. Gezählt wird wie die
  Tage in der Phase überall: Der Tag des Phasenbeginns ist Tag 0. Ohne Wert öffnet sie mit dem Phasenbeginn. Der Wert
  setzt eine Phase voraus, die für diese Art Ernte erlaubt; sonst wird er abgelehnt. Er liegt
  unter der wirksamen Dauer der Phase, weil sonst die nächste Phase fällig wäre, bevor die Ernte öffnet.
- Eine Phase, die die gebundene Sequenz nicht hat, wird abgelehnt. Eine Phase außerhalb des linearen Pfads (E6) lässt
  auch per Abweichung keine Ernte zu.
- Die **wirksame Phase** der Art = Vorlagen-Eintrag mit überlagerter Abweichung. Diese Regel hat genau einen Ort
  (`app/domain/engines/phase_entry_overrides.py`); Erntereife, Erntehinweis, Fortschritt, nächster Phasentermin,
  zeitbasierte Prüfung, Durchlauf-Zeitleiste und Aktivitätenplan lesen die wirksame Phase.
- Die Vorlage selbst bleibt unverändert, ebenso jede Art ohne Abweichung.
- Wird die Art an eine **andere** Sequenz gebunden, entfallen die Abweichungen: Sie gelten für die Einträge der alten.
- Die Abweichungen der Katalogarten stehen in `species.yaml` (`phase_entry_overrides`) und werden bei jedem Start auf
  die Bindung geschrieben — nur bei globalen Arten, nur solange die Art an der genannten Sequenz hängt, nie auf eine
  als `manual` markierte Bindung. Steht eine Katalogart dort nicht mehr, entfallen ihre
  Abweichungen beim nächsten Start. Es gibt keine Bearbeitung in der Oberfläche; die Schnittstelle zeigt sie nur an.
- Eine geänderte Dauer versetzt keine Pflanze in eine andere Phase. Fortschritt, nächster Phasentermin und Erntereife
  rechnen ab dem nächsten Lesen mit dem neuen Wert; ist die neue Dauer in der laufenden Phase schon verstrichen, fällt
  die nächste Phase entsprechend früher als fällig an.

Abweichungen gibt es für Radieschen, Rucola, Spinat, Knollenfenchel (Erntebeginn und Dauern), Speisezwiebel
(Dauern, Ernteerlaubnis in `vegetative` und Erntebeginn), Stangen- und Knollensellerie, Kopfkohl und Kohlrabi (Dauern und Erntebeginn) sowie Möhre und Rote Bete (nur Erntebeginn). Kopfsalat
und Koriander behalten die Vorlage.

**Erntebeginn der sieben Zweijährigen:** `vegetative` ist ihre einzige Erntephase des ersten Jahres. Die Vorlage
`biennial_first_year_harvest` erlaubt dort die Ernte; der Speisezwiebel an `biennial_vernalization` gibt sie erst die
Artabweichung (`allows_harvest: true`). Geerntet wird aber erst, wenn Rübe, Knolle, Zwiebel, Stiel oder Kopf ausgebildet sind.

| Art | Tage vor `vegetative` | `harvest_from_day` | Ernte ab Tag nach Aussaat | Ende der Phase |
|---|---|---|---|---|
| Kohlrabi | 14 + 21 | 14 | 49 | 84 |
| Rote Bete | 14 + 21 | 20 | 55 | 125 |
| Möhre | 14 + 21 | 35 | 70 | 125 |
| Kopfkohl | 7 + 35 | 63 | 105 | 147 |
| Speisezwiebel | 14 + 28 | 78 | 120 | 138 |
| Stangensellerie | 18 + 56 | 81 | 155 | 179 |
| Knollensellerie | 21 + 56 | 113 | 190 | 202 |

`dormancy` erlaubt bei diesen Arten bewusst keine Ernte: Die Pflege stellt dort auf Winterruhe um, und
sechs der Arten haben keine echte Ruhe (`dormancy_required: false`). Die Zwiebel hat eine; ihre 18 Tage Einzug des Laubs
gehören aber noch zu `vegetative`, und wer sie danach in `dormancy` setzt, überwintert sie (Lager oder Saatgut).

**Kein automatischer Wechsel:** Mit dem Ende einer Dauer ist die nächste Phase nur **fällig** (Fortschritt 100 %,
Phasentermin erreicht). Den Wechsel macht der Nutzer; die zeitbasierte Prüfung (`check_auto_transitions`) ist
implementiert, wird aber nicht gestartet. Daraus folgt:

- Alle Tage ab Aussaat gelten, wenn jede Phase an ihrem Termin gewechselt wird.
- Radieschen, Rucola, Spinat, Knollenfenchel werden erst erntereif, wenn der Nutzer die Pflanze in `ripening` setzt.
- Bei den sieben Zweijährigen öffnet die Ernte innerhalb der laufenden Phase ohne weiteres Zutun. Der Erntehinweis endet
  aber erst mit dem Phasenwechsel oder dem Entfernen der Pflanze.

**Erwarteter Erntebeginn einer Pflanze (#3433):**

Der Tag, an dem die Ernte voraussichtlich öffnet, wird an genau einem Ort berechnet
(`app/domain/engines/expected_harvest.py`) und vom Backend geliefert: `expected_harvest_date` und `is_harvest_open` in
`GET /api/v1/plant-instances/{key}/phases/current`. Die Oberfläche rechnet keinen eigenen Termin.

- **Regel:** Beginn der laufenden Phase + wirksame Dauern der Phasen bis zur nächsten Phase mit Ernteerlaubnis +
  `harvest_from_day` dieser Phase. Phasen außerhalb des linearen Pfads (E6) zählen nicht mit. Eine Pflanze ohne Phase
  beginnt am Pflanztag mit der ersten. Fehlt der Beginn der laufenden Phase, gilt der Pflanztag, wie im Gartenplan.
- Der Termin ist ein **Plantermin**: Er nimmt an, dass jede weitere Phase an ihrem Tag gewechselt wird, und stimmt mit dem
  geplanten Balken im Kalender überein. Überzieht eine Phase, bleibt er stehen. Liegt er in der Vergangenheit und ist
  `is_harvest_open` falsch, ist der Phasenwechsel fällig.
- `is_harvest_open` ist wahr, sobald die Pflanze in einer Phase steht, deren Ernte geöffnet hat.
- **Kein Termin** (`null`): als mehrjährig geführte Pflanze (jede Saison eine Ernte, nicht ein Datum), Pflanze außerhalb
  des linearen Pfads, entfernte Pflanze, Art ohne Ernte (`allows_harvest: false`) oder für den Mandanten nicht lesbare
  Art, keine Erntephase mehr voraus.
- **Art ohne Phasensequenz:** Pflanztag + Summe aller Wachstumsphasen, sofern eine davon Ernte erlaubt (wie bisher).
  Steht die Pflanze in einer Phase mit Ernteerlaubnis, ist die Ernte seit dem Beginn dieser Phase geöffnet. Eine Sequenz
  ohne Einträge zählt wie keine Sequenz.

Dieselbe Reihenfolge — erst die Phasensequenz mit den Artabweichungen, sonst die Wachstumsphasen — gilt für jeden Leser
der Phasen einer Art: Phasenbalken und Gießvorschau im Kalender (REQ-015), Phasentabelle der Sorte, Phasenvorlagen eines
Workflows, Phasenname im Tankplan und die Auswahl für die Spülaufgabe (REQ-004-A §4.5).

**Zielwerte der aktuellen Phase einer Pflanze (#3477):**

`requirement_profiles` und `nutrient_profiles` hängen an der Wachstumsphase (`growth_phases`) einer Art. Der
Phasenschlüssel einer Pflanze mit Phasensequenz nennt dagegen einen Eintrag der Sequenz, die sich viele Arten teilen.
Welche Wachstumsphase die Ziele liefert, entscheidet genau eine Regel
(`app/data_access/arango/species_phases.py`, `growth_phase_of`); Pflanzenseite und Beetplaner (REQ-053 §9.2a) nutzen sie:

- **Mit Phasensequenz:** die Wachstumsphase der Art mit demselben Phasennamen, wenn es genau eine gibt. Bei keiner oder
  mehreren gibt es keinen Wert; es wird nicht geraten.
- **Ohne Phasensequenz:** die Wachstumsphase, die der Schlüssel nennt, wenn sie zu einem Lebenszyklus der Art gehört.
  Nach einem Wechsel der Art kann der Schlüssel noch eine Phase der früheren Art nennen; dann gibt es keinen Wert.
- **Nicht lesbare Art:** Darf der Mandant die Art der Pflanze nicht lesen, gibt es keinen Wert.
- **Mehrere Profile an einer Phase:** Es gilt das mit dem kleinsten Schlüssel.
- Nennt ein Schlüssel einen Sequenz-Eintrag, gilt er nie zugleich als Schlüssel einer Wachstumsphase, auch wenn es dort
  denselben Schlüssel gibt.
- Eine Art, die der Mandant nicht lesen darf, liefert einer Pflanze mit Phasensequenz keine Ziele.

`GET /api/v1/plant-instances/{key}/phases/current/targets` liefert beide Profile; ein leeres Profil (`null`) heißt, dass
der Katalog keinen Wert hat. Klima- und Lichtziele tragen die eigenen Werte des Gartens (§3a). Die Pflanzenseite sagt das und bietet dort nicht an, Standardwerte zu erzeugen: Die Profile
gehören dem Katalog, nicht der Pflanze.

<!-- Spec-Audit 2026-07-02 D4: Maturity-gated Phasenverzweigung (Juvenil-Skip) -->
**Reifegrad-abhängige Phasenverzweigung (Juvenil-Skip):**

Die Standard-`next_phase`-Kante ist einwertig — dadurch konnte der in **Szenario 5** (juveniler
Apfelbaum) geforderte Skip der reproduktiven Phasen bisher nicht strukturell abgebildet werden. Auflösung:
`next_phase` wird **mehrwertig** zugelassen und über `required_conditions` der zugehörigen
`phase_transition_rules` disambiguiert. Die Engine wählt aus den ausgehenden `next_phase`-Kanten die
erste, deren `required_conditions` erfüllt sind (deterministische Reihenfolge nach
`phase_transition_rules.priority`, höchste zuerst; die bedingungslose Default-Kante zuletzt).

Beispiel Dauerkultur-Phase `vegetative` mit zwei ausgehenden Kanten:

| Ziel-Phase | `trigger_type` | `required_conditions` | Bedeutung |
|---|---|---|---|
| `senescence` | `conditional` | `{"maturity_stage": "juvenile"}` | Juvenil: reproduktive Phasen (`flowering`/`fruit_development`/`ripening`) überspringen |
| `flowering` | `time_based`/`gdd_based` | – (Default) | Produktiv/declining: regulärer Blühpfad |

- Der Reifegrad kommt aus `CyclicLifecycleEngine.get_maturity_stage()`; `juvenile` (Pflanzenalter <
  `first_bearing_year`) ⇒ Skip-Kante, sonst Default-Kante. Der bisher nur im Test unterstellte Skip ist
  damit als maschinenlesbare Regel spezifiziert.
- Die Rückwärts-Sperre bleibt unberührt: `senescence` hat höheres `sequence_order` als `vegetative`; der
  anschließende `senescence → dormancy`-Neustart ist wie gehabt über `is_cycle_restart` gedeckt.
- Erweiterung des `phase_transition_rules`-Modells: neues optionales Feld
  `priority: int = 0` (höhere Zahl = früher geprüft) zur deterministischen Auswahl bei mehreren
  ausgehenden Kanten.

<!-- Spec-Audit 2026-07-02 D3: Post-Harvest-Handoff (Lifecycle → REQ-008-Batch) -->
**Post-Harvest-Handoff (Lifecycle → REQ-008):**

Trocknung/Curing/Lagerung sind bewusst **keine** `growth_phases`, sondern Post-Harvest-Zustände am
`batch` (REQ-008). Damit der Lebenszyklus dennoch lückenlos („kontinuierlich") ist, definiert dieser
Abschnitt den expliziten Übergabepunkt statt einer stillen Trennung:

- Erreicht eine Phase mit `allows_harvest: true` das Ernte-Event (REQ-007), erzeugt die Ernte einen
  `batch` (REQ-008); die Post-Harvest-Verantwortung für das geerntete Material (drying → curing → aging
  → storage) geht auf REQ-008 über. **Das Ernte-Event ist die Brücke, nicht eine Phase.**
- Was mit der **Pflanze** danach geschieht, hängt vom Archetyp ab:
  - **annuell / biennial / monokarp:** Transition auf `senescence` (`is_terminal: true`,
    `allows_disposal: true`) — Lebenszyklus endet.
  - **perennial (polykarp):** `ripening → senescence → dormancy` mit `is_cycle_restart: true` — die
    Pflanze lebt weiter; nur das geerntete Material wandert in den Post-Harvest-Batch.
  - **kontinuierliche Ernte** (cut & come again — Salat/Kräuter, REQ-007 `harvest_pattern='continuous'`):
    die Pflanze verbleibt in `vegetative`/`ripening`; jede Teil-Ernte erzeugt einen eigenen Batch **ohne**
    Phasenwechsel.
- Cross-Ref: die Phase-Filter-Chips `drying`/`curing` (Listenansicht, DoD) sind Anzeige-Aliasse für den
  Batch-Zustand, keine `growth_phase` (siehe B1).

<!-- Spec-Audit 2026-07-02 D7: Bulb-Geophyt-Zyklus an seasonal_cycles/dormancy angebunden -->
**Knollen-/Zwiebelgeophyten-Zyklus (Bulb-Geophyten):**

Für `growth_habit='bulb_geophyte'` (Dahlie, Gladiole, Tulpe) war der Jahreszyklus
dig → dry → store → pre-sprout bisher nur in `OverwinteringProfile.tuber_status` (REQ-022) geführt und
von `GrowthPhase`/`seasonal_cycles` entkoppelt. Anbindung:

- Die **Lager-/Ruheperiode** (`tuber_status='stored'`) entspricht der `dormancy`-GrowthPhase des
  jeweiligen `seasonal_cycles`-Eintrags. `dig_store` (REQ-022 Winter-Pfad B, D5) ist die **verlagerte**
  Ausprägung dieser `dormancy` — kein separater, konkurrierender Zyklus.
- `pre_sprouting`/Vortreiben (REQ-022 `tuber_status`) entspricht dem `bud_break` der Folgesaison; die Transition
  `dormancy (= Lager) → bud_break (= Austrieb)` trägt `is_cycle_restart: true` (perennierender Geophyt).
- Damit ist der D7-Bruch geschlossen: die `tuber_status`-Übergänge (REQ-022) und die Saison-Phasen
  (REQ-003) beschreiben denselben Zyklus auf zwei Ebenen und müssen konsistent sein (analog D5-Invariante).

<!-- Spec-Audit 2026-07-02 D8-D13: Lifecycle-Vollständigkeits-Audit (Abgleich kanonisches Phasen-Vokabular ↔ Seed-Daten, 210 Arten). Quelle: spec/analysis/lifecycle-flow-completeness-audit.md -->
## 3a. Eigene Klima- und Lichtziele eines Gartens (#3460)

Ein Garten kann Klima- und Lichtziele einer Phase für sich ändern. Der Katalog und andere Gärten bleiben unverändert.

**Geltung.** Ein eigener Wert gilt für Garten + Art + Phase, für alle Pflanzen dieser Art in dieser Phase, mit und ohne
Phasensequenz. Die Phase wird über ihren **Namen** bestimmt. Eine andere Art mit derselben Sequenz ist nicht betroffen.
Werte je Standort, Durchlauf oder einzelner Pflanze gibt es nicht.

**Speicherung.** Collection `garden_phase_targets`: ein Datensatz je (`tenant_key`, `species_key`, `phase_name`),
eindeutig indiziert, nur mit den gesetzten Feldern und ohne Bezug auf ein Konto. Wird der letzte Wert zurückgesetzt,
verschwindet der Datensatz. Was nicht gesetzt ist, folgt dem Katalog, auch einer späteren Korrektur.

| Feld | Einheit | Grenzen | Weit vom Katalog (Hinweis) |
|---|---|---|---|
| `light_ppfd_target` | µmol/m²/s | 0–2000 | über 125 % oder unter 50 % |
| `photoperiod_hours` | h | 0–24 | ab 2 h |
| `temperature_day_c`, `temperature_night_c` | °C | −10 bis 45 | ab 5 °C |
| `humidity_day_percent`, `humidity_night_percent` | % | 0–100 | ab 15 Punkte |
| `vpd_target_kpa` oder `no_vpd_target` | kPa | 0–5 | ab 0,4 kPa |
| `co2_ppm` | ppm | 0–2000 | über 125 % oder unter 50 % |

Die Schwellen der letzten Spalte sind bei der Planung gesetzt und nicht belegt.

**Welcher Wert gilt.** Genau eine Stelle entscheidet (`app/domain/engines/phase_target_resolver.py`). Leser sind die
Pflanzenseite, die Beleuchtungshinweise im Beetplaner (REQ-053 §9.2a), der Gießvorschlag und die Steuerprofile (REQ-018
§2). Nur die Katalogpflege liest den bloßen Katalogwert.

1. Je Feld gewinnt der eigene Wert, sonst gilt der Katalog. Jede Antwort nennt den geltenden Wert, den Katalogwert und
   die Herkunft: `garden`, `catalogue`, `climate` (Regel 3) oder `none`.
2. Ein eigenes VPD-Ziel gilt immer, auch wenn es Temperatur und Luftfeuchte widerspricht. „Kein VPD-Ziel“ ist ein eigener
   Wert, nicht dasselbe wie „nicht gesetzt“.
3. Hat der Garten nur Temperatur oder Luftfeuchte am Tag gesetzt, gilt der **niedrigere** Wert aus Katalogziel und dem
   VPD, der sich aus dem Klima ergibt: Zu trockene Luft schadet mehr als zu feuchte. Nennt der Katalog kein VPD-Ziel, wird
   nichts berechnet.
4. Eine eigene Beleuchtungsdauer gilt als belegt (`photoperiod_source = sourced`).
5. Ohne eigene Werte gilt der Katalog, wie er ist, und ohne Hinweise.

**Hinweise (`notes`)** lehnen nichts ab: `far_from_catalogue` (weit vom Katalog), `vpd_mismatch` (das VPD-Ziel weicht um
mehr als 0,2 kPa vom berechneten ab; mit der Luftfeuchte, die zum Ziel passt) und `night_not_cooler` (eine spätere
Katalogänderung oder zwei gleichzeitige Änderungen haben das Paar ungültig gemacht).

**Abgelehnt (422)** werden Werte außerhalb der Grenzen und eine Änderung der Temperatur, nach der die Nacht nicht kühler
wäre als der Tag. Geprüft wird das geltende Paar aus eigenem und Katalogwert (`NIGHT_NOT_COOLER`; `value` ist die Nacht,
`reference_value` der Tag).

**Phase nicht mehr vorhanden.** Eigene Werte einer Phase, die die Art nicht mehr hat, wirken nicht, auch nicht für eine
Pflanze, die noch in dieser Phase steht (die Art hat eine andere Phasensequenz bekommen). Sie bleiben abrufbar
(`phase_exists: false`), stehen auf der Artseite und lassen sich nur entfernen.

**Art nicht mehr lesbar** (Freigabe entzogen, Art gelöscht). Eigene Werte wirken nicht. Der Garten kann sie nur noch
zurücksetzen, und zwar über die API, weil die Seite der Art nicht erreichbar ist; ohne eigenen Datensatz bleibt es bei 404.

**Ungültiger gespeicherter Wert** (außerhalb der Grenzen, zwei Aussagen zum VPD). Auf der Pflanzenseite, beim Lesen und
beim Ändern der eigenen Ziele zählt er als nicht gesetzt, damit ein Mitglied ihn neu setzen kann. Die nächste Änderung
der Phase, gleich an welchem Feld, setzt ihn zurück; gültige Werte bleiben. Fällt dabei eine Temperatur auf den
Katalogwert zurück und wäre die Nacht dann nicht kühler als der Tag, wird die Änderung mit `NIGHT_NOT_COOLER` abgelehnt,
bis das Paar stimmt. Das Katalogvolumen der Gießempfehlung hängt von keinem eigenen Wert ab, ein ungültiger erhöht es
also nicht. Bis zur Änderung nennt ein Steuerprofil das Problem `targets_unreadable` (REQ-018 §2).

**Schnittstelle** (unter `/api/v1/t/{tenant_slug}`): `GET /species/{key}/phase-targets` listet die Phasen mit eigenen
Werten; `GET` und `PATCH /species/{key}/phase-targets/phase?phase_name=…` lesen und ändern eine Phase, `null` setzt
zurück. `GET /plant-instances/{key}/phases/current/targets` nennt dasselbe unter `climate`.

**Oberfläche.** Die Pflanzenseite zeigt alle Ziele mit Herkunft auf jeder Erfahrungsstufe. Der Dialog nennt vor dem
Speichern Art, Phase und Geltung. PPFD, VPD und CO2 stehen darin ab der Stufe `expert`, darunter hinter „Alle Felder
anzeigen“; ein schon gesetzter Wert steht dort immer.

**Lebensdauer.** Eigene Werte stehen im Mandanten-Export und sind nach dem Import wieder da (REQ-056 §8), außer für die
Art eines anderen Gartens, auf die sonst nichts im Garten verweist: Die Werte hätten dort keine Wirkung. Verweist etwa eine
Pflanze auf sie, reisen die Werte mit, und die Art wird im Ziel über ihren Namen gefunden (REQ-056 §8.4). Sie werden mit
dem Mandanten oder mit einer eigenen Art gelöscht.

---

## Lifecycle-Vollständigkeits-Audit (D8–D13)

Die 17 Engine-Kern-Phasen bilden die gängigen Archetypen ab (annuell, biennial, perennial,
Zimmerpflanze, Autoflower, Geophyt). Die Seed-Daten verwenden zusätzlich **36 archetyp-spezifische
Phasen** — v.a. für Sukkulenten/CAM, Kindel-Monokarpe, Photoperioden-Zierpflanzen, Palmen, Farne und
feingranulare Geophyten. Diese waren zuvor nicht im Vokabular geführt und ihre Abläufe nicht getemplatet.
D8 schließt den Vokabular-Bruch (Reconciliation), D9–D13 ergänzen die fehlenden Flow-Templates.

### D8 — Erweitertes Phasen-Vokabular: Engine-Rollen-Mapping

Jede erweiterte Phase bildet für die State-Machine auf eine **Kern-Phase** ab (gleiche Transition-/
Ressourcen-Semantik). Die Spalten `is_recurring`/`is_terminal`/`allows_harvest` sind die Default-Engine-
Rolle; datensatzspezifische Overrides bleiben zulässig.

| Erweiterte Phase | Engine-Rolle (Kern) | recurring | terminal | harvest | Archetyp / Template |
|---|---|---|---|---|---|
| `pre_bloom`, `bud_formation`, `budding` | `flowering` (Vorstufe) | – | – | – | Zierpflanze |
| `growth_bloom`, `autumn_growth_bloom` | `active_growth`+`flowering` | ✓ | – | – | Zimmerpflanze/Staude (D11) |
| `flowering_fruit` | `flowering`+`fruit_development` | – | – | – | Nutzpflanze |
| `fruiting` | `fruit_development` | – | – | – | Nutzpflanze |
| `rest_after_bloom` | `dormancy` | ✓ | – | – | Zierpflanze/Geophyt |
| `short_day_induction`, `bract_coloring` | `flowering` (photoperiodisch) | ✓ | – | – | Photoperioden-Zier (D11) |
| `winter_rest`, `cool_rest`, `rest_phase`, `rest`, `winter_dormancy` | `dormancy` (kühl-trocken) | ✓ | – | – | **CAM/Sukkulente (D9)** |
| `summer_rest`, `summer_dormancy` | `dormancy` (Sommerruhe) | ✓ | – | – | Mediterran/CAM (D9) |
| `winter_hull_change` | `dormancy` (Blattpaar-Erneuerung) | ✓ | – | – | Lithops/Mesemb (D9) |
| `sprouting`, `sprout_formation` | `bud_break` | ✓ | – | – | Geophyt (D12) |
| `corm_ripening` | `senescence` (Korm-Ausreife) | ✓ | – | – | Geophyt (D12) |
| `tuber_formation` | `fruit_development` (Speicherorgan) | ✓ | – | – | Geophyt (D12) |
| `bulbil_establishment` | `seedling`/`rooting` | – | – | – | Geophyt (Brutzwiebel, D12) |
| `dry_storage` | `dormancy` (Lager, = D7) | ✓ | – | – | Geophyt (D12) |
| `establishment` | `seedling`/`rooting` | – | – | – | Etablierung nach Pflanzung |
| `pup_establishment` | `seedling` (Kindel) | – | – | – | **Kindel-Monokarp (D10)** |
| `young_palm`, `shaft_growth` | `vegetative` | ✓ | – | – | **Palme (D12)** |
| `leaf_phase` | `active_growth` | ✓ | – | – | **Farn (D12)** |
| `juvenile` | `vegetative` (maturity=juvenile) | – | – | – | Reifegrad (D4) |
| `climbing` | `vegetative` | ✓ | – | – | Kletterpflanze |
| `mature` | `vegetative` (productive) | ✓ | – | – | Reifegrad |
| `recovery` | `repotting_recovery`/`hardening_off` | – | – | – | Stress-Phase |
| `spring_growth` | `active_growth`/`bud_break` | ✓ | – | – | Frühjahrsaustrieb |
| `autumn_ripening` | `ripening` | ✓ | – | ✓ | Herbstreife |
| `harvest` (Legacy) | `ripening` + Ernte-Event | – | – | ✓ | **D13-Migration** |

### D9 — CAM-/Sukkulenten-(Doppel-)Ruhe-Template

Kakteen, Sukkulenten und CAM-Pflanzen haben eine **kühl-trockene Ruhephase**, die biologisch von der
perennial-`dormancy` (winterhart, Freiland) verschieden ist (temperaturinduziert, ~8–12 °C, nahezu kein
Wasser; steuert Blühinduktion vieler Kakteen). Manche mediterrane/summergrün-invertierte Arten haben
zusätzlich eine **Sommerruhe**.

| Phase | `sequence_order` | `is_recurring` | Dauer (T) | `allows_harvest` | Beschreibung |
|---|---|---|---|---|---|
| `active_growth` | 0 | `true` | 210 (Mär–Okt) | `false` | Vegetationsperiode, reguläres Gießen/Düngen |
| `flowering` | 1 | `true` | 21 (opt.) | `false` | Blüte (falls art-typisch; sonst entfällt) |
| `winter_rest` | 2 | `true` | 120 (Nov–Feb) | `false` | Kühl-trockene Ruhe, ~8–12 °C, kein Dünger, minimal Wasser |

- Transition `winter_rest → active_growth` trägt `is_cycle_restart: true` (perennierend). Für **Sommerruher**
  (z.B. mediterrane Zwiebeln, manche Mesembs) `summer_rest` statt/zusätzlich zu `winter_rest`.
- `winter_hull_change` (Lithops) ist eine **Ausprägung von `winter_rest`**: während der Ruhe wird das alte
  Blattpaar resorbiert und ein neues gebildet — kein separater Zyklus, sondern Annotation der Ruhephase.

### D10 — Kindel-Monokarpie-Template (Agave, Bromelie, manche Sukkulenten)

Diese Arten wachsen **jahrelang rein vegetativ**, blühen **einmal terminal** und sterben danach
(monokarp) — führen den Klon aber über **Kindel (`pups`)** fort. Modellierung:

| Phase | `sequence_order` | `is_terminal` | Beschreibung |
|---|---|---|---|
| `pup_establishment` | 0 | `false` | Etablierung des Kindels (neue `plant_instance`) |
| `juvenile` | 1 | `false` | Jahre-/dekadenlanges vegetatives Wachstum (kein Blühen) |
| `mature` | 2 | `false` | Blühreif |
| `flowering` | 3 | `false` | Einmalige terminale Blüte (Bromelie: über `bract_coloring`) |
| `senescence` | 4 | **`true`** | Mutterrosette stirbt (`terminal_after_flowering: true`) |

- **Kern-Unterschied zu D6 (generische Monokarpie):** Der Zyklus setzt sich **nicht** über `is_cycle_restart`
  auf derselben Instanz fort, sondern über **neue klonale `plant_instances`** (die Kindel). Die
  Mutter-Instanz ist terminal (`terminal_after_flowering: true`, `max_seasons` n/a); die Kindel werden als
  eigene Pflanzen mit `descended_from`-Kante (REQ-017 Lineage) und Eintritt bei `pup_establishment` geführt.
- Damit ist die scheinbare Kontinuität sauber abgebildet, ohne die Rückwärts-Sperre zu verletzen.

### D11 — Photoperiodische Zier-Induktion (Weihnachtsstern, Kalanchoe)

Kurztagpflanzen mit **induzierter Zierblüte/-hochblattfärbung**. Der Ablauf ist perennierend (die Pflanze
wird über Jahre gehalten und jährlich neu induziert):

| Phase | `sequence_order` | `is_recurring` | Trigger | Beschreibung |
|---|---|---|---|---|
| `active_growth` | 0 | `true` | – | Vegetatives Wachstum, Langtag/neutral |
| `short_day_induction` | 1 | `true` | `event_based` (Photoperiode ≤ ~10 h, 6–8 Wochen) | Blühinduktion durch Kurztag (kritische Dunkelperiode) |
| `bract_coloring` | 2 | `true` | `time_based` | Hochblatt-/Blütenfärbung (die „Blüte" im Zierwert) |
| `rest_after_bloom` | 3 | `true` | – | Rückschnitt-/Ruhephase; danach `is_cycle_restart: true` |

- `short_day_induction` nutzt die bestehende `photoperiod_hours`-Validierung (Werte < 8 h sind hier **kein**
  Fehler, nur Warnung — bereits in `RequirementProfileDefinition.validate_photoperiod` vorgesehen).

### D12 — Palme, Farn & feingranulare Geophyten

- **Palme (immergrün, kein Blühen in Kultur):** `establishment`/`young_palm` (0, Etablierung) →
  `shaft_growth` (1, Stammbildung) → `active_growth` (2, `is_recurring: true`). Kein `flowering`/`senescence`
  im Innenraum-Zyklus; `dormancy` optional (kühle Überwinterung).
- **Farn (sporenvermehrt, kein Blühen):** `rooting`/`establishment` (0) → `leaf_phase` (1, Wedelaustrieb,
  `is_recurring: true`) → `rest`/`dormancy` (2, `is_recurring: true`) ↻. Vermehrung über Sporen (REQ-017),
  nicht über die reproduktiven Phasen.
- **Feingranulare Geophyten (Dahlie, Gladiole, Krokus):** `sprouting`/`sprout_formation` (= `bud_break`) →
  `vegetative` → `flowering` → `tuber_formation`/`corm_ripening` (Speicherorgan-Aufbau/-Ausreife) →
  `dry_storage`/`dormancy` (= D7-Lager) ↻. `bulbil_establishment` bildet den Brutzwiebel-Einstieg (analog
  `pup_establishment`, eigene Instanz). Die D7-Anbindung (`tuber_status` ↔ `dormancy`) gilt unverändert.

### D13 — `harvest`-Legacy & Schema-Synchronisation

- **`harvest` ist keine Phase** (B1: Ernte ist ein Event, REQ-007). Der frühere Alt-Daten-Wert wurde per
  Migration (Issue #306) vollständig entfernt und **NPK-abhängig** abgebildet: **feedende** Ernte-Phasen →
  `ripening` (`allows_harvest: true`), **0-0-0-Flush**-Phasen (Nährpläne) → `flushing`. Wo eine eigene
  `harvest`-Phase zwischen `ripening` und `senescence` stand (z.B. Obstgehölze, `phase_sequences`), wurde sie
  entfernt und `ripening` das `allows_harvest`-Flag übertragen. `harvest` ist aus allen Phasen-Enums (`_defs`
  → `plant_info`/`lifecycles`/`fertilizers` via `$ref`, plus die reduzierten `activities`/`workflows`-Enums)
  entfernt; als **Aktivitäts-/Task-Kategorie** (Ernte-Task) bleibt `harvest` unverändert gültig.
- **Schema-Sync:** Das kanonische `PhaseType` (53 Werte) und der Seed-Schema-Enum `phase_entry.name`
  (`_defs`/`plant_info`/`lifecycles`/`fertilizers`, ebenfalls 53) sind ab dieser Version deckungsgleich. Die
  reduzierten Enums in `activities.schema.yaml`/`workflows.schema.yaml` (Task-Templates) bleiben bewusst auf
  der Kern-Teilmenge. `seed-data-validator` Phase 0.2 wacht über künftige Drift.

<!-- Spec-Audit 2026-07-19 #611 WS1 (Audit #576/#586 → Umsetzung #616): attributgetriebener Sequenz-Resolver als First-Class-Spezifikation. -->
### D14 — Attributgetriebener Sequenz-Resolver (Seed-Zeit-Bindung)

D9–D12 definieren die **Templates**; D14 spezifiziert die **Zuordnungsmechanik**, die einer geseedeten Art
zur Seed-Zeit *ohne* handkuratierten `phase_sequence:`-Eintrag ihre biologisch passende Sequenz zuweist.
Vor #616 fielen alle ~169 Indoor-Arten unterschiedslos auf den **Blankett-Link** `indoor_default` (annuell,
`is_repeating: false`, cannabis-`flushing`) — die reichhaltigen Steuer-Attribute waren erfasst, aber für die
Sequenz-Wahl **ungenutzt** (Audit #586). Der Resolver behebt das: `indoor_default` ist ab hier ausschließlich
**Last-Resort-Fallback** für annuelle/biennale/unbestimmte Arten, kein Standard-Ziel für Perennials.

**Verbindliche Präzedenz** (stärkstes biologisches Signal gewinnt; realisiert als geordnete
Entscheidungsregel `resolve_phase_sequence_name`, geteilt von Seed **und** Rebind-Migration v0027, damit
keine Drift entsteht):

```
flowering_strategy → photosynthesis_type → photoperiod_type → growth_habit → cycle_type
```

| # | Bedingung (in dieser Reihenfolge geprüft) | Ziel-Sequenz | Template |
|---|---|---|---|
| 0 | `scientific_name` ist runner-/ausläufer-vermehrt (z.B. _Fragaria x ananassa_) | `perennial_runner` | E4 |
| 1 | `photoperiod_type = short_day` **und** `cycle_type = perennial` | `photoperiodic_ornamental` | D11 |
| 2 | `flowering_strategy = monocarpic` **und** `cycle_type = perennial` **und** `growth_habit = epiphyte` | `clonal_monocarp` | D10 |
| 3 | `photosynthesis_type = cam` **und** Gattung ∈ {Lithops} | `cam_double_rest` | D9b |
| 3 | `photosynthesis_type = cam` (sonst) | `cam_succulent_rest` | D9a |
| 4 | `growth_habit = fern` | `fern_spore` | D12 |
| 4 | `growth_habit = bulb_geophyte` | `geophyte_fine` | D12 |
| 4 | Gattung ∈ {Chamaedorea, Dypsis, Howea, Livistona} (Palmen; `growth_habit = tree`) | `palm_evergreen` | D12 |
| 5 | `cycle_type = perennial` (jede verbleibende Staude) | `evergreen_foliage_perennial` | Audit-Fund |
| 6 | `cycle_type ∈ {annual, biennial}` — ein **bekannt** determinierter Zyklus | **`indoor_default`** (Last-Resort) | — |
| 7 | sonst (**unauflösbar**: `cycle_type` null oder unbekannt) | `evergreen_foliage_perennial` | Sicherheitsregel |

**Regel 6/7 — die Fallback-Aufspaltung (Issue #949):** Bis dahin fasste eine einzige Regel „annuell /
biennial / **unbekannt**" zusammen und schickte alle drei auf `indoor_default`. Das war der Kern des
Defekts: ein null-`cycle_type` bedeutet „diese Art hat **gar keine** LifecycleConfig", also *keine
Antwort* — und wurde als die stärkstmögliche Antwort ausgewertet, nämlich ein 126-Tage-Zyklus mit
terminaler, ernte-erlaubender Schlussphase. Eine _Yucca gigantea_ (immergrün, perennierend, polykarp)
war dadurch 126 Tage nach dem Pflanzen als erntereif **und lebenszyklus-beendet** eingeplant.

Regel 7 ist eine **Sicherheits-, keine botanische Regel**. Die beiden Irrtümer kosten nicht gleich viel:
eine echte Annuelle auf einem perennierenden Zyklus verliert nur einen Ernte-Hinweis, den ein Nutzer
weiterhin von Hand auslösen kann; eine Perennierende auf einem annuellen Zyklus bekommt eine Ernte **und
ein Lebensende** erfunden, die niemand vorgesehen hat. Der Zweifelsfall fällt deshalb auf den
wiederholenden, nicht-terminalen, ernte-freien Zyklus. Analog verliert `LifecycleCreate.cycle_type` seinen
`annual`-Default und wird **Pflichtfeld**: eine ausdrückliche `422` schlägt eine stillschweigend geratene
Angabe, gerade weil der Resolver genau auf diesem Feld aufsetzt.

**Resolver-Inputs und ihre Null-Semantik** (die zweite Hälfte von #949: das Verhalten war aus keinem Schema
ablesbar). Jeder Input wird aus einer anderen Quelle gelesen, und ein fehlender Wert *deaktiviert* jeweils
eine bestimmte Regel — er ist nie ein Standardwert:

| Input | Quelle | Wenn null |
|---|---|---|
| `scientific_name` | `Species.scientific_name` | Gattungs-Tests (Palme, Lithops) und die Runner-Whitelist greifen nie |
| `cycle_type` | **effektiver** Zyklus: `cultivation_cycle_type` vor `cycle_type` über `resolve_effective_cycle`; null, wenn die Art gar keine LifecycleConfig hat | Art gilt als **unauflösbar** → Regel 7 |
| `flowering_strategy` | `LifecycleConfig.flowering_strategy` | Regel 2 greift nicht; eine Monokarpe wird wie eine Polykarpe behandelt |
| `photosynthesis_type` | `Species.photosynthesis_type` | Regel 3 greift nicht; eine CAM-Sukkulente fällt auf ihr zyklustyp-basiertes Ziel durch |
| `photoperiod_type` | `LifecycleConfig.photoperiod_type` | Regel 1 greift nicht |
| `growth_habit` | `Species.growth_habit` | Farn-/Geophyten-Tests aus Regel 4 greifen nicht (der Palmen-Test hängt an der Gattung, nicht am Habitus) |

Innerhalb von `plant_category: indoor_houseplant` ist `photosynthesis_type` damit ein **tragender**
Diskriminator: `c3` → Blattschmuck-Perennial, `cam` → Sukkulenten-Ruhe, null → keine Regel greift. Vor #949
kippte dieses eine leere Feld einen Baum in eine 126-Tage-Erntekultur.

**Begründete Sonderfälle:**

- **Kurztag nur für Perennials** (Regel 1): Die annuelle Kurztag-Nutzpflanze _Cannabis sativa_ behält ihren
  ernte-terminierten `indoor_default`-Fluss und wird **nicht** zum blütenlosen Zierzyklus umgetypt.
- **Palmen nach Gattung** (Regel 4): Ihr `growth_habit` ist `tree` — botanisch nicht von Ficus/Dracaena
  unterscheidbar; daher explizite Gattungs-Whitelist statt Attribut-Raten.
- **Monokarpe Bromelien** (Regel 2): terminale Einmalblüte + **klonale Kindel-Fortführung** (`clonal_monocarp`,
  `is_repeating: false`) statt eines fälschlichen neuen Sämlingszyklus (D10; #390-Präzedenz).

**Katalog der First-Class-Sequenzen** (8 Archetypen, geseedet in `phase_sequences.yaml` #616 — Deckung geprüft:
21 `phase_sequences` / 28 `phase_definitions` auf `develop`; die Angabe „12 `phase_definitions`" im
Ursprungs-Issue war Drift, real waren es vor #616 **10**, nach #616 **28**):

| Sequenz | Template | Restart-Semantik | Kandidaten (v0027) |
|---|---|---|---|
| `cam_succulent_rest` | D9a | wiederholend, `winter_rest` terminal → Restart 0 | 20 |
| `cam_double_rest` | D9b (Lithops) | wiederholend, `summer_rest` terminal → Restart 0 | 1 |
| `clonal_monocarp` | D10 | **nicht** wiederholend; `pup_establishment` terminal = neue Instanz | 4 |
| `photoperiodic_ornamental` | D11 | wiederholend, `short_day`-Induktion, `critical_day_length_hours: 12` | 11 |
| `palm_evergreen` | D12 | wiederholend, Restart bei `establishment` | 4 |
| `fern_spore` | D12 | wiederholend, `leaf_phase` ↔ `rest_phase` | 4 |
| `geophyte_fine` | D12 + D7 | wiederholend, Restart bei `dry_storage` → `sprout_formation` | 6 |
| `evergreen_foliage_perennial` | Audit-Fund | wiederholend, Restart bei `active_growth` (kein Termin-Ende) | 63 (Phase-1 #565) |

**Idempotenz & Migration:** Der Resolver läuft **vor** dem `indoor_default`-Blankett (der übersprungene Arten
mit bereits existierender `has_phase_sequence`-Kante nicht erneut anfasst — sonst „gewinnt" `indoor_default`).
Bestehende Installationen werden per **versionierter Migration v0027** (NFR-016, additiv/idempotent) von den
generischen Blankett-Sequenzen (`indoor_default`/`evergreen_foliage_perennial`) auf das feingetypte Ziel
umgehängt; ein **Scope-Guard** verhindert das Umhängen bereits präziser Bindungen (WP-8-Outdoor-Arten aus
v0024 auf `perennial_standard`/`evergreen_subshrub_rest` bleiben unangetastet). Die Kohorten-Zahlen weichen von
den Roh-Kandidatenzahlen des Audits (§5) ab, weil Cannabis (annuell) und die WP-8-Outdoor-Arten (Herbst-Anemone,
_Allium cepa_/_sativum_) bereits anderweitig gebunden sind.

**Pflicht-Inputs:** Der Resolver ist nur so gut wie die im Steckbrief erfassten Attribute. `flowering_strategy`,
`cultivation_cycle_type` und `growth_determinacy` sind daher **Pflicht-Resolution-Inputs je Species**, nicht
optionale Metadaten — siehe REQ-001 §Lifecycle-Resolution-Pflichtfelder.

### D15 — Schreibbarer Zuweisungspunkt und MCP-Oberfläche (Issue #949)

**Der Zuweisungspunkt.** Die Bindung Art→Sequenz lebt in **zwei** Datensätzen, die nicht auseinanderlaufen
dürfen:

1. der `has_phase_sequence`-**Kante** — das ist, was `get_sequence_by_species` und damit die gesamte
   Lifecycle-Engine tatsächlich ausliest; und
2. `LifecycleConfig.phase_sequence_key` — das Feld, das jede Lifecycle-*Antwort* meldet und das Seed- und
   Migrationspfade pflegen.

Vor #949 war keines von beiden über die dokumentierte Oberfläche schreibbar, und beide Fehlversuche
lieferten `200`: `PhaseSequence.species_key` ließ sich per `PUT /phase-sequences/{key}` setzen, ist aber ein
Feld, gegen das nichts auflöst — die Zuweisung blieb wirkungslos. Und `LifecycleConfig.phase_sequence_key`
fehlte im Schreib-Schema, sodass ein `PUT` den gespeicherten Wert mit `None` überschrieb: kein stiller
No-Op, sondern ein stiller **Datenverlust**. Ein stillschweigendes Verwerfen mit `200` ist schlechter als
eine `422`.

Verbindlich ab #949:

- `LifecycleCreate` (Body von `POST` **und** `PUT /species/{key}/lifecycle`) führt `phase_sequence_key`.
  Angegeben, hängt es die Kante um **und** synchronisiert das Feld; weggelassen, bleibt die bestehende
  Bindung unangetastet — sie wird nie durch Auslassung gelöscht.
- `PhaseService.assign_phase_sequence(species_key, sequence_key)` ist die **eine** Stelle, die beides
  schreibt. Eine unbekannte Sequenz wirft `NotFoundError`, damit ein Tippfehler keine baumelnde Kante
  hinterlässt.
- Genau ein `has_phase_sequence`-Ausgang je Art: die Kante wird ersetzt, nicht ergänzt. Ein zweiter Ausgang
  machte die Auflösung reihenfolgeabhängig, weil `get_sequence_by_species` die erste gefundene nimmt.

**MCP-Oberfläche.** Bis #949 war von dieser Ebene über MCP nur `list_phase_definitions` sichtbar — der
Katalog der *Bausteine*, nicht die Abfolgen, nicht die Zuordnung, nicht der Phasenstand einer Instanz. Die
Frage „läuft diese Pflanze auf der botanisch richtigen Abfolge?" war darüber unbeantwortbar. Acht Werkzeuge
schließen das (normativ in REQ-033 §2.1/§2.2/§2.3):

| Werkzeug | Permission | Deckt ab |
|---|---|---|
| `get_species_phase_sequence` | `mcp.read` | die aufgelöste Abfolge samt `cycle_type`, `is_repeating`, `dormancy_required` und den Entries |
| `list_phase_sequences` | `mcp.read` | den Katalog — damit die *richtige* Abfolge benennbar wird |
| `list_species_by_phase_sequence` | `mcp.read` | die Rückwärtssuche, die eine Vorlagen-Kollision sichtbar macht |
| `get_species_lifecycle` | `mcp.read` | die Ebene, auf der „perennierend und polykarp" überhaupt steht |
| `get_plant_phase_status` | `mcp.read` | `days_in_phase`, `next_phase`, `cycle_number`, `has_harvest_phase` + `phase_state` |
| `get_plant_phase_history` | `mcp.read` | den Verlauf mit `transition_reason` |
| `transition_plant_phase` | `mcp.write` | Phase einer Instanz setzen/korrigieren, Ziel gegen die eigene Abfolge geprüft |
| `assign_species_phase_sequence` | `mcp.setup` | die Bindung einer Art an eine bestehende Abfolge |

**`phase_state`** trennt die drei Situationen, die `current_phase_key: null` zusammenwirft und die
unterschiedliche Reparaturen verlangen: `never_initialised` (kein Verlaufseintrag — Lebenszyklus nie
gestartet), `unresolved` (offener Verlaufseintrag, der auf keine auflösbare Phase zeigt — die Pflanze steht
still, ohne dass es auffällt; genau der Zustand der Referenz-Instanz aus #949, 50 Tage lang),
`between_cycles` (alle Phasen abgeschlossen, keine offen — bei Perennials normal) und `in_phase`.

Sequenzen zu **definieren** bleibt bewusst außerhalb der MCP-Palette: Entries ordnen, Dauern setzen und
`is_terminal`/`allows_harvest` vergeben ist Redaktionsarbeit mit einer dafür gebauten Oberfläche.

<!-- Spec-Audit 2026-07-02 E1-E8: Lifecycle-Vollständigkeits-Audit II — Trigger-Vollständigkeit, nicht-lineare Pfade, Ausfallbehandlung, Bewässerung & Nährstoffbedarf über den Lebenszyklus. Quelle: spec/analysis/lifecycle-flow-completeness-audit.md -->
## Lifecycle-Vollständigkeits-Audit II (E1–E8)

D1–D13 schließen die Archetypen-/Phasen-Achse. Dieser Block schließt die verbleibenden Fragestellungen
auf drei weiteren Achsen — **Trigger-Vollständigkeit** (E1/E2), **nicht-lineare Pfade** (E3/E4),
**Ausnahme-/Ausfallbehandlung** (E5/E6) — und macht **Bewässerung** (E7) und **Nährstoffbedarf** (E8) als
explizit lebenszyklus-getriebene Dimensionen vollständig.

### E1 — Photoperiode als First-Class-Transition-Trigger

Neuer `trigger_type='photoperiod_based'`. Der Übergang feuert, wenn die **effektive Photoperiode** die
artspezifische kritische Tageslänge (`lifecycle_configs.critical_day_length_hours`, REQ-001) kreuzt:

- **Kurztagpflanze** (`photoperiod_type='short_day'`): löst Blühinduktion aus, wenn Tageslänge < kritisch
  (Cannabis 12/12, Weihnachtsstern, Chrysantheme, Kalanchoe → `flowering`/`short_day_induction`).
- **Langtagpflanze** (`long_day`): löst aus, wenn Tageslänge > kritisch. `day_neutral`: kein Photo-Trigger.
  `unspecified` (Vorgabe seit #2857, Art nicht aus einer Quelle eingestuft): ebenfalls kein Photo-Trigger.
- **Quelle der Tageslänge:** Indoor aus dem Licht-Aktor/Schaltplan (REQ-018); Outdoor aus astronomischer
  Tageslänge (Standort REQ-002 + Datum). Damit ist der Blüh-Umschlag automatisierbar statt nur `manual`.
- **Abgrenzung:** Autoflower bleibt `time_based` (`autoflower_days_to_flower`, kein Photo-Trigger — G-009).

### E2 — Vernalisation/Chill als expliziter Trigger

Neuer `trigger_type='vernalization_based'`. Der Übergang feuert, wenn die akkumulierten **Kältestunden/
Vernalisationstage** die Art-Anforderung (`vernalization_min_days`/Chill-Bedarf, REQ-001, `VernalizationTracker`)
erreichen. Gate für: Biennial-`bolting` (D1, nach der `dormancy` in Saison 1→2) und perennial-`bud_break`
(Obstgehölze mit Chill-Requirement). Ersetzt die bisher implizite `conditional`-Kodierung durch einen
maschinenlesbaren, eigenen Trigger; `should_restart_cycle()`/`start_new_season(chill_hours=…)` bleiben die
Datenquelle.

### E3 — Bewusste Phasen-Umkehr / Re-Vegetation

Neues Flag `phase_transition_rules.is_reversion: bool = false` — analog zu `is_cycle_restart`, aber **ohne**
Saison-Neustart-Semantik. Es erlaubt eine **kontrollierte Rückwärts-Transition** (`sequence_order` sinkt),
z.B. `flowering → vegetative`:

- Anwendungsfälle: Cannabis-**Re-Vegging** (Blüte zurück in Veg, Mutterpflanzen-Erhalt), Stress-Rückfall,
  Zierpflanzen-Verjüngungsschnitt.
- Guard (`validate_transition`): Rückwärts bleibt gesperrt **außer** die Regel trägt `is_cycle_restart`
  **oder** `is_reversion`. Reversion wird als Warnung protokolliert (kein stiller Rücksprung) und erhöht
  einen `reversion_count` am `plant_instance` für die Historie.

### E4 — Indeterminate / gleichzeitige Phasen (Design-Entscheidung)

Neues Feld `lifecycle_configs.growth_determinacy: Literal['determinate','indeterminate','semi_determinate']`.
Die State-Machine bleibt **single-current-phase** — indeterminate Arten (Tomate, Paprika, Gurke, viele
Zimmerpflanzen) werden **nicht** über parallele Phasen abgebildet, sondern über eine **stabile produktive
Phase**:

- Bei `indeterminate` verweilt die Pflanze nach dem ersten Fruchtansatz dauerhaft in einer produktiven Phase
  (`fruiting`/`flowering_fruit`, `is_recurring: true`), in der vegetatives Wachstum, Blüte und Fruchtansatz
  **gleichzeitig** ablaufen — modelliert als **Eigenschaften der produktiven Phase**, nicht als eigene Phasen.
  Ernte erfolgt kontinuierlich (`harvest_pattern='continuous'`, REQ-007), jede Teil-Ernte ohne Phasenwechsel.
- Bei `determinate` gilt der lineare Pfad (…→ `flowering` → `fruit_development` → `ripening` → terminal).
- Damit ist die scheinbare Lücke eine **bewusste Abstraktion**: die Nebenläufigkeit ist ein Phasen-Attribut,
  keine fehlende Phase.

### E5 — Ungeplantes Absterben / Verlust

Der Lebenszyklus unterscheidet **planmäßiges Ende** (`senescence`, `is_terminal`) von **ungeplantem Verlust**.
Das `PlantInstance`-Modell führt bisher nur ein undifferenziertes `removed_on: date` — es vermischt Ernte,
Seneszenz, Tod und Abbruch. E5 ergänzt zwei Felder am `PlantInstance` (REQ-013):

- `termination_type: Literal['harvested','senesced','died','cancelled'] | None` — **`died`** (ungeplant
  abgestorben) ist die neue, bisher fehlende Ausprägung, klar getrennt von `harvested`/`senesced` (planmäßig)
  und `cancelled` (User-Abbruch der Planung).
- `termination_cause: Literal['disease','pest','frost','heat','drought','waterlogging','neglect','mechanical',
  'bolting','unknown'] | None` — nur bei `termination_type='died'` gesetzt. `bolting` (v2.23, #2888) ist das
  vorzeitige Schossen als Ausfallursache: eine physiologische Reaktion auf Tageslänge, Kälte, Hitze oder
  Trockenheit (Recherche R-004.1 a, 3/3), keine Krankheit. Hat der Nutzer die Pflanze von Hand vorzeitig in
  die Schoss-Phase gesetzt (E6, `is_premature: true`), ist `bolting` beim Erfassen des Ausfalls vorbelegt.
- `failure_cause_class: Literal['abiotic','pest_foliar','pest_soil','disease_soil','disease_foliar','mechanical',
  'unknown'] | None` (v2.23, #2888) — **wo** die Ursache saß. `termination_cause` bleibt, was der Nutzer
  beobachtet hat; die Klasse ist daraus abgeleitet oder vom Nutzer präzisiert und wird vom Nachpflanz-Hinweis
  und von den Bodengefahren gelesen (REQ-053 §11.3a, REQ-054 §5.2a). Nur bei `termination_type='died'`.
  Vorbelegung (Recherche §5):

  | `termination_cause` | Vorbelegung `failure_cause_class` | Nutzer kann ändern zu |
  |---------------------|-----------------------------------|------------------------|
  | `frost`, `neglect` | `abiotic` | — |
  | `heat`, `drought`, `waterlogging` | `abiotic` | `disease_soil` (Welke-Rückfrage, REQ-053 §11.3a) |
  | `bolting` | `abiotic` | — |
  | `mechanical` | `mechanical` | — |
  | `pest` | keine — Pflichtauswahl | `pest_foliar` / `pest_soil` |
  | `disease` | keine — Pflichtauswahl | `disease_foliar` / `disease_soil` |
  | `unknown` | `unknown` | jede Klasse (Welke-Rückfrage bei welkeanfälligen Familien) |
  | leer (keine Ursache) | keine — es entsteht keine Klasse | jede Klasse, nur wenn ausdrücklich angegeben |

  Bei `pest_soil`/`disease_soil` kann der Nutzer einen Erreger aus der Liste der Bodengefahren
  ohne `juglone` (REQ-054 §5.2a; Juglon ist kein Erreger eines Ausfalls, v2.26) nennen und festhalten, ob und von wem er bestätigt wurde; daraus entsteht nie
  automatisch eine Bodengefahr am Beet (Übernahme nur auf Angebot, REQ-053 §11.3a). Felder (v2.24):
  `failure_pathogen` (Hazard-Schlüssel), `failure_pathogen_confirmed` (`false`, wenn nur benannt) und
  `failure_pathogen_source` ∈ {`lab_test`, `advisory_service`, `clear_symptoms`} — Laborbefund, Beratung,
  eindeutiges Schadbild; eine Kategorie, kein Personenname. Eine Bestätigung verlangt die Quelle.
  `bolting` ist vorbelegt, wenn die Phase, in der die Pflanze steht, `bolting` heißt und mit
  `is_premature: true` betreten wurde. Ein planmäßiges Biennial-Schossen und ein Wechsel nach `bolting` außerhalb
  der Angaben der Art (E6) tragen die Markierung nicht und schlagen nichts vor. Eine Pflanze **ohne**
  Klasse (Altdaten, über „Beet räumen“ beendete Pflanzen) verhält sich wie bisher: es gilt allein
  `termination_cause`. Keine Migration bestehender Pflanzen.
- **Lifecycle-Interaktion:** Bei `died` wird die **aktuelle `growth_phase` eingefroren**
  (`current_phase_started_at` bleibt, keine weiteren Transitions), die Pflanze geht **nicht** in `senescence`.
  Offene Aufgaben/Erinnerungen werden geschlossen (analog Plant-Removal, vgl. #291).
- **Analytics:** `termination_type`/`termination_cause` + die eingefrorene Phase speisen Überlebensraten und
  Ausfallursachen-Auswertung (welche Phase/Ursache dominiert den Verlust).

### E6 — Stressinduziertes (vorzeitiges) Schossen

Manche Arten schossen unter Langtag, Kälte, Hitze oder Trockenheit, bevor sie es sollen. Das ist unerwünscht und
beendet das Erntefenster (Ende der Marktreife, bei Blattgemüse Blattbitterkeit). Kamerplanter hält das Ereignis
fest, **erkennt es aber nicht selbst**. Es wird je Pflanze eingetragen, auch bei einer Pflanze eines aktiven
Durchlaufs (Ausnahme vom Run-Membership-Guard, §3 1a).

**Phase.** `bolting` („Schossen“ / „Bolting“) ist eine Systemphase. Als vorzeitiges Schossen ist sie ein Eintrag der
Phasensequenz **außerhalb des linearen Pfads** (`is_off_path: true` am Sequenz-Eintrag):

- keine Erntephase (`allows_harvest: false`) und abschließend (`is_terminal: true`);
- nie die nächste Phase des automatischen Weiterlaufs, und der automatische Weiterlauf setzt sie nicht fort;
- nicht die letzte Phase der Sequenz im Sinn des Zyklusendes; der lineare Pfad endet, wo er ohne sie endete;
- der Phasenwechsel-Dialog bietet aus ihr keinen weiteren Wechsel an. Die Pflanze kann wie jede andere beendet
  werden (geerntet, entfernt, Ausfall nach E5).

**Angabe je Art.** `premature_bolting_from_phases` an der Art nennt die **Phasennamen**, aus denen ein vorzeitiges
Schossen beginnen kann. Jede genannte Phase gehört zum linearen Pfad der Phasensequenz der Art und ist nicht die
Ruhephase (`dormancy`); eine andere Angabe wird beim Speichern abgelehnt. Eine Art ohne Angabe kennt kein
vorzeitiges Schossen. Einjährig angebaute Arten nennen die vegetative Phase und jede Erntephase ihrer Sequenz,
zweijährige Arten nur Phasen des ersten Jahres, also vor der Ruhephase.

**Markierung.** `is_premature: true` am neuen Eintrag des Phasenverlaufs entsteht allein durch den **Handwechsel**
des Nutzers aus einer der genannten Phasen nach „Schossen“. Es gibt dafür keinen automatischen Auslöser und keinen
Schwellenwert (Tageslänge, Temperatur, Dauer). Ein Wechsel nach „Schossen“ für eine Art ohne Angabe oder aus einer
nicht genannten Phase wird **nicht abgelehnt, sondern nur nicht markiert** (`is_premature: false`) und schlägt beim
Ausfall nichts vor (E5).

**Abgrenzung zum planmäßigen Schossen.** Das Schossen zweijähriger Arten im zweiten Jahr (D1, nach der
Vernalisation, E2) ist ein Eintrag **des linearen Pfads** mit der Folgephase Blüte. Es bleibt von E6 unberührt und
trägt keine Markierung; `is_premature` unterscheidet beide im Verlauf und in der Auswertung.

**Arten mit Angabe** (genau diese dreizehn; Auslöser und Belegklassen stehen im Steckbrief der Art, Abschnitt
„Vorzeitiges Schossen“):

| Anbau | Arten |
|-------|-------|
| einjährig | *Spinacia oleracea* (Spinat), *Lactuca sativa* (Salat), *Raphanus sativus* (Radieschen), *Coriandrum sativum* (Koriander), *Eruca vesicaria* (Rucola), *Foeniculum vulgare* (Knollenfenchel) |
| zweijährig | *Beta vulgaris* subsp. *vulgaris* (Rote Bete), *Apium graveolens* (Sellerie), *Apium graveolens* var. *rapaceum* (Knollensellerie), *Allium cepa* (Zwiebel), *Daucus carota* (Möhre), *Brassica oleracea* var. *gongylodes* (Kohlrabi), *Brassica oleracea* var. *capitata* (Kopfkohl) |

### E7 — Bewässerung über den Lebenszyklus

Bewässerung ist **phasengetrieben**: `requirement_profiles.irrigation_frequency_days` +
`irrigation_volume_ml_per_plant` je Phase, `care_profiles.watering_method`
(`soak`/`drench_and_drain`/`top_water`/`bottom_water`) und `winter_watering_multiplier` als saisonale Skalierung.
Phasen-Regelwerk:

| Phase(n) | Bewässerungsregime |
|---|---|
| `germination`, `seedling` | hohe Frequenz, kleines Volumen, gleichmäßig feucht (nicht nass) |
| `vegetative`, `active_growth` | reguläres Intervall, Volumen nach Wurzeltiefe (`effective_root_depth_cm`) |
| `flowering`, `fruit_development`, `ripening` | Volumen ggf. reduziert; gleichmäßig halten (Platzen/BER vermeiden) |
| `flushing` | **nur Wasser** (Substrat-Entsalzung, Pre-Harvest) |
| `dormancy`, `winter_rest`, `cool_rest`, `summer_rest` | **minimal/ausgesetzt** — Ruhephasen kein/kaum Wasser |
| `dry_storage` (Geophyt) | trocken (kein Gießen) |
| Stress-Phase `drought` | bewusstes Defizit (Terpen-/Stressfärbung-Induktion) |

- **Dynamische Anpassung:** ET-basierte Bewässerung (REQ-037, Evapotranspiration) und Sensor-Feuchte (REQ-005)
  überschreiben die statischen Phasen-Defaults; `waterlogging_tolerance` (REQ-001) begrenzt das Maximalvolumen.
- **Cross-Ref:** Tank-/Ausbringungslogik REQ-014, Aktorik/Ventile REQ-018.

### E8 — Nährstoffbedarf über den Lebenszyklus

Nährstoffversorgung ist **phasengetrieben**: `nutrient_profiles.npk_ratio` + `target_ec_ms` + `target_ph` je
Phase. Die EC-Zielwerte werden **nicht** nach Zehrerstufe skaliert (E-17 Variante A, REQ-053 §32.3): eine
Zehrerstufe ohne Quelle als Faktor auf die EC drängt zur Überdüngung, und im Freilandboden ist EC ein Salz-Indikator,
kein Dosierziel. Phasen-Regelwerk:

| Phase(n) | NPK-Tendenz | EC | Hinweis |
|---|---|---|---|
| `germination`, `seedling` | sehr niedrig (0:0:0 → 1:1:1) | 0.0–0.6 | erste Tage nur Wasser; Salzempfindlichkeit |
| `vegetative`, `active_growth` | **N-betont** (z.B. 3:1:2) | 1.2–1.8 | EC schrittweise steigern |
| `flowering`, `fruit_development` | **P/K-betont** (z.B. 1:3:2) | 1.4–2.0 | N-Reduktion; Ca in Fruchtphase (BER) |
| `ripening` | K-betont, N↓ (z.B. 0:1:2) | 0.8–1.2 | Ausreifung |
| `flushing` | **0:0:0** (Flush erlaubt, validiert) | ~0 | Rest-Salze austragen |
| `dormancy`, `winter_rest`, `summer_rest` | **keine Düngung** | – | Ruhephasen: Stoffwechsel reduziert |

- **Zehrerstufe und Stickstofffixierung:** `species.nutrient_demand` (`heavy_feeder`/`medium_feeder`/`light_feeder`)
  und das getrennte Merkmal `species.nitrogen_fixing` (REQ-001, REQ-053 §16.3) verändern keine EC-Zahl. Sie steuern
  im Freiland den Hinweistext des Nährstoff-Hinweises (REQ-053 GP-FR-125) und die Fruchtfolge; die organische
  Grunddüngung dosiert nach Fläche (g/m², REQ-004). Für eine Art mit `nitrogen_fixing = true` warnt die
  Flächendosierung vor stickstoffhaltigen Düngern.
- **Boden-EC:** Die `ec_ms_cm` des Bodenprofils ist nur ein Salz-Grenzwert-Hinweis, gelesen je `ec_method`; die
  Schwelle ist konfigurierbar und ohne Quelle `null` (kein Hinweis, E-10; REQ-053 §15.1).
- **pH-Gating:** Mikronährstoff-Verfügbarkeit ist pH-abhängig (`soil_ph_preference`, REQ-001; die meisten
  Mikros bei pH 6.0–6.5, Mo invers) — `target_ph` je Phase steuert die Aufnahme.
- **Cross-Ref:** Mischreihenfolge/EC-net/Produkte REQ-004; organische Freiland-Flächendosierung REQ-004
  (g/m², L/m²); Substrat-Adapter für EC (REQ-019).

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

Zustandslose Berechnungsendpunkte (VPD, GDD, Photoperiode) sind öffentlich zugänglich, da sie keine persistierten Daten lesen oder schreiben.

| Ressource | Lesen | Anlegen | Ändern | Löschen | Sonderaktionen |
|-----------|-------|---------|--------|---------|----------------|
| PlantInstances (Tenant-scoped) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Eigene Phasenziele (§3a) | Alle Rollen | Ab Gärtner | Ab Gärtner, auch Zurücksetzen | — | — |
| GrowthPhases (Tenant-scoped) | Alle Rollen | Ab Gärtner | Ab Gärtner | Nur Leitung | — |
| Phase-Transitions (Tenant-scoped) | — | Ab Gärtner | Ab Gärtner | — | — |
| Berechnungen (VPD, GDD, Photoperiode) | **Ohne Anmeldung** | — | — | — | Zustandslose Ableitung, kein Datensatz — die Standardregel oben gilt für diese Zeile **nicht** (siehe Absatz darüber). REQ-049 §3.1 kennt keinen Begriff für „unauthentifiziert"; er wird hier ausgeschrieben, statt ihn als „Alle Rollen" zu tarnen, was Mitgliedschaft voraussetzte |

## 5. Abhängigkeiten

**Erforderliche Module:**
- REQ-001 (Stammdaten): LifecycleConfig (`cycle_type`, `dormancy_required`, `vernalization_required`),
  DormancyTrigger (Dormanz-Auslösung), VernalizationTracker (Kältestunden-Tracking),
  GrowthPhase-Definitionen, Cultivar `photoperiod_type` (photoperiodic/autoflower/day_neutral — G-009)
- REQ-002 (Standort): Slot-Zuordnung für Ressourcen-Steuerung
- REQ-005 (Sensorik): Klimadaten für VPD-Berechnung und Feedback-Loop

**Wird benötigt von:**
- REQ-004 (Düngung): NPK-Profile aus aktueller Phase
- REQ-006 (Tasks): Phasenspezifische Aufgaben (z.B. Topping nur in Vegi)
- REQ-007 (Ernte): Harvest-Permission nur in finalen Phasen
- REQ-010 (IPM): Phasenspezifische Vulnerabilitäten

## 6. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **Phasen-State-Machine:** Graph-basierte Zustandsübergänge voll funktionsfähig
- [ ] **Auto-Transition:** Zeitbasierte Übergänge mit konfigurierbarer Vorwarnzeit
- [ ] **Manual-Override:** Manuelle Phasen-Einleitung (z.B. Blüte) jederzeit möglich
<!-- Quelle: Issue #539 — Start-Phase bei Anlage / Ist-Stand-Erfassung -->
- [ ] **Start-Phase-bei-Anlage / Ist-Stand-Erfassung:** Beim Anlegen einer `PlantInstance` kann die aktuelle Wachstumsphase frei gewählt werden (nicht zwingend die erste), um den **Ist-Stand bestehender Pflanzen** zu erfassen (z.B. eine bereits blühende Pflanze). Der Anlage-Pfad läuft NICHT über die `PhaseTransitionEngine` — eine spätere Phase ist ein gültiger Start-Zustand, keine gesperrte Rückwärts-Transition. Eine übergebene `current_phase_key`, die nicht zur Phasensequenz/Lifecycle der Spezies gehört (fremde oder unbekannte Phase), wird mit HTTP 422 (`code='PHASE_NOT_IN_SEQUENCE'`) abgelehnt. Ohne Angabe wird weiterhin die erste Phase automatisch aufgelöst. Wird bewusst eine Nicht-erste-Phase gewählt, markiert der initiale Phase-History-Eintrag dies als Ist-Stand-Erfassung (`transition_reason='initial_actual_state'` statt `'initial'`), damit GDD-/Lifecycle-/Analytics-Logik "mitten im Lebenszyklus erfasst" von "von Beginn an begleitet" unterscheiden kann.
- [ ] **Ressourcen-Profile:** Jede Phase hat Light/Climate/Nutrient-Profile
- [ ] **VPD-Berechnung:** Echtzeit-VPD mit Zielbereich-Validierung
- [ ] **Photoperioden-Transition:** Gradueller Übergang (7 Tage) zwischen Licht-Zyklen
- [ ] **Phase-History:** Vollständiges Tracking aller Phasen mit Performance-Scores
- [ ] **NPK-Auto-Adjust:** Automatische Dünger-Anpassung bei Phasenwechsel
- [ ] **Stress-Phasen:** Support für temporäre Zustände (Hardening, Drought-Stress)
- [ ] **Rückwärts-Transition:** Verhinderung (Blüte → Vegi nicht erlaubt)
- [ ] **Multi-Phase-Harvests:** Support für kontinuierliche Ernte (z.B. Salat, Kräuter)
<!-- Quelle: Tabellen-Analyse UI-NFR-010 §7.2 -->
- [ ] **Listenansicht-Filter:** PlantInstance-Liste bietet Phase-Filter (Enum-Chip-Gruppe aus dem kanonischen `PhaseType`-Literal; `drying`/`curing` sind Post-Harvest-Zustände aus REQ-008 und nur als Anzeige-Chips zulässig, keine `growth_phases`) und Standort-Filter (Site-Dropdown); URL-Parameter `?phase=...&site_key=...` <!-- Spec-Audit 2026-07-01 B1 -->
- [ ] **Tablet-Spaltenprioritäten:** PlantInstance-ListPage blendet auf Tablet (≤1024px) Instanz-ID und Entfernt-am aus; nur Name, Sorte, Phase bleiben sichtbar (UI-NFR-010 §8.1)
- [ ] **Dashboard-Integration:** Visuelle Phase-Indikatoren mit Fortschrittsbalken
- [ ] **Notification-System:** Push bei anstehenden Auto-Transitions
- [ ] **Profile-Versionierung:** Änderungen an Standard-Profilen historisiert
- [ ] **Species-Override:** Spezies-spezifische Profile überschreiben Defaults
- [ ] **DLI-Berechnung:** Daily Light Integral (mol/m²/Tag) als Zielmetrik neben PPFD
- [ ] **GDD-Transition:** Growing Degree Days als biologisch akkurater Transition-Trigger neben Kalendertagen
- [ ] **Photoperiod-Response:** short_day/long_day/day_neutral bestimmt Blüte-Photoperiode pro Species
- [ ] **Spezies-VPD:** VPD-Zielbereiche nach species_type differenziert (leafy, fruiting, flowering)
- [ ] **Dauerkulturen-Zyklus:** Perenniale Pflanzen durchlaufen jährlich wiederkehrende Phasenzyklen
- [ ] **Zyklische Transition:** `is_cycle_restart`-Flag erlaubt kontrollierten Rückwärts-Übergang (Seneszenz → Dormanz)
- [ ] **Saisonales Tracking:** Jede Saison wird als `seasonal_cycles`-Dokument mit Jahr, Ertrag und Reifegrad erfasst
- [ ] **Reifegrad-Berechnung:** Automatische Bestimmung von juvenile/productive/declining basierend auf Pflanzenalter
- [ ] **Saison-Vergleich:** Ertrag und Phasen-Dauern sind über mehrere Jahre vergleichbar
- [ ] **Perennial-Phasen-Template:** Standard-Phasensequenz für Dauerkulturen (dormancy → bud_break → vegetative → flowering → fruit_development → ripening → senescence)
<!-- Quelle: #611 WS1 (Audit #576/#586) — attributgetriebener Sequenz-Resolver -->
- [ ] **Attributgetriebener Sequenz-Resolver (§D14):** Eine geseedete Art ohne handkuratierten `phase_sequence:`-Eintrag wird über die Präzedenz `flowering_strategy → photosynthesis_type → photoperiod_type → growth_habit → cycle_type` auf ihre biologisch passende Sequenz gebunden; `indoor_default` gilt nur als Last-Resort-Fallback für **bekannt** annuelle/biennale Arten. Der Resolver ist zwischen Seed (`resolve_phase_sequence_name`) und Rebind-Migration v0027 geteilt (keine Drift). Repräsentative Kohorten-Vertreter (CAM-Sukkulente, monokarpe Bromelie, Weihnachtsstern, Palme, Farn, Geophyt) lösen auf ihre feingetypte Sequenz auf, nicht auf `indoor_default`.
- [ ] **Fallback für unauflösbare Arten (§D14 Regel 7, #949):** Eine Art ohne LifecycleConfig — also mit null-`cycle_type` — landet auf einem **wiederholenden perennierenden** Zyklus, niemals auf `indoor_default`/`annual`. `LifecycleCreate.cycle_type` hat keinen Default mehr und erzwingt eine `422` statt eine Angabe zu raten. Die Null-Semantik jedes Resolver-Inputs ist in §D14 tabellarisch dokumentiert.
- [ ] **Schreibbarer Zuweisungspunkt (§D15, #949):** `phase_sequence_key` ist Teil des Lifecycle-Schreib-Schemas; angegeben hängt es die `has_phase_sequence`-Kante um und synchronisiert das Feld, weggelassen bleibt die Bindung erhalten. Kein Schreibpfad quittiert mehr mit `200`, ohne etwas Dauerhaftes zu ändern.
- [ ] **MCP-Oberfläche der Phasen-Ebene (§D15, #949):** Die acht Werkzeuge aus §D15 sind in der MCP-Registry registriert und über `tools/list` erreichbar; `get_plant_phase_status` unterscheidet `never_initialised` von `unresolved`, und `transition_plant_phase` prüft sein Ziel gegen die Abfolge, die die Art *dieser* Pflanze auflöst.
- [ ] **Kältestunden-Integration:** Chill-Hours pro Saison aus VernalizationTracker (REQ-001) übernommen
<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
- [ ] **Autoflower-Transition:** Bei `cultivar_photoperiod_type='autoflower'` ist Vegi→Blüte automatisch zeitbasiert (kein manueller Trigger, keine Photoperioden-Änderung)
- [ ] **Autoflower-Lichtprofil:** Autoflower-Cultivare erhalten durchgehend 20/4 oder 18/6 Photoperiode — kein Wechsel auf 12/12 bei Blüte
- [ ] **Autoflower-Presets:** Drei Standard-Presets (Fast/Standard/Long) mit vorgefertigten Phasendauern verfügbar
- [ ] **Autoflower-HST-Warnung:** HST-Methoden (Topping/FIM/Supercropping) bei Autoflower-Cultivaren erzeugen Warnung (nicht Blockade) — cross-ref REQ-006
- [ ] **Autoflower-LST-Erlaubt:** LST-Methoden bei Autoflower ohne Einschränkung erlaubt
<!-- /Quelle: G-009 -->
<!-- Quelle: Widerspruchsanalyse W-003 -->
- [ ] **Run-Membership-Guard (Single):** Direkter Phasenwechsel auf einer `PlantInstance`, die Mitglied eines aktiven `PlantingRun` ist (`run_contains.detached_at = null`, `run.status = 'active'`), liefert HTTP 409 mit `error_code='phase.run_owned'` und enthält `run_key`, `plant_key` und `remediation` in `details[0]`, auch mit `force`.
- [ ] **Ausnahme Schossen (v2.28):** Der Wechsel derselben Pflanze auf den Eintrag „Schossen“ außerhalb des linearen Pfads ihrer Sequenz (E6) gelingt; der Durchlauf und die übrigen Pflanzen ändern sich nicht.
- [ ] **Automatischer Wechsel (v2.29):** Ein automatischer Wechsel bewegt auch die Pflanze eines aktiven Durchlaufs; der nächste Phasenwechsel des Durchlaufs setzt sie nicht zurück (REQ-013 §4.3).
- [ ] **Standalone-Phasenwechsel:** Direkter Phasenwechsel auf einer PlantInstance ohne aktive `run_contains`-Edge oder mit `detached_at != null` funktioniert regulär.
- [ ] **Detach-Recovery:** Nach `detach`-Operation (REQ-013 §3) ist der direkte Phasenwechsel auf der nun-standalone Pflanze wieder erlaubt.
- [ ] **Inactive-Run-Phasenwechsel:** Wenn der zugehörige Run `status` in `{completed, cancelled, harvesting}` hat, ist der direkte Phasenwechsel auf der PlantInstance erlaubt (Run-Lifecycle abgeschlossen).
- [ ] **Batch All-or-Nothing:** Der Batch-Phasenwechsel-Endpoint lehnt den gesamten Batch mit HTTP 409 `error_code='phase.batch_run_owned'` ab, sobald mindestens eine Pflanze in der Liste Mitglied eines aktiven Runs ist. Response enthält Liste aller `conflicts` mit `plant_key` und `run_key`. Keine Pflanze des Batches wird transitioniert.
- [ ] **Eine Stelle für den Guard:** Der Service des Einzelwechsels ist die einzige Stelle mit Run-Membership-Check — der API-Layer prüft nicht selbst, sondern lässt den Konflikt bis zum Exception-Handler durchlaufen.
<!-- /Quelle: Widerspruchsanalyse W-003 -->
- [x] **Eindeutige gemeinsame Einträge (v2.39):** Eine zweite gemeinsame Phasenfolge, ein zweiter Eintrag derselben Phase, ein zweiter Lebenszyklus einer Art und eine zweite gleichnamige Wachstumsphase werden mit `409` abgelehnt (REQ-001 §3)

- [ ] **Eigene Phasenziele (§3a, #3460):** Setzen, Anzeigen mit Herkunft und Katalogwert, Zurücksetzen; kein Leser liest am Resolver vorbei.

### Testszenarien:

**Szenario 1: Automatische Vegi → Blüte Transition**
```
GIVEN: Cannabis in Vegi-Phase seit 28 Tagen (geplant: 28 Tage)
WHEN: Täglicher Scheduler läuft
THEN:
  - System initiiert Übergang zu Blüte-Phase
  - Photoperiode wechselt graduell von 18h auf 12h (über 7 Tage)
  - NPK-Ratio ändert sich von 3-1-2 zu 1-3-3
  - EC-Zielwert steigt von 1.4 auf 1.8 mS
  - Alert: "Blütephase gestartet - Überwache VPD (Ziel: 1.0-1.5 kPa)"
```

**Szenario 2: VPD außerhalb Zielbereich (Leaf-VPD)**
```
GIVEN: Pflanze in Blüte (species_type: flowering), Ziel-VPD: 1.0-1.5 kPa,
       aktuell: Temp 28°C, RLF 55%, Blatttemp-Offset -2°C
WHEN: System berechnet aktuellen Leaf-VPD
THEN:
  - SVP_leaf(26°C) = 3362 Pa, AVP(28°C, 55%) = 2081 Pa
  - Leaf-VPD: (3362 - 2081) / 1000 = 1.28 kPa (OPTIMAL)
  - Status: GRÜN
  - Keine Anpassungen erforderlich

WHEN: RLF steigt auf 80%
THEN:
  - AVP(28°C, 80%) = 3026 Pa
  - Neuer Leaf-VPD: (3362 - 3026) / 1000 = 0.34 kPa (ZU NIEDRIG)
  - Status: ROT
  - Empfehlung: "Senke RLF auf 55-60% oder erhöhe Temp auf 30°C"
```

**Szenario 3: Manuelle Blüte-Einleitung bei Photoperiod-neutraler Pflanze**
```
GIVEN: Autoflower-Cannabis (day_neutral), aktuell Vegi
WHEN: Nutzer klickt "Blüte einleiten"
THEN:
  - Sofortige Transition (keine Photoperioden-Änderung)
  - NPK-Wechsel zu Blüte-Profil
  - Phase-History dokumentiert: "Manual override by user"
  - Nächste Auto-Transition geplant für: +56 Tage (typische Blütedauer)
```

<!-- Quelle: Cannabis Indoor Grower Review G-009 -->
**Szenario 3a: Autoflower — Automatischer Vegi→Blüte Übergang**
```
GIVEN: Cannabis Cultivar "Northern Lights Auto" mit photoperiod_type='autoflower',
       autoflower_days_to_flower=25, autoflower_total_cycle_days=75
  - Aktuell in vegetativer Phase seit 25 Tagen
  - Lichtprofil: 20/4 durchgehend
WHEN: Täglicher Scheduler läuft
THEN:
  - System erkennt: days_in_veg (25) >= autoflower_days_to_flower (25)
  - Automatischer Übergang Vegi → Blüte (TIME_BASED, nicht MANUAL)
  - Lichtprofil bleibt bei 20/4 (KEIN Wechsel auf 12/12!)
  - NPK-Wechsel zu Blüte-Profil (N↓, P↑, K↑)
  - Nächste Auto-Transition: +50 Tage (75 - 25 = Blütephase)
  - Phase-History: "Autoflower auto-transition (25 Tage ab Keimung)"
```

**Szenario 3b: Autoflower — HST-Training-Warnung**
```
GIVEN: Cannabis Cultivar mit photoperiod_type='autoflower', aktuell Vegi seit 10 Tagen
WHEN: Nutzer erstellt Task "Topping" (HST-Methode) für diesen Cultivar
THEN:
  - System zeigt Warnung: "HST-Methode 'Topping' bei Autoflower nicht empfohlen.
    Autoflower haben eine begrenzte vegetative Phase (10 Tage bisher).
    Erholungszeit nach Topping beträgt 7–14 Tage, was bei Autoflowern den
    Ertrag reduzieren kann. LST (Low-Stress-Training) wird stattdessen empfohlen."
  - Task wird NICHT blockiert (Nutzer kann Warnung überstimmen)
  - Bei LST-Task ("Bending", "ScrOG"): Keine Warnung, direkt erlaubt
```

**Szenario 3c: Autoflower — Photoperiode bleibt konstant**
```
GIVEN: Cannabis Cultivar mit photoperiod_type='autoflower', Transition Vegi → Blüte steht an
WHEN: System führt Phasenwechsel durch
THEN:
  - PhotoperiodManager wird NICHT aufgerufen (kein gradueller Wechsel)
  - Photoperiode bleibt bei 20h (oder konfiguriertem Wert 18–24h)
  - ResourceProfileGenerator liefert photoperiod=20 für alle Phasen
  - DLI wird mit 20h berechnet (nicht 12h wie bei photoperiodischen Sorten)
```
<!-- /Quelle: G-009 -->

**Szenario 4: Gradueller Photoperioden-Wechsel**
```
GIVEN: Transition von 18h → 12h über 7 Tage
WHEN: Transition startet
THEN:
  - Tag 0: 18:00h
  - Tag 1: 17:09h (-51 min)
  - Tag 2: 16:17h (-51 min)
  - Tag 3: 15:26h (-51 min)
  - Tag 4: 14:34h (-51 min)
  - Tag 5: 13:43h (-51 min)
  - Tag 6: 12:51h (-51 min)
  - Tag 7: 12:00h (Ziel erreicht)
```

**Szenario 5: Apfelbaum — Erster Saisonzyklus (Juvenil)**
```
GIVEN: Apfelbaum (Malus domestica, 'Boskoop'), gepflanzt 2024,
       first_bearing_year: 3, LifecycleConfig: cycle_type=perennial
WHEN: Pflanze durchläuft Saison 1 (2024)
THEN:
  - Maturity-Stage: "juvenile" (Alter < 3 Jahre)
  - Phasen: dormancy → bud_break → vegetative → senescence → dormancy
  - Phasen flowering/fruit_development/ripening werden übersprungen (juvenil)
  - SeasonalCycle-Dokument: { season_number: 1, season_year: 2024, maturity_stage: "juvenile", yield_kg: null }
```

**Szenario 6: Apfelbaum — Produktive Saison mit Ernte**
```
GIVEN: Apfelbaum, gepflanzt 2020, aktuell Saison 5 (2025), maturity_stage: "productive"
       Durchlief: dormancy (90 Tage, 800 Kältestunden) → bud_break → vegetative → flowering → fruit_development → ripening
WHEN: Nutzer erfasst Ernte: 45 kg, 320 Äpfel
THEN:
  - SeasonalCycle wird aktualisiert: { yield_kg: 45.0, fruit_count: 320 }
  - Saison-Vergleich zeigt: 2023: 38 kg, 2024: 42 kg, 2025: 45 kg (steigend)
  - Nach Ernte: Transition zu senescence → dormancy (is_cycle_restart=true)
  - Neue Saison 6 (2026) wird angelegt
```

**Szenario 7: Zyklische Transition — Seneszenz → Dormanz**
```
GIVEN: Perenniale Pflanze in Phase "senescence" (sequence_order: 6)
WHEN: Transition zu "dormancy" (sequence_order: 0) wird ausgelöst
THEN:
  - Normale Rückwärts-Sperre wird NICHT ausgelöst (is_cycle_restart=true)
  - Aktuelle Saison wird geschlossen (ended_at gesetzt)
  - Neue Saison wird erstellt (season_number + 1)
  - Phase-History wird korrekt der neuen Saison zugeordnet
```

---

**Hinweise für RAG-Integration:**
- Keywords: Phasensteuerung, State-Machine, VPD, Photoperiode, NPK-Profil, Ressourcen, Dauerkultur, Perennial, Saisonzyklus, Reifegrad, Kältestunden, Obstbaum, Juvenil, Autoflower, HST-Warnung, Cultivar-Photoperiod-Type
- Fachbegriffe: Phänologie, Transpiration, Vapor Pressure Deficit, PPFD, DLI (Daily Light Integral), GDD (Growing Degree Days), Spektrum, Vernalisierung, Seneszenz, Austrieb, Chill-Hours, Fruchtentwicklung, Photoperiod-Response (short_day, long_day, day_neutral), Leaf-VPD, Autoflower (Cannabis ruderalis), HST (High-Stress-Training), LST (Low-Stress-Training)
- Verknüpfung: Zentral für REQ-004 (Düngung), REQ-005 (Sensorik), REQ-006 (Tasks)
