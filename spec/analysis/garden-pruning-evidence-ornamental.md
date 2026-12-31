# Belege für Schnittdaten: Ziersträucher, Heckengehölze, Clematis und Rosen

Stand: 2026-12-30. Die Datei prüft die Ausgangswerte aus `src/backend/app/migrations/seed_data/pruning_profiles.yaml` und aus Abschnitt „1.5 Rückschnitt“ der Steckbriefe in `spec/knowledge/plants/`. Sie macht Vorschläge und ändert selbst keine Daten.

## Lesehilfe

- **Beleglage n/3** zählt voneinander unabhängige Fachquellen, die die konkrete Aussage enthalten. Mehr als drei werden als 3/3 gezählt. Alle Seiten einer Einrichtung zählen zusammen als eine Quelle: RLP (Gartenakademie und DLR Rheinland-Pfalz), LWG, LWK NRW, RHS, Natur im Garten (NIG), University of Maryland (UMD), NC State (NCSU), Penn State (PSU), Morton Arboretum.
- Gezählt sind nur Seiten, deren Text gelesen wurde. Suchauszüge zählen nicht.
- **Monate aus UK und US** sind als solche gekennzeichnet und werden nicht ungeprüft auf Mitteleuropa übertragen.
- **„Abgeleitet“** heißt: Belegt sind der Anker (zum Beispiel „nach der Blüte“) und die mitteleuropäische Blütezeit. Der Schnittmonat folgt daraus, steht aber so in keiner Quelle.
- **Nachrangige Quellen** sind mit (N) markiert und nicht mitgezählt: [GREENCITY] (Umweltverein), [ZDF] (Medienbeitrag), [KÜSS] (Dossier einer Schweizer Gemeinde, das Fachstellen zitiert).
- [LFL] und [LWK-FORS] wurden als Kopie beziehungsweise Pressemitteilung auf fremden Seiten gelesen. [VT] ist ein Rasterkalender der Virginia Cooperative Extension (Publikation 430-462). Ein nicht markierter Monat heißt dort „nicht bester Zeitpunkt“, nicht zwingend „verboten“.
- Rechtliche Fragen, etwa Schnittverbote, werden hier nicht bewertet.

## Buxus sempervirens

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | nicht gesetzt | nicht belegt, für den Formschnitt ohne Bedeutung | 0/3 | – |
| Schnittart | Formschnitt, Heckenschnitt | Formschnitt mehrmals in der Vegetationszeit | 3/3, einig | [ÖGG], [RHS-HECKE], [NABU] |
| Monat Mai | 5 | 5 | 3/3, einig | [ÖGG] (Mai bis Ende August), [NABU], [RHS-BUX] (UK) |
| Monat Juni | 6 | 6 | 3/3, mit Einschränkung | [ÖGG], [NABU], [RHS-BUX] (UK: möglich, bei älteren Pflanzen aber besser erst im August) |
| Monat August | 8 | 8 | 3/3, einig | [ÖGG] (bis Ende August), [NABU], [RHS-BUX] (UK) |
| Monat September | Live-Seed: 9 | kein Beleg dafür, eine Quelle ausdrücklich dagegen | 0/3 dafür | dagegen [ÖGG] |
| Meiden | 9, 10, 11 (später Austrieb erfriert) | Schnitt nach Ende August: Neutrieb reift nicht aus und erleidet Frostschäden | 1/3, widersprüchlich | dafür [ÖGG]; [VT] (US) markiert August bis Oktober nicht als besten Zeitpunkt, November aber schon |
| Auslichten im Winter | – | Dezember bis Februar (US) | 1/3 | [UMD-B]; [ACES] nennt das zeitige Frühjahr (US) |
| Verjüngung | – | wird vertragen, auch bis auf etwa 15 bis 30 cm | 3/3, einig | [ÖGG], [VWE], [RHS-BUX], [LWK-BUX] |
| Zeitpunkt der Verjüngung | – | Frühjahr; genauer Monat uneinheitlich | 3/3 für Frühjahr | [ÖGG] (kurz vor Vegetationsbeginn), [VWE] (Frühjahr), [RHS-BUX] (Mai, UK) |
| Wetter | – | bedeckter Himmel; Pflanzen trocken | je 1/3 | [ÖGG] (bedeckt), [LK-ÖST] (trocken); [AGES] erklärt den Grund: Der Pilz dringt über Wunden ein und braucht Blattnässe |

**Entscheidungsvorschlag zum open_issue (Monate 5, 6, 9 gegen „nicht nach Ende August“):** Dem Steckbrief folgen, also [5, 6, 8]. September aus dem Live-Seed streichen. Die Sperrmonate 9 bis 11 bleiben als vorsichtiger Wert, gelten aber nicht als dreifach belegt.

## Clematis (Gruppen 1 bis 3)

Die Gruppennummern folgen der RHS. Die Gartenakademie Rheinland-Pfalz nummeriert anders: Ihre Gruppe I sind Sommerblüher, II Frühjahrsblüher, III Blüher an altem und jungem Holz.

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| G1: Blühholz | alt (nur Steckbrief) | alt | 3/3, einig | [LWG-KLET], [RLP-A], [RHS-CL1] |
| G1: Schnittart | nur bei Bedarf auslichten | nur bei Bedarf, schwach | 3/3, einig | [LWG-SORT], [RLP-A], [VWE] |
| G1: Zeitpunkt | nach der Blüte | nach der Blüte | 3/3, einig | [LWG-SORT], [RLP-A], [VWE], [RHS-CL1] |
| G1: Monate | 4, 5 | 5, 6 | abgeleitet; Blütezeit 1/3 | [LWG-SORT] (Blütenende Ende April bis Mai), [LWG-BLÜTE] (C. alpina 5–6); [RHS-CL1] nennt Mitte bis Ende Frühjahr (UK) |
| G1: Verjüngung | – | direkt nach der Blüte bis fast zur Basis, danach mindestens drei Jahre Pause | 1/3 | [RHS-CL1] |
| G1: Meiden | Herbst, Winter (nur Steckbrief) | folgt aus dem Blühholz, nicht ausdrücklich belegt | 0/3 | – |
| G2: Blühholz | beides (nur Steckbrief) | beides | 3/3, einig | [LWG-SORT], [RLP-A], [RHS-CL2] |
| G2: leichter Schnitt vor dem Austrieb | 2, 3 | Winter bis Frühjahr; Februar (UK) | 3/3 für den Zeitraum | [RHS-CL2] (Februar, UK), [RLP-A] (Winter), [LWG-KLET] (Frühjahr, falls überhaupt) |
| G2: Schnitt nach der ersten Blüte | fehlt | ja, Ende Mai bis Juni | 2/3 | [LWG-SORT], [LWG-KLET], [RHS-CL2] |
| G2: Höhe | etwa 1 m | uneinheitlich | „1 m“ im Frühjahr: 0/3 | [LWG-SORT] (50–100 cm, nach der Blüte), [LWG-KLET] (um ein Drittel), [RLP-A] (Haupttriebe um die Hälfte) |
| G2: starker Rückschnitt | – | alle 3 bis 4 Jahre auf 30–90 cm möglich | 1/3 | [RHS-CL2] |
| G3: Blühholz | neu (nur Steckbrief) | neu | 3/3, einig | [LWG-KLET], [RLP-A], [RHS-CL3] |
| G3: Zeitpunkt | vor dem Austrieb, 2, 3 | 2, 3 | 3/3, einig | [RHS-CL3] (Februar/März, UK), [VWE] (März), [LWG-SORT] (Frühjahr) |
| G3: Herbstschnitt | – | Anfang November möglich, vor allem in Kombination mit Kletterrosen | 1/3 | [LWG-KLET]; [NABU] nennt November und Dezember ohne Gruppe |
| G3: Höhe | 20–50 cm | 15–40 cm | 2/3 | [LWG-SORT] (20–40), [LWG-KLET] (10–30), [RHS-CL3] (15–30) |

**Entscheidungsvorschlag (kein open_issue vorhanden):**

1. Gruppe 1 von [4, 5] auf [5, 6] verschieben, weil im April in Mitteleuropa noch Blüte ist.
2. Gruppe 2: Schnitt vor dem Austrieb behalten und einen zweiten, wahlfreien Schnitt nach der ersten Blüte mit [6] ergänzen. Die Angabe „etwa auf 1 m“ durch „leicht bis zu kräftigen Knospen“ ersetzen.
3. Gruppe 3: Monate behalten, Höhe auf „etwa 20 bis 40 cm“ ändern.

## Cornus mas

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt | 3/3, einig | [NABU], [RLP-A], [PURDUE] |
| Zeitpunkt | nach der Blüte | nach der Blüte | 3/3, einig | [NABU], [RLP-B], [NIG-HECKE], [PURDUE], [CORNELL], [MORTON-C] |
| Blütezeit Mitteleuropa | Steckbrief 1.5: Juni | Februar bis April | 2/3 + (N), einig | [LWG-BLÜTE] (2–4), [NIG] (2–4) und [NIG-HECKE] (3–4); (N) [KÜSS] (März) |
| Monate | 6 | 4, 5 | abgeleitet | Anker plus Blütezeit |
| Schnittart | Auslichten | Rück- und Auslichtungsschnitt, zurückhaltend | 3/3 | [NIG-HECKE], [RLP-A], [RHS-CORNUS] (nur leichter Schnitt); (N) [KÜSS] |
| Schnitt nach der Ernte im August | Steckbrief: möglich | nicht belegt | 0/3 | – |
| Meiden | 12, 1, 2 (entfernt Blütenknospen) | Herbst und Winter | 1/3 allgemein, für die Art 0/3 | [CSU] (US, allgemein für Frühjahrsblüher) |
| Starker Rückschnitt, auf den Stock setzen | Steckbrief: gut verträglich, alle 5–8 Jahre | widersprüchlich | dafür 1/3, dagegen 2/3 | dafür [NIG-HECKE] („sehr schnittverträglich“) und [NIG] (alle heimischen Sträucher); dagegen [LFL] (langsam wachsend, zu schonen), [RHS-CORNUS]; (N) [KÜSS] |
| Verjüngung alle 5–8 Jahre | Steckbrief | nicht belegt | 0/3 | – |

**Entscheidungsvorschlag zum open_issue (Live-Seed 11, 12, 1; Blüte im Juni):**

1. Monat 6 durch [4, 5] ersetzen, Anker `after_bloom` behalten. Die Blüte im Juni im Steckbrief ist falsch.
2. Die Monate 11, 12 und 1 aus dem Live-Seed nicht übernehmen: Alle Quellen, die für die Art einen Termin nennen, nennen „nach der Blüte“.
3. Sperrmonate auf [11, 12, 1, 2] erweitern. Das ist aus dem Blühholz abgeleitet.
4. Keine Verjüngung und kein Auf-den-Stock-Setzen vorschlagen, bis der Widerspruch geklärt ist.

## Forsythia x intermedia

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt | 3/3, einig | [RLP-A], [LWK-2004], [CSU], [RHS-FRÜH] |
| Zeitpunkt | nach der Blüte | direkt nach der Blüte | 3/3, einig | [RLP-A], [LWK-FORS], [NIG], [RHS-FORS], [CSU] |
| Monate | 4, 5 | 4, 5 | abgeleitet; Blütezeit 1/3 | [LWG-BLÜTE] (Blüte 4–5); [VT] nennt 4–7 (US) |
| Schnittart | altes Holz bodennah entfernen | alte Triebe an der Basis entfernen | 3/3, einig | [RLP-A], [LWK-FORS] (vier- bis fünfjährige Äste), [NIG], [RHS-FORS] |
| Abstand | alle zwei Jahre | jährlich einen Teil der alten Triebe | „zwei Jahre“ 0/3; jährlich 3/3 | [NIG], [RHS-FORS] (bis zu ein Fünftel), [VT] |
| Meiden | 9, 10, 11, 12, 1, 2 | Herbst und Winter | 3/3, einig | [CSU], [PSU] (Spätsommer/Herbst), [LWK-2004] (nur kurz nach der Blüte) |
| Verjüngung bis zum Boden | – | wird vertragen, die nächste Blüte fällt aus | 3/3, einig | [RHS-FORS], [PURDUE], [CSU], [CORNELL] |
| Zeitpunkt der Verjüngung | – | Ruhezeit bis zeitiges Frühjahr | 3/3, einig | [RHS-FORS], [CSU], [CORNELL]; [NIG]: ein Drittel je Jahr, Dezember bis März |

**Entscheidungsvorschlag (kein open_issue):** Monate und Sperrmonate behalten. „Alle zwei Jahre“ durch „jedes Jahr einige der ältesten Triebe“ ersetzen. Eine Verjüngung vor dem Austrieb ist fachlich gut belegt. Sie liegt bewusst in den Sperrmonaten und braucht deshalb einen eigenen Eintrag mit dem Hinweis auf den Blütenausfall.

## Hydrangea macrophylla

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt; einige neuere Sorten blühen auch am neuen Holz | 3/3, einig | [LWK-HORT], [RHS-HORT], [UMD-H], [NCSU-H] |
| Schnittart | nur tote Zweige und alte Blütenköpfe | nur Triebe mit alten Blüten; meist kein Schnitt nötig | 3/3 | [LWK-HORT], [RHS-HORT] (zusätzlich 1–2 älteste Triebe an der Basis), [CLEMSON] (im Winter/Frühjahr höchstens ein Drittel) |
| Alte Blütenköpfe im Frühjahr entfernen | 3, 4 | Spätwinter bis zeitiges Frühjahr; Köpfe schützen vorher die Knospen | 1/3 | [RHS-HORT] (UK); (N) [ZDF] (Frühjahr, Deutschland) |
| Stärkerer Schnitt direkt nach der Blüte | fehlt | nach der Blüte, vor dem 1. August (US) | 3/3 (US) | [UMD-H], [CLEMSON], [ACES], [CORNELL], [VT] (Juni, Juli) |
| Blütezeit Mitteleuropa | – | Juni/Juli, teils länger | 1/3 | [LWK-HORT] |
| „Nie stark zurückschneiden“ | nie | möglich, aber Verlust mindestens einer Blüte | 2/3 | [RHS-HORT], [UMD-H] |
| Meiden | nicht gesetzt | Schnitt ab August | 3/3 (US) | [CLEMSON], [ACES], [NCSU-H] |

**Entscheidungsvorschlag (kein open_issue):** Den Frühjahrsschnitt [3, 4] behalten, aber klar auf alte Blütenköpfe und tote Zweige begrenzen. Er ist für Mitteleuropa nur schwach belegt. Der US-Termin „nach der Blüte“ widerspricht dem nicht, denn er gilt dem Schnitt grüner Triebe. Als Sperrmonate [8, 9, 10, 11] ergänzen; für Mitteleuropa ist das eine Übertragung. „Nie stark“ durch „starker Rückschnitt kostet die nächste Blüte“ ersetzen. [RLP-B] nennt „Hortensie“ und „Ball-Hortensie“ ohne botanischen Namen und ist deshalb nicht gezählt.

## Ligustrum vulgare

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | nicht gesetzt | widersprüchlich | alt 1/3, neu 1/3 | [PURDUE] (alt), [NCSU-L] (neu); [CORNELL] führt Liguster unter „nach der Blüte“ und unter „Ruhezeit“ |
| Schnittart | Heckenschnitt | Heckenschnitt, sehr schnittverträglich | 3/3, einig | [NIG-HECKE], [RHS-HECKE], [PURDUE]; (N) [KÜSS] |
| Häufigkeit | 2 bis 3 | 2 bis 3 (UK); Hecken allgemein 1 bis 2 | 1/3 für die Art | [RHS-HECKE]; [RLP-B] (Hecken allgemein); [NIG] (mindestens einmal) |
| Blütezeit Mitteleuropa | – | Juni bis Juli | 2/3, einig | [LWG-BLÜTE], [NIG-HECKE] |
| Monat Juni | 6, Anker nach der Blüte | 6, aber Anker Kalender | 3/3 | [NIG] (Hecken: am besten Juni), [WALD] (Hecken: ab Mitte Juni), [VT] (US, Liguster) |
| Monat Juli | Live-Seed: 7 | zulässig | 2/3 | [WALD] (Hecken), [VT] (US, Liguster) |
| Monat August | 8 | 8 | 1/3; [RHS-HECKE] stützt es nur allgemein | [WALD] (Hecken: bis etwa Ende August); [VT] (US) markiert August nicht |
| Meiden | nicht gesetzt | nicht belegt | 0/3 | – |
| Verjüngung, auf den Stock setzen | sehr gut verträglich, März | sehr gut verträglich | 3/3, einig | [PURDUE] (namentlich, bis zum Boden), [CSU], [VWE], [NIG] (alle heimischen Sträucher); (N) [KÜSS] |
| Zeitpunkt der Verjüngung | März | Winterruhe bis zeitiges Frühjahr | 3/3 | [CSU] (zeitiges Frühjahr), [VWE] (Frühjahr; Winterschnitt bevorzugt Ende Februar), [RHS-RENOV] (November bis März, UK, laubabwerfende Sträucher allgemein), [NIG] (Winter) |

**Entscheidungsvorschlag zum open_issue (Verjüngung im März, zusätzlicher Monat 7):**

1. Die Verjüngung als eigene Tätigkeit `hedge-rejuvenation` mit [2] führen. Belegt ist „Winterruhe bis zeitiges Frühjahr“, und [VWE] bevorzugt für Winterschnitte Ende Februar. Der März ist also fachlich nicht nötig. Ob und wann der Schnitt rechtlich erlaubt ist, entscheidet nicht dieses Dokument.
2. Der erste Formschnitt behält Monat 6, bekommt aber den Anker `calendar`. Der Anker „nach der Blüte“ passt nicht, denn Liguster blüht im Juni und Juli.
3. Monat 7 aus dem Live-Seed ist zulässig, aber nicht nötig. Vorschlag: nicht als dritten Pflichttermin aufnehmen.
4. `flowering_wood` leer lassen.

## Rhododendron

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt; Knospen entstehen ab Mitte bis Ende Sommer für das nächste Jahr | 3/3, einig | [ARS], [PURDUE], [PSU] |
| Zeitpunkt | nach der Blüte | nach der Blüte | 3/3, einig | [RLP-B], [RHS-IMMER], [ARS], [PURDUE], [CORNELL] |
| Monate | 5, 6 | mitteleuropäische Monate nicht belegt | 0/3 | [VT] nennt Juni und Juli (US) |
| Schnittart | nach der Blüte schneiden | wenig Schnitt nötig, vorsichtig | 2/3 | [RHS-RHOD], [RLP-A] |
| Verblühtes entfernen | sofort (nur Steckbrief) | sinnvoll, aber nicht zwingend | 3/3 | [PURDUE], [RHS-RHOD], [CORNELL], [ARS] (wünschenswert, nicht nötig) |
| Meiden | 8, 12, 1, 2 | ab Knospenbildung im Spätsommer, dazu Herbst | 1/3 ausdrücklich; Winter 1/3 | [ARS] (Sommer und Herbst), [VT] (Schnitt in der Ruhezeit kostet Blüten) |
| Verjüngung | – | meist möglich, besser über etwa drei Jahre verteilt; Risiko bei sehr altem Holz | 3/3, einig | [RHS-RHOD], [ARS], [VWE], [NYBG], [PURDUE] (stark, aber nicht bis zum Boden); [RLP-A] rät, nicht zu tief ins alte Holz zu gehen |
| Zeitpunkt der Verjüngung | – | zeitiges Frühjahr | 3/3 | [NIG], [VWE], [NYBG] (Mitte März bis Anfang April, New York) |

**Entscheidungsvorschlag (kein open_issue):** Anker `after_bloom` ist sicher, [5, 6] bleibt als Ersatzwert bis zum Beleg. Die Lücke September bis November in den Sperrmonaten schließen: [8, 9, 10, 11, 12, 1, 2]. Das Ausbrechen verblühter Blüten als Hinweis formulieren, nicht als Pflicht.

## Rosa

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz, öfterblühend | nicht gesetzt | altes und neues Holz | 2/3 | [ROSARIUM] (auch am frischen Holz), [PSU-1] (neues Holz) |
| Blühholz, einmalblühend | nicht gesetzt | altes Holz | 3/3, einig | [ROSARIUM], [PSU-1], [PURDUE] |
| Frühjahrsschnitt zur Forsythienblüte | ja | ja | 2/3 + (N), einig | [BERLIN], [ROSARIUM]; (N) [GREENCITY] |
| Monate Frühjahrsschnitt | 3, 4 | 3, 4 | 3/3, einig | [NABU], [LWK-2004] (März), [BERLIN] (April); [RHS-ROSE] nennt Februar/März (UK) |
| Beet- und Edelrosen | – | starker Rückschnitt, etwa 15–30 cm | 3/3, einig | [BERLIN] (15–20 cm), [ROSARIUM] (etwa 30 cm), [LWG-ROSE] |
| Strauch- und Kletterrosen | – | nur leicht kürzen oder auslichten | 3/3, einig | [BERLIN] (höchstens ein Drittel), [LWG-ROSE], [ROSARIUM], [RLP-A] |
| Einmalblühende Rosen | fehlt | nach der Blüte | 3/3, einig | [NABU] (Juli, August), [CORNELL], [PURDUE], [RHS-ROSE-R] (Spätsommer, UK) |
| Verblühtes entfernen | 6, 7, 8, 9 | Juni bis Anfang September | 3/3; Monate 1/3 | [ROSARIUM] (Juni bis Anfang September), [RLP-A], [RHS-ROSE-S] |
| Hagebutten | – | Verblühtes stehen lassen, wenn Hagebutten gewünscht sind | 2/3 | [ROSARIUM], [RHS-ROSE-R] |
| Meiden | nicht gesetzt | starker Schnitt im Sommer und Herbst (eine US-Sortengruppe) | 1/3 | [ACES] |
| Verjüngung | – | bei überalterten Pflanzen möglich | 2/3 | [BERLIN], [RHS-ROSE-R] (Spätherbst bis Spätwinter, UK) |

**Entscheidungsvorschlag (kein open_issue):**

1. Bisherige Werte behalten.
2. Den Frühjahrsschnitt mit der Variante „Öfterblühende Rosen“ versehen.
3. Eine Variante „Einmalblühende Rosen“ mit Anker `after_bloom` und [7, 8] ergänzen. Als Tätigkeit passt derzeit am ehesten `spring-shrub-thinning`; eine eigene für diesen Rosenschnitt gibt es im Katalog nicht. Ohne diese Trennung würde die App bei einmalblühenden Rosen einen Schnitt vorschlagen, der die Blüte kostet.
4. Für September den Hinweis „nur bis Anfang des Monats“ ergänzen.

## Syringa vulgaris

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt | 3/3, einig | [RLP-A], [NIG], [VWE], [RHS-FLIED], [MORTON-S] |
| Zeitpunkt | nach der Blüte | direkt nach der Blüte | 3/3, einig | [RLP-F], [LWK-2004], [NIG], [VWE], [RHS-FLIED], [CSU] |
| Monate | 5, 6 | 5, 6 | abgeleitet; Blütezeit 2/3 | [LWG-BLÜTE] (5), [NIG] (5–6); [VT] nennt Juni und Juli (US) |
| Schnittart | Auslichten | wenig schneiden, vorsichtig auslichten; Knospen unter den Rispen schonen | 2/3 | [NIG], [RHS-FLIED] |
| Meiden | nicht gesetzt | Herbst und Winter | 3/3 für den Pflegeschnitt | [CSU], [LWK-2004] (nur kurz nach der Blüte), [PSU] |
| Auslichten im Winter | – | eine Tabelle nennt Dezember bis März | 1/3, widersprüchlich | [NIG]; derselbe Text warnt, dass stärkerer Schnitt die nächste Blüte verhindert |
| Verjüngung | radikal möglich | möglich, besser über 2–3 Jahre verteilt; Risiko bei alten Pflanzen | 3/3 möglich; Risiko 1/3 | [RLP-F], [VWE] („relativ gut“), [RHS-FLIED], [CSU]; Warnung [NIG] (nur im Notfall, Pflanze kann absterben) |
| Zeitpunkt der Verjüngung | – | Winterhalbjahr bis zeitiges Frühjahr | 3/3, einig | [RLP-F], [RHS-FLIED] (Januar, UK), [CSU] (zeitiges Frühjahr) |
| Abstand 5–8 Jahre | Steckbrief | nicht belegt | 0/3 | – |
| Veredelte Sorten | – | nicht bis zum Boden zurückschneiden | 1/3 | [CSU] |

**Entscheidungsvorschlag (kein open_issue):** Monate behalten. Sperrmonate [9, 10, 11, 12, 1, 2] für den Pflegeschnitt ergänzen, wie bei der Forsythie. Den Abstand „5 bis 8 Jahre“ streichen. Verjüngung nur als schrittweise Maßnahme mit Risiko- und Veredelungshinweis anbieten.

## Viburnum opulus

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt | 3/3 für die Gattung | [PURDUE], [CSU], [PSU-1]; auch [RLP-B] (mehrjähriges Holz) |
| Zeitpunkt | nach der Blüte | widersprüchlich: nach der Blüte (US) oder Winterruhe (Mitteleuropa) | nach der Blüte 3/3, dagegen 2/3 | dafür [CORNELL] und [MORTON-V] (beide namentlich), [CSU], [VT]; dagegen [RLP-B] (vegetationslose Zeit), [NIG] (Auslichten Dezember bis März) |
| Blütezeit Mitteleuropa | – | Mai bis Juni | 2/3 + (N), einig | [LWG-BLÜTE], [NIG]; (N) [KÜSS] |
| Monate | 6 | 6 | abgeleitet | Anker plus Blütezeit; [VT] nennt 5–7 (US, Gattung) |
| Schnittart | Auslichten | älteste Triebe auslichten | 2/3 | [NIG] (alle 2–3 Jahre etwa ein Drittel der ältesten), [NCSU-V] |
| Meiden | 9, 10, 11, 12, 1, 2 | Herbst und Winter kosten Blüten; mitteleuropäische Quellen lassen den Winterschnitt aber zu | 2/3, widersprüchlich | dafür [CSU], [PSU]; dagegen [RLP-B], [NIG] |
| Beeren | – | wer Beeren will, schneidet nach der Blüte nicht | 1/3 | [RHS-IMMER] |
| Verjüngung | alle 5–7 Jahre | für die Art kaum belegt, Abstand nicht belegt | 1/3 Gattung; Abstand 0/3 | [CSU] („viele Viburnum“, baumartige nicht); (N) [KÜSS] (ältere Exemplare) |

**Entscheidungsvorschlag (kein open_issue):** `after_bloom` mit [6] behalten; für die Blüte ist das der sichere Termin. Die Sperre im Winter abschwächen: „Schnitt kostet einen Teil der Blüten“, nicht „vermeiden“. Den Abstand „5 bis 7 Jahre“ durch „alle 2 bis 3 Jahre einige der ältesten Triebe“ ersetzen (1/3). Einen Beerenhinweis ergänzen. Den Widerspruch als neues open_issue führen.

## Weigela florida

| Aussage | Bisheriger Wert | Belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | alt | alt | 3/3, einig | [RLP-A], [RHS-FRÜH], [CSU], [NCSU-W], [NIG] |
| Zeitpunkt | nach der Blüte | nach der Blüte; eine Quelle rät zum Winter | 3/3, dagegen 1/3 | dafür [NIG], [RHS-FRÜH], [CSU], [PSU], [CORNELL], [NCSU-W]; dagegen [RLP-A] und [RLP-B] (Auslichten im Winter wegen schwachen Neuaustriebs) |
| Blütezeit Mitteleuropa | – | Mai bis Juni | 1/3 | [LWG-BLÜTE] |
| Monate | 6 | 6, 7 | abgeleitet | Anker plus Blütezeit; [VT] nennt 5–7 (US) |
| Schnittart | Auslichten | einen Teil der alten Triebe bodennah entfernen | 3/3, einig | [NIG] (jährlich), [RHS-FRÜH] (bis 20 %), [VT] (jährlich) |
| Meiden | 9, 10, 11, 12, 1, 2 | Herbst und Winter kosten Blüten | 2/3, eine Gegenstimme | [CSU], [PSU]; dagegen [RLP-A] |
| Verjüngung | – | wird vertragen | 3/3, einig | [CSU] (bis zum Boden), [CORNELL] (überalterte Sträucher), [NIG] (ein Drittel je Jahr) |
| Zeitpunkt der Verjüngung | – | Winterende bis zeitiges Frühjahr | 3/3, einig | [CSU], [CORNELL], [NIG] (Dezember bis März) |

**Entscheidungsvorschlag (kein open_issue):** Anker behalten und die Monate auf [6, 7] erweitern, weil die Blüte bis in den Juni reicht. Sperrmonate für den Pflegeschnitt behalten. Verjüngung vor dem Austrieb als eigenen Eintrag mit Hinweis auf den Blütenausfall anbieten.

## Offene Punkte

1. **Viburnum opulus und Weigela:** Mitteleuropäische Quellen widersprechen sich beim Winterschnitt. Das sollte eine Fachperson entscheiden.
2. **Cornus mas:** Verträglichkeit von starkem Rückschnitt ist widersprüchlich.
3. **Ligustrum vulgare:** Blühholz ist widersprüchlich. Der Augusttermin ist nur für Hecken allgemein belegt.
4. **Hydrangea macrophylla:** Für das Entfernen alter Blütenköpfe im März/April gibt es nur eine gezählte Fachquelle (UK).
5. **Rhododendron:** Blüte- und Schnittmonate für Mitteleuropa sind nicht belegt.
6. **Buxus:** Die Sperrmonate stützt ausdrücklich nur eine Quelle.
7. **Abgeleitete Monate:** Bei Clematis Gruppe 1, Cornus mas, Forsythia, Syringa, Viburnum und Weigela folgen die Monate aus Anker und Blütezeit. Status `sourced` ist deshalb nur für den Anker gerechtfertigt.
8. **Nicht lesbar und nicht gezählt:** Merkblätter des Landesverbands der Gartenbauvereine Mecklenburg-Vorpommern (404), LWG-Infoschrift Rosenpflege (404), Seiten der University of Minnesota und der UMass (Abruf verweigert).

## Quellenverzeichnis

| Kürzel | URL |
|---|---|
| RLP-A | <https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf> |
| RLP-B | <https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf> |
| RLP-F | <https://www.dlr.rlp.de/Internet/global/themen.nsf/59cc5a1fc9c7e89ec1256fa50045969a/19833bf5e131b8f6c12577f2004dfa7e?OpenDocument=> |
| LWG-SORT | <https://www.lwg.bayern.de/mam/cms06/gartenbau/dateien/220711_infoschrift_clematis_sortenempfehlung_bf.pdf> |
| LWG-KLET | <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/clematis_und_kletterrosen_vereint.pdf> |
| LWG-ROSE | <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_rosensorten.pdf> |
| LWG-BLÜTE | <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/laubgehoelze_kuebel.pdf> |
| LWK-FORS | <https://www.deutscherpresseindex.de/?p=854247> |
| LWK-HORT | <https://www.landwirtschaftskammer.de/verbraucher/garten/gartentipp024.htm> |
| LWK-BUX | <https://www.landwirtschaftskammer.de/verbraucher/garten/gartentipp045.htm> |
| LWK-2004 | <https://www.landwirtschaftskammer.de/presse/archiv/2004/aa-2004-11-03.htm> |
| LFL | <https://effeltrich.de/_Resources/Persistent/3/8/b/9/38b9e08dd0c26a4c5d10ac012b20f5de625a1381/Anlage%202_Pflege%20von%20Hecken%20und%20Feldgeh%C3%B6lzen.pdf> |
| BERLIN | <https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf> |
| ROSARIUM | <https://www.europa-rosarium.de/de/rosen-service/rosen-ratgeber/rosenpflege> |
| VWE | <https://www.verband-wohneigentum.de/sg-maubes/downloadmime/221358/Grundlagen+Obst-+und+Ziergehoelzschnitt.pdf> |
| NABU | <https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt> |
| NIG | <https://www.naturimgarten.at/files/content/files/gehoelze.pdf> |
| NIG-HECKE | <https://blog.naturimgarten.at/files/content/5.%20INTERNATIONALE%20AKTIVIT%C3%84TEN/5.4%20EU-Projekte/symbio/8559_nig_hp7_1312.pdf> |
| ÖGG | <https://www.oegg.or.at/wp-content/uploads/2022/08/Buchsfolder_biohelpV6_Web.pdf> |
| LK-ÖST | <https://www.linz.at/serviceguide/brochure.php?id=330> |
| AGES | <https://www.ages.at/pflanze/pflanzengesundheit/schaderreger-von-a-bis-z/triebsterben-an-buchsbaum> |
| KÜSS | <https://www.kuessnacht.ch/public/upload/assets/5904/20260409%20Dossier%20Wildstr%C3%A4ucher.pdf?fp=1> |
| WALD | <https://waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf> |
| GREENCITY | <https://greencity.de/wp-content/uploads/Rosenschnitt-Lia-H.pdf> |
| ZDF | <https://www.zdfheute.de/ratgeber/hortensien-pflege-hortensien-schneiden-100.html> |
| RHS-FRÜH | <https://www.rhs.org.uk/plants/types/shrubs/pruning-early-flowering> |
| RHS-IMMER | <https://www.rhs.org.uk/advice/profile?pid=168> |
| RHS-FORS | <https://www.rhs.org.uk/plants/forsythia/growing-guide> |
| RHS-FLIED | <https://www.rhs.org.uk/plants/lilac/how-to-grow-lilacs> |
| RHS-BUX | <https://www.rhs.org.uk/plants/box/growing-guide> |
| RHS-HECKE | <https://www.rhs.org.uk/plants/types/hedges/pruning-guide> |
| RHS-RENOV | <https://www.rhs.org.uk/plants/types/shrubs/renovation> |
| RHS-RHOD | <https://www.rhs.org.uk/plants/rhododendron/growing-guide> |
| RHS-HORT | <https://www.rhs.org.uk/plants/hydrangea/pruning-guide> |
| RHS-CL1 | <https://www.rhs.org.uk/plants/clematis/group-one-pruning-guide> |
| RHS-CL2 | <https://www.rhs.org.uk/plants/clematis/group-two-pruning-guide> |
| RHS-CL3 | <https://www.rhs.org.uk/plants/clematis/group-three-pruning-guide> |
| RHS-ROSE | <https://www.rhs.org.uk/plants/roses/pruning-guide> |
| RHS-ROSE-S | <https://www.rhs.org.uk/plants/roses/shrub/pruning-guide> |
| RHS-ROSE-R | <https://www.rhs.org.uk/plants/roses/rambler/pruning-guide> |
| RHS-CORNUS | <https://www.rhs.org.uk/Plants/4399/i-Cornus-mas-i/Details> |
| PURDUE | <https://www.extension.purdue.edu/extmedia/ho/ho-4-w.pdf> |
| CSU | <https://extension.colostate.edu/resource/pruning-flowering-shrubs/> |
| PSU | <https://extension.psu.edu/how-and-when-to-prune-flowering-shrubs> |
| PSU-1 | <https://extension.psu.edu/pruning-flowering-shrubs> |
| CORNELL | <https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373> |
| MORTON-C | <https://mortonarb.org/?p=2861> |
| MORTON-V | <https://mortonarb.org/plant-and-protect/trees-and-plants/european-cranberry-bush-viburnum/> |
| MORTON-S | <https://mortonarb.org/plant-and-protect/trees-and-plants/common-lilac/> |
| NCSU-V | <https://plants.ces.ncsu.edu/plants/viburnum-opulus/> |
| NCSU-W | <https://plants.ces.ncsu.edu/plants/weigela-florida/> |
| NCSU-L | <https://plants.ces.ncsu.edu/plants/ligustrum-vulgare/> |
| NCSU-H | <https://plants.ces.ncsu.edu/plants/hydrangea-macrophylla/> |
| UMD-H | <https://extension.umd.edu/resource/pruning-hydrangeas> |
| UMD-B | <https://extension.umd.edu/node/2297> |
| CLEMSON | <https://hgic.clemson.edu/factsheet/pruning-hydrangeas/> |
| ACES | <https://www.aces.edu/blog/topics/landscaping/quick-guide-to-pruning-landscape-ornamentals-and-fruit-trees/> |
| VT | <https://fairfaxgardening.org/wp-content/webdocs/ref/PruningShrubCalendar-VA.pdf> |
| ARS | <https://www.rhododendron.org/pruning.htm> |
| NYBG | <https://libanswers.nybg.org/faq/266485> |

## Maschinenlesbarer Block

`months` und `avoid_months` sind Vorschläge für Mitteleuropa. `months_basis` sagt, woher die Monate stammen: `stated` = eine der Quellen nennt sie, `derived` = aus Anker und Blütezeit abgeleitet, `unsourced` = bisheriger Wert ohne Beleg. `sources` belegen Tätigkeit und Anker. Bei Clematis und Rosen steht `flowering_wood` je Schnitt, weil es von der Gruppe abhängt. `avoid_months` gilt für den Pflegeschnitt. Verjüngungsschnitte liegen absichtlich darin, denn sie nehmen den Ausfall der nächsten Blüte in Kauf.

```yaml
species:
  "Buxus sempervirens":
    flowering_wood: null
    cuts:
      - activity: topiary-cut
        anchor: calendar
        months: [5, 6, 8]
        months_basis: stated
        sources: ["https://www.oegg.or.at/wp-content/uploads/2022/08/Buchsfolder_biohelpV6_Web.pdf", "https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt", "https://www.rhs.org.uk/plants/box/growing-guide"]
      - activity: hedge-trim
        anchor: calendar
        months: [5, 6, 8]
        months_basis: stated
        sources: ["https://www.oegg.or.at/wp-content/uploads/2022/08/Buchsfolder_biohelpV6_Web.pdf", "https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt", "https://www.rhs.org.uk/plants/types/hedges/pruning-guide"]
    avoid_months: [9, 10, 11]
  "Clematis spp.":
    flowering_wood: null
    cuts:
      - activity: clematis-cut
        variant: "Gruppe 1"
        flowering_wood: old
        anchor: after_bloom
        months: [5, 6]
        months_basis: derived
        sources: ["https://www.lwg.bayern.de/mam/cms06/gartenbau/dateien/220711_infoschrift_clematis_sortenempfehlung_bf.pdf", "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf", "https://www.rhs.org.uk/plants/clematis/group-one-pruning-guide"]
      - activity: clematis-cut
        variant: "Gruppe 2"
        flowering_wood: both
        anchor: before_bud_break
        months: [2, 3]
        months_basis: stated
        sources: ["https://www.rhs.org.uk/plants/clematis/group-two-pruning-guide", "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf", "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/clematis_und_kletterrosen_vereint.pdf"]
      - activity: clematis-cut
        variant: "Gruppe 2, wahlfrei nach der ersten Blüte"
        flowering_wood: both
        anchor: after_bloom
        months: [6]
        months_basis: derived
        sources: ["https://www.lwg.bayern.de/mam/cms06/gartenbau/dateien/220711_infoschrift_clematis_sortenempfehlung_bf.pdf", "https://www.rhs.org.uk/plants/clematis/group-two-pruning-guide"]
      - activity: clematis-cut
        variant: "Gruppe 3"
        flowering_wood: new
        anchor: before_bud_break
        months: [2, 3]
        months_basis: stated
        sources: ["https://www.lwg.bayern.de/mam/cms06/gartenbau/dateien/220711_infoschrift_clematis_sortenempfehlung_bf.pdf", "https://www.verband-wohneigentum.de/sg-maubes/downloadmime/221358/Grundlagen+Obst-+und+Ziergehoelzschnitt.pdf", "https://www.rhs.org.uk/plants/clematis/group-three-pruning-guide"]
    avoid_months: []
  "Cornus mas":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [4, 5]
        months_basis: derived
        sources: ["https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt", "https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf", "https://blog.naturimgarten.at/files/content/5.%20INTERNATIONALE%20AKTIVIT%C3%84TEN/5.4%20EU-Projekte/symbio/8559_nig_hp7_1312.pdf", "https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373"]
    avoid_months: [11, 12, 1, 2]
  "Forsythia x intermedia":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [4, 5]
        months_basis: derived
        sources: ["https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf", "https://www.deutscherpresseindex.de/?p=854247", "https://www.naturimgarten.at/files/content/files/gehoelze.pdf", "https://www.rhs.org.uk/plants/forsythia/growing-guide"]
      - activity: shrub-rejuvenation
        anchor: before_bud_break
        months: [2]
        months_basis: derived
        sources: ["https://www.rhs.org.uk/plants/forsythia/growing-guide", "https://extension.colostate.edu/resource/pruning-flowering-shrubs/", "https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373"]
    avoid_months: [9, 10, 11, 12, 1, 2]
  "Hydrangea macrophylla":
    flowering_wood: old
    cuts:
      - activity: hydrangea-cut
        anchor: before_bud_break
        months: [3, 4]
        months_basis: derived
        sources: ["https://www.rhs.org.uk/plants/hydrangea/pruning-guide"]
    avoid_months: [8, 9, 10, 11]
  "Ligustrum vulgare":
    flowering_wood: null
    cuts:
      - activity: hedge-trim
        anchor: calendar
        months: [6]
        months_basis: stated
        sources: ["https://www.naturimgarten.at/files/content/files/gehoelze.pdf", "https://waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf", "https://fairfaxgardening.org/wp-content/webdocs/ref/PruningShrubCalendar-VA.pdf"]
      - activity: hedge-trim
        anchor: calendar
        months: [8]
        months_basis: stated
        sources: ["https://waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf"]
      - activity: hedge-rejuvenation
        anchor: before_bud_break
        months: [2]
        months_basis: derived
        sources: ["https://www.verband-wohneigentum.de/sg-maubes/downloadmime/221358/Grundlagen+Obst-+und+Ziergehoelzschnitt.pdf", "https://extension.colostate.edu/resource/pruning-flowering-shrubs/", "https://www.naturimgarten.at/files/content/files/gehoelze.pdf"]
    avoid_months: []
  "Rhododendron spp.":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [5, 6]
        months_basis: unsourced
        sources: ["https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf", "https://www.rhs.org.uk/advice/profile?pid=168", "https://www.rhododendron.org/pruning.htm"]
    avoid_months: [8, 9, 10, 11, 12, 1, 2]
  "Rosa spp.":
    flowering_wood: null
    cuts:
      - activity: rose-spring-cut
        variant: "Öfterblühende Rosen"
        flowering_wood: both
        anchor: forsythia_bloom
        months: [3, 4]
        months_basis: stated
        sources: ["https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf", "https://www.europa-rosarium.de/de/rosen-service/rosen-ratgeber/rosenpflege", "https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt"]
      - activity: spring-shrub-thinning
        variant: "Einmalblühende Rosen"
        flowering_wood: old
        anchor: after_bloom
        months: [7, 8]
        months_basis: stated
        sources: ["https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt", "https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373", "https://www.extension.purdue.edu/extmedia/ho/ho-4-w.pdf"]
      - activity: rose-deadheading
        variant: "Öfterblühende Rosen"
        flowering_wood: both
        anchor: after_bloom
        months: [6, 7, 8, 9]
        months_basis: stated
        sources: ["https://www.europa-rosarium.de/de/rosen-service/rosen-ratgeber/rosenpflege", "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf", "https://www.rhs.org.uk/plants/roses/shrub/pruning-guide"]
    avoid_months: []
  "Syringa vulgaris":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [5, 6]
        months_basis: derived
        sources: ["https://www.dlr.rlp.de/Internet/global/themen.nsf/59cc5a1fc9c7e89ec1256fa50045969a/19833bf5e131b8f6c12577f2004dfa7e?OpenDocument=", "https://www.landwirtschaftskammer.de/presse/archiv/2004/aa-2004-11-03.htm", "https://www.naturimgarten.at/files/content/files/gehoelze.pdf", "https://www.rhs.org.uk/plants/lilac/how-to-grow-lilacs"]
      - activity: shrub-rejuvenation
        anchor: before_bud_break
        months: [2]
        months_basis: derived
        sources: ["https://www.dlr.rlp.de/Internet/global/themen.nsf/59cc5a1fc9c7e89ec1256fa50045969a/19833bf5e131b8f6c12577f2004dfa7e?OpenDocument=", "https://extension.colostate.edu/resource/pruning-flowering-shrubs/", "https://www.rhs.org.uk/plants/lilac/how-to-grow-lilacs"]
    avoid_months: [9, 10, 11, 12, 1, 2]
  "Viburnum opulus":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [6]
        months_basis: derived
        sources: ["https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373", "https://mortonarb.org/plant-and-protect/trees-and-plants/european-cranberry-bush-viburnum/", "https://extension.colostate.edu/resource/pruning-flowering-shrubs/"]
        contradicted_by: ["https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf", "https://www.naturimgarten.at/files/content/files/gehoelze.pdf"]
    avoid_months: [9, 10, 11, 12, 1, 2]
  "Weigela florida":
    flowering_wood: old
    cuts:
      - activity: spring-shrub-thinning
        anchor: after_bloom
        months: [6, 7]
        months_basis: derived
        sources: ["https://www.naturimgarten.at/files/content/files/gehoelze.pdf", "https://www.rhs.org.uk/plants/types/shrubs/pruning-early-flowering", "https://extension.colostate.edu/resource/pruning-flowering-shrubs/"]
        contradicted_by: ["https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"]
      - activity: shrub-rejuvenation
        anchor: before_bud_break
        months: [2]
        months_basis: derived
        sources: ["https://extension.colostate.edu/resource/pruning-flowering-shrubs/", "https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373", "https://www.naturimgarten.at/files/content/files/gehoelze.pdf"]
    avoid_months: [9, 10, 11, 12, 1, 2]
```

[RLP-A]: <https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>
[RLP-B]: <https://www.bienenkunde.rlp.de/Internet/global/themen.nsf/0/5D166D082CB636B2C125777A004CF117/$FILE/GrBl2007-04.pdf>
[RLP-F]: <https://www.dlr.rlp.de/Internet/global/themen.nsf/59cc5a1fc9c7e89ec1256fa50045969a/19833bf5e131b8f6c12577f2004dfa7e?OpenDocument=>
[LWG-SORT]: <https://www.lwg.bayern.de/mam/cms06/gartenbau/dateien/220711_infoschrift_clematis_sortenempfehlung_bf.pdf>
[LWG-KLET]: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/clematis_und_kletterrosen_vereint.pdf>
[LWG-ROSE]: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_rosensorten.pdf>
[LWG-BLÜTE]: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/laubgehoelze_kuebel.pdf>
[LWK-FORS]: <https://www.deutscherpresseindex.de/?p=854247>
[LWK-HORT]: <https://www.landwirtschaftskammer.de/verbraucher/garten/gartentipp024.htm>
[LWK-BUX]: <https://www.landwirtschaftskammer.de/verbraucher/garten/gartentipp045.htm>
[LWK-2004]: <https://www.landwirtschaftskammer.de/presse/archiv/2004/aa-2004-11-03.htm>
[LFL]: <https://effeltrich.de/_Resources/Persistent/3/8/b/9/38b9e08dd0c26a4c5d10ac012b20f5de625a1381/Anlage%202_Pflege%20von%20Hecken%20und%20Feldgeh%C3%B6lzen.pdf>
[BERLIN]: <https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf>
[ROSARIUM]: <https://www.europa-rosarium.de/de/rosen-service/rosen-ratgeber/rosenpflege>
[VWE]: <https://www.verband-wohneigentum.de/sg-maubes/downloadmime/221358/Grundlagen+Obst-+und+Ziergehoelzschnitt.pdf>
[NABU]: <https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt>
[NIG]: <https://www.naturimgarten.at/files/content/files/gehoelze.pdf>
[NIG-HECKE]: <https://blog.naturimgarten.at/files/content/5.%20INTERNATIONALE%20AKTIVIT%C3%84TEN/5.4%20EU-Projekte/symbio/8559_nig_hp7_1312.pdf>
[ÖGG]: <https://www.oegg.or.at/wp-content/uploads/2022/08/Buchsfolder_biohelpV6_Web.pdf>
[LK-ÖST]: <https://www.linz.at/serviceguide/brochure.php?id=330>
[AGES]: <https://www.ages.at/pflanze/pflanzengesundheit/schaderreger-von-a-bis-z/triebsterben-an-buchsbaum>
[KÜSS]: <https://www.kuessnacht.ch/public/upload/assets/5904/20260409%20Dossier%20Wildstr%C3%A4ucher.pdf?fp=1>
[WALD]: <https://waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>
[GREENCITY]: <https://greencity.de/wp-content/uploads/Rosenschnitt-Lia-H.pdf>
[ZDF]: <https://www.zdfheute.de/ratgeber/hortensien-pflege-hortensien-schneiden-100.html>
[RHS-FRÜH]: <https://www.rhs.org.uk/plants/types/shrubs/pruning-early-flowering>
[RHS-IMMER]: <https://www.rhs.org.uk/advice/profile?pid=168>
[RHS-FORS]: <https://www.rhs.org.uk/plants/forsythia/growing-guide>
[RHS-FLIED]: <https://www.rhs.org.uk/plants/lilac/how-to-grow-lilacs>
[RHS-BUX]: <https://www.rhs.org.uk/plants/box/growing-guide>
[RHS-HECKE]: <https://www.rhs.org.uk/plants/types/hedges/pruning-guide>
[RHS-RENOV]: <https://www.rhs.org.uk/plants/types/shrubs/renovation>
[RHS-RHOD]: <https://www.rhs.org.uk/plants/rhododendron/growing-guide>
[RHS-HORT]: <https://www.rhs.org.uk/plants/hydrangea/pruning-guide>
[RHS-CL1]: <https://www.rhs.org.uk/plants/clematis/group-one-pruning-guide>
[RHS-CL2]: <https://www.rhs.org.uk/plants/clematis/group-two-pruning-guide>
[RHS-CL3]: <https://www.rhs.org.uk/plants/clematis/group-three-pruning-guide>
[RHS-ROSE]: <https://www.rhs.org.uk/plants/roses/pruning-guide>
[RHS-ROSE-S]: <https://www.rhs.org.uk/plants/roses/shrub/pruning-guide>
[RHS-ROSE-R]: <https://www.rhs.org.uk/plants/roses/rambler/pruning-guide>
[RHS-CORNUS]: <https://www.rhs.org.uk/Plants/4399/i-Cornus-mas-i/Details>
[PURDUE]: <https://www.extension.purdue.edu/extmedia/ho/ho-4-w.pdf>
[CSU]: <https://extension.colostate.edu/resource/pruning-flowering-shrubs/>
[PSU]: <https://extension.psu.edu/how-and-when-to-prune-flowering-shrubs>
[PSU-1]: <https://extension.psu.edu/pruning-flowering-shrubs>
[CORNELL]: <https://s3.amazonaws.com/assets.cce.cornell.edu/attachments/61027/Timing_of_Maintenance_Pruning_of_Woody_Ornamentals_-_CCEOC.pdf?1678795373>
[MORTON-C]: <https://mortonarb.org/?p=2861>
[MORTON-V]: <https://mortonarb.org/plant-and-protect/trees-and-plants/european-cranberry-bush-viburnum/>
[MORTON-S]: <https://mortonarb.org/plant-and-protect/trees-and-plants/common-lilac/>
[NCSU-V]: <https://plants.ces.ncsu.edu/plants/viburnum-opulus/>
[NCSU-W]: <https://plants.ces.ncsu.edu/plants/weigela-florida/>
[NCSU-L]: <https://plants.ces.ncsu.edu/plants/ligustrum-vulgare/>
[NCSU-H]: <https://plants.ces.ncsu.edu/plants/hydrangea-macrophylla/>
[UMD-H]: <https://extension.umd.edu/resource/pruning-hydrangeas>
[UMD-B]: <https://extension.umd.edu/node/2297>
[CLEMSON]: <https://hgic.clemson.edu/factsheet/pruning-hydrangeas/>
[ACES]: <https://www.aces.edu/blog/topics/landscaping/quick-guide-to-pruning-landscape-ornamentals-and-fruit-trees/>
[VT]: <https://fairfaxgardening.org/wp-content/webdocs/ref/PruningShrubCalendar-VA.pdf>
[ARS]: <https://www.rhododendron.org/pruning.htm>
[NYBG]: <https://libanswers.nybg.org/faq/266485>
