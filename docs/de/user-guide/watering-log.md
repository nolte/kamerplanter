# Gießprotokoll

Das Gießprotokoll (WateringLog) ist der zentrale Ort, an dem du jeden Gieß- und Düngevorgang dokumentierst — egal ob reine Bewässerung oder Düngung mit Nährstoffen. Es ersetzt die früheren, getrennten Modelle für Bewässerungs- und Düngeereignisse durch einen einzigen Eintragstyp und gibt dir eine lückenlose Historie pro Pflanze, Stellplatz oder Standort.

---

## Voraussetzungen

- Mindestens eine Pflanze **oder** ein Stellplatz, dem du den Eintrag zuordnen kannst (mindestens eines von beidem ist Pflicht)

---

## Ein Wort zum Datenmodell

Frühere Versionen von Kamerplanter unterschieden zwei getrennte Modelle: `WateringEvent` (reine Bewässerung) und `FeedingEvent` (Düngung mit Nährstoffdaten). Beide sind als **veraltet** markiert und werden schrittweise abgelöst.

Das `WateringLog` ersetzt beide Modelle durch einen einzigen Eintragstyp, der sowohl reine Bewässerung als auch Düngung abbildet — je nachdem, ob du Dünger und Messwerte einträgst oder nicht. Es **aggregiert nicht** mehrere Einzelereignisse zu einer Zusammenfassung; jeder Eintrag im Protokoll ist eine eigenständige, unveränderliche Aufzeichnung eines einzelnen Gieß- oder Düngevorgangs.

!!! note "Legacy-Ansichten Düngeereignisse und Tank-Gießvorgänge"
    Die alten Übersichten „Düngeereignisse" (`FeedingEvent`) und „Gießvorgänge" (`WateringEvent`) sind aus Kompatibilitätsgründen weiterhin erreichbar: auf der Erfahrungsstufe „Experte" findest du **Düngeereignisse** im Bereich **Düngung** und **Tank-Gießvorgänge** im Bereich **Standorte** der Navigation. Der Menüpunkt heißt „Tank-Gießvorgänge", damit du ihn nicht mit dem **Gießprotokoll** verwechselst. Für das laufende Protokoll ist das Gießprotokoll der richtige Ort — neue Einträge legst du dort an.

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
    - Vorgang bei Bedarf als **ergänzend** markieren (zusätzliche Gießrunde außerhalb des regulären Plans; die nächste Gießaufgabe aus dem Plan bleibt, wie sie ist)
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

- bei Pflanzdurchläufen an einem Freiland- oder Gewächshaus-Standort mit hinterlegten GPS-Koordinaten der täglich berechnete **Bewässerungsbedarf**: Kamerplanter ermittelt aus den Wetterdaten die Verdunstung (Evapotranspiration, kurz **ET₀** — wie viel Wasser durch Sonne, Wind und Temperatur von Boden und Blättern verdunstet), gewichtet sie mit einem pflanzenartspezifischen Faktor (**Kc**) und rechnet den Regen dagegen, der am Ort zählt. Für Beete mit bekannter Speicherfähigkeit führt Kamerplanter dazu eine [Bodenwasser-Bilanz](#bodenwasser-bilanz) über mehrere Tage. Liegt dieser Wert vor, ersetzt er die folgende phasenbasierte Menge,
- sonst die aktuelle **Wachstumsphase** (siehe [Bewässerungsmenge je Phase](growth-phases.md#bewaesserungsmenge-je-phase)),
- die **Staunässe-Toleranz** der Pflanzenart als Obergrenze,
- ein am Standort eingerichteter **Live-Bodenfeuchte-Sensor** (siehe [Sensorik](sensors.md)): Ist der Boden bereits feucht, reduziert Kamerplanter die Menge automatisch — auch wenn sie bereits auf dem Bewässerungsbedarf beruht — und zeigt dazu einen Hinweistext.

Der Vorschlag ist unverbindlich — du kannst beim Erfassen des Gießvorgangs jederzeit ein abweichendes Volumen eintragen.

!!! tip "An Regentagen kann die Vorschlagsmenge auf 0 sinken"
    Hat es am Ort bereits ausreichend geregnet (oder reicht der Bodenwasser-Speicher noch), kann der berechnete Bewässerungsbedarf für den Tag auf 0 fallen — Kamerplanter schlägt dann kein zusätzliches Gießen vor. Das wirkt sich auch auf die Gieß-Pflegeerinnerung aus, siehe [Pflegeerinnerungen: Warum eine Erinnerung ausbleiben kann](care-reminders.md#warum-eine-erinnerung-ausbleiben-kann).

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

## Bodenwasser-Bilanz {#bodenwasser-bilanz}

Für Beete, deren Boden eine bekannte Speicherfähigkeit hat, rechnet Kamerplanter den Gießbedarf nicht mehr jeden Tag von vorn, sondern führt über mehrere Tage einen **Bodenwasser-Speicher**. So bleibt ein Regen von vorgestern oder deine Gießrunde von gestern im Gedächtnis, und eine Gieß-Erinnerung kommt erst, wenn der Boden wirklich Wasser braucht. <!-- REQ-037 -->

### So funktioniert der Speicher

- **Füllen:** Regen, der am Ort zählt, und bestätigtes Gießen füllen den Speicher. Was über die Speicherfähigkeit hinausgeht, ist Überlauf und geht am selben Tag verloren; es senkt den Bedarf späterer Tage nicht.
- **Zehren:** Die Verdunstung der Pflanzen (ET₀ gewichtet mit Kc, siehe oben) leert den Speicher Tag für Tag.
- **Wann Gießbedarf entsteht:** Erst wenn **40 %** der Speicherfähigkeit entleert sind. Der empfohlene Bedarf ist dann die Entleerung, also die Wassermenge, die den Speicher wieder füllt.
- **Vorausrechnung:** Kamerplanter rechnet zusätzlich die nächsten Tage voraus, nach Standard **3**, auf Grundlage der Wettervorhersage. So siehst du auf der Detailseite deines Standorts, wann der Gießbedarf voraussichtlich entsteht, siehe [Wasserbilanz ablesen](locations-substrates.md#wasserbilanz-ablesen). Wie viele Tage es sind, stellt der Betreiber deiner Instanz ein, siehe [Umgebungsvariablen](../reference/environment-variables.md#bewaesserungsbedarf-et0).
- **Start:** Gibt es noch keinen früheren Stand, nimmt Kamerplanter an, dass der Boden genau an der Gießschwelle steht. Voll wird der Speicher erst durch Regen oder bestätigtes Gießen, nie nach einer Kalenderregel.

### Woher die Speicherfähigkeit kommt

Die Speicherfähigkeit eines Beets ist die Wassermenge, die der Wurzelraum für die Pflanzen verfügbar halten kann. Kamerplanter nimmt den ersten Weg, der einen Wert liefert:

1. **Hochbeet mit Substrat und Höhe:** Ist am Beet der Typ „Hochbeet“, eine Höhe und ein Substrat mit bekanntem leicht verfügbarem Wasser hinterlegt, rechnet Kamerplanter daraus.
2. **Bodenart des Beets:** Hat das Beet im Bodenprofil eine Bodenart aus der Tabelle unten, gilt deren Wert.
3. **Standardwert des Standorts:** Ist am Standort ein Standardwert gesetzt, gilt er für alle Beete, für die die ersten beiden Wege keinen Wert liefern.

Der **Wurzelraum** reicht bei jeder Rechnung höchstens 30 cm tief. Hat die Art keine eigene Wurzeltiefe hinterlegt, gelten 30 cm; bei einem Hochbeet ist zusätzlich die Höhe die Obergrenze.

<!-- Quelle: src/backend/app/domain/engines/soil_water_balance_engine.py (SOIL_TEXTURE_FIELD_CAPACITY) -->

| Bodenart | Nutzbare Speicherfähigkeit in mm je dm Wurzelraum |
|----------|---------------------------------------------------|
| Sand | 5 |
| Lehmiger Sand | 8 |
| Sandiger Lehm | 12 |
| Lehm | 16 |
| Schluffiger Lehm | 17 |
| Ton | 13 |
| Toniger Lehm | kein Wert |
| Unbekannt | kein Wert |

Die Werte sind **aus Spannen abgeleitet**: Sie liegen innerhalb der Wertebereiche mehrerer unabhängiger Quellen, sind aber keine Messung deines Bodens. Für „Toniger Lehm“ widersprechen sich die Quellen, für „Unbekannt“ gibt es nichts abzuleiten; Kamerplanter geht dann zum nächsten Weg über. Bei 30 cm Wurzelraum ergibt sich zum Beispiel für Sand ein Speicher von 15 mm, für Lehm von 48 mm.

### Wo es bei der Tagesrechnung bleibt

An manchen Orten führt Kamerplanter keinen Speicher, sondern rechnet den Bedarf jeden Tag neu:

- **Töpfe und Gefäße** (Kübel, Pflanzgefäß, Regal) sowie **Zelte** und Orte unter einem Zelt,
- **erdlose Kultur** (zum Beispiel Hydrokultur, Mineralsubstrat, Steinwolle, Blähton, Perlit),
- **Orte ohne Speicherfähigkeit**, weil weder Hochbeet-Substrat noch Bodenart noch Standardwert einen Wert liefern.

Dort zählen der gemessene Regen von gestern und der Regen von heute zusammen. Ein vorhergesagter Regen für gestern zählt nie.

### Wann Regen zählt

Regen zählt nur im **Freiland**. An einem Gewächshaus-Standort und auf dem Balkon zählt er nicht, weder gemessen noch vorhergesagt. Für einzelne Orte kannst du das umstellen, siehe [Bodenwasser und Regen einstellen](locations-substrates.md#bodenwasser-und-regen-einstellen). Der Regen kommt allein aus der [Wetterquelle](weather-sources.md) deines Standorts; ein Pflegeereignis „Regen“ zählt nicht, damit derselbe Regen nicht doppelt gerechnet wird.

### Gießen füllt den Speicher

Ein bestätigtes Gießen am Ort des Pflanzdurchlaufs gilt als Zufluss:

- **Mit Menge:** Kamerplanter rechnet die Menge auf die Fläche des Orts um und schreibt sie, vermindert um den Wirkungsgrad der Bewässerungszone, gut. Hat die Zone keinen Wirkungsgrad, zählt die Menge ungekürzt.
- **Ohne Menge:** Der Speicher gilt am Ende des Tages als voll.

!!! tip "Trage die Menge ein"
    Bestätigst du ein Gießen mit Menge, passt der Speicher besser zur Wirklichkeit als bei einer Bestätigung ohne Menge, die den Speicher immer ganz füllt.

### Die zwei Einstellungen

Nur die **Leitung** ändert, woher Kamerplanter die Speicherfähigkeit nimmt und wo Regen zählt:

- **Speicherfähigkeit des Bodens (Standardwert)** am Standort, von 1 bis 30 mm je dm. Es gibt keine Vorgabe: Ohne Wert rechnen Beete, deren Substrat und Bodenart nichts liefern, mit der Tagesbilanz.
- **Regen zählt hier** an einem Ort, um die Vorgabe des Standorttyps zu überschreiben.

!!! note "Bekannte Grenzen"
    - Ein **Frühbeet oder Gewächshausbeet auf einem Freiland-Standort** bekommt Regen angerechnet, bis die Leitung bei diesem Ort **Regen zählt hier** auf **Nein – Regen zählt nicht** stellt.
    - An **Tagen ohne Berechnung** rechnet der Speicher mit Regen 0 und der Verdunstung des letzten Stands weiter.
    - Die **Folgetage** der Vorausrechnung rechnen mit dem Kc von heute und ohne geplantes Gießen.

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
