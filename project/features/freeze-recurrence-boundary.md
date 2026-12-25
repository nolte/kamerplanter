---
id: F-38
title: Wiederholungs-Grenze einfrieren — Gate für Termin-Berechnungen außerhalb der RecurrenceEngine
status: cancelled
roadmap_item: R-15
sprint: null
created: 2026-12-25
ended: 2026-12-25
verifies_sprint_value: null
consistency_check:
  performed_at: null
  findings: []
---

## Description

Sobald F-7 jede Wiederholung durch die eine `RecurrenceEngine` geführt hat,
wird dieser Zustand festgehalten: Der F-6-Scanner für Termin-Berechnungen
(Grenze a) zieht im Zero-Threshold-Modus als Hook in den bestehenden required
Job `static / Static CI Tests` ein. Danach blockiert jede neue Berechnung einer
nächsten Fälligkeit außerhalb der Engine den PR, in dem sie entsteht — statt
Monate später als abweichender Termin bei einer Gärtnerin aufzufallen
(#508–#511).

Das Feature ist am 2026-12-25 aus F-10 abgeteilt worden. F-10 schaltet die
Grenze für Benachrichtigungs-Writes scharf, die heute schon auf null steht;
diese Grenze hier hat noch 11 offene Stellen und hängt deshalb an F-7.
Es entsteht kein neuer required Context (NFR-018 §4).

## Acceptance criteria

- [ ] **acceptance-1** Der Scanner für Termin-Berechnungen (Grenze a) läuft im Zero-Threshold-Modus als Hook im bestehenden required Job `static / Static CI Tests`; ein synthetischer Verstoß (neue Datumsberechnung einer nächsten Fälligkeit außerhalb der `RecurrenceEngine`) macht den Hook rot.
- [ ] **acceptance-2** Das Register der offenen Stellen ist leer und entfernt; der Ratchet-Test ist über seine eigene Obsoleszenz-Regel abgelöst.
- [ ] **acceptance-3** Jede Stelle, die begründet außerhalb der Engine bleibt, trägt ihre Begründung am Ort; es gibt keine zentrale Ausnahmeliste.
- [ ] **acceptance-4** `BACKEND.md` nennt bei der Regel zur Terminautorität, dass sie mechanisch durchgesetzt ist und wie eine begründete Ausnahme am Ort markiert wird.

## Test hooks

- **acceptance-1** — pre-commit-Hook-Lauf für `scripts/check_recurrence_boundary.py` im required Job + Selbsttest Zero-Threshold (synthetische Drift → rot) — pending
- **acceptance-2** — `src/backend/tests/unit/test_recurrence_boundary_check.py`: `_KNOWN_OPEN` entfernt, Obsoleszenz-Regel hat gegriffen; Scanner im Gate-Modus meldet 0 offen — pending
- **acceptance-3** — Scanner-Ausgabe `--list`: jede deklarierte Stelle mit Begründung von Mindestlänge (`MIN_JUSTIFICATION_CHARS`) — pending
- **acceptance-4** — Review-Check des BACKEND.md-Abschnitts (den Abschnitt selbst legt F-10 an) — pending

## Consistency notes

Noch kein Konsistenzlauf. Das Feature ist am 2026-12-25 aus F-10 abgeteilt worden
(Betreiberentscheidung; Befund `drift src/backend/tests/unit/test_recurrence_boundary_check.py:390`
im Lauf zu F-10 vom selben Tag). Vor `ready` muss der
`feature-consistency-reviewer` laufen. Bekannte Berührungen, die er zu bewerten
hat:

- **F-7 ist Vorbedingung, nicht Empfehlung.** Erst wenn F-7 die Zählung (a) auf
  null gebracht hat, ist das Gate schaltbar; vorher wäre es am ersten Tag rot.
  Die offene Frage in F-7 (Poll-und-Vergleich-Kadenzen unter Grenze 1) bestimmt
  mit, was der Scanner als Verstoß zählt.
- F-10 schaltet denselben Mechanismus für Grenze (b) und legt den
  BACKEND.md-Abschnitt an; acceptance-4 hier ergänzt ihn nur.
- F-6 (geliefert, geschlossen am 2026-12-25) stellt Scanner, Zähldefinition und
  Ratchet-Test.
- F-30 legt voraussichtlich ein „morgen“ an einem Fälligkeitsnamen an
  (`rain-deferred-watering-reminder.md:102`); landet es vorher, steht die Stelle
  begründet am Ort oder im Register.

## Risks

**Storniert am 2026-12-25 (Betreiberentscheidung, Issue #1061, fünfte Runde): in F-7 aufgegangen.** Der Konsistenzlauf vom selben Tag fand: `test_the_register_retires_itself_when_the_debt_is_gone` (`src/backend/tests/unit/test_recurrence_boundary_check.py:492-507`) wird rot, sobald das Register leer ist, und verlangt im selben Zug Löschen und Hook — F-7s letzter Change müsste acceptance-2 dieses Features ohnehin erledigen. acceptance-3 war zudem schon geliefert (`scripts/check_recurrence_boundary.py:64-82`, `MIN_JUSTIFICATION_CHARS` `:153`). acceptance-1 und -4 sind als acceptance-6 und -7 nach F-7 gewandert. Das Feature hatte den Status `draft` nie verlassen; ein Konsistenzlauf ist nicht eingetragen.

- Das Feature ist bis zum Abschluss von F-7 nicht umsetzbar; F-7 ist seinerseits
  durch eine offene Betreiberfrage blockiert.
- Der Hook läuft auf jedem PR; der Scanner muss schnell bleiben (AST-Scan über
  `app/`, kein Testlauf).
- Zwischen F-7 und diesem Feature können neue Stellen entstehen; bis zum
  Scharfschalten fängt sie nur der Ratchet-Test, der nicht nachweislich in einer
  required Lane läuft (nicht geprüft).

## References

- Roadmap-Item R-15; abgeteilt aus F-10 (`freeze-recurrence-propagation-boundaries.md`); nach F-7
- `spec/decisions/ADR-008-task-care-notification-consolidation.md`
- `scripts/check_recurrence_boundary.py`, `.taskfiles/checks.yaml:138-182`
- Issue #1061
