# Schnittdaten Obst, Beeren und Lavendel — Belegprüfung

**Stand:** 2026-12-30 · **Erstellt durch:** KI-Agent (Quellenrecherche, keine Validierung durch eine Fachperson) · **Ausgangswerte:** `src/backend/app/migrations/seed_data/pruning_profiles.yaml` und die Abschnitte „Rückschnitt" in `spec/knowledge/plants/`

## Methode

- Gezählt sind nur Seiten und Merkblätter, deren Text im Volltext abgerufen und auf die konkrete Aussage geprüft wurde. Suchauszüge zählen nicht. Die beiden OSU-Seiten wurden über ein Lesewerkzeug mit Wortzitaten gelesen.
- **n/3** zählt voneinander unabhängige Herausgeber, gedeckelt bei 3. Mehrere Merkblätter desselben Hauses (z. B. LWG) zählen einmal. Quellen, die widersprechen, zählen nicht mit und stehen dabei.
- **Anker und Monate sind getrennt gezählt.** Viele deutsche Merkblätter nennen „nach der Ernte" ohne Monat. Monate, die nur aus den Erntemonaten des Steckbriefs folgen, heißen „abgeleitet".
- Jahreszeiten zählen als Monatsbeleg nur so: „Spätwinter" = Februar, „zeitiges Frühjahr" = März, „Spätsommer" = August. „Winter" ohne Zusatz zählt für den Anker, nicht für Februar/März. Diese Zuordnung ist eine Festlegung dieses Dokuments.
- **(UK)** und **(US)** kennzeichnen Angaben aus anderem Klima. Sie stützen die Aussage, ersetzen aber keinen mitteleuropäischen Monatsbeleg.
- Händler- und Ratgeberseiten wurden nicht als Beleg verwendet. Rechtliches ist nicht bewertet.

### Kurzzeichen der Quellen

| Kürzel | Quelle |
|---|---|
| LWG-Apfel | LWG Bayern, Merkblatt 3164 Winterschnitt: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf> |
| LWG-Kirsche | LWG Bayern, Süßkirschen im Obstbau: <https://www.lwg.bayern.de/mam/cms04/biodiversitaet/dateien/w65-suesskirschen-im-obstbau.pdf> |
| LWG-Johannis | LWG Bayern, Merkblatt 3165: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_johannisbeere_infoschrift_3165.pdf> |
| LWG-Stachel | LWG Bayern, Merkblatt 3167: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3167-schnitt_stachelbeere.pdf> |
| LWG-Himbeere | LWG Bayern, Merkblatt 3168: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_beerenobst_himbeere_infoschrift.pdf> |
| LWG-Brombeere | LWG Bayern, Merkblatt 3171: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/brombeere_schnitt_3171.pdf> |
| LWG-Holunder | LWG Bayern, Merkblatt 3157: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3157_info_bf.pdf> |
| LWG-Heidel | LWG Bayern, Merkblatt 3163: <https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3163-kulturheidelbeeren.pdf> |
| SN-Schnitt | LfULG Sachsen, Schnitt von Apfelbäumen (mit Schnitttermin für weitere Obstarten): <https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866> |
| SN-Birne | LfULG Sachsen, Birnenanbau im Garten: <https://publikationen.sachsen.de/bdb/artikel/13504/documents/36744> |
| SN-Kirsche | LfULG Sachsen, Süßkirsche: <https://publikationen.sachsen.de/bdb/artikel/13550/documents/75438> |
| SN-Pflaume | LfULG Sachsen, Pflaume: <https://publikationen.sachsen.de/bdb/artikel/23396/documents/75487> |
| SN-Johannis | LfULG Sachsen, Johannisbeere: <https://publikationen.sachsen.de/bdb/artikel/13737/documents/38379> |
| SN-Brombeere | LfULG Sachsen, Brombeere: <https://publikationen.sachsen.de/bdb/artikel/13623/documents/32842> |
| SN-Himbeere | LfULG Sachsen, Pflege von Himbeeren: <https://www.gartenakademie.sachsen.de/download/Pflege_von_Himbeeren.pdf> |
| SN-Ruten | LfULG Sachsen, Absterben bei Himbeerruten: <https://www.gartenakademie.sachsen.de/download/7_Absterben_bei_Himbeerruten.pdf> |
| SN-Heidel | LfULG Sachsen, Kulturheidelbeere: <https://publikationen.sachsen.de/bdb/artikel/13801/documents/40481> |
| SN-Lavendel | LfULG Sachsen, Lavendel: <https://www.gartenakademie.sachsen.de/download/Lavendel_ein_Stueck_Provence_im_eigenen_Garten.pdf> |
| SN-Feuerbrand | Freistaat Sachsen, Merkblatt Feuerbrand: <https://landwirtschaft.sachsen.de/download/220630_Merkblatt_Feuerbrand.pdf> |
| BE | Pflanzenschutzamt Berlin, Apfelbäume: <https://www.berlin.de/pflanzenschutzamt/_assets/service/merkblaetter-ratgeber-und-broschueren/apfelbaeume.pdf> |
| DLR | DLR Rheinland-Pfalz, Verjüngungsschnitt im Streuobst: <https://www.dlr.rlp.de/Internet/global/themen.nsf/0/6f3f476050a05bcac1257f0200591fa1/$FILE/Verj%C3%BCngungsschnitt%20im%20Streuobst.pdf> |
| DLR-Gehölz | DLR Rheinpfalz, Grünes Blatt 1/2008: <https://www.dlr-rheinpfalz.rlp.de/Internet/global/themen.nsf/0/1071668d80ab74b5c12576700029b9e0/$FILE/GrBl2008_01.pdf> |
| HD | Obstbauberatung Stadt Heidelberg, 09.08.2024: <https://www.heidelberg.de/7071_34581_34997_35029_213755_316535_407657_2473112_5508826_5510271.html> |
| S-Beeren | Obstbauberatung Stadt Stuttgart, Strauchbeerenschnitt: <https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf> |
| S-Sommer | Obstbauberatung Stadt Stuttgart, Juni-Riss und Sommerschnitt: <https://www.stuttgart.de/medien/ibs/juni-riss-und-sommerschnitt22.pdf> |
| LKO | Landwirtschaftskammer Österreich, Holunderanbau (2005): <https://www.lko.at/mmedia/download/25.05.2005/1117020148.pdf> |
| LfL | LfL Bayern, Zwetschgen und Pflaumen, Krankheiten und Schädlinge: <https://lfl.bayern.de/mam/cms07/publikationen/daten/merkblaetter/zwetschgenpflaumen-krankheiten-schaedlinge_lfl-merkblatt.pdf> |
| LKSH | Landwirtschaftskammer Schleswig-Holstein, Obstbaumkrebs: <https://www.lksh.de/fileadmin/PDFs/Gartenbau/Obstbaumkrebs.pdf> |
| UBA | Umweltbundesamt, Feuerbrand: <https://www.umweltbundesamt.de/service/uba-fragen/stimmt-es-dass-man-feuerbrand-an-apfel-birnbaeumen> |
| Tirol | Land Tirol, Merkblatt Feuerbrand: <https://www.tirol.gv.at/fileadmin/themen/land-forstwirtschaft/agrar/LWSJF/Landw._Versuchswesen/Merkblatt-1_Feuerbrand_Seuche_bedroht_Obst-__Zier-__und_Wildgehoelze.pdf> |
| RHS-Winter (UK) | <https://www.rhs.org.uk/fruit/apples/winter-pruning> |
| RHS-Knospen (UK) | <https://www.rhs.org.uk/fruit/apples/identifying-fruit-buds> |
| RHS-Verjüngung (UK) | <https://www.rhs.org.uk/fruit/apples/renovating-old-trees> |
| RHS-Kirsche (UK) | <https://www.rhs.org.uk/fruit/cherries/grow-your-own> |
| RHS-Pflaume (UK) | <https://www.rhs.org.uk/fruit/plums/grow-your-own> und <https://www.rhs.org.uk/fruit/plums/pruning> |
| RHS-Bleiglanz (UK) | <https://www.rhs.org.uk/disease/silver-leaf> |
| RHS-Johannis (UK) | <https://www.rhs.org.uk/fruit/redcurrants/grow-your-own> |
| RHS-Stachel (UK) | <https://www.rhs.org.uk/fruit/gooseberries/gooseberry-pruning-and-training> |
| RHS-Himbeere (UK) | <https://www.rhs.org.uk/fruit/raspberries/grow-your-own> |
| RHS-Brombeere (UK) | <https://www.rhs.org.uk/fruit/blackberries/grow-your-own> |
| RHS-Holunder (UK) | <https://www.rhs.org.uk/plants/sambucus/growing-guide> |
| RHS-Heidel (UK) | <https://www.rhs.org.uk/fruit/blueberries/grow-your-own> |
| RHS-Lavendel (UK) | <https://www.rhs.org.uk/advice/profile?pid=127> |
| UNH (US) | University of New Hampshire Extension: <https://extension.unh.edu/pruningseason> |
| UC (US) | University of California IPM, Pflaume: <https://ipm.ucanr.edu/home-and-landscape/pruning-plum-and-prune-trees/> |
| PSU (US) | Penn State Extension, Stachel- und Johannisbeeren: <https://extension.psu.edu/home-fruit-plantings-gooseberries-and-currants> |
| Purdue (US) | Purdue Extension HO-17: <https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-17-w.html> |
| USU-Holunder (US) | Utah State University Extension: <https://extension.usu.edu/yardandgarden/research/elderberry-in-the-garden.php> |
| Ontario (CA) | Ontario, *Sambucus canadensis*: <https://www.ontario.ca/page/growing-elderberries-home-gardens> |
| Idaho (US) | University of Idaho Extension: <https://objects.lib.uidaho.edu/uiext/uiext29789.pdf> |
| UConn (US) | University of Connecticut Extension: <https://extension.uconn.edu/?p=20563> |
| NCSU (US) | N.C. Cooperative Extension: <https://stokes.ces.ncsu.edu/news/blueberry-pruning> |
| UVM (US) | University of Vermont: <https://www.uvm.edu/vtvegandberry/factsheets/pruningblueberries.html> |
| OSU-Heidel (US) | Oregon State University: <https://extension.oregonstate.edu/news/prune-highbush-blueberries-every-winter-bigger-better-harvests> |
| OSU-Lavendel (US) | Oregon State University: <https://extension.oregonstate.edu/ask-extension/featured/when-best-time-prune-lavender> |
| NYBG (US) | New York Botanical Garden, Lavendel: <https://libanswers.nybg.org/faq/223401> |
| UMD (US) | University of Maryland Extension, Lavendel: <https://extension.umd.edu/resource/lavender> |
| USU-Lavendel (US) | Utah State University Extension: <https://extension.usu.edu/yardandgarden/research/english-lavender-in-the-garden.php> |

## Malus domestica (Apfel)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: Knospen am zweijährigen und älteren Holz; Spitzenträger an den Triebenden des Vorjahres | 2/3, einig | LWG-Apfel, RHS-Knospen (UK) |
| Hauptschnitt, Anker | vor Austrieb | vor Austrieb, in der Ruhezeit | 3/3, einig | SN-Schnitt („unmittelbar vor dem Vegetationsbeginn"), BE, RHS-Winter (UK); auch LWG-Apfel |
| Monate Hauptschnitt | 2, 3 | 2, 3 | März 3/3, Februar 2/3 | SN-Schnitt (November bis Mitte April möglich), RHS-Winter (UK, November bis Anfang März); nur März: BE („ab März bis in den April"). LWG-Apfel nennt keinen Monat, sagt aber, dass Schnitt im Spätwinter schwächeren Neuaustrieb auslöst als im Herbst |
| Januar zulässig | Live-Seed ja, Profil nein | möglich, nicht das Optimum | 2/3, einig | SN-Schnitt, RHS-Winter (UK) |
| Sommerschnitt gegen Wasserschosse | nicht angegeben | zusätzlich bei stark wachsenden Bäumen, August | 3/3, einig für August | SN-Schnitt (20.8. bis 5.9.), S-Sommer (ab Mitte August), BE (Juni bis August); RHS-Winter (UK, Mitte August bis Mitte September) |
| Oktober bis Dezember meiden | nicht angegeben | keine Sperre ableitbar | 1/3, widersprüchlich | BE rät ab (Reservestoffe, schwacher Wundverschluss); SN-Schnitt und RHS-Winter (UK) lassen November und Dezember zu |
| Krankheitsgrund | nicht angegeben | Obstbaumkrebs dringt über Schnittwunden bei feuchter Witterung ein, deshalb trocken schneiden | 1/3 | LKSH |
| Verjüngung | nicht angegeben | verträglich, im Spätwinter; auf mehrere Jahre verteilen | 3/3, einig zur Verträglichkeit | LWG-Apfel, DLR, RHS-Verjüngung (UK, höchstens 25 % der Krone je Jahr) |

**Entscheidungsvorschlag zum open_issue („The live seed also names January."):** Februar und März behalten, Januar nicht aufnehmen. Januar ist fachlich nicht falsch, aber keine Quelle nennt ihn als besten Termin; die sächsische Quelle nennt ausdrücklich die Zeit direkt vor Vegetationsbeginn. Der Live-Seed sollte an das Profil angeglichen werden, nicht umgekehrt.

## Pyrus communis (Birne)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: vorwiegend altes, kurzes Holz | 2/3, einig | SN-Birne, RHS-Knospen (UK) |
| Hauptschnitt, Anker | vor Austrieb | vor Austrieb, in der Ruhezeit | 3/3, einig | SN-Schnitt, LWG-Apfel (nennt Birne ausdrücklich), RHS-Winter (UK) |
| Monate | 2, 3 | 2, 3 | März 3/3, Februar 2/3 | SN-Schnitt, RHS-Winter (UK); nur März: UNH (US, März bis Anfang April) |
| Nicht bei Frost schneiden | ja | frostfrei, belegt für den Verjüngungsschnitt | 1/3 | DLR |
| Werkzeug wegen Feuerbrand desinfizieren | ja | ja; an befallenen Bäumen nach jedem Schnitt, sonst nach jedem Baum | 3/3, einig | UBA (70 % Alkohol), Tirol (Unterscheidung befallen/unbefallen), SN-Feuerbrand |
| Verjüngung | nicht angegeben | verträglich, im Spätwinter, über mehrere Jahre | 2/3, einig | DLR (Kernobst), RHS-Verjüngung (UK) |

**open_issue:** keines. Hinweis: Die Desinfektion nach jedem Schnitt, wie sie der Steckbrief allgemein verlangt, ist nur für befallene Bäume belegt.

## Prunus avium (Süßkirsche)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: Bukettsprosse am mehrjährigen Holz | 1/3 | SN-Kirsche |
| Hauptschnitt, Anker | nach der Ernte | nach der Ernte; Schnitt während der Ernte ebenfalls möglich | 3/3, einig | SN-Schnitt, LWG-Apfel (Abschnitt Steinobst), RHS-Kirsche (UK); auch HD |
| Monate | 7, 8 | 7, 8; August ist der stärker belegte Monat | 2/3, einig | RHS-Kirsche (UK, Ende Juli oder August), HD (August) |
| September | Text im Steckbrief ja | nur bis Mitte September vertretbar | 1/3 | SN-Kirsche (Sperre ab Mitte September) |
| Meiden, Herbst und Winter | 12, 1, 2 | 10, 11, 12, 1, 2 | 3/3, einig | SN-Kirsche (Mitte September bis Ende Februar), HD (nur in der Vegetationszeit), RHS-Bleiglanz (UK, Sporen vor allem in Herbst und Winter) |
| Meiden, März bis Mai | 3, 4, 5 | nicht belegt als Sperre | 0/3, widersprüchlich | dagegen: SN-Kirsche (leichte Verjüngung am besten beim Knospenschwellen), HD (Schnitt in der Blüte möglich), RHS-Kirsche (UK, Erziehungsschnitt im zeitigen Frühjahr); RHS-Bleiglanz nennt aber Sporenflug von September bis Mai |
| Grund | Wunden schließen langsam, holzzerstörende Pilze | Wunden heilen im Winter schlecht, Rindenkrankheiten; dazu Bleiglanz und Bakterienbrand | 3/3, einig | SN-Kirsche, LWG-Kirsche (Heilung im Sommer besser), RHS-Kirsche (UK); auch HD, DLR |
| Verjüngung | nicht angegeben | verträglich in Etappen über zwei bis drei Jahre, nach der Ernte bzw. im Spätsommer | 2/3, einig | SN-Kirsche, DLR |

**Entscheidungsvorschlag zum open_issue (Tabelle Juli bis August, Text August bis September):** Juli und August festlegen, Anker „nach der Ernte" bleibt führend. September nicht als Ersatzmonat aufnehmen, weil die Hälfte des Monats in die sächsische Sperrzeit fällt. Die Sperre auf 10, 11, 12, 1, 2 ändern: Oktober und November fehlen bisher, März bis Mai sind nicht belegt.

## Prunus domestica (Pflaume, Zwetschge)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: ein- und zweijähriges sowie älteres Holz, Kurztriebe | 2/3, einig | RHS-Pflaume (UK), UC (US, Kurztriebe am zwei- bis dreijährigen Holz) |
| Hauptschnitt, Anker | nach der Ernte | nach der Ernte, für frühe und mittelfrühe Sorten | 3/3, einig | SN-Pflaume, LWG-Apfel (Abschnitt Steinobst), HD; RHS-Pflaume (UK) nennt Hochsommer |
| Monate | 8, 9 | 8, 9 aus Erntemonaten abgeleitet; Ende September als Grenze belegt | 1/3 | HD; RHS-Pflaume (UK) nennt für Pyramiden die dritte Juliwoche |
| Späte Sorten | nicht angegeben | nicht einheitlich | 1/3, widersprüchlich | SN-Pflaume (kommendes Frühjahr), LWG-Apfel (sehr späte Sorten im Winter), RHS-Pflaume (UK, Ruhezeit meiden) |
| Meiden | 12, 1, 2 | 10, 11, 12, 1, 2 | 3/3, einig bis auf sehr späte Sorten | SN-Pflaume (Herbst: kein ausreichender Wundkallus), HD (Abschluss bis Ende September), RHS-Pflaume (UK, Ruhezeit sowie Mitte bis Ende Herbst); LWG-Apfel weicht für sehr späte Sorten ab |
| Grund | Krankheiten und Fäulnis über Wunden | Rindenkrankheiten, Bleiglanz, Bakterienbrand | 2/3, einig | SN-Pflaume, RHS-Pflaume (UK) |
| Scharkavirus dringt über Schnittwunden ein (Steckbrief) | ja | nicht belegt | 0/3 | LfL nennt als Verbreitungswege Blattläuse sowie befallene Edelreiser und Unterlagen, keinen Winterschnitt |
| Verjüngung | nicht angegeben | über mehrere Sommer verteilen | 1/3 | RHS-Pflaume (UK) |

**open_issue:** keines eingetragen. **Vorschlag, eines anzulegen:** Bei Sorten mit Ernte ab Ende September führt der Anker „nach der Ernte" in die Sperrmonate. Die Sperre muss dann Vorrang haben; auf welchen Termin der Schnitt rückt, ist zwischen den Quellen offen. Die Scharka-Begründung im Steckbrief sollte korrigiert werden.

## Ribes rubrum (Rote Johannisbeere)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: Basis der Vorjahrestriebe und Kurztriebe am zwei- bis dreijährigen Holz | 3/3, einig | LWG-Johannis, RHS-Johannis (UK), PSU (US); S-Beeren setzt stärker auf einjähriges Holz |
| Schnitt nach der Ernte, Anker | nach der Ernte | nach der Ernte, vor allem bei starkem Wuchs | 2/3, einig | LWG-Johannis („bester Schnittzeitpunkt"), SN-Johannis; HD nur für sehr dichte Sträucher |
| Monate nach der Ernte | 7, 8 | nicht belegt, aus Erntemonaten abgeleitet | 0/3 | — |
| Schnitt vor Austrieb, Anker | vor Austrieb | in der Ruhezeit vor Austrieb, vor allem bei schwachem Wuchs | 3/3, einig | SN-Johannis (Winter), RHS-Johannis (UK), PSU (US); auch HD, Purdue (US) |
| Monate vor Austrieb | 2, 3 | 2, 3 | 3/3, einig | RHS-Johannis (UK), Purdue (US), PSU (US, März bis Anfang April); kein mitteleuropäischer Monatsbeleg |
| Zahl der Gerüstäste | 6 bis 10 | 8 bis 12 | 3/3, einig im Bereich | LWG-Johannis (10 bis 12), SN-Johannis (8 bis 12), RHS-Johannis (UK, bis 10); S-Beeren 12 bis 15 |
| Alte Triebe entfernen | dreijährige Äste (Steckbrief) | ab etwa vier Jahren, jährlich drei bis vier | 3/3, einig | LWG-Johannis (älter als vier bis fünf Jahre), SN-Johannis (nach etwa vier Jahren), Purdue (US, älter als drei Jahre) |
| Meiden | keine Angabe | nicht belegt | 0/3 | Grund für lichten Aufbau: Pilzbefall (LWG-Johannis, SN-Johannis) |
| Verjüngung | nicht angegeben | gesunder Strauch verträgt Rückschnitt auf den Stock | 1/3 | S-Beeren |

**open_issue:** keines. Beide Termine sind Alternativen, keine zwei Pflichtschnitte im Jahr: SN-Johannis wählt nach Wuchsstärke. Notiz auf „8 bis 12 kräftige Äste" ändern.

## Ribes uva-crispa (Stachelbeere)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: ein- bis dreijähriges Holz | 3/3, einig | LWG-Stachel, PSU (US), Purdue (US) |
| Schnitt vor Austrieb, Anker | vor Austrieb | vor Austrieb | 3/3, einig untereinander; LWG-Stachel weicht ab | RHS-Stachel (UK), PSU (US), Purdue (US); HD: Beerenobst eher im Winter |
| Monate | 2, 3 | 2, 3 | 3/3, einig | RHS-Stachel (UK), Purdue (US), PSU (US, März bis Anfang April); kein mitteleuropäischer Monatsbeleg |
| Schnitt nach der Ernte | nicht angegeben | „bester Schnittzeitpunkt" laut LWG | 1/3, widersprüchlich | LWG-Stachel; HD nur grob auslichten bei sehr dichten Sträuchern |
| Sommerschnitt | 6 | Mitte Juni bis Juli, Seitentriebe auf fünf Blätter; für Spaliere und als Option am Busch | 1/3, widersprüchlich | RHS-Stachel (UK); S-Beeren lehnt das Einkürzen einjähriger Triebe ausdrücklich ab |
| Jährlich 2 bis 3 älteste Triebe bodennah entfernen | ja | ein bis drei | 2/3, einig | LWG-Stachel (drei, älter als vier Jahre), RHS-Stachel (UK, ein bis drei, jährlich oder alle zwei Jahre) |
| Zahl der Gerüstäste (Steckbrief) | 6 bis 10 | 6 bis 10 | 2/3, einig im Bereich | LWG-Stachel (6 bis 8), RHS-Stachel (UK, 8 bis 10) |
| Grund für lichten Aufbau | Mehltau | Mehltau | 2/3, einig | LWG-Stachel, RHS-Stachel (UK) |
| Meiden | keine Angabe | nicht belegt | 0/3 | — |
| Verjüngung | nicht angegeben | Rückschnitt auf den Stock möglich | 1/3 | S-Beeren |

**open_issue:** keines eingetragen. **Vorschlag:** Winterschnitt behalten. Den Juni-Termin als Standard streichen, weil er nur einfach belegt ist und eine deutsche Fachberatung widerspricht. Den Schnitt nach der Ernte als Alternative mit open_issue aufnehmen (LWG gegen RHS und US-Beratung).

## Rubus fruticosus agg. (Brombeere)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: Seitentriebe der Vorjahresranken | 3/3, einig | LWG-Brombeere, S-Beeren, RHS-Brombeere (UK); auch SN-Brombeere |
| Abgetragene Ranken bodennah entfernen | ja | ja | 3/3, einig | wie oben |
| Zeitpunkt, Anker | nach der Ernte | nach der Ernte | 3/3, mit Gegenstimme | LWG-Brombeere, S-Beeren („gleich nach der Ernte"), RHS-Brombeere (UK); dagegen SN-Brombeere: „im Winter nach der Ernte" |
| Monate | 8, 9, 10 | 8, 9, 10; im Übrigen aus Erntemonaten abgeleitet | 1/3 | RHS-Brombeere (UK, „Sommer oder Herbst") |
| Seitentriebe der Jungranken einkürzen | nicht angegeben | Juli und August | 2/3, einig | LWG-Brombeere (auf zwei Augen), SN-Brombeere (auf drei bis vier Augen) |
| Meiden | keine Angabe | nicht belegt | 0/3 | — |
| Totaler Rückschnitt | nicht angegeben | bei Gallmilbenbefall im Spätherbst | 1/3 | LWG-Brombeere |

**open_issue:** keines. Der Sommerschnitt der Seitentriebe fehlt im Profil und ist in zwei deutschen Landesquellen mit denselben Monaten belegt; Aufnahme empfohlen. Diesjährig tragende Sorten (Primocane) wurden nicht geprüft.

## Rubus idaeus (Himbeere)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `both` auf Artebene: Sommersorten `old` (Vorjahresruten), Herbstsorten `new` (diesjährige Ruten) | 3/3, einig | LWG-Himbeere, S-Beeren, RHS-Himbeere (UK); auch SN-Himbeere |
| Sommerhimbeere, Anker | nach der Ernte | direkt nach der Ernte, abgetragene Ruten bodennah | 3/3, einig | LWG-Himbeere, SN-Himbeere, RHS-Himbeere (UK); auch S-Beeren, HD |
| Sommerhimbeere, Monate | 7, 8 | aus Erntezeit abgeleitet; Ernte Juni bis Juli belegt | 1/3 | S-Beeren |
| Sommerhimbeere, Grund | nicht angegeben | alte Ruten übertragen Rutenkrankheiten auf Jungruten | 3/3, einig | S-Beeren, HD, SN-Ruten |
| Herbsthimbeere, Anker | vor Austrieb | im Winter bis zeitigen Frühjahr, spätestens vor Austrieb | 3/3, einig | LWG-Himbeere, S-Beeren, RHS-Himbeere (UK); auch SN-Himbeere (Winter) |
| Herbsthimbeere, Monate | 2, 3 | 2, 3 | 2/3 je Monat, einig | Februar: LWG-Himbeere, RHS-Himbeere (UK); März: LWG-Himbeere, S-Beeren |
| Herbsthimbeere, Monate im Seed | 2 | nur Februar, obwohl auch der März belegt ist: Bodennahes Abschneiden fällt ab dem 1. März in die Verbotszeit (§ 39 Abs. 5 BNatSchG) | abgeleitet | — |
| Herbsthimbeere, alle Ruten bodennah | ja | ja, wenn nur die Herbsternte gewünscht ist | 3/3, einig | LWG-Himbeere, S-Beeren, RHS-Himbeere (UK); auch SN-Himbeere |
| Meiden | keine Angabe | nicht belegt | 0/3 | — |
| Verjüngung | nicht angegeben | nicht belegt | 0/3 | — |

**open_issue:** keines. Hinweis: Zweimal tragende Sorten bringen nach reinem Spitzenschnitt im Folgesommer eine zweite Ernte (S-Beeren, SN-Himbeere, RHS-Himbeere).

## Sambucus nigra (Schwarzer Holunder)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | `old` | `old`: Seitentriebe am einjährigen (letztjährigen) Holz | 3/3, einig | LWG-Holunder, LKO, S-Beeren |
| Hauptschnitt, Anker | vor Austrieb | vor Austrieb, in der Ruhezeit | 3/3, einig | LWG-Holunder (Spätwinter), LKO (Winterschnitt), RHS-Holunder (UK, starker Rückschnitt für Blattschmuck) |
| Monate | 2, 3 | 2, 3 | 3/3 für Februar, 2/3 für März | LWG-Holunder (Spätwinter), RHS-Holunder (UK), USU-Holunder (US, Februar oder März, Gattung mit *S. canadensis*) |
| „Für die Beerenernte nur auslichten" | ja | ungenau: abgetragene Fruchtruten jährlich ganz oder auf ein bis zwei Augen herausnehmen, 12 bis 15 einjährige Ruten stehen lassen | 3/3, einig zum Prinzip | LWG-Holunder (12 bis 15), LKO (13 bis 15), S-Beeren (scharf auf einjährige Triebe, ohne Zahl) |
| Überzählige Jungtriebe entfernen | nicht angegeben | nach der Blüte, Frühsommer | 2/3, einig zum Anker | LWG-Holunder, LKO („im Bereich der Blüte"; die Monatsangabe „Ende April" dort passt nicht zur Blüte Anfang Juni laut LWG) |
| Meiden | keine Angabe | nicht belegt | 0/3 | — |
| Verjüngung | verträgt harten Rückschnitt | verträglich; Ernteausfall im Folgejahr | 3/3, einig | RHS-Holunder (UK), Idaho (US, Gattung), Ontario (CA, *S. canadensis*) |

**open_issue:** keines. Notiz ersetzen: „Abgetragene Ruten herausnehmen, 12 bis 15 kräftige einjährige Ruten stehen lassen." Die jetzige Notiz lässt vermuten, dass vorsichtig geschnitten werden soll; die Quellen beschreiben einen kräftigen jährlichen Fruchtholzwechsel.

## Vaccinium corymbosum (Kulturheidelbeere)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Fruchtholz | nicht angegeben | `old`: einjährige Triebe, Knospen im Vorsommer angelegt | 2/3, einig | S-Beeren, NCSU (US) |
| Hauptschnitt, Anker | vor Austrieb | Ruhezeit, vor Austrieb | 3/3, einig | SN-Heidel (Winter), RHS-Heidel (UK), UConn (US); auch UVM, OSU-Heidel (US) |
| Monate | 2, 3 | 2, 3 | 3/3, einig | RHS-Heidel (UK, ideal Ende Februar bis Anfang März), OSU-Heidel (US, Januar bis Anfang März), UConn (US); kein mitteleuropäischer Monatsbeleg |
| Erst ab dem dritten Jahr | ja | ja, vorher nur Schadholz und Blütenknospen entfernen | 2/3, einig | RHS-Heidel (UK), UConn (US) |
| Alte Triebe bodennah entfernen | ja | ja | 3/3, einig | LWG-Heidel, RHS-Heidel (UK), UConn (US) |
| Häufigkeit | jährlich (Aktivität) | jährlich | 3/3, mit Gegenstimme | SN-Heidel, UConn (US), OSU-Heidel (US); dagegen LWG-Heidel: nur alle vier bis fünf Jahre |
| Höchstalter der Triebe | nicht angegeben | nicht einheitlich | 1/3, widersprüchlich | LWG-Heidel (drei Jahre), UConn (US, sechs Jahre), UVM (US, Ertrag lässt mit sechs bis acht Jahren nach) |
| Meiden | keine Angabe | Herbst eher ungünstig, keine Sperre ableitbar | 1/3, widersprüchlich | UVM (US) rät vom Herbst ab; RHS-Heidel (UK) erlaubt ab November |
| Verjüngung | nicht angegeben | verträglich; ein Drittel je Jahr über drei Jahre oder stärker | 2/3, einig | UConn (US), NCSU (US) |

**open_issue:** keines eingetragen. **Vorschlag:** jährlichen Schnitt behalten und die LWG-Abweichung als Notiz im Beleg festhalten.

## Lavandula angustifolia (Echter Lavendel)

| Aussage | bisheriger Wert | belegter Wert | Beleglage | Quellen |
|---|---|---|---|---|
| Blühholz | nicht angegeben | `new`: Blüte am Neuaustrieb desselben Jahres | 1/3 | DLR-Gehölz |
| Schnitt nach der Blüte, Anker | nach der Blüte (zweiter Schnitt) | nach der Blüte; mehrere Quellen nennen ihn als Hauptschnitt | 3/3, einig | SN-Lavendel, RHS-Lavendel (UK), NYBG (US); auch USU-Lavendel, UMD (US) |
| Monat nach der Blüte | 8 | 8 | 3/3, einig | RHS-Lavendel (UK, Spätsommer), NYBG (US, Spätsommer oder Frühherbst), UMD (US, nicht nach Mitte August); kein mitteleuropäischer Monatsbeleg |
| Umfang nach der Blüte | nicht angegeben | Blütenstände und etwa ein Drittel | 1/3, widersprüchlich | SN-Lavendel (ein Drittel), RHS-Lavendel (UK, 2,5 cm Laub), USU-Lavendel (US, die Hälfte) |
| Frühjahrsschnitt, Anker | vor Austrieb | Frühjahr, nach den stärkeren Frösten | 2/3 für „nach dem Frost" | SN-Lavendel („nach dem letzten Frost"), OSU-Lavendel (US); UMD (US) wartet auf den Neuaustrieb, NYBG (US) erlaubt Spätwinter |
| Monate Frühjahr | 3, 4 | März; April nur über die Frostbedingung | 2/3 für März | OSU-Lavendel (US, Anfang März), NYBG (US, zeitiges Frühjahr); SN-Lavendel nennt nur „Frühjahr" |
| Umfang Frühjahr | etwa zwei Drittel | ein bis zwei Drittel | 2/3, einig | SN-Lavendel, NYBG (US, auf ein Drittel der Höhe); RHS-Lavendel (UK) nur leicht nachschneiden |
| Nie ins alte Holz | ja | ja, treibt dort kaum aus | 3/3, einig | SN-Lavendel, RHS-Lavendel (UK), NYBG (US) |
| Meiden | keine Angabe | ab Mitte August | 1/3, widersprüchlich | UMD (US); NYBG (US) erlaubt noch den Frühherbst |
| Verjüngung | sonst verholzt und kahl | nicht verträglich; alte Pflanzen ersetzen | 3/3, einig bis auf eine Gegenstimme | RHS-Lavendel (UK, ersetzen), SN-Lavendel, UMD (US, starker Rückschnitt kann töten); DLR-Gehölz beschreibt stärkeren Rückschnitt älterer Halbsträucher, aus kurzen Triebstücken |

**open_issue:** keines eingetragen. **Vorschlag:** Schnitt nach der Blüte an erste Stelle setzen. Für das Frühjahr passt `before_bud_break` nicht gut. `last_frost` wäre wörtlich belegt, liegt in Mitteleuropa je nach Berechnung aber erst im Mai und damit kurz vor der Blüte. Deshalb steht im YAML-Block `calendar` mit März und April; das ist eine Modellentscheidung, kein Quellenbefund.

## Übergreifende Befunde

- Für „nach der Ernte" ist der Anker gut belegt, die Monate meist nicht. Die Ersatzmonate sollten aus den Erntemonaten der Sorte oder Art berechnet werden, nicht als eigener Fachwert gelten.
- Mitteleuropäische Monatsangaben fehlen für Johannisbeere, Stachelbeere, Kulturheidelbeere und Lavendel. Dort stützen UK- und US-Quellen die Monate.
- S-Sommer hält die pauschale Regel „immer nach der Ernte" für falsch und verlangt den Blick auf Wuchs und Ertrag der einzelnen Pflanze.

## Maschinenlesbare Fassung

`flowering_wood` ist bei *Prunus avium* und *Lavandula angustifolia* nur einfach (1/3) belegt. `support` zählt unabhängige Herausgeber (höchstens 3) getrennt für Anker und Monate; 0 bedeutet abgeleitet. Bei Monatslisten steht der Wert des schwächsten Monats. `sources` nennt gelesene Quellen, die mindestens den Anker stützen. Leere `avoid_months` bedeutet: keine belegte Sperre.

```yaml
Malus domestica:
  flowering_wood: old
  cuts:
    - activity: fruit-tree-winter-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 2
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866
        - https://www.berlin.de/pflanzenschutzamt/_assets/service/merkblaetter-ratgeber-und-broschueren/apfelbaeume.pdf
        - https://www.rhs.org.uk/fruit/apples/winter-pruning
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf
    - activity: fruit-tree-summer-cut
      anchor: calendar
      months: [8]
      support:
        anchor: 3
        months: 3
      optional: true
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866
        - https://www.stuttgart.de/medien/ibs/juni-riss-und-sommerschnitt22.pdf
        - https://www.berlin.de/pflanzenschutzamt/_assets/service/merkblaetter-ratgeber-und-broschueren/apfelbaeume.pdf
        - https://www.rhs.org.uk/fruit/apples/winter-pruning
  avoid_months: []
Pyrus communis:
  flowering_wood: old
  cuts:
    - activity: fruit-tree-winter-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 2
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf
        - https://www.rhs.org.uk/fruit/apples/winter-pruning
  avoid_months: []
Prunus avium:
  flowering_wood: old
  cuts:
    - activity: fruit-tree-summer-cut
      anchor: after_harvest
      months: [7, 8]
      support:
        anchor: 3
        months: 2
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf
        - https://www.rhs.org.uk/fruit/cherries/grow-your-own
        - https://www.heidelberg.de/7071_34581_34997_35029_213755_316535_407657_2473112_5508826_5510271.html
  avoid_months: [10, 11, 12, 1, 2]
Prunus domestica:
  flowering_wood: old
  cuts:
    - activity: fruit-tree-summer-cut
      anchor: after_harvest
      months: [8, 9]
      support:
        anchor: 3
        months: 1
      note: Gilt nicht für späte Sorten; Termin dort offen.
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/23396/documents/75487
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf
        - https://www.heidelberg.de/7071_34581_34997_35029_213755_316535_407657_2473112_5508826_5510271.html
  avoid_months: [10, 11, 12, 1, 2]
Ribes rubrum:
  flowering_wood: old
  cuts:
    - activity: berry-shrub-cut
      anchor: after_harvest
      months: [7, 8]
      support:
        anchor: 2
        months: 0
      note: Alternative zum Winterschnitt, bei starkem Wuchs.
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_johannisbeere_infoschrift_3165.pdf
        - https://publikationen.sachsen.de/bdb/artikel/13737/documents/38379
    - activity: berry-shrub-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 3
      note: Alternative zum Schnitt nach der Ernte, bei schwachem Wuchs.
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/13737/documents/38379
        - https://www.rhs.org.uk/fruit/redcurrants/grow-your-own
        - https://extension.psu.edu/home-fruit-plantings-gooseberries-and-currants
        - https://www.heidelberg.de/7071_34581_34997_35029_213755_316535_407657_2473112_5508826_5510271.html
        - https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-17-w.html
  avoid_months: []
Ribes uva-crispa:
  flowering_wood: old
  cuts:
    - activity: berry-shrub-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 3
      sources:
        - https://www.rhs.org.uk/fruit/gooseberries/gooseberry-pruning-and-training
        - https://extension.psu.edu/home-fruit-plantings-gooseberries-and-currants
        - https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-17-w.html
    - activity: berry-shrub-cut
      anchor: after_harvest
      months: [7, 8]
      support:
        anchor: 1
        months: 0
      optional: true
      note: Alternative; Quellen widersprechen sich, Monate abgeleitet.
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3167-schnitt_stachelbeere.pdf
  avoid_months: []
Rubus fruticosus agg.:
  flowering_wood: old
  cuts:
    - activity: berry-shrub-cut
      anchor: after_harvest
      months: [8, 9, 10]
      support:
        anchor: 3
        months: 1
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/brombeere_schnitt_3171.pdf
        - https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf
        - https://www.rhs.org.uk/fruit/blackberries/grow-your-own
    - activity: berry-shrub-cut
      anchor: calendar
      months: [7, 8]
      support:
        anchor: 2
        months: 2
      note: Nur Seitentriebe der Jungranken auf zwei bis vier Augen einkürzen.
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/brombeere_schnitt_3171.pdf
        - https://publikationen.sachsen.de/bdb/artikel/13623/documents/32842
  avoid_months: []
Rubus idaeus:
  flowering_wood: both
  cuts:
    - activity: berry-shrub-cut
      anchor: after_harvest
      months: [7, 8]
      support:
        anchor: 3
        months: 1
      variant: summer
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_beerenobst_himbeere_infoschrift.pdf
        - https://www.gartenakademie.sachsen.de/download/Pflege_von_Himbeeren.pdf
        - https://www.rhs.org.uk/fruit/raspberries/grow-your-own
        - https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf
        - https://www.heidelberg.de/7071_34581_34997_35029_213755_316535_407657_2473112_5508826_5510271.html
    - activity: berry-shrub-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 2
      variant: autumn
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_beerenobst_himbeere_infoschrift.pdf
        - https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf
        - https://www.rhs.org.uk/fruit/raspberries/grow-your-own
  avoid_months: []
Sambucus nigra:
  flowering_wood: old
  cuts:
    - activity: berry-shrub-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 2
      sources:
        - https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3157_info_bf.pdf
        - https://www.lko.at/mmedia/download/25.05.2005/1117020148.pdf
        - https://www.rhs.org.uk/plants/sambucus/growing-guide
        - https://extension.usu.edu/yardandgarden/research/elderberry-in-the-garden.php
  avoid_months: []
Vaccinium corymbosum:
  flowering_wood: old
  cuts:
    - activity: berry-shrub-cut
      anchor: before_bud_break
      months: [2, 3]
      support:
        anchor: 3
        months: 3
      sources:
        - https://publikationen.sachsen.de/bdb/artikel/13801/documents/40481
        - https://www.rhs.org.uk/fruit/blueberries/grow-your-own
        - https://extension.uconn.edu/?p=20563
        - https://www.uvm.edu/vtvegandberry/factsheets/pruningblueberries.html
        - https://extension.oregonstate.edu/news/prune-highbush-blueberries-every-winter-bigger-better-harvests
  avoid_months: []
Lavandula angustifolia:
  flowering_wood: new
  cuts:
    - activity: subshrub-cut
      anchor: after_bloom
      months: [8]
      support:
        anchor: 3
        months: 3
      sources:
        - https://www.gartenakademie.sachsen.de/download/Lavendel_ein_Stueck_Provence_im_eigenen_Garten.pdf
        - https://www.rhs.org.uk/advice/profile?pid=127
        - https://libanswers.nybg.org/faq/223401
        - https://extension.usu.edu/yardandgarden/research/english-lavender-in-the-garden.php
        - https://extension.umd.edu/resource/lavender
    - activity: subshrub-cut
      anchor: calendar
      months: [3, 4]
      support:
        anchor: 2
        months: 0
      note: Nach den stärkeren Frösten; März 2/3, April abgeleitet.
      sources:
        - https://www.gartenakademie.sachsen.de/download/Lavendel_ein_Stueck_Provence_im_eigenen_Garten.pdf
        - https://extension.oregonstate.edu/ask-extension/featured/when-best-time-prune-lavender
        - https://libanswers.nybg.org/faq/223401
        - https://extension.umd.edu/resource/lavender
  avoid_months: []
```
