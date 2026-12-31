# Requirements — Eigene Klima- und Lichtziele je Phase (#3460)

<!--
Aufbau nach spec/project/requirements-elicitation/ und nach dem Muster von
project/requirements/dashboard-templates.md.

Kein Interview: Der Betreiber hat am 2026-12-30 die vier offenen Punkte aus
Issue #3460 entschieden und am 2026-12-31 die zwei Fragen dieses Entwurfs.
Am 2026-12-31 hat er auch die Rückspiegelung des Gesamtbilds (teach-back)
bestätigt und die Folgefrage zu neuen Steuerprofilen beantwortet.
`confirmed` ist nur, was dort oder im Issue steht; alles Übrige ist ein Vorschlag
und `assumed`.

`c_d` ist ein Unsicherheits-Proxy, aus der Beleglage geschätzt, nicht aus einem
Selbstkonsistenz-Lauf.

Code-Stand der Anker: develop `8a790b8a4`, gelesen am 2026-12-31. Kein Test und
keine Installation gelaufen. Pfade ohne Präfix liegen unter src/backend/app/,
Frontend-Pfade unter src/frontend/src/.
-->

## Bounded context

- **Was:** Ein Garten setzt eigene Zielwerte für eine Phase einer Art: PPFD,
  Beleuchtungsdauer, Temperatur und Luftfeuchte (je Tag und Nacht), VPD und CO2.
  Was er nicht setzt, folgt weiter dem Katalog. Eine einzige Stelle im Code
  liefert den geltenden Wert (der „Resolver“).
- **Für wen:** `grower` und `lead` schreiben, `viewer` lesen.
- **Nicht enthalten:** Werte je Standort, Durchgang oder Pflanze; Lichtspektrum
  und Gießmenge (beide später); Nährstoffe; Regelung von Geräten; neue Ausgabe
  der Ziele in MCP oder Home Assistant.
- _source_: Issue #3460 (Text und Entscheidung vom 2026-12-30).

### Code-Befund (gelesen 2026-12-31)

- **Katalogwerte** stehen in `RequirementProfile` (`domain/models/phase.py:14-76`)
  an der Wachstumsphase einer Art. Temperatur hat dort keine Grenzen, PPFD und
  CO2 keine Obergrenze; die Nacht muss kühler sein als der Tag (`:73`).
  „Kein VPD-Ziel“ ist ein gültiger Zustand, nie 0.
- **Die Pflanzenseite zeigt die Katalogwerte seit #3477 auch für Pflanzen mit
  Phasenfolge.** `PhaseService.get_plant_phase_targets`
  (`domain/services/phase_service.py:339`) beantwortet
  `GET …/current/targets` (`api/v1/phases/router.py:63`). Die Regel „Eintrag der
  Folge → Phasenname → genau eine Wachstumsphase der Art mit diesem Namen“ steht
  an einer Stelle, `growth_phase_of` (`data_access/arango/species_phases.py`);
  Pflanzenseite und Beetplaner nutzen sie beide. Eigene Werte kennt sie nicht.
  Der erste Entwurf nannte das noch als Lücke.
- **`PhaseControlProfile`** (`domain/models/actuator.py:290`) hat eigene
  Zielwerte, nennt aber weder Art noch Phase, nur einen freien Namen. Keine
  Oberfläche; `apply` schreibt nur eine Verknüpfung zum Standort
  (`data_access/arango/actuator_repository.py:390-394`), und kein gefundener Code
  steuert danach etwas.
- **Der Katalog passt oft nicht zu sich selbst.** Aus Tagestemperatur und
  -feuchte berechnet, weicht der VPD in 199 von 294 ausgewerteten Seed-Profilen
  um mehr als 0,2 kPa vom hinterlegten Ziel ab (Median 0,29), in 243 liegt der
  berechnete höher.
- **Niedrige Temperaturen kommen im Katalog vor:** 9 Seed-Profile unter 5 °C
  (Schnittlauch, Ruhe: 5/0 °C). `PhaseControlProfile` erlaubt nur 5–45 °C.
- **Light-Modus:** Die eine anonyme Person gilt als Plattform-Admin
  (`common/auth.py:644`) und kann Katalog und Garten ändern.

### Leser der Zielwerte

| Leser | Stelle | Künftig |
|---|---|---|
| Pflanzenseite | `api/v1/phases/router.py:63` → `domain/services/phase_service.py:339`; Frontend `api/endpoints/phases.ts:29`, `pages/pflanzen/PlantPhaseTargets.tsx` | Resolver, dieselbe Garten-Route |
| Beleuchtungshinweise im Beetplaner | `data_access/arango/garden_plan_repository.py:872` (`load_location_photoperiods`, `:933`) → `domain/services/garden_resource_service.py:423-424` → `domain/engines/tent_rules_engine.py` | Resolver; ein eigener Wert gilt als belegt |
| Gießvorschlag | `domain/services/watering_service.py:470-473`, nur die Gießmenge, nur ohne Phasenfolge | Resolver; Ergebnis ändert sich vorerst nicht |
| `PhaseControlProfile` | `domain/services/actuator_service.py:1143-1168` | Resolver (Entscheidung 1) |
| Katalogpflege | `api/v1/profiles/router.py:28-95`, `pages/pflanzen/ProfilesSection.tsx`, `ProfileEditDialog.tsx`, `phase_service.py:365-401`, Seeds und Migrationen | bleibt am Katalog (Ausnahme) |

**Keine Leser**, anders als das Issue annimmt: VPD- und Lichtrechner
(`api/v1/calculations/router.py:66-88`, nur die Eingaben und feste Bereiche je
Phase), Phasenwechsel (`tasks/phase_transitions.py`), MCP (nur der
Photoperiodentyp, `mcp_server/tools/phases.py:148`, `:364`),
`kamerplanter-ha` (nur Beschriftungen) und `kamerplanter-android` (nur die
mitgelieferte API-Beschreibung).

## Understanding KPI

- Schwellen `τ_low = 0.4`, `τ_high = 0.8`. `U_gate` = **0.65** (`non_functional`),
  vor den Antworten vom 2026-12-31 0.55 (`edge_cases`).
- Abbruch: kein Sättigungs-Abbruch, sondern **Übersteuerung durch den Betreiber,
  2026-12-31**. Er hat die Zusammenfassung des Plans im Chat mit „passt“ bestätigt;
  festgehalten als „read-back confirmed“ im Kommentar an Issue #3460. Dort sind
  auch die abgeleiteten Punkte und die verbliebenen Lücken im Anforderungswert
  angenommen. `U_gate` bleibt unverändert unter `τ_high`.
- Zusammengefasst und bestätigt wurde: Eigene Ziele je Art und Phase, auf den
  Katalogwert zurücksetzbar und von jedem Leser genutzt. Werte weit vom Katalog
  werden mit Hinweis gespeichert. Die Ziele sind auf jeder Erfahrungsstufe
  sichtbar; PPFD, VPD und CO2 stehen im Dialog ab der Stufe `expert` oder über
  „Alle Felder anzeigen“. Auf eine eigene Frage: Neue Steuerprofile müssen Art
  und Phase nennen (D7).
- Die Bestätigung gilt dem Plan im Ganzen. Einzelheiten, die darin nicht genannt
  waren, etwa Schwellen und Feldformate, bleiben in der Liste `assumed`.
- Zerlegung in F-58, F-59 und F-60; diese Features sind `ready`.

### Gap matrix

| Dimension | Applicable | `c_d` | Uncertainty source | Evidence event |
|---|---|---|---|---|
| `functional` | yes | 0.8 | specification | Issue und vier Entscheidungen vom 2026-12-30 |
| `non_functional` | yes | 0.65 | specification | nicht gefragt; ein Resolver mit Guard-Test aus dem Issue |
| `constraints` | yes | 0.8 | specification | eine Quelle, nur geänderte Felder: entschieden |
| `domain_objects` | yes | 0.7 | interpretation | „Art + Phase“ als Art + Phasenname gelesen |
| `actors` | yes | 0.85 | specification | Rollen im Issue; Light-Modus abgeleitet |
| `acceptance_criteria` | yes | 0.7 | specification | Kriterien im Issue, als Entwurf bezeichnet |
| `edge_cases` | yes | 0.7 | specification | eigenes VPD-Ziel und Altbestand entschieden (D5, D6); Katalog-VPD bei eigenem Klima ist ein Vorschlag (R13) |
| `scope_boundaries` | yes | 0.8 | specification | erste Felder und Geltungsbereich entschieden |

## Requirements

### Werte und Herkunft

- **R1** — Ein eigener Wert SHALL für Garten + Art + Phase gelten. Die Phase wird über ihren Namen (`vegetative`) bestimmt, nicht über einen Schlüssel. So wirkt ein Wert bei Tomate nicht auf Paprika, auch wenn beide dieselbe Phasenfolge nutzen, und er gilt für Pflanzen mit und ohne Phasenfolge.
  - _dimension_: `domain_objects` · _status_: `confirmed` (Geltungsbereich), `assumed` (Name) · _source_: Entscheidung 2; Brücke im Beetplaner
- **R2** — Das System SHALL nur gesetzte Felder speichern, einen Datensatz je Garten, Art und Phase. Setzt der Garten den letzten Wert zurück, verschwindet der Datensatz.
  - _dimension_: `constraints` · _status_: `confirmed` · _source_: Entscheidung 3 (Löschen des leeren Datensatzes: `assumed`)
- **R3** — Die Pflanzenseite SHALL je Wert zeigen, ob er vom Garten oder aus dem Katalog stammt, den Katalogwert daneben, und einzeln oder insgesamt zurücksetzen lassen. Der Dialog SHALL sagen, dass der Wert für alle Pflanzen dieser Art in dieser Phase im Garten gilt.
  - _dimension_: `functional` · _status_: `confirmed` (Anzeige, Zurücksetzen), `assumed` (Satz im Dialog) · _source_: Issue
- **R4** — WHEN der Katalog für die Phase keinen oder keinen eindeutigen Wert hat, SHALL ein eigener Wert allein gelten und die Seite „kein Katalogwert“ zeigen. „Kein VPD-Ziel“ SHALL als eigener Wert wählbar und von „nicht gesetzt“ unterscheidbar sein.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Code-Befund
- **R5** — WHEN eine Phase umbenannt wird oder wegfällt, SHALL der eigene Wert erhalten bleiben und als „ohne passende Phase“ mit Löschmöglichkeit erscheinen; er wirkt nicht.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Folge aus R1

### Rollen und Trennung

- **R6** — `grower` und `lead` SHALL Werte setzen und zurücksetzen, `viewer` SHALL sie lesen. Zurücksetzen braucht keine `lead`-Rolle, weil der Katalogwert bleibt.
  - _dimension_: `actors` · _status_: `confirmed` (Schreiben, Lesen), `assumed` (Zurücksetzen) · _source_: Issue
- **R7** — Ein eigener Wert SHALL nie den Katalog ändern oder in einem anderen Garten erscheinen. Fremde Schlüssel und nicht sichtbare Arten SHALL mit 404 beantwortet werden.
  - _dimension_: `constraints` · _status_: `confirmed` · _source_: Issue
- **R8** — Im Light-Modus SHALL die Pflanzenseite die Gartenwerte ändern; der Katalog bleibt nur in der Stammdatenpflege änderbar.
  - _dimension_: `actors` · _status_: `assumed` · _source_: Code-Befund

### Grenzen, Tag und Nacht, VPD

- **R9** — Unmögliche Werte SHALL abgelehnt werden: PPFD 0–2000 µmol/m²/s, Beleuchtung 0–24 h, Temperatur −10–45 °C, Luftfeuchte 0–100 %, VPD 0–5 kPa, CO2 0–2000 ppm.
  - _dimension_: `constraints` · _status_: `assumed` · _source_: Grenzen beider Modelle; Temperatur nach unten erweitert, weil der Katalog Werte unter 5 °C hat
- **R10** — Werte weit vom Katalog SHALL gespeichert werden, mit Hinweis: PPFD und CO2 mehr als 25 % darüber oder 50 % darunter, Beleuchtung ab 2 h, Temperatur ab 5 °C, Luftfeuchte ab 15 Prozentpunkten, VPD ab 0,4 kPa Abweichung.
  - _dimension_: `functional` · _status_: `confirmed` (Hinweis statt Ablehnung), `assumed` (Schwellen; nach oben enger, weil zu viel schlimmer ist als zu wenig) · _source_: Issue
- **R11** — Tag und Nacht SHALL einzeln setzbar sein. Geprüft wird das geltende Paar aus eigenem und Katalogwert: Ist die Nacht nicht kühler als der Tag, SHALL das Speichern mit beiden Zahlen und ihrer Herkunft abgelehnt werden.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: `phase.py:73`
- **R12** — WHEN erst eine spätere Katalogänderung ein Paar ungültig macht, SHALL die Seite weiter funktionieren, die eigenen Werte unverändert lassen und auf den Widerspruch hinweisen.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Folge aus R2
- **R13** — Sobald der Garten Tagestemperatur, Tagesfeuchte oder VPD selbst setzt, SHALL das System den VPD aus Temperatur und Feuchte am Tag berechnen und bei mehr als 0,2 kPa Abstand beide Zahlen zeigen. Ein **eigenes** VPD-Ziel gilt dann trotzdem. Stammt das VPD-Ziel aus dem Katalog und nur Temperatur oder Feuchte vom Garten, gilt der niedrigere der beiden Werte. Ohne eigenen Wert bleibt der Katalog unverändert und ohne Hinweis. Gespeicherte Werte werden nie still umgerechnet. Gilt „kein VPD-Ziel“, wird nichts berechnet.
  - _dimension_: `edge_cases` · _status_: `confirmed` (eigenes Ziel gilt, Widerspruch wird gezeigt), `assumed` (Katalogfall, Schwelle) · _source_: D5; Regel „im Zweifel der niedrigere Wert“; `domain/calculators/vpd_calculator.py`

### Ein Resolver, Altbestand, Lebensdauer

- **R14** — Jeder Leser der Tabelle SHALL über den einen Resolver gehen, der je Feld geltenden Wert, Katalogwert und Herkunft liefert. Ein Guard-Test SHALL scheitern, wenn anderer Code `requirement_profiles` oder `requires_profile` liest; ausgenommen ist nur die Katalogpflege.
  - _dimension_: `non_functional` · _status_: `confirmed` · _source_: Issue
- **R15** — Der Resolver SHALL die Phase für Pflanzen mit und ohne Phasenfolge finden. Dafür SHALL er die Regel `growth_phase_of` aus #3477 nutzen und keine zweite einführen.
  - _dimension_: `functional` · _status_: `assumed` · _source_: Code-Befund; für Katalogwerte bereits umgesetzt
- **R16** — `PhaseControlProfile` SHALL die sechs Zielgrößen aus dieser Quelle nehmen und dafür Art und Phase nennen. Eigene Felder behält es nur für die Geräteseite (Dimmer, Übergangstage, Bewässerungstakt und Ähnliches). Liegt ein Ziel außerhalb dessen, was es zulässt (etwa unter 5 °C), lehnt es das Zuordnen ab. Vorhandene Zeilen SHALL wie bisher lesbar, änderbar und löschbar bleiben, bis jemand Art und Phase ergänzt; von da an SHALL die Schnittstelle direkte Zielwerte mit einer Erklärung ablehnen. Neue Profile SHALL Art und Phase schon beim Anlegen nennen; fehlt eines, SHALL die Schnittstelle das Anlegen mit einer Erklärung ablehnen.
  - _dimension_: `constraints` · _status_: `confirmed` (eine Quelle, Altbestand, Ablehnung, neue Profile), `assumed` (Rest) · _source_: Entscheidung 1; D6; D7
- **R17** — Eigene Werte SHALL im Garten-Export stehen, beim Import wiederkommen und mit dem Garten gelöscht werden. Beim Umzug in eine andere Installation SHALL die Art über ihren Namen gefunden werden (`tenant-import-natural-keys.md`, #3393). Wird eine eigene Art des Gartens gelöscht, gehen ihre Werte mit.
  - _dimension_: `functional` · _status_: `confirmed` (Export, Import, Löschen), `assumed` (Rest) · _source_: Issue
- **R18** — Der Datensatz SHALL keinen Namen und kein Konto speichern, nur den Zeitpunkt der Änderung.
  - _dimension_: `non_functional` · _status_: `assumed` · _source_: Datensparsamkeit, REQ-025
- **R19** — Die Kriterien des Issues SHALL gelten, ergänzt um: der eigene Wert gilt für Pflanzen mit und ohne Phasenfolge (R15), zwei Arten mit derselben Folge bleiben getrennt (R1), eine Katalogkorrektur erreicht jedes nicht gesetzte Feld (R2). REQ-003, REQ-005, REQ-018, REQ-024, Nutzerdoku (DE/EN) und API-Referenz werden angepasst, die Spezifikation zuerst.
  - _dimension_: `acceptance_criteria` · _status_: `assumed` · _source_: Issue

## Surviving assumptions / open risks

- **REQ-003 nennt engere Grenzen als der Code** (VPD 0,2–2,5 kPa, `REQ-003` Zeile
  1356); der Seed-Katalog reicht bis 3,5 kPa. R9 folgt dem Code; die
  Spezifikation muss das angleichen.
- **Die Schwellen in R10 sind Setzungen**, nicht aus Quellen belegt.
- **Der VPD ist als Tageswert gelesen.** Es gibt nur ein VPD-Ziel je Phase.
- **Nicht geprüft:** ob es in der Produktion `PhaseControlProfile`-Zeilen gibt
  oder jemand die Schnittstelle nutzt; ob Arten mit mehreren Lebenszyklen
  vorkommen (dann gilt R4).
- **Doku und REQ-005 versprechen mehr, als es gibt:** Warnungen gegen das
  VPD-Ziel (`docs/de/guides/vpd-optimization.md:157`) und Alarmschwellen aus
  `PhaseControlProfile` (REQ-005 Zeile 1405, 1928). F-58 berichtigt die Texte.
- **Skripte, die Steuerprofile anlegen,** scheitern ab dem Update mit F-60, bis
  sie Art und Phase senden (D7). Versionshinweise und API-Referenz sagen es.

## Entscheidungen

Betreiber, Kommentare an Issue #3460. Keine Betreiberfrage dieses Artefakts ist
mehr offen.

- **2026-12-30:** (1) eine Quelle je Garten, `PhaseControlProfile` nimmt seine
  Werte daraus; (2) Geltung Art + Phase im Garten; (3) nur geänderte Felder
  speichern; (4) zuerst PPFD, Beleuchtungsdauer, Temperatur, Feuchte, VPD, CO2.
- **2026-12-31, D5 — Widerspricht ein eigenes VPD-Ziel den Zielen für Temperatur
  und Luftfeuchte,** gilt das eigene Ziel, und der Widerspruch wird angezeigt.
  Der Entwurf hatte den niedrigeren Wert empfohlen; er gilt nur noch für den
  Katalogfall in R13. (R13)
- **2026-12-31, D6 — Vorhandene `PhaseControlProfile`-Zeilen** bleiben, bis Art
  und Phase ergänzt sind. Von da an lehnt die Schnittstelle direkte Zielwerte ab;
  Skripte müssen angepasst werden. (R16)
- **2026-12-31, D7 — Neue Steuerprofile** müssen Art und Phase nennen. Skripte,
  die sie über die Schnittstelle anlegen, müssen beides ergänzen. (R16)
- **2026-12-31 — Rückspiegelung bestätigt** („passt“), einschließlich der
  abgeleiteten Punkte; verbliebene Lücken im Anforderungswert sind angenommen.

Umsetzung: Roadmap R-30 mit F-58, F-59 und F-60.
