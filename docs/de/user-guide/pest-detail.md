# Schädlings-Detailseite

Auf der Schädlings-Detailseite erfährst du alles, was du über einen bestimmten Schädling wissen musst: Wie erkennst du ihn? Welche Pflanzen sind gefährdet? Und womit bekämpfst du ihn sicher und wirkungsvoll — von natürlichen Methoden bis zum chemischen Mittel als letztem Ausweg?

Die Detailseite erreichst du über die **Schädlings-Liste** (Navigation: Pflanzenschutz → Schädlinge → Zeile anklicken) oder über den Link **Mehr über diesen Schädling** im [Schädlingserkennungs-Dialog](pest-detection.md), nachdem die automatische Erkennung einen Treffer geliefert hat.

---

## Voraussetzungen

- Angemeldetes Benutzerkonto (kein Light-Modus)
- Mindestens eine angelegte Pflanze oder ein aktiver Pflanzdurchlauf (für das direkte Anlegen einer Inspektion aus der Detailseite)

---

## Steckbrief

Der Steckbrief oben auf der Seite fasst die wichtigsten Fakten zum Schädling in einem schnell lesbaren Überblick zusammen:

| Feld | Beschreibung |
|------|-------------|
| **Schadbild / Symptome** | Was siehst du an der Pflanze, wenn dieser Schädling aktiv ist? Typische Anzeichen sind Gespinste, Saugflecken, Honigtau (klebriger Belag), Welke, Verfärbungen oder Fraßspuren |
| **Betroffene Pflanzenteile** | Blätter, Wurzeln, Stängel, Blüten — je nach Schädling greift er bevorzugt bestimmte Bereiche an |
| **Typische Wirtspflanzen** | Welche Pflanzenarten oder -familien werden besonders häufig befallen? Hilft dir einzuschätzen, ob deine Pflanze gefährdet ist |
| **Lebenszyklus** | Kurze Beschreibung der Entwicklungsstadien (Ei → Larve/Nymphe → Adulttier) und wie schnell sich der Befall ausbreiten kann |
| **Optimale Temperatur / Luftfeuchte** | Unter welchen Bedingungen vermehrt sich der Schädling besonders schnell? Das hilft dir, die Umgebungsbedingungen gezielt anzupassen |
| **Schweregrad** | Niedrig / Mittel / Hoch / Kritisch — eine Einschätzung, wie schnell du handeln musst, wenn du diesen Schädling entdeckst |

!!! tip "Schweregrad richtig einordnen"
    Der Schweregrad beschreibt das Schadenspotenzial bei unkontrolliertem Befall — nicht deinen aktuellen Befallsstand. Auch ein als „Niedrig" eingestufter Schädling kann bei Vernachlässigung zur Plage werden.

---

## Referenzbilder-Galerie

Unterhalb des Steckbriefs zeigt die Galerie kuratierte Fotos des Schädlings sowie typischer Schadbilder. Die Bilder stammen aus lizenzierten Quellen und werden vom Betreiber der Kamerplanter-Instanz gepflegt.

Sofern die [Schädlingserkennung](pest-detection.md) aktiv ist und für diesen Schädling Referenzbilder im Erkennungs-Index hinterlegt sind, erscheinen diese ebenfalls in der Galerie — gekennzeichnet mit **„Referenz"** und mit Quellenangabe/Lizenz (z. B. CC-BY). Sie sind schreibgeschützt und werden von extern (z. B. GBIF/iNaturalist) geladen.

!!! note "Anfangs leer — wächst mit dem System"
    Eine frisch eingerichtete Instanz hat noch keine Referenzbilder. Der Betreiber befüllt die Galerie schrittweise — zunächst mit den häufigsten Schädlingen. Wenn Bilder fehlen, siehst du den Hinweis „Noch keine Referenzbilder vorhanden".

**Was die Bilder zeigen:**

- **Schädling selbst** (Adulttier, Larven, Eier) — so erkennst du ihn direkt
- **Schadbild / Symptome** — so sieht deine Pflanze aus, wenn der Schädling bereits aktiv ist
- **Befallene Pflanzenstellen** — typische Fundorte am Blatt, an der Blattunterseite, an Triebspitzen

!!! tip "Mehrere Fotos vergleichen"
    Schädlinge sehen je nach Entwicklungsstadium sehr unterschiedlich aus. Zoome in die Bilder hinein, um auch winzige Merkmale zu erkennen, und vergleiche Larven- und Adultstadium.

### Eigene Fotos beitragen

Du kannst eigene Fotos zu einem Schädling hinzufügen — entweder per **Datei-Upload** oder indem du den Schädling direkt mit der **Kamera** fotografierst (Smartphone oder Webcam). Klicke dazu in der Galerie auf **„Eigenes Foto beitragen"**.

- **Sofort sichtbar, privat:** Deine Fotos erscheinen unmittelbar in deiner Galerie und sind nur für deinen Garten (Tenant) sichtbar. Du kannst eigene Fotos jederzeit wieder löschen (Mülleimer-Symbol auf dem Bild). Wurde ein Foto bereits von einem Platform-Admin für die Schädlingserkennung freigegeben, entfernt das Löschen auch den daraus berechneten Erkennungsvektor aus der Erkennungsbasis; dasselbe passiert automatisch, wenn du später deinen Account löschst.
- **Datenschutz:** Standortdaten (EXIF) werden beim Hochladen automatisch entfernt; die Bilder werden sicher im Object-Storage abgelegt.
- **Optional global:** Ein Platform-Admin kann besonders gute Aufnahmen für alle Nutzer freigeben — solche Bilder tragen dann das Kennzeichen **„Global"**.
- **Schädlingserkennung nur mit deiner Einwilligung:** Ein freigegebenes Foto fließt nur dann als Referenz in die Schädlingserkennung ein, wenn du die eigene Einwilligung **Foto-Beitrag zur Schädlingserkennung** (`pest_reference_contribution`, siehe [Datenschutz](privacy.md)) erteilt hast. Die Einwilligung **Foto-Beitrag zur Pflanzenerkennung** für Referenzfotos deiner Pflanzen genügt dafür nicht — hattest du nur sie erteilt, musst du für den Schädlingsindex neu einwilligen. In der Oberfläche gibt es dafür noch keinen eigenen Schalter; erteilen kannst du sie über die API, widerrufen unter Konto-Einstellungen → Datenschutz → Einwilligungen. Ohne sie bleibt das Foto global sichtbar, wird aber nicht für die Erkennung verwendet. Im Light-Modus werden Fotos nie für die Erkennung verwendet. Widerrufst du die Einwilligung später, betrifft das künftige Freigaben; einen schon berechneten Erkennungsvektor entfernst du, indem du das Foto löschst.
- **Aus der Erkennung übernehmen:** Hast du den Schädling über die [Foto-Erkennung](pest-detection.md) bestimmt, kannst du das aufgenommene Foto direkt im Erkennungs-Dialog per **„Dieses Foto zur Galerie hinzufügen"** übernehmen. (Das Erkennungs-Foto wird sonst aus Datenschutzgründen nicht gespeichert — es landet nur dann in der Galerie, wenn du das bewusst auslöst.)

Zusätzlich erscheinen in der Galerie automatisch deine **Inspektions-Fotos**: Fotos, die du bei einer [Inspektion](pest-management.md) aufgenommen und bei denen du diesen Schädling als erkannt eingetragen hast. Sie sind mit **„Aus Inspektion"** gekennzeichnet, schreibgeschützt (nur über die Inspektion selbst änderbar) und nur für deinen Garten sichtbar.

!!! note "Anonymer Modus"
    Im anonymen (Light-)Modus steht das Beitragen eigener Bilder nicht zur Verfügung, da kein persönlicher Garten existiert.

---

## Gegenmaßnahmen nach IPM-Hierarchie

Das [integrierte Pflanzenschutzmanagement (IPM)](pest-management.md) ordnet Maßnahmen nach dem Prinzip: erst vermeiden, dann beobachten, zuletzt eingreifen — und dabei so sanft wie möglich.

Die Gegenmaßnahmen auf der Detailseite sind deshalb in vier Gruppen geordnet. Beginne immer oben und greife nur dann auf die nächste Gruppe zurück, wenn die vorherigen Maßnahmen nicht ausreichen.

Unter jedem Behandlungsnamen steht eine kurze Erklärung, **wie die Maßnahme wirkt** — so erfasst du nicht nur den Namen, sondern auch den Nutzen auf einen Blick. Klicke auf den **Namen einer Behandlung** in der Gegenmaßnahmen-Liste, um zur [Behandlungs-Detailseite](treatment-detail.md) zu gelangen — dort findest du die vollständige Wirkweise, Dosierung, Karenzzeit und Sicherheitshinweise für genau dieses Mittel.

### 1. Kulturelle Maßnahmen

Das sind Maßnahmen, die du in deiner Pflege- und Anbaupraxis umsetzen kannst, ohne ein zusätzliches Mittel einzusetzen:

- Quarantäne neuer Pflanzen (2 Wochen getrennt aufstellen, bevor sie in den Bestand kommen)
- Befallene Pflanzenteile sofort entfernen und im Hausmüll entsorgen (nicht kompostieren)
- Standort anpassen: Temperatur oder Luftfeuchte so verändern, dass der Schädling schlechtere Bedingungen vorfindet
- Werkzeug und Töpfe vor der Wiederverwendung desinfizieren

### 2. Biologische Maßnahmen

Biologische Mittel setzen auf natürliche Wirkstoffe oder lebende Organismen:

- **Nützlinge** (z. B. Raubmilben gegen Spinnmilben, Schlupfwespen gegen die Gewächshaus-Weiße-Fliege) — sie erscheinen auch im Abschnitt [Passende Nützlinge](#passende-nuetzlinge) weiter unten
- **Neem-Öl** (Wirkstoff Azadirachtin) — hemmt Fraß und Reproduktion; wirkt auf Larven stärker als auf Adulttiere
- **Pyrethrin-Extrakte** (aus Chrysanthemen) — schnell abbaubar, auch für Nützlinge schädlich, daher nicht zusammen mit Nützlingsfreisetzen anwenden

!!! warning "Biologisch heißt nicht harmlos"
    Biologische Mittel tragen eine Karenzzeit (Pre-Harvest Interval, PHI), auch wenn sie meist kürzer ist als bei chemischen Mitteln. Trag die Behandlung immer im [IPM-System](pest-management.md) ein, damit Kamerplanter die Karenzzeit überwacht.

### 3. Mechanische Maßnahmen

Physikalische Methoden ohne Wirkstoffeinsatz:

- Schädlinge mit Wasser abspülen (Wasserstrahl von unten gegen Blattunterseiten)
- Gelbtafeln oder Blautafeln als Monitoring-Hilfsmittel und Massenfall
- Einzelne Blätter oder Triebe abschneiden und entfernen
- Insektenschutznetz bei Freilandanbau

### 4. Chemische Maßnahmen (letzter Ausweg)

Chemische Pflanzenschutzmittel sind wirksam, aber mit Vorsicht einzusetzen:

!!! danger "Chemische Mittel immer als letzten Ausweg"
    Chemische Mittel können Resistenzen fördern, Nützlinge töten und lange Karenzzeiten auslösen. Setze sie erst ein, wenn kulturelle, biologische und mechanische Maßnahmen keine ausreichende Wirkung gezeigt haben.

- Überprüfe vor dem Kauf die Zulassung des Mittels für deine Kultur und den Anwendungsbereich (Gewächshaus, Innenraum, Freiland)
- Halte die **Mischfolge / Wirkstoff-Rotation** ein: Kamerplanter warnt dich, wenn du denselben Wirkstoff zu häufig einsetzt (Resistenzmanagement, details im [IPM-System](pest-management.md))
- Trag die Behandlung mit Wirkstoff und Karenzzeit immer im IPM-System ein

**Karenzzeit (Pre-Harvest Interval, PHI)** gibt an, wie viele Tage nach der letzten Behandlung du mindestens warten musst, bevor du erntst. Kamerplanter berechnet das frühestmögliche Erntedatum automatisch und zeigt einen Hinweis, wenn die Karenzzeit noch läuft.

!!! note "Tooltip in der UI"
    In der Benutzeroberfläche erklärt ein Tooltip beim Hover über den Begriff „Karenzzeit" diese Definition direkt — du musst nichts nachschlagen.

---

## Passende Nützlinge {#passende-nuetzlinge}

Nützlinge (englisch: *beneficial insects* oder *beneficial organisms*) sind natürliche Fressfeinde des Schädlings. Sie sind das Herzstück der biologischen Bekämpfung und verursachen **keine Karenzzeit**.

!!! warning "Vor Nützlingsfreisetzung keine Spritzungen"
    Chemische und viele biologische Spritzungen töten auch Nützlinge. Warte mindestens 48–72 Stunden nach einer Spritzung, bevor du Nützlinge freisetzt — oder entscheide dich für eines der beiden Verfahren.

Die in der Detailseite aufgelisteten Nützlinge sind für genau diese Schädlingsart hinterlegt, nicht nur für ihre Gruppe. Pro Eintrag siehst du:

| Information | Beschreibung |
|------------|-------------|
| **Name** | Allgemeinname und Artname des Nützlings |
| **Wirkmechanismus** | Wie bekämpft er den Schädling? (Fraß, Parasitierung, Konkurrenz) |
| **Einsatztemperatur** | In welchem Temperaturbereich ist der Nützling aktiv und vermehrungsfähig? |
| **Bezugshinweis** | Nützlinge sind Lebewesen, die du über Fachhandel oder spezialisierte Anbieter bestellen kannst — der Betreiber hinterlegt hier optional Bezugshinweise |

!!! note "Kein Nützling angezeigt?"
    Dann ist für diese Art keiner hinterlegt. Das heißt nicht, dass es keinen natürlichen Gegenspieler gibt. Manche Paare fehlen mit Absicht: *Encarsia formosa* hilft gegen die Gewächshaus-Weiße-Fliege, befällt aber die Kohlmottenschildlaus nicht, und bei der Tabakmottenschildlaus widersprechen sich die Quellen. Dasselbe gilt für Marienkäfer gegen die Kohlmottenschildlaus.

    Marienkäfer, Florfliegen, Schwebfliegen und Raubmilben stehen für ganze Familien. Frag beim Kauf nach der Art, die zu deinem Schädling passt, zum Beispiel *Cryptolaemus montrouzieri* gegen die Zitrusschmierlaus.

Wenn du einen Nützling freisetzen möchtest, navigiere zu **Pflanzenschutz → Nützlinge** und klicke auf **Nützling freigesetzt**, um die Freisetzung zu dokumentieren.

---

## Vorbeugung & Monitoring

Dieser Abschnitt am Ende der Seite bündelt Tipps, die helfen, einen erneuten Befall zu verhindern, und erläutert, worauf du bei Routinekontrolle achten solltest.

### Vorbeugung

- Hygiene-Routine: regelmäßige Reinigung des Bereichs, Desinfektion von Scheren und Werkzeug
- Quarantäne für Neuzugänge
- Klimaoptimierung: viele Schädlinge mögen es warm und trocken (Spinnmilben) oder warm und feucht (Trauermücken); das Dampfdruckdefizit (VPD) und die Bodenfeuchte gezielt anpassen
- Fruchtfolge planen, wenn in Töpfen oder Beeten gewechselt wird

### Monitoring

Regelmäßige Inspektionen sind die beste Früherkennung. Kamerplanter generiert automatisch Inspektionsaufgaben — du kannst darüber hinaus jederzeit manuell eine [Befallskontrolle anlegen](pest-management.md).

!!! tip "Schädlingserkennungs-Scan als Ergänzung"
    Die [Schädlingserkennung per Foto](pest-detection.md) ist kein Ersatz für die eigene Sichtprüfung, aber ein nützlicher erster Hinweis. Nutze sie als Ergänzung zu deiner Routinekontrolle — besonders wenn du an einem Blatt etwas Ungewöhnliches siehst.

---

## Inspektion direkt anlegen

Auf der Detailseite findest du oben einen direkten Button **Inspektion anlegen**. Dieser öffnet das Inspektionsformular mit dem aktuellen Schädling bereits vorausgefüllt — du sparst dir die manuelle Auswahl aus der Schädlingsliste.

---

## Häufige Fragen

??? question "Woher stammen die Referenzbilder in der Galerie?"
    Die Referenzbilder werden vom Betreiber der Kamerplanter-Instanz aus lizenzierten Quellen beschafft und kuratiert. Automatisch werden Bilder aus GBIF und Wikimedia mit den Lizenzen CC0 und CC-BY gesammelt; der Platform-Admin prüft sie im Sichttest und wählt ungeeignete Bilder ab. Du siehst als normaler Nutzer nur aktive, geprüfte Bilder.

??? question "Was ist der Unterschied zwischen einem chemischen und einem biologischen Mittel?"
    **Biologische Mittel** enthalten natürliche Wirkstoffe (z. B. Azadirachtin aus Neem-Samen) oder lebende Organismen (Nützlinge). Sie sind in der Regel schneller abbaubar und haben kürzere Karenzzeiten, können aber trotzdem Auswirkungen auf andere Nützlinge haben. **Chemische Mittel** sind synthetisch und oft breiter wirksam, haben aber längere Karenzzeiten und ein höheres Resistenzrisiko.

??? question "Warum sehe ich manche Gegenmaßnahmen nicht?"
    Nicht jede Maßnahme ist für jeden Schädling relevant. Die Detailseite zeigt nur Maßnahmen, die für diesen Schädling in den Stammdaten hinterlegt sind. Wenn eine Gruppe fehlt, gibt es schlicht keine passende Empfehlung für diesen Schädling in dieser Kategorie.

??? question "Die Galerie ist leer — ist das ein Fehler?"
    Nein. Eine frisch eingerichtete Instanz enthält noch keine Referenzbilder. Der Betreiber befüllt die Galerie schrittweise. Du kannst alle anderen Funktionen der Detailseite (Steckbrief, Gegenmaßnahmen, Nützlinge) sofort nutzen.

??? question "Kann ich selbst Referenzbilder hochladen?"
    Das Hinzufügen von Referenzbildern ist dem Platform-Admin vorbehalten. Als regulärer Nutzer kannst du aber über die [Pflanzenfoto-Galerie](plant-photos.md) Fotos zu deinen eigenen Pflanzen speichern.

??? question "Was bedeutet „Karenzzeit" genau?"
    Die **Karenzzeit** (Pre-Harvest Interval, PHI) ist die Mindestwartezeit zwischen der letzten Anwendung eines Pflanzenschutzmittels und der Ernte. Sie schützt dich und andere vor Rückständen im Erntegut. Kamerplanter überwacht die Karenzzeit automatisch und sperrt die Ernte, solange sie läuft.

---

## Siehe auch

- [Integrierter Pflanzenschutz (IPM)](pest-management.md) — Inspektionen anlegen, Behandlungen erfassen, Karenzzeiten überwachen
- [Behandlungs-Detailseite](treatment-detail.md) — Wirkweise, Dosierung, Karenzzeit und Sicherheitshinweise für ein konkretes Mittel
- [Schädlingserkennung per Foto](pest-detection.md) — Foto hochladen und Schädling einschätzen lassen
- [Ernte](harvest.md) — Wie Karenzzeiten die Ernte beeinflussen
- [Umgebungssteuerung](actuator-control.md) — Klimabedingungen optimieren, um Schädlingsbefall vorzubeugen
