# Roadmap

Diese Datei ist die Arbeits-Queue, die von `spec/project/roadmap/` geregelt wird.
Jeder Eintrag ist eine Level-3-Überschrift, gefolgt von einem `yaml`-Codeblock
(`id`, `title`, `detail`, `outcomes`, `target_sprint`, `mvp`, `status` — in dieser
Reihenfolge) und einem Freitext-Body. Der Detailgrad (`detail`: `fine` /
`coarse` / `backlog`) und der Status-Lebenszyklus (`status`: `proposed` →
`active` → `done`, dazu `cancelled` aus `proposed`/`active`) werden durch
`roadmap-plan` (Hinzufügen/Ändern) und `roadmap-refine` (Detail-Invariante)
durchgesetzt — nicht von Hand in dieser Datei.

Roadmap-Einträge tragen die IDs `R-1`, `R-2`, … monoton aufsteigend; eine ID wird
über die gesamte Projekt-Lebenszeit nie wiederverwendet. Die Queue startet leer:
Der erste von `roadmap-plan` vergebene Eintrag ist `R-1`. Outcome-IDs (`O-n` in
`goals.md`) sind ein davon unabhängiger Zähler — die Ströme nicht kreuzen.

Die folgenden Phasen sind reine Dokumentation (kein Schema). Einträge werden
ihnen über `roadmap-plan` zugeordnet.

## Phase 1 — Fundament & Kernpflege

<!-- Einträge werden ausschließlich über `roadmap-plan` hinzugefügt. -->

## Phase 2 — Stabilisierung & Betrieb

### R-14 — Stammdaten-Mandanten-Scoping (Species & Cultivar)

```yaml
id: R-14
title: Stammdaten-Mandanten-Scoping (Species & Cultivar)
detail: fine
outcomes: [O-4]
target_sprint: 2
mvp: true
status: done
```

**MVP-Flip (Operator-Entscheid 2026-08-09):** `mvp: false → true`. Erlaubt, weil
`mvp_status` (mission.md) noch nicht `stabilised` ist (`in_progress`) — der
Mission-Spec erlaubt den Flip jederzeit vor der Stabilisierung. Der Operator hat
Species-Mandanten-Isolation (O-4) bewusst in den MVP-Scope gezogen, um Sprint 2
jetzt umzusetzen (überschreibt die frühere Zurückstellung).

Species und Cultivar erhalten echte Mandanten-Ownership (REQ-001 v4.0): ein
`tenant_key` auf beiden Modellen, auf jedem Write-Pfad gesetzt, plus ein
geteiltes #324-Union-Leseprädikat statt der heute 3–4-fach duplizierten
Inline-AQL — so bleiben globale Seed-Stammdaten für alle sichtbar, während
tenant-eigene Records nicht mehr an fremde Mandanten leaken. Umfasst als
Architektur-Teil die bislang fehlende Tenant-Auflösung für globale-aber-
tenant-bewusste Routen (heute ist `get_current_tenant` an `/t/{slug}/` gebunden)
und eine Migration, die die zu bestätigende **Cutover-Backfill-Policy** trägt
(Bestands-`origin:tenant`-Species bleiben per Policy global). Entblockt durch
#780 / REQ-049.

Sprint 2 liefert den **species-only**-Schnitt (Cultivar und die
`tenant_has_access`-Edge sind bewusst als Folge-Requirement zurückgestellt,
Operator-Entscheid „Species-only zuerst"). Backfill = **Cutover-Regel** (final,
teach-back-bestätigt). Requirement: `project/requirements/species-tenant-ownership.md`.

- [x] F-3 — Species-Mandanten-Ownership: Feld, Write-Stamping & Cutover-Migration (`species-tenant-key-and-cutover`)
- [x] F-4 — Geteiltes Mandanten-Union-Leseprädikat (Extraktion) (`tenant-scope-union-predicate`)
- [x] F-5 — Tenant-bewusstes Species-Lesen auf der globalen Route (`species-tenant-aware-read`)

<!-- Herkunft: Issue #808 (issue-orchestrate → roadmap-plan, 2026-08-09).
Requirements-Override (Operator): die τ_high-Erhebung via `requirements-elicit`
erfolgt beim `promote`→`fine` / Sprint-Pull, nicht jetzt (Item ist `coarse` und
ungeplant). Die Backfill-Cutover-Policy ist ein Kandidat, final in der
Feature-Zerlegung zu bestätigen. -->

### R-15 — ADR-008: Tasks/Care/Notifications auf eine Recurrence-Engine & einen Propagationspfad konsolidieren

```yaml
id: R-15
title: ADR-008 — Tasks/Care/Notifications auf eine Recurrence-Engine & einen Propagationspfad konsolidieren
detail: fine
outcomes: [O-8]
target_sprint: 11
mvp: true
status: done
```

Drei Subsysteme (Tasks/REQ-006, Care-Reminders/REQ-022, Notifications/REQ-030)
implementieren dieselbe Fälligkeit-/Sichtbarkeit-/Wiederholung-/Propagation-Logik
dreifach — zwölf Issues im letzten Monat waren Symptome dieser einen Duplikation
(Cluster I / Meta-Pattern M5). Dieses Outcome führt **ADR-008** aus: jede
Next-Occurrence-Berechnung geht durch die einzige `RecurrenceEngine`, jeder
Notification-Write durch den einzigen `NotificationPropagationService`,
done/skipped/rescheduled wird eine geteilte Transition, und die Grenzen werden in
`BACKEND.md` plus einem mechanischen Gate (nach #1046-Muster) eingefroren. Fünf
shippbare Phasen (0 Inventar-Baseline → 1 Recurrence → 2 Propagation → 3
Completion-Transition → 4 Freeze); ADR-008 wird dabei von `Proposed` auf
`Accepted` gehoben.

- [x] F-7 — Jede Wiederholung durch die eine RecurrenceEngine — abschluss-verankert (`unify-recurrence-engine`) — Sprint 13
- [x] F-8 — Jeder Propagations-Write durch den einen NotificationPropagationService (`unify-notification-propagation`) — Sprint 11
- [x] F-37 — Verschobene und neu angelegte Termine ziehen ihre Benachrichtigung nach (`propagate-moved-due-dates`) — Sprint 11
- [x] F-10 — Grenzen einfrieren — Gate für Benachrichtigungs-Writes, BACKEND.md, ADR-008 in der Doku (`freeze-recurrence-propagation-boundaries`) — Sprint 11
- [x] F-9 — Ein atomarer Abschluss-Übergang für Aufgabe, Erinnerung und Benachrichtigung (`atomic-completion-transition`) — Sprint 12

<!-- Herkunft: Issue #1061 (issue-orchestrate → roadmap-plan, 2026-08-09).
Promotion coarse→fine am 2026-08-10: requirements-elicit abgeschlossen
(project/requirements/adr008-recurrence-consolidation.md, U_gate 0.8 = τ_high)
und in F-6..F-10 dekomponiert (feature-decompose, consistency-checked).
Phase-0-Baseline ist computed (NFR-018 §2.1). ADR-008-Acceptance ist die
Go/No-Go-Entscheidung dieses Outcomes. -->

<!-- Betreiberentscheidung 2026-12-25: R-15 ist wieder aufgenommen (Issue #1061, Label on-hold
entfernt) und zum MVP erklärt (roadmap-plan mvp-flip false → true; zulässig, weil mvp_status in
project/mission.md in_progress und nicht stabilised ist). Der Absatz oben ist in einem Punkt
überholt: ADR-008 steht seit 2026-10-15 auf Accepted
(spec/decisions/ADR-008-task-care-notification-consolidation.md:5), und Phase 0 ist seit
2026-09-01 erledigt. Der Konsistenzlauf vom 2026-12-25 gegen a4e1dca56 zeigt, dass F-6 bis F-10
neu zugeschnitten werden müssen; bis dahin bleiben sie draft und target_sprint bleibt null. -->

<!-- Zuschnitt 2026-12-25 (Betreiberentscheidungen in Issue #1061, dritte Runde):
- F-6 (`recurrence-propagation-inventory-baseline`) — cancelled: alle vier Kriterien sind seit
  2026-09-01 auf develop erfüllt, geliefert außerhalb des Lebenszyklus (kein draft → done).
- F-7 (`unify-recurrence-engine`) — draft; „am Abschluss verankert" nur für Intervall-Regeln,
  das iCal-Kriterium ist gestrichen; eine offene Frage blockiert ready.
- F-8 (`unify-notification-propagation`) — draft; zugeschnitten auf Phasenübergang und adaptive
  Anpassung.
- F-9 (`atomic-completion-transition`) — draft; erweitert den vorhandenen Aufgaben-Abschluss
  statt eines neuen Dienstes.
- F-10 (`freeze-recurrence-propagation-boundaries`) — draft; nur der jetzt schaltbare Teil.
- F-37 (`propagate-moved-due-dates`) — draft, neu: drei Stellen, die einen Termin ohne
  Benachrichtigung verschieben oder anlegen (aus F-8 herausgelöst).
- F-38 (`freeze-recurrence-boundary`) — draft, neu: das Wiederholungs-Gate nach F-7 (aus F-10
  herausgelöst). Nachtrag 2026-12-25 (fünfte Runde, Issue #1061): F-38 ist storniert und in F-7 aufgegangen
(acceptance-6, -7); F-37 hat sein Kriterium zu abhängigen Aufgaben verloren, weil die App keine
Aufgaben-Abhängigkeiten anlegt. -->

<!-- Sprint-Planung 2026-12-25 (sprint-plan, Betreiberentscheidungen in Issue #1061): target_sprint 11,
Sprint-Dateien project/sprints/0011-benachrichtigung-folgt-dem-verschobenen-pflegetermin.md
(F-8, F-37, F-10; verifies_sprint_value: F-8 acceptance-4) und
project/sprints/0012-abhaken-ohne-halben-stand.md (F-9; verifies_sprint_value: F-9 acceptance-2),
beide status planned. target_sprint nennt den ersten der beiden Sprints. Die vier Features sind nach
drei Konsistenzläufen vom selben Tag ready; F-7 (in das F-38 aufgegangen ist) bleibt draft und ohne
Sprint, F-6 und F-38 sind storniert. status bleibt proposed, bis ein Feature in_progress geht. -->

<!-- Sprint-Planung 2026-12-26 (Betreiberentscheidungen in Issue #1061): F-7 ist nach dem
Konsistenzlauf gegen 5db593b53 ready und liegt in
project/sprints/0013-folgetermine-aus-einer-stelle.md (status planned; verifies_sprint_value:
F-7 acceptance-1). Der Anker wird nicht vereinheitlicht. Reihenfolge der drei Sprints: 11, 12, 13. -->

### R-17 — Einstellungsseite in Gruppen mit Seitennavigation umbauen

```yaml
id: R-17
title: Einstellungsseite in Gruppen mit Seitennavigation umbauen
detail: fine
outcomes: [O-1, O-5]
target_sprint: 3
mvp: true
status: done
```

**MVP-Flip (Operator-Entscheid 2026-11-17):** `mvp: false → true`, damit Sprint 0003 starten kann. Erlaubt, weil `mvp_status` (mission.md) noch `in_progress` ist; gleiches Vorgehen wie bei R-14 (2026-08-09).

Die Einstellungsseite verliert ihre horizontal scrollende Leiste mit bis zu 14
Tabs. Stattdessen gliedert eine Seitennavigation (Desktop) bzw. eine
Gruppenliste mit Detailansicht (mobil) die Einstellungen in sechs Gruppen:
Profil & Konto, Anzeige & Verhalten, Benachrichtigungen, Sicherheit & Zugang,
Integrationen und — sichtbar abgesetzt, nur für Betreiber — Installation.
Alle bestehenden Einstellungen bleiben genau einmal erreichbar, die
Sichtbarkeits-Gates bleiben unverändert; die Plattform-Einstellungen ziehen in
den Admin-Bereich.

- [x] F-12 — Plattform-Einstellungen im Admin-Bereich (`platform-settings-in-admin`) — zuerst
- [x] F-11 — Gruppierte Einstellungsnavigation (`settings-grouped-navigation`)

<!-- Herkunft: Issue #2935 (issue-backlog-partition 2026-11-16 → requirements-elicit →
roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt:
project/requirements/settings-page-grouping.md (U_gate 0.8 = τ_high, Sättigung).
Outcomes O-1/O-5 gewählt, weil keines der Outcomes die Einstellungsseite exakt
trifft (O-1: Nutzer ohne Vorwissen finden ihre Einstellungen; O-5: Betreiber-
Einstellungen getrennt von persönlichen). #2934 (Wetter-Abrufintervall) baut auf
der Gruppe „Installation“ auf. -->

### R-18 — Konfigurierbarer Wetterabruf mit manuellem Start

```yaml
id: R-18
title: Konfigurierbarer Wetterabruf mit manuellem Start
detail: fine
outcomes: [O-5, O-2]
target_sprint: 3
mvp: true
status: done
```

**MVP-Flip (Operator-Entscheid 2026-11-17):** `mvp: false → true`, damit Sprint 0003 starten kann. Erlaubt, weil `mvp_status` (mission.md) noch `in_progress` ist; gleiches Vorgehen wie bei R-14 (2026-08-09).

Der Wetterabruf läuft heute fest einmal täglich um 06:00. Künftig stellt der
Plattform-Admin das Abrufintervall in Stunden ein (mindestens und
standardmäßig 6 h, also höchstens viermal täglich), startet bei Bedarf einen
Abruf von Hand und sieht, wann der letzte erfolgreiche Abruf war und wann der
nächste ansteht. Nach jedem erfolgreichen Abruf werden Frost-Frühwarnung und
Bewässerungsbedarf neu berechnet, statt nur einmal am Tag.

- [x] F-13 — Intervallgesteuerter Wetterabruf mit manuellem Start (`weather-fetch-scheduling`)
- [x] F-14 — Wetterabruf-Einstellungen in der Installations-Gruppe (`weather-fetch-settings-ui`) — nach F-11

<!-- Herkunft: Issue #2934 (issue-backlog-partition 2026-11-16 → requirements-elicit →
roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt:
project/requirements/weather-fetch-interval.md (U_gate 0.8 = τ_high, Sättigung).
Outcomes: O-5 (Betreiber steuert den Betrieb), O-2 (frischere Frost- und
Bewässerungsempfehlungen). Sensor-Niederschlag im Bewässerungsbedarf
ausgegliedert nach #3002. -->

### R-19 — Mandanten-Export/-Import vollständig und in realistischer Größe

```yaml
id: R-19
title: Mandanten-Export/-Import vollständig und in realistischer Größe
detail: fine
outcomes: [O-5, O-4]
target_sprint: 7
mvp: true
status: done
```

Export und Import eines Mandanten sind geliefert (#2267 ff.), stellen einen
Garten aber noch nicht vollständig und nur bis rund 50 MiB wieder her.
Künftig kommen Archive bis etwa 500 MiB durch (größere werden verständlich
abgelehnt), die Sensor-Historie (Rohdaten, Stunden- und Tageswerte) wird beim
Import im Rahmen der Aufbewahrungsfristen mit wiederhergestellt, und der Plattform-Admin prüft ein Archiv vorab,
ordnet die Mitglieder per E-Mail des Zielkontos zu und sieht frühere Importe
in einer Liste. Jeder Datensatz eines Archivs wird vor dem Import gegen das
Datenmodell geprüft; ein verändertes Archiv mit ungültigen Werten wird
abgelehnt statt eingespielt.

Umsetzungsreihenfolge (Sprint 5, Stand der Betreiberentscheidungen vom 2026-11-28):

- [x] F-15 — Archivgrößen bis ~500 MiB mit klarer Grenze (`tenant-archive-size-limits`)
- [x] F-32 — Dokumentprüfung beim Import gegen das Datenmodell (`tenant-import-document-validation`) — nach F-15
- [x] F-17 — Import-Vorprüfung mit E-Mail-Zuordnung und Start (`tenant-import-preflight`) — nach F-15
- [x] F-33 — Importliste und Ablauf vorgeprüfter Archive (`tenant-import-list`) — nach F-17, zeigt die Ergebnisse von F-32
- [x] F-16 — Rohwerte der Sensor-Historie beim Import wiederherstellen (`tenant-readings-import`) — nach F-17 und F-33
- [x] F-34 — Stunden- und Tageswerte der Sensor-Historie beim Import wiederherstellen (`tenant-readings-aggregates-import`) — nach F-16

<!-- Sprint-Abschluss 2026-12-10 (sprint-review, Betreiberentscheidung): Sprint 5 ist closed.
F-32, F-17, F-33, F-16 und F-34 sind done. F-15 ist offen (Handlauf mit rund 500 MiB
verschoben, acceptance-1 und acceptance-8) und zieht als Übertrag in Sprint 6; target_sprint
deshalb 6 (project/sprints/0006-kein-giessen-nach-gemessenem-regen.md). status bleibt active,
bis F-15 done und sein Sprint geschlossen ist. Die Liste oben nennt die Reihenfolge aus
Sprint 5. -->

<!-- Betreiberentscheidung 2026-12-10 (zweite Runde, roadmap-plan retarget): F-15 fährt nicht
in Sprint 6 mit. Es liegt in einem eigenen Sprint 7, der nur F-15 enthält
(project/sprints/0007-garten-von-500-mib-exportieren-und-importieren.md, status planned);
target_sprint deshalb 7 statt 6. Der Kommentar darüber gibt den Stand der ersten Runde wieder.
status bleibt active, bis F-15 done und Sprint 7 closed ist. -->

<!-- Nachtrag 2026-12-10 (vierte Betreiberrunde): Sprint 7 wird von Hand aktiviert, sobald
der Handlauf terminiert ist, mit datiertem Vermerk der Abweichung von der Sprint-Spec
(Sprint-Datei 0007, „Vereinbarter Start“). -->

<!-- Sprint-Abschluss 2026-12-27 (sprint-review, Betreiberentscheidung): Sprint 7 ist closed,
F-15 ist done (Handlauf mit rund 500 MiB bestanden, Issue #3140, PR #3390). Damit sind alle
Features von R-19 done; status done. target_sprint bleibt 7. -->

<!-- Sprint-Planung 2026-11-28 (sprint-plan): target_sprint 5, Sprint-Datei
project/sprints/0005-garten-aus-archiv-vollstaendig-wiederherstellen.md. F-32 neu nach
Betreiberentscheidung vom 2026-11-27 (Dokumentvalidierung nach REQ-056 §12.4 als eigenes
Feature). F-33 und F-34 neu am 2026-11-28: Der Betreiber hat F-17 (Vorprüfung / Importliste)
und F-16 (Rohwerte / Stunden- und Tageswerte) geteilt. status bleibt proposed, bis das erste
Feature in_progress geht (sprint-execute).
Issue #3140 führt den Rest von #2138. -->

<!-- Herkunft: Issue #2138 (MT-042; issue-backlog-partition 2026-11-16 → requirements-elicit →
roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt:
project/requirements/tenant-export-import-remainder.md (U_gate 0.8 = τ_high, Sättigung).
Outcomes: O-5 (Backups/Wiederherstellung), O-4 (Umzug eines Gemeinschaftsgartens).
Archiv bleibt ohne E-Mail (REQ-056 E-09). -->

### R-20 — Bodengefahren und bodenbürtige Ausfälle beim Nachpflanzen

```yaml
id: R-20
title: Bodengefahren und bodenbürtige Ausfälle beim Nachpflanzen
detail: fine
outcomes: [O-2, O-1]
target_sprint: 4
mvp: true
status: done
```

**MVP-Flip (Operator-Entscheid 2026-11-22):** `mvp: false → true`, damit Sprint 0004 starten kann. Erlaubt, weil `mvp_status` (mission.md) noch `in_progress` ist; gleiches Vorgehen wie bei R-14, R-17 und R-18.

Fällt eine Pflanze aus, unterscheidet der Nachpflanz-Hinweis heute nur grob
nach Krankheit, Schädling oder unbekannt. Künftig hält der Gärtner fest, ob
der Ausfall bodenbürtig war; ein bestätigter Befall mit einem dauerhaften
Bodenerreger (z. B. Kohlhernie, Weißfäule) wird als Bodengefahr des Beets
gespeichert. Nachpflanz-Hinweis und Fruchtfolgeprüfung warnen dann gezielt
für die betroffenen Wirtspflanzen und so lange, wie die belegte Anbaupause
reicht — nie als harte Sperre. Frisches Substrat im Kübel hebt die Warnung
auf; „dieselbe Saison" richtet sich nach dem Anbaufenster der ersetzten
Pflanze.

- [ ] F-18 — Wissenstabelle Bodengefahren mit Belegstatus (`soil-hazard-knowledge`) — zuerst, Spec vor Code
- [ ] F-19 — Ursachenklasse am Ausfall (`failure-cause-class`)
- [ ] F-20 — Bodengefahren am Beet (`bed-soil-hazards`)
- [ ] F-21 — Bodengefahren im Nachpflanz-Hinweis (`soil-aware-replant-hint`)

<!-- Herkunft: Issue #2888 (REQ-053 §11.3 W-015 → REQ-054 H-10; issue-backlog-partition
2026-11-16 → requirements-elicit → roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt:
project/requirements/soil-hazards-replant.md (U_gate 0.8 = τ_high, Sättigung). Fachgrundlage:
spec/analysis/agrobiology-soil-hazards-research-2888.md. Unabhängig vom REQ-054-Planer
gebaut, der die Daten später liest. E-10: nur 3/3-belegte Werte steuern die Warndauer;
Nachrecherche als eigenes Issue. -->

### R-21 — Mehrere Dashboards mit Ansichten und handlungsfähige Pflege-Widgets

```yaml
id: R-21
title: Mehrere Dashboards mit Ansichten und handlungsfähige Pflege-Widgets
detail: fine
outcomes: [O-1, O-2]
target_sprint: 9
mvp: true
status: done
```

Heute hat jeder Nutzer genau ein Dashboard, für alle Gärten gleich, und die
meisten Pflege-Widgets zeigen nur Zahlen. Künftig legt jeder Nutzer pro
Garten (Mandant) bis zu zehn Dashboards mit je bis zu zehn Ansichten an —
etwa „Wohnzimmer“, „Gewächshaus“, „Balkon“ — wechselt per Auswahl und Tabs
und fügt Widgets direkt auf dem Dashboard hinzu, auch mehrfach mit eigenem
Filter. Aufgaben, Pflege-Erinnerungen und die Pflanzenübersicht zeigen
Pflanze, Fälligkeit und Dringlichkeit und lassen sich direkt abhaken. Das
bisherige Layout wird übernommen.

- [x] F-22 — Dashboard-Modell v3 pro Nutzer und Mandant (`dashboard-model-v3`) — zuerst
- [x] F-23 — Dashboards und Ansichten verwalten (`dashboard-and-view-management`)
- [x] F-24 — Handlungsfähige Pflege-Widgets (`actionable-care-widgets`)

<!-- Herkunft: Epic #2502 (issue-backlog-partition 2026-11-16 → requirements-elicit →
roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt: project/requirements/multi-dashboard.md
(U_gate 0.8 = τ_high, Sättigung). Erstes Release = Kern A (Dashboards/Ansichten) + B
(Pflege-Widgets); Vorlagen in R-22, Teilen/Tenant-Default (REQ-045 Phase 2) und
Sensor-/HA-Widgets später. -->

<!-- Sprint-Planung 2026-12-25 (sprint-plan, Betreiberentscheidungen vom selben Tag in den
Issues #2502, #2140, #1061): target_sprint 9, Sprint-Datei project/sprints/0009-eigene-dashboards-mit-ansichten-und-pflege-widgets.md
(status planned). Features F-22, F-23, F-24 (verifies_sprint_value: F-23 acceptance-2)
sind nach den Konsistenzläufen gegen a4e1dca56 und den Nachläufen ready. Der Wertsatz ist vom
Betreiber freigegeben. status bleibt proposed, bis ein Feature in_progress geht. -->

## Phase 3 — Erweiterung & Intelligenz

### R-1 — Pflanzenfoto-Galerie

```yaml
id: R-1
title: Pflanzenfoto-Galerie
detail: fine
outcomes: [O-2]
target_sprint: 1
mvp: true
status: done
```

Pflanzen-Besitzer laden eigene Fotos ihrer Pflanzen hoch und sehen sie als
chronologische Galerie je Pflanze — so dokumentieren und verfolgen sie den
Wachstumsverlauf visuell über die gesamte Lebensphase. Die Bilder werden über
das bestehende, admin-konfigurierbare Object-Storage-Backend (local-fs/S3,
NFR-013) abgelegt und sind in die DSGVO-Löschung eingebunden. Kanonische
Anforderung ist die bereits vorhandene Spec REQ-034.

**Status: abgeschlossen (`done`).** Geliefert via PR #246 (`feat/plant-gallery`,
Squash `f473cc19`, 2026-06-20) — Backend und Frontend-Galerie vollständig.

- [ ] F-1 — Foto-Upload & Speicherung (`plant-photo-upload`)
- [ ] F-2 — Pflanzenfoto-Galerie-Ansicht (`plant-photo-gallery`)

<!-- Der ursprünglich vorgesehene `dinov2-embedding-hook` entfällt als eigenes
Feature: Die DINOv2-Infrastruktur existiert bereits (REQ-029-A), und der optionale
Referenz-Rückfluss ist in REQ-034 §4 spezifiziert. Konsistenzprüfung 2026-06-20,
resolution: merge-into REQ-034. -->

### R-16 — REQ-053 Welle 8 — Standortmerkmale, Backfill & EC-Skalierung im Gartenplan

```yaml
id: R-16
title: REQ-053 Welle 8 — Standortmerkmale, Backfill & EC-Skalierung im Gartenplan
detail: coarse
outcomes: [O-4]
target_sprint: null
mvp: false
status: proposed
```

Welle 8 des grafischen Gartenplans (REQ-053 §34): M4-Backfill und Konsistenz-Job
(E-11), EC-Skalierung mit Agrobiologie-Review (E-17) und GP-FR-161–168
(Mikroklima/Frostrisiko je Beet, Wind, Hang, Erreichbarkeit). Offene Issues der
Welle: #2515, #2516, #2569 (GitHub-Milestone „REQ-053 Welle 8").

<!-- Herkunft: Issue #2494 (WP 7.28, issue-backlog-partition 2026-11-01 → roadmap-plan).
Anforderungs-Gate: Operator-Override 2026-11-01 — Grundlage ist die Spec REQ-053 v1.9
(kein project/requirements-Artefakt). Outcome O-4 gewählt, weil keines der Outcomes den
Gartenplan exakt trifft. -->

### R-22 — Thematische Dashboard-Vorlagen

```yaml
id: R-22
title: Thematische Dashboard-Vorlagen
detail: fine
outcomes: [O-1]
target_sprint: 19
mvp: false
status: done
```

Wer ein neues Dashboard anlegt, wählt im Dialog neben „leer“ und „Standard der
Erfahrungsstufe“ eine von fünf Vorlagen — Zimmerpflanzen, Balkon,
Gemüsegarten, Gewächshaus, Hydrokultur — und bekommt sofort ein eigenes
Dashboard mit einer Ansicht und passenden, voreingestellten Widgets. Es lässt
sich wie jedes andere umbenennen, umbauen und löschen. Eine Vorlage enthält nur
Widgets, die echte Daten zeigen. Damit die Hydrokultur-Vorlage mehr zeigt als
eine Zahl, wird das Tank-Widget zur Übersicht je Tank mit Füllstand und
nächstem Wartungsschritt ausgebaut. Grundlage: R-21 (F-22 bis F-24, Sprint 9)
und `project/requirements/dashboard-templates.md`.

**Betreiberentscheidungen 2026-12-26 (Issue #3141).** R-22 wird jetzt im Detail
geplant; der Plan beruht auf F-22 bis F-24, wie sie beschrieben sind, und darf
nach der Lieferung von R-21 angepasst werden. Das Tank-Widget wird als zweites
Feature ausgebaut (F-54), die Hydrokultur-Vorlage kommt damit. Vorlagen gibt es
nur im Anlegen-Dialog aus F-23, nicht als Vorschlag im Onboarding. Ein Widget
der Vorlage, das der Nutzer nicht sehen kann (Modul ausgeblendet, kein
KI-Anbieter, Smart Home aus), wird weggelassen, und der Dialog nennt, welche
fehlen und warum. Vorlagen tragen keinen Standortfilter.

**Festlegungen der Planung, widerruflich.** Die Vorlage wird kopiert, ohne
bleibende Verbindung. Sie legt ein Dashboard mit einer Ansicht an. Vorlagen
sind im Code definiert und im gemeinsamen Katalog aus F-22 versioniert — keine
Collection, keine Migration, keine garteneigenen Vorlagen. Je Vorlage gibt es
eine Fassung für alle Erfahrungsstufen. Vorlagen stehen auch im anonymen
light-Modus zur Verfügung. Der Startname ist der Name der Vorlage in der
Sprache der Oberfläche. Welche Widgets in welcher Vorlage stehen, ist ein
Vorschlag der Planung (Tabelle in F-53).

**Ausdrücklich nicht enthalten.** Vorlage auf ein bestehendes Dashboard
anwenden. Daten für die Widgets Ernte, Pflanzenschutz und Phasen — sie zeigen
weiter „In Vorbereitung“ und stehen in keiner Vorlage; deshalb unterscheiden
sich Gemüsegarten und Gewächshaus vorerst nur in Reihenfolge und
Voreinstellungen. Eine je Tank einstellbare Füllstand-Schwelle.

- [x] F-54 — Tank-Übersicht auf dem Dashboard (`tank-status-widget`) — Sprint 19, zuerst
- [x] F-53 — Dashboard aus Vorlage anlegen (`dashboard-templates`) — Sprint 19

<!-- Herkunft: Epic #2502 Workstream 6, aus dem ersten Release ausgegliedert (Betreiberentscheid 2026-11-17). -->

<!-- Planung 2026-12-26: Promotion backlog → fine (Betreiberentscheidung vom selben Tag an
Issue #3141, löst „bleibt grob, bis R-21 geliefert ist“ vom 2026-12-25 ab). Anforderungs-Artefakt:
project/requirements/dashboard-templates.md — kein Interview; vier Auswahl-Antworten des
Betreibers, der Rest Festlegungen der Planung; U_gate 0.55 liegt unter τ_high 0.8, eine
ausdrückliche Übersteuerung des Gates im Wortlaut liegt nicht vor. mvp bleibt false: Danach
wurde nicht gefragt. Folge laut Feature- und Mission-Spec: F-53 und F-54 können erst nach
in_progress gehen, wenn project/mission.md mvp_status: stabilised führt (heute in_progress);
der Eintrag kann vorher nicht active werden. target_sprint 19, Sprint-Datei
project/sprints/0019-neues-dashboard-aus-vorlage.md (status planned, F-54 → F-53,
verifies_sprint_value: F-53 acceptance-2). F-53 und F-54 sind nach den Konsistenzläufen vom 2026-12-26
(feature-consistency-reviewer) ready und tragen sprint: 19. Betreiberentscheidungen der zweiten
Runde vom selben Tag (Issue #3141): Tank-Übersicht ohne Smart Home, Vorlagen-Widgets unabhängig
von der Erfahrungsstufe (Änderung an REQ-042 mit F-53), nie ausgeführte Wartung gilt als
auffällig, keine Tank-Alarme in F-54. Der
Wertsatz ist ein Vorschlag der Planung und vom Betreiber noch nicht im Wortlaut bestätigt.
Sprint 19 setzt den Abschluss von Sprint 9 (R-21) voraus; die Konsistenzläufe sind danach zu
wiederholen. status bleibt proposed. -->

### R-23 — Plant Social Welle 1: Ereignisindex und Pflanzen-Timeline

```yaml
id: R-23
title: Plant Social Welle 1 — Ereignisindex und Pflanzen-Timeline
detail: fine
outcomes: [O-1, O-2]
target_sprint: 10
mvp: true
status: done
```

Jede Pflanze bekommt eine Timeline: eine chronologische Sicht auf alles, was
mit ihr passiert ist — Tagebuch, Gießen, Düngen, Phasenwechsel, Fotos,
Ernte — mit Herkunftskennzeichen (Mensch, Kamerplanter, Sensor, Import …).
Ein Ereignisindex sammelt die Ereignisse aus ihren Quellen, ohne einen
zweiten Erfassungsweg; der Bestand wird nachgetragen. Die Timeline ist ohne
jede Social-Funktion nützlich und die Grundlage für Profil (R-24) und
Mastodon (R-25). Grundlage: REQ-055 §10, §11, §37 Welle 1 (bei der Planung v1.5, seit 2026-12-26 v1.6).

- [ ] F-25 — Ereignis-Recorder und Anbindungs-Inventar (`plant-event-recorder`)
- [ ] F-26 — Nachtragen und Abgleich des Ereignisindex (`plant-event-backfill`)
- [ ] F-27 — Verlauf-Tab an der Pflanze (`plant-timeline-tab`)

<!-- Herkunft: #2140/#2141 (MT-047/MT-048) → Betreiberentscheid 2026-11-16 „mit REQ-055
umsetzen"; roadmap-plan 2026-11-17. Anforderungs-Gate: Operator-Override 2026-11-17 —
Grundlage ist REQ-055 v1.5 (alle offenen Punkte O-01…O-20 entschieden, Security- und
Casual-User-Review eingearbeitet); kein project/requirements-Artefakt. -->

<!-- Sprint-Planung 2026-12-25 (sprint-plan, Betreiberentscheidungen vom selben Tag in den
Issues #2502, #2140, #1061): target_sprint 10, Sprint-Datei project/sprints/0010-verlauf-an-der-pflanze.md
(status planned). Features F-25, F-27, F-26 in dieser Reihenfolge (verifies_sprint_value: F-27 acceptance-1)
sind nach den Konsistenzläufen gegen a4e1dca56 und den Nachläufen ready. Der Wertsatz ist vom
Betreiber freigegeben. status bleibt proposed, bis ein Feature in_progress geht. -->

### R-24 — Plant Social Welle 2: öffentliches Pflanzenprofil und Link

```yaml
id: R-24
title: Plant Social Welle 2 — öffentliches Pflanzenprofil und Link
detail: fine
outcomes: [O-1, O-7]
target_sprint: 14
mvp: true
status: done
```

Eine Pflanze bekommt auf Wunsch ein Profil und eine Adresse: In drei
Schritten entsteht ein Link, unter dem andere Name, Art, „Seit …“,
Beschreibung und Profilbild sehen — ohne Anmeldung und ohne fremden Dienst.
Was dort erscheint, entsteht aus einer Positivliste; Standort, Sensorwerte
und Namen von Personen können nicht hineingeraten. Der Gärtner bestimmt je
Ereignis und je Art von Ereignis, was auf dem Profil erscheint. Grundlage:
REQ-055 v1.6 §9, §17, §23.6, §25, §37 Welle 2.

**Enthalten.** Profil mit Adresse, Rollenregeln, Archiv und Löschung (F-39);
die Projektion aus Positivliste mit Vergleichstest je Stufe — der
Projektions-Teil von #2141 / MT-048 (F-40); Bildadressen ohne Hinweis auf
Garten oder Speicher und Bilder ohne Aufnahmedaten — der Bild-Teil von #2141
(F-41); die öffentliche Seite unter `/p/{slug}` mit geheimem Link,
gleichlautender Antwort für alles nicht Sichtbare, Link-Vorschau und dem
Schalter des Betreibers (F-42); der Tab „Profil“ (F-43); die Sichtbarkeit je
Ereignis (PS-EVT-005, aus R-23 verschoben) und „Was soll {Name} erzählen?“
(F-44); „Foto zum Profil“, Aufrufzähler, Jahresrückblick, Vorher/Nachher
(F-45).

**Aus Welle 3 vorgezogen (Betreiberentscheidung 2026-12-26).** Das Sperren
eines einzelnen Profils durch den Plattform-Admin und „Problem melden“ liegen
in F-42. REQ-055 §37 führte beides bis v1.5 in Welle 3; die Spec ist in v1.6
angeglichen.

**Garten-Archiv (Betreiberentscheidung 2026-12-26).** Profile werden
exportiert und als „Nur ich und mein Haushalt“ mit frisch geprüfter Adresse
importiert (F-39). Verknüpfte Konten, Beiträge und das Protokoll bleiben aus
dem Archiv.

**Ausdrücklich nicht enthalten.** Alles mit Mastodon (R-25). Die
Garten-Einstellung „wer darf Beiträge freigeben“ — vollständig R-25
(Betreiberentscheidung 2026-12-26; REQ-055 §37 führte das Feld bis v1.5 in
Welle 2). Der Wochenrückblick für Gießvorgänge — R-25; R-24 hält einzelne
Gießvorgänge nur vom Profil fern (Festlegung der Planung, widerruflich). Das
Feld `regulatory_class` an der Art — Folgeschritt; die Cannabis-Sperre greift
über die Gattung (Festlegung der Planung, widerruflich).

**MVP-Flip (Operator-Entscheid 2026-12-26):** `mvp: false → true`. Erlaubt, weil `mvp_status` (mission.md) noch `in_progress` ist; gleiches Vorgehen wie bei R-14, R-17 und R-18. Löst die Festlegung „bleibt grob, kein MVP“ vom 2026-12-25 ab (Sprint 0010, „Out of scope“).

- [x] F-39 — Pflanzenprofil anlegen und verwalten (`plant-identity`) — Sprint 14, PR #3499
- [x] F-40 — Öffentliche Projektion aus Positivliste (`public-projection-engine`) — Sprint 14, PR #3500
- [x] F-41 — Öffentliche Bilder ohne Aufnahmedaten (`public-media-delivery`) — Sprint 14, PR #3508
- [x] F-42 — Öffentliches Profil unter /p/{slug} (`public-plant-profile`) — Sprint 14, PR #3512
- [x] F-43 — Tab „Profil“ und Profil in drei Schritten (`plant-profile-tab`) — Sprint 14, PR #3521
- [x] F-44 — Was auf dem Profil erscheint (`profile-event-visibility`) — Sprint 15, PR #3526
- [x] F-45 — Profil-Extras: Foto zum Profil, Aufrufe, Jahresrückblick, Vorher/Nachher (`profile-extras`) — Sprint 15, PR #3530

<!-- Herkunft: REQ-055 §37 Welle 2; #2141 Teil Projektion und Bilder (MT-048). Promotion
coarse → fine am 2026-12-26 (Betreiberentscheidung vom selben Tag: R-24 und R-25 jetzt im
Detail planen, beide MVP). Anforderungs-Gate wie bei R-23: Operator-Override 2026-11-17,
Grundlage ist REQ-055 (jetzt v1.6); kein project/requirements-Artefakt. -->

<!-- Planung 2026-12-26: target_sprint nennt den ersten der beiden Sprints. Sprint 14
(project/sprints/0014-pflanzenprofil-mit-link-teilen.md, F-39 → F-40 → F-41 → F-42 → F-43,
verifies_sprint_value: F-43 acceptance-1) und Sprint 15
(project/sprints/0015-ereignisse-und-fotos-auf-dem-profil.md, F-44 → F-45,
verifies_sprint_value: F-44 acceptance-1; aktiv seit 2027-01-02). Die Features F-39 bis F-45
sind nach den Konsistenzläufen vom 2026-12-26 (feature-consistency-reviewer) und den
Betreiberentscheidungen der zweiten Runde vom selben Tag (Issues #2140/#2141) ready und
tragen ihren Sprint. Die Wertsätze sind Vorschläge der Planung und vom Betreiber
noch nicht im Wortlaut bestätigt. Sprint 14 setzt den Abschluss von Sprint 10 (R-23) voraus.
status bleibt proposed, bis ein Feature in_progress geht. -->

### R-25 — Plant Social Welle 3: Mastodon (MVP komplett)

```yaml
id: R-25
title: Plant Social Welle 3 — Mastodon-Anbindung (MVP komplett)
detail: fine
outcomes: [O-1, O-7]
target_sprint: 16
mvp: true
status: proposed
```

Eine Pflanze mit Profil bekommt ein verknüpftes Mastodon-Konto: Der Gärtner
verknüpft es, bestätigt Konto und Server und kann es jederzeit trennen. Er
veröffentlicht von Hand Beiträge mit Foto und Bildbeschreibung; danach
erzählt die Pflanze von selbst — ein festgehaltenes neues Blatt wartet als
fertiger Entwurf auf das OK. Obergrenzen und ein Schalter des Betreibers
schützen fremde Server. Grundlage: REQ-055 v1.6 §12, §13, §18, §21, §37
Welle 3.

**Enthalten.** Die Aufbewahrung der Zugangsdaten je Garten und Pflanze,
verschlüsselt, mit Berechtigung nach REQ-055 §21 — setzt #2140 / MT-047
vollständig um (F-46); das Verknüpfen mit Sitzungsbindung und Bestätigung
(F-47) und seine Bildschirme (F-48); Obergrenzen je Garten, Konto, Pflanze
und Zielserver, das Anhalten durch den Betreiber und der Prüftest gegen
Aufrufe an den Grenzen vorbei — der Budget- und Guard-Teil von #2141 / MT-048
(F-49); Beiträge von Hand mit Wiederholung ohne Doppelsendung (F-50); was die
Pflanze von selbst erzählt, Zeitfenster, Wochenrückblick und die
Garten-Einstellung „wer darf Beiträge freigeben“ (F-51); die Liste „Wartet
auf dein OK“ (F-52).

**Berechtigung (Betreiberentscheidung 2026-11-27, Issue #2140).** Ein Konto
für eine Pflanze verknüpfen Gärtner und Leitung, ein Konto für den ganzen
Garten nur die Leitung mit erneuter Anmeldebestätigung — nicht der
Verwaltungsbereich „Technik“, anders als bei der InvenTree-Anbindung und
anders als in MT-047 vorgeschlagen.

**Freigabe-Regel des Gartens (Betreiberentscheidung 2026-12-26).** Einstellung
und Durchsetzung liegen zusammen in F-51. REQ-055 §37 teilte bis v1.5 das
Feld (Welle 2) und die Durchsetzung (Welle 3); die Spec ist in v1.6
angeglichen.

**Ausdrücklich nicht enthalten.** Das Sperren eines einzelnen Profils und
„Problem melden“ — nach R-24 vorgezogen (Betreiberentscheidung 2026-12-26).
Verknüpfte Konten und Beiträge im Garten-Archiv — bleiben draußen
(Betreiberentscheidung 2026-12-26). Obergrenzen je Tarif — sie gelten je
Installation (Festlegung der Planung, widerruflich). Der nur lesende
Plattform-Betrachter im Betreiber-Bereich — spezifiziert, nicht umgesetzt
(#2179). KI-Texte, Sensor-Meilensteine, weitere Dienste, Profil nach Mastodon
übertragen — R-26.

**MVP-Flip (Operator-Entscheid 2026-12-26):** `mvp: false → true`. Erlaubt, weil `mvp_status` (mission.md) noch `in_progress` ist; gleiches Vorgehen wie bei R-14, R-17 und R-18. Löst die Festlegung „bleibt grob, kein MVP“ vom 2026-12-25 ab (Sprint 0010, „Out of scope“).

- [ ] F-46 — Zugangsdaten für verknüpfte Konten (`social-credential-store`) — Sprint 16
- [ ] F-47 — Mastodon-Konto verknüpfen (`mastodon-connect`) — Sprint 16
- [ ] F-48 — Mastodon-Konto in der Oberfläche verknüpfen und trennen (`mastodon-connect-ui`) — Sprint 16
- [ ] F-49 — Obergrenzen für Beiträge und Anhalten durch den Betreiber (`outbound-budget-and-kill-switch`) — Sprint 17
- [ ] F-50 — Beitrag von Hand veröffentlichen (`manual-post-publishing`) — Sprint 17
- [ ] F-51 — Was die Pflanze von selbst erzählt (`event-publishing-policy`) — Sprint 18
- [ ] F-52 — Entwürfe freigeben — „Wartet auf dein OK“ (`post-review-queue`) — Sprint 18

<!-- Herkunft: REQ-055 §37 Welle 3; #2140 (MT-047), #2141 Teil Budget/Guard (MT-048).
Promotion coarse → fine am 2026-12-26 (Betreiberentscheidung vom selben Tag: R-24 und R-25
jetzt im Detail planen, beide MVP). Anforderungs-Gate wie bei R-23: Operator-Override
2026-11-17, Grundlage ist REQ-055 (jetzt v1.6); kein project/requirements-Artefakt. -->

<!-- Planung 2026-12-26: target_sprint nennt den ersten der drei Sprints. Sprint 16
(project/sprints/0016-mastodon-konto-verknuepfen-und-trennen.md, F-46 → F-47 → F-48,
verifies_sprint_value: F-48 acceptance-1), Sprint 17
(project/sprints/0017-beitrag-von-hand-veroeffentlichen.md, F-49 → F-50,
verifies_sprint_value: F-50 acceptance-1) und Sprint 18
(project/sprints/0018-entwurf-freigeben-und-auf-mastodon.md, F-51 → F-52,
verifies_sprint_value: F-52 acceptance-1), alle status planned. Die Features F-46 bis F-52
sind nach den Konsistenzläufen vom 2026-12-26 (feature-consistency-reviewer) ready und
tragen ihren Sprint. Betreiberentscheidung der zweiten Runde vom selben Tag: Plant Social
bleibt abgeschaltet (SOCIAL_ENABLED), bis Sprint 18 geschlossen ist, weil das Veröffentlichen
von Hand (F-50) vor der Freigabe-Regel (F-51) landet. Das Security-Review der Welle und der
volle Lauf der req055-Browser-Fälle sind Abschlussprüfung von Sprint 18, kein Kriterium von
F-52. Die Wertsätze sind Vorschläge der Planung und vom Betreiber
noch nicht im Wortlaut bestätigt. Jeder Sprint setzt den Abschluss seines Vorgängers voraus.
status bleibt proposed, bis ein Feature in_progress geht. -->

### R-26 — Plant Social Wellen 3b–6: Komfort, Sensoren, KI, Ausbau

```yaml
id: R-26
title: Plant Social Wellen 3b–6 — Komfort, Sensor-Ereignisse, KI, Ausbau
detail: backlog
outcomes: [O-1]
target_sprint: null
mvp: false
status: proposed
```

Profil-Sync, Statistiken, Atom-Feed, weitere Fediverse-Server, Sensor-Ereignisse, KI-Texte und Ausbau gemäß REQ-055 §37 Wellen 3b–6.

<!-- Herkunft: REQ-055 §37 Wellen 3b–6. -->

### R-27 — Gemessener Regen und Bodenwasser-Bilanz im Gießbedarf

```yaml
id: R-27
title: Gemessener Regen und Bodenwasser-Bilanz im Gießbedarf
detail: fine
outcomes: [O-1, O-6]
target_sprint: 6
mvp: true
status: done
```

Hat es geregnet, obwohl die Prognose trocken war, soll Kamerplanter nicht mehr
zum Gießen raten. Ein Regenmesser (z. B. Netatmo über Home Assistant), heute schon als
Wetterquelle bindbar, liefert die gemessene Tagessumme künftig neben der Prognose. Der Gießbedarf wird zu
einer mehrtägigen Bodenwasser-Bilanz nach FAO-56, die gemessenen Regen der
Vortage berücksichtigt; ohne frischen Messwert gilt die Prognose. Deckt der
Regen den Bedarf, verschiebt Kamerplanter die Gießerinnerung mit Vermerk, und
der Nutzer kann sie zurückholen.

- [x] F-28 — Gemessener Regen neben der Prognose (`site-rain-sensor`) — `done` seit 2026-12-10 (PR #3259)
- [x] F-36 — Kulturkoeffizient nach Pflanzentyp und Saisonstufe im Gießbedarf (`species-kc-plant-type-stage`) — `done` seit 2026-12-11 (PR #3262)
- [x] F-29 — Bodenwasser-Bilanz im Gießbedarf (`soil-water-balance`) — `done` seit 2026-12-11 (PR #3267)
- [x] F-31 — Wasserbilanz-Widget mit gemessenem Regen (`water-balance-widget`) — `done` seit 2026-12-26
- [x] F-30 — Gießerinnerung nach gemessenem Regen verschieben (`rain-deferred-watering-reminder`) — `done` seit 2026-12-26

<!-- Sprint-Planung 2026-12-10 (sprint-plan): target_sprint 6, Sprint-Datei
project/sprints/0006-kein-giessen-nach-gemessenem-regen.md (status planned). F-28, F-31 und
F-30 sind ready. Nachtrag 2026-12-10 (zweite Betreiberrunde): Die beiden Fragen zu F-29
(Kübel/Töpfe/Zelte, ausgeschlossene Substrate) sind beantwortet, der Konsistenzlauf ließ keinen
Blocker; F-29 ist ready und steht in der Feature-Liste des Sprints. Der Lauf zu F-30 meldet
einen Blocker (Zieldatum der Verschiebung ohne Speicher), der vor dem Start zu beheben ist.
status bleibt proposed, bis das erste Feature in_progress geht (sprint-execute). -->

<!-- Nachtrag 2026-12-10 (dritte Betreiberrunde): Der Blocker „Zieldatum“ ist entschieden (ohne
Speicher oder ohne Bedarfstag im Horizont: morgen, tägliche Neubewertung). Der Wertsatz von
Sprint 6 ist enger gefasst („bis zum morgendlichen Versand gemessen“). Neues Feature F-36 unter
R-27 (Kc nach Pflanzentyp und Saisonstufe, Issue #3160, setzt PR #3253 voraus); F-29 setzt es
voraus. F-36 ist draft (Zuordnung Phase → Saisonstufe offen, agrarbiologisches Review und
Betreiberbestätigung nötig) und steht deshalb nicht in der Feature-Liste von Sprint 6; der
Sprint ist nicht startbar, bis F-36 ready ist. Die Konsistenzläufe gegen fdd939915 lassen bei
F-28, F-29, F-31 und F-30 keinen Gate-Blocker. -->

<!-- Nachtrag 2026-12-10 (vierte Betreiberrunde): Für F-36 sind die Zuordnung Phase →
Saisonstufe (nach Kernrolle), die Ruhephasen, der Ansatz von late, drei neue Pflanzentypen,
der Ausschluss von Zelt und Indoor und der Umgang mit unbelegten Zeilen entschieden; das
Anforderungs-Gate für F-36 ist vom Betreiber übersteuert. Für F-28, F-29, F-30 und F-31 sind
Regen vom Vorabend, Zurechnung der Verschiebung, Kette am Morgen, Düngegaben, Einheit des
Helfers, Import ohne Freigabe und der Prognosestand entschieden. Die Konsistenzläufe gegen
c84e729de lassen bei keinem der fünf Features einen Gate-Blocker. F-36 bleibt draft: Fünf
Klauseln haben kein eindeutiges Soll, zwei davon brauchen den Betreiber (Löschen des
Pflanzentyps und „keiner passt“; Grundmenge der Steckbriefe). F-36 steht deshalb weiter nicht
in der Feature-Liste von Sprint 6, und der Sprint ist nicht startbar. PR #3253 war bei den Läufen offen und ist danach
am selben Tag gemergt worden (20eb4e2a7); der Branch ist darauf rebased, c84e729de ist der
Stand vor dem Rebase. -->

<!-- Nachtrag 2026-12-10 (fünfte Betreiberrunde): Nur gemessener Regen verschiebt (F-30);
der Pflanzentyp ist ein freiwilliges, leerbares Feld ohne eigenen Enum-Wert, gepflegt für
jeden Steckbrief mit Seed-Art (F-36); der Wertsatz von Sprint 6 ist mit drei benannten
Grenzen angenommen. Die mechanische Nacharbeit hat die Planung als widerrufliche Festlegungen
gefasst. F-36 ist ready und in Sprint 6 gelistet (F-28 → F-36 → F-29 → F-31 → F-30); die
Konsistenzläufe der fünften Runde lassen bei keinem der fünf Features einen Gate-Blocker. -->

<!-- Herkunft: Issue #3002 (issue-backlog-partition 2026-11-17 → requirements-elicit →
roadmap-plan, 2026-11-17). Anforderungs-Gate erfüllt:
project/requirements/measured-rain-soil-water-balance.md (U_gate 0.8 = τ_high, Sättigung).
Outcomes: O-1 (Pflege passend zur tatsächlichen Witterung), O-6 (Smart-Home-Sensor
fließt in die Empfehlung). Abgespalten aus #2934 (R-18). -->

### R-28 — Vorzeitiges Schossen als Markierung im Phasensequenz-Modell

```yaml
id: R-28
title: Vorzeitiges Schossen als Markierung im Phasensequenz-Modell
detail: fine
outcomes: [O-2]
target_sprint: 8
mvp: true
status: done
```

Schosst ein Salat, ein Spinat oder ein Kohlrabi vorzeitig, ist das Erntefenster
vorbei. Kamerplanter kann das heute nicht festhalten: Der Phasenwechsel-Dialog
bietet „Schossen“ für keine Art an, und der Vorschlag der Ausfallursache
„Schossen“ (F-19) erreicht deshalb keinen Nutzer. Künftig gehört das vorzeitige
Schossen zum Phasensequenz-Modell: eine Phase außerhalb des linearen Pfads, je
Art die Phasen, aus denen es beginnen kann, und im Dialog ein eigener Eintrag
für genau diese Arten. Es bleibt eine Markierung des Handwechsels ohne
automatischen Auslöser; dreizehn Arten sind aufgenommen.

- [x] F-35 — Vorzeitiges Schossen im Phasensequenz-Modell (`premature-bolting-phase-sequence`)

<!-- Sprint-Abschluss 2026-12-28 (sprint-review): Sprint 8 ist closed, F-35 ist done (PR #3405,
Korrektur #3409, Browser-Test TC-003-049 grün auf develop). Damit sind alle Features von R-28
done; status done. target_sprint bleibt 8. -->

<!-- Betreiberentscheidung 2026-12-10 (zweite Runde): R-28 ist bestätigt (Titel, Outcome O-2).
mvp: true (roadmap-plan mvp-flip false → true; zulässig, weil mvp_status in project/mission.md
in_progress und nicht stabilised ist). Begründung des Betreibers: Der Schoss-Vorschlag aus F-19
ist seit seiner Auslieferung wirkungslos; das ist ein Defekt innerhalb des MVP-Umfangs.
Ziel: ein eigener Sprint NACH Sprint 6. Die Sprint-Datei ist noch nicht angelegt, und
target_sprint darf nur auf eine vorhandene Sprint-Datei zeigen; es bleibt deshalb null, bis
sprint-plan den Sprint anlegt. Sprint 7 ist der F-15-Sprint (R-19) und nicht dieser.
Anforderungs-Gate: vom Betreiber ausdrücklich übersteuert (Override 2026-12-10) — kein
requirements-elicit, kein Artefakt unter project/requirements/; die Entscheidungen in Issue #3152
(2026-11-27: 13 Arten, nur Markierung; 2026-11-28: Option B) und
spec/analysis/agrobiology-premature-bolting-review-3152.md genügen.
F-35 bleibt draft, bis drei Fragen beantwortet sind (Ablehnen oder nur nicht markieren;
Kohlrabi/Kopfkohl/Rucola auf indoor_default; Pflanzen auf der alten Spinat-Phase).
Herkunft: Entwurf der Planung vom 2026-12-10 (feature-decompose für Issue #3152). Kein
bestehender Eintrag passte: R-20 (Ausfälle, F-18/F-19) ist done. -->

<!-- Nachtrag 2026-12-10 (dritte Betreiberrunde): Die drei Fragen, die F-35 auf draft hielten,
sind beantwortet (nicht ablehnen, nur nicht markieren; Sequenz-Bindung der Arten auf
indoor_default zuerst, als Kriterium von F-35; Pflanzen auf der alten Spinat-Phase werden mit
Markierung umgestellt, Verlaufseinträge bleiben). Der Konsistenzlauf gegen fdd939915 lässt
keinen Gate-Blocker, wirft aber eine neue Frage auf, die ready blockiert: ob Bestandspflanzen
der umgebundenen Arten in die neue Sequenz umgesetzt werden oder auf indoor_default stehen
bleiben. F-35 bleibt draft, target_sprint bleibt null. -->

<!-- Nachtrag 2026-12-10 (vierte Betreiberrunde): Bestandspflanzen der umgebundenen Arten
werden nach der Regel von v0040 in die neue Sequenz umgesetzt, der Verlauf bleibt. Der
Konsistenzlauf gegen c84e729de lässt keinen Gate-Blocker, findet aber eine neue Frage, die
ready blockiert: Die Regel von v0040 überschreibt den offenen Verlaufseintrag; ob er
überschrieben oder abgeschlossen und neu angelegt wird, sagt die Entscheidung nicht.
F-35 bleibt draft, target_sprint bleibt null. -->

<!-- Nachtrag 2026-12-10 (fünfte Betreiberrunde): Der offene Verlaufseintrag wird
abgeschlossen und ein neuer angelegt (bewusst anders als v0040). Keine Betreiberfrage
blockiert mehr; F-35 ist ready, target_sprint bleibt null, ein Sprint ist noch nicht
angelegt. -->

<!-- Sprint-Planung 2026-12-10 (sprint-plan, Betreiberentscheidung vom selben Tag):
target_sprint 8, Sprint-Datei project/sprints/0008-vorzeitiges-schossen-als-phase-markieren.md
(status planned). Damit ist der Grund für target_sprint null aus den Vermerken oben erledigt:
Die Sprint-Datei ist angelegt, F-35 trägt sprint: 8 und verifies_sprint_value: acceptance-4.
Der Wertsatz ist vom Betreiber im Wortlaut vorgegeben. Sprint 8 folgt Sprint 6 (R-27) und
Sprint 7 (F-15, R-19) der Nummer nach; der nächste Sprint ist immer der niedrigste geplante,
Sprint 8 kann deshalb erst starten, wenn weder Sprint 6 noch Sprint 7 planned oder active ist
(Sprint 7 wird von Hand gestartet, sobald der Handlauf terminiert ist). status bleibt
proposed, bis F-35 in_progress geht (sprint-execute). -->

### R-29 — Garten-Archiv in eine andere Installation umziehen

```yaml
id: R-29
title: Garten-Archiv in eine andere Installation umziehen
detail: fine
outcomes: [O-5, O-7]
target_sprint: 20
mvp: false
status: done
```

Wer einen Garten exportiert, kann ihn in eine andere Kamerplanter-Installation
einspielen, ohne dass aus einer Tomate ein Hopfen wird. Das Archiv nennt Arten,
Phasen, Schädlinge und alle anderen Katalogeinträge beim Namen statt mit internen
Nummern. Findet die andere Installation einen Namen nicht oder mehrfach, lehnt sie
den Import ab, bevor etwas geschrieben ist, und sagt, was der Admin tun muss.
Grundlage: `project/requirements/tenant-import-natural-keys.md`.

**Betreiberentscheidungen (Issue #3393).** Natürliche Schlüssel statt fester
Seed-Schlüssel (2026-12-28). Archive ohne Namen werden abgelehnt, auch in
derselben Installation; gleichnamige Einträge mit verschiedenem Inhalt klärt der
Admin, der Export läuft weiter; ein fehlender Eintrag wird genannt und vom Admin
angelegt, ein fremdes Archiv ändert den gemeinsamen Katalog nie; eigene Arten
reisen mit ihren Lebenszyklen mit (2026-12-31).

**Ausdrücklich nicht enthalten.** Zuordnen fehlender Einträge von Hand im
Import; Vergleich der Inhalte gleichnamiger Einträge; Zusammenführen in einen
bestehenden Garten.

- [x] F-61 — Archiv kennt jeden Verweis im Garten (`tenant-archive-declared-references`) — außerhalb der Sprints, PR #3488
- [x] F-55 — Katalogeinträge mit eindeutigem Namen (`catalogue-natural-keys`) — Sprint 20, PR #3494
- [x] F-56 — Archiv nennt Katalogeinträge beim Namen (`tenant-archive-natural-keys`) — Sprint 20, PR #3497
- [x] F-62 — Eigene Arten vollständig umziehen (`tenant-archive-own-species`) — Sprint 21, PR #3504
- [x] F-57 — Verständliche Ablehnung beim Garten-Import (`tenant-import-refusal-guidance`) — Sprint 21, PR #3509

<!-- Planung 2026-12-31, Herkunft Issue #3393. Anforderungs-Artefakt:
project/requirements/tenant-import-natural-keys.md — kein Interview; Richtung und drei Fragen
vom Betreiber entschieden. U_gate 0.6 liegt unter τ_high 0.8; der Betreiber hat die
Zusammenfassung am 2026-12-31 mit „passt“ bestätigt und die Lücken angenommen (Kommentar an #3393).
Baut auf R-19 (done) auf. mvp: false. Eingeplant am 2026-12-31 in die Sprints 20 (F-55, F-56) und
21 (F-62, F-57); target_sprint nennt den ersten. Der
feature-consistency-reviewer prüfte die Features am 2026-12-31 zweimal
(7d07de255, 23873e6bf); die Befunde sind eingearbeitet. Outcomes O-5 (Selbst-Hoster, Sicherung
und Umzug) und O-7 (Hoheit über die eigenen Daten). -->

### R-30 — Eigene Klima- und Lichtziele je Phase

```yaml
id: R-30
title: Eigene Klima- und Lichtziele je Phase
detail: fine
outcomes: [O-2]
target_sprint: 22
mvp: false
status: done
```

Ein Garten setzt für eine Phase einer Art eigene Ziele: Lichtstärke,
Beleuchtungsdauer, Temperatur und Luftfeuchte für Tag und Nacht, VPD und CO2. Was
er nicht setzt, folgt weiter dem Katalog, auch späteren Korrekturen. Die
Pflanzenseite zeigt zu jedem Wert, ob er vom Garten oder aus dem Katalog stammt,
und setzt ihn auf Wunsch zurück. Beetplaner und Steuerprofile nutzen dieselben
Werte. Grundlage: `project/requirements/garden-phase-targets.md`.

**Betreiberentscheidungen (Issue #3460).** Eine Quelle je Garten, Geltung Art und
Phase, nur geänderte Felder, Lichtspektrum und Gießmenge später (2026-12-30). Ein
eigenes VPD-Ziel gilt auch dann, wenn es Temperatur und Luftfeuchte widerspricht;
der Widerspruch wird angezeigt. Vorhandene Steuerprofile bleiben, bis Art und
Phase ergänzt sind; danach lehnt die Schnittstelle direkte Zielwerte ab. Neue
Steuerprofile müssen Art und Phase nennen (2026-12-31).

**Ausdrücklich nicht enthalten.** Werte je Standort, Durchgang oder Pflanze;
Regelung von Geräten nach den Zielen; neue Ausgabe der Ziele in MCP oder Home
Assistant.

- [x] F-58 — Eigene Phasenziele speichern und überall anwenden (`garden-phase-targets`) — Sprint 22, zuerst
- [x] F-59 — Eigene Phasenziele auf der Pflanzenseite (`garden-phase-targets-ui`) — Sprint 22
- [x] F-60 — Steuerprofile nehmen ihre Ziele aus dem Garten (`phase-control-profile-targets`) — Sprint 23, PR #3498

<!-- Planung 2026-12-31, Herkunft Issue #3460. Anforderungs-Artefakt:
project/requirements/garden-phase-targets.md — kein Interview; sieben Entscheidungen des Betreibers.
U_gate 0.65 liegt unter τ_high 0.8; der Betreiber hat die Zusammenfassung am 2026-12-31 mit
„passt“ bestätigt und die Lücken angenommen (Kommentar an #3460). mvp: false. Eingeplant am
2026-12-31 in die Sprints 22 (F-58, F-59) und 23 (F-60); target_sprint nennt den ersten. Der feature-consistency-reviewer prüfte F-58 bis F-60
am 2026-12-31 zweimal (7d07de255, 23873e6bf), Befunde eingearbeitet; F-60 acceptance-7
kam danach hinzu. -->
