# Erntefenster und Phasendauern von dreizehn Gemüsearten — Recherche (#3402)

| Feld | Wert |
|------|------|
| Datum | 2026-12-29 |
| Bezug | GitHub #3402; REQ-003 „Artabweichungen an der Bindung“; `species.yaml` → `phase_entry_overrides` |
| Gegenstand | Tage je Phase und Beginn der Ernte für die dreizehn Arten aus F-35 (#3152), die Speisezwiebel eingeschlossen |
| Methode | Erste Quelle ist der Steckbrief (`spec/knowledge/plants/`), dazu mindestens zwei voneinander unabhängige externe. Nur abgerufene und gelesene Seiten zählen. Weichen Quellen ab, steht der gewählte Mittelwert mit Begründung da. Ohne drei Quellen keine Änderung. |
| Status | Umgesetzt: Dauern, Ernteerlaubnis und Erntebeginn innerhalb der Phase (`harvest_from_day`, §3) |

Tage zählen ab Aussaat. „Vorlage“ ist der bisherige Wert der gemeinsamen Sequenz. Schreibweise der Phasen:
Keimung / Jungpflanze / vegetativ / Ernte.

## 1. Ergebnis je Art

| Art | Steckbrief (§2.1) | Externe Angaben | Vorlage: Ernte ab | Gewählt | Ernte ab |
|-----|-------------------|-----------------|-------------------|---------|----------|
| Radieschen | 3–7 / 7–10 / 14–21 / 3–7; gesamt 22–35 | [U1] 25–45 Tage ab Saat; [J1] ab 3–4 Wochen, nur wenige Tage in bestem Zustand; [F] 35–40 gesamt | Tag 51, 30 Tage | 5 / 8 / 15 / 7 | **Tag 28**, 7 Tage |
| Rucola | 3–7 / 7–14 / 14–35 (Ernte) | [R1] 4–6 Wochen nach Saat, dann ein bis zwei Monate; [W1] ab 3–4 Wochen; [H1] junge Blätter 21–28, ausgewachsen 40 Tage | Tag 51 | 5 / 9 / 14 / 30 (Vorlage) | **Tag 28** |
| Spinat | 7–14 / 14–21 / 21–35 (Ernte) | [M1] 28–55 Tage ab Saat; [R2] junge Blätter ab einem Monat, ausgewachsen zwei Monate; [J2] junge Blätter 3–5 Wochen; [F] 60–70 gesamt | Tag 51 | 7 / 14 (Vorlage) / 14 / 30 (Vorlage) | **Tag 35** |
| Knollenfenchel | 7–14 / 14–21 / 42–70 / 14–21 | [R3] drei bis vier Monate, Miniknollen ab sechs Wochen; [W2] Sorten 75–90 Tage; [U2] 60–90 Tage | Tag 51 | 10 / 18 / 56 / 21 | **Tag 84** |
| Speisezwiebel | 7–14 / 21–42 / 28–56 / 28–56 / 14–21 (Einzug) | [U3] Bulben 100–120 Tage, Auflauf 2–3 Wochen; [M2] 85–120; [J3] Ernte, wenn die Hälfte des Laubs umknickt; [F] 150 | nie im ersten Jahr | 14 / 28 / 96 | **Tag 120**, bis 138 (§3) |
| Stangensellerie | 14–21 / 28–42 + 28–42 / 56–84 / 42–63 / 14–28 | [J4] Anzucht 10–12 Wochen, Auflauf 2–3 Wochen; [J5] danach 80–84 Tage; [R4] Auspflanzen nach etwa zehn Wochen; [F] 125–180 gesamt | Tag 35, Ende 125 | 18 / 56 / 105 | **Tag 155**, bis 179 (§3) |
| Knollensellerie | 14–28 / 42–56 / 60–90 / 60–90; gesamt 180–200 | [J4] wie oben; [R5] mindestens sechs Monate, Saat im März; [G1] Frühjahrssaat, Ernte ab Ende September; abweichend [H2] 110–120 Tage | Tag 35, Ende 125 | 21 / 56 / 125 | **Tag 190**, bis 202 (§3) |
| Kopfkohl | 4–7 / 21–35 / 35–56 / 21–42 + Lagerung | [M3] Anzucht 4–6 Wochen, dann 60–90 Tage, Köpfe halten 2–4 Wochen im Beet; [U4] Anzucht 6–7 Wochen, Sorten 55–100 Tage; [J6] Anzucht 4–6 Wochen; [F] 165 gesamt | Tag 35, Ende 125 | 7 / 35 / 105 | **Tag 105**, bis 147 (§3) |
| Kohlrabi | 5–10 / 14–21 / 30–60 | [R6] Baby-Knollen ab sechs, volle Größe nach etwa zwölf Wochen; [J7] Sorten 35–49, Lagersorten 80–84 Tage ab Direktsaat; [U5] Sorten 40–60 Tage, größere Knollen holzig | Tag 35, Ende 125 | 14 / 21 (Vorlage) / 49 | **Tag 49**, bis 84 (§3) |

## 2. Geprüft, Dauern unverändert

| Art | Steckbrief | Externe Angaben | Vorlage | Entscheidung |
|-----|------------|-----------------|---------|--------------|
| Kopfsalat | Ernte ab Tag 40–76, Pflücksalat früher | [M4] 40–80 Tage; [I1] Pflücksalat 50–60, Buttersalat 60–70; [R7] Pflücksalat 4–6, Kopfsalat 10–14 Wochen; [F] 75–105 | Ernte ab Tag 51 | Tag 51 liegt in der Mitte; Pflück- und Kopfsalat sind eine Art, ein früherer Wert wäre für Köpfe falsch |
| Koriander (Blatt) | Ernte ab Tag 21–35 | [W3] Blätter 45–80 Tage; [H3] 60–75, erste Blätter ab 15–20 cm Höhe; [R8] ab zehn Wochen; [I2] Sorte ‚Leisure‘ 28–40 | Ernte ab Tag 51 | Die Quellen streuen von 28 bis 70 Tagen; Tag 51 ist eine vertretbare Mitte. Der Steckbrief liegt früher (§4) |
| Möhre | 10–21 / 14–21 / 50–80 / 14–42 | [U6] 70–100 Tage; [M5] 65–75; [R9] 12–16 Wochen; [J8] Erntefenster rund drei Wochen; [F] 100–150 | Ende Tag 125 | Das Ende passt; falsch war nur der Erntebeginn (§3) |
| Rote Bete | 10–14 / 14–21 / 35–60 / 14–30 | [U7] 60–80 Tage; [M6] 50–60; [R10] meist 50–60; [I3] rund 60; [F] 70–90 | Ende Tag 125 | Eine kürzere Phase schlösse die Ernte, obwohl die Rübe bis zum Frost im Beet bleiben kann; falsch war nur der Erntebeginn (§3) |

## 3. Erntebeginn der sieben Zweijährigen

Bei diesen Arten ist `vegetative` die einzige Erntephase des ersten Jahres. Der Erntebeginn liegt mitten
in dieser Phase und steht deshalb als `harvest_from_day` an der Bindung (Betreiberentscheidung 2026-12-29).

Gewählt ist die Mitte des belegten Bereichs für den Erntebeginn. Rechnung: `harvest_from_day` = gewählter Tag ab Aussaat
− wirksame Dauer der Keimung − wirksame Dauer der Jungpflanze.

| Art | Erntebeginn belegt | Mitte | Rechnung | `harvest_from_day` | Vegetative Phase | Erntefenster laut Plan |
|-----|--------------------|-------|----------|--------------------|------------------|--------------|
| Kohlrabi | Tag 42–56 | 49 | 49 − 14 − 21 | 14 | 49 Tage | Tag 49–84 |
| Rote Bete | Tag 50–60 | 55 | 55 − 14 − 21 | 20 | 90 Tage | Tag 55–125 |
| Möhre | Tag 65–75 (Bundmöhre ab 60) | 70 | 70 − 14 − 21 | 35 | 90 Tage | Tag 70–125 |
| Kopfkohl | Tag 100–110 | 105 | 105 − 7 − 35 | 63 | 105 Tage | Tag 105–147 |
| Speisezwiebel | Tag 100–120 [U3], 85–120 [M2] | 120 (oberes Ende) | 120 − 14 − 28 | 78 | 96 Tage | Tag 120–138 |
| Stangensellerie | Tag 150–160 | 155 | 155 − 18 − 56 | 81 | 105 Tage | Tag 155–179 |
| Knollensellerie | Tag 180–200 | 190 | 190 − 21 − 56 | 113 | 125 Tage | Tag 190–202 |

**Speisezwiebel:** Gewählt ist nicht die Mitte, sondern das obere Ende: Geerntet wird, wenn das Laub umknickt [J3], und
der Auflauf dauert bis zu drei Wochen [U3]. Die vegetative Phase umfasst auch den Einzug des Laubs, für den der
Steckbrief 14–21 Tage nennt (Mitte 17,5, gerundet 18): 78 + 18 = 96 Tage. Ihre Vorlage `biennial_vernalization` erlaubt
in `vegetative` keine Ernte; die Erlaubnis steht deshalb an der Bindung (Betreiberentscheidung 2026-12-29).

**Ende des Fensters:** Mit dem Ende der vegetativen Dauer ist die nächste Phase (`dormancy`) fällig. Die Anwendung
wechselt nicht von selbst; der Erntehinweis bleibt, bis der Nutzer die Phase wechselt oder die Pflanze entfernt. Für
Kohlrabi passt der geplante Termin: Tag 42–56 ist die Spanne, in der die Ernte **beginnt**, nicht ihr Ende. Tag 84
entspricht der vollen Größe nach zwölf Wochen [R6] und den Lagersorten [J7]; größere Knollen verholzen [U5]. Bei
Knollensellerie sind zwölf Tage geplant, passend zur Erntephase des Steckbriefs (1–14 Tage).

Alle Tage ab Aussaat, auch in §1, gelten für einen Nutzer, der jede Phase an ihrem Termin wechselt. Radieschen, Rucola,
Spinat und Knollenfenchel werden erst erntereif, wenn er die Erntephase setzt.

`dormancy` ist bei keiner der sieben Arten Erntephase: Sie stellt Pflege und Gießabstand auf Winterruhe um, und die
Ernte hinge an einem Phasenwechsel durch den Nutzer. Sechs Steckbriefe nennen ohnehin `dormancy_required: false`. Die
Zwiebel hat eine echte Knollenruhe; sie beginnt nach dem Einzug, also nach dem Erntefenster.

## 4. Abweichungen vom Steckbrief

- **Rucola:** Der Steckbrief erlaubt die Ernte mit Beginn der Blattentwicklung (Tag 10–21); keine externe Quelle nennt
  weniger als 21 Tage. Gewählt ist Tag 28. Die Blattphase des Steckbriefs ist in der Vorlage geteilt (`vegetative` bis
  zur pflückbaren Größe, `ripening` als Ernte).
- **Koriander:** Der Steckbrief öffnet ab Tag 21–35, die externen Quellen überwiegend später. Vorlage behalten.
- **Spinat:** Der Steckbrief öffnet mit der Rosette (Tag 21–35); gewählt ist das obere Ende.
- **Speisezwiebel:** Die Phasentabelle endet mit „Reife / Einzug“ (Ernte erlaubt) und nennt die Ruhe nur im Kopfteil. Die
  Vorlage hat keine eigene Einzugsphase; der Einzug zählt deshalb zu `vegetative` (§3). Zwiebeln aus Steckzwiebeln sind
  früher reif; für sie wird die Startphase beim Anlegen gewählt.
- **Stangensellerie:** Der Steckbrief beschreibt Stangen- und Knollensellerie gemeinsam; seine Phase „Knollenentwicklung“
  gilt nicht für Stangensellerie.

Die Steckbriefe wurden nicht geändert.

## 5. Quellen

Die Quelle [F] nennt Längen der Entwicklungsabschnitte im Feldanbau, meist ab Pflanzung oder Saat im Mittelmeerraum, und
stützt nur die Gesamtdauer. Seiten derselben Einrichtung zählen je Art als eine Quelle.

- [F] FAO Irrigation and Drainage Paper 56, Kapitel 6, Tabelle 11: <https://www.fao.org/4/x0490e/x0490e0b.htm>
- [G1] BBC Gardeners' World — How to grow celeriac: <https://www.gardenersworld.com/how-to/grow-plants/how-to-grow-celeriac/>
- [H1] Harvest to Table — How to Grow Arugula: <https://harvesttotable.com/how-to-grow-arugula/>
- [H2] Harvest to Table — How to Grow Celeriac: <https://harvesttotable.com/how_to_grow_celeriac/>
- [H3] Harvest to Table — Coriander and Cilantro: <https://harvesttotable.com/how_to_grow_coriander_and_cila/>
- [I1] University of Illinois Extension — Lettuce: <https://extension.illinois.edu/gardening/lettuce>
- [I2] University of Illinois Extension — Cilantro: <https://extension.illinois.edu/herbs/cilantro>
- [I3] University of Illinois Extension — Beet: <https://extension.illinois.edu/gardening/beet>
- [J1] Johnny's Selected Seeds — Radishes: <https://www.johnnyseeds.com/growers-library/vegetables/radishes/radishes-key-growing-information.html>
- [J2] Johnny's — Spinach: <https://www.johnnyseeds.com/growers-library/vegetables/spinach/spinach-key-growing-information.html>
- [J3] Johnny's — Onions: <https://www.johnnyseeds.com/growers-library/vegetables/onions/onions-key-growing-information.html>
- [J4] Johnny's — Celery & Celeriac: <https://www.johnnyseeds.com/growers-library/vegetables/celery-and-celeriac/celery-and-celeriac-key-growing-information.html>
- [J5] Johnny's — Sortiment Celery (Tage ab Pflanzung): <https://www.johnnyseeds.com/vegetables/celery-and-celeriac/celery/>
- [J6] Johnny's — Cabbage: <https://www.johnnyseeds.com/growers-library/vegetables/cabbage/cabbage-key-growing-information.html>
- [J7] Johnny's — Sortiment Kohlrabi (Tage ab Direktsaat): <https://www.johnnyseeds.com/vegetables/kohlrabi/>
- [J8] Johnny's — Carrots: <https://www.johnnyseeds.com/growers-library/vegetables/carrots/carrots-key-growing-information.html>
- [M1] University of Maryland Extension — Spinach: <https://extension.umd.edu/resource/growing-spinach-home-garden>
- [M2] University of Maryland Extension — Onions: <https://extension.umd.edu/resource/growing-onions-home-garden>
- [M3] University of Maryland Extension — Cabbage: <https://extension.umd.edu/resource/growing-cabbage-home-garden>
- [M4] University of Maryland Extension — Lettuce: <https://extension.umd.edu/resource/growing-lettuce-home-garden>
- [M5] University of Maryland Extension — Carrots: <https://extension.umd.edu/resource/growing-carrots-home-garden>
- [M6] University of Maryland Extension — Beets: <https://extension.umd.edu/resource/growing-beets-home-garden>
- [R1]–[R10] Royal Horticultural Society, Grow your own: [R1] <https://www.rhs.org.uk/vegetables/rocket/grow-your-own>,
  [R2] <https://www.rhs.org.uk/vegetables/spinach/grow-your-own>,
  [R3] <https://www.rhs.org.uk/vegetables/florence-fennel/grow-your-own>,
  [R4] <https://www.rhs.org.uk/vegetables/celery/grow-your-own>,
  [R5] <https://www.rhs.org.uk/vegetables/celeriac/grow-your-own>,
  [R6] <https://www.rhs.org.uk/vegetables/kohl-rabi/grow-your-own>,
  [R7] <https://www.rhs.org.uk/vegetables/lettuce/grow-your-own>,
  [R8] <https://www.rhs.org.uk/herbs/coriander/grow-your-own>,
  [R9] <https://www.rhs.org.uk/vegetables/carrots/grow-your-own>,
  [R10] <https://www.rhs.org.uk/vegetables/beetroot/grow-your-own>
- [U1]–[U7] Utah State University Extension, „… in the Garden“:
  [U1] <https://extension.usu.edu/yardandgarden/research/radishes-in-the-garden>,
  [U2] <https://extension.usu.edu/yardandgarden/research/fennel-in-the-garden>,
  [U3] <https://extension.usu.edu/yardandgarden/research/onions-in-the-garden>,
  [U4] <https://extension.usu.edu/yardandgarden/research/cabbage-in-the-garden>,
  [U5] <https://extension.usu.edu/yardandgarden/research/kohlrabi-in-the-garden>,
  [U6] <https://extension.usu.edu/yardandgarden/research/carrots-in-the-garden>,
  [U7] <https://extension.usu.edu/yardandgarden/research/beets-in-the-garden>
- [W1] University of Wisconsin Horticulture — Arugula: <https://hort.extension.wisc.edu/articles/arugula/>
- [W2] University of Wisconsin Horticulture — Fennel: <https://hort.extension.wisc.edu/articles/fennel-foeniculum-vulgare/>
- [W3] University of Wisconsin Horticulture — Cilantro: <https://hort.extension.wisc.edu/articles/cilantro-coriander-coriandrum-sativum/>
