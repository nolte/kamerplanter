---
number: 8
status: closed
started: 2026-12-27
ended: 2026-12-28
value_statement: Wer bei einer Pflanze vorzeitiges Schossen feststellt, markiert es mit einem Klick als Phase; die Pflanze läuft danach nicht automatisch weiter, und bei den dreizehn schossgefährdeten Arten schlägt der Dialog den Wechsel vor.
artifact_ref: "develop@e8945361 (PR #3409)"
last_commit: e89453615abf6866542449a4e6199cf74295140e
roadmap_items: [R-28]
features: [F-35]
---

## Goal

Schosst ein Salat, ein Spinat oder ein Kohlrabi vorzeitig, ist das
Erntefenster vorbei. Kamerplanter kann das heute nicht festhalten: Der
Phasenwechsel-Dialog bietet „Schossen“ für keine Art an, und der Vorschlag der
Ausfallursache „Schossen“ aus F-19 erreicht deshalb seit seiner Auslieferung
keinen Nutzer (R-28, Issue #3152). Nach diesem Sprint gehört das vorzeitige
Schossen zum Phasensequenz-Modell: eine Phase „Schossen“ außerhalb des
linearen Pfads, je Art die Phasen, aus denen es beginnen kann, und im
Phasenwechsel-Dialog ein eigener, abgesetzter Eintrag „Schossen (vorzeitig)“
für genau die dreizehn aufgenommenen Arten. Setzt der Nutzer die Pflanze
dorthin, trägt der Phasenverlauf die Markierung, der automatische Weiterlauf
setzt die Pflanze von dort nicht fort, und der Ausfall-Dialog schlägt
„Schossen“ als Ursache vor. Kamerplanter löst das Schossen nie selbst aus; es
bleibt eine Markierung des Handwechsels ohne Schwellenwerte.

Der Sprint enthält ein Feature:
[F-35](../features/premature-bolting-phase-sequence.md) mit zehn Kriterien
über Spec (REQ-003 E6), Modell, Seed-Daten, Engine, Dialog, Migration und
Nutzerdoku. Die Reihenfolge innerhalb des Features gibt F-35 vor: zuerst der
Text von REQ-003 E6 (`acceptance-1`), dann die Bindung der Arten an passende
Gemüse-Sequenzen (`acceptance-10`), erst danach die Angaben je Art
(`acceptance-3`); in der Migration erst Bindung und Umsetzen
(`acceptance-10`), dann die Pflanzen auf der alten Spinat-Phase
(`acceptance-7`).

**Der Wertsatz ist vom Betreiber vorgegeben (2026-12-10), im Wortlaut, nicht
als Vorschlag der Planung.** Er hat drei Satzteile: das Markieren von Hand
(„mit einem Klick als Phase“), kein automatischer Weiterlauf danach, und der
Vorschlag des Wechsels im Dialog bei den dreizehn Arten. Nach dem Start des
Sprints ist der Satz nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-35 `acceptance-4`**: Steht eine
Pflanze einer der aufgenommenen Arten in einer der genannten Phasen, bietet
der Phasenwechsel-Dialog zusätzlich „Schossen (vorzeitig)“ an, abgesetzt von
den Phasen des linearen Pfads und mit einem Satz, was die Wahl bedeutet; für
jede andere Art und in jeder anderen Phase erscheint der Eintrag nicht. Kein
einzelnes Kriterium von F-35 deckt alle drei Satzteile. `acceptance-4` deckt
einen davon ganz (den Vorschlag im Dialog) und einen zum Teil (den Eintrag,
den der Nutzer mit einem Klick wählt, nicht dessen Wirkung); kein anderes
Kriterium deckt mehr, und es ist das Kriterium, das an der Oberfläche geprüft
wird (vitest am Dialog, E2E für eine Art). Welcher Satzteil nur über welches andere
Kriterium gedeckt ist, steht unter „Risks“.

**Reihenfolge der Sprints (Planung 2026-12-10).** Die Regel der Sprint-Spec
(§Lifecycle, `sprint/en.md:66-67`): Mehrere Sprints dürfen zugleich `planned`
sein; der nächste Sprint ist immer der niedrigste geplante, befördert wird nur
dieser, und höchstens ein Sprint ist `active`. Für diesen Sprint heißt das:

- **Nummer 8.** Sprintnummern sind streng monoton; Sprint 6 trägt R-27,
  Sprint 7 den Handlauf zu F-15 (R-19). Dieser Sprint folgt beiden der Nummer
  nach.
- **Status `planned`.** `sprint-plan` schreibt nur `planned`; die Beförderung
  `planned → active` gehört `sprint-execute` und geschieht mit dem Übergang
  `ready → in_progress` von F-35.
- **Start erst, wenn Sprint 8 der niedrigste geplante Sprint ist.** Solange
  Sprint 6 oder Sprint 7 `planned` ist, ist Sprint 8 nicht der nächste Sprint;
  ein Start von F-35 wird dann abgelehnt. Ist einer der beiden `active`,
  scheitert die Beförderung an „höchstens ein aktiver Sprint“.
- **Sprint 7 verlässt `planned` nicht von selbst.** Er wird von Hand auf
  `active` gesetzt, wenn der Handlauf mit rund 500 MiB terminiert ist
  (Betreiberentscheidung vom 2026-12-10, vierte Runde, in der Datei von
  Sprint 7). Bis dahin bleibt er `planned` und steht in der Reihenfolge vor
  diesem Sprint, auch wenn Sprint 6 längst geschlossen ist. Sprint 8 kann
  deshalb erst starten, wenn Sprint 6 nicht mehr `planned` und nicht `active`
  ist und Sprint 7 weder `planned` noch `active` ist (gestartet und in
  `review` oder `closed`, oder `cancelled`, auch unmittelbar aus `planned`).

Die Planung biegt diese Regel nicht: F-35 ist `ready`, aber nicht startbar,
solange ein Sprint mit kleinerer Nummer `planned` oder `active` ist. Was das
für den Betreiber bedeutet, steht unter „Risks“.

**Start am 2026-12-27 auf Anweisung des Betreibers (Betreiberentscheidung vom
2026-12-27, Issue #3152).** Sprint 7 ist seit dem 2026-12-27 `closed`
(PR #3392), damit ist dieser Sprint der niedrigste geplante. F-35 ist auf
`in_progress` gesetzt; das hat den Sprint auf `active` befördert und R-28 auf
`active`. Der Wertsatz ist seitdem eingefroren. Der Wertnachweis bleibt
`acceptance-4` mit der oben beschriebenen Teildeckung; der Betreiber hat das
vor dem Start bestätigt. Vor dem Start liefen ein Readiness-Lauf (Go, zwei
Warnungen: Teildeckung des Wertnachweises, fehlender Konsistenzlauf) und der
Konsistenzlauf gegen `e72dff0e5` (F-35 bleibt `ready`; Ergebnis und
Festlegung (9) in der Feature-Datei unter „Re-run 2026-12-27“). `last_commit`
nennt den Stand von `develop` beim Start.

## Features

- [F-35](../features/premature-bolting-phase-sequence.md) — status: done

## Out of scope

- Ein automatischer Auslöser oder Schwellenwerte für das vorzeitige Schossen (Tageslänge, Hitze, Trockenheit) — Betreiberentscheidungen vom 2026-11-27 und 2026-11-28 (R-28): nur Markierung des Handwechsels; die kritische Tageslänge des Spinats (13 h) bleibt an seinem Lebenszyklus.
- Weitere Arten über die dreizehn hinaus (kein Dill, kein Lauch; fehlende Arten sind nicht Teil) — R-28, Betreiberentscheidung vom 2026-11-27.
- Eine eigene Phasensequenz je Art (Option C) — abgelehnt (2026-11-28); reicht keine vorhandene Sequenz, entsteht eine neue geteilte Vorlage.
- Eine neue Ablehnung von Phasenwechseln: Ein Wechsel nach „Schossen“ für eine andere Art oder aus einer anderen Phase bleibt über die API möglich wie heute; er wird nur nicht markiert (F-35 `acceptance-5`, Betreiberentscheidung vom 2026-12-10, dritte Runde).
- Der Vorschlag der Ausfallursache selbst (`failure_cause_engine.py`, F-19, R-20) — bleibt, wie er ist; F-35 baut nur seine Voraussetzung.
- Das planmäßige Schossen zweijähriger Arten als Eintrag des linearen Pfads (REQ-003 D1) — bleibt unberührt.
- R-27 (gemessener Regen und Bewässerung, F-28, F-36, F-29, F-31, F-30) — Sprint 6.
- F-15 / R-19 (Handlauf mit rund 500 MiB) — Sprint 7.

## Risks

- **Der Verifizierer deckt den Wertsatz nicht allein.** F-35 `acceptance-4` weist nach, dass der Dialog den Wechsel für die aufgenommenen Arten in den genannten Phasen anbietet und für alle anderen nicht. Nicht gedeckt sind drei Dinge, je nur über ein anderes Kriterium desselben Features: (1) **„die Pflanze läuft danach nicht automatisch weiter“** steht nur in `acceptance-2` (der automatische Weiterlauf setzt die Phase „Schossen“ nicht fort, der Dialog bietet aus ihr keinen weiteren Wechsel an); `acceptance-8` deckt die Gegenrichtung (kein automatischer Lauf *nach* „Schossen“) und steht nicht im Wertsatz. (2) **„markiert es … als Phase“ im Ergebnis** – dass der Klick die Markierung im Phasenverlauf setzt (`is_premature: true`) – steht nur in `acceptance-5`; `acceptance-4` zeigt den Eintrag, nicht seine Wirkung. (3) **„dreizehn“** – dass genau diese dreizehn Arten die Angabe tragen – steht nur in `acceptance-3`; `acceptance-4` spricht von „einer dieser Arten“. Das Schließen des Sprints prüft formal nur `acceptance-4`; da F-35 das einzige Feature ist und für `done` alle zehn Kriterien abgehakt sein müssen, sind `acceptance-2`, `-3` und `-5` beim Schließen trotzdem erfüllt. Der Wortlaut der Kriterien ist nicht geändert.
- **Sprint 8 hängt in der Reihenfolge hinter Sprint 7.** Nach der Sprint-Spec ist der nächste Sprint immer der niedrigste geplante. Sprint 7 wird erst von Hand gestartet, wenn der Handlauf terminiert ist; solange das nicht geschieht, kann F-35 nicht starten, auch nach dem Ende von Sprint 6. Die Betreiberentscheidung „eigener Sprint nach Sprint 6“ (2026-12-10, zweite Runde) nennt Sprint 7 nicht als Bedingung; die Nummer 8 macht ihn dazu. Innerhalb der Spec gibt es dafür nur Wege, die der Betreiber entscheidet (den Handlauf terminieren und Sprint 7 starten; oder Sprint 7 über `planned → cancelled` beenden und den Handlauf später unter einer höheren Nummer neu planen). Die Planung hat keinen davon gewählt.
- **Der Dialog-Eintrag setzt die Sequenz-Bindung voraus.** `acceptance-4` ist erst erfüllbar, wenn die Arten an Gemüse-Sequenzen gebunden sind (`acceptance-10`) und die Angaben je Art gesetzt sind (`acceptance-3`); elf der dreizehn Arten hängen nach dem Seed-Code heute an `indoor_default` (aus dem Code abgeleitet, nicht gegen eine Datenbank geprüft).
- **Drei Sätze sind nach dem letzten Konsistenzlauf nachgetragen und nicht geprüft.** Festlegung (8) der Planung – eine beendete Pflanze (`removed_on` gesetzt) bekommt keinen neuen Verlaufseintrag, ihr wird nur die aktuelle Phase umgeschrieben – steht seit dem zweiten Lauf der fünften Runde (gegen `955e146e9`) als je ein Satz in F-35 `acceptance-7` und `acceptance-10` und als Entsprechung in deren Hooks (samt der Einschränkung „nicht beendete Pflanze“ im Satz davor). Der Befund im Frontmatter von F-35 trägt dafür `revisit-after`. Ein Konsistenzlauf gehört vor den Start von F-35 (`feature-decompose`); die Readiness-Prüfung zu Sprint 6 (fünfter Lauf) nennt denselben Punkt.
- **Nacharbeit beim Feature-Start (aus den Consistency notes von F-35, fünfte Runde).** Festlegung (7) – die Umsetz-Regel gilt auch für Pflanzen im alten Schlüsselraum – ist gegen eine Datenbank zu bestätigen oder zu widerrufen; offen als Entwurfsarbeit sind die Basis der Dauer am abgeschlossenen Eintrag, die Zyklusnummer (das Pflanzen-Modell hat kein Feld dafür) und der Wert des Wechselgrundes; der Randfall einer Nicht-Spinat-Pflanze auf dem alten Spinat-Schlüssel `bolting` fällt unter keine der beiden Regeln (ein Halbsatz beim Start). Ein Widerruf am Kern eines Kriteriums verlangt einen weiteren Konsistenzlauf.
- **Offene, nicht blockierende Punkte (aus „Open questions“ von F-35).** Fehlklick im Dialog: Der Dialog bietet aus „Schossen“ nichts an, auch nicht die erzwungene Korrektur; der Nutzer käme nur über die API zurück – braucht den Betreiber, sperrt nichts. Der Steckbrief-Abschnitt „Vorzeitiges Schossen“ als Quelle ist Lesart der Planung, nicht ausdrücklich gesagt. Welche Sequenz zu welcher Art passt, ist eine Fachfrage für den Steckbrief. Die Lesart zu „keine Ablehnung“ (auch aus „Schossen“ heraus) ist vor dem Start von `acceptance-5` widerrufbar.
- **Umfang.** Zehn Kriterien in einem Feature über Spec, Modell, Seed, Engine, Dialog, Migration und Doku; ob F-35 geteilt wird, ist nicht entschieden. Eine Teilung nach dem Start des Sprints änderte die Feature-Liste und träfe den Verifizierer.
- **Migration mit sichtbarer Folge.** Bestandspflanzen der umgebundenen Arten stehen nach der Migration in einer anderen Phase als zuvor, und ein zeitgesteuerter Weiterlauf zählt für sie ab der Migration (Festlegung (1), widerrufbar). Das Sequenz-Modell kennt bisher kein „außerhalb des linearen Pfads“; der Entwurf führt es neu ein.
- **Nachweis nur in der Integrationsstufe.** `acceptance-6` braucht eine echte ArangoDB (CI); lokal kann ein Test, der die Datenbank versehentlich erreicht, grün sein.
- **Kopplung an Sprint 6.** F-36 (R-27) verlangt für jeden Phasenschlüssel der Seed-Sequenzen eine Saisonstufe; jede neue Vorlage aus F-35 muss auf eine Kernrolle auflösen. `acceptance-1` ändert REQ-003 E5, der Guard aus F-19 muss dabei grün bleiben.

### Readiness-Prüfung 2026-12-10 (erster Lauf)

Lauf von `sprint-readiness-reviewer` (Version vom Agenten nicht bestimmbar, `@unknown`) gegen den Arbeitsbaum auf `5bd10f158` mit den Änderungen dieser Planung, nur lesend; den Git-Stand konnte der Agent nicht prüfen. **Verdikt: NO-GO für `planned → active` — 1 Blocker, 2 Warnungen, 3 Hinweise.** Als `planned` kann die Datei so stehen: In Sprint-Datei, Feature-Verknüpfung und Roadmap-Verknüpfung fand der Agent keinen Blocker (Frontmatter, Sektionen, `features` gleich Body-Liste gleich `F-35.sprint`, genau ein Verifizierer, R-28 `detail: fine` mit `target_sprint: 8`).

- **Blocker — Reihenfolge.** Sprint 6 und Sprint 7 sind `planned`; Sprint 8 ist nicht der niedrigste geplante Sprint, der Übergang `ready → in_progress` von F-35 wird abgelehnt (`sprint/en.md:66-67`, `feature/en.md:89`). Der Befund richtet sich gegen einen Start jetzt, nicht gegen die Planung. Weg: Sprint 6 und danach Sprint 7 über `sprint-execute` starten und aus `active` bringen; oder Sprint 7 über `planned → cancelled` beenden und den Handlauf unter höherer Nummer neu planen (Betreiberentscheidung, kostet eine Sprintnummer). Umnummerieren scheidet aus. Danach die Prüfung erneut laufen lassen.
- **Warnung 1 — der Verifizierer deckt den Wertsatz nicht direkt.** Der Agent hat `acceptance-4` selbst gegen den Wertsatz gelesen: Voll gedeckt ist einer von drei Satzteilen (der Vorschlag im Dialog, samt Negativfall; „dreizehn“ aus `acceptance-3`); „markiert … als Phase“ nur zum Teil (Wirkung in `acceptance-5`; „mit einem Klick“ steht in keinem Kriterium, und der Hook sagt nicht, ob das E2E den Wechsel ausführt); „läuft danach nicht automatisch weiter“ gar nicht (allein `acceptance-2`). `sprint/en.md:74` verlangt, dass das benannte Kriterium den Wertsatz direkt verifiziert; bei strenger Lesart ist das ein nicht erfülltes MUST, der Agent stuft es als Warnung ein, weil Marker und Kriterium existieren. Die Absicherung über „alle zehn Kriterien für `done`“ trägt nur, solange F-35 nicht geteilt wird. Vorschlag des Agenten: ein eigenes Ende-zu-Ende-Kriterium als neuer Verifizierer (gelistete Art in gelisteter Phase, Eintrag wählen, Pflanze steht in „Schossen“ mit Markierung, der Weiterlauf setzt sie nicht fort) über `feature-decompose`; Alternativen: `acceptance-4` erweitern, den Wertsatz vor dem Start durch den Betreiber kürzen, oder belassen. Die Planung hat kein Kriterium geändert oder ergänzt; das entscheidet der Betreiber.
- **Warnung 2 — Konsistenzlauf deckt den jetzigen Kriterientext nicht.** Festlegung (8) steht nach dem Lauf gegen `955e146e9` in `acceptance-7`, `-10` und den Hooks; `feature/en.md:81` verlangt für Änderungen am Kernwortlaut in `ready` einen neuen Lauf. Weg: `feature-decompose`, sinnvoll in einem Durchgang mit Warnung 1 und vor dem Start von F-35.

Hinweise: Form der Kriterien (zehn an der Schwelle; `acceptance-2`, `-5`, `-7`, `-8`, `-10` bündeln mehrere Prüfungen; „sichtbar abgesetzt“ im Verifizierer hat kein bestimmtes Soll; Reihenfolge-Bedingungen in `acceptance-1` und `-10` sind am Endzustand nicht prüfbar); in F-35 die zusätzliche Sektion „Betreiberentscheidungen“ und kein erhaltener Befundblock für den ersten Lauf der fünften Runde; R-28 ist `fine` für den dritten Sprint in der Reihe (zulässig, berührt nur ein SHOULD der Roadmap-Spec).

Nicht gelesen hat der Agent Quellcode, Tests, Steckbriefe, REQ-003, Issue #3152, die Git-Historie, Sprint 6 und 7 über Frontmatter und Überschriften hinaus (die Entscheidung zum Handstart von Sprint 7 ist ungeprüft), `goals.md` und `mission.md` außer per Suche, F-19 und F-36 im Volltext.

## Review notes

**Abschluss (sprint-review, 2026-12-28): `closed`.** Der Übergang lief über
`review` nach `closed`. Gestartet wurde der Sprint am 2026-12-27 von Hand
(Betreiberfreigabe vom selben Tag), wie Sprint 7.

**Stand der Features.** F-35 ist `done`, alle zehn Kriterien sind abgehakt.
Die Umsetzung liegt mit PR #3405 (`59d3256c7`) auf `develop`, die Korrektur
der Hand-Bindungen mit PR #3409 (`e89453615`). Kein Feature wurde aus der
Liste genommen; es gibt keinen Übertrag.

**Wertnachweis.** `features/premature-bolting-phase-sequence.md`,
`acceptance-4` (abgehakt). Belegt durch die vitest-Fälle des
Phasenwechsel-Dialogs und den Browser-Test TC-003-049 (Salat in der
Erntephase), grün in zwei Läufen von `e2e-nightly` mit Profil `light` auf
`develop` (Läufe 52189073928 und 52206574350). Der Smoke-Lauf des PR enthielt
den Test nicht. Der Wertsatz ist, wie am 2026-12-10 vermerkt, nur teilweise
durch dieses eine Kriterium gedeckt.

**Abgleich der Kriterien.** Ein nur lesender Abgleich gegen `59d3256c7` am
2026-12-28 fand eine Abweichung und eine offene Frage. Die Abweichung: v0116
ließ eine Bindung mit `bound_by: manual` stehen, entgegen der
Betreiberentscheidung vom 2026-12-27; behoben mit PR #3409. Die Frage: Der
Phasenwechsel eines Pflanzdurchlaufs lehnt eine unbekannte oder fremde
Zielphase mit 422 ab, gegen den Wortlaut von `acceptance-5`; der Betreiber hat
am 2026-12-28 entschieden, dass die Ablehnung bleibt (Ausnahme in der
Feature-Datei). Nachgezogen wurden zwei Tests: die Abschlussangaben am offenen
Eintrag der alten Spinat-Phase (#3409) und das Beenden einer geschossenen
Pflanze (mit diesem Abschluss).

**Testlücken, die offen bleiben.** Kein Test hält fest, dass die 13 h des
Spinats an seinem Lebenszyklus bleiben (`acceptance-3`) und dass der
Schoss-Eintrag im Dialog durch eine Trennlinie abgesetzt ist (`acceptance-4`).
Der alte Phasenschlüssel als Ziel ist nur auf Engine-Ebene geprüft, und keine
Fixture-Pflanze einer nicht gelisteten Art belegt „jede andere aktuelle Phase
bleibt“ (`acceptance-7`). Die Gegenprobe gegen den alten Schlüsselraum ist im
PR nicht festgehalten (`acceptance-8`). Logzeile der Migration und
Startbericht sind über die Berichtsdetails und die Engine-Funktion geprüft,
nicht als Ausgabe (`acceptance-10`).

**Artefakt.** `develop@e8945361 (PR #3409)`, in der Form der Sprints 3 bis 7.
Geprüft: `git rev-parse e89453615` →
`e89453615abf6866542449a4e6199cf74295140e`;
`git merge-base --is-ancestor e89453615 HEAD` → Exit 0. `artifact_ref` und
`last_commit` hat dieses Review eingetragen, weil der Sprint von Hand
gestartet wurde. Die Pflichtchecks der PRs #3405 und #3409 waren grün;
`mkdocs build --strict` lief am 2026-12-28 lokal ohne Warnung.

**Release-Kette.** Skipped: release-notes-curate / release-publish-trigger;
reason: der Betreiber hat festgelegt, kein Release auszulösen; er stößt die
Veröffentlichung selbst an.

**Blog-Trigger.** Keine unverbrauchten Zurückstellungen
(`project/blog-triggers/` gibt es nicht).

**Bekannte Grenzen, die offen bleiben.** Eine Installation, die v0116 vor
#3409 von `develop` ausgeführt hat, behält eine `manual`-Bindung. Ein Rollback
nach v0116 ohne Backup ist nicht vorgesehen. Mandanteneigene Arten bekommen
keine Angabe und damit kein Schoss-Angebot. Ein Fehleintrag lässt sich nur
über die API mit `force` korrigieren. Folge-Issues: #3402 (Erntefenster und
Dauern der Gemüse-Vorlagen), #3404 (Sperre des Einzelwechsels für
Durchlauf-Pflanzen ist nicht verdrahtet), #3393 (Import auf einer fremden
Installation).
