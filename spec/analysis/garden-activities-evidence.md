# Belege für die Gartentätigkeiten

Stand: 2026-12-30. Geprüft: die 29 Einträge in `src/backend/app/migrations/seed_data/activities_garden.yaml`.
Die Recherche stammt von einem KI-Agenten. Sie ersetzt keine Prüfung durch eine Fachperson.

## Lesehilfe

- **Beleglage n/3:** Zahl der unabhängigen, wirklich gelesenen Quellen (höchstens 3 gezählt), die den genannten Wert stützen. Mehrere Seiten desselben Herausgebers zählen als eine.
- **Nicht unabhängig:** LWG-Merkblätter und Bayerische Gartenakademie; Grund- und Aufbaukurs der Gartenakademie RLP (Material der Hessischen Gartenakademie, 2001); Dujesiefken und die BUND-Broschüre. Berlin und Sachsen nennen für Hecken dieselben Termine; ein gemeinsamer Ursprung ist möglich.
- **(UK), (US):** Die Monate gelten dort. Für Mitteleuropa sind sie nur ein Anhalt; das Frühjahr beginnt in Südengland meist früher.
- **Nicht belegt:** In den gelesenen Quellen nicht gefunden. Das heißt nicht, dass der Wert falsch ist.
- Händler- und Ratgeberseiten wurden nicht verwendet. Rechtliche Fragen sind nicht bewertet; Angaben zum Vogelschutz stehen hier nur als Grund, den die Quelle nennt.
- `skill_level`: Keine Quelle verwendet diese Stufen. Belegt ist nur, wann ein Fachbetrieb empfohlen wird.

## Heckenpflege (`hedge-care`)

| slug | bisher | belegt | Beleglage | Quellen | Änderungsvorschlag |
|---|---|---|---|---|---|
| `hedge-trim` | calendar [6, 7, 8]; 1–2× pro Jahr; beginner | Juni: 3/3. Juli: LWG (Thuja) und Bayer. Gartenakademie, also ein Herausgeber. August umstritten: Bayer. Gartenakademie nennt bis etwa Ende August, Sachsen hält August/September für falsch (Neutrieb reift nicht aus). Zweiter Termin Ende Februar: Sachsen, Berlin. Häufigkeit ein- bis zweimal, starkwüchsige Hecken bis dreimal (Berlin, RHS). Trapezform belegt. | 3/3 (Juni); Juli 1/3 | [LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>)<br>[LWG 4256, Thuja](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/thuja_lebensbaum_infoschrift_4256.pdf>)<br>[Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>)<br>[RHS, Pruning hedges (UK)](<https://www.rhs.org.uk/plants/types/hedges/pruning-hedges>) | August streichen: [6, 7]. Rhythmus bleibt. Hinweise: Ende Februar als weiterer Termin; nicht an sonnigen Tagen (nur für Thuja belegt); bei Nestern verschieben. |
| `hedge-rejuvenation` | dormancy [11, 12, 1, 2]; alle 8–15 Jahre; intermediate | Winterruhe für laubabwerfende Hecken: Sachsen, Berlin, Bayer. Gartenakademie, RHS. Immergrüne erst im Frühjahr (RHS, Berlin). 8–15 Jahre: nicht belegt; 10–25 Jahre gelten für Feldhecken (Ostallgäu). Sachsen: stufenweise über 2–3 Jahre, auf den Stock setzen nur als letzter Versuch. Vogelwarte rät im Siedlungsraum davon ab. | 3/3 (Zeit); 0/3 (Intervall) | [LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>)<br>[Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[RHS, Hedge renovation (UK)](<https://www.rhs.org.uk/plants/types/hedges/renovation>)<br>[Landkreis Ostallgäu, Heckenpflege (Feldhecken)](<https://www.ostallgaeu.de/fileadmin/DistrictOffice/ServiceAdditionalServiceDocuments/Infoblatt_Heckenpflege.pdf>)<br>[Vogelwarte Sempach/BirdLife Schweiz (Abdruck Allschwil)](<https://www.allschwil.ch/de/aktuelles/meldungen-news/Merkblatt-Vogelschutz-Schnitt-von-Straeuchern-und-Hecken.pdf>) | Rhythmus auf as_needed. Beschreibung ändern: „über zwei bis drei Jahre stufenweise zurücknehmen; Nadelgehölze außer Eibe treiben aus altem Holz meist nicht aus“. Buche ist strittig (Sachsen: verträgt es nicht, RHS: ja). |
| `hedge-formative-cut` | before_bud_break [2]; calendar [6]; 1–2× pro Jahr; beginner | RHS: Laubhecken im Winter direkt nach der Pflanzung und im Folgewinter um etwa ein Drittel; Immergrüne im Frühjahr, Nadelgehölze im Sommer, Leittrieb stehen lassen. Hessen/RLP: Pflanzschnitt um ein Drittel. Vogelwarte: in den ersten zwei Jahren kein Schnitt nötig (naturnahe Hecken). | 1/3; Juni 0/3 | [RHS, Pruning hedges (UK)](<https://www.rhs.org.uk/plants/types/hedges/pruning-hedges>)<br>[GA RLP/Hessen 2001, Grundkurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf>)<br>[Vogelwarte Sempach/BirdLife Schweiz (Abdruck Allschwil)](<https://www.allschwil.ch/de/aktuelles/meldungen-news/Merkblatt-Vogelschutz-Schnitt-von-Straeuchern-und-Hecken.pdf>) | Junitermin streichen. Auf die ersten zwei Jahre begrenzen, höchstens einmal im Jahr. Diese Begrenzung kann das Schema nicht ausdrücken: in die Beschreibung. |
| `hedge-planting` | dormancy [10, 11]; before_bud_break [3, 4]; once; beginner | Herbst: LWG (Ende September bis Anfang Dezember), Sachsen (Herbst am besten), RHS (Laubfall bis Spätwinter). Frühjahr [3, 4]: nur LWG. Immergrüne im Frühherbst (LWG, RHS). Nicht in gefrorenen oder nassen Boden (RHS). | 3/3 (Herbst); 1/3 (Frühjahr) | [LWG 4151, Ideale Pflanzzeit](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf>)<br>[LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>)<br>[RHS, Planting hedges (UK)](<https://www.rhs.org.uk/plants/types/hedges/planting>) | Keine Änderung nötig. Ergänzen: Immergrüne möglichst schon ab September, frostfreier Boden. |
| `hedge-gap-planting` | dormancy [10, 11]; before_bud_break [3, 4]; as_needed; beginner | Pflanzzeit wie hedge-planting. Wässern: Sachsen (Anwachsphase), Berlin („eine Zeit lang“), RHS (die ersten zwei Jahre). Das eine Jahr ist nicht belegt. | 3/3 (Herbst); 1/3 (Frühjahr); 1/3 (zwei Jahre Wässern) | [LWG 4151, Ideale Pflanzzeit](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf>)<br>[LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>)<br>[RHS, Planting hedges (UK)](<https://www.rhs.org.uk/plants/types/hedges/planting>)<br>[RHS, Growing hedges (UK)](<https://www.rhs.org.uk/plants/types/hedges/growing-guide>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>) | Beschreibung: „in den ersten zwei Jahren bei Trockenheit wässern“ statt „im ersten Jahr“. |
| `hedge-removal` | dormancy [10, 11, 12, 1, 2]; once; advanced | Oktober bis Februar: Bayer. Gartenakademie (auch gärtnerisch sinnvoll, unbelaubt), Wien (außerhalb der Brutzeit). RHS beschreibt das Ausgraben kleiner Stubben von Hand, große durch Fachleute oder mit Maschine. „advanced“ und „samt Wurzeln“ als Pflicht: nicht belegt. | 2/3 | [Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[Stadt Wien, Vögel und Fledermäuse bei Baumschnitt](<https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf>)<br>[RHS, Removing trees and stumps (UK)](<https://www.rhs.org.uk/plants/types/trees/stump-removal>) | Keine Änderung der Monate. Der Grund ist vor allem der Vogelschutz, nicht die Pflanze; der Anker dormancy ist dafür nur eine Näherung. |

## Strauch- und Kletterpflanzenpflege (`shrub-care`)

| slug | bisher | belegt | Beleglage | Quellen | Änderungsvorschlag |
|---|---|---|---|---|---|
| `spring-shrub-thinning` | after_bloom [4, 5, 6]; alle 1–3 Jahre; intermediate | Direkt nach der Blüte, älteste Triebe bodennah: RHS, Wisconsin, Rutgers, Hessen/RLP, Berlin. Rhythmus: jährlich (RHS), alle 2–3 Jahre (Iowa, Berlin). | 3/3 | [RHS, Early-flowering shrubs (UK)](<https://www.rhs.org.uk/plants/types/shrubs/pruning-early-flowering>)<br>[Wisconsin, Deciduous shrubs (US)](<https://hort.extension.wisc.edu/articles/pruning-deciduous-shrubs/>)<br>[Rutgers FS1221 (US)](<https://extension.rutgers.edu/fs1221>)<br>[GA RLP/Hessen 2001, Grundkurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf>)<br>[GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>)<br>[Iowa State, Overgrown shrubs (US)](<https://yardandgarden.extension.iastate.edu/how-to/pruning-large-overgrown-shrubs>) | Keine Änderung. Hinweis: Frühsommerblüher (Pfeifenstrauch, Deutzie, Weigelie) lichtet Hessen/RLP im Winter aus. |
| `summer-shrub-cutback` | before_bud_break [2, 3]; jährlich; beginner | Bayer. Gartenakademie: März/April. RHS (UK): zeitiges bis mittleres Frühjahr, Winterschnitt meiden (Frost am Neutrieb). Berlin: zeitiges Frühjahr, auf zwei Knospen. Februar nur aus US-Quellen (Penn State, Rutgers). Jährlich: RHS. | 3/3 (März); 2/3 (April) | [Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[RHS, Summer/autumn shrubs (UK)](<https://www.rhs.org.uk/plants/types/shrubs/summer-autumn-pruning-guide>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>)<br>[Penn State, Deciduous shrubs (US)](<https://extension.psu.edu/programs/master-gardener/counties/beaver/news/pruning-deciduous-shrubs>)<br>[Rutgers FS1221 (US)](<https://extension.rutgers.edu/fs1221>) | Monate auf [3, 4]. Beschreibung stimmt. Berlin zählt Sommerflieder zu den Arten, die normalerweise keinen Rückschnitt brauchen; Bayer. Gartenakademie empfiehlt ihn. |
| `shrub-rejuvenation` | dormancy [11, 12, 1, 2]; alle 5–10 Jahre; intermediate | Ende des Winters: Hessen/RLP (nicht unter −6 °C), Iowa (März/Anfang April), Rutgers (vor dem Austrieb). Berlin lässt November bis März zu. 5–10 Jahre: nicht belegt; Berlin 3–5 Jahre (öffentliches Grün), Rutgers „nicht öfter als alle 3–5 Jahre“. Iowa: Flieder blüht 3–5 Jahre nicht. | 3/3 (Zeit); 0/3 (Intervall) | [GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[Iowa State, Overgrown shrubs (US)](<https://yardandgarden.extension.iastate.edu/how-to/pruning-large-overgrown-shrubs>)<br>[Rutgers FS1221 (US)](<https://extension.rutgers.edu/fs1221>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>)<br>[Wisconsin, Deciduous shrubs (US)](<https://hort.extension.wisc.edu/articles/pruning-deciduous-shrubs/>)<br>[NABU, Gehölzschnitt](<https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt>) | Anker before_bud_break [2, 3], Rhythmus as_needed. Beschreibung: „verträgt nicht jede Art; sonst über drei Jahre verteilen. Die Blüte fällt mindestens eine Saison aus, bei Flieder mehrere Jahre.“ |
| `berry-shrub-cut` | after_harvest [7, 8]; before_bud_break [2, 3]; jährlich; intermediate | Nach der Ernte: LWG, Stuttgart. Spätwinter: LWG und Stuttgart (Herbsthimbeeren), RHS (Schwarze Johannisbeere im Winter, UK). Jährlich: alle drei. | 2/3 (nach Ernte); 3/3 (Winterende, jährlich) | [LWG 3165, Johannisbeere](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_johannisbeere_infoschrift_3165.pdf>)<br>[LWG 3167, Stachelbeere](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3167-schnitt_stachelbeere.pdf>)<br>[LWG 3168, Himbeere](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_beerenobst_himbeere_infoschrift.pdf>)<br>[Stadt Stuttgart, Strauchbeerenschnitt](<https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf>)<br>[RHS, Blackcurrants (UK)](<https://www.rhs.org.uk/fruit/blackcurrants/grow-your-own>) | Werte bleiben. Beschreibung ergänzen: „Bei Herbsthimbeeren am Winterende alle Ruten bodennah abschneiden.“ Der jetzige Text („kräftige junge stehen lassen“) ist dafür falsch. |
| `subshrub-cut` | before_bud_break [3, 4]; after_bloom [8]; 1–2× pro Jahr; beginner | Frühjahr: Sachsen (nach dem letzten Frost), Hessen/RLP (nach dem Frost), RHS (mittleres Frühjahr, UK). Nach der Blüte: Sachsen, RHS. Zweimal: Sachsen; einmal: RHS. Nicht ins alte Holz: Sachsen, RHS. | 3/3 (Frühjahr); 2/3 (nach Blüte) | [Sächsische Gartenakademie, Lavendel](<https://www.gartenakademie.sachsen.de/download/Lavendel_ein_Stueck_Provence_im_eigenen_Garten.pdf>)<br>[GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[RHS, Evergreen shrubs (UK)](<https://www.rhs.org.uk/plants/types/shrubs/evergreen-pruning-guide>)<br>[RHS, Lavender (UK)](<https://www.rhs.org.uk/plants/lavender/growing-guide>) | Keine Änderung. Hinweis: Frühjahrsschnitt erst nach den stärkeren Frösten. |
| `rose-spring-cut` | forsythia_bloom [3, 4]; jährlich; intermediate | Forsythienblüte: Pflanzenschutzamt Berlin. Frühjahr nach dem Frost: Hessen/RLP. Februar/März: RHS (UK). März/April für „verschiedene Rosen“: Bayer. Gartenakademie. Strauch- und Kletterrosen höchstens um ein Drittel (Berlin); einmalblühende im Frühjahr nur totes Holz (Rutgers). | 3/3 (Frühjahr); 1/3 (Zeiger Forsythie) | [Pflanzenschutzamt Berlin, Gartenbrief 05-2026 (16.04.2026)](<https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf>)<br>[GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[RHS, Roses (UK)](<https://www.rhs.org.uk/plants/roses/pruning-guide>)<br>[Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[Rutgers FS1221 (US)](<https://extension.rutgers.edu/fs1221>) | Werte bleiben. Beschreibung einschränken: kräftig nur Beet-, Edel- und Zwergrosen; Strauch- und Kletterrosen leicht; einmalblühende nicht im Frühjahr einkürzen. |
| `rose-deadheading` | after_bloom [6, 7, 8, 9]; as_needed; beginner | Regelmäßig: Hessen/RLP. Den Sommer über: Rutgers, Iowa, RHS (Blütezeit). Iowa: Ende August/September aufhören. Einmalblühende brauchen es meist nicht (Iowa). | 3/3 (Tätigkeit); 1/3 (Ende im Spätsommer) | [GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[Rutgers, Summer rose care (US)](<https://hunterdon.njaes.rutgers.edu/garden/articles/summer-rose-care/>)<br>[Iowa State, Deadheading (US)](<https://yardandgarden.extension.iastate.edu/how-to/deadheading-herbaceous-ornamentals-and-roses>)<br>[RHS, Climbing roses (UK)](<https://www.rhs.org.uk/plants/roses/climbing/pruning-guide>) | September streichen: [6, 7, 8]. Der Beginn im Juni ist aus „Sommer“ abgeleitet, nicht wörtlich belegt. |
| `rose-hilling` | first_frost [11]; forsythia_bloom [3]; 2× pro Jahr; beginner | Anhäufeln: Iowa (Mitte November), New Hampshire und Purdue (nach starken Frösten); LWG empfiehlt es für die ersten Jahre, ohne Monat. Abnehmen: Iowa (Mitte März bis Anfang April); Berlin im April, bis Mitte Mai griffbereit halten. LWG: liegt die Veredelungsstelle 8–10 cm tief, nicht unbedingt nötig; ältere, unempfindliche Sorten mit Fichtenzweigen abdecken. | 3/3 (Spätherbst, US); 2/3 (Frühjahr) | [Iowa State, Overwinter roses (US)](<https://yardandgarden.extension.iastate.edu/how-to/how-overwinter-roses>)<br>[New Hampshire, Winter protection roses (US)](<https://extension.unh.edu/resource/winter-protection-roses>)<br>[Purdue, Hibernation for Roses (US)](<https://www.purdue.edu/hla/sites/yardandgarden/hibernation-for-roses/>)<br>[LWG, Rosen richtig pflanzen](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/rosen_richtig_pflanzen_infoschrift.pdf>)<br>[Pflanzenschutzamt Berlin, Gartenbrief 05-2026 (16.04.2026)](<https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf>) | Frühjahr auf [3, 4]. Beschreibung: „in den ersten Jahren; Erde von anderer Stelle nehmen“. Bei Hochstämmen sitzt die Veredelung oben: Krone einhüllen (LWG). |
| `rootstock-sucker-removal` | calendar [5, 6, 7, 8]; as_needed; intermediate | Sobald sie erscheinen: Iowa, Purdue (jederzeit). Regelmäßig: Hessen/RLP. Die Monate 5–8 sind nicht belegt. Reißen besser als schneiden: Hessen/RLP, RHS; Iowa und Purdue schneiden am Ansatz; LWG lässt beides zu. | 3/3 (laufend); 0/3 (Monate 5–8) | [GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>)<br>[RHS, Suckers and seedlings (UK)](<https://www.rhs.org.uk/plants/types/trees/removing-suckers-trees-shrubs>)<br>[Iowa State, Suckers (US)](<https://yardandgarden.extension.iastate.edu/how-to/managing-suckers-fruit-ornamental-and-shade-trees>)<br>[Purdue, Suckers (US)](<https://www.purdue.edu/hla/sites/yardandgarden/so-long-suckers/>)<br>[LWG 3167, Stachelbeere](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/3167-schnitt_stachelbeere.pdf>) | Monate auf [1–12]. Beschreibung: „Erde wegkratzen und am Ansatz abreißen; nur wenn das nicht geht, dort abschneiden.“ |
| `hydrangea-cut` | before_bud_break [2, 3]; jährlich; intermediate | Rispen- und Schneeballhortensie Spätwinter/Frühjahr: RHS, Clemson, New Hampshire; Rispenhortensie auch Hessen/RLP. Bauernhortensie: RHS alte Blütenstände im zeitigen Frühjahr; Clemson direkt nach der Blüte; New Hampshire wartet den Austrieb ab. Kletterhortensie nach der Blüte (RHS). | 3/3 (Rispe/Schneeball); 1/3 (Bauernhortensie) | [RHS, Hydrangea (UK)](<https://www.rhs.org.uk/plants/hydrangea/pruning-guide>)<br>[Clemson, Hydrangeas (US)](<https://hgic.clemson.edu/pruning-hydrangeas/>)<br>[New Hampshire, Hydrangeas (US)](<https://extension.unh.edu/resource/pruning-hydrangeas-fact-sheet>)<br>[GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>) | Werte bleiben. Beschreibung ergänzen: Kletterhortensien nach der Blüte schneiden. „Nur ausputzen“ ist richtig; RHS nimmt zusätzlich ein bis zwei älteste Triebe heraus. |
| `clematis-cut` | before_bud_break [2, 3]; jährlich; intermediate | Spätblüher (Gruppe 3) am Winterende kräftig: RHS (Februar, UK), Delaware, Hessen/RLP. Frühblüher (Gruppe 1) nur nach der Blüte: dieselben drei. Gruppe 2 leicht vor dem Austrieb, RHS zusätzlich nach dem ersten Flor. Hessen/RLP nummeriert die Gruppen anders. | 3/3 | [RHS, Clematis (UK)](<https://www.rhs.org.uk/plants/clematis/pruning-guide>)<br>[Delaware, Clematis (US)](<https://www.udel.edu/content/dam/udelImages/canr/pdfs/extension/factsheets/Clematis.pdf>)<br>[GA RLP/Hessen 2001, Aufbaukurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf>) | Zweiten Zeitraum ergänzen: after_bloom [4, 5] (Monate UK). Ein einziger Termin vor dem Austrieb nimmt Frühblühern die Blüte. In Texten Blütezeit statt nur Gruppennummer nennen. |
| `climber-training` | calendar [5, 6, 7, 8]; as_needed; beginner | Locker binden, Bindungen regelmäßig prüfen, kein Draht: RHS. Kletterrosen im Herbst anbinden (RHS), Spreizklimmer im Winter schneiden und binden (Bern). Monate 5–8: nicht belegt. | 1/3 (Tätigkeit); 0/3 (Monate) | [RHS, Tying in climbers (UK)](<https://www.rhs.org.uk/plants/types/climbers/how-to-tie-in-climbers>)<br>[RHS, Climbing roses (UK)](<https://www.rhs.org.uk/plants/roses/climbing/pruning-guide>)<br>[Stadt Bern, Praxishandbuch Fassadenbegrünung](<https://www.bern.ch/themen/umwelt-natur-und-energie/klima/klimaanpassung/selbst-massnahmen-umsetzen/begruente-fassaden/downloads/Berner_Praxishandbuch_Biodiversitaet_Fassadenbegruenung.pdf>) | Monate als Annahme kennzeichnen. Beschreibung ergänzen: Bindungen regelmäßig prüfen und lockern. |
| `facade-greening-cut` | calendar [6, 7, 8]; 1–2× pro Jahr; intermediate | Ein- bis zweimal jährlich: Wien; jährlich prüfen: Bern. Zeitpunkt nur Bern: Spätsommer. Dach, Rinnen, Fenster freihalten: beide. Juni: nicht belegt. | 2/3 (Rhythmus); 1/3 (Zeit) | [Stadt Wien, FAQ Fassadenbegrünung](<https://www.wien.gv.at/pdf/ma22/fassadenbegruenung-faq.pdf>)<br>[Stadt Bern, Praxishandbuch Fassadenbegrünung](<https://www.bern.ch/themen/umwelt-natur-und-energie/klima/klimaanpassung/selbst-massnahmen-umsetzen/begruente-fassaden/downloads/Berner_Praxishandbuch_Biodiversitaet_Fassadenbegruenung.pdf>)<br>[Bezirksamt Charlottenburg-Wilmersdorf](<https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php>) | Monate auf [8, 9] (schont auch späte Bruten). Blauregen hat eigene Termine: Juli/August und Winter (Berlin). |
| `topiary-cut` | calendar [6, 8]; 1–3× pro Jahr; intermediate | Früh- oder Spätsommer, ein- bis zweimal, starkwüchsige öfter: RHS. Buchs: Sachsen vor dem Johannistrieb, RHS im August. Trüber Tag: nur LWG für Thuja belegt. | 2/3 (Juni); 1/3 (August) | [RHS, Topiary (UK)](<https://www.rhs.org.uk/plants/types/hedges/topiary>)<br>[RHS, Box (UK)](<https://www.rhs.org.uk/plants/box/growing-guide>)<br>[LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>)<br>[LWG 4256, Thuja](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/thuja_lebensbaum_infoschrift_4256.pdf>) | Keine Änderung. Bei Buchs widersprechen sich Juni und August. |
| `runner-control` | calendar [3, 4, 5, 6, 7, 8, 9, 10]; as_needed; beginner | Mit Wurzel ausreißen/ausgraben: Thurgau, RHS. Thurgau: Mai bis November mehrmals, über mehrere Jahre (nur Essigbaum). Iowa: sobald sie erscheinen. Monate 3 und 4: nicht belegt. | 2/3 (Tätigkeit); 1/3 (Monate) | [Kanton Thurgau, Essigbaum](<https://umwelt.tg.ch/public/upload/assets/103844/Bekaempfungsempfehlung_Essigbaum.pdf?fp=1>)<br>[RHS, Suckers and seedlings (UK)](<https://www.rhs.org.uk/plants/types/trees/removing-suckers-trees-shrubs>)<br>[Iowa State, Suckers (US)](<https://yardandgarden.extension.iastate.edu/how-to/managing-suckers-fruit-ornamental-and-shade-trees>) | Beschreibung ergänzen: über mehrere Jahre wiederholen; bei Essigbaum verstärkt Fällen die Wurzelbrut. Monate [5–11] nur für Essigbaum belegt. |
| `shrub-planting` | dormancy [10, 11]; before_bud_break [3, 4]; once; beginner | Herbst: LWG, RHS (Verpflanzen Ende Oktober bis Mitte März, UK), Sachsen (Hecken). Frühjahr: LWG; RHS für Immergrüne (Ende März). Frostempfindliche wie Hortensie und Hibiskus nur im Frühjahr (LWG). | 3/3 (Herbst); 2/3 (Frühjahr) | [LWG 4151, Ideale Pflanzzeit](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf>)<br>[RHS, Moving trees and shrubs (UK)](<https://www.rhs.org.uk/plants/types/trees/moving-trees-shrubs>)<br>[LfULG Sachsen, Geschnittene Hecken](<https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074>) | Werte bleiben. Beschreibung: „mit großem Ballen“ gilt fürs Umpflanzen; wurzelnackte Ware ist üblich. Frostempfindliche Arten nur im Frühjahr. |

## Baumpflege (`tree-care`)

| slug | bisher | belegt | Beleglage | Quellen | Änderungsvorschlag |
|---|---|---|---|---|---|
| `fruit-tree-winter-cut` | dormancy [1, 2, 3]; jährlich; intermediate | Spätwinter: Sachsen (am besten direkt vor Vegetationsbeginn, möglich November bis Mitte April), LWG, Iowa; RHS November bis Anfang März. Rhythmus: jährlich (RHS), jährlich oder alle 2–3 Jahre (Sachsen). Steinobst im Sommer: LWG, Sachsen, RHS; LWG-Ausnahme: sehr späte Zwetschgen. | 3/3 | [Sachsen, Obstgehölzschnitt](<https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866>)<br>[LWG 3164, Winterschnitt Apfel](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf>)<br>[RHS, Apples winter pruning (UK)](<https://www.rhs.org.uk/fruit/apples/winter-pruning>)<br>[Iowa State, Apple trees (US)](<https://yardandgarden.extension.iastate.edu/how-to/pruning-apple-trees>)<br>[Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>) | Rhythmus auf 1–3 Jahre. Monate bleiben, Februar/März bevorzugt. |
| `fruit-tree-summer-cut` | after_harvest [7, 8]; jährlich; intermediate | Steinobst nach der Ernte: LWG, Sachsen, RHS (Kirsche, Ende Juli/August). Kernobst: Sachsen 20. August bis 5. September, Stuttgart ab Mitte August, RHS Mitte/Ende August (Spalierformen). Stuttgart: Wasserschosse ab Anfang Juni reißen, nicht schneiden; Sommerschnitt nur bei starkem Wuchs. | 3/3 | [LWG 3164, Winterschnitt Apfel](<https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf>)<br>[Sachsen, Obstgehölzschnitt](<https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866>)<br>[RHS, Cherries (UK)](<https://www.rhs.org.uk/fruit/cherries/grow-your-own>)<br>[Stadt Stuttgart, Juniriss und Sommerschnitt](<https://www.stuttgart.de/medien/ibs/juni-riss-und-sommerschnitt22.pdf>)<br>[RHS, Apples/pears summer pruning (UK)](<https://www.rhs.org.uk/fruit/apples/summer-pruning>)<br>[LK Burgenland/Steiermark, Steinobst](<https://bgld.lko.at/grundlegendes-zum-steinobstschnitt+2400+4230845>) | Zweiten Zeitraum für Kernobst ergänzen: calendar [8, 9]. after_harvest passt dort nicht, geschnitten wird vor der Ernte. Beschreibung: Wasserschosse im Juni ausreißen. |
| `tree-formative-cut` | before_bud_break [2, 3]; jährlich; advanced | Winter/vor dem Austrieb: RHS (Ziergehölze), Sachsen (Obst). BUND: Sommer vorzuziehen, Winter ungünstig. Rhythmus: Obst jährlich bis zum 4./5. Standjahr (Sachsen), Straßenbäume alle 2–3 Jahre (BUND). ISA: erst ab dem 2./3. Jahr mehr als Totholz schneiden. | 2/3 (Zeit, BUND widerspricht); 2/3 (Rhythmus) | [RHS, Formative pruning (UK)](<https://www.rhs.org.uk/plants/types/trees/formative-pruning>)<br>[Sachsen, Obstgehölzschnitt](<https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866>)<br>[BUND M-V, Jungbaumpflege](<https://www.bund-mecklenburg-vorpommern.de/fileadmin/mv/PDF/Alleen/Publikationen/Baumpflege-Nachdruck-2024-web.pdf>)<br>[ISA, Pruning Young Trees (US)](<https://seattle.gov/documents/Departments/Trees/PlantingAndCare/Pruning/Pruning_Young_Trees.pdf>) | Rhythmus auf 1–3 Jahre. Nach Obst- und Zierbaum trennen oder in der Beschreibung unterscheiden. |
| `deadwood-removal` | calendar [1–12]; as_needed; advanced | Jederzeit: Planegg, ISA, Bayer. Gartenakademie (dürre Äste). Fachbetrieb bei Arbeiten über dem Boden oder mit Motorgerät: ISA, Penn State, Colorado. Totholz als Lebensraum möglichst belassen: BUND, RHS. | 3/3 | [Gemeinde Planegg, Baumpflege](<https://www.planegg.de/_Resources/Persistent/b/1/d/3/b1d3483c516f176c917f7be513ad0e59ff04eab9/Baumpflege%20fachgerecht.pdf>)<br>[ISA, Pruning Mature Trees (US)](<https://seattle.gov/documents/Departments/Trees/PlantingAndCare/Pruning/Pruning_MatureTrees.pdf>)<br>[Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[Penn State, Landscape trees (US)](<https://extension.psu.edu/pruning-landscape-trees>)<br>[Colorado State, Mature trees (US)](<https://extension.colostate.edu/resource/pruning-mature-shade-trees/>)<br>[BUND M-V, Jungbaumpflege](<https://www.bund-mecklenburg-vorpommern.de/fileadmin/mv/PDF/Alleen/Publikationen/Baumpflege-Nachdruck-2024-web.pdf>)<br>[RHS, Removing trees and stumps (UK)](<https://www.rhs.org.uk/plants/types/trees/stump-removal>) | professional_recommended: true ergänzen. Beschreibung stimmt. |
| `crown-care` | calendar [10, 11, 12, 1, 2]; alle 3–10 Jahre; advanced, Fachbetrieb empfohlen | Widerspruch: Planegg nennt Herbst/Winter falsch, April am besten, Ahorn im Juli; Dujesiefken: größere Schnitte im Winter meiden, Abschottung Juni/Juli am besten; BUND ebenso (von Dujesiefken nicht unabhängig). RHS: Winterruhe oder Spätsommer. ISA: starken Schnitt im Frühjahrstrieb meiden. Wien: Baumschnitt zum Vogelschutz von Oktober bis Februar. 3–10 Jahre: nicht belegt; alte gesunde Bäume nur mit Anlass schneiden (Colorado, ISA, Planegg). Fachbetrieb: ISA, Colorado, Penn State, RHS. | 2/3 (Vegetationszeit); 0/3 (Intervall); 3/3 (Fachbetrieb) | [Gemeinde Planegg, Baumpflege](<https://www.planegg.de/_Resources/Persistent/b/1/d/3/b1d3483c516f176c917f7be513ad0e59ff04eab9/Baumpflege%20fachgerecht.pdf>)<br>[Dujesiefken 2017, Schnittzeitpunkt](<https://www.bund-mecklenburg-vorpommern.de/fileadmin/mv/PDF/Alleen/Tagungsjahr/2017/09_Dujesiefken_Gibt_es_einen_optimalen_Schnittzeitpunkt_fuer_Baeume.pdf>)<br>[BUND M-V, Jungbaumpflege](<https://www.bund-mecklenburg-vorpommern.de/fileadmin/mv/PDF/Alleen/Publikationen/Baumpflege-Nachdruck-2024-web.pdf>)<br>[RHS, Reducing tree size (UK)](<https://www.rhs.org.uk/plants/types/trees/reducing-size-safely>)<br>[ISA, Pruning Mature Trees (US)](<https://seattle.gov/documents/Departments/Trees/PlantingAndCare/Pruning/Pruning_MatureTrees.pdf>)<br>[Stadt Wien, Vögel und Fledermäuse bei Baumschnitt](<https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf>)<br>[Colorado State, Mature trees (US)](<https://extension.colostate.edu/resource/pruning-mature-shade-trees/>)<br>[Penn State, Landscape trees (US)](<https://extension.psu.edu/pruning-landscape-trees>) | Baumbiologisch [4–8] statt [10–2], Rhythmus as_needed. **Entscheidung nötig**, weil der Vogelschutz für den Winter spricht. Vorschlag: Begutachtung ganzjährig, den Schnitttermin legt der Fachbetrieb nach Art und Nestkontrolle fest. |
| `tree-felling` | dormancy [10, 11, 12, 1, 2]; once; advanced, Fachbetrieb empfohlen | Oktober bis Februar: nur Wien (Vogelschutz). Ein gärtnerischer Grund ist nicht belegt; Hessen/RLP nennt sogar den Sommer, wenn Wiederaustrieb schwach bleiben soll. Fachbetrieb/Fachkunde: RHS (große Bäume), SVLFG (Unfallgefahr). | 1/3 (Zeit); 2/3 (Fachbetrieb) | [Stadt Wien, Vögel und Fledermäuse bei Baumschnitt](<https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf>)<br>[GA RLP/Hessen 2001, Grundkurs](<https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf>)<br>[RHS, Removing trees and stumps (UK)](<https://www.rhs.org.uk/plants/types/trees/stump-removal>)<br>[SVLFG-Broschüre Baumarbeiten (Kopie LfULG)](<https://www.lfulg.sachsen.de/download/verwaltungsportal/Nachlese_KAM_Baumarbeiten.pdf>) | Monate als Vogelschutz kennzeichnen. Beschreibung nennt nur die Behörde: Fachbetrieb und Kontrolle auf Nester und Fledermäuse (Wien: ganzjährig) ergänzen. |

## Tierschutz im Garten (`wildlife-protection`)

| slug | bisher | belegt | Beleglage | Quellen | Änderungsvorschlag |
|---|---|---|---|---|---|
| `nest-check` | calendar [1–12]; as_needed; beginner | Vor jedem Schnitt: Bayer. Gartenakademie, RHS, NABU (ab April), Wien. Ein- und ausfliegende Vögel als Zeichen: Bayer. Gartenakademie. Bei Fund verschieben, bis die Jungen ausgeflogen sind: Bayer. Gartenakademie, RHS. „Aus der Nähe“: nicht belegt; Wien hält bei Gebüsch ein Fernglas für ausreichend. | 3/3 | [Bayer. Gartenakademie, Gartentipps 03/2024 (Abdruck Stadt Waldmünchen)](<https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf>)<br>[RHS, How to trim a hedge (UK)](<https://www.rhs.org.uk/plants/types/hedges/how-to-trim-a-hedge>)<br>[NABU, Gehölzschnitt](<https://www.nabu.de/aktiv-werden/naturnah-gaertnern/pflanzen-und-pflanztipps/der-richtige-gehoelzschnitt>)<br>[Stadt Wien, Vögel und Fledermäuse bei Baumschnitt](<https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf>) | Beschreibung ändern: „Vor jedem Schnitt aus einigem Abstand, am besten mit Fernglas, einige Zeit auf ein- und ausfliegende Vögel achten. Bei besetztem Nest warten, bis die Jungen ausgeflogen sind.“ Fledermäuse ganzjährig beachten. |

## Offene Punkte

- **Zu entscheiden:** `crown-care`. Baumbiologie (Vegetationszeit) und Vogelschutz (Oktober bis Februar) sprechen für verschiedene Zeiten.
- **Nicht belegt:** Monate von `climber-training` und `rootstock-sucker-removal`; Juni bei `hedge-formative-cut`; Intervalle von `hedge-rejuvenation`, `shrub-rejuvenation` und `crown-care`; alle `skill_level`-Werte.
- **Nur eine Quelle:** Zeit von `facade-greening-cut`, `tree-felling`, `runner-control` und `hedge-formative-cut`.
- **Widersprüche zwischen Quellen:** Heckenschnitt im August, Buchs im Juni oder August, Verjüngung von Buche, Sommerflieder mit oder ohne Rückschnitt, Jungbaumschnitt im Winter oder Sommer.
- **Schema:** Eine Begrenzung auf die ersten Jahre lässt sich in `recurrence` nicht ausdrücken (`hedge-formative-cut`, `tree-formative-cut`, `rose-hilling`).
- **Nicht erreichbar:** unter anderem das LWG-Rosenmerkblatt, der NABU-Schnittkalender und Seiten der Universitäten Minnesota und Massachusetts. Sie sind nicht berücksichtigt.

## Belegte Werte (YAML)

Enthalten sind nur Einträge mit mindestens einer Quelle für die Zeit; `climber-training` fehlt deshalb. Für `evidence.status: sourced` verlangt das Schema drei übereinstimmende Quellen. Mit weniger als drei `sources` ist das nicht erfüllt. Auch bei drei Quellen gilt die Einschränkung in der Spalte „Beleglage“, wenn nur ein Teil der Monate oder der Rhythmus nicht gestützt ist.

```yaml
hedge-trim:
  timing:
    - { anchor: calendar, fallback_months: [6, 7] }
  recurrence: { kind: times_per_year, min: 1, max: 2 }
  sources:
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/thuja_lebensbaum_infoschrift_4256.pdf"
    - "https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php"
hedge-rejuvenation:
  timing:
    - { anchor: dormancy, fallback_months: [11, 12, 1, 2] }
  recurrence: { kind: as_needed }
  sources:
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
    - "https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php"
    - "https://www.rhs.org.uk/plants/types/hedges/renovation"
hedge-formative-cut:
  timing:
    - { anchor: dormancy, fallback_months: [11, 12, 1, 2] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.rhs.org.uk/plants/types/hedges/pruning-hedges"
hedge-planting:
  timing:
    - { anchor: dormancy, fallback_months: [10, 11] }
    - { anchor: before_bud_break, fallback_months: [3, 4] }
  recurrence: { kind: once }
  sources:
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf"
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
    - "https://www.rhs.org.uk/plants/types/hedges/planting"
hedge-gap-planting:
  timing:
    - { anchor: dormancy, fallback_months: [10, 11] }
    - { anchor: before_bud_break, fallback_months: [3, 4] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf"
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
    - "https://www.rhs.org.uk/plants/types/hedges/planting"
hedge-removal:
  timing:
    - { anchor: dormancy, fallback_months: [10, 11, 12, 1, 2] }
  recurrence: { kind: once }
  sources:
    - "https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf"
    - "https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf"
spring-shrub-thinning:
  timing:
    - { anchor: after_bloom, fallback_months: [4, 5, 6] }
  recurrence: { kind: interval_years, min: 1, max: 3 }
  sources:
    - "https://www.rhs.org.uk/plants/types/shrubs/pruning-early-flowering"
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/15B37B8B6D7C9737C12571490036FEAD/$FILE/Grundkurs%20Schnitt%20fuer%20Kommunalbedienstete.pdf"
    - "https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php"
summer-shrub-cutback:
  timing:
    - { anchor: before_bud_break, fallback_months: [3, 4] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf"
    - "https://www.rhs.org.uk/plants/types/shrubs/summer-autumn-pruning-guide"
    - "https://www.berlin.de/ba-charlottenburg-wilmersdorf/verwaltung/aemter/strassen-und-gruenflaechen/gruenflaechen/artikel.1626809.php"
shrub-rejuvenation:
  timing:
    - { anchor: before_bud_break, fallback_months: [2, 3] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
    - "https://yardandgarden.extension.iastate.edu/how-to/pruning-large-overgrown-shrubs"
    - "https://extension.rutgers.edu/fs1221"
berry-shrub-cut:
  timing:
    - { anchor: after_harvest, fallback_months: [7, 8] }
    - { anchor: before_bud_break, fallback_months: [2, 3] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/schnitt_beerenobst_himbeere_infoschrift.pdf"
    - "https://www.stuttgart.de/medien/ibs/strauchbeerenschnitt2026.pdf"
    - "https://www.rhs.org.uk/fruit/blackcurrants/grow-your-own"
subshrub-cut:
  timing:
    - { anchor: before_bud_break, fallback_months: [3, 4] }
    - { anchor: after_bloom, fallback_months: [8] }
  recurrence: { kind: times_per_year, min: 1, max: 2 }
  sources:
    - "https://www.gartenakademie.sachsen.de/download/Lavendel_ein_Stueck_Provence_im_eigenen_Garten.pdf"
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
    - "https://www.rhs.org.uk/plants/types/shrubs/evergreen-pruning-guide"
rose-spring-cut:
  timing:
    - { anchor: forsythia_bloom, fallback_months: [3, 4] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf"
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
    - "https://www.rhs.org.uk/plants/roses/pruning-guide"
rose-deadheading:
  timing:
    - { anchor: after_bloom, fallback_months: [6, 7, 8] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
    - "https://hunterdon.njaes.rutgers.edu/garden/articles/summer-rose-care/"
    - "https://yardandgarden.extension.iastate.edu/how-to/deadheading-herbaceous-ornamentals-and-roses"
rose-hilling:
  timing:
    - { anchor: first_frost, fallback_months: [11] }
    - { anchor: forsythia_bloom, fallback_months: [3, 4] }
  recurrence: { kind: times_per_year, min: 2, max: 2 }
  sources:
    - "https://yardandgarden.extension.iastate.edu/how-to/how-overwinter-roses"
    - "https://extension.unh.edu/resource/winter-protection-roses"
    - "https://www.purdue.edu/hla/sites/yardandgarden/hibernation-for-roses/"
    - "https://www.berlin.de/pflanzenschutzamt/_assets/stadtgruen/beratung/freizeitgaertner/berliner-gartenbrief-nr-05-26.pdf"
rootstock-sucker-removal:
  timing:
    - { anchor: calendar, fallback_months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
    - "https://yardandgarden.extension.iastate.edu/how-to/managing-suckers-fruit-ornamental-and-shade-trees"
    - "https://www.purdue.edu/hla/sites/yardandgarden/so-long-suckers/"
hydrangea-cut:
  timing:
    - { anchor: before_bud_break, fallback_months: [2, 3] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.rhs.org.uk/plants/hydrangea/pruning-guide"
    - "https://hgic.clemson.edu/pruning-hydrangeas/"
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
clematis-cut:
  timing:
    - { anchor: before_bud_break, fallback_months: [2, 3] }
    - { anchor: after_bloom, fallback_months: [4, 5] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.rhs.org.uk/plants/clematis/pruning-guide"
    - "https://www.udel.edu/content/dam/udelImages/canr/pdfs/extension/factsheets/Clematis.pdf"
    - "https://www.gartenakademie.rlp.de/Internet/global/Themen.nsf/(Web_P_GA_XP_Kat_UKat)/2F98103E0DA1B202C12571490037743C/$FILE/Aufbaukurs%20Schnitt%20fuer%20Kommunalbedienstete%20mit%20Bilder.pdf"
facade-greening-cut:
  timing:
    - { anchor: calendar, fallback_months: [8, 9] }
  recurrence: { kind: times_per_year, min: 1, max: 2 }
  sources:
    - "https://www.wien.gv.at/pdf/ma22/fassadenbegruenung-faq.pdf"
    - "https://www.bern.ch/themen/umwelt-natur-und-energie/klima/klimaanpassung/selbst-massnahmen-umsetzen/begruente-fassaden/downloads/Berner_Praxishandbuch_Biodiversitaet_Fassadenbegruenung.pdf"
topiary-cut:
  timing:
    - { anchor: calendar, fallback_months: [6, 8] }
  recurrence: { kind: times_per_year, min: 1, max: 3 }
  sources:
    - "https://www.rhs.org.uk/plants/types/hedges/topiary"
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
runner-control:
  timing:
    - { anchor: calendar, fallback_months: [5, 6, 7, 8, 9, 10, 11] }
  recurrence: { kind: as_needed }
  sources:
    - "https://umwelt.tg.ch/public/upload/assets/103844/Bekaempfungsempfehlung_Essigbaum.pdf?fp=1"
shrub-planting:
  timing:
    - { anchor: dormancy, fallback_months: [10, 11] }
    - { anchor: before_bud_break, fallback_months: [3, 4] }
  recurrence: { kind: once }
  sources:
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/infoschrift_ideale_pflanzzeit.pdf"
    - "https://www.rhs.org.uk/plants/types/trees/moving-trees-shrubs"
    - "https://publikationen.sachsen.de/bdb/artikel/11479/documents/63074"
fruit-tree-winter-cut:
  timing:
    - { anchor: dormancy, fallback_months: [1, 2, 3] }
  recurrence: { kind: interval_years, min: 1, max: 3 }
  sources:
    - "https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866"
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf"
    - "https://www.rhs.org.uk/fruit/apples/winter-pruning"
fruit-tree-summer-cut:
  timing:
    - { anchor: after_harvest, fallback_months: [7, 8] }
    - { anchor: calendar, fallback_months: [8, 9] }
  recurrence: { kind: interval_years, min: 1, max: 1 }
  sources:
    - "https://www.lwg.bayern.de/mam/cms06/gartenakademie/dateien/winterschnitt_apfel_infoschrift_3164.pdf"
    - "https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866"
    - "https://www.stuttgart.de/medien/ibs/juni-riss-und-sommerschnitt22.pdf"
tree-formative-cut:
  timing:
    - { anchor: before_bud_break, fallback_months: [2, 3] }
  recurrence: { kind: interval_years, min: 1, max: 3 }
  sources:
    - "https://www.rhs.org.uk/plants/types/trees/formative-pruning"
    - "https://publikationen.sachsen.de/bdb/artikel/41193/documents/62866"
deadwood-removal:
  timing:
    - { anchor: calendar, fallback_months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.planegg.de/_Resources/Persistent/b/1/d/3/b1d3483c516f176c917f7be513ad0e59ff04eab9/Baumpflege%20fachgerecht.pdf"
    - "https://seattle.gov/documents/Departments/Trees/PlantingAndCare/Pruning/Pruning_MatureTrees.pdf"
    - "https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf"
crown-care:
  timing:
    - { anchor: calendar, fallback_months: [4, 5, 6, 7, 8] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.planegg.de/_Resources/Persistent/b/1/d/3/b1d3483c516f176c917f7be513ad0e59ff04eab9/Baumpflege%20fachgerecht.pdf"
    - "https://www.bund-mecklenburg-vorpommern.de/fileadmin/mv/PDF/Alleen/Tagungsjahr/2017/09_Dujesiefken_Gibt_es_einen_optimalen_Schnittzeitpunkt_fuer_Baeume.pdf"
tree-felling:
  timing:
    - { anchor: dormancy, fallback_months: [10, 11, 12, 1, 2] }
  recurrence: { kind: once }
  sources:
    - "https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf"
nest-check:
  timing:
    - { anchor: calendar, fallback_months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] }
  recurrence: { kind: as_needed }
  sources:
    - "https://www.waldmuenchen.de/fileadmin/Dateien/Website/Dateien/Texte_News_Kacheln/Gartentipps_07.03.2024.pdf"
    - "https://www.rhs.org.uk/plants/types/hedges/how-to-trim-a-hedge"
    - "https://www.wien.gv.at/pdf/ma22/infoblatt-baumschnitt.pdf"
```
