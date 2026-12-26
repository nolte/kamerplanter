---
id: F-54
title: Tank-Übersicht auf dem Dashboard
status: draft
roadmap_item: R-22
sprint: null
created: 2026-12-26
ended: null
verifies_sprint_value: null
consistency_check: null
---

## Description

Das Widget „Tank-Status“ zeigt heute eine einzige Zahl: wie viele Tanks unter
ihrer Füllstand-Schwelle liegen. Welcher Tank das ist, wie voll die anderen
sind und wann der nächste Wasserwechsel ansteht, erfährt man erst auf der
Tank-Seite. Für ein Hydrokultur-Dashboard ist das zu wenig.

Nach dieser Änderung zeigt das Widget jeden Tank des Gartens mit Namen, dem
zuletzt gemessenen Füllstand und dem nächsten fälligen Wartungsschritt. Ein
Tank unter seiner Schwelle und eine überfällige Wartung sind hervorgehoben, ein
Tipp auf die Zeile öffnet den Tank. Wer viele Tanks hat, stellt das Widget auf
„nur auffällige Tanks“. Gibt es noch keinen Tank, führt das Widget zum Anlegen.
Das Widget zeigt nur an; Messwerte erfassen und Wartung abhaken bleiben auf der
Tank-Seite.

Die Hydrokultur-Vorlage (F-53) wird mit diesem Ausbau ausgeliefert
(Betreiberentscheidung 2026-12-26 an Issue #3141).

**Woher die Daten kommen.** Das Widget lädt seine Daten selbst, so wie es
`weather_forecast` tut (`WeatherForecastWidget.tsx:41`, `:45`), und nicht über
die Sammelabfrage des Dashboards: Diese liefert je Widget-Typ einen Ausschnitt
(`dashboard/tenant_router.py:92-112`) und für `tank_status` nur die Zahl
`tanks_low` (`:103-104`); F-24 hat festgelegt, dass jede Widget-Instanz ihre
Daten mit ihren eigenen Einstellungen lädt. Die Tank-API reicht dafür heute
nicht in einem Zug: Die Liste nennt die Schwelle nicht
(`tanks/schemas.py:42-59`), den letzten Messwert gibt es nur je Tank einzeln
(`tanks/tenant_router.py:185-196`), und nur die fällige Wartung kommt für alle
Tanks zusammen (`:66-73`). Festlegung der Planung, widerruflich: Die Tank-API
bekommt einen lesenden Endpunkt, der je Tank des Gartens Name, letzten
Füllstand, „unter Schwelle“ und den nächsten Wartungsschritt in einer Antwort
liefert; die Sammelabfrage des Dashboards bleibt unverändert und behält
`tanks_low` für bestehende Layouts.

**Abhängigkeiten und Reihenfolge.** Nach F-22 (gemeinsamer Katalog mit
Einstellungsschema, eine Regel für die Verfügbarkeit). Vor F-53, das das Widget
in die Hydrokultur-Vorlage setzt.

## Acceptance criteria

- [ ] **acceptance-1** Das Widget zeigt jeden Tank des aktuellen Gartens mit Namen und dem zuletzt gemessenen Füllstand – in Prozent, in Litern oder beidem, je nachdem, was gemessen wurde, mit dem Zeitpunkt der Messung; ein Tank ohne Füllstand-Messung zeigt „kein Messwert“; ein Tipp auf den Tank öffnet dessen Seite, und Tanks anderer Gärten erscheinen nie.
- [ ] **acceptance-2** Ein Tank, dessen letzter Füllstand in Prozent unter seiner Schwelle liegt, ist als „niedrig“ gekennzeichnet – erkennbar auch ohne Farbe; ein Tank ohne Prozent-Messwert wird nie als niedrig gekennzeichnet.
- [ ] **acceptance-3** Je Tank zeigt das Widget den nächsten fälligen Wartungsschritt mit Art und Fälligkeit; Überfälliges ist hervorgehoben, und ein Tank ohne Wartungsplan zeigt das statt eines Termins.
- [ ] **acceptance-4** Die Einstellung „nur auffällige Tanks“ beschränkt die Anzeige auf Tanks mit niedrigem Füllstand oder überfälliger Wartung; sind keine auffällig, sagt das Widget das; zwei Instanzen mit unterschiedlicher Einstellung zeigen jeweils ihre eigene Auswahl, und eine ungültige Einstellung lehnt der Server mit 422 ab.
- [ ] **acceptance-5** Das Widget hat einen Lade-, einen Leer- und einen Fehlerzustand: Ohne Tanks führt es zum Anlegen eines Tanks, und ein Ladefehler lässt sich erneut versuchen, ohne dass der Rest des Dashboards betroffen ist.
- [ ] **acceptance-6** Ob das Widget verfügbar ist, entscheidet eine Regel, die in Oberfläche und Server gleich ist: Es ist verfügbar, sobald das Modul „Tanks“ sichtbar ist, auch wenn Smart Home ausgeschaltet ist (Empfehlung der Planung zur offenen Frage 1; vom Betreiber nicht entschieden).
- [ ] **acceptance-7** Die Nutzerdoku (DE + EN) beschreibt die Tank-Übersicht, und REQ-009 beschreibt, was `tank_status` zeigt.

## Test hooks

- **acceptance-1** — backend test of the new read endpoint (per tank: name, latest fill reading with `recorded_at`, tenant A never sees tenant B's tanks, a tank without a fill reading yields nulls) + vitest on the new `TankStatusWidget` (percent, litres, both, "kein Messwert", row link, links inert in edit mode) — pending
- **acceptance-2** — backend test: "low" uses the latest state carrying `fill_level_percent` and the tank's `low_threshold_percent`, and agrees with `count_below_threshold` for the same data; vitest: the low marking has a text or icon with an accessible name — pending
- **acceptance-3** — backend test: next step = the earliest `next_due` over the tank's active schedules, status `overdue` / `due_soon` / `ok`, no schedule → none; vitest rendering incl. "kein Wartungsplan" — pending
- **acceptance-4** — vitest: two instances with different settings fetch and show different lists, "nichts auffällig" state; contract test on the shared catalogue (config schema of `tank_status` FE == BE); backend 422 for an invalid config — pending
- **acceptance-5** — vitest: loading (registered via `usePendingWidget`), empty with link to `/standorte/tanks`, error with retry — pending
- **acceptance-6** — catalogue contract test (availability rule of `tank_status` FE == BE) + vitest: module `tanks` visible and smart home off → widget offered and rendered; module hidden → not available — pending
- **acceptance-7** — `mkdocs build --strict`; spec diff review of REQ-009 — pending

## Consistency notes

Konsistenzlauf steht aus.

**Gelesen bei der Planung (2026-12-26, kein Testlauf).**

- `tank_status` läuft auf `GenericWidget` (`widgetRegistry.ts:57`) und bekommt nur `{"tanks_low": …}` (`dashboard/tenant_router.py:103-104`), gezählt in `TankRepository.count_below_threshold` (`tank_repository.py:368`) über `DashboardService._tank_low_count` (`dashboard_service.py:178-186`).
- „Niedrig“ ist dort: der jüngste Messwert, der `fill_level_percent` trägt, liegt unter `low_threshold_percent` des Tanks, Standard 20 %; ein Tank ohne solchen Messwert zählt nie (`tank_repository.py:368-407`). `acceptance-2` übernimmt genau diese Regel.
- `GET /{key}/states/latest` liefert dagegen den jüngsten Messwert überhaupt (`tank_repository.py:173-185`), der keinen Füllstand tragen muss (`tank.py:49-50`, beide Felder optional). Das Widget braucht den jüngsten Messwert mit Füllstand, sonst widerspricht es der Zählung.
- Die Schwelle `low_threshold_percent` steht am Modell (`tank.py:35`), aber weder in `TankResponse` noch in `TankCreate`/`TankUpdate` (`tanks/schemas.py:8-59`). Über die API angelegte Tanks haben also 20 %.
- `GET /maintenance/due` liefert trotz des Namens jeden aktiven Wartungsplan aller Tanks mit `next_due`, `days_until` und `status` (`ok`, `due_soon`, `overdue`); ein nie ausgeführter Schritt gilt als jetzt fällig (`tank_service.py:220-246`, `tank_engine.py:479-513`, `schemas.py:169-177`).
- Alle lesenden Tank-Routen hängen an `get_current_tenant` (`tanks/tenant_router.py:66-96`, `:185-196`); jedes Mitglied darf lesen. Schreiben braucht eine Berechtigung (`:102`, `:163`); das Widget schreibt nicht.
- Messwerte lassen sich von Hand erfassen: `POST /{key}/states` (`:159-169`), `source` Standard `manual` (`schemas.py:74`). Ein Tank hat also auch ohne Smart Home einen Füllstand.
- Im Frontend hängt `tank_status` an Modul `tanks` und an `smart_home_enabled` (`dashboardWidgetCatalog.ts:130`, `useDashboardLayout.ts:68-76`), im Backend nur am Modul (`dashboard_widget_catalog.py:86`). Das Modul `tanks` selbst hängt nicht an Smart Home (`moduleCatalog.ts:142`); es ist ab der Stufe „Experte“ sichtbar.
- Tank-Seiten: `/standorte/tanks` und `/standorte/tanks/:key` (`AppRoutes.tsx:738`, `:746`).

**Beim Lauf zu erwarten.** Überlappung mit F-22 `acceptance-3` (ein Katalog, eine Regel für die Verfügbarkeit): F-54 legt für ein Widget die Regel und das Einstellungsschema fest, F-22 baut den Katalog, der beides trägt. Zeilen-Links im Widget brauchen einen Eintrag in `SELF_NAVIGATING_KEYS` (`WidgetFrame.tsx:41`), weil `tank_status` heute als Ganzes verlinkt ist (`dashboardWidgetCatalog.ts:130`); dieselbe Entwurfsarbeit nennt F-24 für seine Widgets.

**Nicht festgestellt.** Ob REQ-014 oder REQ-009 den Inhalt von `tank_status` genauer vorgeben als die Nennung in REQ-009 (`:156`, `:185`, `:1367`); ob die Tank-Seite ein Anlegen für Nutzer ohne Schreibrecht verbirgt; wie viele Tanks ein Garten üblicherweise hat (Länge der Liste im Widget).

## Risks

- **Fundament nicht gebaut.** Der gemeinsame Katalog und das Einstellungsschema kommen aus F-22 (`ready`, Sprint 9, nicht gebaut). Der Konsistenzlauf ist nach dem Abschluss von Sprint 9 zu wiederholen.
- **Sichtbarkeit nicht entschieden.** `acceptance-6` folgt der Empfehlung der Planung. Entscheidet der Betreiber anders, ändert sich das Kriterium, und mit ihm, wer aus der Hydrokultur-Vorlage eine Tank-Übersicht bekommt.
- **„Experte“ als Hürde.** Das Modul „Tanks“ ist nach dem heutigen Frontend erst ab der Stufe „Experte“ sichtbar. Ein Einsteiger, der die Hydrokultur-Vorlage wählt, bekäme das Widget dann nicht (F-53 `acceptance-4` nennt es ihm). Ob das so bleibt, hängt an F-22 `acceptance-3`.
- **Schwelle nicht einstellbar.** Alle über die API angelegten Tanks gelten unter 20 % als niedrig. Das Widget macht die Schwelle sichtbar wirksam, ohne dass man sie ändern kann.
- **Neuer Endpunkt.** Der lesende Endpunkt ist eine Festlegung der Planung. Die Alternative – eine Liste plus je Tank ein Aufruf – braucht keinen neuen Endpunkt, kennt aber die Schwelle nicht und wächst mit der Zahl der Tanks.
- **Kein MVP.** R-22 ist `mvp: false`; das Feature kann nicht nach `in_progress` gehen, solange `project/mission.md` nicht `mvp_status: stabilised` führt.

## Open questions

1. **Wann ist die Tank-Übersicht verfügbar?** Heute verlangt nur das Frontend zusätzlich Smart Home; F-22 `acceptance-3` verlangt eine Regel, nennt sie aber nicht.
   - **A – nur Modul „Tanks“ (Empfehlung).** Füllstand und Wartung lassen sich von Hand erfassen; das Widget zeigt keine Sensordaten im engeren Sinn, und das Modul „Tanks“ selbst hängt nicht an Smart Home.
   - **B – Modul „Tanks“ und Smart Home.** Wie heute im Frontend (#587). Dann fehlt das Widget allen, die Tanks von Hand führen, und die Hydrokultur-Vorlage ist für sie ohne Tank-Übersicht.
   - **C – Modul „Tanks“; Smart Home nur für Live-Sensorwerte.** Erst sinnvoll, wenn das Widget Live-Werte zeigt; das tut es nach diesem Feature nicht.
2. **Soll die Schwelle je Tank einstellbar werden?** Nicht Teil dieses Features. Empfehlung: eigenes Issue, wenn gewünscht.
3. **Was heißt „auffällig“?** `acceptance-4` liest es als „Füllstand niedrig oder Wartung überfällig“ (Lesart der Planung, widerruflich). Eine bald fällige Wartung (`due_soon`) zählt nicht dazu.

## References

- Issue #3141, Roadmap-Eintrag R-22
- `project/requirements/dashboard-templates.md` (R12, R19)
- Betreiberentscheidung 2026-12-26 an Issue #3141 (Tank-Widget ausbauen)
- Nach F-22 (Sprint 9); vor F-53
