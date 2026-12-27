---
number: 7
status: closed
started: 2026-12-27
ended: 2026-12-27
value_statement: Plattform-Admins exportieren einen fotolastigen Garten von rund 500 MiB und importieren das Archiv wieder; der importierte Garten ist danach aktiv – belegt durch einen Handlauf mit den mitgelieferten Helm-Werten.
artifact_ref: "develop@ab41562a (PR #3390)"
last_commit: ab41562a552c2f2934c1a9d4e6b5c5854a6aecac
roadmap_items: [R-19]
features: [F-15]
---

## Goal

Sprint 5 hat Export und Import eines Mandanten vollständig gemacht, aber den
Teil „bis zu einer Archivgröße von etwa 500 MiB“ seines Wertsatzes nicht
nachgewiesen: Der Handlauf zu F-15 `acceptance-1` ist verschoben. Belegt ist
bisher nur, was die automatischen Tests von F-15 zeigen (Grenzen, Ablehnung,
Größenwerte), nicht, dass ein Archiv dieser Größe tatsächlich durchkommt.
Dieser Sprint enthält nur diesen Rest von R-19 (Issue #3140): den Handlauf
mit rund 500 MiB und das Review von Runbook und Spec (F-15 `acceptance-8`).
Er ändert keinen Code mehr.

Der value-verifizierende Nachweis ist **F-15 `acceptance-1`**: Mit den
mitgelieferten Helm-Werten gelingen Export und anschließender Import eines
Archivs von rund 500 MiB mit realistischer Objektzahl (einige Hundert Fotos
von je rund 1 MiB), einmal über die Admin-Seite hochgeladen; der importierte
Garten ist danach aktiv, und weder Backend noch Worker werden wegen Speicher-
oder Plattenmangels beendet. Der Hook zu diesem Kriterium endet nur mit
`passing`, nie mit `skipped` (Betreiberentscheidung vom 2026-11-28, am
2026-12-10 bekräftigt). Einen `workflow_dispatch`-Workflow für den Lauf gibt
es unter `.github/workflows` nicht; der Lauf ist von Hand zu fahren. Der
Import braucht eine zweite ArangoDB-Datenbank oder einen Quell-Garten ohne
eigene Arten, weil ein Import neben dem Original an eigenen Arten scheitert.

**Der Wertsatz ist vom Betreiber bestätigt (2026-12-10, dritte Runde)**, im
Wortlaut des Planungsvorschlags vom selben Tag. Er benennt, was der Handlauf
belegt, und sagt deshalb „exportieren, importieren, danach aktiv“ und nicht
„vollständig wiederherstellen“: `acceptance-1` vergleicht den Inhalt nicht;
die Vollständigkeit hat F-34 `acceptance-6` in Sprint 5 bei kleiner Größe
nachgewiesen (Befund des Konsistenzlaufs vom 2026-12-10, zweiter Lauf).
„Plattform-Admins“ und „Handlauf“ stehen nicht im Kriterium, sondern in
seinem Hook (einmal über die Admin-Seite, nur von Hand, verpflichtend). Nach
dem Start des Sprints ist der Satz nicht mehr änderbar.

**Betreiberentscheidung vom 2026-12-10 (zweite Runde).** F-15 fährt nicht in
Sprint 6 mit. Sprint 5 bleibt geschlossen; F-15 bekommt einen eigenen kleinen
Sprint, der nur F-15 enthält, damit Sprint 6 nicht vom verschobenen Handlauf
abhängt. Die Entscheidung der ersten Runde vom selben Tag (Übertrag nach
Sprint 6) ist damit ersetzt.

**Form des Sprints und die Regeln dahinter (Planung 2026-12-10).**

- **Nummer 7.** Sprintnummern sind streng monoton; Sprint 6 trägt R-27. Die
  umgekehrte Nummerierung (F-15 als Sprint 6) schiede aus, weil der nächste
  Sprint immer der niedrigste geplante ist (Sprint-Spec §Lifecycle): Der
  Regen-Sprint könnte dann erst nach dem Handlauf starten, und genau diese
  Abhängigkeit soll nicht entstehen.
- **Status `planned`, nicht `active`.** `sprint-plan` schreibt nur `planned`;
  die Beförderung `planned → active` gehört `sprint-execute` und gilt nur dem
  niedrigsten geplanten Sprint. Solange Sprint 6 `planned` ist, ist das
  Sprint 6.
- **F-15 bleibt `in_progress`.** Die Feature-Spec kennt keinen Weg von
  `in_progress` zurück nach `ready` (§Lifecycle: `draft → ready →
  in_progress → done`, dazu `cancelled`).
- **Beförderung nur auf ausdrücklichen Start.** Die automatische Beförderung
  hängt am Übergang `ready → in_progress` eines Features; F-15 hat ihn in
  Sprint 5 hinter sich. Dieser Sprint startet deshalb nur von Hand, auf dem
  am 2026-12-10 vereinbarten Weg (unten).

**Vereinbarter Start (Betreiberentscheidung vom 2026-12-10, vierte Runde).**
Wenn der Handlauf terminiert ist, wird dieser Sprint von Hand auf `active`
gesetzt, mit einem datierten Vermerk in dieser Datei, der die Abweichung von
der Sprint-Spec benennt: Die Spec kennt als Start nur den Übergang
`ready → in_progress` eines Features, und den hat F-15 in Sprint 5 hinter
sich. Das ist der vereinbarte Weg; ein anderer Start ist für diesen Sprint
nicht vorgesehen. Die übrigen Regeln bleiben: höchstens ein aktiver Sprint,
und der Vermerk steht in der Datei, bevor der Status geschrieben wird.

**Folge für die Reihenfolge.** Der Handlauf selbst kann jederzeit gefahren
werden; er hängt an keinem Sprint. Förmlich schließen kann F-15 aber erst,
wenn dieser Sprint `active` oder `review` ist (Feature-Spec §Lifecycle), und
das geht erst, wenn Sprint 6 nicht mehr `planned` und nicht `active` ist
(höchstens ein aktiver Sprint; befördert wird der niedrigste geplante).
Besteht der Handlauf vorher, werden Hook und Kriterium abgehakt, F-15 bleibt
bis dahin `in_progress`, und R-19 bleibt `active`.

**Start von Hand am 2026-12-27 (Betreiberentscheidung vom 2026-12-27, auf dem
am 2026-12-10 vereinbarten Weg).** Abweichung von der Sprint-Spec: Sie kennt
als Start nur den Übergang `ready → in_progress` eines Features
(`sprint/en.md:66`); F-15 hat ihn in Sprint 5 hinter sich, deshalb setzt
dieser Vermerk den Sprint auf `active`, nicht `sprint-execute`. Die übrigen
Regeln sind eingehalten: Sprint 6 ist seit dem 2026-12-26 `closed`, kein
anderer Sprint ist `active`, und dieser ist der niedrigste geplante. Der
Wertsatz ist seitdem eingefroren. Der Handlauf zu F-15 `acceptance-1` war zu
diesem Zeitpunkt schon gefahren und vom Betreiber als bestanden gewertet
(Issue #3140, PR #3390); F-15 ging mit dem Start auf `done`.

## Features

- [F-15](../features/tenant-archive-size-limits.md) — status: done

## Out of scope

- R-27 (gemessener Regen und Bewässerung, F-28 bis F-31 und F-36) — Sprint 6.
- F-35 / R-28 (vorzeitiges Schossen, Issue #3152) — in Sprint 8 geplant (`0008-vorzeitiges-schossen-als-phase-markieren.md`).
- Eine höhere Grenze für `manifest.json` (Gärten mit vielen Tausend Dateien) — offen für den Betreiber, blockiert nichts.
- Ein automatischer 500-MiB-Test je Pull Request oder nachts.
- Neuer Code an Export oder Import; scheitert der Handlauf, entsteht die Korrektur als eigene Arbeit und der Lauf wird wiederholt.

## Risks

- **F-15 `in_progress` in einem geplanten Sprint.** Kein wörtlicher Regelverstoß (die Regeln hängen am Übergang `ready → in_progress`, der in Sprint 5 lief), aber ein Zustand, den die Sprint-Spec nicht beschreibt.
- **Der Sprint startet nicht von selbst.** Ohne den Start von Hand bleibt er `planned`, auch nach bestandenem Handlauf. Die Sprint-Spec beschreibt die Beförderung nur als Folge von `ready → in_progress` (`sprint/en.md:66`); einen Start für einen Sprint, dessen einziges Feature schon `in_progress` ist, beschreibt sie nicht (Readiness-Prüfung zu Sprint 6, zweiter Lauf, 2026-12-10). Vereinbart am 2026-12-10 (vierte Runde): Start von Hand mit datiertem Vermerk der Abweichung, sobald der Handlauf terminiert ist. Das ist eine bewusste Abweichung von der Spec, kein Weg, den ein Gate prüft.
- **Abschluss erst nach Sprint 6.** Solange Sprint 6 `planned` oder `active` ist, kann dieser Sprint nicht `active` werden; R-19 bleibt so lange `active`.
- **Der Handlauf kann scheitern.** Gemessen ist bisher mit synthetischen Archiven. Scheitert der Lauf, ist der Wertsatz nicht erfüllt; er darf nach dem Start nicht geändert werden, dann bleibt nur die Korrektur mit erneutem Lauf oder der Abbruch des Sprints.
- **AK-51 verlangt seit REQ-056 v1.14 auch die Datensatzprüfung** beim Zurücklesen des Exports; F-15 `acceptance-9` und sein Risiko nennen nur Archivleser und Objektprüfung (Befund des Konsistenzlaufs vom 2026-12-10 in der Feature-Datei). Der Hook zu `acceptance-8` nennt seit dem 2026-12-10 den Stand v1.18; der Abgleich gehört in das offene Review zu `acceptance-8`. *(Erledigt am 2026-12-26: Review gegen den Code durchgeführt, REQ-056 v1.20, Hook und Risiko von `acceptance-9` nachgezogen, der Wortlaut von `acceptance-9` bleibt; Einzelheiten in der Feature-Datei unter „Review zu acceptance-8 (2026-12-26)“. Offen ist damit nur noch der Handlauf zu `acceptance-1`.)*
- **Hash im Browser.** Die Import-Seite berechnet den Hash des Archivs über die ganze Datei im Speicher; bei 500 MiB kann das auf schwachen Geräten scheitern. Der Handlauf prüft es einmal über die Oberfläche.

## Review notes

**Abschluss (sprint-review, 2026-12-27): `closed`.** Entscheidung des Betreibers
vom 2026-12-27 (Schritt 0 des Abarbeitungsplans für die offenen Issues):
F-15 geht auf `done`, Sprint 7 wird geschlossen, R-19 geht auf `done`. Der
Übergang lief über `review` nach `closed`; Start, Review und Abschluss liegen
am selben Tag, weil die Arbeit des Sprints — der Handlauf und das Review von
Runbook und Spec — vor dem förmlichen Start erledigt war.

**Stand der Features.** F-15 ist `done`, alle zehn Kriterien sind abgehakt.
Der Code lag seit Sprint 5 auf `develop`; in der Laufzeit dieses Sprints kamen
das Review zu `acceptance-8` (PR #3382, `b02cdd520`), die zwei Korrekturen aus
dem Handlauf (PR #3387, `cdc23777a`: Export endete `not_importable`; PR #3388,
`a5dd86595`: Download über das Frontend-nginx brach nach rund 20 MiB ab) und
der Vermerk des Handlaufs (PR #3390, `ab41562a5`). Kein Feature wurde aus der
Liste genommen; es gibt keinen Übertrag.

**Wertnachweis.** `features/tenant-archive-size-limits.md`, `acceptance-1`
(abgehakt). Belegt durch den Handlauf vom 2026-12-27 gegen eine
Testinstallation im Full-Modus mit Chart 0.6.1 und den mitgelieferten Werten
(Protokoll und Betreiberentscheidung in Issue #3140): Export 485,4 MiB mit 500
Fotos, Import einmal über die API und einmal über die Admin-Seite, beide
`completed` mit aktivem Garten, kein Neustart, kein `Evicted`, kein
`OOMKilled`. Einen automatischen Test in dieser Größe gibt es nicht
(Betreiberentscheidung 2026-11-27); der Handlauf lief ohne
`workflow_dispatch`-Workflow, mit einer Abweichung außerhalb der im Runbook
genannten Werte (`REQUIRE_EMAIL_VERIFICATION=false`).

**Artefakt.** `develop@ab41562a (PR #3390)`, in der Form der Sprints 3 bis 6.
Geprüft: `git rev-parse ab41562a5` →
`ab41562a552c2f2934c1a9d4e6b5c5854a6aecac`;
`git merge-base --is-ancestor ab41562a5 HEAD` → Exit 0. `artifact_ref` und
`last_commit` hat dieses Review eingetragen, weil der Sprint von Hand
gestartet wurde und `sprint-execute` sie nicht geschrieben hat. Die
Pflichtchecks des PR #3390 waren grün.

**Release-Kette.** Skipped: release-notes-curate / release-publish-trigger;
reason: der Betreiber hat festgelegt, kein Release auszulösen; er stößt die
Veröffentlichung selbst an.

**Blog-Trigger.** Keine unverbrauchten Zurückstellungen
(`project/blog-triggers/` gibt es nicht).

**Bekannte Grenzen, die offen bleiben.** Der Handlauf ist nicht als
`workflow_dispatch`-Workflow geschrieben und wird bei einer Änderung an Export,
Import oder den Helm-Grenzen nicht von selbst wiederholt. Die Grenze von
1 MiB für `manifest.json` (Gärten mit vielen Tausend Dateien) ist weiter offen
für den Betreiber. Die Datenschutz-Befunde zum Archiv laufen in einer eigenen
Lane, nicht in R-19 (Betreiberentscheidung 2026-11-27).
