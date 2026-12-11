# Gießprotokoll

Das Gießprotokoll (WateringLog) ist der zentrale Ort, an dem du jeden Gieß- und Düngevorgang dokumentierst — egal ob reine Bewässerung oder Düngung mit Nährstoffen. Es ersetzt die früheren, getrennten Modelle für Bewässerungs- und Düngeereignisse durch einen einzigen Eintragstyp und gibt dir eine lückenlose Historie pro Pflanze, Stellplatz oder Standort.

---

## Voraussetzungen

- Mindestens eine Pflanze **oder** ein Stellplatz, dem du den Eintrag zuordnen kannst (mindestens eines von beidem ist Pflicht)

---

## Ein Wort zum Datenmodell

Frühere Versionen von Kamerplanter unterschieden zwei getrennte Modelle: `WateringEvent` (reine Bewässerung) und `FeedingEvent` (Düngung mit Nährstoffdaten). Beide sind als **veraltet** markiert und werden schrittweise abgelöst.

Das `WateringLog` ersetzt beide Modelle durch einen einzigen Eintragstyp, der sowohl reine Bewässerung als auch Düngung abbildet — je nachdem, ob du Dünger und Messwerte einträgst oder nicht. Es **aggregiert nicht** mehrere Einzelereignisse zu einer Zusammenfassung; jeder Eintrag im Protokoll ist eine eigenständige, unveränderliche Aufzeichnung eines einzelnen Gieß- oder Düngevorgangs.

!!! note "Legacy-Ansicht Düngeereignisse"
    Die alte Übersicht „Düngeereignisse" (`FeedingEvent`) ist aus Kompatibilitätsgründen weiterhin erreichbar, aber nicht mehr in der Navigation verlinkt — sie zeigt nur historische Alteinträge. Neue Einträge legst du ausschließlich im Gießprotokoll an.

---

## Das Gießprotokoll öffnen

Das Gießprotokoll ist ein **eigener Menüpunkt auf oberster Navigationsebene** — es liegt nicht unter „Düngung", da es sowohl reine Bewässerung als auch Düngung abdeckt.

1. Klicke in der Navigation auf **Gießprotokoll**.
2. Die Listenansicht zeigt alle Einträge, standardmäßig nach Zeitpunkt absteigend sortiert.

Alternativ erreichst du gefilterte Ansichten über die Detailseite einer Pflanze, eines Stellplatzes oder eines Standorts.

---

## Was die Liste anzeigt

Pro Eintrag werden folgende Spalten angezeigt (einige nur, wenn mindestens ein Eintrag einen Wert dafür hat):

| Spalte | Beschreibung |
|--------|-------------|
| Zeitpunkt | Wann der Vorgang protokolliert wurde |
| Pflanzen | Verknüpfte Pflanzen (bis zu 3 als Chips, Rest als Zähler) |
| Anwendungsart | Fertigation (automatisierte Nährlösungsausbringung über die Bewässerung, siehe [Nährlösung mischen](../guides/nutrient-mixing.md)), Gießen (Drench), Blattdüngung oder Aufstreuen |
| Volumen (L) | Eingesetzte Wassermenge |
| Verwendete Dünger | Namen der eingesetzten Düngemittel (nur sichtbar, wenn Dünger verwendet wurden) |
| EC vorher / EC nachher | Gemessene Leitfähigkeit (nur sichtbar, wenn erfasst) |
| pH vorher / pH nachher | Gemessener pH-Wert (nur sichtbar, wenn erfasst) |
| Wasserquelle | Tank, Leitungswasser, Osmosewasser, Regenwasser, Destilliert oder Brunnenwasser (nur sichtbar, wenn erfasst) |

---

## Gießvorgang manuell erfassen

1. Klicke auf **Gießvorgang erfassen**.
2. **Grunddaten**:
    - Pflanze(n) wählen (Mehrfachauswahl) und/oder Stellplatz-Keys eintragen (kommagetrennt)
    - **Anwendungsart** wählen (Fertigation, Gießen, Blattdüngung, Aufstreuen)
    - **Wasserquelle** angeben (optional)
    - **Volumen (L)** eintragen
    - Vorgang bei Bedarf als **ergänzend** markieren (zusätzliche Gießrunde außerhalb des regulären Plans)
3. **Messwerte**: Trage optional EC und pH vor und nach dem Gießen ein.
4. **Ablaufwerte**: Trage optional Abfluss-EC, Abfluss-pH und Abflussvolumen ein (für die Runoff-Analyse).
5. **Verwendete Dünger**: Füge über **Dünger hinzufügen** beliebig viele Dünger mit ihrer Dosierung in ml/L hinzu.
6. Trage optional ein, wer den Vorgang durchgeführt hat, und eine Notiz.
7. Klicke auf **Speichern**.

!!! warning "Pflanzen oder Stellplätze sind Pflicht"
    Ein Eintrag muss mindestens eine Pflanze oder einen Stellplatz referenzieren — sonst lässt er sich nicht speichern. Ergänzende Gießrunden (**ergänzend** aktiviert) können außerdem nicht gleichzeitig die Anwendungsart **Fertigation** verwenden.

!!! tip "Im Kiosk-Modus"
    Ist der [Kiosk-Modus](kiosk-mode.md#schnellauswahl-im-gieprotokoll) aktiv, wählst du EC, pH und die Ablaufwerte über große Schnellauswahl-Kacheln. Mit **Manuell** gibst du jeden anderen Wert frei ein.

### Aus einem Ausbringungskanal protokollieren

Ist ein Nährstoffplan-Phaseneintrag mit einem [Ausbringungskanal](fertilization.md#ausbringungskanaele-multi-channel-delivery) verknüpft, kannst du den Gießvorgang direkt aus dem Kanal heraus protokollieren — das Formular ist dann bereits mit Anwendungsmethode, Ziel-EC/-pH und den Dünger-Dosierungen des Kanals vorausgefüllt.

---

## Eintrag ansehen und bearbeiten

Klicke einen Eintrag in der Liste an, um zur Detailseite zu gelangen. Sie zeigt zwei Tabs:

- **Details**: Verknüpfte Pflanzen/Stellplätze, Mess- und Ablaufwerte, verwendete Dünger, sowie — falls vorhanden — wer den Vorgang durchgeführt hat, der zugehörige Ausbringungskanal und der verknüpfte Nährstoffplan.
- **Bearbeiten**: Alle Felder außer den verknüpften Pflanzen/Stellplätzen lassen sich nachträglich korrigieren.

Auf der Detailseite kannst du außerdem über den Button **„Ablauf analysieren"** eine Runoff-Analyse für diesen Eintrag anstoßen (benötigt EC/pH/Volumen sowohl für die Zufuhr als auch für den Ablauf). Sie bewertet EC-Drift, pH-Drift und Ablaufmenge und gibt eine Gesamteinschätzung sowie Hinweise pro Kennwert aus — siehe [Ablaufanalyse](../guides/nutrient-mixing.md#ablaufanalyse-runoff) für die zugrunde liegenden Schwellenwerte.

---

## Vorgeschlagene Gießmenge {#vorgeschlagene-giessmenge}

Für Pflanzen mit hinterlegter Wachstumsphase schlägt Kamerplanter automatisch eine Gießmenge vor — sichtbar als Chip auf der Pflanzen-Detailseite und als vorausgefüllter Wert beim Bestätigen einer fälligen Gießaufgabe. In den Vorschlag fließen ein:

- bei Pflanzdurchläufen an einem Freiland- oder Gewächshaus-Standort mit hinterlegten GPS-Koordinaten der täglich berechnete **Bewässerungsbedarf**: Kamerplanter ermittelt aus den Wetterdaten die Verdunstung (Evapotranspiration, kurz **ET₀** — wie viel Wasser durch Sonne, Wind und Temperatur von Boden und Blättern verdunstet), gewichtet sie mit einem pflanzenartspezifischen Faktor (**Kc**) und zieht den bereits gefallenen Regen wieder ab. Liegt dieser Wert vor, ersetzt er die folgende phasenbasierte Menge,
- sonst die aktuelle **Wachstumsphase** (siehe [Bewässerungsmenge je Phase](growth-phases.md#bewaesserungsmenge-je-phase)),
- die **Staunässe-Toleranz** der Pflanzenart als Obergrenze,
- ein am Standort eingerichteter **Live-Bodenfeuchte-Sensor** (siehe [Sensorik](sensors.md)): Ist der Boden bereits feucht, reduziert Kamerplanter die Menge automatisch — auch wenn sie bereits auf dem Bewässerungsbedarf beruht — und zeigt dazu einen Hinweistext.

Der Vorschlag ist unverbindlich — du kannst beim Erfassen des Gießvorgangs jederzeit ein abweichendes Volumen eintragen.

!!! tip "An Regentagen kann die Vorschlagsmenge auf 0 sinken"
    Hat es am Standort bereits ausreichend geregnet, kann der berechnete Bewässerungsbedarf für den Tag auf 0 fallen — Kamerplanter schlägt dann kein zusätzliches Gießen vor. Das wirkt sich auch auf die Gieß-Pflegeerinnerung aus, siehe [Pflegeerinnerungen: Warum eine Erinnerung ausbleiben kann](care-reminders.md#warum-eine-erinnerung-ausbleiben-kann).

### Wie der Faktor Kc bestimmt wird {#kc-nach-pflanzentyp}

Der Faktor **Kc** folgt dem **Pflanzentyp** der Art und der **Saisonstufe**, in der die Pflanze gerade steht. Kamerplanter kennt dreizehn Pflanzentypen (zum Beispiel Blattgemüse, Fruchtgemüse, Kürbisgewächse, Hülsenfrüchte, Erdbeere, Beerenstrauch, Obstbaum) und drei Stufen:

| Saisonstufe | Wann | Wirkung |
|---|---|---|
| Anfang | Keimung, Sämling, Austrieb | niedriger Kc: wenig Blattfläche, wenig Verdunstung |
| Hauptsaison | Wachstum, Blüte, Fruchtansatz | höchster Kc |
| Spätsaison | Abreife einjähriger Kulturen, Seneszenz | Kc sinkt wieder; gerechnet wird mit dem Mittel aus Hauptsaison- und Endwert |

Die Stufe ergibt sich aus der Wachstumsphase des Pflanzdurchlaufs. Kamerplanter geht die Quellen in dieser Reihenfolge durch und nimmt den ersten Wert, den es findet:

1. ein Kc, der an der **Wachstumsphase** hinterlegt ist,
2. ein Kc, der an der **Art** hinterlegt ist,
3. der Tabellenwert für **Pflanzentyp und Saisonstufe**,
4. ein Richtwert für die **Pflanzenkategorie** der Art (für Arten ohne Pflanzentyp),
5. der allgemeine Richtwert 0,8.

Zu jedem Tagesbedarf hält Kamerplanter fest, aus welcher dieser Quellen der Kc stammt, und vermerkt dazu bis zu drei Hinweise: dass die Saisonstufe **angenommen** wurde (Pflanzdurchlauf ohne Phase oder mit einer eigenen, unbekannten Phase — dann gilt die Hauptsaison), dass der Wert **nicht aus einer Quelle belegt** ist (Kräuter, Cannabis, Ziersträucher, Gründüngung, Kategorie- und allgemeiner Richtwert) und dass ein **Freiland-Kc** auf ein Gefäß angewendet wurde (Kübel, Regal, Container — dort verdunstet meist mehr als im Beet).

!!! warning "Noch nicht implementiert"
    Herkunft und Hinweise werden gespeichert, in der Oberfläche aber noch nicht angezeigt.

**Wo die Typ-Tabelle nicht gilt**

- **Zelt-Orte:** Steht der Pflanzdurchlauf in einem Zelt oder an einem Ort unterhalb eines Zelts (zum Beispiel ein Kübel im Zelt), rechnet Kamerplanter ohne die Typ-Tabelle — die Tabellenwerte gelten für Pflanzen unter freiem Himmel. Es bleibt bei Phasen-Kc, Art-Kc oder dem Kategorie-Richtwert.
- **Ruhephasen:** In Winterruhe, Dormanz oder Trockenlagerung gibt es keinen Typ-Kc.
- **Indoor-Standorte:** Für Zimmer, Fensterbank und Growzelt-Standorte berechnet Kamerplanter keinen Bewässerungsbedarf aus dem Wetter; dort gilt die phasenbasierte Menge.

**Was sich gegenüber vorher ändert**

Bisher rechnete jede Art das ganze Jahr mit einem einzigen Richtwert ihrer Kategorie. Mit Pflanzentyp und Saisonstufe verschiebt sich der Vorschlag vor allem hier:

- **Beerensträucher** (Johannisbeere, Himbeere, Heidelbeere): deutlich **weniger Wasser am Anfang der Saison**, solange kaum Laub da ist.
- **Obstbäume** (Apfel, Birne, Kirsche, Pflaume): **mehr Wasser in der Hauptsaison**.
- Arten ohne Pflanzentyp (zum Beispiel Zimmerpflanzen, Stauden, Zwiebelblumen) rechnen unverändert mit dem Richtwert ihrer Kategorie.

---

## Häufige Fragen

??? question "Werden automatische Bewässerungen über Home Assistant protokolliert?"
    Nein, aktuell nicht automatisch. Es gibt derzeit keine automatische Übernahme von Home-Assistant-Bewässerungsereignissen in das Gießprotokoll — Einträge entstehen durch manuelle Erfassung, durch Bestätigen eines Gießplan-Termins oder durch Bestätigen einer Pflegeerinnerung (Gießen/Düngen).

??? question "Wie lange werden Gießprotokoll-Einträge aufbewahrt?"
    Für das Gießprotokoll gibt es derzeit keine eigene automatische Verdichtung oder Löschfrist — Einträge bleiben erhalten, bis du sie manuell löschst oder deine Daten im Rahmen der DSGVO-Betroffenenrechte löschen lässt.

??? question "Kann ich Einträge im Protokoll nachträglich korrigieren?"
    Ja. Öffne den Eintrag und wechsle zum Tab **Bearbeiten**.

??? question "Muss ich jeden Gießvorgang erfassen?"
    Nein, das ist optional. Kamerplanter funktioniert auch ohne vollständige Dokumentation. Willst du aber die Runoff-EC verfolgen oder deine Nährstoffgabe optimieren, lohnt sich eine konsequente Erfassung.

---

## Siehe auch

- [Meiner Pflanze geht es schlecht — Symptom-Diagnose](plant-health-troubleshooting.md)
- [Dünge-Logik](fertilization.md) — Nährstoffpläne und Ausbringungskanäle <!-- REQ-004 -->
- [Pflanzdurchläufe](planting-runs.md) — Gießplan konfigurieren
- [Tankmanagement](tanks.md) — Bewässerungstanks und Befüllungen
- [Guides: Nährlösung mischen](../guides/nutrient-mixing.md) — Ablaufanalyse-Schwellenwerte
- [Wachstumsphasen](growth-phases.md#bewaesserungsmenge-je-phase) — phasenabhängige Gieß- und Düngeregeln
- [Wetterquellen je Standort](weather-sources.md) — Voraussetzung für den ET₀-basierten Bewässerungsbedarf bei Freiland- und Gewächshaus-Standorten
