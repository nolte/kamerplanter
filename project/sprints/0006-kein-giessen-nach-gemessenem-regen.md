---
number: 6
status: planned
started: null
ended: null
value_statement: Wer einen Regenmesser angebunden hat, wird nach gemessenem Regen, der den Wasserbedarf deckt, nicht mehr ans Gießen erinnert – auch wenn die Prognose trocken war; die Erinnerung ist mit Vermerk verschoben.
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
Gießerinnerung wird nach deckendem, gemessenem Regen mit Vermerk verschoben
statt ausgelöst; der Nutzer kann sie zurückholen (F-30) (R-27, Issue #3002).

**Der Wertsatz ist vom Betreiber bestätigt (2026-12-10, zweite Runde).** Der
Halbsatz „und lässt sich zurückholen“ des Planungsvorschlags ist gestrichen;
das Zurückholen bleibt Abnahmekriterium von F-30 (`acceptance-2`) und Teil
des Sprints, gehört aber nicht mehr zum Wertsatz. Nach dem Start ist der
Satz nicht mehr änderbar.

**F-29 ist seit dem 2026-12-10 `ready` und in der Liste.** Der Betreiber hat
die beiden offenen Fragen in der zweiten Runde beantwortet (unten), die
Kriterien sind angepasst, und der Konsistenzlauf gegen `3f4d5935f` ließ
keinen Blocker. **Nach den Regeln ist der Sprint damit startbar (zweite
Readiness-Prüfung: GO), die Planung rät aber, vorher das Zieldatum zu
klären:** Der Konsistenzlauf zu F-30 meldet, dass das Zieldatum der
Verschiebung für Orte ohne Speicher und ohne Bedarfstag im Horizont nicht
definiert ist. Mit dem Start friert der Wertsatz ein; ein Start von F-28
über `sprint-execute` befördert den Sprint automatisch. Ob vorher geklärt
wird, entscheidet der Betreiber (siehe „Risks“).

Umsetzungsreihenfolge: **F-28 → F-29 → F-31 → F-30**, seriell. Begründung aus
den Abhängigkeiten der Feature-Dateien:

- F-28 hängt von keinem der anderen ab und liefert den gemessenen Regen als
  eigenen Datensatz neben der Prognose sowie die Auswahl je Feld für den
  heutigen Bedarf.
- F-29 verwendet diese Auswahl in der mehrtägigen Bilanz weiter und liefert
  Speicherstand, Vorausrechnung und Herkunft des Regens je Tag. Vor dem
  ersten Code steht sein `acceptance-1`: Review, Bestätigung der Parameter
  durch den Betreiber und der Spec-Text in REQ-037.
- F-31 zeigt, was F-29 je Tag festhält, und braucht dessen Lese-Daten.
- F-30 steht zuletzt: Es liest das Zieldatum aus der Bilanz und trägt die
  ganze Kette.

Der value-verifizierende Nachweis ist **F-30 `acceptance-1`**: Für einen
Standort mit gebundenem Regenmesser, trockener Prognose und gemessenem Regen,
der den Bedarf deckt, ist die Gießerinnerung nach dem Lauf der Kette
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

Festlegungen der Planung vom 2026-12-10, nicht vom Betreiber entschieden und
vor dem Start des jeweiligen Features widerrufbar (Einzelheiten unter „Offene
Punkte“ der Feature-Dateien): F-28 `acceptance-7` gilt für einen
Messdatensatz, der nur Regen trägt; das Widget kennzeichnet Regen, der nicht
zählt, als nicht angerechnet, und F-31 zieht REQ-037 nach (`acceptance-6`);
Vermerk und Zurückholen im Pflege-Widget sind aus F-30 genommen und gehören
in F-24; die Gießplan-Aufgabe eines Runs wird je Run verschoben, ohne zweite
Aufgabe am Zieltag (F-30 `acceptance-8`).

## Features

- [F-28](../features/site-rain-sensor.md) — status: ready
- [F-29](../features/soil-water-balance.md) — status: ready
- [F-31](../features/water-balance-widget.md) — status: ready
- [F-30](../features/rain-deferred-watering-reminder.md) — status: ready

## Out of scope

- F-35 / R-28 (vorzeitiges Schossen, Issue #3152) — vom Betreiber am 2026-12-10 bestätigt (`mvp: true`); eigener Sprint nach Sprint 6, noch nicht angelegt.
- F-15 / R-19 (Handlauf mit rund 500 MiB) — eigener Sprint 7.
- Kc-Tabelle (#3160) — danach.
- Vermerk und Zurückholen im Pflege-Widget (F-24, R-21) — F-24 ist `draft` und ohne Sprint.
- G-010 (Gießpause nach Prognoseregel aus REQ-005) — nicht gebaut; F-30 `acceptance-3` hält nur fest, dass ohne frischen Messwert nichts verschoben wird.
- Ein Bilanz-Widget auf dem Dashboard — F-31 baut nur das Widget der Standort-Detailseite.
- Andere Regenquellen als Home Assistant und ein Summieren von Einzelmessungen in Kamerplanter.
- Bodenwasser-Bilanz für erdlose Kultur.

## Risks

- **Zieldatum der Verschiebung nicht definiert (F-30, Blocker des Konsistenzlaufs vom 2026-12-10).** „Erster Tag mit Bedarf“ hat für Orte im Rückfall (Kübel, Töpfe, Zelte, erdlos, ohne Kapazität) und ohne Bedarfstag im Dreitage-Horizont kein festgelegtes Ergebnis; der Rückfall ist der Normalfall. Der Verifizierer F-30 `acceptance-1` ist so nur für einen Ort mit Speicher beweisbar. Zu regeln in F-29 `acceptance-12` oder F-30 `acceptance-1`/`-4`, danach erneuter Konsistenzlauf beider Features.
- **Nacharbeit an Kriterien vor dem Start des jeweiligen Features.** Die Konsistenzläufe vom 2026-12-10 haben Edits an F-29 (`acceptance-4`, `-10`, `-12`), F-28 (`acceptance-6`/`-7`), F-31 (`acceptance-1`, `-2`, `-4`, `-6`) und F-30 (`acceptance-1`/`-2`, `-6`, `-8`) als `revisit-after` hinterlassen; sie stehen unter „Offene Punkte“ der Feature-Dateien. Jeder Edit am Kern eines Kriteriums verlangt einen weiteren Lauf.
- **Review-Parameter: Umfang der Bestätigung.** Der Betreiber hat die Parameter bestätigt, „wie die Feature-Datei sie führt“. Die Planung liest das für alle Parameter des Reviews einschließlich der Vorgabe für den Balkon und der 10 mm im Widget (F-31 `acceptance-4`); der Betreiber hat diese Lesart nicht eigens bestätigt.
- **`device_class` des Helfers.** F-28 `acceptance-2` verlangt `device_class: precipitation`; welche Klasse der Tagessummen-Helfer des Betreibers trägt, ist nicht gemessen.
- **Regen nach dem letzten Abruf des Tages.** Der Abruf läuft höchstens alle sechs Stunden; Regen zwischen dem letzten Abruf und Mitternacht geht mit einem Helfer, der um Mitternacht zurücksetzt, verloren (F-28, offener Punkt).
- **Umfang.** F-29 hat zwölf Kriterien, F-30 neun über zwei Aufgaben-Erzeuger; eine Teilung ist nicht entschieden.

### Readiness-Prüfung 2026-12-10 (zweiter Lauf)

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
