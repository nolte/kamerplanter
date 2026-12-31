# Anforderungen — Garten- und Gehölzpflege

**Status:** Entwurf 0.5, 2026-12-31. Grundsatzentscheidungen und Startumfang stehen (§7).
**Zielgruppe:** `spec/target-audiences/UZG-010_Hausgartenbesitzer.md`. Diese Gruppe ist beobachtet, nicht aktiv.
**Aktive Hauptgruppe und Bedarfs-ID:** offen. Keine Bedarfs-ID der aktiven Gruppen (`spec/target-audiences/README.md`) deckt Hecken und Sträucher ab; am nächsten liegt ZG-002. Vor REQ-057 muss der Betreiber die Gruppe aktivieren oder einen Bedarf ergänzen. Zu beachten sind die No-Gos N1 (Empfehlung passt nicht zu Klima oder Frost), N2 (eine Regel sperrt, statt zu beraten) und N3 (Erfassung je Einzelpflanze).
**Tätigkeiten:** `project/requirements/garden-activity-catalog.md`
**Nächster Schritt:** Zielgruppe festlegen, offene Rechtsfragen und Datenkonflikte (§6.6, §6.7) klären, danach REQ-057.

## 1. Ziel

Kamerplanter begleitet bisher vor allem Kulturen von der Aussaat bis zur Ernte. Die Erweiterung ergänzt den dauerhaften Bestand eines Gartens: Hecken, Sträucher und Bäume. Nutzer erfahren, wann welcher Schnitt fachlich sinnvoll und nach der hinterlegten Rechtslage zulässig ist.

## 2. Was es schon gibt

Gemessen auf `develop` bei `2ab993941`.

| Baustein | Stand | Lücke |
|----------|-------|-------|
| `Species.pruning_months`, `pruning_type` (`species.py:460`) | Modell, Seed-Daten, MCP-Ausgabe | Im Backend wertet keine Engine die Felder aus, im Frontend kommen sie nicht vor. Eine Schnittart je Art reicht nicht. |
| Pflegestile `fruit_tree`, `berry_shrub`, `rose` | Vorhanden | Kein Stil für Hecken und Ziersträucher |
| Aufgabenkategorie `pruning` (REQ-006) | Vorhanden | Kein Hinweis auf Verbotszeiten |
| Auslöser `seasonal_month`, `phenological` (REQ-006) | Im Backend nur Enum-Werte | Keine auswertende Logik gefunden |
| Tätigkeitskatalog `activities.yaml` mit Schema und Modell `Activity` | 51 Einträge, vor allem Topf-, Beet- und Cannabiskulturen | Basis für die Erweiterung, siehe §6 |
| Gartenplan-Objekte `tree`, `shrub` (REQ-053) | Höhe, Kronenradius bzw. Winddichte | Reine Planobjekte, Hecke nicht unterscheidbar |
| `Site` | GPS (daraus Hemisphäre), Winterhärtezone, Frosttermine | **Kein Land, kein Bundesland** |
| Naturschutzrecht | In keiner REQ enthalten | Vollständig neu |

**Behobener Datenkonflikt:** Einige Steckbriefe legten den starken Verjüngungsschnitt in den März oder später, zum Beispiel `ligustrum_vulgare.md`, Eibe und Kirschlorbeer. Bei Hecken fällt das in die Verbotszeit nach § 39 BNatSchG. Die Termine stehen jetzt im Februar; abweichende britische Angaben sind als solche gekennzeichnet.

## 3. Funktionskatalog

MVP = erste nutzbare Stufe. Die Prioritäten sind ein Vorschlag und werden nach der Bewertung des Tätigkeitskatalogs angepasst.

| ID | Funktion | Stufe | Baut auf |
|----|----------|-------|----------|
| GP-1 | **Gehölzbestand erfassen:** Hecke (mit Länge und Höhe), Strauch, Baum. Pflanzdatum, Alter und Art dürfen fehlen. | MVP | REQ-001, REQ-002 |
| GP-2 | **Schnittprofil je Art:** mehrere Schnittarten mit eigenem Zeitfenster, Begründung und Anleitung (Blüte am alten oder neuen Holz). | MVP | REQ-001 |
| GP-3 | **Schnittplan:** wiederkehrende Aufgaben aus dem Schnittprofil, auch phänologisch ausgelöst. | MVP | REQ-006, REQ-022 |
| GP-4 | **Region am Garten:** Land und Bundesland/Kanton, vom Nutzer gewählt. Ohne Angabe keine Rechtsaussage. | MVP | REQ-002 |
| GP-5 | **Rechtshinweis je Maßnahme:** Hinweis aus Region, Gehölz, Schnittart, Lage und Datum, mit Norm, Quelle und Prüfdatum. | MVP | neu |
| GP-6 | **Nestkontrolle:** Hinweis in jeder Schnittaufgabe, ganzjährig. Bei einem Fund bietet die App an, die Aufgabe zu verschieben. | MVP | REQ-006 |
| GP-7 | **Arbeitswochenende:** fällige Gartenarbeiten gebündelt, mit Wetterhinweis (Frost, Hitze, Regen). | Stufe 2 | REQ-030, REQ-046 |
| GP-8 | **Pflegehistorie mit Vorher-/Nachher-Fotos** je Gehölz. | Stufe 2 | REQ-034, REQ-051 |
| GP-9 | **Baumschutz-Hinweis:** Stammumfang erfassen, auf mögliche Satzung hinweisen, Genehmigung ablegen. | Stufe 2 | neu |
| GP-10 | **Weitere Gartenpflege:** Rasen, Mulchen, Laub (Igelschutz), Staudenrückschnitt. | Stufe 2 | REQ-006 |

**Nicht im Umfang:** Rechtsberatung, Baumkataster und Verkehrssicherungsnachweise, Kundenverwaltung für Betriebe, vollständige Datenbank kommunaler Baumschutzsatzungen, Nachbarrecht (Grenzabstände, Heckenhöhen).

## 4. Schnittarten

Die Schnittart entscheidet in Deutschland stärker über die Zulässigkeit als das Bundesland. Sie gehört deshalb als Eigenschaft zu jeder Schnitttätigkeit im Katalog.

| Schnittart | Beispiel | Hecke/Strauch in DE, 1. März bis 30. September |
|------------|----------|--------------------------------|
| Schonender Form- und Pflegeschnitt | Zuwachs der Ligusterhecke kürzen | Zulässig, Nestkontrolle nötig |
| Auslichten | Alte Triebe der Forsythie herausnehmen | Abgrenzung unklar: als eingeschränkt behandeln |
| Abschneiden, auf den Stock setzen | Hecke verjüngen | Verboten |
| Beseitigen | Hecke roden | Verboten |

## 5. Rechtlicher Rahmen

**Stand der Prüfung:** 2026-12-30. „Geprüft" heißt: Normtext auf der verlinkten Seite abgerufen. Das ersetzt keine juristische Prüfung.

### 5.1 Deutschland, Bundesrecht (geprüft)

| Norm | Inhalt | Folge für die App |
|------|--------|-------------------|
| [§ 39 Abs. 5 Satz 1 Nr. 2 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__39.html) | Vom 1. März bis 30. September ist es verboten, Hecken, lebende Zäune, Gebüsche und andere Gehölze abzuschneiden, auf den Stock zu setzen oder zu beseitigen. Zulässig sind „schonende Form- und Pflegeschnitte zur Beseitigung des Zuwachses der Pflanzen oder zur Gesunderhaltung von Bäumen". | Grundregel für GP-5 |
| ebenda, Ausnahme für Bäume | Für **Bäume** gilt das Verbot nicht im Wald, auf Kurzumtriebsplantagen und auf „gärtnerisch genutzten Grundflächen". Nach dem Wortlaut gilt diese Ausnahme nicht für Hecken und Gebüsche. | Baum und Hecke getrennt behandeln. Ob ein Hausgarten darunter fällt, definiert die Norm nicht: als Hinweis ausgeben, nicht als Freigabe. |
| ebenda, Satz 2 | Ausnahmen unter anderem für behördlich angeordnete Maßnahmen und zulässige Bauvorhaben mit geringfügigem Gehölzbewuchs. | Auf Ausnahmen hinweisen |
| ebenda, Satz 3 | Länder dürfen den Zeitraum erweitern und aus klimatischen Gründen um bis zu zwei Wochen verschieben. | Zeitraum als Regionsdatum, nicht im Code |
| [§ 44 Abs. 1 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__44.html) | Verbietet unter anderem, Fortpflanzungs- und Ruhestätten besonders geschützter Arten zu beschädigen oder zu zerstören. Der Wortlaut nennt keinen Zeitraum. | Nestkontrolle ganzjährig, auch bei erlaubtem Formschnitt |
| [§ 29 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__29.html) | Schutz von Bäumen, Hecken und Alleen durch gesonderte Festsetzung möglich. | GP-9 |
| [§ 69 BNatSchG](https://www.gesetze-im-internet.de/bnatschg_2009/__69.html) | Geldbuße bis 10.000 € (§ 39 Abs. 5 Nr. 2) bzw. bis 50.000 € (§ 44 Abs. 1 Nr. 3). | Sachlich nennen, nicht drohen |

**Verbotszeit und Brutzeit sind zwei verschiedene Regeln.** Die Verbotszeit hat ein festes Datum, der Nestschutz hängt am tatsächlichen Nest. „Außerhalb der Verbotszeit" heißt deshalb nie „ohne Prüfung erlaubt".

### 5.2 Bundesländer

| Land | Erkenntnis | Stand |
|------|-----------|-------|
| Alle | Laut einer [undatierten BfN-Seite](http://web01.bfn.cu.ennit.de/themen/recht/naturschutzrecht/gehoelzschnitt/) hat noch kein Land den Zeitraum per Verordnung geändert. | Nur Suchauszug, zu bestätigen |
| Bayern | [Art. 16 BayNatSchG](https://www.gesetze-bayern.de/Content/Document/BayNatSchG-16): zusätzlicher ganzjähriger Schutz von Hecken „in der freien Natur"; bestandserhaltende Pflege vom 1. Oktober bis 28. Februar. | Geprüft; Hausgarten nach Wortlaut nicht im Fokus |
| Niedersachsen | [§ 22 Abs. 3 (Landesrecht)](https://www.gesetze-im-internet.de/abweichendes_Landesrecht/nagbnatschg_nd__22.html): Wallhecken dürfen nicht beseitigt werden, Pflege durch Eigentümer ist ausgenommen. | Fassung 2010 gelesen, Aktualität offen |
| Sachsen | [§ 22 (Landesrecht)](https://www.gesetze-im-internet.de/abweichendes_Landesrecht/natschg_sn__22.html): Rahmen und Ausnahmen für Baumschutz. | Fassung 2007 gelesen, Aktualität offen |
| Schleswig-Holstein | [§ 18 LNatSchG](https://www.gesetze-im-internet.de/abweichendes_Landesrecht/natschg_sh__18.html) zu Alleen gelesen; Knickschutz (§ 21) nicht. | Offen |
| Übrige 12 Länder | Nicht gelesen. | Offen |

### 5.3 Österreich und Schweiz

Kein Gesetzestext gelesen. Für Österreich verweisen Sekundärquellen übereinstimmend auf die Naturschutzgesetze der Bundesländer statt auf eine bundesweite Frist. [BirdLife Österreich](https://www.birdlife.at/artikel/hecken-als-sichere-kinderstuben/) empfiehlt laut Suchauszug, von März bis Mitte August nicht zu schneiden; das ist eine Empfehlung, kein Gesetz. Für die Schweiz widersprechen sich die Ratgeber. Deutsche Fristen dürfen nicht übertragen werden.

### 5.4 Regeln für Rechtsangaben in der App

1. Rechtsregeln sind versionierte Daten mit Region, Norm, Quelle, Prüfdatum und Prüfstatus, keine Konstanten im Code.
2. Es sind ausschließlich Hinweise. Die App sperrt nichts, verlangt keine Bestätigung und keinen Ausnahmegrund.
3. Hinweisstufen: **kein Hinweis hinterlegt**, **eingeschränkt**, **verboten**, **nicht geprüft**. Es gibt keine Stufe „rechtlich erlaubt".
4. Fehlt eine geprüfte Regel, sagt die App das und verweist auf die untere Naturschutzbehörde oder die Gemeinde.
5. Eigene Terminvorschläge legt die App nach Möglichkeit außerhalb einer hinterlegten Verbotszeit. Der Nutzer kann jeden Termin frei wählen und sieht dann den Hinweis.
6. Rechtsquelle, Empfehlung und fachlicher Rat sind sichtbar getrennt.
7. Der KI-Assistent (REQ-031) gibt nur hinterlegte Regeln wieder.

## 6. Datenmodell: deklarativ und international

### 6.1 Grundsatz

Tätigkeiten, Eigenschaften, Zeitfenster und Rechtshinweise sind Daten. Eine neue Tätigkeit, Region oder Norm kommt ohne Codeänderung hinzu. Im Code liegt nur die Auswertung mit einem festen Satz an Bedingungen; erst eine neue **Art** von Bedingung braucht Code.

### 6.2 Drei getrennte Fragen

| Frage | Hängt ab von | Quelle |
|-------|--------------|--------|
| **Was** ist zu tun? | Tätigkeit, Pflanzenart | Tätigkeitskatalog, Schnittprofil der Art |
| **Wann** ist es fachlich sinnvoll? | Klima, Hemisphäre, Frosttermine, Phänologie | Standort |
| **Welcher Hinweis** gilt? | Rechtsraum | Hinweiskatalog |

Klima und Recht dürfen nicht vermischt werden. Eine Klimazone reicht über Ländergrenzen, und eine Frist im Gesetz verschiebt sich nicht mit dem Klima oder der Hemisphäre.

### 6.3 Zeitfenster

- Fenster werden relativ zu einem Anker angegeben: letzter Frost, erster Frost, Austrieb, Blüte, Ernte. Kalendermonate sind der Rückfall und tragen ihre Bezugshemisphäre.
- Die vorhandene Winterhärtezone (REQ-039) beschreibt nur das mittlere Jahresminimum. Sie sagt, ob eine Pflanze den Winter übersteht, aber nicht, wann der Frühling beginnt. Für Termine zählen deshalb zuerst die Frosttermine am Standort; die Zone liefert nur Richtwerte.
- Gebiete ohne Frost brauchen andere Anker, etwa Regen- und Trockenzeit. Das Ankerfeld bleibt dafür erweiterbar, umgesetzt wird es erst bei Bedarf.

### 6.4 Rechtsraum

- `Site` erhält ein Land (ISO 3166-1) und optional eine Region (ISO 3166-2, z. B. `DE-NI`). Der Nutzer wählt beides; GPS darf nur vorschlagen.
- Hinweise gelten für einen Rechtsraum und vererben sich nach unten: `DE` gilt auch in `DE-NI`. Regionale Einträge ergänzen oder ersetzen den nationalen ausdrücklich.
- Ohne passenden Eintrag erscheint „nicht geprüft", nie die Regel eines anderen Landes.

### 6.5 Erweiterung des vorhandenen Katalogs

`activities.yaml` wird erweitert, kein zweiter Katalog aufgebaut. Gemessene Hürden:

| Heute | Problem | Vorschlag |
|-------|---------|-----------|
| Identität über den englischen Namen (`seed_activities.py`) | Umbenennen erzeugt einen neuen Eintrag | Stabiler `slug` |
| `name`/`name_de`, `description`/`description_de` | Weitere Sprachen brauchen neue Felder | Sprach-Map wie `labels: {de, en}` in `glossary_terms.yaml` |
| `category` als festes Enum mit 9 Werten, kein Gartenbezug | Neue Kategorie braucht Code | Kategorien ebenfalls als Daten |
| Nur auf Pflanzen bezogen | Rasen, Teich und Nistkasten passen nicht | `target_types` |
| Kein Zeitfenster, kein Takt | Kein Jahresplan ableitbar | `timing`, `recurrence` |

Die Seed-Grundlagen liegen in `src/backend/app/migrations/seed_data/`, die Schemas daneben in `schemas/`:

| Seed | Schema | Inhalt |
|------|--------|--------|
| `activities_garden.yaml` | `activities_garden.schema.yaml` | 30 Tätigkeiten des Startumfangs samt Kategorien, Objektarten und Schnittarten |
| `pruning_profiles.yaml` | `pruning_profiles.schema.yaml` | Schnitte, Sperrmonate und Ausschlüsse für 22 Arten |
| `care_hints.yaml` | `care_hints.schema.yaml` | 10 Hinweise in 6 Themen, mit Norm, Quelle und Lesedatum |
| `jurisdictions.yaml` | `jurisdictions.schema.yaml` | Deutschland mit 16 Ländern, Österreich, Schweiz, je mit Prüfstand |

Gemeinsame Definitionen stehen in `garden_care_defs.schema.yaml`. Querverweise prüft `tests/unit/migrations/test_garden_care_seeds.py`. Derselbe Test stellt sicher, dass keine Verjüngung und kein Schnitt auf den Stock einen Monat zwischen März und September trägt.

**Noch wird keine dieser Dateien geladen.** `activities.yaml` bleibt der aktive Katalog. Beim Bau des Loaders gehen beide in einen Katalog über; `overlaps_activity` markiert die vier Überschneidungen.

Eigene Tätigkeiten je Mandant sind im Modell `Activity` über `tenant_key` bereits angelegt. Rechtshinweise bleiben global und redaktionell gepflegt.

### 6.6 Beleg- und Prüfstand

Das Schema trennt, wie gut ein Wert belegt ist (`status`) und wer ihn geprüft hat (`reviews`).

- **Belege:** Für Tätigkeiten und Schnittprofile wurden Fachquellen gelesen. Kein Eintrag ist als Ganzes dreifach belegt, deshalb steht nirgends `sourced`. Den Stand je Wert nennen die Belegdateien `spec/analysis/garden-*-evidence*.md`.
- **KI-Prüfung:** Ein Agrarbiologie-Agent hat alles geprüft. Berichte: `spec/analysis/agrobiology-review-garden-*.md`.
- **Steckbriefe:** Ein Wert steht nur mit mindestens zwei übereinstimmenden Quellen im Feld. Werte mit genau zwei Quellen listet jeder neue Steckbrief unter „Wahrscheinliche Werte“; einzelne oder widersprüchliche Angaben stehen nur als zugeordnete Notiz.
- **Fachperson:** Noch keine Prüfung. Die App darf die Daten nicht als fachlich validiert bezeichnen.

**Muss eine Fachperson entscheiden:**

| Thema | Vorläufiger Stand |
|-------|-------------------|
| Grenze zwischen schonendem Pflegeschnitt und Auslichten (§ 39 Abs. 5 BNatSchG, juristisch) | „eingeschränkt“ statt „verboten“ |
| Ist ein Privatgarten eine „gärtnerisch genutzte Grundfläche“ (juristisch)? | Hinweis, keine Freigabe |
| Zeitraum der Kronenpflege | Juni bis August; Vogelschutz spricht für den Winter |
| Späte Pflaumen und Zwetschgen | kein automatischer Termin, Quellen widersprechen sich |
| Steinobst erziehen | Juli bis August; die RHS schneidet junge Bäume im zeitigen Frühjahr, Pflaumen nach dem Knospenaufbruch. Keine Quelle nennt den Sommer für die Erziehung |
| Verjüngung bei Kornelkirsche, Rotbuche, Rhododendron, veredeltem Flieder | bei der Kornelkirsche ausgeschlossen |
| Winterauslichten bei Schneeball und Weigelie | gesperrt, Schnitt nach der Blüte |
| Heckenschnitt im August | erlaubt bis Monatsende |
| Schnittmonate Rhododendron und Bauernhortensie | schwach belegt |
| Schweregrad Kirschlorbeer | unbekannt: Gesundheit.gv.at „mäßig“, NC State „high“, VetPharm Zürich „stark giftig ++“. Bis zur Prüfung wie stark giftig behandeln |
| Winterhärte Kirschlorbeer | Frostempfindlichkeit offen (RHS H5), Überwinterung vorsorglich mit Schutz |
| Kornelkirsche: Giftigkeit | unbekannt; nur PFAF nennt „keine bekannten Gefahren“ |
| Süßkirsche und Pflaume: Schweregrad, Pflaume auch für Kinder | unbekannt; Hund und Katze sind belegt, die Kirsche für Kinder nur wahrscheinlich |
| Lebensbaum für Hund und Katze, Schweregrad | unbekannt; BfR warnt allgemein für Tiere |
| Rispenhortensie: Schweregrad | unbekannt; „low“ gilt nur für die Gattung |

**Schnitt und Verbotszeit:** Viele fachlich empfohlene Schnitte liegen zwischen dem 1. März und dem 30. September und gehen über den reinen Formschnitt hinaus, zum Beispiel bei Forsythie, Flieder und Rosen. Ob das noch „schonende Form- und Pflegeschnitte" sind, ist rechtlich nicht geklärt. Die Hinweise stufen sie deshalb als „eingeschränkt" ein, nicht als „verboten".

### 6.7 Offen vor dem Loader

- **Aktive Seeds widersprechen den Belegen:** Kornelkirsche (Schnitt November bis Januar), Buchsbaum (September), Apfel (Januar).
- **Neue Arten:** Zwölf Steckbriefe sind angelegt, die Arten aber noch nicht als Seed. Erst danach können sie Schnittprofile bekommen. Beim Lebensbaum ist das wichtig, weil er aus altem Holz nicht wieder austreibt.
- **Giftigkeit beim Seed der neuen Arten:** Seit #3456 kennt das Modell „unbekannt“ (`null`), und die App zeigt es an. Fehlende Angaben der Steckbriefe werden als unbekannt übernommen, nie als „nicht giftig“. `test_fact_sheet_toxicity_reaches_the_seeds.py` führt die zwölf Steckbriefe ohne Seed in einer Liste, die nur kürzer werden darf.
- **Kornelkirsche auf bestehenden Installationen:** Der Seed nennt die Art nicht mehr „nicht giftig“. Wer Migration v0121 schon ausgeführt hat, behält den alten Wert, weil der Start keine Werte löscht. Dafür braucht es eine neue Migration.
- **Gestaffelte Verjüngung:** Das Schema kann „nur über mehrere Jahre" noch nicht ausdrücken. Betroffen sind Bauernhortensie, Rhododendron und Flieder.

## 7. Entscheidungen

Vom Betreiber am 2026-12-30 entschieden:

| Nr. | Entscheidung |
|-----|--------------|
| E-1 | Nur private Gärten. |
| E-2 | Zuerst eine möglichst vollständige Tätigkeitsübersicht, dann Bewertung und Wahl des Starts. |
| E-3 | Rechtshinweise starten mit Deutschland. Das Datenmodell ist international ausgelegt, Tätigkeiten und Eigenschaften sind deklarativ. |
| E-4 | Ausschließlich Hinweise, keine Sperren. |
| E-5 | Start mit Hecken, Sträuchern, Rosen und Kletterpflanzen, Baumschnitt sowie Nestkontrolle. |
