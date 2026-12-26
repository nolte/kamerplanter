---
req_id: REQ-045
title: Dashboard-Personalisierung
category: Visualisierung
test_count: 6
coverage_areas:
  - Bearbeiten-Modus — Resize-Handle als Touch-Ziel
  - Bearbeiten-Modus — Sichtbarkeit des Resize-Handles ohne Hover
  - Bearbeiten-Modus — nicht angeboten unter 600 px
  - Bearbeiten-Modus — Kachel-Menü per Touch
  - Bearbeiten-Modus — Klick ohne Verschieben ist keine Änderung
  - Bearbeiten-Modus — Schaltflächen im Widget sind nicht bedienbar
generated: 2026-12-26
version: "1.3"
---

# TC-REQ-045 — Dashboard-Personalisierung

> Alle Testfälle beschreiben die Nutzerperspektive im Browser. Keine API-Calls,
> HTTP-Statuscodes oder Datenbankoperationen werden in Testschritten erwähnt.
> Erwartete Ergebnisse beschreiben ausschliesslich sichtbare UI-Zustände.

Diese Datei deckt bisher nur die Fälle ab, die mit #3352, #3359, #3360, #3362,
#3363, #3371 und #3375 entstanden sind. Die übrigen Bereiche von REQ-045 (Widgets hinzufügen,
verschieben, entfernen, Breakpoints, Tastaturbedienung) haben noch keine
Testfälle.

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
4. Nutzer wählt "Abbrechen"

**Expected Results**:
- Im Bearbeitungsmodus haben die Kacheln am rechten Rand einen Griff zum Ändern der Breite
- Der Griff nimmt Berührungen auf einer achsenparallelen Fläche von mindestens 48 × 48 px an, auch in deren Ecken
- Die Fläche des Griffs überschneidet sich nicht mit dem Menü-Knopf (⋮) derselben Kachel

**Postconditions**: Der Bearbeitungsmodus ist verlassen; es wurde nichts gespeichert (der Testfall ändert keine Kachel)

**Tags**: [req-045, dashboard, edit-mode, touch-target, resize]

### TC-045-002: Resize-Handle ist ohne Hover sichtbar

**Requirement**: REQ-045 §3.8 — Resize-Handle-Hit-Area (U-006: „größere unsichtbare Hit-Area, optisch kleineres Icon")
**Priority**: High
**Category**: Bedienbarkeit / Touch
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt das Standard-Layout mit mindestens einem Widget
- Die Bildschirmbreite beträgt mindestens 600 px (darunter gibt es keinen Bearbeiten-Modus, siehe TC-045-003)

**Test Steps**:
1. Nutzer öffnet `/dashboard`
2. Nutzer wählt "Bearbeiten"
3. Nutzer wartet, bis die Kacheln ihre Position eingenommen haben
4. Nutzer bewegt den Zeiger auf den Seitentitel, also von allen Kacheln weg (auf einem Touch-Gerät ist das der Dauerzustand)
5. Nutzer wählt "Abbrechen"

**Expected Results**:
- Jede Kachel zeigt am rechten Rand das Symbol des Griffs zum Ändern der Breite, ohne dass der Zeiger auf der Kachel steht
- Das Symbol hat die Farbe des umgebenden Sekundärtexts und ist damit im hellen wie im dunklen Farbschema erkennbar

**Postconditions**: Der Bearbeitungsmodus ist verlassen; es wurde nichts gespeichert (der Testfall ändert keine Kachel)

**Tags**: [req-045, dashboard, edit-mode, touch, resize, visibility]

### TC-045-003: Unter 600 px wird der Bearbeiten-Modus nicht angeboten

**Requirement**: REQ-045 §3.8 — „Auf Mobile (< 600 px, UI-NFR-001) ist Drag-and-Drop deaktiviert; die Anordnung des `sm`-Breakpoints erfolgt über die Reihenfolge-/Größen-Buttons (Settings)"; Akzeptanzkriterium „Responsive (UI-NFR-001)": „< 600 px → einspaltige Stapelung, kein Drag-and-Drop"
**Priority**: High
**Category**: Responsive / Mobile
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt mindestens ein Widget
- Die Bildschirmbreite beträgt 390 px (Smartphone, 390 × 844)

**Test Steps**:
1. Nutzer öffnet `/dashboard`

**Expected Results**:
- Der Knopf "Bearbeiten" wird nicht angezeigt
- Unter dem Seitentitel steht ein Hinweis, dass Reihenfolge und Größe der Widgets auf dem Smartphone in den Einstellungen geändert werden
- Der Knopf "Widgets verwalten" (Zahnrad-Symbol), auf den der Hinweis verweist, ist sichtbar und mindestens 48 × 48 px gross

**Postconditions**: Keine Änderung

**Tags**: [req-045, dashboard, edit-mode, mobile, responsive]

### TC-045-004: Kachel-Menü öffnet sich per Touch

**Requirement**: REQ-045 §3.8 — „Jedes Widget hat im Bearbeiten-Modus ein Kebab-Menü" als vollständige Alternative zu Drag-and-drop und Resize (U-001); UI-NFR-001 R-011 (Touch-Ziele)
**Priority**: High
**Category**: Bedienbarkeit / Touch
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt das Standard-Layout mit mindestens einem Widget
- Die Bildschirmbreite beträgt mindestens 600 px (darunter gibt es keinen Bearbeiten-Modus, siehe TC-045-003)
- Die Bedienung erfolgt per Finger (Touch), nicht per Maus

**Test Steps**:
1. Nutzer öffnet `/dashboard`
2. Nutzer wählt "Bearbeiten"
3. Nutzer wartet, bis die Kacheln ihre Position eingenommen haben
4. Nutzer tippt mit dem Finger auf den Menü-Knopf (⋮) einer Kachel
5. Nutzer schließt das Menü
6. Nutzer wählt "Abbrechen"

**Expected Results**:
- Nach dem Antippen öffnet sich das Menü der Kachel

**Postconditions**: Der Bearbeitungsmodus ist verlassen; es wurde nichts gespeichert (der Testfall ändert keine Kachel)

**Tags**: [req-045, dashboard, edit-mode, touch, kebab-menu]

### TC-045-005: Ein Klick auf eine Kachel ist keine ungespeicherte Änderung

**Requirement**: REQ-045 §3.8 — Bearbeiten-Modus mit "Speichern"/"Abbrechen"; UI-NFR-008 R-007 (Rückfrage beim Verlassen nur bei ungespeicherten Änderungen)
**Priority**: Medium
**Category**: Bedienbarkeit
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt das Standard-Layout mit mindestens einem Widget
- Die Bildschirmbreite beträgt mindestens 600 px

**Test Steps**:
1. Nutzer öffnet `/dashboard`
2. Nutzer wählt "Bearbeiten"
3. Nutzer wartet, bis die Kacheln ihre Position eingenommen haben
4. Nutzer klickt auf die Überschrift einer Kachel, ohne sie zu bewegen
5. Nutzer wählt "Widgets verwalten" (Zahnrad-Symbol)

**Expected Results**:
- Die Anwendung wechselt ohne Rückfrage zu den Einstellungen
- Es erscheint kein Dialog zu ungespeicherten Änderungen

**Postconditions**: Das Dashboard ist verlassen; es wurde nichts gespeichert

**Tags**: [req-045, dashboard, edit-mode, unsaved-changes]

### TC-045-006: Schaltflächen im Widget sind im Bearbeiten-Modus nicht bedienbar

**Requirement**: REQ-045 §3.8 — „Widget-Inhalt ist inert": eigene Schaltflächen und Links eines Widgets sind im Bearbeiten-Modus weder anklickbar noch per Tab erreichbar; Kebab-Menü und Größen-Griff bleiben bedienbar
**Priority**: High
**Category**: Bedienbarkeit
**Preconditions**:
- Nutzer ist eingeloggt
- Das Dashboard zeigt das Standard-Layout mit dem Widget "Schnellzugriff"
- Die Bildschirmbreite beträgt mindestens 600 px (darunter gibt es keinen Bearbeiten-Modus, siehe TC-045-003)

**Test Steps**:
1. Nutzer öffnet `/dashboard`
2. Nutzer wählt "Bearbeiten"
3. Nutzer wartet, bis die Kacheln ihre Position eingenommen haben
4. Nutzer klickt im Widget "Schnellzugriff" auf eine der Schaltflächen (zum Beispiel "Arten"), ohne die Kachel zu bewegen
5. Nutzer wählt "Abbrechen"

**Expected Results**:
- Die Anwendung bleibt auf dem Dashboard; die Liste hinter der Schaltfläche öffnet sich nicht
- Der Bearbeitungsmodus ist weiterhin aktiv ("Speichern" und "Abbrechen" sind sichtbar)
- Die Schaltfläche lässt sich auch mit der Tastatur nicht ansteuern

**Postconditions**: Der Bearbeitungsmodus ist verlassen; es wurde nichts gespeichert (der Testfall ändert keine Kachel)

**Tags**: [req-045, dashboard, edit-mode, inert, navigation]

> **Nicht als E2E-Fall abgedeckt (Komponententest):** Verkleinert sich das Fenster
> während einer laufenden Bearbeitung unter 600 px, endet eine Sitzung ohne
> Änderungen; mit ungespeicherten Änderungen bleibt die Arbeitskopie erhalten,
> das Dashboard zeigt sie als Vorschau samt Warnhinweis, und der Nutzer wählt
> "Speichern" oder "Abbrechen". Verlässt er die Seite in diesem Zustand, fragt die
> Anwendung vorher nach (`DashboardPageEditViewport.test.tsx`).
>
> **Ebenfalls Komponententest:** Verlässt der Nutzer ab 600 px Breite das Dashboard
> mit ungespeicherten Änderungen (verschobene, entfernte oder in der Größe
> geänderte Kacheln), fragt die Anwendung vorher nach (UI-NFR-008 R-007, #3363).
> Nach "Speichern" oder "Abbrechen", in einer Sitzung ohne Änderungen und bei
> einer Navigation, die auf dem Dashboard bleibt, fragt sie nicht
> (`DashboardPageEditViewport.test.tsx`).
>
> **Ebenfalls Komponententest:** Schlägt "Speichern" fehl (keine Verbindung,
> Serverfehler, abgelaufene Sitzung), bleibt der Bearbeitungsmodus mit allen
> Änderungen offen, eine Fehlermeldung erscheint, und beim Verlassen fragt die
> Anwendung weiter nach; ein zweiter Versuch speichert dieselben Änderungen
> (UI-NFR-008 R-009, #3371). Solange das Speichern läuft, nehmen "Speichern" und
> "Abbrechen" keinen Klick an, und die Kacheln lassen sich nicht ändern. Ein fehlgeschlagenes Speichern lässt sich im E2E-Lauf
> nicht herbeiführen, ohne den Server zu stören (`DashboardPageEditSave.test.tsx`).
