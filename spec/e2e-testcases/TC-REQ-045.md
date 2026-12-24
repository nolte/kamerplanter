---
req_id: REQ-045
title: Dashboard-Personalisierung
category: Visualisierung
test_count: 1
coverage_areas:
  - Bearbeiten-Modus — Resize-Handle als Touch-Ziel
generated: 2026-12-24
version: "1.0"
---

# TC-REQ-045 — Dashboard-Personalisierung

> Alle Testfälle beschreiben die Nutzerperspektive im Browser. Keine API-Calls,
> HTTP-Statuscodes oder Datenbankoperationen werden in Testschritten erwähnt.
> Erwartete Ergebnisse beschreiben ausschliesslich sichtbare UI-Zustände.

Diese Datei deckt bisher nur den Fall ab, der mit #3352 entstanden ist. Die
übrigen Bereiche von REQ-045 (Widgets hinzufügen, verschieben, entfernen,
Breakpoints, Tastaturbedienung) haben noch keine Testfälle.

---

## Abschnitt A — Bearbeiten-Modus

### TC-045-001: Resize-Handle ist ein 48 × 48 px grosses Touch-Ziel

**Requirement**: REQ-045 §3.8 — Drag-and-drop / Resize; UI-NFR-001 R-011 (Touch-Ziele mindestens 48 px)
**Priority**: High
**Category**: Bedienbarkeit / Touch
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt das Standard-Layout mit mindestens einem Widget

**Test Steps**:
1. Nutzer öffnet `/dashboard`
2. Nutzer wählt "Bearbeiten"
3. Nutzer wartet, bis die Kacheln ihre Position eingenommen haben
4. Nutzer tippt am rechten Rand einer Kachel auf den Griff zum Ändern der Breite

**Expected Results**:
- Jede Kachel hat am rechten Rand einen Griff zum Ändern der Breite
- Der Griff nimmt Berührungen auf einer achsenparallelen Fläche von mindestens 48 × 48 px an, auch in deren Ecken
- Die Fläche des Griffs überschneidet sich nicht mit dem Menü-Knopf (⋮) derselben Kachel
- Nach "Abbrechen" ist das Dashboard unverändert

**Postconditions**: Das gespeicherte Layout ist unverändert

**Tags**: [req-045, dashboard, edit-mode, touch-target, resize]
