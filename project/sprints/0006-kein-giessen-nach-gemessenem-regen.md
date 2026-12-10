---
number: 6
status: planned
started: null
ended: null
value_statement: Wer einen Regenmesser angebunden hat, wird nach bis zum morgendlichen Versand gemessenem Regen, der den Wasserbedarf deckt, nicht mehr ans Gießen erinnert – auch wenn die Prognose trocken war; die Erinnerung ist mit Vermerk verschoben.
artifact_ref: null
last_commit: null
roadmap_items: [R-27]
features: [F-28, F-29, F-31, F-30]
---

## Goal

Hat es geregnet, obwohl die Prognose trocken war, rät Kamerplanter heute
trotzdem zum Gießen: Der Gießbedarf kennt nur die Prognose und nur den
laufenden Tag. Nach diesem Sprint liefert ein Regenmesser über Home Assistant
die gemessene Tagessumme neben der Prognose (F-28), der Gießbedarf wird zu
einer mehrtägigen Bodenwasser-Bilanz, die den Regen der Vortage kennt (F-29),
die Standort-Detailseite zeigt Bilanz und gemessenen Regen (F-31), und eine
Gießerinnerung wird nach deckendem, bis zum morgendlichen Versand gemessenem
Regen mit Vermerk verschoben statt ausgelöst; der Nutzer kann sie zurückholen
(F-30) (R-27, Issue #3002). Der Kulturkoeffizient der Bilanz richtet sich
künftig nach Pflanzentyp und Saisonstufe (F-36, Issue #3160).

**Der Wertsatz ist vom Betreiber in der dritten Runde enger gefasst
(2026-12-10).** Er gilt für Regen, der bis zum morgendlichen Versand der
Erinnerungen gemessen ist; Regen nach dem Versand erreicht die Erinnerung des
Tages nicht mehr und ist ausdrücklich nicht Teil des Sprints (bekannte
Grenze). Der Halbsatz „und lässt sich zurückholen“ ist seit der zweiten Runde
gestrichen; das Zurückholen bleibt Abnahmekriterium von F-30 (`acceptance-2`).
Nach dem Start ist der Satz nicht mehr änderbar.

**Der Sprint ist nicht startbar, solange F-36 `draft` ist.** Der Betreiber hat
in der dritten Runde ein neues Feature unter R-27 in diesen Sprint gelegt:
F-36, Kulturkoeffizient nach Pflanzentyp und Saisonstufe
([`species-kc-plant-type-stage`](../features/species-kc-plant-type-stage.md)).
F-29 setzt es voraus. Die Zuordnung Wachstumsphase → Saisonstufe ist seit der
vierten Runde entschieden (unten); F-36 ist trotzdem `draft`: Der Konsistenzlauf
vom 2026-12-10 gegen `c84e729de` lässt keinen Gate-Blocker, findet aber fünf
Klauseln ohne eindeutiges Soll-Ergebnis, zwei davon hängen an Punkten, zu denen
der Betreiber nicht gefragt wurde (Löschen des Pflanzentyps und „keiner
passt“; Grundmenge der Steckbriefe). PR #3253, die zweite Voraussetzung von
F-36, ist seit dem 2026-12-10 gemergt (`20eb4e2a7`).
Ein `draft`-Feature, das sein Gate nicht bestanden hat, wird nicht in die
Feature-Liste eines Sprints gezogen (`sprint-plan`; so wurde F-29 bis zur
zweiten Runde geführt). F-36 steht deshalb **nicht** in `features` und trägt
`sprint: null`; es kommt über `sprint-plan` in die Liste, sobald es `ready`
ist. Bis dahin darf kein Feature dieses Sprints gestartet werden: Ein Start
von F-28 über `sprint-execute` würde den Sprint automatisch befördern und den
Wertsatz einfrieren, während die Kette F-36 → F-29 → F-31 → F-30 noch an
F-36 hängt.

Umsetzungsreihenfolge: **F-28 → F-36 → F-29 → F-31 → F-30**, seriell (F-36
erst nach `ready` und nach dem Merge von PR #3253). Begründung aus den
Abhängigkeiten der Feature-Dateien:

- F-28 hängt von keinem der anderen ab und liefert den gemessenen Regen als
  eigenen Datensatz neben der Prognose sowie die Auswahl je Feld für den
  heutigen Bedarf.
- F-36 hängt von keinem der anderen ab, aber von PR #3253 (Kc-Tabelle je
  Pflanzentyp, Issue #3160). Die Zuordnung Phase → Saisonstufe ist entschieden
  (vierte Runde); das Review ist nach `spec/analysis/` zu schreiben und seine
  FAO-56-Zahlen sind an der Quelle zu prüfen (F-36 `acceptance-1`, `-3`). Es
  liefert den Kc, mit dem F-29 rechnet.
- F-29 verwendet diese Auswahl in der mehrtägigen Bilanz weiter und liefert
  Speicherstand, Vorausrechnung und Herkunft des Regens je Tag. Vor dem
  ersten Code steht sein `acceptance-1`: Review, Bestätigung der Parameter
  durch den Betreiber und der Spec-Text in REQ-037.
- F-31 zeigt, was F-29 je Tag festhält, und braucht dessen Lese-Daten.
- F-30 steht zuletzt: Es liest das Zieldatum aus der Bilanz und trägt die
  ganze Kette.

Der value-verifizierende Nachweis ist **F-30 `acceptance-1`**: Für einen
Standort mit gebundenem Regenmesser, trockener Prognose und bis zum
morgendlichen Versand gemessenem Regen, der den Bedarf deckt, ist die
Gießerinnerung nach dem Lauf der Kette
(Home Assistant → gemessener Datensatz → Bilanz → Aufgabe) verschoben und
trägt den Vermerk; Dashboard und Benachrichtigung melden sie nicht als
fällig. Das Kriterium liegt im letzten Feature der Kette und ist nur prüfbar,
wenn F-28 und F-29 im selben Sprint landen. Für Runs mit Gießplan weist erst
F-30 `acceptance-8` dasselbe nach; das Zurückholen deckt `acceptance-2`.

Betreiberentscheidungen vom 2026-11-27 (abends, Issue #3002), in den
Feature-Dateien eingearbeitet:

- **F-28:** Die Tagessumme bildet ein Helfer in Home Assistant; Kamerplanter
  liest einen Tageswert und summiert nicht. Home Assistant ist die einzige
  Regenquelle.
- **F-29:** Gießen füllt den Speicher (nach Menge, ohne Menge vollständig).
  Regen zählt unter Glas oder Dach nicht; die Vorgabe richtet sich nach dem
  Standorttyp und ist je Ort überschreibbar. Die Schwelle ist ein Anteil der
  Kapazität aus dem Review. Erdlose Kultur ist ausgeschlossen. Ein Wert
  innerhalb der Spannen dreier Quellen gilt als belegt.
- **F-30:** Dieselbe Aufgabe wird umterminiert. Schon gesendete
  Überfälligkeitsmeldungen werden erledigt, ohne die Stufe zurückzusetzen.
  Die Gießplan-Aufgaben der Runs gehören dazu.

Betreiberentscheidungen vom 2026-12-10 (erste Runde): Sprint 6 wird mit R-27
geplant und bleibt `planned`. F-15 (R-19) zieht als offener Übertrag aus
Sprint 5 mit — ersetzt durch die zweite Runde.

Betreiberentscheidungen vom 2026-12-10 (zweite Runde):

- **F-15 fährt nicht in Sprint 6 mit.** Es liegt in einem eigenen Sprint 7,
  der nur F-15 enthält (`0007-garten-von-500-mib-exportieren-und-importieren.md`),
  damit Sprint 6 nicht vom verschobenen Handlauf abhängt. F-15 und R-19 sind
  aus den Listen dieses Sprints genommen; R-19 zielt auf Sprint 7.
- **Der Wertsatz ist bestätigt**, ohne den Halbsatz zum Zurückholen (oben).
- **F-29 folgt dem agrarbiologischen Review:** Kübel, Töpfe und Zelte stehen
  im Rückfall (Tagesbilanz), nicht in der ersten Stufe; die Liste der
  ausgeschlossenen Substrate ist die des Reviews, `coco` ist nicht
  ausgeschlossen; ausgeschlossene Orte fallen auf die Tagesbilanz zurück; die
  Parameter des Reviews, wie die Feature-Datei sie führt (einschließlich der
  Schwelle 0,40), sind bestätigt. Ob die zwölf Kriterien geteilt werden, ist
  nicht beantwortet; sie bleiben zusammen.
- **R-28 / F-35 (vorzeitiges Schossen)** bekommen einen eigenen Sprint nach
  Sprint 6 und gehören nicht in diesen.

Betreiberentscheidungen vom 2026-12-10 (dritte Runde), in den Feature-Dateien
eingearbeitet:

- **Wertsatz enger gefasst** (oben): „bis zum morgendlichen Versand gemessen“.
  Regen nach dem Versand ist ausdrücklich nicht Teil des Sprints.
- **F-30, Zieldatum:** Ohne Bodenspeicher (Rückfall auf die Tagesbilanz) oder
  ohne Bedarfstag im Dreitage-Horizont wandert die Erinnerung auf morgen und
  wird täglich mit der neuen Tagesbilanz neu bewertet (`acceptance-4`). Die
  Verschiebung gilt auch für Aufgaben aus dem täglichen Sicherheitsnetz der
  Bedarfsberechnung (`acceptance-9`). Die Prognoseregel aus REQ-005 (Gießpause
  bei mehr als 5 mm vorhergesagtem Regen, Review-Befund G-010) wird in der
  Spec gestrichen und nicht gebaut (`acceptance-3`).
- **F-28:** Ein zweiter Helfer „Regen gestern“ wird morgens gelesen
  (`acceptance-8`). Für den Helfer genügt die Einheit Millimeter; eine
  fehlende oder andere `device_class` ist nur ein Hinweis (`acceptance-2`).
  Der Mandanten-Export trägt die gebundenen Entitäts-IDs; nach einem Import in
  eine andere Installation bleibt die Bindung ohne Freigabe wirkungslos statt
  verloren (`acceptance-9`).
- **F-31:** Die Schwelle von 10 mm ist bestätigt, und damit ausdrücklich die
  übrigen Parameter des Reviews einschließlich „Balkon zählt nicht“.
- **F-29** behält zwölf Kriterien. **Neues Feature F-36** unter R-27 in diesem
  Sprint: Pflanzentyp an der Art (mit Pflege der rund 210 Steckbriefe), eine
  entschiedene Zuordnung Phase → Saisonstufe und die Übergabe von Typ und
  Stufe an `resolve_kc`. F-29 setzt F-36 voraus.

Betreiberentscheidungen vom 2026-12-10 (vierte Runde), in den Feature-Dateien
eingearbeitet; sie ersetzen, wo sie abweichen, die dritte Runde:

- **F-36:** Die Zuordnung Phase → Saisonstufe gilt nach der Kernrolle der
  Phase (`core_phase()`), als Vertrag in REQ-037. Ruhephasen haben keine Stufe
  und keinen Typ-Kc. `late` rechnet mit dem Mittel aus `mid` und `late`; eine
  fehlende oder unbekannte Phase rechnet mit `mid` und wird am Bedarfsdatensatz
  vermerkt, nie mit einem niedrigeren Wert. Drei neue Pflanzentypen
  (Kürbisgewächse, Hülsenfrüchte, Erdbeere), deren Werte vor der Übernahme an
  FAO-56 Tabelle 12 abzulesen sind. Zelt und Indoor nutzen die Typ-Tabelle
  nicht; Kübel im Freiland rechnen mit dem Vermerk „Freiland-Kc“. Unbelegte
  Zeilen bleiben und sind gekennzeichnet. Ein Vorrang des Phasen-Kc wird nicht
  gebaut. Das Anforderungs-Gate ist übersteuert. Die FAO-56-Zahlen des Reviews
  stammen aus dem Gedächtnis des Reviewers und sind nicht an der Quelle geprüft.
- **F-29:** Im Rückfall zählen die Summe des abgeschlossenen Vortags („Regen
  gestern“) und der bis zum Versand am laufenden Tag gemessene Regen zusammen.
  Ein frischer Messwert entscheidet allein; die Prognose zählt nur ohne
  Messwert (`acceptance-4`).
- **F-30:** Verschoben wird, wann immer die Bilanz keinen Bedarf zeigt, gleich
  aus welchem Grund; der Vermerk nennt Regenmenge und Messtag nur, wenn
  gemessener Regen beigetragen hat, sonst „Boden noch ausreichend feucht“
  (`acceptance-3`). Der Versand am Morgen ist hinter Regen-Abruf und
  Bedarfsberechnung gekettet, mit einer Zeitgrenze als Sicherheitsnetz
  (`acceptance-9`). Regen verschiebt keine Düngegabe: nur reine Gießaufgaben,
  bei Mehrkanal-Runs je Aufgabe (`acceptance-8`). Der Hinweis „Es regnet —
  Gießen wahrscheinlich nicht nötig“ aus REQ-005 entfällt; der Vermerk der
  Verschiebung ersetzt ihn.
- **F-28:** Lässt sich die Einheit nicht feststellen, wird mit Hinweis
  gebunden; eine erkennbar andere Einheit (Zoll) wird mit 422 abgelehnt;
  bestehende Bindungen werden beim Speichern genauso geprüft (`acceptance-2`).
  Nach einem Import ohne Freigabe bleibt die Bindung erhalten, der Abruf zählt
  als fehlgeschlagen, der Standort zeigt „Freigabe fehlt“; nach der Freigabe
  wirkt sie ohne neues Binden (`acceptance-9`).
- **F-31:** Verglichen wird mit dem gespeicherten letzten Prognoseabruf des
  Tages; das Widget nennt dessen Uhrzeit (`acceptance-4`).

Festlegungen der Planung vom 2026-12-10, nicht vom Betreiber entschieden und
vor dem Start des jeweiligen Features widerrufbar (Einzelheiten unter „Offene
Punkte“ der Feature-Dateien): F-28 `acceptance-7` gilt für einen
Messdatensatz, der nur Regen trägt; das Widget kennzeichnet Regen, der nicht
zählt, als nicht angerechnet, und F-31 zieht REQ-037 nach (`acceptance-6`);
Vermerk und Zurückholen im Pflege-Widget sind aus F-30 genommen und gehören
in F-24; die Gießplan-Aufgabe eines Runs wird ohne zweite Aufgabe am Zieltag
verschoben (F-30 `acceptance-8`; seit der vierten Runde je Aufgabe, also je
Kanal, und nur reine Gießaufgaben). Neu aus der vierten Runde und vom
Betreiber vor dem Start von F-30 `acceptance-3` zu bestätigen: Die Planung
liest „wann immer die Bilanz keinen Bedarf zeigt“ so, dass auch
vorhergesagter Regen verschiebt, wo kein Messwert vorliegt. Das steht gegen
den Wortlaut von „Out of scope“ („Gießpause nach Prognose … wird nicht
gebaut“); gestrichen bleibt die eigene Regel aus REQ-005, die Bilanz rechnet
die Prognose wie bisher ein.

## Features

- [F-28](../features/site-rain-sensor.md) — status: ready
- [F-29](../features/soil-water-balance.md) — status: ready
- [F-31](../features/water-balance-widget.md) — status: ready
- [F-30](../features/rain-deferred-watering-reminder.md) — status: ready

## Out of scope

- F-35 / R-28 (vorzeitiges Schossen, Issue #3152) — vom Betreiber am 2026-12-10 bestätigt (`mvp: true`); eigener Sprint nach Sprint 6, noch nicht angelegt.
- F-15 / R-19 (Handlauf mit rund 500 MiB) — eigener Sprint 7.
- Die Kc-Tabelle selbst (PR #3253, Issue #3160) — eigener PR außerhalb dieses Sprints und Voraussetzung von F-36.
- Regen nach dem morgendlichen Versand der Erinnerungen — bekannte Grenze (Betreiberentscheidung 2026-12-10, dritte Runde): Die Erinnerung des Tages ist dann schon versendet.
- Vermerk und Zurückholen im Pflege-Widget (F-24, R-21) — F-24 ist `draft` und ohne Sprint.
- Gießpause nach Prognose (REQ-005, mehr als 5 mm vorhergesagter Regen; Review-Befund G-010) — wird nicht gebaut; die Regel wird in REQ-005 gestrichen (Spec-Nacharbeit aus F-30 `acceptance-3`).
- Ein Bilanz-Widget auf dem Dashboard — F-31 baut nur das Widget der Standort-Detailseite.
- Andere Regenquellen als Home Assistant und ein Summieren von Einzelmessungen in Kamerplanter.
- Bodenwasser-Bilanz für erdlose Kultur.

## Risks

- **F-36 ist `draft` — der Sprint ist nicht startbar.** Die Zuordnung Wachstumsphase → Saisonstufe ist entschieden (vierte Runde). Der Konsistenzlauf gegen `c84e729de` lässt keinen Gate-Blocker, aber fünf Klauseln ohne eindeutiges Soll (`acceptance-1`, `-2`, `-4`, `-7`, `-8`); zwei brauchen den Betreiber oder eine festgehaltene Lesart (Löschen des Pflanzentyps und „keiner passt“; Grundmenge der Steckbriefe), drei sind Edits der Planung mit weiterem Lauf. PR #3253 ist am 2026-12-10 nach den Läufen gemergt worden (`20eb4e2a7`); die Läufe lasen einen Baum ohne ihn, ihre Befunde „nicht prüfbar gegen diesen Baum“ sind beim nächsten Lauf neu zu lesen, und der Commit `c84e729de`, den die Konsistenzblöcke nennen, ist der Stand vor dem Rebase auf diesen Merge. F-36 hängt weiter an den FAO-56-Zahlen, die noch an der Quelle zu prüfen sind. Solange F-36 nicht `ready` ist, wartet die Kette F-29 → F-31 → F-30 und damit der Wertsatz.
- **Regen vom Vorabend — entschieden (vierte Runde), mit Restklauseln.** Im Rückfall zählen „Regen gestern“ und der heute gemessene Regen zusammen; der frische Messwert entscheidet allein. Offen ohne Betreiber (F-29 `acceptance-4`, vor dem Rückfall-Code, löst einen weiteren Lauf aus): was gilt, wenn die Vortagssumme vorliegt, der heutige Messwert aber fehlt oder älter als sechs Stunden ist; ob die Faustregel für den effektiven Niederschlag auf die Summe oder je Tag wirkt; ob der Datensatz beide Mengen mit Herkunft trägt. Spät am Tag stehen bis zu zwei Kalendertage Regen gegen ein Tages-ETc (benanntes Risiko in F-29).
- **Reihenfolge am Morgen — entschieden (vierte Runde): Kette mit Zeitgrenze.** Offen in F-30 `acceptance-9`: Installationen ohne Wetterquelle, mit abgeschalteter Bedarfsberechnung oder mit „not_due“ starten keine Kette und bekämen ihre Erinnerung erst an der Zeitgrenze; der Versand ist mandantenübergreifend, die Kette verzögert also alle Mandanten; die Tagesübersicht um 06:30 UTC liest fällige Erinnerungen unabhängig von der Kette; „genau ein Versand“ steht in keinem Kriterium. F-28 `acceptance-8` nennt die Kette ebenfalls, die Zeitgrenze steht nur in F-30.
- **Zurechnung der Verschiebung — entschieden (vierte Runde).** Offen in F-30 `acceptance-8`: Es gibt kein Merkmal „reine Gießaufgabe“ an Aufgabe oder Kanal (alle Gießplan-Aufgaben tragen heute dieselbe Kategorie); das Kriterium muss das Merkmal nennen, bevor es beweisbar ist. Vom Betreiber vor `acceptance-3` zu bestätigen: die Lesart „auch Prognoseregen verschiebt“ (oben).
- **Der Verifizierer deckt den Wertsatz dem Wortlaut nach, mit Restklauseln.** F-30 `acceptance-1` nennt alle Satzteile des Wertsatzes und seit der vierten Runde auch den Regen vom Vorabend im Rückfall. Ohne festes Soll sind: welche Menge und welchen Messtag der Vermerk bei zwei Regentagen nennt; was gilt, wenn die Vortagssumme vorliegt, der heutige Messwert aber fehlt; die Tagesübersicht um 06:30 UTC vor dem Kettenende; die Zuordnung des lokalen Vortags zum UTC-Tag. Nicht gedeckt bleiben Runs mit Gießplan (erst `acceptance-8`, nur reine Gießaufgaben; das Merkmal dafür fehlt), Pflanzen ohne Run und der Fall, dass die Zeitgrenze greift.
- **Nacharbeit an Kriterien vor dem Start des jeweiligen Features.** Die Konsistenzläufe vom 2026-12-10 (vierter Lauf, gegen `c84e729de`) lassen bei keinem der vier gelisteten Features einen Gate-Blocker, aber Edits als `revisit-after`: F-28 (`acceptance-2`, `-4`, `-8`, `-9`), F-29 (`acceptance-4`, `-12`, die Beschreibung), F-31 (`acceptance-2`, `-4`; Restlücken zu F-29) und F-30 (`acceptance-3`/`-4`, `-8`, `-9`). Sie stehen unter „Offene Punkte“ der Feature-Dateien; jeder Edit am Kern eines Kriteriums verlangt einen weiteren Lauf.
- **Gemeinsame Spec-Zeile.** F-31 und F-30 ändern beide die Zeile `irrigation_demands` im Abschnitt „Autorisierung“ von REQ-037; die serielle Reihenfolge fängt den Textkonflikt auf. REQ-037 schreiben PR #3253, F-36, F-29, F-31 und F-30 nacheinander.
- **Umfang.** F-29 hat zwölf Kriterien (vom Betreiber bestätigt), F-28, F-30 und F-36 je neun; mit F-36 sind es fünf Features in Serie.

### Readiness-Prüfung 2026-12-10 (vierter Lauf)

Lauf von `sprint-readiness-reviewer` (Version vom Agenten nicht benannt) gegen den Arbeitsbaum des Commits `9f580b0cf`, nur lesend; den Git-Stand konnte der Agent nicht prüfen. **Verdikt: mechanisch GO für `planned → active` — 0 Blocker, 5 Warnungen, 6 Hinweise. Empfehlung des Agenten: nicht starten.** Die Planung folgt der Empfehlung: Der Sprint gilt als nicht startbar, und `sprint-execute` wird für kein Feature dieses Sprints aufgerufen. Nicht gelesen hat der Agent Quellcode, `spec/req/`, `spec/analysis/`, die Issues, PR #3253, die historischen Blöcke von F-28, F-29 und F-30 und den Inhalt von F-8, F-13, F-24 und F-35.

Bedingungen des Agenten für den Start: (1) F-36 ist `ready` und über `sprint-plan` zwischen F-28 und F-29 gelistet (Betreiberantwort zu „Löschen / keiner passt“ und zur Grundmenge der Steckbriefe, Edits an F-36 `acceptance-1`, `-7`, `-8` und `-3` gegen `-2`, neuer Konsistenzlauf ohne Blocker, PR #3253 gemergt). (2) F-28 ist vor seinem Start nachgezogen (`acceptance-2`, `-4`, `-8`, `-9`; vor allem `acceptance-8` auf das Lesen begrenzt) und erneut geprüft, denn sein Start befördert den Sprint und friert den Wertsatz ein. (3) Der Betreiber nimmt den Wertsatz in der jetzigen Reichweite ausdrücklich hin. (4) Empfohlen, nicht zwingend: Die Lesart „auch Prognoseregen verschiebt“ ist entschieden und die Zeile unter „Out of scope“ angeglichen. (5) Danach läuft die Readiness-Prüfung erneut.

- **Sauber (gelesen).** Frontmatter und Abschnitte; Wertsatz aus Nutzersicht; R-27 mit `target_sprint: 6`; Gleichlauf von `features`, Body-Liste und den Feldern `sprint`/`status` der vier Features; genau ein Verifizierer (F-30 `acceptance-1`), der den Wertsatz dem Wortlaut nach vollständig trägt; das `ready`-Gate aller vier (Blöcke `@c84e729de`, jede Überschneidung `proceed` mit Begründung, keine Duplikation); Sprint 6 ist der niedrigste `planned`-Sprint.
- **Warnung 1 — F-36 ist `draft` und Startbedingung.** Nicht gelistet (spec-konform), daher kein Blocker. Weg: Betreiber → `feature-decompose` → `sprint-plan`.
- **Warnung 2 — die Startsperre steht nur in Prosa.** Kein Gate setzt sie durch; ein Start von F-28 befördert den Sprint und friert den Wertsatz ein.
- **Warnung 3 — „Out of scope“ widerspricht F-30 `acceptance-3`.** „Gießpause nach Prognose … wird nicht gebaut“ gegen die Lesart, dass vorhergesagter Regen ohne Messwert verschiebt. Weg: Betreiber bestätigt oder widerruft; dann die Zeile auf die eigene 5-mm-Regel begrenzen oder `acceptance-3` enger fassen (neuer Lauf). Die Zeile bleibt bis zur Antwort unverändert.
- **Warnung 4 — Restklauseln des Verifizierers ohne festes Soll** (oben unter „Risks“). Weg: `feature-decompose` für F-29 `acceptance-4`, F-30 `acceptance-1`/`-3`/`-9`, F-28 `acceptance-4`; die Reichweite des Wertsatzes entscheidet der Betreiber.
- **Warnung 5 — F-28 `acceptance-8` ist vor F-30 nicht beweisbar.** Das Kriterium verlangt den Versand hinter dem Lesen, die Kette samt Zeitgrenze baut erst F-30; in der seriellen Reihenfolge kann F-28 so nicht vor F-30 auf `done`. Weg: `feature-decompose` (auf das Lesen begrenzen), neuer Lauf, vor dem Start von F-28.
- **Hinweise.** (1) Die Risiko-Zeile zum Verifizierer war überholt; im selben Change berichtigt. (2) „Festlegungen der Planung“ ist unvollständig: Es fehlen die Lesarten aus F-29 (die Rückfall-Regel gilt für jede Berechnung des Tages), F-30 (kein erneutes Verschieben am Tag des Zurückholens; der Hinweis an der Düngegabe ist nicht verlangt) und F-31 (Hinweis je Standort; kein Hinweis ohne Mess- oder Prognosewert; lokaler Tag); sie stehen in den Feature-Dateien. (3) Die Beschreibung von F-29 nennt noch „Regen der letzten 24 Stunden“ gegen ihr `acceptance-4`. (4) Die Zeilenangaben der Blöcke `@c84e729de` sind um die eingefügten Notizen verschoben und bleiben als Spur des Laufs stehen. (5) Die Nacharbeit zu F-31 unter „Risks“ ist nicht vollständig aufgezählt (`acceptance-3`, Hooks zu `acceptance-1`/`-4`, Kc-Herkunft im Widget). (6) Form wie in den früheren Läufen (F-29 zwölf, F-28 und F-30 je neun Kriterien; F-30 `acceptance-1` nicht atomar; einzelne `proceed`-Begründungen in F-30 sind ein Satz).
- **Stand des dritten Laufs.** Warnung 1 und 2 gelten weiter; Warnung 3 (Vorabend-Regen) und 4 („bis zum Versand“) sind im Kriterium beantwortet, ihr Rest steht in Warnung 4 und unter „Risks“; die Hinweise 2 und 5 sind erledigt.

### Readiness-Prüfung 2026-12-10 (dritter Lauf — überholt)

_Stand vor der vierten Betreiberrunde. Überholt: Die Warnungen 3 und 4 sind durch die Entscheidungen der vierten Runde beantwortet; Warnung 1 und 2 gelten weiter (F-36 ist `draft`)._

Lauf von `sprint-readiness-reviewer` (Version vom Agenten nicht benannt) gegen den Arbeitsbaum auf `fdd939915` mit den Änderungen der dritten Betreiberrunde, nur lesend; den Git-Stand konnte der Agent nicht prüfen. **Verdikt: mechanisch GO für `planned → active` — 0 Blocker, 4 Warnungen, 5 Hinweise. Empfehlung des Agenten: nicht starten**, bis F-36 `ready` und über `sprint-plan` gelistet ist und die Betreiberfrage „Regen vom Vorabend im Rückfall“ entschieden ist. Die Planung folgt der Empfehlung: Der Sprint gilt als nicht startbar. Nicht gelesen hat der Agent Quellcode, `spec/req/`, das Review, die Issues, PR #3253, `project/goals.md` und die Begründungsabsätze der Konsistenznotizen im Inhalt.

- **F-36 außerhalb von `features` ist spec-konform und erzwungen.** `sprint` ist null, solange ein Feature `draft` ist, und wird nur in der Operation gesetzt, die die ID in `features` einträgt (`feature/en.md:45`). Die Spec kennt kein Feld für Abhängigkeiten oder eine Startsperre; Prosa unter „Goal“ und „Risks“ ist der einzige Ort. „Nicht startbar“ ist deshalb eine Planungsaussage, die kein Gate durchsetzt.
- **Sauber (gelesen).** Frontmatter und Abschnitte; Gleichlauf von `features`, Body-Liste und Rückverweisen (vier Features `ready`, Sprint 6, R-27); R-27 mit `target_sprint: 6`; das `ready`-Gate aller vier (Konsistenzlauf `@fdd939915`, jede Überschneidung `proceed` mit Begründung); genau ein Verifizierer (F-30 `acceptance-1`), der den neuen Wertsatz dem Wortlaut nach trägt; der Wertsatz ist ein Satz aus Nutzersicht.
- **Warnung 1 — F-36 ist `draft`.** Nicht gelistet, daher kein Blocker, in der Sache aber die Startbedingung. Weg: Betreiber (Zuordnung Phase → Saisonstufe nach dem Review, Merge von PR #3253) → `feature-decompose` (Kriterien-Edits, neuer Konsistenzlauf, `ready`) → `sprint-plan` (F-36 zwischen F-28 und F-29 eintragen) → Readiness erneut.
- **Warnung 2 — die Startsperre steht nur in Prosa.** F-28 ist `ready` und unabhängig; sein Start über `sprint-execute` befördert den Sprint und friert den Wertsatz ein (`sprint/en.md:66`, `:98`). Bis Warnung 1 erledigt ist, wird `sprint-execute` für kein Feature dieses Sprints aufgerufen.
- **Warnung 3 — der Verifizierer deckt den Wertsatz nur zum Teil.** Beweisbar für Orte mit Speicher und im Rückfall für Regen in der Tagessumme des laufenden Tages; der Wertsatz verspricht ohne Einschränkung „bis zum morgendlichen Versand gemessenen Regen“, also auch den vom Vorabend. Weg: Betreiber entscheidet vor dem Start („Regen gestern“ im Rückfall; Messwert oder Maximum mit der Prognose) → `feature-decompose` für F-29 `acceptance-4` und F-30 `acceptance-1`; falls nötig den Wertsatz eingrenzen, solange der Sprint `planned` ist.
- **Warnung 4 — „bis zum morgendlichen Versand“ ist ohne Entwurfsentscheidung nicht nachweisbar.** Versand 06:05 UTC, Sicherheitsnetz 06:40 UTC, Abruf ohne Uhrzeit. Weg: Betreiber oder freigegebene Entwurfsarbeit → `feature-decompose` (F-30 `acceptance-9`, F-28 `acceptance-8`).
- **Hinweise.** (1) Einzelne Evidenzzeilen der jüngsten Konsistenzblöcke beschreiben den Stand vor diesem Change (F-30: alter Wertsatz in der Sprint-Datei; F-29 und F-36: F-36 fehle in der Roadmap) und zitieren verschobene Zeilen; sie bleiben als Spur des Laufs stehen und werden beim nächsten Lauf ersetzt. (2) Die Zeile zur Kc-Tabelle unter „Out of scope“ ordnete F-36 widersprüchlich ein; im selben Change auf PR #3253 beschränkt. (3) Nacharbeit aus `revisit-after` vor jedem Feature-Start; F-28 `acceptance-6` fehlte in der Aufzählung unter „Risks“ und ist ergänzt. (4) Form der Kriterien (F-29 zwölf, F-28 und F-30 je neun; F-29 `acceptance-1` zum Teil Prozess-Gate; F-30 `acceptance-1` nicht atomar) und der Konsistenz-Historie wie in den früheren Läufen. (5) Das Anforderungs-Gate für F-36 ist nicht ausdrücklich übersteuert; vor `ready` zu klären.

Nach dem Konsistenzlauf geändert, ohne weiteren Lauf: in F-30 die Benennung der Prognoseregel in `acceptance-3` (Inhalt der Regel statt des Kürzels „G-010“, Aussage unverändert) und das Wort „offene“ statt „fällige“ in der Beschreibung; in F-28 bis F-31, F-35 und F-36 nur Hooks, Risks, Notizen und offene Punkte.

### Readiness-Prüfung 2026-12-10 (zweiter Lauf — überholt)

_Stand vor der dritten Betreiberrunde. Überholt: Der Wertsatz ist enger gefasst, das Zieldatum ist entschieden, und mit F-36 gehört ein `draft`-Feature zum Sprint; das GO gilt nicht mehr. Weiter gültig: die automatische Beförderung über F-28 und die Frage, wie Sprint 7 startet._

Lauf von `sprint-readiness-reviewer` (Version vom Agenten nicht benannt) gegen den Commit `8be4d8280`, nur lesend; den Git-Stand selbst konnte der Agent nicht prüfen. **Verdikt: GO für `planned → active`** — 0 Blocker, 5 Warnungen, 5 Hinweise. Der Agent nennt das GO das mechanische Ergebnis des Gates: Keine Regel der Sprint- oder Feature-Spec verbietet den Start. Er empfiehlt, die Zieldatum-Regel vor dem Start von F-28 zu klären, weil der Wertsatz mit der Aktivierung einfriert (`sprint/en.md:98`); das entscheidet der Betreiber. Nicht gelesen hat der Agent Quellcode, `spec/req/`, das Review, die Issues, `project/goals.md` und die Fundstellen der Konsistenzläufe.

- **Sauber (gelesen).** Frontmatter und Abschnitte; Gleichlauf von `features`, Body-Liste und den Rückverweisen der vier Features (`ready`, R-27, Sprint 6); `roadmap_items` gegen `target_sprint`; das `ready`-Gate aller vier Features (jede Überschneidung `proceed` mit Begründung); genau ein Verifizierer (F-30 `acceptance-1`), der dem Wortlaut nach alle Teile des bestätigten Wertsatzes trägt.
- **Warnung 1 — Zieldatum nicht definiert (F-30 `acceptance-1`/`-4`/`-8`, mit F-29 `acceptance-12`).** Verletzt den Kriterien-Vertrag (`feature/en.md:64`), aber keine Start-Regel. Fällt die Regel so aus, dass Orte im Rückfall nicht verschoben werden, gilt der eingefrorene Wertsatz nur für Orte mit Speicher; dann bliebe nur der Abbruch. Weg: `feature-decompose`.
- **Warnung 2 — „nicht startbar“ stand nur in Prosa.** Alle vier Features sind `ready`, F-28 ist unabhängig. Im selben Change berichtigt: „Goal“ sagt jetzt, dass der Sprint nach den Regeln startbar ist und die Planung vom Start vor der Klärung abrät.
- **Warnung 3 — der Verifizierer deckt den Wertsatz nur für einen Teil der Fälle.** Beweisbar nur für einen Ort mit Speicher und Bedarfstag im Horizont; Runs mit Gießplan deckt erst `acceptance-8`; regnet es nach dem Versand um 06:05 UTC, ist der Nutzer schon erinnert. Das Muster von Sprint 5. Vor dem Start hinnehmen und vermerken oder den Wertsatz eingrenzen — Betreiberentscheidung.
- **Warnung 4 — der Abschnitt des ersten Laufs war nicht als überholt gekennzeichnet.** Im selben Change gekennzeichnet (unten).
- **Warnung 5 — Sprint 7 hinter Sprint 6.** Keine Regel wörtlich verletzt. Sobald Sprint 6 aktiv ist, steht F-15 `in_progress` in einem nicht aktiven Sprint; F-15 kann erst `done` werden, wenn Sprint 7 aktiv ist. Den ausdrücklichen Start eines Sprints ohne `ready → in_progress` beschreibt die Sprint-Spec nicht (`sprint/en.md:66`); wie Sprint 7 startet, ist damit offen.
- **Hinweise.** Nacharbeit aus den `revisit-after`-Befunden vor jedem Feature-Start (dazu gehören auch F-29 `acceptance-10` und F-31 `acceptance-1`); F-29 `acceptance-1` ist zum Teil ein Prozess-Gate (`feature/en.md:66`) und F-29 hat zwölf Kriterien; Form der Konsistenz-Historie wie im ersten Lauf; der Lauf zu F-29 lag vor dem Setzen von `ready`/`sprint: 6` (zulässig, `feature/en.md:81` greift erst ab `ready`); einzelne ältere Notizen in F-30 und im Roadmap-Kommentar zu R-19 tragen den Stand der ersten Runde und sind weiter unten in derselben Datei berichtigt.

### Readiness-Prüfung 2026-12-10 (erster Lauf — überholt)

_Stand vor der zweiten Betreiberrunde. Überholt: F-29 ist in der Liste, der Wertsatz ist bestätigt, F-15 liegt in Sprint 7. Weiter gültig: die automatische Beförderung über F-28 und die Teilabdeckung für Runs mit Gießplan._

Lauf von `sprint-readiness-reviewer` (Version vom Agenten nicht benannt) am 2026-12-10 gegen den Arbeitsstand dieser Planung, nur lesend. **Verdikt: NO-GO für die Beförderung `planned → active`**; als `planned` kann die Datei so stehen. Ein Blocker, vier Warnungen, zwei Hinweise. Nicht geprüft hat der Agent Quellcode, `spec/req/`, die Fundstellen der Konsistenzläufe, die Issues und `project/goals.md`.

- **Blocker — F-29 fehlt.** Der Verifizierer F-30 `acceptance-1` ist mit den gelisteten Features nicht erfüllbar; allein lieferbar wären F-28 und von F-31 nur der Lese-Endpunkt. Weg: Antworten des Betreibers → F-29 auf `ready` (`feature-decompose` mit Konsistenzlauf) → `sprint-plan` trägt F-29 zwischen F-28 und F-31 ein → Readiness erneut.
- **Warnung — Wertsatz unbestätigt.** Mit dem Start friert er ein; danach bleibt bei einer Abweichung nur der Abbruch des Sprints.
- **Warnung — der Verifizierer deckt den Wertsatz nur zum Teil.** „Lässt sich zurückholen“ steht in F-30 `acceptance-2`, Runs mit Gießplan in `acceptance-8`; beim Abschluss wird nur `acceptance-1` geprüft. Sprint 5 schloss genau so mit einem unbewiesenen Satzteil. Zu entscheiden vor dem Start: den Satzteil streichen, `acceptance-1` erweitern oder die Teilabdeckung hinnehmen.
- **Warnung — F-15 `in_progress` in einem geplanten Sprint.** Kein wörtlicher Regelverstoß (die Regeln hängen am Übergang `ready → in_progress`, der in Sprint 5 lief), aber ein Zustand, den die Spec nicht kennt. Die Feature-Spec ließe für den Hook zu `acceptance-1` auch `skipped` zu; die Betreiberentscheidung ist strenger und gilt.
- **Warnung — „nicht startbar“ steht nur in Prosa.** F-28 ist `ready` und unabhängig: Ein `sprint-execute` auf F-28 befördert Sprint 6 automatisch und friert den unbestätigten Wertsatz ein. Bis die Readiness-Prüfung GO meldet, darf kein Feature dieses Sprints gestartet werden. Landet F-28 allein auf `develop`, mindert gemessener Regen den Bedarf auch unter Glas, bis F-29 da ist.
- **Warnung, behoben — Auflösung des F-24-Befunds in F-30.** Sie lautete `revisit-after`, das Gate verlangt für eine Überschneidung `proceed` mit Begründung; nachgezogen in `rain-deferred-watering-reminder.md`.
- **Hinweis — Form der Konsistenz-Historie.** Die Feature-Spec verlangt, einen neuen Befundblock anzuhängen; in diesem Repository steht der jüngste Block im Frontmatter und der frühere unverändert in den Notizen. Die Befunde tragen zusätzlich das Feld `evidence`.
- **Hinweis — F-15.** Der Hook zu `acceptance-8` nennt REQ-056 v1.9 (Spec: v1.18). F-30 hat neun, F-15 zehn Kriterien; die Spec nennt drei bis sieben als Ziel.

## Review notes

_Populated by `sprint-review` at closure._
