# Agrarbiologisches Review: REQ-037 v1.5 — Kulturkoeffizient nach Pflanzentyp und Saisonstufe (F-36)

**Datum:** 2026-12-11
**Verfasser:** Agent `agrobiology-requirements-reviewer` (nur lesend); abgelegt von der umsetzenden Sitzung. Der Abschnitt „Umgang mit den Befunden“ am Ende stammt von der umsetzenden Sitzung, nicht vom Review.
**Geprüfter Stand:** Arbeitsbaum auf `7a877646e`, nicht committete Änderung an REQ-037. Gelesen:

- `spec/req/REQ-037_Evapotranspiration-Bewaesserung.md`, §2.1, §2.2, §3.2 (Stand vor der Einarbeitung der Befunde; die Zeilennummern unten beziehen sich auf diesen Stand)
- `project/features/species-kc-plant-type-stage.md` (acceptance-1 bis -9, Hooks, „Vor dem Start 2026-12-11“ mit der Tabelle 12, „Betreiberentscheidungen“)
- `src/backend/app/domain/engines/phase_role_map.py`

**Quellenlage:** Das Review hatte kein Netz. Die FAO-56-Zahlen sind **gegen die abgelegte Ablesung vom 2026-12-11** geprüft (Feature-Datei, Abschnitt „Vor dem Start 2026-12-11“), **nicht gegen die FAO-Seite selbst**. Die Ablesung gilt hier als geprüfte Quelle. Alles, was darüber hinausgeht, stammt aus dem Fachwissen des Reviews und trägt den Tag „NICHT VERIFIZIERT“, wo die Drei-Quellen-Regel nicht erfüllt ist (Abschnitt „Offene Recherchepunkte“).

## Gesamturteil: freigegeben mit Auflagen

Die drei neuen Tabellenzeilen stimmen Zahl für Zahl mit der Ablesung überein, und die Hinweise zu den Einzelzeilen sind konsistent. Die 17 Kernrollen sind vollständig und ohne Doppelung zugeordnet. Die Zuordnung ist als Näherung tragfähig.

Drei Auflagen:

- **A1:** Die Folge der Ruhephasen-Regel ist fachlich invertiert und nicht benannt (F-01).
- **A2:** Die Reichweite des Vermerks `open_field_kc` ist zu eng (F-02, F-03).
- **A3:** Die bekannten Grenzen decken die Randphasen der mehrjährigen Typen nicht ab (F-04).

Kein kritischer Befund. Die Auflagen sind Textänderungen und verlangen keine Werteänderung.

## 1. Die 17 Kernrollen

Maßstab ist FAO-56 Kapitel 6. Die Abschnitte folgen dort der Bodenbedeckung: Anfang bis etwa 10 %, Entwicklung bis zur vollen Bedeckung, Mitte bis zum Reifebeginn, Spät bis zur Ernte oder Seneszenz (Fachwissen, nicht netz-verifiziert, R-001). Die Kernrollen beschreiben dagegen Entwicklungsrollen, keine Bodenbedeckung. Jede Zuordnung ist deshalb eine Näherung über die typische Pflanzengröße.

| Kernrolle | Stufe laut Spec | Urteil |
|---|---|---|
| `germination` | initial | plausibel; entspricht dem FAO-Anfangsabschnitt |
| `seedling` | initial | plausibel |
| `rooting` | initial | plausibel; Stecklinge stehen meist unter Anzuchtbedingungen, die Stufe ist dort ohnehin bedeutungslos |
| `hardening_off` | initial | plausibel für Jungpflanzen; keine FAO-Zuordnung (gebunden an die Pflanzengröße) |
| `acclimatization` | initial | wie `hardening_off`; bei einer ausgewachsenen zugekauften Pflanze zu niedrig (F-04) |
| `repotting_recovery` | initial | wie `acclimatization`; bei Gehölzen im Kübel unterschätzt `initial` den Bedarf stark (`tree` 0,50 statt 1,20). Das Argument „Wurzelverlust nach dem Umtopfen“ stützt einen niedrigeren Wert nur halb: Das Laub verdunstet weiter. |
| `bud_break` | initial | gut vertretbar. Bei laubabwerfenden Typen beginnt FAO-56 den Anfangsabschnitt mit dem Austrieb (Tab. 11, NICHT VERIFIZIERT, R-002). Die Gruppe f der Erdbeere trägt den Zusatz „with winter dormancy and initially bare or mulched soil“; das passt zu `initial` beim Neuaustrieb. |
| `vegetative` | mid | bekannte Grenze (fehlende Entwicklungsphase), korrekt benannt; bei mehrjährigen Typen größer (F-04) |
| `active_growth` | mid | plausibel; gleiche Grenze wie `vegetative` |
| `maintenance` | mid | plausibel für einen etablierten Bestand (Rasen, Dauerkultur) |
| `bolting` | mid | plausibel; Schossen setzt am geschlossenen Bestand ein. Bei frühem Schossen am kleinen Bestand ist `mid` zu hoch, aber nicht zu niedrig. |
| `flowering` | mid | für einjährige Fruchtkulturen plausibel. Für Obstbäume und Beerensträucher fachlich zu hoch: Die Blüte liegt vor der Vollbelaubung (F-04). |
| `fruit_development` | mid | plausibel; auch `tuber_formation` (Knollenbildung am vollen Bestand) |
| `ripening` | late einjährig / mid mehrjährig | siehe unten |
| `senescence` | late | plausibel für Einjährige; bei Laubgehölzen gilt Fußnote 18 (F-04) |
| `flushing` | late | plausibel als Endphase der Kultur; praktisch nur im Zelt- oder Hydro-Kontext relevant, folgenarm |
| `dormancy` | keine | Ergebnis fachlich problematisch (F-01) |

**`ripening` je Typ.**

- **Einjährige → late:** plausibel; FAO-Reife ist der Spätabschnitt. Bei Dauerernte (Tomate, Gurke, Zucchini, mehrfach beerntete Buschbohne) steht der Bestand in der Reife aber voll belaubt; (mid + late) / 2 unterschätzt dort um etwa 10 bis 15 % (NICHT VERIFIZIERT, R-005). Tolerierbar, Hinweis F-09.
- **Mehrjährige → mid:** plausibel; die Fruchtreife von Kernobst und Beeren fällt in die FAO-Hauptsaison. Als „Festlegung ohne Quelle“ richtig gekennzeichnet.
- **`strawberry` → mid:** plausibel (Ernte über Wochen am vollen Bestand).
- **`lawn` → mid:** folgenlos, Rasen reift nicht.
- **Zählung:** 8 einjährige und 5 mehrjährige Typen ergeben 13.

**`juvenile` → `vegetative` → mid:** vertretbar mit der bekannten Grenze; in der Jugendphase ist der Bestand nicht geschlossen, `mid` überschätzt (F-06).

**Erweiterte Namen:** korrekt zugeordnet (`establishment` → initial, `sprouting` → initial, `tuber_formation` → mid, `corm_ripening` → late, Ruhephasen → keine Stufe); stimmt mit `_EXTENDED_TO_CORE` überein. `CORE_PHASES` hat 17 Mitglieder, die Tabelle nennt dieselben 17.

## 2. Rechenregel der Spätstufe und „unbekannte Phase → mid“

**(mid + late) / 2:** Bei linearem Abfall von `mid` auf Kc end über die gesamte Spätphase ist der Phasenmittelwert genau (mid + late) / 2. Der Fehler liegt woanders: Die Grenzen der Kamerplanter-Phase fallen nicht mit der FAO-Spätphase zusammen, und der Wert wird über die ganze Phase konstant angesetzt (als Grenze benannt). Die Beispiele `legumes` 0,975 und `berry` 0,775 sind rechnerisch richtig.

**Unbekannte Phase → mid:** als Sicherheitsrichtung gegen Unterversorgung vertretbar. Der Satz „führt nie zu einer zu niedrigen Empfehlung“ ist als Gesamtaussage irreführend: `mid` ist in jeder Zeile der höchste Wert (bei `lawn` gleichauf mit `late`), aber „zu hoch“ ist bei Gefäßen kein harmloser Fehler (Staunässe, Wurzelfäule; F-06). Der Vermerk `stage_assumed` macht den Fall sichtbar.

## 3. Die drei neuen Zeilen gegen die abgelegte Ablesung vom 2026-12-11

| Zeile | Spec §2.1 | Ablesung | Befund |
|---|---|---|---|
| `cucurbits` | 0,50 / 1,00 / 0,80; „c. Vegetables - Cucumber Family (Cucurbitaceae)“ | Zeile c: 0,5 / 1,00 / 0,80 | stimmt (Wert und Zeilenname) |
| `legumes` | 0,50 / 1,05 / 0,90; „e. Legumes (Leguminosae): Beans, green“ | Beans, green: 0,5 / 1,05 (Fußnote 2) / 0,90 | stimmt |
| `strawberry` | 0,40 / 0,85 / 0,75; „f. Perennial Vegetables (with winter dormancy and initially bare or mulched soil): Strawberries“ | Strawberries: 0,40 / 0,85 / 0,75 | stimmt (Wert und Gruppenname) |

Hinweise zu Einzelzeilen, Zahl für Zahl an der Ablesung geprüft, alle stimmen: Gurke Frischmarkt 0,60 / 1,00 / 0,75; Zucchini mid 0,95 / late 0,75; Wassermelone initial 0,40 / late 0,75; Cantaloupe mid 0,85 / late 0,60; „Sweet Melons“ mid 1,05 / late 0,75; Gruppenzeile der Hülsenfrüchte 0,40 / 1,15 / 0,55; frische Erbse und Dicke Bohne 0,50 / 1,15 / 1,10; Sojabohne late 0,50; Linse late 0,30; „Beans, dry and Pulses“ late 0,35; Stangenbohne 1,15 statt 1,05 (Fußnote 2); Gruppenzeile f 0,50 / 1,00 / 0,80.

**„Beans, green“ für `legumes`:** Gegenüber den Frischzeilen von Erbse und Dicker Bohne liegt der Ansatz in `mid` etwa 9 % niedriger (1,05 gegen 1,15) und im Spätmittel etwa 13 % niedriger (0,975 gegen 1,125). Gegenüber Sojabohne und Linse ist der Spätwert zu hoch, der Hauptsaisonwert etwa 9 % zu niedrig. Die Abweichungen liegen innerhalb der üblichen Unsicherheit einzelner Kc-Werte und der nicht angewandten Klima- und Höhenkorrektur. Für den Hausgarten vertretbar, mit dem Hinweis, der in der Spec steht. Offen ist die Abgrenzung zu `green_manure` (F-10).

## 4. Geltungsbereich

- **Gewächshaus und Balkon:** Die Werte sind Freilandwerte. Der Vermerk `open_field_kc` hängt nur am Ortstyp Gefäß, nicht am Standort; ein Beet im Gewächshaus rechnet mit Freiland-Kc ohne Vermerk (F-02).
- **Gefäße:** Vermerk sinnvoll, Begründung stimmt.
- **Zelt-Orte ausgenommen:** vertretbar; die Regel (auch Orte unter einem `tent`) ist konsistent.
- **`room` / `building` mit Typ-Tabelle ohne Vermerk:** problematisch, weil ein Raum dem Außenwetter nicht folgt (F-03).
- **Ruhephasen ohne Typ-Kc:** Die Folge (Beerenstrauch in Winterruhe 1,05 statt `initial` 0,30) ist physiologisch das Gegenteil des Sachverhalts (F-01).

## 5. Befundliste

| Nr. | Schwere | Befund | Vorschlag des Reviews |
|---|---|---|---|
| F-01 | wichtig | In `dormancy` entfällt der Typ-Kc; die Kaskade fällt auf den Kategoriewert (bei `outdoor_vegetable` 1,05), der über `initial` jedes Typs liegt. Ein laubloser Strauch verdunstet fast nichts (Fußnote 18: etwa 0,20 auf kahlem Boden). Bei `dry_storage` entsteht ein Bedarf für eine Pflanze ohne Wasseraufnahme. | Folge in der Spec benennen; als Folgeschritt einen Kc in der Ruhe nicht über `initial` vorsehen. Eine echte Korrektur ändert Entscheidung B und gehört dem Betreiber. |
| F-02 | wichtig | `open_field_kc` hängt am Gefäß; das Freilandklima-Argument gilt für den ganzen Standort `greenhouse` (NICHT VERIFIZIERT, R-003). | Vermerk auch am Standort `greenhouse` setzen; die zwei Gründe (Gefäß, Klima) getrennt benennen. |
| F-03 | wichtig | `room` / `building` an einem wetterrelevanten Standort rechnen mit der Typ-Tabelle ohne Vermerk (Festlegung 15), obwohl ein Raum dem Außenwetter nicht folgt. | Den Zelt-Orten gleichstellen, mindestens `open_field_kc` setzen. |
| F-04 | wichtig | Bei `tree`, `berry`, `shrub` springt der Kc nach dem Austrieb über Blüte oder Aktivwuchs direkt auf `mid`; die Blüte liegt vor der Vollbelaubung. `senescence` rechnet bei Laubgehölzen mit (1,20 + 0,95) / 2 = 1,075, obwohl Fußnote 18 nach dem Laubfall 0,20 bis 0,80 nennt. | Als bekannte Grenze aufnehmen. |
| F-05 | Hinweis | Die Herkunft „Review 2026-12-10“ in der Stufentabelle ist nicht belegbar: Der Bericht liegt nicht unter `spec/analysis/`, seine Zahlen stammten nach der Feature-Datei aus dem Gedächtnis. | Auf diesen Bericht verweisen; `hardening_off`, `acclimatization`, `repotting_recovery`, `maintenance` als Näherung über die Pflanzengröße kennzeichnen. |
| F-06 | Hinweis | „nie zu niedrig“ sagt nur die halbe Wahrheit (Überschätzung in Gefäßen, `lawn` gleichauf). | Satz präzisieren. |
| F-07 | Hinweis | Fußnote 2 gilt auch für Gurke (1,15) und Erbse (1,20), nicht nur für Stangenbohnen. | Ergänzen. |
| F-08 | Hinweis | „nähert … an“ ist zu schwach: Bei linearem Abfall ist das Mittel der Phasenmittelwert; der Fehler entsteht durch den konstanten Ansatz. | Satz präzisieren. |
| F-09 | Hinweis | Dauerernter stehen in `ripening` voll belaubt. | Hinweis aufnehmen. |
| F-10 | Hinweis | Abgrenzung `legumes` gegen `green_manure` fehlt (Klee, Wicke, Lupine, Luzerne). | Regel aufnehmen (Festlegung der Planung, nicht FAO). |
| F-11 | Hinweis | Der Satz „`vegetable_fruit` gilt für Nachtschattengewächse“ steht im Absatz zu `cucurbits`. | Verschieben oder streichen. |

## Bekannte Grenzen (nicht beanstandet)

- Keine Entwicklungsphase, keine Interpolation; `vegetative` = `mid` überschätzt junge Bestände.
- Keine Klima- und Wuchshöhenkorrektur.
- Quellenrecherche der unbelegten Zeilen (`herb`, `cannabis`, `shrub`, `green_manure`).
- `vegetable_leafy` enthält Möhre und Zwiebel (Umbenennung offen).
- Kein Vorrang des Phasen-Kc im Sequenzmodell; Indoor-Bedarf.
- Nur erwähnt: Im Gewächshaus erreicht der Regen den Bestand nicht; das betrifft die Niederschlagsanrechnung (F-29 / F-31), nicht diesen Gegenstand.

## Offene Recherchepunkte — Verifizierung ausstehend

| Nr. | Aussage | Verfügbare Quelle | Fehlend |
|---|---|---|---|
| R-001 | FAO-56-Abschnitte nach Bodenbedeckung, lineare Interpolation in der Spätphase | FAO-56 Kap. 6 (Allen et al. 1998), Fachwissen | zwei unabhängige Quellen; nicht netz-geprüft |
| R-002 | Bei laubabwerfenden Obstbäumen beginnt der Anfangsabschnitt am Austrieb; lange Entwicklungsphase | FAO-56 Tab. 11 / 12 (aus dem Gedächtnis) | Zahlen nicht geprüft; zweite und dritte Quelle |
| R-003 | Im Gewächshaus liegt ET0 deutlich unter dem Außenwert; Freiland-Kc dort nicht übertragbar | nur Fachwissen | alle drei Quellen |
| R-004 | Kc end nach dem Laubfall 0,20 bis 0,80 | abgelegte Ablesung, Fußnote 18 | zwei weitere Quellen |
| R-005 | Dauerernter: Unterschätzung um bis zu 15 %; Gefäß-Kc weicht vom Freiland-Kc ab | nur Fachwissen | alle drei Quellen |

Die Befunde F-01 bis F-04 sind in ihrer Richtung physiologisch unstrittig, die Größenordnungen aber nicht aus drei Quellen belegt.

## Nicht gelesen

Das Netz (FAO-56 an der Quelle); REQ-037 außerhalb von Kopf, §2.1, §2.2 und §3.2; die älteren Konsistenzblöcke der Feature-Datei; Code außer `phase_role_map.py`; Seed-Daten, Steckbriefe, Tests; REQ-003 (die Bedeutung von `maintenance`, `acclimatization` und `repotting_recovery` ist aus den Rollennamen abgeleitet). Kein Test gelaufen.

## Umgang mit den Befunden (umsetzende Sitzung, 2026-12-11)

| Nr. | Ergebnis |
|---|---|
| F-01 | **Eingearbeitet als Text.** REQ-037 §2.1 nennt bei „Ruhephasen haben keine Stufe“ die Folge mit dem Beispiel 1,05 statt 0,30, Fußnote 18, `dry_storage` und den offenen Folgeschritt. Kein Wert geändert: Die Regel ist Betreiberentscheidung B vom 2026-12-10. |
| F-02 | **Nicht umgesetzt, als bekannte Grenze benannt** (REQ-037 §3.2). acceptance-8 von F-36 bindet den Vermerk an das Gefäß und verlangt für ein Beet „ohne Vermerk“; eine Ausweitung auf den Standort `greenhouse` ändert das Kriterium und ist eine Entscheidung des Betreibers. |
| F-03 | **Nicht umgesetzt, als bekannte Grenze benannt** (REQ-037 §3.2). `room` / `building` ist die widerrufbare Festlegung (15) der Planung, dem Betreiber am 2026-12-11 vorgelegt; sie zu ändern ist eine Entscheidung des Betreibers. |
| F-04 | **Eingearbeitet:** neue bekannte Grenze „Randphasen der mehrjährigen Typen“ in §2.1, einschließlich `hardening_off` / `acclimatization` / `repotting_recovery` bei ausgewachsenen Pflanzen. |
| F-05 | **Eingearbeitet:** Die Spalte „Herkunft“ nennt die Betreiberentscheidung A vom 2026-12-10 statt eines nicht abgelegten Reviews; der Vorspann der Tabelle sagt, dass die Zuordnung eine Näherung über die Pflanzengröße ist, und verweist auf diesen Bericht. |
| F-06 | **Eingearbeitet** (Satz zur angenommenen Stufe präzisiert). |
| F-07 | **Eingearbeitet** für Gurke (1,15) und Erbse (1,20); beide Zahlen stehen in der abgelegten Ablesung (Fußnote 2). |
| F-08 | **Eingearbeitet**, ohne Gleichungsnummer: Die Nummer ist nicht an der Quelle geprüft (R-001). |
| F-09 | **Eingearbeitet** ohne Prozentzahl: Die Größenordnung ist nicht belegt (R-005). |
| F-10 | **Eingearbeitet** als Festlegung der Planung: Gründüngungs-Leguminosen tragen `green_manure`; `legumes` gilt für Hülsenfrüchte als Gemüse oder Körnerfrucht. Sojabohne und Linse tragen `legumes`; die Überschätzung ihrer Spätstufe steht im Hinweis zur Zeile. |
| F-11 | **Eingearbeitet:** Satz gestrichen. |

Die Recherchepunkte R-001 bis R-005 sind nicht bearbeitet; kein Text in REQ-037 stützt sich auf eine der dort offenen Zahlen.

## Nachtrag 2026-12-11: Prüfung der Tabellenzahlen an der Quelle

Das Review selbst hatte kein Netz (siehe „Quellenlage“). Die Prüfung an der Quelle ist deshalb hier nachgetragen. Sie stammt nicht vom Reviewer, sondern aus dem Abschluss von F-36.

Quelle: FAO Irrigation and Drainage Paper 56, Kapitel 6, Tabelle 12, roh geladen am 2026-12-11 von <https://www.fao.org/4/X0490E/x0490e0b.htm>. Gegen die geladene Seite gehalten sind alle neun Zeilen von `KC_DEFAULTS`, die eine Quellzeile nennen:

| Pflanzentyp | Zeile in Tabelle 12 | Kc ini / mid / end der Quelle | Code und REQ-037 §2.1 |
|---|---|---|---|
| `vegetable_leafy` | a. Small Vegetables | 0,7 / 1,05 / 0,95 | gleich |
| `vegetable_fruit` | b. Vegetables - Solanum Family (Solanaceae) | 0,6 / 1,15 / 0,80 | gleich |
| `cucurbits` | c. Vegetables - Cucumber Family (Cucurbitaceae) | 0,5 / 1,00 / 0,80 | gleich |
| `vegetable_root` | d. Roots and Tubers | 0,5 / 1,10 / 0,95 | gleich |
| `legumes` | e. Legumes: Beans, green | 0,5 / 1,05 / 0,90 | gleich |
| `strawberry` | Strawberries | 0,40 / 0,85 / 0,75 | gleich |
| `berry` | m. Grapes and Berries: Berries (bushes) | 0,30 / 1,05 / 0,50 | gleich |
| `tree` | n. Fruit Trees: Apples, Cherries, Pears - active ground cover, killing frost | 0,50 / 1,20 / 0,95 | gleich |
| `lawn` | j. Forages: Turf grass - cool season | 0,90 / 0,95 / 0,95 | gleich |

Nicht an der Quelle geprüft, weil Tabelle 12 keine Zeile dafür nennt: `herb`, `cannabis`, `shrub`, `green_manure`. REQ-037 führt diese vier als Werte ohne Quelle. Die Recherchepunkte R-001 bis R-005 bleiben offen.
