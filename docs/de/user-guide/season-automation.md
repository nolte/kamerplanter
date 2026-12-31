# Saison-Automatik: Wann kommt der Winter?

Für alle deine Freiland-, Gewächshaus- und Balkon-Standorte — sowie jeden anderen Standort mit mindestens einer manuell als frostexponiert eingestuften Location — erkennt Kamerplanter selbstständig, wann sich der Winter ankündigt, wann die Winterruhe beginnt und wann es Zeit ist, deine Pflanzen im Frühling wieder zurückzuholen. Du musst dafür nichts einstellen — das System nutzt automatisch die beste verfügbare Datenquelle für deinen Standort. <!-- REQ-047 -->

---

## Voraussetzungen

- Mindestens ein Standort vom Typ **Außenbereich** (Freiland), **Gewächshaus** oder **Balkon** — oder ein Standort eines anderen Typs, an dem mindestens eine Location manuell auf **„Außenbereich – frostexponiert"** eingestellt ist (siehe [Frostexposition einer Location festlegen](locations-substrates.md#frostexposition-einer-location-festlegen)). Für einen Standort ganz ohne frostexponierte Location — etwa ein reiner Innenbereich-Standort ohne Übersteuerung — gibt es keine Saison-Automatik; dort gilt weiterhin die einfache, hemisphären-basierte Winter-Gießanpassung aus den [Pflegeerinnerungen](care-reminders.md#saisonale-anpassung).
- Keine weitere Einrichtung nötig — die Auswertung läuft täglich automatisch im Hintergrund.

---

## Die vier Jahreszeiten-Stufen

Jeder Freiland-, Gewächshaus- oder Balkon-Standort durchläuft pro Winter genau einen Zyklus aus vier Zuständen:

<!-- diagram-source: user-described — the four-phase season state machine (REQ-047 §2.2), one cycle per winter -->
```mermaid
stateDiagram-v2
    [*] --> Wachstumsphase
    Wachstumsphase --> Vorwinter : Erste Kälte
    Vorwinter --> Winterruhe : Frost erreicht
    Winterruhe --> Fruehjahrsrueckholung : Kälteste Zeit vorbei
    Fruehjahrsrueckholung --> Wachstumsphase : Letzter Frost vorbei
```

| Zustand | Bedeutung |
|---------|-----------|
| **Wachstumsphase** | Alles läuft normal, keine Wintermaßnahmen nötig. |
| **Winter kündigt sich an** | Zeitfenster für Vorbereitungen: Schutz anbringen, Kübel einräumen, Knollen ausgraben. |
| **Winterruhe** | Deine Pflanzen ruhen geschützt — deutlich weniger gießen, kein Düngen. |
| **Frühjahrs-Rückholung** | Zeit zum Abhäufeln, Vorziehen und schrittweisen Abhärten, bevor es wieder ganz nach draußen geht. |

!!! tip "Kein Rückschritt mitten im Winter"
    Ein einzelner milder Tag im Januar holt eine Pflanze nicht aus der Winterruhe zurück — das System braucht mehrere aufeinanderfolgende milde Tage, bevor es in die nächste Stufe wechselt. So verhindert Kamerplanter, dass ein kurzer Wärmeeinbruch eine verfrühte Frühjahrsmaßnahme auslöst.

Du siehst den aktuellen Zustand jedes Standorts direkt im Dashboard-Widget **Winterschutz** (siehe [Dashboard personalisieren](dashboard-personalization.md)) sowie — für die einzelne Pflanze — im Abschnitt [Überwinterung](overwintering.md).

!!! note "Gemischter Standort: Nur die frostexponierte Location ist betroffen"
    Hast du für eine einzelne Location eines ansonsten als Innenbereich, Fensterbrett oder Growzelt angelegten Standorts die Frostexposition auf **„Außenbereich – frostexponiert"** übersteuert, durchläuft der gesamte Standort die vier Jahreszeiten-Stufen wie ein Freiland-Standort. Der Winterruhe-Pflegeplan (reduziertes Gießen, Erinnerungen) betrifft dabei aber ausschließlich die Pflanzen an dieser frostexponierten Location — Pflanzen an den übrigen, geschützten Locations desselben Standorts werden **nicht** in Winterruhe versetzt. Mehr zur Einstufung unter [Frostexposition einer Location festlegen](locations-substrates.md#frostexposition-einer-location-festlegen). <!-- REQ-047 -->

---

## Woher die Einschätzung kommt: die drei Datenquellen

Kamerplanter nutzt für jeden Standort automatisch die beste verfügbare Quelle. Diese Quelle wird dir als kleines Badge neben dem Saisonzustand angezeigt:

| Badge | Datenquelle | Wann aktiv |
|-------|-------------|-----------|
| **Live-Wetter** | Deine hinterlegte [Wetterquelle](weather-sources.md) (öffentlicher Dienst oder Home Assistant) liefert eine Frost-/Tiefsttemperatur-Vorhersage. Nur eine **Vorhersage** zählt: Ein Messwert aus einem einzeln zugeordneten Home-Assistant-Sensor speist diese Stufe nicht. | Sobald dein Standort eine funktionierende Wetterquelle mit Vorhersage hat (öffentlicher Dienst oder Home-Assistant-Wetter-Entität). |
| **Klima-Schätzung** | Die am Standort hinterlegten durchschnittlichen Frost-Termine (letzter Frost im Frühjahr, erster Frost im Herbst) — oder, falls diese fehlen, automatisch aus den [Klimanormalen](weather-sources.md#klima-am-standort) deines Standorts abgeleitete Termine. | Ohne Live-Wetterdaten, aber mit hinterlegten Frost-Terminen oder mit abgerufenen Klimanormalen für deinen Standort. |
| **Kalender** | Grober Richtwert nach Jahreszeit und Erdhalbkugel (Nord- oder Südhalbkugel deines Standorts). | Ohne Live-Wetterdaten und ohne hinterlegte Frost-Termine oder Klimanormalen. |
<!-- REQ-047 -->
<!-- REQ-041 -->

!!! info "Die Quelle steht nie still"
    Richtest du nachträglich eine Wetterquelle für einen Standort ein, der bisher nur die Kalender-Schätzung genutzt hat, wechselt Kamerplanter ab dem nächsten Tag automatisch auf die genauere Live-Stufe — ohne dass du etwas umstellen musst.

Bei **Live-Wetter** zeigt dir Kamerplanter zusätzlich einen Frost-Countdown („Erster Frost in 4 Tagen"), sobald eine konkrete Frostvorhersage vorliegt. Ohne Live-Daten siehst du stattdessen den typischen Termin aus den Klimadaten deines Standorts („Erster Frost typisch um 25. Oktober").

!!! note "Frost-Termine für deinen Standort"
    Die durchschnittlichen Frost-Termine (letzter Frost im Frühjahr, erster Frost im Herbst) sind Teil der Standort-Daten. Trägst du sie nicht selbst ein, leitet Kamerplanter sie automatisch aus den [Klimanormalen](weather-sources.md#klima-am-standort) deines Standorts ab, sofern GPS-Koordinaten hinterlegt sind — ganz ohne dein Zutun. Erst wenn auch das nicht möglich ist, greift die grobe Kalender-Schätzung nach Jahreszeit. Eigene Termine trägst du [am Standort](locations-substrates.md#frosttermine-eintragen) ein. Der Aussaatkalender rechnet bei fehlenden Angaben mit dem 15. Mai, siehe [Kalender](calendar.md). <!-- REQ-047 -->
    <!-- REQ-041 -->

---

## Was sich während der Winterruhe ändert

Sobald ein Standort in die Winterruhe wechselt, schaltet Kamerplanter für alle betroffenen Pflanzen automatisch einen eigenen Pflegeplan ein:

- **Gießen** folgt der Gießvorgabe aus dem [Überwinterungsplan](overwintering.md) der jeweiligen Pflanze — von „gar nicht" (trocken gelagerte Knollen) bis „normal" (Pflanzen im hellen, frostfreien Winterquartier). Lautet die Vorgabe „gar nicht", schließt Kamerplanter eine noch offene Gießaufgabe der Pflanze als **Übersprungen**, und ihre Benachrichtigung verschwindet aus deinen offenen Meldungen, statt den ganzen Winter als überfällig zu eskalieren. Als Gießen zählt das nicht. In der Phase Trockenlagerung gibt es unabhängig von der Vorgabe keine Gieß-Erinnerung (siehe [Erinnerungen in Ruhephasen](care-reminders.md#erinnerungen-in-ruhephasen)).
- **Düngen** pausiert vollständig.
- Zwei neue Kontroll-Erinnerungen erscheinen bei Bedarf zusammen mit deinen übrigen [Aufgaben](tasks.md) (Quelle „Pflege"):

| Erinnerung | Wann sie erscheint |
|------------|---------------------|
| Winterruhe-Kontrolle | Regelmäßig während der Winterruhe — erinnert dich, nach Fäulnis, Schimmel oder Austrocknung zu schauen. |
| Winterquartier-Klima prüfen | Nur wenn dein Winterquartier über einen Sensor oder Home Assistant Live-Temperaturwerte liefert: Kamerplanter vergleicht die gemessene Temperatur stündlich mit dem für die Pflanze hinterlegten Bereich (siehe [Überwinterung](overwintering.md#den-plan-anpassen)) und legt bei einer echten Über- oder Unterschreitung sofort eine Erinnerung mit der Priorität „Hoch" an — praktisch etwa bei einem Heizungsausfall oder einem überhitzten Winterquartier an einem sonnigen Tag. |

<!-- REQ-047 -->

Mehrjährige Pflanzen kommen im Frühjahr aus ihrer Ruhephase in die nächste Wachstumsphase ihres Ablaufs, zum Beispiel in den Austrieb oder in die Blüte. Damit erscheinen auch die Dünge-Erinnerungen wieder. Hast du die Ruhe in diesem Winter schon selbst beendet, bleibt die Pflanze in der Phase, die du gewählt hast.

Verlässt der Standort die Winterruhe wieder (Übergang in die Frühjahrs-Rückholung), schaltet Kamerplanter den Winterruhe-Pflegeplan automatisch ab und kehrt zum normalen saisonalen Gießrhythmus zurück. Hat eine Pflanze ohne Gießen geruht, legt Kamerplanter dabei sofort wieder eine Gießaufgabe an, sofern im Pflegeprofil **Gießaufgaben automatisch erstellen** aktiv ist — fällig nach dem normalen Intervall ab deinem letzten echten Gießen. Lag das vor dem Winter, ist die neue Aufgabe gleich fällig.

---

## Frühjahrs-Rückholung

Erreicht ein Standort die Stufe „Frühjahrs-Rückholung", erscheint für jede betroffene Pflanze — sobald der im [Überwinterungsplan](overwintering.md) hinterlegte Frühjahrsmonat erreicht ist — eine Erinnerung **„Winterschutz abnehmen"** zusammen mit deinen übrigen [Aufgaben](tasks.md) (Quelle „Pflege"). Welche konkrete Maßnahme für deine Pflanze ansteht, siehst du im Feld **Frühjahrsmaßnahme** ihres Überwinterungsplans:

- **Abdecken entfernen** — Winterschutz (Mulch, Vlies) abnehmen.
- **Vorziehen** — eingelagerte Knollen wieder zum Antreiben bringen.
- **Abhärten** — empfindliche Pflanzen langsam an Sonne, Wind und Kälte gewöhnen, bevor sie ganztägig draußen bleiben.
- **Nach draußen stellen / Auspflanzen** — die Pflanze endgültig an ihren Sommerplatz zurückbringen.
- **Rückschnitt** — abgestorbene oder erfrorene Triebe entfernen.

!!! example "Abhärten in drei Schritten"
    „Abhärten" bedeutet, eine überwinterte Pflanze nicht sofort wieder dauerhaft nach draußen zu stellen, sondern sie langsam zu gewöhnen:

    - Tag 1–3: 2–3 Stunden an einen halbschattigen, windgeschützten Platz.
    - Tag 4–6: Zeit im Freien täglich verlängern, langsam mehr Sonne zulassen.
    - Ab Tag 7: ganztags draußen — bei Spätfrostgefahr nachts noch hereinholen.

!!! note "Teilweise verfügbar: Spätfrost-Warnung"
    Eine automatische Warnung, die dich bei einer erneut vorhergesagten Spätfrostnacht davon abhält, empfindliche Pflanzen zu früh rauszustellen, ist als Funktion bereits angelegt, aber noch nicht über die Oberfläche erreichbar. Prüfe in der Übergangszeit vor dem endgültigen Rausstellen sicherheitshalber selbst die [Wettervorhersage](weather-sources.md#quelle-testen) deines Standorts.

---

## Häufige Fragen

??? question "Muss ich für jede Pflanze selbst einstellen, wann der Winter beginnt?"
    Nein. Die Saison-Automatik läuft pro Standort, wirkt sich aber nur auf die Pflanzen an frostexponierten Locations dieses Standorts aus — Pflanzen an geschützten Locations desselben Standorts bleiben unberührt (siehe [Frostexposition einer Location festlegen](locations-substrates.md#frostexposition-einer-location-festlegen)). Du musst nichts einrichten — Details zum pflanzenbezogenen Ergebnis findest du unter [Überwinterung](overwintering.md).

??? question "Ich habe eine Location meines Innenbereich-Standorts als frostexponiert markiert — bekommen die Pflanzen dort jetzt auch Winterschutz-Erinnerungen?"
    Ja. Sobald mindestens eine Location eines Standorts als „Außenbereich – frostexponiert" eingestuft ist, durchläuft der gesamte Standort die Jahreszeiten-Stufen — inklusive Winterruhe-Pflegeplan und Erinnerungen für die Pflanzen an dieser Location. Pflanzen an den übrigen, geschützten Locations desselben Standorts werden dabei weiterhin nicht in Winterruhe versetzt.

??? question "Was passiert, wenn meine Wetterquelle einmal ausfällt?"
    Kamerplanter fällt in diesem Fall automatisch auf die nächstbeste Quelle zurück — die hinterlegten Frost-Termine deines Standorts, oder notfalls die grobe Kalender-Schätzung. Die Saison-Automatik bleibt in jedem Fall funktionsfähig, auch ganz ohne Wetteranbindung.

??? question "Warum sehe ich für einen Standort die Kalender-Schätzung statt Live-Wetter?"
    Entweder hast du für diesen Standort noch keine [Wetterquelle](weather-sources.md) eingerichtet, oder es sind keine durchschnittlichen Frost-Termine hinterlegt. Auch wenn die einzige Wetterquelle des Standorts ein einzeln zugeordneter Home-Assistant-Sensor ist, nutzt Kamerplanter die Klima-Schätzung oder den Kalender: Ein solcher Sensor misst nur den aktuellen Wert und liefert keine Vorhersage. Richte einen öffentlichen Wetterdienst oder eine Home-Assistant-Wetter-Entität ein, um genauere, tagesaktuelle Einschätzungen zu bekommen. Die Begründung der Live-Stufe lautet „Nach vorhergesagter Tiefsttemperatur“.

??? question "Wirkt sich die Saison-Automatik auch auf winterharte Pflanzen aus?"
    Nein. Für Pflanzen, die an deinem Standort als winterhart gelten (grüne Ampel), erzeugt Kamerplanter bewusst keinen Überwinterungsplan und keine Winterschutz-Erinnerung — sie brauchen ja keinen Schutz. Details dazu unter [Überwinterung](overwintering.md).

---

## Siehe auch

- [Überwinterung](overwintering.md) — der automatisch erstellte Plan je Pflanze
- [Standorte und Substrate — Frostexposition einer Location festlegen](locations-substrates.md#frostexposition-einer-location-festlegen) — wie du die Frostexposition einzelner Locations übersteuerst
- [Pflegeerinnerungen](care-reminders.md) — Gieß- und Pflegepläne allgemein
- [Wetterquellen](weather-sources.md) — Live-Wetterdaten je Standort einrichten
- [Klimazonen & Winterhärte](../guides/climate-zones.md) — wie die Winterhärte-Ampel entsteht
- [Kalender](calendar.md) — Frost-Termine und Aussaatkalender
