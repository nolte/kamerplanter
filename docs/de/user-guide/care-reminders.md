# Pflegeerinnerungen

Kamerplanter erinnert dich automatisch daran, welche Pflanzen heute Wasser, Dünger oder andere Pflege brauchen — ohne dass du Cron-Ausdrücke oder Workflow-Templates kennen musst. Ein Fingertipp genügt zur Bestätigung. Das System lernt aus deinem Pflegeverhalten und passt Intervalle automatisch an.

---

## Voraussetzungen

- Mindestens eine Pflanze ist angelegt
- Der Pflanzinstanz wurde ein Care Profile (Pflegeprofil) zugewiesen (wird automatisch beim ersten Zugriff erstellt)

---

## Pflegeerinnerungen im Aufgaben-Bereich

Pflegeerinnerungen haben keinen eigenen Menüpunkt — sie erscheinen zusammen mit deinen sonstigen Aufgaben unter **Aufgaben** (`/aufgaben/queue`). Wähle im Filter **Quelle** die Option **Pflege**, um ausschließlich automatische Pflegeerinnerungen zu sehen.

Die Karten sind nach Dringlichkeit sortiert und farblich markiert:

| Farbe | Bedeutung |
|-------|-----------|
| Rot | Überfällig |
| Orange | Heute fällig |
| Gelb | Bald fällig (in den nächsten 1–2 Tagen) |

!!! note "Kein grüner Zustand"
    Kürzlich gepflegte Pflanzen erzeugen keine Karte — sie erscheinen erst wieder, sobald eine Erinnerung bald fällig, heute fällig oder überfällig ist. Es gibt also nur die drei oben genannten Dringlichkeitsstufen, keine eigene „alles in Ordnung"-Anzeige je Pflanze.

### Pflege bestätigen

Jede Pflegekarte bietet drei Aktionen:

1. **Bearbeiten** (Stift-Symbol) — öffnet das Pflegeprofil dieser Pflanze.
2. **Erledigt** (Häkchen-Symbol) — bestätigt die Pflege. Das System merkt sich den Zeitpunkt und berechnet den nächsten Termin.
3. **Später** (Schlummer-Symbol) — verschiebt die Erinnerung standardmäßig um einen Tag, ohne den Zeitpunkt der letzten Bestätigung zu verändern. Gezählt wird ab heute; ist die Pflege noch nicht fällig, ab ihrem Fälligkeitstag.

Hat die Pflege eine offene Aufgabe, wandert deren Fälligkeit mit **Später** mit, und eine Benachrichtigung dazu ebenso. Bis zum neuen Tag erinnert dich Kamerplanter nicht. Die Pflanzenseite zeigt den neuen Tag unter **Nächstes Gießen**; **Zuletzt gegossen** bleibt beim letzten echten Gießen. Tippst du am selben Tag noch einmal mit derselben Anzahl Tage auf **Später**, ändert sich nichts; für mehr Zeit wählst du mehr Tage. Gießt du trotzdem noch am selben Tag, zählt das für die verschobene Aufgabe: Sie ist erledigt, und die nächste folgt im normalen Abstand.

**Erledigt** und **Später** gibt es auch direkt auf dem Dashboard, im Widget [Pflege-Erinnerungen](dashboard.md#pflege-widgets).

!!! tip "Adaptives Lernen"
    Wenn du eine Pflanze konsequent 8 statt 7 Tage nach der letzten Bestätigung gießt, passt das System das Intervall nach 3 aufeinanderfolgenden Bestätigungen automatisch an. Der Lerneffekt ist auf ±1 Tag pro Schritt begrenzt und kann das Intervall maximal um ±30 % gegenüber dem Basisintervall verändern. Ein Gießintervall, das du selbst eingestellt hast, ändert das System nicht. Das gelernte Intervall gilt ab der nächsten Gieß-Aufgabe.

    Das gilt auf jedem Weg: **Erledigt** auf der Pflegekarte, das Häkchen in der Aufgabenliste und ein Eintrag im [Gießprotokoll](watering-log.md). Gezählt wird ab dem Tag, an dem du gegossen hast. Nicht gelernt wird aus einer nach Regen verschobenen Aufgabe, einer Blattspritzung oder einem zusätzlichen Gießen.

### Wenn sich das Gießintervall mit der Phase ändert {#giessintervall-mit-der-phase}

Wechselt die Pflanze in eine Phase mit einem anderen Gießintervall, bekommt die offene Gieß-Aufgabe sofort den passenden Termin, und ihre Benachrichtigung zieht mit. Kamerplanter legt dabei keine zusätzliche Aufgabe an. Wird das Intervall kürzer, ist die Aufgabe frühestens heute fällig. Wird es später wieder länger, rückt sie nach hinten, gezählt ab dem letzten Gießen. Dasselbe gilt, wenn die Pflanze in die Winterruhe geht oder sie verlässt.

Stehen bleiben Termine, die du selbst gesetzt oder mit **Später** verschoben hast, und Aufgaben, die nach Regen verschoben sind. Welches Intervall gilt, zeigt das Pflegeprofil: Dein eigener Wert geht der Phase vor, außer in Ruhephasen.

### Die nächste Gieß-Aufgabe entsteht sofort {#naechste-giess-aufgabe}

Schließt eine Bestätigung eine offene, fällige Gieß-Aufgabe, legt Kamerplanter die nächste Gieß-Aufgabe unmittelbar mit an. Das gilt für alle Wege, auf denen du eine Gießung bestätigen kannst:

- **Erledigt** auf der Pflegekarte in der Aufgaben-Übersicht
- **Abschließen** auf der Detailseite einer Gieß-Aufgabe bzw. das Häkchen in der Aufgabenliste
- ein neuer Eintrag im [Gießprotokoll](watering-log.md)

Voraussetzung ist, dass im Pflegeprofil der Schalter **Gießaufgaben automatisch erstellen** aktiv ist.

Aufgabe, Bestätigung, Folgeaufgabe und Benachrichtigung werden zusammen gespeichert. Bekommst du beim Abhaken eine Fehlermeldung, ist nichts davon gespeichert und die Aufgabe noch offen: Hake sie einfach noch einmal ab. Das gilt auch für **Erledigt** in einer Benachrichtigung.

!!! note "Geändertes Verhalten"
    Bis zu dieser Version endete die Kette an dieser Stelle: Die Folgeaufgabe wurde nicht angelegt, sondern erst beim nächtlichen Planungslauf nachgezogen. Für den Rest des Tages stand deshalb keine offene Gieß-Aufgabe mehr in der Warteschlange — am auffälligsten beim Abschließen direkt aus der Aufgaben-Warteschlange heraus. Die Pflegekarte selbst war davon nicht betroffen, sie richtet sich nach dem Zeitpunkt deiner letzten Bestätigung. <!-- REQ-022 -->

### Gieß-Erinnerung nach Regen {#giess-erinnerung-nach-regen}

Für Pflanzen in einem Pflanzdurchlauf an einem Freiland-, Gewächshaus- oder Balkon-Standort mit GPS-Koordinaten prüft Kamerplanter, ob der Boden überhaupt Wasser braucht (siehe [Gießprotokoll: Bodenwasser-Bilanz](watering-log.md#bodenwasser-bilanz)). Braucht er keins, wird die fällige Gieß-Erinnerung **verschoben**:

- **Wohin:** auf den ersten Tag, an dem der Boden wieder Wasser braucht. Kennt Kamerplanter die Speicherfähigkeit des Bodens nicht oder liegt dieser Tag weiter weg, ist es der nächste Tag; dann wird neu geprüft.
- **Was zählt:** Regen, den dein [Regenmesser](weather-sources.md) gemessen hat, und Gießen, das du bestätigt hast. **Vorhergesagter Regen verschiebt nichts.** Regen zählt nur dort, wo er den Boden erreicht, im Gewächshaus also nicht.
- **Was du siehst:** In der Aufgaben-Übersicht steht an der Erinnerung der Grund, zum Beispiel „Verschoben: 12 mm Regen bis 14.06.2026, Regenmesser“ oder „Verschoben: Boden noch ausreichend feucht“.
- **Zurückholen:** Willst du trotzdem gießen, wähle **Zurückholen**. Die Erinnerung ist dann wieder zum ursprünglichen Termin fällig, und Kamerplanter verschiebt sie an diesem Tag (UTC) nicht noch einmal. Auch ein Fälligkeitsdatum, das du selbst einträgst, bleibt an diesem Tag bestehen.

Das adaptive Lernen bleibt davon unberührt: Ein Abstand, der sich durch das Verschieben verlängert hat, ändert dein Gießintervall nicht.

!!! info "Regen nach der Morgen-Erinnerung"
    Kamerplanter prüft morgens vor dem Versand und nach jedem Wetterabruf. Regnet es erst nach dem Versand, hast du die Erinnerung des Tages schon bekommen; in der Aufgaben-Übersicht wird sie nach dem nächsten Abruf verschoben.

#### Gießaufgaben aus dem Gießplan {#giessaufgaben-aus-dem-giessplan}

Auch die Aufgaben aus dem Gießplan eines Pflanzdurchlaufs werden verschoben, aber nur, wenn sie **reine Wassergaben** sind. Vermerk und **Zurückholen** funktionieren genauso.

- **Dünger läuft wie geplant:** Trägt ein Kanal in irgendeiner Phase des Nährstoffplans eine Düngerdosis oder ein eigenes EC-Ziel, bleibt seine Aufgabe fällig. Das gilt auch für Blattdüngung und Aufstreuen.
- **CalMag zählt als Dünger:** Hat eine Phase ein EC-Ziel und ein Ziel für Calcium oder Magnesium, gibt Kamerplanter bei der Dosierung bei Bedarf CalMag zu, auch in einem Kanal ohne eigene Dünger. Dieser Kanal gilt deshalb nicht als reine Wassergabe.
- **Ziel ohne Rezept zählt als Dünger:** Hat eine Phase ein Nährstoffziel (NPK, EC oder eine Angabe in ppm), aber noch keinen Kanal mit einer Düngerdosis, bleiben die Aufgaben ihrer Kanäle fällig. Trägst du die Dünger in einem Kanal ein, gilt ein anderer Kanal mit klarem Wasser wieder als reine Wassergabe.
- **Mehrere Kanäle:** Kamerplanter entscheidet je Kanal. Der Kanal mit klarem Wasser wird verschoben, der mit Dünger nicht.
- **Kein Stapel:** Sind für den Kanal schon mehrere Gießaufgaben offen, wird die älteste verschoben. Die übrigen schließt Kamerplanter als **übersprungen**, damit am neuen Termin nur eine Aufgabe steht. Du kannst sie wieder öffnen.

### Eine Bestätigung schließt nur fällige Pflegeaufgaben

Eine Bestätigung schließt ausschließlich eine Pflegeaufgabe, die **heute oder früher** fällig ist. Eine bereits für einen späteren Tag eingeplante Folgeaufgabe bleibt stehen und wird erst an ihrem eigenen Termin fällig.

!!! example "Beispiel: zweimal am selben Tag gegossen"
    Du gießt deine Monstera morgens und bestätigst die fällige Erinnerung — Kamerplanter legt die nächste Gieß-Aufgabe für in sieben Tagen an. Gießt du abends nach und erfasst das ebenfalls, bleibt die Aufgabe für in sieben Tagen unangetastet. Bis zu dieser Version wurde sie in diesem Fall mitgeschlossen, wodurch der ganze Pflegezyklus auf einen einzigen Tag zusammenfiel. <!-- REQ-022 -->

---

## Pflegeprofile

Jede Pflanze hat ein **Care Profile** (Pflegeprofil) mit den Pflegeintervallen für diese spezifische Pflanze. Das Profil wird automatisch aus den Stammdaten der Art bzw. botanischen Familie generiert und kann danach angepasst werden.

### Pflegeprofil öffnen

1. Navigiere zu **Pflanzen** > gewünschte Pflanze
2. Klicke auf den Tab **Pflege**
3. Klicke auf **Pflegeprofil bearbeiten**

Im Bearbeiten-Dialog aktivierst oder deaktivierst du jeden Erinnerungstyp einzeln (Schalter) und passt sein Intervall über einen Schieberegler an; für Gießen wählst du zusätzlich die Gießmethode, für Düngen die Aktivmonate.

### Welches Gießintervall gilt {#giessintervall-vorrang}

Für das Gießintervall gibt es mehrere Quellen. Es gilt die erste, die einen Wert hat:

1. **Dein Wert:** das Intervall, das du im Pflegeprofil geändert hast
2. **Gelernt:** das Intervall, das sich aus deinen Bestätigungen ergeben hat
3. **Art oder Sorte:** der Wert aus den Stammdaten der Pflanze, zum Beispiel 17 Tage für eine Zamioculcas
4. **Phase:** der Wert der aktuellen Wachstumsphase
5. **Pflegestil:** der Wert aus der Tabelle unten

Bei Sukkulenten und Kakteen ohne Wert der Art gilt das längere Intervall aus Phase und Pflegestil. Dasselbe gilt für den Pflegestil „Benutzerdefiniert“.

In Ruhephasen gilt weiter das Intervall der Ruhephase, auch wenn du ein eigenes eingestellt hast. Gießt ein [Nährstoffplan](planting-runs.md) die Pflanze, gibt der Plan die Termine in Übersicht und Aufgaben vor. Die Gießvorschau im Kalender rechnet weiter mit dem Intervall. Im Winter kommt der [Winter-Faktor](#saisonale-anpassung) dazu.

Welches Intervall gilt und woher es kommt, steht auf der Pflanzenseite in der Übersicht und im Pflegeprofil unter dem Schieberegler.

**Eigenes Intervall:** Bewege den Schieberegler oder schalte **Eigenes Intervall verwenden** ein. Der Schalter hilft, wenn du genau den angezeigten Wert behalten willst. Schaltest du ihn aus, wählt Kamerplanter nach dem Speichern wieder selbst. Gießt gerade ein Nährstoffplan, steht das ebenfalls dort.

Mit **Auf Standard zurücksetzen** im Pflegeprofil verwirfst du deinen Wert und das gelernte Intervall. Wechselst du den Pflegestil, passt sich ein Intervall aus der Vorlage an, dein eigenes bleibt.

!!! note "Bei älteren Profilen"
    Bei manchen älteren Profilen lässt sich nicht mehr feststellen, ob du das Intervall selbst eingestellt hast. Kamerplanter nimmt dann den längeren Abstand, denn zu viel Wasser schadet mehr als zu wenig. Stimmt er nicht, ändere das Intervall im Pflegeprofil.

### Pflegestil-Presets

Das System kennt vordefinierte Pflegestile für typische Zimmerpflanzengruppen. Über das Feld **Pflegestil** im Bearbeiten-Dialog wählst du einen der folgenden zehn Presets — die Basiswerte gelten für den Sommer, im Winter wird das Gießintervall mit dem Winter-Faktor multipliziert:

<!-- Quelle: src/backend/app/domain/engines/care_reminder_engine.py (CARE_STYLE_PRESETS) -->

--8<-- "docs/_generated/care-style-presets-indoor.de.md"

!!! warning "Nicht alle Sukkulenten sind Kakteen"
    Kakteen (Cactaceae) und Sukkulenten wie Echeveria oder Haworthia gehören verschiedenen Familien an. Der Pflegestil `cactus` gilt nur für echte Kakteen. Echeveria und Haworthia nutzen `succulent`. Lithops und andere Mesembs (Aizoaceae) bekommen automatisch `cactus` — sie brauchen aber eine noch trockenere Führung mit einer längeren Ruhephase, also lohnt sich hier ein von Hand angepasstes Profil.

!!! info "Wasserqualität"
    Für Calatheen und Orchideen empfiehlt das System Regenwasser oder gefiltertes Wasser — diese Pflanzen reagieren empfindlich auf Kalk im Leitungswasser (braune Blattspitzen).

---

## Automatische Erinnerungstypen

Kamerplanter generiert Erinnerungen für die folgenden sechs Pflegeaufgaben:

<!-- Quelle: src/backend/app/domain/engines/care_reminder_engine.py (ReminderType, should_generate_reminder) -->

| Erinnerungstyp | Auslöser |
|----------------|---------|
| **Gießen** | [Intervall](#giessintervall-vorrang) seit letzter Bestätigung, saisonal angepasst |
| **Düngen** | Intervall + nur in Aktivmonaten des Pflegestils, nur wenn ein Nährstoffplan zugewiesen ist |
| **Umtopfen** | Monate seit letztem Umtopfen |
| **Schädlingskontrolle** | Festes Intervall (je nach Pflegestil, Standard 14 Tage) |
| **Standort-Check** | Optional aktiviert, saisonal auf bestimmte Monate eingrenzbar |
| **Luftfeuchte-Check** | Optional aktiviert, festes Intervall |

Automatisch erstellte Pflegeaufgaben starten mit der Priorität „Mittel"; ist eine Erinnerung bereits überfällig, wird die nachfolgend erstellte Aufgabe mit „Hoch" angelegt.

### Warum eine Erinnerung ausbleiben kann

Die häufigste Ursache für eine „fehlende" Erinnerung ist einer der folgenden Gründe:

- **Aktiver Gießplan**: Hat die Pflanze über einen Pflanzdurchlauf bereits einen aktiven automatischen Gießplan, unterdrückt Kamerplanter zusätzliche manuelle Gieß- und Düngeerinnerungen für diese Pflanze. Das gilt nur, solange der Plan heute auch gießt: Hat er für die aktuelle Phase keinen Eintrag, bekommst du wieder die Erinnerungen, die in dieser Phase vorgesehen sind. Dasselbe gilt für eine Pflanze in trockener Ruhe, denn die gießt kein Plan. Gießt der Plan später wieder, schließt Kamerplanter die offenen, automatisch erstellten Gieß- und Düngeaufgaben als **Übersprungen**; deine eigenen bleiben offen. Offen bleiben auch Aufgaben, die vor dem Update entstanden sind, das diese Regel eingeführt hat: Kamerplanter erkennt sie nicht als automatisch erstellt. Überspringe sie selbst.
- **Boden noch feucht genug**: Hat es geregnet oder hast du schon gegossen, verschiebt Kamerplanter die Gieß-Erinnerung — siehe [Gieß-Erinnerung nach Regen](#giess-erinnerung-nach-regen).
- **Nährstoffplan-Voraussetzung**: Düngeerinnerungen entstehen nur, wenn der Pflanze ein Nährstoffplan zugewiesen ist — unabhängig vom Pflegestil.
- **Ruhephase**: Manche Phasen schalten Erinnerungen stumm — siehe [Erinnerungen in Ruhephasen](#erinnerungen-in-ruhephasen).
- **Aktivmonate**: Liegt der aktuelle Monat außerhalb der Aktivmonate des Pflegestils (z.B. November–Februar bei den meisten Zimmerpflanzen), entsteht keine Düngeerinnerung.
- **Ein-/Aus-Schalter**: Jeder Erinnerungstyp lässt sich im Pflegeprofil einzeln deaktivieren.

### Erinnerungen in Ruhephasen {#erinnerungen-in-ruhephasen}

Welche Erinnerungen du bekommst, hängt von der aktuellen Phase der Pflanze ab. Das gilt für die fälligen Erinnerungen, für die automatisch erstellten Pflegeaufgaben und für die Gießvorschau im [Kalender](calendar.md).

| Phase | Was du bekommst |
|-------|-----------------|
| Trockenlagerung, Hüllblattwechsel (`dry_storage`, `winter_hull_change`) | Nur Kontrollen (zum Beispiel auf Schädlinge) und die Aufgaben der [Saison-Automatik](season-automation.md). Kein Gießen, Düngen oder Umtopfen. |
| Dormanz (`dormancy`) | Kontrollen, die Aufgaben der Saison-Automatik und das Gießen. Während der [Winterruhe des Standorts](season-automation.md#was-sich-wahrend-der-winterruhe-andert) gilt die Gießvorgabe aus dem Überwinterungsplan: „gar nicht" schaltet das Gießen stumm, sonst gilt der Abstand der Vorgabe. |
| Winterruhe, Ruhephase und andere Ruhezeiten (`winter_rest`, `rest_phase`, `summer_rest`, `cool_rest`, `rest_after_bloom`, `summer_dormancy`, `winter_dormancy`) | Alles außer Düngen. Fürs Gießen gilt die Gießvorgabe wie in der Dormanz: „gar nicht" schaltet es stumm. |
| Erhaltungsphase, Umtopf-Erholung (`maintenance`, `repotting_recovery`) | Alles außer Düngen. |
| Alle anderen Phasen, auch Seneszenz, Abhärtung und Eingewöhnung | Alles. |

- **Wechselt die Pflanze in eine solche Phase**, schließt Kamerplanter ihre offenen, automatisch erstellten und jetzt unpassenden Pflegeaufgaben bei der nächsten täglichen Planung als **Übersprungen**. Als Gießen oder Düngen zählt das nicht. Selbst angelegte Aufgaben, Aufgaben in Bearbeitung, wiederkehrende Aufgaben und solche, die du selbst wieder geöffnet hast, bleiben offen.
- **Verlässt sie die Phase**, erscheinen fällige Erinnerungen wieder. Die Aufgaben dazu legt die nächste tägliche Planung an.
- **Steht eine Pflanze schon länger in der Phase Dormanz** oder beginnt sie dort, wie viele neue mehrjährige Pflanzen, erinnert dich Kamerplanter ans Gießen und an Kontrollen. Ans Düngen, Umtopfen, Ausputzen und an die Kontrolle von Standort und Luftfeuchtigkeit erinnert es erst wieder, wenn sie die Phase wechselt. Wächst die Pflanze schon, stelle ihre Phase von Hand um.

!!! tip "Warum kein Dünger im Winter?"
    Bei reduziertem Licht im Winter sinkt die Photosynthese-Rate. Zimmerpflanzen können die Nährstoffe nicht verwerten — Dünger akkumuliert als Salz im Substrat und schädigt die Wurzeln.

---

## Saisonale Anpassung

Das System passt Gießintervalle automatisch an die Jahreszeit an:

- **Nordhalbkugel**: Winter = November–Februar
- **Südhalbkugel**: Winter = Mai–August

Auf welcher Halbkugel eine Pflanze steht, liest Kamerplanter aus den GPS-Koordinaten ihres Standorts. Hat der Standort keine Koordinaten, gilt die Nordhalbkugel. Hast du Standorte auf beiden Halbkugeln, wird jede Pflanze nach ihrem eigenen Standort behandelt.

Das effektive Gießintervall berechnet sich in den Wintermonaten als:

```
Effektives Intervall = Basis-Intervall × Winter-Faktor
```

!!! example "Beispiel: Monstera im Winter"
    - Basisintervall (Sommer): 7 Tage
    - Winter-Faktor (`tropical`): 1,5×
    - Effektives Intervall (Winter): 10–11 Tage

---

## Überwinterungsmanagement

Für Freiland-, Gewächshaus- und Balkon-Pflanzen erstellt Kamerplanter automatisch einen Überwinterungsplan, sobald sie einem solchen Standort zugeordnet werden — inklusive Winterhärte-Ampel, Schutzmaßnahme und einem eigenen Pflegeplan während der Winterruhe. Du musst dafür kein Profil anlegen. <!-- REQ-047 -->

- [Saison-Automatik](season-automation.md) erklärt, wie Kamerplanter erkennt, wann der Winter beginnt und endet.
- [Überwinterung](overwintering.md) zeigt dir den automatisch erstellten Plan je Pflanze und wie du ihn bei Bedarf anpasst.

---

## Freiland-Pflegestile

Ergänzend zu den zehn Zimmerpflanzen-Stilen kennt das Datenmodell elf Freiland-Presets:

<!-- Quelle: src/backend/app/domain/engines/care_reminder_engine.py (CARE_STYLE_PRESETS) -->

--8<-- "docs/_generated/care-style-presets-outdoor.de.md"

!!! info "Auch im Dialog auswählbar"
    Diese elf Freiland-Presets stehen seit der Erweiterung der Familienzuordnung auch im Auswahlfeld „Pflegestil" des Pflegeprofil-Dialogs zur Verfügung — vorher bot die Oberfläche nur die Zimmerpflanzen-Stile, obwohl das Backend längst Freiland-Stile vergab. Die automatische Familienzuordnung (siehe unten) nutzt sie jetzt für die Gemüse-, Obst- und Staudenfamilien des Katalogs.

---

## Familienbasierte Pflegezuordnung

Das System kennt die Pflegeanforderungen von 64 Pflanzenfamilien — das ist jede Familie, die der Pflanzenkatalog mitbringt — und ordnet neuen Pflanzen automatisch den passenden Care Style zu:

<!-- Quelle: src/backend/app/domain/engines/care_reminder_engine.py (FAMILY_CARE_MAP) -->

--8<-- "docs/_generated/family-care-map.de.md"

Für alle nicht gelisteten Familien greift der Fallback-Stil `tropical`, sofern keine artspezifische Gießanleitung (Watering-Guide) vorliegt.

!!! tip "Automatische Zuweisung"
    Wenn du eine neue Pflanzinstanz anlegst, weist das System automatisch den passenden Care Style basierend auf der botanischen Familie zu. Du kannst den Stil jederzeit manuell überschreiben.

---

## Häufige Fragen

??? question "Die Erinnerung erscheint zu spät — kann ich das anpassen?"
    Ja. Öffne das Pflegeprofil der Pflanze und verkürze das Intervall mit dem Schieberegler. Dein Wert gilt ab der nächsten Erinnerung in jeder Phase, die keine Ruhephase ist. Hast du kein Gießintervall eingestellt, erkennt das System nach ein paar Bestätigungen das Muster und passt es automatisch an.

??? question "Ich habe eine Pflanze vergessen zu gießen — wie setze ich den Zähler zurück?"
    Bestätige die Pflege manuell über **Erledigt** in der Aufgaben-Übersicht (Quelle „Pflege"). Das System setzt den Zeitpunkt auf „jetzt" zurück, egal wie lange die letzte Bestätigung zurückliegt.

??? question "Warum bekomme ich im Dezember keine Düngeerinnerung für meine Monstera?"
    Richtig so — Monstera (`tropical`) hat den Dünge-Aktiv-Zeitraum März–September. Im Dezember ist dieser Zeitraum abgelaufen, da Zimmerpflanzen im Winter bei geringem Licht keine Nährstoffe aufnehmen können.

??? question "Was ist der Unterschied zwischen „Später" und „Überspringen"?"
    „Später" (Snooze) verschiebt eine Pflegeerinnerung um einen Tag, ohne den Zeitpunkt deiner letzten Bestätigung zu verändern — die Erinnerung kommt am nächsten Tag wieder. Ein „Überspringen" wie bei regulären Aufgaben gibt es für Pflegeerinnerungen aktuell nicht; nutze dafür „Später" oder bestätige die Pflege regulär.

---

## Siehe auch

- [Meiner Pflanze geht es schlecht — Symptom-Diagnose](plant-health-troubleshooting.md)
- [Aufgaben](tasks.md)
- [Pflanzdurchläufe](planting-runs.md)
- [Wachstumsphasen](growth-phases.md)
- [Kalender](calendar.md)
- [Gießprotokoll](watering-log.md) — Vorgeschlagene Gießmenge, inklusive ET₀-basiertem Bewässerungsbedarf
- [Wetterquellen je Standort](weather-sources.md)
