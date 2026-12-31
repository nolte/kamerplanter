# Requirements — Eigene Klima- und Lichtziele je Phase (#3460)

<!--
Aufbau nach spec/project/requirements-elicitation/ und nach dem Muster von
project/requirements/dashboard-templates.md.

Kein Interview: Der Betreiber hat am 2026-12-30 die vier offenen Punkte aus
Issue #3460 entschieden. `confirmed` ist nur, was dort oder im Issue steht; alles
Übrige ist ein Vorschlag und `assumed`. Eine Rückspiegelung (teach-back) steht aus.

`c_d` ist ein Unsicherheits-Proxy, aus der Beleglage geschätzt, nicht aus einem
Selbstkonsistenz-Lauf.

Code-Stand der Anker: develop `cde386476`, gelesen am 2026-12-31. Kein Test und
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
- **Auf der Pflanzenseite fehlen die Ziele heute für Pflanzen mit Phasenfolge.**
  Die Seite fragt mit dem Schlüssel des Folgen-Eintrags
  (`pages/pflanzen/PlantInstanceDetailPage.tsx:2121-2127`), gesucht wird aber
  eine Wachstumsphase (`data_access/arango/lifecycle_repository.py:333`). Aus dem
  Code abgeleitet, nicht ausprobiert. Der Beetplaner löst es über den
  **Phasennamen**, wenn genau eine Wachstumsphase der Art so heißt
  (`data_access/arango/garden_plan_repository.py:903-947`).
- **`PhaseControlProfile`** (`domain/models/actuator.py:265-302`) hat eigene
  Zielwerte, nennt aber weder Art noch Phase, nur einen freien Namen. Keine
  Oberfläche; `apply` schreibt nur eine Verknüpfung zum Standort
  (`data_access/arango/actuator_repository.py:359-360`), und kein gefundener Code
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
| Pflanzenseite | `api/v1/profiles/router.py:42-49` → `domain/services/phase_service.py:318` → `lifecycle_repository.py:333`; Frontend `api/endpoints/phases.ts:136-140`, `pages/pflanzen/ProfilesSection.tsx:51` | Resolver, über eine Garten-Route |
| Beleuchtungshinweise im Beetplaner | `garden_plan_repository.py:942-961` → `domain/services/garden_resource_service.py:423-424` → `domain/engines/tent_rules_engine.py` | Resolver; ein eigener Wert gilt als belegt |
| Gießvorschlag | `domain/services/watering_service.py:461-464`, nur die Gießmenge | Resolver; Ergebnis ändert sich vorerst nicht |
| `PhaseControlProfile` | `domain/services/actuator_service.py:640-662` | Resolver (Entscheidung 1) |
| Katalogpflege | `pages/pflanzen/GrowthPhaseListSection.tsx:379`, `ProfileEditDialog.tsx`, `phase_service.py:324-354`, Seeds und Migrationen | bleibt am Katalog (Ausnahme) |

**Keine Leser**, anders als das Issue annimmt: VPD- und Lichtrechner
(`api/v1/calculations/router.py:66-88`, nur die Eingaben und feste Bereiche je
Phase), Phasenwechsel (`tasks/phase_transitions.py`), MCP (nur der
Photoperiodentyp, `mcp_server/tools/phases.py:148`, `:364`),
`kamerplanter-ha` (nur Beschriftungen) und `kamerplanter-android` (nur die
mitgelieferte API-Beschreibung).

## Understanding KPI

- Schwellen `τ_low = 0.4`, `τ_high = 0.8`. `U_gate` = **0.55** (`edge_cases`).
- Abbruch: kein Sättigungs-Abbruch. Die Bestätigung dieses Entwurfs ist die
  fehlende Rückspiegelung; vorher keine Zerlegung in Features.

### Gap matrix

| Dimension | Applicable | `c_d` | Uncertainty source | Evidence event |
|---|---|---|---|---|
| `functional` | yes | 0.8 | specification | Issue und vier Entscheidungen vom 2026-12-30 |
| `non_functional` | yes | 0.65 | specification | nicht gefragt; ein Resolver mit Guard-Test aus dem Issue |
| `constraints` | yes | 0.8 | specification | eine Quelle, nur geänderte Felder: entschieden |
| `domain_objects` | yes | 0.7 | interpretation | „Art + Phase“ als Art + Phasenname gelesen |
| `actors` | yes | 0.85 | specification | Rollen im Issue; Light-Modus abgeleitet |
| `acceptance_criteria` | yes | 0.7 | specification | Kriterien im Issue, als Entwurf bezeichnet |
| `edge_cases` | yes | 0.55 | specification | VPD-Widerspruch und Altbestand offen (E1, E2) |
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
- **R13** — Sobald der Garten Tagestemperatur, Tagesfeuchte oder VPD selbst setzt, SHALL das System den VPD aus Temperatur und Feuchte am Tag berechnen und bei mehr als 0,2 kPa Abstand beide Zahlen zeigen. Welche gilt, regelt E1. Ohne eigenen Wert bleibt der Katalog unverändert und ohne Hinweis. Gespeicherte Werte werden nie still umgerechnet. Gilt „kein VPD-Ziel“, wird nichts berechnet.
  - _dimension_: `edge_cases` · _status_: `assumed` · _source_: Code-Befund Katalog; `domain/calculators/vpd_calculator.py`

### Ein Resolver, Altbestand, Lebensdauer

- **R14** — Jeder Leser der Tabelle SHALL über den einen Resolver gehen, der je Feld geltenden Wert, Katalogwert und Herkunft liefert. Ein Guard-Test SHALL scheitern, wenn anderer Code `requirement_profiles` oder `requires_profile` liest; ausgenommen ist nur die Katalogpflege.
  - _dimension_: `non_functional` · _status_: `confirmed` · _source_: Issue
- **R15** — Der Resolver SHALL die Phase für Pflanzen mit und ohne Phasenfolge finden, damit die Pflanzenseite ihre Ziele zeigt.
  - _dimension_: `functional` · _status_: `assumed` · _source_: Code-Befund; ohne das wäre das erste Kriterium des Issues nicht erfüllbar
- **R16** — `PhaseControlProfile` SHALL die sechs Zielgrößen aus dieser Quelle nehmen und dafür Art und Phase nennen. Eigene Felder behält es nur für die Geräteseite (Dimmer, Übergangstage, Bewässerungstakt und Ähnliches). Liegt ein Ziel außerhalb dessen, was es zulässt (etwa unter 5 °C), lehnt es das Zuordnen ab. Vorhandene Zeilen regelt E2.
  - _dimension_: `constraints` · _status_: `confirmed` (eine Quelle), `assumed` (Rest) · _source_: Entscheidung 1
- **R17** — Eigene Werte SHALL im Garten-Export stehen, beim Import wiederkommen und mit dem Garten gelöscht werden. Beim Umzug in eine andere Installation SHALL die Art über ihren Namen gefunden werden (`tenant-import-natural-keys.md`, #3393). Wird eine eigene Art des Gartens gelöscht, gehen ihre Werte mit.
  - _dimension_: `functional` · _status_: `confirmed` (Export, Import, Löschen), `assumed` (Rest) · _source_: Issue
- **R18** — Der Datensatz SHALL keinen Namen und kein Konto speichern, nur den Zeitpunkt der Änderung.
  - _dimension_: `non_functional` · _status_: `assumed` · _source_: Datensparsamkeit, REQ-025
- **R19** — Die Kriterien des Issues SHALL gelten, ergänzt um: eine Pflanze mit Phasenfolge zeigt Ziele (R15), zwei Arten mit derselben Folge bleiben getrennt (R1), eine Katalogkorrektur erreicht jedes nicht gesetzte Feld (R2). REQ-003, REQ-005, REQ-018, REQ-024, Nutzerdoku (DE/EN) und API-Referenz werden angepasst, die Spezifikation zuerst.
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

## Offene Entscheidungen

- **E1 — Welcher VPD gilt, wenn das eigene VPD-Ziel nicht zu Temperatur und
  Luftfeuchte passt?** Beispiel: Ziel 1,4 kPa, aber 24 °C und 65 % ergeben 1,0.
  - **Empfehlung:** der niedrigere, hier 1,0, nach deiner Regel „im Zweifel der
    niedrigere Wert“. Beide Zahlen bleiben sichtbar, mit dem Hinweis, welche
    Luftfeuchte zum eigenen Ziel passen würde.
  - **Folge:** Pflanzen bekommen keinen zu trockenen Zielwert. Ein höheres
    eigenes Ziel wirkt aber erst, wenn auch Temperatur oder Feuchte angepasst
    sind. Niedriger VPD heißt feuchtere Luft, und die erhöht in der Blüte das
    Schimmelrisiko: „Niedriger“ ist hier nicht immer die sichere Seite.
  - **Alternative:** Das selbst gesetzte VPD-Ziel gilt immer, der Widerspruch
    erscheint nur als Hinweis. Das folgt dem Grower, lässt aber zwei Ziele
    stehen, die nicht zugleich erreichbar sind.
- **E2 — Was geschieht mit vorhandenen Steuerprofilen (`PhaseControlProfile`)?**
  Sie lassen sich nur über die Programmierschnittstelle anlegen und steuern heute
  nach allem, was im Code zu finden ist, nichts. Sie nennen weder Art noch Phase,
  lassen sich also nicht automatisch zuordnen.
  - **Empfehlung:** behalten und als „nicht zugeordnet“ lesbar und löschbar
    lassen. Erst wenn jemand Art und Phase ergänzt, kommen die Ziele aus der neuen
    Quelle. Zielwerte direkt in ein Steuerprofil zu schreiben, lehnt die
    Schnittstelle dann mit einer Erklärung ab.
  - **Folge:** Nichts geht verloren und nichts wird geraten. Wer die
    Schnittstelle heute nutzt, muss sein Skript anpassen.
  - **Alternative:** vorhandene Profile mit der Umstellung löschen. Das ist
    einfacher, aber die Werte sind weg.
