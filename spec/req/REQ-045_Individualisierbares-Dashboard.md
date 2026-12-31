# Spezifikation: REQ-045 - Individualisierbares Dashboard

```yaml
ID: REQ-045
Titel: Individualisierbares Dashboard & Widget-Personalisierung
Kategorie: Visualisierung / Benutzerführung
Fokus: Frontend (mit Backend-Persistenz)
Technologie: FastAPI, React 19, ArangoDB, react-grid-layout (lazy), MUI 7, Redux Toolkit, TanStack Query
Status: Entwurf
Version: 2.4 (Dashboard-Vorlagen, F-53; Tank-Übersicht, F-54); 2.3 (Einstellungen der Pflege-Widgets, F-24); 2.2 (Dashboard-Modell v3 und Verwaltung: mehrere Dashboards mit Ansichten je Nutzer und Mandant, gemeinsamer Widget-Katalog)
Abhängigkeit: REQ-009 (Dashboard-Widget-Katalog & Datenquellen — SSOT), REQ-021 (Erfahrungsstufen), REQ-042 (Modulare Feature-Sichtbarkeit), REQ-024 (Multi-Tenant/Permission-Matrix), REQ-027 (Light-Modus), REQ-020 (Onboarding), REQ-022 (Pflegeerinnerungen), REQ-031 (KI-Daily-Tip), UI-NFR-001 (Responsive), UI-NFR-002 (Barrierefreiheit), UI-NFR-003 (Bundle-Budget), UI-NFR-012 (PWA-Offline), UI-NFR-019 (Kiosk-Modus), NFR-007 (Performance)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 2.4 | 2026-12-31 | **Dashboard-Vorlagen (F-53) und Tank-Übersicht (F-54), #3141.** Neuer §3.11: fünf Vorlagen im Dialog zum Anlegen, als Teil des gemeinsamen Katalogs. §3.1: `shown_at_every_level` je Widget-Instanz. §3.3: `daily_tip` ist nicht verfügbar, wenn die Installation oder der Garten KI ausgeschaltet hat (`dashboard.gate.aiOff`). §3.3a: neues Merkmal `shows_data`; `tank_status` braucht kein Smart Home mehr und hat die Einstellung `only_conspicuous`. |
| 2.3 | 2026-12-31 | **Einstellungen der Pflege-Widgets (F-24, Epic #2502).** §3.3a: neuer Typ `boolean` sowie `choices`, `default` und `format: location`; Einstellungen für `tasks_today`, `care_reminders` und `active_plants_summary`. §3.2: Diese drei Widgets laden je Instanz selbst (REQ-009 §1.8). §3.5: `plant_grid` ab „Einsteiger“ im Standard. |
| 2.2 | 2026-12-30 | **Dashboards und Ansichten verwalten (F-23, Epic #2502; Betreiberentscheidungen vom 2026-12-30).** Anlegen, Umbenennen, Duplizieren, Sortieren, Löschen und Zurücksetzen auf jeder Breite, höchstens 10 Dashboards je Mandant und 10 Ansichten je Dashboard (§2.1, §3.2); jede Ansicht hat eine eigene Adresse, eine unbekannte ist 404 (§3.10). Aus dem Light-Modus wandern **alle** lokalen Dashboards ins Konto, auch neben schon vorhandene (§3.7, bisher „der Server gewinnt“). Widgets kommen ab 600 px aus einem Katalog auf dem Dashboard, auch mehrfach; die Einstellungssektion ist ab 600 px nur noch ein Link und bearbeitet darunter die Ansicht, aus der sie geöffnet wurde (§3.8). |
| 2.1 | 2026-12-30 | **Mandantenwechsel, Übernahme und Reste (F-22, Epic #2502).** §3.7: Das lokale Dashboard wartet auf eine offene Übernahme des früheren Light-Modus-Gartens und wandert in den übernommenen Garten; es wird nie vor der Bestätigung des Servers gelöscht. Jeder Wechsel des aktiven Mandanten verwirft die geladenen Dashboards, und ein Speichern nennt seine Ansicht. §3.8: Eine Bearbeitungssitzung endet mit einem Hinweis, wenn der Garten wechselt. §4.1: Ein Rest einer beendeten Mitgliedschaft steht in der Datenauskunft und wird beim erneuten Beitritt gelöscht. |
| 2.0 | 2026-12-30 | **Dashboard-Modell v3 (F-22, Epic #2502).** Dashboards gehören einem Nutzer **in einem Mandanten** und liegen in der neuen Collection `dashboards` (§2, bisher „keine neuen Collections"): Dashboard → Ansichten → Layout. Das bisherige `dashboard_layout` an der `UserPreference` wird beim Lesen als erstes Dashboard abgeleitet und erst beim ersten Schreiben übernommen; es bleibt unverändert stehen (§2.2). Neue Endpunkte `…/dashboards` mit Revisionsprüfung je Ansicht (§3.2). **Ein** Widget-Katalog für Frontend und Backend samt Einstellungsschema; ungültige Einstellungen eines bekannten Widgets sind 422 (§3.3a). Unbekannte und modul-ausgeblendete Widgets bleiben beim Speichern erhalten und lassen sich im Bearbeiten-Modus bzw. in der Einstellungssektion entfernen (§3.6, Szenarien 3/5). Jedes Mitglied, auch mit Leserechten, verwaltet seine eigenen Dashboards; API-Schlüssel sind ausgeschlossen (§4). Lebenszyklus: nicht im Mandanten-Archiv, gelöscht mit Mandant, Mitgliedschaft und Konto, Teil der Datenauskunft (§4.1). Betreiberentscheidungen 2026-11-17 und 2026-12-25. |
| 1.5 | 2026-12-26 | **Bearbeiten-Modus: Sitzung endet nur durch den Nutzer oder nach erfolgreichem Speichern (§3.8).** Der Widget-Inhalt ist im Bearbeiten-Modus inert — eigene Schaltflächen und Links eines Widgets sind weder anklickbar noch per Tab erreichbar; Kebab-Menü und Größen-Griff bleiben bedienbar (Betreiberentscheidung 2026-12-26, #3375). „Speichern" beendet die Sitzung erst, wenn das Layout gespeichert ist; schlägt das Speichern fehl, bleiben Arbeitskopie und ungespeicherter Zustand erhalten, eine Fehlermeldung erscheint, und der optimistisch gesetzte Store-Wert wird zurückgenommen (UI-NFR-008 R-009, #3371). |
| 1.2 | 2026-07-04 | **Scope-Erweiterung + Review-Nachschärfung.** Pro-Breakpoint-Layouts (getrennt Desktop/Tablet/Mobile) von Phase 2 nach **v1** gezogen → Datenmodell auf `schema_version 2` umgestellt: `widgets` (welche + Config, breakpoint-unabhängig) getrennt von `placements` pro Breakpoint (`lg`/`md`/`sm`). Discoverability-Findings U-004 (Deep-Link von `/dashboard` → Einstellungen) + U-005 (First-Use-Coachmark) in v1 aufgenommen. Neue UI-NFR-Regeln referenziert: UI-NFR-002 R-024..R-027 (Drag-and-Drop-Alternativen / Meaningful Sequence dynamischer Grids), UI-NFR-003 R-028 (route-spezifisches Bundle-Budget). |
| 1.1 | 2026-07-04 | **Frontend-Design-Review eingearbeitet** (`spec/analysis/req-045-frontend-design-review.md`): K-001 Read-Only-Rendering von `react-grid-layout` entkoppelt (reines CSS-Grid; DnD-Library erst im Bearbeiten-Modus lazy) — löst den Bundle-Budget-Selbstwiderspruch. K-002 Touch-Targets auf **48 px** (UI-NFR-001 R-011) korrigiert. Neu: DOM-Order-Regel `(y, x)` (U-002), Empty-State bei 0 Widgets (U-003), tastaturbedienbares Kebab-Menü im Bearbeiten-Modus (U-001), Resize-Handle-Hit-Area 48 px (U-006), `prefers-reduced-motion` (O-003). Offen (Issue #368): U-004/U-005 Discoverability, O-001 Parallel-Load, neue UI-NFR-Regeln. |
| 1.0 | 2026-07-04 | Erstfassung. Realisiert die in **REQ-009 v2.1 §6 als „Phase 2" geparkten** Punkte *Drag-and-Drop-Widget-Anordnung* und *per-User-Layout* als eigene Personalisierungs-Schicht. REQ-009 bleibt Single Source of Truth für Widget-Datenquellen, Polling-Intervalle und Aggregation; REQ-045 ergänzt jeden Widget-Typ um Layout-Metadaten und spezifiziert die nutzerindividuelle Konfiguration in den Einstellungen. |

## 1. Business Case

**User Story:** „Als Nutzer möchte ich meine Startseite selbst gestalten — die Kacheln auswählen, die für *mich* zählen, sie anordnen und in der Größe anpassen —, damit ich beim Öffnen der App genau das sehe, was ich täglich brauche. Die Auswahl treffe ich in den Einstellungen, das Ergebnis wird für mich dauerhaft gespeichert."

**Beschreibung:**
REQ-009 liefert einen reichen Katalog an Dashboard-Widgets, legt aber in v2.1 (Konsolidierung W-020) bewusst ein **festes Layout pro Erfahrungsstufe** fest und verschiebt die freie, nutzerindividuelle Anordnung auf Phase 2. REQ-045 hebt genau diese Beschränkung auf: Jeder Nutzer stellt sich sein Dashboard aus dem verfügbaren Widget-Katalog **selbst zusammen**, ordnet die Widgets per Drag-and-Drop an, passt ihre Größe an und konfiguriert einzelne Widgets (z.B. Standort- oder Zeitraum-Bezug). Die Konfiguration ist als eigener **Tab in den Einstellungen** verankert; das Ergebnis wird pro Nutzer (und pro Tenant, REQ-024) persistiert.

**Design-Prinzipien:**

- **Bearbeitet wird auf dem Dashboard (v2.2):** Dashboards und Ansichten verwaltet man auf jeder Breite direkt dort. Widgets fügt man ab 600 px im „Bearbeiten"-Modus hinzu und ordnet sie dort an, per Ziehen oder gleichwertig über Menü und Tastatur (UI-NFR-002).
- **Einstellungssektion für das Smartphone:** Unter 600 px gibt es keinen „Bearbeiten"-Modus; Hinzufügen, Entfernen, Konfigurieren, Zurücksetzen, Reihenfolge und Größe leben dort in `Einstellungen → Dashboard`. Beide Flächen schreiben dieselbe Ansicht.
- **Sinnvoller Default statt leerer Startseite:** Ohne gespeichertes Layout leitet das System aus Erfahrungsstufe (REQ-021) + Modul-Sichtbarkeit (REQ-042) ein Default-Layout ab. Personalisierung ist rein **additiv/überschreibend** — genau wie `module_visibility` (REQ-042).
- **Katalog-getrieben:** Verfügbare Widgets stammen aus einem deklarativen Katalog (`dashboardWidgetCatalog`, Frontend) mit Backend-Gegenstück — analog zum bewährten `moduleCatalog ↔ KNOWN_MODULE_KEYS`-Muster (REQ-042). Neue Widgets werden durch einen Katalog-Eintrag registriert, nicht durch Code an der Seite.
- **Respektiert bestehende Sichtbarkeits-Gates:** Ein Widget ist nur wählbar/darstellbar, wenn sein zugrundeliegendes Modul sichtbar (REQ-042), im Tenant erlaubt (REQ-024) und im aktuellen Modus verfügbar ist (Light-Modus REQ-027).

**Abgrenzung:**

- **REQ-009** definiert *welche* Widgets es gibt, *woher* ihre Daten kommen (AQL/Aggregation), *wie oft* gepollt wird und die Widget-*Semantik*. REQ-045 ändert daran nichts, sondern ergänzt Layout-Metadaten und die Personalisierung.
- **UI-NFR-019 (Kiosk):** Das Kiosk-Dashboard unter `/kiosk` bleibt ein festes, kuratiertes Layout und ist **nicht** Gegenstand der Personalisierung. REQ-045 gilt für das Standard-Office-Dashboard unter `/dashboard`.
- **REQ-042 (`module_visibility`)** steuert die *Navigations-/Modul-Sichtbarkeit* (Menüpunkte, Deep-Links). REQ-045 steuert die *Widgets auf der Startseite*. Beide teilen das Muster, sind aber getrennte Zustände.

### 1.1 Scope-Abgrenzung v1 / Phase 2

| Fähigkeit | v1-Scope | Phase 2 |
|-----------|----------|---------|
| Widget hinzufügen/entfernen (aus Katalog) | ✅ | — |
| Reihenfolge ändern (Drag-and-Drop) | ✅ | — |
| Barrierefreie Reihenfolge/Größe (Buttons in Settings) | ✅ | — |
| Widget-Größe ändern (Resize innerhalb min/max) | ✅ | — |
| Per-Widget-Konfiguration (z.B. Standort, Zeitraum) | ✅ (für Widgets mit `config_schema`) | — |
| Zurücksetzen auf Erfahrungsstufen-Default | ✅ | — |
| Persistenz pro Nutzer & Tenant (+ Light-Modus localStorage) | ✅ | — |
| Modell für mehrere Dashboards mit Ansichten, je Nutzer und Mandant | ✅ (v2.0, §2) | — |
| **Pro-Breakpoint-Layouts (getrennt Desktop/Tablet/Mobile)** | ✅ (v1.2; `placements` je Breakpoint, fehlender Breakpoint aus `lg` abgeleitet) | — |
| **Discoverability: Deep-Link `/dashboard` → Einstellungen (U-004)** | ✅ (v1.2) | — |
| **Discoverability: einmaliger First-Use-Coachmark (U-005)** | ✅ (v1.2) | — |
| Dashboards und Ansichten anlegen, umbenennen, duplizieren, sortieren, löschen, zurücksetzen (bis zu 10 je Mandant bzw. Dashboard) | ✅ (v2.2, F-23) | — |
| Dashboard aus einer thematischen Vorlage anlegen | ✅ (v2.4, F-53, §3.11) | — |
| Dashboards teilen / als Tenant-Default publizieren | — | ✅ |
| Custom-Widgets via Plugin-API | — | ✅ (REQ-009 Phase 2) |
| WebSocket-Live-Deltas | — | ✅ (REQ-009 Phase 2) |

## 2. ArangoDB-Modellierung

Dashboards liegen seit v2.0 in der Collection **`dashboards`**: ein Dokument je Dashboard, gebunden an
`tenant_key` **und** `user_key`. Kanten gibt es keine. Das frühere Feld `dashboard_layout` an der
`UserPreference` (ein Layout je Nutzer, in allen Mandanten gleich) ist nur noch die Quelle der Übernahme (§2.2).

### 2.1 Dokument in `dashboards`

```jsonc
{
  "_key": "…",
  "tenant_key": "…",
  "user_key": "…",
  "schema_version": 3,
  "name": null,                  // null => die Oberfläche zeigt eine übersetzte Vorgabe
  "order": 0,
  "is_default": true,
  "views": [                     // mindestens eine; die Reihenfolge der Liste ist die Reihenfolge der Ansichten
    {
      "view_id": "view-1",       // eindeutig innerhalb des Dashboards
      "name": null,
      "revision": 4,             // zählt bei jedem Schreiben dieser Ansicht um 1 hoch (§3.2)
      "layout": {                // null => Default der Erfahrungsstufe (§3.5)
        "schema_version": 2,
        "widgets": [
          { "instance_id": "w-8f3c…", "widget_key": "tasks_today", "config": {} }
        ],
        "placements": {
          // lg = Desktop ≥1200px (12 cols), md = Tablet 600–1199px (8 cols), sm = Mobile <600px (4 cols)
          "lg": [ { "instance_id": "w-8f3c…", "x": 0, "y": 0, "w": 4, "h": 4 } ]
        }
      }
    }
  ]
}
```

**Semantik:**

- `layout == null` → das Frontend rendert das aus `experience_level` abgeleitete Default (§3.5). `null` bleibt
  `null`, auch wenn das Dashboard gespeichert ist, und folgt damit weiter der Erfahrungsstufe.
- **`widgets`** ist die **vollständige** Widget-Liste der Ansicht, breakpoint-unabhängig (kein Delta). Mehrere
  Instanzen desselben `widget_key` sind zulässig.
- **`placements`** hält je Breakpoint (`lg`/`md`/`sm`) die *Positionen*; ein fehlender Breakpoint wird aus `lg`
  abgeleitet.
- Grenzen gegen übergroße Dokumente: höchstens 100 Widgets je Ansicht, `config` je Widget höchstens 4096 Zeichen
  JSON.
- **Fachliche Grenzen (v2.2):** höchstens **10 Dashboards** je Nutzer und Mandant, höchstens **10 Ansichten** je
  Dashboard, mindestens je eines. Der Server erzwingt sie auch bei gleichzeitigen Anfragen (§3.2).
- **Namen:** 1 bis 60 Zeichen ohne Leerraum am Rand; doppelte sind erlaubt. `null` heißt „nicht benannt", die
  Oberfläche zeigt eine übersetzte Vorgabe.
- **Standard:** Es gilt das erste Dashboard mit `is_default`, ohne ein solches das erste. Ein fehlender Standard ist
  damit kein Fehler.
- Eine **Ansicht** zurücksetzen = ihr `layout` auf `null` setzen. Ein **Dashboard** zurücksetzen = die erste Ansicht
  zurücksetzen und die übrigen löschen; der Name des Dashboards bleibt.

### 2.2 Übernahme des bisherigen Layouts (lazy)

- **Lesen schreibt nicht (#1461).** Hat der Nutzer im Mandanten noch kein Dashboard, leitet der Server beim Lesen
  genau eines ab: `is_default`, eine Ansicht `view-1` mit `revision: 0`, `layout` = das bisherige
  `UserPreference.dashboard_layout` (auch `null`). Sein `_key` ist aus Mandant und Nutzer berechnet und ändert sich
  mit dem Speichern nicht.
- **Der erste Schreibvorgang speichert es.** Zwei gleichzeitige erste Schreibvorgänge treffen denselben `_key`; der
  zweite wird wie jeder andere Konflikt behandelt (§3.2).
- **Auch das Verwalten speichert es zuerst (v2.2).** Legt der Nutzer ein zweites Dashboard an, bevor das abgeleitete
  gespeichert ist, werden beide in derselben Transaktion gespeichert. Sonst verschwände das bisherige Layout, sobald
  irgendein Dashboard existiert.
- Ein Nutzer in mehreren Mandanten übernimmt sein bisheriges Layout in jeden; danach entwickeln sie sich getrennt.
- **Das alte Feld bleibt stehen.** Es wird weder gelöscht noch mitgeschrieben: Ein älterer Client und eine auf die
  Vorversion zurückgesetzte Installation arbeiten mit dem Stand vor der Übernahme weiter. Mitschreiben würde die
  Änderung aus einem Mandanten in die noch nicht übernommenen Mandanten tragen. Was ein alter Client in das Feld
  schreibt, wirkt nur in Mandanten ohne gespeichertes Dashboard.
- **v1 → v2 des Layouts:** Ein Alt-Layout mit `columns` + `widgets[].x/y/w/h` wird beim Laden als `lg`-Placement
  gelesen (tolerant).

## 3. Technische Umsetzung

### 3.1 Backend — Datenmodell & Validierung (Pydantic v2)

Das Layout einer Ansicht ist das Modell `DashboardLayout` aus `app/domain/models/user_preference.py`; `UserDashboard`
und `DashboardView` (§2.1) liegen in `app/domain/models/user_dashboard.py`:

```python
from uuid import uuid4
from pydantic import BaseModel, Field, field_validator, model_validator

DASHBOARD_LAYOUT_SCHEMA_VERSION = 2
# Grid-Spalten je Breakpoint (UI-NFR-001): Desktop / Tablet / Mobile.
GRID_COLS_BY_BREAKPOINT: dict[str, int] = {"lg": 12, "md": 8, "sm": 4}
GRID_MAX_COLUMNS = 12


class DashboardWidgetInstance(BaseModel):
    """Welches Widget (+ Config) — breakpoint-unabhängig (REQ-045)."""

    instance_id: str = Field(default_factory=lambda: f"w-{uuid4().hex[:12]}")
    widget_key: str
    config: dict[str, object] = Field(default_factory=dict)
    shown_at_every_level: bool = False  # aus einer Vorlage gewählt: die Stufe blendet es nicht aus (§3.11)


class WidgetPlacement(BaseModel):
    """Position/Größe einer Widget-Instanz in einem Breakpoint-Grid (REQ-045).

    `w` wird clientseitig auf die Spaltenzahl des jeweiligen Breakpoints
    geklammert (react-grid-layout); das Modell erlaubt bis zum lg-Maximum.
    """

    instance_id: str
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1, le=GRID_MAX_COLUMNS)
    h: int = Field(ge=1, le=24)


class DashboardLayout(BaseModel):
    """Personalisiertes Dashboard-Layout eines Nutzers (REQ-045).

    Set-Semantik: enthält die vollständige Widget-Liste der Ansicht. Ein
    unbekannter `widget_key` bleibt erhalten (v2.0, §3.6).
    Positionen liegen je Breakpoint in `placements`; ein fehlender Breakpoint
    wird clientseitig aus `lg` abgeleitet.
    """

    schema_version: int = DASHBOARD_LAYOUT_SCHEMA_VERSION
    widgets: list[DashboardWidgetInstance] = Field(default_factory=list)
    placements: dict[str, list[WidgetPlacement]] = Field(default_factory=dict)

    @field_validator("widgets")
    @classmethod
    def _unique_instance_ids(
        cls, widgets: list[DashboardWidgetInstance]
    ) -> list[DashboardWidgetInstance]:
        ids = [w.instance_id for w in widgets]
        if len(ids) != len(set(ids)):
            raise ValueError("instance_id-Werte im Dashboard-Layout müssen eindeutig sein")
        return widgets

    @model_validator(mode="after")
    def _placements_are_consistent(self) -> "DashboardLayout":
        known = {w.instance_id for w in self.widgets}
        for breakpoint, places in self.placements.items():
            if breakpoint not in GRID_COLS_BY_BREAKPOINT:
                raise ValueError(f"unbekannter Breakpoint: {breakpoint}")
            for placement in places:
                if placement.instance_id not in known:
                    raise ValueError(
                        f"placement referenziert unbekannte instance_id: {placement.instance_id}"
                    )
        return self
```

An `UserPreference` wird ergänzt:

```python
class UserPreference(BaseModel):
    # … bestehende Felder (experience_level, theme, module_visibility, …) …
    dashboard_layout: DashboardLayout | None = None
```

`UserPreference.dashboard_layout` bleibt für ältere Clients unverändert beschreibbar: Nur dieser Weg verwirft
unbekannte `widget_key`s weiterhin (Warn-Log), damit sich an der bestehenden Schnittstelle nichts ändert.

**Unbekannte Widgets im Modell v3** werden nicht verworfen. Der Server kennt ihr Schema nicht und prüft ihre
`config` nur auf die Größe (§2.1).

> **Hinweis (Nicht-Ziel):** Das Backend prüft `x/y/w/h` nur auf Wertebereiche (Pydantic-Constraints),
> **nicht** auf Überlappungsfreiheit. Ein kollisionsfreies, aufgeräumtes Layout ist Verantwortung des
> Clients (react-grid-layout „compact"). Der Server speichert as-is.

### 3.2 Backend — API

| Methode | Pfad (`/api/v1/t/{tenant_slug}` +) | Zweck |
|---------|------|-------|
| `GET` | `/dashboards` | eigene Dashboards im Mandanten, sortiert nach `order`; ohne gespeichertes das abgeleitete (§2.2) |
| `PATCH` | `/dashboards/{key}/views/{view_id}` | Layout **einer** Ansicht schreiben: `{ "base_revision": int, "layout": DashboardLayout \| null }`; Antwort ist das Dashboard |
| `POST` | `/dashboards` | Dashboard anlegen: `{ "name", "views": [{ "name", "layout" }] }` oder als Kopie `{ "name", "copy_of" }`; **201** mit dem neuen Dashboard, es steht an letzter Stelle. `replace_untouched: true` (für die Übernahme, §3.7): Ist das einzige vorhandene Dashboard nie geändert worden, tritt das neue an seine Stelle |
| `PATCH` | `/dashboards/{key}` | `{ "name"?, "is_default"?: true, "views"?: [{ "view_id", "name" }] }`: umbenennen, als Standard festlegen, Ansichten umbenennen und sortieren |
| `PUT` | `/dashboards/order` | `{ "keys": [...] }`: Dashboards sortieren; Antwort ist die Liste |
| `DELETE` | `/dashboards/{key}` | Dashboard löschen (**204**); war es der Standard, wird das erste verbleibende zum Standard |
| `POST` | `/dashboards/{key}/reset` | Dashboard zurücksetzen (§2.1) |
| `POST` | `/dashboards/{key}/views` | Ansicht anlegen: `{ "name", "layout" }` oder als Kopie `{ "name", "copy_of" }`; **201** mit dem Dashboard, die neue Ansicht ist die letzte |
| `DELETE` | `/dashboards/{key}/views/{view_id}` | Ansicht löschen; Antwort ist das Dashboard |
| `GET` | `/dashboard/widgets/catalog` | verfügbarer Widget-Katalog des aktuellen Nutzers (§3.3) |
| `GET`/`PATCH` | `/user-preferences` | unverändert; `dashboard_layout` nur noch für ältere Clients (§2.2) |

**Verwalten (v2.2, F-23).**

- **Womit ein Dashboard beginnt, entscheidet der Client** und schickt die Ansichten mit: leer (Layout ohne Widgets) oder
  eine Kopie des Standards der Erfahrungsstufe (§3.5) oder eine Vorlage (§3.11), ohne weiteren Endpunkt. Eine
  Kopie des Standards ist fest; erst nach dem Zurücksetzen folgt die Ansicht wieder der Erfahrungsstufe.
- Kopien bekommen neue Ansichts-Kennungen und sind vom Original unabhängig.
- **422** mit eigenem Code: `DASHBOARD_LIMIT_REACHED`, `DASHBOARD_VIEW_LIMIT_REACHED`, `LAST_DASHBOARD` und
  `LAST_DASHBOARD_VIEW` (das letzte lässt sich nur zurücksetzen).
- **409** `DASHBOARD_STRUCTURE_CONFLICT`, wenn die Liste beim Sortieren oder Umbenennen nicht genau die gespeicherten
  Dashboards bzw. Ansichten nennt: Dann wurde inzwischen woanders etwas angelegt oder gelöscht.
- **Alle Regeln über mehrere Dashboards gelten auch gleichzeitig.** Jede Verwaltung liest die Dashboards des Nutzers im
  Mandanten, prüft und schreibt in einer Transaktion mit exklusiver Sperre auf `dashboards`. Zwei gleichzeitige
  Löschungen lassen eines übrig, zwei gleichzeitige Anlagen überschreiten die Grenze nicht.

**Zwei Geräte, eine Ansicht (Revisionsprüfung).** Der Client schickt mit `base_revision` die Revision, auf der seine
Änderung beruht. Stimmt sie nicht mit der gespeicherten überein, antwortet der Server **409**
`DASHBOARD_REVISION_CONFLICT` mit `details[0].current_revision` und schreibt nichts. Prüfung und Schreiben sind eine
Anweisung; geschrieben werden nur `layout` und `revision` dieser Ansicht (und `updated_at`), so dass eine gleichzeitige
Änderung an einer anderen Ansicht oder am Namen bestehen bleibt. Die Oberfläche meldet den Konflikt, lädt den
gespeicherten Stand nach und überschreibt ihn nie ungefragt: Im Bearbeiten-Modus bleibt die Arbeitskopie erhalten, und
der Nutzer entscheidet zwischen „Trotzdem speichern" und „Abbrechen"; in der Einstellungssektion erscheint der
gespeicherte Stand. Mehrere schnelle Änderungen desselben Clients laufen nacheinander und sind kein Konflikt.

Ein fremdes Dashboard — anderer Nutzer oder anderer Mandant — und eine unbekannte Ansicht sind **404**.

**Datenquelle der Widget-Inhalte:** REQ-045 fügt **keine** eigenen Datenendpunkte hinzu. Widget-Inhalte
kommen aus REQ-009: dem Aggregations-Endpunkt `GET …/dashboard/aggregated?widgets=<keys>` (Initial-Load)
und den per-Widget-Polls (REQ-009 §1.5). REQ-045 verlangt, dass `aggregated` die **aktiven Widget-Keys
des Nutzers** akzeptiert und nur deren Payloads liefert (N+1-Vermeidung). Ausnahme sind die Widgets aus REQ-009 §1.8:
Ihre Einstellungen gelten je Instanz, deshalb lädt jede Instanz selbst.

### 3.3 Backend — Widget-Katalog-Endpunkt (server-autoritative Verfügbarkeit)

Ob ein Widget für einen Nutzer *verfügbar* ist, hängt von serverseitigen Gates ab (Permission-Matrix
REQ-024, Modul-Sichtbarkeit REQ-042, Light-Modus REQ-027). Damit das Frontend nicht raten muss, liefert
`GET …/dashboard/widgets/catalog` die für den aufrufenden Nutzer **erlaubten** Widget-Keys plus
statische Metadaten:

```python
class DashboardWidgetCatalogEntry(BaseModel):
    widget_key: str
    category: str                 # Gruppierung im Settings-Tab
    default_level: ExperienceLevel  # REQ-021 — ab welcher Stufe im Default
    default_size: dict[str, int]  # {"w": 4, "h": 4}
    min_size: dict[str, int]
    max_size: dict[str, int]
    required_module: str | None   # ModuleKey (REQ-042); None = an Core gebunden
    available: bool               # False, wenn durch Gates gesperrt (Anzeige ausgegraut)
    unavailable_reason: str | None  # i18n-Key, z.B. "dashboard.gate.moduleHidden"
```

Regeln für `available`:

- `False`, wenn `required_module` per `module_visibility` **disabled** ist (REQ-042).
- `False`, wenn dem Nutzer die Lese-Permission für die Widget-Datenquelle fehlt (REQ-024).
- `False`, wenn das Widget im Light-Modus gefiltert ist (z.B. `community_activity`, REQ-027 §2.1).
- `daily_tip` nur `available`, wenn KI-Features aktiv sind (REQ-031 / Light-Modus-Whitelist REQ-027): Gründe
  `dashboard.gate.aiDisabled` im Light-Modus und `dashboard.gate.aiOff`, wenn die Installation oder der Garten KI
  ausgeschaltet hat (v2.4; bisher galt das Widget dann als verfügbar und blieb leer).

Nicht verfügbare Widgets erscheinen im Settings-Tab **ausgegraut mit Begründung** (nicht unsichtbar) und
werden beim Rendern des Dashboards übersprungen (kein leerer Container) — analog `ModuleGuard` (REQ-042).

### 3.3a Ein Katalog für Frontend und Backend (v2.0)

`src/frontend/src/contracts/dashboard-widgets.json` ist die eine Quelle für die Metadaten jedes Widgets: `category`,
`default_level`, `default_size`, `min_size`, `max_size`, `required_module`, `requires_smart_home`, `light_gated`,
`requires_ai`, `shows_data` (seit v2.4: das Widget hat eine Datenquelle und zeigt nicht „In Vorbereitung") und
`config_schema`. Das Frontend liest die Datei zur Laufzeit; das Backend-Image enthält das Frontend
nicht, deshalb führt `dashboard_widget_catalog.py` dieselben Werte, und ein Contract-Test vergleicht **alle** Felder.

`config_schema` ordnet jedem Einstellungsnamen einen Typ zu: `string` (mit `max_length`), `integer` (mit `minimum`
und `maximum`) oder `boolean`. `choices` nennt die einzigen erlaubten Werte, `default` den Wert, der ohne Einstellung
gilt, `format: location` den Schlüssel eines Standorts, den der Dialog zur Auswahl anbietet. Ob es den Standort noch
gibt, prüft das Speichern nicht: Ein gelöschter Standort würde sonst jedes weitere Speichern der Ansicht blockieren.
Alle Einstellungen sind optional; ein leeres Schema heißt „keine Einstellungen" (`hasConfig` folgt
daraus).

| Widget | Einstellung | Regel |
|--------|-------------|-------|
| `weather_forecast` | `location` | Text, höchstens 200 Zeichen |
| `harvest_forecast` | `timeframe_days` | ganze Zahl, 1–365 |
| `tasks_today` | `location_key` | Standort |
| `tasks_today` | `limit` | ganze Zahl, 1–20 (Standard 5) |
| `tasks_today` | `include_overdue` | ja/nein (Standard ja) |
| `care_reminders` | `location_key` | Standort |
| `care_reminders` | `reminder_type` | `watering`, `fertilizing` oder `repotting` (ohne: alle drei) |
| `care_reminders` | `range_days` | 0, 3 oder 7 (Standard 3) |
| `active_plants_summary` | `group_by` | `phase` oder `location` (Standard `phase`) |
| `tank_status` | `only_conspicuous` | ja/nein (Standard nein) |

- **Schreiben:** Eine unbekannte Einstellung oder ein Wert außerhalb des Schemas ist bei einem bekannten Widget
  **422** mit dem Feld `layout.widgets[i].config.<name>`. Der Konfigurations-Dialog prüft gegen dasselbe Schema und
  lässt einen ungültigen Wert nicht speichern; ein geleertes Feld entfernt die Einstellung.
- **Lesen:** Eine gespeicherte Einstellung, die dem Schema nicht (mehr) entspricht — das alte Layout wurde nie
  geprüft —, lässt der Server in der Antwort weg. Sonst würde ein Altwert jedes weitere Speichern der Ansicht mit 422
  blockieren.

Bereinigte Abweichungen: `quick_actions` hat die Höhe 4, `care_reminders` hängt am Modul `tasks`,
`winter_protection` am Modul `overwintering`; eine Smart-Home-Bindung (`requires_smart_home`) steht im
Katalog. Der Server wertet sie nicht in `available` aus, weil die Oberfläche den Schalter sofort anwendet und die Antwort
je Sitzung nur einmal geladen wird. Seit v2.4 trägt sie kein Widget mehr: `tank_status` braucht nur das Modul „Tanks"
(Betreiberentscheidung 2026-12-26); die Regel bleibt für kommende Sensor-Widgets.

### 3.4 Frontend — Widget-Katalog & Registry

Neue Datei `src/frontend/src/config/dashboardWidgetCatalog.ts` (deklarativ, analog `moduleCatalog.ts`):

```ts
import type { ExperienceLevel } from '@/api/types';
import type { ModuleKey } from '@/config/moduleCatalog';

export type WidgetKey =
  | 'quick_actions' | 'active_plants_summary' | 'tasks_today' | 'care_reminders'
  | 'daily_tip' | 'weather_forecast' | 'onboarding_progress' | 'winter_protection'
  | 'ipm_alerts' | 'harvest_forecast' | 'next_calendar_events' | 'community_activity'
  | 'sensor_live' | 'tank_status' | 'phase_timeline' | 'vpd_gauge' | 'plant_grid';

export interface WidgetSize { w: number; h: number }

export interface DashboardWidgetDefinition {
  key: WidgetKey;
  labelKey: string;          // z.B. 'dashboard.widgets.tasks_today.label'
  descriptionKey: string;    // Erklärtext im Settings-Tab (UI-NFR-011)
  category: string;          // Gruppierung im Settings-Tab
  defaultLevel: ExperienceLevel;  // REQ-021 — Default-Set
  defaultSize: WidgetSize;
  minSize: WidgetSize;
  maxSize: WidgetSize;
  requiredModule: ModuleKey | null;  // gated via REQ-042; null = Core
  hasConfig: boolean;        // true → Config-Dialog im Settings-Tab
}
```

Zusätzlich eine **Registry** (`src/frontend/src/components/dashboard/widgetRegistry.ts`), die jedem
`WidgetKey` eine **lazy** geladene React-Komponente zuordnet (Bundle-Budget UI-NFR-003, §5). Das bereits
existierende `WinterProtectionWidget` wird als erster Registry-Eintrag (`winter_protection`) geführt; die
bisher hart in `DashboardPage.tsx` verdrahteten QuickActions werden zum Widget `quick_actions`.

### 3.5 Frontend — Default-Layout-Ableitung (REQ-021)

`DEFAULT_DASHBOARD_LAYOUT_BY_EXPERTISE` erweitert REQ-009 §1.6 um Positions-/Größen-Angaben. Beginner
sehen ein aufgeräumtes, gestapeltes Grundset; höhere Stufen erhalten additiv mehr Widgets:

```ts
export const DEFAULT_WIDGETS_BY_LEVEL: Record<ExperienceLevel, WidgetKey[]> = {
  beginner: [
    'quick_actions', 'tasks_today', 'care_reminders',
    'active_plants_summary', 'plant_grid', 'daily_tip', 'winter_protection', 'weather_forecast',
    'onboarding_progress', // nur solange Onboarding unvollständig (REQ-020)
  ],
  intermediate: [
    // alle Beginner-Widgets, plus:
    'ipm_alerts', 'harvest_forecast', 'next_calendar_events', 'community_activity',
  ],
  expert: [
    // alle Intermediate-Widgets, plus:
    'sensor_live', 'tank_status', 'phase_timeline', 'vpd_gauge',
  ],
};
```

`resolveDefaultLayout(level, catalog)` platziert diese Widgets in `defaultSize` reihenweise im 12-Spalten-Grid
(Auto-Packing), filtert nicht verfügbare Widgets (§3.3) heraus und vergibt frische `instance_id`s. Bei
**Erfahrungsstufen-Wechsel** eines Nutzers **ohne** gespeichertes Layout ändert sich das Default automatisch;
hat der Nutzer bereits ein eigenes Layout, bleibt es unangetastet (der Settings-Tab bietet „Neue Standard-Widgets
hinzufügen" an) — konsistent zu REQ-009 §1.6.

### 3.6 Frontend — Widget-Katalog (Katalog FE ↔ Registry ↔ Backend)

Verfügbarkeit eines Widgets im Frontend = `catalog[key].available` (aus §3.3) **UND** Modul sichtbar
(`useModuleVisibility().isModuleVisible(requiredModule)`, REQ-042). Bei einem Widget aus einer Vorlage
(`shown_at_every_level`) zählt statt der Sichtbarkeit nur, ob das Modul ausdrücklich ausgeblendet ist. Ein aktives Widget, dessen Modul der
Nutzer nachträglich ausblendet, wird beim Rendern übersprungen und im Settings-Tab als „inaktiv (Modul
ausgeblendet)" markiert — es wird **nicht** stillschweigend aus dem Layout gelöscht.

**Nicht verfügbare Widgets aufräumen (v2.0, Betreiberentscheidungen 2026-11-17 und 2026-12-25).** Gemeint sind Widgets
mit unbekanntem `widget_key` und Widgets, die gerade gesperrt sind (Modul ausgeblendet, Smart Home aus, im Light-Modus
nicht verfügbar):

- In der normalen Ansicht sind sie unsichtbar, auch ein unbekanntes Widget (kein leerer Container).
- Im Bearbeiten-Modus stehen sie an ihrem Platz als Platzhalter „nicht verfügbar" mit dem Grund und einer sichtbaren
  Schaltfläche „Entfernen". Enthält eine Ansicht nur solche Widgets, zeigt der Bearbeiten-Modus sie statt des
  Leerzustands.
- Die Einstellungssektion führt sie in „Anordnen & Größe" mit dem Grund und „Entfernen"; unter 600 px, wo es keinen
  Bearbeiten-Modus gibt, ist das der Weg zum Aufräumen.

### 3.7 Frontend — Persistenz (Redux, Light-/Full-Modus)

Die Dashboards des aktiven Mandanten liegen in einem eigenen, nachgeladenen Slice (`dashboardsSlice`, UI-NFR-003);
`saveDashboardLayout` schreibt die genannte Ansicht, das Verwalten (§3.2) läuft in derselben Reihenfolge wie das Speichern.

- **Full-Modus:** `GET`/`PATCH …/dashboards` (§3.2). Bis die Dashboards geladen sind, zeigt die Seite den
  Ladezustand; schlägt das Laden fehl, eine Fehlermeldung mit „Erneut versuchen", und es wird nichts gespeichert.
- **Light-Modus:** dasselbe Modell, dieselbe Verwaltung und dieselben Grenzen in `localStorage` (`kp-dashboards`, `dashboardLayoutStorage.ts`). Das frühere
  Layout (`kp-dashboard-layout`) wird genauso übernommen wie auf dem Server: beim Lesen abgeleitet, beim ersten
  Schreiben gespeichert, das alte Feld bleibt stehen.
- **Übernahme nach der Registrierung (v2.2, Betreiberentscheidung 2026-12-30):** Nach der Anmeldung wandern **alle**
  lokalen Dashboards mit ihren Ansichten und Namen in den aktiven Mandanten.
  - Hat das Konto dort schon eigene Dashboards, werden die lokalen **angehängt**, bis die Grenze von 10 erreicht ist.
    Was nicht passt, bleibt lokal liegen, und eine Meldung nennt die Anzahl, für dieselbe Anzahl nur einmal. Ist wieder
    Platz, wandert es beim nächsten Start.
  - Gibt es dort nur das nie angepasste abgeleitete Dashboard, treten die lokalen an seine Stelle, und das lokale
    Standard-Dashboard wird der Standard.
  - Ein nie angepasstes lokales Dashboard wird nicht übernommen.
  - **Offene Übernahme des früheren Light-Modus-Gartens (REQ-027 §7a):** Hat das Konto darüber noch zu entscheiden,
    warten die lokalen Dashboards. Wird der Garten übernommen, wandern sie in **diesen** Garten; wird abgelehnt oder ist
    nichts offen, in den aktiven. „Später entscheiden" lässt sie liegen.
  - **Nichts geht verloren:** Jedes lokale Dashboard wird erst entfernt, wenn der Server genau dieses gespeichert hat.
    Jeder Fehler, auch bei der Frage nach einer offenen Übernahme, lässt den Rest für den nächsten Start liegen.
- **Abmelden und jeder Wechsel des aktiven Mandanten** (Umschalter, abgelehnter Mandant, neu geladene Mandantenliste)
  verwerfen die geladenen Dashboards im Store. Jedes Speichern nennt die Ansicht, für die das Layout gemacht wurde; gibt es
  sie unter den geladenen nicht mehr, wird es abgelehnt und nichts geschrieben.
- **Debounce:** Drag/Resize-Interaktionen werden vor dem Persistieren gebündelt (≈500 ms) — kein PATCH pro Pixel.

### 3.8 Frontend — Konfigurationsfläche (Einstellungen) + Bearbeiten-Modus

**`Einstellungen → Dashboard`** (`DashboardSettingsTab.tsx`, Deep-Link `/settings/display#dashboard`):

- **Ab 600 px (v2.2)** enthält die Sektion nur den Link „Dashboards bearbeiten" zum Dashboard.
- **Unter 600 px** bearbeitet sie die Ansicht, aus der sie geöffnet wurde, und nennt Dashboard und Ansicht beim Namen.
  Direkt geöffnet gilt die zuletzt geöffnete Ansicht, die sich die App lokal je Mandant merkt; gibt es keine oder
  existiert sie nicht mehr, die erste Ansicht des Standard-Dashboards. Eine Auswahl von Dashboard oder Ansicht bietet
  die Sektion nicht.
  - Katalog als Accordion je `category`: „Hinzufügen" je Widget, höchstens eine Instanz; ist das Widget schon da, steht
    dort „Auf dem Dashboard". Den früheren Schalter gibt es nicht mehr.
  - Liste der aktiven Widgets: entfernen **je Instanz**, konfigurieren (`hasConfig`), „Nach oben/unten" und Größe.
  - „Auf Standard zurücksetzen" setzt die Ansicht zurück (`layout: null`).
  - Nicht verfügbare Widgets ausgegraut mit i18n-Begründung (`unavailable_reason`).
  - **Breakpoint-Umschalter (v1.2):** Ein Segmented-Control „Desktop / Tablet / Mobile" wählt, für welchen
    Breakpoint (`lg`/`md`/`sm`) Reihenfolge und Größe bearbeitet werden. Ein „für alle Breakpoints
    übernehmen"-Button kopiert die aktuelle Anordnung in die übrigen `placements`.
- **Mehrere Instanzen desselben Widgets** tragen überall unterschiedliche Bezeichnungen, sichtbar und als zugänglicher
  Name: „Aufgaben heute (1)", „Aufgaben heute (2)", gezählt nach der Reihenfolge in `widgets`, damit Umsortieren den
  Namen nicht ändert.

**Discoverability (U-004 / U-005, v1.2):**

- **„⚙ Widgets verwalten" im Seiten-Header (U-004, v2.2):** Ab 600 px startet der Knopf den Bearbeiten-Modus mit
  geöffnetem Widget-Katalog. Unter 600 px führt er zur Einstellungssektion und gibt ihr die gezeigte Ansicht mit. Das
  Widget-Kebab-Menü (unten) öffnet „Konfigurieren" **inline**, ohne Umweg über die Einstellungen.
- **First-Use-Coachmark (U-005):** Beim ersten Dashboard-Besuch erscheint ein einmaliger, schließbarer
  Hinweis („Du kannst dein Dashboard anpassen …"), gemerkt über das localStorage-Flag
  `dashboard_personalization_hint_dismissed`. Für Beginner besonders wertvoll (kleinstes Default-Set).

**Direktmanipulation — Bearbeiten-Modus auf `/dashboard`:**

- Toggle „Bearbeiten"; darunter wird `react-grid-layout` (als `ResponsiveReactGridLayout`) **erst jetzt**
  per `React.lazy()` nachgeladen; Drag-and-Drop + Resize innerhalb `min/maxSize` wirken auf den im
  Breakpoint-Umschalter gewählten Breakpoint; „Speichern"/„Abbrechen".
- **Widget-Katalog auf dem Dashboard (v2.2, ab 600 px):** „Widget hinzufügen" im Bearbeiten-Modus öffnet einen Dialog mit
  Suche über Name und Beschreibung, gegliedert nach `category`. Dasselbe Widget lässt sich mehrfach hinzufügen, der
  Dialog bleibt dafür offen. Hinzugefügtes landet in der Arbeitskopie und wird erst mit „Speichern" geschrieben. Nicht
  verfügbare Widgets sind ausgegraut mit Begründung; bei 100 Widgets ist das Hinzufügen gesperrt und erklärt. Unter
  600 px bietet das Dashboard kein Hinzufügen an.
- **Widget-Inhalt ist inert (Betreiberentscheidung 2026-12-26, #3375):** Solange das Layout bearbeitet
  wird, ist der Inhalt jedes Widgets inert — seine eigenen Schaltflächen und Links sind weder anklickbar
  noch per Tab erreichbar. Das Kebab-Menü und der Größen-Griff bleiben bedienbar. Die ganze Kachel ist
  der Zieh-Griff; ein Tippen auf eine Schaltfläche im Widget verlässt die Seite deshalb nicht, sondern
  greift die Kachel.
- **Eine Sitzung gehört zu ihrer Ansicht (v2.0):** Vor dem Wechsel der Ansicht fragt eine
  Bearbeitung mit ungespeicherten Änderungen nach (UI-NFR-008 R-007), und das Verwalten von Dashboards und Ansichten ist
  so lange gesperrt. Wechselt der Garten, während eine Bearbeitung offen ist, endet sie,
  sobald das andere Dashboard gezeigt wird. Ungespeicherte Änderungen werden nicht übernommen, und ein Hinweis sagt das.
  Bis dahin ist „Speichern" gesperrt. In der Einstellungssektion schließt sich ein offener Konfigurationsdialog.
- **Speichern beendet die Sitzung erst bei Erfolg (UI-NFR-008 R-009, #3371):** „Speichern" wartet auf die
  Antwort; währenddessen nehmen „Speichern" und „Abbrechen" keinen weiteren Klick an, und die
  Bearbeitungsfläche nimmt keine Änderung an (sie ginge mit dem Ende der Sitzung verloren). Erst nach
  erfolgreichem Speichern endet der Bearbeiten-Modus und der ungespeicherte Zustand wird zurückgesetzt.
  Schlägt das Speichern fehl, bleiben Bearbeiten-Modus, Arbeitskopie und ungespeicherter Zustand
  erhalten (die Rückfrage beim Verlassen greift weiter), eine Fehlermeldung erscheint, und der Store
  zeigt wieder das zuletzt gespeicherte Layout. Eine Aktion, die nichts ändert („Größer" an der
  Maximalgröße, „Kleiner" an der Minimalgröße, unverändert gespeicherter Konfigurations-Dialog), ist
  keine ungespeicherte Änderung.
- **Tastatur-Parität im Bearbeiten-Modus (UI-NFR-002, U-001):** Jedes Widget trägt ein fokussierbares
  Kebab-Menü (`⋮`) mit „Nach oben/unten", „Kleiner/Größer" und (falls `hasConfig`) „Konfigurieren". Die
  react-grid-layout-Drag-/Resize-Handles erhalten `tabIndex={-1}` (nicht fokussierbar, nur Maus/Touch),
  damit keine fokussierbaren, aber funktionslosen Handles im Tab-Index landen (WCAG 2.1.1). Das
  Kebab-Menü ist die vollwertige, in-place erreichbare Tastaturalternative — ohne Navigation zu Settings.
- **Resize-Handle-Hit-Area (UI-NFR-001 R-011, U-006):** Das `.react-resizable-handle` erhält eine
  Touch-Fläche von mindestens **48×48 px** (größere unsichtbare Hit-Area, optisch kleineres Icon — analog
  MUI-`IconButton`-Padding), damit es auf Touch-Tablets präzise treffbar ist.
- **Reduzierte Bewegung (UI-NFR-002 R-022, O-003):** Bei `prefers-reduced-motion: reduce` wird die
  react-grid-layout-`transitionDuration` auf 0 gesetzt.
- Auf Mobile (< 600 px, UI-NFR-001) ist Drag-and-Drop deaktiviert; die Anordnung des `sm`-Breakpoints
  erfolgt über die Reihenfolge-/Größen-Buttons (Settings). Ohne eigenes `sm`-Placement stapelt das Grid
  einspaltig nach der `lg`-Reihenfolge (`y`, dann `x`). Der Bearbeiten-Modus wird unter 600 px nicht
  angeboten; stattdessen verweist ein Hinweis auf die Settings (Betreiberentscheidung 2026-12-24, #3360).
  Fällt der Viewport während einer Bearbeitung unter 600 px, endet eine Sitzung ohne Änderungen; eine
  Sitzung mit ungespeicherten Änderungen wird pausiert (schreibgeschützte Vorschau, Speichern/Abbrechen),
  nichts wird stillschweigend gespeichert oder verworfen.

Beide Flächen mutieren denselben `DashboardLayout` (`widgets` + `placements[breakpoint]`) und rufen
`saveDashboardLayout`.

### 3.9 Frontend — Rendering & Resilienz

- **Read-Only-Rendering ohne DnD-Library (UI-NFR-003, K-001):** Außerhalb des Bearbeiten-Modus rendert
  `DashboardPage.tsx` das effektive Layout (gespeichert oder Default) über ein **reines CSS-Grid** —
  **nicht** über `react-grid-layout`. Die Spaltenzahl folgt dem aktiven Breakpoint (`GRID_COLS_BY_BREAKPOINT`
  lg=12/md=8/sm=4, via CSS-Media-Queries), `grid-column`/`grid-row` werden aus `placements[breakpoint]`
  (Fallback `lg`) berechnet. Damit wird die DnD-Bibliothek (+ `react-draggable`/`react-resizable`,
  ~35–50 KB gzip) beim normalen Öffnen der meistbesuchten Seite gar nicht geladen und erst beim Aktivieren
  des „Bearbeiten"-Toggles per `React.lazy()` nachgezogen (§3.8). Widget-Komponenten kommen lazy aus der
  Registry (§3.4).
- **DOM-Order = Lesereihenfolge (UI-NFR-002 R-004/R-026 / WCAG 1.3.2, U-002):** Die Widgets werden **nach
  `(y, x)` des aktiven Breakpoint-Placements sortiert** in die DOM eingefügt — unabhängig von der
  Reihenfolge im `widgets`-Array. So folgt Tab-/Screenreader-Reihenfolge auf **jedem** Breakpoint der
  visuellen „oben-links-zuerst"-Anordnung.
- **Fehler-Isolation (REQ-009 DoD):** Jedes Widget ist in eine `ErrorBoundary` gekapselt; ein einzelner
  Widget-Fehler zeigt Inline-Fehler + Retry, blockiert aber nicht das gesamte Dashboard.
- **Empty-/Loading-States:** je Widget verpflichtend (REQ-009 DoD).
- **Leeres Dashboard (0 Widgets, U-003):** Deaktiviert der Nutzer alle Widgets (`widgets == []`), rendert
  `/dashboard` **keine** leere Seite, sondern einen Empty-State mit CTA „Widgets auswählen" (ab 600 px der
  Bearbeiten-Modus mit geöffnetem Katalog, darunter die Einstellungssektion) **und** „Standard wiederherstellen"
  (→ `layout: null` für die Ansicht).
- **Initial-Load parallel, nicht sequenziell (UI-NFR-003 TTI, O-001):** `GET …/user-preferences` und
  `GET …/dashboard/widgets/catalog` werden parallel geladen; `…/dashboard/aggregated?widgets=…` startet
  sofort mit den rohen `widget_key`s aus `dashboard_layout` (nicht auf `catalog.available` warten) — die
  Verfügbarkeits-Filterung passiert client-seitig beim Rendern.
- **PWA-Offline (UI-NFR-012):** Layout ist lokal gecacht → Dashboard ist offline sofort strukturiert
  sichtbar; Widget-Daten aus Cache; KI-Widgets zeigen „Online erforderlich".

### 3.10 Frontend — Adressen, Auswahl und Verwalten (v2.2, F-23)

- **Adressen:** `/dashboard/<dashboard>/<ansicht>` mit `_key` und `view_id`, nicht mit Namen: Umbenennen bricht kein
  Lesezeichen. `/dashboard` zeigt die erste Ansicht des Standard-Dashboards und bleibt stehen (kein Umleiten, es ist die
  Startadresse der App); `/dashboard/<dashboard>` zeigt dessen erste Ansicht.
- **Unbekannte oder gelöschte Adresse:** 404-Seite mit Link zum Standard-Dashboard (UI-NFR-005 R-018) und dem Hinweis, dass
  das Dashboard zu einem anderen Garten gehören kann. Die App wechselt den Garten nicht selbst. Solange geladen wird,
  erscheint keine 404-Seite, und ein Ladefehler ist keine 404.
- **Gartenwechsel:** führt von einer Ansichtsadresse zu `/dashboard`; die alte Adresse gibt es im neuen Garten nicht.
- **Auswahl:** oben das Dashboard, darunter die Ansichten als Tabs (mobil scrollbar), jeder Tab ein Link. Bei nur einem
  Dashboard steht sein Name, bei nur einer Ansicht entfallen die Tabs.
- **Verwalten auf jeder Breite:** je ein Menü für Dashboard und Ansicht mit Anlegen, Umbenennen, Duplizieren,
  Verschieben (Dashboards „Nach oben"/„Nach unten", Ansichten „Nach links"/„Nach rechts"), Zurücksetzen und Löschen; am Dashboard zusätzlich „Als Standard festlegen". Kein Schritt braucht
  Ziehen, jedes Ziel misst mindestens 48 px.
- **Dialoge gehören zu dem, wofür sie geöffnet wurden:** Zeigt die Seite inzwischen etwas anderes, weil die Dashboards
  anderswo geändert wurden, schließt sich der Dialog mit einem Hinweis; er ändert nie das, was stattdessen gezeigt wird.
- **Rückfragen:** vor Löschen und Zurücksetzen, auch bei „Standard wiederherstellen" im leeren Dashboard. Eine Ansicht,
  deren Widgets nur gerade nicht verfügbar sind, gilt nicht als leer und bietet das nicht an. Das Zurücksetzen eines Dashboards nennt, wie viele weitere Ansichten es
  löscht. Beim letzten Dashboard und bei der letzten Ansicht gibt es nur Zurücksetzen.
- **Anlegen:** Name und Start: Standard der Erfahrungsstufe, leer oder – nur beim Dashboard – eine Vorlage (§3.11). Eine
  neue Ansicht beginnt mit dem Standard oder leer.
- **An der Grenze** (§2.1) sagt eine Meldung, warum nichts mehr angelegt werden kann.

### 3.11 Dashboard aus einer Vorlage (v2.4, F-53)

Der Dialog zum Anlegen eines Dashboards bietet fünf Vorlagen an, jede mit Name und kurzer Beschreibung (DE + EN):

| Vorlage | Widgets in dieser Reihenfolge |
|---------|-------------------------------|
| Zimmerpflanzen (`houseplants`) | `care_reminders` (7 Tage), `plant_grid`, `active_plants_summary` (nach Standort), `tasks_today`, `daily_tip` |
| Balkon (`balcony`) | `weather_forecast`, `care_reminders` (3 Tage, Gießen), `winter_protection`, `plant_grid`, `tasks_today` |
| Gemüsegarten (`vegetable_garden`) | `tasks_today` (mit Überfälligem), `weather_forecast`, `active_plants_summary` (nach Phase), `plant_grid`, `care_reminders` (7 Tage), `winter_protection` |
| Gewächshaus (`greenhouse`) | `active_plants_summary` (nach Phase), `plant_grid`, `care_reminders` (3 Tage), `tasks_today`, `weather_forecast`, `winter_protection` |
| Hydrokultur (`hydroponics`) | `tank_status`, `tasks_today`, `care_reminders` (7 Tage, Düngen), `active_plants_summary` (nach Phase), `plant_grid` |

- **Eine Quelle:** `src/frontend/src/contracts/dashboard-templates.json`, Teil des gemeinsamen Katalogs in einer eigenen
  Datei, die erst der Dialog lädt. Contract-Tests auf beiden Seiten prüfen jede Vorlage mit jedem Widget: Es existiert,
  `shows_data` ist wahr, die Voreinstellung ist gültig und nennt keinen Standort, die Größe liegt in den Grenzen, und nichts
  überlappt.
- **Kopie:** Es entsteht ein Dashboard mit einer Ansicht. Es trägt keinen Verweis auf die Vorlage und ist danach eines wie
  jedes andere. Eine spätere Änderung der Vorlage verändert es nicht. Der Server bekommt ein gewöhnliches Layout; im
  Light-Modus bleibt es im Browser.
- **Erfahrungsstufe:** Es gibt je Vorlage eine Fassung. Ihre Widgets tragen `shown_at_every_level` und erscheinen auf jeder
  Stufe (REQ-042 § 1.1).
- **Nicht verfügbar:** Ein Widget, dessen Modul ausdrücklich ausgeblendet ist oder für das es keine KI gibt, wird weggelassen;
  die übrigen rücken auf. Der Dialog nennt es **vor** dem Anlegen mit dem Grund. Die Fälle stehen in
  `contracts/dashboard-template-availability.json`; Server und Oberfläche müssen sie gleich beantworten.
- **Erst wenn der Widget-Katalog geladen ist** (§3.3), lässt sich eine Vorlage wählen; vorher könnte der Dialog nicht sagen,
  was fehlen wird. Solange steht dort ein Hinweis, nach einem Fehler mit „Erneut versuchen". Die beiden anderen Starts gehen
  immer. Wechselt der Garten, wird der Katalog neu gelesen.
- **Ohne Daten** (kein Standort für das Wetter, kein Tank) bleibt ein Widget dabei; sein Leerzustand führt zur Einrichtung.
- **Name:** Er folgt der gewählten Vorlage, bis man selbst einen eingibt. Heißt schon ein Dashboard so, bekommt er die
  nächste freie Zahl („Balkon 2").
- **Grenze:** 10 Dashboards wie bei jedem anderen Start (§2.1).

## 4. Authentifizierung & Autorisierung

**Standardregel:** Alle Endpunkte erfordern Authentifizierung (JWT Bearer) und Tenant-Mitgliedschaft
(REQ-023/REQ-024).

| Ressource/Endpoint | Lesen | Schreiben | Löschen/Reset |
|--------------------|-------|-----------|---------------|
| Eigene Dashboards und Ansichten (`…/dashboards`) | Alle Rollen | Alle Rollen (auch anlegen, sortieren, Standard) | Alle Rollen |
| `dashboard_layout` (Teil der eigenen `UserPreference`, ältere Clients) | Alle Rollen | Alle Rollen | Alle Rollen (via PATCH `null`) |

> Die Rollenangaben folgen REQ-049 §3.1. Der Zusatz „nur den eigenen" ist **kein** Rollenbegriff — „Eigentümer (self)" stand hier bis #1216 als einer — sondern ein Prädikat auf Service-Ebene: jede Rolle erreicht ausschließlich ihre eigenen Dashboards, und das erzwingt der Service, nicht die Rechtetabelle. Auch Beobachter schreiben (v2.0): Ein Dashboard ist eine persönliche Ansicht, keine Mandantendatei. API-Schlüssel, ob auf einen Mandanten beschränkt oder nicht, werden auf allen `…/dashboards`-Routen mit 403 abgelehnt: Ein Dashboard gehört zur Oberfläche, nicht zu einer Integration.
| `GET …/dashboard/widgets/catalog` | Alle Rollen | — | — |
| Widget-**Inhalte** (REQ-009 `aggregated`/Polls) | gemäß REQ-024 Permission-Matrix pro Datenquelle | — | — |

- Ein Nutzer kann **nur seine eigenen** Dashboards lesen/schreiben; sie sind an `tenant_key` und `user_key`
  gebunden. Ein fremdes Dashboard ist 404, nicht 403.
- Das **Vorhandensein** eines Widgets im Layout gewährt **keinen** Datenzugriff: Widget-Inhalte werden
  weiterhin durch die REQ-024-Permission-Matrix der jeweiligen Datenquelle autorisiert. Fehlt die
  Permission, ist das Widget im Katalog `available=false` und wird nicht gerendert.

### 4.1 Lebenszyklus der Daten (v2.0)

| Ereignis | Dashboards |
|----------|------------|
| Mitgliedschaft endet (Austritt, Entfernen durch Verwaltung oder Plattform-Admin) | die eigenen in diesem Mandanten werden gelöscht; schlägt das fehl, gilt das Ende trotzdem, und der Rest wird protokolliert |
| Mitgliedschaft beginnt (auch erneut) | ein Rest aus einer früheren Mitgliedschaft wird gelöscht, bevor das Mitglied ihn sieht |
| Mandant wird gelöscht | alle Dashboards des Mandanten werden gelöscht (`TenantErasureEngine`) |
| Konto wird gelöscht | alle eigenen Dashboards werden gelöscht (`ErasureEngine`) |
| Export eines Mandanten (REQ-056 §8) | nicht enthalten: persönliche Ansichten der Konten dieser Installation |
| Datenauskunft (REQ-025, Art. 15/20) | alle eigenen, auch ein Rest in einem verlassenen Mandanten |

## 5. Abhängigkeiten

**Erforderliche Module:**

- **REQ-009** — Widget-Katalog, Datenquellen, Polling-Intervalle, `aggregated`-Endpunkt (SSOT). REQ-045
  realisiert dessen Phase-2-Punkte „Drag-and-Drop-Widget-Anordnung" und „per-User-Layout".
- **REQ-021** (Erfahrungsstufen) — Quelle des Default-Layouts (`DEFAULT_WIDGETS_BY_LEVEL`).
- **REQ-042** (Modulare Feature-Sichtbarkeit) — gated, welche Widgets wählbar/darstellbar sind; liefert
  das erprobte Katalog-/Persistenz-/localStorage-Muster als Vorlage.
- **REQ-024 v1.3** (Multi-Tenant/Permission-Matrix) — Layout pro Tenant; Datenzugriff pro Widget.
- **REQ-027 v1.4** (Light-Modus) — localStorage-Persistenz; Filterung von `community_activity`;
  `daily_tip` nur mit Whitelist-AI-Provider.
- **REQ-020** (Onboarding) — `onboarding_progress`-Widget nur bei unvollständigem Onboarding.
- **REQ-022** (Pflegeerinnerungen) / **REQ-031** (KI-Daily-Tip) — Widget-Datenquellen.
- **UI-NFR-001** (Responsive) — Breakpoints `lg`/`md`/`sm`, Mobile-Stapelung, Touch-Targets ≥ 48 px (R-011).
- **UI-NFR-002** (Barrierefreiheit) — **R-024..R-027** (Drag-and-Drop-Alternativen: tastaturbedienbares
  Kebab-Menü, Handles nicht im Tab-Index, Meaningful Sequence dynamischer Grids); ARIA-Live bei Reorder.
- **UI-NFR-003** — **R-028** (route-spezifisches Bundle-Budget für `/dashboard`); `react-grid-layout` nur
  im Bearbeiten-Modus lazy, Read-Only per CSS-Grid.
- **UI-NFR-012** (PWA-Offline) — Layout offline aus Cache; Polling-Pause.
- **UI-NFR-019** (Kiosk) — **ausgenommen**: Kiosk behält festes Layout, keine Personalisierung.
- **NFR-007** (Performance) — Layout-Laden Teil des `UserPreference`-GET; Persistenz debounced.

**Impact auf bestehende Artefakte:**

- `app/domain/models/user_preference.py` — Feld `dashboard_layout`, Modelle `DashboardLayout`/`DashboardWidgetInstance`.
- `app/domain/services/user_preference_service.py` — `KNOWN_WIDGET_KEYS`, `_sanitize_layout`, Reset-Semantik (`exclude_unset`).
- `app/api/v1/user_preferences/schemas.py` — `dashboard_layout` in Response/Update.
- `app/api/v1/dashboard/` — neuer `GET …/dashboard/widgets/catalog`; `aggregated` (REQ-009) auf tenant-scoped Route.
- Frontend: neu `config/dashboardWidgetCatalog.ts`, `components/dashboard/widgetRegistry.ts`,
  `pages/auth/DashboardSettingsTab.tsx`, `lib/dashboardLayoutStorage.ts`, Refactor `pages/DashboardPage.tsx`
  (QuickActions → `quick_actions`-Widget), Store-Erweiterung.

## 6. Akzeptanzkriterien

### Definition of Done (DoD):

- [ ] **Widget-Katalog synchron:** Contract-Test stellt sicher, dass Frontend-Katalog, Backend-Katalog und
      `dashboard-widgets.json` in allen Feldern deckungsgleich sind (Größen, Modul-Bindung, Einstellungsschema, §3.3a).
- [ ] **Hinzufügen/Entfernen:** Ab 600 px über den Katalog auf dem Dashboard, dasselbe Widget auch mehrfach; darunter in
      der Einstellungssektion, je Widget eine Instanz. Entfernt wird je Instanz.
- [ ] **Verwalten (v2.2):** Dashboards und Ansichten lassen sich auf jeder Breite anlegen, umbenennen, duplizieren,
      sortieren, zurücksetzen und löschen; Grenzen, letztes Dashboard, letzte Ansicht und Standard wie in §2.1 und §3.2.
- [ ] **Bisheriges Layout beim Anlegen (v2.2):** Wer vor dem ersten Speichern ein zweites Dashboard anlegt, behält das
      bisherige.
- [ ] **Vorlagen (v2.4):** Fünf Vorlagen beim Anlegen eines Dashboards; Kopie ohne Verweis, auf jeder Erfahrungsstufe
      vollständig, Fehlendes vorher mit Grund genannt (§3.11).
- [ ] **Adressen (v2.2):** Jede Ansicht ist unter ihrer Adresse erreichbar, eine unbekannte ist 404 (§3.10).
- [ ] **Anordnen (Drag-and-Drop):** Im Bearbeiten-Modus auf `/dashboard` lassen sich Widgets per Maus/Touch
      verschieben und in der Größe (innerhalb `min/maxSize`) ändern.
- [ ] **Pro-Breakpoint-Layouts (v1.2):** Der Breakpoint-Umschalter (Desktop/Tablet/Mobile) bearbeitet
      `placements[lg|md|sm]` getrennt; ein fehlender Breakpoint wird aus `lg` abgeleitet; „für alle
      übernehmen" kopiert die aktuelle Anordnung. `widgets` (welche Widgets) bleibt breakpoint-übergreifend gleich.
- [ ] **Discoverability (U-004/U-005):** „⚙ Widgets verwalten" im `/dashboard`-Header öffnet ab 600 px den Katalog,
      darunter die Einstellungssektion; einmaliger First-Use-Coachmark (localStorage `dashboard_personalization_hint_dismissed`).
- [ ] **Barrierefreie Alternative (UI-NFR-002):** Reihenfolge und Größe sind vollständig über
      Tastatur/Menü steuerbar, ab 600 px im Bearbeiten-Modus, darunter in der Einstellungssektion — ohne Drag-and-Drop.
- [ ] **Per-Widget-Konfiguration:** Widgets mit `hasConfig` bieten einen Konfig-Dialog; Config wird in
      `widget.config` persistiert und beim Rendern angewendet.
- [ ] **Default aus Erfahrungsstufe:** Ohne gespeichertes Layout rendert das aus `experience_level`
      abgeleitete Default (Beginner ≈ 7–8, Intermediate mehr, Expert alle verfügbaren Widgets).
- [ ] **Zurücksetzen:** „Auf Standard zurücksetzen" (PATCH `dashboard_layout=null`) stellt das
      Erfahrungsstufen-Default wieder her.
- [ ] **Persistenz pro Nutzer & Tenant:** Dashboards sind an `user_key` und `tenant_key` gebunden; ein zweiter
      Nutzer/Tenant sieht seine eigenen, ein fremder Schlüssel ist 404.
- [ ] **Übernahme:** Das bisherige Layout erscheint in jedem Mandanten unverändert als erstes Dashboard; Lesen
      schreibt nicht, `null` folgt weiter der Erfahrungsstufe.
- [ ] **Gleichzeitige Änderung:** Eine veraltete `base_revision` ist 409 und überschreibt nichts.
- [ ] **Lebenszyklus (§4.1):** Löschung mit Mitgliedschaft, Mandant und Konto; Auskunft ja, Mandanten-Archiv nein.
- [ ] **Light-Modus (REQ-027):** Layout wird in `localStorage` gehalten; `community_activity` nicht
      wählbar; `daily_tip` nur mit Whitelist-AI-Provider. Die Übernahme nach der Registrierung bringt alle lokalen Dashboards mit (§3.7).
- [ ] **Gating (REQ-042/REQ-024):** Widget, dessen Modul ausgeblendet oder dessen Datenquelle nicht
      erlaubt ist, erscheint im Settings-Tab ausgegraut (mit Begründung) und wird nicht gerendert.
- [ ] **Nicht verfügbare Widgets:** Ein unbekanntes oder gesperrtes Widget bleibt beim Speichern erhalten, ist in der
      normalen Ansicht unsichtbar und lässt sich im Bearbeiten-Modus und in der Einstellungssektion entfernen.
- [ ] **Einstellungsschema:** Ungültige Einstellungen eines bekannten Widgets sind 422.
- [ ] **Fehler-Isolation:** Ein fehlerhaftes Widget blockiert das Dashboard nicht (ErrorBoundary + Retry).
- [ ] **Responsive (UI-NFR-001):** < 600 px → einspaltige Stapelung, kein Drag-and-Drop, Touch-Targets ≥ 48 px (R-011); Resize-Handle-Hit-Area ≥ 48 px.
- [ ] **Barrierefreiheit (UI-NFR-002 R-024..R-027):** Tab-/Screenreader-Reihenfolge folgt `(y, x)` je Breakpoint; Bearbeiten-Modus per Kebab-Menü voll tastaturbedienbar (Drag-Handles nicht im Tab-Index); Reorder-Aktionen via ARIA-Live angekündigt; `prefers-reduced-motion` respektiert.
- [ ] **Leeres Dashboard:** bei 0 Widgets Empty-State mit CTA (Widgets auswählen / Standard wiederherstellen) statt leerer Seite.
- [ ] **Bundle (UI-NFR-003 R-028):** Read-Only-Rendering per CSS-Grid **ohne** `react-grid-layout`; DnD-Library + Widgets lazy (erst im Bearbeiten-Modus); route-spezifisches Bundle-Budget des `/dashboard`-Chunks CI-überwacht.
- [ ] **PWA-Offline (UI-NFR-012):** Layout offline sofort strukturiert sichtbar; Widget-Daten aus Cache.
- [ ] **Kiosk ausgenommen (UI-NFR-019):** `/kiosk` bleibt unverändert festes Layout; **kein** Aufruf von `dashboard/widgets/catalog` oder `PATCH dashboard_layout` von `/kiosk` aus (verifizierbar auf Netzwerk-/Code-Splitting-Ebene).
- [ ] **i18n:** Alle Widget-Labels, Beschreibungen, Begründungen und Settings-Texte in DE + EN.

### Testszenarien (GIVEN/WHEN/THEN):

**Szenario 1: Widget hinzufügen und anordnen**
```
GIVEN: Nutzer (Full-Modus) mit Default-Layout (ohne gespeichertes dashboard_layout)
WHEN:  Nutzer fügt im Bearbeiten-Modus das Widget "sensor_live" aus dem Katalog hinzu,
       verschiebt es an Position (0,0) und speichert
THEN:  - PATCH …/dashboards/{key}/views/{view_id} persistiert das Layout mit "sensor_live" @ (0,0)
       - Nach Reload zeigt /dashboard "sensor_live" oben links
       - Alle übrigen Default-Widgets bleiben erhalten
```

**Szenario 2: Zurücksetzen auf Erfahrungsstufen-Default**
```
GIVEN: Nutzer (experience_level=intermediate) mit stark angepasstem Layout
WHEN:  Nutzer klickt "Auf Standard zurücksetzen"
THEN:  - PATCH sendet layout=null
       - GET liefert für die Ansicht layout=null
       - /dashboard rendert das Intermediate-Default-Set
```

**Szenario 3: Modul-Gating (REQ-042)**
```
GIVEN: Layout enthält aktives Widget "tank_status" (requiredModule=tanks)
WHEN:  Nutzer blendet das Modul "tanks" in den Modul-Einstellungen aus (REQ-042)
THEN:  - "tank_status" wird auf /dashboard nicht mehr gerendert (kein leerer Container)
       - Im Dashboard-Settings-Tab erscheint es als "inaktiv (Modul ausgeblendet)"
       - Das Widget bleibt im Layout gespeichert, auch wenn die Ansicht danach gespeichert wird
       - Im Bearbeiten-Modus steht es als Platzhalter "nicht verfügbar" mit "Entfernen"
       - Reaktiviert der Nutzer "tanks", erscheint "tank_status" wieder
```

**Szenario 4: Tenant-Isolation (REQ-024)**
```
GIVEN: Nutzer ist Mitglied in Tenant A und Tenant B mit unterschiedlichen Layouts
WHEN:  Nutzer wechselt via Tenant-Switcher von A nach B
THEN:  - /dashboard lädt das für Tenant B gespeicherte Layout
       - Änderungen in B verändern das Layout von A nicht
```

**Szenario 5: Unbekannter Widget-Key (Vorwärtskompatibilität)**
```
GIVEN: Client sendet ein Layout mit widget_key="experimental_x" (Backend kennt ihn nicht)
WHEN:  PATCH …/dashboards/{key}/views/{view_id}
THEN:  - HTTP 200, das Layout wird vollständig gespeichert, "experimental_x" eingeschlossen
       - /dashboard zeigt "experimental_x" in der normalen Ansicht nicht
       - Der Bearbeiten-Modus zeigt den Platzhalter "nicht verfügbar" mit "Entfernen"
       - Unter 600 px bietet die Einstellungssektion "Entfernen" an
```

**Szenario 6: Light-Modus-Persistenz & Migration (REQ-027)**
```
GIVEN: Anonymer Light-Modus-Nutzer passt sein Dashboard an
WHEN:  Layout gespeichert, danach Registrierung (Light → Full)
THEN:  - Vor Signup liegt das Layout in localStorage (kein Backend-Call)
       - "community_activity" war nicht wählbar
       - Nach Signup steht das lokale Dashboard im aktiven Garten (§3.7) und ist erst danach lokal entfernt
```

**Szenario 7: Barrierefreie Reihenfolge (UI-NFR-002)**
```
GIVEN: Nutzer öffnet unter 600 px per Tastatur die Einstellungssektion Dashboard
WHEN:  Fokus auf Widget "tasks_today", Aktivierung des "Nach oben"-Buttons
THEN:  - Widget rückt in der Reihenfolge eine Position nach oben
       - Änderung ist ohne Maus/Drag-and-Drop möglich und wird persistiert
       - Auf Mobile stapelt /dashboard entsprechend der neuen Reihenfolge
```

**Szenario 8: Fehler-Isolation**
```
GIVEN: Dashboard mit 6 Widgets; die Datenquelle von "harvest_forecast" liefert 500
WHEN:  /dashboard lädt
THEN:  - "harvest_forecast" zeigt Inline-Fehler + Retry-Button
       - Die anderen 5 Widgets rendern normal
       - Das Gesamt-Dashboard bleibt bedienbar
```

**Szenario 9: Leeres Dashboard (0 Widgets)**
```
GIVEN: Nutzer entfernt alle Widgets der Ansicht (layout.widgets == [])
WHEN:  /dashboard lädt
THEN:  - Statt einer leeren Seite erscheint ein Empty-State mit Text + zwei CTAs
       - "Widgets auswählen" öffnet ab 600 px den Widget-Katalog, darunter die Einstellungssektion
       - "Standard wiederherstellen" setzt layout=null (Erfahrungsstufen-Default)
```

**Szenario 10: Pro-Breakpoint-Layout (v1.2)**
```
GIVEN: Layout mit 4 Widgets; placements existieren für "lg", aber nicht für "sm"
WHEN:  Nutzer wählt im Bearbeiten-Modus den Breakpoint "Mobile" und ordnet zwei
       Widgets per Reihenfolge-Buttons um
THEN:  - PATCH persistiert ein neues placements.sm (widgets-Liste unverändert)
       - Auf Desktop (lg) bleibt die Anordnung unangetastet
       - Vor der Bearbeitung wurde "sm" aus "lg" abgeleitet (einspaltig gestapelt)
       - Tab-/Screenreader-Reihenfolge folgt auf jedem Breakpoint dessen (y, x)
```

**Szenario 11: Migration Alt-Layout v1 → v2**
```
GIVEN: Persistiertes dashboard_layout mit schema_version=1 (widgets[].x/y/w/h, columns=12)
WHEN:  /dashboard lädt das Layout
THEN:  - Der Client liest die Positionen als placements.lg
       - widgets tragen nur noch widget_key + config (ohne x/y/w/h)
       - md/sm werden aus lg abgeleitet
       - Beim nächsten Speichern wird schema_version=2 persistiert
```

**Szenario 12: Dieselbe Ansicht auf zwei Geräten (v2.0)**
```
GIVEN: Ansicht mit revision=4, geöffnet auf Gerät A und Gerät B
WHEN:  A speichert (base_revision=4), danach speichert B ebenfalls mit base_revision=4
THEN:  - A erhält 200 und revision=5
       - B erhält 409 DASHBOARD_REVISION_CONFLICT (current_revision=5); gespeichert bleibt der Stand von A
       - B sieht im Bearbeiten-Modus eine Meldung, seine Arbeitskopie bleibt erhalten
```

**Szenario 13: Mitgliedschaft endet (v2.0)**
```
GIVEN: Mitglied mit eigenem Dashboard in Mandant A und Mandant B
WHEN:  Das Mitglied verlässt A
THEN:  - Sein Dashboard in A ist gelöscht, das in B unverändert
       - Nach einem erneuten Beitritt zu A erscheint wieder das abgeleitete erste Dashboard
```

**Szenario 14: Zweites Dashboard vor dem ersten Speichern (v2.2)**
```
GIVEN: Nutzer mit bisherigem Layout; im Mandanten ist noch kein Dashboard gespeichert
WHEN:  Nutzer legt das Dashboard "Balkon" an
THEN:  - GET …/dashboards liefert zwei: das bisherige (weiter Standard, Layout unverändert) und "Balkon"
```

**Szenario 15: Übernahme neben eigenen Dashboards (v2.2)**
```
GIVEN: Drei lokale Dashboards aus dem Light-Modus; das Konto hat im aktiven Garten schon acht
WHEN:  Nutzer meldet sich an
THEN:  - Zwei lokale Dashboards stehen als neuntes und zehntes im Garten, die acht sind unverändert
       - Das dritte bleibt lokal gespeichert, eine Meldung nennt es
```

**Szenario 16: Letztes Dashboard (v2.2)**
```
GIVEN: Ein einziges Dashboard mit drei Ansichten
WHEN:  Nutzer öffnet das Menü des Dashboards
THEN:  - Löschen gibt es nicht; Zurücksetzen fragt nach und nennt zwei weitere Ansichten
       - Danach hat das Dashboard eine Ansicht mit dem Standard der Erfahrungsstufe, sein Name ist unverändert
```

---

**Hinweise für RAG-Integration:**
- Keywords: Dashboard, Personalisierung, Widget, Layout, Drag-and-Drop, react-grid-layout, UserPreference,
  dashboard_layout, Widget-Katalog, Erfahrungsstufe, Modul-Sichtbarkeit, Einstellungen
- Fachbegriffe: Set-Semantik, additiver Override, Tenant-Isolation, Default-Layout, Katalog-Registry,
  Bundle-Budget, ErrorBoundary, Reset-Semantik
- Verknüpfung: Personalisierungs-Schicht über REQ-009 (Widget-SSOT), gated durch REQ-042/REQ-021/REQ-024/REQ-027
- Tech-Stack: FastAPI, Pydantic v2, ArangoDB (UserPreference), React 19, react-grid-layout, MUI 7, Redux Toolkit
