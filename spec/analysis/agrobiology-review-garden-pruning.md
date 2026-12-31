# Fachprüfung Gehölzpflege (Freiland, Hausgarten Mitteleuropa)

> **Erstellt von:** Agrarbiologie-Agent (KI), 2026-12-30. Keine Prüfung durch eine Fachperson.

Quellenlage: **[B]** = steht in den drei Belegdateien (die Quellen habe ich nicht selbst gelesen). **[F]** = mein Fachwissen, ohne Webprüfung und nicht mit drei Quellen belegt. Jedes [F] ist als **nicht verifiziert** zu behandeln, und kein [F]-Wert darf als `sourced` geführt werden. Recht ist nicht bewertet, keine Datei wurde geschrieben oder geändert, Tests wurden nicht ausgeführt (die Aussagen zum Test stammen aus dem Lesen von `test_garden_care_seeds.py`).

**Gesamturteil: FAIL für eine ungeprüfte Übernahme, brauchbar nach den Änderungen unten.**
- Arten: 3 akzeptiert, 17 geändert, 2 offen.
- Tätigkeiten: 3 akzeptiert, 25 geändert, 1 offen.

## 0. Befunde vorab, nach Schwere

| Schwere | Befund | Folge |
|---|---|---|
| hoch | Die Zier-Belege legen die Verjüngung [2] bei Forsythia, Syringa und Weigela absichtlich in `avoid_months`. Der Test verlangt `not avoided & cut months`. [B] | Übernahme bricht den Test. Diese Cuts vorerst nicht ins Profil, die generische `shrub-rejuvenation` deckt sie ab. |
| hoch | Die YAML-Blöcke passen nicht ins Schema: `months`, `avoid_months`, `months_basis`, `contradicted_by`, `support`, `optional`, `flowering_wood` und `sources` je Cut, `variant` als String. [B] | Nur von Hand übertragen; `additionalProperties: false`. |
| hoch | Die Aktivitätsbelege schlagen `calendar [8,9]` (Kernobst) als zweites Fenster von `fruit-tree-summer-cut` vor. Aktivitätsfenster kennen keine Artbindung. [B] | Steinobst bekäme den Kernobsttermin. Ins Profil statt in die Aktivität. |
| hoch | `tree-formative-cut` [2,3] trifft bei Prunus die Sperre (Februar, laut Seed auch März). [B] | Steinobst muss die Erziehung im Sommer bekommen. |
| hoch | Einmalblühende Rosen: keine passende Tätigkeit. `spring-shrub-thinning` heißt "Frühjahrsblüher" und zielt nur auf `shrub`, nicht auf Rambler. [B] | Neue Tätigkeit `rose-after-bloom-cut` (nur Daten). |
| hoch | Rhododendron erhält "älteste Triebe bodennah herausnehmen". Das ist für die Art falsch, sie braucht kaum Schnitt. [B/F] | Profilnotiz; Ausbrechen als eigene Maßnahme. |
| mittel | `intervention` hängt an der Aktivität: Clematis Gruppe 1 und Bauernhortensie laufen als `cut-back`, werden aber nur ausgelichtet oder ausgeputzt. [B] | Falscher Rechtshinweis und falsche Anleitung; Feld je Cut nötig. |
| mittel | Widerspruch Clematis Gruppe 1: Aktivitätsbelege [4,5] (UK-Monate), Zierbelege [5,6]. [B] | [5,6] gilt. |
| mittel | Widerspruch August: Aktivitätsbelege streichen ihn bei `hedge-trim`, Zierbelege führen ihn bei Buchs und Liguster. [B] | Siehe Punkt 4. |
| mittel | Widerspruch Rosen ausputzen: [6,7,8] gegen [6,7,8,9]. [B] | [6,7,8]. |
| mittel | `runner-control` wird im YAML auf [5–11] verengt, gestützt nur auf eine Essigbaum-Quelle. [B] | Artspezifischer Wert wird verallgemeinert; abgelehnt. |
| mittel | `crown-care` [4–8] enthält April. Planegg nennt April am besten, ISA rät vom Schnitt im Austrieb ab. [B] | Siehe Punkt 4. |
| mittel | `hedge-formative-cut`: YAML `dormancy [11–2]`, obwohl die zitierte RHS Immergrüne im Frühjahr und Nadelgehölze im Sommer schneidet. [B] | Anker geändert. |
| mittel | Sommerriss/-schnitt fehlt bei der Birne, obwohl er für Kernobst begründet wird. [B/F] | Ergänzen. |
| niedrig | Steckbrief `prunus_domestica.md` Z. 96 behauptet Scharka über Schnittwunden. Scharka wird durch Blattläuse und Vermehrungsmaterial übertragen. [B: LfL, F] | Steckbrief korrigieren. |

## 1. Arten (22)

Schreibweise: Aktivität / Anker / `fallback_months` / Variante. "fw" = `flowering_wood`, "–" = leer. Die Reihenfolge ist offen, dann geändert (nach Schwere), dann akzeptiert.

| Art | Entscheid | Cuts | avoid | fw | Begründung |
|---|---|---|---|---|---|
| Rhododendron spp. | **offen** (Monate) | spring-shrub-thinning / after_bloom / [6,7]; Notiz "nur leicht, nur bei Bedarf; Verblühtes ausbrechen" | [8,9,10,11,12,1,2] | old | Monate sind unbelegt, die großblumigen Hybriden blühen bis Juni, also ist [6,7] plausibler als [5,6]. [F] |
| Viburnum opulus | **offen** (Winter) | spring-shrub-thinning / after_bloom / [6]; Notiz "wer Beeren will, sehr zurückhaltend" | [9,10,11,12,1,2], Text: "kostet einen Teil der Blüte" | old | Der Termin nach der Blüte ist für die Blüte sicher, der Winterschnitt aber möglich. [B] |
| Rosa spp. | geändert | (1) rose-spring-cut / forsythia_bloom / [3,4] / öfterblühend; (2) **rose-after-bloom-cut** (neu) / after_bloom / [7] (bis 8) / einmalblühend; (3) rose-deadheading / after_bloom / [6,7,8] / öfterblühend | keine | – | Ohne Trennung kostet der Frühjahrsschnitt Einmalblühern die Blüte; bei Hagebuttenwunsch nicht ausputzen. [B] |
| Cornus mas | geändert, Verjüngung offen | spring-shrub-thinning / after_bloom / [4,5]; Notiz "zurückhaltend; Schnitt nach der Blüte mindert den Fruchtansatz" | [9,10,11,12,1,2] | old | Blüte Februar bis April, deshalb ist Juni falsch; die Sperre ab 9 folgt derselben Logik wie bei den anderen Frühblühern. [B; Fruchtansatz F] |
| Clematis spp. | geändert | clematis-cut: Gr. 1 / after_bloom / [5,6]; Gr. 2 / before_bud_break / [2,3]; Gr. 2 wahlfrei / after_bloom / [6]; Gr. 3 / before_bud_break / [2,3] | keine | – (je Gruppe old/both/new nicht abbildbar) | Gruppe 1 blüht im April noch; Gr. 2 "leicht bis zu kräftigen Knospen" statt "auf 1 m", Gr. 3 "20–40 cm". [B] |
| Prunus domestica | geändert, späte Sorten offen | fruit-tree-summer-cut / after_harvest / [8,9] | [10,11,12,1,2] | old | Wunden im Herbst bilden kaum Kallus; die Monate sind aus der Erntezeit abgeleitet. [B] |
| Prunus avium | geändert | fruit-tree-summer-cut / after_harvest / [7,8] | [10,11,12,1,2] | old (nur 1/3) | Oktober und November fehlten, März bis Mai sind als Sperre nicht belegt. [B] |
| Forsythia × intermedia | geändert | spring-shrub-thinning / after_bloom / [4,5]; Notiz "jedes Jahr einige der ältesten Triebe" | [9,10,11,12,1,2] | old | "Alle zwei Jahre" ist unbelegt. [B] |
| Syringa vulgaris | geändert | spring-shrub-thinning / after_bloom / [5,6]; Notiz "wenig, Knospen unter den Rispen schonen" | **neu** [9,10,11,12,1,2] | old | Die fehlende Sperre war eine Lücke gegenüber den gleichartigen Frühblühern. [B] |
| Weigela florida | geändert, Winter offen | spring-shrub-thinning / after_bloom / [6,7] | [9,10,11,12,1,2], Text wie Viburnum | old | Die Blüte reicht in den Juni. [B] |
| Hydrangea macrophylla | geändert | hydrangea-cut / before_bud_break / [3,4]; Notiz "nur alte Blütenstände und Totholz; 1–2 älteste Triebe möglich; starker Schnitt kostet die Blüte" | **neu** [8,9,10,11] | old | Der Frühjahrstermin ist schwach belegt (UK), passt aber zur Spätfrostpraxis. [B/F] |
| Ligustrum vulgare | geändert | hedge-trim / **calendar** / [6]; hedge-trim / calendar / [8]; hedge-rejuvenation / before_bud_break / [2] | keine | – | Liguster blüht Juni/Juli, `after_bloom [6]` ist deshalb widersprüchlich. [B] |
| Malus domestica | geändert | fruit-tree-winter-cut / before_bud_break / [2,3]; fruit-tree-summer-cut / calendar / [8] / "bei starkem Wuchs" | keine | old | Der Januar ist möglich, aber nicht Optimum. [B] |
| Pyrus communis | geändert | wie Apfel, beide Cuts; Notiz Feuerbrand: "Werkzeug nach jedem Baum, bei Befall nach jedem Schnitt" | keine | old | Der Sommerschnitt gilt für Kernobst. [B/F] |
| Ribes uva-crispa | geändert | berry-shrub-cut / before_bud_break / [2,3]; berry-shrub-cut / after_harvest / [7,8] / Alternative; **Juni streichen**; Notiz "1–3 älteste Triebe; mehltaubefallene Triebspitzen abschneiden" | keine | old | Juni als Standard ist nur einfach belegt und umstritten, die Spitzenhygiene bleibt sinnvoll. [B/F] |
| Ribes rubrum | geändert | berry-shrub-cut / after_harvest / [7,8] / bei starkem Wuchs; berry-shrub-cut / before_bud_break / [2,3] / bei schwachem Wuchs; Notiz "8–12 Gerüsttriebe, ab etwa 4 Jahren ersetzen" | keine | old | Die Termine sind Alternativen, keine zwei Pflichtschnitte. [B] |
| Rubus fruticosus agg. | geändert | berry-shrub-cut / after_harvest / [8,9,10]; **neu** berry-shrub-cut / calendar / [7,8] / Seitentriebe der Jungranken auf 2–4 Augen | keine | old | Der Sommerschnitt fehlte und ist doppelt belegt. [B] |
| Sambucus nigra | geändert | berry-shrub-cut / before_bud_break / [2,3]; Notiz "abgetragene Ruten heraus, 12–15 einjährige lassen" | keine | old | "Nur auslichten" führt zu zu zaghaftem Fruchtholzwechsel. [B] |
| Lavandula angustifolia | geändert | subshrub-cut / after_bloom / [8] (Hauptschnitt, etwa ein Drittel); subshrub-cut / **calendar** / [3,4] (leicht, höchstens bis ins belaubte Holz) | keine | new (nur 1/3) | "Zwei Drittel" im Frühjahr ist für eine pauschale Vorgabe riskant. [B/F] |
| Buxus sempervirens | akzeptiert | topiary-cut und hedge-trim / calendar / [5,6,8]; je Objektart (Strauch/Hecke) nur einen anbieten | [9,10,11] | – | Seed und Beleg stimmen überein, September bleibt draußen. [B] |
| Rubus idaeus | akzeptiert | berry-shrub-cut / after_harvest / [7,8] / Sommer; berry-shrub-cut / before_bud_break / [2,3] / Herbst | keine | both | Dreifach belegte Anker. [B] |
| Vaccinium corymbosum | akzeptiert | berry-shrub-cut / before_bud_break / [2,3] | keine | old | Anker gut belegt, die Monate stammen aus UK/US. [B] |

## 2. Tätigkeiten (29)

"Fachbetrieb" = `professional_recommended`; "nein" heißt Feld weglassen. `skill_level` ist durchgehend unbelegt und von mir nicht geändert.

| slug | Entscheid | timing | recurrence | Fachbetrieb | Beschreibung | Begründung |
|---|---|---|---|---|---|---|
| crown-care | **offen** | calendar [6,7,8] (vorläufig) | as_needed | ja | "Begutachtung jederzeit; Schnittzeitpunkt legt der Fachbetrieb nach Baumart und Nestkontrolle fest." | Juni bis August ist baumbiologisch am besten begründet, der Winter nur mit Vogelschutz. [B] |
| rose-hilling | geändert | first_frost [11]; forsythia_bloom [3,4] | times_per_year 2/2 | nein | "Veredelte Rosen, vor allem jung und in rauen Lagen; Hochstämme: Krone schützen." | Eine harte Begrenzung auf die ersten Jahre wäre in kalten Lagen falsch. [F] |
| hedge-formative-cut | geändert | before_bud_break [2,3]; Juni streichen | interval_years 1/1 | nein | "In den ersten zwei Jahren; bei Nadelgehölzen den Leittrieb stehen lassen." | Danach ist es normaler Formschnitt. [B; Anker F] |
| hedge-rejuvenation | geändert | before_bud_break [2,3] | as_needed | nein | "Stufenweise über 2–3 Jahre; auf den Stock nur als letzter Versuch. Nadelgehölze außer Eibe treiben aus altem Holz meist nicht aus." | Das Intervall ist unbelegt; `coppice` bleibt als strengster Fall. [B] |
| shrub-rejuvenation | geändert | before_bud_break [2,3] | as_needed | nein | "Nicht jede Art; meist besser über 3 Jahre verteilen. Blüte fällt mindestens ein Jahr aus, teils mehrere. Veredelte Pflanzen nicht unter die Veredelung." | Ein Kalenderintervall verleitet zu unnötigem Radikalschnitt. [B] |
| berry-shrub-cut | geändert | after_harvest [7,8]; before_bud_break [2,3] (nur Rückfall ohne Profil) | interval_years 1/1 | nein | "Abgetragene oder alte Triebe bodennah entfernen, junge stehen lassen. Herbsthimbeeren: alle Ruten abschneiden." | Der jetzige Text ist für Herbsthimbeeren falsch. [B] |
| spring-shrub-thinning | geändert | after_bloom [4,5,6,7] | interval_years 1/3 | nein | Label "Sträucher nach der Blüte auslichten"; "Nicht jede Art braucht das jährlich." | Weigela [6,7] liegt sonst außerhalb, und der Name passt nicht. [B] |
| summer-shrub-cutback | geändert | before_bud_break [3,4] | interval_years 1/1 | nein | bleibt | Spätfrost gefährdet frühen Austrieb. [B] |
| clematis-cut | geändert | before_bud_break [2,3]; after_bloom [5,6] | interval_years 1/1 | nein | "Frühblüher nur nach der Blüte und schwach, Sommerblüher am Winterende kräftig, zweimal Blühende leicht. Ohne bekannte Gruppe erst die Blütezeit klären." | Ein einziger Vor-Austrieb-Termin kostet Frühblühern die Blüte. [B] |
| hydrangea-cut | geändert | before_bud_break [2,3]; Bauernhortensie per Profil [3,4] | interval_years 1/1 | nein | Zusatz "Kletterhortensie nach der Blüte"; dann `target_types` um `climber` ergänzen. | Sonst widersprechen sich Text und Zielart. [B] |
| rose-spring-cut | geändert | forsythia_bloom [3,4] | interval_years 1/1 | nein | "Beet- und Edelrosen kräftig; Strauch- und Kletterrosen nur leicht; einmalblühende nur Totholz." | "Die übrigen einkürzen" ist zu pauschal. [B] |
| rose-deadheading | geändert | after_bloom [6,7,8] | as_needed | nein | "Nur öfterblühende; bis Anfang September; für Hagebutten stehen lassen." | Später Neuaustrieb reift schlecht aus. [B] |
| rootstock-sucker-removal | geändert | calendar [5,6,7,8] | as_needed | nein | "Sobald sie erscheinen; freilegen und am Ansatz abreißen, sonst sauber abschneiden. Nur bei veredelten Pflanzen." | Ein Ganzjahresfenster [1–12] erzeugt keine sinnvolle Erinnerung. [B/F] |
| runner-control | geändert | calendar [3–11] | as_needed | nein | "Über mehrere Jahre wiederholen; Essigbaum nicht einfach fällen, das fördert die Wurzelbrut." | Die Essigbaum-Monate dürfen nicht allgemein gelten. [B/F] |
| shrub-planting | geändert | dormancy [10,11]; before_bud_break [3,4] | once | nein | "Wurzelnackt oder mit Ballen in der Ruhezeit, frostfreier Boden; Umsetzen mit großem Ballen; Frostempfindliche im Frühjahr." | "Großer Ballen" gilt nur fürs Umsetzen. [B] |
| hedge-planting | geändert (Text) | dormancy [10,11]; before_bud_break [3,4] | once | nein | Zusatz "Immergrüne schon ab September; nicht in gefrorenen oder nassen Boden." | Monate tragfähig. [B] |
| hedge-gap-planting | geändert (Text) | wie hedge-planting | as_needed | nein | "In den ersten zwei Jahren bei Trockenheit wässern." | Ein Jahr ist unbelegt. [B] |
| climber-training | geändert (Text) | calendar [5–8] (Annahme) | as_needed | nein | Zusatz "Bindungen prüfen und lockern; Kletterrosen auch im Herbst anbinden." | Einschnüren ist das Hauptrisiko. [B] |
| facade-greening-cut | geändert | calendar [8,9] | times_per_year 1/2 | nein | Zusatz "Blauregen hat eigene Termine (Sommer und Winter)." | Spätsommer ist nur einfach belegt, aber schonender. [B] |
| fruit-tree-winter-cut | geändert | dormancy [1,2,3] | interval_years 1/3 | nein | "Kernobst. Steinobst nicht im Winter; frostfrei und trocken." | Trocken schneiden mindert Infektionen. [B] |
| fruit-tree-summer-cut | geändert | after_harvest [7,8] (Kernobsttermin nur im Profil) | interval_years 1/1 | nein | "Wasserschosse ab Juni reißen; Steinobst: Hauptschnitt nach der Ernte." | Aktivitätsfenster sind nicht artbezogen. [B] |
| tree-formative-cut | geändert | before_bud_break [2,3], Steinobst im Sommer per Profil | interval_years **1/1** (nicht 1/3) | nein | "Etwa die ersten 5 Standjahre; Steinobst, Ahorn, Birke, Walnuss im Sommer." | Die Obstbaumerziehung ist jährlich. [B; Artenliste F] |
| deadwood-removal | geändert | calendar [1–12] | as_needed | **ja** (neu) | "Vom Boden aus erreichbare dünne Äste selbst; sonst Fachbetrieb. Totholz ohne Gefahr belassen." | Arbeiten in der Höhe sind unfallträchtig. [B] |
| tree-felling | geändert (Text) | dormancy [10–2] | once | ja | Zusatz "Fachbetrieb; auf Nester, Höhlen und Fledermäuse prüfen." | Die Monate begründen sich mit Artenschutz, nicht gärtnerisch. [B] |
| nest-check | geändert | calendar [1–12] | as_needed | nein | "Erst einige Zeit aus Abstand auf an- und abfliegende Vögel achten, dann vorsichtig hineinsehen, ohne Nester freizulegen; bei besetztem Nest warten. Höhlen und Fledermäuse ganzjährig." | Nur Fernglasbeobachtung übersieht Nester in dichten Sträuchern. [B/F] |
| hedge-trim | geändert (Text) | calendar [6,7,8] (**August bleibt**) | times_per_year 1/2 | nein | Zusatz "Zweiter Schnitt bis spätestens Ende August; nicht bei praller Sonne." | Siehe Punkt 4. |
| hedge-removal | akzeptiert | dormancy [10–2] | once | nein | bleibt | Sinnvoll in unbelaubter Zeit außerhalb der Brut. [B] |
| subshrub-cut | akzeptiert | before_bud_break [3,4]; after_bloom [8] | times_per_year 1/2 | nein | bleibt | Gut belegt. [B] |
| topiary-cut | akzeptiert | calendar [6,8] | times_per_year 1/3 | nein | bleibt ("trocken" wäre bei Buchs eine sinnvolle Ergänzung) | Artmonate kommen aus dem Profil. [B] |

## 3. Was nicht empfohlen werden darf

| Schwere | Tätigkeit | Nicht für | Grundlage |
|---|---|---|---|
| hoch | hedge-rejuvenation, shrub-rejuvenation | Thuja, Scheinzypresse, Fichte, Kiefer, Wacholder (Eibe ausgenommen) | [B] für Nadelgehölze außer Eibe; Artenliste [F] |
| hoch | shrub-rejuvenation, hedge-rejuvenation, jeder Schnitt ins unbelaubte Holz | Lavandula | [B] |
| hoch | fruit-tree-winter-cut; Winter-/Spätwinter-Erziehung | Prunus avium, P. domestica | [B] |
| hoch | summer-shrub-cutback | Forsythia, Syringa, Weigela, Viburnum, Cornus mas, Rhododendron, Bauernhortensie, einmalblühende Rosen, Clematis Gr. 1 | [B] |
| hoch | rose-spring-cut mit Einkürzen; rose-deadheading | einmalblühende Rosen (Ausputzen auch nicht bei Hagebuttenwunsch) | [B] |
| mittel | shrub-rejuvenation (vorerst) | Cornus mas | [B] widersprüchlich |
| mittel | shrub-rejuvenation in einem Zug | Rhododendron, Syringa (veredelt: nicht bis zum Boden), Bauernhortensie | [B/F] |
| mittel | spring-shrub-thinning als "bodennah" | Rhododendron | [B/F] |
| mittel | hedge-rejuvenation | Rotbuche strittig; Hainbuche und Liguster unkritisch | [B]; Hainbuche [F] |
| niedrig | rootstock-sucker-removal, rose-hilling | wurzelechte Pflanzen | [F] |

**Reicht das Schema? Nein.** `target_types` trennt nur Objektarten. Das Profil ist eine Positivliste, und ob eine nicht gelistete Aktivität trotzdem angeboten wird, ist nicht festgelegt.

Minimal nötig sind zwei Felder:
1. `profiles[].exclude: [{activity, reason: i18n}]`, mit Vorrang vor generischen Aktivitäten. Für Nadelgehölze braucht es dafür eigene Profile, unter den 22 Arten gibt es keines. Ohne Profil sollte bei `coppice` nur ein Warnhinweis erscheinen.
2. `activities[].until_years_after_planting: integer` für "nur in den ersten Jahren": `hedge-formative-cut` 2, `tree-formative-cut` 5. Für `rose-hilling` nicht setzen. Ohne Pflanzdatum (laut GP-1 zulässig) als Hinweis anzeigen statt still planen.

Verwandte Lücken, für die Übernahme ebenfalls relevant:
- `intervention` je Cut.
- `variant` mit stabilem Schlüssel (jetzt nur Freitext) und eine Kennzeichnung "Alternative/optional".
- `avoid` mit Ausnahme für Verjüngungen (oder `avoid` je Cut).
- `flowering_wood` je Cut.
- Regel, dass `avoid` auch den ankerberechneten Termin begrenzt (späte Pflaumen). Der Test prüft nur die Rückfallmonate.

## 4. Strittige Punkte

| Punkt | Entscheidung | Begründung |
|---|---|---|
| Viburnum/Weigela: Winter oder nach der Blüte | Standard **nach der Blüte**; Winter nicht als zweiter Termin; ob 12–2 aus `avoid` fallen, **offen** | Der Termin erhält die Blüte, mitteleuropäische Quellen lassen Winterauslichten aber ausdrücklich zu. [B] |
| Späte Pflaumen/Zwetschgen | **offen**; bis dahin ab Ernte Ende September keinen automatischen Termin, nur Hinweis | Sachsen (Frühjahr), LWG (Winter) und RHS (nicht in der Ruhe) widersprechen sich. [B] |
| Stachelbeere | **Spätwinter Standard**, nach der Ernte als Alternative, Juni-Cut raus | Der Winterschnitt ist dreifach belegt. [B] |
| Cornus mas, starker Rückschnitt | **offen**; bis dahin ausschließen | Die Art wächst nach meiner Erfahrung wieder aus, aber langsam mit mehrjährigem Fruchtausfall [F]; die Belege sind 1 dafür, 2 dagegen. [B] |
| Einmalblühende Rosen | **neue Tätigkeit** `rose-after-bloom-cut`: Strauch und Kletterpflanze, thin-out, after_bloom [7,8], 1/Jahr, "nach der Blüte alte Triebe auslichten, Seitentriebe einkürzen" | Umwidmen von `spring-shrub-thinning` wäre irreführend. [B/F] |
| Kronenpflege | **[6,7,8]** vorläufig, Endentscheidung **offen** | April ist Austriebszeit, Herbst bringt schlechte Abschottung; ZTV-Baumpflege zur Prüfung heranziehen (nicht gelesen). [B/F] |
| hedge-trim August | **bleibt** (bis Ende August), strittig markiert | Ein Spätsommerschnitt ist gängige Praxis und reift in meist milden Lagen aus [F]; Sachsen widerspricht, für raue Lagen berechtigt. [B] |

Zum Belegstatus: Kein Eintrag sollte pauschal `sourced` werden. Das gilt besonders für abgeleitete Monate (Cornus, Forsythia, Syringa, Viburnum, Weigela, Clematis Gr. 1), für Monate nur aus UK/US (Johannisbeere, Stachelbeere, Heidelbeere, Lavendel) und für alle Werte mit weniger als drei Quellen.

## 5. Muss eine menschliche Fachperson entscheiden

Nach Schwere:

1. **Kronenpflege-Zeitraum** (Baumpfleger/in): Abwägung Baumbiologie gegen Brutschutz. Recherche: ZTV-Baumpflege (FLL), Dujesiefken, Landesanstalten.
2. **Späte Pflaumen/Zwetschgen** (Obstbauberatung): wann geschnitten wird, wenn die Ernte in die Sperre reicht.
3. **Verjüngungsverträglichkeit**: Cornus mas, Rotbuche, Rhododendron, veredelter Flieder; dazu die Ausschlussliste der Nadelgehölze.
4. **Viburnum opulus und Weigela**: Winterauslichten zulassen oder warnen.
5. **hedge-trim August** und Buchs Juni gegen August, auch regional.
6. **Rhododendron-Monate** ([6,7] ist nur mein Vorschlag).
7. **Bauernhortensie** Frühjahrstermin [3,4] für Mitteleuropa (nur eine UK-Quelle).
8. **Stachelbeere** Sommerschnitt für Spalier/Hochstamm und Mehltauhygiene.
9. **Rosen anhäufeln**: nur erste Jahre oder jährlich.
10. **Unbelegte Werte**: Monate von `climber-training`, `rootstock-sucker-removal`, `runner-control`; alle `skill_level`; die Jahresgrenzen 2 und 5; Artenliste "im Sommer erziehen" (Ahorn, Birke, Walnuss).

Geprüfte Dateien unter dem Repository-Stamm:
- `spec/analysis/garden-activities-evidence.md`
- `spec/analysis/garden-pruning-evidence-ornamental.md`
- `spec/analysis/garden-pruning-evidence-fruit.md`
- `src/backend/app/migrations/seed_data/activities_garden.yaml`
- `src/backend/app/migrations/seed_data/pruning_profiles.yaml`
- `src/backend/app/migrations/seed_data/schemas/` (`garden_care_defs`, `activities_garden`, `pruning_profiles`)
- `src/backend/tests/unit/migrations/test_garden_care_seeds.py`
- `project/requirements/garden-shrub-care.md`
