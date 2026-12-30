# Fachprüfung: drei Heckensteckbriefe und Seed-Übertragung

> **Erstellt von:** Agrarbiologie-Agent (KI), 2026-12-30. Keine Prüfung durch eine Fachperson. Der Bericht beschreibt den Stand vor den Korrekturen.

## Ergebnis

Alle Pfade liegen unter dem Repository-Stamm. Geschrieben oder ausgeführt wurde nichts, auch keine Tests und keine Webrecherche. Rechtliches ist nicht bewertet.

**Gesamt: FAIL in der jetzigen Fassung.** Anker, Monate, `avoid`-Monate, `flowering_wood` und Varianten stimmen mit den Tabellen überein. Die Lücken liegen bei `exclude`, der Erziehung von Steinobst und einigen gekürzten Beschreibungstexten.

**Grundlage:**
- "Review T1–T4" meint `spec/analysis/agrobiology-review-garden-pruning.md`, das selbst eine KI-Prüfung ist.
- "Datei" meint den Widerspruch zwischen Stellen im Repository.
- "[F]" ist mein eigenes Fachwissen und **nicht verifiziert**. Kein [F]-Punkt ist mit drei Quellen belegt.

**Geprüft:** 55 Einträge, nämlich 3 Steckbriefe, 22 Profile und 30 Tätigkeiten.

## Befunde

Kürzel: `PP` = `src/backend/app/migrations/seed_data/pruning_profiles.yaml`, `AG` = `.../seed_data/activities_garden.yaml`, `AC` = `spec/knowledge/plants/acer_campestre.md`, `FS` = `.../fagus_sylvatica.md`, `CB` = `.../carpinus_betulus.md`.

| Datei:Zeile | Wert | Befund | Korrektur | Schwere | Grundlage |
|---|---|---|---|---|---|
| PP:240-243, 270-273 | Prunus avium und domestica: `exclude tree-formative-cut` | T2 verlangt "Steinobst im Sommer per Profil". Es gibt nur den Ausschluss, keinen Sommer-Cut. `fruit-tree-summer-cut` hängt an `after_harvest`, ein junger Baum ohne Ernte bekommt also keinen Termin. AG:697 verspricht dagegen die Sommererziehung. | Je Art einen `tree-formative-cut` mit Sommertermin ergänzen und den Ausschluss entfernen (er hat Vorrang). Den Monat legt die Fachperson fest. | hoch | Review T2 |
| AG:697-698 | tree-formative-cut, Beschreibung | T2: "Steinobst, Ahorn, Birke, Walnuss im Sommer". Im Text steht nur Steinobst. Ahorn, Birke und Walnuss bekämen Februar/März, also die Blutungszeit. `open_issue` (Z. 717) nennt sie, der Nutzertext nicht. | "Steinobst, Ahorn, Birke und Walnuss im Sommer erziehen." / "Train stone fruit, maple, birch and walnut in summer." | hoch | Review T2; AC:101 |
| PP:619-623 | Lavandula `exclude` | T3 sperrt `hedge-rejuvenation`, `shrub-rejuvenation` und jeden Schnitt ins unbelaubte Holz. Nur `shrub-rejuvenation` ist ausgeschlossen. Lavendelhecken sind üblich. | `hedge-rejuvenation` und `summer-shrub-cutback` ("kräftig einkürzen") ergänzen. | hoch | Review T3 |
| PP:393-409 | Rosa spp. ohne `exclude` | T3 sperrt `summer-shrub-cutback` für einmalblühende Rosen. | Ausschluss ergänzen. Er darf artweit gelten, weil `rose-spring-cut` die öfterblühenden abdeckt. | hoch | Review T3 |
| PP:340, 370, 424, 448, 480, 529 | Ribes (2 Arten), Rubus (2), Sambucus, Vaccinium ohne `exclude` | Nicht in T3. `summer-shrub-cutback` (Ziel `shrub`, März/April, "blühen an den neuen Trieben") könnte bei Beerensträuchern die Ernte kosten. Ob nicht gelistete Aktivitäten angeboten werden, ist laut Review offen. | `summer-shrub-cutback` ausschließen oder den Loader auf eine reine Positivliste festlegen. | mittel | [F] |
| AG:422-423 | rose-hilling, Beschreibung | "Hochstämme: Krone schützen" aus T2 fehlt. Bei Stammrosen sitzt die Veredelung in der Krone, Anhäufeln schützt sie nicht. | "Bei Hochstammrosen die Krone schützen." / "Protect the crown of standard roses." | mittel | Review T2; [F] |
| AG:798-799 | nest-check, Beschreibung | "Höhlen und Fledermäuse ganzjährig" aus T2 fehlt. | "Baumhöhlen und Fledermausquartiere ganzjährig beachten." / "Watch for tree cavities and bat roosts all year." | mittel | Review T2 |
| AG:475-481 | hydrangea-cut | Der Text sagt "Kletterhortensien nach der Blüte", `timing` kennt nur `before_bud_break [2,3]`. `climber` wurde ergänzt und bekommt damit den falschen Termin. Die Lücke steckt schon in T2. | Zweites Fenster `after_bloom` ergänzen (Monate festlegen) oder ein Profil für die Kletterhortensie anlegen. | mittel | Datei |
| PP:312-318 und AG:217-220 | Rhododendron mit `spring-shrub-thinning` | Die Profilnotiz sagt "Keine Triebe bodennah entfernen", Titel und Beschreibung sagen "die ältesten Triebe bodennah herausnehmen". T3 will "bodennah" für Rhododendron verhindern. | Festlegen, dass die Profilnotiz die Beschreibung ersetzt, oder eine eigene Tätigkeit "Verblühtes ausbrechen" anlegen. | mittel | Review T3; Datei |
| PP:148-156, 309-318, 499-506 | shrub-rejuvenation bei Bauernhortensie, Rhododendron, Syringa | T3: nicht in einem Zug. Keine Profilnotiz sagt das, und `avoid` gilt laut Schema nicht für Verjüngungen. Der generische Text sagt nur "meist besser über drei Jahre". | Artnotiz oder Feld "nur gestaffelt". | mittel | Review T3 |
| PP:255-283 | Prunus domestica, späte Sorten | T4 verlangt ab Ernte Ende September keinen Termin, nur einen Hinweis. Das steht nur im englischen `open_issue`. Bei Ernte Ende September entstünde weiter ein Septembertermin. | Zweisprachige Notiz am Cut: "Bei Ernte ab Ende September nicht automatisch planen." Die Regel im Loader absichern. | mittel | Review T4 |
| AG:526-527 | climber-training | "Kletterrosen auch im Herbst anbinden" fehlt. | Satz in de und en ergänzen. | niedrig | Review T2 |
| AG:449-450 | rootstock-sucker-removal | "sonst sauber abschneiden" fehlt, Abreißen erscheint als einziger Weg. | "…am Ansatz abreißen, sonst sauber abschneiden." | niedrig | Review T2 |
| AG:269-270 | shrub-rejuvenation | "teils mehrere" (Jahre ohne Blüte) fehlt. Das Englische "Flowering fails" ist unidiomatisch. | "…mindestens ein Jahr aus, teils mehrere." / "You lose the bloom for at least one year, sometimes several." | niedrig | Review T2 |
| AG:547-548 | facade-greening-cut | "(Sommer und Winter)" zu Blauregen fehlt. | Ergänzen. | niedrig | Review T2 |
| AG:620-621 | shrub-planting | "wurzelnackt oder mit Ballen" fehlt. | Ergänzen. | niedrig | Review T2 |
| AG:144, 149 | hedge-planting | "Immergrüne schon ab September", aber `fallback_months [10,11]`. | Fenster oder Profil für Immergrüne mit 9. | niedrig | Datei |
| PP:154-156 | Hydrangea, Notiz | "1–2 älteste Triebe möglich" aus T1 fehlt. | Ergänzen. | niedrig | Review T1 |
| PP:42-50 | Clematis Gruppe 2 | "Leicht zurückschneiden" erbt `cut-back` ("deutlich einkürzen"). | `intervention: trim`. | niedrig | Review T0 (Nr. 21); [F] |
| PP:432-436, 614-618 | Brombeer-Seitentriebe; leichter Lavendelschnitt im Frühjahr | Gleiches Problem: sie erben `thin-out` bzw. `cut-back`. | Brombeere `cut-back`, Lavendel `trim`. | niedrig | [F] |
| PP:345-355 | Ribes rubrum | Die Notiz zu den Gerüsttrieben steht nur bei starkem Wuchs. "ab etwa vier Jahren ersetzen" ist unklar. Ohne Variantenwahl würden beide Alternativen geplant. | Notiz an beide Cuts: "Jeden Trieb mit etwa vier Jahren ersetzen." | niedrig | Review T1; [F] |
| `seed_data/overwintering_profiles.yaml` | keine Einträge für die 3 Arten | Die §4.3-Tabellen ergeben nach der Skriptlogik je `hardy`/`none`. Die generierte Datei enthält sie nicht (auch nicht Taxus und Thuja), `test_generated_file_is_not_stale` dürfte deshalb fehlschlagen. Ich habe ihn nicht ausgeführt. | `python3 scripts/extract_overwintering_templates.py` laufen lassen, nicht von Hand editieren. | hoch (CI) | Datei |
| AC:77 | Hypoglycin A | Die Aussage "nicht nachgewiesen" stützt sich auf eine Studie (von mir nicht gelesen). Der Einschränkungssatz nennt Kinder, Hunde und Katzen, aber nicht Pferde. Das kann als Weidefreigabe gelesen werden. | "Eine Einzelstudie, keine Freigabe für Weiden. Bergahorn kann tödlich sein; Samen und Keimlinge auf der Weide sicher bestimmen." | mittel | Datei; [F] zur Verwechslung |
| AC:92 gegen AC:97, 101, 249 | Hecken-Aufbauschnitt "im Winter" | Allgemein Dezember bis Februar, die Datei verbietet aber Februar bis April. | "November bis Januar" für den Feldahorn. | mittel | Datei |
| AC:91-101 gegen AG:99, 125, 275, 703 | Feldahorn ohne Profil | Die generischen Fenster [2,3] liegen in der Zeit, die der Steckbrief ausschließt. | Beim Seeden ein Profil mit eigenen Terminen oder Sperre anlegen. | mittel | Datei |
| FS:73, 77 | Schweregrad `mild`, Pferde nur "Risiko deutlich höher" | Das Feld `mild` ohne Pferdebezug wirkt entwarnend. Bei Pferden sind nach meinem Wissen schwere Vergiftungen möglich. | "Für Pferde gefährlich; Bucheckern nicht verfüttern, fruchtende Buchen an Weiden sichern." | mittel | [F] |
| FS:99 gegen AG:93, 97 | Rotbuche: auf den Stock setzen nicht empfohlen | `hedge-rejuvenation` hat `intervention: coppice`, ein Rotbuchenprofil fehlt. | Beim Seeden Ausschluss oder Warnung. | mittel | Datei; Review T3 |
| FS:99 | "Ausschlagvermögen nur im klimatischen Optimum besser" | Es bleibt offen, besser als was. | Vergleich ausschreiben. | niedrig | Datei |
| CB:30, AC:30, FS:30 | `typical_lifespan_years` | Eingetragen ist das Höchstalter (bei der Buche mit Spanne), nicht die typische Lebensdauer. | Feld leer lassen oder als Höchstalter führen. | niedrig | Datei |
| CB:348, FS:351 | CSV `common_names` | "Hagebuche" bzw. "Common Beech" fehlen gegenüber Zeile 18. | Ergänzen. | niedrig | Datei |

**Zur CSV:** Sonst habe ich keine Widersprüche gefunden. Sie hat keine Giftigkeits- und Schnittspalten. Die Höhen- und Breitenwerte liegen in den Spannen oder NC-State-Angaben der Tabellen, außer dass die Wahl zwischen Ober- und Mittelwert uneinheitlich ist.

## Urteil je Steckbrief
- **`spec/knowledge/plants/carpinus_betulus.md`:** verwendbar, nur Kleinigkeiten. `unknown` bei der Giftigkeit ist korrekt, §4.3 wird richtig gelesen.
- **`spec/knowledge/plants/fagus_sylvatica.md`:** verwendbar mit Änderung beim Pferdehinweis. Die Widersprüche beim Aufbauschnitt sind offen ausgewiesen.
- **`spec/knowledge/plants/acer_campestre.md`:** ändern (Pferdesatz, Aufbauschnitt-Monate). Die Saftfluss-Regel ist vorsichtig und als Ableitung von anderen Ahornarten erkennbar.

## Übertragung
- **Profile:** 13 von 22 ohne wesentliche Abweichung: Buxus, Cornus, Forsythia, Ligustrum, Malus, Pyrus, Stachelbeere, Himbeere, Sambucus, Syringa, Vaccinium, Viburnum, Weigela. Bei Vaccinium steht zusätzlich "ab dem dritten Jahr", was T1 nicht nennt. 9 haben Befunde: Clematis, Hydrangea, beide Prunus, Rhododendron, Ribes rubrum, Rosa, Brombeere, Lavandula.
- **Tätigkeiten:** 20 von 30 ohne Befund, 10 mit Befund (8 gekürzte Texte, dazu hydrangea-cut und hedge-planting). `rose-after-bloom-cut` entspricht T4.
- **Fehlende Ausschlüsse aus T3:** Lavandula (`hedge-rejuvenation`, `summer-shrub-cutback`) und Rosa (`summer-shrub-cutback`). Die Nadelgehölze sind wie vorgegeben kein Befund.

## Muss eine Fachperson entscheiden
1. Monat für die Sommererziehung von Steinobst sowie für Ahorn, Birke und Walnuss. Der Feldahorn-Steckbrief nennt für Bäume November bis Januar (RHS), das Review den Sommer.
2. Hypoglycin A im Feldahorn: Reicht eine Studie, und welcher Weidehinweis gehört dazu?
3. Schweregrad der Bucheckern für Pferde.
4. Blutet die Hainbuche beim Schnitt im Spätwinter so, dass [2,3] eine Einschränkung braucht? [F], unsicher.
5. Termin für den Schnitt der Kletterhortensie.
6. Dürfen Beerensträucher `summer-shrub-cutback` angeboten bekommen?
7. Die offenen Punkte aus Abschnitt 5 des Reviews bleiben bestehen: Kronenpflege, späte Zwetschgen, Verjüngungsverträglichkeit, Viburnum und Weigela im Winter, Heckenschnitt im August.
