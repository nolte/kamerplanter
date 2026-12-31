# Tätigkeitskatalog Gartenpflege

**Status:** Entwurf 0.2, 2026-12-30. Startumfang gewählt: HE-01 bis HE-06, ST-01 bis ST-17, BA-01 bis BA-06, NA-01.
**Gehört zu:** `project/requirements/garden-shrub-care.md`
**Zielgruppe:** private Hausgärten, `spec/target-audiences/UZG-010_Hausgartenbesitzer.md`

Der Katalog sammelt die Tätigkeiten möglichst vollständig. Der Startumfang liegt als Seed in `activities_garden.yaml` und wird dort gepflegt (`catalog_ref` verweist hierher). Für die übrigen Gruppen bleibt dieses Dokument die Bewertungsgrundlage.

## 1. Lesehilfe

**Zeitraum:** grobe Orientierung für Mitteleuropa aus gärtnerischem Allgemeinwissen, noch nicht fachlich geprüft. Er ist nicht als Wert für die Datenhaltung gedacht (siehe `garden-shrub-care.md` §6).

**Bestand:** **A** = Eintrag in `activities.yaml` · **K** = passende Aufgabenkategorie vorhanden, aber kein Katalogeintrag · **–** = neu

**Hinweisthemen:** Es sind ausschließlich Hinweise. Die App sperrt nichts.

| Kürzel | Thema | Quelle für Deutschland | Stand |
|--------|-------|------------------------|-------|
| **S** | Schnittverbot für Gehölze, 1. März bis 30. September | [§ 39 Abs. 5 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__39.html) | Geprüft |
| **N** | Nester und Ruhestätten, ganzjährig | [§ 44 Abs. 1 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__44.html) | Geprüft |
| **B** | Baumschutz durch Satzung oder Festsetzung | [§ 29 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__29.html), Gemeinde | Rahmen geprüft, Satzungen offen |
| **L** | Gerätelärm in Wohngebieten: nicht an Sonn- und Feiertagen und nicht werktags von 20 bis 7 Uhr; für einige Geräte engere Zeiten | [§ 7 der 32. BImSchV](https://www.gesetze-im-internet.de/bimschv_32/__7.html) | Zeiten geprüft, Geräteliste im Anhang offen |
| **P** | Pflanzenschutzmittel: nicht auf befestigten Freilandflächen; im Hausgarten nur dafür zugelassene Mittel | [§ 12 PflSchG](https://www.gesetze-im-internet.de/pflschg_2012/__12.html) | Geprüft |
| **G** | Grünabfall: Beseitigung nur in zugelassenen Anlagen, Ausnahmen durch die Länder | [§ 28 KrWG](https://www.gesetze-im-internet.de/krwg/__28.html) | Rahmen geprüft, Verbrennen je Land offen |
| **W** | Wasserentnahme aus Brunnen und Gewässern | [§ 46 WHG](https://www.gesetze-im-internet.de/whg_2009/__46.html) | Rahmen geprüft; Gartenbewässerung im Wortlaut nicht genannt |
| **I** | Invasive und gebietsfremde Pflanzen | [§§ 40](https://www.gesetze-im-internet.de/bnatschg_2009/__40.html), [40a BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__40a.html) | Geprüft; EU-Artenliste offen |
| **?** | Möglicher Rechtsbezug, Norm noch nicht recherchiert | – | Offen |

## 2. Katalog

### 2.1 Hecken

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| HE-01 | Formschnitt (nur Zuwachs) | Jun-Aug | 1-2x/Jahr | S, N, L, G | K |
| HE-02 | Verjüngung, auf den Stock setzen | Nov-Feb | alle 8-15 Jahre | S, N, L, G | K |
| HE-03 | Aufbauschnitt junger Hecken | Feb, Jun | 1-2x/Jahr | S, N | K |
| HE-04 | Hecke pflanzen | Okt-Nov, Mär-Apr | einmalig | ? | K |
| HE-05 | Lücken nachpflanzen | Okt-Nov, Mär-Apr | bei Bedarf | – | K |
| HE-06 | Hecke roden | Okt-Feb | einmalig | S, N, B, L | – |

### 2.2 Sträucher, Rosen und Kletterpflanzen

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| ST-01 | Frühjahrsblüher nach der Blüte auslichten (z. B. Forsythie) | Apr-Jun | alle 1-3 Jahre | S, N | K |
| ST-02 | Sommerblüher zurückschneiden | Feb-Mär | jährlich | S, N | K |
| ST-03 | Verjüngungsschnitt überalterter Sträucher | Nov-Feb | alle 5-10 Jahre | S, N | K |
| ST-04 | Beerensträucher schneiden | nach Ernte oder Feb | jährlich | S, N | K |
| ST-05 | Halbsträucher schneiden (z. B. Lavendel) | Frühjahr, nach Blüte | 1-2x/Jahr | – | K |
| ST-06 | Rosen: Frühjahrsschnitt | Mär-Apr, zur Forsythienblüte | jährlich | S, N | K |
| ST-07 | Rosen: Verblühtes entfernen | Jun-Sep | laufend | – | A |
| ST-08 | Rosen anhäufeln und abhäufeln | Nov, Mär | 2x/Jahr | – | K |
| ST-09 | Wildtriebe an veredelten Gehölzen entfernen | Mai-Aug | bei Bedarf | N | – |
| ST-10 | Hortensien schneiden (nach Gruppe) | Feb-Mär | jährlich | S | K |
| ST-11 | Clematis schneiden (nach Schnittgruppe) | je Gruppe | jährlich | S, N | K |
| ST-12 | Kletterpflanzen aufbinden und leiten | Mai-Aug | mehrmals | N | A |
| ST-13 | Fassadengrün von Dach und Fenstern freihalten | Jun-Aug | 1-2x/Jahr | S, N | K |
| ST-14 | Formgehölze schneiden (z. B. Buchs) | Jun, Aug | 1-3x/Jahr | S, N, L | K |
| ST-15 | Ausläufer und Sämlinge eindämmen | Mär-Okt | bei Bedarf | I | A (Ausläufer) |
| ST-16 | Strauch pflanzen oder verpflanzen | Okt-Nov, Mär-Apr | einmalig | – | A (Umpflanzen) |
| ST-17 | Einmalblühende Rosen nach der Blüte schneiden | Jul-Aug | jährlich | S, N | – |

### 2.3 Bäume und Obstgehölze

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| BA-01 | Obstbaum: Winterschnitt | Jan-Mär, frostfrei | jährlich | S, N, B | K |
| BA-02 | Obstbaum: Sommerschnitt, Wasserschosse entfernen | Jul-Aug | jährlich | S, N, B | K |
| BA-03 | Erziehungsschnitt junger Bäume | Feb-Mär | jährlich, ca. 5-8 Jahre | S, N | K |
| BA-04 | Totholz entfernen | ganzjährig | bei Bedarf | S, N, B | K |
| BA-05 | Kronenpflege durch Fachbetrieb beauftragen | je Baum | alle 3-10 Jahre | S, N, B, L | – |
| BA-06 | Baum fällen | Okt-Feb | einmalig | S, N, B, L | – |
| BA-07 | Wurzelstock entfernen | nach Fällung | einmalig | B, L | – |
| BA-08 | Baum pflanzen und anbinden | Okt-Nov, Mär-Apr | einmalig | ? | K |
| BA-09 | Anbindung und Baumpfahl prüfen | Frühjahr, Herbst | 2x/Jahr | – | – |
| BA-10 | Baumscheibe freihalten und mulchen | Apr-Okt | 2-3x/Jahr | – | A (Mulchen) |
| BA-11 | Stammanstrich gegen Frostrisse | Nov-Dez | jährlich | – | – |
| BA-12 | Verbiss- und Stammschutz prüfen | Okt-Nov | jährlich | – | – |
| BA-13 | Sichtkontrolle nach Sturm (Risse, Pilze, lose Äste) | nach Ereignis, 1x/Jahr | jährlich | ? | K |
| BA-14 | Fruchtbehang ausdünnen | Jun | jährlich | – | K |
| BA-15 | Obst ernten | Jun-Okt | jährlich | – | K |
| BA-16 | Fallobst und Fruchtmumien entfernen | Jul-Nov | laufend | G | – |

### 2.4 Rasen und Wiese

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| RA-01 | Rasen mähen | Apr-Okt | alle 1-2 Wochen | L, ? (Igelschutz bei Mährobotern) | – |
| RA-02 | Kanten schneiden | Apr-Okt | monatlich | L | – |
| RA-03 | Vertikutieren | Apr-Mai, Sep | 1x/Jahr | L | – |
| RA-04 | Belüften und sanden | Apr, Sep | bei Bedarf | L | – |
| RA-05 | Rasen düngen | Apr, Jun, Sep | 2-3x/Jahr | – | K |
| RA-06 | Kalken nach Bodenanalyse | Feb-Mär, Okt | alle 2-4 Jahre | – | K |
| RA-07 | Nachsäen, kahle Stellen reparieren | Apr-Mai, Sep | bei Bedarf | – | K |
| RA-08 | Rasen neu anlegen | Apr-Mai, Sep | einmalig | – | K |
| RA-09 | Rasen wässern | Mai-Sep | bei Trockenheit | W | K |
| RA-10 | Moos und Unkraut entfernen | Apr-Sep | bei Bedarf | P | K |
| RA-11 | Blumenwiese mähen, Mähgut abräumen | Jun-Jul, Sep | 1-2x/Jahr | N, L | – |
| RA-12 | Laub vom Rasen nehmen | Okt-Nov | wöchentlich | L, G | – |

### 2.5 Stauden, Gräser, Zwiebeln und Beete

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| BE-01 | Stauden zurückschneiden | Feb-Mär (Winterquartier für Insekten) | jährlich | – | K |
| BE-02 | Remontierschnitt nach der ersten Blüte | Jun-Jul | jährlich | – | K |
| BE-03 | Verblühtes entfernen | Mai-Sep | laufend | – | A |
| BE-04 | Stauden teilen | Mär-Apr, Sep | alle 3-5 Jahre | – | K |
| BE-05 | Hohe Stauden stützen | Mai-Jun | jährlich | – | A |
| BE-06 | Gräser zusammenbinden | Okt-Nov | jährlich | – | – |
| BE-07 | Gräser zurückschneiden | Feb-Mär | jährlich | N | K |
| BE-08 | Frühblüher-Zwiebeln setzen | Sep-Nov | jährlich | – | K |
| BE-09 | Zwiebellaub einziehen lassen, dann entfernen | Mai-Jun | jährlich | – | – |
| BE-10 | Frostempfindliche Knollen ausgraben und einlagern | Okt-Nov | jährlich | – | A |
| BE-11 | Unkraut jäten | Mär-Okt | alle 1-3 Wochen | P | K |
| BE-12 | Mulchen | Mai, Okt | 1-2x/Jahr | – | A |
| BE-13 | Stauden und Bodendecker pflanzen | Mär-Mai, Sep-Okt | bei Bedarf | I | K |
| BE-14 | Sommerblumen und Blühflächen säen | Apr-Jun | jährlich | – | K |

### 2.6 Boden, Düngung und Kompost

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| BO-01 | Bodenanalyse | Feb-Mär, Okt | alle 3-5 Jahre | – | K |
| BO-02 | Gehölze und Stauden düngen | Mär-Jun | 1-2x/Jahr | – | K |
| BO-03 | Saure Erde für Moorbeetpflanzen erhalten | Mär | jährlich | – | K |
| BO-04 | Boden lockern | Mär-Sep | bei Bedarf | – | K |
| BO-05 | Kompost ausbringen | Mär-Apr | jährlich | – | K |
| BO-06 | Kompost ansetzen und umsetzen | Mär-Nov | 1-2x/Jahr | N, G | – |
| BO-07 | Gründüngung säen und einarbeiten | Aug, Mär | jährlich | – | K |

### 2.7 Wasser und Teich

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| WA-01 | Neupflanzungen und Gehölze wässern | Apr-Sep, erste 2-3 Jahre | wöchentlich | W | K |
| WA-02 | Immergrüne vor und im Winter wässern | Nov-Feb, frostfrei | bei Trockenheit | – | K |
| WA-03 | Bewässerung in Betrieb nehmen und prüfen | Apr | jährlich | W | – |
| WA-04 | Leitungen und Außenhahn frostsicher machen | Okt-Nov | jährlich | – | – |
| WA-05 | Regentonne reinigen, leeren, abdecken | Mär, Nov | 2x/Jahr | – | – |
| WA-06 | Teich: Laub und Algen entfernen | Mär-Nov | laufend | N | – |
| WA-07 | Teich: Pflanzen auslichten, Schlamm entfernen | Sep-Okt | alle 1-5 Jahre | N, S (Röhricht) | – |
| WA-08 | Teich: Technik ein- und auswintern | Mär, Nov | 2x/Jahr | – | – |

### 2.8 Pflanzengesundheit

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| PG-01 | Kontrollgang auf Schädlinge und Krankheiten | Mär-Okt | alle 2 Wochen | – | K |
| PG-02 | Buchsbaumzünsler kontrollieren und behandeln | Mär-Sep | alle 1-2 Wochen | P | K |
| PG-03 | Befallene Triebe entfernen und entsorgen | bei Befall | bei Bedarf | S, N, G | K |
| PG-04 | Leimringe anlegen und abnehmen | Sep-Okt, Mär | jährlich | N | – |
| PG-05 | Schnecken regulieren | Mär-Sep | laufend | P | K |
| PG-06 | Invasive Pflanzen entfernen | Apr-Sep | mehrmals | I, G | – |
| PG-07 | Wühlmäuse und Maulwürfe | ganzjährig | bei Bedarf | N, ? | K |
| PG-08 | Meldepflichtige Krankheiten erkennen (z. B. Feuerbrand) | Mai-Sep | bei Verdacht | ? | – |

### 2.9 Tiere und Naturschutz

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| NA-01 | Nestkontrolle vor Schnitt oder Fällung | vor jeder Maßnahme | jedes Mal | N | – |
| NA-02 | Nistkästen reinigen | Sep-Okt oder Feb | jährlich | N | – |
| NA-03 | Nistkästen aufhängen | Herbst bis Feb | einmalig | – | – |
| NA-04 | Laub- und Reisighaufen für Igel anlegen | Okt-Nov | jährlich | – | – |
| NA-05 | Haufen vor dem Umsetzen auf Tiere prüfen | ganzjährig | jedes Mal | N | – |
| NA-06 | Vogeltränke reinigen und füllen | Apr-Sep | täglich bis wöchentlich | – | – |
| NA-07 | Totholz- und Insektenangebot pflegen | Herbst | jährlich | – | – |

### 2.10 Saison, Kübel und Garteninfrastruktur

| ID | Tätigkeit | Zeitraum | Takt | Hinweis | Bestand |
|----|-----------|----------|------|---------|---------|
| SA-01 | Winterschutz anbringen und abnehmen | Nov, Mär | 2x/Jahr | – | K |
| SA-02 | Kübelpflanzen ein- und ausräumen | Okt, Mai | 2x/Jahr | – | K |
| SA-03 | Kübelpflanzen umtopfen | Mär-Apr | alle 2-4 Jahre | – | A |
| SA-04 | Schnee von Gehölzen abschütteln | Dez-Feb | bei Schnee | – | – |
| SA-05 | Laub aus Beeten und von Wegen nehmen | Okt-Dez | wöchentlich | L, G | – |
| SA-06 | Schnittgut häckseln, kompostieren oder abfahren | nach Schnitt | bei Bedarf | L, G | – |
| SA-07 | Wege und Fugen freihalten | Apr-Okt | monatlich | P | K |
| SA-08 | Werkzeug reinigen, schärfen, desinfizieren | Winter, zwischen Schnitten | jährlich, laufend | – | K |
| SA-09 | Geräte warten (Mäher, Heckenschere) | Winter | jährlich | – | – |
| SA-10 | Zaun, Rankhilfen und Sichtschutz prüfen | Frühjahr | jährlich | – | – |
| SA-11 | Verkehrsweg freischneiden (Überhang an Gehweg und Straße) | ganzjährig | 1-2x/Jahr | S, N, ? | K |

**Bewusst weggelassen:** Gemüseanbau (durch ZG-002 und REQ-013/053 abgedeckt), Hausreinigung, Möbel- und Terrassenpflege, Pool, Winterdienst.

## 3. Bewertungsraster

Je Kriterium 1 bis 3 Punkte. Bewertet wird gemeinsam und am besten je Gruppe statt je Zeile.

| Kriterium | 1 | 3 |
|-----------|---|---|
| **Verbreitung** | Wenige Gärten | Fast jeder Hausgarten |
| **Schaden bei Fehler** | Folgenlos | Verlust von Blüte, Pflanze oder Rechtsverstoß |
| **Mehrwert der App** | Merkt man sich selbst | Zeitpunkt oder Vorgehen ist schwer zu wissen |
| **Datenlage** | Muss recherchiert werden | In Steckbriefen schon vorhanden |
| **Aufwand (umgekehrt)** | Neues Objektmodell nötig | Nur neue Katalogdaten |

Gruppen: Hecken · Sträucher/Rosen/Kletterer · Bäume/Obst · Rasen/Wiese · Stauden/Beete · Boden/Kompost · Wasser/Teich · Pflanzengesundheit · Tiere/Naturschutz · Saison/Infrastruktur
