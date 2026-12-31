---
number: 9
status: closed
started: 2026-12-30
ended: 2026-12-31
value_statement: Wer mehrere Bereiche pflegt, legt sich je Garten eigene Dashboards mit Ansichten an, wechselt zwischen ihnen und hakt fällige Aufgaben und Pflege-Erinnerungen direkt auf dem Dashboard ab; das bisherige Layout bleibt erhalten.
artifact_ref: "develop@d79293b2 (PR #3481)"
last_commit: d79293b2073c8bd79fb9f8bbc8fb37a7f49fb147
roadmap_items: [R-21]
features: [F-22, F-23, F-24]
---

## Goal

Heute hat jeder Nutzer genau ein Dashboard, für alle Gärten gleich, und die
Pflege-Widgets zeigen nur Zahlen. Nach diesem Sprint legt jeder Nutzer pro
Garten (Mandant) bis zu zehn Dashboards mit je bis zu zehn Ansichten an,
wechselt per Auswahl und Tabs und fügt Widgets ab 600 px Breite direkt auf dem
Dashboard hinzu; „Aufgaben heute“, „Pflege-Erinnerungen“ und die
Pflanzen-Übersicht zeigen Pflanze, Fälligkeit und Dringlichkeit und lassen sich
dort abhaken, bestätigen oder verschieben (R-21, Epic #2502).

Der Sprint enthält drei Features in dieser Reihenfolge:
[F-22](../features/dashboard-model-v3.md) zuerst (Modell pro Nutzer und
Mandant, Katalog, Übernahme des bisherigen Layouts), danach
[F-23](../features/dashboard-and-view-management.md) (Auswahl, Tabs, Verwalten,
Katalog auf dem Dashboard) und
[F-24](../features/actionable-care-widgets.md) (handlungsfähige Pflege-Widgets).
F-24 setzt auf dem Stand auf, den F-30 (Sprint 6) am Pflege-Dashboard-Endpunkt
hinterlässt.

**Der Wertsatz ist vom Betreiber am 2026-12-25 freigegeben**, im Wortlaut des
Vorschlags der Planung. Nach dem Start des Sprints ist er nicht mehr änderbar.

Der value-verifizierende Nachweis ist **F-23 `acceptance-2`**: Dashboards und
Ansichten lassen sich anlegen, umbenennen, duplizieren, sortieren und nach
Rückfrage löschen. Kein einzelnes Kriterium deckt den ganzen Wertsatz; welcher
Satzteil nur über welches andere Kriterium gedeckt ist, steht unter „Risks“.

**Smartphone (Betreiberentscheidungen 2026-12-25, Issue #2502).** Unter 600 px
gibt es keinen Bearbeiten-Modus (REQ-045 §3.8, #3360) und kein Hinzufügen auf
dem Dashboard; Hinzufügen, Entfernen, Reihenfolge und Größe laufen dort über
die Einstellungssektion, die die Ansicht bearbeitet, aus der sie geöffnet wurde
(F-23 `acceptance-9`).

**Reihenfolge der Sprints.** Der nächste Sprint ist immer der niedrigste
geplante, und höchstens einer ist `active` (Sprint-Spec §Lifecycle). Sprint 9
kann erst starten, wenn die Sprints 6, 7 und 8 weder `planned` noch `active`
sind. Sprint 7 (Handlauf mit rund 500 MiB, F-15) wird von Hand gestartet.

**Start am 2026-12-30.** F-22 ist auf `in_progress` gesetzt; das hat den Sprint und
R-21 auf `active` befördert. Der Wertsatz ist seitdem eingefroren. `last_commit` nennt
den Stand von `develop` beim Start.

## Features

- [F-22](../features/dashboard-model-v3.md) — status: done
- [F-23](../features/dashboard-and-view-management.md) — status: done
- [F-24](../features/actionable-care-widgets.md) — status: done

## Out of scope

- Thematische Dashboard-Vorlagen (R-22, Issue #3141) — eigener Roadmap-Eintrag, geplant als Sprint 19, weiterhin kein MVP (Betreiberentscheidung 2026-12-26; löst „bleibt im Backlog“ vom 2026-12-25 ab).
- Teilen von Dashboards und ein Mandanten-Standard (REQ-045 Phase 2) sowie Sensor- und Home-Assistant-Widgets — später (R-21, Betreiberentscheid 2026-11-17).
- Ein Bearbeiten-Modus oder das Hinzufügen von Widgets auf dem Dashboard unter 600 px — Betreiberentscheidungen 2026-12-24 (#3360) und 2026-12-25.
- Vermerk und Zurückholen regenverschobener Gießaufgaben im Pflege-Widget — das Widget blendet sie nur aus; beides bleibt in der Aufgabenliste (F-30, Betreiberentscheidung 2026-12-25).
- Änderungen an den Aufgaben- und Pflege-Schnittstellen selbst (R-15, F-9) — F-24 konsumiert sie nur.

## Risks

- **Der Verifizierer deckt den Wertsatz nicht allein.** F-23 `acceptance-2` weist das Anlegen und Verwalten nach. „Wechselt zwischen ihnen“ steht in F-23 `acceptance-1`, „hakt … direkt auf dem Dashboard ab“ in F-24 `acceptance-1` und `-2`, „das bisherige Layout bleibt erhalten“ in F-22 `acceptance-2`. Beim Schließen sind sie erfüllt, weil alle drei Features für `done` alle Kriterien brauchen; das trägt nur, solange kein Feature aus dem Sprint genommen wird.
- **Umfang.** 22 Kriterien über drei Features, darunter ein neues Datenmodell mit Übernahme des Bestands (F-22) und neun Kriterien in F-23 (über dem Richtwert von sieben).
- **F-23 `acceptance-9` ist entschieden** (Betreiber, Issue #2502): Bei direktem Aufruf ohne Herkunft bearbeitet die Einstellungssektion die zuletzt geöffnete Ansicht, die sich die App lokal merkt; nur ohne eine solche die erste Ansicht des Standard-Dashboards (2026-12-25). Unter 600 px ersetzt „Hinzufügen“ den Schalter, je Widget eine Instanz, entfernt wird je Instanz; „Konfigurieren“ und „Zurücksetzen“ bleiben (2026-12-30).
- **Pflege-Widget und Regenverschiebung.** Eine auf übermorgen regenverschobene Gießaufgabe bleibt im Widget bis zu ihrem Zieltag unsichtbar, auch bei einem Zeitraum von 3 oder 7 Tagen (folgt aus F-24 `acceptance-2`).
- **Kopplung an Sprint 6 und R-15.** F-24 erweitert denselben Endpunkt wie F-30; ändert F-9 (Sprint 12) die Verträge von Bestätigen, Verschieben oder Abhaken, ist F-24 neu zu prüfen. F-9 trägt dafür die Bedingung „Verträge unverändert“.
- **Konsistenzläufe.** Die Kriterien von F-22 bis F-24 wurden am 2026-12-25 nach den Läufen gegen `a4e1dca56` geändert und nachgeprüft; die letzten Klarstellungen an F-23 `acceptance-5` und `-9` (Rückfall-Ansicht, eine Instanz je Widget, Bezeichnungen) sind nach dem letzten Lauf eingetragen. Der Lauf vom 2026-12-30 deckt sie ab und fand nichts, was den Start von F-23 hindert.
- **Baustand 2026-12-30.** F-22 ist fertig (PR #3452). F-23 kommt in zwei PRs: erst Spezifikation, Schnittstelle, Store und Light-Modus, dann die Oberfläche. F-24 ist nicht begonnen.

## Review notes

**Abschluss (2026-12-31): `closed`.** Der Übergang lief über `review` nach
`closed`, im autonomen Lauf mit Betreiberfreigabe vom selben Tag.

**Stand der Features.** F-22, F-23 und F-24 sind `done`, alle Kriterien sind
abgehakt. Die Umsetzung liegt mit den PRs #3452 (F-22), #3474 (F-23) und #3481
(F-24) auf `develop`. Kein Feature wurde aus der Liste genommen; es gibt keinen
Übertrag.

**Wertnachweis.** `features/dashboard-and-view-management.md`, `acceptance-2`
(abgehakt). Belegt durch `DashboardPageManage.test.tsx`,
`test_user_dashboard_service.py` und den Browser-Test TC-045-007. Die übrigen
Satzteile decken F-23 `acceptance-1`, F-24 `acceptance-1` und `-2` und F-22
`acceptance-2`.

**Browser-Tests.** `e2e-nightly`, Profil `full`, Lauf 52914290015 auf dem
Zweig von #3481: grün, 869 Tests, darunter TC-045-007 bis -009 und TC-009-044
und -045. F-23 `acceptance-1` und `-7` waren bis dahin nur wegen dieses
ausstehenden Laufs offen.

**Artefakt.** `develop@d79293b2 (PR #3481)`, in der Form der Sprints 3 bis 8.
Geprüft: `git rev-parse d79293b2` →
`d79293b2073c8bd79fb9f8bbc8fb37a7f49fb147`;
`git merge-base --is-ancestor d79293b2 HEAD` → Exit 0.

**Release-Kette.** Skipped: release-notes-curate / release-publish-trigger;
reason: der Betreiber hat festgelegt, kein Release auszulösen; er stößt die
Veröffentlichung selbst an.

**Blog-Trigger.** Keine unverbrauchten Zurückstellungen
(`project/blog-triggers/` gibt es nicht).

**Bekannte Grenze, die offen bleibt.** Das Umbenennen einer Ansicht schickt die
Namen aller Ansichten; ein gleichzeitiges Umbenennen auf einem anderen Gerät
geht verloren.
