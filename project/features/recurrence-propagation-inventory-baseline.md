---
id: F-6
title: Inventar-Baseline — Kadenz-Vorschübe und Notification-Writes außerhalb ihrer Besitzer zählen
status: cancelled
roadmap_item: R-15
sprint: null
created: 2026-08-10
ended: 2026-12-25
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: prior-art
      target: scripts/check_recurrence_boundary.py:22
      resolution: proceed
      evidence: "Scanner, Task-Targets (.taskfiles/checks.yaml:138-182), Ratchet-Tests und das Inventar .audits/adr-008-phase-0-inventory/2026-09-01-inventory.md liegen auf develop; ADR-008:210 führt Phase 0 als 'Erledigt am 2026-09-01'. Frontmatter stand auf draft, alle Hooks auf pending."
      rationale: "Betreiberentscheidung 2026-12-25: als geliefert schließen; der Lebenszyklus kennt kein draft → done, deshalb cancelled mit Begründung in '## Risks'."
    - kind: drift
      target: src/backend/tests/unit/test_notification_write_boundary_check.py:344
      resolution: proceed
      evidence: "acceptance-3 verlangt, dass der Test bei null seine eigene Ablösung durch den Gate-Modus fordert; für (b) steht stattdessen eine dauerhafte Decke _CEILING = 0, begründet in :326-343."
    - kind: drift
      target: src/backend/tests/unit/test_recurrence_boundary_check.py:390
      resolution: proceed
      evidence: "acceptance-2 sagt 'keine versionierte Konstante trägt die Baseline'; _KNOWN_OPEN ist ein eingechecktes Register mit Stückzahlen je Funktion. Die Abweichung von NFR-018 §2.1 ist in :382-389 benannt und begründet."
    - kind: overlap
      target: F-10
      resolution: proceed
      evidence: "Unverändert: F-10 acceptance-1 schaltet dieselben Scripts scharf (seit 2026-12-25 geteilt in F-10 für Grenze (b) und F-38 für Grenze (a))."
      rationale: "Die Begründung von 2026-08-10 trägt weiter: ein Scanner, zwei Modi, nie zwei Implementierungen."
---

## Description

Bevor die Konsolidierung (F-7/F-8) beginnt, wird der Ist-Zustand messbar: Zwei
Scanner-Scripts zählen (a) jede Stelle, die eine nächste Fälligkeit außerhalb
der `RecurrenceEngine` berechnet, und (b) jeden Notification-Write außerhalb des
`NotificationPropagationService` — mit Datei-und-Zeile-Attribution. Die Zählung
ist **computed** (NFR-018 §2.1): sie wird zur Testzeit aus dem Baum erhoben, nie
als versionierte Konstante gepflegt. Für den Maintainer heißt das: der
Fortschritt der Phasen 1–2 ist eine sinkende Zahl, und ein neuer Verstoß fällt
sofort auf, statt als dreizehntes Symptom-Issue zurückzukommen.

Der Kern des Features ist die **schriftliche Zähldefinition**: Was zählt als
Kadenz-Vorschub (und was ist legitimer Offset wie Clone-/Template-Versatz oder
TTL), und welche der drei Notification-Schreibklassen (Propagations-Write,
Event-Erzeugung, Nutzer-Aktion wie `mark_read`) zählt gegen die Grenze. Diese
Definition wird identisch von F-8 (Exit-Kriterium) und F-10 (Exemption-Marker
der Gates) konsumiert — ein Vokabular, drei Konsumenten.

## Acceptance criteria

- [ ] **acceptance-1** Eine schriftliche Zähldefinition (Docstring der Scanner-Scripts) legt fest, was als Next-Occurrence-Berechnung zählt (Kadenz-Vorschub vs. legitime Offsets/TTLs) und welche Notification-Schreibklassen gegen die Grenze zählen (Propagations-Write) bzw. benannt außerhalb bleiben (Event-Erzeugung, Nutzer-Aktion); F-8 und F-10 referenzieren dieselbe Definition.
- [ ] **acceptance-2** `scripts/check_recurrence_boundary.py` und `scripts/check_notification_write_boundary.py` melden im Count-/Report-Modus die computed Zählungen (a) und (b) mit `file:line`-Attribution je Site; keine versionierte Konstante trägt die Baseline.
- [ ] **acceptance-3** Ein Ratchet-Test schlägt fehl, sobald eine der beiden Zählungen über die zur Testzeit gemessene Baseline wächst, und trägt eine Obsoleszenz-Regel: erreicht eine Zählung null, verlangt der Test seine eigene Ablösung durch den Zero-Threshold-Gate-Modus (F-10).
- [ ] **acceptance-4** Beide Scanner sind lokal über ein Task-Target ausführbar und drucken die Site-Liste; ein synthetischer Verstoß in einem Testbaum wird erkannt (Vakuum-Pin nach #946-Muster).

## Test hooks

- **acceptance-1** — Review der Definition + Referenz-Grep aus F-8/F-10-Artefakten — pending
- **acceptance-2** — Unit-Test der Scanner über tmp_path-Konstrukte (Load-by-Path, nie der reale Baum) — pending
- **acceptance-3** — Unit-Test Ratchet (Wachstum → rot; Obsoleszenz-Regel bei null) — pending
- **acceptance-4** — Task-Target-Aufruf + Vakuum-Pin-Test (synthetische Drift-Quelle → erkannt) — pending

## Consistency notes

**overlap F-6 ↔ F-10 (`proceed`, Rationale):** Beide Features arbeiten auf
derselben Erkennungslogik über dieselben zwei Eigenschaften. Die Phasen-Teilung
(erst zählen, zuletzt einfrieren) ist der bewusste Kern der
ADR-008-Migrationsskizze und bleibt bestehen — tragfähig wird sie durch die
geteilte Implementierung: F-6 liefert die `check_*.py`-Scripts mit
Count-/Ratchet-Modus, F-10 flippt **dieselben Scripts** auf Zero-Threshold in
der required Lane und löst den Ratchet-Test über dessen eigene Obsoleszenz-Regel
ab. Es gibt genau einen Scanner mit zwei Modi, nie zwei Implementierungen.

Die prior-art-Findings (NFR-018 §2.1, `check_schema_examples.py` als
Artefakt-Vorbild) bestätigen die Form; das drift-Finding (Zähldefinition nötig,
sonst Rauschen) ist als acceptance-1 in den Kern des Features gehoben.

### Re-run 2026-12-25

Lauf von `feature-consistency-reviewer@a4e1dca56` gegen `develop` (`a4e1dca56`), nur lesend; kein Test, kein Scanner, kein Build gelaufen. Auslöser: Der Betreiber hat R-15 am 2026-12-25 wieder aufgenommen (Issue #1061, Label `on-hold` entfernt) und zum MVP erklärt. „Geprüft“ heißt hier: an der genannten Stelle gelesen; Zählungen sind Hand-Nachzählungen per Suche, nicht die Ausgabe der `check_*.py`-Scripts.

**Verdikt des Agenten: bereits geliefert.** Alle vier Kriterien sind auf `develop` erfüllt:

- acceptance-1: Zähldefinition im Docstring, `scripts/check_recurrence_boundary.py:22-62` und `scripts/check_notification_write_boundary.py:42-69`; F-8 und F-10 verweisen auf dieselbe Definition.
- acceptance-2: beide Scripts mit `--inventory`/`--list`/`--json` und `file:line` je Stelle (`check_recurrence_boundary.py:513-539`, `check_notification_write_boundary.py:503-531`). Abweichung: `_KNOWN_OPEN` ist ein eingechecktes Register (siehe Befund).
- acceptance-3: (a) `src/backend/tests/unit/test_recurrence_boundary_check.py:453-507`; (b) statt der Ablösung steht die Decke `_CEILING = 0` (`test_notification_write_boundary_check.py:344, 354-389`).
- acceptance-4: `.taskfiles/checks.yaml:138-182`; Vakuum-Pins `test_recurrence_boundary_check.py:50-116`, Gegenprobe `:229-241`; für (b) hat der Agent nur die Testnamen gelesen.

Nachgezählt: (a) 11 offene Stellen, deckungsgleich mit dem Register; (b) 0 offen, 6 deklariert.

**Schicksal der Befunde von 2026-08-10.** overlap F-10: gilt weiter. prior-art `NFR-018:114`: verschoben nach `spec/nfr/NFR-018_CI-CD-Pipeline-Integritaet.md:119-122`. prior-art `scripts/check_schema_examples.py`: gilt weiter (Datei vorhanden, Inhalt nicht gelesen). drift timedelta-Sites / `notification_service.py:352`: erledigt durch die Zähldefinition und Marker am Ort, Anker jetzt `:401-404`.

**Überschneidung mit F-10 (proceed).** Unverändert: F-10 und das am 2026-12-25 abgeteilte F-38 schalten dieselben Scripts scharf; die Teilung in Zählen und Einfrieren bleibt der Kern der ADR-Migrationsskizze. Zusammenlegen scheidet aus, weil F-6 geliefert ist.

**Betreiberentscheidung 2026-12-25.** F-6 wird als geliefert geschlossen (`status: cancelled`, Begründung unter „Risks“). Die Hooks bleiben auf `pending`, weil dieser Lauf keinen Test ausgeführt hat.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-08-10
  agent_version: feature-consistency-reviewer@66bd4c0fe
  findings:
    - kind: overlap
      target: project/features/freeze-recurrence-propagation-boundaries.md
      resolution: proceed
      evidence: "F-6 baut einen Scanner für dieselben zwei Eigenschaften, die F-10 als Gates einfriert — zwei Implementierungen derselben Erkennungslogik wären die Duplikation, die ADR-008 bekämpft."
    - kind: prior-art
      target: spec/nfr/NFR-018_CI-CD-Pipeline-Integritaet.md:114
      resolution: proceed
      evidence: "§2.1: Ratchet-Baseline MUSS aus dem Ist-Zustand berechnet werden, nie als versionierte Konstante."
    - kind: prior-art
      target: scripts/check_schema_examples.py
      resolution: proceed
      evidence: "Muster #850: computed-Count-Script + Ratchet-Test mit Load-by-Path und Vakuum-Pins — exakt die geforderte Artefaktform."
    - kind: drift
      target: src/backend/app/domain (timedelta-Sites) / notification_service.py:352
      resolution: proceed
      evidence: "Nicht jedes timedelta ist ein Kadenz-Vorschub (Clone-/Template-Offsets, TTLs); Notification-Writes zerfallen in Propagation, Event-Erzeugung und Nutzer-Aktion — ohne Zähldefinition ist die Baseline Rauschen."
```

## Risks

**Geschlossen am 2026-12-25 (Betreiberentscheidung).** Das Feature ist außerhalb des Lebenszyklus geliefert worden: Scanner, Zähldefinition, Ratchet-Tests und Task-Targets liegen seit dem Phase-0-Inventar vom 2026-09-01 auf `develop` (`scripts/check_recurrence_boundary.py`, `scripts/check_notification_write_boundary.py`, `.taskfiles/checks.yaml:138-182`, `.audits/adr-008-phase-0-inventory/2026-09-01-inventory.md`; ADR-008 `:210` führt Phase 0 als erledigt), während die Datei auf `draft` stand und nie einem Sprint zugeordnet war. Der Lebenszyklus kennt keinen Übergang `draft → done`; deshalb steht der Status auf `cancelled` mit dieser Begründung statt auf `done`. Es bleibt kein offener Umfang: Der Konsistenzlauf vom 2026-12-25 hat alle vier Kriterien im Code gelesen (Belege im Abschnitt „Re-run 2026-12-25“), aber keinen Test ausgeführt. Zwei Abweichungen vom Wortlaut sind dort benannt (Register `_KNOWN_OPEN`, Decke `_CEILING = 0`); was mit ihnen beim Scharfschalten geschieht, regeln F-10 und F-7 (F-38 ist darin aufgegangen).

- Eine zu enge Zähldefinition versteckt echte Verstöße, eine zu weite ertränkt
  die Baseline in legitimen Offsets — die Definition ist darum ein eigenes,
  reviewbares AC und kein Implementierungsdetail.
- Scanner-Tests müssen gegen synthetische Bäume laufen (tmp_path), nie gegen den
  realen Baum — sonst bricht jeder unabhängige Refactor die Suite (#850-Lektion).
