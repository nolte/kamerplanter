# Dashboard

!!! info "Teilweise implementiert"
    Das **Pflege-Dashboard** (fällige Aufgaben, Tank-Status) und die **Widget-Personalisierung** (Widgets auswählen, anordnen, in der Größe ändern) sind implementiert. **Erweiterte Analytik** (Ertrags-Trends, Sensor-Heatmaps, Verlaufsdiagramme) sind geplant aber noch nicht umgesetzt. <!-- REQ-009 -->

Das Dashboard ist die Startseite von Kamerplanter. Es gibt dir einen schnellen Überblick über deine Pflanzen, anstehende Aufgaben, aktive Warnungen und wichtige Kennzahlen — alles auf einen Blick, ohne durch einzelne Bereiche navigieren zu müssen. Du kannst die angezeigten Widgets vollständig [selbst zusammenstellen](dashboard-personalization.md).

---

## Voraussetzungen

- Mindestens eine angelegte Pflanze oder ein aktiver Pflanzdurchlauf

---

## Dashboard öffnen

Das Dashboard öffnet sich automatisch nach dem Anmelden. Du erreichst es jederzeit über das Kamerplanter-Logo oder den Navigationspunkt **Dashboard**.

---

## Panels als Navigationsziele nutzen {#panels-als-navigationsziele-nutzen}

Die meisten Panels sind mehr als eine reine Übersicht: Klicke oder tippe außerhalb des [Bearbeiten-Modus](dashboard-personalization.md) auf ein Panel, um direkt zur passenden Detail- oder Listenansicht zu wechseln. Ein kleiner Pfeil (Chevron) am rechten Rand zeigt dir, welche Panels navigierbar sind.

<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts (Feld navigateTo) -->

| Panel | Führt dich zu |
|-------|----------------|
| Aufgaben heute · Pflege-Erinnerungen | [Aufgaben](tasks.md) |
| Pflanzen-Übersicht · Pflanzen-Kacheln | [Pflanzenverwaltung](plant-management.md) |
| Tankstatus | [Tankmanagement](tanks.md) |
| Winterschutz | [Überwinterung](overwintering.md) |
| Pflanzenschutz-Warnungen | [Pflanzenschutz](pest-management.md) |
| Ernteprognose | [Erntemanagement](harvest.md) |
| Nächste Termine | [Kalender](calendar.md) |
| Phasen-Zeitleiste | [Phasensteuerung](growth-phases.md) |
| Einrichtungsfortschritt | [Onboarding-Wizard](onboarding.md) |

Zwei Panels bilden bewusst eine Ausnahme: **Schnellzugriff** ist selbst schon eine Kachelübersicht mit eigenen Sprungzielen, und **Wettervorhersage** bleibt eine reine Info-Anzeige ohne eigenes Sprungziel.

!!! tip "Im Bearbeiten-Modus deaktiviert"
    Solange du dein Dashboard im [Bearbeiten-Modus](dashboard-personalization.md) anpasst, sind alle Panels und ihre einzelnen Einträge vorübergehend nicht anklickbar — so verschiebst, änderst und konfigurierst du sie ungestört.

Ein Panel verlinkt dich nur dorthin, wo du auch tatsächlich hinnavigieren darfst: Ist das zum Panel gehörende [Modul ausgeblendet](module-visibility.md), erscheint das zugehörige Widget ohnehin nicht auf deinem Dashboard. Auf dem Smartphone ist das gesamte Panel (bzw. bei den Widgets mit Einzeleinträgen jede einzelne Zeile oder Kachel) dein Tippziel (mindestens 48×48 Pixel groß); am Desktop erreichst du jedes navigierbare Ziel auch per Tastatur (Tab-Taste) und öffnest es mit Enter.

### Direkt zu einzelnen Einträgen springen

Einige Widgets gehen noch einen Schritt weiter als die reine Panel-Navigation: Sie zeigen einzelne Einträge an und verlinken jeden davon direkt auf seine eigene Detailseite.

- **Pflanzen-Kacheln** (Kachelraster): Hier verlinkt nicht die ganze Kachel auf ein einziges Ziel — Name, Art, Standort und Phasen-Chip sind jeweils ihr eigener Link zur passenden Detailseite. Details dazu findest du weiter unten unter „Pflanzen-Kacheln".
- **Nächste Termine**: Tippe oder klicke auf eine einzelne Zeile, um direkt zur Aufgabe zu gelangen.
- **Tankstatus**: Jede Zeile führt zu ihrem Tank, siehe [Schnellübersicht der Tanks](#tank-uebersicht).
- **Aufgaben heute**, **Pflege-Erinnerungen** und **Pflanzen-Übersicht**: Hier führt der Name zur Aufgabe oder zur Pflanze. Aufgaben und Pflege erledigst du auch gleich im Widget, siehe [Pflege und Aufgaben direkt erledigen](#pflege-widgets).

Bei diesen Widgets öffnet ein Klick auf die freie Fläche des Panels keine Liste mehr — stattdessen führt dich ein eigenes Pfeil-Symbol oben im Widget-Kopf ("Liste öffnen") weiterhin zur zugehörigen Übersichtsseite, während jede Zeile bzw. Kachel dich direkt zum einzelnen Eintrag bringt.

---

## Übersicht der Dashboard-Bereiche

### Pflege und Aufgaben direkt erledigen {#pflege-widgets}

Drei Widgets zeigen dir, was gerade ansteht, und lassen sich einzeln einstellen: <!-- REQ-009 §1.8 -->

- **Aufgaben heute** listet Aufgaben, die heute fällig oder überfällig sind, mit Pflanze oder Standort. **„Erledigt"** hakt eine Aufgabe ab. Gießen nach einem Nährstoffplan steht dort mit dem Namen des Pflanzdurchlaufs, bei jedem Standort seiner Pflanzen.
- **Pflege-Erinnerungen** zeigt Gießen, Düngen und Umtopfen mit Foto und Fälligkeit. **„Erledigt"** trägt die Pflege ein, **„Später"** verschiebt sie um einen Tag.
- **Pflanzen-Übersicht** zählt deine Pflanzen je Phase oder je Standort und nennt die Pflanzen, bei denen eine Aufgabe oder Pflege überfällig ist.

Überfälliges ist farbig und mit einem Symbol markiert. Pflege steht nur bei den Pflege-Erinnerungen, nie noch einmal bei den Aufgaben. Was fällig ist, entscheidet dieselbe Berechnung wie in der Aufgabenliste und auf der Pflanzenseite.

!!! note "Wegen Regen verschobenes Gießen"
    Hat Kamerplanter ein Gießen [wegen Regen verschoben](care-reminders.md#giess-erinnerung-nach-regen), steht es bis zum neuen Termin nicht im Widget. Den Grund und **Zurückholen** findest du in der Aufgabenliste.

Hat jemand anderes eine Pflege schon erledigt, sagt dir das Widget das und lädt die Liste neu. Doppelt eingetragen wird nichts. Mit reinen Leserechten (Rolle Beobachter) siehst du dieselben Angaben, aber keine Knöpfe.

Wie du ein Widget auf einen Standort, eine Pflegeart oder einen Zeitraum einstellst, steht unter [Widgets einstellen](dashboard-personalization.md#widgets-einstellen).

### Pflanzen-Kacheln

Das Widget **Pflanzen-Kacheln** zeigt jede deiner aktiven Pflanzen als eigene Karte.

Der Kartentitel ist der sprechende Name der Pflanze: Hast du ihr einen eigenen Namen gegeben, zeigt die Karte diesen; ansonsten erscheint der umgangssprachliche Name der Art, ergänzt um die Sorte, falls hinterlegt. Die interne Instanznummer (z. B. „Nr. 7432") wird zusätzlich klein als Referenz angezeigt — nie mehr als alleiniger Titel.

Neben Name, Art und aktueller Wachstumsphase zeigt jede Karte auch den **Standort** — in beiden Kartenformaten, kompakt wie detailliert, und sofern vorhanden den nächsten fälligen Termin. Pflanzen mit einer offenen Aufgabe oder Pflegeerinnerung sind zusätzlich klar markiert: ein farbiger Rahmen, ein Hinweis-Symbol und der Text-Badge „Offene Aufgabe" zeigen dir das auch dann, wenn du Farben nicht unterscheiden kannst. <!-- REQ-009 -->

Über die Filterleiste oberhalb der Karten schränkst du die Übersicht ein — nach **Phase**, **Standort** oder danach, ob eine **offene Aufgabe** vorliegt. Mehrere Filter lassen sich kombinieren; leere Ergebnisse zeigen dir einen entsprechenden Hinweis.

Mit dem Umschalter daneben wählst du das Kartenformat:

- **Detailliert** — größere Karten mit Art, Sorte, Standort und nächstem Termin zusätzlich zu Name und Phase
- **Kompakt** — mehr, schmalere Karten mit Name, Art, Standort, Phase und Aufgaben-Hinweis

Deine Wahl wird in deinem Browser gespeichert und bleibt auch nach einem Neuladen erhalten.

Jede Information auf der Karte ist ihr eigener Link zur passenden Detailseite — die Karte selbst ist kein einzelner, kartenweiter Link mehr:

- **Name** → Detailseite der Pflanze
- **Art** → Detailseite der Art in den [Stammdaten](plant-management.md)
- **Standort** → Detailseite des [Standorts](locations-substrates.md)
- **Phasen-Chip** → Detailseite der zugehörigen [Phasendefinition](growth-phases.md), sofern sich die aktuelle Phase eindeutig zuordnen lässt; ist das nicht möglich, zeigt die Karte den Phasen-Chip ohne Link

Das Fälligkeitsdatum in der detaillierten Ansicht ist reine Information und nicht verlinkt.

### Anstehende Aufgaben

Der Aufgaben-Block zeigt die nächsten fälligen Aufgaben, sortiert nach Dringlichkeit:

- Überfällige Aufgaben erscheinen rot markiert oben in der Liste
- Heute fällige Aufgaben erscheinen orange
- Aufgaben der nächsten 7 Tage erscheinen in der Standardfarbe

Klicke auf eine Aufgabe, um sie zu öffnen oder direkt als erledigt zu markieren.

!!! tip "Schnell abhaken direkt im Dashboard"
    Für einfache Aufgaben wie "Gießen bestätigt" kannst du direkt im Dashboard-Widget auf das Häkchen-Symbol klicken, ohne die Aufgabe zu öffnen.

### Warnungen und Hinweise

Der Warnungs-Block zeigt aktive Meldungen, die Aufmerksamkeit benötigen:

- **Rot (kritisch)**: Ernte blockiert durch Karenzzeit, Sensor ausgefallen, Tank leer
- **Orange (Warnung)**: Überfällige Aufgaben, EC außerhalb Zielbereich, Sonde-Kalibrierung fällig
- **Blau (Info)**: Empfehlungen, Hinweise auf bevorstehende Phasenübergänge

Klicke auf eine Warnung, um direkt zum betroffenen Bereich zu gelangen.

### Schnellübersicht der Tanks {#tank-uebersicht}

Das Widget **Tankstatus** zeigt dir jeden Tank deines Gartens auf einen Blick:

- **Füllstand** in Prozent mit dem Zeitpunkt der Messung. Hast du Liter erfasst, stehen sie mit ihrem eigenen Zeitpunkt daneben. Ohne Messung steht dort „Kein Messwert“.
- **„Niedrig“**, wenn der letzte Füllstand in Prozent unter der Schwelle des Tanks liegt (üblicherweise 20 %).
- **Nächste Wartung** mit Art und Termin. Überfälliges ist hervorgehoben; was du noch nie erledigt hast, heißt „noch nie ausgeführt“.

Tanks, um die du dich kümmern solltest, stehen oben. Bei vielen Tanks stellst du das Widget auf [**Nur auffällige Tanks zeigen**](dashboard-personalization.md#widgets-einstellen): Dann siehst du nur noch niedrige Tanks und solche mit überfälliger oder noch nie ausgeführter Wartung. Mehr als 10 Tanks zeigt das Widget nicht; der Rest steht auf der Tank-Seite. Smart Home brauchst du dafür nicht, von Hand erfasste Füllstände genügen. pH- und EC-Werte findest du beim [Tank](tanks.md) selbst.

### Wettervorhersage und Frost-Frühwarnung {#wettervorhersage-und-frost-fruehwarnung}

Hast du für einen deiner Freiland- oder Gewächshaus-Standorte eine [Wetterquelle eingerichtet](weather-sources.md), zeigt dir das Widget **Wettervorhersage** dessen Tagesvorhersage: Minimal- und Maximaltemperatur je Tag, jeweils mit der [Herkunfts-Kennzeichnung](weather-sources.md#herkunft-der-wetterdaten-erkennen) der zugrundeliegenden Quelle (z. B. Open-Meteo, DWD oder deine Home-Assistant-Wetterstation). Betreust du mehrere Standorte, zeigt das Widget den ersten Standort mit hinterlegten GPS-Koordinaten und einer eingerichteten Quelle; der Standortname wird dabei mit angezeigt.

Wird für diesen Standort innerhalb des Vorhersage-Zeitraums eine Frostnacht erwartet, erscheint zusätzlich eine deutlich hervorgehobene **Frost-Frühwarnung** mit dem erwarteten Datum und der voraussichtlichen Minimaltemperatur — schon bevor die Temperatur tatsächlich fällt. Über dieselbe Frostnacht informiert dich Kamerplanter zusätzlich aktiv per [Benachrichtigung](notifications.md#frost-fruehwarnung).

!!! tip "Frühwarnung statt Reaktion"
    Diese Frühwarnung ergänzt das bestehende, reaktive Frost-Signal, das auf einer aktuell gemessenen Temperatur beruht (z. B. über einen Sensor oder Home Assistant) — sie schützt dich zusätzlich davor, eine kommende Frostnacht erst zu bemerken, wenn es bereits zu spät für Schutzmaßnahmen ist.

Ohne eingerichtete Wetterquelle, ohne hinterlegte GPS-Koordinaten für den Standort oder solange dein Betreiber die Wettervorhersage-Funktion nicht aktiviert hat, zeigt das Widget stattdessen einen Hinweis mit einem Link zur Standort-Einrichtung.

---

## Pflegeerinnerungen-Dashboard

Neben dem Hauptdashboard gibt es eine spezielle **Pflege-Ansicht**, die deine Pflanzen nach Dringlichkeit der nächsten Pflegeaktion gruppiert:

- **Sofort**: Pflanzen, deren Pflegeintervall heute abläuft oder überschritten wurde
- **Heute**: Pflanzen, die heute Aufmerksamkeit benötigen
- **Diese Woche**: Pflanzen mit Pflegebedarf in den nächsten 7 Tagen
- **Kein Bedarf**: Pflanzen ohne geplante Pflegeaktion in nächster Zeit

Diese Ansicht ist besonders nützlich für Menschen mit vielen Zimmerpflanzen, die schnell sehen möchten, welche Pflanze heute Wasser oder Dünger braucht.

---

## Dashboard-Anpassung nach Erfahrungsstufe

Das Dashboard passt sich deiner Erfahrungsstufe an (einstellbar unter **Einstellungen → Anzeige & Verhalten → Erfahrungsstufe**):

**Einsteiger:**
- Vereinfachte Ansicht mit Fokus auf Pflegeaufgaben
- Keine technischen Kennzahlen (EC, VPD)
- Freundliche Formulierungen ("Deine Tomaten brauchen Wasser")

**Mittelstufe:**
- Alle Pflegeaufgaben plus Tankzustand
- EC und pH als Zahlen (ohne Tiefenanalyse)
- Ernte-Prognosen

**Experte:**
- Vollständige Kennzahlen-Ansicht
- Zusätzliche Panels: Tankstatus, Phasen-Zeitleiste
- Ertragstrends und Vergleiche

!!! tip "Alle Felder anzeigen"
    In jeder Erfahrungsstufe kannst du mit dem Toggle **"Alle Felder anzeigen"** (oben rechts im Dashboard) vorübergehend zur vollständigen Ansicht wechseln, ohne deine Erfahrungsstufe dauerhaft zu ändern.

---

## Häufige Fragen

??? question "Warum sehe ich keine Sensordaten im Dashboard?"
    Sensordaten erscheinen nur im Dashboard, wenn mindestens ein Sensor konfiguriert und aktiv ist. Falls du keine Smart-Home-Integration hast, nutze manuelle Messungen — diese erscheinen ebenfalls im Dashboard, sind aber mit einem "Manuell"-Label versehen.

??? question "Kann ich das Dashboard anpassen oder Widgets neu anordnen?"
    Ja. Du kannst mehrere Dashboards und Ansichten anlegen und im **Bearbeiten**-Modus direkt auf dem Dashboard Widgets hinzufügen, per Drag-and-Drop (oder tastaturbedienbar über Menüs) anordnen und in der Größe ändern. Auf dem Smartphone bearbeitest du die Widgets in den Einstellungen. Details dazu findest du unter [Dashboard personalisieren](dashboard-personalization.md).

??? question "Warum erscheinen manche Pflanzen nicht im Dashboard?"
    Das Dashboard zeigt nur **aktive** Pflanzen (nicht abgeschlossene, nicht entfernte). Pflanzen in einem abgeschlossenen Pflanzdurchlauf erscheinen nicht mehr. Falls eine aktive Pflanze nicht erscheint, prüfe, ob sie im richtigen Mandanten ist.

??? question "Warum lässt sich ein Panel nicht anklicken?"
    Entweder befindet sich dein Dashboard gerade im [Bearbeiten-Modus](dashboard-personalization.md) — dort sind alle Panels vorübergehend inaktiv, damit du sie ungestört verschieben oder in der Größe ändern kannst — oder das Panel gehört zu den zwei bewussten Ausnahmen ohne eigenes Sprungziel: **Schnellzugriff** und **Wettervorhersage**.

---

## Siehe auch

- [Dashboard personalisieren](dashboard-personalization.md) — Widgets auswählen, anordnen und konfigurieren
- [Module & Funktionen](module-visibility.md) — steuert, welche Panels (und damit Sprungziele) überhaupt sichtbar sind
- [Aufgaben](tasks.md)
- [Kalender](calendar.md)
- [Tankmanagement](tanks.md)
- [Sensorik](sensors.md)
- [Wetterquellen je Standort](weather-sources.md) — Quelle für das Widget „Wettervorhersage" einrichten
- [Benachrichtigungen](notifications.md#frost-fruehwarnung) — Frost-Frühwarnung als aktive Benachrichtigung
