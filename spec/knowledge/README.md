# Wissensbasis: Quellenregel für Pflanzendaten

Diese Regel gilt für die Steckbriefe unter `plants/` und für alles, was daraus entsteht:

- **Drei unabhängige Quellen:** Der Wert ist gesichert. Nur ein gesicherter Wert darf einen vorhandenen Wert korrigieren.
- **Zwei Quellen:** Der Wert ist wahrscheinlich. Er darf eingetragen werden, aber nicht als gesichert dargestellt werden. Neue Steckbriefe führen ihn unter „Wahrscheinliche Werte" im Quellenverzeichnis auf.
- **Weniger oder widersprüchliche Quellen:** Der Wert bleibt offen (`<!-- DATEN FEHLEN -->`).

**Bestand:** Viele Steckbriefe entstanden vor Dezember 2026 unter einer Zwei-Quellen-Regel. Sie sind nicht einzeln markiert. Behandle ihre Werte deshalb höchstens als wahrscheinlich, solange du die Quellen nicht nachgezählt hast.

Vollständige Fassung mit Quellenhierarchie und Konfidenzstufen: `.claude/reference/plant-data-rules/source-rules.md`, eine Kopie der kanonischen Spec aus `nolte/kamerplanter-goose` (`spec/process/species-baseline-verification/`). Geändert wird die Regel zuerst dort (#3457).
