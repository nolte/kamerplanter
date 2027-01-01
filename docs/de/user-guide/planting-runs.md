# Pflanzdurchläufe

Ein Pflanzdurchlauf (Planting Run) gruppiert zusammengehörige Pflanzen für ein gemeinsames Lifecycle-Tracking. Statt 20 Tomaten einzeln zu verwalten, legst du einen Durchlauf an — und kannst dann Phasenübergänge und Gießereignisse auf die ganze Gruppe anwenden.

---

## Voraussetzungen

- Mindestens eine Site mit einer Location
- Stammdaten: Pflanzenart (Spezies) muss angelegt sein
- Optional: Nährstoffplan für die Gruppe

---

## Was ist ein Pflanzdurchlauf? {#was-ist-ein-pflanzdurchlauf}

Ein Pflanzdurchlauf ist ein leichtgewichtiger Gruppencontainer. Er selbst hat keinen eigenen Lebenszyklus — er gruppiert nur Pflanzen. Jede Pflanze im Durchlauf behält ihre volle Eigenständigkeit:

- Einzelne Pflanzen können individuell bearbeitet werden (z.B. Notizen)
- Eine Pflanze kann jederzeit aus dem Durchlauf herausgelöst werden
- Solange eine Pflanze zum Durchlauf gehört, wird ihr Phasenwechsel nur **gemeinsam mit der ganzen Gruppe** ausgelöst (Batch-Phasenübergang) — ein Wechsel nur für diese eine Pflanze ist gesperrt, bis sie aus dem Durchlauf gelöst wurde (Ausnahme: vorzeitiges Schossen)

**Zwei Typen von Pflanzdurchläufen:**

| Typ | Beschreibung | Beispiel |
|-----|-------------|---------|
| **Monokultur** | Alle Pflanzen sind eine Art und eine Sorte | 20 Tomaten "San Marzano" |
| **Klon** | Stecklinge einer Mutterpflanze | 10 Cannabis-Klone von Mutter "WW-01" |

!!! note "Mischkultur wird nicht als eigener Durchlauf-Typ abgebildet"
    Ein Pflanzdurchlauf kennt keinen eigenen Mischkultur-Typ und keine Rollen (Primär-/Begleit-/Fangpflanze). Technisch kannst du einem Durchlauf über mehrere Einträge zwar auch unterschiedliche Arten zuordnen (z.B. für eng verzahnte Kulturen am selben Standort) — beim Batch-Phasenübergang berücksichtigt Kamerplanter dann aber nur die häufigste ("dominante") Phase und überführt lediglich die dazu passenden Pflanzen. Für echte Mischkultur-Beete (z.B. Tomaten + Basilikum + Tagetes) ist deshalb das empfohlene Muster: **mehrere separate Durchläufe je Art am selben Standort**, kombiniert mit der Kompatibilitätsprüfung auf Stammdaten-/Standortebene. Details dazu im Guide [Mischkultur & Fruchtfolge](../guides/companion-planting.md).

---

## Einen neuen Pflanzdurchlauf anlegen

### Schritt 1: Zu Durchläufen navigieren

Klicke in der Navigation im Bereich **Durchläufe** auf **Pflanzdurchläufe**. Die Übersicht zeigt alle aktiven und vergangenen Pflanzdurchläufe.

### Schritt 2: Neuen Durchlauf erstellen

Klicke auf **Durchlauf erstellen**. Ein Dialog öffnet sich.

### Schritt 3: Grunddaten eingeben

| Feld | Beschreibung | Beispiel |
|------|-------------|---------|
| Name | Eindeutiger Name für den Durchlauf | "Tomaten Hochbeet A 2026" |
| Geplanter Start | Wann soll gepflanzt werden? | 15.04.2026 |
| Typ (ab Fortgeschritten) | Monokultur oder Klon | Monokultur |
| Standort (ab Fortgeschritten) | Welche Site/Anlage? | "Mein Garten" |
| Bereich (ab Fortgeschritten) | Konkreter Standort-Bereich (Location) | "Hochbeet A" |
| Notizen (ab Fortgeschritten) | Besondere Ziele oder Beobachtungen | "Versuch ohne Folienabdeckung" |
| Substratcharge (Experte) | Schlüssel der zugeordneten Substratcharge (siehe [Standorte & Substrate](locations-substrates.md#substratchargen-wiederverwendung-zuweisung)) | "ERDE-2026-03" |
| Quellpflanze (Experte, nur bei Typ „Klon") | Schlüssel der Mutterpflanze, von der die Klone stammen | — |

!!! note "Erfahrungsstufen"
    Wie in vielen Formularen blendet Kamerplanter Felder je nach deiner Erfahrungsstufe ein oder aus. Über **Alle Felder anzeigen** siehst du auch als Einsteiger alle Felder auf einmal.

### Schritt 4: Pflanzen-Einträge festlegen — neu anlegen oder bestehende aufnehmen

Für einen neuen Durchlauf hast du zwei Möglichkeiten: neue Pflanzen-Einträge anlegen (Standard) oder bereits bestehende, eigenständige Pflanzen in den Durchlauf aufnehmen. Beides schließt sich gegenseitig aus und wird über den Schalter **Bestehende Pflanzen aufnehmen** umgeschaltet.

#### Neue Pflanzen-Einträge anlegen

Klicke auf **Eintrag hinzufügen** und fülle pro Eintrag aus:

| Feld | Beschreibung |
|------|-------------|
| Pflanzenart (Spezies) | Aus den Stammdaten, Pflicht |
| Sorte (Cultivar) | Optional, abhängig von der gewählten Art |
| Menge | Wie viele Pflanzen dieser Art/Sorte im Durchlauf entstehen sollen |
| ID-Prefix | 2–5 Großbuchstaben, aus denen die Pflanzen-ID gebildet wird (z.B. "TOM" für Tomate). Kamerplanter schlägt das Präfix automatisch aus der Gattung bzw. dem Sortennamen vor — du kannst es überschreiben |

Du kannst mehrere Einträge hinzufügen, wenn ein Durchlauf verschiedene Sorten derselben Art oder — bei entsprechender Planung — mehrere Arten in einem Schritt anlegen soll (siehe Hinweis zur Mischkultur oben).

!!! info "Für technische Nutzer"
    Das Datenmodell kennt pro Eintrag zusätzlich einen Reihenabstand in cm (`spacing_cm`) und eine Notiz. Beide werden in der Detailtabelle des Durchlaufs angezeigt, sobald sie gesetzt sind — die Erstellungsmaske bietet dafür aber noch keine Eingabefelder. Diese Einstellung ist derzeit nur über die API verfügbar.

#### Bestehende Pflanzen aufnehmen

Aktiviere den Schalter **Bestehende Pflanzen aufnehmen**, um statt neuer Einträge bereits vorhandene, noch keinem Durchlauf zugeordnete Pflanzen in den neuen Durchlauf zu übernehmen:

1. Aktiviere den Schalter. Die Eingabefelder für neue Einträge verschwinden, stattdessen erscheint eine durchsuchbare Liste aller eigenständigen Pflanzen.
2. Suche nach ID, Namen oder aktueller Phase und wähle die gewünschten Pflanzen aus (oder nutze **Alle auswählen**).
3. Beim Speichern werden die ausgewählten Pflanzen dem neu erstellten Durchlauf zugeordnet, ohne dass neue Pflanzen-Datensätze entstehen. Der Durchlauf wechselt dabei direkt in den Status "Aktiv".

Das ist nützlich, wenn du zunächst einzelne Pflanzen angelegt hast und sie im Nachhinein zu einer Gruppe zusammenfassen möchtest.

!!! tip "Pflanzen auch nachträglich aufnehmen"
    Die Aufnahme ist nicht auf den Anlage-Zeitpunkt beschränkt: Solange ein Durchlauf im Status "Geplant" oder "Aktiv" ist, kannst du auf seiner Detailseite jederzeit oben auf **Pflanzen aufnehmen** klicken, um weitere bestehende Pflanzen (derselben Art wie die bisherigen Einträge) zu übernehmen.

### Schritt 5: Durchlauf speichern

Klicke auf **Erstellen**.

- **Neuanlage-Modus:** Der Durchlauf wird mit den eingegebenen Einträgen im Status **"Geplant"** angelegt. Die einzelnen Pflanzen-Datensätze existieren noch nicht — dafür ist ein separater Schritt nötig (siehe unten).
- **Aufnahme-Modus:** Die ausgewählten Bestandspflanzen werden sofort übernommen, der Durchlauf ist danach bereits **"Aktiv"**.

### Schritt 6: Pflanzen aus den Einträgen erstellen (nur Neuanlage-Modus)

Solange ein Durchlauf im Status "Geplant" ist und Einträge (keine Aufnahme) verwendet wurden, existieren noch keine Einzelpflanzen. Um sie zu erzeugen:

1. Öffne den Durchlauf.
2. Klicke oben auf **Pflanzen erstellen**.
3. Bestätige die Anzahl der zu erstellenden Pflanzen im Dialog.
4. Kamerplanter legt automatisch alle Einzelpflanzen mit fortlaufenden IDs im Format `BEREICH-SCHLÜSSEL_PRÄFIX_LAUFNUMMER` an (z.B. `hochbeet-a_TOM_01` bis `hochbeet-a_TOM_08`, wobei `hochbeet-a` der interne Schlüssel des gewählten Bereichs ist) und setzt den Durchlauf auf Status **"Aktiv"**.

Bekommt dabei eine Pflanze einen Stellplatz zugewiesen, prüft Kamerplanter für sie automatisch Fruchtfolge und Mischkultur-Kompatibilität — genauso wie bei einer einzeln angelegten Pflanze. Ein Konflikt bei auch nur einer Pflanze verhindert die Anlage des **gesamten Durchlaufs**. Details dazu im Guide [Mischkultur & Fruchtfolge](../guides/companion-planting.md).

<!-- Quelle: src/frontend/src/pages/durchlaeufe/PlantingRunCreateDialog.tsx, PlantingRunDetailPage.tsx, src/backend/app/domain/engines/planting_run_engine.py, src/backend/app/domain/services/planting_run_service.py (_validate_batch_planting) -->

---

## Die Tabs der Durchlauf-Detailseite

Die Detailseite eines Durchlaufs gliedert sich in fünf Tabs:

| Tab | Inhalt |
|-----|-------|
| Details | Übersicht mit Einträgen, zugewiesenem Nährstoffplan, Dosierungsvorschau und Standort-/Tank-Informationen |
| Pflanzen | Liste aller Pflanzen des Durchlaufs inkl. Abtrennen-Aktion |
| Phasen | Phasen-Zeitachse je Art, Ist-Termine, nach Phase gruppierte Pflanzenliste |
| Düngung & Bewässerung | Zugewiesener Nährstoffplan, Gießkalender, Dosierungsrechner |
| Aktivitätsplan | Vorgeschlagene bzw. zugewiesene Pflegeaktivitäten je Phase |

Die folgenden Abschnitte gehen auf die wichtigsten Aktionen in diesen Tabs ein.

---

## Status eines Pflanzdurchlaufs

Ein Pflanzdurchlauf durchläuft folgende Zustände:

<!-- diagram-source: user-described — planting run status lifecycle from planned through harvesting to completed or cancelled -->
```mermaid
stateDiagram-v2
    [*] --> Planned
    Planned --> Active : Plants moved in
    Active --> Harvesting : First harvest initiated
    Harvesting --> Completed : All plants harvested
    Active --> Cancelled : Cancel run
    Planned --> Cancelled : Cancel run
```

| Status | Beschreibung |
|--------|-------------|
| **Geplant** | Angelegt, Einträge vorhanden, Pflanzen-Datensätze aber noch nicht erstellt |
| **Aktiv** | Pflanzen erstellt bzw. aufgenommen, Wachstum läuft |
| **Ernte** | Für Erntedurchläufe vorgesehener Zwischenstatus |
| **Abgeschlossen** | Durchlauf beendet, alle Pflanzen entfernt |
| **Abgebrochen** | Durchlauf wurde vorzeitig beendet |

!!! note "Teilweise verfügbar: Status „Ernte""
    Der Status „Ernte" ist im Datenmodell vorgesehen (u.a. als Zwischenschritt zwischen „Aktiv" und „Abgeschlossen"), wird aber aktuell durch keine Aktion in der Oberfläche automatisch gesetzt — auch nicht beim Anlegen einer Erntecharge zu einer Pflanze des Durchlaufs. Durchläufe wechseln derzeit direkt von „Aktiv" zu „Abgeschlossen"/„Abgebrochen" (siehe [Durchlauf beenden](#durchlauf-beenden)).

---

## Phasenverlauf im Tab „Phasen"

Im Tab **Phasen** zeigt Kamerplanter für jede im Durchlauf vertretene Art eine visuelle Phasen-Zeitachse sowie eine Tabelle mit dem tatsächlichen Verlauf:

| Spalte | Beschreibung |
|--------|-------------|
| Phase | Name der Phase mit Status-Chip (Abgeschlossen / Aktuell / Geplant) |
| Tatsächlicher Start / Tatsächliches Ende | Erfasste Ist-Daten; bei geplanten Phasen ein geschätzter ("voraussichtlicher") Termin |
| Dauer (Tage) | Ist-Dauer bei abgeschlossenen Phasen, bisherige Laufzeit bei der aktuellen Phase, typische Dauer bei geplanten Phasen |

Über das Stift-Symbol lässt sich das tatsächliche Start- oder Enddatum einer abgeschlossenen oder laufenden Phase nachträglich korrigieren — etwa wenn ein Wechsel erst im Nachhinein im System nachgetragen wird. Diese Korrektur gilt für **alle Pflanzen des Durchlaufs gemeinsam**; eine Korrektur nur für einzelne Pflanzen ist hier nicht vorgesehen.

Darunter listet Kamerplanter alle Pflanzen, gruppiert nach ihrer aktuellen Phase, mit direktem Link zur jeweiligen Einzelpflanzen-Seite.

<!-- Quelle: src/frontend/src/pages/durchlaeufe/RunPhaseEditor.tsx -->

---

## Batch-Operationen

Die Stärke von Pflanzdurchläufen liegt in den Batch-Operationen — Aktionen, die du auf alle Pflanzen gleichzeitig anwenden kannst.

### Batch-Phasenübergang

Alle geeigneten Pflanzen eines Durchlaufs gleichzeitig in die nächste Phase überführen:

1. Öffne den Pflanzdurchlauf (Status "Aktiv" oder "Ernte").
2. Klicke auf **Phasenwechsel**.
3. Kamerplanter schlägt dir die Phasen vor, die in der Phasenfolge auf die Phase des Durchlaufs folgen. Steht ein Durchlauf mit mehrjährigen Pflanzen auf der letzten Phase, wählst du hier **Nächste Saison beginnen**.
4. Wähle die Zielphase aus (z.B. "Vegetativ" → "Blüte").
5. Enthält der Durchlauf mehrere Arten (mehrere Einträge mit unterschiedlicher Art), weist dich Kamerplanter darauf hin, dass nur kompatible Pflanzen überführt werden: Jede Pflanze wechselt auf die Phase gleichen Namens ihrer eigenen Art. Kennt ihre Art diese Phase nicht, bleibt sie stehen.
6. Bestätige — der Durchlauf und seine Pflanzen wechseln gemeinsam. Eine Pflanze, die schon weiter ist, setzt Kamerplanter nicht zurück: Sie bleibt auf ihrer Phase, und die Meldung nennt sie beim Namen. Vorzeitig geschossene Pflanzen bleiben auf „Schossen“. Bleibt eine Pflanze stehen, weil ihre Art die Phase nicht kennt, meldet Kamerplanter das auch.

!!! note "Phasenwechsel gehört zum Durchlauf"
    Solange eine Pflanze zu einem aktiven Durchlauf gehört, wechselst du die Phase für die ganze Gruppe. An der einzelnen Pflanze lehnt Kamerplanter den Wechsel ab, solange der Durchlauf aktiv ist. Ausnahme ist das vorzeitige Schossen: Das trägst du an der einzelnen Pflanze ein. Details dazu und wie du eine Pflanze bei Bedarf herauslöst, findest du unter [Wachstumsphasen: Warum sich einzelne Pflanzen im Durchlauf nicht separat wechseln lassen](growth-phases.md#warum-sich-einzelne-pflanzen-im-durchlauf-nicht-separat-wechseln-lassen).

### Letzten Phasenwechsel rückgängig machen {#phasenwechsel-rueckgaengig}

Hast du einen Durchlauf versehentlich in die nächste Phase gesetzt, kann die **Leitung** den Wechsel **24 Stunden** lang rückgängig machen:

1. Öffne den Durchlauf und klicke auf **Phasenwechsel rückgängig machen**. Die Schaltfläche erscheint nur, solange es möglich ist.
2. Der Dialog zeigt, auf welche Phase der Durchlauf und wie viele Pflanzen zurückgehen und bis wann das möglich ist.
3. Bestätige mit **Rückgängig machen**.

Der Durchlauf und die mitbewegten Pflanzen laufen in der vorherigen Phase weiter, mit deren ursprünglichem Beginn. Aufgaben, die der Wechsel gestartet hat, warten wieder. Im Verlauf der Pflanze bleibt der Wechsel stehen und ist als **Rückgängig gemacht** markiert. Bereits verschickte Benachrichtigungen und erzeugte Pflegeerinnerungen bleiben bestehen.

Kamerplanter löscht dabei keine erfassten Daten. Geht es nicht, siehst du als Leitung den Grund auf der Seite des Durchlaufs:

- Die 24 Stunden sind vorbei.
- Der Wechsel wurde schon rückgängig gemacht. Weiter zurück geht es nicht.
- Der Durchlauf oder eine Pflanze hat seitdem die Phase gewechselt.
- Eine mitbewegte Pflanze wurde aus dem Durchlauf gelöst oder entfernt.
- Seit dem Wechsel wurden Ernten, Behandlungen oder Messungen an den Pflanzen oder an ihrem ganzen Beet erfasst.
- Eine dadurch gestartete Aufgabe wurde schon bearbeitet oder verschoben.
- Der vorherige Stand ist nicht gespeichert, zum Beispiel bei einem Wechsel vor dem Update auf diese Version.

!!! note "Mehrjährige Pflanzen"
    Die Saisonsteuerung kann mehrjährige Pflanzen auch danach in die Winterruhe oder in die nächste Saison setzen.

### Gießen bestätigen (Batch)

Sobald ein Nährstoffplan zugewiesen ist, zeigt der Tab **Düngung & Bewässerung** einen Kalender mit den fälligen Gieß-/Düngeterminen. Für einen fälligen Termin hast du zwei Möglichkeiten:

- **Schnell bestätigen** — übernimmt die vom System vorgeschlagene Menge/EC direkt, ohne weitere Eingabe.
- **Gießen bestätigen** — öffnet einen Dialog, in dem du gemessene Menge, EC und pH manuell einträgst, falls du anders gemischt hast.

In beiden Fällen wird für den Durchlauf ein Fütterungsereignis erfasst.

### Durchlauf beenden

Am Ende eines Zyklus (oder wenn du ihn vorzeitig abbrechen willst) beendest du den gesamten Durchlauf in einem Schritt:

1. Klicke auf **Durchlauf beenden** (sichtbar, solange der Durchlauf aktiv ist oder sich im Status "Ernte" befindet).
2. Wähle den Endstatus: **Abgebrochen** oder **Abgeschlossen**.
3. Bestätige — alle noch aktiven Pflanzen des Durchlaufs werden als entfernt markiert, der Durchlauf wechselt in den gewählten Endstatus.

Das Beenden des Durchlaufs löscht die Pflanzen nicht aus dem System — sie bleiben abrufbar, gelten aber nicht mehr als aktiv.

### Ernte abschließen {#ernte-abschliessen}

Wenn ein Durchlauf abgeerntet ist, schließt du die Ernte für **alle noch aktiven Pflanzen des Durchlaufs in einem Schritt** ab:

1. Klicke oben auf der Detailseite auf **Ernte abschließen** (sichtbar, solange der Durchlauf aktiv ist oder sich im Status "Ernte" befindet).
2. Bestätige im Dialog — die Anzahl der betroffenen Pflanzen wird dir dort angezeigt.
3. Jede noch aktive Pflanze des Durchlaufs wechselt in ihren Endzustand „geerntet": Ihre Phasen-Historie wird geschlossen, belegte Stellplätze werden freigegeben und die Pflanzen verschwinden aus der aktiven Aufgaben-Warteschlange. Der resultierende Phasenwechsel erscheint anschließend im Tab **Pflanzen** (Spalte „Aktuelle Phase" bzw. „Entfernt am"). Bereits erfasste Erntechargen bleiben vollständig erhalten.

Waren beim Klick keine aktiven Pflanzen mehr übrig (der Durchlauf war schon vollständig geerntet), erhältst du einen entsprechenden Hinweis und es ändert sich nichts. Der Schritt lässt sich **nicht rückgängig** machen.

!!! note "Erntechargen bleiben pro Pflanze"
    „Ernte abschließen" beendet den Lebenszyklus der Pflanzen, erfasst aber **keine** Erntemengen. Frischmasse, Erntetyp und Qualität dokumentierst du weiterhin einzeln pro Pflanze über die Seite **Erntechargen** (Menü **Ernte**) — eine „Ernte-Batch"-Funktion auf Durchlauf-Ebene für die Mengenerfassung existiert nicht. Details dazu im Guide [Ernte](harvest.md).

<!-- Quelle: src/frontend/src/pages/durchlaeufe/PlantingRunDetailPage.tsx, src/backend/app/domain/services/harvest_service.py (complete_harvest_for_run), src/backend/app/api/v1/harvest/tenant_router.py (POST /harvest/runs/{run_key}/complete); src/backend/app/domain/models/harvest.py (HarvestBatch.plant_key — kein run_key) -->

---

## Aktivitätsplan (Tab) {#aktivitätsplan-tab}

Im Tab **Aktivitätsplan** verwaltest du wiederkehrende Pflegetätigkeiten (z.B. Entspitzen, Ausgeizen, Umtopfen) für den Durchlauf:

- **Noch kein Plan zugewiesen:** Klicke auf **Plan generieren**, um aus den art-spezifischen Wachstumsphasen einen Vorschlag zu erzeugen. Kamerplanter gruppiert die vorgeschlagenen Aktivitäten nach Phase und zeigt zu jeder Aktivität Tag-Offset, Kategorie, Stressbelastung, Schwierigkeitsgrad, benötigte Werkzeuge und eine Begründung.
- Passe den Vorschlag an: Aktivitäten einzeln über den Schalter aktivieren/deaktivieren, den Tag-Offset ändern oder eine Aktivität ganz entfernen.
- Kamerplanter markiert Aktivitäten, deren Stressbelastung die Stresstoleranz der jeweiligen Phase übersteigt.
- Klicke auf **Auf Durchlauf anwenden**, um aus dem Plan konkrete Aufgaben für den Durchlauf zu erzeugen.
- **Plan bereits zugewiesen:** Der Tab zeigt stattdessen eine nach Phase gruppierte Liste der zugewiesenen Aufgaben mit Fortschritt (erledigt/gesamt).

!!! note "Verknüpfung mit Workflow-Vorlagen"
    Ein generierter und angewendeter Aktivitätsplan lässt sich als wiederverwendbare Workflow-Vorlage speichern und später auf andere Pflanzen derselben Art anwenden. Details dazu im Guide [Aufgabenplanung](tasks.md).

<!-- Quelle: src/frontend/src/pages/durchlaeufe/ActivityPlanTab.tsx -->

---

## Nährstoffplan zuweisen

Einem Pflanzdurchlauf kannst du einen Nährstoffplan zuweisen. Das vereinfacht die Gießplanung erheblich:

1. Öffne den Durchlauf und wechsle in den Tab **Düngung & Bewässerung**.
2. Klicke auf **Nährstoffplan zuweisen**.
3. Wähle einen Plan aus der Liste.

Der Plan bestimmt, welche Dünger in welcher Phase in welcher Dosierung verwendet werden. Beim Gießen schlägt Kamerplanter automatisch die phasengerechten Dosierungen vor.

### Gießaufgaben aus dem Plan

Hat der Plan einen Gießplan, legt Kamerplanter einmal täglich die fälligen Gießaufgaben an. Es zählt nur der Phasen-Eintrag, der heute für die meisten Pflanzen des Durchlaufs gilt:

- **Kanäle mit eigenem Gießplan** bekommen je eine Aufgabe.
- **Hat kein Kanal einen eigenen Gießplan**, gibt es eine Aufgabe für den ganzen Durchlauf. Sie folgt dem Gießplan der Phase, sonst dem des Plans.
- **Gilt kein Eintrag**, entsteht keine Aufgabe, und du bekommst die [Pflegeerinnerungen](care-reminders.md), die in der Phase vorgesehen sind. Das betrifft auch Ruhephasen, die der Plan nicht kennt.
- **Pflanzen in trockener Ruhe gießt der Plan nicht**: nie in der Trockenlagerung, in der Winterruhe und anderen Ruhephasen nicht, wenn die Winterpflege „kein Gießen“ vorgibt. Ruhen in einem gemischten Durchlauf nur einzelne Pflanzen trocken, nennt die Aufgabe sie, und deine Bestätigung wird für sie nicht erfasst. Ruhen alle Pflanzen der häufigsten Phase trocken, entsteht keine Aufgabe; die übrigen bekommen ihre Pflegeerinnerungen.
- **Ruhende Pflanzen bekommen keinen Dünger**: Düngt die Aufgabe, nennt sie die Pflanzen, die nur Wasser bekommen, zum Beispiel in einer Ruhephase, in der Erhaltungsphase oder nach dem Umtopfen. Gieße sie getrennt mit klarem Wasser; dafür behalten sie ihre eigene Gieß-Erinnerung, und die Bestätigung der Aufgabe zählt für sie nicht. Eine Aufgabe mit reinem Wasser gilt auch für sie; düngt der Plan daneben, bleibt ihre Gieß-Erinnerung trotzdem an. Darf keine Pflanze gedüngt werden, entsteht keine Düngeaufgabe.
- **Gehen Pflanzen in die Ruhe, während eine Aufgabe offen ist**, schließt der nächste tägliche Lauf sie als **Übersprungen**, wenn sie keiner Pflanze mehr dient. Sonst ergänzt er in der Anweisung die Pflanzen, die du auslassen sollst. Aufgaben in Bearbeitung und solche, die du wieder geöffnet hast, schließt er nicht.
- **Bei einem Intervall** kommt keine zweite Aufgabe dazu, solange die letzte offen ist. Gezählt wird ab dem letzten Tag, an dem mindestens die Hälfte der Pflanzen Wasser bekam. Überspringst du eine Aufgabe, ist die nächste erst nach dem Intervall fällig.
- **Als ergänzend markierte Gießvorgänge** im [Gießprotokoll](watering-log.md) zählen nicht: Sie schließen keine Aufgabe und verschieben das Intervall nicht.
- **Bestätigst du das Gießen**, hier im Durchlauf oder über die Aufgabe, schließt Kamerplanter die offenen Gießaufgaben dieses Kanals und die automatisch erstellten Gieß-Erinnerungen der gegossenen Pflanzen.
- **Gespeichert wird alles zusammen oder nichts.** Lehnt der Server die Bestätigung mit einer Fehlermeldung ab, ist nichts erfasst, und du kannst sie wiederholen. Kommt **keine Antwort**, etwa weil die Verbindung abbricht, bestätige an derselben Stelle einfach noch einmal. War das Gießen schon gespeichert, zählt es trotzdem nur einmal. Du kannst den Dialog dafür auch schließen und wieder öffnen: Er zeigt deine Werte und einen Hinweis. Mit **Neues Gießen** fängst du stattdessen ein weiteres Gießen an. Hast du die Seite des Durchlaufs verlassen oder neu geladen, sieh vor einer neuen Bestätigung erst im Tab **Verlauf** einer Pflanze nach.
- **Zweimal am Tag gießen** geht: Hat eine Bestätigung geklappt, zählt die nächste als neues Gießen, denn du bestätigst einen Tag und nicht eine bestimmte Aufgabe. Eine einzelne Aufgabe, die schon erledigt oder übersprungen ist, lässt sich dagegen nicht noch einmal bestätigen.
- **Dauert es bei einem sehr großen Durchlauf zu lange**, wird nichts gespeichert. Versuch es später noch einmal, oder trag das Gießen in Teilen im [Gießprotokoll](watering-log.md) ein.

Nach einem anderen Phasenwechsel bleiben offene Aufgaben der vorherigen Phase stehen. Überspringe sie, wenn du sie nicht mehr brauchst. Die Gießtermine im Tab **Düngung & Bewässerung** folgen dem heutigen Eintrag und sagen keinen Phasenwechsel voraus.

---

## Einzelne Pflanzen aus dem Durchlauf lösen

Wenn eine Pflanze einen anderen Verlauf nehmen soll als die Gruppe (z.B. eine Pflanze zeigt Mangelerscheinungen und braucht individuelle Behandlung):

1. Wechsle in den Tab **Pflanzen**.
2. Klicke in der Zeile der betreffenden Pflanze auf **Abtrennen** (nur verfügbar, solange der Durchlauf aktiv ist).
3. Die Pflanze bleibt aktiv, ist aber jetzt unabhängig — ihre Phase lässt sich danach wieder individuell wechseln.

Die Pflanze übernimmt dabei die Phase des Durchlaufs und deren Beginn. Ist sie schon weiter als der Durchlauf oder vorzeitig geschossen, behält sie ihre eigene Phase.

Das Entfernen einer Pflanze aus dem Durchlauf löscht die Pflanze nicht.

---

## Pflanzentagebuch {#pflanzentagebuch}

Jede Pflanze eines Durchlaufs hat ein eigenes Tagebuch — einen Tab an ihrer Detailseite, in dem du Beobachtungen, Probleme, Meilensteine, Messungen und Fotos festhältst und einzelne Einträge optional von deinem eigenen KI-Agenten einschätzen lassen kannst. Eine mandantenweite Übersicht fasst die Einträge aller Pflanzen zusammen — unabhängig davon, ob sie zu einem Durchlauf gehören oder nicht. Details dazu, einschließlich der KI-Analyse, stehen unter [Tagebuch](plant-diary.md).

!!! info "Nur über API: Tagebuch-Einträge eines gesamten Durchlaufs gesammelt abrufen"
    Neben der Ansicht je Pflanze gibt es einen technischen API-Endpunkt, der die Tagebucheinträge **aller** Pflanzen eines Durchlaufs auf einmal liefert — für ein zusammengehöriges Auswertungsbild, etwa in einem eigenen Auswertungs-Werkzeug. Dafür gibt es derzeit keine eigene Oberfläche; die mandantenweite [Tagebuch-Übersicht](plant-diary.md#alle-eintraege-im-ueberblick) deckt den gleichen Bedarf für alle Pflanzen ab, nicht nur für die eines einzelnen Durchlaufs.

<!-- Quelle: src/backend/app/domain/models/plant_diary_entry.py, src/backend/app/api/v1/planting_runs/tenant_router.py -->

---

## Häufige Fragen

??? question "Muss ich zwingend Pflanzdurchläufe nutzen?"
    Nein. Du kannst Pflanzen auch einzeln anlegen und verwalten. Pflanzdurchläufe sind besonders nützlich, wenn du mehrere Pflanzen derselben Art gleichzeitig anbaust und gemeinsam verwalten möchtest.

??? question "Kann eine Pflanze in mehreren Durchläufen sein?"
    Nein. Eine Pflanze kann zu maximal einem Pflanzdurchlauf gehören. Wenn du eine Pflanze einem anderen Durchlauf zuordnen möchtest, musst du sie zuerst aus dem aktuellen Durchlauf lösen.

??? question "Was passiert mit den Pflanzen, wenn ich einen Durchlauf beende?"
    Die Pflanzen bleiben im System erhalten, werden aber als entfernt markiert und sind dann nicht mehr dem Durchlauf zugeordnet. Du kannst sie anschließend weiterhin einsehen.

??? question "Kann ich nachträglich Pflanzen zu einem laufenden Durchlauf hinzufügen?"
    Ja, solange der Durchlauf nicht abgeschlossen ist. Öffne den Durchlauf und klicke auf **Pflanzen aufnehmen**, um bestehende, noch nicht zugeordnete Pflanzen der passenden Art zu übernehmen. Neue Einträge lassen sich nach dem Anlegen des Durchlaufs aktuell nicht mehr über die Oberfläche hinzufügen.

---

## Siehe auch

- [Stammdaten: Pflanzenarten](plant-management.md)
- [Wachstumsphasen](growth-phases.md)
- [Standorte & Substrate](locations-substrates.md)
- [Mischkultur & Fruchtfolge](../guides/companion-planting.md)
- [Aufgabenplanung](tasks.md)
- [Ernte](harvest.md)
- [Dünge-Logik](fertilization.md)
- [Was geht ohne Netz](garden-plan.md#was-geht-ohne-netz) — Phasenwechsel und Ernte-Abschluss eines Durchlaufs sind ohne Verbindung gesperrt
