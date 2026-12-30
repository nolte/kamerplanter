# ADR-012: React Grid Layout für das Bearbeiten des Dashboards

**Status:** Akzeptiert
**Datum:** 2026-12-30
**Entscheider:** Betreiber (Entscheidung vom 27.11.2026, Epic #2502)

## Kontext

Das Dashboard bekommt mehrere Dashboards und Ansichten je Nutzer und Mandant (REQ-045 v2.0). Das Epic #2502 sah dafür einen Vergleichs-Prototyp zwischen React Grid Layout und GridStack vor. React Grid Layout ist im Bearbeiten-Modus schon im Einsatz (Version 3).

## Entscheidung

React Grid Layout bleibt die Layout-Engine. Der Vergleichs-Prototyp entfällt.

- Nur `DashboardEditGrid` importiert die Bibliothek. Das gespeicherte Modell (`instance_id`, `x`, `y`, `w`, `h` je Breakpoint) ist unser eigenes und kennt keine Typen der Bibliothek.
- Die normale Ansicht nutzt die Bibliothek nicht, sondern ein reines CSS-Grid. Erst der Bearbeiten-Modus lädt sie nach.

## Konsequenzen

### Positiv

- Kein Wechsel und keine Datenmigration; bestehende Layouts bleiben lesbar.
- Ein späterer Wechsel betrifft eine Komponente, nicht das Modell und nicht den Server.

### Negativ

- GridStack wurde nicht erprobt. Ob es etwas besser könnte, ist offen.
- Die Bibliothek hat keine Tastaturbedienung für uns: Die Alternative (Menü am Widget, Einstellungssektion) pflegen wir selbst.

## Bewertete Alternativen

- **Vergleichs-Prototyp mit GridStack:** verworfen. Er hätte Aufwand gekostet, ohne dass ein konkreter Mangel der jetzigen Lösung vorlag.
