---
number: 6
status: planned
started: null
ended: null
value_statement: Wer einen Regenmesser angebunden hat, wird nach gemessenem Regen, der den Wasserbedarf deckt, nicht mehr ans Gießen erinnert – auch wenn die Prognose trocken war; die Erinnerung ist mit Vermerk verschoben und lässt sich zurückholen.
artifact_ref: null
last_commit: null
roadmap_items: [R-27, R-19]
features: [F-28, F-31, F-30, F-15]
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

**Der Wertsatz ist ein Vorschlag der Planung vom 2026-12-10.** Er ist aus dem
bestätigten Text von R-27 abgeleitet und vom Betreiber noch nicht bestätigt.
Vor dem Start des Sprints muss der Betreiber ihn bestätigen oder ersetzen;
nach dem Start ist er nicht mehr änderbar.

**F-29 fehlt in der Feature-Liste, und ohne F-29 liefert der Sprint seinen
Wert nicht.** F-29 ist `draft` geblieben: Zwei Kriterien hängen an Antworten
des Betreibers (Kübel, Töpfe und Zelte in der ersten Stufe oder im Rückfall;
Liste der ausgeschlossenen Substrate samt `coco` und Verhalten
ausgeschlossener Orte). Ein Entwurf, der das Gate nicht nimmt, wird nicht in
den Sprint gezogen. Sobald die Antworten vorliegen, geht F-29 über
`sprint-plan` auf `ready` und zwischen F-28 und F-31 in die Liste. Bis dahin
ist Sprint 6 nicht startbar: F-31 `acceptance-2` und F-30 `acceptance-1`
bauen auf der Bilanz aus F-29.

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

Betreiberentscheidungen vom 2026-12-10: Sprint 6 wird mit R-27 geplant und
bleibt `planned`. F-15 (R-19) zieht als offener Übertrag aus Sprint 5 mit.

**Übertrag F-15.** Sprint 5 ist geschlossen, ohne dass der Handlauf mit rund
500 MiB gelaufen ist. F-15 bleibt `in_progress`; offen sind `acceptance-1`
(Handlauf: Export und Import eines fotolastigen Gartens von rund 500 MiB
gegen die Testinstallation, einmal über die Admin-Seite hochgeladen) und
`acceptance-8` (Review von Runbook und Spec). Der Hook zu `acceptance-1`
endet nur mit `passing`, nie mit `skipped` (Entscheidung vom 2026-11-28).
F-15 trägt nichts zum Wertsatz dieses Sprints bei und hängt von keinem der
R-27-Features ab; es ändert keinen Code mehr. Zwei Folgen: F-15 kann erst
auf `done` gehen, wenn dieser Sprint `active` oder `review` ist, und dieser
Sprint schließt nicht, solange F-15 offen in seiner Liste steht.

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
- [F-31](../features/water-balance-widget.md) — status: ready
- [F-30](../features/rain-deferred-watering-reminder.md) — status: ready
- [F-15](../features/tenant-archive-size-limits.md) — status: in_progress

## Out of scope

- F-29 (Bodenwasser-Bilanz) — gehört in diesen Sprint, ist aber `draft` und deshalb nicht in der Liste (siehe „Goal“ und „Risks“).
- F-35 / R-28 (vorzeitiges Schossen, Issue #3152) — eigener Roadmap-Eintrag, vom Betreiber noch nicht bestätigt, keinem Sprint zugeordnet.
- Kc-Tabelle (#3160) — danach.
- Vermerk und Zurückholen im Pflege-Widget (F-24, R-21) — F-24 ist `draft` und ohne Sprint.
- G-010 (Gießpause nach Prognoseregel aus REQ-005) — nicht gebaut; F-30 `acceptance-3` hält nur fest, dass ohne frischen Messwert nichts verschoben wird.
- Ein Bilanz-Widget auf dem Dashboard — F-31 baut nur das Widget der Standort-Detailseite.
- Andere Regenquellen als Home Assistant und ein Summieren von Einzelmessungen in Kamerplanter.
- Bodenwasser-Bilanz für erdlose Kultur.

## Risks

- **Nicht startbar ohne F-29.** Zwei Betreiberantworten fehlen (siehe „Goal“). Die Antworten und die offenen Punkte der übrigen Features stehen in den Feature-Dateien unter „Offene Punkte“.
- **Übertrag F-15 in einem geplanten Sprint.** F-15 ist `in_progress`, während der Sprint `planned` ist; die Sprint-Spec befördert den Sprint spätestens, wenn eines seiner Features von `ready` auf `in_progress` geht, und kennt den Fall eines schon laufenden Übertrags nicht. Der Betreiber hat den Übertrag und `planned` am 2026-12-10 so bestimmt. Besteht der Handlauf vor dem Sprintstart, bleibt F-15 bis dahin `in_progress`.
- **Der Handlauf bindet den Sprintabschluss.** Sprint 6 schließt erst, wenn der Handlauf mit rund 500 MiB bestanden ist oder der Betreiber F-15 erneut umzielt.
- **Wertsatz unbestätigt.** Der Satz stammt von der Planung, nicht vom Betreiber.
- **Parameter der Bilanz unbestätigt.** F-29 `acceptance-1` verlangt die Bestätigung der Review-Parameter vor dem ersten Code; die Schwelle von 10 mm im Widget (F-31 `acceptance-4`) ist ebenfalls ein Vorschlag.
- **`device_class` des Helfers.** F-28 `acceptance-2` verlangt `device_class: precipitation`; welche Klasse der Tagessummen-Helfer des Betreibers trägt, ist nicht gemessen.
- **Regen nach dem letzten Abruf des Tages.** Der Abruf läuft höchstens alle sechs Stunden; Regen zwischen dem letzten Abruf und Mitternacht geht mit einem Helfer, der um Mitternacht zurücksetzt, verloren (F-28, offener Punkt).
- **Umfang.** F-29 hat zwölf Kriterien, F-30 neun über zwei Aufgaben-Erzeuger; eine Teilung ist nicht entschieden.

### Readiness-Prüfung 2026-12-10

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
