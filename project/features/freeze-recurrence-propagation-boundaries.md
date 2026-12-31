---
id: F-10
title: Grenzen einfrieren — Gate für Benachrichtigungs-Writes, BACKEND.md, ADR-008 in der Doku
status: in_progress
roadmap_item: R-15
sprint: 11
created: 2026-08-10
ended: null
verifies_sprint_value: null
consistency_check:
  performed_at: 2026-12-25
  agent_version: feature-consistency-reviewer@a4e1dca56
  findings:
    - kind: prior-art
      target: spec/decisions/ADR-008-task-care-notification-consolidation.md:5
      resolution: proceed
      evidence: "'Accepted — Entschieden: 2026-10-15, durch Betreiberentscheidung E-02'; REQ-006 v3.5, REQ-022 v3.0, REQ-030 v1.13 tragen die Grenzen (ADR :27-31, :243-247). Titel und Beschreibung von F-10 sagten noch 'von Proposed auf Accepted'."
      rationale: "Aufgelöst 2026-12-25: Titel und Beschreibung berichtigt, acceptance-4 gestrichen, acceptance-5 auf den MkDocs-Spiegel gekürzt."
    - kind: prior-art
      target: src/backend/tests/unit/test_recurrence_boundary_check.py:216
      resolution: proceed
      evidence: "Vakuum-Selbsttests und Begründungspflicht mit Mindestlänge (MIN_JUSTIFICATION_CHARS = 12) sind mit F-6 geliefert; acceptance-2 beschrieb Bestand."
      rationale: "Aufgelöst 2026-12-25: acceptance-2 gestrichen."
    - kind: drift
      target: src/backend/tests/unit/test_recurrence_boundary_check.py:390
      resolution: split-out F-38
      evidence: "11 offene Stellen im Register; ein Hook im Gate-Modus für Grenze (a) wäre am ersten Tag rot (NFR-018 §2; .taskfiles/checks.yaml:148-151). Die (b)-Hälfte ist heute schaltbar (0 offen), ebenso BACKEND.md und der MkDocs-Spiegel."
      rationale: "Betreiberentscheidung 2026-12-25: geteilt; F-10 behält 'jetzt schaltbar', F-38 schaltet Grenze (a) nach F-7."
    - kind: drift
      target: src/backend/tests/unit/test_notification_write_boundary_check.py:326
      resolution: proceed
      evidence: "acceptance-1 erwartete, dass der F-6-Ratchet 'über seine Obsoleszenz-Regel abgelöst' ist; für (b) gibt es kein Register mehr, sondern die Decke _CEILING = 0 samt Pin auf escalate_overdue (:377-389)."
      rationale: "Aufgelöst 2026-12-25 als Festlegung der Planung in acceptance-1: Die Decke entfällt mit dem Hook, der Pin bleibt."
    - kind: drift
      target: docs/de/adr/index.md:16
      resolution: proceed
      evidence: "In der Doku-Serie heißt 'ADR-008' bereits mDNS/Zeroconf (008-zeroconf-mdns-auto-discovery.md); der Spiegel braucht eine eigene Doku-Nummer (wie ADR-005 → Docs-ADR-009, ADR-008:250-252)."
      rationale: "Aufgelöst 2026-12-25: in acceptance-5 benannt."
    - kind: overlap
      target: F-6
      resolution: proceed
      evidence: "Unverändert: derselbe Scanner, Gate-Modus ist der Default; F-10 ändert nur den Ort. F-6 ist geliefert und am 2026-12-25 geschlossen."
      rationale: "Es gibt keine zweite Erkennungslogik; Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-38
      resolution: proceed
      evidence: "F-38 (draft, 2026-12-25 aus diesem Feature abgeteilt) schaltet denselben Mechanismus für Grenze (a) scharf, sobald F-7 die Zählung auf null gebracht hat."
      rationale: "Gleiche Arbeit an zwei verschiedenen Grenzen mit verschiedener Vorbedingung; Absatz in '## Consistency notes'."
    - kind: overlap
      target: F-30
      resolution: proceed
      evidence: "F-30 acceptance-4 legt voraussichtlich ein 'morgen' an einem due-Namen an; sein Hook verlangt dafür den Weg durch die Engine oder einen Marker am Ort (rain-deferred-watering-reminder.md:102)."
      rationale: "Kein geteilter Umfang, nur eine Eingabe für das Gate (a), also für F-38."
    - kind: overlap
      target: F-7
      resolution: proceed
      evidence: "F-7 acceptance-6/-7 took over F-38's scope (same hook mechanism, same BACKEND.md section) on 2026-12-25; closing run of the same day."
      rationale: "Different preconditions; paragraph in '## Consistency notes'."
---

## Description

Die Konsolidierung wird vom Zustand zum Invariant. Seit der Teilung vom
2026-12-25 behält dieses Feature, was heute schaltbar ist: Der F-6-Scanner für
Benachrichtigungs-Writes (Grenze b, Zählung null) zieht im Zero-Threshold-Modus
als Hook in den bestehenden required Job `static / Static CI Tests` ein — ein
Propagations-Write am `NotificationPropagationService` vorbei blockiert ab
dann jeden PR mechanisch. Das Gate für Wiederholungs-Berechnungen (Grenze a)
ist F-7 acceptance-6 und folgt, sobald F-7 die Zählung auf null gebracht hat. Das Gate arbeitet mit begründeten Exemption-Markern nach dem
#1046-Muster und Vakuum-Selbsttests nach #946 (synthetische Drift muss das
Gate rot machen). Es entstehen keine neuen required Contexts (NFR-018 §4).

Der Doku-Nachzug schließt das Outcome: Die beiden Grenzregeln stehen in `BACKEND.md`, mit der Fehlerpolitik der
Propagation, wie sie heute gilt (die Grenze zum atomaren Abschluss-Übergang
trägt F-9 nach, F-9 acceptance-5), und
ADR-008 wird gemäß seiner Consequence-Liste in die MkDocs-Serie (DE/EN)
gespiegelt. Berichtigung 2026-12-25: ADR-008 steht bereits seit dem 2026-10-15
auf `Accepted`, und REQ-022 und REQ-030 tragen die Zuständigkeitsgrenzen schon;
beides ist kein Umfang dieses Features mehr.

## Acceptance criteria

- [x] **acceptance-1** Der F-6-Scanner für Benachrichtigungs-Writes (Grenze b) läuft im Zero-Threshold-Modus als Hook im bestehenden required Job `static / Static CI Tests`; ein synthetischer Verstoß gegen Grenze (b) macht den Hook rot. Grenze (a) ist F-7 acceptance-6 (F-38 am 2026-12-25 storniert).
- ~~**acceptance-2**~~ Gestrichen am 2026-12-25: Vakuum-Selbsttests und die Begründungspflicht der Marker sind mit F-6 geliefert. Die Nummer wird nicht neu vergeben.
- [x] **acceptance-3** `BACKEND.md` dokumentiert die Grenzregeln samt der Fehlerpolitik der Propagation, wie sie heute gilt (best-effort, Nachholen); die Grenze zum atomaren Abschluss-Übergang trägt F-9 nach.
- ~~**acceptance-4**~~ Gestrichen am 2026-12-25: REQ-022 (v3.0) und REQ-030 (v1.13) tragen die Zuständigkeitsgrenzen seit dem 2026-10-15. Die Nummer wird nicht neu vergeben.
- [x] **acceptance-5** ADR-008 ist in die MkDocs-Doku-Serie gespiegelt (DE-kanonisch + EN-Mirror, DOCS.md-Konventionen) unter einer eigenen Doku-Nummer, weil die Nummer 008 dort schon vergeben ist.

## Test hooks

- **acceptance-1** — Hook `notification-write-boundary` in `.pre-commit-config.yaml`; `src/backend/tests/unit/test_notification_write_boundary_check.py::TestTheRatchet::test_the_scanner_is_a_hook_in_gate_mode` und die Tests desselben Moduls zum synthetischen Write (rot). Der Deckentest bleibt vorerst neben dem Hook stehen: Er macht auch einen reinen Backend-Lauf rot (belegt am 2026-12-31) — passing
- **acceptance-2** — entfällt, Kriterium am 2026-12-25 gestrichen (Bestand aus F-6) — skipped
- **acceptance-3** — `spec/style-guides/BACKEND.md` §8a „Wiederholung und Propagation (ADR-008)“ (belegt am 2026-12-31) — passing
- **acceptance-4** — entfällt, Kriterium am 2026-12-25 gestrichen (seit 2026-10-15 erfüllt) — skipped
- **acceptance-5** — `docs/{de,en}/adr/013-wiederholung-und-propagation.md` mit Index-Eintrag, `mkdocs build --strict` ohne Fehler (belegt am 2026-12-31) — passing

## Consistency notes

**overlap F-10 ↔ F-6 (`proceed`, Rationale):** Spiegelbefund zur F-6-Notiz.
Beide Features nutzen **dieselbe** Scanner-Implementierung; F-10 ändert nur den
Modus (Zero-Threshold statt Ratchet) und den Ort (required static-Lane). Der
Ratchet-Test aus F-6 wird nicht gelöscht, sondern über seine eigene
Obsoleszenz-Regel abgelöst — genau der in F-6 acceptance-3 vereinbarte
Mechanismus. Es existiert zu keinem Zeitpunkt eine zweite Erkennungslogik.

**drift Gate-Scharfschaltung (`proceed`):** Das Gate übernimmt die
Schreibklassen-/Zähl-Definition aus F-6 unverändert als Exemption-Vokabular —
sie ist Eingabe, kein F-10-Freihandwerk. Die Checks ziehen in den bestehenden
required Job ein statt neue required Contexts zu erzeugen; eine Promotion
weiterer Contexts bleibt eine NFR-018-§4-Entscheidung auf gemessener Historie.

**prior-art ADR-Statusregel (`proceed`):** Der Accepted-Flip und die
REQ-022/030-Updates landen im selben Change, sonst widerspräche das ADR seiner
eigenen Statusbedingung. REQ-006 ist bereits nachgezogen (ein Drittel erledigt).

### Re-run 2026-12-25

Lauf von `feature-consistency-reviewer@a4e1dca56` gegen `develop` (`a4e1dca56`), nur lesend; kein Test, kein Scanner, kein Build gelaufen. Auslöser: Der Betreiber hat R-15 am 2026-12-25 wieder aufgenommen (Issue #1061, Label `on-hold` entfernt) und zum MVP erklärt. „Geprüft“ heißt hier: an der genannten Stelle gelesen; Zählungen sind Hand-Nachzählungen per Suche, nicht die Ausgabe der `check_*.py`-Scripts.

**Verdikt des Agenten: neu zuschneiden; Teil (a) von acceptance-1 ist auf F-7 blockiert.**

**Stand der alten Kriterien.** acceptance-1 offen: Keiner der beiden Scanner ist ein Hook (`.pre-commit-config.yaml` kennt nur `boundary-validation`, `:280-282`; `.taskfiles/checks.yaml:148-154` sagt „NOT a pre-commit hook“); (b) wäre heute grün, (a) ist mit 11 Stellen rot. acceptance-2 erfüllt durch F-6 (`test_recurrence_boundary_check.py:50-116`, `MIN_JUSTIFICATION_CHARS = 12`, Test `:243-247`; für (b) nur Testnamen gelesen). acceptance-3 offen (`spec/style-guides/BACKEND.md` hat keinen Treffer für ADR-008, RecurrenceEngine oder Propagation). acceptance-4 erfüllt (`REQ-022…md:1000-1011`, `REQ-030…md:1088-1098`, konsistent mit `REQ-006…md:115-120`). acceptance-5 zur Hälfte erfüllt: Status `Accepted` seit 2026-10-15 (`ADR-008…md:5`); der MkDocs-Spiegel fehlt.

**Schicksal der Befunde von 2026-08-10.** overlap F-6: gilt weiter. `scripts/check_layer_imports.py`: gilt weiter (Datei vorhanden, nicht gelesen). `REQ-006:178` („REQ-022/030 tragen null ADR-008-Referenzen“): überholt, beides am 2026-10-15 geschehen. `notification_service.py:352` → `:401-404`; die Befürchtung „Gate am ersten Tag rot“ ist für (b) erledigt, für (a) gilt sie weiter.

**Betreiberentscheidung 2026-12-25: teilen.** F-10 behält, was heute schaltbar ist: das Gate für Grenze (b), den BACKEND.md-Abschnitt und den MkDocs-Spiegel. Das Gate für Grenze (a) geht in das neue Feature F-38 und hängt an F-7. Erfüllte Kriterien sind gestrichen (acceptance-2, acceptance-4), acceptance-1 und -5 sind gekürzt, Titel und Beschreibung berichtigt. Weil sich Beschreibung und Kriterien im Kern geändert haben, ist vor `ready` ein weiterer Konsistenzlauf fällig.

**Überschneidung mit F-6 (proceed).** F-6 ist geliefert; F-10 nutzt dieselbe Scanner-Implementierung und ändert nur den Ort (Hook im required Job). Es gibt zu keinem Zeitpunkt eine zweite Erkennungslogik; die Begründung von 2026-08-10 trägt weiter. Zusammenlegen scheidet aus, weil F-6 geschlossen ist.

**Überschneidung mit F-38 (proceed).** F-38 ist aus diesem Feature abgeteilt und schaltet denselben Mechanismus für die andere Grenze. Die Features bleiben getrennt, weil ihre Vorbedingungen verschieden sind: Grenze (b) steht auf null und ist sofort schaltbar, Grenze (a) erst nach F-7. Ein gemeinsames Feature bliebe bis F-7 offen und hielte BACKEND.md und den Doku-Spiegel mit auf. F-10 dokumentiert in BACKEND.md beide Regeln; F-38 ergänzt dort nur den Hinweis, dass auch (a) mechanisch durchgesetzt ist.

**Überschneidung mit F-30 (proceed).** Kein geteilter Umfang, nur eine Eingabe für das Gate (a): Landet F-30 vor F-38, steht seine Stelle entweder begründet am Ort oder im Register.

**Die Decke `_CEILING = 0` (Festlegung der Planung, widerruflich).** Für (b) gibt es kein Register mehr, das sich „über seine Obsoleszenz-Regel“ ablösen könnte. Festgelegt: Sobald der Scanner (b) als Hook im required Job läuft, entfällt der Deckentest (`test_notification_write_boundary_check.py:344, 354-375`), weil Hook und Decke dasselbe sagen; der Pin auf `escalate_overdue` (`:377-389`) bleibt. Der Betreiber kann das ändern, ohne dass ein Kriterium fällt.

**Vom Agenten nicht geprüft.** Ob die beiden Unit-Tests in einer required Lane laufen (sie stehen in `.github/lane-inputs/backend--lint-test.yaml` und `backend-guards--guards.yaml`); BACKEND.md-Inhalt und DOCS.md; `check_layer_imports.py`.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-08-10
  agent_version: feature-consistency-reviewer@66bd4c0fe
  findings:
    - kind: overlap
      target: project/features/recurrence-propagation-inventory-baseline.md
      resolution: proceed
      evidence: "Gate-Scan und Baseline-Zählung sind dieselbe Erkennungslogik. Auflösung: ein Scanner, zwei Modi — F-10 flippt die F-6-Scripts auf Zero-Threshold und ersetzt den Ratchet-Test über dessen Obsoleszenz-Regel."
    - kind: prior-art
      target: scripts/check_layer_imports.py
      resolution: proceed
      evidence: "#1046-Muster ist Hauskonvention (layer-imports, tenant-body-field, workflow-gate-integrity, utc); Vakuum-Selbsttests nach #946 existieren inkl. Load-by-Path-Mechanik — Form kopierbar, nicht neu zu entwerfen."
    - kind: prior-art
      target: spec/req/REQ-006_Aufgabenplanung.md:178
      resolution: proceed
      evidence: "REQ-006 referenziert die Recurrence-Grenze bereits; REQ-022/030 tragen null ADR-008-Referenzen. ADR-008 §Status koppelt Accepted an Phase-0-Inventar UND REQ-Übernahme — Flip und REQ-Updates gehören in denselben Change."
    - kind: drift
      target: src/backend/app/domain/services/notification_service.py:352
      resolution: proceed
      evidence: "Ohne die F-6/F-8-Schreibklassen-Definition wäre das required Gate am ersten Tag rot oder ertränke in Exemptions (NFR-018-§1-Klasse). Die Ausnahmenliste ist eine Eingabe aus F-6/F-8. Zudem: Checks in den bestehenden required Job `static / Static CI Tests` einziehen, keine neuen required Contexts (NFR-018 §4)."
```

**Nachprüfung 2026-12-25 (nach den Kriterien-Edits, zweiter Lauf).** Kein Gate-Blocker. Der Wegfall des Deckentests steht nur noch im Hook zu acceptance-1, nicht mehr im Kriterium; er bleibt widerrufbar. acceptance-3 beschreibt die Fehlerpolitik, wie sie heute gilt, weil der Abschluss-Übergang erst mit F-9 atomar wird (`task_service.py:1857-1881`). Neu an acceptance-1 ist nur die Verdrahtung als Hook; der Scanner ist für einen synthetischen Write schon rot (`test_notification_write_boundary_check.py:310-313`).

**F-38 storniert (2026-12-25).** Das Gate für Grenze (a) ist nicht mehr ein eigenes Feature, sondern F-7 acceptance-6; der Satz zur Terminautorität in `BACKEND.md` ist F-7 acceptance-7 und setzt den Abschnitt voraus, den dieses Feature anlegt. Wo diese Datei „F-38“ nennt, ist F-7 gemeint.

**Schlusslauf 2026-12-25 (dritter Lauf, über den Endstand der Kriterien).** Verdikt needs-edit (klein), eingearbeitet: Beschreibung, acceptance-1 und Risiken nennen F-7 statt des stornierten F-38.

**Überschneidung mit F-7 (proceed).** Belegt: F-7 acceptance-6 schaltet denselben Hook-Mechanismus für Grenze (a), F-7 acceptance-7 ergänzt einen Satz im BACKEND.md-Abschnitt, den F-10 acceptance-3 anlegt. Getrennt bleiben sie, weil Grenze (b) heute auf null steht und Grenze (a) erst mit F-7s letzter Umstellung; zusammengelegt hielte F-7 den Abschnitt und den Doku-Spiegel auf. Reihenfolge: F-10 vor F-7.


## Risks

- Stand 2026-12-25: Grenze (b) steht auf null und ist schaltbar; Grenze (a)
  wäre am ersten Tag rot und liegt deshalb in F-7 (acceptance-6), im selben Change wie dessen
  letzte Umstellung.
- required-Lane-Hooks laufen auf jedem PR: die Scanner müssen schnell bleiben
  (AST-Scan über app/, kein Testlauf) — Budget analog check_layer_imports.
