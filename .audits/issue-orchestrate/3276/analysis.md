# Pre-Analyse #3276 — Navigation-Folgepunkte §4–§6

- Issue: https://github.com/nolte/kamerplanter/issues/3276 (Autor: nolte, Owner — vertrauenswürdig)
- Klasse: `bug` (sekundär `spec-change`) — §6 ist Drift Spec↔Code, §4/§5 sind Produktentscheidungen.
- Worktree: `/home/nolte/repos/.worktrees/kamerplanter/3276-navigation-levels`, Branch `fix/3276-navigation-levels` von `origin/develop` b0393df2e.
- Route: direkt (ein Ergebnis, ein PR).
- Requirements-Gate: Operator-Override — die drei Entscheidungen wurden am 2026-12-15 direkt erfragt (AskUserQuestion), kein REQ-Artefakt nötig.
- Freigabe: standing authorisation 2026-12-15 („Ja, durchziehen“) bis Merge und Issue-Schließung.

## Scope

Erledigt (nicht Teil dieses Laufs): §1 by design (UI-NFR-005 R-024/R-026), §2 und §3 durch PR #3292 (Issue-Kommentar des Owners).

| § | Entscheidung (Betreiber 2026-12-15) | Befund (established) |
|---|---|---|
| 4 | Staffelanbau bleibt **Experte** | `fieldConfigs.ts` `'/durchlaeufe/succession-plans': 'expert'`, Modul `runs` expert (`moduleCatalog.ts:163`). Spec führt die Zeile nicht. |
| 5 | „Gießvorgänge“ **umbenennen** | Nav-Label `nav.wateringEvents` = „Gießvorgänge“ (`i18n/locales/de/core.json:348`), Route = `WateringEventListPage` (REQ-014 Tankmanagement). Doku nennt den Menüpunkt in `docs/de/user-guide/watering-log.md:19-20`. |
| 6 | **Spec gilt** | REQ-021 §3.3 Tabelle + Sektionstabelle: `/standorte/sites` und Sektion Standorte = Einsteiger. Code: `fieldConfigs.ts` `'/standorte/sites': 'intermediate'`, `navSectionConfig.standorte: 'intermediate'`. |

Out of scope: `MobileCard`-Accessible-Name ohne Leerzeichen (low, eigener Punkt aus #3292).

## Work packages

| id | Problem | Akzeptanz | Dateien | Spezialist | deps |
|---|---|---|---|---|---|
| WP1 | Standorte für Einsteiger sichtbar (§6) | `/standorte/sites` und Sektion `standorte` auf `beginner`; die übrigen Einträge der Sektion (Substrate, Tanks, Gießvorgänge) bleiben expert; Sidebar-Test für Einsteiger zeigt Standorte | `src/frontend/src/config/fieldConfigs.ts`, `src/frontend/src/test/layouts/Sidebar.test.tsx` | fullstack-developer (Projekt-Agent) | – |
| WP2 | Label eindeutig (§5) | `nav.wateringEvents` DE „Tank-Gießvorgänge“, EN „Tank watering events“; Entity-Labels (`entities.*`) unverändert; Doku DE/EN nennt den neuen Namen | `i18n/locales/{de,en}/core.json` (nur `nav`), `docs/{de,en}/user-guide/watering-log.md` | fullstack-developer | – |
| WP3 | Spec an Code angleichen + Klassenguard (§4/§6) | REQ-021 §3.3 Referenztabelle führt jeden Pfad aus `navItemConfig` mit dem Code-Level (inkl. Staffelanbau expert mit Begründung „Modul `runs`“, Gießvorgänge/Düngeereignisse expert als Legacy); Sektionstabelle deckt `navSectionConfig`; REQ-042-Abweichungen gemessen und angeglichen; Changelog-Zeile; Guard-Test vergleicht Tabelle ↔ `navItemConfig`/`navSectionConfig` und ist rot bei Abweichung | `spec/req/REQ-021_UI-Erfahrungsstufen.md`, `spec/req/REQ-042_*.md`, neuer Guard unter `src/frontend/src/test/guards/` | fullstack-developer | WP1 |

## Risiken

- Einsteiger sehen jetzt die Sektion Standorte; `garden_planner` (beginner) wird dadurch erst erreichbar — gewollt (REQ-042 §1.3).
- Guard parst Markdown — muss robust gegen Zeilen ohne Pfad sein.

## Findings

| Quelle | Befund | Triage | Head-SHA |
|---|---|---|---|
