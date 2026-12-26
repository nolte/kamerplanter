# Spezifikation: REQ-021 - Erfahrungsstufen-basierter UI-Modus

```yaml
ID: REQ-021
Titel: Dreistufiger UI-Modus (Einsteiger / Fortgeschritten / Experte)
Kategorie: Benutzerführung
Fokus: Frontend
Technologie: React, TypeScript, MUI, Redux Toolkit
Status: Entwurf
Version: 1.6 (Referenztabelle zeigt die effektive Sichtbarkeit in der Seitenleiste)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.6 | 2026-12-15 | Navigations-Tiering § 3.3 auf die **effektive Sichtbarkeit** umgestellt (#3315, #3316, Betreiberentscheidungen E1–E4 vom 2026-12-15). Die drei Stufenspalten der Referenztabelle zeigen jetzt, was die Seitenleiste tatsächlich anzeigt: die strengste der drei Stufen aus eigenem Level (`navItemConfig`), Sektions-Level (`navSectionConfig`) und Default-Level des Moduls (REQ-042, `moduleCatalog.ts`); die Spalte „Ausschlaggebend / Anmerkung" nennt die entscheidende Quelle. Menüpunkte hinter dem Smart-Home-Schalter stehen als „Sichtbar¹", die dem KI-Feature-Flag folgenden Punkte sind in der Anmerkung gekennzeichnet. Damit stimmen u. a. `/ernte/nachernte` (vorher „Sichtbar" für Einsteiger, tatsächlich erst Experte) und `/umgebungssteuerung` (vorher ohne Hinweis auf den Schalter). Die Fußbereich-Einträge Einrichtung (`/onboarding`) und Einstellungen (`/settings`) stehen als eigene Zeilen in der Tabelle. **E1:** `/pflege` ist kein Menüpunkt, sondern nur eine Weiterleitung auf `/aufgaben/queue` für alte Lesezeichen — Zeile, `navItemConfig`- und Breadcrumb-Eintrag entfernt, die Weiterleitung bleibt; Designprinzip und Einsteiger-Übersicht nennen „Aufgaben" statt „Pflege-Dashboard". **E2:** Feste Anzahlen („9 Kernmenüpunkte", „9 Einsteiger / 12 Fortgeschritten") entfernt; Business Case und Akzeptanzkriterium verweisen auf die Referenztabelle. Die Übersichtslisten über der Tabelle sind korrigiert (Einsteiger um KI-Assistent, Glossar und Diagnose ergänzt). **E3:** Das Modul `inventory` (InvenTree, `/inventree`) hat jetzt das Default-Level Experte (vorher Einsteiger); über die persönliche Modul-Einstellung (REQ-042) bleibt es auf jeder Stufe einschaltbar. Der Guard-Test rendert die Seitenleiste pro Stufe und vergleicht sie in beide Richtungen mit der Tabelle. |
| 1.5 | 2026-12-15 | Navigations-Tiering § 3.3 mit dem Code abgeglichen (#3276, Betreiberentscheidung 2026-12-15). Code folgt der Spezifikation: `/standorte/sites` und die Sektion Standorte sind Einsteiger (vorher im Code Fortgeschritten); Substrate, Tanks und Tank-Gießvorgänge der Sektion bleiben Experte. Spezifikation folgt dem Code: Die Referenztabelle führt jetzt jeden Pfad aus `navItemConfig` mit dessen Level, darunter Staffelanbau `/durchlaeufe/succession-plans` (Experte, Modul `runs`), die Legacy-Listen `/standorte/watering-events` und `/duengung/feeding-events` (Experte), `/aquaponik`, `/vermehrung`, `/phasen/*`, `/ueberwinterung/profile`, `/pflanzen/identifikation`, `/diagnose`, `/pflanzenschutz/erkennung` und `/onboarding`; Pfade ohne eigenes Level (`/giessprotokoll`, `/ki-assistent`, `/glossar`, `/umgebungssteuerung`, `/inventree`, `/ernte/nachernte`) stehen auf jeder Stufe als „Sichtbar". Code folgt der Spezifikation auch bei `/stammdaten/activities` und `/stammdaten/import`: beide waren im Code ohne eigenes Level (ab Fortgeschritten sichtbar) und sind jetzt Experte. Sektionstabelle um die Spalte „Schlüssel" und die Sektionen Aquaponik, Phasen, Umgebungssteuerung und Inventar ergänzt. Menüpunkt `/standorte/watering-events` heißt jetzt „Tank-Gießvorgänge" (Verwechslung mit dem Gießprotokoll). Aufzählungen über der Tabelle entsprechend angepasst (Durchläufe um Staffelanbau ergänzt) und als Übersicht gekennzeichnet. Neuer Guard-Test hält Tabelle und `navItemConfig`/`navSectionConfig` deckungsgleich. |
| 1.4 | 2026-08-05 | Navigations-Zuordnung § 3.3 um die Tagebuch-Übersicht `/tagebuch` erweitert (Einsteiger-Set, REQ-050 § 2.5.2 / Entscheidung O-07). Das Modul ist über REQ-042 v1.1 (`diary`, `core: false`) ausblendbar — die Einordnung als Einsteiger-Punkt macht es sichtbar, nicht unabschaltbar. Kein Eingriff in Feld-Konfigurationen oder Redux-State. |
| 1.3 | 2026-07-12 | Plan WP-6f/WP-9: Neues `SeedType`-Enum für das Cultivar-Feld `seed_type` (`open_pollinated`, `f1_hybrid`, `f2`, `landrace`, `clone`) — ein fortgeschrittenes/experten-nahes botanisches Attribut analog zu `dtm_reference`/`flowering_strategy`. i18n `enums.seedType.*` (de/en) ergänzt; ein CI-Gate erzwingt den 3-Wege-Enum-Sync und die i18n-Vollständigkeit der Pflanzen-Eigenschaften-Enums (`SeedType`, `GrowthHabit`, `RootType`, …). Reine Modell-/Sync-Härtung, kein neues Formularfeld. |
| 1.2 | 2026-04-02 | Navigations-Tiering überarbeitet: Beginner-Set erweitert um Standorte, Kalender, Gießprotokoll und Pflege-Dashboard (vorher 5, jetzt 8 Menüpunkte). Designprinzip ergänzt: vollständiger Pflanzen-Workflow auch für Einsteiger. § 3.3 enthält jetzt Referenztabelle mit allen Pfaden/Levels und Sektions-Sichtbarkeit. Akzeptanzkriterium angepasst. |
| 1.1 | 2026-02-27 | F-004 (Casual-Houseplant-Review): `description` und `growth_habit` von beginner → intermediate verschoben. Neuer Abschnitt 3.8 "Quick-Add-Plant (Beginner-Flow)" — Pflanze per Common-Name-Suche anlegen statt Stammdaten-CRUD. Neuer `quickAddPlantFieldConfig`. Akzeptanzkriterien ergänzt. |
| 1.0 | 2026-02-24 | Erstversion |

## 1. Business Case

**User Story (Einsteiger):** "Als Hobby-Gärtner mit wenig Fachwissen möchte ich nur die Felder und Funktionen sehen, die ich verstehe — damit ich mich nicht von VPD-Werten, Allelopathie-Scores und EC-Budgets überfordert fühle."

**User Story (Experte):** "Als erfahrener Grower möchte ich weiterhin Zugriff auf alle technischen Felder und Kalkulatoren haben — der vereinfachte Modus soll meine Arbeit nicht einschränken."

**User Story (Umschalter):** "Als Nutzer möchte ich jederzeit zwischen den Modi wechseln können — weil mein Wissen wächst und ich schrittweise mehr Funktionen nutzen möchte."

**User Story (Mehr anzeigen):** "Als Einsteiger möchte ich bei Bedarf ausgeblendete Felder temporär einblenden können — ohne meinen Modus dauerhaft wechseln zu müssen."

**Beschreibung:**
Die UI-Analyse identifiziert 43 konkrete Hürden für Hobby-Gärtner im aktuellen System. Das Kernproblem ist fehlende Abstufung: Alle Formulare zeigen alle Felder auf dem gleichen Komplexitätsniveau — unabhängig davon, ob der Nutzer 3 Tomaten auf dem Balkon oder 100 Cannabis-Pflanzen im Hydroponik-Setup betreut.

Der dreistufige UI-Modus löst dieses Problem durch eine **serverseitig persistierte** Nutzerpräferenz, die die Sichtbarkeit von Feldern, Menüpunkten und Funktionen steuert. Die Erfahrungsstufe wird in der ArangoDB-Collection `user_preferences` gespeichert (via REQ-020 UserPreference-API) und beim Login automatisch geladen — der Nutzer muss seine Stufe nicht erneut wählen, wenn er sich auf einem anderen Gerät oder in einer neuen Sitzung anmeldet. Die Unterscheidung erfolgt **ausschließlich im Frontend** — alle drei Modi nutzen dieselben Backend-APIs. Das Backend liefert immer alle Daten; das Frontend filtert die Darstellung.

**Kernkonzepte:**

**Expertise-Level als Feld-Attribut:**
Jedes Formularfeld wird im Frontend mit einem `expertiseLevel`-Attribut annotiert (`beginner`, `intermediate`, `expert`). Der aktuelle Modus des Nutzers bestimmt, welche Felder sichtbar sind.

**Progressive Disclosure:**
Ausgeblendete Felder verschwinden nicht endgültig — ein "Mehr anzeigen"-Link unterhalb jedes Formulars erlaubt temporäres Einblenden aller Felder, ohne den Modus zu wechseln.

**Navigation-Tiering:**
Die Seitenleisten-Navigation wird abhängig vom Modus reduziert. Einsteiger sehen die Kernmenüpunkte für einen vollständigen Pflanzen-Workflow (u. a. Pflanzen, Standorte, Kalender, Aufgaben, Gießprotokoll und Tagebuch), Fortgeschrittene zusätzlich u. a. Düngung und Stammdaten, Experten alle Menüpunkte. Welcher Menüpunkt auf welcher Stufe erscheint, legt allein die Referenztabelle in § 3.3 fest.

**Intelligente Defaults:**
Im Einsteiger-Modus werden ausgeblendete Felder mit sinnvollen Standardwerten befüllt (aus Species-Seed-Daten oder berechneten Defaults), sodass keine Information verloren geht. Species-abhängige Felder (z.B. `root_type`, `base_temp`, `allelopathy_score`) werden per Lookup aus den Species-Seed-Daten befüllt; statische Fallbacks greifen nur, wenn keine Species ausgewählt ist.

**Abgrenzung:**
- Keine Backend-Änderung an bestehenden APIs — reines Frontend-Feature
- Keine Einschränkung der API-Funktionalität — alle Endpunkte bleiben verfügbar
- Kein Rechte-/Rollenkonzept — der Modus ist eine UI-Präferenz, keine Zugriffskontrolle

## 2. Datenmodell

### Nutzerpräferenz (via REQ-020 UserPreference):

Die `experience_level`-Präferenz wird in REQ-020 als `UserPreference` definiert und **serverseitig in ArangoDB persistiert** (Collection: `user_preferences`, 1:1 pro User). REQ-021 nutzt diesen Wert als Grundlage für alle UI-Entscheidungen. Das Frontend lädt die Präferenz beim Login über `GET /api/v1/user-preferences` und hält sie im Redux-State. Änderungen werden sofort über `PATCH /api/v1/user-preferences` an den Server gesendet, sodass die Einstellung geräte- und sitzungsübergreifend erhalten bleibt.

Zusätzlich wird im Frontend ein lokaler Zustand für temporäre Einblendungen gehalten:

```typescript
interface UIModeState {
  /** Persistierte Erfahrungsstufe aus UserPreference */
  experienceLevel: 'beginner' | 'intermediate' | 'expert';
  /** Temporäre Einblendung aller Felder (pro Dialog, nicht persistiert) */
  showAllFieldsOverride: boolean;
  /** Loading/Error-State für Präferenz-Sync */
  status: 'idle' | 'loading' | 'error';
}
```

## 3. Technische Umsetzung (Frontend)

### 3.1 Feld-Konfigurationssystem

Jede Formular-Seite definiert ein `FieldConfig`-Objekt, das die Expertise-Stufe und optionale Auto-Fill-Logik pro Feld festlegt:

```typescript
type ExpertiseLevel = 'beginner' | 'intermediate' | 'expert';

interface FieldMeta {
  /** Minimale Erfahrungsstufe für Sichtbarkeit */
  level: ExpertiseLevel;
  /** Automatischer Default-Wert, wenn Feld nicht sichtbar */
  autoFill?: (formData: Record<string, unknown>) => unknown;
  /** Feld als Icons statt Dropdown anzeigen (visueller Modus) */
  showAsIcons?: boolean;
}

type FieldConfig<T extends string> = Record<T, FieldMeta>;
```

### 3.2 Feld-Konfigurationen pro Dialog

**SpeciesCreateDialog:**

> **Hinweis (v1.1 / F-004):** `description` und `growth_habit` wurden von _Einsteiger_ nach _Fortgeschritten_ verschoben. Einsteiger sollen nicht über Species-CRUD Pflanzen anlegen, sondern über den Quick-Add-Plant-Flow (§ 3.8). Der SpeciesCreateDialog bleibt den Stufen _Fortgeschritten_ und _Experte_ vorbehalten (die Stammdaten-Navigation ist ohnehin erst ab `intermediate` sichtbar).

| Feld | Einsteiger | Fortgeschritten | Experte | Auto-Fill (wenn verborgen) |
|------|:----------:|:---------------:|:-------:|---------------------------|
| `common_names` | — | Sichtbar | Sichtbar | — |
| `description` | — | Sichtbar | Sichtbar | `""` |
| `growth_habit` | — | Sichtbar (Icons) | Sichtbar | `'herb'` |
| `scientific_name` | — | Sichtbar | Sichtbar | — |
| `family_key` | — | Sichtbar | Sichtbar | Aus Species-Lookup |
| `genus` | — | Sichtbar | Sichtbar | Aus scientific_name |
| `root_type` | — | — | Sichtbar | Aus Species-Seed-Daten (Fallback: `'fibrous'`) |
| `hardiness_zones` | — | — | Sichtbar | `[]` |
| `native_habitat` | — | — | Sichtbar | `null` |
| `allelopathy_score` | — | — | Sichtbar | Aus Species-Seed-Daten (Fallback: `0`) |
| `base_temp` | — | — | Sichtbar | Aus Species-Seed-Daten (Fallback: `10.0`) |
| `synonyms` | — | — | Sichtbar | `[]` |
| `taxonomic_authority` | — | — | Sichtbar | `null` |
| `taxonomic_status` | — | — | Sichtbar | `'accepted'` |

**PlantingRunCreateDialog:**

| Feld | Einsteiger | Fortgeschritten | Experte | Auto-Fill |
|------|:----------:|:---------------:|:-------:|-----------|
| `name` | Sichtbar | Sichtbar | Sichtbar | — |
| `species` (Dropdown) | Sichtbar | Sichtbar | Sichtbar | — |
| `plant_count` (Slider) | Sichtbar | Sichtbar | Sichtbar | — |
| `site_key` | Sichtbar | Sichtbar | Sichtbar | — |
| `run_type` | — | Sichtbar | Sichtbar | `'monoculture'` |
| `location_key` | — | Sichtbar | Sichtbar | Erste Location der Site |
| `cultivar` | — | Sichtbar | Sichtbar | `null` |
| `substrate_batch_key` | — | — | Sichtbar | `null` |
| `source_plant_key` | — | — | Sichtbar | `null` |
| Entry: `id_prefix` | — | — | Sichtbar | Auto-generiert aus Species-Name |
| Entry: `role` | — | — | Sichtbar | `'primary'` |
| Entry: `spacing_cm` | — | Sichtbar | Sichtbar | Aus Species-Seed-Daten |

**NutrientCalculationsPage:**

| Kalkulator | Einsteiger | Fortgeschritten | Experte |
|-----------|:----------:|:---------------:|:-------:|
| Mixing Protocol | — | — | Sichtbar |
| Flushing Protocol | — | — | Sichtbar |
| Runoff Analysis | — | — | Sichtbar |
| Mixing Safety | — | — | Sichtbar |
| Einfache Dünge-Empfehlung | Sichtbar | — | — |
| VPD-Rechner | — | Sichtbar | Sichtbar |
| GDD-Rechner | — | Sichtbar | Sichtbar |
| Photoperiod-Rechner | — | Sichtbar | Sichtbar |
| Slot-Capacity | — | Sichtbar | Sichtbar |

### 3.3 Navigations-Tiering

> **Designprinzip:** Auch Einsteiger müssen ihre Pflanzen verorten (Standorte), pflegen (Aufgaben, Gießprotokoll) und zeitlich planen (Kalender) können. Ein Nutzer, der keinen Standort anlegen kann, hat keinen vollständigen Workflow — deshalb gehören Standorte, Aufgaben, Gießprotokoll und Kalender zum Beginner-Set.

**Einsteiger (Übersicht):**
- Dashboard, Kalender, Gießprotokoll, Tagebuch (mandantenweite Übersicht, REQ-051 § 6.2)
- KI-Assistent und Diagnose (nur bei eingeschaltetem KI-Feature-Flag), Glossar
- Meine Pflanzen (PlantInstances)
- Aufgaben (Queue)
- Standorte (Sites)
- Umgebungssteuerung (nur mit Smart-Home-Schalter)
- im Fußbereich: Einrichtung (Onboarding) und Einstellungen

**Fortgeschritten (zusätzlich zu Einsteiger):**
- Pflanzen-Identifikation (Foto), Überwinterungsprofile
- Düngung (Düngemittel, Nährstoffpläne)
- Stammdaten (Familien, Arten)

**Experte (alle Menüpunkte — zusätzlich zu Fortgeschritten):**
- Kalkulatoren (Pflanzen: VPD, GDD; Nährstoffe), Vermehrung
- Workflows
- Stammdaten erweitert (Mischkultur, Fruchtfolge, Aktivitäten, Import)
- Substrate, Tanks, Tank-Gießvorgänge, Aquaponik
- Inventar (InvenTree)
- Düngeereignisse (Legacy-Liste)
- Pflanzenschutz (Schädlingserkennung, Schädlinge, Krankheiten, Behandlungen)
- Ernte (Ernte, Nachernte), Phasen (Definitionen, Abläufe)
- Durchläufe (Pflanzdurchläufe, Staffelanbau)

> Die Aufzählungen oben sind eine Übersicht. Maßgeblich ist die Referenztabelle unten — sie zeigt Zeile für Zeile, was die Seitenleiste auf jeder Stufe tatsächlich anzeigt. Ein Guard-Test (`src/frontend/src/test/guards/navLevelsMatchReq021.test.ts`) rendert die Seitenleiste pro Stufe und schlägt fehl, sobald Tabelle und angezeigte Menüpunkte auseinanderlaufen.

**Referenztabelle — effektive Sichtbarkeit in der Seitenleiste:**

Die drei Stufenspalten zeigen die **effektive Sichtbarkeit**: ob der Menüpunkt in der Seitenleiste erscheint, wenn der Nutzer keine persönliche Modul-Übersteuerung (REQ-042) gesetzt hat. Sie ergibt sich als die **strengste** von drei Stufen:

1. **Eigenes Level** des Menüpunkts (`navItemConfig` in `src/frontend/src/config/fieldConfigs.ts`; ohne Eintrag: keine Einschränkung),
2. **Sektions-Level** der Sektion, in der er steht (`navSectionConfig`, Sektionstabelle unten; ohne Eintrag: keine Einschränkung),
3. **Default-Level seines Moduls** nach REQ-042 (`src/frontend/src/config/moduleCatalog.ts`; Kernmodule schränken nie ein).

Die Spalte „Ausschlaggebend / Anmerkung" nennt die Quelle, die die Stufe festlegt („Eigenes Level", „Sektion `…`", „Modul `…`"). Zwei Schalter wirken zusätzlich und unabhängig von der Stufe:

- **Smart-Home-Schalter** (Einstellungen, #587): Ein Menüpunkt mit „Sichtbar¹" erscheint nur bei eingeschaltetem Schalter — ¹ nur mit Smart-Home-Schalter; ohne Schalter auf keiner Stufe.
- **KI-Feature-Flag** (serverseitig, #685): Menüpunkte, deren Anmerkung „folgt dem KI-Feature-Flag" sagt, verschwinden auf jeder Stufe, sobald der Server die KI-Funktionen als abgeschaltet meldet.

Eine persönliche Modul-Übersteuerung (REQ-042) kann einen Menüpunkt auf jeder Stufe einblenden (`enabled`) oder ausblenden (`disabled`); der Smart-Home-Schalter und das KI-Feature-Flag gehen ihr vor, und Menüpunkte von Kernmodulen lassen sich nicht ausblenden. Der Eintrag „Plattform-Verwaltung" im Fußbereich hängt nicht von der Stufe ab, sondern davon, ob der Nutzer Plattform-Admin ist (#2935), und steht deshalb nicht in der Tabelle.

| Pfad | Einsteiger | Fortgeschritten | Experte | Ausschlaggebend / Anmerkung |
|------|:----------:|:---------------:|:-------:|------------|
| `/dashboard` | Sichtbar | Sichtbar | Sichtbar | Einstiegsseite; Modul `dashboard` (Kern) |
| `/kalender` | Sichtbar | Sichtbar | Sichtbar | Zeitplanung ist Grundfunktion; Modul `calendar` (Einsteiger), die untere Navigation führt den Kalender auf jeder Stufe (UI-NFR-005 R-024) |
| `/giessprotokoll` | Sichtbar | Sichtbar | Sichtbar | Gieß-Tracking ist Kernbedürfnis; kein eigenes Level, Modul `watering` (Einsteiger) |
| `/tagebuch` | Sichtbar | Sichtbar | Sichtbar | Tagebuch-Übersicht (REQ-051 § 6.2) — Notiz plus Foto ist die niedrigschwelligste Funktion; Modul `diary` (Einsteiger, REQ-042 § 1.3), ausblendbar |
| `/ki-assistent` | Sichtbar | Sichtbar | Sichtbar | Kein eigenes Level; Modul `ai_assistant` (Einsteiger); folgt dem KI-Feature-Flag |
| `/glossar` | Sichtbar | Sichtbar | Sichtbar | Kein eigenes Level; Modul `glossary` (Einsteiger, REQ-035), vom KI-Schalter entkoppelt (#684) |
| `/pflanzen/plant-instances` | Sichtbar | Sichtbar | Sichtbar | „Meine Pflanzen" — Kernfunktion; Modul `plants` (Kern) |
| `/pflanzen/identifikation` | — | Sichtbar | Sichtbar | Eigenes Level und Modul `ai` (beide Fortgeschritten); Foto-Identifikation |
| `/diagnose` | Sichtbar | Sichtbar | Sichtbar | Symptom-Diagnose (REQ-036); Modul `ai_assistant` (Einsteiger); folgt dem KI-Feature-Flag |
| `/pflanzen/calculations` | — | — | Sichtbar | Eigenes Level und Modul `calculators` (beide Experte); VPD/GDD/Slot-Kalkulatoren |
| `/ueberwinterung/profile` | — | Sichtbar | Sichtbar | Eigenes Level und Modul `overwintering` (beide Fortgeschritten); Überwinterungsprofile (REQ-047) |
| `/vermehrung` | — | — | Sichtbar | Eigenes Level und Modul `propagation` (beide Experte); Vermehrung (REQ-017) |
| `/aufgaben/queue` | Sichtbar | Sichtbar | Sichtbar | Anstehende Aufgaben; Modul `tasks` (Einsteiger) |
| `/aufgaben/workflows` | — | — | Sichtbar | Eigenes Level (Experte); Modul `tasks` und Sektion wären Einsteiger; Workflow-Templates |
| `/stammdaten/botanical-families` | — | Sichtbar | Sichtbar | Eigenes Level, Sektion `stammdaten` und Modul `master_data` (alle Fortgeschritten); Pflanzenfamilien |
| `/stammdaten/species` | — | Sichtbar | Sichtbar | Eigenes Level, Sektion `stammdaten` und Modul `master_data` (alle Fortgeschritten); Artenverwaltung |
| `/stammdaten/companion-planting` | — | — | Sichtbar | Eigenes Level und Modul `companion` (beide Experte); Mischkultur |
| `/stammdaten/crop-rotation` | — | — | Sichtbar | Eigenes Level und Modul `companion` (beide Experte); Fruchtfolge |
| `/stammdaten/activities` | — | — | Sichtbar | Eigenes Level (Experte); Sektion `stammdaten` und Modul `master_data` wären Fortgeschritten; Aktivitäten-Stammdaten |
| `/stammdaten/import` | — | — | Sichtbar | Eigenes Level (Experte); Sektion `stammdaten` und Modul `master_data` wären Fortgeschritten; Datenimport |
| `/standorte/sites` | Sichtbar | Sichtbar | Sichtbar | Standorte sind Grundinfrastruktur; Modul `locations` (Kern) |
| `/standorte/substrates` | — | — | Sichtbar | Eigenes Level und Modul `substrates` (beide Experte); Substratverwaltung |
| `/standorte/tanks` | — | — | Sichtbar | Eigenes Level und Modul `tanks` (beide Experte); Tankmanagement |
| `/standorte/watering-events` | — | — | Sichtbar | Eigenes Level (Experte); Modul `watering` wäre Einsteiger. Legacy-Liste der Tank-Gießvorgänge (REQ-014), abgelöst durch das Gießprotokoll; Menüpunkt „Tank-Gießvorgänge", damit er nicht mit dem Gießprotokoll verwechselt wird |
| `/aquaponik` | — | — | Sichtbar | Eigenes Level, Sektion `aquaponik` und Modul `aquaponics` (alle Experte); Aquaponik-Systeme |
| `/umgebungssteuerung` | Sichtbar¹ | Sichtbar¹ | Sichtbar¹ | Kein eigenes Level, kein Sektions-Level; Modul `automation` (Einsteiger); nur mit Smart-Home-Schalter (REQ-018) |
| `/inventree` | — | — | Sichtbar | Modul `inventory` (Experte); kein eigenes Level, kein Sektions-Level. InvenTree-Anbindung (REQ-016); über die persönliche Modul-Einstellung (REQ-042) auf jeder Stufe einschaltbar |
| `/duengung/fertilizers` | — | Sichtbar | Sichtbar | Eigenes Level, Sektion `duengung` und Modul `nutrition` (alle Fortgeschritten); Düngemittelverwaltung |
| `/duengung/plans` | — | Sichtbar | Sichtbar | Eigenes Level, Sektion `duengung` und Modul `nutrition` (alle Fortgeschritten); Nährstoffpläne |
| `/duengung/feeding-events` | — | — | Sichtbar | Eigenes Level (Experte); Sektion `duengung` und Modul `nutrition` wären Fortgeschritten. Legacy-Liste der Düngeereignisse, abgelöst durch das Gießprotokoll |
| `/duengung/calculations` | — | — | Sichtbar | Eigenes Level und Modul `calculators` (beide Experte); Nährstoff-Kalkulatoren |
| `/pflanzenschutz/erkennung` | — | — | Sichtbar | Eigenes Level und Sektion `pflanzenschutz` (beide Experte); Modul `ai` wäre Fortgeschritten. Schädlingserkennung per Foto |
| `/pflanzenschutz/pests` | — | — | Sichtbar | Eigenes Level, Sektion `pflanzenschutz` und Modul `ipm` (alle Experte); Schädlinge |
| `/pflanzenschutz/diseases` | — | — | Sichtbar | Eigenes Level, Sektion `pflanzenschutz` und Modul `ipm` (alle Experte); Krankheiten |
| `/pflanzenschutz/treatments` | — | — | Sichtbar | Eigenes Level, Sektion `pflanzenschutz` und Modul `ipm` (alle Experte); Behandlungen |
| `/ernte/batches` | — | — | Sichtbar | Eigenes Level, Sektion `ernte` und Modul `harvest` (alle Experte); Ernteverwaltung |
| `/ernte/nachernte` | — | — | Sichtbar | Sektion `ernte` und Modul `post_harvest` (beide Experte); kein eigenes Level. Nachernte |
| `/phasen/definitionen` | — | — | Sichtbar | Eigenes Level, Sektion `phasen` und Modul `phases` (alle Experte); Phasendefinitionen |
| `/phasen/ablaeufe` | — | — | Sichtbar | Eigenes Level, Sektion `phasen` und Modul `phases` (alle Experte); Phasenabläufe |
| `/durchlaeufe/planting-runs` | — | — | Sichtbar | Eigenes Level, Sektion `durchlaeufe` und Modul `runs` (alle Experte); Gruppenmanagement |
| `/durchlaeufe/succession-plans` | — | — | Sichtbar | Eigenes Level, Sektion `durchlaeufe` und Modul `runs` (alle Experte); Staffelanbau (REQ-013) |
| `/onboarding` | Sichtbar | Sichtbar | Sichtbar | Fußbereich der Seitenleiste; Modul `onboarding` (Kern). Einrichtungsassistent |
| `/settings` | Sichtbar | Sichtbar | Sichtbar | Fußbereich der Seitenleiste; Modul `settings` (Kern). Einstellungen |

**Sektions-Sichtbarkeit:**

Eine Sektion ohne Eintrag in `navSectionConfig` ist auf jeder Stufe sichtbar („Einsteiger"); ihre Menüpunkte regeln dann allein Level und Modul.

| Sektion | Schlüssel | Minimum-Level | Begründung |
|---------|-----------|:------------:|------------|
| Pflanzen | `pflanzen` | Einsteiger | Kernfunktion |
| Aufgaben | `aufgaben` | Einsteiger | Kernfunktion |
| Standorte | `standorte` | Einsteiger | Grundinfrastruktur — ohne Standort kein vollständiger Pflanzen-Workflow |
| Umgebungssteuerung | `umgebungssteuerung` | Einsteiger | Kein Sektions-Level; Modul `automation` und Smart-Home-Schalter entscheiden |
| Inventar | `inventree` | Einsteiger | Kein Sektions-Level; Modul `inventory` (Experte) entscheidet |
| Düngung | `duengung` | Fortgeschritten | Erfordert Fachwissen (EC, pH, NPK) |
| Stammdaten | `stammdaten` | Fortgeschritten | Taxonomie-Verwaltung |
| Durchläufe | `durchlaeufe` | Experte | Fortgeschrittenes Batch-Management; beide Einträge gehören zum Modul `runs` (Experte) |
| Pflanzenschutz | `pflanzenschutz` | Experte | IPM-System mit Fachbegriffen |
| Aquaponik | `aquaponik` | Experte | Spezialanbau |
| Ernte | `ernte` | Experte | Erntemanagement mit Qualitätsbewertung |
| Phasen | `phasen` | Experte | Phasendefinitionen und -abläufe |

### 3.4 Shared Components

**useExpertiseLevel Hook:**

```typescript
/**
 * Custom Hook für den aktuellen UI-Modus.
 * Liest experience_level aus Redux-State (sync mit UserPreference-API).
 */
function useExpertiseLevel(): {
  level: ExpertiseLevel;
  isFieldVisible: (fieldLevel: ExpertiseLevel) => boolean;
  showAllOverride: boolean;
  setShowAllOverride: (show: boolean) => void;
};
```

**ExpertiseFieldWrapper Komponente:**

```typescript
/**
 * Wrapper-Komponente, die ein Formularfeld basierend auf der
 * Erfahrungsstufe ein-/ausblendet.
 *
 * - Unsichtbare Felder rendern nicht (kein hidden, kein display:none).
 * - Der autoFill-Wert wird als formDefault gesetzt.
 * - showAllOverride übersteuert die Sichtbarkeit temporär.
 */
interface ExpertiseFieldWrapperProps {
  level: ExpertiseLevel;
  children: React.ReactNode;
}
```

**ShowAllFieldsToggle Komponente:**

```typescript
/**
 * "Mehr anzeigen / Weniger anzeigen"-Toggle am Formularende.
 * Setzt showAllOverride im useExpertiseLevel-Hook.
 * Nicht persistiert — nur für die aktuelle Dialog-Instanz.
 */
```

**ExperienceLevelSwitcher Komponente:**

```typescript
/**
 * 3-Segment-Umschalter für die Einstellungsseite.
 * Zeigt Icons und Beschreibungstexte für jeden Modus.
 * Persistiert über PATCH /api/v1/user-preferences.
 * Warnung bei Downgrade: "Wechsel zu Einsteiger? Einige Felder
 * werden ausgeblendet, aber keine Daten gehen verloren."
 */
```

### 3.4.1 KI-Antwortlängen-Sensitivität (REQ-031 v2.0)

<!-- Quelle: REQ-031 v2.0 -->

Alle KI-generierten Antworten (Tipp-Karten, Daily Tip, "Warum?"-Drawer, Chat, Glossar-Tooltips, Diagnose-Begründungen) werden auf die Erfahrungsstufe des Nutzers angepasst. Backend gibt der Knowledge-Service-Anfrage einen `expertise_level`-Hinweis im System-Prompt mit, sodass das LLM passend formuliert. Frontend rendert die Antworten zusätzlich unterschiedlich:

| Aspekt | Beginner | Intermediate | Expert |
|--------|----------|--------------|--------|
| **Antwortlänge** | max ~80 Wörter, Alltagssprache, keine Fachbegriffe ohne Erklärung | bis ~200 Wörter, Fachbegriffe erlaubt mit kurzer Klammer-Erklärung | bis ~400 Wörter, Fachsprache, konkrete Wertebereiche, Phasen-Differenzierung |
| **Quellen-Footer in `<AIResponse>`** | Eingeklappt | Eingeklappt | Aufgeklappt per Default |
| **Anzahl Tipp-Karten pro Panel** | max 2 | max 3 | max 4 |
| **Chat-Drawer (REQ-031 §6.5)** | Nicht sichtbar (FAB ausgeblendet) | Sichtbar | Sichtbar |
| **Provider-Settings (REQ-031 §6.6)** | Nicht sichtbar | Lesen erlaubt | Lesen + Schreiben erlaubt (sofern Admin-Rolle) |
| **Glossar-Tooltip (REQ-035)** | Eingeklappt mit "Mehr erfahren"-Link | Eingeklappt | Aufgeklappt |
| **Diagnose-Wizard (REQ-036)** | Verfügbar — vereinfachte Symptom-Labels | Verfügbar | Verfügbar — zeigt Konfidenz-Werte numerisch |

Das `expertise_level` wird beim KI-Endpunkt-Aufruf im Backend ermittelt (aus `UserPreference.experience_level`) und an die Engines weitergegeben. Beim Wechsel der Erfahrungsstufe werden bestehende KI-Caches NICHT invalidiert — nur neue Anfragen erhalten die neue Stufe. Begründung: Cache-Effizienz; ein Tag Übergangs-Inkonsistenz ist akzeptabel.

### 3.5 Einsteiger-spezifische Dünge-Ansicht

Im Einsteiger-Modus wird die gesamte Dünge-Logik auf eine vereinfachte Ansicht reduziert:

| Statt... | Sieht der Einsteiger... |
|----------|------------------------|
| NutrientPlan mit EC/pH/NPK pro Phase | "Alle 2 Wochen mit Flüssigdünger (halbe Dosierung)" |
| FeedingEvent mit 6 Messfeldern | "Heute gedüngt" (Ein-Klick-Bestätigung) |
| 4 Kalkulatoren (Mixing, Flushing, Runoff, Safety) | 1 Karte: "Deine Tomate braucht bald wieder Dünger" |
| Fertilizer-Produkt mit mixing_priority und ec_contribution | Produktname + "Dosierung: 5ml pro Liter Wasser" |

Diese Ansicht nutzt Daten aus den bestehenden APIs, präsentiert sie aber in Alltagssprache.

**Einsteiger-Pflegekarte (PlantInstance-Detail):**

Im Einsteiger-Modus wird auf der PlantInstance-Detailseite eine vereinfachte Pflegekarte prominent angezeigt. Die Daten werden aus den Species-Stammdaten und RequirementProfiles abgeleitet:

| Information | Quelle | Darstellung |
|------------|--------|-------------|
| Lichtbedarf | `requirement_profile.ppfd` | Natürlichsprachlich: "Helles indirektes Licht", "Volle Sonne" |
| Gießen | `irrigation_strategy` / Species-Defaults | "Wenn obere 2cm trocken sind", "Täglich gießen" |
| Substrat | Species-Defaults / REQ-019 | "Normale Blumenerde", "Kakteenerde" |
| Nächste Aktion | Task-System (REQ-006) | "Morgen gießen", "Heute düngen" |
| Standort | Location-Name | "Fensterbank Süd" |

### 3.6 Redux-State

```typescript
interface UIModeSlice {
  experienceLevel: ExpertiseLevel;
  showAllFieldsOverride: boolean;
  status: 'idle' | 'loading' | 'error';
  error: string | null;
}

// Actions:
// setExperienceLevel(level) — persistiert via API
// toggleShowAllFields() — nur lokal, nicht persistiert
// syncPreferences() — lädt UserPreferences aus API
```

### 3.7 i18n-Schlüssel

```
settings.experienceLevel.title
settings.experienceLevel.subtitle
settings.experienceLevel.beginner.label
settings.experienceLevel.beginner.description
settings.experienceLevel.intermediate.label
settings.experienceLevel.intermediate.description
settings.experienceLevel.expert.label
settings.experienceLevel.expert.description
settings.experienceLevel.downgradeWarning

common.showAllFields
common.showFewerFields

pages.nutrient.beginner.nextFertilizing
pages.nutrient.beginner.simpleDosage
pages.nutrient.beginner.confirmFertilized
```

### 3.8 Quick-Add-Plant (Beginner-Flow)

> **Adressiert Finding:** F-004 aus dem Casual-Houseplant-User-Review — "Zu viele Pflichtfelder bei manueller Pflanzenanlage".

**Problem:** Im aktuellen System muss ein Einsteiger, der außerhalb des Onboarding-Wizards (REQ-020) eine Pflanze hinzufügen will, den SpeciesCreateDialog verwenden — ein Stammdaten-Formular mit Feldern wie `growth_habit`, `description` und der Pflicht-Referenz auf `scientific_name`. Dieser Dialog ist für Stammdaten-Verwaltung konzipiert, nicht für "Ich will meine neue Monstera eintragen".

**Lösung:** Ein dedizierter **Quick-Add-Plant-Dialog**, der über die Beginner-Navigation ("Meine Pflanzen") erreichbar ist. Statt neue Species anzulegen, wird in den **bestehenden Stammdaten** (Seed-Daten, GBIF/Perenual-Anreicherung) per Common Name gesucht.

**Flow:**

```
1. Nutzer klickt "Pflanze hinzufügen" auf "Meine Pflanzen"-Seite
2. Autocomplete-Suchfeld: "Wie heißt deine Pflanze?"
   → Sucht in species.common_names UND species.scientific_name
   → Zeigt Treffer mit Common Name (Deutsch) + kleiner Illustration/Icon
   → Minimum 2 Zeichen, debounced (300ms)
3. Nutzer wählt z.B. "Monstera (Monstera deliciosa)" aus
4. Optional: Spitzname eingeben ("Meine große Monstera")
5. Optional: Standort wählen (Dropdown bestehender Sites/Locations)
6. Klick "Hinzufügen"
   → PlantInstance wird erstellt (species_key aus Auswahl)
   → CareProfile wird auto-generiert (REQ-022, care_style aus Species/Family)
   → Erfolgs-Feedback: "Monstera wurde hinzugefügt!"
```

**Kein Treffer — Freitext-Fallback:**

```
1. Nutzer tippt "Komische Rankepflanze" → keine Treffer
2. System zeigt: "Keine passende Pflanze gefunden"
3. Option A: "Pflanze trotzdem anlegen" (Freitext als common_name)
   → Species wird mit common_names=["Komische Rankepflanze"] erstellt
   → scientific_name wird leer gelassen (Zod: optional im Quick-Add)
   → Hinweis: "Du kannst den botanischen Namen später ergänzen"
4. Option B: "Hilfe — ich kenne den Namen nicht"
   → Link zu externem Tool (z.B. PlantNet) oder Hinweis:
     "Mach ein Foto und nutze eine Pflanzenerkennungs-App"
   → Zukünftig: Foto-Upload + KI-Erkennung (N-001)
```

**Quick-Add-Plant FieldConfig:**

| Feld | Pflicht | Beschreibung |
|------|:-------:|-------------|
| `species_search` | Ja (oder Freitext) | Autocomplete-Suche in bestehenden Species |
| `nickname` | Nein | Spitzname für die Pflanze ("Meine Monstera") |
| `site_key` | Nein | Standort-Auswahl (Dropdown) |
| `location_key` | Nein | Unter-Standort (nur wenn Site gewählt, Dropdown) |
| `notes` | Nein | Optionale Notiz |

Keine weiteren Felder. Alles andere wird aus den Species-Stammdaten abgeleitet.

**Backend-Unterstützung:**

```
GET /api/v1/species/search?q=monstera&limit=10
```

Bestehender Endpunkt (REQ-001) — sucht in `common_names` (Array-Suche) und `scientific_name` (Prefix-Match). Keine Backend-Änderung nötig, falls der Endpunkt bereits Common-Name-Suche unterstützt. Andernfalls muss der Such-Endpunkt um `common_names`-Suche erweitert werden.

**Frontend-Komponente:**

```typescript
/**
 * QuickAddPlantDialog — Beginner-optimierter Pflanzen-Hinzufüge-Dialog.
 *
 * Wird über "Pflanze hinzufügen"-FAB auf "Meine Pflanzen"-Seite geöffnet.
 * Für Intermediate/Expert wird stattdessen der bestehende Workflow
 * (Species auswählen → PlantInstance erstellen) angeboten.
 */
interface QuickAddPlantDialogProps {
  open: boolean;
  onClose: () => void;
  onPlantAdded: () => void;
}
```

**Sichtbarkeit nach Expertise-Level:**

| Level | "Pflanze hinzufügen"-Button öffnet... |
|-------|--------------------------------------|
| Beginner | `QuickAddPlantDialog` (Suche → 1 Schritt) |
| Intermediate | `QuickAddPlantDialog` (gleicher Flow, mehr optionale Felder) |
| Expert | Bestehender Workflow (Species → PlantInstance → Phase) |

**i18n-Schlüssel:**

```
pages.quickAdd.title                    → "Pflanze hinzufügen"
pages.quickAdd.searchLabel              → "Wie heißt deine Pflanze?"
pages.quickAdd.searchPlaceholder        → "z.B. Monstera, Basilikum, Ficus..."
pages.quickAdd.nicknameLabel            → "Spitzname (optional)"
pages.quickAdd.nicknamePlaceholder      → "z.B. Meine große Monstera"
pages.quickAdd.siteLabel                → "Standort (optional)"
pages.quickAdd.noResults                → "Keine passende Pflanze gefunden"
pages.quickAdd.addAnyway                → "Trotzdem hinzufügen"
pages.quickAdd.helpUnknown              → "Ich kenne den Namen nicht"
pages.quickAdd.helpUnknownHint          → "Nutze eine Pflanzenerkennungs-App (z.B. PlantNet) oder beschreibe die Pflanze — du kannst den Namen später ergänzen."
pages.quickAdd.success                  → "{{name}} wurde hinzugefügt!"
pages.quickAdd.laterHint                → "Du kannst den botanischen Namen später ergänzen."
```

## 4. Akzeptanzkriterien

### Funktional:
- [ ] Nutzerpräferenz `experience_level` mit Werten `beginner`, `intermediate`, `expert` existiert
- [ ] Die Erfahrungsstufe wird **serverseitig** in der `user_preferences`-Collection gespeichert (nicht nur im Browser-LocalStorage)
- [ ] Nach erneutem Login oder Gerätewechsel ist die zuletzt gewählte Erfahrungsstufe sofort aktiv — kein erneutes Umschalten nötig
- [ ] Default für neue Nutzer: `beginner`
- [ ] Umschaltung jederzeit möglich über Einstellungen-Seite
- [ ] Im `beginner`-Modus werden maximal 5 Felder pro Create-Dialog angezeigt
- [ ] Ausgeblendete Felder erhalten sinnvolle Default-Werte (aus Seed-Daten oder feste Defaults)
- [ ] Ein "Mehr anzeigen"-Link erlaubt temporäres Einblenden aller Felder ohne Modus-Wechsel
- [ ] "Mehr anzeigen"-Zustand ist nicht persistiert (nur für aktuelle Dialog-Instanz)
- [ ] Navigation wird auf Basis des Modus reduziert: Die Seitenleiste zeigt auf jeder Stufe genau die Menüpunkte, die die § 3.3 Referenztabelle für diese Stufe als sichtbar führt (Experte: alle Menüpunkte)
- [ ] Einsteiger-Dünge-Ansicht zeigt Alltagssprache statt EC/pH-Werte
- [ ] Bei Modus-Downgrade erscheint Warnung: "Einige Felder werden ausgeblendet, keine Daten gehen verloren"
- [ ] Bei Modus-Upgrade werden sofort alle zusätzlichen Felder sichtbar
- [ ] Bestehende Daten in ausgeblendeten Feldern bleiben erhalten (kein Datenverlust bei Modus-Wechsel)
- [ ] Alle drei Modi sind in DE und EN verfügbar

### Quick-Add-Plant (v1.1 / F-004):
- [ ] `QuickAddPlantDialog` ist über "Pflanze hinzufügen"-Button auf "Meine Pflanzen"-Seite erreichbar
- [ ] Autocomplete-Suchfeld durchsucht bestehende Species nach `common_names` und `scientific_name`
- [ ] Suche ab 2 Zeichen, debounced (300ms), max. 10 Ergebnisse
- [ ] Bei Auswahl einer Species: PlantInstance wird mit 1 Klick erstellt (species_key, optionaler Nickname, optionaler Standort)
- [ ] CareProfile wird automatisch generiert (REQ-022) basierend auf Species/Family
- [ ] Freitext-Fallback: Wenn keine Species gefunden, kann Nutzer mit Freitext-Common-Name anlegen (`scientific_name` leer)
- [ ] SpeciesCreateDialog zeigt `description` und `growth_habit` erst ab `intermediate` (nicht mehr `beginner`)
- [ ] Beginner sehen `QuickAddPlantDialog`; Intermediate/Expert sehen `QuickAddPlantDialog` mit optionalen Zusatzfeldern; Expert kann alternativ den vollen Workflow nutzen

### Technisch:
- [ ] Keine Backend-Änderung an bestehenden REQ-APIs erforderlich (Species-Such-Endpunkt muss `common_names` durchsuchen)
- [ ] `useExpertiseLevel` Hook als zentrale Quelle der Wahrheit
- [ ] `ExpertiseFieldWrapper` als wiederverwendbare Shared Component
- [ ] Feld-Konfigurationen sind deklarativ (JSON/Object), nicht imperativ (if/else in JSX)
- [ ] Alle drei Modi haben vitest-Tests (Feld-Sichtbarkeit, Navigation, Auto-Fill)
- [ ] Kein Performance-Impact: Unsichtbare Felder werden nicht gerendert (kein `display: none`)
- [ ] `QuickAddPlantDialog` hat vitest-Tests (Suche, Auswahl, Freitext-Fallback, PlantInstance-Erstellung)

## 5. Migrationsstrategie

Für bestehende Formulare:

1. **Phase 1:** `FieldConfig`-Objekte für alle Create-/Edit-Dialoge definieren (kein UI-Change, nur Datenstruktur)
2. **Phase 2:** `ExpertiseFieldWrapper` um alle Felder in den Dialogen legen (Default-Modus: `expert` — kein sichtbarer Unterschied für bestehende Nutzer)
3. **Phase 3:** Navigations-Tiering implementieren (Toggle in Sidebar)
4. **Phase 4:** Einsteiger-spezifische Ansichten für Düngung und Kalkulatoren

Diese Phasen können inkrementell umgesetzt werden — jede Phase ist unabhängig deploybar.

## 6. Authentifizierung & Autorisierung

> **Hinweis (SEC-H-001):** Dieser Abschnitt wurde nachträglich ergänzt, um die Auth-Anforderungen
> gemäß REQ-023 (Authentifizierung) und REQ-024 (Mandantenverwaltung) zu dokumentieren.

**Hinweis:** REQ-021 definiert keine eigenen API-Endpunkte. Die Erfahrungsstufe wird als
User-Preference über die Endpunkte von REQ-020 (Onboarding-Wizard) gespeichert.

| Ressource/Endpoint-Gruppe | Auth | Referenz |
|---------------------------|------|----------|
| `GET /api/v1/user-preferences` | Ja | REQ-020 |
| `PUT /api/v1/user-preferences` | Ja | REQ-020 |

## 7. Abhängigkeiten

| REQ/NFR | Art | Beschreibung |
|---------|-----|-------------|
| REQ-020 | Liest | `UserPreference.experience_level` wird im Onboarding-Wizard gesetzt |
| REQ-001 | Modifiziert UI | SpeciesCreateDialog, CultivarCreateDialog — Feld-Sichtbarkeit |
| REQ-002 | Modifiziert UI | SiteCreateDialog, LocationCreateDialog — Feld-Sichtbarkeit |
| REQ-003 | Modifiziert UI | GrowthPhaseDialog — Feld-Sichtbarkeit |
| REQ-004 | Modifiziert UI | NutrientCalculationsPage — Einsteiger-Ansicht |
| REQ-006 | Nutzt | `difficulty_level` auf WorkflowTemplates für Filterung nach Modus |
| REQ-009 | Erweitert | Dashboard Role-Based Views werden durch systemweiten Modus gesteuert |
| REQ-013 | Modifiziert UI | PlantingRunCreateDialog — Feld-Sichtbarkeit |
| REQ-022 | Nutzt | Quick-Add-Plant erzeugt automatisch CareProfile für neue PlantInstance |
| NFR-010 | Erweitert | CRUD-Masken werden um Expertise-Level-Steuerung ergänzt |
