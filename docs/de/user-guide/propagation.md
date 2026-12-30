# Vermehrungsmanagement

Kamerplanter hilft dir, jede Vermehrungsaktion nachvollziehbar zu dokumentieren — vom einzelnen Steckling bis zur Veredelung — und macht sichtbar, welche Pflanze von welcher Mutterpflanze abstammt. Zusätzlich prüft das System automatisch, ob sich zwei Pflanzen taxonomisch für eine Veredelung eignen.

---

## Voraussetzungen

- Mindestens eine Pflanzeninstanz ist angelegt
- Die Pflanzenart ist in den Stammdaten erfasst
- Rolle „Gärtner" oder höher, um Vermehrungsereignisse anzulegen — zum Ansehen genügt die Rolle „Betrachter"

---

## Was ist Vermehrung? {#was-ist-vermehrung}

Vermehrung (Propagation) bezeichnet alle Methoden, mit denen du aus einer bestehenden Pflanze neue Pflanzen gewinnst — vom Steckling über die Aussaat bis zur Veredelung. Kamerplanter unterscheidet dabei acht Methoden:

| Methode | Beschreibung | Genetische Beziehung zur Ursprungspflanze |
|---------|-------------|------|
| **Aussaat** (seed) | Aus Samen gezogen | Neue genetische Kombination bei Kreuzungen, sonst sortenrein |
| **Steckling** (cutting) | Bewurzelter Trieb-, Blatt- oder Wurzelstückling der Mutterpflanze | Genetisch identisch (Klon) |
| **Klon** (clone) | Sammelbegriff für vegetative Vermehrung, u.a. die automatische Kindel-Fortführung (siehe unten) | Genetisch identisch |
| **Veredelung** (graft) | Ein Edelreis (Trieb einer Sorte) wird auf eine Unterlage (Wurzelsystem einer anderen Pflanze) aufgesetzt | Das Edelreis bleibt genetisch unverändert, die Unterlage liefert nur das Wurzelsystem |
| **Teilung** (division) | Pflanze bzw. Wurzelballen wird in mehrere eigenständige Teile getrennt | Genetisch identisch |
| **Absenker** (layering) | Ein Trieb wird, noch an der Mutterpflanze hängend, zum Bewurzeln gebracht und erst danach abgetrennt | Genetisch identisch |
| **Kindel** (offset) | Natürlicher Ableger, der sich von selbst von der Mutterpflanze löst | Genetisch identisch |
| **Sonstiges** (other) | Alle übrigen Vermehrungsarten, z.B. Gewebekultur | Abhängig von der Methode |

!!! note "Unterschied zu den „Vermehrungsarten" im Arten-Steckbrief"
    Im **Arten-Steckbrief** (Stammdaten > Arten) gibt es zusätzlich das Feld **Vermehrungsarten** (`propagation_methods`) — es dokumentiert, welche Methoden für eine Art *generell üblich* sind (z.B. Tomate: Aussaat + Steckling), unabhängig von einem konkreten Vermehrungsereignis. Details dazu: [Stammdaten verwalten — Vermehrungsarten](plant-management.md#vermehrungsarten-propagation_methods).

---

## Automatische Kindel-Fortführung bei monokarpischen Pflanzen {#automatische-kindel-fortfuehrung}

Für **monokarpische** Pflanzenarten — sie blühen genau einmal in ihrem Leben und sterben danach ab, z.B. viele Agaven, Bromelien und Guzmanien — läuft die Vermehrung anders als bei den unten beschriebenen, selbst dokumentierten Methoden: Sobald eine solche Mutterpflanze automatisch in ihre letzte Blühphase wechselt, legt Kamerplanter **automatisch** eine neue Pflanzeninstanz an — das **Kindel** (den klonalen Ableger) — und verknüpft es über einen `descended_from`-Abstammungseintrag mit der Mutterpflanze, zusätzlich zu einem hinterlegten Vermehrungsereignis vom Typ „Klon".

Das Kindel übernimmt Mandant, Pflanzenart, Sorte und Standort der Mutterpflanze, jedoch keinen festen Platz — die Mutterpflanze belegt ihren Platz weiter, während sie auswelkt. In der Detailansicht des Kindels erscheint dafür ein Abstammungs-Link **„Kindel von …"** zur Mutterpflanze.

Ausführliche Beschreibung: [Wachstumsphasen — Monokarpische Pflanzen](growth-phases.md#monokarpische-pflanzen). <!-- REQ-003 D10 / REQ-017 -->

!!! tip "Unterschied zur selbst dokumentierten Vermehrung"
    Diese automatische Fortführung ersetzt bei monokarpischen Arten die unten beschriebene Dokumentation über ein Vermehrungsereignis — du musst dafür nichts über die Seite **Vermehrung & Abstammung** auslösen. Für alle anderen Vermehrungsarten (Steckling, Aussaat, Teilung, Absenker, Veredelung, Kindel bei mehrfach blühenden/polykarpischen Pflanzen) hältst du die Aktion selbst über ein Vermehrungsereignis fest — siehe unten.

---

## Ein Vermehrungsereignis dokumentieren

### Schritt 1: Zur Vermehrungsseite navigieren

Klicke in der Navigation im Bereich **Pflanzen** auf **Vermehrung & Abstammung**.

### Schritt 2: Neues Ereignis anlegen

Klicke auf **Vermehrung dokumentieren**. Ein Dialog öffnet sich.

### Schritt 3: Was wurde vermehrt?

| Feld | Beschreibung | Beispiel |
|------|-------------|---------|
| Methode | Eine der acht Vermehrungsmethoden (siehe oben) | Steckling |
| Anzahl | Wie viele Pflanzen bzw. Versuche mit dieser Aktion gestartet wurden | 4 |
| Art (optional) | Für welche Pflanzenart die Erfolgsstatistik mitgeführt wird | Tomate |

### Schritt 4: Beteiligte Pflanzen (optional)

Wähle die beteiligten Pflanzen über die **Namenssuche** aus — du kannst mehrere auswählen. Tippe Pflanzenname oder Kennung ein, um die Liste zu filtern; die Art wird zur Orientierung mit angezeigt. Bei der Methode **Veredelung** beschriften sich die Felder passend um:

| Feld (Standard) | Bei Veredelung | Bedeutung |
|------|------|------|
| Quell-Pflanzen | Unterlage(n) | Die Pflanze(n), von der die Aktion ausgeht |
| Ergebnis-Pflanzen | Edelreis | Die dabei entstehende(n) bzw. verwendete(n) Pflanze(n) |

Gibst du beide Seiten an, verknüpft Kamerplanter jede Ergebnis-Pflanze mit jeder Quell-Pflanze in der [Abstammung](#abstammung-erkunden). Das Ereignis **legt keine Pflanzen an**: Lege die neuen Pflanzen zuerst an und dokumentiere dann die Vermehrung. Bei einer **Aussaat** wählst du zuerst die Mutterpflanze, bei einer Kreuzung danach die Vaterpflanze. Kennst du den Vater nicht, genügt die Mutter.

!!! warning "Keine Pflanze stammt von sich selbst ab"
    Ist eine Ergebnis-Pflanze schon Vorfahre einer Quell-Pflanze oder steht sie auf beiden Seiten, lehnt Kamerplanter das Ereignis mit einem Hinweis am Feld **Ergebnis-Pflanzen** ab.

!!! tip "Interne Schlüssel eingeben ist nicht mehr nötig"
    Früher musstest du den technischen Pflanzen-Schlüssel von der Detailseite abtippen — das entfällt jetzt: Die Namenssuche findet die Pflanze anhand ihres Namens oder ihrer Kennung, den passenden Schlüssel trägt Kamerplanter im Hintergrund automatisch ein.

### Schritt 5: Notizen ergänzen und speichern

Trage optional Notizen ein (z.B. Substrat, Bewurzelungshormon, Schnitttechnik) und klicke auf **Speichern**. Das Ereignis erscheint danach im Tab **Ereignisse** mit dem Status **„In Bearbeitung"**.

!!! tip "Klon-Generationen nachvollziehen"
    Wählst du beim nächsten Steckling die zuvor entstandene Pflanze als Quell-Pflanze aus, entsteht über mehrere Ereignisse hinweg eine Kette, die du im Tab **Abstammung & Veredelung** bis zur ersten Mutterpflanze zurückverfolgst.

<!-- Quelle: src/frontend/src/pages/propagation/PropagationEventDialog.tsx, PropagationPage.tsx, src/frontend/src/components/form/PlantInstanceAutocompleteField.tsx, src/backend/app/api/v1/propagation/tenant_router.py, src/backend/app/domain/services/propagation_service.py -->

---

## Die Ereignisliste — Status & Erfolgsquote

Der Tab **Ereignisse** listet alle dokumentierten Vermehrungsereignisse deines Mandanten:

| Spalte | Beschreibung |
|--------|-------------|
| Methode | Die gewählte Vermehrungsmethode |
| Status | „In Bearbeitung", „Bewurzelt", „Umgetopft", „Abgeschlossen" oder „Fehlgeschlagen" |
| Anzahl | Wie viele Pflanzen bzw. Versuche gestartet wurden |
| Überlebt | Anzahl der erfolgreich angewachsenen Pflanzen (falls erfasst) |
| Erfolgsrate | Überlebt ⁄ Anzahl in Prozent (falls erfasst) |
| Datum | Zeitpunkt der Aktion |

!!! info "Nur über API: Ergebnis & Fortschritt nachtragen"
    Ein neu angelegtes Ereignis startet immer im Status „In Bearbeitung", mit leeren Spalten „Überlebt" und „Erfolgsrate". Fortschritts-Meilensteine (Kallusbildung, sichtbare Wurzeln, umtopfbereit) und das Endergebnis (überlebte Anzahl, Fehlgründe) lassen sich bereits erfassen und schlagen sich in „Status"/„Erfolgsrate" nieder — dafür gibt es aber noch keine Schaltfläche in der Oberfläche. Diese Aktualisierung ist derzeit nur über die technische API möglich. <!-- REQ-017 -->

<!-- Endpunkte: PATCH /propagation/events/{event_key}/progress, PATCH /propagation/events/{event_key}/outcome -->

---

## Die Abstammung erkunden (Tab „Abstammung & Veredelung") {#abstammung-erkunden}

Im Tab **Abstammung & Veredelung** kannst du für eine beliebige Pflanze ihre Vorfahren und Nachkommen nachschlagen:

1. Wähle die gewünschte Pflanze über die **Namenssuche** aus.
2. Klicke auf **Abstammung anzeigen**.
3. Kamerplanter zeigt dir zwei Listen: **Vorfahren** (von welcher Mutterpflanze — und deren Mutterpflanze usw. — die Pflanze abstammt) und **Nachkommen** (welche Pflanzen wiederum aus ihr entstanden sind).

!!! tip "Direkt zum Tab „Abstammung & Veredelung" verlinken"
    Die beiden Tabs **Ereignisse** und **Abstammung & Veredelung** merken sich ihren Zustand in der Browser-Adresszeile. Hänge `#lineage` an die URL der Vermehrungsseite an (z.B. `.../vermehrung#lineage`), um direkt im Tab **Abstammung & Veredelung** zu landen — das funktioniert auch beim Neuladen der Seite oder als Lesezeichen.

<!-- diagram-source: user-described — plant lineage graph: mother plant with F1 clones and an F2 clone via descended_from edges -->
```mermaid
flowchart TB
    M["Mutterpflanze<br/>(Ursprung)"]
    K1["Kindel F1-1"]
    K2["Kindel F1-2"]
    K3["Kindel F1-3"]
    K2_1["Kindel F2-1<br/>(von F1-2)"]
    M -->|descended_from| K1
    M -->|descended_from| K2
    M -->|descended_from| K3
    K2 -->|descended_from| K2_1
```

!!! note "Woher die Verbindungen kommen"
    Eine Verbindung entsteht aus jedem Vermehrungsereignis mit Quell- und Ergebnis-Pflanzen und aus der [Kindel-Fortführung bei monokarpischen Pflanzen](#automatische-kindel-fortfuehrung). Zwei Pflanzen sind höchstens einmal verbunden, auch wenn mehrere Ereignisse sie nennen. Ältere Ereignisse verknüpft Kamerplanter beim Update nachträglich, soweit die Pflanzen noch vorhanden sind. Löschst du eine Pflanze, verschwinden auch ihre Verbindungen. <!-- REQ-017 -->

---

## Veredelungs-Kompatibilität prüfen

Im selben Tab prüft die Karte **Veredelungs-Kompatibilität**, ob sich zwei Pflanzen taxonomisch für eine Veredelung eignen:

1. Wähle das **Edelreis** (die Sorte, die du vermehren möchtest) über die Namenssuche aus.
2. Wähle die **Unterlage** (die Wurzelbasis) über die Namenssuche aus.
3. Klicke auf **Kompatibilität prüfen**.

Kamerplanter vergleicht Gattung und Familie der beiden hinterlegten Pflanzenarten:

<!-- diagram-source: user-described — graft compatibility check decision tree (genus, then family) -->
```mermaid
flowchart TD
    A[Veredelung prüfen] --> B{Gleiche Gattung?}
    B -->|Ja| OK[Kompatibel]
    B -->|Nein| C{Gleiche Familie?}
    C -->|Ja| W[Bedingt kompatibel — erhöhtes Abstoßungsrisiko]
    C -->|Nein| E[Nicht kompatibel]
```

| Ergebnis | Bedeutung |
|----------|-----------|
| **Kompatibel** | Gleiche Gattung — Veredelung ist in der Regel erfolgreich |
| **Bedingt kompatibel** | Gleiche Familie, aber unterschiedliche Gattung — möglich, mit erhöhtem Abstoßungsrisiko |
| **Nicht kompatibel** | Unterschiedliche Familien — von der Veredelung wird abgeraten |

!!! example "Beispiel: Tomate auf Kartoffel-Unterlage"
    Tomate und Kartoffel gehören zur gleichen Gattung (*Solanum*) — eine Veredelung zwischen ihnen ist möglich (bekannt als „TomTato"). Eine Veredelung von Tomate auf eine Apfel-Unterlage wäre dagegen nicht kompatibel, da Nachtschattengewächse (Solanaceae) und Rosengewächse (Rosaceae) unterschiedliche Familien sind.

!!! warning "Taxonomische Heuristik, keine Garantie"
    Die Prüfung wertet ausschließlich Gattung und Familie aus den Stammdaten der beteiligten Pflanzenarten aus. Es gibt aktuell keine Möglichkeit, das Ergebnis manuell zu überschreiben — dokumentiere eine abweichende, in der Praxis gemachte Erfahrung stattdessen in den Notizen des zugehörigen Vermehrungsereignisses.

<!-- Quelle: src/backend/app/domain/engines/lineage_engine.py (check_graft_compatibility), src/frontend/src/pages/propagation/LineagePanel.tsx, src/frontend/src/components/form/PlantInstancePicker.tsx, src/frontend/src/hooks/usePlantInstanceOptions.ts, src/frontend/src/hooks/useTabUrl.ts -->

---

## Batches, Bewurzelungsprotokolle & Mutterpflanzen (aktuell nur über die API) {#erweiterte-funktionen}

!!! info "Für technische Nutzer"
    Zusätzlich zu den oben beschriebenen Funktionen kennt Kamerplanter bereits weitere Bausteine rund um die Vermehrung, für die es aber noch keine Oberfläche gibt:

    - **Batches** fassen mehrere Vermehrungsereignisse zusammen, die gemeinsam gestartet wurden, und lassen sich am Ende in einen bestehenden [Pflanzdurchlauf](planting-runs.md) überführen.
    - **Bewurzelungsprotokolle** sind wiederverwendbare Vorlagen (Substrat, Hormon, erwartete Bewurzelungsdauer, Anleitung) mit eigener Erfolgsstatistik.
    - **Mutterpflanzen** lassen sich als solche kennzeichnen, inklusive Priorität, Gesundheitswert und Außerdienststellung.
    - **Phänotyp-Notizen** dokumentieren Zuchtbeobachtungen (Wuchsform, Aroma, Ertrag, Resistenz u.a.) je Pflanze.

    Diese Funktionen sind derzeit nur über die technische API verfügbar. <!-- REQ-017 -->

<!-- Quelle: src/backend/app/api/v1/propagation/tenant_router.py, src/backend/app/domain/services/propagation_service.py, src/backend/app/domain/models/propagation.py -->

---

## Häufige Fragen

??? question "Muss ich für jeden Steckling ein Vermehrungsereignis anlegen?"
    Nein. Vermehrungsereignisse sind ein optionales Protokoll- und Statistikwerkzeug — du kannst Pflanzen weiterhin ohne begleitendes Ereignis anlegen. Sinnvoll ist die Dokumentation, wenn du Erfolgsraten über die Zeit vergleichen möchtest (z.B. welches Substrat besser bewurzelt).

??? question "Verknüpft ein Vermehrungsereignis die beteiligten Pflanzen automatisch im Abstammungsgraphen?"
    Ja, wenn du Quell- **und** Ergebnis-Pflanzen auswählst. Die Pflanzen müssen schon angelegt sein, das Ereignis legt keine neuen an. Details siehe [oben](#abstammung-erkunden).

??? question "Kann ich das Ergebnis (überlebt/verworfen) eines Ereignisses nachträglich eintragen?"
    Ja, das Datenmodell unterstützt das bereits — aktuell aber nur über die technische API, noch nicht über eine Schaltfläche in der Oberfläche.

??? question "Ist die automatische Kindel-Fortführung dasselbe wie ein manuell dokumentierter Steckling?"
    Nein. Die automatische Kindel-Fortführung bei monokarpischen Pflanzen läuft ohne dein Zutun, sobald die Mutterpflanze automatisch in ihre letzte Blühphase wechselt — inklusive automatischer Verknüpfung im Abstammungsgraphen. Bei allen anderen Vermehrungsmethoden dokumentierst du die Aktion selbst über **Vermehrung dokumentieren**.

??? question "Muss ich noch den technischen Pflanzen-Schlüssel kennen?"
    Nein. Überall dort, wo früher ein Pflanzen-Schlüssel einzutippen war (beteiligte Pflanzen, Abstammungssuche, Veredelungs-Kompatibilität), wählst du die Pflanze jetzt über eine Namenssuche aus — Kamerplanter trägt den passenden Schlüssel automatisch im Hintergrund ein.

??? question "Kann ich direkt zum Tab „Abstammung & Veredelung" verlinken?"
    Ja. Hänge `#lineage` an die URL der Vermehrungsseite an (z.B. `.../vermehrung#lineage`) — der Link öffnet die Seite direkt im Tab **Abstammung & Veredelung**, auch nach einem Neuladen der Seite.

---

## Siehe auch

- [Wachstumsphasen](growth-phases.md)
- [Stammdaten verwalten](plant-management.md)
- [Pflanzdurchläufe](planting-runs.md)
