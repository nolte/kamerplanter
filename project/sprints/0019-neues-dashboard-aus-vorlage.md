---
number: 19
status: closed
started: 2026-12-31
ended: 2026-12-31
value_statement: Wer ein neues Dashboard anlegt, wählt eine von fünf Vorlagen und hat sofort ein passendes, frei änderbares Dashboard mit echten Daten.
artifact_ref: "develop@71890005 (PR #3487)"
last_commit: 7189000579f830dce1bda03700101c59b41acd1c
roadmap_items: [R-22]
features: [F-54, F-53]
---

## Goal

Nach R-21 beginnt ein neues Dashboard leer oder mit dem Standard der
Erfahrungsstufe. Wer es für einen bestimmten Zweck braucht, sucht sich die
Widgets selbst zusammen. Nach diesem Sprint bietet der Dialog zum Anlegen fünf
Vorlagen an – Zimmerpflanzen, Balkon, Gemüsegarten, Gewächshaus, Hydrokultur –,
und die Wahl ergibt sofort ein eigenes Dashboard mit passenden,
voreingestellten Widgets, das sich wie jedes andere ändern lässt. Damit die
Hydrokultur-Vorlage mehr zeigt als eine Zahl, wird das Tank-Widget zur
Übersicht je Tank ausgebaut (R-22, Issue #3141, Epic #2502 Workstream 6).

Der Sprint enthält zwei Features in dieser Reihenfolge:
[F-54](../features/tank-status-widget.md) zuerst (Tank-Übersicht mit Füllstand
und nächstem Wartungsschritt je Tank), danach
[F-53](../features/dashboard-templates.md) (die fünf Vorlagen im
Anlegen-Dialog). Beide Features sind nach den Konsistenzläufen vom 2026-12-26
`ready`; die Läufe sind nach dem Abschluss von Sprint 9 zu wiederholen.

**Der Wertsatz ist vom Betreiber am 2026-12-31 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-53 `acceptance-2`**: Wer eine Vorlage
wählt, erhält ein eigenes Dashboard mit einer Ansicht und den Widgets der
Vorlage, das sich umbenennen, bearbeiten und löschen lässt. Welcher Satzteil
nur über ein anderes Kriterium gedeckt ist, steht unter „Risks“.

**Betreiberentscheidungen 2026-12-26 (Issue #3141).** R-22 wird jetzt im Detail
geplant; der Plan beruht auf F-22 bis F-24, wie sie beschrieben sind, und darf
nach der Lieferung von R-21 angepasst werden. Das Tank-Widget wird als zweites
Feature ausgebaut, die Hydrokultur-Vorlage kommt damit. Vorlagen gibt es nur im
Anlegen-Dialog aus F-23, nicht im Onboarding. Ein Widget, das der Nutzer nicht
sehen kann, wird weggelassen und genannt. Vorlagen tragen keinen Standortfilter.

**Reihenfolge der Sprints.** Sprint 19 setzt den Abschluss von Sprint 9 (R-21)
voraus: F-54 braucht den gemeinsamen Katalog aus F-22, F-53 zusätzlich den
Dialog aus F-23 und die Einstellungen aus F-24. Der nächste Sprint ist immer
der niedrigste geplante, und höchstens einer ist `active` (Sprint-Spec
§Lifecycle); Sprint 19 kann also erst starten, wenn die Sprints 7 bis 18 weder
`planned` noch `active` sind.

**Kein MVP.** R-22 trägt `mvp: false`. Ein Feature eines solchen Eintrags kann
erst nach `in_progress` gehen, wenn `project/mission.md` `mvp_status:
stabilised` führt (Feature-Spec §Lifecycle and gates; Mission-Spec,
Stabilisierungs-Gate). Heute steht dort `in_progress`. Der Sprint kann deshalb
nicht starten, bevor der MVP stabilisiert ist, auch wenn alle früheren Sprints
geschlossen sind.

**Start am 2026-12-31 als Ausnahme.** Der Betreiber hat am 2026-12-31 (Issue
#3141) entschieden, den Sprint vor der Stabilisierung des MVP und vor den
Sprints 12 bis 18 zu bauen. Sprint 11 ist geschlossen, kein anderer Sprint ist
`active`; F-54 und F-53 kommen in einem PR, R-22 ist seitdem `active` und der
Wertsatz eingefroren. `last_commit` nennt den Stand von `develop` beim Start.

## Features

- [F-54](../features/tank-status-widget.md) — status: done
- [F-53](../features/dashboard-templates.md) — status: done

## Out of scope

- Ein Vorschlag einer Vorlage im Onboarding oder an anderer Stelle als im Anlegen-Dialog — Betreiberentscheidung 2026-12-26.
- Standortfilter in Vorlagen — Betreiberentscheidung 2026-12-26; die Widgets zeigen den ganzen Garten.
- Eigene Vorlagen eines Gartens oder Nutzers, eine bleibende Verbindung zwischen Dashboard und Vorlage, mehrere Ansichten je Vorlage und „Vorlage auf ein bestehendes Dashboard anwenden“ — Festlegungen der Planung, widerruflich.
- Daten für die Widgets Ernte, Pflanzenschutz, Phasen, Onboarding-Fortschritt und Gemeinschaft — sie zeigen weiter „In Vorbereitung“ und stehen in keiner Vorlage.
- Messwerte erfassen oder Wartung abhaken im Tank-Widget — es zeigt nur an (F-54).
- Eine je Tank einstellbare Füllstand-Schwelle — offene Frage in F-54, kein Teil des Sprints.
- Sensor- und Home-Assistant-Widgets sowie das Teilen von Dashboards (REQ-045 Phase 2) — später (R-21, Betreiberentscheid 2026-11-17).

## Risks

- **Geplant auf einem Fundament, das nicht gebaut ist.** F-22, F-23 und F-24 sind `ready` und nicht gebaut. Dialog, Modell, gemeinsamer Katalog, Einstellungsschema und die Einstellungen der Pflege-Widgets, auf denen beide Features aufsetzen, existieren nur als Beschreibung. Die Konsistenzläufe von F-53 und F-54 sind nach dem Abschluss von Sprint 9 zu wiederholen, auch wenn sie vorher schon gelaufen sind.
- **Sichtbarkeit: entschieden, aber gegen den heutigen Code.** Frontend und Backend binden `winter_protection` und `care_reminders` heute an verschiedene Module, und nur das Frontend bindet `tank_status` an Smart Home und rechnet die Erfahrungsstufe ein; ein Einsteiger bekäme danach aus „Balkon“, „Gemüsegarten“ und „Gewächshaus“ kein `winter_protection` und aus „Hydrokultur“ keine Tank-Übersicht. Betreiberentscheidungen 2026-12-26 (zweite Runde): Widgets einer gewählten Vorlage erscheinen unabhängig von der Erfahrungsstufe, und die Tank-Übersicht braucht kein Smart Home. F-22 `acceptance-3` legt die Regel nicht fest; F-53 und F-54 müssen sie in beiden Katalogen setzen.
- **Zweite Änderung an REQ-045 nach F-22.** F-22 `acceptance-6` schreibt REQ-045 auf v2 um; F-53 `acceptance-7` ändert die Spec danach ein weiteres Mal. F-54 `acceptance-7` ändert REQ-009, F-53 außerdem REQ-042 (Erfahrungsstufe bei Vorlagen-Widgets).
- **Engine-Änderung in F-54.** „Noch nie ausgeführt“ statt eines mitwandernden Termins ändert `tank_engine.py` (Betreiberentscheidung 2026-12-26).
- **Der Verifizierer deckt den Wertsatz nicht allein.** F-53 `acceptance-2` weist nach, dass aus einer Vorlage ein eigenes, frei änderbares Dashboard entsteht. „Eine von fünf Vorlagen“ steht in F-53 `acceptance-1`, „mit echten Daten“ in F-53 `acceptance-3` und für die Hydrokultur in F-54 `acceptance-1` bis `-3`. Beim Schließen sind sie erfüllt, weil beide Features für `done` alle Kriterien brauchen; das trägt nur, solange kein Feature aus dem Sprint genommen wird.
- **Zwei Vorlagen, ein Inhalt.** Gemüsegarten und Gewächshaus bestehen aus denselben sechs Widgets in anderer Reihenfolge und mit anderen Voreinstellungen.
- **Anforderungen nicht im Interview erhoben.** `project/requirements/dashboard-templates.md` beruht auf vier Auswahl-Antworten des Betreibers und auf Festlegungen der Planung; sein `U_gate` liegt bei 0.55 und damit unter der Schwelle von 0.8. Die Zusammensetzung der Vorlagen hat der Betreiber nicht im Einzelnen gesehen.
- **Offene Fragen in den Features.** F-54: wann die Tank-Übersicht verfügbar ist, ob die Schwelle einstellbar wird, was „auffällig“ heißt. F-53: ob der Hinweis auf fehlende Widgets zum Einschalten verlinkt, und gleiche Namen bei zweitem Anlegen.
- **Nichts ist gebaut.** Von den 14 Kriterien ist keines erfüllt; vorhanden sind die Tank-Endpunkte, die Zählung `tanks_low` und die Widgets, die die Vorlagen verwenden. Die Aussage stammt aus gelesenem Code, kein Test ist gelaufen.

## Review notes

**Abschluss (2026-12-31): `closed`.** Der Übergang lief über `review` nach
`closed`, im autonomen Lauf mit Betreiberfreigabe vom selben Tag.

**Stand der Features.** F-54 und F-53 sind `done`, alle Kriterien sind
abgehakt. Die Umsetzung liegt mit PR #3487 auf `develop`. Kein Feature wurde
aus der Liste genommen; es gibt keinen Übertrag. R-22 ist damit `done`, Issue
#3141 ist geschlossen.

**Wertnachweis.** `features/dashboard-templates.md`, `acceptance-2` (abgehakt).

**Browser-Tests.** `e2e-nightly`, Profil `full`, Lauf 52960171103 auf dem Zweig
von #3487: grün, 866 Tests, darunter `TestDashboardFromTemplate`. Danach kamen
auf dem Zweig noch Korrekturen dazu; auf dem PR lief `e2e-smoke` grün.

**Artefakt.** `develop@71890005 (PR #3487)`, in der Form der Sprints 3 bis 11.
Geprüft: `git rev-parse 71890005` →
`7189000579f830dce1bda03700101c59b41acd1c`;
`git merge-base --is-ancestor 71890005 HEAD` → Exit 0.

**Release-Kette.** Skipped: release-notes-curate / release-publish-trigger;
reason: der Betreiber hat festgelegt, kein Release auszulösen; er stößt die
Veröffentlichung selbst an.

**Blog-Trigger.** Keine unverbrauchten Zurückstellungen
(`project/blog-triggers/` gibt es nicht).
