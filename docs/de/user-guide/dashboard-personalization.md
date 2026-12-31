<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts, src/frontend/src/pages/DashboardPage.tsx, src/frontend/src/pages/auth/DashboardSettingsTab.tsx, src/frontend/src/i18n/locales/de/translation.json -->

# Dashboard personalisieren

Du stellst dir dein [Dashboard](dashboard.md) selbst zusammen: Lege für jeden Bereich, den du im Blick haben willst, ein eigenes Dashboard oder eine eigene Ansicht an, wähle Widgets aus einem Katalog, ordne sie per Drag-and-Drop an, ändere ihre Größe und konfiguriere einzelne Widgets — ganz nach deinem eigenen Bedarf. <!-- REQ-045 -->

---

## Voraussetzungen

- Du bist angemeldet (oder nutzt den [Light-Modus](light-mode.md) auf einem lokalen Gerät).
- Mindestens ein Widget muss für dich verfügbar sein — manche Widgets setzen ein eingeblendetes [Modul](module-visibility.md) voraus.

---

## Wo du was änderst

| Was | Am Computer und Tablet (ab 600 Pixel Breite) | Auf dem Smartphone (unter 600 Pixel) |
|-----|------|------|
| Dashboards und Ansichten verwalten | Auf dem Dashboard, Menüs **„Dashboard"** und **„Ansicht"** | Auf dem Dashboard, dieselben Menüs |
| Widgets hinzufügen, entfernen, konfigurieren, anordnen und in der Größe ändern | Auf dem Dashboard, im [Bearbeiten-Modus](#bearbeiten-modus) | In den Einstellungen, über das Zahnrad-Symbol **„Widgets verwalten"** |

Beim allerersten Besuch des Dashboards zeigt dir ein einmaliger Hinweis, dass du dein Dashboard anpassen kannst. Du kannst ihn über das Schließen-Symbol ausblenden — er erscheint danach nicht mehr.

---

## Mehrere Dashboards und Ansichten {#mehrere-dashboards}

Du kannst je Garten bis zu 10 Dashboards anlegen, zum Beispiel eins für das Wohnzimmer und eins für das Gewächshaus. Jedes Dashboard hat bis zu 10 Ansichten, die du als Tabs siehst, sobald es mehr als eine gibt.

### Wechseln und als Lesezeichen speichern

- Hast du mehrere Dashboards, wählst du oben auf der Seite das **Dashboard** aus.
- Die Ansichten eines Dashboards wechselst du über die **Tabs** darunter.
- Jede Ansicht hat eine eigene Adresse. Du kannst sie als Lesezeichen speichern, und der Zurück-Knopf deines Browsers führt zur vorigen Ansicht.

Öffnest du das Dashboard ohne eigene Adresse, etwa über die Seitenleiste, siehst du die erste Ansicht deines Standard-Dashboards.

!!! note "Die Adresse führt nirgendwohin?"
    Dashboards gehören zu einem Garten. Wurde ein Dashboard gelöscht, oder gehört dein Lesezeichen zu einem anderen Garten, siehst du die Seite „Nicht gefunden". Kamerplanter wechselt den Garten nicht von selbst: Wähle ihn oben aus und öffne das Lesezeichen noch einmal.

### Anlegen, umbenennen, sortieren, löschen

Neben der Auswahl stehen die Menüs **„Dashboard"** und **„Ansicht"**. Beide funktionieren auf jeder Bildschirmgröße und vollständig mit der Tastatur:

- **Neues Dashboard** / **Neue Ansicht** — vergib einen Namen und wähle, womit es beginnt: **Mit dem Standard** (eine Kopie der Widgets, die zu deiner Erfahrungsstufe passen) oder **Leer**. Ein neues Dashboard kann auch mit einer [Vorlage](#vorlagen) beginnen.
- **Umbenennen** und **Duplizieren**
- **Als Standard festlegen** (nur Dashboards) — dieses Dashboard öffnet sich dann zuerst.
- **Nach oben** / **Nach unten** (Dashboards) und **Nach links** / **Nach rechts** (Ansichten) — ändert die Reihenfolge in der Auswahl oder in den Tabs.
- **Zurücksetzen** — stellt nach einer Rückfrage den Standard deiner Erfahrungsstufe wieder her. Bei einem Dashboard mit mehreren Ansichten werden dabei die übrigen Ansichten gelöscht; die Rückfrage nennt dir, wie viele.
- **Löschen** — nach einer Rückfrage. Das letzte Dashboard und die letzte Ansicht lassen sich nur zurücksetzen. Löschst du dein Standard-Dashboard, wird das erste verbleibende zum Standard.

Ist die Grenze von 10 erreicht, steht der Grund direkt beim Menüeintrag. Solange du Widgets bearbeitest, sind beide Menüs gesperrt.

### Mit einer Vorlage beginnen {#vorlagen}

Für fünf typische Fälle musst du dir die Widgets nicht selbst zusammensuchen. Wähle beim Anlegen eines Dashboards unter **Vorlagen**:

| Vorlage | Was du siehst |
|---------|---------------|
| Zimmerpflanzen | Pflege der nächsten 7 Tage, Pflanzen-Kacheln, Pflanzen nach Standort, Aufgaben, Tipp des Tages |
| Balkon | Wetter, Gießen in den nächsten 3 Tagen, Winterschutz, Pflanzen-Kacheln, Aufgaben |
| Gemüsegarten | Aufgaben mit Überfälligem, Wetter, Pflanzen nach Phase, Pflanzen-Kacheln, Pflege der nächsten 7 Tage, Winterschutz |
| Gewächshaus | Pflanzen nach Phase, Pflanzen-Kacheln, Pflege der nächsten 3 Tage, Aufgaben, Wetter, Winterschutz |
| Hydrokultur | [Tankstatus](dashboard.md#tank-uebersicht), Aufgaben, Düngen in den nächsten 7 Tagen, Pflanzen nach Phase, Pflanzen-Kacheln |

Das Dashboard gehört danach ganz dir: Du kannst es umbenennen, umbauen und löschen. Seine Widgets siehst du unabhängig von deiner Erfahrungsstufe.

Kann ein Widget gerade nicht angezeigt werden, etwa weil du sein [Modul ausgeblendet](module-visibility.md) hast oder KI nicht eingeschaltet ist, lässt Kamerplanter es weg. Welche Widgets fehlen und warum, liest du im Dialog, bevor du das Dashboard anlegst. Möchtest du sie doch, sorge zuerst dafür, dass es sie gibt:

- **Modul ausgeblendet:** Blende es unter [Modul-Sichtbarkeit](module-visibility.md) wieder ein.
- **KI nicht eingeschaltet:** Das kannst du nicht selbst ändern. Wer sie einschaltet, steht unter [KI-Assistent](ai-assistant.md#so-ist-der-ki-assistent-aufgebaut-drei-stufen-freischaltung). Im Light-Modus gibt es diese Widgets nicht.

Solange Kamerplanter noch nicht weiß, welche Widgets es bei dir gibt, kannst du keine Vorlage wählen. Lässt sich das nicht laden, steht im Dialog ein Hinweis mit dem Knopf **„Erneut versuchen"**.

---

## Widgets auf dem Smartphone verwalten {#einstellungen}

Unter 600 Pixel Breite bearbeitest du die Widgets in den Einstellungen.

### Schritt 1: Abschnitt öffnen

Tippe auf dem Dashboard auf das Zahnrad-Symbol **„Widgets verwalten"**. Der Abschnitt bearbeitet die Ansicht, aus der du kommst, und nennt sie beim Namen. Öffnest du ihn über **Einstellungen → Anzeige & Verhalten → Dashboard**, bearbeitest du die Ansicht, die du auf diesem Gerät zuletzt geöffnet hast.

Ab 600 Pixel Breite steht an dieser Stelle nur der Link **„Dashboards bearbeiten"**, denn dort bearbeitest du alles direkt auf dem Dashboard.

### Schritt 2: Widget hinzufügen

Die verfügbaren Widgets sind nach Kategorien gruppiert (siehe [Widget-Katalog](#widget-katalog) unten). Tippe neben einem Widget auf **„Hinzufügen"**. Steht es schon in der Ansicht, liest du dort „Auf dem Dashboard". Dasselbe Widget ein zweites Mal hinzufügen kannst du nur auf einem breiteren Bildschirm.

Nicht verfügbare Widgets erscheinen ausgegraut mit einem Schloss-Symbol und einer Begründung, zum Beispiel „Modul ausgeblendet" oder „Im Light-Modus nicht verfügbar". Ein solches Widget lässt sich erst hinzufügen, sobald die Voraussetzung erfüllt ist (z.B. das zugehörige Modul wieder eingeblendet wird).

### Schritt 3: Entfernen, anordnen und Größe ändern

Im Bereich **„Anordnen & Größe"** siehst du die Widgets der Ansicht als Liste. Zu jedem stehen Buttons zur Verfügung:

- **Entfernen** — nimmt genau dieses Widget aus der Ansicht
- **Nach oben** / **Nach unten** — verschiebt das Widget in der Reihenfolge
- **Kleiner** / **Größer** — ändert die Größe innerhalb der für das Widget zulässigen Grenzen
- **Konfigurieren** (nur bei Widgets mit eigenen Einstellungen) — öffnet einen Konfigurationsdialog

!!! tip "Änderungen werden sofort gespeichert"
    Jede Änderung in den Einstellungen wird sofort übernommen — es gibt keinen separaten Speichern-Button für diesen Bereich.

### Schritt 4: Für Desktop, Tablet und Mobil getrennt anpassen

Über den Umschalter **„Desktop / Tablet / Mobil"** wählst du, für welche Bildschirmgröße du die Reihenfolge und Größe gerade bearbeitest. So kannst du zum Beispiel auf dem Smartphone eine andere Anordnung festlegen als auf dem großen Bildschirm.

Hast du für ein kleineres Gerät noch nichts angepasst, übernimmt Kamerplanter automatisch die Desktop-Anordnung (einspaltig gestapelt). Mit dem Button **„Für alle übernehmen"** kopierst du die aktuell gewählte Anordnung auf die übrigen Bildschirmgrößen.

---

## Widgets auf dem Dashboard bearbeiten (Bearbeiten-Modus) {#bearbeiten-modus}

### Schritt 1: Bearbeiten-Modus starten

Klicke auf der Dashboard-Seite oben rechts auf **„Bearbeiten"**. Bearbeitet wird die Ansicht, die du gerade siehst.

### Schritt 2: Widgets hinzufügen

1. Klicke auf **„Widget hinzufügen"**. Das Zahnrad-Symbol **„Widgets verwalten"** startet den Bearbeiten-Modus und öffnet den Katalog in einem Schritt.
2. Suche nach einem Widget oder blättere durch die Kategorien.
3. Klicke auf **„Hinzufügen"** — auch mehrfach, wenn du dasselbe Widget öfter brauchst. Gleiche Widgets sind durchnummeriert, damit du sie auseinanderhalten kannst.
4. Schließe den Katalog mit **„Fertig"**.

Bei nicht verfügbaren Widgets steht der Grund dabei. Eine Ansicht fasst bis zu 100 Widgets.

### Schritt 3: Widgets verschieben und in der Größe ändern

- Ziehe ein Widget per Maus oder Touch an eine neue Position.
- Ziehe am Rand eines Widgets, um seine Größe zu ändern.
- Über den Umschalter **Desktop / Tablet / Mobil** legst du fest, für welche Bildschirmgröße die Änderung gilt.

Jedes Widget hat außerdem ein **Menü-Symbol (⋮)** mit allen Aktionen: Nach oben/unten, Größer/Kleiner, Konfigurieren, Entfernen. Dieses Menü ist die vollständige Tastaturalternative zum Ziehen mit der Maus.

Die Schaltflächen und Links im Inneren eines Widgets sind im Bearbeiten-Modus abgeschaltet. Du kannst ein Widget also überall anfassen, auch auf einer seiner Schaltflächen, ohne versehentlich eine andere Seite zu öffnen.

!!! note "Auf dem Smartphone kein Bearbeiten-Modus"
    Auf kleinen Bildschirmen (unter 600 Pixel Breite) gibt es den Bearbeiten-Modus nicht – der Knopf **„Bearbeiten"** fehlt dort, und ein Hinweis verweist auf die Einstellungen. Wie du deine Widgets dort änderst, steht unter [Widgets auf dem Smartphone verwalten](#einstellungen).

    Wird das Fenster schmaler als 600 Pixel, während du gerade bearbeitest (zum Beispiel, weil du das Gerät drehst), gehen deine Änderungen nicht verloren: Das Dashboard zeigt sie als Vorschau, und du entscheidest mit **„Speichern"** oder **„Abbrechen"**. Machst du das Fenster wieder breiter, arbeitest du dort weiter, wo du warst.

### Schritt 4: Speichern oder verwerfen

Klicke auf **„Speichern"**, um deine Änderungen zu übernehmen, oder auf **„Abbrechen"**, um sie zu verwerfen und zum zuletzt gespeicherten Zustand zurückzukehren.

Der Bearbeiten-Modus endet erst, wenn deine Anordnung gespeichert ist. Klappt das Speichern nicht, zum Beispiel ohne Internetverbindung, siehst du eine Fehlermeldung und deine Änderungen bleiben erhalten: Versuch es noch einmal oder verwirf sie mit **„Abbrechen"**.

Hast du die Ansicht inzwischen auf einem anderen Gerät geändert, überschreibt Kamerplanter diese Änderung nicht einfach. Ein Hinweis sagt dir das, und du wählst: **„Trotzdem speichern"** ersetzt den anderen Stand durch deinen, **„Abbrechen"** behält den anderen. In den Einstellungen siehst du in diesem Fall den gespeicherten Stand und machst deine letzte Änderung noch einmal.

Wechselst du den Garten, während du bearbeitest, endet der Bearbeiten-Modus. Ungespeicherte Änderungen gehen dann verloren; ein Hinweis sagt es dir.

Wird die Ansicht auf einem anderen Gerät gelöscht, während du sie bearbeitest, kannst du sie nicht mehr speichern. Hast du sie über ihre eigene Adresse geöffnet, zum Beispiel per Tab oder Lesezeichen, bleibt dein Entwurf sichtbar, bis du **„Abbrechen"** wählst. Bearbeitest du die Ansicht, die sich ohne eigene Adresse öffnet, zeigt Kamerplanter stattdessen die nächste und sagt dir, dass deine Änderungen verloren sind.

Verlässt du die Ansicht, solange noch ungespeicherte Änderungen offen sind, fragt Kamerplanter vorher nach. So geht eine neue Anordnung nicht verloren, nur weil du versehentlich einen Menüpunkt antippst.

---

## Nicht verfügbare Widgets {#nicht-verfuegbare-widgets}

Ein Widget kann in deinem Dashboard stehen, ohne dass es gerade nutzbar ist: Du hast sein Modul ausgeblendet, es braucht [KI](ai-assistant.md#so-ist-der-ki-assistent-aufgebaut-drei-stufen-freischaltung) und die ist nicht eingeschaltet, oder deine Version von Kamerplanter kennt es nicht. Ein solches Widget geht nicht verloren.

- **Beim Ansehen** siehst du es nicht.
- **Im Bearbeiten-Modus** steht an seiner Stelle ein Platzhalter „Nicht verfügbar" mit dem Grund und dem Knopf **„Entfernen"**.
- **In den Einstellungen** steht der Grund beim Widget in der Liste „Anordnen & Größe", daneben das Symbol zum Entfernen. Auf dem Smartphone ist das der Weg zum Aufräumen.

Sobald das Widget wieder verfügbar ist, zum Beispiel weil du sein Modul einblendest oder KI eingeschaltet wurde, erscheint es an seinem alten Platz.

---

## Widget-Katalog

Kamerplanter bietet aktuell 15 Widgets in vier Kategorien an. Welche Widgets für dich sichtbar sind, hängt von deiner Erfahrungsstufe, den eingeblendeten [Modulen](module-visibility.md) und deinem Betriebsmodus ([Light- oder Full-Modus](light-mode.md)) ab.

Viele Widget-Panels sind zugleich Sprungziele: Außerhalb des Bearbeiten-Modus öffnet ein Klick auf das Panel direkt die passende Ansicht — siehe [Panels als Navigationsziele nutzen](dashboard.md#panels-als-navigationsziele-nutzen).

<!-- Quelle: src/frontend/src/config/dashboardWidgetCatalog.ts, src/frontend/src/i18n/locales/de/translation.json (dashboard.widgets.*), src/frontend/src/components/dashboard/widgets/WeatherForecastWidget.tsx -->

### Wesentliches

| Widget | Beschreibung |
|--------|-------------|
| Schnellzugriff | Direkte Kacheln zu häufig genutzten Bereichen. |
| Aufgaben heute | Heute fällige und überfällige Aufgaben, direkt abhakbar. |
| Pflege-Erinnerungen | Gießen, Düngen und Umtopfen der nächsten Tage, direkt zu bestätigen oder zu verschieben. |
| Pflanzen-Übersicht | Anzahl deiner Pflanzen je Phase oder Standort und die Pflanzen, die gerade etwas brauchen. |
| Einrichtungsfortschritt | Dein Fortschritt bei der Ersteinrichtung (erscheint nur, solange das Onboarding nicht abgeschlossen ist). |

!!! note "Aufgaben heute und Pflege-Erinnerungen überschneiden sich nicht"
    Beide Widgets zeigen dieselbe Sache nie doppelt: Pflege steht nur bei **Pflege-Erinnerungen**, alle übrigen fälligen und überfälligen Aufgaben stehen bei **Aufgaben heute**.

### Einblicke

| Widget | Beschreibung |
|--------|-------------|
| Tipp des Tages | Täglicher KI-Pflegetipp für deine Pflanzen. |
| Wettervorhersage | Tagesvorhersage (Minimal-/Maximaltemperatur, Herkunfts-Kennzeichnung) deines Freiland-/Gewächshaus-Standorts, inklusive [Frost-Frühwarnung](dashboard.md#wettervorhersage-und-frost-fruehwarnung), sobald du eine [Wetterquelle eingerichtet](weather-sources.md) hast. |
| Ernteprognose | Voraussichtliche Erntetermine (mit Zeitraum-Konfiguration). |
| Community-Aktivität | Aktivitäten aus deinen Gemeinschaftsgärten. |

### Anbau

| Widget | Beschreibung |
|--------|-------------|
| Winterschutz | Winterhärte-Ampel deiner Pflanzen, ergänzt um den [Saison-Zustand](season-automation.md) deiner Freiland-, Gewächshaus- und Balkon-Standorte (Live-Wetter, Klima-Schätzung oder Kalender) mit Frost-Countdown. |
| Pflanzenschutz-Warnungen | Aktuelle Schädlings- und Krankheitswarnungen. |
| Nächste Termine | Deine nächsten Kalendereinträge. |
| Phasen-Zeitleiste | Wachstumsphasen deiner Pflanzen im Zeitverlauf. |
| Pflanzen-Kacheln | Kachelübersicht all deiner Pflanzen. |

### Monitoring

| Widget | Beschreibung |
|--------|-------------|
| Tankstatus | [Füllstand und nächste Wartung](dashboard.md#tank-uebersicht) deiner Tanks. |

### Widgets einstellen {#widgets-einstellen}

Fünf Widgets haben eigene Einstellungen:

| Widget | Einstellungen |
|--------|---------------|
| Aufgaben heute | Standort, Anzahl der Aufgaben (1 bis 20, Vorgabe 5), überfällige Aufgaben zeigen |
| Pflege-Erinnerungen | Standort, Pflegeart (Gießen, Düngen, Umtopfen), Zeitraum (heute, nächste 3 oder 7 Tage, Vorgabe 3) |
| Pflanzen-Übersicht | Gruppieren nach Phase oder Standort |
| Tankstatus | Nur auffällige Tanks zeigen |
| Ernteprognose | Zeitraum in Tagen |

Wähle **Konfigurieren** im Menü des Widgets (auf dem Smartphone: das Zahnrad-Symbol neben dem Widget in den Einstellungen). Einen Wert außerhalb des erlaubten Bereichs nimmt der Dialog nicht an; ein geleertes Feld stellt die Vorgabe wieder her.

!!! example "Beispiel: Gewächshaus und Balkon nebeneinander"
    Füge **Pflege-Erinnerungen** zweimal hinzu und stelle bei jedem einen anderen Standort ein. Jedes Widget lädt nur die Pflanzen seines Standorts, Bereiche darin zählen mit.

Löschst du einen eingestellten Standort, zeigt das Widget einen Hinweis und du wählst einen anderen.

---

## Default-Auswahl je Erfahrungsstufe

Ohne eigene Anpassung zeigt dein Dashboard eine sinnvolle Grundauswahl, die von deiner [Erfahrungsstufe](onboarding.md) abhängt:

- **Einsteiger:** Schnellzugriff, Aufgaben heute, Pflege-Erinnerungen, Pflanzen-Übersicht, Pflanzen-Kacheln, Tipp des Tages, Winterschutz, Wettervorhersage, Einrichtungsfortschritt
- **Mittelstufe:** alle Einsteiger-Widgets, zusätzlich Pflanzenschutz-Warnungen, Ernteprognose, Nächste Termine, Community-Aktivität
- **Experte:** alle Mittelstufe-Widgets, zusätzlich Tankstatus, Phasen-Zeitleiste

### Auf Standard zurücksetzen

Über **„Zurücksetzen"** im Menü **„Ansicht"** verwirfst du nach einer Rückfrage deine eigene Anpassung dieser Ansicht und erhältst wieder die zu deiner Erfahrungsstufe passende Grundauswahl. Auf dem Smartphone findest du dafür auch **„Auf Standard zurücksetzen"** in den Einstellungen.

---

## Wenn das Dashboard leer ist

Entfernst du alle Widgets, zeigt dir das Dashboard keine leere Seite, sondern einen Hinweis mit zwei Optionen:

- **„Widgets auswählen"** — öffnet den Widget-Katalog, auf dem Smartphone die Einstellungen
- **„Standard wiederherstellen"** — stellt nach einer Rückfrage die Erfahrungsstufen-Grundauswahl wieder her

Sind die Widgets einer Ansicht nur gerade [nicht verfügbar](#nicht-verfuegbare-widgets), sagt dir das Dashboard das. Deine Widgets bleiben gespeichert.

---

## Persistenz und Mandanten

Deine Dashboards werden pro Nutzer und pro [Mandant](tenants.md) gespeichert. Wechselst du zwischen mehreren Gärten, hat jeder Garten seine eigenen, unabhängigen Dashboards. Das gilt in jeder Rolle: Auch als Beobachter stellst du dir dein Dashboard selbst zusammen.

Hattest du dein Dashboard schon angepasst, als es noch für alle Gärten gleich war, erscheint dieses Layout zunächst in jedem Garten. Ab deiner ersten Änderung in einem Garten geht es dort seinen eigenen Weg.

Verlässt du einen Garten, wird dein Dashboard dort gelöscht. In deiner [Datenauskunft](privacy.md) sind deine Dashboards enthalten, im Archiv eines Gartens nicht.

Im [Light-Modus](light-mode.md) — ohne Registrierung — werden deine Dashboards stattdessen im Browser-Speicher (localStorage) deines Geräts gesichert. Registrierst du dich später, übernimmt Kamerplanter deine lokalen Dashboards automatisch in deinen Account. Hast du dort schon eigene, kommen die lokalen dazu. Je Garten sind höchstens 10 Dashboards möglich; was nicht mehr passt, bleibt in diesem Browser gespeichert, und Kamerplanter sagt dir, wie viele es sind. Sobald wieder Platz ist, ziehen sie beim nächsten Start um. Fragt dich Kamerplanter nach dem Umstieg, ob du den bisherigen Garten übernimmst, warten die lokalen Dashboards auf deine Entscheidung und ziehen mit in diesen Garten um.

---

## Barrierefreiheit

- Alle Aktionen (Dashboards und Ansichten verwalten, Widgets hinzufügen, entfernen, anordnen, in der Größe ändern und konfigurieren) sind vollständig mit der Tastatur bedienbar — keine setzt Ziehen voraus.
- Änderungen an der Reihenfolge oder Größe werden für Screenreader angesagt (z.B. „Tankstatus nach oben verschoben").
- Die Reihenfolge, in der Screenreader und Tastaturnavigation die Widgets vorlesen bzw. anspringen, folgt immer der sichtbaren Anordnung auf dem Bildschirm — auf jeder Bildschirmgröße.
- Bevorzugst du reduzierte Bewegungseffekte (Systemeinstellung „Bewegung reduzieren"), verzichtet der Bearbeiten-Modus auf Animationen beim Verschieben.

---

## Häufige Fragen

??? question "Warum sehe ich ein Widget nicht, obwohl ich es aktiviert habe?"
    Prüfe, ob das zugehörige Modul in den [Modul-Einstellungen](module-visibility.md) eingeblendet ist. Ein Widget, dessen Modul ausgeblendet wurde, bleibt in deiner Auswahl gespeichert, wird aber nicht angezeigt, solange das Modul ausgeblendet ist — sobald du es wieder einblendest, erscheint das Widget automatisch wieder.

??? question "Verliere ich meine Anpassung, wenn ich meine Erfahrungsstufe ändere?"
    Nein. Sobald du dein Dashboard einmal selbst angepasst hast, bleibt deine Auswahl unabhängig von der Erfahrungsstufe erhalten. Nur ohne eigene Anpassung folgt das Dashboard automatisch der Grundauswahl deiner aktuellen Erfahrungsstufe.

??? question "Kann ich für jede Bildschirmgröße eine komplett andere Widget-Auswahl treffen?"
    Nicht innerhalb einer Ansicht: Dort ist die Auswahl für alle Bildschirmgrößen gleich, nur Anordnung und Größe legst du für Desktop, Tablet und Mobil getrennt fest. Lege dir aber gern eine eigene Ansicht für das Smartphone an und speichere sie dort als Lesezeichen.

??? question "Sieht ein anderer Nutzer im selben Garten mein Dashboard-Layout?"
    Nein. Dein Dashboard-Layout ist eine persönliche Einstellung pro Nutzer und Mandant. Andere Mitglieder in deinem Garten haben ihre eigene, unabhängige Anordnung.

---

## Siehe auch

- [Dashboard](dashboard.md) — Übersicht über die Dashboard-Bereiche
- [Module & Funktionen](module-visibility.md) — steuert, welche Widgets überhaupt wählbar sind
- [Onboarding-Wizard](onboarding.md) — Erfahrungsstufe einstellen
- [Light-Modus](light-mode.md) — Kamerplanter ohne Login betreiben
- [Mandanten & Gärten](tenants.md) — Mehrere Gärten verwalten
- [Wetterquellen je Standort](weather-sources.md) — Quelle für das Widget „Wettervorhersage" einrichten
